"""Polygon固有仮説の検証 (ユーザー指示, 2026-11-30)。

仮説 (Polygon固有の需要・供給構造に基づく):
  P1 Polymarket需要: Polygon最大のアプリである予測市場Polymarketの担保残高 (TVL)
     の増加は、エコシステム需要の先行指標になる。
  P2 ステーブル流入: Polygon上のステーブルコイン供給の増加は、決済・購買力の
     純流入としてPOL需要に先行する。
  P3 手数料バーン圧力: チェーン手数料 (EIP-1559でベースフィーがバーン) が
     POLの新規排出 (年2%) に対して大きい日は、実質的な供給収縮圧力になる。
     fee_cover = 直近7日手数料 / 直近7日の排出額(USD概算) で測る。
※ブリッジ純流入はDefiLlama Bridges APIの有料化で無料取得不可のため除外 (実測済み)。

検証は2段:
  (a) 先行スキャン: 各変数 (公表ラグ1日を適用) × POL将来 1/3/7日リターン、
      Pearson/Spearman、Bonferroni補正、前後半の符号一致 (Exp.1と同一方式)。
  (b) 増分テスト: Exp.2で最良だった S4 構成に Polygon固有グループを追加し、
      同一Walk-Forward・共通評価日で比較。採用基準はExp.2と同一
      (ホールドアウトnet Sharpe +0.10以上、前後半とも悪化しない)。
      ※ホールドアウトの再利用はこれで2回目であり、判定は保守的に解釈する。

使い方: python -m src.evaluation.exp_polygon
入力: data/processed/pol_daily.parquet, data/raw/polygon_specific_daily.parquet,
      および exp2_ablation.build_frame() の入力一式
出力: experiments/exp_polygon_result.json, experiments/exp_polygon_scan.csv
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

from src.evaluation.exp2_ablation import build_frame, walk_forward, evaluate, GROUPS

SUPPLY_APPROX = 1.04e10   # POL総供給の概算 (10.4B)。排出は年2%。
EMISSION_RATE = 0.02
ALPHA = 0.05
PG_FEATURES = ["pm_chg1", "pm_chg7", "pm_share", "sc_chg1", "sc_chg7", "fee_yield", "fee_cover7"]


def r_crit(n, n_tests):
    if n < 10:
        return np.nan
    a = ALPHA / max(n_tests, 1)
    t = stats.t.ppf(1 - a / 2, n - 2)
    return float(t / np.sqrt(n - 2 + t ** 2))


def build_pg_frame():
    D = pd.read_parquet("data/processed/pol_daily.parquet")
    D["date"] = pd.to_datetime(D["date"], utc=True)
    D = D.sort_values("date").reset_index(drop=True)
    pg = pd.read_parquet("data/raw/polygon_specific_daily.parquet")
    pg["date"] = pd.to_datetime(pg["date"], utc=True)
    F = D[["date", "close", "log_return", "tvl", "fees_usd"]].merge(pg, on="date", how="left")
    F[["pm_tvl", "sc_supply"]] = F[["pm_tvl", "sc_supply"]].ffill()
    # Polygon固有変数 (原系列)
    F["pm_chg1"] = np.log(F["pm_tvl"] / F["pm_tvl"].shift(1))
    F["pm_chg7"] = np.log(F["pm_tvl"] / F["pm_tvl"].shift(7))
    F["pm_share"] = F["pm_tvl"] / F["tvl"]
    F["sc_chg1"] = np.log(F["sc_supply"] / F["sc_supply"].shift(1))
    F["sc_chg7"] = np.log(F["sc_supply"] / F["sc_supply"].shift(7))
    mcap = F["close"] * SUPPLY_APPROX
    F["fee_yield"] = F["fees_usd"] / mcap
    emission_usd_day = mcap * EMISSION_RATE / 365
    F["fee_cover7"] = F["fees_usd"].rolling(7).sum() / (emission_usd_day.rolling(7).sum())
    # 公表ラグ1日: 日tの特徴量として使えるのは t-1 日の値まで
    for c in PG_FEATURES:
        F[c] = F[c].shift(1)
    return F


def lead_scan(F):
    rows = []
    lags = [1, 3, 7]
    n_tests = len(PG_FEATURES) * len(lags) * 2
    lp = np.log(F["close"])
    for ind in PG_FEATURES:
        for lag in lags:
            fwd = lp.shift(-lag) - lp
            d = pd.DataFrame({"x": F[ind], "y": fwd}).replace([np.inf, -np.inf], np.nan).dropna()
            if len(d) < 100:
                continue
            half = len(d) // 2
            rec = {"indicator": ind, "lag": lag, "n": len(d),
                   "pearson": float(d["x"].corr(d["y"])),
                   "spearman": float(d["x"].corr(d["y"], method="spearman")),
                   "pearson_h1": float(d.iloc[:half]["x"].corr(d.iloc[:half]["y"])),
                   "pearson_h2": float(d.iloc[half:]["x"].corr(d.iloc[half:]["y"])),
                   "r_crit": r_crit(len(d), n_tests)}
            rec["significant"] = bool(abs(rec["pearson"]) > rec["r_crit"] or abs(rec["spearman"]) > rec["r_crit"])
            rec["sign_consistent"] = bool(np.sign(rec["pearson_h1"]) == np.sign(rec["pearson_h2"]) == np.sign(rec["pearson"]))
            rows.append(rec)
    return pd.DataFrame(rows)


def main():
    F = build_pg_frame()
    scan = lead_scan(F)
    scan_verdicts = {}
    for ind, sub in scan.groupby("indicator"):
        ok = sub[sub["significant"] & sub["sign_consistent"]]
        scan_verdicts[ind] = {"lead_found": bool(len(ok)),
                              "best_lag": int(sub.loc[sub["pearson"].abs().idxmax(), "lag"]),
                              "best_pearson": float(sub.loc[sub["pearson"].abs().idxmax(), "pearson"])}

    # (b) 増分テスト: Exp.2 の S4 構成 vs S4 + Polygon固有
    E = build_frame()
    pg = F[["date"] + PG_FEATURES]
    E = E.merge(pg, on="date", how="left")
    cols_s4 = []
    for st in ["S1_pol", "S2_market", "S3_technical", "S4_derivatives"]:
        cols_s4 += [c for c in GROUPS[st] if c in E.columns]
    oof_a = walk_forward(E, cols_s4)
    oof_b = walk_forward(E, cols_s4 + PG_FEATURES)
    common = set(oof_a["date"]) & set(oof_b["date"])
    ev_a = evaluate(oof_a[oof_a["date"].isin(common)].copy())
    ev_b = evaluate(oof_b[oof_b["date"].isin(common)].copy())
    d_sharpe = ev_b["holdout"]["sharpe_net"] - ev_a["holdout"]["sharpe_net"]
    adopted = bool(d_sharpe >= 0.10
                   and ev_b["holdout"]["sharpe_first_half"] >= ev_a["holdout"]["sharpe_first_half"]
                   and ev_b["holdout"]["sharpe_second_half"] >= ev_a["holdout"]["sharpe_second_half"])
    result = {"hypotheses": {"P1_polymarket": ["pm_chg1", "pm_chg7", "pm_share"],
                             "P2_stablecoin": ["sc_chg1", "sc_chg7"],
                             "P3_fee_burn": ["fee_yield", "fee_cover7"]},
              "scan_verdicts": scan_verdicts,
              "ablation": {"base_S4": ev_a, "S4_plus_polygon": ev_b,
                           "delta_holdout_sharpe": float(d_sharpe), "adopted": adopted},
              "note": "ホールドアウト再利用2回目。判定は保守的に解釈すること。"}
    Path("experiments").mkdir(exist_ok=True)
    scan.to_csv("experiments/exp_polygon_scan.csv", index=False)
    Path("experiments/exp_polygon_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("saved experiments/exp_polygon_result.json, experiments/exp_polygon_scan.csv")


if __name__ == "__main__":
    main()
