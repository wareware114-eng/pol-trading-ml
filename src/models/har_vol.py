"""Exp.4 ボラ予測の作り直し: 1h足RVベースの log-HAR / HAR-RS。

- 予測対象: 翌日の日次RV (1h足リターンの二乗和)。
- log-HAR: log RV_{t+1} ~ log RV_t, log RV_{5d}, log RV_{22d}。拡張窓・月次再推定。
  予測には分散フロア (学習窓RVの1%分位) を掛け、ゼロ近傍での爆発を防ぐ。
- HAR-RS: 上記に当日 RS+/RS- の log を追加 (ETHで唯一改善した日内構造)。
- 比較: Naive (前日RV), EWMA(λ=0.94)。評価は QLIKE と Diebold-Mariano 検定
  (Newey-West, lag=5)。QLIKE は予測/実績ともフロア済みの値で計算する。

使い方: python -m src.models.har_vol
入力: data/processed/pol_rv_daily.parquet
出力: experiments/har_result.json, experiments/har_forecast.csv
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

FLOOR_Q = 0.01


def qlike(actual, pred):
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    return float(np.mean(a / p - np.log(a / p) - 1))


def dm_test(loss_a, loss_b, lag=5):
    """DM統計量 (a - b の損失差)。負なら a の方が良い。"""
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    d = d[np.isfinite(d)]
    n = len(d)
    mu = d.mean()
    dc = d - mu
    var = (dc @ dc) / n
    for k in range(1, lag + 1):
        var += 2 * (1 - k / (lag + 1)) * (dc[k:] @ dc[:-k]) / n
    se = np.sqrt(var / n)
    return float(mu / se) if se > 0 else 0.0


def make_features(rv: pd.DataFrame, rs: bool):
    df = rv.copy()
    df["rv1"] = df["rv"]
    df["rv5"] = df["rv"].rolling(5).mean()
    df["rv22"] = df["rv"].rolling(22).mean()
    cols = ["rv1", "rv5", "rv22"]
    if rs:
        df["rsp1"] = df["rs_pos"]
        df["rsn1"] = df["rs_neg"]
        cols += ["rsp1", "rsn1"]
    df["y"] = df["rv"].shift(-1)
    return df, cols


def walk_forward(rv: pd.DataFrame, rs: bool, start_idx=250, step=21):
    df, cols = make_features(rv, rs)
    df = df.reset_index(drop=True)
    preds = {}
    rows = []
    for i in range(start_idx, len(df), step):
        tr = df.iloc[:i].dropna()
        if len(tr) < 200:
            continue
        floor = float(tr["rv"].quantile(FLOOR_Q))
        X = np.column_stack([np.ones(len(tr))] + [np.log(tr[c].clip(lower=floor)) for c in cols])
        beta, *_ = np.linalg.lstsq(X, np.log(tr["y"].clip(lower=floor)), rcond=None)
        te = df.iloc[i:i + step]
        for j, row in te.iterrows():
            if not np.isfinite(row["y"]):
                continue
            x = np.array([1.0] + [np.log(max(row[c], floor)) if np.isfinite(row[c]) else np.nan for c in cols])
            if not np.isfinite(x).all():
                continue
            pred = float(np.exp(x @ beta))
            rows.append({"date": row["date"], "actual": float(row["y"]),
                         "pred": max(pred, floor)})
    return pd.DataFrame(rows)


def main():
    rv = pd.read_parquet("data/processed/pol_rv_daily.parquet")
    rv["date"] = pd.to_datetime(rv["date"], utc=True)
    rv = rv.sort_values("date").reset_index(drop=True)
    floor_global = float(rv["rv"].quantile(FLOOR_Q))

    har = walk_forward(rv, rs=False).rename(columns={"pred": "pred_har"})
    harrs = walk_forward(rv, rs=True).rename(columns={"pred": "pred_harrs"})
    out = har.merge(harrs[["date", "pred_harrs"]], on="date", how="inner")

    idx = rv.set_index("date")["rv"]
    out["pred_naive"] = out["date"].map(idx).clip(lower=floor_global)
    ewma = rv.set_index("date")["rv"].ewm(alpha=1 - 0.94, adjust=False).mean().shift(0)
    out["pred_ewma"] = out["date"].map(ewma).clip(lower=floor_global)
    out["actual"] = out["actual"].clip(lower=floor_global)

    def loss(p):
        return out["actual"] / p - np.log(out["actual"] / p) - 1

    result = {"n": len(out),
              "period": [str(out.date.min().date()), str(out.date.max().date())],
              "qlike": {k: qlike(out["actual"], out[f"pred_{k}"])
                        for k in ["har", "harrs", "naive", "ewma"]},
              "dm": {"har_vs_naive": dm_test(loss(out["pred_har"]), loss(out["pred_naive"])),
                     "har_vs_ewma": dm_test(loss(out["pred_har"]), loss(out["pred_ewma"])),
                     "harrs_vs_har": dm_test(loss(out["pred_harrs"]), loss(out["pred_har"]))}}
    half = len(out) // 2
    for name, sub in [("first_half", out.iloc[:half]), ("second_half", out.iloc[half:])]:
        result[f"qlike_{name}"] = {k: qlike(sub["actual"], sub[f"pred_{k}"])
                                   for k in ["har", "harrs", "naive", "ewma"]}
    Path("experiments").mkdir(exist_ok=True)
    out.to_csv("experiments/har_forecast.csv", index=False)
    Path("experiments/har_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("saved experiments/har_result.json, experiments/har_forecast.csv")


if __name__ == "__main__":
    main()
