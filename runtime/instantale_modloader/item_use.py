# -*- coding: utf-8 -*-
"""品を使う・捨てる。所持品の画面を開かずに、ゲーム自身の処理を呼ぶ。TECH.md §3.3.54。

    使う側     item_use.can_use(item)                        ゲームに「消費」のある品か
               item_use.use(app, item)                       主人公が使う
               item_use.use(app, item, member_id)            仲間に使う（`GIVE` に答える MOD があるとき）
               item_use.effect(app, item, character)         使った後の見込み（`EFFECT` に答える MOD が無ければ、ゲームの決まりで見た HP）
               item_use.discard(app, item)                   捨てる
    答える側   item_use.declare(item_use.GIVE, fn, owner)    fn(app, widget, member_id) -> 使い始めたら真
               item_use.declare(item_use.EFFECT, fn, owner)  fn(app, item, character) -> 辞書 | None

品を減らす・保存する・戦闘の手番を進める手順は、右クリックのメニュー（`ItemPopupMenu`）の処理が持っている。
ゲームの所持品の画面を開かずに呼べるように、画面に出さない部品（`InventoryItem`）とメニューを組んで渡す。
`Item.consume` を直に呼ぶと、文が出るだけで品が減らない（VERIFICATION.md §3.51）。

- 使える・捨てられるのは主人公の持ち物の品だけ（ゲームの処理が主人公に固定）
- `use` は使い始めるだけで、終わりを待たない。品は呼び出しの中で持ち物から消え、効果は別のスレッドで1〜2秒の間に付く。
  ゲームが断った品（スタミナ不足）は持ち物に残る
- メインスレッドから呼ぶ（画面の部品を作るので）

`EFFECT` の答えは `{"hp": (今, 後, 上限), "stamina": (今, 後, 上限)}`。品が動かす項目だけを入れる。
満タンなどで値が変わらないときも、今と同じ値を入れる。
"""
import sys

from . import _kinds, durations, frames, items, log_exc, npcs

GIVE = "give"
EFFECT = "effect"

HUD_MODULE = "scripts.hud.new_hud"
#: 右クリックのメニューに「消費」のある品の `item_type`（GAME.md §2.13.2）。
USABLE_TYPE = "healing_item"
#: 所持品のマス目。画面に出さないグリッドにも要る。
GRID = (4, 6)

_by_kind = _kinds.KindRegistry("_instantale_item_use", "item_use")

#: その種類に答えている MOD の名前。誰も置いていなければ `""`。
source_of = _by_kind.source_of


def declare(kind, fn, owner="", write=None):
    """その種類に答える関数を置く。置き換えたら前の持ち主を返す。"""
    if kind not in (GIVE, EFFECT):
        raise ValueError("item_use: unknown kind {!r}".format(kind))
    return _by_kind.declare(kind, fn, owner, write)


def forget(owner, write=None):
    """その持ち主が置いたものを外す（MOD を外したとき）。外した種類を返す。"""
    return _by_kind.drop(owner)


durations.on_forget(forget)


def owners():
    """何かを置いている持ち主の名前。"""
    return sorted(_by_kind.owners())


def _ask(kind, *args):
    entry = _by_kind.entry(kind)
    if entry is None:
        return None
    owner, fn = entry
    try:
        return fn(*args)
    except Exception:
        log_exc("item_use: {!r} by {!r} failed".format(kind, owner))
        return None


def can_use(item):
    """ゲームの右クリックのメニューに「消費」のある品か。"""
    return getattr(items.unwrap(item), "item_type", None) == USABLE_TYPE


def effect(app, item, character):
    """その人物に使った後の見込み。分からないときは None。

    答える MOD が無ければ、ゲームの決まり（`回復` の数だけ HP が戻る。GAME.md §2.13.2）で見た HP だけを返す。
    `回復` が数でない品（効き方を替える MOD が書いた品）には、ゲームの処理は効かないので None。
    """
    if source_of(EFFECT):
        found = _ask(EFFECT, app, item, character)
        return found if isinstance(found, dict) else None
    heal = items.attr_get(getattr(items.unwrap(item), "attributes", None) or {}, "回復")
    hp = npcs.hit_points(character)
    if not can_use(item) or not frames.is_number(heal) or hp is None:
        return None
    return {"hp": (hp[0], max(hp[0], min(hp[1], hp[0] + int(heal))), hp[1])}


def _build(app, item):
    """画面に出さない品の部品（メニューつき）。主人公の持ち物の品でなければ None。"""
    player = getattr(app, "player", None)
    key = items.key_in(player, item)
    hud = sys.modules.get(HUD_MODULE)
    if key is None or hud is None:
        return None
    from kivy.core.window import Window
    from kivy.uix.floatlayout import FloatLayout
    grid = hud.InventoryGrid(GRID[0], GRID[1], items.inventory_of(player), player)
    widget = hud.InventoryItem(item.width_slots, item.height_slots, item.image_src, item.rarity,
                               getattr(item, "name", "") or "", key, item, grid)
    # 部品は作られた時にマウスを見張り始める。画面に出さないので外す（外さないと、品を使うたびに残る）
    Window.unbind(mouse_pos=widget.on_mouse_pos)
    FloatLayout().add_widget(widget)        # ゲームは使った品の部品を親から外す
    widget.popup_menu = hud.ItemPopupMenu(widget)
    return widget


def _press(app, item, action):
    """部品を組んで `action(部品, メニュー)` を呼ぶ。呼べたら真。"""
    try:
        widget = _build(app, item)
        if widget is None:
            return False
        return action(widget, widget.popup_menu) is not False
    except Exception:
        log_exc("item_use: pressing the menu of {!r} failed".format(getattr(item, "name", None)))
        return False


def use(app, item, member_id=None):
    """主人公の品を使う。`member_id` を渡すと、その仲間に使う。使い始めたら真。"""
    if not can_use(item):
        return False
    if member_id is None:
        return _press(app, item, lambda _widget, menu: menu.on_consume_item(menu.use_button))
    return _press(app, item, lambda widget, _menu: bool(_ask(GIVE, app, widget, member_id)))


def discard(app, item):
    """主人公の品を捨てる。持ち物から消えたら真。"""
    _press(app, item, lambda _widget, menu: menu.on_discard_item(getattr(menu, "discard_button", None)))
    return items.key_in(getattr(app, "player", None), item) is None
