# -*- coding: utf-8 -*-
"""品を使う・捨てる窓口（`item_use`）と、人から人への受け渡し（`items.hand_over`）をゲーム抜きで通す。

    python tools/tests/test_item_use.py

  使える品 … `item_type` が `healing_item` の品だけ
  呼び出し … 主人公の持ち物の辞書と、その品の鍵で部品を組み、ゲームのメニューの処理を呼ぶ
  仲間     … `GIVE` に答える MOD へ部品と id を渡す。答えが無ければ偽
  見込み   … `EFFECT` の答え。辞書でなければ None。答える MOD が無ければ、ゲームの決まりで見た HP
  受け渡し … 辞書・`id`・`obtainer` が揃う。鍵が重なるときだけ新しい鍵
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

# 部品を組むのに読む Kivy の2つ。画面は要らないので、呼ばれ方だけを見る
unbound = []


class FloatLayout(object):
    def add_widget(self, widget):
        widget.parent = self


for name, attrs in (("kivy", {}), ("kivy.core", {}), ("kivy.uix", {}),
                    ("kivy.core.window", {"Window": types.SimpleNamespace(unbind=lambda **kw: unbound.append(kw))}),
                    ("kivy.uix.floatlayout", {"FloatLayout": FloatLayout})):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module

from instantale_modloader import item_use, items  # noqa: E402

errors = []
item_use.log_exc = errors.append


def thing(name, kind="healing_item"):
    return types.SimpleNamespace(id=name, name=name, item_type=kind, width_slots=1, height_slots=1, image_src=None,
                                 rarity="common", attributes={}, obtainer=None, grid_pos=[0, 0])


def person(*things):
    who = types.SimpleNamespace(inventory={one.id: one for one in things})
    for one in things:
        one.obtainer = who
    return who


class Grid(object):
    def __init__(self, cols, rows, item_dict, obtainer):
        self.size, self.item_dict, self.obtainer = (cols, rows), item_dict, obtainer


class Widget(object):
    def __init__(self, width, height, image, rarity, text, item_id, item_instance, inventory):
        self.item_id, self.item, self.inventory, self.parent = item_id, item_instance, inventory, None
        self.on_mouse_pos = "hover"


class Menu(object):
    refuse = broken = False

    def __init__(self, widget):
        self.widget, self.use_button, self.discard_button = widget, "use", "discard"

    def on_consume_item(self, button):
        assert button == "use" and self.widget.parent is not None
        if Menu.broken:
            raise RuntimeError("x")
        if not Menu.refuse:
            self.widget.inventory.item_dict.pop(self.widget.item_id)

    def on_discard_item(self, button):
        assert button == "discard"
        self.widget.inventory.item_dict.pop(self.widget.item_id)


sys.modules[item_use.HUD_MODULE] = types.SimpleNamespace(InventoryGrid=Grid, InventoryItem=Widget, ItemPopupMenu=Menu)

herb, ore = thing("herb"), thing("ore", "material")
hero = person(herb, ore)
app = types.SimpleNamespace(player=hero)
assert item_use.can_use(herb) and not item_use.can_use(ore)
assert item_use.use(app, ore) is False and "ore" in hero.inventory
assert item_use.use(app, herb) is True and list(hero.inventory) == ["ore"]
assert unbound == [{"mouse_pos": "hover"}]                   # 部品をマウスの見張りから外す
assert item_use.use(app, herb) is False                      # もう持っていない
assert item_use.discard(app, ore) is True and not hero.inventory
hero.inventory["herb"] = herb
Menu.broken = True
assert item_use.use(app, herb) is False and "herb" in hero.inventory and len(errors) == 1
Menu.broken = False

# 仲間に使う・見込み
assert item_use.use(app, herb, "5") is False                 # 答える MOD が無い
asked = []
item_use.declare(item_use.GIVE, lambda a, widget, pid: asked.append((widget.item, pid)) or True, owner="t")
assert item_use.use(app, herb, "5") is True and asked == [(herb, "5")]
hero.current_hp, hero.max_hp = 50, 100
assert item_use.effect(app, herb, hero) is None              # 「回復」の無い品
herb.attributes["回復"] = 30
assert item_use.effect(app, herb, hero) == {"hp": (50, 80, 100)}
herb.attributes["回復"] = 300
assert item_use.effect(app, herb, hero) == {"hp": (50, 100, 100)}
herb.attributes["回復"] = "7.8%"                              # 効き方を替える MOD が書いた品。ゲームの処理は効かない
assert item_use.effect(app, herb, hero) is None
ore.attributes["回復"] = 5
assert item_use.effect(app, ore, hero) is None
item_use.declare(item_use.EFFECT, lambda a, item, who: {"hp": (1, 2, 3)}, owner="t")
assert item_use.effect(app, herb, hero) == {"hp": (1, 2, 3)}
item_use.declare(item_use.EFFECT, lambda a, item, who: 5, owner="t")
assert item_use.effect(app, herb, hero) is None
assert item_use.owners() == ["t"] and item_use.source_of(item_use.GIVE) == "t"
item_use.forget("t")
assert item_use.owners() == [] and not item_use.source_of(item_use.GIVE)
try:
    item_use.declare("other", lambda: None, owner="t")
    raise SystemExit("unknown kind was accepted")
except ValueError:
    pass

# 受け渡し
sword = thing("sword", "weapon")
giver, taker = person(sword), person()
assert items.key_in(giver, sword) == "sword" and items.key_in(taker, sword) is None
assert items.hand_over(app, sword, giver, taker) == "sword"
assert taker.inventory == {"sword": sword} and not giver.inventory and sword.obtainer is taker and sword.id == "sword"
assert items.hand_over(app, sword, giver, taker) is None      # もう持っていない
twin = thing("sword", "weapon")                               # 渡す先に同じ鍵の別の品
giver = person(twin)
key = items.hand_over(app, twin, giver, taker)
assert key not in (None, "sword") and taker.inventory[key] is twin and twin.id == key and taker.inventory["sword"] is sword

print("ok")
