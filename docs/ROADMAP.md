# 成果物6：実装ロードマップ（Google Colab）

ETHプロジェクトで確立した運用（Drive方式・Binance Vision・Parquetキャッシュ・runフォルダへのログ保存）をそのまま流用する。PAT等のトークン発行は不要。

## Phase 0: 土台（1セッション）
1. Drive上に `POL_Research/` 構成を作成、ノートブック雛形（Drive展開→実行→`POL_Research/runs/<RUN_ID>/` にログ保存）。
2. Binance Vision取得モジュール: MATICUSDT+POLUSDT（現物/先物）、BTC/ETH、funding、metrics。キャッシュ検証（2回目実行がほぼDLなしになること）。

## Phase 1: ベースラインと先行性（Exp.0–1）
3. 日次/1hデータセット構築（available_at付き）。MATIC→POL接続と構造ダミーの検証。
4. TSMOM等のベースラインを固定し数値を記録。
5. ラグ相関＋Grangerのスキャンを実行し、指標グループの一次判定を出す。

## Phase 2: 単体モデルとアブレーション（Exp.2–4）
6. LightGBM単体（POLのみ）→ グループ追加のablation。
7. 時間足比較（1h/4h/1d）とボラ予測（log-HAR対決）。
8. ここまでの判定で残ったグループだけを確定する。

## Phase 3: 統合（Exp.5–6）
9. 残った専門モデルでStacking（OOF厳守）。単純平均に勝てなければ不採用で終了。
10. デリバティブ極端値のtradable検証。

## Phase 4: 仕様化と観察
11. 残った構成のみで仕様書（MODEL_SPEC相当）を作成。棄却したものは判定表に集約。
12. Streamlitアプリ雛形（app/、軽いrequirements、決定論的再計算方式）を同じリポジトリに配置し、forward観察（ペーパートレード）へ。

## やらないこと（事前に決めておく）
- 有料API（CoinGlass等）の購入判断は、無料データでのablationでデリバティブグループの増分が見えた後に初めて検討する。
- 深層学習（LSTM/Transformer/TCN）はGBDT系とベースラインの判定が終わるまで着手しない。
- 5m/15mの方向モデルは作らない（コスト検証で覆るまで）。
