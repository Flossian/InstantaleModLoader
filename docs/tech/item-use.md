# 3.3.54 アイテムの使用と破棄（`item_use`）

ゲームの所持品の画面を開かずに、主人公の持ち物のアイテムを使う・捨てるための API。
所持品の画面を自前で表示する MOD が使う。

## 使い方

```python
from instantale_modloader import item_use

item_use.can_use(item)                        # ゲームの右クリックのメニューに「消費」があるアイテムか
item_use.use(app, item)                       # 主人公が使う。使い始めたら True
item_use.use(app, item, member_id)            # 仲間に使う（GIVE の登録が必要）
item_use.effect(app, item, character)         # 使った後の見込み。分からなければ None
item_use.discard(app, item)                   # 捨てる。持ち物から消えたら True

# 提供側（回復アイテムの効果を変更する MOD）
item_use.declare(item_use.GIVE, give, owner=owner, write=write)            # fn(app, widget, member_id) -> 使い始めたら True
item_use.declare(item_use.EFFECT, effect_after, owner=owner, write=write)  # fn(app, item, character) -> 辞書 / None
```

`EFFECT` の戻り値は `{"hp": (今, 後, 上限), "stamina": (今, 後, 上限)}`。
アイテムが変更する項目だけを入れ、上限に達していて値が変わらないときも同じ値を入れる。

`EFFECT` が登録されていないとき、`effect` はゲームの処理（`回復` の数だけ HP が戻る。GAME.md [§2.13.2](../game/items.md#2132-アイテムの値付け)）から求めた `hp` だけを返す。
`回復` が数値でないアイテムでは None を返す。回復アイテムの効果を変更する MOD が書き換えたアイテムは、その MOD を外すとゲームの処理では回復しない。

`item_use.source_of(種類)` は、その種類の関数を登録している MOD の名前を返す（無ければ `""`）。
仲間に使うボタンは、`GIVE` が登録されているときだけ表示する。

## 制約

- 使えるのは主人公の持ち物にあるアイテムだけ。ゲームの処理が主人公の持ち物だけを対象にしている。仲間のアイテムは、先に `items.hand_over`（[§3.3.40](items.md)）で主人公へ渡す
- `use` は効果が出るのを待たない。アイテムは呼び出しの中で持ち物から消え、効果は別のスレッドで1〜2秒の間に反映される
- スタミナの不足などでゲームが拒否したアイテムは、持ち物に残る
- 戦闘中に使うと、ゲームの画面から使ったときと同じように行動が1回進む
- メインスレッドから呼ぶ

## 設計の理由

| 設計 | 理由 |
|---|---|
| 表示しないウィジェット（`InventoryItem`）とメニュー（`ItemPopupMenu`）を構築し、ゲームの `on_consume_item` / `on_discard_item` を呼ぶ | 持ち物から減らす処理・保存・戦闘の行動を進める処理が、メニューの側にある。`Item.consume` を直接呼ぶと、文が表示されるだけで持ち物から減らない（VERIFICATION.md [§3.51](../verification/3.51.md)） |
| ウィジェットを親（`FloatLayout`）に追加する | ゲームは使ったアイテムのウィジェットを親から削除する。親が無いと例外になる |
| `InventoryGrid` に持ち物の辞書そのものを渡す | 複製した辞書を渡すと、元の持ち物から減らない |
| 構築した直後に `Window.mouse_pos` の登録を解除する | ウィジェットは生成時にマウスの監視を始める。解除しないと、使うたびに残る |

検査は `test_item_use.py`。
