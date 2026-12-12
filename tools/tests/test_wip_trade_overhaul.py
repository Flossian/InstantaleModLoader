# -*- coding: utf-8 -*-
"""930_trade_overhaul をゲーム抜きで通す。

    python tools/tests/test_wip_trade_overhaul.py

  値切り   … 見込みの内訳と上下の限り、持ちかける額の刻み、応じる・言い返す・断るの分かれ目と根気、品ごとの割り振り
  並べ方   … 台と持ち物に収まるか。離した位置を守る
  控え     … 探し物（店に並ぶ種類を外す・期限・残りの数）、目玉、根気が日で戻る、お得意さまの点
  文       … 頼みに店主の事情と持ちかけが載る。答えの読み取り（言い分が無ければ重みは 0）
  商談台   … 偽のゲームで「売買する」→ 台へ載せる → 値切る → 取引までを通す。
             所持金と品の持ち主、探し物を超えた分の額、目玉、売れない品、盗品買取商と MOD の人物の店では開かない、
             待つ間に閉じた回は根気が減らない、画面を閉じるとゲームの画面も閉じる
  取引の失敗 … 品が途中で移せない・ゲームが売り買いを断る回に、所持金・品・マスが食い違わない
  控えの残り方 … その日に根気を使った店の控えは残る。棚が入れ替わったら目玉を選び直し、買われただけなら選び直さない
  あふれた棚 … 棚の品がゲームのマスに入りきらないとき、入らない品だけを右に足した列に置く。
             棚に入るかは、ゲームのマスの分だけで数える

偽のゲーム（`FakeGame`）は Kivy を使わない。画面の絵は別に確かめる（ここでは描く中身の辞書だけを見る）。
"""
import importlib
import os
import random
import sys
import threading
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "930_trade_overhaul")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import i18n, llm, prices, shop_info, twin_windows, ui  # noqa: E402
from instantale_modloader import state as loader_state  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


def load_parts():
    package = types.ModuleType("trade_overhaul_parts")
    package.__path__ = [MOD_DIR]
    sys.modules[package.__name__] = package
    return [importlib.import_module("{}.{}".format(package.__name__, name))
            for name in ("trade_overhaul", "rules", "talk")]


mod, rules, talk = load_parts()
BUY, SELL = rules.BUY, rules.SELL


# ------------------------------------------------------------------ 偽のゲーム
class Item(object):
    def __init__(self, game, ident, name, item_type, detail, price, size, pos, owner, rarity="common"):
        self.game, self.id, self.name, self.item_type, self.rarity = game, ident, name, item_type, rarity
        self.width_slots, self.height_slots = size
        self.grid_pos = list(pos) if pos is not None else None     # None はゲームが置けなかった品
        self.description = "{}の説明。".format(name)
        self.image_src = ""
        self.obtainer = owner
        self.worth = price
        self.attributes = {"item_detail": detail, "買価" if owner is game.keeper else "売価": price}

    def buy(self):
        game, price = self.game, self.attributes["買価"]
        if game.app.player.gold < price:
            return                                  # 所持金が足りなければゲームは断る
        game.app.player.gold -= price
        self.obtainer = game.app.player
        self.attributes.pop("買価")
        self.attributes["売価"] = self.worth // 2

    def sell(self):
        """所持金だけを動かす。持ち主は `change_inventory` で替わる（ゲームの `Item.sell` と同じ）。"""
        self.game.app.player.gold += self.attributes["売価"]
        self.attributes.pop("売価")
        self.attributes["買価"] = self.worth * 2


class Node(object):
    def __init__(self, *children):
        self.children, self.parent = list(children), None
        for child in children:
            child.parent = self


class Grid(Node):
    """ゲームの持ち物のグリッド（位置は下から数える）。"""

    def __init__(self, obtainer, cols=4, rows=6):
        super().__init__()
        self.obtainer, self.cols, self.rows, self.slots = obtainer, cols, rows, {}

    def cells(self, item, x, y):
        return [(i, j) for i in range(x, x + item.width_slots) for j in range(y, y + item.height_slots)]

    def is_valid_placement(self, x, y, w, h):
        return x >= 0 and y >= 0 and x + w <= self.cols and y + h <= self.rows and not any(
            (i, j) in self.slots for i in range(x, x + w) for j in range(y, y + h))

    def occupy(self, widget):
        item = widget.item_instance
        if item.grid_pos is None:
            return                                  # ゲームが置けなかった品はマスを使わない
        if not self.is_valid_placement(*item.grid_pos, item.width_slots, item.height_slots):
            overlaps.append(item.name)
        for cell in self.cells(item, *item.grid_pos):
            self.slots[cell] = widget

    def place_existing_item(self, widget):
        self.occupy(widget)

    def place_new_item(self, widget):
        w, h = widget.item_instance.width_slots, widget.item_instance.height_slots
        for y in range(self.rows - h, -1, -1):
            for x in range(self.cols - w + 1):
                if self.is_valid_placement(x, y, w, h):
                    widget.item_instance.grid_pos = [x, y]
                    self.occupy(widget)
                    return
        raise AssertionError("no room")


class Widget(Node):
    def __init__(self, item, grid):
        super().__init__()
        self.item_instance, self.inventory = item, grid
        grid.occupy(self)

    def clear_current_slots(self):
        for cell in [cell for cell, widget in self.inventory.slots.items() if widget is self]:
            del self.inventory.slots[cell]

    def change_inventory(self, grid):
        key = next(k for k, v in self.inventory.obtainer.inventory.items() if v is self.item_instance)
        grid.obtainer.inventory[key] = self.inventory.obtainer.inventory.pop(key)
        self.item_instance.obtainer = grid.obtainer
        self.inventory = grid


class FakeGame(object):
    """店1軒と主人公。`root` がゲームの売買の画面の木。"""

    GOODS = (("11", "樫の杖", "weapon", "long_weapon", 300, (1, 4), (0, 2)),
             ("12", "傷薬", "healing_item", "medicine", 80, (1, 1), (1, 5)),
             ("13", "革の鎧", "wearable", "body_armor", 500, (2, 3), (2, 3)),
             ("14", "ランプ", "utility", "tool", 60, (1, 2), (1, 3)))
    BELONGINGS = (("21", "鉄鉱石", "material", "ore", 100, (1, 1), (0, 5)),
                  ("22", "銅鉱石", "material", "ore", 60, (1, 1), (1, 5)),
                  ("23", "短剣", "weapon", "small_weapon", 200, (1, 2), (2, 4)),
                  ("24", "古い指輪", "wearable", "accessory", 150, (1, 1), (3, 5)))

    def __init__(self, owner_id="7"):
        self.app = types.SimpleNamespace(saved=0)
        self.keeper = types.SimpleNamespace(
            id=owner_id, name="ガルド", profile="港町の雑貨屋の主。", personality="強欲で抜け目がない",
            speech_style="べらんめえ口調", inventory={}, gold=5000, relationship={"player": {
                "affinity": 20, "affinity_text": "気安い", "relationship": "顔なじみ"}})
        player = types.SimpleNamespace(id="0", name="ヨルグ", profile="流れ者。", inventory={}, gold=400, equipments={},
                                       ability_scores={"charisma": 14})
        self.facility = types.SimpleNamespace(id="3", name="ガルド雑貨店", owner=owner_id,
                                              description="海沿いの雑貨屋。", choices={"売買する": None})
        area = types.SimpleNamespace(id="1", name="港町")
        player.location, player.current_area = self.facility, area
        self.app.player = player
        self.app.world = types.SimpleNamespace(characters={owner_id: self.keeper}, days_elapsed=100, name="W")
        self.app.save_game = lambda: setattr(self.app, "saved", self.app.saved + 1)
        self.keeper.inventory = {row[0]: Item(self, *row, self.keeper) for row in self.GOODS}
        player.inventory = {row[0]: Item(self, *row, player) for row in self.BELONGINGS}
        player.equipments = {"wearable": player.inventory["24"]}
        self.hud = types.SimpleNamespace(visible_twin_inventory_data={"TorF": False}, closed=0)
        self.hud.turnoff_window_visibility = lambda _hud, data: data.update(TorF=False)
        self.hud.on_backdrop_callback = lambda: setattr(self.hud, "closed", self.hud.closed + 1)
        self.root = Node()

    def watch(self):
        """表示の辞書の変化を知らせる HUD にする（Kivy の DictProperty の代わり）。"""
        self.watchers = []
        self.hud.bind = lambda visible_twin_inventory_data: self.watchers.append(visible_twin_inventory_data)
        self.hud.unbind = lambda visible_twin_inventory_data: self.watchers.remove(visible_twin_inventory_data)

    def told(self):
        for fn in list(getattr(self, "watchers", ())):
            fn(self.hud, self.hud.visible_twin_inventory_data)

    def show(self):
        """ゲームの売買の画面を出す。"""
        shop, mine = Grid(self.keeper), Grid(self.app.player)
        widgets = [Widget(item, shop) for item in self.keeper.inventory.values()] + \
            [Widget(item, mine) for item in self.app.player.inventory.values()]
        self.root = Node(Node(shop, mine, *widgets))
        self.hud.visible_twin_inventory_data["TorF"] = True
        for item in list(self.keeper.inventory.values()) + list(self.app.player.inventory.values()):
            prices._apply_one(item, "window", from_game=True)


class FakeCtx(object):
    #: 包んだ関数。ローダの窓口は世代ごとに1回しか包まないので、`apply` し直しても同じものを使う。
    hooks = {}

    def __init__(self):
        #: 検査がわざと起こした例外のログを受ける並び。None なら、例外のログを失敗とみなす。
        self.errors = None
        self.mod_dir, self.mod_name, self.generation = MOD_DIR, "930_trade_overhaul", 1

    def wrap(self, target, **_options):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate

    def logger(self, _name):
        return log.append

    def log(self, *_args, **_kwargs):
        pass

    def log_exc(self, message):
        if self.errors is None:
            raise AssertionError(message)
        self.errors.append(message)

    def superseded(self):
        return False


class Worlds(object):
    def __init__(self, *_args, **_kwargs):
        self.lock, self.data = threading.RLock(), {}

    def rebind(self, _ctx, _write=None):
        return self

    def playthrough(self, _app):
        return "W×ヨルグ"

    def load(self, key):
        return self.data.setdefault(key, {})

    def save(self, _key):
        pass


class Window(object):
    """描く代わりに中身の辞書を持つ画面。"""

    def __init__(self, _app, model, handlers, *, title, on_dismiss, write=None):
        self.model, self.on, self.title, self.view = model, handlers, title, self
        self.closed, self.opened = on_dismiss, True

    def render(self, model):
        self.model = model

    def dismiss(self):
        if self.opened:
            self.opened = False
            self.closed()


log = []
#: 埋まっているマスへ重ねて置いた品の名前。
overlaps = []
replies = {"seek": [], "haggle": []}
asked = []
gate = threading.Event()
gate.set()


def fake_ask(_ctx, manager, message, **_kwargs):
    kind = "seek" if manager == mod.SEEK_MANAGER else "haggle"
    asked.append((kind, message[0]["content"]))
    gate.wait(5)
    return replies[kind].pop(0) if replies[kind] else None


class FixedRng(random.Random):
    """出目を並べておける乱数。並びが空なら `random.Random` のまま。"""
    rolls = []

    def uniform(self, low, high):
        return self.rolls.pop(0) if self.rolls and high == 100 else super().uniform(low, high)


def install(game):
    """ローダと Kivy の口を偽のゲームへ向ける。予約した処理の並びを返す。"""
    queue = []
    ui.find_app = lambda: game.app
    ui.find_hud = lambda _app: game.hud
    ui.current_facility = lambda _app: game.facility
    ui.Screen.schedule = lambda self, fn, delay=0.0: queue.append(fn) or True
    ui.Screen.when_idle = lambda self, _app, then, **_kwargs: then()
    ui.Screen.say = lambda self, _app, text, **_kwargs: said.append(text)
    ui.saver = lambda *_args, **_kwargs: lambda _app, _why: _app.save_game()
    llm.ask = fake_ask
    llm.create_structure = lambda _ctx, name, fields, **_kwargs: (name, tuple(fields))
    loader_state.WorldStore = Worlds
    kivy = types.ModuleType("kivy")
    core, window = types.ModuleType("kivy.core"), types.ModuleType("kivy.core.window")
    window.Window = types.SimpleNamespace(children=property(lambda _s: ()), parent=None)
    window.Window.children = [game.root]
    sys.modules.update({"kivy": kivy, "kivy.core": core, "kivy.core.window": window})
    mod.window.DeskWindow = Window
    return queue, window.Window


said = []


# ------------------------------------------------------------------ 式
def test_rules():
    print("値切り")
    rows = rules.modifiers(14, 20, 0, 0, 0)
    check("魅力14・好感度20 の内訳", rows == [("charisma", 6), ("affinity", 4), ("tone", 0)], rows)
    check("断られた回数・★・言い分が載る", rules.modifiers(10, 0, -1, 2, 1, 9)[2:] == [
        ("tone", -12), ("stars", 4), ("tries", -20), ("words", 15)], rules.modifiers(10, 0, -1, 2, 1, 9))
    check("下げるほど見込みが減る", rules.chance(0, []) > rules.chance(5, []) > rules.chance(15, []))
    check("見込みは 3〜95 に収まる", rules.chance(90, []) == 3 and rules.chance(0, [("x", 99)]) == 95)
    check("刻みはきりのよい数", [rules.step_of(v) for v in (40, 300, 1200, 5400)] == [1, 2, 10, 50],
          [rules.step_of(v) for v in (40, 300, 1200, 5400)])
    check("つまみの右の端で上限の額", rules.asked_net(1000, 1000, 1.0, 25, 1000) == 750)
    check("今の額より損な額は持ちかけない", rules.asked_net(1000, 1000, 0.1, 25, 900) == 900)
    check("応じたら持ちかけた額。根気はそのまま", rules.settle(10, 50, 1000, 900, 3, 0.5) == ("accept", 900, 3))
    kind, standing, left = rules.settle(60, 50, 1000, 900, 3, 0.5)
    check("惜しければ間の額を言い返す", kind == "counter" and 900 < standing < 1000 and left == 2, (kind, standing, left))
    check("大きく外せば断る", rules.settle(99, 50, 1000, 900, 1, 0.5) == ("refuse", 1000, 0))
    check("言い返す額は先に出せ、判定の額と同じ", rules.counter_net(1000, 900, 0.5) == standing and rules.counter_net(1000, 997, 0.5) is None, rules.counter_net(1000, 900, 0.5))
    for seed in range(300):
        rng = random.Random(seed)
        deal = [(rng.choice((BUY, SELL)), rng.randrange(0, 900)) for _ in range(rng.randrange(1, 7))]
        volume = sum(p for _s, p in deal)
        net = sum(p if s == BUY else -p for s, p in deal)
        want = net - int(volume * rng.random() * 0.5)
        got = rules.split(deal, want)
        if sum(p if s == BUY else -p for (s, _o), p in zip(deal, got)) != want or min(got) < 0:
            check("割り振りの合計が取り決めた額と一致する", False, (deal, want, got))
            break
    else:
        check("割り振りの合計が取り決めた額と一致する", True)

    print("並べ方")
    check("離した位置を守る", rules.arrange([((1, 1), (3, 2)), ((2, 1), None)], 6, 4) == [(3, 2), (0, 0)])
    check("入らなければ None", rules.arrange([((4, 4), None), ((3, 1), None)], 6, 4) is None)
    check("入れば列を足さない", rules.arrange_spill([((1, 1), (3, 2)), ((2, 1), None)], 6, 4) == ([(3, 2), (0, 0)], 6))
    full = [((2, 2), (x, y)) for y in (0, 2, 4) for x in (0, 2)]
    got, shown = rules.arrange_spill(full + [((1, 4), None)], 4, 6)
    check("入らない品だけを右に足した列へ", got[:6] == [spot for _size, spot in full] and got[6] == (4, 0) and shown == 5,
          (got, shown))
    got, shown = rules.arrange_spill([((1, 1), (0, 0))] * 3 + [((1, 2), None)], 1, 2)
    check("同じ位置を望む品は重ねず、大きい品から足した列へ", len(set(got)) == 4 and shown == 3 and got[3] == (1, 0),
          (got, shown))
    check("残る品を避けて受け取れる", rules.receive([((4, 5), (0, 0))], [(2, 1), (2, 1)], 4, 6)
          and not rules.receive([((4, 5), (0, 0))], [(2, 2)], 4, 6))

    print("控え")
    rng = random.Random(1)
    seek = rules.make_seeks([{"kind": "Weapon ", "reason": " 盗賊が 増えた "}, {"kind": "tool", "reason": "x"},
                             {"kind": "dragon", "reason": "x"}], {"tool"}, 100, rng)
    check("知らない種類と並んでいる種類は飛ばし、足りない分を補う",
          [row["kind"] for row in seek["rows"]][0] == "weapon" and len(seek["rows"]) == 2
          and seek["rows"][1]["kind"] not in ("tool", "weapon") and seek["rows"][0]["reason"] == "盗賊が 増えた", seek)
    shop = {"seek": {"made": 100, "until": 112, "rows": [{"kind": "metal", "reason": "", "rate": 1.8, "left": 1}]}}
    check("期限の間だけ探す", rules.live_seeks(shop, 111) and not rules.live_seeks(shop, 112)
          and not rules.live_seeks(shop, 99))
    check("取引した日に1点、渡した探し物で1点", rules.record_deal(shop, 101, ["metal", "metal", "food"]) == 1
          and shop["points"] == 2, shop)
    rules.record_deal(shop, 101, [])
    check("同じ日の2回目は点が付かない", shop["points"] == 2, shop)
    check("数が揃っても期限までは次を出さない", not rules.live_seeks(shop, 102) and not rules.seek_due(shop, 102)
          and rules.seek_due(shop, 112))
    check("★の段", [rules.stars_of(p) for p in (2, 3, 8, 16)] == [0, 1, 2, 3]
          and rules.star_progress(5) == (2, 5) and rules.star_progress(16) == (1, 1))
    rules.spend_patience(shop, 101, 1)
    check("根気は日が変わると戻る", rules.patience_left(shop, 101) == 1 and rules.patience_left(shop, 102) == 3)
    special = rules.make_specials(["1", "2", "3"], 2, 100, 30, rng)
    check("★2 で目玉が2品", len(special["ids"]) == 2 and len(set(special["ids"])) == 2, special)
    stock = {"special": rules.make_specials(["1", "2", "3"], 0, 100, 30, rng)}
    left = [ident for ident in ("1", "2", "3") if ident not in stock["special"]["ids"]]
    check("目玉が買われただけなら選び直さない", not rules.special_due(stock, 102, left))
    check("棚が全部入れ替わったら選び直す", rules.special_due(stock, 102, ["8", "9"]))
    check("期限が過ぎたら選び直す", rules.special_due(stock, 110, ["1", "2", "3"]) and rules.special_due({}, 100, ["1"]))
    check("棚の控えの無い目玉は期限まで待つ", not rules.special_due(
        {"special": {"made": 100, "until": 110, "ids": ["1"], "percent": 30}}, 102, ["8"]))
    tired = {}
    rules.spend_patience(tired, 100, 0)
    check("その日に根気を使った店の控えは消さない", not rules.forgettable(tired, 100) and rules.forgettable(tired, 101))
    check("取引・探し物・目玉のある店の控えは消さない", rules.forgettable({}, 100) and not any(
        rules.forgettable(row, 102) for row in ({"points": 1}, stock, {"seek": seek})))
    check("目玉は10日", rules.live_specials({"special": special}, 109) and not rules.live_specials({"special": special}, 110))


def test_talk():
    print("文")
    info = {"keeper": "ガルド", "facility": "雑貨店", "area": "港町", "profile": "主", "personality": "強欲",
            "speech": "べらんめえ", "relation": None, "feeling": "気安い", "affinity": 20, "life_log": "昨日は釣り。"}
    ask = talk.ask_text(300, 250, {BUY}, lambda n: "{}G".format(n))
    text = talk.haggle_prompt(info, "ヨルグ", "流れ者", [(BUY, "樫の杖", "長い杖")], ask, " 3本目だぞ ")
    check("値切りの頼みに品・持ちかけ・言い分・店主の事情が載る", all(
        word in text for word in ("買う品: 樫の杖", "300G払う", "250G払う", "3本目だぞ", "強欲", "昨日は釣り。", "特になし")), text)
    check("受け取る向きの持ちかけ", "50G受け取る" in talk.ask_text(0, -50, {SELL}, lambda n: "{}G".format(n)))
    told = talk.ask_text(300, 250, {BUY}, lambda n: "{}G".format(n), counter=280)
    check("言い返す額があれば持ちかけに添える", "言い返す額はプレイヤーが280G払う" in told and "言い返す額" not in ask, told)
    raw = {"weight": "5", "accept": "「いいぜ」", "counter": "なら 半分", "refuse": ""}
    check("答えの読み取り", talk.read_haggle(raw, "頼む") == {
        "weight": 3, "accept": "いいぜ", "counter": "なら 半分", "refuse": ""}, talk.read_haggle(raw, "頼む"))
    check("言い分が無ければ重みは 0", talk.read_haggle(raw, "  ")["weight"] == 0 and talk.read_haggle("x", "a") is None)
    info.update(relation=["顔なじみ", "頼りにしている"], feeling=["警戒心がある", "少し見直した"], affinity=None)
    block = talk.keeper_block(info)
    check("関係と感情が並びでも、1行の文で載る", "関係: 顔なじみ、頼りにしている\n" in block
          and "感情: 警戒心がある、少し見直した（好感度 不明）" in block, block)
    prompt = talk.seek_prompt(info, "海沿い", {"weapon"})
    check("探し物の頼みに、並んでいる種類は載らない", "- metal:" in prompt and "- weapon:" not in prompt)


# ------------------------------------------------------------------ 商談台
def test_desk():
    print("商談台")
    game = FakeGame()
    queue, kivy_window = install(game)
    store = mod._store()
    store.update(worlds=None, window=None, rng=FixedRng(3))
    ctx = FakeCtx()
    replies["seek"].append({"kind_1": "metal", "reason_1": "鍛冶屋が買い付けに来る。", "kind_2": "gem", "reason_2": "祭りが近い。"})
    mod.apply(ctx)
    worlds = store["worlds"]
    app, player = game.app, game.app.player

    def settle():
        """裏の頼みが終わるのを待ち、予約を空にする。"""
        for _ in range(50):
            for thread in [t for t in threading.enumerate() if t.name.startswith("trade_overhaul")]:
                thread.join(5)
            if not queue:
                return
            queue.pop(0)()

    def press_trade(left=None, situation="shop"):
        def orig(_self, *_args, **_kwargs):
            game.show()
            kivy_window.children = [game.root]
        ctx.hooks[twin_windows.TARGETS[twin_windows.OPEN]](orig, app, left or game.keeper, player, "店", situation)
        settle()
        return store["window"]

    def record():
        return worlds.load("W×ヨルグ")["shops"]["1/3"]

    win = press_trade()
    check("売買すると商談台が開く", win is not None and win.title == "商談台", log[-3:])
    check("両側の品が並ぶ", [i["key"] for i in win.model["shop"]["items"]] == ["11", "12", "13", "14"]
          and [i["key"] for i in win.model["mine"]["items"]] == ["21", "22", "23", "24"])
    check("品の位置はゲームの画面のまま", {i["key"]: (i["x"], i["y"]) for i in win.model["shop"]["items"]}
          == {"11": (0, 2), "12": (1, 5), "13": (2, 3), "14": (1, 3)}, win.model["shop"]["items"])
    check("探し物が裏で決まり、画面に出る", [r["name"].split("（")[0] for r in win.model["seek"]["rows"]]
          == ["鉱石・金属", "宝石"] and win.model["seek"]["rows"][0]["held"] and not win.model["seek"]["rows"][1]["held"],
          win.model["seek"])
    special = record()["special"]["ids"][0]
    goods = {i["key"]: i for i in win.model["shop"]["items"]}
    plain = {row[0]: row[4] for row in game.GOODS}
    check("目玉は3割引き", goods[special]["special"] and int(goods[special]["price"]) == round(plain[special] * 0.7),
          goods[special])
    rate = record()["seek"]["rows"][0]["rate"]
    mine = {i["key"]: i for i in win.model["mine"]["items"]}
    check("探し物は倍率の付いた売値", int(mine["21"]["price"]) == round(100 * rate) and mine["21"]["wanted"], mine["21"])
    check("身に着けている品は載せられない", mine["24"]["accepts"] == () and mine["24"]["dim"] and not mine["24"]["price"])

    win.on["select"]("24", SELL)
    check("売れない訳が詳細に出る", win.model["mine_detail"]["note"] == "身に着けている品は売れない。", win.model["mine_detail"])
    win.on["select"]("24", SELL)
    check("もう一度押すと選択を解く", win.model["mine_detail"] is None)
    win.on["select"]("21", SELL)
    rows = win.model["mine_detail"]["rows"]
    check("内訳に元の値と探し物の段", [r["label"] for r in rows] == ["元の値", "探し物"]
          and rows[1]["detail"] == "鉱石・金属" and rows[1]["tone"] == "gain", rows)

    # 探している数を超えた分はふつうの売値
    record()["seek"]["rows"][0]["left"] = 1
    win.on["drop"]("21", SELL, SELL, (0, 0))
    win.on["quick"]("22", SELL)
    mine = {i["key"]: i for i in win.model["mine"]["items"]}
    check("探している数を超えた品は素の売値", int(mine["21"]["price"]) == round(100 * rate) and mine["22"]["price"] == "60",
          (mine["21"], mine["22"]))
    win.on["drop"]("22", SELL, None, None)
    check("台の外へ運ぶと戻る", [i["key"] for i in win.model["sell"]["items"]] == ["21"], win.model["sell"])

    win.on["quick"]("13", BUY)
    check("離した品が台に出て、差し引きが変わる", win.model["net"]["tone"] == "loss"
          and win.model["deal_button"]["enabled"] == (player.gold >= int(goods["13"]["price"]) - round(100 * rate)),
          win.model["net"])
    win.on["quick"]("11", BUY)
    check("所持金が足りなければ取引できない", win.model["net"]["note"] == "所持金が足りない"
          and not win.model["deal_button"]["enabled"], win.model["net"])
    win.on["quick"]("13", BUY)

    # 値切り
    buy, sell = int(goods["11"]["price"]), round(100 * rate)
    net = buy - sell
    win.on["haggle"]()
    panel = win.model["haggle"]
    check("値切りの欄に見込みの内訳と根気", panel["patience"] == 3 and panel["can_ask"]
          and [p[0] for p in panel["parts"]] == ["魅力", "好感度"], panel)
    slid = win.on["slide"](1.0)
    check("つまみの右の端は見込みが低い", int(slid["odds"][:-1]) < int(win.on["slide"](0.05)["odds"][:-1]), slid)
    replies["haggle"].append({"weight": 2, "accept": "いいだろう。", "counter": "半分だ。", "refuse": "帰れ。"})
    win.on["words"]("また来るから頼む")
    FixedRng.rolls = [99.0]
    win.on["ask"](0.9)
    check("返事を待つ間は押せない", win.model["haggle"]["busy"] and not win.model["haggle"]["can_take"])
    settle()
    check("頼みに言い返す額が載る", asked[-1][0] == "haggle" and "言い返す額は" in asked[-1][1], asked[-1])
    panel = win.model["haggle"]
    check("断られると根気が減り、額はそのまま", panel["patience"] == 2 and win.model["keeper"]["line"] == "帰れ。"
          and [m["text"] for m in panel["marks"]] == ["今の額", "前の持ちかけ"], panel)
    check("言い分の重みが次の見込みに残る", ("前の言い分", "+10", "gain") in [tuple(p) for p in panel["parts"]], panel["parts"])
    replies["haggle"].append(None)
    FixedRng.rolls = [0.0]
    win.on["ask"](0.4)
    settle()
    check("黙って持ちかけても、前の言い分の印象は残る", any(p[0] == "前の言い分" and p[1] == "+10"
                                                         for p in win.model["haggle"]["parts"]), win.model["haggle"]["parts"])
    volume = buy + sell
    cut = rules.asked_net(net, volume, 0.4, mod.HAGGLE_MAX, net)
    check("応じると今の額が動く。LLM の返事が無ければ決まった台詞", win.model["net"]["text"] == mod.money(abs(cut))
          and win.model["keeper"]["line"] == "わかった、その額でいい。", (win.model["net"], cut, net))

    # 取引
    gold = player.gold
    win.on["deal"]()
    settle()
    check("取り決めた額だけ所持金が動く", gold - player.gold == cut, (gold, player.gold, cut))
    check("品が入れ替わる", "11" in player.inventory and "21" in game.keeper.inventory
          and player.inventory["11"].obtainer is player and game.keeper.inventory["21"].obtainer is game.keeper)
    check("台が空になり、点と探し物が進む", not win.model["buy"]["items"] and record()["points"] == 2
          and record()["seek"]["rows"][0]["left"] == 0, record())
    check("セーブを頼む", app.saved == 1, app.saved)
    check("渡し終えた種類は探していない", [r["name"].split("（")[0] for r in win.model["seek"]["rows"]] == ["宝石"])

    # ほかの MOD の、この店に売れない訳・店の品の行動
    shop_info.provide(shop_info.REFUSAL, "t", ctx, lambda _app, item: "盗んだ品だ。" if item.id == "23" else None)
    ran = []
    shop_info.provide(shop_info.ACTIONS, "t", ctx, lambda _app, widget: [
        {"key": "steal", "label": "盗む", "confirm": "盗む？", "run": lambda: ran.append(widget.item_instance.id) or "懐へ入れた。"}])
    win.on["select"]("23", SELL)
    check("ほかの MOD の売れない訳が出る", win.model["mine_detail"]["note"] == "盗んだ品だ。")
    win.on["select"]("14", BUY)
    check("店の品の行動が出る", win.model["shop_detail"]["actions"] == ["盗む"], win.model["shop_detail"])
    win.on["action"](0)
    check("確かめの文が出る", win.model["shop_detail"]["ask"]["text"] == "盗む？")
    win.on["confirm"](True)
    check("はいで走る", ran == ["14"], ran)
    check("行動の結果の文が画面に出る", win.model["keeper"]["line"] == "懐へ入れた。", win.model["keeper"])

    # 待つ間に閉じた回
    win.on["quick"]("14", BUY)
    win.on["haggle"]()
    gate.clear()
    win.on["ask"](0.5)
    used = rules.patience_left(record(), 100)
    win.dismiss()
    gate.set()
    settle()
    check("閉じるとゲームの画面も閉じる", game.hud.closed == 1 and not game.hud.visible_twin_inventory_data["TorF"]
          and store["window"] is None)
    check("待つ間に閉じた回は根気が減らない", rules.patience_left(record(), 100) == used, record())

    game.keeper.image_src = {"fullbody": "face.png"}
    win = press_trade()
    check("店主の絵は、会話の立ち絵と同じもの", win.model["keeper"]["portrait"] == "face.png", win.model["keeper"])
    check("開き直しても目玉と根気は同じ", record()["special"]["ids"][0] == special
          and record()["haggle"] == {"day": 100, "used": 1}, record())
    game.hud.visible_twin_inventory_data["TorF"] = False
    ctx.hooks[twin_windows.TARGETS[twin_windows.CLOSE]](lambda _self: None, app)
    settle()
    check("ゲームの画面が先に閉じたら、商談台も閉じる", store["window"] is None and not win.opened)

    # 元の画面だけの絵を見せない
    hook = ctx.hooks[twin_windows.TARGETS[twin_windows.OPEN]]
    opened_by = []

    def trade(orig):
        game.hud.visible_twin_inventory_data["TorF"] = False
        kivy_window.children = []
        hook(orig, app, game.keeper, player, "店", "shop")

    def draw():
        while before_draw:
            before_draw.pop(0)()
        opened_by.append(store["window"] is not None)

    def lay():
        game.show()
        kivy_window.children = [game.root]

    real_schedule, before_draw = twin_windows._schedule, []
    twin_windows._schedule = lambda fn, delay=0: before_draw.append(fn)
    game.watch()
    trade(lambda *_a, **_k: (lay(), game.told()))
    check("開く処理の途中では重ねない", store["window"] is None and len(before_draw) == 1)
    draw()
    check("見えた画面が描かれる前に、商談台が重なる", opened_by == [True] and len(queue) >= 1, opened_by)
    win = store["window"]
    settle()
    check("見直しが残っていても開き直さない", store["window"] is win and win.opened)
    win.dismiss()
    settle()

    trade(lambda *_a, **_k: None)
    for _ in range(80):
        queue.pop(0)()
    check("遅れて出る回は、出るまで開かない", store["window"] is None and len(queue) == 1, len(queue))
    lay()
    game.told()
    draw()
    check("遅れて出た回も、描かれる前に重なる", opened_by[-1] is True)
    settle()
    store["window"].dismiss()
    settle()

    trade(lambda *_a, **_k: (game.hud.visible_twin_inventory_data.update(TorF=True), game.told()))
    draw()
    check("品がまだ並んでいなければ待つ", opened_by[-1] is False)
    queue.pop(0)()
    lay()
    queue.pop(0)()
    check("並んだら、次の見直しで重なる", store["window"] is not None)
    settle()
    store["window"].dismiss()
    settle()

    del game.hud.bind
    trade(lambda *_a, **_k: lay())
    queue.pop(0)()
    check("待ち受けられない回も、次のフレームで重なる", store["window"] is not None and not before_draw)
    settle()
    store["window"].dismiss()
    settle()
    twin_windows._schedule = real_schedule

    check("店でない相手の画面では開かない", press_trade(left=types.SimpleNamespace(id="9", inventory={})) is None)
    check("受け渡しの画面では開かない", press_trade(situation=None) is None)
    mod.ENABLED = False
    check("切るとゲームの画面のまま", press_trade() is None)
    mod.ENABLED = True
    game.facility.owner = "mod:9"
    app.world.characters["mod:9"] = game.keeper
    check("MOD の人物の店では開かない", press_trade() is None)
    with i18n.override("en"):
        check("英語: 差し引きの欄と特典", mod.t(mod.DEAL_LABEL) == "Trade" and mod.t(mod.NO_GOLD) == "Not enough money")


def open_shop(game):
    """商談台を開いたところまで。`(ctx, store, 予約を空にする関数, 開く関数)`。"""
    queue, kivy_window = install(game)
    store = mod._store()
    store.update(worlds=None, window=None, rng=FixedRng(3))
    shop_info.reset()
    ctx = FakeCtx()
    mod.apply(ctx)

    def settle():
        for _ in range(50):
            for thread in [t for t in threading.enumerate() if t.name.startswith("trade_overhaul")]:
                thread.join(5)
            if not queue:
                return
            queue.pop(0)()

    def press_trade():
        def orig(_self, *_args, **_kwargs):
            game.show()
            kivy_window.children = [game.root]
        ctx.hooks[twin_windows.TARGETS[twin_windows.OPEN]](orig, game.app, game.keeper, game.app.player, "店", "shop")
        settle()
        return store["window"]
    return ctx, store, settle, press_trade


def test_failures():
    print("取引の失敗")

    def broken(stage):
        """品の移動が `stage` で落ちる部品の `change_inventory`。"""
        def change_inventory(self, grid):
            mine, theirs = self.inventory.obtainer.inventory, grid.obtainer.inventory
            key = next(k for k, v in mine.items() if v is self.item_instance)
            if stage != "before":
                held = mine[key]
                if stage == "between":
                    del mine[key]
                else:
                    theirs[key] = held
            raise KeyError(key)
        return change_inventory

    def tidy(game):
        """品がちょうど1人の持ち物に在り、持ち主と合っていて、どのマスも重なっていないか。"""
        sides = (game.keeper, game.app.player)
        held = [(item.id, side) for side in sides for item in side.inventory.values()]
        return len(held) == 8 and len({ident for ident, _side in held}) == 8 and not overlaps and all(
            item.obtainer is side for side in sides for item in side.inventory.values())

    def cells_ok(game):
        """グリッドの埋まったマスが、持ち物の品の大きさの合計と合うか。"""
        return all(len(grid.slots) == sum(i.width_slots * i.height_slots for i in grid.obtainer.inventory.values())
                   for grid in game.root.children[0].children if isinstance(grid, Grid))

    real = Widget.change_inventory
    for stage, arrived in (("before", False), ("between", False), ("after", True)):
        game = FakeGame()
        player, keeper = game.app.player, game.keeper
        ctx, store, settle, press_trade = open_shop(game)
        ctx.errors = []
        del overlaps[:]
        win = press_trade()
        store["worlds"].load("W×ヨルグ")["shops"]["1/3"].update(seek={"made": 100, "until": 112, "rows": []}, special={
            "made": 100, "until": 110, "ids": [], "percent": 30})
        win.on["quick"]("21", SELL)
        win.on["quick"]("22", SELL)
        worth = {i["key"]: int(i["price"]) for i in win.model["sell"]["items"]}
        gold, purse = player.gold, keeper.gold
        calls = []

        def once(self, grid):
            calls.append(self.item_instance.id)
            (broken(stage) if len(calls) == 1 else real)(self, grid)
        Widget.change_inventory = once
        try:
            win.on["deal"]()
        finally:
            Widget.change_inventory = real
        settle()
        first, second = calls
        check("移動が落ちても残りの品は渡る（{}）".format(stage), second in keeper.inventory and len(ctx.errors) == 1,
              (calls, ctx.errors))
        check("落ちた品は片方の持ち物にだけ在る（{}）".format(stage), tidy(game) and (first in keeper.inventory) == arrived,
              (sorted(keeper.inventory), sorted(player.inventory), overlaps))
        check("所持金は渡った品の分だけ動く（{}）".format(stage), keeper.gold == purse
              and player.gold - gold == worth[second] + (worth[first] if arrived else 0), (gold, player.gold, worth))
        check("マスの空きが持ち物と合う（{}）".format(stage), cells_ok(game))
        check("後始末まで進む（{}）".format(stage), game.app.saved == 1 and not win.model["sell"]["items"]
              and bool(win.model["keeper"]["line"]) != arrived, win.model["keeper"])
        if not arrived:
            check("戻した品は元の額のまま（{}）".format(stage), {i["key"]: i for i in win.model["mine"]["items"]}[first]["price"]
                  == str(worth[first]), win.model["mine"]["items"])
        win.dismiss()
        settle()

    # 売る品の片方を断られて代金が足りず、買う品の元のマスは先に売った品で埋まっている
    game = FakeGame()
    player, keeper = game.app.player, game.keeper
    ctx, store, settle, press_trade = open_shop(game)
    ctx.errors = []
    del overlaps[:]
    player.gold = 0
    del keeper.inventory["14"]                      # 売った品が、傷薬の居た (1, 5) へ入る並びにする
    win = press_trade()
    store["worlds"].load("W×ヨルグ")["shops"]["1/3"].update(seek={"made": 100, "until": 112, "rows": []}, special={
        "made": 100, "until": 110, "ids": [], "percent": 30})
    player.inventory["21"].attributes["売価"] = player.inventory["21"].worth = 50
    for key, side in (("21", SELL), ("22", SELL), ("12", BUY)):
        win.on["quick"](key, side)
    check("売る品の代金を当てにして買える", win.model["deal_button"]["enabled"], win.model["net"])

    def refuse():
        raise RuntimeError("the game refused")
    player.inventory["22"].sell = refuse
    win.on["deal"]()
    settle()
    spots = {item.id: tuple(item.grid_pos) for item in keeper.inventory.values()}
    check("売れた品が、買う品の居たマスに入る", spots.get("21") == (1, 5), spots)
    check("買えなかった品は、空いている所へ戻る", "12" in spots and spots["12"] != (1, 5) and not overlaps and cells_ok(game),
          (spots, overlaps))
    check("所持金は売れた品の分だけ", player.gold == 50 and "22" in player.inventory, player.gold)
    win.dismiss()
    settle()


def test_records():
    print("控えの残り方")
    game = FakeGame()
    _ctx, store, settle, press_trade = open_shop(game)
    win = press_trade()
    shops = store["worlds"].load("W×ヨルグ")["shops"]
    shops.update({"1/8": {"haggle": {"day": 99, "used": 3}}, "1/9": {"haggle": {"day": 100, "used": 3}}})
    special = shops["1/3"]["special"]["ids"][0]
    game.app.player.gold = 5000
    win.on["quick"](special, BUY)
    win.on["deal"]()
    settle()
    check("その日に根気を使った店の控えは残り、前の日の控えは消える", "1/9" in shops and "1/8" not in shops, sorted(shops))
    win.dismiss()
    settle()
    win = press_trade()
    check("目玉を買った後に開き直しても、次の目玉は出ない", shops["1/3"]["special"]["ids"] == [special]
          and not any(i["special"] for i in win.model["shop"]["items"]), shops["1/3"]["special"])
    win.dismiss()
    settle()
    game.keeper.inventory = {str(int(row[0]) + 80): Item(game, str(int(row[0]) + 80), *row[1:], game.keeper)
                             for row in game.GOODS}
    win = press_trade()
    check("棚が入れ替わったら、新しい品から目玉を選ぶ", [i["key"] for i in win.model["shop"]["items"] if i["special"]]
          == shops["1/3"]["special"]["ids"] and len(shops["1/3"]["special"]["ids"]) == 1, shops["1/3"]["special"])
    win.dismiss()
    settle()


def test_overflow():
    print("あふれた棚")
    game = FakeGame()
    # 2×2 の品6つで 4×6 が埋まり、1×4 の長槍はゲームも置けていない（位置が空）
    rows = [(str(31 + n), "鎧{}".format(n), "wearable", "body_armor", 50, (2, 2), (x, y))
            for n, (x, y) in enumerate((x, y) for y in (0, 2, 4) for x in (0, 2))]
    rows.append(("37", "長槍", "weapon", "long_weapon", 900, (1, 4), None))
    game.keeper.inventory = {row[0]: Item(game, *row, game.keeper) for row in rows}
    _ctx, _store, settle, press_trade = open_shop(game)
    del log[:]
    win = press_trade()
    shop = win.model["shop"]
    cells = [(i["x"] + dx, i["y"] + dy) for i in shop["items"] for dx in range(i["w"]) for dy in range(i["h"])]
    check("入らない品だけを右に足した列に置き、重ねない", shop["rows"] == 6 and shop["cols"] == 5
          and shop["game_cols"] == 4 and len(shop["items"]) == 7
          and len(cells) == len(set(cells)) == 28, shop)
    spear = next(i for i in shop["items"] if i["key"] == "37")
    check("足した列は棚の右", spear["x"] == 4, spear)
    check("あふれたことをログに残す", any("1 column(s) added" in line for line in log), log)
    win.on["quick"]("21", SELL)
    check("ゲームのマスが埋まっていれば売れない", win.model["net"]["note"] == "店の棚に入りきらない", win.model["net"])
    win.on["quick"]("31", BUY)
    check("買って空いたマスの分は売れる", not win.model["net"]["note"], win.model["net"])
    win.dismiss()
    settle()

    # ゲームが置けなかった品に、ゲームの画面の部品が無い形
    game = FakeGame()
    game.keeper.inventory = {row[0]: Item(game, *row, game.keeper) for row in rows}
    shown = game.show

    def show_without_spear():
        shown()
        holder = game.root.children[0]
        holder.children = [c for c in holder.children if getattr(c, "item_instance", None) is not game.keeper.inventory["37"]]
    game.show = show_without_spear
    game.app.player.gold = 5000
    _ctx, _store, settle, press_trade = open_shop(game)
    win = press_trade()
    gold = game.app.player.gold
    win.on["quick"]("37", BUY)
    check("部品の無い品は取引できない理由を出す", win.model["net"]["note"] == "棚からあふれた品は取引できない", win.model["net"])
    win.on["deal"]()
    settle()
    check("押しても品と所持金は動かない", "37" in game.keeper.inventory and game.app.player.gold == gold,
          (sorted(game.keeper.inventory), game.app.player.gold))
    win.dismiss()
    settle()


if __name__ == "__main__":
    test_rules()
    test_talk()
    test_desk()
    test_failures()
    test_records()
    test_overflow()
    for line in log:
        if "WARN" in line:
            print("  log", line)
    print("\n{}".format("FAILED: " + ", ".join(failures) if failures else "all passed"))
    sys.exit(1 if failures else 0)
