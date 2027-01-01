# HUD と人物欄

## 3.3.15 画面左下の一覧（`hudicons`）

ゲームは、能力値の欄の下端に4つのアイコンを表示する（GAME.md [§2.34](../game/ui.md#234-画面左下のアイコンの列icon_button_layout)）。
ローダは、その右に MOD 用のボタンを1つだけ追加する。このボタンを押すと、MOD の画像と名前の一覧が開く。
MOD は、この一覧に行を登録する。

### 画面を開くボタンの配置場所

| 表示する内容 | 配置場所 | 例 |
|---|---|---|
| MOD が独自に管理する情報の画面（いつでも参照する状況） | この一覧の行だけ | `338_` の各地の出来事、`317_` の評判 |
| ゲームの表示を再表示・拡大する機能 | その表示の隣 | `113_` の本文の欄を広げるボタン |
| 表示中の対象への操作 | その表示の隣 | `335_` の立ち絵の再生成 |
| 特定の施設やフェーズに関連する画面 | その施設やフェーズの選択肢（[§3.3.14](choices.md)） | `334_` の闘技場 |

### 使い方

```python
hudicons.add(ctx, key, on_press, strokes=None, images=None, order=0, write=None, label=None, visible=None)
hudicons.notify(key, on=True, playthrough=None)   # 未確認の通知があることを示すマークの設定・解除
hudicons.withdraw(key)                            # 行の登録とマークを解除する
```

| `add` の引数 | 内容 |
|---|---|
| `key` | 登録の名前。同じ `key` で登録すると前の登録を置き換え、マークは維持する |
| `on_press(app)` | 行を押したときに呼ばれる関数。一覧が閉じ、マークが解除された後に呼ばれる。押した後の効果音は MOD が決める |
| `images` | `(通常時, ホバー時, 押下時)` の画像のパス。1枚目を、ゲームのアイコンと同じ大きさで行の先頭に表示する |
| `label` | 行の名前。省略すると `key` |
| `order` | 行の表示順。小さいほど上で、同じなら `key` の順 |
| `visible(app)` | 偽と評価される値を返す間は、行を表示しない。ボタンを配置するときと一覧を開くときに呼ばれる |
| `strokes` | 旧形式の引数。行には表示されない |

- 翻訳する名前は関数で渡す（`label=lambda: t(TITLE)`）。一覧を開くたびに関数が呼ばれ、その時点の言語の名前になる（[§5.17](i18n.md)）。文字列で渡すと、`apply()` の時点の言語で固定される。関数が例外を送出したときは、最後に取得できた文字列（無ければ空文字列）を表示する
- `notify` はバックグラウンドスレッドから呼び出してよい。マークがある間、MOD 用のボタンと行に赤い点を表示する。行を押すと消える
- `notify` には `playthrough=state.playthrough_key(app)` を渡す。その周回をプレイしている間だけ点を表示する。省略するとどの周回でも表示するので、世界 A の通知が世界 B でも表示される
- 画像はゲームのアイコンの絵柄に合わせる。32×32 の色つきのドット絵で、彩度の低い色と暗い輪郭を使い、ホバー時は白い輪郭、押下時は白いシルエットにする。幅 1280 の画面では 26px で表示されるので、絵を 28 ドット前後まで大きく描き、細い線に頼らない。白黒の線画は、ゲームのアイコンと絵柄が合わない。画像を生成するツールは `tools\draw_hud_icons.py`

次の関数は、主にローダと検査が使う。

| 関数 | 動作 |
|---|---|
| `settle()` | 無効になった世代の登録を解除し、アイコンを再配置する。ローダが注入の終わりに呼び出す |
| `remove_all()` | 登録・マーク・ボタン・ハンドラをすべて解除し、ゲームの4つのアイコンを元の位置へ戻す。ローダを取り外すときに呼び出す |
| `menu_entries(app=None)` | 一覧に表示する登録を、表示順で返す。有効な世代の登録で、`visible` が真と評価されるものだけを含む |
| `label_text(entry)` | 行の名前を返す。`label` が関数なら、その都度呼び出して取得する |
| `positions(left, count, layout_width, icon_width)` | 等間隔に配置するための x の比率を返す |

### 設計の理由

| 設計 | 理由 |
|---|---|
| MOD の数に関係なくボタンは1つにする | MOD ごとにボタンを配置すると、1280×720 では6つ目でボタンの矩形が重なる |
| 注入の終わりに `settle()` を呼び出す | 登録した MOD をすべて OFF にすると `add` が呼ばれず、何も開かないボタンと、右へずれた4つのアイコンが残る |
| 画像の見える部分（不透明で、暗い背景と区別できる明るさの画素）どうしの間隔を等しくする。測定するのは通常時の画像だけ | ホバー時の画像で測定すると、マウスの位置によって配置が変動する |
| アイコンの列の幅が変わるたびに位置を再計算する | アイコンの大きさは px で固定され、位置は比率で指定する |
| HUD の再描画の後は、配置に影響する値が変わったときだけ再配置する | `update_button_texts` は約0.3秒ごとに呼ばれる |
| ウィンドウやアイコンの列へのバインドは1つだけにし、前の世代のバインドは解除する | 解除しないと、再注入の後も前の世代の処理が実行される |
| ホバーの状態を、ローダが MOD 用のボタンに通知する | ゲームの HUD は、ゲームの4つのアイコンにしか通知しない（GAME.md [§2.34](../game/ui.md#234-画面左下のアイコンの列icon_button_layout)） |
| 一覧は透明な `ModalView` の中に表示し、ESC は `on_keyboard` で処理する | 押下も ESC も、下にあるゲームの画面に渡さない。`auto_dismiss=False` の `ModalView` は ESC を処理しない（Kivy 2.3.0） |
| 点の位置を `x + width` / `y + height` で計算する | `pos` の変更通知の中では、`right` / `top` が移動前の値を返す（VERIFICATION.md [§3.99](../verification/3.99.md)） |

検査は `test_hudicons.py` と `test_town_incidents.py`（配置の比率）。

## 3.3.37 HUD の再描画後の処理（`hud`）

本文・選択肢が再描画された後と、人物欄が開閉された後に、MOD の処理を実行する。
`hud` は変数名と重複しやすいので、別名で import する。

```python
from instantale_modloader import hud as hud_window

hud_window.on(owner, ctx, (hud_window.TEXT, hud_window.BUTTONS), after=fn, write=write)   # 本文・選択肢が描画された後
hud_window.on(owner, ctx, (hud_window.SHEET,), after=fn, write=write)                    # 人物欄が開閉された後
hud_window.settle_text(hud, write=write)     # 次のフレームで、本文の高さをゲームの関数に再計算させる
hud_window.sheet_open(hud)                   # 人物欄が開いていれば True
```

| 種類 | フックする関数 | `call.value` |
|---|---|---|
| `TEXT` | `InstanTaleHUD.update_display_text(self, instance, value)` | 本文 |
| `BUTTONS` | `InstanTaleHUD.update_button_texts(self, instance, value)` | 選択肢の文字列のリスト |
| `SHEET` | `InstanTaleHUD.toggle_character_sheet_visibility` | None |

`call.obj` は HUD、`call.app` は実行中の app、`call.instance` は引数の `instance`（`SHEET` は None）。
`before` / `after` の書き方は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) と同じ。
`enter` / `leave` は受け取らない。

- `TEXT` は、本文が1文字表示されるごとに呼ばれる。負荷の高い処理を登録しない
- 行間・折り返し幅・本文を変更した後は、`settle_text` を呼び出す。`update_label_height` を MOD が直接呼び出すと1文字ごとに計算が増え、`texture_update()` を呼び出すとラベルのテクスチャが1文字ごとに再生成される（[§6.2](../TECH.md#62-ゲームの画面と選択肢)、GAME.md [§2.3](../game/ui.md#23-選択肢を変える手順)）
- `settle_text` の予約は、同じ HUD に対するものなら、どの MOD から呼び出しても1つに統合される。予約したら `True`、既存の予約に統合したら `False` を返す。予約から1秒（`hud.SETTLE_STALE_SECONDS`）を過ぎても実行されていなければ、次の呼び出しで予約し直す。Kivy が無い環境では、その場で実行する
- `orig` を呼び出さずに値を返すなど、前後の処理で表せない実装は、MOD が自分でフックする（`118_` の打ち切り）

ラッパーは、最初に登録した MOD が適用されるときに設置され、一番外側には設置されない。
一番外側に設置すると、`118_` が止めている後処理が、打ち切りの最中も1文字ごとに実行される。

検査は `test_window_c6.py`。

## 3.3.38 能力値の欄の書き換え（`status_text`）

画面左の能力値の欄は、改行で区切った1つの文字列で、ゲームが `InstanTaleHUD.update_status_texts(self, instance, value)` に渡して描画する（GAME.md [§2.29](../game/language.md)）。
MOD は、文字列を受け取り、書き換えた文字列を返す関数を登録する。

```python
status_text.on(owner, ctx, fn, order=0, after=None, write=write)    # apply() の中で
fn(text, app) -> None    # 変更しない（次の MOD には同じ文字列が渡る）
             -> str      # この文字列に差し替える（次の MOD にはこの文字列が渡る）
after(call)              # 描画の後に呼ばれる
status_text.repaint(app)     # 現在の status_texts で再描画する（すべての書き換えを適用する）
status_text.off(owner)
```

| `after` の `call` | 内容 |
|---|---|
| `call.obj` / `call.app` | HUD / 実行中の app |
| `call.value` | ゲームが渡した元の文字列 |
| `call.text` | すべての `fn` を適用した後の文字列 |
| `call.status_label` | 能力値の欄のラベル。取得できなければ None |
| `call.result` | `orig` の戻り値 |

- `fn` は `order` の小さい順に呼ばれる。同じなら登録の新しい順。`after` はその逆の順
- 文字列でない `value`（画面の構築が完了する前の呼び出しなど）も `fn` に渡される。型は `fn` の中で確認する
- ゲームは、欄の文字列が変わったときしか再描画しない（GAME.md [§2.13](../game/items.md#213-インベントリのグリッド)）。装備や日数のように、`fn` の戻り値だけが変わる場合は `repaint(app)` を呼び出す。再描画したら `True` を返し、HUD か文字列を取得できなければ何もしない
- `fn` と `after` の例外はログに記録し、その MOD は何もしなかったものとして処理を続ける
- `orig` の後もラベルが元の文字列のままなら、ローダが書き換え後の文字列をラベルに直接代入する。ゲームが `value` を使わないビルドに対応するため

ラッパーを設置する位置は `hud` と同じ。
検査は `test_window_c6.py`。

## 3.3.43 人物欄のボックスの項目（`sheet_text`）

人物欄のスキルのボックスと健康状態のボックスに、MOD の行を追加する。
ボックスを描画するのは `121_` で、`121_` が有効でなければ項目はどこにも表示されない（MOD なしのゲームにはスキルのボックスが無い）。
この API は登録の一覧だけを管理し、何もフックしない。

```python
sheet_text.on(owner, ctx, fn, section=sheet_text.SKILLS, order=0, write=write)    # apply() の中で
fn(app, character) -> None             # 表示しない
                   -> 項目 / [項目, …]
# 項目 = {"line": "格闘 ★1(21/60)",
#         "detail": {"name": "格闘の熟練 ★1", "effects": ["素手の攻撃 +33", …], "text": "説明の文"}}
rows = sheet_text.entries(app, character, sheet_text.SKILLS)    # 描画する側が呼ぶ。[{"owner", "line", "detail"}, …]
sheet_text.off(owner)                                           # section を省略すると SKILLS
```

| ボックス | 登録する内容 |
|---|---|
| `SKILLS` | スキル名の後に表示する行 |
| `STATUS` | 現在有効な良い効果。1行に複数の効果を並べて表示するので、`line` は効果の名前だけにし、値と説明は `detail` に書く |

| 項目のキー | 内容 |
|---|---|
| `line` | ボックスに追加する1行。空なら項目全体を無視する |
| `detail` | マウスカーソルを重ねたときの説明 `{"name", "effects", "text"}`。省略できる |
| `detail["effects"]` | 効果の行。文字列か、`{"text", "condition", "tone", "bullet"}` の辞書。`text` の無い効果は除外する |

- `character` は人物欄に表示中のキャラクターで、主人公とは限らない。表示の対象外のキャラクターには None を返す
- 表示順は `order` の小さい順、同じなら登録の古い順
- 未定義のボックス・関数でない `fn`・数値でない `order` を渡すと、登録時に例外が発生する（ボックスは `ValueError`、ほかは `TypeError`）
- `fn` が例外を送出したときは、その MOD の項目が無いものとして処理を続ける。WARN は登録元（`owner`）ごとに1回だけ記録する
- 状態異常は `STATUS` に登録しない。`121_` が `Character.status` から取得し、良い効果と悪い効果を `battle_effects.boons` で分けて表示する

キャラクターの状態を表示する MOD（`121_`・`415_`）が使う名前と怪我の取得も、`sheet_text` にある。

| 関数 | 戻り値 |
|---|---|
| `injured_parts(character.body_parts)` | 怪我のある部位 `[(部位, 段階, 怪我の重さ), …]` |
| `part_name(部位)` / `stage_name(部位, 段階)` | 部位・段階の表示名 |
| `ability_name(能力値)` / `element_name(属性)` | 能力値・スキルの属性の表示名 |

- 表示名は画面の言語で返す。表に無い値は、渡した値のまま返す

検査は `test_sheet_text.py`（登録）と `test_ui_character_sheet.py`（描画する側）。
