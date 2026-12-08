# -*- coding: utf-8 -*-
"""129_balance_item_price をゲーム抜きで通す。

    python tools/tests/test_item_price.py

偽の app / Character / Item を差し込み、次を確認する。

  軸       … 能力値を持つ品は能力値から、持たない品は value から値が付く
  レア度   … レア度が上がるほど高い（素のゲームはここが効いていない）
  買取     … 売価は買価の SELL_RATE 倍
  鍵       … 既にある鍵だけを書き換える。買価しか無い品に売価を足さない。
             値段の鍵を持たない品には触らない
  水準     … 決めた値付けの目安から外れていないこと（回帰）
  設定     … 全体倍率・買取率・種別倍率・強化・スキル・上下限が効く
  読み取り … `Item` インスタンスでもセーブの辞書でも同じ値になる
  画面     … 売買画面を開いた時点で、古いセーブの品も付け直される
  決済     … 表示と違う額で決済されたら差を直す。成立していない取引には
             触らない。所持金は負にしない
  再適用   … 何度当て直しても値段が動かない（べき等）
  繰り返し … 設定の書き出しは同じ中身なら1回。`skip` は品ごとに1プロセス1回。ログが世代送りされたら書き直す

値段を**書く**のはローダの関所（`instantale_modloader.prices`）で、
この mod が置くのは式1枚。段の重なり方・保存の前後・地点ごとの `orig` の
前後は `tools/tests/test_prices.py` が見る。
"""
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import prices               # noqa: E402


def find_mod(suffix):
    """mod を **番号を除いた名前** で探す（番号は振り直されることがある）。"""
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if not matches:
        raise SystemExit("cannot find *{} in {}".format(suffix, MODS_DIR))
    if len(matches) > 1:
        raise SystemExit("ambiguous: {} in {}".format(matches, MODS_DIR))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return folder, os.path.join(folder, entry)


MOD_DIR, MOD = find_mod("_balance_item_price")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class Item:
    """`scripts.items.Item` の、値段に関わるところだけ。"""

    def __init__(self, name, item_type, attributes, value, rarity,
                 skill=None, upgrade_level=0):
        self.name = name
        self.item_type = item_type
        self.attributes = dict(attributes)
        self.value = value
        self.rarity = rarity
        self.skill = skill
        self.upgrade_level = upgrade_level


class InventoryItem:
    """所持品グリッドの1マス（説明欄はここから `item_instance` を引く）。"""

    def __init__(self, item_instance):
        self.item_instance = item_instance


class Character:
    def __init__(self, name, inventory=None, gold=0):
        self.name = name
        self.inventory = dict(inventory or {})
        self.gold = gold


class InstantaleApp:
    def __init__(self, player):
        self.player = player


class FakeCtx:
    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.mod_dir = MOD_DIR
        self.mod_name = os.path.basename(MOD_DIR)
        self.generation = None
        self.hooks = {}
        self.errors = []
        self.logs = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    # ログは本物の `ctx.logger` をそのまま借りる。
    # ここを自前で書くと、
    # 検査だけが別のログ処理を通ることになる（`write_json` と同じ理由）。
    _mod = None

    def logger(self, name, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def write_json(self, path, data, *, indent=1):
        return ml.write_json(path, data, indent=indent, report=self.log_exc)

    def write_text(self, path, text):
        return ml.write_text(path, text, report=self.log_exc)

    def read_json(self, path, default=None):
        return ml.read_json(path, default, report=self.log_exc)

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


def _module_constant(path, name):
    """他の mod のモジュール直下の定数を、読み込まずに取る（AST だけ見る）。

    相手を import すると、その mod が引いている物まで全部要る。
    ここで要るのは名前1つなので、構文木から拾う。
    """
    import ast
    if not os.path.isfile(path):
        return None
    tree = ast.parse(io.open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    try:
                        return ast.literal_eval(node.value)
                    except Exception:
                        return None
    return None


def load_mod(path=MOD, name="balance_item_price_mod"):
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


def new_injection():
    """手で注入し直した形。ローダごと読み直されるので、`ctx.logger(span="injection")` の覚えが空に戻る。"""
    ml._LOGGER_SPANS.clear()


def fresh_mod(**settings):
    """mod を読み直して当て直す（設定は既定に戻してから上書きする）。

    値段を書くのはローダの関所なので、**関所と登録簿も毎回捨てて**から立て直す。
    残すと、前の検査で置いた式がそのまま次の検査へ効く。
    """
    sys.modules.pop("balance_item_price_mod", None)
    module = load_mod()
    for key, value in settings.items():
        if not hasattr(module, key):
            raise SystemExit("設定 {!r} がモジュールに無い".format(key))
        setattr(module, key, value)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    new_injection()
    for attr in (prices._ITEM_ATTR, prices._ITEM_GATE_ATTR):
        if hasattr(sys, attr):
            delattr(sys, attr)
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    return module, ctx


def reapply(**settings):
    """同じ注入の中で遅れて当て直す boot の形。mod は読み直すが、控え（`sys`）は残す。"""
    sys.modules.pop("balance_item_price_mod", None)
    module = load_mod()
    for key, value in settings.items():
        setattr(module, key, value)
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    return module, ctx


# ---------------------------------------------------------------- 呼び出し
def buy_price(ctx, item):
    """店の品として値付けさせて、`買価` を返す。"""
    hook = ctx.hooks["__main__:InstantaleApp.set_shop_price_for_owner"]
    hook(lambda _self, _item, *a, **k: None, None, item)
    return item.attributes.get("買価")


def sell_price(ctx, item):
    """プレイヤーの品として値付けさせて、`売価` を返す。"""
    hook = ctx.hooks["__main__:InstantaleApp.set_shop_price_for_player"]
    hook(lambda _self, _item, *a, **k: None, None, item)
    return item.attributes.get("売価")


def weapon(atk, rarity="common", value=20, detail="small_weapon", **kw):
    return Item("剣", "weapon",
                {"item_detail": detail, "攻撃力": atk, "買価": 0}, value, rarity, **kw)


def armour(defence, rarity="common", value=20, detail="body_armor"):
    return Item("鎧", "wearable",
                {"item_detail": detail, "防御力": defence, "買価": 0}, value, rarity)


def herb(heal, rarity="common", value=3, detail="plant"):
    return Item("薬草", "healing_item",
                {"item_detail": detail, "回復": heal, "疲労負荷": 10, "買価": 0},
                value, rarity)


def material(value, rarity="common", detail="magical_material", key="買価"):
    return Item("素材", "material", {"item_detail": detail, key: 0}, value, rarity)


#: ゲームの訳の表の、品の属性の鍵の分（英語。test_item_attr_keys.py と同じ綴り）。
GAME_EN = {"攻撃力": "Attack", "防御力": "Defense", "買価": "Buy Price", "売価": "Sell Price",
           "回復": "Heal", "疲労負荷": "Fatigue", "スキル": "Skill"}


def english_main():
    """英語の世界の品（鍵はゲームの訳）でも、同じ能力値・スキル・決済の読み方になる。"""
    import types
    print("[英語の世界の品]")
    saved = sys.modules.get("scripts.languages")
    sys.modules["scripts.languages"] = types.SimpleNamespace(
        language="en", tr=lambda text: GAME_EN.get(text, text))
    try:
        module, ctx = fresh_mod()
        ja_price = buy_price(ctx, weapon(96, "rare"))
        en_sword = Item("Sword", "weapon",
                        {"item_detail": "small_weapon", "Attack": 96, "Buy Price": 0}, 20, "rare")
        buy_price(ctx, en_sword)
        check("英語: Attack を値段の軸に読む（日本語の品と同じ額）",
              en_sword.attributes.get("Buy Price") == ja_price and "買価" not in en_sword.attributes,
              (en_sword.attributes, ja_price))
        ja_armour = buy_price(ctx, armour(40))
        en_armour = Item("Mail", "wearable",
                         {"item_detail": "body_armor", "Defense": 40, "Buy Price": 0}, 20, "common")
        buy_price(ctx, en_armour)
        check("英語: Defense を値段の軸に読む", en_armour.attributes.get("Buy Price") == ja_armour,
              (en_armour.attributes, ja_armour))
        ja_herb = buy_price(ctx, herb(30))
        en_herb = Item("Herb", "healing_item",
                       {"item_detail": "plant", "Heal": 30, "Fatigue": 10, "Buy Price": 0}, 3, "common")
        buy_price(ctx, en_herb)
        check("英語: Heal を値段の軸に読む", en_herb.attributes.get("Buy Price") == ja_herb,
              (en_herb.attributes, ja_herb))
        ja_skilled = Item("剣", "weapon",
                          {"item_detail": "small_weapon", "攻撃力": 96, "スキル": "火球", "買価": 0}, 20, "common")
        en_skilled = Item("Sword", "weapon",
                          {"item_detail": "small_weapon", "Attack": 96, "Skill": "Fireball", "Buy Price": 0},
                          20, "common")
        buy_price(ctx, ja_skilled)
        buy_price(ctx, en_skilled)
        check("英語: Skill を持つ品にスキル倍率が掛かる",
              en_skilled.attributes.get("Buy Price") == ja_skilled.attributes.get("買価")
              > buy_price(ctx, weapon(96)), (en_skilled.attributes, ja_skilled.attributes))

        buy_hook = ctx.hooks["__main__:InstantaleApp.buy_item"]
        shown = Item("Sword", "weapon",
                     {"item_detail": "small_weapon", "Attack": 96, "Buy Price": 0}, 20, "common")
        buy_price(ctx, shown)
        app = InstantaleApp(Character("Hero", gold=100000))

        def orig(_self, _item, *a, **k):
            app.player.gold -= 468
            return "bought"

        buy_hook(orig, app, shown)
        check("英語: 決済の突き合わせが Buy Price を読む",
              app.player.gold == 100000 - shown.attributes["Buy Price"],
              (app.player.gold, shown.attributes))
    finally:
        if saved is None:
            sys.modules.pop("scripts.languages", None)
        else:
            sys.modules["scripts.languages"] = saved


def main():
    print("== 314_balance_item_price ==")

    # -- 軸：能力値がある品は能力値から、無い品は value から ----------------
    module, ctx = fresh_mod()
    weak, strong = weapon(23, value=3), weapon(96, value=3)
    check("同じ value でも攻撃力が高いほうが高い",
          buy_price(ctx, strong) > buy_price(ctx, weak),
          (buy_price(ctx, weak), buy_price(ctx, strong)))

    low, high = material(4), material(24)
    check("能力値の無い品は value で伸びる",
          buy_price(ctx, high) > buy_price(ctx, low),
          (buy_price(ctx, low), buy_price(ctx, high)))

    # 能力値が 0 や欠落でも値段は付く（value に落ちる）。
    broken = Item("刃の折れた剣", "weapon",
                  {"item_detail": "small_weapon", "攻撃力": 0, "買価": 0},
                  20, "common")
    check("能力値が 0 なら value から付ける", buy_price(ctx, broken) > 0,
          broken.attributes)

    nameless = Item("謎の品", "weapon", {"item_detail": "small_weapon", "買価": 0},
                    None, "common")
    check("value も能力値も無ければ値段に触らない",
          nameless.attributes["買価"] == 0, nameless.attributes)

    unknown = Item("見たことのない品", "material",
                   {"item_detail": "brand_new_thing", "買価": 0}, 20, "common")
    check("表に無い細分でも値段が付く（既定の率に落ちる）",
          buy_price(ctx, unknown) > 0, unknown.attributes)

    # -- レア度 --------------------------------------------------------------
    module, ctx = fresh_mod()
    ladder = [buy_price(ctx, weapon(96, rarity=r))
              for r in ("common", "rare", "magical", "epic", "legendary", "mythic")]
    check("レア度が上がるほど高い", ladder == sorted(ladder) and len(set(ladder)) == 6,
          ladder)
    check("mythic は common の7倍（既定）",
          abs(ladder[5] / float(ladder[0]) - 7.0) < 0.05, ladder)

    # -- 買取率 --------------------------------------------------------------
    module, ctx = fresh_mod()
    shop_side = buy_price(ctx, material(24, "magical"))
    player_side = sell_price(ctx, material(24, "magical", key="売価"))
    check("売価は買価の4割（既定）",
          abs(player_side / float(shop_side) - 0.4) < 0.02,
          (shop_side, player_side))

    module, ctx = fresh_mod(SELL_RATE=0.6)
    shop_side = buy_price(ctx, material(24, "magical"))
    player_side = sell_price(ctx, material(24, "magical", key="売価"))
    check("買取率の設定が効く",
          abs(player_side / float(shop_side) - 0.6) < 0.02,
          (shop_side, player_side))

    # -- 鍵を新設しない ------------------------------------------------------
    module, ctx = fresh_mod()
    only_buy = material(24)
    buy_price(ctx, only_buy)
    check("買価しか無い品に売価を足さない", "売価" not in only_buy.attributes,
          only_buy.attributes)

    only_sell = material(24, key="売価")
    sell_price(ctx, only_sell)
    check("売価しか無い品に買価を足さない", "買価" not in only_sell.attributes,
          only_sell.attributes)

    quest_item = Item("依頼の証文", "utility", {"item_detail": "document"},
                      20, "common")
    before = dict(quest_item.attributes)
    buy_price(ctx, quest_item)
    check("値段の鍵を持たない品には触らない", quest_item.attributes == before,
          quest_item.attributes)

    # -- 水準（決めた目安からの回帰）----------------------------------------
    # 目安を外れたら、表を直したのか事故なのかをここで気付けるようにする。
    module, ctx = fresh_mod()
    targets = [
        ("短剣 common v3 atk23", buy_price(ctx, weapon(23, value=3)), 280),
        ("短剣 common v20 atk96", buy_price(ctx, weapon(96, value=20)), 2100),
        ("短剣 magical v48 atk245",
         buy_price(ctx, weapon(245, "magical", value=48)), 15500),
        ("薬草 common v3 回復8", buy_price(ctx, herb(8, value=3)), 50),
        ("薬 magical v48 回復198",
         buy_price(ctx, herb(198, "magical", value=48, detail="potion")), 3000),
        ("魔法素材 magical v24 買", buy_price(ctx, material(24, "magical")), 1200),
        ("魔法素材 magical v24 売",
         sell_price(ctx, material(24, "magical", key="売価")), 480),
        ("財宝 mythic v66 売",
         sell_price(ctx, material(66, "mythic", "treasure", key="売価")), 22000),
    ]
    for label, got, want in targets:
        check("目安の3割以内: {}（目安 {:,}）".format(label, want),
              0.7 <= got / float(want) <= 1.3, "実際 {}".format(got))

    # 素のゲームより安くなる品があってはいけない（この mod の目的は値上げ）。
    vanilla = [
        ("短剣 common v3 atk23", buy_price(ctx, weapon(23, value=3)), 72),
        ("革鎧 common v3 防20", buy_price(ctx, armour(20, value=3)), 65),
        ("薬草 common v3 回復8", buy_price(ctx, herb(8, value=3)), 14),
        ("がらくた common v3", buy_price(ctx, material(3, detail="scrap")), 14),
        ("文書 common v4", buy_price(ctx, material(4, detail="document")), 18),
        ("魔法素材 common v1", buy_price(ctx, material(1)), 3),
    ]
    for label, got, was in vanilla:
        check("素のゲームより安くならない: {}（素 {}）".format(label, was),
              got >= was, "実際 {}".format(got))

    # -- 設定 ---------------------------------------------------------------
    module, ctx = fresh_mod()
    plain = buy_price(ctx, weapon(96))
    module, ctx = fresh_mod(PRICE_SCALE=2.0)
    check("全体倍率が効く", abs(buy_price(ctx, weapon(96)) / float(plain) - 2.0) < 0.02,
          buy_price(ctx, weapon(96)))

    # 倍率を**既定の半分**にする。`0.5` と直に書くと、既定が 1.0 でなくなった
    # 途端に「半分になったか」ではなく「既定がいくつか」を測る検査になる。
    module, ctx = fresh_mod()
    plain_armour = buy_price(ctx, armour(96))
    module, ctx = fresh_mod(MULT_WEAPON=module.MULT_WEAPON / 2.0)
    scaled = buy_price(ctx, weapon(96))
    same = buy_price(ctx, armour(96))
    check("種別の倍率は、その種別にだけ効く",
          abs(scaled / float(plain) - 0.5) < 0.02 and same == plain_armour,
          (scaled, plain, same, plain_armour))

    module, ctx = fresh_mod()
    check("強化した装備は高い",
          buy_price(ctx, weapon(96, upgrade_level=3)) > buy_price(ctx, weapon(96)),
          buy_price(ctx, weapon(96, upgrade_level=3)))
    check("スキル付きは高い",
          buy_price(ctx, weapon(96, skill="斬撃")) > buy_price(ctx, weapon(96)),
          buy_price(ctx, weapon(96, skill="斬撃")))

    module, ctx = fresh_mod(MIN_PRICE=50, MAX_PRICE=100)
    check("下限が効く", buy_price(ctx, material(1)) >= 50, buy_price(ctx, material(1)))
    check("上限が効く", buy_price(ctx, weapon(500, "mythic")) <= 100,
          buy_price(ctx, weapon(500, "mythic")))

    # -- 読み取り（インスタンスとセーブの辞書）------------------------------
    module, ctx = fresh_mod()
    instance = weapon(96, "magical", value=20)
    as_dict = {"name": "剣", "item_type": "weapon", "value": 20, "rarity": "magical",
               "skill": None, "upgrade_level": 0,
               "attributes": {"item_detail": "small_weapon", "攻撃力": 96, "買価": 0}}
    hook = ctx.hooks["__main__:InstantaleApp.set_shop_price_for_owner"]
    hook(lambda _self, _item, *a, **k: None, None, as_dict)
    check("セーブの辞書でもインスタンスでも同じ値段",
          buy_price(ctx, instance) == as_dict["attributes"]["買価"],
          (instance.attributes, as_dict["attributes"]))

    # -- 画面（古いセーブの品を開いたとき）----------------------------------
    module, ctx = fresh_mod()
    old = weapon(96, "mythic")
    old.attributes["買価"] = 468              # 素のゲームが付けた値段
    shop = Character("店主", {"item_1": old})
    player = Character("勇者", {})
    window = ctx.hooks["__main__:InstantaleApp.toggle_twin_inventory_window"]
    window(lambda *a, **k: "opened", InstantaleApp(player), shop, player, "店", "shop")
    check("売買画面を開くと、古い品も付け直される",
          old.attributes["買価"] > 468, old.attributes)

    detail = ctx.hooks["scripts.hud.new_hud:ItemDetailBox.update_content"]
    hovered = weapon(96, "mythic")
    hovered.attributes["買価"] = 468
    detail(lambda _self, _item, *a, **k: None, None, InventoryItem(hovered))
    check("説明欄に出した品も付け直される", hovered.attributes["買価"] > 468,
          hovered.attributes)

    # 画面の2箇所を包むのは関所なので、切っても包み自体は在る。
    # 見るのは**額が動かないこと**（`declare_base(on_sight=False)` が効くこと）。
    module, ctx = fresh_mod(REPRICE_ON_SIGHT=False)
    window = ctx.hooks["__main__:InstantaleApp.toggle_twin_inventory_window"]
    untouched = weapon(96, "mythic")
    untouched.attributes["買価"] = 468
    shop = Character("店主", {"1": untouched})
    player = Character("主人公", {}, gold=9999)
    window(lambda *a, **k: "opened", InstantaleApp(player), shop, player, "店", "shop")
    check("切れば画面では付け直さない", untouched.attributes["買価"] == 468,
          untouched.attributes)

    priced = buy_price(ctx, weapon(96, "mythic"))
    check("切ってもゲームが書く地点では付け直す", priced > 468, priced)

    # -- 決済 ---------------------------------------------------------------
    module, ctx = fresh_mod()
    buy_hook = ctx.hooks["__main__:InstantaleApp.buy_item"]
    sell_hook = ctx.hooks["__main__:InstantaleApp.sell_item"]

    def game_buy(app, item, paid):
        """ゲーム側の決済（表示と違う額を引く版）。"""
        def orig(_self, _item, *a, **k):
            app.player.gold -= paid
            return "bought"
        return buy_hook(orig, app, item)

    def game_sell(app, item, paid):
        def orig(_self, _item, *a, **k):
            app.player.gold += paid
            return "sold"
        return sell_hook(orig, app, item)

    shown = weapon(96)
    app = InstantaleApp(Character("勇者", gold=100000))
    buy_price(ctx, shown)
    game_buy(app, shown, paid=468)            # 素の値段で決済してしまった
    check("買値のずれを直す（表示どおり払う）",
          app.player.gold == 100000 - shown.attributes["買価"],
          (app.player.gold, shown.attributes["買価"]))

    shown = material(24, "mythic", key="売価")
    app = InstantaleApp(Character("勇者", gold=0))
    sell_price(ctx, shown)
    game_sell(app, shown, paid=20)
    check("売値のずれを直す（表示どおり受け取る）",
          app.player.gold == shown.attributes["売価"],
          (app.player.gold, shown.attributes["売価"]))

    shown = weapon(96)
    app = InstantaleApp(Character("勇者", gold=100000))
    buy_price(ctx, shown)
    game_buy(app, shown, paid=shown.attributes["買価"])
    check("表示どおりに決済されていれば何もしない",
          app.player.gold == 100000 - shown.attributes["買価"], app.player.gold)

    shown = weapon(96)
    app = InstantaleApp(Character("勇者", gold=50))
    buy_price(ctx, shown)
    game_buy(app, shown, paid=0)              # 買えなかった（所持金が動かない）
    check("成立していない取引には触らない", app.player.gold == 50, app.player.gold)

    shown = weapon(245, "mythic")
    app = InstantaleApp(Character("勇者", gold=100))
    buy_price(ctx, shown)
    game_buy(app, shown, paid=50)             # 素の値段なら買えてしまう高額品
    check("所持金は負にしない", app.player.gold == 0, app.player.gold)

    # 別の取引が orig の最中に割り込んでも（別スレッドの取引が重なった形）、
    # それぞれ自分の取引前の所持金で測る。
    outer_item, inner_item = weapon(96), weapon(96)
    outer_app = InstantaleApp(Character("勇者", gold=100000))
    inner_app = InstantaleApp(Character("仲間", gold=50000))
    buy_price(ctx, outer_item)
    buy_price(ctx, inner_item)

    def overlapped(_self, _item, *a, **k):
        outer_app.player.gold -= 468
        game_buy(inner_app, inner_item, paid=468)
        return "bought"

    buy_hook(overlapped, outer_app, outer_item)
    check("取引が重なっても、それぞれ自分の取引前の所持金で直す",
          outer_app.player.gold == 100000 - outer_item.attributes["買価"]
          and inner_app.player.gold == 50000 - inner_item.attributes["買価"],
          (outer_app.player.gold, inner_app.player.gold, outer_item.attributes["買価"]))

    # 売買の地点は関所も包む（持ち主が替わった品を組み直す。VERIFICATION.md §3.121）ので、
    # 残っていてよいのは関所の包みだけ。
    module, ctx = fresh_mod(RECONCILE_GOLD=False)
    left = {target: getattr(ctx.hooks.get(target), "__module__", None)
            for target in ("__main__:InstantaleApp.buy_item", "__main__:InstantaleApp.sell_item")}
    check("切れば決済の経路は当たらない",
          all(owner in (None, "instantale_modloader.prices") for owner in left.values()), left)

    # -- べき等 -------------------------------------------------------------
    module, ctx = fresh_mod()
    item = weapon(96, "magical")
    first = buy_price(ctx, item)
    for _ in range(5):
        buy_price(ctx, item)
    check("何度通しても値段が動かない", item.attributes["買価"] == first,
          (first, item.attributes["買価"]))

    module, ctx = fresh_mod()
    again = buy_price(ctx, weapon(96, "magical"))
    check("当て直しても同じ値段", again == first, (first, again))

    # -- 繰り返し（版3）------------------------------------------------------
    # 設定の書き出しは同じ注入・同じ中身なら1回。値段が読めない品の `skip` は品ごとに注入の間に1回。
    log_path = os.path.join(OUT_DIR, "item_price.log")
    start = os.path.getsize(log_path) if os.path.isfile(log_path) else 0

    def new_lines():
        with io.open(log_path, encoding="utf-8") as fh:
            fh.seek(start)
            return fh.read().splitlines()

    module, ctx = fresh_mod()
    reapply()                                  # 遅れて当て直す boot（控えはそのまま）
    installed = [line for line in new_lines() if line.startswith("---- installed")]
    check("繰り返し: 同じ注入・同じ中身の設定は1回だけ書く", len(installed) == 1, installed)

    for _ in range(3):
        buy_price(ctx, Item("謎の品", "weapon", {"item_detail": "small_weapon", "買価": 0},
                            None, "common"))
    skips = [line for line in new_lines() if line.startswith("skip ")]
    store = getattr(sys, module.STORE_ATTR)
    check("繰り返し: 同じ品の skip は1行だけ", len(skips) == 1, skips)
    check("繰り返し: skip の数は毎回数える", store["skipped"] == 3, store["skipped"])
    buy_price(ctx, Item("別の謎の品", "weapon", {"item_detail": "small_weapon", "買価": 0},
                        None, "common"))
    skips = [line for line in new_lines() if line.startswith("skip ")]
    check("繰り返し: 別の品の skip は書く", len(skips) == 2, skips)

    reapply(PRICE_SCALE=2.0)
    installed = [line for line in new_lines() if line.startswith("---- installed")]
    check("繰り返し: 中身が変われば書く",
          len(installed) == 2 and "scale=2" in installed[-1], installed)

    # 注入し直した形（世代送りは注入のときに起きる）。新しいログに設定と skip を書き直す。
    os.replace(log_path, log_path + ".1")
    start = 0
    new_injection()
    reapply(PRICE_SCALE=2.0)
    buy_price(ctx, Item("謎の品", "weapon", {"item_detail": "small_weapon", "買価": 0},
                              None, "common"))
    lines = new_lines()
    check("繰り返し: 世代送りされたら新しいログに設定を書く",
          sum(1 for line in lines if line.startswith("---- installed")) == 1, lines)
    check("繰り返し: 世代送りされたら新しいログに skip を書く",
          sum(1 for line in lines if line.startswith("skip ")) == 1, lines)
    os.remove(log_path + ".1")

    # 付け直しの記録は LOG_LIMIT 行で打ち切り、打ち切りの1行を1回だけ書く（skip の行も枠を使う）。
    start = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
    module, ctx = fresh_mod(LOG_LIMIT=2)
    for index in range(4):
        buy_price(ctx, Item("謎の品{}".format(index), "weapon",
                            {"item_detail": "small_weapon", "買価": 0}, None, "common"))
    lines = new_lines()
    check("上限: skip は LOG_LIMIT 行まで",
          sum(1 for line in lines if line.startswith("skip ")) == 2, lines)
    check("上限: 打ち切りの1行は1回だけ",
          sum(1 for line in lines if "以降は件数だけ数える" in line) == 1, lines)
    check("上限: 数は打ち切りの後も数える", getattr(sys, module.STORE_ATTR)["skipped"] == 4,
          getattr(sys, module.STORE_ATTR)["skipped"])

    english_main()

    module, ctx = fresh_mod()
    check("例外を握り潰していない", not ctx.errors, ctx.errors)

    print("")
    if failures:
        print("失敗: {}".format(", ".join(failures)))
        return 1
    print("すべて通った")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
