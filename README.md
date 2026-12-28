# Hearthstone Battlegrounds Power.log Analyzer (`bg_review.py`)

**日本語** | [English](README_en.md)

ハースストーン バトルグラウンド（Hearthstone Battlegrounds）の `Power.log` を解析し、試合の振り返り用 **HTMLレポート** および **AI分析用の軽量Markdown（`*_ai.md`）** を生成するPythonスクリプトです。

Python標準ライブラリのみで動作するため、追加パッケージのインストールは不要です。

---

## 主な機能

- **バトルグラウンド自動抽出**: `Power.log` 内の複数試合からバトルグラウンド（`GT_BATTLEGROUNDS*`）のみを自動で切り出して解析します。
- **プレイ中リアルタイム監視＆自動オープン（`--watch`）**: プレイ中に `Power.log` を定期監視し、試合終了ごとに日時付きのHTMLレポートを生成して自動でブラウザで開きます。Hearthstone の再起動による新しい `Power.log` への自動追従や、増分スキャンによる低負荷動作にも対応しています。
- **ターン・リロール単位の記録**:
  - 各リロールでの酒場提示ミニオン／呪文、前ターンからの凍結持ち越し、購入したカード
  - 各行動前後の所持金・最大所持金
  - ターン開始／終了時の酒場グレードおよび開始時のアップグレード費用
  - 準備フェイズでの発見（ミニオン・酒場の呪文・トリプル報酬・装飾品・ヒーローパワー等）の選択肢と選択結果
  - 「悪夢の恵み（Dark Gifts）」の発見選択肢と選択結果、ミニオンへの付与効果
- **盤面・戦闘・ロビー情報の可視化**:
  - ターン終了時の自分のヒーローパワー（呪文等による途中変更も追跡）・盤面（配置順・スタッツ・ゴールデン・各種キーワード能力・悪夢の恵み）および手札
  - 戦闘結果（勝利／敗北／引き分け・ダメージ・ライフ推移）と対戦相手の盤面・ヒーロー情報
  - ロビー全員（自分＋対戦相手7人）のリーダーボード（順位・ヒーロー・グレード推移・HP／アーマー・トリプル数・下級／上級装飾品）
  - 開始時のヒーロー選択肢と出現／BAN種族の自動判定
- **日本語・英語レポート出力＆カード情報・画像連携（`--lang ja` / `--lang en`）**:
  - HTMLレポートおよびAI分析用Markdownの日本語（`ja`）・英語（`en`）出力に対応しています。
  - [HearthstoneJSON](https://hearthstonejson.com/) の各言語カードマスタ（`jaJP/cards.json` / `enUS/cards.json`）からカード名・テキスト・スタッツ・種族・装飾品・ヒーローパワー・悪夢の恵みおよび対応言語のカード画像を自動取得します（取得できない場合は CardID で表示）。
- **AI分析用Markdown出力（`--ai-text` / `--ai-only`）**:
  - HTMLと同等の試合情報をCSSやHTMLタグを含まない軽量なMarkdownへ出力し、末尾にその試合に登場したカードのみの「登場カード辞書」を付与します。ChatGPTやClaude、GeminiなどのAIに読み込ませてプレイングの振り返り・コーチングを行う用途に適しています。

---

## サンプル

実際に生成したレポートのサンプルを以下から確認できます。

- **HTMLレポート**: [サンプルレポートを見る（GitHub Pages）](https://bookbear.github.io/hs-battlegrounds-review-tool/sample/bg_review_rolls.html)
- **AI分析用Markdown**: [`sample/bg_review_rolls_ai.md`](sample/bg_review_rolls_ai.md)

---

## 必要環境

- **Windows 版実行ファイル（`bg_review.exe`）** を [Releases](https://github.com/bookbear/hs-battlegrounds-review-tool/releases) からダウンロードして使う場合は **Python のインストールは不要** です（ダブルクリックで監視モードが起動します）。
- スクリプトを直接実行する場合: **Python 3.9 以上**（標準ライブラリのみ使用：`argparse`, `datetime`, `glob`, `gzip`, `html`, `json`, `os`, `pathlib`, `re`, `sys`, `tempfile`, `time`, `urllib.error`, `urllib.request`, `webbrowser`）
- **インターネット接続**（任意：HearthstoneJSON からのカードマスタ・カード画像取得に使用。カードマスタはローカルに24時間キャッシュされ、カード画像は共通キャッシュに保存したうえで出力先フォルダ内の `img_cache/` から相対パス参照されるため、HTML 内に OS アカウント名や絶対パスを含めずにローカル表示・オフライン再利用が可能です）

---

## 事前準備（`Power.log` について）

Hearthstone で `Power.log` を出力するには、Hearthstone の設定ファイル `log.config` で `[Power]` ログを有効化しておく必要があります。

スクリプトは以下の順でログファイルを探索します。

1. コマンドライン引数で指定された `--log <パス>` または `--watch <パス>`
2. 環境変数 `HEARTHSTONE_LOG_DIR`
3. 起動中の Hearthstone プロセスから自動検出したインストール先の最新ログ（別ドライブにも対応）
4. Windows レジストリのインストール情報・Windows（Cドライブ） / macOS 標準インストール先の最新ログ（`Hearthstone_*/Power.log`）
5. カレントディレクトリの `Power.log`

---

## 使い方

```bash
python bg_review.py [オプション]
```

### オプション一覧

| オプション | 短縮形 | 説明 |
| --- | --- | --- |
| `--log PATH` | - | 単発解析対象の `Power.log` パス（省略時は自動検出） |
| `--output` | `-o` | 出力ベースファイル名（通常時デフォルト: `bg_review_rolls_YYYYMMDD_HHMMSS.html` / `--watch` 時デフォルト: `reports/bg_review.html`） |
| `--split` | `-s` | 試合ごとに個別ファイルへ分割出力（HTML・AIテキスト両方に適用） |
| `--game` | `-g` | 出力する試合番号を指定（1始まり、複数指定可。例: `-g 1 3`） |
| `--ai-text` | `-a` | HTMLに加えて、AI読み込み用の軽量Markdown（`*_ai.md`）も出力 |
| `--ai-only` | - | HTMLを生成せず、AI用Markdownのみ出力 |
| `--lang` | `-l` | 出力レポート（HTML・AI用Markdown）の言語を指定（`ja` / `en`、デフォルト: `ja`） |
| `--watch [LOG_PATH]` | `-w` | `Power.log` または `Logs` フォルダを定期監視し、試合終了ごとに日時付きファイルを生成して自動でブラウザで開く（パス省略時は自動検出） |
| `--interval` | - | `--watch` 時の監視間隔（秒、デフォルト: `3.0`） |
| `--open` / `--no-open` | - | 生成した HTML をデフォルトブラウザで自動で開くか（デフォルト: `--watch` 時は開く / 単発解析時は開かない） |
| `--open-delay` | - | `--watch` 時に試合終了検知からブラウザで開くまでの待機秒数（デフォルト: `0`） |
| `--include-existing` | - | `--watch` 開始時にすでにログ内で完了している試合も初回に生成する（デフォルトはスキップ） |
| `--refresh-cache` | - | ローカルキャッシュを無視して HearthstoneJSON から最新カードマスタ・カード画像を再取得 |
| `--offline` | - | ネットワークアクセスを行わず、ローカルキャッシュ（未取得時は CardID）のみ使用 |
| `--online-images` | - | ローカル画像キャッシュを使わず、従来のオンラインURL（HearthstoneJSON）のみをHTMLに出力（GitHub Pages等のWeb公開向け） |

### 実行例

```bash
# 引数なしで実行すると --watch と同じ監視モードで起動（試合終了ごとに reports/ へHTMLを生成して自動で開く）
python bg_review.py
# 明示的に --watch を指定しても同じ動作
python bg_review.py --watch

# 監視モード＋AI用Markdownも同時生成、最終戦闘アニメのネタバレ防止に30秒遅延して開く
python bg_review.py --watch --ai-text --open-delay 30

# 別ドライブの Logs フォルダを明示指定して監視（Hearthstone 再起動時の新ログにも自動追従）
python bg_review.py --watch I:\Hearthstone\Logs

# 監視モードで自動オープンせずファイル生成のみ行う（出力先フォルダ指定）
python bg_review.py --watch --no-open -o my_reports/

# 最新の Power.log を自動検出して日時付きHTML（bg_review_rolls_YYYYMMDD_HHMMSS.html）を生成し、そのままブラウザで開く
python bg_review.py --open

# 指定した Power.log を解析し、HTML と AI用Markdown の両方を出力
python bg_review.py --log Power.log --ai-text

# 英語で HTML と AI用Markdown を出力
python bg_review.py --log Power.log --ai-text --lang en

# 試合ごとにファイルを分割して出力（例: bg_review_rolls_YYYYMMDD_HHMMSS_game1.html など）
python bg_review.py --log Power.log --split

# 1試合目と3試合目だけを抽出して出力
python bg_review.py --log Power.log --game 1 3

# AI分析用の軽量Markdownのみを指定ファイル名で出力
python bg_review.py --log Power.log --ai-only -o review.md

# パッチ直後などにカードマスタのキャッシュを強制更新して実行
python bg_review.py --log Power.log --refresh-cache

```

---

## 出力ファイル

- **HTMLレポート（デフォルト: `bg_review_rolls_YYYYMMDD_HHMMSS.html`）**
  - ブラウザで開いて、ターンごとのリロール履歴・盤面・戦闘結果・ロビー状況を視覚的に振り返ることができます。
  - `-o` 省略時（または出力先フォルダ指定時）は実行日時付きのファイル名で出力され、同秒内に既存ファイルがある場合も `_2`, `_3` ... を付与して過去ファイルの上書きを防ぎます。`-o report.html` のようにファイル名を明示した場合はそのファイル名で出力されます。
  - `--split` 指定時は `<ベース名>_game1.html`, `<ベース名>_game2.html` ... として出力されます。
  - `--watch` 指定時はデフォルトで `reports/bg_review_YYYYMMDD_HHMMSS_game1.html` のように日時付きファイル名で蓄積されるため、日をまたいだり Hearthstone を再起動しても過去ファイルが上書きされません。監視開始時点で既に完了済みの試合はスキップされ、進行中の試合や新しく始まった試合が完了したタイミングで自動生成＆オープンされます（`Ctrl+C` で終了）。
- **AI用Markdown（`*_ai.md`）**
  - `--ai-text` 指定時は `<ベース名>_ai.md`（デフォルト: `bg_review_rolls_YYYYMMDD_HHMMSS_ai.md`、分割時は `<ベース名>_game1_ai.md`、`--watch` 時は `<ベース名>_YYYYMMDD_HHMMSS_game1_ai.md`）として出力されます。
  - `--ai-only` で `-o` に `.md` または `.txt` を指定した場合は、そのファイル名（分割時は `<ベース名>_game1.md`、`--watch` 時は `<ベース名>_YYYYMMDD_HHMMSS_game1.md`）で出力されます。

---

## 注意事項

- 本スクリプトは Hearthstone の内部ログ仕様（`Power.log`）および HearthstoneJSON のAPI構造に依存しています。ゲームの大型アップデート等によりログ形式が変更された場合、一部項目が正しく抽出できなくなる可能性があります。
- `Power.log` にはプレイヤー名（BattleTag等）が含まれる場合があります。解析結果やログファイルを公開・共有する際はご注意ください。
- 作者はバトルグラウンドのソロモードのみをプレイしているため、他のゲームモードが混在した `Power.log` での動作確認およびバトルグラウンド デュオモードでの動作確認は実施していません。

---

## 謝辞

- 本ツールのカード情報（カード名・テキスト・スタッツ・種族等）およびカード画像の取得には、[HearthstoneJSON](https://hearthstonejson.com/) のデータを利用させていただいております。素晴らしいAPI・データセットを公開・維持してくださっている開発者・関係者の皆様に感謝いたします。
