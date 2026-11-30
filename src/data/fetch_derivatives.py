"""デリバティブ取得 (Binance Vision USD-M futures).

- metrics (daily zip, 5分粒度): OI, OI value, top trader LS比 (口座/ポジション),
  全口座 LS比, taker buy/sell比。MATICUSDT は 2024-09-03 まで、POLUSDT は
  2024-09-13 から。2024-09-04〜12 は移行に伴う欠落として扱う。
- fundingRate (monthly zip): 8時間ごとの資金調達率。

堅牢化 (2026-11-30): 日次zipは2銘柄で約3,500ファイルに及ぶため、
並列取得 (8 workers) + リトライ (指数バックオフ5回) + 失敗日のスキップ継続
を実装。途中失敗してもキャッシュ済みの日は再取得しないので、再実行で再開できる。

使い方:
  python -m src.data.fetch_derivatives --since 2022-01-01
出力: data/processed/pol_derivatives_5m.parquet (metrics連結, symbol列付き),
      data/raw/<SYMBOL>_funding.parquet
"""
import argparse, io, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import requests

BASE = "https://data.binance.vision/data/futures/um"
SYMBOLS = ["MATICUSDT", "POLUSDT"]
_session = requests.Session()


def _get_csv(url, retries=5):
    """接続リセット等の一時エラーは指数バックオフで再試行する。
    最終的に失敗したら None を返し、呼び出し側でスキップ継続する。"""
    for attempt in range(retries):
        try:
            r = _session.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                raw = z.read(z.namelist()[0])
            return pd.read_csv(io.BytesIO(raw))
        except Exception as e:
            if attempt == retries - 1:
                print(f"  FAILED after {retries} tries: {url} ({type(e).__name__})")
                return None
            time.sleep(min(2 ** attempt * 2, 30))
    return None


def _fetch_one_day(args):
    symbol, d, base = args
    cp = base / f"{d.isoformat()}.parquet"
    if cp.exists():
        return ("cache", pd.read_parquet(cp))
    url = f"{BASE}/daily/metrics/{symbol}/{symbol}-metrics-{d.isoformat()}.zip"
    df = _get_csv(url)
    # 移行後のスタブ等、実質空のファイルは採用しない
    if df is not None and len(df) >= 100:
        df["symbol"] = symbol
        base.mkdir(parents=True, exist_ok=True)
        df.to_parquet(cp, compression="zstd", index=False)
        return ("download", df)
    return ("missing", None)


def fetch_metrics(symbol: str, since: str, cache_dir="data/cache/binance_vision_deriv",
                  workers: int = 8) -> pd.DataFrame:
    start, today = date.fromisoformat(since), date.today()
    base = Path(cache_dir) / f"{symbol}_metrics"
    days = []
    d = start
    while d < today:
        days.append(d)
        d += timedelta(days=1)
    stats = {"cache": 0, "download": 0, "missing": 0}
    frames = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (kind, df) in enumerate(ex.map(_fetch_one_day, [(symbol, d, base) for d in days])):
            stats[kind] += 1
            if df is not None:
                frames.append(df)
            if (i + 1) % 500 == 0:
                print(f"[{symbol} metrics] {i + 1}/{len(days)} days, stats={stats}", flush=True)
    print(f"[{symbol} metrics] done: rows={sum(len(f) for f in frames)}, stats={stats}")
    if stats["missing"] > 0:
        print(f"  NOTE: {stats['missing']} days missing (404/stub/failed) — "
              "再実行すると失敗分だけ再試行されます")
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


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
