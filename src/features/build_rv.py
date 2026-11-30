"""1h足から日次RV (実現分散) とセミバリアンスを構築する。

ETHプロジェクトでHARが勝ったときのRVは1h足リターンから計算したもので、
日次二乗リターンの代理とは別物。ここでは同じ定義で作り直す:
  RV日次 = Σ (1h log return)^2
  RS+    = Σ (1h log return)^2 [return > 0]   (上げ時間の分散)
  RS-    = Σ (1h log return)^2 [return < 0]   (下げ時間の分散)
移行ギャップ等で本数が不足する日は n_hours で明示し、20本未満の日はRVを欠損とする。

使い方: python -m src.features.build_rv
入力: data/raw/{MATICUSDT,POLUSDT}_1h.parquet
出力: data/processed/pol_rv_daily.parquet
"""
from pathlib import Path
import numpy as np
import pandas as pd


def main():
    frames = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        p = Path(f"data/raw/{sym}_1h.parquet")
        if not p.exists():
            print(f"WARNING: {p} not found, skipped")
            continue
        df = pd.read_parquet(p)
        df["symbol"] = sym
        frames.append(df)
    if not frames:
        raise RuntimeError("no 1h data; run fetch_ohlcv --timeframe 1h first")
    h = pd.concat(frames, ignore_index=True)
    h["ts"] = pd.to_datetime(h["timestamp_ms"], unit="ms", utc=True)
    h = h.sort_values("ts").drop_duplicates("ts", keep="last")
    h["log_return"] = np.log(h["close"] / h["close"].shift(1))
    h["date"] = h["ts"].dt.normalize()
    h["sq"] = h["log_return"] ** 2
    h["sq_pos"] = np.where(h["log_return"] > 0, h["sq"], 0.0)
    h["sq_neg"] = np.where(h["log_return"] < 0, h["sq"], 0.0)
    daily = h.groupby("date").agg(rv=("sq", "sum"), rs_pos=("sq_pos", "sum"),
                                  rs_neg=("sq_neg", "sum"), n_hours=("sq", "count")).reset_index()
    daily.loc[daily["n_hours"] < 20, ["rv", "rs_pos", "rs_neg"]] = np.nan
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    daily.to_parquet("data/processed/pol_rv_daily.parquet", compression="zstd", index=False)
    ok = daily["rv"].notna().sum()
    print(f"saved data/processed/pol_rv_daily.parquet rows={len(daily)} valid_rv={ok} "
          f"{daily.date.min().date()} .. {daily.date.max().date()}")


if __name__ == "__main__":
    main()
