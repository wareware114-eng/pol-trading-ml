"""デリバティブ取得 (Binance Vision USD-M futures).

- metrics (daily zip, 5分粒度): OI, OI value, top trader LS比 (口座/ポジション),
  全口座 LS比, taker buy/sell比。MATICUSDT は 2024-09-03 まで、POLUSDT は
  2024-09-13 から。2024-09-04〜12 は移行に伴う欠落として扱う。
- fundingRate (monthly zip): 8時間ごとの資金調達率。

使い方:
  python -m src.data.fetch_derivatives --since 2022-01-01
出力: data/processed/pol_derivatives_5m.parquet (metrics連結, symbol列付き),
      data/raw/<SYMBOL>_funding.parquet
"""
import argparse, io, zipfile
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import requests

BASE = "https://data.binance.vision/data/futures/um"
SYMBOLS = ["MATICUSDT", "POLUSDT"]


def _get_csv(url):
    r = requests.get(url, timeout=60)
    if r.status_code != 200:
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = z.read(z.namelist()[0])
    return pd.read_csv(io.BytesIO(raw))


def fetch_metrics(symbol: str, since: str, cache_dir="data/cache/binance_vision_deriv") -> pd.DataFrame:
    start, today = date.fromisoformat(since), date.today()
    base = Path(cache_dir) / f"{symbol}_metrics"
    frames, d = [], start
    while d < today:
        cp = base / f"{d.isoformat()}.parquet"
        if cp.exists():
            frames.append(pd.read_parquet(cp))
        else:
            url = f"{BASE}/daily/metrics/{symbol}/{symbol}-metrics-{d.isoformat()}.zip"
            df = _get_csv(url)
            # 移行後のスタブ等、実質空のファイルは採用しない
            if df is not None and len(df) >= 100:
                df["symbol"] = symbol
                base.mkdir(parents=True, exist_ok=True)
                df.to_parquet(cp, compression="zstd", index=False)
                frames.append(df)
        d += timedelta(days=1)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    print(f"[{symbol} metrics] rows={len(out)}")
    return out


def fetch_funding(symbol: str, since: str) -> pd.DataFrame:
    start, today = date.fromisoformat(since), date.today()
    frames, y, m = [], start.year, start.month
    while (y, m) <= (today.year, today.month):
        url = f"{BASE}/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{y:04d}-{m:02d}.zip"
        df = _get_csv(url)
        if df is not None and len(df):
            frames.append(df)
        m, y = (m + 1, y) if m < 12 else (1, y + 1)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["symbol"] = symbol
    print(f"[{symbol} funding] rows={len(out)}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2022-01-01")
    a = ap.parse_args()
    Path("data/raw").mkdir(parents=True, exist_ok=True)
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    metrics = []
    for s in SYMBOLS:
        m = fetch_metrics(s, a.since)
        if len(m):
            metrics.append(m)
        f = fetch_funding(s, a.since)
        if len(f):
            f.to_parquet(f"data/raw/{s}_funding.parquet", compression="zstd", index=False)
    if metrics:
        out = pd.concat(metrics, ignore_index=True)
        out.to_parquet("data/processed/pol_derivatives_5m.parquet", compression="zstd", index=False)
        print(f"saved data/processed/pol_derivatives_5m.parquet rows={len(out)}")
    else:
        print("WARNING: no metrics data fetched")


if __name__ == "__main__":
    main()
