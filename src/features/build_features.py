"""特徴量の土台: MATIC/POL日次価格の接続系列を作る。

- 現物日次: MATICUSDT (〜2024-09) + POLUSDT (2024-09-13〜) を接続し、
  接続点に migration_break ダミーを付ける。2024-09-10〜12 の空白は補間しない。
- 付加: log return, 実現ボラの代理 (日次 |return| ベース), taker buy比。
- オンチェーン日次 (DefiLlama) は公表ラグを考慮し **1日遅らせて** 結合する。

使い方: python -m src.features.build_features
入力: data/raw/{MATICUSDT,POLUSDT}_1d.parquet, data/raw/defillama_polygon_daily.parquet (任意)
出力: data/processed/pol_daily.parquet
"""
from pathlib import Path
import numpy as np
import pandas as pd


def load_spliced():
    frames = []
    for sym in ["MATICUSDT", "POLUSDT"]:
        p = Path(f"data/raw/{sym}_1d.parquet")
        if not p.exists():
            print(f"WARNING: {p} not found, skipped")
            continue
        df = pd.read_parquet(p)
        df["symbol"] = sym
        frames.append(df)
    if not frames:
        raise RuntimeError("no daily price data; run fetch_ohlcv first")
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["timestamp_ms"], unit="ms", utc=True).dt.normalize()
    out = out.sort_values("date").drop_duplicates("date", keep="last")
    out["migration_break"] = (out["symbol"] == "POLUSDT") & (
        out["date"] == out.loc[out["symbol"] == "POLUSDT", "date"].min())
    return out.reset_index(drop=True)


def main():
    df = load_spliced()
    df["log_return"] = np.log(df["close"] / df["close"].shift(1))
    df["rv_proxy"] = df["log_return"].abs()
    df["taker_buy_ratio"] = df["taker_buy_volume"] / df["volume"].replace(0, np.nan)
    oc = Path("data/raw/defillama_polygon_daily.parquet")
    if oc.exists():
        on = pd.read_parquet(oc)
        on["date"] = pd.to_datetime(on["date"], utc=True).dt.normalize() + pd.Timedelta(days=1)  # 公表ラグ
        df = df.merge(on, on="date", how="left")
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    df.to_parquet("data/processed/pol_daily.parquet", compression="zstd", index=False)
    print(f"saved data/processed/pol_daily.parquet rows={len(df)} "
          f"{df.date.min().date()} .. {df.date.max().date()}")


if __name__ == "__main__":
    main()
