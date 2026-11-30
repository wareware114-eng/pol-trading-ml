# 成果物2：先行指標データベース

凡例: 無料可否は2026-11-30の公式確認ベース。「先行仮説」は未検証の仮説であり事実ではない。全指標に共通の注意: 日次オンチェーン値は**公表ラグ込み**で結合する（当日値は翌日の特徴量）。

| 指標 | 意味 | 先行仮説 | 注意点 | 取得先 | 無料 | 履歴 | 頻度 | 推奨変換 |
|---|---|---|---|---|---|---|---|---|
| POL OHLCV（現物） | 対象価格 | 自己モメンタム | 2024-09-13開始、前はMATICUSDT | Binance Vision spot klines | ○ | MATICは上場来 | 1m–1d | log return、RV |
| POL perp / mark / premium | デリバ価格・ベーシス | premiumは同時需給 | MATIC perpは2024-09-04清算 | Binance Vision futures | ○ | 2024-09〜 | 1m–1d | premiumのz-score |
| Funding rate | 混雑度（資金調達） | 極端値は反転（弱い） | 8h決済、価格の結果でもある | Binance Vision monthly/fundingRate | ○ | perp上場来（分断あり） | 8h | 90日分位、符号付きz、累積 |
| Open Interest | 未決済建玉 | OI変化×価格変化 | RESTは直近30日のみ→Vision必須。USD建ては価格で膨らむ | Binance Vision daily/metrics（5分） | ○ | metrics開始以降 | 5m | POL建てOIの対数変化、OI/出来高 |
| Long/Short比（全体・top trader・taker） | ポジション偏り | 極端な偏りは逆張り（証拠弱い） | Binance利用者構成の偏り | Binance Vision daily/metrics | ○ | 同上 | 5m | 分位変換、変化 |
| Liquidations | 強制清算 | スパイク後の反発/継続（未検証） | **無料の長期履歴なし** | CoinGlass API | ✕ $35/月〜 | プラン依存 | — | 取得時のみ対数、売買比 |
| BTC/ETH OHLCV | 市場ベータ | ラグ数本の遅延反映 | 同時相関が支配的 | Binance Vision | ○ | 2017/2019〜 | 1m–1d | log return（複数ラグ）、ETH/BTC変化 |
| BTC/ETH funding・OI | 市場全体のレバレッジ | POL固有でなく市場状態 | — | Binance Vision | ○ | 同上 | 5m/8h | z-score、POLとの差分 |
| Taker buy比 | 注文フロー不均衡 | 短期の同時〜微先行 | klines列から算出可 | Binance Vision klines | ○ | 価格と同一 | 1m–1d | (2*takerBuy−vol)/vol |
| NASDAQ / S&P500 | リスク資産ベータ | 同時的、先行は期待薄 | 取引時間の非同期 | FRED NASDAQCOM / SP500 | ○（key） | 長期 | 1d（1営業日ラグ） | 営業日return、米株時間帯に整合 |
| VIX | リスク回避 | 同時指標 | FREDは終値のみ | FRED VIXCLS | ○（key） | 1990〜 | 1d | 水準・変化、レジームダミー |
| DXY代替 | ドル流動性 | 週次で逆相関、日次先行は弱い | **FREDにICE DXYはない** | FRED DTWEXBGS | ○（key） | 長期 | 1d | log変化、週次集約 |
| 米2年/10年・10y-2y | 金利環境 | 状態変数 | 営業日・公表ラグ | FRED DGS2/DGS10/T10Y2Y | ○（key） | 長期 | 1d | 変化bp、水準 |
| USD/JPY | リスクセンチメント | 状態変数 | FRED DEXJPUSは**円/USD（逆数）** | FRED DEXJPUS | ○（key） | 長期 | 1d | 逆数のlog変化 |
| Polygon TVL | DeFi資本滞留 | 弱い同時/遅行 | **遡及リビジョンあり**、価格逆因果 | DefiLlama /v2/historicalChainTvl/Polygon | ○ | チェーン開始来 | 1d | log変化、TVL/時価総額 |
| Chain fees | 実需の金銭量 | 同時指標 | 定義にEIP-1559バーン含む | DefiLlama /overview/fees/Polygon | ○ | 同上 | 1d | 7日MAのlog変化 |
| DEX volume（Polygon） | オンチェーン取引活動 | 同時/弱い先行 | プロトコル追加で改訂 | DefiLlama /overview/dexs/Polygon | ○ | 同上 | 1d | log変化、TVL比 |
| Stablecoin supply（Polygon） | 待機資金（dry powder） | 増→買い余力（内生性大） | 発行は需要の結果でもある | DefiLlama stablecoins API | ○ | 同上 | 1d | 7d/30d変化率 |
| Active/new addresses・tx数 | ネットワーク利用 | 長期Metcalfe、短期未証明 | **スパム/シビル汚染が最大級** | Dune（有料化）/ Blockscout自前集計 | △ | チェーン開始来 | 1d | 7日MA、手数料フィルタ後再集計 |
| POL burn | 供給減少 | イベント的 | 一括バーンと継続バーンを分離 | DefiLlama fees換算 | ○ | 2022-01〜 | 1d | 排出との差（net issuance）、イベントダミー |
| Staking量 | 供給ロック | 弱い | 実体はEthereum側StakeManager | Dune等 | △ | — | 1d | ステーキング率 |
| Exchange flow（POL） | 取引所出入 | 流入→売り圧（証拠薄い） | **無料カバレッジ未検証** | Coin Metrics Community等 | 未検証 | — | 1d | 無料で確認できるまで使わない |
| Realized volatility | リスク状態 | ボラはクラスタリングし予測可能 | 方向とは別モデル | Binance Visionから自前計算 | ○ | 価格と同一 | 5m–1d | log-HAR（日/週/月RV）、セミバリアンス |

## 無料と確認できなかったもの（設計に入れない）
CoinGlass API（無料枠なし）／Dune無料API（view-only化の報告）／Glassnode無料データ枠／Coin Metrics CommunityのPOL指標／Artemis・Token Terminal・CryptoQuantの無料API範囲／清算の長期履歴／流動性のあるPOLオプション／Stooqのkey不要自動取得／Yahoo Finance（非公式）。
