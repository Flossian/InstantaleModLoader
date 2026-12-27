# 設定と設定画面

MOD の設定は `mod.json` に宣言し、値は MOD のフォルダの外のファイルに保存する（§3.8）。
1行の入力欄で表せない設定は、MOD に同梱した画面で編集する（§3.12）。
世界ごとに異なる値を設定する場合も、同梱の画面を使う（§3.12.1）。

## 3.8 GUI から変えられる設定（`ctx.config`）

`mod.json` の `"settings"` に宣言した定数は、ローダの設定画面から変えられる。
MOD を更新しても、選択した値は保持される。

### 3.8.1 宣言の方法

コードの先頭の定数はそのまま残す。
この定数の値が既定値になる。

```text
mods/300_event/mod.json    "settings" に、変更できる設定を宣言する
mods/300_event/event.py    EVENT_MODE = "conversation"   ← 既定値。そのまま残す
settings/mod_settings.json 既定値と違う値だけを保存する
```

```json
"settings": {
  "EVENT_MODE": {"type": "choice", "values": ["conversation", "narration"],
                 "default": "conversation",
                 "label": {"ja": "イベントの出方", "en": "Event style"},
                 "note":  {"ja": "narration は情景描写に一言足すだけ", "en": "..."}},
  "COOLDOWN_VISITS": {"type": "int",   "default": 2, "min": 0, "max": 20},
  "CHANCE_OVERRIDE": {"type": "float", "default": null, "allow_null": true}
}
```

ローダは MOD を import した後、`apply()` を呼ぶ前に、選択された値をモジュールのグローバル変数へ書き込む。
`apply()` の中の関数は定数をグローバル変数として参照するので、コードを変えなくても新しい値が使われる。
モジュール直下で定数から構築した辞書やリストには反映されないので、これらは `apply()` の中で構築する。

| 宣言の項目 | 内容 |
|---|---|
| `type` | `bool` / `int` / `float` / `str` / `choice` |
| `default` | コードの定数と同じ値（§3.8.3） |
| `values` | `choice` の選択肢 |
| `min` / `max` / `allow_null` | 数値の範囲 / 未指定（null）を許可するか |
| `label` / `note` | 表示名と説明。`{"ja": …, "en": …}` |
| `cost` | 有効にすると増える LLM の使用量（形式は `label` と同じ）。設定画面が説明の下に警告の色で表示する。先頭の「⚠ LLM の使用量が増える: 」は `modtool.cost_line` が付けるので、増える条件・リクエストの回数・トークン数の目安だけを書き、`note` には同じ内容を書かない |
| `group` | 任意の見出し（形式は `label` と同じ）。連続する同じ見出しの項目が1つのグループになる。エラーメッセージでは、`config.full_label` が `見出し / 名前` の形式にする |
| `value_labels` | `choice` の選択肢の表示名。`{値: 表示名}`。保存されるのは表示名ではなく値（`config.choice_text` / `config.choice_value` で相互に変換する）。選択肢に無い値の表示名は無視され、`check_mods.py` が報告する |
| `value_images` | `choice` の選択肢の例の画像。`{値: 画像}`。画像は MOD のフォルダからの相対パスで、言語ごとに分けるなら `{"ja": …, "en": …}`。設定画面が欄の下に並べて選択中の値を枠で囲み、画像を押すと大きい画像を別のウィンドウで開く。書くのは大きい画像（1120×630 の PNG）で、同じ場所に縮小した画像（312×176）を `<名前>_small.png` として置く（tkinter は滑らかに縮小できない）。画像が無いと `check_mods.py` が報告する |

| 状況 | 挙動 |
|---|---|
| 保存 | 既定値と違う値だけを `settings/mod_settings.json` に書く。既定値に戻すと、その項目を削除する。`mods/` には書かない |
| GUI の空欄 | `int` / `float` は未指定、`str` は空文字列として扱う |
| 解釈できない値 | 既定値を使い、ログに記録する |
| 宣言した名前の定数がコードに無い | 値を書き込まず、WARN をログに記録する |

既定値は MOD なしのゲームの値にする（徒歩90日、馬車1000G など）。
`-1` で「ゲームの値のまま」を表さない（GUI で実際の値が分からない）。
コードにゲームの元の値を保持し、設定値がそれと同じ項目を変更しないことで「無効」を表す（`314_`）。

### 3.8.2 宣言できない設定

辞書やタプルは宣言しない（1行の入力欄では、JSON を手で書く必要がある）。
プレイヤーの体験に関わる設定なら、宣言できる型の項目に分割する。
例えば施設別の発生率は、`CHANCE_INN` / `CHANCE_GUILD` のような `float` の項目に分割して宣言し、`apply()` の中で辞書 `CHANCE_BY_TYPE` を構築する。

### 3.8.3 既定値は2か所に書く

実行時に使われるのはコードの定数で、GUI が表示するのは `mod.json` の `"default"`（GUI は MOD のコードを import しない）。
2つの値の不一致は `check_mods.py` が報告する。

## 3.12 MOD 同梱の設定画面（`"tool"`）

曲を一覧から選ぶ、セーブを読んで NPC を選ぶ、のような設定には、MOD が専用の画面を用意する。
`mod.json` に `"tool"` を宣言すると、設定画面の「設定…」は、宣言した設定の画面の代わりに専用の画面を開く。

```json
"tool": {"entry": "tool.py",
         "label": {"ja": "戦闘BGMを選ぶ", "en": "Choose battle BGM"},
         "note":  {"ja": "…", "en": "…"}}
```

| 項目 | 内容 |
|---|---|
| `entry` | MOD フォルダからの相対パス。必須（無ければ `"tool"` の宣言全体を無視し、WARN をログに記録する） |
| `label` / `note` | 表示名と説明。片方の言語だけを書くと、もう片方の言語でも同じ文を使う |
| 起動 | 別プロセスで `[sys.executable, <MOD>/tool.py]` を実行する。`cwd` は MOD のフォルダ。`tool.py` は通常の tkinter スクリプトでよい |
| 渡される環境変数 | `IML_ROOT`（配布フォルダ）/ `IML_STATE_DIR` / `IML_GAME_DIR`（未設定なら空）/ `IML_MOD_SETTINGS`（`mod_settings.json` のパス） |
| `"settings"` との併用 | 両方宣言してよい。「設定…」は同梱の画面を開くので、宣言した設定もその画面で編集できるようにする |

### `tool.py` の先頭に書くコード

```python
MOD_DIR = os.path.dirname(os.path.abspath(__file__))
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # 最初に見つかった候補だけを追加する（両方を先頭に挿入すると、後から挿入した3階層上の候補が IML_ROOT より優先される）
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import modtool  # noqa: E402
```

3階層上の候補は省略しない。
環境変数なしで直接起動した場合（`python runtime/mods/322_battle_bgm/tool.py`）と、`IML_ROOT` の下に `tools\` が無い場合に、この候補が使われる。
`_IML_ROOT` が空のときに候補へ追加すると、相対パスの `"tools"` になり、MOD 自身の `tools\` から import する可能性がある。

### `modtool` の関数

フォルダの場所の取得・設定の読み書き・ウィンドウの位置と大きさの保存・配色は `tools\modtool.py` を使い、画面ごとに実装しない。
`modtool` は状態を保持しないので、`MOD_DIR` を毎回渡す。

| 目的 | 呼び出す関数 |
|---|---|
| フォルダの場所の取得 | `modtool.locate(MOD_DIR)` → `(root, state_dir, game_dir)`。環境変数が無ければ、`MOD_DIR` の位置と `settings/gui.json` から求める |
| 設定の宣言と既定値 | `modtool.decls(MOD_DIR)` / `defaults(MOD_DIR)` |
| 設定の読み書き | `modtool.load_settings(root, MOD_DIR)` / `save_settings(root, MOD_DIR, values)`。`mod_settings.json` が存在するのに読み込めない場合は書かない（他の MOD の設定を消さないため） |
| ウィンドウの位置と大きさの復元・保存 | `modtool.restore_window(root, MOD_DIR, win)` / `save_window(root, MOD_DIR, win)` |
| JSON の書き込み | `modtool.write_json(root, path, data)`。書き込みの途中でプロセスが異常終了しても、ファイルは壊れない |
| JSON の読み込み | `modtool.read_json(path)`。ファイルが無い・壊れている・辞書でない場合は、空の辞書を返す |
| 書き込む前の確認 | `modtool.json_unreadable(path)`。ファイルが存在するのに辞書として読み込めなければ `True` を返す。`True` なら書き込まない |
| 配色とフォント | `modtool.setup_theme(win, root)`（戻り値は `gui` モジュール）/ `text_style(theme)`（`tk.Text` 用） |
| ディスクのセーブ | `modtool.saves_module(mod_dir=MOD_DIR)`（＝`instantale_modloader.saves`。[§5.16](game-data.md#516-セーブと-world_datajsoninstantale_modloadersaves)） |
| `state\` のフォルダ名 | `modtool.state_dirname(MOD_DIR)`。MOD の名前から番号を除いたもの |
| 曲の試聴 | `modtool.preview_bar(parent, pick)`。`pick()` は `(絶対パス, 名前)` を返す。mp3 と wav を再生できる。1つのウィンドウに1つだけ配置する |
| 宣言した設定の画面 | `modtool.SettingsWindow(MOD_DIR, geometry=, minsize=, subtitle=)`。ウィジェットは `win.outer` に追加し、入力欄は `win.form(parent, keys)` で作り、最後に `win.finish(get_values, set_values)` を呼び出す |
| 下部の欄（既定に戻す・保存・閉じる・未保存の確認） | `modtool.SettingsFooter`。`win.finish` が作成する。画面に入力欄が無い項目は、ファイルの値のまま保存する。設定以外に保存するデータは、`before_save` / `after_save` / `extra_dirty` で追加する |
| 入力欄・スクロールする枠 | `modtool.Form(parent, decls, note_of)` / `scrollable(parent)` |
| `state\` の記録を表示するタブ | `modtool.RecordsPage(notebook, window, state_dir, dirname, describe)` / `state_files(state_dir, dirname)` |
| 閉じる・切り替える前の未保存の確認 | `modtool.close_window(win, root, MOD_DIR, dirty, save)` / `confirm_unsaved(win, dirty, save, 確認の文)`。`save()` は、保存できたら真と評価される値を返す |

### 共通モジュールを変更したときの確認

`modtool.py` か `instantale_modloader.saves` を変更したら、すべての設定画面を実際に開いてスクリーンショットを撮る。

```
python tools/check_tool_screens.py              開いて撮影する（python と pythonw の両方）
python tools/check_tool_screens.py --window     ウィンドウの位置と大きさの保存と復元（最大化して閉じ、開き直す）
python tools/check_tool_screens.py --only 322   名前に 322 を含む MOD だけを対象にする
```

- ツールが自動で判定するのは、画面が開いたか・異常終了しなかったか・ウィンドウの寸法が正しいかだけ。表示の内容は `out\tool_screens\` のスクリーンショットを目視で確認する
- `tools\tests\` と CI では、別プロセスでの起動と `pythonw` での動作を確認できない。`pythonw` では `sys.stderr` が `None` なので、書き込むと例外が発生し、何も表示せずにプロセスが終了する
- `tools\` に新しいファイルを追加したら、`make_dist.bat` の許可リストにも追加する。追加しないと、配布 zip でだけ「設定…」を押しても画面が開かない

### 3.12.1 設定の2段階化（一括とワールド個別）

世界ごとに異なる値を設定できるようにするには、宣言（§3.8）を残したまま、同梱の画面に「ワールド個別設定」のタブを追加する。

| 段階 | 適用範囲 | 保存先 |
|---|---|---|
| 一括設定 | 全ワールド | `settings\mod_settings.json` |
| ワールド個別設定 | その世界だけ | `state\<MOD 専用の名前>\<世界名>.json`（[§3.11](files.md)） |
| セーブと同じ期間だけ保持する記録（設定ではない） | その世界のその主人公だけ | `state\<MOD 専用の名前>\<世界名×主人公名>.json`（`state.playthrough_key`。[§5.4](state.md)） |

`tool.py` に書くのは、「`tool.py` の先頭に書くコード」と `modtool.world_settings_main(MOD_DIR)` の呼び出しだけでよい。
画面は `mod.json` の `name` / `description` / `settings` から構築される（実装例は `314_area_move_custom`）。
ゲームの実行中は、`state.WorldSettings`（[§5.4](state.md)）が、一括設定の値を現在の世界の個別設定の値で上書きして返す。

| 追加する対象 | 実装方法 |
|---|---|
| 表示専用のタブ | `build_world_settings_window(MOD_DIR, extra_tabs=関数)`。`関数(tabs, root_dir)` がタブを追加する（`128_item_image_variety`） |
| 1行の値を表で編集する欄 | `build_world_settings_window(MOD_DIR, editors={設定名: 関数})`。`関数(親, StringVar)` が返すウィジェットを、入力欄の代わりに配置する（`345_date_display`） |
| 項目を行と列に並べる画面 | 独自の画面を実装し、設定の読み書きや `Form` は `modtool` を使う（`331_facility_investment`） |

- 個別設定のファイルには、一括設定と違う項目だけを書く。すべて同じならファイルを削除する。これにより、一括設定を後から変えたときも、個別に設定していない項目は新しい値になる
- 世界は `state.world_key(app)` で識別する。フォルダ名でもセーブのファイル名でもない（GAME.md [§2.7](../game/world-save.md#27-世界のデータ構造)）
- 一括設定の値を、`sys` の属性などモジュールの外に保持しない。注入のたびにモジュールが作り直され、宣言した設定の値は、新しいモジュールのグローバル変数にだけ書き込まれる

検査は `test_world_settings_tool.py` と `test_modtool.py`。
