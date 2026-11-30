"""Exp.0 ベースライン (docs/EXPERIMENT_PLAN.md): 以後の全MLの最低ラインを固定する。

1. TSMOM (日次, ロング/フラット): 過去N日 log return がプラスならロング。
   判定は週次 (月曜アンカー), 保持7日。コストは片道15bpをポジション変化時に控除。
   ルックバック 7/14/28 を併記し、事後選択をしない。
2. log-HAR ボラ予測: 翌日分散を RV(当日/5日/22日) の線形回帰で予測 (拡張窓, 月次再推定)。
   評価は QLIKE, 比較は Naive (前日RV) 。
出力: experiments/baseline_result.json, experiments/baseline_tsmom.csv
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

COST = 0.0015  # 片道15bp


def tsmom(daily: pd.DataFrame, lookback: int) -> pd.Series:
    sig = np.log(daily["close"] / daily["close"].shift(lookback))
    weekly = (daily["date"].dt.day_of_week == 0)  # 月曜判定
    pos = (sig > 0).where(weekly).ffill().fillna(0.0).astype(float)
    ret = daily["close"].pct_change().fillna(0.0)
    pnl = pos.shift(1).fillna(0.0) * ret
    turnover = pos.diff().abs().fillna(0.0)
    pnl_net = pnl - turnover * COST
    return pnl_net


def sharpe(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std() * np.sqrt(365)) if x.std() > 0 else 0.0


def main():
    df = pd.read_parquet("data/processed/pol_daily.parquet")
    df["date"] = pd.to_datetime(df["date"], utc=True)
    result = {"rows": len(df), "period": [str(df.date.min().date()), str(df.date.max().date())]}
    rows = []
    for lb in [7, 14, 28]:
        pnl = tsmom(df, lb)
        half = len(pnl) // 2
        entry = {"lookback": lb, "sharpe_net": sharpe(pnl),
                 "total_return_net": float((1 + pnl).prod() - 1),
                 "max_drawdown": float(((1 + pnl).cumprod() / (1 + pnl).cumprod().cummax() - 1).min()),
                 "sharpe_first_half": sharpe(pnl.iloc[:half]),
                 "sharpe_second_half": sharpe(pnl.iloc[half:])}
        rows.append(entry)
        print(entry)
    bh = df["close"].pct_change().fillna(0.0)
    result["buy_and_hold"] = {"sharpe": sharpe(bh),
                              "total_return": float(df["close"].iloc[-1] / df["close"].iloc[0] - 1)}
    result["tsmom"] = rows

    # log-HAR (簡易): RVは日次二乗リターンで代用 (1h RVは今後拡張)
    rv = (df["log_return"] ** 2).replace(0, np.nan)
    feats = pd.DataFrame({"rv1": rv, "rv5": rv.rolling(5).mean(), "rv22": rv.rolling(22).mean(),
                          "y": rv.shift(-1)}).dropna()
    preds, actual = [], []
    for i in range(250, len(feats), 21):  # 月次再推定, 拡張窓
        tr = feats.iloc[:i]
        X = np.column_stack([np.ones(len(tr)), np.log(tr[["rv1", "rv5", "rv22"]])])
        beta, *_ = np.linalg.lstsq(X, np.log(tr["y"]), rcond=None)
        te = feats.iloc[i:i + 21]
        Xt = np.column_stack([np.ones(len(te)), np.log(te[["rv1", "rv5", "rv22"]])])
        preds.extend(np.exp(Xt @ beta))
        actual.extend(te["y"].values)
    if preds:
        p, a = np.array(preds), np.array(actual)
        qlike = float(np.mean(a / p - np.log(a / p) - 1))
        pn = a[:-1]  # naive: 前日RV
        qlike_naive = float(np.mean(a[1:] / pn - np.log(a[1:] / pn) - 1))
        result["log_har"] = {"qlike": qlike, "qlike_naive": qlike_naive, "n": len(p)}
        print(result["log_har"])
    Path("experiments").mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv("experiments/baseline_tsmom.csv", index=False)
    Path("experiments/baseline_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print("saved experiments/baseline_result.json")


if __name__ == "__main__":
    main()
