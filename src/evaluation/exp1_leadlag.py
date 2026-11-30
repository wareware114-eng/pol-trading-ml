"""Exp.1 先行性の統計検証 (実験計画書・事前登録済み)。

Part A (時間足): 市場 (BTC/ETH 1hリターン) とデリバティブ (OI変化率, funding,
  全口座LS比, taker比) が POL の将来リターンを先行するか。
  ラグ 1/2/4/8/12/24/48/72h × Pearson/Spearman。対照として POL 自身の自己相関も測る。
Part B (日次): オンチェーン (DefiLlama: TVL/手数料/DEX出来高/ステーブル供給の変化率)
  × POL 将来 1/3/7日リターン。
Granger: BTC/ETH (時間足, p=6/24), デリバティブ主要変数 (時間足), オンチェーン (日次, p=3/7)。
  ※予測上の先行性であり経済的因果ではない。

多重比較: 全検定数で Bonferroni 補正した |r| 臨界値を併記する。
棄却基準 (計画書): 補正後に有意なラグが残らず、かつ前後半で符号が一致しない指標は
「先行なし」として特徴量グループから外す。

使い方: python -m src.evaluation.exp1_leadlag
入力: data/raw/{MATICUSDT,POLUSDT,BTCUSDT,ETHUSDT}_1h.parquet,
      data/processed/pol_derivatives_5m.parquet, data/raw/{MATICUSDT,POLUSDT}_funding.parquet,
      data/processed/pol_daily.parquet
出力: experiments/exp1_leadlag.csv, experiments/exp1_granger.csv, experiments/exp1_result.json
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

LAGS_H = [1, 2, 4, 8, 12, 24, 48, 72]
ALPHA = 0.05


def load_hourly_close(sym):
    df = pd.read_parquet(f"data/raw/{sym}_1h.parquet")
    df["ts"] = pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True)
    return df.set_index("ts")["close"].sort_index()


def spliced_pol_close():
    frames = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        s = load_hourly_close(sym)
        frames.append(s)
    out = pd.concat(frames)
    return out[~out.index.duplicated(keep="last")].sort_index()


def r_crit(n, n_tests):
    if n < 10:
        return np.nan
    a = ALPHA / max(n_tests, 1)
    t = stats.t.ppf(1 - a / 2, n - 2)
    return float(t / np.sqrt(n - 2 + t ** 2))


def scan(frame: pd.DataFrame, target_col: str, indicators: list, lags: list, n_tests: int):
    """frame: 指標と (時刻tの) 対象系列。将来リターンは target の累積で作る。"""
    rows = []
    logp = np.log(frame[target_col])
    for ind in indicators:
        x = frame[ind]
        for lag in lags:
            fwd = (logp.shift(-lag) - logp)
            d = pd.DataFrame({"x": x, "y": fwd}).replace([np.inf, -np.inf], np.nan).dropna()
            if len(d) < 100:
                continue
            half = len(d) // 2
            rec = {"indicator": ind, "lag": lag, "n": len(d)}
            for name, sub in [("full", d), ("h1", d.iloc[:half]), ("h2", d.iloc[half:])]:
                rec[f"pearson_{name}"] = float(sub["x"].corr(sub["y"], method="pearson"))
                rec[f"spearman_{name}"] = float(sub["x"].corr(sub["y"], method="spearman"))
            rec["r_crit_bonferroni"] = r_crit(len(d), n_tests)
            rec["significant"] = bool(abs(rec["pearson_full"]) > rec["r_crit_bonferroni"]
                                       or abs(rec["spearman_full"]) > rec["r_crit_bonferroni"])
            # 重なり窓は有意性を過大評価するため、非重複サンプルでも確認する
            dn = d.iloc[::lag] if lag > 1 else d
            rec["n_nonoverlap"] = len(dn)
            rec["pearson_nonoverlap"] = float(dn["x"].corr(dn["y"], method="pearson")) if len(dn) > 10 else np.nan
            rec["r_crit_nonoverlap"] = r_crit(len(dn), n_tests)
            rec["sig_nonoverlap"] = bool(np.isfinite(rec["pearson_nonoverlap"])
                                         and abs(rec["pearson_nonoverlap"]) > rec["r_crit_nonoverlap"])
            rec["sign_consistent"] = bool(np.sign(rec["pearson_h1"]) == np.sign(rec["pearson_h2"])
                                           and np.sign(rec["pearson_full"]) == np.sign(rec["pearson_h1"]))
            rows.append(rec)
    return pd.DataFrame(rows)


def granger_f(y: np.ndarray, x: np.ndarray, p: int):
    """y_t ~ y lags + x lags の制限なし/制限あり OLS の F 検定 (x の係数=0)。"""
    n = len(y) - p
    if n < 10 * (2 * p + 1):
        return np.nan, np.nan
    Y = y[p:]
    cols_r = [np.ones(n)] + [y[p - k - 1: len(y) - k - 1] for k in range(p)]
    cols_u = cols_r + [x[p - k - 1: len(x) - k - 1] for k in range(p)]
    Xr = np.column_stack(cols_r); Xu = np.column_stack(cols_u)
    br, *_ = np.linalg.lstsq(Xr, Y, rcond=None); bu, *_ = np.linalg.lstsq(Xu, Y, rcond=None)
    rss_r = float(np.sum((Y - Xr @ br) ** 2)); rss_u = float(np.sum((Y - Xu @ bu) ** 2))
    df1, df2 = p, n - (2 * p + 1)
    if rss_u <= 0 or df2 <= 0:
        return np.nan, np.nan
    F = ((rss_r - rss_u) / df1) / (rss_u / df2)
    return float(F), float(1 - stats.f.cdf(F, df1, df2))


def main():
    # ---------- Part A: hourly ----------
    pol = spliced_pol_close()
    idx = pol.index
    H = pd.DataFrame({"pol_close": pol})
    for sym, name in [("BTCUSDT", "btc"), ("ETHUSDT", "eth")]:
        H[f"{name}_close"] = load_hourly_close(sym).reindex(idx)
    for c in ["pol", "btc", "eth"]:
        H[f"{c}_ret"] = np.log(H[f"{c}_close"] / H[f"{c}_close"].shift(1))

    met = pd.read_parquet("data/processed/pol_derivatives_5m.parquet")
    met["ts"] = pd.to_datetime(met["create_time"], utc=True)
    met = met.sort_values("ts")
    hourly = met.set_index("ts").groupby([pd.Grouper(freq="1h"), "symbol"]).agg(
        oi=("sum_open_interest", "last"), ls=("count_long_short_ratio", "mean"),
        taker=("sum_taker_long_short_vol_ratio", "mean")).reset_index()
    piv = hourly.pivot_table(index="ts", columns="symbol")
    oi = piv[("oi", "MATICUSDT")].combine_first(piv[("oi", "POLUSDT")])
    ls = piv[("ls", "MATICUSDT")].combine_first(piv[("ls", "POLUSDT")])
    taker = piv[("taker", "MATICUSDT")].combine_first(piv[("taker", "POLUSDT")])
    oi_s = oi.reindex(idx).where(lambda s: s > 0)
    H["oi_chg"] = np.log(oi_s / oi_s.shift(1))
    H["ls_ratio"] = ls.reindex(idx)
    H["taker_ratio"] = taker.reindex(idx)

    fund = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        f = pd.read_parquet(f"data/raw/{sym}_funding.parquet")
        f["ts"] = pd.to_datetime(f["calc_time"], unit="ms", utc=True)
        fund.append(f.set_index("ts")["last_funding_rate"])
    fr = pd.concat(fund).sort_index()
    fr = fr[~fr.index.duplicated(keep="last")]
    H["funding"] = fr.reindex(idx.union(fr.index)).ffill().reindex(idx)

    ind_h = ["btc_ret", "eth_ret", "oi_chg", "funding", "ls_ratio", "taker_ratio", "pol_ret"]
    n_tests_h = len(ind_h) * len(LAGS_H) * 2
    scan_h = scan(H, "pol_close", ind_h, LAGS_H, n_tests_h)
    scan_h["part"] = "hourly"

    # ---------- Part B: daily on-chain ----------
    D = pd.read_parquet("data/processed/pol_daily.parquet")
    D["date"] = pd.to_datetime(D["date"], utc=True)
    D = D.set_index("date").sort_index()
    oc = [c for c in ["tvl", "fees_usd", "dex_volume_usd"] if c in D.columns]
    for c in oc:
        D[c + "_chg"] = np.log(D[c] / D[c].shift(1))
    ind_d = [c + "_chg" for c in oc]
    lags_d = [1, 3, 7]
    n_tests_d = len(ind_d) * len(lags_d) * 2
    scan_d = scan(D.reset_index().rename(columns={"date": "ts"}).set_index("ts")
                  .rename(columns={"close": "pol_close"}), "pol_close", ind_d, lags_d, n_tests_d)
    scan_d["part"] = "daily_onchain"

    all_scan = pd.concat([scan_h, scan_d], ignore_index=True)

    # ---------- Granger ----------
    grows = []
    pol_ret = H["pol_ret"]
    for name, x, ps in [("btc_ret", H["btc_ret"], [6, 24]), ("eth_ret", H["eth_ret"], [6, 24]),
                        ("oi_chg", H["oi_chg"], [6, 24]), ("funding", H["funding"], [6, 24]),
                        ("ls_ratio", H["ls_ratio"].diff(), [6, 24]),
                        ("taker_ratio", H["taker_ratio"].diff(), [6, 24])]:
        d = pd.DataFrame({"y": pol_ret, "x": x}).replace([np.inf, -np.inf], np.nan).dropna()
        for p in ps:
            F, pv = granger_f(d["y"].values, d["x"].values, p)
            grows.append({"variable": name, "lag_order": p, "n": len(d), "F": F, "p_value": pv})
    Dd = D.copy()
    Dd["pol_ret_d"] = np.log(Dd["close"] / Dd["close"].shift(1))
    for c in ind_d:
        d = pd.DataFrame({"y": Dd["pol_ret_d"], "x": Dd[c]}).replace([np.inf, -np.inf], np.nan).dropna()
        for p in [3, 7]:
            F, pv = granger_f(d["y"].values, d["x"].values, p)
            grows.append({"variable": c, "lag_order": p, "n": len(d), "F": F, "p_value": pv})
    gr = pd.DataFrame(grows)
    gr["p_bonferroni"] = (gr["p_value"] * len(gr)).clip(upper=1.0)
    gr["significant"] = gr["p_bonferroni"] < ALPHA

    # ---------- verdict per indicator ----------
    verdicts = {}
    for ind, sub in all_scan.groupby("indicator"):
        sig = sub[sub["significant"] & sub["sign_consistent"] & sub["sig_nonoverlap"]]
        best = sub.reindex(sub["pearson_full"].abs().sort_values(ascending=False).index).iloc[0]
        verdicts[ind] = {"lead_found": bool(len(sig)),
                         "best_lag": int(best["lag"]), "best_pearson": float(best["pearson_full"]),
                         "best_significant": bool(best["significant"]),
                         "best_sign_consistent": bool(best["sign_consistent"])}
    result = {"verdicts": verdicts,
              "granger_significant": gr[gr["significant"]][["variable", "lag_order", "p_value", "p_bonferroni"]]
              .to_dict("records") if len(gr) else [],
              "n_tests": {"hourly_scan": n_tests_h, "daily_scan": n_tests_d, "granger": len(gr)}}
    Path("experiments").mkdir(exist_ok=True)
    all_scan.to_csv("experiments/exp1_leadlag.csv", index=False)
    gr.to_csv("experiments/exp1_granger.csv", index=False)
    Path("experiments/exp1_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("saved experiments/exp1_leadlag.csv, exp1_granger.csv, exp1_result.json")


if __name__ == "__main__":
    main()
