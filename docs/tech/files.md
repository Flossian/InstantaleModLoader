# 3.11 書き込み先とログ（`out/` と `state/`）

MOD が書き込んでよいのは、配布フォルダの下の `out/` と `state/` だけ。
どちらに保存するかは、「ファイルを削除されたときに何が失われるか」で決める。

| 場所 | 保存するもの | 削除したときの影響 | パスの取得 |
|---|---|---|---|
| `out/` | ログ・調査の出力・`status.json` | ゲームの進行に影響しない | `ctx.out_path("road_travel.log")` |
| `state/` | プレイの継続に必要なデータ（移動の途中の状態・依頼の出所・NPC の記録） | MOD の進行状況が失われる | `ctx.state_path("road_travel.json")` |
| `settings/` | 選択した設定。ローダと設定画面が書き込む（[§3.8](settings.md#38-gui-から変えられる設定ctxconfig)） | 設定が既定値に戻る | |

- `out_path` と `state_path` は、親フォルダを作成してからパスを返す
- `state_path` は、ファイルが `state/` に無く、同じ名前のファイルが `out/` にあれば、`state/` へ移動する
- ほかの MOD のデータを読むだけのときは、`os.path.join(ctx.state_dir, ...)` でパスを作る。`state_path` を使うと、相手の MOD を OFF にしている環境の `state/` に空のフォルダが作成される
- 世界ごと・主人公ごとのデータは、パスを自分で作らずに `state.WorldStore` を使う（[§5.4](state.md)）

MOD のデータは、ゲームのセーブに独自の項目として追加せずに、`state/` へ保存する。
NPC のデータは項目の順序が固定されていて追加できず（GAME.md [§2.23](../game/npc.md#223-npc-を作る)）、ほかのデータでも、追加した項目がセーブとロードの後に残る保証が無い。

## 保存場所の宣言（`"state"` と `"state_lifetime"`）

`state/` に書き込む MOD は、保存場所を `mod.json` に宣言する。
`state/` からの相対パスを `/` 区切りで書く。

```json
"state": ["npc_profiles", "musics/battle", "road_travel.json"],
"state_lifetime": {"npc_profiles": "save"}
```

| キー | 用途 |
|---|---|
| `"state"` | 設定画面の右クリックメニューの「state/ を開く」で開く対象。存在するものだけを開く |
| `"state_lifetime"` | `"save"` を指定すると、新しい主人公を始めたときに、世界名だけをキーとするその世界のファイル（`<世界>.json`）も退避する（[§5.4](state.md)）。既定は `"world"`（世界ごとの設定。退避しない） |

- `"save"` を指定するのは、内容がセーブと同じ寿命を持つデータ（その主人公との会話から記録した内容、通算日数）。ローダは内容を解析しないので、設定か記録かを宣言で伝える
- 主人公ごとのファイル（`<世界>×<主人公>`）は、宣言が無くても退避する
- 宣言するのは、その MOD が所有するデータだけ。読むだけのほかの MOD のデータと、ローダのデータ（`modfacility` / `modnpc` / `choices`）は宣言しない

`check_mods.py` は、`state/` の外を指す宣言、MOD のソースに文字列として存在しない名前、`"state"` に含まれない `"state_lifetime"`、`save` / `world` 以外の値を問題として報告する。

## 3.11.1 データの読み書き

永続化するデータは `ctx.write_json()` で書き、`ctx.read_json()` で読む。

| 関数 | 戻り値と挙動 |
|---|---|
| `ctx.write_json(path, data, indent=1)` | 書き込みに成功したら `True`、失敗したらログに記録して `False` を返す。例外は送出しない |
| `ctx.write_text(path, text)` | 同上。JSON 文書1つではないテキストに使う |
| `ctx.read_json(path, default=None)` | ファイルが存在しなければ `default`。存在するが読めなければ、ログに記録して `default` を返す。BOM 付きの UTF-8 も読める |

`open(path, "w")` は、開いた時点でファイルの内容を消去する。
書き込みの途中でゲームのプロセスが終了するとファイルが破損し、読み込み側が空のデータとして扱って次の保存で上書きすると、データがすべて失われる。
独自の `open` と、対象の広い `except` で `{}` を返す実装も同じ問題を持ち、一時的に読めなかっただけのデータを空のデータで上書きする。

GUI の操作の結果を書き込む関数（`config._save_settings_json` / `gui.write_order`）だけは、失敗すると例外を送出する。
`False` を返すだけでは、呼び出し側が失敗を見落とし、保存に成功したように表示されるため。

| 実装 | 理由 |
|---|---|
| 同じフォルダの一時ファイルに書き、`flush` と `fsync` の後に `os.replace` で置き換える | `fsync` を省略すると、電源断のときに、置き換えは完了しているが内容は空のファイルが残ることがある |
| 一時ファイルの名前は、書き込みのたびに変える | 名前を固定すると、同じファイルへの2つの書き込みが重なったときに、書き込み途中の内容で元のファイルが置き換わることがある |
| `PermissionError` は、短い間隔で数回再試行する | Windows では、ほかの処理がファイルを開いている間は置き換えられない |

## 3.11.2 ログ

MOD のログは `modloader.log`（`ctx.log`）に書かず、MOD 専用のファイルに書く。

```python
write = ctx.logger("quest_offer.log")                # [時刻] 本文
write = ctx.logger("bgm.log", tag="[BGMFIX]")        # [時刻] [BGMFIX] 本文
write = ctx.logger("item_detail.log", stamp=False)   # 本文だけ
```

| 関数 | 用途 | 出力先 |
|---|---|---|
| `ctx.logger(name, …)` | 人が読むためのログ | `out/<name>` |
| `ctx.jsonl(name)` | 集計用の記録。`record({...})` で1行に1件の JSON を追記する。JSON に変換できない値は文字列に変換する | `out/<name>` |
| `ctx.once(write, …)` | 同じキーの行を1回だけ書く | 渡した `write` |
| `ctx.warner(tag)` | 同じキーの警告を1回だけ書く。`warn_once(キー, 本文)` | `modloader.log` |

どの関数も、書き込みに失敗しても例外を送出しない。
`logger` と `jsonl` は内部でロックを取得するので、複数のスレッドから呼んでよい。
`out/` の `*.log` と `*.jsonl` は、注入のたびに1世代前のファイルとして改名される（[§1.5](architecture.md#15-ログの世代管理)）。

### `ctx.logger` の引数

| 引数 | 既定 | 動作 |
|---|---|---|
| `tag` | None | 時刻と本文の間に挿入する文字列。区切りの記号も含めて渡す |
| `stamp` | True | 時刻を付けるかどうか |
| `label` | MOD のフォルダ名 | 書き込みに失敗したときに `modloader.log` に出力する名前 |
| `cap` | None | 書き込む行数の上限。毎フレーム呼ばれる関数からのログに使う |
| `cap_notice` | None | `cap` を超えた最初の1行の代わりに、1回だけ書く行 |
| `dedup` | False | 直前と同じ本文なら書かない |
| `unrepeated` | False | これまでに書いた本文のどれかと同じなら書かない。設定の要約のような定型の行に使う。記録する本文の数に上限が無いので、毎回異なる本文には使わない |
| `span` | `"apply"` | `cap` の行数と、`dedup` / `unrepeated` の比較用の記録を保持する期間。`"injection"` は、再適用（[§3.4](lifecycle.md#34-まだ存在しない対象を待つ保留と再適用)）をまたいで、次に注入するまで保持する |
| `span_key` | None | `span="injection"` のとき、同じ MOD・同じ `name` のログを別々に数えるためのキー |

判定の順は `dedup` → `unrepeated` → `cap`。
比較の対象は、時刻と `tag` を付ける前の本文。書かなかった行は `cap` の行数に含めない。

```python
summary = ctx.logger("my_mod.log", span="injection", unrepeated=True)   # 設定の要約。再適用のたびに繰り返さない
note = ctx.logger("my_mod.log", cap=200, span="injection",
                  cap_notice="note: 200 行を超えたので以降は書かない")
```

`"apply"` では、再適用のたびに `cap` の行数がリセットされ、設定の要約も再び書かれる。
`"injection"` の記録は、手動で注入し直すと消える。
注入をまたいで保持するデータは、`state.process_store`（[§5.4](state.md)）に保存する。

### `ctx.once` の使い方

```python
warn_once = ctx.once(write, prefix="WARN ")                 # write は ctx.logger の戻り値
warn_once(("area", area_id), "cannot place the house in {}".format(area_id))   # キーと本文を別に渡す
note_once = ctx.once(write, limit=200)
note_once(line)                                             # 本文を省略すると、キーがそのまま本文になる
warn_once.forget(("area", area_id))                         # 解消後に再発したら、もう一度書く。引数を省略すると全キーが対象
```

| 引数・戻り値 | 動作 |
|---|---|
| `prefix` | 本文の前に付ける文字列。区切りの空白も含めて渡す |
| `limit` | 記録するキーの数の上限。超えると、記録をすべて消去してから記録し直す。既定は無制限 |
| `store` | 記録したキーを保存する集合（`set`）。既定は新しい集合。注入をまたいで保持するときは、MOD が `sys` の属性に保存した集合を渡す |
| `fn(key, text=None)` | 書き込んだら `True`、記録済みのキーか、書き込みに失敗したときは `False` |
| `fn.forget(*keys)` / `fn.seen` | キーの記録を消去する / 記録したキーの集合 |

キーは文字列かタプルにする。
本文に毎回変わる数値が含まれていても、キーが同じなら1回しか書かない。
`dedup` と異なり、2種類の行が交互に渡されても、それぞれ1回しか書かない。
