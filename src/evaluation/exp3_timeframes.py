"""Exp.3 時間足の判定 (ユーザー設計, 2026-11-30)。

問い: 時間足を変えることで方向予測の弱さ (低IC・過剰売買・コスト負け) が改善するか。
設計の要点: 予測対象は全時間足で「次の24時間のリターン」に統一し、変えるのは
入力バーと判定頻度だけ (1h=毎時 / 4h=4時間毎 / 1d=毎日)。
特徴量レシピは全時間足で同一 (過去24h/72h/168hのモメンタム等、時間幅で定義) で、
Exp.2で増分が確認された構成 (POL自身+市場+デリバティブ) を使う。オンチェーンは
日次しか存在しないため本実験では除外する。

売買: 判定ごとに予測の符号でロング/ショートし、次の判定まで保有。
PnLは保有区間の実リターンで計算し、コストは片道15bp×|Δpos|。
計測: IC (予測 vs 24h先リターン), Net Sharpe (時間足ごとに年率換算),
MaxDD, Turnover合計, 取引回数, 平均保有時間, テスト期間の前半/後半Sharpe,
ホールドアウト (2025-01〜) Sharpe。

使い方: python -m src.evaluation.exp3_timeframes
入力: data/raw/{MATICUSDT,POLUSDT,BTCUSDT,ETHUSDT}_{1h,1d}.parquet,
      data/processed/pol_derivatives_5m.parquet, data/raw/{MATICUSDT,POLUSDT}_funding.parquet
出力: experiments/exp3_result.json, experiments/exp3_oof.csv
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb

COST = 0.0015
HORIZON_H = 24
TEST_START = "2023-01-01"
HOLDOUT_START = "2025-01-01"
PARAMS = dict(objective="regression", n_estimators=300, learning_rate=0.03,
              num_leaves=15, min_child_samples=40, subsample=0.8,
              colsample_bytree=0.8, reg_lambda=1.0, random_state=42, verbose=-1)
FEATURES = ["mom_24h", "mom_72h", "mom_168h", "vol_24h", "rsi_bars", "vol_ratio",
            "btc_mom_24h", "eth_mom_24h", "rel_24h", "funding_last", "oi_chg_24h",
            "ls_mean_24h", "taker_mean_24h", "migration"]


def load_bars(sym, tf):
    df = pd.read_parquet(f"data/raw/{sym}_{tf}.parquet")
    df["ts"] = pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True)
    return df.set_index("ts").sort_index()[["open", "high", "low", "close", "volume"]]


def splice(tf):
    frames = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        d = load_bars(sym, tf)
        frames.append(d)
    out = pd.concat(frames)
    return out[~out.index.duplicated(keep="last")].sort_index()


def resample_4h(df):
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return df.resample("4h").agg(agg).dropna(subset=["close"])


def deriv_hourly():
    met = pd.read_parquet("data/processed/pol_derivatives_5m.parquet")
    met["ts"] = pd.to_datetime(met["create_time"], utc=True)
    hourly = met.set_index("ts").groupby([pd.Grouper(freq="1h"), "symbol"]).agg(
        oi=("sum_open_interest", "last"), ls=("count_long_short_ratio", "mean"),
        taker=("sum_taker_long_short_vol_ratio", "mean")).reset_index()
    piv = hourly.pivot_table(index="ts", columns="symbol")
    out = pd.DataFrame(index=hourly["ts"].unique()).sort_index()
    for col in ["oi", "ls", "taker"]:
        out[col] = piv[(col, "MATICUSDT")].combine_first(piv[(col, "POLUSDT")]).reindex(out.index)
    fund = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        f = pd.read_parquet(f"data/raw/{sym}_funding.parquet")
        f["ts"] = pd.to_datetime(f["calc_time"], unit="ms", utc=True)
        fund.append(f.set_index("ts")["last_funding_rate"])
    fr = pd.concat(fund).sort_index()
    fr = fr[~fr.index.duplicated(keep="last")]
    out["funding"] = fr.reindex(out.index.union(fr.index)).ffill().reindex(out.index)
    return out


def build_decisions(tf_hours, deriv):
    if tf_hours == 1:
        pol = splice("1h")
        btc_df = load_bars("BTCUSDT", "1h")
        eth_df = load_bars("ETHUSDT", "1h")
    elif tf_hours == 4:
        pol = resample_4h(splice("1h"))
        btc_df = resample_4h(load_bars("BTCUSDT", "1h"))
        eth_df = resample_4h(load_bars("ETHUSDT", "1h"))
    else:
        pol = splice("1d")
        btc_df = load_bars("BTCUSDT", "1d")
        eth_df = load_bars("ETHUSDT", "1d")
    idx = pol.index
    F = pd.DataFrame(index=idx)
    lp = np.log(pol["close"])
    bars_per_day = 24 // tf_hours
    def span(h):
        return max(1, h // tf_hours)
    F["mom_24h"] = lp - lp.shift(span(24))
    F["mom_72h"] = lp - lp.shift(span(72))
    F["mom_168h"] = lp - lp.shift(span(168))
    bar_ret = lp.diff()
    F["vol_24h"] = np.sqrt(bar_ret.pow(2).rolling(span(24)).sum())
    delta = pol["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    F["rsi_bars"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    F["vol_ratio"] = pol["volume"] / pol["volume"].rolling(span(24)).mean()
    for nm, df in [("btc", btc_df), ("eth", eth_df)]:
        lb = np.log(df["close"]).reindex(idx)
        F[f"{nm}_mom_24h"] = lb - lb.shift(span(24))
    F["rel_24h"] = F["mom_24h"] - F["btc_mom_24h"]
    d = deriv.reindex(idx.union(deriv.index)).ffill().reindex(idx)
    F["funding_last"] = d["funding"]
    oi = d["oi"].where(lambda s: s > 0)
    F["oi_chg_24h"] = np.log(oi / oi.shift(span(24)))
    F["ls_mean_24h"] = d["ls"].rolling(span(24)).mean()
    F["taker_mean_24h"] = d["taker"].rolling(span(24)).mean()
    F["migration"] = ((idx >= "2024-09-01") & (idx <= "2024-09-20")).astype(float)
    # 予測対象: 次の24hリターン / 保有区間 (次の判定まで) の実リターン
    F["y"] = lp.shift(-span(24)) - lp
    F["interval_ret"] = lp.shift(-1) - lp
    F["ts"] = idx
    return F.reset_index(drop=True)


def walk_forward(F, tf_hours):
    F = F.copy()
    F["ym"] = F["ts"].dt.to_period("M")
    test_months = sorted(F.loc[F["ts"] >= TEST_START, "ym"].unique())
    out = []
    for m in test_months:
        m_start = m.to_timestamp().tz_localize("UTC")
        tr = F[(F["ts"] + pd.Timedelta(hours=HORIZON_H) < m_start)].dropna(subset=FEATURES + ["y"])
        te = F[F["ym"] == m].dropna(subset=FEATURES + ["y", "interval_ret"])
        if len(tr) < 3000 // tf_hours or len(te) == 0:
            continue
        model = lgb.LGBMRegressor(**PARAMS)
        model.fit(tr[FEATURES], tr["y"])
        out.append(pd.DataFrame({"ts": te["ts"], "y": te["y"],
                                 "interval_ret": te["interval_ret"],
                                 "pred": model.predict(te[FEATURES])}))
    return pd.concat(out, ignore_index=True)


def evaluate(oof, tf_hours):
    oof = oof.sort_values("ts").reset_index(drop=True)
    oof["pos"] = np.sign(oof["pred"])
    oof["turnover"] = oof["pos"].diff().abs().fillna(abs(oof["pos"].iloc[0]))
    oof["pnl"] = oof["pos"] * oof["interval_ret"] - COST * oof["turnover"]
    per_year = 8760 / tf_hours
    def shp(x):
        x = np.asarray(x, float)
        return float(x.mean() / x.std(ddof=1) * np.sqrt(per_year)) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0
    eq = np.exp(oof["pnl"].cumsum())
    maxdd = float((eq / eq.cummax() - 1).min())
    # 平均保有時間: ポジションが連続する区間の長さ
    flips = (oof["turnover"] > 0).values
    holds, run = [], 0
    for f in flips:
        run += 1
        if f:
            holds.append(run); run = 0
    mid = oof["ts"].iloc[len(oof) // 2]
    ho = oof[oof["ts"] >= HOLDOUT_START]
    return {"n_decisions": len(oof), "ic": float(oof["pred"].corr(oof["y"], method="spearman")),
            "sharpe_net": shp(oof["pnl"]), "max_drawdown": maxdd,
            "turnover_total": float(oof["turnover"].sum()),
            "trades": int((oof["turnover"] > 0).sum()),
            "avg_holding_hours": float(np.mean(holds) * tf_hours) if holds else None,
            "sharpe_first_half": shp(oof.loc[oof["ts"] < mid, "pnl"]),
            "sharpe_second_half": shp(oof.loc[oof["ts"] >= mid, "pnl"]),
            "sharpe_holdout": shp(ho["pnl"]), "ic_holdout": float(ho["pred"].corr(ho["y"], method="spearman")),
            "total_return_net": float(np.exp(oof["pnl"].sum()) - 1)}


def main():
    deriv = deriv_hourly()
    result, oofs = {}, {}
    for tf in [1, 4, 24]:
        F = build_decisions(tf, deriv)
        oof = walk_forward(F, tf)
        result[f"{tf}h" if tf < 24 else "1d"] = evaluate(oof, tf)
        oofs[f"{tf}h" if tf < 24 else "1d"] = oof.assign(timeframe=f"{tf}h" if tf < 24 else "1d")
        print(result[f"{tf}h" if tf < 24 else "1d"], json.dumps(result[f"{tf}h" if tf < 24 else "1d"], ensure_ascii=False))
    out = {"design": "同一の翌24hリターンを予測対象とし、入力時間足と判定頻度のみを変更。"
                     "特徴量はExp.2のS4構成 (POL+市場+デリバティブ) を時間幅定義で統一。",
           "cost_one_way_bp": 15, "results": result}
    Path("experiments").mkdir(exist_ok=True)
    pd.concat(oofs.values()).to_csv("experiments/exp3_oof.csv", index=False)
    Path("experiments/exp3_result.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print("saved experiments/exp3_result.json, experiments/exp3_oof.csv")


if __name__ == "__main__":
    main()
