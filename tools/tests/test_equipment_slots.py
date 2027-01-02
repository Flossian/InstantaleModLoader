# -*- coding: utf-8 -*-
"""333_equipment_slots をゲーム抜きで通す。

    python tools/tests/test_equipment_slots.py

見るのは MOD が自分で決めている所だけ:
部位の矩形と受け入れ（収まる・種類が合う・空いている）、本体へ渡す1つ（合算せず最高値）、
ドロップの可否（`is_valid_placement` の包み）と控えの更新、断ったドロップの置き直し、
右クリックの「装備」「外す」の移動、開いたときの控えの突き合わせ。

本体の座標は「y は下から」、控えは「y は上から」。偽物のグリッドは本体と同じ約束で動く
（`place_existing_item` は `item.grid_pos = [x, 下から y]` で置く。GAME.md §2.13.3）。
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

folder = [n for n in os.listdir(MODS_DIR) if n.endswith("_equipment_slots")][0]
folder = os.path.join(MODS_DIR, folder)
manifest = json.load(io.open(os.path.join(folder, "mod.json"), encoding="utf-8"))
PKG = "equipment_slots_under_test"
pkg = types.ModuleType(PKG)
pkg.__path__ = [folder]
sys.modules[PKG] = pkg
spec = importlib.util.spec_from_file_location(
    PKG + ".entry", os.path.join(folder, manifest["entry"]),
    submodule_search_locations=[folder])
MOD = importlib.util.module_from_spec(spec)
MOD.__package__ = PKG
spec.loader.exec_module(MOD)
rules = MOD.rules
COLS, ROWS = rules.COLS, rules.ROWS
for key, spec_ in manifest["settings"].items():
    assert getattr(MOD, key) == spec_["default"], key


# ---------------------------------------------------------------- 偽物（本体の約束を写す）
class Item(object):
    def __init__(self, id, item_type, detail, stat=0, size=(1, 1)):
        self.id = id
        self.name = id
        self.item_type = item_type
        self.attributes = {"item_detail": detail}
        if item_type == "weapon":
            self.attributes["攻撃力"] = stat
        elif item_type == "wearable":
            self.attributes["防御力"] = stat
        self.width_slots, self.height_slots = size
        self.obtainer = None
        self.grid_pos = None

    def to_dict(self):
        return {"id": self.id, "name": self.name}


class Node(object):
    """Kivy のウィジェットの偽物。子・親・透明度だけ。"""
    def __init__(self, **kw):
        self.children = []
        self.parent = None
        self.opacity = 1.0
        self.width = 100.0
        self.__dict__.update(kw)

    def add_widget(self, w):
        self.children.insert(0, w)
        w.parent = self

    def remove_widget(self, w):
        if w in self.children:
            self.children.remove(w)
            w.parent = None


class Grid(Node):
    """InventoryGrid の偽物。cols x rows、添字は 下からの y * cols + x。"""
    def __init__(self, cols, rows, obtainer, **kw):
        Node.__init__(self, **kw)
        self.cols, self.rows = cols, rows
        self.obtainer = obtainer
        self.situation = None
        self.taken = set()

    def slots_for(self, x, gy, w, h):
        return [(gy + dy) * self.cols + x + dx for dy in range(h) for dx in range(w)]

    def is_valid_placement(self, x, gy, w, h):
        if x < 0 or gy < 0 or x + w > self.cols or gy + h > self.rows:
            return False
        return not (set(self.slots_for(x, gy, w, h)) & self.taken)

    def occupy(self, widget, x, gy):
        idx = self.slots_for(x, gy, widget.width_slots, widget.height_slots)
        widget.current_slots = list(idx)
        self.taken |= set(idx)

    def place_existing_item(self, widget):
        x, gy = widget.item_instance.grid_pos
        self.occupy(widget, x, gy)

    def place_new_item(self, widget):
        for gy in range(self.rows):
            for x in range(self.cols):
                if self.is_valid_placement(x, gy, widget.width_slots, widget.height_slots):
                    self.occupy(widget, x, gy)
                    widget.item_instance.grid_pos = [x, gy]
                    return True
        raise RuntimeError("full")

    def try_place_item(self, widget, pos):
        """本体と同じく is_valid_placement を通し、通れば占有する。pos は (x, 下から y)。"""
        x, gy = pos
        if not HOOKS["valid"](Grid.is_valid_placement, self, x, gy,
                              widget.width_slots, widget.height_slots):
            return False
        self.occupy(widget, x, gy)
        return True


class Widget(Node):
    """InventoryItem の偽物。"""
    def __init__(self, item, grid, cell=None):
        Node.__init__(self)
        self.item_instance = item
        self.item_id = item.id
        self.inventory = grid
        self.width_slots, self.height_slots = item.width_slots, item.height_slots
        self.current_slots = []
        self.is_equipped = False
        if cell is not None:
            grid.occupy(self, cell[0], cell[1])
            item.grid_pos = list(cell)
        grid.parent.add_widget(self)

    def clear_current_slots(self):
        self.inventory.taken -= set(self.current_slots)
        self.current_slots = []

    def change_inventory(self, new):
        return HOOKS["change"](lambda s, n: setattr(s, "inventory", n), self, new)

    def hide_popup_menu(self):
        self.hidden = True


class Player(object):
    def __init__(self):
        self.name = "テスト"
        self.inventory = types.SimpleNamespace(inventory={})
        self.equipments = {}

    def give(self, *items):
        for item in items:
            item.obtainer = self
            self.inventory.inventory[item.id] = item
        return items


class Ctx(BaseCtx):
    def __init__(self, root):
        self.hooks = {}
        self.lines = []
        self.root = root
        self.state_dir = root
        # mod_dir を持たない偽物なので、本物の apply() の外と同じく None（持ち主は MOD の予備の名前になる）。
        self.mod_name = None

    def logger(self, name, **kw):
        return self.lines.append

    def once(self, write, prefix="", limit=None, *, store=None):
        # 本物の `ctx.once` をそのまま借りる（検査だけが別の抑え方を通らないように）
        from instantale_modloader import ModContext
        return ModContext.once(self, write, prefix, limit, store=store)

    def log(self, line):
        self.lines.append(line)

    def log_exc(self, line):
        # 画面の組み立ては Kivy が要る。ゲームの外では建てられないのが正しい
        if "kivy unavailable" in line or "panel failed" in line:
            self.lines.append(line)
            return
        raise AssertionError(line)

    def state_path(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        try:
            return json.load(io.open(path, encoding="utf-8"))
        except Exception:
            return default

    def write_json(self, path, data, **kw):
        io.open(path, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False))
        return True


def saved_positions():
    d = os.path.join(root, "equipment_slots")
    return json.load(io.open(os.path.join(d, os.listdir(d)[0]), encoding="utf-8"))["テスト"]


# ---------------------------------------------------------------- 純粋な決まり
sword = Item("w1", "weapon", "long_weapon", 580, size=(1, 4))
dagger = Item("w2", "weapon", "small_weapon", 451)
shield = Item("s1", "wearable", "shield", 300)
helm = Item("h1", "wearable", "headgear", 439)
ring = Item("r1", "wearable", "accessory", 120)
herb = Item("x1", "healing_item", "herb")

assert rules.region_at(0, 0) is None and rules.region_at(2, 0) == "head"
assert rules.fits(sword, 4, 2) == "right_hand"
assert rules.fits(sword, 4, 3) is None                   # 1段下げるとはみ出す
assert rules.fits(sword, 2, 2) == "body"                # 胴も縦4なので収まるが、種類で弾く
assert rules.accepts(sword, 2, 2, {}) == "wrong region body for hand"
assert rules.accepts(shield, 1, 5, {}) is None
assert rules.accepts(helm, 0, 2, {}) == "wrong region left_hand for head"
assert rules.accepts(helm, 2, 0, {"head": "other"}) == "region head occupied"
assert rules.accepts(herb, 2, 0, {}) == "not equipment"

items = {"w1": sword, "w2": dagger, "s1": shield, "h1": helm, "r1": ring}
slots = rules.slots_from_positions(
    {"w1": [4, 2], "w2": [0, 2], "h1": [2, 0], "r1": [4, 6], "s1": [9, 9]}, items)
assert slots == {"right_hand": "w1", "left_hand": "w2", "head": "h1", "accessory1": "r1"}, slots
assert rules.best(slots, items, "weapon") is sword
assert rules.best(slots, items, "wearable") is helm          # 439 > 120。合算しない
assert rules.best({}, items, "wearable") is None
assert rules.fit_scale(ring, "accessory1") == 2 and rules.fit_scale(sword, "right_hand") == 1
assert rules.fit_scale(shield, "left_hand") == 2                       # 偽の盾は 1×1 なので 2 倍
assert rules.fit_scale(Item("q", "wearable", "clothing", 1, size=(1, 2)), "body") == 2
# 自由枠: 腕と脚の下。手（武器・盾）以外の防具なら何でも入る（ズボンと靴を両方履ける）
pants = Item("p1", "wearable", "legwear", 50)
boots = Item("b1", "wearable", "leg_armor", 80)
assert rules.region_at(0, 8) == "free1" and rules.region_at(3, 9) == "free2"
assert rules.UNUSED_CELLS == ((0, 0), (1, 0), (4, 0), (5, 0), (0, 1), (1, 1), (4, 1), (5, 1))
assert rules.accepts(boots, 0, 8, {"legs": "p1"}) is None
assert rules.accepts(ring, 2, 8, {}) is None and rules.accepts(helm, 2, 8, {}) is None
assert rules.accepts(dagger, 0, 8, {}) == "wrong region free1 for hand"
assert rules.accepts(shield, 2, 8, {}) == "wrong region free2 for hand"
assert rules.accepts(boots, 0, 8, {"free1": "x"}) == "region free1 occupied"
items2 = {"p1": pants, "b1": boots}
slots2 = rules.slots_from_positions({"p1": [2, 6], "b1": [0, 8]}, items2)
assert slots2 == {"legs": "p1", "free1": "b1"}, slots2
# 自由枠の品は能力値に数えない（本体に渡す1つにも合算にも入らない）。防御の高い靴があっても脚のズボン
assert rules.best(slots2, items2, "wearable") is pants
assert rules.combined(slots2, items2, "wearable", 10) == (pants, 50.0)
assert rules.best({"free1": "b1"}, items2, "wearable") is None
assert rules.combined({"free1": "b1"}, items2, "wearable", 10) == (None, 0.0)

# ---------------------------------------------------------------- 画面と本体の偽物
root = tempfile.mkdtemp()
ctx = Ctx(root)
MOD.apply(ctx)
HOOKS = {
    "valid": ctx.hooks["scripts.hud.new_hud:InventoryGrid.is_valid_placement"],
    "change": ctx.hooks["scripts.hud.new_hud:InventoryItem.change_inventory"],
}
try_place_hook = ctx.hooks["scripts.hud.new_hud:InventoryGrid.try_place_item"]
popup_equip = ctx.hooks["scripts.hud.new_hud:ItemPopupMenu.on_equip_item"]
popup_unequip = ctx.hooks["scripts.hud.new_hud:ItemPopupMenu.on_unequip_item"]
toggle = ctx.hooks["scripts.hud.new_hud:InstanTaleHUD.toggle_center_inventory_visibility"]

player = Player()
player.give(sword, dagger, shield, helm, ring, herb)

# ui.find_hud は scripts.hud.new_hud.InstanTaleHUD の型で見分ける。偽の module を差す
hud_mod = types.ModuleType("scripts.hud.new_hud")


class InstanTaleHUD(Node):
    pass


hud_mod.InstanTaleHUD = InstanTaleHUD
hud_mod.InventoryGrid = Grid
sys.modules["scripts.hud.new_hud"] = hud_mod

hud = InstanTaleHUD()
host = Node()                    # HUD 直下の FloatLayout（overlay_host が返す）
hud.add_widget(host)
button_bar = Node()              # 右側の選択肢の入れ物
hud.right_buttons = [Node(disabled=False) for _ in range(4)]
for _b in hud.right_buttons:
    button_bar.add_widget(_b)
window = Node()                  # 所持品の窓
host.add_widget(window)
main = Grid(4, 6, player)
window.add_widget(main)
app = types.SimpleNamespace(player=player, world=types.SimpleNamespace(name="世界"), root=hud)
MOD.ui.find_app = lambda: app

# 装備欄（build_panel は Kivy が要るので、同じ形を手で組む）
panel = Node()
host.add_widget(panel)
mine = Grid(COLS, ROWS, player)
PSC = MOD.SCOPE_FOR(app, player)                         # 主人公の scope（鍵は名前、辞書は CONTAINER）
assert PSC["player"] and PSC["container"] is MOD.CONTAINER
setattr(mine, MOD.GRID_ATTR, PSC)
panel.add_widget(mine)
mine.x, mine.y = 0.0, 0.0
setattr(panel, MOD.PANEL_ATTR, {"grid": mine, "labels": {}, "cell": 65.0, "gap": 1.0, "owner_key": PSC["key"]})


touch_down = ctx.hooks["scripts.hud.new_hud:InventoryItem.on_touch_down"]


class Touch(object):
    def __init__(self):
        self.pos = (0, 0)
        self.grab_current = None


def on_touch_up():
    """本体の on_touch_up の中から下見が呼ばれる形を作る（包みは呼び出し元の名前を見る）。"""
    return HOOKS["valid"](Grid.is_valid_placement, mine, *CHECK)


def drop(widget, x, y_top):
    """本体のドロップ: touch_down → 下見（is_valid_placement）→ 通れば try_place_item → change_inventory。"""
    global CHECK
    gy = ROWS - y_top - widget.height_slots
    widget.collide_point = lambda *a: True
    touch_down(lambda self, t: None, widget, Touch())
    widget.clear_current_slots()
    CHECK = (x, gy, widget.width_slots, widget.height_slots)
    if not on_touch_up():
        widget.inventory.occupy(widget, *widget.item_instance.grid_pos) if False else None
        return
    try_place_hook(lambda self, w, pos: Grid.try_place_item(self, w, (x, gy)),
                   mine, widget, (x * 65.0 + 1, gy * 65.0 + 1))
    widget.change_inventory(mine)


w_sword = Widget(sword, main, (0, 0))
w_dagger = Widget(dagger, main, (1, 0))
w_helm = Widget(helm, main, (2, 0))
w_ring = Widget(ring, main, (3, 0))
w_herb = Widget(herb, main, (0, 4))

# ドロップ: 兜を頭へ
drop(w_helm, 2, 0)
assert w_helm.inventory is mine and w_helm.parent is window
assert player.equipments["wearable"] is helm
assert "h1" not in player.inventory.inventory                # 装備中は持ち物の辞書に居ない
assert w_helm.is_equipped and not w_sword.is_equipped
# 剣を右手へ、短剣を左手へ: weapon は攻撃力の高い剣
drop(w_sword, 4, 2)
drop(w_dagger, 0, 2)
assert player.equipments["weapon"] is sword
# 断る: 指輪を頭（兜が居る。種類違いなので置換もしない）へ → 下見で落ち、本体が元へ戻す
drop(w_ring, 3, 1)
assert w_ring.inventory is main and "r1" in player.inventory.inventory and w_helm.inventory is mine
drop(w_herb, 2, 4)
assert w_herb.inventory is main
# 置換: 別の兜を頭へ落とすと、元の兜は所持品の空きへ出て新しい兜が入る
helm2 = Item("h2", "wearable", "headgear", 900)
player.give(helm2)
w_helm2 = Widget(helm2, main, (2, 4))
drop(w_helm2, 2, 0)
assert w_helm2.inventory is mine and w_helm.inventory is main and w_helm.current_slots
assert player.equipments["wearable"] is helm2
# 所持品に空きが無ければ置換しない（下見で落ち、本体が元へ戻す）
main.is_valid_placement = lambda *a: False
drop(w_helm, 2, 0)
assert w_helm2.inventory is mine and w_helm.inventory is main
assert any("refused: no room" in l for l in ctx.lines)
del main.is_valid_placement
# 元に戻す（以降の試験は h1 が頭に居る前提）
w_helm.item_instance.grid_pos = [2, 4]
main.occupy(w_helm, 2, 4)
drop(w_helm, 2, 0)
assert w_helm.inventory is mine and w_helm2.inventory is main
# 断る: 装備欄の中で兜を胴へ → 元の頭へ戻る
drop(w_helm, 2, 2)
assert w_helm.inventory is mine and rules.top_left(w_helm.current_slots) == (2, ROWS - 1 - 0 - 0)
assert saved_positions() == {"h1": [2, 0], "w1": [4, 2], "w2": [0, 2]}, saved_positions()

# 右クリックの「装備」: 指輪は装飾1へ。盾は両手が埋まっているので右手の剣と入れ替え
popup_equip(None, types.SimpleNamespace(item=w_ring))
assert w_ring.inventory is mine and player.equipments["wearable"] is helm   # 439 > 120
assert w_ring.size == (129.0, 129.0) and w_ring.pos == (4 * 65.0, (ROWS - 6 - 2) * 65.0)   # 1x1 は 2x2 に広がる
w_shield = Widget(shield, main, (3, 0))
popup_equip(None, types.SimpleNamespace(item=w_shield))
assert w_shield.inventory is mine and w_sword.inventory is main
assert player.equipments["weapon"] is dagger                  # 剣が外れて短剣へ繰り下がる
assert player.equipments["wearable"] is helm                  # 盾 300 < 兜 439
# 右クリックの「外す」: 兜を外すと防具は盾へ
popup_unequip(None, types.SimpleNamespace(item=w_helm))
assert w_helm.inventory is main and player.equipments["wearable"] is shield
# 右クリックの「装備」: 脚が埋まっていれば2つ目の脚の防具は自由枠へ。外せば所持品へ戻る
player.give(pants)
player.give(boots)
w_pants = Widget(pants, main, (4, 4))
w_boots = Widget(boots, main, (5, 4))
popup_equip(None, types.SimpleNamespace(item=w_pants))
popup_equip(None, types.SimpleNamespace(item=w_boots))
assert w_pants.inventory is mine and w_boots.inventory is mine
assert saved_positions()["p1"] == [2, 6] and saved_positions()["b1"] == [0, 8], saved_positions()
popup_unequip(None, types.SimpleNamespace(item=w_pants))
popup_unequip(None, types.SimpleNamespace(item=w_boots))
assert w_pants.inventory is main and w_boots.inventory is main
assert "p1" not in saved_positions() and "b1" not in saved_positions()
# 装備でない品はプレイヤーの品なので MOD が受けて何もしない。他人の品は本体へ素通し
passed = []
popup_equip(lambda self: passed.append(self), types.SimpleNamespace(item=Widget(herb, main)))
assert not passed
other = Widget(Item("n1", "weapon", "small_weapon", 1), main)
other.item_instance.obtainer = object()
popup_equip(lambda self: passed.append(self), types.SimpleNamespace(item=other))
assert passed

# セーブ: 書き出す JSON の player_data.inventory へ装備欄の品を足す。生きている辞書には触らない
write_hook = ctx.hooks["scripts.save_codec:write_obfuscated_json_file"]
data = {"player_data": {"inventory": {k: {"name": k} for k in player.inventory.inventory}}}
written = {}
write_hook(lambda path, d: written.update(d), "savedata.json", data)
assert set(written["player_data"]["inventory"]) >= {"w1", "s1", "w2"}
assert written["player_data"]["inventory"]["s1"] == {"id": "s1", "name": "s1"}
assert "s1" not in player.inventory.inventory and "w1" in player.inventory.inventory
write_hook(lambda path, d: None, "world_data.json", {"areas": {}})   # セーブ以外はそのまま

# 開いたとき: 売った品は控えから落ち、本体が装備しているのに控えに無い品は拾われる
MOD.CONTAINER.pop("w2").obtainer = None                      # 売った品は持ち主が変わる
player.equipments = {"weapon": sword}
toggle(lambda self: None, hud)
positions = saved_positions()
assert "w2" not in positions and positions["s1"] == [4, 2], positions
assert positions["w1"] == [0, 2], positions                  # 右手は盾なので、空いている左手へ
assert "w1" not in player.inventory.inventory and MOD.CONTAINER["w1"] is sword
assert any(l.startswith("dropped 'w2'") for l in ctx.lines)
assert any("adopted 'w1'" in l for l in ctx.lines)

# 開いている間は右側の選択肢を親ごと隠し、閉じると戻す。各ボタンの disabled は触らない
assert button_bar.disabled is True and all(b.opacity == 0.0 for b in hud.right_buttons)
assert all(b.disabled is False for b in hud.right_buttons)
host.remove_widget(window)                                   # 閉じた（窓が無い）
toggle(lambda self: None, hud)
assert button_bar.disabled is False and all(b.opacity == 1.0 for b in hud.right_buttons)
host.add_widget(window)
# 本体の別の経路で窓が消えたあと、選択肢の組み直しで戻る
toggle(lambda self: None, hud)                               # 開いた → 隠れる
assert all(b.opacity == 0.0 for b in hud.right_buttons)
host.remove_widget(window)                                   # 本体が窓を消した（toggle を通らない）
ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"](lambda self: None, app)
assert button_bar.disabled is False and all(b.opacity == 1.0 for b in hud.right_buttons)
assert any(l == "choice buttons restored" for l in ctx.lines)
host.add_widget(window)

# 別の世界をロード: 前の世界の品は辞書から落ち、新しい世界の所持品には出ない。セーブへの合流も世界を見る
assert MOD.CONTAINER, "the container should hold this world's items"
world_b = types.SimpleNamespace(name="別の世界")
player_b = Player()
player_b.give(herb)
app_b = types.SimpleNamespace(player=player_b, world=world_b, root=hud)
MOD.ui.find_app = lambda: app_b
data_b = {"world_data": {"name": "別の世界"}, "player_data": {"inventory": {}}}
written = {}
write_hook(lambda path, d: written.update(d), "savedata.json", data_b)
assert written["player_data"]["inventory"] == {}, written   # 前の世界の品を別の世界のセーブに足さない
toggle(lambda self: None, hud)
assert not MOD.CONTAINER and set(player_b.inventory.inventory) == {"x1"}, (MOD.CONTAINER, player_b.inventory.inventory)
assert any(l.startswith("world changed") for l in ctx.lines)
MOD.ui.find_app = lambda: app

# 合算: 最高値はそのまま、残りは圧縮して足す。1品なら今と同じ
player.give(sword, dagger, helm, ring)
store = getattr(sys, MOD.STORE_ATTR)
bucket = store.load(MOD.state.playthrough_key(app))            # 控えは世界×主人公
bucket["テスト"] = {"w1": [4, 2], "w2": [0, 2], "h1": [2, 0], "r1": [4, 6]}
toggle(lambda self: None, hud)
assert set(MOD.CONTAINER) == {"w1", "w2", "h1", "r1"}, set(MOD.CONTAINER)
base_hook = ctx.hooks["scripts.functions:get_base_damage_value"]
dmg_hook = ctx.hooks["scripts.functions:get_instant_damage"]
npc_hook = ctx.hooks["scripts.characters:Character.get_npc_defense"]
battle_hook = ctx.hooks["__main__:BattlePhaseManager.resolve_battle_effect"]
status_hook = ctx.hooks["scripts.hud.new_hud:InstanTaleHUD.update_status_texts"]
seen = lambda *a: a
MOD.COMBINE_SLOTS = False
assert base_hook(seen, 390, 580) == (390, 580)                         # 切っていれば素通し
MOD.COMBINE_SLOTS, MOD.COMBINE_ATTACK_PERCENT, MOD.COMBINE_DEFENSE_PERCENT = True, 50, 10
assert base_hook(seen, 390, 580) == (390, 580 + 451 * 0.5), base_hook(seen, 390, 580)
assert base_hook(seen, 390, 100) == (390, 100)                         # 最高値でない値は他人の呼び出し
# 防御: 戦闘の1手の中で、直前の敵の防御と違う値が防具の最高値なら合算
assert dmg_hook(seen, 800, 439) == (800, 439)                          # 手の外では触らない
def one_turn(self):
    npc_hook(lambda s: 439, None)                                       # 敵の防御が偶然同じ値
    assert dmg_hook(seen, 800, 439) == (800, 439)
    npc_hook(lambda s: 120, None)
    assert dmg_hook(seen, 800, 439) == (800, 439 + 120 * 0.1)
    assert dmg_hook(seen, 800, 120) == (800, 120)                       # 敵被弾
    return "turn"
assert battle_hook(one_turn, None) == "turn"
assert dmg_hook(seen, 800, 439) == (800, 439)                          # 手が終われば触らない
# 画面上部: 括弧の中を合算の値に。最高値でない括弧は触らない
text = "Atk:432(+580)\nDef:0(+439)\nExp:1/2"
assert status_hook(lambda s, i, v: v, hud, None, text) == "Atk:432(+806)\nDef:0(+451)\nExp:1/2"
assert status_hook(lambda s, i, v: v, hud, None, "Atk:432(+100)\nDef:0(+439)") == "Atk:432(+100)\nDef:0(+451)"
assert any(l.startswith("combine weapon: 580 -> 805.5") for l in ctx.lines)
# 装備欄が変わったら能力欄を描き直す（本体の文字列が同じでも合算の値で描く）
hud.status_texts = "Atk:432(+580)\nDef:0(+439)"
hud.update_status_texts = lambda inst, v: status_hook(lambda s, i, v2: setattr(hud, "painted", v2), hud, inst, v)
bucket["テスト"] = {"w1": [4, 2], "h1": [2, 0]}
toggle(lambda self: None, hud)                               # 短剣は所持品へ戻る
mine.taken = set()                                           # 偽グリッドの占有を空に（古い偽ウィジェットは片付いている）
w_dagger2 = Widget(dagger, main, (1, 5))
drop(w_dagger2, 0, 2)                                        # 左手へ。最高値の剣は変わらない
assert hud.painted == "Atk:432(+806)\nDef:0(+439)", getattr(hud, "painted", None)
# 窓口 combat: 主人公は装備欄（合算）、仲間は本体の equipments の 1 品
from instantale_modloader import combat, equipment
assert combat.source_of(combat.ATTACK).endswith("equipment_slots")
assert combat.attack(app, player) == 580 + 451 * 0.5 and combat.defense(app, player) == 439
mate = Player(); mate.name = "仲間"
spear = Item("k1", "weapon", "long_weapon", 300, size=(1, 4))
mate.give(spear)
mate.equipments = {"weapon": "k1"}
assert combat.attack(app, mate) == 300 and combat.defense(app, mate) is None
mate.equipments = {"weapon": spear}
assert combat.attack(app, mate) == 300
mate.equipments = {"weapon": "missing"}
assert combat.attack(app, mate) is None
MOD.COMBINE_SLOTS = False
assert combat.attack(app, player) == 580                    # 合算を切れば最高値
MOD.COMBINE_SLOTS = True
# 本体の Manager が MOD 以外の経路で走ったら、装備欄から weapon / wearable を組み直す
best_wearable = player.equipments.get("wearable")
assert best_wearable is not None
player.equipments.pop("wearable")                             # 本体の unequip は枠を無条件に落とす
ctx.hooks["__main__:ItemUnequipManager.unequip_item"](lambda self, item: None, object(), herb)
assert player.equipments.get("wearable") is best_wearable, player.equipments
# 装備が変わらないときは本体の equip_item（装備の効果音が鳴る）を通さない。
# 戦闘の1手では合算を入れていても通さない。組み直し（force）は、画面上部の括弧の値が食い違うときだけ通す
equips = []


class FakeEquipManager(object):
    def __init__(self, app):
        self.app = app

    def equip_item(self, item):
        equips.append(item)


main_module = sys.modules["__main__"]
main_module.ItemEquipManager = FakeEquipManager
unequip_hook = ctx.hooks["__main__:ItemUnequipManager.unequip_item"]
assert battle_hook(lambda self: "turn", None) == "turn"
assert not equips, equips
hud.status_texts = "Atk:432(+580)\nDef:0(+439)\nExp:1/2"        # 本体の括弧が装備欄の最高値と合っている
unequip_hook(lambda self, item: None, object(), herb)            # 枠は落とさない
assert not equips, equips
hud.status_texts = "Atk:432(+300)\nDef:0(+439)\nExp:1/2"        # 武器の括弧だけ古い
unequip_hook(lambda self, item: None, object(), herb)
assert [getattr(i, "id", None) for i in equips] == ["w1"], equips
assert any(l.startswith("refresh weapon: the status shows (+300)") for l in ctx.lines)
del main_module.ItemEquipManager
hud.status_texts = "Atk:432(+580)\nDef:0(+439)"
# 1品だけなら合算を入れても同じ値
bucket["テスト"] = {"w1": [4, 2]}
MOD.CONTAINER.clear(); player.give(sword, dagger, helm, ring)
toggle(lambda self: None, hud)
assert base_hook(seen, 390, 580) == (390, 580)
MOD.COMBINE_SLOTS = False

# ---------------------------------------------------------------- 仲間の装備欄（段2）
# 402_ の受け渡しの窓: 右側が仲間のグリッド（場面 party_transfer）。開く前に仲間の装備欄の品を辞書から抜く
mate.id = "78"
mate.equipments = {"weapon": "k1"}                              # 402_ の直書き（id の文字列）
twin_hook = ctx.hooks["__main__:InstantaleApp.toggle_twin_inventory_window"]
# 店を開く本体の lambda はキーワードで渡してくる。二重に渡さず、そのまま本体へ届く（版21）
got = []
twin_hook(lambda self, left_inventory_obtainer, right_inventory_obtainer, left_label_text, situation:
          got.append((left_inventory_obtainer, right_inventory_obtainer, left_label_text, situation)),
          app, left_inventory_obtainer=player, right_inventory_obtainer="店主",
          left_label_text="x", situation="trade")
assert got == [(player, "店主", "x", "trade")], got
twin_hook(lambda self, l, r, lab, sit: None, app, player, mate, "x", "party_transfer")
NSC = MOD.SCOPE_FOR(app, mate, create=False)
assert NSC is not None and not NSC["player"] and NSC["key"] == "npc:78"
assert "k1" in NSC["container"] and "k1" not in mate.inventory.inventory   # 直書きの装備を拾って辞書から抜いた
assert any("npc:78: adopted 'k1'" in l for l in ctx.lines)
# 装備欄（build_panel は Kivy が要るので、同じ形を手で組む）と受け渡しの窓
twin_window = Node()
host.add_widget(twin_window)
twin = Grid(4, 6, mate)
twin.situation = "party_transfer"
twin_window.add_widget(twin)
npanel = Node()
host.add_widget(npanel)
nmine = Grid(COLS, ROWS, mate)
setattr(nmine, MOD.GRID_ATTR, NSC)
npanel.add_widget(nmine)
nmine.x, nmine.y = 0.0, 0.0
setattr(npanel, MOD.PANEL_ATTR, {"grid": nmine, "labels": {}, "cell": 65.0, "gap": 1.0, "owner_key": NSC["key"]})
w_spear = Widget(spear, nmine, (4, ROWS - 2 - 4))               # 拾った槍は右手に居る
helm2b = Item("h9", "wearable", "headgear", 50)
mate.give(helm2b)
w_helm2b = Widget(helm2b, twin, (0, 0))
# 402_ の「装備」は窓口を通してここへ来る
assert equipment.equipped(app, mate, helm2b) is False and equipment.equipped(app, mate, spear) is True
assert equipment.toggle(app, mate, helm2b) == "equipped"
assert "h9" in NSC["container"] and "h9" not in mate.inventory.inventory
assert mate.equipments == {"weapon": "k1", "wearable": "h9"}, mate.equipments   # 辞書には id で書く
assert combat.defense(app, mate) == 50 and combat.attack(app, mate) == 300
assert equipment.toggle(app, mate, helm2b) == "unequipped"
assert "h9" not in NSC["container"] and "h9" in mate.inventory.inventory
assert mate.equipments == {"weapon": "k1"}, mate.equipments
assert equipment.toggle(app, mate, herb) is None                    # 仲間の品でなければ 402_ に任せる
# セーブ: 仲間の装備欄の品は npcs[<id>].inventory へ足す。主人公の品は主人公へ
data = {"world_data": {"name": "世界"}, "player_data": {"inventory": {}}, "npcs": {"78": {"inventory": {}}}}
written = {}
write_hook(lambda path, d: written.update(d), "savedata.json", data)
assert "k1" in written["npcs"]["78"]["inventory"] and "w1" in written["player_data"]["inventory"]
assert "k1" not in written["player_data"]["inventory"]
# 主人公の品は仲間の装備欄へ置けない（渡す前の品）
w_ring2 = Widget(ring, twin, (1, 0))
ring.obtainer = player
assert equipment.toggle(app, mate, ring) is None
ring.obtainer = player

# 段3: 仲間の装備欄から主人公側へ直接引く。402_ が持ち物の辞書と持ち主を移し（窓口の答えを見て
# `equipments` には触らない）、333 は品を仲間の持ち物へ戻さず、`equipments` を自分で外す
assert "k1" in NSC["container"] and mate.equipments.get("weapon") == "k1"
left = Grid(4, 6, player)
left.situation = "party_transfer"
twin_window.add_widget(left)


def handover(widget, new):
    """402_ の sync_transfer と同じ結果（本体の移動の後、辞書・id・持ち主を新しい側へ）。"""
    widget.inventory = new
    mate.inventory.inventory.pop("k1", None)
    player.inventory.inventory["k1"] = spear
    spear.obtainer = player


HOOKS["change"](handover, w_spear, left)
assert "k1" not in NSC["container"], NSC["container"]
assert "k1" not in mate.inventory.inventory, mate.inventory.inventory   # 仲間の持ち物へ戻さない
assert player.inventory.inventory.get("k1") is spear
assert "weapon" not in mate.equipments, mate.equipments                 # 書くのは 333
assert any("npc:78: 'k1' handed to" in l for l in ctx.lines), ctx.lines[-5:]
assert equipment.equipped(app, mate, spear) is False

# 段4: 身に着けている品（`equipment.gear`）。部位の並び順で、主人公にも答える
worn = equipment.gear(app, player)
assert worn, worn
assert [r for r, _i in worn] == [r for r in rules.REGIONS if r in dict(worn)], worn
assert all(item is not None for _r, item in worn)
assert equipment.toggle(app, mate, helm2b) == "equipped"
assert equipment.gear(app, mate) == [("head", helm2b)], equipment.gear(app, mate)
# ロード直後（窓をまだ開いていない）: 品は持ち物の辞書に居て、装備欄の辞書には無い／古い品が残る
NSC["container"].clear()
mate.inventory.inventory["h9"] = helm2b
assert equipment.gear(app, mate) == [("head", helm2b)], equipment.gear(app, mate)
stale = Item("h9", "wearable", "headgear", 50)
NSC["container"]["h9"] = stale                                    # ロード前の品
assert equipment.gear(app, mate)[0][1] is helm2b                      # 持ち物の辞書を先に引く
stranger = Player(); stranger.name = "他人"; stranger.id = "99"
assert equipment.gear(app, stranger) is None                         # 装備欄を使っていなければ None

# 段5: 窓を開かずに入れる（`equipment.equip`。407_ の初期装備が呼ぶ）。
# 窓を開くときと同じ道で、控えに位置を書き、装備欄の辞書へ移し、`equipments` を id で合わせる
rookie = Player(); rookie.name = "新人"; rookie.id = "81"
r_sword = Item("r1", "weapon", "small_weapon", 120)
r_coat = Item("r2", "wearable", "clothing", 40)
r_knife = Item("r3", "weapon", "small_weapon", 60)
r_axe = Item("r4", "weapon", "large_weapon", 90)
r_herb = Item("r5", "healing_item", "herb")
rookie.give(r_sword, r_coat, r_knife, r_axe, r_herb)
assert MOD.SCOPE_FOR(app, rookie, create=False) is None             # まだ装備欄を持っていない
assert equipment.equip(app, rookie, r_sword) == "equipped"
assert equipment.equip(app, rookie, r_coat) == "equipped"
RSC = MOD.SCOPE_FOR(app, rookie, create=False)
assert RSC is not None and set(RSC["container"]) == {"r1", "r2"}, RSC["container"]
assert "r1" not in rookie.inventory.inventory and "r2" not in rookie.inventory.inventory
assert rookie.equipments == {"weapon": "r1", "wearable": "r2"}, rookie.equipments
saved_positions = store.load(MOD.state.playthrough_key(app)).get("npc:81")
assert set(saved_positions or {}) == {"r1", "r2"}, saved_positions            # 控えに載る＝ロードをまたぐ
assert [r for r, _i in equipment.gear(app, rookie)] == ["right_hand", "body"], equipment.gear(app, rookie)
assert any("npc:81: equipped 'r1' into right_hand without the window" in l for l in ctx.lines)
assert equipment.equip(app, rookie, r_sword) == "equipped"                    # 二度目は何もしない
assert equipment.equip(app, rookie, r_knife) == "equipped"                    # 右手が埋まれば左手
assert equipment.equip(app, rookie, r_axe) == "no free slot"                  # 手が両方埋まった
assert "r4" in rookie.inventory.inventory                                     # 断った品は持ち物のまま
assert equipment.equip(app, rookie, r_herb) == "not equipment"
# 段6: 部位を指定した操作（`slots` / `preview` / `place` / `remove`。画面を持つ MOD が呼ぶ）
fitter = Player(); fitter.name = "試着"; fitter.id = "83"
f_sword = Item("f1", "weapon", "small_weapon", 120)
f_knife = Item("f2", "weapon", "small_weapon", 60)
f_axe = Item("f3", "weapon", "large_weapon", 90, size=(1, 4))
f_coat = Item("f4", "wearable", "clothing", 40)
fitter.give(f_sword, f_knife, f_axe, f_coat)
for _spot, _item in zip(((0, 5), (1, 5), (2, 2), (3, 5)), (f_sword, f_knife, f_axe, f_coat)):
    _item.grid_pos = list(_spot)


def worn_now():
    return {region: held for region, _label, held in equipment.slots(app, fitter) if held is not None}


assert [row[0] for row in equipment.slots(app, fitter)] == list(rules.REGIONS) and not worn_now()
assert equipment.preview(app, fitter, f_sword, "right_hand")["attack"] == (0, 120)
assert equipment.preview(app, fitter, f_sword, "body") is None                # 入らない部位
assert not worn_now()                                                         # 見込みは何も動かさない
assert equipment.place(app, fitter, f_sword, "body") == equipment.WRONG_REGION
assert equipment.place(app, fitter, sword, "right_hand") == equipment.NOT_HELD
assert equipment.place(app, fitter, f_sword, "right_hand") == "equipped"
assert worn_now() == {"right_hand": f_sword} and "f1" not in fitter.inventory.inventory
assert fitter.equipments == {"weapon": "f1"}, fitter.equipments
assert equipment.place(app, fitter, f_knife, "left_hand") == "equipped"
assert equipment.place(app, fitter, f_knife, "right_hand") == "equipped"      # 左右の持ち替え
assert worn_now() == {"right_hand": f_knife, "left_hand": f_sword}, worn_now()
assert equipment.preview(app, fitter, f_axe, "left_hand")["attack"] == (120, 90)
assert equipment.place(app, fitter, f_axe, "left_hand") == "equipped"         # 居た品は所持品の空きへ
assert worn_now() == {"right_hand": f_knife, "left_hand": f_axe} and f_sword.grid_pos == [0, 5]
assert fitter.inventory.inventory.get("f1") is f_sword and fitter.equipments == {"weapon": "f3"}
assert equipment.preview(app, fitter, None, "left_hand")["attack"] == (90, 60)
# 所持品が一杯なら、居た品が戻れないので断る。外すのも断るが、ほかの人へ移す品（room=False）は外せる
_filler = [Item("g%d" % n, "material", "metal") for n in range(24)]
for n, _item in enumerate(_filler):
    _item.grid_pos = [n % 4, n // 4]
fitter.give(*_filler)
assert equipment.place(app, fitter, f_sword, "left_hand") == equipment.NO_ROOM
assert equipment.remove(app, fitter, f_axe) == equipment.NO_ROOM
_spots = [_item.grid_pos for _item in _filler]
for _item in _filler:                                                         # 手に入れたままの品は位置を持たない
    _item.grid_pos = None
assert equipment.place(app, fitter, f_sword, "left_hand") == equipment.NO_ROOM
assert equipment.remove(app, fitter, f_axe) == equipment.NO_ROOM
for _item, _spot in zip(_filler, _spots):
    _item.grid_pos = _spot
assert worn_now() == {"right_hand": f_knife, "left_hand": f_axe}              # 断ったら何も動かない
assert equipment.remove(app, fitter, f_axe, room=False) == "unequipped"
assert worn_now() == {"right_hand": f_knife} and fitter.equipments == {"weapon": "f2"}
assert equipment.remove(app, fitter, f_axe) == equipment.NOT_HELD
# 外した品は、控えを読み直しても戻って来ない
assert set(store.load(MOD.state.playthrough_key(app)).get("npc:83") or {}) == {"f2"}
fitter.inventory.inventory.clear()
# 着けている品と同じ鍵の品を渡されても、着けている品は消えない
donor = Player(); donor.name = "渡す人"; donor.id = "84"
taker = Player(); taker.name = "受け取る人"; taker.id = "85"
t_worn, t_same = Item("dup", "weapon", "small_weapon", 50), Item("dup", "weapon", "small_weapon", 10)
taker.give(t_worn)
donor.give(t_same)
assert equipment.slots(app, taker) and equipment.place(app, taker, t_worn, "right_hand") == "equipped"
from instantale_modloader import ids as _ids  # noqa: E402
_claim, _ids.claim = _ids.claim, lambda _app, kind, used=(), write=None: "item_9" if "dup" in used else "dup"
assert MOD.item_api.hand_over(app, t_same, donor, taker) == "item_9"
_ids.claim = _claim
assert [held for _region, _label, held in equipment.slots(app, taker) if held is not None] == [t_worn]
assert list(taker.inventory.inventory.values()) == [t_same]

assert equipment.equip(app, player, sword) is None                           # 主人公は窓口の外
assert combat.attack(app, rookie) == 120 and combat.defense(app, rookie) == 40
# ロードの後、窓を開かずに戦う。仲間の scope は捨てられ、本体は仲間の `equipments` を保存しないので空。
# それでも控えの位置と持ち物から装備の値を答える（実機で、ロード前に装備させた仲間の武器が数に入らなかった）。
# 戦闘の計算の中から呼ばれるので、scope は作らず、持ち物の辞書も動かさない
ctx.hooks["__main__:World.__init__"](lambda self, d, *a: None, object(), {}, app)
rookie_loaded = Player(); rookie_loaded.name = "新人"; rookie_loaded.id = "81"
rookie_loaded.give(Item("r1", "weapon", "small_weapon", 120), Item("r2", "wearable", "clothing", 40))
assert MOD.SCOPE_FOR(app, rookie_loaded, create=False) is None
assert combat.attack(app, rookie_loaded) == 120 and combat.defense(app, rookie_loaded) == 40
assert MOD.SCOPE_FOR(app, rookie_loaded, create=False) is None                 # 作っていない
assert set(rookie_loaded.inventory.inventory) == {"r1", "r2"}                  # 持ち物は動かしていない
assert combat.attack(app, stranger) is None                                    # 控えの無い人は従来どおり
# ロードの後、窓を開かずに2つ目の手の品を渡す。控えで右手が埋まっているのに、装備欄の辞書が空なので
# 右手を空きと読んで割り当て、組み直しで「同じ部位に2つ目」として落としていた
r_knife_loaded = Item("r6", "weapon", "small_weapon", 60)
rookie_loaded.give(r_knife_loaded)
assert equipment.equip(app, rookie_loaded, r_knife_loaded) == "equipped"
assert [r for r, _i in equipment.gear(app, rookie_loaded)] == ["right_hand", "left_hand", "body"], \
    equipment.gear(app, rookie_loaded)

# ---------------------------------------------------------------- 同じ世界のロード・別の主人公
# 装備中の品は装備欄の辞書にだけ居る。ロードでそれを捨てないと、セーブの後に手に入れて装備した品が
# 控えの位置から拾い直されて生き返る（品が増える）。別の主人公には前の主人公の品が持ち物へ返る
load_hook = ctx.hooks["__main__:World.__init__"]
p1 = Player()
c1 = Item("c1", "wearable", "headgear", 10)
c2 = Item("c2", "weapon", "small_weapon", 20)                 # セーブの後で手に入れて装備した品
p1.give(c1, c2)
app_r = types.SimpleNamespace(player=p1, world=types.SimpleNamespace(name="世界"), root=hud)
save_same = {"world_data": {"name": "世界"}, "player_data": {"name": "テスト", "inventory": {"c1": {}}}}
load_hook(lambda self, d, *a: None, object(), save_same, app_r)   # ここまでの試験の品を持ち越さない
MOD.ui.find_app = lambda: app_r
bucket = store.load(MOD.state.playthrough_key(app_r))
bucket["テスト"] = {"c1": [2, 0], "c2": [0, 2]}
toggle(lambda self: None, hud)
assert set(MOD.CONTAINER) == {"c1", "c2"} and not p1.inventory.inventory, MOD.CONTAINER
# 同じ世界・同じ主人公のセーブを読み直す。セーブには c1 だけが合流している
p2 = Player()
c1_loaded = Item("c1", "wearable", "headgear", 10)
p2.give(c1_loaded)
load_hook(lambda self, d, *a: None, object(), save_same, app_r)
assert not MOD.CONTAINER, MOD.CONTAINER
app_r.player = p2
toggle(lambda self: None, hud)
assert set(MOD.CONTAINER) == {"c1"} and MOD.CONTAINER["c1"] is c1_loaded, MOD.CONTAINER
assert "c2" not in p2.inventory.inventory, p2.inventory.inventory          # 生き返らない
assert "c2" not in bucket["テスト"], bucket["テスト"]
assert any(l.startswith("load (") and "dropped 2 item(s)" in l for l in ctx.lines)
# ロードしてすぐ戦う（窓を開かない）。1手の前に装備欄を組み直し、本体の装備を外さない（版22）
load_hook(lambda self, d, *a: None, object(), save_same, app_r)
p5 = Player()
c1_battle = Item("c1", "wearable", "headgear", 10)
p5.give(c1_battle)
p5.equipments = {"wearable": c1_battle}                  # 本体はセーブから装備を戻している
app_r.player = p5
assert not MOD.CONTAINER
before = len(ctx.lines)
assert battle_hook(lambda self: "turn", None) == "turn"
assert p5.equipments.get("wearable") is c1_battle, p5.equipments      # 素手・裸にしない
assert set(MOD.CONTAINER) == {"c1"} and "c1" not in p5.inventory.inventory, MOD.CONTAINER
assert not any("-> None" in l for l in ctx.lines[before:]), ctx.lines[before:]
# 同じ世界で別の主人公を作った。前の主人公の品も控えも渡らない
p3 = Player(); p3.name = "別人"
herb3 = Item("x3", "healing_item", "herb")
p3.give(herb3)
save_other = {"world_data": {"name": "世界"}, "player_data": {"name": "別人", "inventory": {"x3": {}}}}
load_hook(lambda self, d, *a: None, object(), save_other, app_r)
app_r.player = p3
toggle(lambda self: None, hud)
assert not MOD.CONTAINER and set(p3.inventory.inventory) == {"x3"}, (MOD.CONTAINER, p3.inventory.inventory)
assert c1_loaded.obtainer is p2                                         # 前の主人公の品はそのまま
other_bucket = store.load(MOD.state.playthrough_key(app_r))
assert MOD.state.playthrough_key(app_r) == "世界×別人" and "テスト" not in other_bucket, other_bucket
assert equipment.gear(app_r, p3) is None
# 世界名だけの控え（版17まで）は、初めて引いた主人公へ移して元から消す
store.save("旧世界", {"古参": {"c9": [2, 0]}, "npc:5": {"k9": [4, 2]}, "他人": {"z": [2, 0]}})
p4 = Player(); p4.name = "古参"
c9 = Item("c9", "wearable", "headgear", 5)
p4.give(c9)
app_old = types.SimpleNamespace(player=p4, world=types.SimpleNamespace(name="旧世界"), root=hud)
MOD.ui.find_app = lambda: app_old
toggle(lambda self: None, hud)
moved = store.load("旧世界×古参")
# 別の主人公（他人）の分があるファイルでは、仲間の分は誰の周回のものか分からないので残す
assert moved == {"古参": {"c9": [2, 0]}}, moved
assert store.load("旧世界") == {"npc:5": {"k9": [4, 2]}, "他人": {"z": [2, 0]}}, store.load("旧世界")
assert any("left the companions in the world file '旧世界'" in l and "他人" in l for l in ctx.lines)
assert set(MOD.CONTAINER) == {"c9"}, MOD.CONTAINER
# 別の主人公が居ないファイルなら、仲間の分も一緒に移す
store.save("古い村", {"古参": {"c9": [2, 0]}, "npc:5": {"k9": [4, 2]}})
app_old.world = types.SimpleNamespace(name="古い村")
toggle(lambda self: None, hud)
# （主人公の分の中身は、同じ主人公で世界を替えたので組み直しで変わる。見るのは移ったかだけ）
got = store.load("古い村×古参")
assert "古参" in got and got.get("npc:5") == {"k9": [4, 2]}, got
assert store.load("古い村") == {}, store.load("古い村")
# ファイルに別の主人公の名が無くても、別の MOD の控えにその世界の別の周回があれば仲間の分は残す
store.save("廃都", {"npc:5": {"k9": [4, 2]}})
os.makedirs(os.path.join(root, "other_mod"), exist_ok=True)
io.open(os.path.join(root, "other_mod", "廃都×死んだ人.json"), "w", encoding="utf-8").write("{}")
app_old.world = types.SimpleNamespace(name="廃都")
toggle(lambda self: None, hud)
assert "npc:5" not in store.load("廃都×古参"), store.load("廃都×古参")
assert store.load("廃都") == {"npc:5": {"k9": [4, 2]}}, store.load("廃都")
assert any("left the companions in the world file '廃都'" in l and "廃都×死んだ人" in l for l in ctx.lines)
MOD.ui.find_app = lambda: app

# ---------------------------------------------------------------- 部位の札の訳
from instantale_modloader import i18n
with i18n.override("en"):
    assert MOD.t(rules.LABELS["right_hand"]) == "R. Hand", MOD.t(rules.LABELS["right_hand"])
    assert MOD.t(rules.LABELS["accessory2"]) == "Acc.", MOD.t(rules.LABELS["accessory2"])
with i18n.override("ja"):
    assert MOD.t(rules.LABELS["head"]) == "頭", MOD.t(rules.LABELS["head"])
assert set(rules.LABELS) == set(rules.REGIONS), rules.LABELS

# ---------------------------------------------------------------- 英語の世界の品（鍵はゲームの訳 Attack / Defense）
en_sword = Item("en_sword", "weapon", "medium_weapon")
en_sword.attributes = {"item_detail": "medium_weapon", "Attack": 88, "Buy Price": 500}
en_knife = Item("en_knife", "weapon", "small_weapon")
en_knife.attributes = {"item_detail": "small_weapon", "Attack": 20, "Buy Price": 50}
en_helm = Item("en_helm", "wearable", "headgear")
en_helm.attributes = {"item_detail": "headgear", "Defense": 40, "Sell Price": 30}
en_mail = Item("en_mail", "wearable", "body_armor")
en_mail.attributes = {"item_detail": "body_armor", "Defense": 120, "Sell Price": 90}
assert rules.stat_of(en_sword, "攻撃力") == 88.0, rules.stat_of(en_sword, "攻撃力")
assert rules.stat_of(en_mail, "防御力") == 120.0, rules.stat_of(en_mail, "防御力")
assert rules.stat_of(en_mail, "攻撃力") == 0.0
en_items = {it.id: it for it in (en_sword, en_knife, en_helm, en_mail)}
en_slots = {"right_hand": "en_knife", "left_hand": "en_sword", "head": "en_helm", "body": "en_mail"}
assert rules.best(en_slots, en_items, "weapon") is en_sword
assert rules.best(en_slots, en_items, "wearable") is en_mail
chosen_en, total_en = rules.combined(en_slots, en_items, "wearable", 50)
assert chosen_en is en_mail and total_en == 120.0 + 40 * 0.5, (chosen_en, total_en)

# ---------------------------------------------------------------- しまう装備欄（次に開くとき使い回す分）
# 残すのは、まだこの装備欄に居て、辞書の品と同じ品を指し、作ったときと絵・大きさが同じウィジェットだけ。
# マスの占有は全部外す（残すと、使い回したグリッドで空いた部位へ置けなくなる）
keep_host = Node()
keep_window = Node()
keep_host.add_widget(keep_window)
keep_main = Grid(4, 6, player)
keep_window.add_widget(keep_main)
keep_panel = Node()
keep_host.add_widget(keep_panel)
keep_mine = Grid(COLS, ROWS, player)
keep_panel.add_widget(keep_mine)
k_same = Item("k1", "wearable", "headgear", 10)
k_moved = Item("k2", "wearable", "accessory", 10)
k_redrawn = Item("k3", "wearable", "accessory", 10)
k_gone = Item("k4", "wearable", "accessory", 10)
k_swapped = Item("k5", "wearable", "accessory", 10)
for _item in (k_same, k_moved, k_redrawn, k_gone, k_swapped):
    _item.image_src, _item.rarity = "a.png", "common"
keep_dict = {"k1": k_same, "k3": k_redrawn, "k5": Item("k5", "wearable", "accessory", 10)}
w_same = Widget(k_same, keep_mine, (2, 9))
w_moved = Widget(k_moved, keep_mine, (4, 3))
w_redrawn = Widget(k_redrawn, keep_mine, (0, 1))
w_gone = Widget(k_gone, keep_mine, (2, 1))
w_swapped = Widget(k_swapped, keep_mine, (4, 1))
for _w in (w_same, w_moved, w_redrawn, w_gone, w_swapped):
    keep_panel.remove_widget(_w)
    keep_window.add_widget(_w)                 # 品の親はウィンドウ
w_moved.clear_current_slots()
w_moved.inventory = keep_main                   # 所持品へ移った品
stale_slot = types.SimpleNamespace(occupied=True, item=w_gone)
keep_mine.slots = [types.SimpleNamespace(), stale_slot]
keep_metrics = {
    "grid": keep_mine, "container": keep_dict,
    "widgets": [w_same, w_moved, w_redrawn, w_gone, w_swapped],
    "signatures": {"k1": (id(k_same), "a.png", "common", 1, 1), "k2": (id(k_moved), "a.png", "common", 1, 1),
                   "k3": (id(k_redrawn), "old.png", "common", 1, 1), "k4": (id(k_gone), "a.png", "common", 1, 1),
                   "k5": (id(k_swapped), "a.png", "common", 1, 1)},
}
MOD.RELEASE_GRID(keep_metrics)
assert keep_metrics["widgets"] == [w_same], keep_metrics["widgets"]            # 同じ品だけ残る
assert list(keep_metrics["signatures"]) == ["k1"], keep_metrics["signatures"]
assert w_same.parent is None and w_same.current_slots == [] and w_same.hidden   # 画面から外し、占有も外す
assert w_moved.parent is keep_window and w_moved.inventory is keep_main        # 所持品へ移った品には触らない
assert w_redrawn.parent is None and w_gone.parent is None and w_swapped.parent is None   # 残さない品も画面から外す
assert keep_mine.taken == set(), keep_mine.taken
assert stale_slot.occupied is False and stale_slot.item is None                # 外し残りはマスの側で戻す
# 二度しまっても同じ（しまってある装備欄をもう一度通す）
MOD.RELEASE_GRID(keep_metrics)
assert keep_metrics["widgets"] == [w_same] and list(keep_metrics["signatures"]) == ["k1"]

# 持ち物にも装備欄にも無い主人公の品は、プロセスに残っていれば持ち物へ返す（プロセスで1回だけ）。
# ローダが GC の対象から外した品（`gctuning`。`gc.get_objects()` には出ない）も拾う
import gc                                                     # noqa: E402
from instantale_modloader import gctuning                     # noqa: E402
gctuning.log = lambda *a, **k: None
lost = Item("lost1", "wearable", "head", 1)
lost.obtainer = player
strangers = Item("lost2", "wearable", "head", 1)
strangers.obtainer = object()
assert gctuning.settle("test") and not any(obj is lost for obj in gc.get_objects())
try:
    setattr(sys, MOD.CONTAINER_ATTR + "_swept", False)
    toggle(lambda self: None, hud)
    assert player.inventory.inventory.get("lost1") is lost, sorted(player.inventory.inventory)
    assert "lost2" not in player.inventory.inventory            # 他人の品は拾わない
    assert gc.get_freeze_count() > 0                            # 固定は残る
    later = Item("lost3", "wearable", "head", 1)
    later.obtainer = player
    toggle(lambda self: None, hud)
    assert "lost3" not in player.inventory.inventory            # 2回目は探さない
finally:
    gctuning.thaw()

print("ok")
