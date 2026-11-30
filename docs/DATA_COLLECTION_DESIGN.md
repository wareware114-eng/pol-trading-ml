# 成果物4：データ収集設計書

## 1. 三本柱（無料・再現可能）
| ソース | 対象 | 取得方法 | 備考 |
|---|---|---|---|
| Binance Vision (data.binance.vision) | POL/MATIC 現物・先物klines、funding（monthly）、metrics=O I・LS比・taker（daily, 5分） | 月次/日次zipをDLしParquetキャッシュ化（ETHプロジェクトの方式を流用: 過去ファイルは不変なので再DLしない） | REST /futures/data は直近30日のみなので長期取得に使わない。Colabの米国IP制限を回避できる |
| DefiLlama無料API (api.llama.fi) | Polygon TVL、手数料、DEX量、ステーブル供給 | 認証不要。取得日時をメタデータに記録 | **遡及リビジョンがある**ため、学習に使う系列は取得スナップショットで固定 |
| FRED | DGS2/DGS10/T10Y2Y/VIXCLS/DTWEXBGS/DEXJPUS/NASDAQCOM/SP500 | 無料key（Colab Secretsに保管、コードに直書きしない） | 営業日頻度・公表ラグ約1営業日。DEXJPUSは逆数化。ICE DXYそのものは無い |

補助: Blockscout（Polygon、キー不要）をアドレス系の自前集計とPolygonScan代替に。CoinGecko Demoは価格クロスチェックのみ（履歴1年・レート制限は30/分と100/分で出典が対立するため実装時に公式Docsで再確認）。

**使わない前提**: CoinGlass（API有料 $35/月〜、使うなら清算/OI集約のみ別途判断）、Dune（無料APIはview-only化の報告）、Glassnode/CryptoQuant/Artemis等の無料API（POLカバレッジ未検証）。

**追加調査（成果物7）による更新**: (1) 清算は無料の保存済み複数年データが存在しないため特徴量グループから除外する（代替はTardis月1日サンプルの検証利用と、常駐環境でのWebSocket自前収集のみ）。(2) Binance Visionのデータライセンスは CC BY-NC-SA 4.0（商用利用不可、Dataset Terms v1.0 2026-08-26）。(3) オンチェーンの日次アドレス/tx数は BigQuery後継データセット `goog_blockchain_polygon_mainnet_us` で自前集計する（旧 crypto_polygon は2024-09-01凍結、後継は token_transfers なし）。

## 2. 保存構成（Drive、Parquet + Zstandard）
ユーザー指定の構成を採用し、キャッシュ層を追加する。
```text
POL_Research/
├── data/
│   ├── raw/ {pol,btc,eth,derivatives,onchain,macro}/
│   ├── cache/binance_vision/   # 月次/日次Parquet（再取得防止）
│   ├── processed/ {5m,15m,1h,4h,1d}/
│   └── datasets/               # 特徴量＋available_at付き学習用
├── models/ experiments/ notebooks/ app/
```
- 差分取得: 月次ファイルは確定後に不変→存在すればスキップ。当月分のみ日次で補完。
- 品質検証: (1) タイムスタンプの単調性・重複 (2) 欠損率レポート（特に2024-09-10〜13の現物空白とperp分断は「想定内の欠損」として明示） (3) MATIC→POL接続点の価格ジャンプ検出 (4) OHLC整合性。
- 欠損処理: 価格は補間しない（欠損は欠損としてマスク）。日次オンチェーンは公表ラグを付けた上でforward-fillのみ許可（上限日数を設定）。
- リーク防止: 全系列に `available_at`（実際に利用可能になった時刻）を持たせ、特徴量結合は `merge_asof` で available_at ≤ 判定時刻 を強制する。
