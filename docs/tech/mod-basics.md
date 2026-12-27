# 3.1 MOD の最小構成

1つの MOD は1つのフォルダで構成し、`mod.json` と、`apply(ctx)` を定義した Python ファイルを含める。
最初の MOD を作る手順は [§3.0](../TECH.md#30-最初の-mod-を作る)。

## 3.1.1 フォルダと入口

```text
runtime/mods/
    load_order.json
    area_move_dungeon/
        mod.json                メタデータと入口（エントリポイント）の宣言。ローダは最初にこれを読む
        area_move_dungeon.py    入口。apply(ctx) を定義する
        journey.py              分割したモジュール（from . import journey）
        data/quest_table.json   同梱データ（ctx.mod_dir から読む）
```

```json
{"entry": "timings.py", "api": 1,
 "name":        {"en": "Timings KeyError fix", "ja": "timings 欠落の修正"},
 "description": {"en": "Swallows the KeyError ...", "ja": "..."},
 "version": "1", "author": "R01/Flossian"}
```

- ローダが MOD として読み込むのは、`mod.json` を含むフォルダだけ。名前が `_` か `.` で始まるフォルダは読み込まない
- 検索するのは `runtime/mods/` の直下のフォルダだけで、それより下の階層は検索しない。小さい MOD でもフォルダにする
- フォルダ名と入口のファイル名に制約は無い。入口のファイルは `"entry"` で指定する

### ファイルの配置場所

MOD が使うファイルは、すべてその MOD のフォルダの中に置く。
フォルダを1つコピーすれば動作し、フォルダを削除すれば MOD のファイルが残らない構成を保つ。

| ファイル | 配置場所 |
|---|---|
| 同梱データ（読み取り専用） | MOD のフォルダ。`ctx.mod_dir` から読む |
| ログ | `out/`（`ctx.out_path` / `ctx.logger`。[§3.11](files.md)） |
| 次回以降のプレイに必要な永続データ | `state/`（`ctx.state_path`。[§3.11](files.md)） |
| GUI から変更する設定 | `settings/mod_settings.json`。ローダが読み書きする（[§3.8](settings.md#38-gui-から変えられる設定ctxconfig)） |

### プレイヤーが手動で編集するファイル

配布物に含める既定のファイルと、プレイヤーが編集する手元のファイルは、別の名前にする。
更新は配布物に含まれるファイルを上書きするので、同じ名前だと編集した内容が失われる。

| ファイル | 名前の例 |
|---|---|
| 配布物に含める既定のファイル。更新で上書きされる | `npc.default.json` |
| 手元のファイル。存在すれば、既定のファイルの代わりに読む | `npc.json`（`.default` を除いた名前） |
| 言語ごとの既定のファイルと、対応する手元のファイル | `npc.default.en.json` / `npc.en.json` |

手元のファイルは `state\<その MOD>\` に置いてもよい（`111_`）。

既定のファイルを追加するとき、または内容を変更するときは、次も修正する。

- `tools/gui_update.py` の `SHIPPED_DEFAULTS` に、次に配布するバージョンの内容のハッシュを追加する。GUI の更新はこのハッシュと照合し、既定のファイルが直接編集されていれば、上書きの前に手元の名前へ変更して残す。追加を忘れると `test_update.py` が失敗する
- `make_dist.bat` の `/XF` と `.gitignore` に、手元の名前を追加する。忘れると `test_llm_prompt_replace.py` が失敗する

### 配布済みの MOD のフォルダ名を変えるとき

ローダの `RENAMED_MODS`（古い名前 → 新しい名前。`migrations.py`）に追加する。
更新は古いフォルダを削除しないので、追加しないと新旧両方の MOD が読み込まれる。
`drop_renamed(mods_dir)` が古いフォルダを削除し、順序ファイルの ON/OFF を新しい名前へ移す。
この関数は、GUI の起動・GUI の更新・watcher の起動のときに呼ばれる。

## 3.1.1.1 大きくなった MOD の分割

入口のファイルが数百行を超えたら、複数のモジュールに分割してよい。
入口はパッケージとして読み込まれるので、`from . import world` が使える。
分割の境界は、各モジュールが何に依存するかで決める（実装例は `307_`）。

| ファイル | 持つ知識 | 依存しないもの |
|---|---|---|
| 入口 | この MOD の方針・設定・文言・フックの設置 | |
| `journey.py` | この MOD の状態の管理方法（段階・保存） | ゲーム本体 |
| `world.py` | ゲームのどこにどのデータがあるか | この MOD の方針 |

- 設定の定数は入口に定義する。ローダが値を書き込むのは入口のモジュールだけ（[§3.8](settings.md#38-gui-から変えられる設定ctxconfig)）
- 分割したモジュールは設定を直接読まず、必要な値とログ関数を引数で受け取る。`ctx` は渡さない
- テストで MOD を読み込むときも、ローダと同じく `sys.modules` に登録する。登録しないと `from . import …` が失敗する

## 3.1.2 入口ファイル

```python
# -*- coding: utf-8 -*-
"""この MOD の動作と、その設計にした理由。"""

def apply(ctx):
    @ctx.wrap("scripts.llm.request_llm_inference_llama_cpp_completion:send_request")
    def send(orig, *args, **kwargs):
        try:
            return orig(*args, **kwargs)
        except KeyError as exc:
            if str(exc) != "'timings'":
                raise
            ctx.log("swallowed KeyError 'timings'")
            return None
```

`apply()` は1つのプロセスの中で複数回呼ばれる（[§3.4](lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)）。
何回実行しても結果が同じになるように書き、1回だけ実行する処理は `ctx.on_ready` に登録する（[§3.6](lifecycle.md#36-1回だけの初期化ctxon_ready)）。

## 3.1.3 `ctx` の API

フックの対象（`target`）は `module:qualname` の形式で指定する。
例は `llm_manager:quest_referee_event_resolve`、`llama_cpp_runtime_completion:LlamaCppClient.chat`。

フック:

| メンバ | 動作 |
|---|---|
| `@ctx.wrap(target)` | 対象をラッパーに差し替えるデコレータ。ラッパーは、元の関数を第1引数 `orig` で受け取る |
| `@ctx.patch(target)` | 対象を完全に置き換えるデコレータ。元の関数は、置換関数の `__original__` で呼べる |
| `ctx.resolve(target)` | `(owner, name, value)`（定義元のオブジェクト・属性名・現在の値）を返す。調査用 |
| `ctx.patches()` | `{対象: フックした MOD の一覧}` を返す。含まれるのは、自分より前に適用された MOD の分（[§3.7](lifecycle.md#37-どの-mod-がどこをフックしたかレジストリ)） |

ログとファイル（[§3.11](files.md)）:

| メンバ | 動作 |
|---|---|
| `ctx.log(…)` / `ctx.log_exc(…)` | `out/modloader.log` へ書く。後者は、処理中の例外のトレースバックも書く |
| `ctx.logger(name)` | その MOD 専用のログ関数を返す。`cap` などの引数は [§3.11.2](files.md#3112-ログ) |
| `ctx.jsonl(name)` | 1件を1行の JSON として追記する関数を返す（[§3.11.2](files.md#3112-ログ)） |
| `ctx.warner(tag)` | 同じキーの警告を1度だけ `modloader.log` に書く関数を返す（[§3.11.2](files.md#3112-ログ)） |
| `ctx.once(write, prefix="", limit=None, *, store=None)` | 同じキーの行を1度だけ `write` で書く関数 `fn(key, text=None) -> bool` を返す（[§3.11.2](files.md#3112-ログ)） |
| `ctx.out_path(name)` / `ctx.state_path(name)` | `out/<name>` / `state/<name>` の絶対パスを返す。親フォルダが無ければ作る |
| `ctx.read_json(path, default)` | JSON を読む。ファイルが無ければ `default` を返す。ファイルがあるのに読めなければ、ログに記録してから `default` を返す |
| `ctx.write_json(path, data)` | 書き込み中にプロセスが異常終了しても、既存のファイルが壊れない方法で JSON を書く。成否を真偽値で返す |
| `ctx.write_text(path, text)` | `write_json` と同じ方法で文字列を書く。1行1レコードのファイルなどに使う |

場所と環境:

| メンバ | 内容 |
|---|---|
| `ctx.mod_dir` / `ctx.mod_name` | 適用中の MOD のフォルダのパスと、フォルダ名（`307_area_move_dungeon` の形式）。連携 API の登録元（`owner`）には `mod_name` を渡す |
| `ctx.out_dir` / `ctx.state_dir` | `out/` と `state/` のパス |
| `ctx.game_dir` / `ctx.runtime_dir` | ゲームの exe があるフォルダのパス / `runtime/` のパス |
| `ctx.config` / `ctx.setting(名前)` | この MOD に適用されている設定値の辞書 / そのうちの1件（[§3.8](settings.md#38-gui-から変えられる設定ctxconfig)） |
| `ctx.api` / `ctx.version` | ローダの API 番号とバージョン（[§3.9](api-contract.md)） |
| `ctx.describe()` | 環境の要約（Python・exe・モジュール数・書き込み先）を文字列で返す |

`mod_dir`・`mod_name`・`config` は `apply()` の実行中だけ有効。
`apply()` の外では、`mod_dir` と `mod_name` は `None`、`config` は `{}` を返す。
フックの中で使う値は、`apply()` の中でローカル変数に代入しておく。

実行時期とスレッド:

| メンバ | 動作 |
|---|---|
| `ctx.on_ready(fn)` | `fn` を、プロセスにつき1回だけメインスレッドで実行する（[§3.6](lifecycle.md#36-1回だけの初期化ctxon_ready)） |
| `ctx.superseded()` | この `ctx` を作った `boot()` より後に、別の `boot()` か注入し直しがあれば `True` を返す。自前のスレッドと `Clock` の繰り返しは、`True` になったら終了させる（[§3.6.1](lifecycle.md#361-監視とスレッドの書き方)） |
| `ctx.generation` | この `ctx` を作った `boot()` の世代の ID。`on_ready` のキーに含める（[§3.6.1](lifecycle.md#361-監視とスレッドの書き方)） |
| `ctx.run_on_main_thread(fn, timeout=5.0)` | 自前のスレッドから呼ぶと、`fn()` をメインスレッドで実行し、終了を待つ。`(実行したか, fn の戻り値)` を返す |
| `ctx.wait_booted(timeout=60)` | 再適用の実行中なら、終了を待つ。実行中でないか、待つ間に終了すれば `True`、時間切れなら `False` を返す |
| `ctx.refresh_status()` | `out/status.json` を書き直す。`apply()` の終了後にフックを設置したときに呼ぶ（[§3.7.3](lifecycle.md#373-outstatusjson)） |

- `run_on_main_thread` は、ウィジェットの構築など、ゲームがメインスレッドで呼ぶ関数を呼ぶときに使う。メインループが停止しているか、`timeout` の 30 倍の時間が経過しても実行が始まらなければ、`fn` を実行せずに `(False, None)` を返す
- `wait_booted` は、ゲームのバックグラウンドスレッドで、ほかの MOD の登録を列挙する前に呼ぶ。再適用の途中では、適用順で後ろの MOD の登録が一時的に存在しない。メインスレッドから呼ぶと待たずに戻り、再適用の実行中なら `False` を返す

## 3.1.4 `@ctx.patch` / `@ctx.wrap` の引数

| 引数 | 効果 |
|---|---|
| `required=False` | 対象が無くても例外を送出せず、警告をログに書いてフックしない（既定では例外を送出する）。`patch` では、定義元のモジュールかクラスがあって属性だけが無いと、その名前の属性を新しく作る |
| `safe=True` | フックで発生した例外をゲームへ伝播させず、元の関数の動作に戻す（§3.1.5） |
| `alias_scan="all"` | 別名（`from x import y` で複製された束縛）の張り替えの範囲を、全モジュールに広げる（[§4.1](architecture.md#41-フックが適用される呼び出し適用されない呼び出し)） |
| `create=True`（`@ctx.patch` だけ） | 対象の名前が無いときだけ、その名前で関数を新しく作る。ゲームがその名前を定義していれば何もしない |

`create=True` は、ゲームのバージョンや言語によって定義されていない関数を補うときに使う（`151_`。GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）。

- 作成したときは `created <target>`、ゲームが定義していたときは `patch <target> not created: the game has it` がログに出る
- 別名の張り替えはしない
- 定義元のモジュールが未 import か、import の実行途中なら、`required` の値に関わらず保留し、対象が現れてから適用する。モジュールがあって定義元のクラスが無いときは、`required` に従う

## 3.1.5 `safe=True` のフォールバック

フォールバックの動作は、元の関数がどこまで実行されたかで決まる。

| 状況 | 結果 |
|---|---|
| `orig` を呼ぶ前に、フックで例外が発生した | 元の関数を呼び、その戻り値を返す |
| `orig` が値を返した後に、フックで例外が発生した | `orig` の戻り値を返す |
| `orig` 自身が例外を送出した | その例外をそのまま伝播させる。フックが別の例外に変換していても、`orig` の例外を送出する |

後の2つで元の関数を呼び直さないのは、テキストの追加やセーブのような副作用が2回発生するため（VERIFICATION.md [§3.46](../verification/3.46.md)）。

- `safe=True` が対処するのは、フックで発生した例外だけ。ゲーム自身の例外には対処しない
- ローダが保持するのは、最後に呼んだ `orig` の結果。本来の呼び出しの後に、別の引数で `orig` を呼ばない（[§6.1](../TECH.md#61-mod-とローダの実装)）
- 元の関数を呼ぶ置き換えは、`patch` ではなく `wrap` で書く。`patch(safe=True)` は `__original__` が呼ばれたかを検出できず、置換関数で例外が発生すると必ず元の関数を呼ぶので、元の関数が2回実行されることがある

ログに出る行:

| 行 | 意味 |
|---|---|
| `safe hook failed` | フックで例外が発生した。`ERROR` で記録されるので、フックを修正する |
| `safe hook on <target>: the original raised …; passing it through` | 1つ内側の関数が送出した例外を伝播させた。`WARN` で、例外1つにつき1行 |

1つ内側の関数は、ゲーム本体の関数とは限らない。
行に含まれるファイル名が MOD のものなら、その MOD の不具合。

## 3.1.6 メタデータ（`mod.json`）

必須の項目は `entry` だけ。

| 項目 | 内容 | 節 |
|---|---|---|
| `entry` | 入口のファイル名 | §3.1.1 |
| `api` | MOD が前提とするローダ API の番号 | [§3.9](api-contract.md) |
| `name` / `description` / `version` / `author` | 表示用。`author` の先頭の名前は MOD の出所を表す | [§3.2.2](load-order.md#322-同梱-mod-の番号帯) |
| `cost` | MOD を有効にするだけで増える LLM の使用量（リクエストの回数とトークン数の目安）。MOD の一覧の説明欄に警告の色で表示する。設定によって増える分は、設定の宣言の `cost` に書く | [§3.8](settings.md#38-gui-から変えられる設定ctxconfig) |
| `kind` | 種別。`core` / `fix` / `probe` / `feature` | [§3.2.2](load-order.md#322-同梱-mod-の番号帯) |
| `after` / `before` / `conflicts` | 適用順の制約と、同時に使えない MOD | [§3.2.4](load-order.md#324-適用順の前提を宣言する) |
| `debug` / `superseded` | 配布物には含めるが、通常は読み込まない MOD であることの宣言 | [§3.2.5](load-order.md#325-通常は読み込まない-modデバッグモード) |
| `settings` | GUI から変更できる設定の宣言 | [§3.8](settings.md#38-gui-から変えられる設定ctxconfig) |
| `tool` | MOD に同梱する設定画面 | [§3.12](settings.md#312-mod-同梱の設定画面tool) |
| `state` / `state_lifetime` | `state/` の中で使うフォルダと、そのデータの寿命 | [§3.11](files.md) |
| `shares` | ほかの MOD と共有する名前の宣言。`check_mods.py` だけが参照する | [§3.2.3](shared-code.md) |
| `source_lang` | MOD の原文の言語（`"en"` など）。省略すると日本語とみなす | [§5.17](i18n.md) |

- `name` と `description` は、`{"en": …, "ja": …}` か1つの文字列で書く。片方の言語しか無ければ、もう片方にも同じ文字列を使う
- `name` は一覧に表示されるので短くする（目安は全角 12 文字、半角 30 文字）。MOD の動作は `description`、遊び方は `DOC.md` に書く（[§2.7](mod-docs.md)）
- ログには、`name` ではなくフォルダ名が出る

メタデータを Python の変数ではなく JSON に書くのは、GUI が MOD のコードを実行せずに一覧を作れるようにするため。
無効にした MOD と、読み込みに失敗する MOD も、名前付きで一覧に表示される。
