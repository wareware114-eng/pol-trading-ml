# pol-trading-ml — Polygon（POL）価格予測ML研究

POL（旧MATIC）の価格予測MLシステムの研究プロジェクト。ETHプロジェクト（eth-trading-ml）と同じ進め方を踏襲する: **文献・データ調査 → 事前の成功/棄却基準 → ベースライン先行 → ablationで増分が出たものだけ採用 → コスト後・ホールドアウトで判定**。

## 現在の状態
- 研究設計フェーズ完了（docs/ に成果物一式）。実装は Phase 0〜1（データ取得＋ベースライン）から。
- 無料データの中核は **Binance Vision + DefiLlama無料API + FRED** の3本。CoinGlass/Duneの有料契約は前提にしない。
- **清算データは特徴量に入れない**（POL対応の無料・保存済み・複数年データが存在しないことを調査で確認済み。docs/FREE_DATASET_SURVEY.md）。
- Binance Visionのデータは **CC BY-NC-SA 4.0（商用利用不可）**。本リポジトリは非商用の個人研究用。

## 最重要のデータ注意
- MATIC→POL移行: 2024-09-04に1:1。Binance現物は MATIC 2024-09-10廃止 → POL 2024-09-13開始（約3日の空白）、先物MATICUSDTは2024-09-04清算。系列接続には構造変化ダミーが必須。
- metrics（OI/LS比/taker比）: MATICUSDT 〜2024-09-03、POLUSDT 2024-09-13〜。2024-09-04〜12は欠落として扱う。

## 文書マップ
| 文書 | 内容 |
|---|---|
| docs/RESEARCH_REPORT.md | POL市場特性・仮説の事前評価 |
| docs/INDICATOR_DATABASE.md | 先行指標データベース |
| docs/ML_SYSTEM_DESIGN.md | 専門モデル/Stacking/評価設計 |
| docs/DATA_COLLECTION_DESIGN.md | データ収集設計 |
| docs/EXPERIMENT_PLAN.md | 実験計画（成功・棄却基準を事前登録） |
| docs/FREE_DATASET_SURVEY.md | 無料公開データセット調査（清算が無いことの確認を含む） |
| docs/ROADMAP.md | 実装ロードマップ |
| docs/COLAB.md | Colab（Drive方式）の実行手順 |

## 実行（Colab / Drive方式、PAT不要）
Driveのマイドライブ直下に `pol_trading_ml.zip` と `03_colab_drive.ipynb` がある。ノートブックを開いて順に実行すると、Drive上の `pol_trading_ml/` に展開され、ログは `pol_trading_ml_runs/<RUN_ID>/` に保存される。

ローカル実行:
```bash
pip install -r requirements.txt
python -m src.data.fetch_ohlcv --symbol POLUSDT --timeframe 1d --since 2022-01-01
python -m src.data.fetch_derivatives --since 2022-01-01
python -m src.data.fetch_onchain
python -m src.features.build_features
python -m src.models.baseline
```
