"""Polygonオンチェーン日次データ取得 (DefiLlama無料API, 認証不要).

取得系列: チェーンTVL, 手数料, DEX出来高, ステーブルコイン供給 (Polygon)。
注意: DefiLlamaは過去値を遡及修正することがあるため、取得日時をファイル名と
メタデータに残し、学習時はこのスナップショットで固定する。

使い方: python -m src.data.fetch_onchain
出力: data/raw/defillama_polygon_daily.parquet
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import requests

CHAIN = "Polygon"


def _series(url, value_key="totalLiquidityUSD"):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def main():
    fetched_at = datetime.now(timezone.utc).isoformat()
    frames = {}

    tvl = _series(f"https://api.llama.fi/v2/historicalChainTvl/{CHAIN}")
    frames["tvl_usd"] = pd.DataFrame(tvl).rename(columns={"totalLiquidityUSD": "tvl_usd"})

    fees = _series(f"https://api.llama.fi/overview/fees/{CHAIN}?excludeTotalDataChart=false")
    chart = fees.get("totalDataChart", [])
    frames["fees_usd"] = pd.DataFrame(chart, columns=["date", "fees_usd"])

    dexs = _series(f"https://api.llama.fi/overview/dexs/{CHAIN}?excludeTotalDataChart=false")
    chart = dexs.get("totalDataChart", [])
    frames["dex_volume_usd"] = pd.DataFrame(chart, columns=["date", "dex_volume_usd"])

    st = _series("https://stablecoins.llama.fi/stablecoincharts/all")
    # チェーン別内訳は stablecoins API の chainBalances を使う簡易版:
    # ここでは総供給の取得可否のみ確認し、詳細は今後の実装で拡張する
    print(f"[stablecoins] total series points={len(st)} (chain breakdown: TODO)")

    out = None
    for name, df in frames.items():
        if "date" not in df.columns and "timestamp" in df.columns:
            df = df.rename(columns={"timestamp": "date"})
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"], unit="s", utc=True).dt.normalize()
        df = df[["date", name]] if name in df.columns else df
        out = df if out is None else out.merge(df, on="date", how="outer")
    out = out.sort_values("date")
    Path("data/raw").mkdir(parents=True, exist_ok=True)
    out.to_parquet("data/raw/defillama_polygon_daily.parquet", compression="zstd", index=False)
    meta = {"fetched_at": fetched_at, "source": "DefiLlama free API", "chain": CHAIN,
            "rows": len(out)}
    Path("data/raw/defillama_polygon_daily.meta.json").write_text(json.dumps(meta, indent=2))
    print(f"saved data/raw/defillama_polygon_daily.parquet rows={len(out)} fetched_at={fetched_at}")


if __name__ == "__main__":
    main()
