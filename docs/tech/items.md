# 3.3.40 アイテム（`items`）

アイテムを生成するゲームの関数や、説明欄を更新するゲームの関数を、MOD が自分でフックしない。

| 目的 | 使う API |
|---|---|
| 新しく生成されたアイテムを変更する | `items.on_made` |
| セーブに既にあるアイテムを、画面に表示する前に修正する | `items.on_sight`。セーブのアイテムは、生成の関数を通らないことがある |
| アイテムを変更しない後処理、`orig` の実行中だけの値の変更、`Item.__init__` のすべての呼び出しの監視 | `items.on` |
| 攻撃力や買価を読み書きする | `items.attr_get` / `items.attr_set`。キーの文字列は世界の言語によって異なる |

## アイテムの生成時と表示前のフック

```python
items.on_made(ctx, fn, owner=owner, sources=None, write=write)   # アイテムが生成されたとき、1個ずつ呼ばれる
items.on_sight(ctx, fn, owner=owner, wheres=None, write=write)   # アイテムが画面に表示される前に、1個ずつ呼ばれる
items.on(owner, ctx, (items.DETAIL,), before=fn, after=fn)       # ゲームの関数の前後で呼ばれる（§3.3.21 と同じ形式）
fn(call)    # call.item / call.source（on_made）・call.where / call.holder（on_sight）・call.entry …
items.off_made(owner) / items.off_sight(owner) / items.off(owner)
```

`owner` を省略すると `ctx.mod_name` を使う（`apply()` の中でだけ取得できる）。
`sources` / `wheres` は、呼び出しの対象にする `call.source` / `call.where` の値を指定する。`None` ならすべてを対象にし、未定義の値は `ValueError` になる。

| `call.source` | 呼ばれる時点 | 渡されるアイテム |
|---|---|---|
| `generated` / `generated/dict` / `generated/ready_made` | ゲームの3つの生成の関数の後 | 関数の実行中に構築されたアイテム。関数の呼び出しが入れ子のときは、最も外側の関数が終了した時点で1回だけ呼ばれる。値は、アイテムを構築した最も内側の関数を表す |
| `crafted` | クラフトしたアイテムを配置する前 | 配置するアイテム。生成の関数も通っていれば2回呼ばれる |
| `named` | 生成の関数の外で `Item.__init__` が呼ばれた後 | それまでに `master_ai_item_generate` が返した名前（最新の20件）と一致する名前のアイテム |

| `call.where` | 呼ばれる時点 | `call.holder` |
|---|---|---|
| `window/left` / `window/right` | 2列の画面（[§3.3.39](panels.md#3339-2列の持ち物の画面twin_windows)）を開く前。左の列の全アイテム、右の列の全アイテムの順 | 左右それぞれの所持者 |
| `window/center` | 所持品の画面を開く前 | 主人公 |
| `detail` | 説明欄を描画する前 | `None` |

`on_made` では、`call.obtainer` がアイテムの所持者（`crafted` では `None`）、`call.entry` が元の呼び出し（`gates.Call`）。

- `generated/dict` は、セーブと同じ形式の辞書からアイテムを再構築するときにも呼ばれる。新しいアイテムだけを抽選の対象にする場合は `sources` から除外する
- アイテムの属性は変更してよい。引数と戻り値は変更しない
- 1つの登録にすべてのアイテムを渡してから、次の登録に進む。`on_made` は登録の古い順、`crafted` と `on_sight` は新しい順
- 1個のアイテムの処理が例外を送出しても、残りのアイテムと登録の処理は続く（`write` に WARN を書く）

### `items.on` の種類

`enter` / `leave` も指定できる（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）。

| 種類 | フックする関数 | `call.obj` | `call` に追加される属性（`orig` の前に取得する） |
|---|---|---|---|
| `FROM_ITEM_DATA` / `FROM_DICT` / `FROM_READY_MADE` | `InstantaleApp.generate_item_from_item_data` / `generate_item_from_dict` / `generate_item_from_ready_made_data` | app | `source`・`obtainer`。`after` では `made`（`[(アイテム, 生成元)]`。入れ子の内側の呼び出しでは空） |
| `BUILD` | `Item.__init__` | 構築中のアイテム | `item`・`obtainer`。`after` では `named`（`call.source` の `named` の条件を満たすアイテムなら `True`） |
| `PLACE_CRAFTED` | `InstanTaleHUD.place_crafted_item` | HUD | `item`・`raw_item`（渡された引数） |
| `MASTER_ITEM` | `master_ai_item_generate` | `None` | `after` では `name` / `item_type`（戻り値のアイテムのもの） |
| `CENTER` | `InstantaleApp.toggle_center_inventory_window` | app | `holder`（主人公） |
| `DETAIL` | `ItemDetailBox.update_content` | 説明欄 | `item`・`raw_item`（渡された引数） |

`call.app` は実行中の app。
`BUILD` と `MASTER_ITEM` では `None`。
引数が画面のウィジェットのとき、`item` にはそのウィジェットが保持するアイテムが入る。

アイテムを1個生成する処理（`generate_item_in_shopping`）を実行しない・再度呼び出す場合と、説明欄のウィジェットの大きさを再計算する場合は、MOD が自分でフックする。

検査は `test_window_c7.py`。

## アイテムの判定と画像

| 名前 | 内容 |
|---|---|
| `items.unwrap(item)` | 画面のウィジェット（`InventoryItem`）なら、保持しているアイテムを返す。ウィジェットでなければ引数をそのまま返す |
| `items.RARITIES` | レア度の6段階を低い順に並べたもの。`common` / `rare` / `magical` / `epic` / `legendary` / `mythic`（GAME.md [§2.13.2](../game/items.md#2132-アイテムの値付け)） |
| `items.rarity_rank(value)` | レア度の番号。`common` が 0、`mythic` が 5。`value` は文字列か、`rarity` を持つオブジェクト（アイテム・ウィジェット・セーブの辞書）。完全一致で照合し、未定義の値は 0 とする |
| `items.ITEM_TYPES` | `generate_item_from_item_data` に渡せる `item_type` → `item_sub_type` の対応表。LLM にアイテムを生成させる場合は、この中から選ばせる。`item_detail` を渡すと例外が発生する（VERIFICATION.md [§3.76](../verification/3.76.md)） |
| `items.shown_image(src)` | アイテムの `image_src` から、画面に表示する画像のパスを取得する。MOD の独自の画面でアイテムの画像を描画する前に呼ぶ。パスを返す MOD が無ければ、引数をそのまま返す |
| `items.declare_shown_image(owner, fn)` | 表示する画像を変更する側が登録する。`fn(src)` はパスか `None` を返す。登録元ごとに1つで、登録順に呼び出し、前の戻り値を次の関数に渡す |

`image_src` はセーブに保存されるゲーム本来の画像のパスで、描き直した画像（`128_`）のパスは `shown_image` を呼ばないと取得できない。

`to_dict` / `to_records` / `make_loose` など、持ち物を読み書きする関数も同じモジュールにある。

## アイテムの属性のキー（`attr_names` / `attr_key` / `attr_get` / `attr_set` / `attr_spelling` / `attr_is`）

ゲームは、アイテムの `attributes` のキーを世界の言語で書く。
英語の世界では `Attack` / `Defense` / `Buy Price` / `Sell Price` / `Heal` / `Fatigue` / `Skill` になり、日本語のキーは無い。
MOD が日本語のキー（原文）を渡すと、以下の関数がアイテムの持つ表記に変換して読み書きする。
`attributes["攻撃力"]` のように辞書を直接参照しない。

```python
items.attr_names("買価")                    # ("買価", "Buy Price", "buy price", "Buy price")（英語の画面）
key = items.attr_key(attributes, "買価")      # アイテムにある表記。無ければ None
value = items.attr_get(attributes, "攻撃力", 0)
written = items.attr_set(attributes, "攻撃力", 12)   # 書き込んだキーの表記
spelling = items.attr_spelling(attributes, "回復")  # attr_set が使う表記（辞書には書き込まない）
items.attr_is("Heal", "回復")                        # そのキーが原文のキーの表記の1つかどうか
```

| 関数 | 戻り値 | 辞書でない・キーが無いとき |
|---|---|---|
| `items.attr_names(name)` | 表記のタプル `(原文, ゲームの訳, items.ATTR_SPELLINGS の表記…)` | 文字列でなければ `(name,)` |
| `items.attr_key(attributes, name)` | 辞書にある表記 | `None` |
| `items.attr_get(attributes, name, default=None)` | 値 | `default` |
| `items.attr_set(attributes, name, value)` | 書き込んだキーの表記 | 辞書でなければ書き込まずに `None`。キーが無ければ追加する |
| `items.attr_spelling(attributes, name)` | `attr_set` が使う表記。キーの並び順を再構築してから書き込む MOD が、先に取得するために使う | 辞書でなければ `None` |
| `items.attr_is(key, name)` | `key` が原文のキー `name` の表記の1つなら `True` | ハッシュできない値は `False` |

- 検索順は、原文 → `attr_names` の並び順 → 大文字小文字と前後の空白を無視した一致。MOD が書いた `Buy price` のような表記も一致する
- `attr_set` は、既存のキーの表記を変えずに値を書き込む。表記を変えると、ほかの MOD とゲームがその属性を読めなくなる
- キーを追加するときは、辞書にあるほかのキーの言語に合わせる。判定できなければゲームの訳（`i18n.game(name)`。[§5.17](i18n.md)）を使う。英語のアイテムに日本語のキーを追加しても、ゲームは読まない
- 訳が原文と同じ表記になるキー（繁体字の `回復` など）は、言語の判定に使わない
- 訳は呼び出しのたびに現在の言語で取得する。`i18n.override` は反映されない
- `items.ATTR_SPELLINGS` は、ゲームの訳のほかに受け付ける表記の表。英語の表記、ゲームに同梱されている英語の既製アイテムの `recovery` / `fatigue burden`、`134_` が書くキーを含む。この表により、画面とアイテムの言語が異なるときや、ゲームの外で実行するときにも読み取れる
- `prices.BUY` / `prices.SELL` / `prices.ITEM_PRICE_KEYS` と `equipment.GAME_KEYS` の値は原文のキー。アイテムを読むときは上の関数に渡す（[§5.9](prices.md#59-アイテムの値段prices)、[§3.3.6](equipment.md)）

検査は `test_item_attr_keys.py`。

## キャラクターの間の受け渡し（`hand_over`）

```python
key = items.hand_over(app, item, giver, taker, write=write)   # 渡した先のキー。渡せなければ None
key = items.key_in(owner, item)                               # 持ち物でのアイテムのキー。無ければ None
```

持ち物の辞書・`Item.id`・`Item.obtainer` をまとめて変更する。
キーは元の値を引き継ぎ、渡す先に同じキーの別のアイテムがあるときだけ新しいキーを取得する。

- 所持品の空きは確認しない。`grid_pos` は呼び出し側が決める
- 装備中のアイテムは、先に `equipment.remove`（[§3.3.6](equipment.md)）で解除する
- セーブは呼び出し側が行う（`ui.saver`）

検査は `test_item_use.py`。

## 設計の理由

| 設計 | 理由 |
|---|---|
| ラッパーは、全 MOD の適用後に最も外側に付ける | 値段のフック（`prices`。[§5.9](prices.md#59-アイテムの値段prices)）も同じ関数に付いている。値段のフックの内側と外側のどちらで MOD が値を書き込むかは適用順で決まるので、その前後関係を変えないため |
| どれかの種類に登録があるときだけ、8つの関数をすべてフックする | `Item.__init__` はロードのときにアイテムの個数だけ呼ばれる。生成されたアイテムは、生成の関数と `Item.__init__` の両方のフックで検出する |
| 2列の画面のフックは、`twin_windows.OPEN` に `<登録元>:sight` の名前で登録する | 同じ関数を2回フックしないため |
| `shown_image` の登録のうち、OFF にした MOD のものは `durations.forget` のクリーンアップで解除する | |
