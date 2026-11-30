"""Exp.2 アブレーション (実験計画書・事前登録済み)。

タスク: 日次で翌日POL logリターンを LightGBM 回帰で予測し、符号でロング/ショート。
全段で同一 Walk-Forward (拡張窓・月次再推定)、同一コスト (片道15bp×|Δpos|)。
特徴量グループを段階的に追加する:
  S1 POLのみ / S2 +市場(BTC/ETH) / S3 +テクニカル / S4 +デリバティブ / S5 +オンチェーン(=全統合)
※計画書の (6)マクロ は無料中核パイプライン (Vision+DefiLlama) に無いため本実装では省略し、
  その旨を結果JSONに明記する。

採用基準 (計画書): 追加段でホールドアウト (2025-01〜) の net Sharpe が +0.10 以上改善し、
かつホールドアウト前後半とも悪化しないこと。ICのみの改善では採用しない。

使い方: python -m src.evaluation.exp2_ablation
入力: data/processed/pol_daily.parquet, data/processed/pol_rv_daily.parquet,
      data/processed/pol_derivatives_5m.parquet, data/raw/{BTCUSDT,ETHUSDT}_1d.parquet,
      data/raw/{MATICUSDT,POLUSDT}_funding.parquet
出力: experiments/exp2_result.json, experiments/exp2_oof.csv
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb

COST = 0.0015
HOLDOUT_START = "2025-01-01"
TEST_START = "2023-01-01"
PARAMS = dict(objective="regression", n_estimators=300, learning_rate=0.03,
              num_leaves=15, min_child_samples=40, subsample=0.8,
              colsample_bytree=0.8, reg_lambda=1.0, random_state=42, verbose=-1)


def sharpe(x):
    x = np.asarray(x, float)
    return float(x.mean() / x.std(ddof=1) * np.sqrt(365)) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def build_frame():
    D = pd.read_parquet("data/processed/pol_daily.parquet")
    D["date"] = pd.to_datetime(D["date"], utc=True)
    D = D.sort_values("date").reset_index(drop=True)
    c = D["close"]
    F = pd.DataFrame({"date": D["date"]})
    F["y"] = D["log_return"].shift(-1)

    # --- S1: POL自身 ---
    F["ret_1d"] = D["log_return"]
    for k in [2, 3, 5, 10]:
        F[f"ret_{k}d"] = D["log_return"].rolling(k).sum()
    F["vol_chg"] = np.log(D["volume"] / D["volume"].shift(1)).replace([np.inf, -np.inf], np.nan)
    F["taker_buy_ratio"] = D["taker_buy_ratio"]
    F["migration_break"] = D["migration_break"]
    rv = pd.read_parquet("data/processed/pol_rv_daily.parquet")
    rv["date"] = pd.to_datetime(rv["date"], utc=True)
    rv = rv.set_index("date")["rv"]
    F = F.set_index("date")
    rvv = rv.reindex(F.index)
    F["log_rv1"] = np.log(rvv)
    F["log_rv5"] = np.log(rvv.rolling(5).mean())
    F["log_rv22"] = np.log(rvv.rolling(22).mean())
    F = F.reset_index()

    # --- S2: 市場 (BTC/ETH) ---
    for sym, nm in [("BTCUSDT", "btc"), ("ETHUSDT", "eth")]:
        b = pd.read_parquet(f"data/raw/{sym}_1d.parquet")
        b["date"] = pd.to_datetime(b["timestamp_ms"], unit="ms", utc=True).dt.normalize()
        b = b.set_index("date")["close"].sort_index()
        br = np.log(b / b.shift(1))
        F[f"{nm}_ret_1d"] = F["date"].map(br)
        F[f"{nm}_ret_5d"] = F["date"].map(br.rolling(5).sum())
    F["rel_5d"] = F["ret_5d"] - F["btc_ret_5d"]

    # --- S3: テクニカル ---
    ema12, ema26 = c.ewm(span=12).mean(), c.ewm(span=26).mean()
    F["macd_norm"] = (ema12 - ema26) / c
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    F["rsi14"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    ma20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    F["boll_pos"] = (c - ma20) / (2 * sd20)
    for w in [7, 25, 99]:
        F[f"ma_dev_{w}"] = c / c.rolling(w).mean() - 1
    tr = pd.concat([D["high"] - D["low"], (D["high"] - c.shift()).abs(),
                    (D["low"] - c.shift()).abs()], axis=1).max(axis=1)
    F["atr_pct"] = tr.rolling(14).mean() / c

    # --- S4: デリバティブ (日次集約) ---
    met = pd.read_parquet("data/processed/pol_derivatives_5m.parquet")
    met["ts"] = pd.to_datetime(met["create_time"], utc=True)
    met["date"] = met["ts"].dt.normalize()
    g = met.groupby(["date", "symbol"]).agg(oi=("sum_open_interest", "last"),
                                            ls=("count_long_short_ratio", "mean"),
                                            taker=("sum_taker_long_short_vol_ratio", "mean")).reset_index()
    for col in ["oi", "ls", "taker"]:
        pv = g.pivot_table(index="date", columns="symbol", values=col)
        F[f"dv_{col}"] = F["date"].map(pv["MATICUSDT"].combine_first(pv["POLUSDT"]))
    F["oi_chg_1d"] = np.log(F["dv_oi"] / F["dv_oi"].shift(1))
    F["oi_chg_7d"] = np.log(F["dv_oi"] / F["dv_oi"].shift(7))
    F["ls_z90"] = (F["dv_ls"] - F["dv_ls"].rolling(90).mean()) / F["dv_ls"].rolling(90).std()
    fund = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        f = pd.read_parquet(f"data/raw/{sym}_funding.parquet")
        f["date"] = pd.to_datetime(f["calc_time"], unit="ms", utc=True).dt.normalize()
        fund.append(f.groupby("date")["last_funding_rate"].mean())
    fr = pd.concat(fund).sort_index()
    fr = fr[~fr.index.duplicated(keep="last")]
    F["funding_mean"] = F["date"].map(fr)
    F["funding_z90"] = (F["funding_mean"] - F["funding_mean"].rolling(90).mean()) / F["funding_mean"].rolling(90).std()
    F["taker"] = F["dv_taker"]
    F = F.drop(columns=["dv_oi", "dv_ls", "dv_taker"])

    # --- S5: オンチェーン (build_features で公表ラグ1日済み) ---
    for col in ["tvl", "fees_usd", "dex_volume_usd"]:
        F[f"{col}_chg1"] = np.log(D[col] / D[col].shift(1))
        F[f"{col}_chg7"] = np.log(D[col] / D[col].shift(7))
    return F


GROUPS = {
    "S1_pol": ["ret_1d", "ret_2d", "ret_3d", "ret_5d", "ret_10d", "vol_chg",
               "taker_buy_ratio", "migration_break", "log_rv1", "log_rv5", "log_rv22"],
    "S2_market": ["btc_ret_1d", "btc_ret_5d", "eth_ret_1d", "eth_ret_5d", "rel_5d"],
    "S3_technical": ["macd_norm", "rsi14", "boll_pos", "ma_dev_7", "ma_dev_25", "ma_dev_99", "atr_pct"],
    "S4_derivatives": ["oi_chg_1d", "oi_chg_7d", "ls_z90", "taker", "funding_mean", "funding_z90"],
    "S5_onchain": ["tvl_chg1", "tvl_chg7", "fees_usd_chg1", "fees_usd_chg7",
                   "dex_volume_usd_chg1", "dex_volume_usd_chg7"],
}
def walk_forward(F, cols):
    F = F.copy()
    F["ym"] = F["date"].dt.to_period("M")
    test_months = sorted(F.loc[F["date"] >= TEST_START, "ym"].unique())
    out = []
    for m in test_months:
        tr = F[(F["ym"] < m)].dropna(subset=cols + ["y"])
        te = F[F["ym"] == m].dropna(subset=cols + ["y"])
        if len(tr) < 250 or len(te) == 0:
            continue
        model = lgb.LGBMRegressor(**PARAMS)
        model.fit(tr[cols], tr["y"])
        out.append(pd.DataFrame({"date": te["date"], "y": te["y"],
                                 "pred": model.predict(te[cols])}))
    return pd.concat(out, ignore_index=True)


def evaluate(oof):
    oof = oof.sort_values("date").reset_index(drop=True)
    oof["pos"] = np.sign(oof["pred"])
    oof["turnover"] = oof["pos"].diff().abs().fillna(abs(oof["pos"].iloc[0]))
    oof["pnl"] = oof["pos"] * oof["y"] - COST * oof["turnover"]
    ho = oof[oof["date"] >= HOLDOUT_START]
    half = len(ho) // 2
    return {"n_test": len(oof), "ic_full": float(oof["pred"].corr(oof["y"], method="spearman")),
            "sharpe_full_net": sharpe(oof["pnl"]),
            "holdout": {"n": len(ho), "ic": float(ho["pred"].corr(ho["y"], method="spearman")),
                        "sharpe_net": sharpe(ho["pnl"]),
                        "sharpe_first_half": sharpe(ho["pnl"].iloc[:half]),
                        "sharpe_second_half": sharpe(ho["pnl"].iloc[half:]),
                        "total_return_net": float(np.exp(ho["pnl"].cumsum().iloc[-1]) - 1),
                        "trades": int((ho["turnover"] > 0).sum())}}


def main():
    F = build_frame()
    # taker 列: build_frame で dv_taker を落とす前に保持する
    stages, verdicts, prev = {}, {}, None
    order = list(GROUPS.keys())
    cols_so_far = []
    raw_oofs, miss_map = {}, {}
    for st in order:
        cols_so_far = cols_so_far + GROUPS[st]
        cols = [c for c in cols_so_far if c in F.columns]
        miss_map[st] = [c for c in cols_so_far if c not in F.columns]
        raw_oofs[st] = walk_forward(F, cols)
    # 段ごとに欠損日が違うと比較にならないため、全段共通の評価日に揃える
    # (例: funding月次ファイル未公開の最新月、移行ギャップ後90日のz-score空白)
    common = set(raw_oofs[order[0]]["date"])
    for st in order[1:]:
        common &= set(raw_oofs[st]["date"])
    print(f"common evaluation dates: {len(common)}")
    oofs = {}
    for st in order:
        oof = raw_oofs[st][raw_oofs[st]["date"].isin(common)].copy()
        ev = evaluate(oof)
        ev["n_features"] = int(sum(len(GROUPS[s]) for s in order[:order.index(st) + 1]))
        if miss_map[st]:
            ev["missing_features"] = miss_map[st]
        stages[st] = ev
        oofs[st] = oof.assign(stage=st)
        if prev is not None:
            d = ev["holdout"]["sharpe_net"] - prev["holdout"]["sharpe_net"]
            ok = (d >= 0.10 and ev["holdout"]["sharpe_first_half"] >= prev["holdout"]["sharpe_first_half"]
                  and ev["holdout"]["sharpe_second_half"] >= prev["holdout"]["sharpe_second_half"])
            verdicts[st] = {"delta_holdout_sharpe": float(d), "adopted": bool(ok)}
        prev = ev
        print(st, json.dumps(ev, ensure_ascii=False))
    result = {"task": "daily next-day log-return regression, sign long/short, cost 15bp one-way",
              "test_period": [TEST_START, str(F["date"].max().date())], "holdout_start": HOLDOUT_START,
              "note_macro": "計画書(6)マクロは無料中核 (Vision+DefiLlama) に無いため省略。S5が全統合に相当。",
              "stages": stages, "verdicts": verdicts}
    Path("experiments").mkdir(exist_ok=True)
    pd.concat(oofs.values()).to_csv("experiments/exp2_oof.csv", index=False)
    Path("experiments/exp2_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(verdicts, indent=2, ensure_ascii=False))
    print("saved experiments/exp2_result.json, experiments/exp2_oof.csv")


if __name__ == "__main__":
    main()
