# 開発の流れ

初めて MOD を書くときの手順は [§3.0](../TECH.md#30-最初の-mod-を作る)、MOD の文書の書き方は [§2.7](mod-docs.md)。

## 2.1 手順

```powershell
# 1. 静的検査
python -m compileall -q runtime tools
# 使っていない import・変数と未定義名を検出する。0件を保つ。tools/drive はゲームのプロセス内で exec されるので除外する
python -m pyflakes runtime tools | Where-Object { $_ -notmatch '^tools[\\/]drive[\\/]' }
python tools/check_mods.py                  # デコレータと引数の整合、宣言と実体の不一致（§2.3）
python tools/build_mods.py --check          # MODS.md が DOC.md と一致しているか（§2.7）
python tools/list_mods.py --check           # MODLIST.md が mod.json と一致しているか
python tools/build_docs.py --check          # TECH と GAME の目次・リンクと、§ の参照先
python tools/build_verification.py --check  # 検証の記録の目次と、§ の参照先

# 2. オフラインのテスト（ゲーム不要）。全件を実行する。修正の途中は、変更した MOD の1ファイルだけでよい
Get-ChildItem tools/tests/test_*.py | Sort-Object Name | ForEach-Object {
  python $_.FullName > $null 2>&1
  if ($LASTEXITCODE -ne 0) { Write-Host "  FAIL  $($_.BaseName)" }
  else                     { Write-Host "  ok    $($_.BaseName)" }
}

# 3. ローダ全体を読み込めるか（フックの大半は対象が無く保留になるが、import と apply() の失敗は検出できる）
python -c "import sys; sys.path.insert(0,'runtime'); import instantale_modloader as l; print(l.boot('out/test/bootcheck'))"

# 4. 注入（ゲームを起動した状態で実行する）
python tools/injector.py
python tools/injector.py --dry-run   # アドレス解決だけ。何も書き込まない
python tools/injector.py --unload    # 適用したパッチを解除する（§3.10）

# 5. 結果を確認する（注入の成功と、各 MOD の適用の成功は別）
type out\status.json
```

生成物の検査（`--check`）が失敗したら、`--check` を付けずに実行して再生成する。

## 2.2 編集ループ

MOD を編集して `python tools/injector.py` を実行する。
ゲームを再起動する必要はない。
注入のたびにローダを import し直し、`boot()` が MOD を読み込み直すので編集が反映され、ラッパーは重複しない（[§3.5](lifecycle.md#35-注入し直してもラッパーが重複しない世代管理)）。
注入した内容はゲームのプロセスの終了とともに失われるので、ゲームを起動するたびに注入し直す。

`on_ready` に登録した1回だけの初期化（[§3.6](lifecycle.md#36-1回だけの初期化ctxon_ready)）は、注入し直しても再実行されない。
その初期化処理を修正している間だけ、次のどちらかを使う。
配布する MOD には書かない。

- `ctx.on_ready(fn, force=True)`
- `reset_once("300_")`（キーがその接頭辞で始まる処理の、実行済みの記録を消す）

実行中のゲームに対する画面の操作・待機・プレイ状態の準備・バックアップと復元には、`tools/drive/` のツールを使う（使い方は `tools/drive/README.md`）。

## 2.3 静的検査（`tools/check_mods.py`）

注入の前に必ず実行し、`MISMATCH` が無い状態にする。
`compileall` は構文だけを検査するが、ゲームを異常終了させる原因は、構文の正しいコードのほうが多い。

| 出力 | 意味 |
|---|---|
| `MISMATCH` | 修正が必要な問題。終了コード 1 |
| `note` | 任意の項目の欠落や、移行を促す通知。終了コード 0 |

`--strict` を付けると、`note` も失敗として数える。
同梱の MOD は、`--strict` でも問題が出ない状態に保つ。

`MISMATCH` として報告する項目:

| 検査の対象 | 内容 |
|---|---|
| デコレータと引数 | `@ctx.wrap` を付けた関数の第1引数は `orig`、メソッドが対象なら第2引数は `self` |
| Python 3.10 で使えない構文 | §2.4 |
| `mod.json` | `"entry"` のファイルが存在しない、`"api"` が対応範囲外、`"settings"` の既定値とコードの定数の不一致 |
| 適用順 | 順序ファイルとインストールされている MOD の不一致、`"after"` / `"before"` の循環 |
| 名前の重複 | ボタンのマーク・属性・`state/` のフォルダ名が、MOD どうしで重複している（[§3.2.3](shared-code.md)） |
| 値が信頼できないゲームのフラグ（`UNTRUSTED_FLAGS`）を読むコード | 現在は `in_shopping` だけ。店を出ても `True` のままなので、このフラグで判定すると、店に入った後は機能が動作しなくなる。フラグを `False` にして元に戻すだけの行は、`# untrusted-flag-ok` を付けると検査から除外される |
| `sys.modules` を直接走査するコード | 走査中にほかのスレッドが import を実行すると `RuntimeError` になる（VERIFICATION.md [§3.160](../verification/3.160.md)）。`patch.loaded_modules(match)` を使う。`match(名前)` が真と評価されるモジュールを、`(名前, モジュール)` のリストで返す |
| 翻訳表（`lang/*.json`）とソースの不一致 | キーの不足・不要なキー・空の訳・プレースホルダーの違い（[§5.17](i18n.md)）。表の無い MOD は検査しない |
| 提供を受けた MOD の作者 | `NOTICE` に記載されていない（[§3.2.2](load-order.md#322-同梱-mod-の番号帯)） |

`note` として報告する項目:

| 検査の対象 | 代わりに使うもの |
|---|---|
| 選択肢の再構築・ボタンの押下を MOD が直接フックするコードと、その元の関数を `unwrap` で取得するコード。`choices.provide` の古い引数 `presses` / `trim` を使うコード | `choices`（[§3.3.14](choices.md)） |
| ローダが1か所でフックしている関数（`GATE_TARGETS`）を、MOD が直接フックするコード | そのイベントの連携 API（一覧は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)） |

計測 MOD（`"debug": true`）はゲームの状態を観測するための MOD なので、フラグとフックの検査の対象から除外する。

## 2.4 実行環境の制約

| 制約 | 理由 |
|---|---|
| `runtime/` は Python 3.10 で動くように書く | ゲームに組み込まれているのは Python 3.10。構文は `check_mods.py` が、標準ライブラリの関数や属性は CI の vermin が検査する |
| `.bat` は ASCII だけで書く | コンソールのコードページで解釈されるので、日本語が含まれていると、環境によって正しく実行できない |
| ツールから MOD を参照するときは、番号を書かない | `find_mod("_balance_area_bgm")` のように番号を除いた名前で検索し、入口ファイルのパスは `mod.json` の `"entry"` から求める。番号を変更しても参照できる |

## 2.5 CI（`.github/workflows/ci.yml`）

`main` への push と pull request で、§2.1 と同じ検査を実行する。
注入が Win32 API を使う Windows 専用のプロジェクトなので、Windows のランナーで実行する。

| ジョブ | Python | 検査の内容 |
|---|---|---|
| `game-python` | 3.10 | `runtime/` が実際の Python 3.10 でコンパイルできるか。3.11 以降の標準ライブラリを使っていないか（vermin で検査する） |
| `checks` | 3.13 | `compileall`、`pyflakes`、`check_mods.py --strict`、生成物の照合（`build_mods.py` / `list_mods.py` / `build_docs.py` / `build_verification.py` の `--check`）、`tools/tests/test_*.py` の全件 |
| `packaging` | 3.13 | `make_dist.bat` が成功するか。3つの zip の内容（`LICENSE` と `NOTICE` が含まれ、開発環境専用のファイルが含まれないこと）。展開した full で、配布するツールをすべて import でき、`check_mods.py --strict` が成功するか |

- 1件でも失敗すれば、CI 全体を失敗とする。既知の失敗を除外する一覧は作らない
- 検査から除外するのは、開発中の MOD（9xx）と `test_wip_*.py` だけ（§2.6）。正式な番号に変更すると、自動で検査の対象に戻る
- `pyflakes` は警告が1件でもあれば失敗とする。`# noqa` は無効なので、再エクスポートする名前は `名前 = モジュール.名前` の代入で定義する
- §2.1 の手順では `--strict` を付けない。開発環境では、`load_order.local.json` を使っているという通知が `note` に出るため
- 配布するツールは、`make_dist.bat` の一覧に書いたファイルだけ。配布するツールが新しいモジュールを import するなら、そのモジュールも一覧に追加する

英語版が日本語版の変更を反映しているかは、`make_dist.bat` が `build_docs.py --check` と一緒に検査し、問題があれば中止する（[§2.7](mod-docs.md)）。
`packaging` ジョブも `make_dist.bat` を実行するので、英語版が遅れていると CI も失敗する。

## 2.6 開発中の MOD（900番台）

配布する予定だが、まだ配布できない MOD（未完成・実機で未検証・仕様が未定）には、`900`〜`999` の番号を付ける。
配布すると決めたら、番号帯（[§3.2.2](load-order.md#322-同梱-mod-の番号帯)）に応じた正式な番号に変更する。
配布する予定の無い MOD は `local/` に配置する（§2.6.2）。

| 場所 | 含めるか |
|---|---|
| git | ○ |
| `load_order.local.json` | ○ 記述すると、開発環境で読み込まれる。デバッグモードも ON にする必要がある（[§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード)） |
| `load_order.json`・配布物・CI・`docs/` | × |

- 順序ファイルに名前が無い MOD は、警告を出さずに適用順から除外する（判定は `instantale_modloader.is_wip(フォルダ名)`）
- 配布しない理由は、その MOD の `DOC.md` の先頭に書く
- 遊び方も同じ `DOC.md` に書く。正式な番号で `load_order.json` と `BANDS` に追加すると、内容がそのまま `MODS.md` に含まれる（[§2.7](mod-docs.md)）
- `docs/` に書けない検証の記録も `DOC.md` に書き、配布するときに `docs/` へ移す。移動先は先頭の表に書く

`mod.json` のフラグではなく番号で判定するのは、フラグの書き忘れや消し忘れがあっても配布物に含まれないようにするため。

### 2.6.1 開発を終了した MOD（`discontinued/`）

開発を終了した MOD は削除せず、テストと一緒に `discontinued/<元のフォルダ名>/` へ移す。
番号は変えない。
`DOC.md`・過去のログ・git の履歴が、その名前で相互に参照しているため。

`runtime/` の外にあるので、ローダ・配布物・CI の対象にならない。
git の管理対象には残る。
構文エラーも検出されないので、`runtime/mods` に戻すまでは動作を保証しない。

`DOC.md` の先頭に、次の4点を書く。

1. 終了した理由
2. どこまで動作していたか
3. 残っている問題
4. 再開する場合に最初に行う作業

### 2.6.2 配布する予定の無い MOD（`local/`）

配布フォルダの直下の `local/<フォルダ名>/` に配置する。
番号は変えない（理由は §2.6.1 と同じ）。

| 対象 | `local/` を含むか |
|---|---|
| `discover()` | ○ フォルダが存在するときだけ |
| 配布物・CI・`check_mods.py` | × |
| git | ×（`.gitignore` の `/local/`） |

- 読み込む条件は、`load_order.local.json` に名前があることだけ。番号が 9xx でも、デバッグモードは不要
- `runtime/mods` に同じ名前の MOD が存在すれば、`runtime/mods` の MOD を読み込む
- GUI の一覧には「ローカル」と表示され、ON/OFF・設定・同梱の設定画面が使える
- git の管理対象にならないので、記録を残す場合は、移動の前に `discontinued/` へコピーする
