"""Polygon固有データの取得 (DefiLlama無料API, 認証不要).

Polygon固有仮説の検証用:
- Polymarket の Polygon 上 TVL (予測市場の担保残高 = Polygon最大のアプリ需要の代理)
- Polygon 上のステーブルコイン供給 (決済・購買力の流入)
※ブリッジ純流入は DefiLlama Bridges API が有料化しており無料では取得不可 (2026-11-30 実測)。

使い方: python -m src.data.fetch_polygon_specific
出力: data/raw/polygon_specific_daily.parquet (date, pm_tvl, sc_supply)
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import requests


def main():
    fetched_at = datetime.now(timezone.utc).isoformat()
    pm = requests.get("https://api.llama.fi/protocol/polymarket", timeout=60).json()
    tvl = pm["chainTvls"]["Polygon"]["tvl"]
    pm_df = pd.DataFrame(tvl).rename(columns={"totalLiquidityUSD": "pm_tvl"})
    pm_df["date"] = pd.to_datetime(pm_df["date"], unit="s", utc=True).dt.normalize()
    pm_df = pm_df[["date", "pm_tvl"]]

    sc = requests.get("https://stablecoins.llama.fi/stablecoincharts/Polygon", timeout=60).json()
    rows = [{"date": pd.to_datetime(int(r["date"]), unit="s", utc=True).normalize(),
             "sc_supply": r["totalCirculatingUSD"]["peggedUSD"]} for r in sc]
    sc_df = pd.DataFrame(rows)

    out = pm_df.merge(sc_df, on="date", how="outer").sort_values("date")
    out = out.drop_duplicates("date", keep="last").reset_index(drop=True)
    Path("data/raw").mkdir(parents=True, exist_ok=True)
    out.to_parquet("data/raw/polygon_specific_daily.parquet", compression="zstd", index=False)
    meta = {"fetched_at": fetched_at, "source": "DefiLlama free API",
            "series": ["polymarket_tvl_polygon", "stablecoin_supply_polygon"], "rows": len(out)}
    Path("data/raw/polygon_specific_daily.meta.json").write_text(json.dumps(meta, indent=2))
    print(f"saved data/raw/polygon_specific_daily.parquet rows={len(out)} "
          f"{out.date.min().date()} .. {out.date.max().date()}")


if __name__ == "__main__":
    main()
