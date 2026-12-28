# -*- coding: utf-8 -*-
"""312_shop_restock をゲーム抜きで通す。

    python tools/tests/test_shop_restock.py

偽の app / World / Facility / Character / ShoppingStartManagerRemake /
Clock を差し込み、次を確認する。

  初回     … 初めて開いた店は入れ替えない。その日を基準として控えるだけ
  未到来   … 日数が足りなければ持ち物に触らない
  入替     … 日数が経った店は、ゲームの生成が走る前に空になる。プレイヤーが
             売った品は残らず、控えの日が今日に進む
  巻戻し   … 古いセーブで日付が戻ったら、控えを付け直すだけで空にしない
  逃げ道   … 空にしても補充されない作りなら、控えを戻して以後は空にしない
  直呼び   … 段(tier)を見たことがあれば set_item_from_world_data を自分で呼ぶ
  控え     … `state/shop_restock/<世界名×主人公名>.json` に鍵の並びのまま書かれる。
             世界が違えば混ざらない
  周回     … 世界名だけの控えは見つけた時点の主人公へ移す。同じ世界で作り直した
             主人公の初めての来店は初回の扱い（前の主人公の控えを読まない）
  安全     … 主が引けない・日数が読めない場面では何もしない（品物は無事）
  開き直し … 新しい品揃えを待つ間に別のセーブが開かれたら、売買画面を開かず、入れ替えた日も控えない
  傾向     … 入れ替えの頼み文に、窓口 `shop_lineup` の傾向の一文を入れる（`340_shop_lineup`）。
             誰も居なければ武器と防具を含めさせる。窓口が並べない種類を出したら、頼みの語彙・返ってきた品・雛形の作り直しから外す
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_shop_restock")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader.state import PLAYTHROUGH_SEP, world_filename   # noqa: E402


MOD_DIR, MOD = find_mod("_shop_restock")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class Facility:
    def __init__(self, facility_id, facility_type, owner, goods=None):
        self.id = facility_id
        self.name = "テスト" + facility_type
        self.facility_type = facility_type
        self.owner = owner
        # 品揃えの雛形。作り直しかどうかの目印はここの品名だけ。
        self.config = {"goods": [{"name": name} for name in (goods or [])],
                       "stock_tier": 1, "stock_update_date": 0}


class Node:
    def __init__(self, facilities):
        self.facilities = {f.id: f for f in facilities}


class Area:
    def __init__(self, area_id, facilities):
        self.id = area_id
        self.nodes = {"0": Node(facilities)}


class Character:
    """主もプレイヤーも同じ形（実ゲームと同じく `Character` 1種）。"""

    def __init__(self, character_id, name, inventory=None):
        self.id = character_id
        self.name = name
        self.inventory = dict(inventory or {})


class World:
    def __init__(self, name, areas, characters, days_elapsed):
        self.name = name
        self.areas = areas
        self.characters = characters
        self.days_elapsed = days_elapsed


class Player:
    def __init__(self, area, location):
        self.name = "テストプレイヤー"
        self.current_area = area
        self.location = location
        self.inventory = {}


# ゲームの `Data/item_embeddings/` にある埋め込み（実機のフォルダの一覧）。
EMBEDDINGS = frozenset((
    "accessory", "body_armor", "clothing", "creature", "creature_part", "document",
    "drink", "food", "gauntlets", "gem", "headgear", "large_weapon", "leg_armor",
    "legwear", "liquid_material", "long_weapon", "magical_material", "medicine",
    "medium_weapon", "metal", "mushroom", "ore", "other_material", "plant", "potion",
    "relic", "scrap", "scroll", "shield", "small_weapon", "throwable_weapon", "tool",
    "treasure",
))


class InstantaleApp:
    counter = [0]

    def __init__(self, world, player):
        self.world = world
        self.player = player
        self.windows = []       # 売買画面に並んだ鍵（開いた回ごと）
        self.generated_from_dict = []

    def generate_item_from_item_data(self, item_name, description, item_type,
                                     item_sub_type, value, item_appearance,
                                     rarity, obtainer):
        """ゲームの生成（LLM の1行から品1つ）。主の棚へ入れる。

        ゲームは細分から `item_detail` を組み、画像の埋め込み
        `Data/item_embeddings/<item_detail>.json` を開く。無ければ落ちる
        （実機で `small_weapon_weapon.json` が無いと落ちた）。
        """
        item_detail = {"herb": "plant"}.get(item_sub_type, item_sub_type)
        if item_type == "weapon":
            item_detail = item_sub_type + "_weapon"
        if item_detail not in EMBEDDINGS:
            raise FileNotFoundError(
                "Data/item_embeddings/{}.json".format(item_detail))
        self.counter[0] += 1
        item_id = "item_{}".format(3000 + self.counter[0])
        obtainer.inventory[item_id] = {"name": item_name, "value": value,
                                       "item_type": item_type, "rarity": rarity,
                                       "item_detail": item_detail}
        return obtainer.inventory[item_id]

    def generate_item_from_dict(self, item_dict, item_id, obtainer):
        """ゲームの生成。辞書から品を作って持ち主の棚へ入れる。"""
        self.generated_from_dict.append((item_id, item_dict.get("name")))
        item = dict(item_dict)
        item["id"] = item_id
        obtainer.inventory[item_id] = item
        return item

    def toggle_twin_inventory_window(self, left, right, left_label_text=None,
                                     situation=None, *args):
        """売買画面。素のゲームはここで主の持ち物の辞書を回す
        （`normalize_shop_inventory_prices`）。回している最中に鍵が消えると落ちる。"""
        shown = []
        for key in left.inventory:
            shown.append(key)
        self.windows.append(shown)


class BareApp(InstantaleApp):
    """生成の入口を持たない版（古い本体を演じる）。"""

    generate_item_from_dict = property(
        lambda self: (_ for _ in ()).throw(AttributeError("no generator")))


class ShoppingStartManagerRemake:
    """売買の入口。**品揃えの生成は「持ち物が空なら作る」**（素のゲームの想定）。

    `refills=False` で「空にしても作らない作り」を演じる（逃げ道の検査）。
    `defer=True` で生成を次のフレームへ回す（Clock 経由の版）。
    """

    counter = [0]

    def __init__(self, app, refills=True, defer=False, tier=2, tops_up=False,
                 new_name=None, rebuilds=None):
        self.app = app
        self.refills = refills
        self.defer = defer
        self.tier = tier
        self.tops_up = tops_up
        # 雛形に無い品（売買のたびに LLM が作る新しい品）を1つ足す名前。
        self.new_name = new_name
        # 空にした後に作り直す品名。None なら雛形から3件（従来の演じ方）。
        self.rebuilds = rebuilds
        self.generated = []
        self.topped_up = []

    def execute(self, choice_text):
        location = self.app.player.location
        if isinstance(location, str):
            location = self.app.world.areas["0"].nodes["0"].facilities.get(location)
        owner = self.app.world.characters.get(getattr(location, "owner", None))
        # 雛形がまだ無い店は、主が品を持っていても品揃えを作る（2026-10-26 の実機。
        # 品を1つ持っていた鍛冶屋の主で `goods None -> 12`）。
        no_goods = not (getattr(location, "config", None) or {}).get("goods")
        if owner is not None and (not owner.inventory or no_goods) and self.refills:
            if self.defer:
                CLOCK.schedule_once(
                    lambda dt: self.set_item_from_world_data(owner, self.tier), 0)
            else:
                self.set_item_from_world_data(owner, self.tier)
        elif owner is not None and owner.inventory and self.tops_up:
            # 素のゲームの作り直し（実測。VERIFICATION.md §3.52）。
            # 開くたびに雛形から1つ作って棚へ入れる。鍵は `item_` の付かない裸の数字。
            self.counter[0] += 1
            key = str(50 + self.counter[0])
            owner.inventory[key] = {"name": "作り直された薬"}
            self.topped_up.append(key)
            if self.new_name:
                self.counter[0] += 1
                owner.inventory[str(50 + self.counter[0])] = {
                    "name": self.new_name}
        # 画面を開くのは Clock 経由でメインスレッド（`instantale.py:3208`）。
        # `execute` は別スレッドなので、メインスレッドは `execute` が戻る前に
        # 画面を組み始めうる（実機はこの順で落ちた）。
        # その順を再現する: 予約してから、戻る前に走らせる。
        if owner is not None:
            CLOCK.schedule_once(
                lambda dt: self.app.toggle_twin_inventory_window(
                    owner, self.app.player, "店", "shop"), 0)
            CLOCK.run_onces()
        return "shopping"

    def generate_item_in_shopping(self, item_data, shop_owner_instance,
                                  item_stock_tier):
        """ゲームの生成（品1つ）。LLM が返した1件を主の棚へ入れる。"""
        self.counter[0] += 1
        shop_owner_instance.inventory["item_{}".format(2000 + self.counter[0])] = {
            "name": item_data["name"], "value": item_data.get("value"),
            "tier": item_stock_tier}
        return None

    def set_item_from_world_data(self, shop_owner_instance, next_tier):
        """ゲーム自身の生成。呼ばれた回数だけ新しい品物を入れる。"""
        self.generated.append((getattr(shop_owner_instance, "id", None), next_tier))
        # 素のゲームは雛形（`config['goods']`）の品を作る。
        # 名前が雛形と揃っていないと「作り直し」の見分けを検査できない。
        location = self.app.player.location
        if isinstance(location, str):
            location = self.app.world.areas["0"].nodes["0"].facilities.get(location)
        config = getattr(location, "config", None) or {}
        goods = [g["name"] for g in (config.get("goods") or [])]
        if self.rebuilds is not None:
            # 素のゲームは雛形のうち装備を作らない（GAME.md §2.13.1.3）。
            for name in self.rebuilds:
                self.counter[0] += 1
                shop_owner_instance.inventory[
                    "item_{}".format(1000 + self.counter[0])] = {"name": name}
            return None
        made = []
        for index in range(3):
            self.counter[0] += 1
            item_id = "item_{}".format(1000 + self.counter[0])
            name = (goods[index % len(goods)] if goods
                    else "生成品" + str(self.counter[0]))
            shop_owner_instance.inventory[item_id] = {"name": name, "value": 3}
            made.append(name)
        # 素のゲームは初めて品揃えを作るときに雛形を書く（作る前の施設には鍵が無い）。
        if isinstance(getattr(location, "config", None), dict) and "goods" not in location.config:
            location.config["goods"] = [{"name": name} for name in made]
        return None


class FakeClock:
    def __init__(self):
        self.onces = []

    def schedule_once(self, callback, timeout=0):
        self.onces.append(callback)

    def schedule_interval(self, callback, timeout=0):
        """待機表示の点のアニメーション。検査では1コマだけ回す。"""
        callback(0.0)

    def run_onces(self):
        for _ in range(8):
            pending, self.onces = self.onces, []
            if not pending:
                return
            for callback in pending:
                callback(0.0)


CLOCK = FakeClock()


class FakeLLM:
    """ローダの LLM 経路（`llm.ask` / `llm.create_structure`）を演じる。頼み文を控える。"""

    def __init__(self):
        self.asked = []
        self.during = None
        self.reply = {"items": [
            {"item_name": "新作の短剣", "description": "短い剣。", "item_type": "weapon",
             "item_sub_type": "small_weapon", "value": 36,
             "item_appearance": "短い剣", "rarity": "common"},
            {"item_name": "新作の胸当て", "description": "革の胸当て。",
             "item_type": "wearable", "item_sub_type": "body_armor", "value": 36,
             "item_appearance": "革の胸当て", "rarity": "rare"},
            {"item_name": "新作の薬", "description": "薬。", "item_type": "healing_item",
             "item_sub_type": "medicine", "value": 36,
             "item_appearance": "小瓶", "rarity": "common"},
        ]}

    def create_structure(self, ctx, name, fields, label="llm"):
        return name                      # 何かが返ればよい（None は「作れない」）

    def ask(self, ctx, manager_name, message, *, timeout, structure=None,
            max_tokens=None, label="llm", write=None):
        self.asked.append((manager_name, message, timeout))
        if self.during is not None:
            self.during()                # 返事を待つ間に起きること
        return self.reply


LLM = FakeLLM()


def install_fake_llm():
    from instantale_modloader import llm
    llm.create_structure = LLM.create_structure
    llm.ask = LLM.ask


def install_fake_kivy():
    kivy = types.ModuleType("kivy")
    kivy_clock = types.ModuleType("kivy.clock")
    kivy_clock.Clock = CLOCK
    sys.modules["kivy"] = kivy
    sys.modules["kivy.clock"] = kivy_clock
    sys.modules.pop("kivy.app", None)


class FakeCtx(BaseCtx):
    def __init__(self, out_dir, state_dir):
        self.out_dir = out_dir
        self.state_dir = state_dir
        self.hooks = {}
        self.errors = []
        self.logs = []
        # 窓口に名乗る持ち主（本物は apply() の間だけ MOD のフォルダ名）
        self.mod_name = os.path.basename(os.path.dirname(MOD))

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path) if os.path.splitext(path)[1]
                    else path, exist_ok=True)
        return path


def load_mod(path=MOD, name="shop_restock_mod"):
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


# ---------------------------------------------------------------- 舞台作り
SHOP_ID = "30"
OWNER_ID = "16"


def make_world(days, stock, world_name="テスト世界", location_as_id=False,
               goods=("薬", "作り直された薬"), can_generate=True):
    facility = Facility(SHOP_ID, "general_store", OWNER_ID, goods)
    owner = Character(OWNER_ID, "欲深きバルト", stock)
    area = Area("0", [facility])
    world = World(world_name, {"0": area}, {OWNER_ID: owner}, days)
    player = Player("0", SHOP_ID if location_as_id else facility)
    app = (InstantaleApp if can_generate else BareApp)(world, player)
    return app, owner, facility


def fresh_mod(restock_days=30, first_visit=False, keep_state=False,
              keep_sold_out=True, new_stock=False):
    """mod を読み直して当て直す。**世代をまたぐ控えは毎回捨てる。**

    ログも捨てる（`ctx.logger` は追記なので、
    残すと前の場面の行を今の場面の記録として読んでしまう）。
    """
    sys.modules.pop("shop_restock_mod", None)
    module = load_mod()
    if not keep_state:
        for attr in list(vars(sys)):
            if attr == module.STORE_ATTR:
                delattr(sys, attr)
    module.RESTOCK_DAYS = restock_days
    module.RESTOCK_ON_FIRST_SHOP = first_visit
    module.KEEP_SOLD_OUT = keep_sold_out
    module.NEW_STOCK = new_stock
    log_path = os.path.join(OUT_DIR, module.LOG_BASENAME)
    if os.path.exists(log_path):
        os.remove(log_path)
    # 窓口（shopping / twin_windows）の関所は1つの世代に1枚なので、偽の ctx を作り直すたびに忘れさせる
    from instantale_modloader import gates
    gates.reset_all()
    ctx = FakeCtx(OUT_DIR, STATE_DIR)
    module.apply(ctx)
    return module, ctx


def read_log(module):
    path = os.path.join(OUT_DIR, module.LOG_BASENAME)
    if not os.path.isfile(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def shop(ctx, manager, choice_text="商品を見せてもらう"):
    """売買を1回開く（mod のフックを通した経路）。"""
    hook = ctx.hooks["__main__:ShoppingStartManagerRemake.execute"]
    tier_hook = ctx.hooks.get(
        "__main__:ShoppingStartManagerRemake.set_item_from_world_data")
    if tier_hook is not None and not getattr(manager, "_tier_hooked", False):
        original = manager.set_item_from_world_data

        def wrapped(owner, tier, *args, **kwargs):
            return tier_hook(lambda _self, o, t, *a, **k: original(o, t),
                             manager, owner, tier, *args, **kwargs)

        manager.set_item_from_world_data = wrapped
        manager._tier_hooked = True
    window_hook = ctx.hooks.get("__main__:InstantaleApp.toggle_twin_inventory_window")
    app = manager.app
    if window_hook is not None and not getattr(app, "_window_hooked", False):
        original_window = app.toggle_twin_inventory_window

        def wrapped_window(left, *args, **kwargs):
            return window_hook(lambda _self, l, *a, **k: original_window(l, *a, **k),
                               app, left, *args, **kwargs)

        app.toggle_twin_inventory_window = wrapped_window
        app._window_hooked = True
    result = hook(lambda _self, text: ShoppingStartManagerRemake.execute(manager, text),
                  manager, choice_text)
    CLOCK.run_onces()      # 生成を Clock へ回す版のため
    CLOCK.run_onces()      # 補充の確認（VERIFY_DELAY のコールバック）
    return result


def module_store(module):
    return getattr(sys, module.STORE_ATTR, {})


def state_path(world_name="テスト世界", player_name="テストプレイヤー"):
    """控えのファイル。`player_name=None` は世界名だけ（前の版の置き場）。"""
    key = world_name + PLAYTHROUGH_SEP + player_name if player_name else world_name
    return os.path.join(STATE_DIR, "shop_restock", world_filename(key))


def state_file(world_name="テスト世界", player_name="テストプレイヤー"):
    path = state_path(world_name, player_name)
    if not os.path.isfile(path):
        return None
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def reset_state():
    shutil.rmtree(os.path.join(STATE_DIR, "shop_restock"), ignore_errors=True)


# ---------------------------------------------------------------- 検査
def main():
    install_fake_kivy()
    install_fake_llm()
    sys.modules["__main__"].InstantaleApp = InstantaleApp
    os.makedirs(OUT_DIR, exist_ok=True)

    # -- 初回の来店 ------------------------------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {"name": "元の品"}})
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)
    check("初回: 素の品揃えを入れ替えない",
          list(owner.inventory) == ["item_1"], owner.inventory)
    record = (state_file() or {}).get(OWNER_ID)
    check("初回: 基準の日を控える", record is not None and record["day"] == 100, record)
    check("初回: 控えの鍵はこの並び",
          record is not None and list(record) == list(module.RECORD_KEYS), record)

    # -- 日数が足りない --------------------------------------------------
    app.world.days_elapsed = 129
    owner.inventory["item_sold"] = {"name": "プレイヤーが売った品"}
    shop(ctx, manager)
    check("未到来: 持ち物に触らない",
          sorted(owner.inventory) == ["item_1", "item_sold"], owner.inventory)
    check("未到来: 控えの日も動かない",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 100, state_file())

    # -- 日数が経った ----------------------------------------------------
    app.world.days_elapsed = 130
    shop(ctx, manager)
    check("入替: 元の品もプレイヤーが売った品も残らない",
          "item_1" not in owner.inventory and "item_sold" not in owner.inventory,
          owner.inventory)
    check("入替: ゲーム自身の生成で品物が入っている",
          len(owner.inventory) == 3, owner.inventory)
    check("入替: 生成はゲームの経路（set_item_from_world_data）を通った",
          manager.generated and manager.generated[-1][0] == OWNER_ID,
          manager.generated)
    check("入替: 控えの日が今日に進む",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 130, state_file())
    check("入替: 空にした時点の件数ではなく入替後の件数を控える",
          (state_file() or {}).get(OWNER_ID, {}).get("count") == 3, state_file())
    check("入替: 段(tier)も控える",
          (state_file() or {}).get(OWNER_ID, {}).get("tier") == 2, state_file())

    # -- 生成が次のフレームへ回る版 --------------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=200, stock={"item_1": {"name": "元の品"}})
    manager = ShoppingStartManagerRemake(app, defer=True)
    shop(ctx, manager)                      # 初回（基準）
    app.world.days_elapsed = 260
    shop(ctx, manager)
    check("遅れて生成する版でも入れ替わる", len(owner.inventory) == 3, owner.inventory)

    # -- 日付の巻き戻し --------------------------------------------------
    app.world.days_elapsed = 10
    before = dict(owner.inventory)
    shop(ctx, manager)
    check("巻戻し: 品物に触らない", owner.inventory == before, owner.inventory)
    check("巻戻し: 控えをその日に付け直す",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 10, state_file())

    # -- 空にしても補充しない作り ----------------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=300, stock={"item_1": {"name": "元の品"},
                                                       "item_2": {"name": "元の品2"}})
    manager = ShoppingStartManagerRemake(app, refills=False)
    shop(ctx, manager)                      # 初回（基準）
    app.world.days_elapsed = 400
    shop(ctx, manager)
    check("逃げ道: 補充されなければ控えを戻す",
          sorted(owner.inventory) == ["item_1", "item_2"], owner.inventory)
    check("逃げ道: 控えの日は進めない",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 300, state_file())
    warned = [msg for level, msg in ctx.logs if level == "WARN"]
    check("逃げ道: 警告を残す", bool(warned), ctx.logs)
    app.world.days_elapsed = 500
    before = dict(owner.inventory)
    shop(ctx, manager)
    check("逃げ道: 二度と空にしない", owner.inventory == before, owner.inventory)

    # -- 段(tier)を見ていれば自分で呼ぶ ----------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=300, stock={"item_1": {"name": "元の品"}})
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)                      # 初回（基準。生成は走らない）
    manager.set_item_from_world_data(owner, 5)   # ゲームが段を渡す場面を1度通す
    CLOCK.run_onces()
    manager.refills = False                 # 以後、空にしても自分では作らない
    app.world.days_elapsed = 400
    shop(ctx, manager)
    check("直呼び: 段を覚えていれば自分で生成する",
          len(owner.inventory) == 3 and manager.generated[-1][1] == 5,
          (owner.inventory, manager.generated))
    check("直呼び: 控えの日も進む",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 400, state_file())

    # -- 買った品の作り直しを止める（KEEP_SOLD_OUT）----------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {"name": "薬"}})
    manager = ShoppingStartManagerRemake(app, tops_up=True)
    shop(ctx, manager)
    check("補充止め: ゲームが作り直したぶんを外す",
          list(owner.inventory) == ["item_1"], owner.inventory)
    check("補充止め: ゲーム自身は作っている（止めたのはこちら）",
          manager.topped_up, manager.topped_up)
    check("補充止め: 記録に残る", "kept sold out" in read_log(module),
          read_log(module))
    shop(ctx, manager)
    check("補充止め: 何度開いても増えない",
          list(owner.inventory) == ["item_1"], owner.inventory)
    # 外すのは画面を開く側（メインスレッド）。`execute` の戻り際に外すと、
    # 先に走り出した画面に作り直された品が並び、辞書を回す最中に消えて落ちる。
    check("補充止め: 作り直された品は画面に一度も出ない",
          app.windows and all(key not in shown for shown in app.windows
                              for key in manager.topped_up),
          (app.windows, manager.topped_up))
    check("補充止め: 控えは画面を開いた時点で消えている",
          module_store(module).get("held") is None, module_store(module))

    # 切れば素のゲームのまま。
    module, ctx = fresh_mod(keep_sold_out=False)
    shop(ctx, manager)
    check("補充止め: 切ると素のまま増える",
          len(owner.inventory) == 2, owner.inventory)
    check("補充止め: 切ったときは記録も出ない",
          "kept sold out" not in read_log(module), read_log(module))

    # -- 作り直されなかった雛形の品は控えから戻す ------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"},
               "item_3": {"name": "売った品"}})
    # 素のゲームと同じく、埋め直すのは装備以外（ここでは「薬」）だけ。
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)                      # 初回（基準）
    app.world.days_elapsed = 200
    shop(ctx, manager)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("入替: 作り直された品が並ぶ", "薬" in names, names)
    check("入替: 作らない雛形の品はこちらで生成する", "剣" in names, names)
    check("入替: 生成はゲームの入口を通る",
          [name for _key, name in app.generated_from_dict] == ["剣"],
          app.generated_from_dict)
    check("入替: 売った品は流れる", "売った品" not in names, names)
    check("入替: 生成の記録が残る", "built missing" in read_log(module),
          read_log(module))

    # 生成の入口が無い版では、控えの現物を戻す。
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"), can_generate=False,
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    app.world.days_elapsed = 200
    shop(ctx, manager)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("入替: 生成できなければ控えを戻す", "剣" in names, names)
    check("入替: 戻した記録が残る", "kept in stock" in read_log(module),
          read_log(module))

    # -- 入れ替えで品揃え一式を新しく作る（NEW_STOCK）--------------------
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬", "作り直された薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"},
               "item_3": {"name": "売った品"}})
    for entry, value in zip(facility.config["goods"], (30, 31, 32)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",), tops_up=True)
    shop(ctx, manager)                              # 初回（基準）
    LLM.asked.clear()
    app.world.days_elapsed = 200
    saved_reply = LLM.reply                         # 頼むのは4品（雛形の3件を最小数まで増やす）
    LLM.reply = {"items": saved_reply["items"] + [dict(saved_reply["items"][-1], item_name="新作の軟膏")]}
    try:
        shop(ctx, manager)
    finally:
        LLM.reply = saved_reply
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("新規生成: 入れ替えの日に LLM を1回呼ぶ", len(LLM.asked) == 1, LLM.asked)
    check("新規生成: 品揃えが新しい品名になる",
          names == sorted(["新作の短剣", "新作の胸当て", "新作の薬", "新作の軟膏"]), names)
    check("新規生成: 雛形の作り直しも売った品も残らない",
          "作り直された薬" not in names and "売った品" not in names
          and "剣" not in names, names)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("新規生成: 頼み文に店と土地と前の品名が入る",
          "テストgeneral_store" in prompt and "剣" in prompt and "30, 31, 32" in prompt,
          prompt)
    check("新規生成: 記録に残る", "new stock:" in read_log(module), read_log(module))
    check("新規生成: 控えの日が進む",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 200, state_file())
    check("新規生成: 例外を出していない", not ctx.errors, ctx.errors)
    log = read_log(module)
    check("新規生成: LLM の間は待機表示を出す", "busy on" in log, log)
    check("新規生成: 終わったら解く", "busy off" in log, log)
    check("新規生成: 解いた後は操作を受け付ける",
          getattr(app, "is_button_enabled", True) is True, app.__dict__)
    from instantale_modloader import i18n, llm as loader_llm
    check("新規生成: 日本語の頼みは名前を日本語で頼み、出力の言語の指示を足さない",
          "- item_name: 日本語で。" in prompt and "- description: 日本語で1〜2文。" in prompt
          and loader_llm.language_rule("en") not in prompt, prompt)

    # LLM の返した数が足りない回は、足りない数だけ雛形の品で埋める。画面を開いても外されない。
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬", "作り直された薬", "盾"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}, "item_3": {"name": "売った品"}})
    for entry, value in zip(facility.config["goods"], (30, 31, 32, 33)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",), tops_up=True)
    shop(ctx, manager)
    app.world.days_elapsed = 200
    saved_reply, LLM.reply = LLM.reply, {"items": LLM.reply["items"][:2]}
    try:
        shop(ctx, manager)
    finally:
        LLM.reply = saved_reply
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("足りない回: 頼んだ4品のうち2品だけ返ったら、残り2品を雛形で埋める",
          names == sorted(["新作の短剣", "新作の胸当て", "剣", "薬"]), names)
    check("足りない回: 売った品と、雛形からの余分な作り直しは残らない",
          "売った品" not in names and "作り直された薬" not in names, names)
    check("足りない回: 記録に残る", "short of 4; filling from the original lineup" in read_log(module),
          read_log(module))
    check("足りない回: 例外を出していない", not ctx.errors, ctx.errors)

    # 英語の世界: 頼みは日本語のまま、名前と説明を英語で頼み、出力の言語の指示を足す。名前は英語の上限で切る
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"), stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app)
    long_name = "Lamp Oil Pressed for the Old Salt Road Caravans"
    saved_reply, LLM.reply = LLM.reply, {"items": [
        {"item_name": long_name, "description": "A clay jar of oil.", "item_type": "utility",
         "item_sub_type": "tool", "value": 30, "item_appearance": "A clay jar.", "rarity": "common"}]}
    try:
        with i18n.override("en"):
            shop(ctx, manager)
            LLM.asked.clear()
            app.world.days_elapsed = 200
            shop(ctx, manager)
    finally:
        LLM.reply = saved_reply
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("英語: 名前と説明を英語で頼み、出力の言語の指示を1行足す",
          "- item_name: 英語で。" in prompt and "- description: 英語で1〜2文。" in prompt
          and prompt.endswith(loader_llm.language_rule("en")), prompt)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("英語: 日本語の上限（40 字）で名前を切らない", len(long_name) > 40 and long_name in names, names)

    # 表に無い言語（繁体字のプロンプトのモジュール）も英語の上限（TECH.md §5.17。前の版は日本語の 40 字で切っていた）
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"), stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app)
    saved_reply, LLM.reply = LLM.reply, {"items": [
        {"item_name": long_name, "description": "A clay jar of oil.", "item_type": "utility",
         "item_sub_type": "tool", "value": 30, "item_appearance": "A clay jar.", "rarity": "common"}]}
    try:
        with i18n.override("zh-Hant"):
            shop(ctx, manager)
            LLM.asked.clear()
            app.world.days_elapsed = 200
            shop(ctx, manager)
    finally:
        LLM.reply = saved_reply
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("表に無い言語: 日本語の上限（40 字）で名前を切らない", long_name in names, names)

    # LLM が返さなければ雛形から作り直す側に落ちる。
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    saved_reply, LLM.reply = LLM.reply, None
    app.world.days_elapsed = 200
    LLM.asked.clear()
    try:
        shop(ctx, manager)
    finally:
        LLM.reply = saved_reply
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("新規生成: 雛形の値が足りなければ順に繰り返す",
          "[30, 31, 30, 31]" in prompt, prompt)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("新規生成: LLM が返さなければ雛形の品名で作り直す",
          names == ["剣", "薬"], names)
    check("新規生成: 落ちた記録が残る", "WARN new stock" in read_log(module),
          read_log(module))

    # -- 店の種類ごとの傾向（340_shop_lineup が窓口 shop_lineup に出す）------
    from instantale_modloader import shop_lineup
    shop_lineup.reset()
    shop_lineup.provide("340_shop_lineup", object(),
                        lambda f: "ここは宿なので料理が中心。" if getattr(f, "facility_type", "") == "inn" else None)
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    facility.facility_type = "inn"
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    LLM.asked.clear()
    app.world.days_elapsed = 200
    shop(ctx, manager)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("傾向: 頼み文に窓口の一文が入る",
          "ここは宿なので料理が中心。" in prompt and "武器と防具をそれぞれ1つ以上" not in prompt, prompt)
    check("傾向: 品の種類の語彙は狭めない",
          "weapon:" in prompt and "wearable:" in prompt and "material:" in prompt, prompt)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("傾向: 返ってきた武器も棚に入れる（混入は可）", "新作の短剣" in names, names)
    check("傾向: どこから聞いたかの記録", "lineup of inn from 340_shop_lineup" in read_log(module),
          read_log(module))

    # 傾向の登録があるときも、足す文は傾向の後ろに1回だけ繋ぐ（窓口の lineup_of の返り値には入っていない）。
    shop_lineup.add_note("350_body_augmentation", object(), lambda f: "体に組み込む部品も少し並べる。")
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    facility.facility_type = "inn"
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    LLM.asked.clear()
    app.world.days_elapsed = 200
    shop(ctx, manager)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("足す文: 傾向の後ろに1回だけ入る",
          "ここは宿なので料理が中心。体に組み込む部品も少し並べる。" in prompt
          and prompt.count("体に組み込む部品も少し並べる。") == 1, prompt)
    shop_lineup.withdraw_note("350_body_augmentation")

    # 窓口が口を出さない店の種類は、ゲームと同じく武器と防具を含めさせる。
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    LLM.asked.clear()
    app.world.days_elapsed = 200
    shop(ctx, manager)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("傾向: 口を出さない種類は既定の文", "武器と防具をそれぞれ1つ以上" in prompt, prompt)

    # 傾向を決める MOD が居なくても、足す文（350_ の治療院の一文）は既定の文の後ろに繋ぐ。
    shop_lineup.reset()
    shop_lineup.add_note("350_body_augmentation", object(), lambda f: "体に組み込む部品も少し並べる。")
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    LLM.asked.clear()
    app.world.days_elapsed = 200
    shop(ctx, manager)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("足す文: 傾向の登録が無くても既定の文の後ろに入る",
          "武器と防具をそれぞれ1つ以上含める。体に組み込む部品も少し並べる。" in prompt, prompt)

    # 窓口が並べない種類を出したら（340 の MIXED_GEAR を切った宿屋）、頼みの語彙・返り・雛形の作り直しから外す。
    shop_lineup.reset()
    shop_lineup.provide("340_shop_lineup", object(), lambda f: "ここは宿。武器と防具は作らない。",
                        exclude=lambda f: ("weapon", "wearable"))
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    facility.facility_type = "inn"
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    LLM.asked.clear()
    app.world.days_elapsed = 200
    shop(ctx, manager)
    prompt = LLM.asked[0][1][0]["content"] if LLM.asked else ""
    check("並べない種類: 頼みの語彙から外す", "weapon:" not in prompt and "wearable:" not in prompt
          and "healing_item:" in prompt, prompt)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("並べない種類: 返ってきた武器は棚に入れない", "新作の短剣" not in names and "新作の薬" in names, names)
    check("並べない種類: 外した記録", "skipped '新作の短剣'" in read_log(module), read_log(module))
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"),
        stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    facility.facility_type = "inn"
    facility.config["goods"][0]["item_type"] = "weapon"
    manager = ShoppingStartManagerRemake(app, rebuilds=("薬",))
    shop(ctx, manager)
    app.world.days_elapsed = 200
    shop(ctx, manager)
    names = sorted(v.get("name") for v in owner.inventory.values())
    check("並べない種類: 雛形の武器は作り直さない", names == ["薬"], names)
    shop_lineup.reset()

    # -- 雛形に無い新しい品は残す ----------------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {"name": "薬"}})
    manager = ShoppingStartManagerRemake(app, tops_up=True, new_name="新作の短剣")
    shop(ctx, manager)
    names = [v.get("name") for v in owner.inventory.values()]
    check("新しい品: 雛形に無い品は棚に残る", "新作の短剣" in names, names)
    check("新しい品: 雛形の作り直しは外す", "作り直された薬" not in names, names)
    check("新しい品: 記録に残る", "new stock kept" in read_log(module),
          read_log(module))

    # 雛形が読めなければ、増えたぶんを全部外す（売り切れを守る側）。
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {"name": "薬"}})
    facility.config = None
    manager = ShoppingStartManagerRemake(app, tops_up=True, new_name="新作の短剣")
    shop(ctx, manager)
    check("雛形が読めない: 増えたぶんは全部外す",
          list(owner.inventory) == ["item_1"], owner.inventory)

    # -- 止めても初回の品揃えは作らせる ----------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={})
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)
    check("初回の空の店: 品揃えを作らせる", len(owner.inventory) == 3,
          owner.inventory)
    check("初回の空の店: 外した記録は出ない",
          "kept sold out" not in read_log(module), read_log(module))

    # -- 初めて開いたときに生成が落ちた店は、次に開いたときに作らせる ----
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={})
    facility.config = {"level_of_detail": 1}    # 作る前の施設には雛形の鍵が無い
    manager = ShoppingStartManagerRemake(app, refills=False)
    shop(ctx, manager)                      # 初回（控えだけ残り、品揃えはできない）
    check("生成が落ちた店: 初回は空のまま（前提）", owner.inventory == {}, owner.inventory)
    check("生成が落ちた店: 控えは残る（前提）", OWNER_ID in (state_file() or {}), state_file())
    manager.refills = True
    shop(ctx, manager)
    check("生成が落ちた店: 次に開いたときの品揃えを外さない", len(owner.inventory) == 3,
          owner.inventory)
    check("生成が落ちた店: 外した記録は出ない",
          "kept sold out" not in read_log(module), read_log(module))
    check("生成が落ちた店: 雛形ができる（前提）", bool(facility.config.get("goods")), facility.config)
    owner.inventory.clear()                 # その後に買い占めた
    shop(ctx, manager)
    check("生成が落ちた店: 雛形ができた後の買い占めは空のまま", owner.inventory == {},
          owner.inventory)

    # -- 雛形がまだ無い店の主が、売買の前から品を持っている ----------------
    # （`340_` が売買を足した鍛冶屋の主が1品持っていた。版7は作られた品揃えを全部外した）
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_325": {"name": "前から持っていた品"}})
    facility.config = {"level_of_detail": 1}    # 作る前の施設には雛形の鍵が無い
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)
    check("品を持つ主の初回: 作られた品揃えを外さない", len(owner.inventory) == 4, owner.inventory)
    check("品を持つ主の初回: 前から持っていた品も残る", "item_325" in owner.inventory, owner.inventory)
    check("品を持つ主の初回: 外した記録は出ない",
          "kept sold out" not in read_log(module), read_log(module))
    made = [key for key in owner.inventory if key != "item_325"]
    del owner.inventory[made[0]]            # 1つ買った
    shop(ctx, manager)
    check("品を持つ主の初回: 雛形ができた後は買った品を作り直させない", len(owner.inventory) == 3,
          owner.inventory)

    # -- 一度開いた店を買い占めたら空のまま ------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {"name": "薬"}})
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)                      # 初回（控えを作る）
    owner.inventory.clear()                 # 買い占めた
    shop(ctx, manager)
    check("買い占め: 品揃えは戻らない", owner.inventory == {}, owner.inventory)
    app.world.days_elapsed = 200
    shop(ctx, manager)
    check("買い占め: 入れ替えの日には作り直す（止めない）",
          len(owner.inventory) == 3, owner.inventory)

    # -- 世界が違えば混ざらない ------------------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app_a, owner_a, _ = make_world(days=100, stock={"item_1": {}},
                                   world_name="世界A")
    app_b, owner_b, _ = make_world(days=100, stock={"item_1": {}},
                                   world_name="世界B")
    shop(ctx, ShoppingStartManagerRemake(app_a))
    shop(ctx, ShoppingStartManagerRemake(app_b))
    check("控え: 世界ごとに別のファイル",
          state_file("世界A") is not None and state_file("世界B") is not None,
          os.listdir(os.path.join(STATE_DIR, "shop_restock")))

    # -- 周回の鍵（世界×主人公）------------------------------------------
    # 前の版が作った世界名だけの控えは、見つけた時点で遊んでいる主人公のものとして移す。
    reset_state()
    old_path = state_path(player_name=None)
    os.makedirs(os.path.dirname(old_path), exist_ok=True)
    with io.open(old_path, "w", encoding="utf-8") as fh:
        json.dump({OWNER_ID: {"day": 100, "facility": SHOP_ID, "count": 1,
                              "tier": None}}, fh, ensure_ascii=False)
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=129, stock={"item_1": {"name": "元の品"}})
    shop(ctx, ShoppingStartManagerRemake(app))
    check("周回: 世界名だけの控えを遊んでいる主人公へ移す",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 100
          and not os.path.exists(old_path),
          os.listdir(os.path.join(STATE_DIR, "shop_restock")))
    check("周回: 移した控えで日数を数える（未到来のまま）",
          list(owner.inventory) == ["item_1"], owner.inventory)

    # 同じ世界で作り直した主人公。日数は骨格の値に戻り、店の持ち物も空から。
    # 前の主人公の控えを読むと「一度開いた店」になり、初回の品揃えまで外してしまう。
    app2, owner2, _ = make_world(days=30, stock={})
    app2.player.name = "別の主人公"
    shop(ctx, ShoppingStartManagerRemake(app2))
    check("周回: 作り直した主人公の初めての来店は初回の扱い（品揃えを作らせる）",
          len(owner2.inventory) == 3, owner2.inventory)
    check("周回: 作り直した主人公の控えは別のファイル",
          (state_file(player_name="別の主人公") or {}).get(OWNER_ID, {}).get("day") == 30,
          os.listdir(os.path.join(STATE_DIR, "shop_restock")))
    check("周回: 前の主人公の控えはそのまま",
          (state_file() or {}).get(OWNER_ID, {}).get("day") == 100, state_file())

    # -- 主が引けない / 日数が読めない -----------------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {}})
    facility.owner = None
    shop(ctx, ShoppingStartManagerRemake(app))
    check("安全: 主が引けなければ何もしない",
          list(owner.inventory) == ["item_1"] and state_file() is None,
          owner.inventory)

    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {}})
    app.world.days_elapsed = None
    shop(ctx, ShoppingStartManagerRemake(app))
    check("安全: 日数が読めなければ何もしない",
          list(owner.inventory) == ["item_1"] and state_file() is None,
          owner.inventory)

    # -- ロード直後（location が施設 id の文字列）------------------------
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {}},
                                      location_as_id=True)
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)
    app.world.days_elapsed = 200
    shop(ctx, manager)
    check("ロード直後: 施設 id の文字列からでも主を引ける",
          len(owner.inventory) == 3 and "item_1" not in owner.inventory,
          owner.inventory)

    check("例外を握り潰していない", not ctx.errors, ctx.errors)

    # -- Clock が使えない（予約が取れない）------------------------------
    # 予約できないまま抜けると、空にした店の控えが更新されず毎回まっさらになる。
    # その場で決着を付けること。
    reset_state()
    module, ctx = fresh_mod()
    app, owner, facility = make_world(days=100, stock={"item_1": {}})
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)                      # 初回（基準）
    app.world.days_elapsed = 200
    saved_clock = sys.modules.pop("kivy.clock")
    try:
        shop(ctx, manager)
    finally:
        sys.modules["kivy.clock"] = saved_clock
    check("Clock が無くても決着を付ける",
          len(owner.inventory) == 3
          and (state_file() or {}).get(OWNER_ID, {}).get("day") == 200,
          (owner.inventory, state_file()))

    # -- 新しい品揃えを待つ間に、同じセーブを開き直した ----------------
    # 前のセーブの棚を入れ替えても、開いた先の棚は古いまま。日付だけ控えると次の入れ替えが先へ延びる。
    reset_state()
    module, ctx = fresh_mod(new_stock=True)
    app, owner, facility = make_world(
        days=100, goods=("剣", "薬"), stock={"item_1": {"name": "剣"}, "item_2": {"name": "薬"}})
    for entry, value in zip(facility.config["goods"], (30, 31)):
        entry["value"] = value
    manager = ShoppingStartManagerRemake(app)
    shop(ctx, manager)                      # 初回（基準）
    app.world.days_elapsed = 200
    again, _owner, _facility = make_world(days=200, stock={"item_1": {}})
    windows = []
    opened = app.toggle_twin_inventory_window
    app.toggle_twin_inventory_window = lambda *a, **k: windows.append(a) or opened(*a, **k)
    LLM.during = lambda: setattr(app, "world", again.world)
    try:
        shop(ctx, manager)
    finally:
        LLM.during = None
    check("**待つ間に開き直したら、売買画面を開かない**", windows == [], windows)
    check("→ 入れ替えた日を控えない", (state_file() or {}).get(OWNER_ID, {}).get("day") == 100, state_file())
    check("→ 開いた先の棚に触らず、空にする機能も止めない",
          list(_owner.inventory) == ["item_1"] and "not recorded" in read_log(module)
          and "not refilled" not in read_log(module), read_log(module))

    print("")
    if failures:
        print("失敗: {}".format(", ".join(failures)))
        return 1
    print("すべて通った")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
