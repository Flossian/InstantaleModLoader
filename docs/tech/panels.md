# MOD のウィンドウ

## 3.3.17 ウィンドウのコンポーネント（`panels`）

黒の背景、灰白の枠、ゲームの本文と同じフォントで、MOD のウィンドウを描画する。
見出し・閉じるボタン・背景と枠・開くときの効果音は `open_window` が用意し、MOD は本文だけを構築する。
画面左下の一覧（[§3.3.15](hud.md#3315-画面左下の一覧hudicons)）から開くなら `panels.Toggle` と組み合わせる。

```python
from instantale_modloader import panels

def build(kit):                              # 本文のウィジェットを返す
    card = kit.card()
    card.add_widget(kit.head("名前", sub="添え", badge=("友好", (0.4, 0.8, 0.6, 1)), caption="主人公への態度"))
    card.add_widget(kit.labeled("見出し", "内容"))
    return kit.flowing([card])

view = panels.open_window(app, "題", build, subtitle="現在地　…", on_dismiss=fn, log_exc=ctx.log_exc)
```

`subtitle` は文字列か `[(文, 色 or None)]` のリストで、色が None の部分は薄い色の文字になる。
`subtitle_inline=True` なら、見出しと同じ行の右側に表示する（既定は下の行）。

### `kit` のウィジェット

| 関数 | 内容 |
|---|---|
| `kit.label(文, 大きさ, 色, wrap=True, use_markup=False)` | 文字列のラベル。大きさは `TITLE` 1.5 / `NAME` 1.25 / `BODY` 1.0 / `META` 0.85 / `TICK` 0.75（ゲームの本文が 1.0） |
| `kit.line(文, 大きさ, 色, halign="left", height=None, use_markup=False, fit=False)` | 1行だけの文字列。親の幅に合わせ、はみ出す部分は末尾を「…」にして切る。`fit=True` なら、幅を文字列に合わせて切らない |
| `kit.rule(色, upright=False)` | 区切りの細い線。`upright=True` なら縦に引く |
| `kit.chip(文, 幅, 高さ, 色)` | 項目名の枠。薄い背景の中央に文字列を表示する |
| `kit.text_width(文, 大きさ, use_markup=False)` / `kit.line_height(大きさ)` | 1行で描画したときの幅 / 1行の高さ（px） |
| `kit.card()` | 枠で囲んだカード。追加したウィジェットを縦に並べる |
| `kit.head(名前, sub=補足, badge=(文字列, 色), caption=バッジの見出し, wrap_sub=False)` | カードの上段。`wrap_sub=True` なら、長い補足を右のバッジの手前で折り返す |
| `kit.labeled(見出し, 内容, 色)` | 薄い色の見出しと内容の1行 |
| `kit.gauge(段階の名前のリスト, 現在の段階, 色, lit=fn)` | 段階を示すゲージ。`lit(i)` が真と評価される値を返した段階は、暗くした色で塗りつぶす |
| `kit.meter(割合, 色, left=左の補足, right=右の補足)` | 段階の無い量（期限など）を示すバー |
| `kit.barred(文字列のウィジェット, 色)` | 左端に縦線を付ける（引用・注意の行） |
| `kit.dated(日付, 内容のウィジェット)` | 左に一定の幅で日付を表示する |
| `kit.section(見出し, ウィジェットのリスト, 空のときの文)` | 見出しつきの枠。内容はスクロールする |
| `kit.flowing(カードのリスト)` | 左の列を上から埋め、入り切らないカード以降を右の列に配置する。右の列にも入り切らなければ、右の列だけスクロールする |
| `kit.column()` / `kit.stack()` | 子を縦に並べるコンテナ |
| `kit.scroller(内容)` / `kit.framed(ウィジェット)` | スクロールするコンテナ / 枠を付ける |

### `panels` の関数

| 関数 | 動作 |
|---|---|
| `border(ウィジェット)` | 2px の枠だけを付ける |
| `fill(ウィジェット, 色)` | 背景の塗りだけを付ける |
| `press_box(**BoxLayout の引数)` | 押せる `BoxLayout` を返す。`on_press` / `on_release` をバインドする |
| `image(パス, 大きさ, nearest=True, tint=None)` | 画像のウィジェットを返す。アイテムの画像は `items.shown_image` で表示用の画像に置き換えてから読み込む。画像が見つからなければ None。`nearest=False` なら補間して拡大する |
| `has_image(パス)` | 画像が見つかるか。ファイルと、Kivy の検索先（`resource_add_path`）を調べる |
| `item_box(パス, レア度, 大きさ, mark=None)` | レア度の背景（`ui.paint_rarity`）にアイテムの画像を重ねたコンテナ。`mark` は重ねる枠の色 |
| `cell_px()` | 所持品の1セルの px。通常は 64、縦横比が 1.6 未満のウィンドウ（4:3 など）では 48 |
| `cell_grid(列数, 行数, 1セルの px, spill_from=None)` | アイテムのグリッドのコンテナ（`RelativeLayout`）。`spill_from` 以降の列は、ゲームのグリッドに無い列として枠を暗くする |
| `markup([(文, 色 or キー)], キー→色)` | 語ごとに色を付けた markup の文字列を返す |
| `hover_tip(kit, ウィジェット, 文を返す関数)` | マウスカーソルが重なっている間、markup の文を説明の小ウィンドウに表示する。幅は画面の 32% まで。スクロールで隠れている部分と、上に別の画面が開いている間は表示しない。同じウィジェットに再び呼び出すと文を差し替える。関数はウィジェットが保持するので、関数が画面を参照していても、閉じた画面はメモリに残らない |
| `hide_tip()` | 説明の小ウィンドウを消す。ウィンドウを閉じるときと再描画するときに呼び出す |
| `kinsoku(折り返す Label)` | 句読点と閉じ括弧が行頭に来ないように折り返す。markup のラベルには使わない |
| `settle(画面 or 再構築したコンテナ)` | 配置を外側から順に即時に確定する。`kit` を使わずに文字列のウィジェットを作る画面だけが、`view.open()` の後と内容を再構築した後に呼び出す |
| `settle_soon(ウィジェット)` | 描画の前に `settle` を1回だけ実行するように予約する。`kit` のウィジェットが呼び出す。MOD の画面（`ModalView`）の中だけが対象で、HUD に追加したウィジェットには何もしない |
| `measure(文字列のウィジェット)` | 描画せずに、描画したときの `(幅, 高さ)` を返す。測った後に `text_size` や文字の大きさを変えるウィジェットに使う |
| `draw_now(文字列のウィジェット)` | 即時に描画し、予約済みの描画を取り消して `(幅, 高さ)` を返す。描画した大きさに合わせた後は変更しない文字列（値札・目盛りなど）に使う |
| `measure_text(文, use_markup=False, **Kivy の文字の設定)` | ウィジェットを作らずに、文だけの `(幅, 高さ)` を返す |
| `flow_split` / `tip_pos` / `drop_choice` / `drop_cell` | 位置や列の分割位置の計算だけをする関数。Kivy なしで検査できる |
| `touch_pos(touch)` / `hit(ウィジェット, 位置)` | grab したタッチの、ウィンドウ座標での位置 / その位置がウィジェットの範囲内か |

- Kivy は関数の中でだけ import する。内容を構築するための計算は Kivy に依存しない関数に分け、検査の対象にする
- `use_markup=True` は、語ごとに色を付ける行だけに指定する。アイテムや人物の名前に `[b]` や `[s]` が含まれていると、書式として解釈されて名前から消える。名前を含む行に色を付けるときは `panels.markup` で文字列を作る
- 強調の金色は `panels.GOLD`、グリッドと項目名の枠の色は `CELL_FILL`・`CELL_LINE`・`CELL_SPILL`・`CHIP_FILL`
- 段階の色は MOD が決めて渡す。アイコンは追加せず、文字の大きさ・色・ゲージ・枠で区別できるようにする

### アイテムのドラッグ&ドロップ（`panels.DragDrop`）

```python
mover = panels.DragDrop(kit, ghost=絵を返す関数, on_press=fn, on_drop=fn, home=("grid",), lit=色)
mover.item(アイテムの辞書, 元の場所, size=…, pos=…)    # 押下とドラッグができるアイテムのコンテナ（FloatLayout。絵は MOD が追加する）
mover.zone(名前, ウィジェット, color=枠の Color, lit=色, cells=(列数, 行数, 1セルの px))   # ドロップ先。cells はグリッドのときだけ渡す
mover.clear()                                    # 再描画の前に呼ぶ。ドロップ先は再描画のたびに登録し直す
mover.close()                                    # 画面を閉じるときに呼ぶ
mover.moving                                     # ドラッグ中か
```

アイテムの辞書の `accepts` に、ドロップできるドロップ先の名前を列挙する。
空なら、押せるがドラッグできない。
実装例は `352_` の作業台と `351_` の鍛冶場。

| 操作 | 動作 |
|---|---|
| 押した | `on_press(アイテム, 元の場所)` を呼ぶ。この中で画面を再描画してよい |
| 6upx 以上動かした | `ghost(アイテム)` の絵をタッチの位置に表示し、ドロップできるドロップ先の枠を `lit`（既定は金色）で強調する |
| ドロップできるドロップ先の上で離した | `on_drop(アイテム, 元の場所, ドロップ先の名前)` を呼ぶ |
| ドロップ先からドラッグし、どのドロップ先でもない位置で離した | `on_drop(アイテム, 元の場所, None)` を呼ぶ。取り外しを表す |
| ドロップできないドロップ先の上で離した。`home` からドラッグし、ドロップ先の外で離した。動かさずに離した | 何も呼ばない |

離した位置のセルも必要なら、`on_drop` の代わりに `on_drop_at=fn` を渡す。
`fn(アイテム, 元の場所, ドロップ先 or None, セル or None)` の形で呼ばれる。
セルは `(列, 上からの行)` で、アイテムがドロップ先からはみ出さない位置に補正される。
アイテムの大きさは辞書の `w`・`h`（無ければ 1）。
グリッドとして登録していないドロップ先では、セルは None になる。

### マウスカーソルを重ねたアイテムの詳細（`panels.HoverBox`）

```python
hover = panels.HoverBox(make, mover=mover, on_error=fn)   # 画面ごとに1つ。mover に DragDrop を渡すと、ドラッグ中は表示しない
hover.watch()                                    # 画面を開いたときに呼ぶ
hover.add(ウィジェット, キー, ...)                # 再描画のたびに登録する。重なると make(キー, ...) が返すボックスを表示する
hover.clear()                                    # 再描画の前に呼ぶ。ボックスと登録を消す
hover.close()                                    # 画面を閉じるときに呼ぶ
```

ボックスは、ウィジェットの右側に上端をそろえて表示する。右側に収まらなければ左側に表示する。
`make` が None を返したら、何も表示しない。
`make` の例外は送出せず、ボックスを消して `on_error(例外)` を呼ぶ。
`panels.item_detail(アイテム)` は、ゲームの所持品と同じ詳細のボックスを作る。ゲームにそのクラスが無ければ None を返す。
実装例は `352_` の作業台。

### 押すたびに開閉する画面（`panels.Toggle`）

画面を1つだけ保持し、開いているときにもう一度押すと閉じる。

```python
view = panels.Toggle(store, log_exc=lambda text: ctx.log_exc("town factions: " + text))

def opener(app, on_dismiss):
    return panels.open_window(app, "勢力と情勢", build, on_dismiss=on_dismiss)

hudicons.add(ctx, ICON_KEY, view.on_press(opener), ...)   # on_press(opener) は fn(app) を返す
view.close()                                             # 開いていれば閉じる（ロードのときなどに呼ぶ）
```

| 引数・メソッド | 動作 |
|---|---|
| `Toggle(store, key="view", log_exc=None)` | 開いている画面を `store[key]` に保持する。`store` には `state.process_store` の戻り値（[§5.4](state.md)）を渡す。再注入の後も同じ画面を参照できる |
| `opener(app, on_dismiss)` | MOD が定義する関数。画面を開いて返す。`on_dismiss` は `open_window` へそのまま渡す |
| `toggle(app, opener)` | 開いていれば閉じて None、開いていなければ開いて画面を返す。`app` が None なら開かない |
| `open(app, opener)` | 開いたまま残っている画面を閉じてから開く。開けなければ None を返す |
| `close()` | 閉じる。閉じる画面があったら `True` を返す |
| `current()` | 開いている画面を返す。無ければ None |
| `on_press(opener)` | `hudicons.add` に渡す `fn(app)` を返す。`fn` は押されるたびに `toggle` を呼ぶ |

- メインスレッドから呼び出す
- 開閉に失敗しても例外は送出されず、`log_exc` に1行の文字列が渡される。MOD の名前は含まれないので、上の例のように先頭に付ける。None ならローダのログに記録される
- 画面を開き直した後に前の画面の `on_dismiss` が遅れて呼ばれても、新しい画面への参照は破棄されない

### 設計の理由

| 設計 | 理由 |
|---|---|
| 枠を、4辺それぞれの塗りつぶした矩形で描画する | Kivy の `Line` は、指定した太さと画面上の px が一致しない |
| 背景を不透明にする | 少しでも透過すると、下にある白い文字が読める |
| `kit` が、描画の前に配置を確定する | 確定しないと、文字列が仮の幅（100px）で一度描画されてから再描画される |
| `flowing` は、すべてのカードの高さが確定してから列の分割位置を決める | 2つの列は同じ幅なので、どちらに配置しても高さが変わらず、分割位置が振動しない |
| 説明の表示を判定するハンドラを `Window` に1つだけバインドする | 再注入したときは、前の世代のハンドラを解除してからバインドし直す |
| `DragDrop` が、押されたアイテムへの参照を離すまで保持する | Kivy は grab したタッチの宛先を弱参照で保持するので、再描画すると、離したイベントが届かなくなる |

検査は `test_panels_settle.py`・`test_panels_kinsoku.py`・`test_panels_parts.py`。

## 3.3.19 家と施設のウィンドウ（`holdings`）

購入した家（`330_`）と出資した施設（`331_`）を、ローダが管理する1つのウィンドウに並べて表示する。
2つの MOD はカードの内容だけを渡すので、片方を OFF にしてももう片方は表示される。
ウィンドウは画面左下の一覧（[§3.3.15](hud.md#3315-画面左下の一覧hudicons)）の「家と施設」の行から開く。この行は、どちらかの側が登録されていて、世界をプレイしている間だけ表示される。

```python
holdings.provide(ctx, holdings.HOUSES, build, write=write)       # 家の側。build(app) -> 側の辞書 or None
holdings.provide(ctx, holdings.FACILITIES, build, write=write)   # 施設の側
holdings.notify(playthrough=key)     # 「家と施設」の行に赤い点を付ける
holdings.collect(app)                # {側: 側の辞書 or None}
holdings.subtitle(model, 街の名前)    # 上部に表示する `[(文, 色 or None)]` を返す
holdings.remove_all()                # ローダを取り外すときに呼ぶ
```

側の辞書は次の形式。

```python
{"cards": [カード], "count": 軒数, "income": 受け取れる売上 or None, "here": [現在いる街にある主人公の建物の名前]}
# カード
{"name": 名前, "where": 場所, "badge": (文, 色の段階), "caption": バッジの見出し,
 "meter": {"ratio": 割合, "tone": 色の段階, "left": 左の補足, "right": 右の補足},
 "meter_after": バーの前に配置する行数, "rows": [(見出し, 内容)], "notes": [文],
 "cautions": [(文, 色の段階)], "frame": 枠の色の段階, "title_tone": 名前の色の段階}
```

- 色の段階は `good`・`fair`・`warn`・`bad`・`plain`
- カードの順序は MOD が決める（家は期限の近い順、施設は売上の保管上限に近い順）
- 金額は `G` で書いてよい。描画の前に `ui.rewrite_coins` で変換される
- `build` が例外を送出した側は「記録を読めなかった。」の1行になり、その MOD のログに WARN が記録される。もう片方は通常どおり表示される
- 表示専用のウィンドウで、売上の受け取りや家賃の支払いはできない

両方の側があれば、左に家、右に施設を表示する。
片方だけなら、`kit.flowing` で2列に配置する。
検査は `test_holdings.py`。

## 3.3.39 2列の持ち物の画面（`twin_windows`）

左右に持ち物を並べる画面は、店の売買のほか、MOD によるアイテムの受け渡し（`402_`）・保管庫（`330_`）・盗品の買取（`336_`）でも使われる。
`twin_windows.on` は、この画面を開く処理・アイテムを移動する処理・閉じる処理の前後に、MOD の処理を追加する。

```python
twin_windows.on(owner, ctx, (twin_windows.OPEN,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.SHOWN,), after=fn, write=write)   # 開いた画面が最初に描画される直前
twin_windows.on(owner, ctx, (twin_windows.MOVE,), before=fn, after=fn, write=write)
twin_windows.on(owner, ctx, (twin_windows.CLOSE, twin_windows.HIDDEN), after=fn, write=write)   # 閉じた後（ボタンで閉じたときと、画面の外側を押して閉じたときの両方）
twin_windows.is_open(app, popup=False)      # 2列の画面が表示されているか
```

| 種類 | フックする関数 | `call.obj` | `call` に追加される属性（`orig` の前に取得される。取得できなければ None） |
|---|---|---|---|
| `OPEN` | `InstantaleApp.toggle_twin_inventory_window` | app | `left` / `right`（左右の所持者）・`label_text`（左の見出し）・`situation`（画面の用途を表す文字列。店は `"shop"`） |
| `SHOWN` | 無し。`OPEN` のラッパーが表示を監視して呼ぶ | HUD | `OPEN` と同じ |
| `MOVE` | `InventoryItem.change_inventory` | アイテムのウィジェット | `widget`（= `call.obj`）・`item`（アイテム）・`old_inventory` / `new_inventory`（移動元と移動先の持ち物） |
| `CLOSE` | `InstantaleApp.close_shopping_window_process` | app | |
| `BACKDROP` | `InstanTaleHUD.turnoff_window_visibility` | HUD | `target`（非表示にする画面の、表示状態の辞書）・`twin`（その画面が2列の画面か） |
| `HIDDEN` | 無し。`BACKDROP` のラッパーが次のフレームで呼ぶ | HUD | `BACKDROP` と同じ |

`call.app` は、どの種類でも app になる。
`before` / `after` の書き方は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving) と同じで、`enter` / `leave` は受け取らない。

| 目的 | 使い方 |
|---|---|
| MOD の画面を重ねて表示する | `SHOWN` の `after` で開く。`OPEN` の `after` の時点では、対象の画面がまだ表示されていないことがある |
| 閉じたことを検出する | `CLOSE`（ボタンで閉じた）と `HIDDEN`（画面の外側を押して閉じた）の両方に登録する。片方だけでは検出できない場合がある（GAME.md [§2.13.1.3](../game/shops.md#21313-店を開くたびに売れたアイテムが再生成される)） |
| アイテムの受け渡しに記録を同期する | `MOVE` の `after` で `call.old_inventory` と `call.new_inventory` を比較する |
| アイテムが画面に表示される前に1つずつ処理する | `items.on_sight`（[§3.3.40](items.md)） |

- `SHOWN` は、アイテムの配置が完了していることを保証しない。HUD を取得できないときは呼ばれない。画面を確実に開く必要がある MOD は、`is_open` でも確認する
- `HIDDEN` は、非表示になったのが別の画面でも、2列の画面が表示されていなければ呼ばれる。`call.twin` で判別する。app を取得できなければ呼ばれない
- `is_open(app, popup=True)` は、ゲームのフラグ（`app.is_popup_window_opened`）が `True` のときも `True` を返す。このフラグは、画面が非表示になった後も、ゲームの後処理が終わるまで `True` のまま残る
- `orig` を後から呼び直すなど、前後の処理で表せない実装（`405_`）は、MOD が自分でフックする

### 設計の理由

| 設計 | 理由 |
|---|---|
| `SHOWN` は、表示状態の辞書（`hud.visible_twin_inventory_data`）の変化を監視し、描画の直前に1回呼ぶ | 次のフレーム以降に確認すると、ゲームの画面だけが先に描画され、ちらつきが見える |
| `HIDDEN` は、次のフレームで表示状態を確認する | 非表示にした直後は、表示状態の辞書がまだ更新されていない |
| 閉じたときの通知を1つの種類に統合しない | ボタンで閉じたとき、後処理を `orig` の前に実行する MOD と、後に実行する MOD がある |
| `OPEN` の引数は `frames.arg` で取得する | 店を開くゲームの処理は、キーワード引数で渡す（VERIFICATION.md [§3.76](../verification/3.76.md)） |
| ラッパーは、最初に登録した MOD が適用される位置に設置し、一番外側には設置しない | 一番外側に設置すると、計測用の MOD が観測する値が変わる |

検査は `test_window_c8.py`。

## 3.3.52 仲間の画面を別の MOD から開く（`companions`）

仲間を扱う画面は MOD ごとに分かれている（カードのメニューとステータス `415_`、アイテムの受け渡し `402_`）。
画面を持つ MOD が開く関数を登録し、別の画面のボタンから開けるようにする。

```python
companions.provide(companions.STATUS, owner, ctx, open_fn, ready=None)   # apply() の中で
open_fn(app, npc_id) -> 真偽値       # 画面を開く。開けたら真
ready(app, npc_id) -> 真偽値         # いま開けるか。省略すると、いつでも開けるものとして扱う

companions.available(companions.STATUS, app, npc_id)    # いま開けるか。ボタンを出すかの判定に使う
companions.show(companions.STATUS, app, npc_id)         # 開く。開けたら True
```

| 話題 | 画面 | 登録する MOD | 開く MOD |
|---|---|---|---|
| `STATUS` | その仲間のステータス | `415_` | `415_` |
| `TRANSFER` | 主人公とその仲間のアイテムの受け渡し | `402_` | `415_` |

- `show` はメインスレッドで、自分の画面を閉じてから呼ぶ
- 同じ話題に複数の登録があれば、新しいものから順に `ready` を確認し、開けた時点で終わる
- 未定義の話題を渡すと `ValueError`、関数でないものを登録すると `TypeError` が発生する
- 登録した関数が例外を送出したときは、開けなかったものとして扱う
- `TRANSFER` は会話の外でも開ける。受け渡しの画面が閉じると、開く前の選択肢に戻る

検査は `test_companions_dates.py`。
