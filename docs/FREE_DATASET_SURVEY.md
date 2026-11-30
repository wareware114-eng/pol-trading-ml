# 成果物7（追加調査）：無料公開データセット・リポジトリ探索結果

調査日: 2026-11-30。各候補はページを実際に開き、データファイルの存在を確認したものだけを「検証済み」とした。ラベル: [保存済みデータ] / [ツールのみ] / [クエリサービス]。

## 結論（3行）
1. **清算: POLをカバーする無料・保存済み・複数年の履歴は存在しない。** Binance VisionにUSD-Mの清算データ自体がなく（清算はCOIN-Mの liquidationSnapshot のみ）、Bybit公式アーカイブは約定のみ。見つかった保存済みは最長でも約6週間（ByKaranteli、2026-07-30〜09-10で凍結）か、全銘柄混在でPOL分離不可（HF cascade-lab-ledger）。
2. **デリバティブ: Binance Visionでほぼ解決。** metrics日次zip（5分粒度: OI、top trader/全口座LS比、taker比）を実地確認 — POLUSDTは2024-09-13〜2026-11-28（毎日更新中）、MATICUSDTは少なくとも2022-11-22〜2024-09-03までフルサイズで存在。接続すれば2022-11以降ほぼ連続（2024-09-04〜12の約9日が欠落）。
3. **オンチェーン: 出来合いの日次統計CSVは存在しない。** 旧BigQuery `crypto_polygon` は2024-09-01で凍結。後継 `goog_blockchain_polygon_mainnet_us` は稼働中だが token_transfers/traces がなく、Transferログから自前導出が必要。TVL・ステーブル・手数料はDefiLlama無料API（クエリサービスであり保存ファイルではない）。

## ⚠️ ライセンスの訂正（重要）
Binance Visionのデータ本体は **Dataset Terms v1.0（2026-08-26）で CC BY-NC-SA 4.0 = 商用利用不可**（公式PDFで確認）。GitHubリポジトリのMITはコードのみ。個人研究・非商用バックテストは明示的に許可されるが、ライブ売買執行・シグナル販売・再ホスティングは禁止。前回の成果物4ではこの点が未記載だったため、ここで訂正する。

## マスターテーブル（検証済みのみ）
| 候補 | 種別 | 形式/粒度 | 期間 | POL対応 | 無料 | ライセンス | Colab取得 |
|---|---|---|---|---|---|---|---|
| Binance Vision metrics | 保存済み | ZIP内CSV, 5分 | MATIC 〜2024-09-03（少なくとも2022-11〜）＋ POL 2024-09-13〜2026-11-28 | ○ | ○ | CC BY-NC-SA 4.0（商用不可） | requestsでzip直接DL |
| Binance Vision fundingRate / premiumIndex / klines | 保存済み | ZIP内CSV | 上場以降（個別listingは未確認） | ○ | ○ | 同上 | 同上 |
| Binance Vision COIN-M liquidationSnapshot | 保存済み | ZIP内CSV, 日次 | COIN-Mのみ | **✕（POL対象外）** | ○ | 同上 | 同上 |
| Tardis.dev 無料サンプル | 保存済み（月1日のみ） | CSV.gz | 2019-03-30〜、毎月1日分だけ | ○ | ○（サンプル） | Tardis規約（ML条項は未確認） | datasets.tardis.dev/v1/... を直接DL |
| ByKaranteli crypto-datasets (GitHub/Kaggle) | 保存済み | CSV, 日次 | 2026-07-23〜09-10（清算は07-30〜）で凍結 | 未確認（主要バスケット、POL行は行レベル未確認） | ○ | CC0（自社計算分のみ） | git clone / Kaggle API |
| HF vin268/cascade-lab-ledger | 保存済み | CSV, 時間次 | 開始日記載なし | **分離不可**（全銘柄混在） | ○ | 記載なし | huggingface_hub |
| HF Goooddy/crypto-lob-stream | 保存済み | Parquet | 2026-06-01〜（先物は09-01〜） | **✕ BTC/ETH/SOLのみ** | ○ | MIT | huggingface_hub |
| Bybit公式アーカイブ public.bybit.com | 保存済み | CSV.gz, 日次 | 銘柄により2020〜 | 約定のみ | ○ | 記載なし（要確認） | requestsで直接DL |
| BigQuery goog_blockchain_polygon_mainnet_us | クエリ | BigQueryテーブル | Polygon全期間、稼働中 | チェーン全体 | 月1TBまで無料 | Google Cloud規約 | google-cloud-bigquery（要パーティションフィルタ、無フィルタ走査は約32.7TB） |
| BigQuery 旧 crypto_polygon | クエリ（凍結） | BigQueryテーブル（token_transfers/traces含む） | 〜2024-09-01 | チェーン全体 | 同上 | 同上 | BigQuery SQL（履歴専用） |
| DefiLlama API | クエリ | JSON REST, 日次 | チェーン開始期〜 | ○ | ○（キー不要） | 明記なし（要確認） | requests |
| Coin Metrics Community API | クエリ | JSON REST, 日次 | 指標による | **未確認** | ○（キー不要） | CC BY-NC 4.0（第三者まとめ） | requests |
| 公式清算WebSocket（Binance !forceOrder@arr / Bybit allLiquidation / OKX liquidation-orders） | ツール（収集基盤） | WebSocket | 今以降のみ | ○ | ○ | 各取引所規約 | 常駐収集が現実的（Colab外）。Binanceは1秒/銘柄1件制限で総額は下限値 |
| blockchain-etl/polygon-etl | ツールのみ | Python | — | — | ○ | MIT | git clone（データなし） |

## 未確認（データがあると誤認しないこと）
- CryptoHFTData: POLUSDTファイルの実在は未確認（商用サービス）。
- HF WhirlwindAI: metrics列を含む大規模データだが価格帯からBTC単独と推定、POL含有未確認。
- HF tmmycruise: 対象は日次想定元本$50M以上の19銘柄で、POLは閾値未満のため含まれない可能性が高い。
- ByKaranteliの各CSVにPOL行があるか（行レベル未確認）。
- Vision fundingRateのMATIC/POL個別listing、MATICUSDT metricsの最古日（2022-11以前は表示上限で未読了）。
- OKX公式の履歴DLページ、PolygonScan/Blockscoutの保存エクスポート、POLバーン日次系列の無料ソース（存在を確認できず、自前導出が必要と推定）。

## CoinGlass / Dune（有料）との比較
| 観点 | 清算 | デリバティブ | オンチェーン |
|---|---|---|---|
| 有料版の強み | 複数年・複数取引所・銘柄別（POL含む）を即利用可 | 複数取引所横断を統一形式で提供 | デコード済みDEX/ステーブル/ブリッジテーブルとコミュニティクエリ |
| 無料代替の到達点 | **複数年・銘柄別は不可能。** Tardis月1日サンプル（2019〜）＋自前WS収集（今後分）が上限 | **Binance分はほぼ完全置換可**（5分粒度、MATIC 2022-11〜＋POL、毎日更新）。他取引所横断はByKaranteliの約6週間のみ | DefiLlamaでTVL/ステーブル/手数料は代替可。アドレス/txはBigQueryで自前集計、DEXデコードは自前構築 |
| 粒度 | 有料: 時間次〜 / 無料: 日次集計か月1日サンプル | 有料: 分次〜 / 無料: 5分で遜色なし | 有料: イベント粒度 / 無料: 同等だが自前SQLが必要 |
| 品質上の注意 | Binance公式ストリーム自体が1秒1件制限のため、全ソースとも総額は下限値 | Visionは公式アーカイブで最も信頼性が高い。ただし商用不可ライセンス | 旧crypto_polygonの凍結に注意。後継はtoken_transfers欠落 |

## Colabで自動取得できる無料構成（実装優先順位）
- **P0（即実装）**: Binance Vision — 価格klines（taker buy含む）、metrics（OI/LS/taker）、fundingRate、premiumIndex。MATICUSDT＋POLUSDT連結、2024-09-04〜12の欠落を明示。ETHプロジェクトのParquetキャッシュ方式を流用。
- **P0**: DefiLlama API — Polygon TVL、fees、DEX量、ステーブル供給（日次）。取得スナップショットで固定（遡及リビジョン対策）。
- **P1**: FRED（既存設計通り）＋ BigQuery新データセットで日次アクティブアドレス/tx数を自前集計（パーティションフィルタ必須、1TB無料枠内）。旧crypto_polygonは2024-09までの履歴補完にのみ使用。
- **P2（検証用のみ）**: Tardis月1日サンプルで清算の「存在感」を月次12点×年で確認する。特徴量としては使わない。
- **P2（将来分）**: 清算の自前WebSocket収集はColabではなく常駐環境で開始し、数か月貯まってから再評価する。それまでは**清算を特徴量グループから外す**（Exp.2のアブレーション対象から除外し、欠損したまま設計しない）。
- **やらない**: CoinGlass/Duneの有料契約を前提にした取得、POL行が未確認のデータセットの利用、ライセンス未確認データの再配布。
