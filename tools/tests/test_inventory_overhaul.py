# -*- coding: utf-8 -*-
"""装備と所持品の画面（`*_inventory_overhaul`）をゲーム抜きで通す。

    python tools/tests/test_inventory_overhaul.py

  位置     … `grid_pos` が使える品はその位置、重なる・はみ出す品は空きへ、入らない品は足した列へ
  空き     … 置きたいマスが埋まっていれば最初の空き。整頓は大きい品から詰める
  部位     … 値が最もよくなる部位を選ぶ。同じ値なら空いている部位
  値       … 品の能力と値段の読み方
  入口     … 主人公だけで開く。装備欄を組めなければゲームの画面へ。もう一度押すと閉じる。受け渡しはその仲間と並べて開く
  動かす   … 着ける・外す・渡す・使う・捨てる。隙間に入らなければ並べ直し、入らなければ元のまま断る
  2枠      … 装備欄の MOD が居ないとき。主人公はゲームの2枠、仲間は受け渡しだけ
  鍵       … 戦闘中と応答待ちの間は、仲間の持ち物と装備を動かさない

画面（`window.PackWindow`）と装備欄（`333_`）は偽物で、渡された中身と結果だけを見る。
"""
import importlib.util
import os
import sys
import tempfile
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import equipment, item_use, items, ui  # noqa: E402

MOD_DIR, ENTRY = find_mod("_inventory_overhaul")
PKG = "inventory_overhaul_under_test"
pkg = types.ModuleType(PKG)
pkg.__path__ = [MOD_DIR]
sys.modules[PKG] = pkg
spec = importlib.util.spec_from_file_location(PKG + ".entry", ENTRY)
MOD = importlib.util.module_from_spec(spec)
MOD.__package__ = PKG
spec.loader.exec_module(MOD)
rules = MOD.rules

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


class Item(object):
    def __init__(self, name, kind="material", size=(1, 1), pos=None, value=0, detail="metal"):
        self.id = self.name = name
        self.item_type, self.rarity, self.description, self.image_src = kind, "common", "", None
        self.attributes = {"item_detail": detail}
        if kind in ("weapon", "wearable"):
            self.attributes["攻撃力" if kind == "weapon" else "防御力"] = value
        self.width_slots, self.height_slots = size
        self.grid_pos = list(pos) if pos else None
        self.obtainer = None
        self.value = value


# ---------------------------------------------------------------- 計算
print("位置")
a, b, c = Item("a", size=(2, 2), pos=(0, 4)), Item("b", pos=(1, 4)), Item("c", size=(2, 1), pos=(3, 0))
spots, cols = rules.layout([a, b, c])
check("使える位置はそのまま", spots[id(a)] == (0, 4))
check("重なる品は最初の空きへ", spots[id(b)] not in rules.cells((0, 4), (2, 2)) and cols == 4, spots)
check("はみ出す品は中へ", rules.inside(spots[id(c)], (2, 1)), spots)
full = [Item(str(n), size=(1, 6), pos=(n, 0)) for n in range(4)]
spots, cols = rules.layout(full + [Item("x", size=(2, 1))])
check("入らない品は右へ列を足す", cols == 6, cols)
check("空きの数", rules.free_count([a, b, c]) == 24 - 4 - 1 - 2)
check("あふれていても負にならない", rules.free_count(full + [b]) == 0)

print("空き")
check("置きたいマスが空いていればそこ", rules.room_for([a], b, (3, 0)) == (3, 0))
check("埋まっていれば最初の空き", rules.room_for([a], b, (0, 5)) == (2, 5))
check("自分の居たマスは空きとして見る", rules.room_for([a, b], a, (1, 4)) is not None
      and rules.room_for([a], a, (1, 4)) == (1, 4))
check("無ければ None", rules.room_for(full, b) is None)
scattered = [Item("s%d" % n, pos=(n % 4, 1 + 2 * (n // 4))) for n in range(12)]
tall = Item("tall", size=(1, 3))
check("隙間に入らない", rules.room_for(scattered, tall) is None)
spots = rules.tidy(scattered + [tall])
check("並べ直せば入る", spots is not None and spots[id(tall)] == (0, 3), spots)
used = [cell for one in scattered + [tall] for cell in rules.cells(spots[id(one)], rules.size_of(one))]
check("並べ直した後に重なりが無い", len(used) == len(set(used)) == 15)
check("全部は入らないなら動かさない", rules.tidy(full + [b]) is None)

print("部位")
sword = Item("sword", "weapon", value=10)
look = {"right_hand": 30, "left_hand": 30, "body": None}


def seen(region):
    return None if look[region] is None else {"attack": (20, look[region]), "defense": (0, 0)}


slots = [("right_hand", "右手", a), ("left_hand", "左手", None), ("body", "胴", None)]
check("同じ値なら空いている部位", rules.best_region(slots, sword, seen)[0] == "left_hand")
look["right_hand"] = 40
check("値のよい部位が先", rules.best_region(slots, sword, seen)[0] == "right_hand")
check("入る部位が無ければ None", rules.best_region([slots[2]], sword, seen) is None)

print("値")
attributes = {"item_detail": "metal", "攻撃力": 12, "疲労負荷": 0, "器用": "+2", "売価": 300.4}
check("種類・値段・0 の疲労負荷を除く", rules.stat_rows(attributes) == [("攻撃力", "12"), ("器用", "+2")],
      rules.stat_rows(attributes))
check("疲労負荷は 0 でなければ出す", ("疲労負荷", "5") in rules.stat_rows({"疲労負荷": 5}))
check("売価を先に見る", rules.price_of({"買価": 9, "売価": 300.4}) == ("売価", 300))
check("値段が無ければ None", rules.price_of({}) is None)


# ---------------------------------------------------------------- 入口
class Person(object):
    def __init__(self, name, *things):
        self.name, self.image_src, self.experience_level = name, {}, 3
        self.current_hp, self.max_hp, self.physical_integrity = 50, 100, 100
        self.inventory = {one.id: one for one in things}
        self.worn = {}
        for one in things:
            one.obtainer = self


REGIONS = ("right_hand", "left_hand", "body")
state = {"worn": True, "loan": False, "saves": 0, "busy": [], "battle": False, "used": [], "game": []}


def goes(item, region):
    return (item.item_type == "weapon" and region != "body") or (item.item_type == "wearable" and region == "body")


def totals(worn):
    return {stat: sum(one.value for one in worn.values() if one.item_type == kind)
            for stat, kind in (("attack", "weapon"), ("defense", "wearable"))}


def fake_slots(app, holder):
    return [(region, region, holder.worn.get(region)) for region in REGIONS] if state["worn"] else None


def fake_preview(app, holder, item, region):
    after = dict(holder.worn)
    if item is not None:
        if not goes(item, region):
            return None
        after[region] = item
    elif region is not None:
        after.pop(region, None)
    now, then = totals(holder.worn), totals(after)
    return {stat: (now[stat], then[stat]) for stat in now}


def spot_in(holder, item, skip=None):
    """333 と同じく、並べ直さずに見た空き。"""
    return rules.room_for([one for one in holder.inventory.values() if one is not skip], item)


def fake_place(app, holder, item, region):
    if state["loan"]:
        return equipment.ON_LOAN
    if not goes(item, region):
        return equipment.WRONG_REGION
    out = holder.worn.get(region)
    if out is not None:
        spot = spot_in(holder, out, skip=item)
        if spot is None:
            return equipment.NO_ROOM
        out.grid_pos = list(spot)
        holder.inventory[out.id] = out
    holder.inventory.pop(item.id, None)
    holder.worn[region] = item
    return "equipped"


def fake_remove(app, holder, item, room):
    spot = spot_in(holder, item)
    if spot is None and room:
        return equipment.NO_ROOM
    holder.worn.pop(next(region for region, one in holder.worn.items() if one is item))
    item.grid_pos = list(spot or (0, 0))
    holder.inventory[item.id] = item
    return "unequipped"


for kind, fn in ((equipment.SLOTS, fake_slots), (equipment.PREVIEW, fake_preview), (equipment.PLACE, fake_place),
                 (equipment.REMOVE, fake_remove)):
    equipment.declare(kind, fn, owner="test")

windows = []


class View(object):
    def __init__(self, win):
        self.win, self.open = win, True

    def dismiss(self, *_args, **_kwargs):
        if self.open:
            self.open = False
            self.win.on_dismiss()


class FakeWindow(object):
    held = False

    def __init__(self, app, model, handlers, *, title, on_dismiss, write=None):
        self.model, self.on, self.on_dismiss = model, handlers, on_dismiss
        self.view = View(self)
        windows.append(self)

    def render(self, model):
        self.model = model


REAL_WINDOW = MOD.window.PackWindow
MOD.window.PackWindow = FakeWindow
herb = Item("herb", "healing_item", pos=(3, 5), detail="plant")
blade = Item("blade", "weapon", (1, 2), (0, 4), 10, "small_weapon")
spear = Item("spear", "weapon", (1, 4), (1, 2), 30, "long_weapon")
ore = Item("ore", pos=(0, 0))
coat = Item("coat", "wearable", (2, 2), (0, 0), 7, "clothing")
hero = Person("主人公", herb, blade, spear, ore)
mate = Person("仲間A", coat)
other = Person("仲間B")
team = {"5": mate, "6": other}
app = types.SimpleNamespace(player=hero, world=types.SimpleNamespace(characters=team, name="w"), gold=100)

ui.find_app = lambda: app
ui.party_member_ids = lambda _app: list(team)
ui.busy_signals = lambda _app: state["busy"]
ui.in_battle = lambda _app: state["battle"]
ui.gold_of = lambda _app: 100
ui.player_name = lambda _app: hero.name
ui.character_name = lambda _app, pid, **_kw: team[pid].name


def saver(*_args, **_kwargs):
    def save(*_a, **_k):
        state["saves"] += 1
    return save


ui.saver = saver


class FakeScreen(object):
    def __init__(self, *_args, **_kwargs):
        pass

    def guarded(self, fn):
        return fn()

    def schedule(self, _fn, _delay=0):
        return None


ui.Screen = FakeScreen


def fake_use(_app, item, member_id=None):
    state["used"].append((item.name, member_id, items.key_in(hero, item) is not None))
    if state.get("refuse"):
        return False
    hero.inventory.pop(items.key_in(hero, item))
    return True


def fake_discard(_app, item):
    hero.inventory.pop(items.key_in(hero, item))
    return True


item_use.use, item_use.discard = fake_use, fake_discard
item_use.declare(item_use.GIVE, lambda *_a: True, owner="test")
item_use.declare(item_use.EFFECT, lambda _app, _item, who: {"hp": (who.current_hp, 80, who.max_hp)}, owner="test")


class Ctx(BaseCtx):
    mod_name = "938_inventory_overhaul"


ctx = Ctx(out_dir=tempfile.mkdtemp())
MOD.apply(ctx)
CENTER = ctx.hooks["__main__:InstantaleApp.toggle_center_inventory_window"]
TWIN = ctx.hooks["__main__:InstantaleApp.toggle_twin_inventory_window"]


def game(*args):
    state["game"].append(args[1:])
    return "game"


def press_icon():
    return CENTER(game, app)


def open_pair(who):
    return TWIN(game, app, hero, who, "", "party_transfer")


def win():
    return windows[-1]


def ref_of(item):
    """画面に出ている品の番号。"""
    for person in win().model["panels"]:
        for info in [slot["item"] for slot in person["slots"] if slot["item"]] + person["bag"]["items"]:
            if info["ref"] in REFS() and REFS()[info["ref"]][1] is item:
                return info["ref"]
    return None


def REFS():
    view = dict(zip(MOD_HOVER.__code__.co_freevars, MOD_HOVER.__closure__))["picked_by"].cell_contents
    return dict(zip(view.__code__.co_freevars, view.__closure__))["view"].cell_contents["refs"]


def select(item):
    win().on["select"](ref_of(item))


def drop(item, zone, cell=None):
    select(item)
    win().on["drop"](None, zone, cell)


def note():
    return (win().model["detail"] or {}).get("note")


def rows():
    return {row["id"]: row for row in win().model["rows"]}


print("入口")
state["worn"] = False
check("装備欄の MOD が居なければゲームの画面", press_icon() == "game" and not windows)
state["worn"] = True
check("横取りして開く", press_icon() is None and len(windows) == 1 and len(state["game"]) == 1)
MOD_HOVER = win().on["hover"]
check("アイコンからは、仲間が居ても主人公だけ", [one["id"] for one in win().model["panels"]] == [ui.PLAYER_ID]
      and [row["id"] for row in win().model["rows"]] == [ui.PLAYER_ID])
press_icon()
check("もう一度押すと閉じる", win().view.open is False and len(windows) == 1)
check("受け渡しはその仲間で開く", open_pair(other) is None
      and [one["id"] for one in win().model["panels"]] == [ui.PLAYER_ID, "6"])
check("仲間が2人なら切り替えの一覧", [mate["on"] for mate in win().model["panels"][1]["mates"]] == [False, True])
check("ほかの2列の画面はゲームのまま", TWIN(game, app, hero, other, "", "shop") == "game")
win().on["mate"]("5")
check("選ぶと切り替わる", win().model["panels"][1]["id"] == "5")

print("動かす")
select(blade)
check("全員の行に差が出る", rows()["5"]["power"] == ("attack", 0, 10) and rows()["5"]["button"]["enabled"], rows())
win().on["row"](ui.PLAYER_ID)
check("行のボタンで着ける", hero.worn == {"right_hand": blade} and "blade" not in hero.inventory and state["saves"] == 0)
check("着けている人の行は外す", rows()[ui.PLAYER_ID]["power"] == ("attack", 10, 0))
drop(spear, (ui.PLAYER_ID, "right_hand"))
check("入れ替えると前の品は所持品へ", hero.worn["right_hand"] is spear and "blade" in hero.inventory)
drop(spear, None)
check("枠の外で離すと外れる", not hero.worn and "spear" in hero.inventory)
drop(blade, ("5", "left_hand"))
check("仲間の部位へ直に着せる", mate.worn == {"left_hand": blade} and blade.obtainer is mate and state["saves"] == 1,
      (mate.worn, state["saves"]))
drop(blade, (ui.PLAYER_ID, None), (3, 1))
check("仲間が着けた品を所持品へ、落としたマスに", "blade" in hero.inventory and not mate.worn and blade.grid_pos == [3, 3],
      blade.grid_pos)
drop(herb, (ui.PLAYER_ID, None), (2, 5))
check("所持品の中で動かす", herb.grid_pos == [2, 0], herb.grid_pos)
drop(ore, (ui.PLAYER_ID, None), (3, 2))
check("埋まっているマスへは動かさない", ore.grid_pos == [0, 0], ore.grid_pos)
select(coat)
win().on["action"]("give")
check("渡す", "coat" in hero.inventory and not mate.inventory and coat.obtainer is hero)

print("空きが無い")
pebbles = [Item("p%d" % n, pos=(n % 4, 1 + 2 * (n // 4))) for n in range(12)]
mate.inventory = {one.id: one for one in pebbles}
select(spear)
win().on["action"]("give")
check("隙間に入らなければ並べ直して渡す", "spear" in mate.inventory and rules.layout(mate.inventory.values())[1] == 4)
taken = [cell for one in mate.inventory.values() for cell in rules.cells(rules.spot_of(one), rules.size_of(one))]
check("並べ直した位置に重なりが無い", len(taken) == len(set(taken)))
mate.inventory.update({"q%d" % n: Item("q%d" % n) for n in range(8)})
select(coat)
win().on["action"]("give")
check("入らなければ断って元のまま", "coat" in hero.inventory and "coat" not in mate.inventory and note(), note())
win().on["row"](ui.PLAYER_ID)
hero.inventory.update({"r%d" % n: Item("r%d" % n) for n in range(30)})
win().on["row"](ui.PLAYER_ID)
check("所持品が一杯なら外せない", hero.worn.get("body") is coat and note(), note())
win().on["row"]("6")
check("一杯でも、着けている品はほかの人へ移せる", other.worn.get("body") is coat and "body" not in hero.worn)
state["loan"] = True
drop(coat, ("5", "body"))
check("断られたら元の人の持ち物へ戻る", "coat" in other.inventory and coat.obtainer is other and note(), other.inventory)
state["loan"] = False
hero.inventory = {one.id: one for one in (herb, blade, ore)}
mate.inventory = {}

print("使う・捨てる")
win().on["mate"]("5")
select(herb)
check("見込みが出る", rows()["5"]["vital"]["after"] == 80 and rows()["5"]["button"]["enabled"])
win().on["action"]("give")
state["refuse"] = True
win().on["row"]("6")
check("仲間の品は主人公へ移してから使い、断られたら戻す",
      state["used"][-1] == ("herb", "6", True) and "herb" in mate.inventory and note(), state["used"])
state["refuse"] = False
win().on["row"](ui.PLAYER_ID)
check("使うと消える", state["used"][-1] == ("herb", None, True) and "herb" not in mate.inventory | hero.inventory)
check("無くなった品は選ばれていない", win().model["detail"] is None)
select(ore)
win().on["action"]("ask")
check("捨てる前に確かめる", "ore" in hero.inventory and win().model["detail"].get("ask"))
win().on["action"]("keep")
check("やめられる", "ore" in hero.inventory and not win().model["detail"].get("ask"))
win().on["action"]("ask")
win().on["action"]("discard")
check("捨てる", "ore" not in hero.inventory)

for kind in (item_use.GIVE, item_use.EFFECT):
    item_use._by_kind.table().pop(kind)
balm = Item("balm", "healing_item", detail="medicine")
balm.attributes["回復"] = 30
hero.inventory["balm"] = balm
press_icon()
open_pair(mate)
select(balm)
check("効果の MOD が無ければ、主人公だけが使えて、ゲームの決まりの見込みが出る",
      rows()[ui.PLAYER_ID]["vital"]["after"] == 80 and rows()[ui.PLAYER_ID]["button"]["enabled"]
      and rows()["5"]["vital"]["after"] == 50 and "button" not in rows()["5"], rows())
check("見込みが分かる品は変わる量を出す",
      REAL_WINDOW.gap(rows()[ui.PLAYER_ID])[0] == "+30", rows())
balm.attributes["回復"] = "7.8%"
select(balm)
check("見込みの分からない品に ±0 と出さない", REAL_WINDOW.gap(rows()[ui.PLAYER_ID])[0] == ""
      and rows()[ui.PLAYER_ID]["button"]["enabled"], rows())
balm.attributes["回復"] = 30
select(balm)
item_use.use = lambda *_args: True
win().on["row"](ui.PLAYER_ID)
check("ゲームが断った品は残り、できなかったと出る", "balm" in hero.inventory and note(), note())
item_use.use = fake_use
hero.inventory.pop("balm")

print("鍵")
for label, change in (("戦闘中", {"battle": True}), ("応答待ち", {"busy": ["is_adding_text"]})):
    state.update({"battle": False, "busy": []})
    state.update(change)
    select(blade)
    win().on["action"]("give")
    check(label + "は渡せない", "blade" in hero.inventory and note(), note())
    check(label + "は仲間の部位に落とせない", all(zone[0] == ui.PLAYER_ID for info in win().model["panels"][0]["bag"]["items"]
                                       for zone in info["accepts"]))
    win().on["row"](ui.PLAYER_ID)
    check(label + "も主人公は着けられる", hero.worn.get("right_hand") is blade)
    win().on["row"](ui.PLAYER_ID)
state.update({"battle": False, "busy": ["is_popup_window_opened"]})
select(blade)
check("立ったまま残ったウィンドウのフラグでは止めない", win().model["detail"]["actions"][0]["enabled"])
shown_windows, ui.shown_windows = ui.shown_windows, lambda _app: ["visible_twin_inventory_data"]
select(blade)
check("ゲームのウィンドウが見えていれば動かさない", not win().model["detail"]["actions"][0]["enabled"])
ui.shown_windows = shown_windows
state.update({"battle": True, "busy": []})
tonic = Item("tonic", "healing_item", detail="potion")
hero.inventory["tonic"] = tonic
win().on["mate"]("5")
select(tonic)
win().on["row"](ui.PLAYER_ID)
check("戦闘中に使うと画面を閉じる", win().view.open is False)
state["battle"] = False

def shut():
    if win().view.open:
        press_icon()


print("主人公だけの画面から渡す")
press_icon()
select(blade)
give = win().model["detail"]["actions"][0]
check("相手の一覧に空きマスが出る", [(one["id"], one["free"]) for one in give["mates"]] == [("5", 24), ("6", 20)], give)
win().on["give"]("6")
check("選んだ仲間に渡り、画面は主人公だけのまま", "blade" in other.inventory and blade.obtainer is other
      and len(win().model["panels"]) == 1 and win().model["detail"] is None)
hero.inventory["blade"], blade.obtainer = other.inventory.pop("blade"), hero
other.inventory.update({"s%d" % n: Item("s%d" % n) for n in range(24)})
win().on["select"](None)
select(blade)
win().on["give"]("6")
check("入らなければ断って選んだまま", "blade" in hero.inventory and note(), note())
other.inventory.clear()
state["battle"] = True
select(blade)
check("戦闘中は渡せない", win().model["detail"]["actions"][0]["enabled"] is False)
state["battle"] = False
team.pop("6")
select(blade)
give = win().model["detail"]["actions"][0]
check("仲間が1人なら一覧を出さない", "mates" not in give and mate.name in give["text"], give)
win().on["action"]("give")
check("1人の仲間に渡る", "blade" in mate.inventory and win().model["detail"] is None)
hero.inventory["blade"], blade.obtainer = mate.inventory.pop("blade"), hero
shut()

print("仲間が居ない")
team.clear()
press_icon()
check("主人公だけの画面", len(win().model["panels"]) == 1 and len(win().model["rows"]) == 1)
select(blade)
check("渡すは出ない", [one["name"] for one in win().model["detail"]["actions"]] == ["ask"])
shut()
team.update({"5": mate, "6": other})
open_pair(mate)
team.clear()
win().on["select"](None)
check("仲間と並んだ画面で居なくなったら主人公だけ", len(win().model["panels"]) == 1 and win().view.open is True)

print("装備欄の MOD が無い")
shut()
team.update({"5": mate, "6": other})
for one in (hero, mate, other):
    one.inventory, one.worn, one.equipments = {}, {}, {}
club, axe, vest = (Item("club", "weapon", (1, 2), (0, 4), 5), Item("axe", "weapon", (1, 2), (1, 4), 9),
                   Item("vest", "wearable", (2, 2), (0, 0), 7, "clothing"))
for one in (club, axe):
    hero.inventory[one.id], one.obtainer = one, hero
mate.inventory["vest"], vest.obtainer = vest, mate
equipment.forget("test")
open_pair(mate)
panels_now = win().model["panels"]
check("主人公はゲームの2枠、仲間は所持品だけ", [len(one["slots"]) for one in panels_now] == [2, 0]
      and panels_now[1]["power"] is None, panels_now)
select(club)
check("装備の比較は、装備欄のある人だけ", list(rows()) == [ui.PLAYER_ID] and rows()[ui.PLAYER_ID]["power"] == ("attack", 0, 5))
win().on["row"](ui.PLAYER_ID)
check("本体の枠に入り、品は持ち物に残る", hero.equipments == {"weapon": club} and "club" in hero.inventory
      and [one["name"] for one in win().model["panels"][0]["bag"]["items"] if one["worn"]] == ["club"])
drop(axe, (ui.PLAYER_ID, "weapon"))
check("入れ替わる", hero.equipments == {"weapon": axe} and axe.grid_pos == [1, 4])
drop(vest, (ui.PLAYER_ID, "wearable"))
check("仲間の品は、所持品の空きへ渡してから着ける", hero.equipments.get("wearable") is vest and vest.obtainer is hero
      and not mate.inventory and len({tuple(one.grid_pos) for one in hero.inventory.values()}) == 3)
select(axe)
win().on["action"]("give")
check("着けている品を渡すと、外れて移る", "weapon" not in hero.equipments and "axe" in mate.inventory)
check("仲間の枠には落とせない", all(zone[1] is None for info in win().model["panels"][0]["bag"]["items"]
                          for zone in info["accepts"] if zone[0] != ui.PLAYER_ID))
win().on["mate"]("6")
select(ore) if ore.id in hero.inventory else None
check("一覧の行に、右の枠に出ている人の印", {key: row.get("shown") for key, row in rows().items()}
      in ({ui.PLAYER_ID: None, "5": False, "6": True}, {ui.PLAYER_ID: None}), rows())

check("例外のログが無い", not ctx.errors, ctx.errors)
if failures:
    print("FAILED: {}".format(", ".join(failures)))
    sys.exit(1)
print("ok")
