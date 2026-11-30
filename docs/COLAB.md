# Colab実行手順（Drive方式、PAT不要）

ETHプロジェクトと同じ方式。

1. Driveのマイドライブ直下に `pol_trading_ml.zip` と `03_colab_drive.ipynb` があることを確認する。
2. `03_colab_drive.ipynb` をGoogle Colabで開き、上から順に実行する。
   - セル1: Driveマウント
   - セル2: zipをDrive上に展開（コードは毎回上書き、data/cache は保持される）
   - セル3: RUN_ID とログ先 `MyDrive/pol_trading_ml_runs/<RUN_ID>/` を作成
   - セル4: requirements インストール
   - セル5: データ取得（Binance Vision: MATIC/POL現物日次＋BTC/ETH、デリバティブmetrics/funding、DefiLlama）
   - セル6: 特徴量の土台（接続系列）＋ Exp.0 ベースライン
   - セル7: 結果を RUN_DIR に集約（summary.json / run.log）
3. 実行後は「Colabの最新runを見て」と伝えれば、MuseがDrive経由で結果を読む。

注意:
- Binance取引APIは使わない（Colabの米国IPで地域制限されるため）。全て Binance Vision の静的アーカイブから取得する。
- 初回はmetricsの日次zipを約4年分ダウンロードするため時間がかかる。2回目以降はキャッシュで高速。
- Binance Visionのデータは CC BY-NC-SA 4.0（商用利用不可）。非商用の研究用途に限る。
