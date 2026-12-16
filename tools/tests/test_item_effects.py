# -*- coding: utf-8 -*-
"""134_balance_item_effects をゲーム抜きで通す。

    python tools/tests/test_item_effects.py

偽の app / Character / Item を差し込み、次を確認する。

  作り直し … 細分ごとに正しい鍵が書かれ、`疲労負荷` は 0 で残り、並びは
             item_detail → 効果 → 疲労負荷 → 値段。同じ辞書が中で組み直される
  量       … スタミナは価値段階・レア度・飲み物の割合 × ±10%（生成時に確定）。
             HP は最大 HP の割合（(20 + 価値段階 × 0.3)% × レア度 × ±10%）で品に書かれ、
             使う人の最大 HP から量に直る。ポーションはその 1/4
  薬草     … 増減は生成時に書かれ、向きと大きさが設定どおりの幅に入る。
             2度目の作り直しで引き直さない（べき等）
  触らない … 巻物・細分の無い品・武器には触らない
  使う     … 本体は `usable=True` と `回復` 0 で1回呼ばれ、戻した後に効果が乗る。
             上限で切る・HP は 1 を下回らない・状態異常が消える・文が差し替わる。
             版2 までの品（`回復` が数）は数のまま効く
  拒否     … 本体が消費しなかった（持ち物が減らない）ら効果を乗せない
  説明欄   … 描く間だけ `疲労負荷` が消え、描いた後に並びごと戻る
  文言     … 英語のときは英語の鍵と文
"""
import importlib.util
import io
import json
import os
import random
import sys
import threading
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def find_mod(suffix):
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


MOD_DIR, MOD = find_mod("_balance_item_effects")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def pct_of(text):
    """`"25%"` → 25.0。割合でなければ None。"""
    if isinstance(text, str) and text.endswith("%"):
        return float(text[:-1])
    return None


# ---------------------------------------------------------------- 偽ゲーム
class Character(object):
    def __init__(self, name, hp=100, max_hp=120, stamina=5, cap=10, items=3):
        self.name = name
        self.current_hp = hp
        self.max_hp = max_hp
        self.physical_integrity = stamina
        self.max_physical_integrity = cap
        self.status = {}
        self.inventory = {str(i): object() for i in range(items)}


class Item(object):
    def __init__(self, name, detail, value=3, rarity="common", heal=9, burden=10,
                 item_type="healing_item", obtainer=None, price=("買価", 50)):
        self.id = "7"
        self.name = name
        self.item_type = item_type
        self.value = value
        self.rarity = rarity
        self.attributes = {"item_detail": detail}
        if heal is not None:
            self.attributes["回復"] = heal
        if burden is not None:
            self.attributes["疲労負荷"] = burden
        if price is not None:
            self.attributes[price[0]] = price[1]
        self.obtainer = obtainer


class App(object):
    def __init__(self, player):
        self.player = player
        self.texts = []
        self.ui_updates = 0

    def add_text(self, context):
        self.texts.append(context)

    def update_ui(self, *args):
        self.ui_updates += 1


class Manager(object):
    def __init__(self, app):
        self.app = app


class FakeUI(object):
    def __init__(self, app):
        self.app = app

    def find_app(self):
        return self.app

    PLAYER_ID = "player"

    def game_day(self, app):
        return getattr(getattr(app, "world", None), "days_elapsed", None)

    def character_name(self, app, character_id):
        from instantale_modloader import ui as real_ui
        return real_ui.character_name(app, character_id)

    def scheduler(self, ctx, tag="mod"):
        def schedule(fn, delay=0.0):
            fn()
        return schedule

    def refresh_status(self, app, later=False):
        """本物（ローダの `ui.refresh_status`）と同じく `update_ui` を呼ぶ。ゲームの外ではその場で。"""
        app.update_ui()
        return True


class FakeCtx(object):
    _seq = 0

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.state_dir = os.path.join(out_dir, "item_effects_state")
        # 世代は apply() ごとに違う（本物の `ctx.generation`）。ローダの窓口の包みは世代ごとに1枚なので
        # （`text_filters.install`）、ここが同じ値だと作り直した ctx に包みが渡らない。
        FakeCtx._seq += 1
        self.generation = FakeCtx._seq
        self.hooks = {}
        self.errors = []
        self.logs = []

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        try:
            with io.open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return default

    def write_json(self, path, data, **_kw):
        with io.open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        return True

    def superseded(self):
        return False

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    _mod = "134_balance_item_effects"
    # 本物の `ctx.mod_name` と同じく mod のフォルダ名（窓口に名乗る持ち主）
    mod_name = _mod

    def logger(self, name, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def resolve(self, target):
        raise LookupError(target)

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


def load_mod(name="item_effects_mod"):
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(
        name, MOD, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


#: ゲームの訳の表の、品の属性の鍵の分（英語。test_item_attr_keys.py と同じ綴り）。
GAME_EN = {"攻撃力": "Attack", "防御力": "Defense", "買価": "Buy Price", "売価": "Sell Price",
           "回復": "Heal", "疲労負荷": "Fatigue", "スキル": "Skill"}


def fresh_mod(app, lang="ja", table=None):
    if hasattr(sys, "_instantale_item_effects_store"):
        delattr(sys, "_instantale_item_effects_store")
    # 窓口の登録と包みの印を素へ戻す（生成の入口・画面・説明欄はローダの窓口 `items` / `twin_windows` の包みを通して確かめる）
    from instantale_modloader import gates, items, twin_windows
    gates.reset_all()
    items.reset()
    twin_windows.reset()
    if table is None:
        sys.modules["scripts.languages"] = types.SimpleNamespace(language=lang)
    else:
        # 偽のゲームの訳（`i18n.game` が引く `tr`）
        sys.modules["scripts.languages"] = types.SimpleNamespace(
            language=lang, tr=lambda text: table.get(text, text))
    module = load_mod()
    module.ui = FakeUI(app)
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    hook = ctx.hooks["__main__:InstantaleApp.add_text"]
    app.add_text = lambda context: hook(App.add_text, app, context)
    return module, ctx


def consume_via(ctx, manager, item, usable=True, consume=True, save=None):
    """本体の代わり。`回復` と `疲労負荷` を読んで動き、品を減らし、文を出す。"""
    calls = []

    def fake(self, item_instance, usable_flag):
        attrs = item_instance.attributes
        calls.append((usable_flag, attrs.get("回復"), attrs.get("疲労負荷")))
        owner = item_instance.obtainer
        if not usable_flag:
            self.app.add_text("駄目だ...体がもたない。")
            return None
        owner.current_hp += attrs.get("回復", 0)
        owner.physical_integrity -= attrs.get("疲労負荷", 0)
        if consume:
            mine = [key for key, one in owner.inventory.items() if one is item_instance]
            owner.inventory.pop(mine[0] if mine else next(iter(owner.inventory)))
        if save:
            save()
        self.app.add_text("{}を消費した。HPを{}だけ回復した。".format(
            item_instance.name, attrs.get("回復", 0)))
        return None

    hook = ctx.hooks["__main__:ItemConsumeManager.consume_item"]
    result = hook(fake, manager, item, usable)
    return result, calls


# ---------------------------------------------------------------- 作り直し
print("[作り直し]")
player = Character("エリス", items=40)
app = App(player)
module, ctx = fresh_mod(app)

food = Item("干し肉", "food", value=70, heal=349, obtainer=player, price=("売価", 1044))
attrs = food.attributes
check("food reworked",
      module.kind_of(food) == "stamina" and module.rework(food, "t", rng=random.Random(1)))
check("same dict object", food.attributes is attrs)
check("food keys in order",
      list(food.attributes) == ["item_detail", "スタミナ回復", "疲労負荷", "売価"],
      list(food.attributes))
check("food burden is 0", food.attributes["疲労負荷"] == 0)
check("food lost 回復", "回復" not in food.attributes)
# (3 + 70*0.35) * 0.8 = 22.0 → ±10% で 20〜24
check("food stamina 70 common = 22 +-10% (20..24)",
      20 <= food.attributes["スタミナ回復"] <= 24, food.attributes["スタミナ回復"])
check("marked as reworked", module.is_reworked(food.attributes))
check("second rework is a no-op", module.rework(food, "t") is False)
lows = highs = 0
for i in range(300):
    f = Item("肉{}".format(i), "food", value=70, obtainer=player)
    module.rework(f, "t", rng=random.Random(500 + i))
    got = f.attributes["スタミナ回復"]
    if not (20 <= got <= 24):
        check("stamina variance stays within +-10%", False, got)
        break
    lows += got < 22
    highs += got > 22
else:
    check("stamina variance stays within +-10%", True)
check("stamina variance actually spreads", lows > 20 and highs > 20, (lows, highs))

drink = Item("水", "drink", value=3, obtainer=player)
module.rework(drink, "t", rng=random.Random(2))
# (3 + 1.05) * 0.8 * 0.7 = 2.27 → 2
check("drink 3 common = 2", drink.attributes["スタミナ回復"] == 2, drink.attributes)
rare_food = Item("上等な肉", "food", value=20, rarity="magical", obtainer=player)
module.rework(rare_food, "t", rng=random.Random(2))
# (3 + 7) * 1.0 = 10 → 9〜11
check("food 20 magical = 10 +-10% (9..11)",
      9 <= rare_food.attributes["スタミナ回復"] <= 11, rare_food.attributes)
mythic_food = Item("竜の肉", "food", value=70, rarity="mythic", obtainer=player)
module.rework(mythic_food, "t", rng=random.Random(2))
# 27.5 * 1.5 = 41.25 → 37〜45
check("food 70 mythic = 41 +-10% (37..45)",
      37 <= mythic_food.attributes["スタミナ回復"] <= 45, mythic_food.attributes)

# ---------------------------------------------------------------- HP は割合
print("[HP は割合]")
medicine = Item("煎じ薬", "medicine", value=75, heal=435, burden=10, obtainer=player,
                rarity="rare")
module.rework(medicine, "t", rng=random.Random(3))
check("medicine keeps 回復 in place",
      list(medicine.attributes) == ["item_detail", "回復", "疲労負荷", "買価"],
      medicine.attributes)
med_pct = pct_of(medicine.attributes["回復"])
# (20 + 75*0.3) * 0.9 = 38.25 → 34.4〜42.1
check("medicine rare: written as a percent within (34.4..42.1)",
      med_pct is not None and 34.4 <= med_pct <= 42.1, medicine.attributes)
lows = highs = 0
for i in range(300):
    m = Item("薬{}".format(i), "medicine", value=70, obtainer=player, rarity="magical")
    module.rework(m, "t", rng=random.Random(100 + i))
    got = pct_of(m.attributes["回復"])
    # (20 + 21) * 1.0 = 41 → 36.9〜45.1
    if got is None or not (36.9 <= got <= 45.1):
        check("hp variance stays within +-10%", False, m.attributes)
        break
    lows += got < 41
    highs += got > 41
else:
    check("hp variance stays within +-10%", True)
check("hp variance actually spreads", lows > 20 and highs > 20, (lows, highs))
for rarity, lo, hi in (("common", 14.8, 18.2), ("epic", 20.4, 24.9),
                       ("legendary", 23.2, 28.3), ("mythic", 27.8, 34.0)):
    m = Item("薬", "medicine", value=3, obtainer=player, rarity=rarity)
    module.rework(m, "t", rng=random.Random(5))
    got = pct_of(m.attributes["回復"])
    check("medicine value 3 rarity " + rarity, got is not None and lo <= got <= hi,
          m.attributes)

consumable_med = Item("軟膏", "medicine", value=18, heal=None, burden=None,
                      item_type="consumable", obtainer=player)
module.rework(consumable_med, "t", rng=random.Random(4))
got = pct_of(consumable_med.attributes.get("回復"))
# (20 + 5.4) * 0.8 = 20.32 → 18.3〜22.4
check("consumable medicine without 回復 still gets a percent (18.3..22.4)",
      got is not None and 18.3 <= got <= 22.4, consumable_med.attributes)

potion = Item("薬瓶", "potion", value=72, heal=408, burden=11, obtainer=player,
              rarity="magical")
module.rework(potion, "t", rng=random.Random(6))
check("potion keys",
      [key for key in potion.attributes if key not in module.buffs.keys()]
      == ["item_detail", "回復", "状態異常", "疲労負荷", "買価"]
      and list(potion.attributes)[3] in module.buffs.keys()
      and potion.attributes["状態異常"] == "解除", potion.attributes)
got = pct_of(potion.attributes["回復"])
# (20 + 21.6) * 1.0 / 4 = 10.4 → 9.4〜11.4
check("potion heals a quarter of medicine (9.4..11.4%)",
      got is not None and 9.4 <= got <= 11.4, potion.attributes)
check("percent text has at most one decimal",
      all(len(s.split(".")[1]) <= 2 for s in
          [potion.attributes["回復"], medicine.attributes["回復"]] if "." in s))

# 割合 → 量（使う人の最大 HP が底）
big = Character("巨人", hp=100, max_hp=2000)
small = Character("小人", hp=10, max_hp=50)
pct_item = Item("薬", "medicine", value=3, obtainer=None)
pct_item.attributes.clear()
pct_item.attributes.update({"item_detail": "medicine", "回復": "25%", "疲労負荷": 0})
check("percent scales with max_hp", module.effect_of(pct_item, big) == (500, 0, False)
      and module.effect_of(pct_item, small) == (12, 0, False),
      (module.effect_of(pct_item, big), module.effect_of(pct_item, small)))
check("percent without an owner counts as 0", module.effect_of(pct_item) == (0, 0, False))
no_max = types.SimpleNamespace(current_hp=200)
check("falls back to current_hp when max_hp is missing",
      module.effect_of(pct_item, no_max) == (50, 0, False))
old_item = Item("古い薬", "medicine", value=3, obtainer=None)
old_item.attributes.clear()
old_item.attributes.update({"item_detail": "medicine", "回復": 435, "疲労負荷": 0})
check("numeric 回復 (version 2 items) still counts as an amount",
      module.effect_of(old_item, small) == (435, 0, False))

# ---------------------------------------------------------------- 薬草
print("[薬草]")
rng = random.Random(7)
ups = downs = 0
for i in range(200):
    herb = Item("薬草{}".format(i), "plant", value=70, heal=349, obtainer=player)
    module.rework(herb, "t", rng=rng)
    hp_text = herb.attributes["HP増減"]
    st = herb.attributes["スタミナ増減"]
    hp = float(hp_text.rstrip("%"))
    # common: HP の底 41 * 0.8 = 32.8% → ±16.4〜32.8。スタミナの底 22 → ±11〜22
    if not (hp_text[0] in "+-" and 16.3 <= abs(hp) <= 32.9 and 11 <= abs(st) <= 22):
        check("herb magnitude in range", False, herb.attributes)
        break
    ups += hp > 0
    downs += hp < 0
else:
    check("herb magnitude in range", True)
check("herb sign follows HERB_GOOD_CHANCE (0.7)", 110 <= ups <= 170, (ups, downs))
herb = Item("きのこ", "mushroom", value=10, heal=30, obtainer=player)
module.rework(herb, "t", rng=random.Random(1))
first = dict(herb.attributes)
module.rework(herb, "t", rng=random.Random(2))
check("herb roll is not redone", herb.attributes == first, (first, herb.attributes))
check("herb keys in order",
      list(herb.attributes) == ["item_detail", "HP増減", "スタミナ増減", "疲労負荷", "買価"],
      list(herb.attributes))

# ---------------------------------------------------------------- 乱数
print("[乱数]")
# 生成のフックは rng を渡さない。ゲームと共有の `random` を1つも進めず、MOD 専用の RNG から引く。
generated = ctx.hooks["__main__:InstantaleApp.generate_item_from_item_data"]
random.seed(99)
shared_before = random.getstate()
own_before = module.healing.RNG.getstate()
for detail in ("food", "medicine", "potion", "plant"):
    made = generated(lambda self, *a, **k: Item("生成品", detail, value=40, obtainer=player), app)
    if not module.is_reworked(made.attributes):
        check("generated {} reworked".format(detail), False, made.attributes)
check("generation leaves the shared random untouched", random.getstate() == shared_before)
check("generation draws from the MOD's own RNG", module.healing.RNG.getstate() != own_before)

# 触らない
print("[触らない]")
scroll = Item("巻物", "scroll", item_type="consumable", obtainer=player)
check("scroll untouched", module.rework(scroll, "t") is False
      and scroll.attributes.get("疲労負荷") == 10)
ready = Item("薬草", None, heal=30, burden=None, item_type="consumable", obtainer=player)
ready.attributes.pop("item_detail")
check("ready-made herb (no item_detail) untouched", module.rework(ready, "t") is False)
weapon = Item("短剣", "small_weapon", item_type="weapon", obtainer=player)
check("weapon untouched", module.rework(weapon, "t") is False)

# ---------------------------------------------------------------- 使う
print("[使う]")
manager = Manager(app)
player.physical_integrity = 5
player.current_hp = 100
n_before = len(player.inventory)
result, calls = consume_via(ctx, manager, food)
check("original called once, usable forced True, 回復 0, 疲労負荷 0",
      calls == [(True, 0, 0)], calls)
check("回復 not left behind on food", "回復" not in food.attributes, food.attributes)
check("stamina capped at max (5 + 22 -> 10)", player.physical_integrity == 10,
      player.physical_integrity)
check("hp untouched by food", player.current_hp == 100, player.current_hp)
check("item consumed by the game", len(player.inventory) == n_before - 1)
check("text replaced", app.texts[-1] == "干し肉を消費した。スタミナが5回復した。",
      app.texts[-1])
check("ui refreshed", app.ui_updates == 1, app.ui_updates)

player.current_hp = 100
consume_via(ctx, manager, medicine)
check("medicine heals to max (100 + 38% of 120 -> 120)", player.current_hp == 120,
      player.current_hp)
check("medicine keeps its percent after use", pct_of(medicine.attributes["回復"]) == med_pct)
check("medicine text", app.texts[-1] == "煎じ薬を消費した。HPが20回復した。",
      app.texts[-1])
check("game never saw the percent string", calls[-1][1] == 0)

player.current_hp = 10
player.max_hp = 1000
expected = int(round(1000 * med_pct / 100.0))
consume_via(ctx, manager, medicine)
check("medicine heals its percent of max_hp", player.current_hp == 10 + expected,
      (player.current_hp, expected))
check("medicine text carries the amount",
      app.texts[-1] == "煎じ薬を消費した。HPが{}回復した。".format(expected), app.texts[-1])
player.max_hp = 120

player.current_hp = 200          # 上限を超えている（GAME.md §2.19 の観測）
consume_via(ctx, manager, medicine)
check("hp above max is not reduced", player.current_hp == 200, player.current_hp)
check("nothing-happened text", app.texts[-1] == "煎じ薬を消費した。何も起きなかった。",
      app.texts[-1])

player.current_hp = 10
player.status = {"泥濘の拘束": {"description": "…", "duration": 3}}
potion_heal = int(round(120 * pct_of(potion.attributes["回復"]) / 100.0))
consume_via(ctx, manager, potion)
check("potion heals its percent and clears status",
      player.current_hp == 10 + potion_heal and player.status == {},
      (player.current_hp, potion_heal, player.status))
check("potion text",
      app.texts[-1] == "薬瓶を消費した。HPが{}回復した。状態異常が消えた。".format(potion_heal),
      app.texts[-1])

# バフと状態異常が同じ入れ物に並ぶとき。既定は悪いものだけを消す
from instantale_modloader import battle_effects  # noqa: E402


def mixed():
    return {"敏捷強化": {"status_name": "敏捷強化", "description": "与えるダメージが増加", "duration": 2},
            "凍傷": {"description": "体の芯まで凍りつき、動きと魔力が徐々に削がれていく。", "duration": 4},
            "薬効の循環": {"description": "毎ターン少しずつ体力が回復する。", "duration": 3},
            "敏捷低下": {"status_name": "敏捷低下", "description": "与えるダメージが減少", "duration": 2}}


check("clearing buffs is off by default", module.POTION_CLEARS_BUFFS is False)
player.status = mixed()
held = player.status
for name in ("敏捷強化", "薬効の循環"):
    battle_effects.mark_boon(app, player, name)
consume_via(ctx, manager, potion)
check("potion keeps buffs, removes ailments",
      list(player.status) == ["敏捷強化", "薬効の循環"] and player.status is held, player.status)
check("potion text says the ailments went", "状態異常が消えた。" in app.texts[-1], app.texts[-1])
player.current_hp = 120
consume_via(ctx, manager, potion)
check("potion with only buffs left clears nothing",
      len(player.status) == 2 and "状態異常が消えた。" not in app.texts[-1],
      (player.status, app.texts[-1]))
module.POTION_CLEARS_BUFFS = True
player.status = mixed()
consume_via(ctx, manager, potion)
check("setting on: potion removes buffs too", player.status == {}, player.status)
module.POTION_CLEARS_BUFFS = False
player.status = {}
battle_effects.mark_boon(app, player, "敏捷強化", False)
player.status = mixed()
consume_via(ctx, manager, potion)
check("the name does not decide: without a record even 敏捷強化 goes", player.status == {}, player.status)

bad = Item("毒きのこ", "mushroom", value=10, heal=30, obtainer=player)
bad.attributes.clear()
bad.attributes.update({"item_detail": "mushroom", "HP増減": "-90%", "スタミナ増減": -3,
                       "疲労負荷": 0, "買価": 10})
player.current_hp = 40
player.physical_integrity = 2
consume_via(ctx, manager, bad)
check("bad herb: hp floors at 1, stamina floors at 0",
      player.current_hp == 1 and player.physical_integrity == 0,
      (player.current_hp, player.physical_integrity))
check("bad herb text", app.texts[-1] == "毒きのこを消費した。スタミナが2減った。HPが39減った。",
      app.texts[-1])

# 古いセーブの品（作り直す前）を直接使う
old = Item("古いパン", "food", value=3, heal=9, burden=10, obtainer=player)
player.physical_integrity = 0
consume_via(ctx, manager, old)
check("old item reworked on use", "スタミナ回復" in old.attributes, old.attributes)
check("old item effect applied", player.physical_integrity == old.attributes["スタミナ回復"],
      (player.physical_integrity, old.attributes))

# 拒否: 本体が消費しなかった
print("[拒否]")
player.physical_integrity = 0
result, calls = consume_via(ctx, manager, drink, consume=False)
check("refused: no effect", player.physical_integrity == 0, player.physical_integrity)
check("refused: logged", "refused" in io.open(
    os.path.join(OUT_DIR, "item_effects.log"), encoding="utf-8").read())

# 本体が消費の中で保存し、品を外さずに終わった。保存には 0 ではなく元の `回復` を入れる
saved_heal = []
heal_before = medicine.attributes.get("回復")


def save_inside(self, item_instance, usable_flag):
    ctx.hooks["__main__:InstantaleApp.save_game"](
        lambda app_self: saved_heal.append(item_instance.attributes.get("回復")), app)
    saved_heal.append(("after save", item_instance.attributes.get("回復")))
    return None


ctx.hooks["__main__:ItemConsumeManager.consume_item"](save_inside, manager, medicine, True)
check("refused + saved inside: the save gets the real heal, not 0",
      saved_heal[:1] == [heal_before] and saved_heal[1] == ("after save", 0)
      and medicine.attributes.get("回復") == heal_before, (saved_heal, medicine.attributes))

# 本体が文を出さなかったとき
print("[文が無いとき]")


def silent(self, item_instance, usable_flag):
    item_instance.obtainer.inventory.pop(next(iter(item_instance.obtainer.inventory)))


hook = ctx.hooks["__main__:ItemConsumeManager.consume_item"]
player.inventory = {"a": 1, "b": 2}
player.physical_integrity = 1
salt = Item("塩", "food", value=3, obtainer=player)
hook(silent, manager, salt, True)
check("text added by the mod when the game says nothing",
      app.texts[-1] == "塩を消費した。スタミナが{}回復した。".format(salt.attributes["スタミナ回復"]),
      app.texts[-1])

# 他の品は素通し
print("[素通し]")
hook_calls = []


def pass_through(self, item_instance, usable_flag):
    hook_calls.append(usable_flag)
    return "orig"


check("scroll passes through untouched",
      hook(pass_through, manager, scroll, False) == "orig" and hook_calls == [False])

# ---------------------------------------------------------------- 説明欄
print("[説明欄]")
seen = {}


def fake_update(self, item):
    seen["keys"] = list(item.attributes)


box = ctx.hooks["scripts.hud.new_hud:ItemDetailBox.update_content"]
box(fake_update, object(), medicine)
check("burden hidden while drawing", "疲労負荷" not in seen["keys"], seen["keys"])
check("burden restored after drawing, order kept",
      list(medicine.attributes) == ["item_detail", "回復", "疲労負荷", "買価"],
      list(medicine.attributes))
fresh = Item("新しいパン", "food", value=3, obtainer=player)
box(fake_update, object(), fresh)
check("detail box reworks old items first",
      "スタミナ回復" in seen["keys"] and "疲労負荷" not in seen["keys"], seen["keys"])
box(fake_update, object(), scroll)
check("scroll keeps its burden in the box", "疲労負荷" in seen["keys"], seen["keys"])

# 窓を開いたとき
twin = ctx.hooks["__main__:InstantaleApp.toggle_twin_inventory_window"]
shop = Character("店主")
shop.inventory = {"x": Item("干し魚", "food", value=5, obtainer=shop)}
twin(lambda *a, **k: None, app, shop, player, "店", "shop")
check("shop items reworked on window open",
      "スタミナ回復" in shop.inventory["x"].attributes)

# ---------------------------------------------------------------- 英語
print("[英語]")
player_en = Character("Eris")
app_en = App(player_en)
module_en, ctx_en = fresh_mod(app_en, lang="en")
food_en = Item("Bread", "food", value=3, heal=None, burden=None, obtainer=player_en)
food_en.attributes["recovery"] = 9
food_en.attributes["fatigue"] = 10
module_en.rework(food_en, "t", rng=random.Random(1))
check("english keys", list(food_en.attributes) == ["item_detail", "stamina", "fatigue", "買価"],
      list(food_en.attributes))
manager_en = Manager(app_en)
player_en.physical_integrity = 1


def fake_en(self, item_instance, usable_flag):
    item_instance.obtainer.inventory.pop(next(iter(item_instance.obtainer.inventory)))
    self.app.add_text("Consumed Bread. Recovered 0 HP.")


ctx_en.hooks["__main__:ItemConsumeManager.consume_item"](fake_en, manager_en, food_en, True)
check("english text",
      app_en.texts[-1] == "Consumed Bread. Stamina +{}.".format(food_en.attributes["stamina"]),
      app_en.texts[-1])
check("japanese-made item read under english",
      module_en.effect_of(food, player) == (0, food.attributes["スタミナ回復"], False),
      module_en.effect_of(food, player))
from instantale_modloader import i18n
with i18n.override("en"):
    check("english compose joins the translated parts with spaces",
          module_en.compose("Herb", {"stamina": -2, "hp": 7, "clear": 1}, True)
          == "Consumed Herb. Stamina -2. HP +7. Ailments cured.",
          module_en.compose("Herb", {"stamina": -2, "hp": 7, "clear": 1}, True))
    check("english nothing-happened text",
          module_en.compose("Herb", {"stamina": 0, "hp": 0, "clear": 0}, False)
          == "Consumed Herb. Nothing happened.",
          module_en.compose("Herb", {"stamina": 0, "hp": 0, "clear": 0}, False))
with i18n.override("ja"):
    check("japanese compose stays the source text",
          module_en.compose("薬草", {"stamina": 0, "hp": -3, "clear": 0}, False)
          == "薬草を消費した。HPが3減った。",
          module_en.compose("薬草", {"stamina": 0, "hp": -3, "clear": 0}, False))
med_en = Item("Salve", "medicine", value=3, heal=None, burden=None, obtainer=player_en,
              price=("Buy Price", 50))
module_en.rework(med_en, "t", rng=random.Random(1))
check("english medicine gets a percent under the english key",
      pct_of(med_en.attributes.get("Heal")) is not None, med_en.attributes)

# ---------------------------------------------------------------- 英語の世界の品の鍵（ゲームの訳 Heal / Fatigue）
print("[英語の世界の品の鍵]")
player_w = Character("Eris")
app_w = App(player_w)
module_w, ctx_w = fresh_mod(app_w, lang="en", table=GAME_EN)


def en_item(name, detail, **attrs):
    """英語の世界でゲームが作る形の品（鍵はゲームの訳）。"""
    item = Item(name, detail, heal=None, burden=None, obtainer=player_w, price=None)
    item.attributes.update(attrs)
    return item


med_w = en_item("Salve", "medicine", **{"Heal": 9, "Fatigue": 10, "Buy Price": 50})
module_w.rework(med_w, "t", rng=random.Random(1))
check("english world medicine keeps the game's Heal key",
      list(med_w.attributes) == ["item_detail", "Heal", "Fatigue", "Buy Price"], list(med_w.attributes))
check("english world medicine writes a percent and zero fatigue",
      pct_of(med_w.attributes["Heal"]) is not None and med_w.attributes["Fatigue"] == 0, med_w.attributes)
check("english world medicine is reworked", module_w.is_reworked(med_w.attributes))
check("english world medicine heals by percent",
      module_w.effect_of(med_w, player_w)[0]
      == int(round(player_w.max_hp * pct_of(med_w.attributes["Heal"]) / 100.0)),
      module_w.effect_of(med_w, player_w))
food_w = en_item("Bread", "food", **{"Heal": 9, "Fatigue": 10, "Buy Price": 20})
module_w.rework(food_w, "t", rng=random.Random(1))
check("english world food drops Heal and keeps Fatigue",
      list(food_w.attributes) == ["item_detail", "stamina", "Fatigue", "Buy Price"], list(food_w.attributes))
bare_w = en_item("Tonic", "medicine", **{"Buy Price": 30})
module_w.rework(bare_w, "t", rng=random.Random(1))
check("english world item without heal key gets the game's spellings",
      list(bare_w.attributes) == ["item_detail", "Heal", "Fatigue", "Buy Price"], list(bare_w.attributes))

# 前の版が残した形（recovery を足し Heal も残した）を片付ける
old_med = en_item("Salve", "medicine", **{"recovery": "25%", "Fatigue": 0, "Heal": 9, "Buy Price": 50})
check("tidy moves the written percent onto Heal", module_w.healing.tidy(old_med), old_med.attributes)
check("tidy keeps the order with one heal key",
      list(old_med.attributes.items()) == [("item_detail", "medicine"), ("Heal", "25%"), ("Fatigue", 0),
                                           ("Buy Price", 50)], list(old_med.attributes.items()))
check("tidied medicine reads the percent",
      module_w.effect_of(old_med, player_w)[0] == int(round(player_w.max_hp * 0.25)),
      module_w.effect_of(old_med, player_w))
old_food = en_item("Bread", "food", **{"stamina": 4, "Fatigue": 0, "Heal": 9, "Buy Price": 20})
check("tidy drops the stale Heal of a stamina item", module_w.healing.tidy(old_food), old_food.attributes)
check("tidied food has no heal key", list(old_food.attributes) == ["item_detail", "stamina", "Fatigue", "Buy Price"],
      list(old_food.attributes))
check("tidy is idempotent", not module_w.healing.tidy(old_med) and not module_w.healing.tidy(old_food))
fresh_w = en_item("Salve", "medicine", **{"Heal": 9, "Fatigue": 10, "Buy Price": 50})
check("tidy leaves a game item alone", not module_w.healing.tidy(fresh_w)
      and fresh_w.attributes == {"item_detail": "medicine", "Heal": 9, "Fatigue": 10, "Buy Price": 50})
ja_item = Item("傷薬", "medicine", heal="25%", burden=0, obtainer=player_w)
ja_before = list(ja_item.attributes.items())
check("tidy leaves a japanese item alone",
      not module_w.healing.tidy(ja_item) and list(ja_item.attributes.items()) == ja_before)

# 使う: 本体には Heal を 0 で見せ、抜けたら戻す
manager_w = Manager(app_w)
use_w = en_item("Salve", "medicine", **{"Heal": 9, "Fatigue": 10, "Buy Price": 50})
player_w.inventory = {"x": use_w, "y": object()}
seen_w = []


def fake_w(self, item_instance, usable_flag):
    seen_w.append((item_instance.attributes.get("Heal"), "recovery" in item_instance.attributes))
    item_instance.obtainer.inventory.pop("x")
    self.app.add_text("Consumed Salve. Recovered 0 HP.")


ctx_w.hooks["__main__:ItemConsumeManager.consume_item"](fake_w, manager_w, use_w, True)
check("english world consume shows Heal 0 to the game", seen_w == [(0, False)], seen_w)
check("english world consume restores the percent",
      pct_of(use_w.attributes.get("Heal")) is not None and "recovery" not in use_w.attributes, use_w.attributes)
old_use = en_item("Salve", "medicine", **{"recovery": "25%", "Fatigue": 0, "Heal": 9, "Buy Price": 50})
player_w.inventory = {"x": old_use, "y": object()}
seen_w[:] = []
player_w.current_hp = 10
ctx_w.hooks["__main__:ItemConsumeManager.consume_item"](fake_w, manager_w, old_use, True)
check("consume tidies an item from the previous version first", seen_w == [(0, False)], seen_w)
check("consume heals by the written percent, not the stale number",
      player_w.current_hp == 10 + int(round(player_w.max_hp * 0.25)), player_w.current_hp)

# ---------------------------------------------------------------- 鍵の綴りの言語（世界の言語）
for lang, want in (("ja", "ja"), ("en", "en"), ("zh-Hant", "en"), ("ru", "en")):
    sys.modules["scripts.languages"] = types.SimpleNamespace(language=lang)
    check("labels for a {} world are the {} spelling".format(lang, want),
          module.labels_of() is module.healing.LABELS[want], module.language())

# ---------------------------------------------------------------- ポーションのバフ
print("[ポーションのバフ]")
import shutil

from instantale_modloader import abilities, sheet_text

shutil.rmtree(os.path.join(OUT_DIR, "item_effects_state"), ignore_errors=True)
hero = Character("エリス", hp=50, items=40)
friend = Character("ノア", hp=50, items=40)
friend.id = 7
foe = Character("狼")
app_b = App(hero)
app_b.world = types.SimpleNamespace(days_elapsed=100, characters={"7": friend}, name="バフの世界")
app_b.save_data_dict = {"world_data": {"name": "バフの世界"}, "player_data": {"name": "エリス"}}
app_b.world_dict = app_b.save_data_dict
delattr(sys, "__instantale_134_potion_buffs_store__")
module_b, ctx_b = fresh_mod(app_b)
buffs = module_b.buffs
manager_b = Manager(app_b)
# 控えとローダの窓口は本物。暦は偽の ui と本物の ui が同じ属性を読む


def brew(name, description, rarity="magical", owner=hero):
    item = Item(name, "potion", value=10, rarity=rarity, obtainer=owner)
    item.description = description
    return item


class Never(object):
    """抽選に入ったら分かるようにする乱数。"""
    def random(self):
        return 0.0

    def uniform(self, low, high):
        return 1.0

    def choice(self, options):
        raise AssertionError("drawn")


for text, want in (("飲むと傷が癒え、一時的に力がみなぎる。", "might"), ("感覚を鋭敏にする薬。", "agility"),
                   ("毒を打ち消す。", "resist"), ("夜の寒さを和らげる。", "harden"),
                   ("魔力の枯渇を補う。", "clarity"), ("疲れた体と傷を癒やす。", "vigor"),
                   ("病院でも見かける、傷を癒やす薬。", "regen"), ("炉守りの傷薬。", "regen"),
                   ("Restores your mana.", "clarity"), ("An antidote for venom.", "resist"),
                   ("光を反射する小瓶。傷を癒やす。", "regen"), ("滑らかな硝子瓶に入った赤い回復薬。", "regen"),
                   ("傷口の消毒に適している。", "regen"), ("毒はないが苦い、傷の薬。", "regen"),
                   ("冷気を放つ瓶の傷薬。", "regen"), ("気分が悪い時の回復薬。", "regen"),
                   ("A potion that quickens healing", "regen"), ("Healing potion brewed in a warded room", "regen"),
                   ("Heals wounds, not poisonous", "regen"), ("反射神経を高める。", "agility"),
                   ("動きが滑らかになる。", "agility"), ("Quickens your step", "agility"),
                   ("Wards off the cold", "harden"), ("Cures poison", "resist"),
                   ("Heals wounds.", "regen"), ("A draught that might mend wounds.", "regen"),
                   ("It emanates a faint smell and heals wounds", "regen"), ("Quickly heals wounds", "regen"),
                   ("Grants the might of giants.", "might"), ("Potion of Might", "might")):
    got = buffs.choose("薬", text, Never())
    check("buff kind: {}".format(text), got == want, got)
rng_b = random.Random(3)
plain = [buffs.choose("回復薬", "傷を癒やす。", rng_b) for _ in range(400)]
check("plain potions: about half regen, the rest spread",
      150 < plain.count("regen") < 250 and set(plain) == {"regen"} | set(buffs.PLAIN_OTHERS), plain.count("regen"))
check("potions without a known word are drawn from every kind",
      {buffs.choose("液体", "青い。", rng_b) for _ in range(300)} == set(buffs.KINDS))
check("ability buffs run +1..+6", [buffs.amount_of("might", step) for step in range(6)] == [1, 2, 3, 4, 5, 6])
check("battle buffs grow with the rarity",
      all([buffs.amount_of(kind, s) < buffs.amount_of(kind, s + 1) for s in range(5)] == [True] * 5
          for kind in buffs.BATTLE_OF))
check("the power setting scales both", buffs.amount_of("might", 2, 2.0) == 6 and buffs.amount_of("regen", 1, 2.0) == 3)
for lang_b in ("ja", "en"):
    for kind in buffs.KINDS:
        amount = buffs.amount_of(kind, 1)
        back = buffs.read({buffs.NAMES[lang_b][kind]: buffs.value_text(kind, amount, lang_b)})
        check("written buff reads back ({} {})".format(lang_b, kind), back == (kind, amount), back)

might = brew("巨神の霊薬", "力がみなぎる。")
module_b.rework(might, "t", rng=random.Random(1))
check("the potion shows its buff before the hidden burden",
      might.attributes.get("怪力") == "筋力 +3"
      and list(might.attributes) == ["item_detail", "回復", "状態異常", "怪力", "疲労負荷", "買価"], might.attributes)
check("a second rework does not redraw", not module_b.rework(might, "t"))
older = brew("古い薬", "疲れが取れる。")
module_b.POTION_BUFFS = False
module_b.rework(older, "t")
check("setting off: no buff line", not set(older.attributes) & buffs.keys(), older.attributes)
module_b.POTION_BUFFS = True
check("a potion from the version without buffs gets only the buff line",
      module_b.rework(older, "t") == {"頑健": "耐久 +3"}, older.attributes)

consume_via(ctx_b, manager_b, might)
check("drinking says which buff was gained", app_b.texts[-1].endswith("怪力の効果が付いた（筋力 +3）。"), app_b.texts[-1])
check("the ability window answers it", abilities.bonus(app_b, hero) == {"strength": 3}, abilities.bonus(app_b, hero))
check("the breakdown names the buff", [row["label"] for row in abilities.breakdown(app_b, hero)] == ["怪力"],
      abilities.breakdown(app_b, hero))
check("only the drinker has it", not abilities.bonus(app_b, friend) and not abilities.bonus(app_b, foe))
rows_b = sheet_text.entries(app_b, hero, sheet_text.STATUS)
check("the sheet gets its name and note",
      [row["line"] for row in rows_b] == ["怪力"]
      and rows_b[0]["detail"]["effects"] == [{"text": "筋力 +3"}]
      and rows_b[0]["detail"]["text"].startswith("巨神の霊薬。"), rows_b)


def saved_buffs():
    """`state\\potion_buffs\\` に書かれている控え。まだ無ければ None。"""
    folder = os.path.join(OUT_DIR, "item_effects_state", "potion_buffs")
    names = os.listdir(folder) if os.path.isdir(folder) else []
    if not names:
        return None
    with io.open(os.path.join(folder, names[0]), encoding="utf-8") as fh:
        return json.load(fh)


def save_game(orig=lambda self: None):
    ctx_b.hooks["__main__:InstantaleApp.save_game"](orig, app_b)


def load_world():
    ctx_b.hooks["__main__:World.__init__"](lambda self, *args: None, app_b.world, app_b)


def broken_save(self):
    raise OSError("disk full")


check("nothing is written before the game saves", saved_buffs() is None, saved_buffs())
try:
    save_game(broken_save)
except OSError:
    pass
check("a save that failed writes nothing", saved_buffs() is None, saved_buffs())
save_game()
check("the record is saved per playthrough, after the game's save",
      saved_buffs() == {"player": {"kind": "might", "amount": 3, "item": "巨神の霊薬", "day": 100}}, saved_buffs())
consume_via(ctx_b, manager_b, brew("失う薬", "毒を消す。"))
load_world()
check("loading before a save brings the saved buff back",
      abilities.bonus(app_b, hero) == {"strength": 3} and not battle_effects.effects_for(app_b, hero))
save_game()
check("what was dropped is not written later", saved_buffs()["player"]["kind"] == "might", saved_buffs())
other = threading.Thread(target=lambda: (module_b.ACTIVE.store().lock.acquire(), module_b.ACTIVE.store().lock.release()),
                         daemon=True)
other.start()
other.join(5)
check("the lock is free after the saves", not other.is_alive())


def save_while_drinking(_self):
    worker = threading.Thread(target=module_b.put_buff, args=(app_b, friend, ("might", 1), "x"), daemon=True)
    worker.start()
    worker.join(0.2)
    waiting.append((worker, worker.is_alive()))


# 本体は品を使う処理の中で、品を減らした後に保存する。そのセーブに回復もバフも入っていること
at_save = []


def save_inside():
    save_game(lambda _self: at_save.append((hero.current_hp, "potion" in hero.inventory)))


def save_with_more_items():
    hero.inventory["another"] = object()      # 保存の前に別の MOD が品を足しても見逃さない
    save_inside()


hero.current_hp = 50
hero.inventory["potion"] = brew("断られた薬", "毒を消す。")
consume_via(ctx_b, manager_b, hero.inventory["potion"], consume=False, save=save_inside)
check("a save inside a refused drink gains nothing",
      at_save == [(50, True)] and abilities.bonus(app_b, hero) == {"strength": 3}, at_save)
del at_save[:]
hero.inventory["potion"] = brew("保存の薬", "夜の寒さを和らげる。")
consume_via(ctx_b, manager_b, hero.inventory["potion"], save=save_with_more_items)
check("the save inside the drink has the recovery and the buff, applied once",
      at_save == [(hero.current_hp, False)] and hero.current_hp > 50
      and saved_buffs()["player"]["item"] == "保存の薬", (at_save, hero.current_hp, saved_buffs()))
load_world()
check("quitting right after the drink keeps the buff",
      battle_effects.effects_for(app_b, hero).get("reduce"), battle_effects.effects_for(app_b, hero))
consume_via(ctx_b, manager_b, brew("巨神の霊薬", "力がみなぎる。"))
save_game()

waiting = []
save_game(save_while_drinking)
waiting[0][0].join(5)
check("a buff drunk during a save waits for the next one",
      waiting[0][1] and "7" not in saved_buffs() and abilities.bonus(app_b, friend) == {"strength": 1}, saved_buffs())
load_world()

regen = brew("湖の薬", "毒を消す。", rarity="rare")
consume_via(ctx_b, manager_b, regen)
check("another potion replaces it",
      "怪力の効果は消えた。耐性の効果が付いた（状態異常を防ぐ 30%）。" in app_b.texts[-1], app_b.texts[-1])
check("the battle window answers it and the ability is gone",
      battle_effects.effects_for(app_b, hero) == {"resist": 30} and not abilities.bonus(app_b, hero),
      battle_effects.effects_for(app_b, hero))
consume_via(ctx_b, manager_b, brew("湖の薬", "毒を消す。", rarity="rare"))
check("the same kind again only says it was gained", "消えた。耐性" not in app_b.texts[-1], app_b.texts[-1])
consume_via(ctx_b, manager_b, brew("友の薬", "魔力を補う。", owner=friend))
check("a companion has a separate buff",
      abilities.bonus(app_b, friend) == {"intelligence": 3} and battle_effects.effects_for(app_b, hero) == {"resist": 30})
before_b = dict(abilities.bonus(app_b, friend))
refused_b = brew("断られた薬", "力がみなぎる。", owner=friend)
consume_via(ctx_b, manager_b, refused_b, consume=False)
check("a refused potion leaves the buff alone", abilities.bonus(app_b, friend) == before_b)

elapse = ctx_b.hooks["__main__:InstantaleApp.elapse_days"]


def pass_days(app, days):
    app.world.days_elapsed += days


count_b = len(app_b.texts)
elapse(pass_days, app_b, 0)
check("no day passed: nothing ends", len(app_b.texts) == count_b and battle_effects.effects_for(app_b, hero))
elapse(pass_days, app_b, 1)
check("the next day both end, one line each",
      app_b.texts[count_b:] == ["耐性の効果が切れた。", "ノアに付いていた明晰の効果が切れた。"], app_b.texts[count_b:])
check("nothing is answered after that",
      not battle_effects.effects_for(app_b, hero) and not abilities.bonus(app_b, friend)
      and not sheet_text.entries(app_b, hero, sheet_text.STATUS))
elapse(pass_days, app_b, 1)
check("the end is said once", len(app_b.texts) == count_b + 2, app_b.texts[count_b:])
consume_via(ctx_b, manager_b, brew("湖の薬", "毒を消す。"))
app_b.world.days_elapsed += 1
check("a date that moved without the gate also ends it", not battle_effects.effects_for(app_b, hero))
app_b.world.days_elapsed -= 1
day_b, app_b.world.days_elapsed = app_b.world.days_elapsed, None
check("a date that cannot be read leaves a running buff on", battle_effects.effects_for(app_b, hero))
consume_via(ctx_b, manager_b, brew("日の無い薬", "力がみなぎる。"))
check("no date: the potion grants no buff and the old one stays",
      "付いた" not in app_b.texts[-1] and not abilities.bonus(app_b, hero)
      and battle_effects.effects_for(app_b, hero), app_b.texts[-1])
app_b.world.days_elapsed = day_b
check("a record without a day is not active",
      not buffs.active({"kind": "might", "amount": 3, "item": "", "day": None}, day_b))
module_b.POTION_BUFFS = False
check("setting off: a running buff stops at once", not battle_effects.effects_for(app_b, hero))
hidden_b = module_b.healing.Hidden(might.attributes, buffs.keys())
with hidden_b:
    check("setting off: the detail hides the buff line", "怪力" not in might.attributes, might.attributes)
check("the hidden lines come back in place",
      list(might.attributes) == ["item_detail", "回復", "状態異常", "怪力", "疲労負荷", "買価"], might.attributes)
module_b.POTION_BUFFS = True
check("no errors were logged", not ctx_b.errors, ctx_b.errors)
for lookup in [module_b.TEXTS[key] for key in module_b.TEXTS] + list(buffs.TITLES.values()):
    check("english text for {}".format(lookup), module_b.t.lookup(lookup, "en") != lookup)

# ---------------------------------------------------------------- 結果
print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
