"""OHLCV取得 (Binance Vision, Colab対応).

Binance取引APIは米国IP (Colab) から地域制限されるため、公式公開アーカイブ
https://data.binance.vision/ の月次/日次 klines zip を使う。
月次・過去日の日次ファイルは不変なので Parquet キャッシュで再利用する
(キャッシュ先: data/cache/binance_vision/<PAIR>_<tf>/, Drive上に残る)。

使い方:
  python -m src.data.fetch_ohlcv --symbol POLUSDT --timeframe 1d --since 2022-01-01
  python -m src.data.fetch_ohlcv --symbol MATICUSDT --timeframe 1h --since 2022-01-01
対応シンボル例: MATICUSDT, POLUSDT, BTCUSDT, ETHUSDT (現物)
"""
import argparse, io, zipfile
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import requests

VISION = "https://data.binance.vision/data/spot"


def _normalize_ts(s: pd.Series) -> pd.Series:
    """Binance Visionの新しいファイルはマイクロ秒、古いファイルはミリ秒。
    ミリ秒へ統一する (キャッシュ済みの旧パース結果にも冪等に効く)。"""
    s = pd.to_numeric(s, errors="coerce")
    return s.where(s < 1e14, s // 1000).where(s < 1e17, s // 1_000_000)


def _parse_kline_csv(raw: bytes) -> pd.DataFrame:
    text_head = raw[:200].decode("utf-8", errors="ignore")
    has_header = "open_time" in text_head
    df = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None)
    if not has_header:
        df.columns = ["open_time", "open", "high", "low", "close", "volume",
                      "close_time", "qav", "trades", "tbb", "tbq", "ignore"][:len(df.columns)]
    out = pd.DataFrame({
        "timestamp_ms": _normalize_ts(df["open_time"]),
        "open": pd.to_numeric(df["open"], errors="coerce"),
        "high": pd.to_numeric(df["high"], errors="coerce"),
        "low": pd.to_numeric(df["low"], errors="coerce"),
        "close": pd.to_numeric(df["close"], errors="coerce"),
        "volume": pd.to_numeric(df["volume"], errors="coerce"),
        "taker_buy_volume": pd.to_numeric(df["tbb"], errors="coerce") if "tbb" in df else pd.NA,
    })
    return out.dropna(subset=["timestamp_ms", "close"])


def _download_zip_csv(url: str, retries=5):
    import time
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                return _parse_kline_csv(z.read(z.namelist()[0]))
        except Exception as e:
            if attempt == retries - 1:
                print(f"  FAILED after {retries} tries: {url} ({type(e).__name__})")
                return None
            time.sleep(min(2 ** attempt * 2, 30))
    return None


def _cached(url, cache_path, use_cache, stats):
    if use_cache and cache_path is not None and Path(cache_path).exists():
        stats["cache_hits"] += 1
        return pd.read_parquet(cache_path)
    df = _download_zip_csv(url)
    if df is not None:
        stats["downloads"] += 1
        if use_cache and cache_path is not None:
            Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(cache_path, compression="zstd", index=False)
    return df


def fetch(symbol: str, timeframe: str, since: str,
          cache_dir="data/cache/binance_vision", use_cache: bool = True) -> pd.DataFrame:
    pair = symbol.replace("/", "").upper()
    start, today = date.fromisoformat(since), date.today()
    stats = {"cache_hits": 0, "downloads": 0}
    base = Path(cache_dir) / f"{pair}_{timeframe}" if use_cache else None
    frames = []
    y, m = start.year, start.month
    while (y, m) < (today.year, today.month):
        url = f"{VISION}/monthly/klines/{pair}/{timeframe}/{pair}-{timeframe}-{y:04d}-{m:02d}.zip"
        cp = base / f"monthly_{y:04d}-{m:02d}.parquet" if base else None
        df = _cached(url, cp, use_cache, stats)
        if df is not None:
            frames.append(df)
        m, y = (m + 1, y) if m < 12 else (1, y + 1)
    d = date(today.year, today.month, 1)
    while d < today:
        url = f"{VISION}/daily/klines/{pair}/{timeframe}/{pair}-{timeframe}-{d.isoformat()}.zip"
        cp = base / f"daily_{d.isoformat()}.parquet" if base else None
        df = _cached(url, cp, use_cache, stats)
        if df is not None:
            frames.append(df)
        d += timedelta(days=1)
    print(f"[{pair} {timeframe}] cache: hits={stats['cache_hits']}, downloads={stats['downloads']}")
    if not frames:
        raise RuntimeError(f"Binance Vision returned no data for {pair} {timeframe} since {since}")
    out = pd.concat(frames, ignore_index=True)
    out["timestamp_ms"] = _normalize_ts(out["timestamp_ms"])
    out = out.drop_duplicates("timestamp_ms").sort_values("timestamp_ms")
    out = out[out["timestamp_ms"] >= pd.Timestamp(since, tz="UTC").timestamp() * 1000]
    return out.reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="POLUSDT")
    ap.add_argument("--timeframe", default="1d")
    ap.add_argument("--since", default="2022-01-01")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    df = fetch(a.symbol, a.timeframe, a.since, use_cache=not a.no_cache)
    out = Path(f"data/raw/{a.symbol.replace('/', '').upper()}_{a.timeframe}.parquet")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, compression="zstd", index=False)
    print(f"saved {out} rows={len(df)} "
          f"{pd.to_datetime(df.timestamp_ms.min(), unit='ms', utc=True)} .. "
          f"{pd.to_datetime(df.timestamp_ms.max(), unit='ms', utc=True)}")


if __name__ == "__main__":
    main()
