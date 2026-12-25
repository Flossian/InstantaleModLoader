# -*- coding: utf-8 -*-
"""334_colosseum_custom をゲーム抜きで通す。

    python tools/tests/test_colosseum_custom.py

確認するもの:

  素のまま … 設定を触らなければ難易度も所持金も文も1つも動かない
  強さ     … 初戦・伸び・上限・基準（土地／レベル／高いほう）が効く
  懸賞金   … 文の額と所持金の増えが必ず揃う。書き換えられなければ金も触らない
  負け     … 闘技場でだけ、1試合に1度だけ、倒れているときだけ逃走扱いで終える。
             ゲームの逃走と同じ状態にしてから終え（敵を空に・主人公を預ける）、戦闘の繰り返しを抜けさせる
  仲間     … 試合で倒れた仲間を、勝っても逃げても負けても体力1で一覧へ戻す
  手配度   … 逃げて終わった試合で下がった分を戻す（負けは常に、自分で逃げたのは設定で）。勝った試合は触らない
  描写     … 闘技場の審判と試合の要約にだけ一文を足す。二重にしない
  相手     … 既出の闘士を頼み文に足す。同じ一文が既にあれば二重にしない
"""
import importlib.util
import io
import json
import os
import shutil
import sys

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "334_colosseum_custom")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test",
                                        "colosseum_custom"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import defeat                  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Facility(object):
    def __init__(self, name="闘技場J161", facility_type="colosseum", config=None,
                 description="石造りの闘技場。"):
        self.id = "161"
        self.name = name
        self.facility_type = facility_type
        self.config = config if config is not None else {}
        self.description = description


class Player(object):
    def __init__(self, location, gold=1000, level=20, hp=100):
        self.location = location
        self.gold = gold
        self.experience_level = level
        self.current_hp = hp
        self.is_player = True


class App(object):
    def __init__(self, player):
        self.player = player
        self.buttons = []
        self.texts = []
        self.in_battle = 0
        self.in_colosseum_battle = 0

    def add_text(self, context):
        self.texts.append(context)


class Manager(object):
    def __init__(self, app):
        self.app = app


class FakeUI(object):
    """本物の `ui` へ委譲し、`find_app` だけ偽の app を返す。"""

    def __init__(self, app, real):
        self._app = app
        self._real = real

    def find_app(self):
        return self._app

    def __getattr__(self, name):
        return getattr(self._real, name)


def watch_now(ctx, targets, install, **kw):
    """`llm.watch_aliases` の代わり。見張らずに、その場で全部の送り口へ当てる。"""
    for target in targets:
        install(target)
    return []


class FakeLLM(object):
    """MOD から見た `llm`。見張りだけ `watch_now` に替え、ほかは本物（窓口 `on_request` ほか）。"""

    def watch_aliases(self, ctx, targets, install, **kw):
        return watch_now(ctx, targets, install, **kw)

    def __getattr__(self, name):
        return getattr(ml.llm, name)


class FakeCtx(BaseCtx):
    _seq = 0

    _mod = "334_colosseum_custom"
    # 窓口に名乗る持ち主の名前（本物は apply() の間フォルダ名を返す）。
    mod_name = _mod

    def __init__(self, out_dir):
        self.out_dir = out_dir
        # 世代は apply() ごとに違う（本物の `ctx.generation`）。ローダの窓口の包みは世代ごとに1枚なので
        # （`text_filters.install`）、ここが同じ値だと作り直した ctx に包みが渡らない。
        FakeCtx._seq += 1
        self.generation = FakeCtx._seq
        self.hooks = {}
        self.errors = []
        self.logs = []

    def log(self, msg, level="INFO"):
        self.logs.append(msg)

    def wrap(self, target, **kw):
        """同じ対象を2度包んだら、後の包みを外側に重ねる（ローダの窓口 `defeat` も同じ対象を包む）。"""
        def decorator(func):
            inner = self.hooks.get(target)
            if inner is None:
                self.hooks[target] = func
            else:
                def layered(orig, *args, **kwargs):
                    return func(lambda *a, **k: inner(orig, *a, **k), *args, **kwargs)
                self.hooks[target] = layered
            return func
        return decorator


def load_mod():
    name = "colosseum_custom_mod"
    sys.modules.pop(name, None)
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(MOD_DIR, manifest["entry"]))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module, manifest


#: 窓口 `defeat` の記録（実機では modloader.log へ出る）。
DEFEAT_LOG = []
defeat._write = DEFEAT_LOG.append


def apply_now(module, ctx):
    """`apply()` を通す。送り口の窓口（`llm.on_request`）は登録のときに送り口を包むので、見張りはその場で当てる形に替える。"""
    plain_watch = ml.llm.watch_aliases
    ml.llm.watch_aliases = watch_now
    try:
        module.apply(ctx)
    finally:
        ml.llm.watch_aliases = plain_watch


def fresh(app):
    shutil.rmtree(OUT_DIR, ignore_errors=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    module, manifest = load_mod()
    module.ui = FakeUI(app, ml.ui)
    module.llm = FakeLLM()
    # 倒れた試合の切り上げはローダの窓口 `defeat`。偽の画面を同じに見せ、包みは当て直す。
    defeat.reset()
    defeat.ui = module.ui
    del DEFEAT_LOG[:]
    ctx = FakeCtx(OUT_DIR)
    apply_now(module, ctx)
    hook = ctx.hooks["__main__:InstantaleApp.add_text"]
    app.add_text = lambda context: hook(App.add_text, app, context)
    return module, ctx, manifest


def generate(ctx, arena, difficulty, area=None, world=None):
    """敵を作る包みを1回通し、`orig` が実際に受け取った引数を返す。"""
    seen = {}

    def orig(location=None, area=None, world=None, npc_difficulty_level=None):
        seen.update(location=location, area=area, world=world,
                    difficulty=npc_difficulty_level)
        return {"data": {"name": "闘士", "rank": npc_difficulty_level}}

    ctx.hooks["scripts.llm.llm_manager:colosseum_enemy_generator"](
        orig, arena, area or {"name": "街"}, world or {"name": "世界"}, difficulty)
    return seen


# ---------------------------------------------------------------- 素のまま
print("設定が素のままなら何も動かない")
arena = Facility(config={"current_phase": 4, "enemy_data": {}})
app = App(Player(arena, gold=1000, level=20))
module, ctx, manifest = fresh(app)

for target in ("scripts.llm.llm_manager:colosseum_enemy_generator",
               "scripts.functions:get_enemy_exp_lvl",
               "scripts.functions:get_enemy_attributes_base_point",
               "__main__:ColosseumMatchStart.execute",
               "__main__:ColosseumMatchStart.generate_enemy_data",
               "__main__:BattleStartManager.start_battle",
               "__main__:EntryColosseumMatchManager.method",
               "__main__:BattlePhaseManager.check_battle_end",
               "__main__:BattleEndInColosseum.end_phase",
               "__main__:InstantaleApp.add_text"):
    check("包む: " + target, target in ctx.hooks, sorted(ctx.hooks))

declared = sorted(manifest["settings"])
missing = [name for name in declared if not hasattr(module, name)]
check("宣言した設定の定数が全部ある", not missing, missing)
check("既定値が mod.json と揃っている",
      all(getattr(module, name) == manifest["settings"][name]["default"]
          for name in declared),
      {name: (getattr(module, name), manifest["settings"][name]["default"])
       for name in declared
       if getattr(module, name) != manifest["settings"][name]["default"]})

for phase, raw in ((0, 30), (2, 44), (4, 58), (10, 97), (6, 71)):
    arena.config["current_phase"] = phase
    seen = generate(ctx, arena, raw)
    check("素のまま phase={} の難易度 {} を触らない".format(phase, raw),
          seen["difficulty"] == raw, seen["difficulty"])
arena.config["current_phase"] = 4
check("素のままなら頼み文も触らない（既出の闘士が居ない）",
      generate(ctx, arena, 58)["location"] is arena)
check("ログに rank: の行が無い",
      not any("rank:" in line for line in io.open(
          os.path.join(OUT_DIR, module.LOG_BASENAME), encoding="utf-8")
          if True) if os.path.exists(os.path.join(OUT_DIR, module.LOG_BASENAME)) else True)

# ------------------------------------------------------------------ 強さ
print("相手の強さ")
module.RANK_CAP = 40
seen = generate(ctx, arena, 58)
check("上限が効く", seen["difficulty"] == 40, seen["difficulty"])
seen = generate(ctx, arena, 30)
check("上限より弱い相手はそのまま", seen["difficulty"] == 30, seen["difficulty"])
module.RANK_CAP = 0

module.RANK_STEP_SCALE = 0.0
arena.config["current_phase"] = 4          # 3試合目（素なら 58、D は 61.9…）
seen = generate(ctx, arena, 58)
check("伸びを 0 にすると初戦の格のまま",
      seen["difficulty"] == module.plain_rank(module.difficulty_from(58, 2), 0),
      seen["difficulty"])
module.RANK_STEP_SCALE = 1.0

module.RANK_START_SCALE = 0.5
arena.config["current_phase"] = 0
seen = generate(ctx, arena, 30)
check("初戦を半分にする", seen["difficulty"] == 15, seen["difficulty"])
module.RANK_START_SCALE = 1.0

module.RANK_BASIS = module.BASIS_PLAYER
arena.config["current_phase"] = 0
seen = generate(ctx, arena, 30)
check("レベル基準（レベル20 なら格20）", seen["difficulty"] == 20, seen["difficulty"])
module.RANK_PLAYER_RATIO = 2.0
seen = generate(ctx, arena, 30)
check("レベルの倍率が効く", seen["difficulty"] == 40, seen["difficulty"])
module.RANK_PLAYER_RATIO = 1.0
module.RANK_BASIS = module.BASIS_HIGHER
seen = generate(ctx, arena, 30)
check("高いほう（土地30 とレベル20 なら 30）", seen["difficulty"] == 30, seen["difficulty"])
module.RANK_BASIS = module.BASIS_AREA

check("読めない難易度は触らない", generate(ctx, arena, None)["difficulty"] is None)
check("例外を漏らさない", not ctx.errors, ctx.errors)

# -------------------------------------------------- 敵の実際の強さ（窓の中だけ）
print("敵の実際の強さ")
seen = {}


def enemy_level(tier, difficulty):
    seen["difficulty"] = difficulty
    return difficulty + 1


lvl = ctx.hooks["scripts.functions:get_enemy_exp_lvl"]
module.RANK_CAP = 40
arena.config["current_phase"] = 4
check("窓の外（依頼の敵）には触らない",
      lvl(enemy_level, "normal", 58) == 59 and seen["difficulty"] == 58,
      seen)

ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
check("窓の中では上限が効く", lvl(enemy_level, "normal", 58) == 41, seen)
check("能力値のほうにも同じ値が渡る",
      ctx.hooks["scripts.functions:get_enemy_attributes_base_point"](
          enemy_level, "normal", 58) == 41, seen)


def enemy_level_kw(enemy_tier, quest_difficulty):
    seen["difficulty"] = quest_difficulty
    return quest_difficulty + 1


check("本体の引数名のキーワードで呼ばれても二重に渡さず、上限も効く",
      lvl(enemy_level_kw, enemy_tier="normal", quest_difficulty=58) == 41, seen)
shapes = []


def enemy_level_shape(*a, **kw):
    shapes.append((len(a), sorted(kw)))
    return kw.get("quest_difficulty", a[1] if len(a) > 1 else None)


lvl(enemy_level_shape, enemy_tier="normal", quest_difficulty=58)
check("  → 受け取った形のまま渡す（位置引数に直さない。版9）",
      shapes == [(0, ["enemy_tier", "quest_difficulty"])], shapes)


def made(self, enemy_id):
    return {"type": "normal", "data": {"name": "闘士", "rank": 58}}


result = ctx.hooks["__main__:ColosseumMatchStart.generate_enemy_data"](
    made, Manager(app), "4")
check("施設に焼かれる格も揃う", result["data"]["rank"] == 40, result)

ctx.hooks["__main__:BattleStartManager.start_battle"](lambda self: None, Manager(app))
check("戦闘が始まれば窓は閉じる",
      lvl(enemy_level, "normal", 58) == 59 and seen["difficulty"] == 58, seen)

saved = module.WINDOW_SECONDS
module.WINDOW_SECONDS = 0
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
check("窓は時間切れで失効する",
      lvl(enemy_level, "normal", 58) == 59 and seen["difficulty"] == 58, seen)
module.WINDOW_SECONDS = saved

module.RANK_CAP = 0
module.RANK_STEP_SCALE = 0.0
arena.config["current_phase"] = 8
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
check("伸び0なら5試合目の頼み文も初戦の格", generate(ctx, arena, 44)["difficulty"] == 16)
check("焼いた格（揃えた後）が渡ってきたら組み直さない（二重に掛けない）",
      lvl(enemy_level, "normal", 16) == 17 and seen["difficulty"] == 16, seen)
check("揃える前の素の値が渡ってきたら揃える",
      lvl(enemy_level, "normal", 44) == 17 and seen["difficulty"] == 16, seen)
ctx.hooks["__main__:BattleStartManager.start_battle"](lambda self: None, Manager(app))
module.RANK_STEP_SCALE = 1.0
arena.config["current_phase"] = 4

ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
check("素のままなら窓の中でも触らない",
      lvl(enemy_level, "normal", 58) == 59 and seen["difficulty"] == 58, seen)
ctx.hooks["__main__:BattleStartManager.start_battle"](lambda self: None, Manager(app))

# 相手を仕込んでいる最中に当て直し（最初の LLM の呼び出しで起きる）が挟まっても、
# 新しい世代の包みから同じ窓が見える
module.RANK_CAP = 40
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
module_next, _manifest = load_mod()
module_next.ui = FakeUI(app, ml.ui)
module_next.llm = FakeLLM()
module_next.RANK_CAP = 40
ctx_next = FakeCtx(OUT_DIR)
apply_now(module_next, ctx_next)
check("当て直しの後の包みからも窓が見える",
      ctx_next.hooks["scripts.functions:get_enemy_exp_lvl"](enemy_level, "normal", 58) == 41,
      seen)
result = ctx_next.hooks["__main__:ColosseumMatchStart.generate_enemy_data"](
    made, Manager(app), "4")
check("当て直しの後も施設に焼かれる格が揃う", result["data"]["rank"] == 40, result)
ctx_next.hooks["__main__:BattleStartManager.start_battle"](lambda self: None, Manager(app))
check("閉じた窓は前の世代の包みからも閉じて見える",
      lvl(enemy_level, "normal", 58) == 59 and seen["difficulty"] == 58, seen)
check("当て直しの後も例外を漏らさない", not ctx_next.errors, ctx_next.errors)
# 窓口（battles・text_filters ほか）の登録は持ち主ごとに1つで、当て直した世代が持っている。
# 以降の検査は前の世代の module の設定を変えて見るので、当て直してから続ける（本番は前の世代が用済みになる）。
module, ctx, manifest = fresh(app)
module.RANK_CAP = 0

# ---------------------------------------------------------------- 相手の顔ぶれ
print("同じ闘士が出てこないようにする")
arena.config["enemy_data"] = {"0": {"data": {"name": "灰燼の断罪者"}},
                              "2": {"data": {"name": "葬送の執行人"}}}
arena.config["current_phase"] = 4
seen = generate(ctx, arena, 58)
passed = seen["location"]
check("身代わりを渡す（本物には書かない）", passed is not arena, passed)
check("本物の概要は変わらない", "既に" not in arena.description, arena.description)
check("既出の闘士が頼み文に入る",
      "灰燼の断罪者" in passed.description and "葬送の執行人" in passed.description,
      passed.description)
check("施設の名前は素通し", passed.name == arena.name)

already = Facility(description="石造りの闘技場。\n" + module.VARIETY_NOTE.format(
    names="「先客」"), config=arena.config)
seen = generate(ctx, already, 58)
check("331 が先に足していたら二重にしない", seen["location"] is already)

module.VARY_OPPONENT = False
check("切れば足さない", generate(ctx, arena, 58)["location"] is arena)
module.VARY_OPPONENT = True
arena.config["enemy_data"] = {}

# ------------------------------------------------------------------ 懸賞金
print("懸賞金")


def win(app, ctx, paid=359, text="報酬として{}Gを貰った。"):
    """ゲームが `end_phase` の中で文を出して所持金を足す、その代わり。"""
    def body(self):
        app.add_text("受付: おめでとう！")
        app.add_text(text.format(paid))
        app.player.gold += paid
        return "ended"
    before = app.player.gold
    result = ctx.hooks["__main__:BattleEndInColosseum.end_phase"](body, Manager(app))
    return result, app.player.gold - before


app.texts = []
result, gained = win(app, ctx)
check("素のままなら素の額のまま", gained == 359 and result == "ended", (gained, result))
check("文も素のまま", app.texts[-1] == "報酬として359Gを貰った。", app.texts[-1])

module.REWARD_SCALE = 2.0
app.texts = []
result, gained = win(app, ctx)
check("倍率が所持金に効く", gained == 718, gained)
check("文の額も同じ", app.texts[-1] == "報酬として718Gを貰った。", app.texts[-1])
check("orig の戻りをそのまま返す", result == "ended", result)

app.texts = []
_result, gained = win(app, ctx, paid=1200, text="報酬として{:,}Gを貰った。")
check("桁区切りのある文も書き換える", app.texts[-1] == "報酬として2,400Gを貰った。",
      app.texts[-1])
check("桁区切りでも所持金が揃う", gained == 2400, gained)

app.texts = []
_result, gained = win(app, ctx, text="ほうびとして{}Gを渡された。")
check("目印の無い文は書き換えない（所持金も触らない）",
      gained == 359 and app.texts[-1] == "ほうびとして359Gを渡された。",
      (gained, app.texts[-1]))

# 英語表示: ゲームは原文を `tr` に通した文を出す。形はローダの `i18n.game_shapes` で作る
import re as _re                                        # noqa: E402
import types as _types                                  # noqa: E402
saved_languages = sys.modules.get("scripts.languages")
languages = _types.ModuleType("scripts.languages")
languages.language = "en"


def fake_tr(text):
    found = _re.fullmatch(r"報酬として(\d+)Gを貰った。", text)
    return "You received {}G as a reward.".format(found.group(1)) if found else text


languages.tr = fake_tr
sys.modules["scripts.languages"] = languages
try:
    app.texts = []
    _result, gained = win(app, ctx, text="You received {}G as a reward.")
    check("英語の文の額も書き換え、所持金も揃う",
          gained == 718 and app.texts[-1] == "You received 718G as a reward.", (gained, app.texts[-1]))
    app.texts = []
    _result, gained = win(app, ctx, text="You were handed {}G.")
    check("英語でも形の違う文は書き換えない", gained == 359 and app.texts[-1] == "You were handed 359G.",
          (gained, app.texts[-1]))
finally:
    if saved_languages is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = saved_languages
module.REWARD_SCALE = 1.0

# 強い相手に合わせた試合は、ゲームが決める額（元の格のまま）を、組み直した格に見合う額にする
arena.config["current_phase"] = 0
arena.config["enemy_data"] = {"0": {"data": {"name": "闘士", "rank": 77}}}
kept_functions = sys.modules.get("scripts.functions")
sys.modules["scripts.functions"] = _types.SimpleNamespace(
    get_quest_difficulties=lambda _area, _world: [2], get_labor_reward=lambda d: {1: 9, 77: 449}[d])
module.RANK_BASIS = module.BASIS_PLAYER
_result, gained = win(app, ctx, paid=8)
check("レベルに合わせた相手の懸賞金は、その格の額になる", gained == int(round(8 * 449 / 9.0)), gained)
module.RANK_BASIS = module.BASIS_AREA
_result, gained = win(app, ctx, paid=8)
check("強さを変えていなければ素の額", gained == 8, gained)
module.RANK_CAP = 1
arena.config["enemy_data"] = {"0": {"data": {"name": "闘士", "rank": 1}}}
_result, gained = win(app, ctx, paid=8)
check("弱くした相手の額は下げない", gained == 8, gained)
module.RANK_CAP = 0
if kept_functions is None:
    del sys.modules["scripts.functions"]
else:
    sys.modules["scripts.functions"] = kept_functions

module.REWARD_PER_LEVEL = 0.02       # レベル20 → 1 + 0.02*19 = 1.38
app.texts = []
_result, gained = win(app, ctx)
check("レベル連動", gained == int(round(359 * 1.38)), gained)
module.REWARD_PER_LEVEL = 0.0

module.REWARD_PER_RANK = 0.01        # 相手の格 58 → 1 + 0.58
arena.config["current_phase"] = 4
arena.config["enemy_data"] = {"4": {"data": {"name": "闘士", "rank": 58}}}
app.texts = []
_result, gained = win(app, ctx)
check("相手の格に連動", gained == int(round(359 * 1.58)), gained)
# 読み込みの後に戦った相手は数の鍵で貯まる（GAME.md §2.11）。試合の直後はこちらを引く。
arena.config["enemy_data"] = {4: {"data": {"name": "闘士", "rank": 58}}}
app.texts = []
_result, gained = win(app, ctx)
check("相手の格に連動（数の鍵）", gained == int(round(359 * 1.58)), gained)
module.REWARD_PER_RANK = 0.0
arena.config["enemy_data"] = {}

# ------------------------------------------------------------ 踏みとどまり
print("倒れたら負けとして試合を切り上げる")
# 窓口 `defeat` への登録は持ち主ごとに1つで、上の当て直し（`module_next`）が差し替えている。
# 実機では古い世代は用済みになるので、この節は読み直した MOD で確かめる。
module, ctx, manifest = fresh(app)
hook = ctx.hooks["__main__:BattlePhaseManager.check_battle_end"]


class FakeEnd(object):
    """ゲームの `BattleEndManager` の代わり。作られた引数と `execute` を控える。"""

    made = []

    def __init__(self, app, end_type):
        self.app = app
        self.end_type = end_type
        FakeEnd.made.append(("init", end_type))

    def execute(self, choice_text):
        FakeEnd.made.append(("execute", choice_text))
        self.app.in_battle = 0
        self.app.in_colosseum_battle = 0
        return "ended"


module.ui.classes = {"BattleEndManager": FakeEnd}
module.ui.cls_of = lambda name: module.ui.classes.get(name)

app.in_colosseum_battle = 1
app.player.current_hp = -107
app.texts = []
FakeEnd.made = []
check("切ってあれば触らない",
      hook(lambda self: "checked", Manager(app)) == "checked"
      and app.player.current_hp == -107 and not FakeEnd.made,
      (app.player.current_hp, FakeEnd.made))

module.SURVIVE_DEFEAT = True
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
app.in_colosseum_battle = 1
app.player.current_hp = -107
app.texts = []
FakeEnd.made = []
called = []
battle = Manager(app)
result = hook(lambda self: called.append(1) or "checked", battle)
check("体力1で踏みとどまる", app.player.current_hp == 1, app.player.current_hp)
check("逃走と同じ終わり方を起こす",
      FakeEnd.made == [("init", "escaped"), ("execute", "")], FakeEnd.made)
check("ゲームの判定は通さず、決着したと返す（試合はもう終わっている）",
      result is True and not called, (result, called))
check("退いた一文が出る", app.texts and module.DEFEAT_TEXT in app.texts[-1], app.texts)

app.player.current_hp = -50
FakeEnd.made = []
result = hook(lambda self: "checked", battle)
check("同じ戦闘ではもう判定しない（決着したと返し続ける）",
      result is True and not FakeEnd.made and app.player.current_hp == -50,
      (result, FakeEnd.made))
result = hook(lambda self: "checked", Manager(app))
check("別の戦闘では同じ試合で2度は起こさない（素の判定へ）",
      result == "checked" and not FakeEnd.made, (result, FakeEnd.made))

# 切り上げた後もゲームの戦闘の繰り返しが敵の次の手を処理しようとして、消えた敵で落ちた（実機）。
fighting = Manager(app)
for step in defeat.AFTER_SURRENDER_STEPS:
    target = "__main__:BattlePhaseManager." + step
    check("切り上げた戦闘の " + step + " を飛ばす",
          ctx.hooks[target](lambda self, *a: "ran", battle) is None)
    check("よその戦闘の " + step + " は素通し",
          ctx.hooks[target](lambda self, *a: "ran", fighting) == "ran")

# 切り上げた後、敵の一撃の演出が予約した敵の欄の更新が畳まれた欄で 0 除算になる（実機）。
display = ctx.hooks[defeat.ENEMY_DISPLAY_TARGET]


def collapsed_panel(self, *args):
    raise ZeroDivisionError("float division by zero")


check("切り上げた直後の敵の欄の 0 除算は握る",
      display(collapsed_panel, object()) is None)
check("握ったことが残る", any("skipped an enemy panel update" in line for line in DEFEAT_LOG))
check("普段の敵の欄の更新は素通し", display(lambda self: "drawn", object()) == "drawn")
defeat.SURRENDER_GUARD_SECONDS = -1
try:
    display(collapsed_panel, object())
    raised = False
except ZeroDivisionError:
    raised = True
check("切り上げから時間が経っていれば握らない（よその不具合を隠さない）", raised)
defeat.SURRENDER_GUARD_SECONDS = 10

print("ゲーム自身の逃走と同じ状態にしてから切り上げる")


class GameEnd(FakeEnd):
    """ゲームの逃走の終わり方: 預かった者を一覧へ戻す（実機の差 party 0 → 1、預かり 1 → 0）。"""

    def execute(self, choice_text):
        self.app.party.update(self.app.escaped_member_in_battle)
        self.app.escaped_member_in_battle.clear()
        return FakeEnd.execute(self, choice_text)


class ForgetfulEnd(FakeEnd):
    """預かりを戻さない終わり方（値の形が合わなかったときの受けを確かめる）。"""


def fall_in_arena(end_cls):
    """闘技場で倒れて、ゲームが主人公を一覧から外すところまで。"""
    module.ui.classes = {"BattleEndManager": end_cls}
    ctx.hooks["__main__:ColosseumMatchStart.execute"](
        lambda self, choice: None, Manager(app), "申し込む")
    app.in_battle = "normal"
    app.in_colosseum_battle = 1
    app.player.current_hp = -30
    app.current_enemy_dict = {"黄金の蒐集家": object()}
    app.escaped_member_in_battle = {}
    app.party = {"player": app.player}

    def game_removes(self, member_id):
        self.party.pop(member_id, None)

    ctx.hooks["__main__:InstantaleApp.remove_party_member"](game_removes, app, "player")
    return Manager(app)


battle = fall_in_arena(GameEnd)
check("倒れて外された時点では一覧に居ない", "player" not in app.party)
result = hook(lambda self: "checked", battle)
check("主人公がゲームの手で一覧に戻る", app.party.get("player") is app.player, app.party)
check("預かりは空に戻る", app.escaped_member_in_battle == {}, app.escaped_member_in_battle)
check("敵の一覧を空にする（出口を足す側が忙しいと見ない）", app.current_enemy_dict == {},
      app.current_enemy_dict)
lines = "\n".join(DEFEAT_LOG)
check("預けたことと戻ったことが残る",
      "handed the player to escaped_member_in_battle" in lines
      and "the player is back in the party" in lines, lines[-600:])

battle = fall_in_arena(ForgetfulEnd)
hook(lambda self: "checked", battle)
check("ゲームが戻さなければ控えた値で戻す", app.party.get("player") is app.player, app.party)
check("手で戻したことは WARN で残る", any("put back by hand" in line for line in DEFEAT_LOG))


class BrokenEnd(FakeEnd):
    """終わり方そのものが落ちる（ゲーム側の例外）。"""

    def execute(self, choice_text):
        raise RuntimeError("the ending failed")


battle = fall_in_arena(BrokenEnd)
hook(lambda self: "checked", battle)
check("終わり方が落ちたら敵の一覧を戻す", list(app.current_enemy_dict) == ["黄金の蒐集家"],
      app.current_enemy_dict)
check("  → 主人公を預かりから引き上げて一覧へ戻す",
      app.party.get("player") is app.player and "player" not in app.escaped_member_in_battle,
      (app.party, app.escaped_member_in_battle))

print("倒れた仲間も連れて戻る")


class Member(object):
    def __init__(self, name):
        self.name = name
        self.current_hp = 300
        self.location = "arena"
        self.current_area = "5"
        self.current_node = "200"


def game_loses_track(self, member_id):
    """ゲームが倒れた者を一覧から外し、仲間なら居場所も空にする（実機のセーブ）。"""
    member = self.party.pop(member_id, None)
    if member_id != "player" and member is not None:
        member.location = member.current_area = member.current_node = None


def bring_escaped_back(self):
    """ゲームの逃走の end_phase: 預かりを一覧へ戻す。"""
    self.app.party.update(self.app.escaped_member_in_battle)
    self.app.escaped_member_in_battle.clear()


class EscapeThroughEndPhase(FakeEnd):
    """実機と同じく、終わり方の実行の中で `end_phase`（包みごと）を呼ぶ。"""

    def execute(self, choice_text):
        FakeEnd.made.append(("execute", choice_text))
        ctx.hooks["__main__:BattleEndManager.end_phase"](bring_escaped_back, self)
        self.app.in_battle = 0
        self.app.in_colosseum_battle = 0
        return "ended"


jacob = Member("ジェイコブ")
battle = fall_in_arena(EscapeThroughEndPhase)
app.party["87"] = jacob
jacob.current_hp = -387
ctx.hooks["__main__:InstantaleApp.remove_party_member"](game_loses_track, app, "87")
check("倒れた仲間は一覧から外れ、居場所も空になる（素のゲーム）",
      "87" not in app.party and jacob.location is None)
hook(lambda self: "checked", battle)
check("負けて切り上げたら仲間もゲームの手で一覧に戻る",
      app.party.get("87") is jacob and app.party.get("player") is app.player, app.party)
check("仲間の体力は 1", jacob.current_hp == 1, jacob.current_hp)
check("仲間の居場所が戻る",
      (jacob.location, jacob.current_area, jacob.current_node) == ("arena", "5", "200"),
      (jacob.location, jacob.current_area, jacob.current_node))

# 勝った試合でも、途中で倒れた仲間を連れて戻る（勝ちの終わり方は預かりを戻さないとして確かめる）。
jacob = Member("ジェイコブ")
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
app.in_colosseum_battle = 1
app.escaped_member_in_battle = {}
app.party = {"player": app.player, "87": jacob}
jacob.current_hp = -20
ctx.hooks["__main__:InstantaleApp.remove_party_member"](game_loses_track, app, "87")
ctx.hooks["__main__:BattleEndInColosseum.end_phase"](lambda self: None, Manager(app))
check("勝った試合で倒れていた仲間も一覧に戻る（手で）", app.party.get("87") is jacob, app.party)
check("預かりに置き去りにしない", "87" not in app.escaped_member_in_battle,
      app.escaped_member_in_battle)
check("勝った試合でも居場所と体力が戻る",
      jacob.location == "arena" and jacob.current_hp == 1,
      (jacob.location, jacob.current_hp))


# 逃げた試合の前の処理で手配度の見張りが投げても、預けた仲間は後の処理で戻す
# （窓口は前の処理の例外を握り、同じ持ち主の後の処理へ渡る memo が空になる）。
class BrokenGuard(dict):
    def __setitem__(self, key, value):
        raise RuntimeError("broken guard")


jacob = Member("ジェイコブ")
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
app.in_colosseum_battle = 1
app.escaped_member_in_battle = {}
app.party = {"player": app.player, "87": jacob}
jacob.current_hp = -20
ctx.hooks["__main__:InstantaleApp.remove_party_member"](game_loses_track, app, "87")
saved_no_wanted = module.NO_WANTED_ON_ESCAPE
errors_before = len(ctx.errors)
module.NO_WANTED_ON_ESCAPE = True
getattr(sys, module.STATE_STORE_ATTR)["lawful_guard"] = BrokenGuard()
try:
    ctx.hooks["__main__:BattleEndManager.end_phase"](lambda self: None, Manager(app))
finally:
    module.NO_WANTED_ON_ESCAPE = saved_no_wanted
    getattr(sys, module.STATE_STORE_ATTR)["lawful_guard"] = None
check("手配度の見張りが投げても、逃げた試合で倒れた仲間を戻す",
      app.party.get("87") is jacob and "87" not in app.escaped_member_in_battle,
      (app.party, app.escaped_member_in_battle))
check("  → 見張りの失敗は1行残す",
      ctx.errors[errors_before:] == ["colosseum: cannot arm the lawfulness watch"],
      ctx.errors[errors_before:])
del ctx.errors[errors_before:]

print("負けて切り上げても手配されない")


class Area(object):
    id = "5"


module.ui.current_area = lambda app_: Area()
app.player.area_history = {"5": {"lawfulness": 45}}
battle = fall_in_arena(EscapeThroughEndPhase)
hook(lambda self: "checked", battle)
check("切り上げた直後はまだ下がっていない（ゲームは後の段で下げる）",
      app.player.area_history["5"]["lawfulness"] == 45)
app.player.area_history["5"]["lawfulness"] = 35      # ゲームが衛兵戦の罰として下げる
refresh = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
refresh(lambda self: "drawn", app)
check("画面が整った合図で、下がった分を戻す", app.player.area_history["5"]["lawfulness"] == 45,
      app.player.area_history)
app.player.area_history["5"]["lawfulness"] = 25
refresh(lambda self: "drawn", app)
check("戻したら見張りを閉じる（試合の外の罪は戻さない）",
      app.player.area_history["5"]["lawfulness"] == 25)

app.player.area_history = {"5": {"lawfulness": 45}}
battle = fall_in_arena(EscapeThroughEndPhase)
hook(lambda self: "checked", battle)
app.player.area_history["5"]["lawfulness"] = 60      # 払って軽くなった
refresh(lambda self: "drawn", app)
check("上がった側は触らない", app.player.area_history["5"]["lawfulness"] == 60)
for _ in range(module.LAWFUL_WATCH_SIGNALS + 2):
    refresh(lambda self: "drawn", app)
app.player.area_history["5"]["lawfulness"] = 10
refresh(lambda self: "drawn", app)
check("見張りは合図の回数で閉じる", app.player.area_history["5"]["lawfulness"] == 10)

print("自分で逃げた試合の手配度")


def sign_up():
    ctx.hooks["__main__:ColosseumMatchStart.execute"](
        lambda self, choice: None, Manager(app), "申し込む")
    app.in_colosseum_battle = 1
    app.escaped_member_in_battle = {}


def game_escape_lowering_lawfulness(self):
    """ゲーム自身の逃走（終わり方の中で下がる場合も確かめる）。"""
    app.player.area_history["5"]["lawfulness"] -= 10


app.player.area_history = {"5": {"lawfulness": 0}}
module.NO_WANTED_ON_ESCAPE = False
sign_up()
ctx.hooks["__main__:BattleEndManager.end_phase"](game_escape_lowering_lawfulness, Manager(app))
refresh(lambda self: "drawn", app)
check("設定を切っていれば、自分で逃げたぶんは素のまま下がる",
      app.player.area_history["5"]["lawfulness"] == -10, app.player.area_history)

module.NO_WANTED_ON_ESCAPE = True
app.player.area_history = {"5": {"lawfulness": 0}}
sign_up()
app.player.area_history["5"]["lawfulness"] = -10       # 終わり方より前に下がっていた場合
ctx.hooks["__main__:BattleEndManager.end_phase"](lambda self: None, Manager(app))
check("申し込む前の値に戻す（終わり方より前に下がっていても）",
      app.player.area_history["5"]["lawfulness"] == 0, app.player.area_history)
lines = io.open(os.path.join(OUT_DIR, module.LOG_BASENAME), encoding="utf-8").read()
check("逃げたぶんを戻したことが残る", "undid the drop from fleeing the match" in lines, lines[-400:])

app.player.area_history = {"5": {"lawfulness": 0}}
sign_up()
ctx.hooks["__main__:BattleEndManager.end_phase"](lambda self: None, Manager(app))
app.player.area_history["5"]["lawfulness"] = -10       # 画面が整う合図のころに下がる場合
refresh(lambda self: "drawn", app)
check("後の段で下がっても合図で戻す", app.player.area_history["5"]["lawfulness"] == 0)

app.player.area_history = {"5": {"lawfulness": 0}}
sign_up()
ctx.hooks["__main__:BattleEndInColosseum.end_phase"](lambda self: None, Manager(app))
app.player.area_history["5"]["lawfulness"] = 5          # 勝って +5
refresh(lambda self: "drawn", app)
app.player.area_history["5"]["lawfulness"] = -5         # その後に犯した罪
refresh(lambda self: "drawn", app)
check("勝った試合では手配度に触らない（その後の罪も戻さない）",
      app.player.area_history["5"]["lawfulness"] == -5)
module.NO_WANTED_ON_ESCAPE = False
app.in_colosseum_battle = 0

# 闘技場の外の戦闘で倒れた仲間には触らない（素のゲームどおり居なくなる）。
jacob = Member("ジェイコブ")
app.in_colosseum_battle = 0
app.party = {"player": app.player, "87": jacob}
ctx.hooks["__main__:InstantaleApp.remove_party_member"](game_loses_track, app, "87")
ctx.hooks["__main__:BattleEndManager.end_phase"](lambda self: None, Manager(app))
check("闘技場の外で倒れた仲間は戻さない", "87" not in app.party and jacob.location is None)

module.ui.classes = {"BattleEndManager": FakeEnd}

print("終わり方を起こせないとき")
module.ui.classes = {}
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
app.in_colosseum_battle = 1
app.player.current_hp = -20
result = hook(lambda self: "checked", Manager(app))
check("素の判定へ落とす", result == "checked", result)
check("それでもその一撃では死なない", app.player.current_hp == 1, app.player.current_hp)
check("WARN を残す",
      any("the battle goes on" in line for line in DEFEAT_LOG))
module.ui.classes = {"BattleEndManager": FakeEnd}

print("触らない場面")
ctx.hooks["__main__:ColosseumMatchStart.execute"](
    lambda self, choice: None, Manager(app), "申し込む")
app.in_colosseum_battle = 0
app.player.current_hp = -50
FakeEnd.made = []
check("闘技場の外の戦闘では助けない",
      hook(lambda self: "checked", Manager(app)) == "checked"
      and app.player.current_hp == -50 and not FakeEnd.made,
      (app.player.current_hp, FakeEnd.made))
app.in_colosseum_battle = 1
app.player.current_hp = 100
check("生きているうちは触らない",
      hook(lambda self: "checked", Manager(app)) == "checked"
      and app.player.current_hp == 100 and not FakeEnd.made,
      (app.player.current_hp, FakeEnd.made))
module.SURVIVE_DEFEAT = False

# -------------------------------------------------------------- 格を告げる
print("申し込む前に相手の格を告げる")
arena.config["current_phase"] = 4
# 逃げた・負けた後は、同じ段に前の相手が残る。申し込むと作り直されるので、口上は土地の難易度から見積もる
arena.config["enemy_data"] = {"4": {"data": {"name": "前の相手", "rank": 3}}}
saved_functions = sys.modules.get("scripts.functions")
sys.modules["scripts.functions"] = _types.SimpleNamespace(get_quest_difficulties=lambda _area, _world: [60, 62])
app.texts = []
result = ctx.hooks["__main__:EntryColosseumMatchManager.method"](
    lambda self: "spoken", Manager(app))
check("orig の戻りをそのまま返す", result == "spoken", result)
check("格の行が出る", app.texts and "次の相手は" in app.texts[-1], app.texts)
check("残っている前の相手の格（3）を告げない", app.texts and "駆け出し" not in app.texts[-1], app.texts)
check("レベル20 に格58 なら危ないと言う",
      app.texts and "命がいくつあっても" in app.texts[-1], app.texts)

module.SURVIVE_DEFEAT = True
app.texts = []
ctx.hooks["__main__:EntryColosseumMatchManager.method"](lambda self: None, Manager(app))
check("倒れてもゲームオーバーにしない設定なら、命の話をしない",
      app.texts and "担ぎ出される" in app.texts[-1] and "命" not in app.texts[-1], app.texts)
module.SURVIVE_DEFEAT = False

app.player.experience_level = 80
app.texts = []
ctx.hooks["__main__:EntryColosseumMatchManager.method"](
    lambda self: None, Manager(app))
check("釣り合っていれば普通の口上",
      app.texts and "命がいくつあっても" not in app.texts[-1], app.texts)
check("格の言い換えが入る（58 は歴戦の猛者）",
      app.texts and "歴戦の猛者" in app.texts[-1], app.texts)
app.texts = []
with ml.i18n.override("en"):
    ctx.hooks["__main__:EntryColosseumMatchManager.method"](
        lambda self: None, Manager(app))
check("英語では口上も格の言い換えも英語（lang/en.json。TECH.md §5.17）",
      app.texts == ["Receptionist: \"Your next opponent is a battle-hardened veteran. "
                    "Just right for testing your skill.\""], app.texts)
check("格の言い換えは原文で持つ（ログにも原文）", module.rank_word(58) == "歴戦の猛者")

module.ANNOUNCE_RANK = False
app.texts = []
ctx.hooks["__main__:EntryColosseumMatchManager.method"](
    lambda self: None, Manager(app))
check("切れば何も言わない", not app.texts, app.texts)
module.ANNOUNCE_RANK = True
if saved_functions is None:
    del sys.modules["scripts.functions"]
else:
    sys.modules["scripts.functions"] = saved_functions

print("闘技場でない施設・値が読めないとき")
app.player.location = Facility(name="宿J255", facility_type="inn", config={})
app.texts = []
ctx.hooks["__main__:EntryColosseumMatchManager.method"](
    lambda self: None, Manager(app))
check("宿屋では何も言わない", not app.texts, app.texts)
app.player.location = None
check("施設が無くても落ちない",
      generate(ctx, arena, 58)["difficulty"] == 58
      and hook(lambda self: "checked", Manager(app)) == "checked")
check("例外を漏らさない（通し）", not ctx.errors, ctx.errors)

print("試合で誰も死なない描写")
arena = Facility(config={"current_phase": 4, "enemy_data": {}})
app = App(Player(arena))
module, ctx, manifest = fresh(app)
battle_send = ctx.hooks["scripts.llm.llm_manager_battle:send_request"]
manager_send = ctx.hooks["scripts.llm.llm_manager:send_request_with_no_structure"]
summarizer = ctx.hooks["scripts.llm.llm_manager:colosseum_battle_summarizer"]
for target in module.NARRATION_SEND_TARGETS:
    check("包む: " + target, target in ctx.hooks)


def sent(hook, manager_name, message, by_keyword=False):
    """送り口の包みを1回通し、`orig` が受け取った message を返す。"""
    seen = {}

    def orig(*args, **kwargs):
        seen["message"] = args[1] if len(args) >= 2 else kwargs.get("message")
        return "reply"

    if by_keyword:
        hook(orig, manager_name=manager_name, message=message)
    else:
        hook(orig, manager_name, message)
    return seen["message"]


def ask():
    return [{"role": "system", "content": "審判"}, {"role": "user", "content": "手"}]


app.in_battle = app.in_colosseum_battle = 1
original = ask()
check("既定（OFF）では審判に足さない",
      sent(battle_send, "referee_player_attack_new_new", original) is original)

module.NONLETHAL_NARRATION = True
got = sent(battle_send, "referee_player_attack_new_new", original)
check("闘技場の審判の最後の user に足す",
      got[-1]["content"].endswith(module.NONLETHAL_NOTE) and got[0] == original[0], got)
check("呼び出し元の message は書き換えない", original == ask(), original)
check("敵の手の審判にも足す",
      module.NONLETHAL_MARK in sent(battle_send, "referee_enemy_new", ask())[-1]["content"])
check("keyword で渡されても足す",
      module.NONLETHAL_MARK in sent(battle_send, "referee_npc", ask(),
                                    by_keyword=True)[-1]["content"])
check("二重には足さない（別名の包みが重なったとき）",
      sent(battle_send, "referee_npc", got) is got)
check("審判以外には足さない",
      sent(battle_send, "conversation_starter", original) is original)

app.in_colosseum_battle = 0
check("依頼の戦闘の審判には足さない",
      sent(battle_send, "referee_player_attack_new_new", original) is original)
check("闘技場の外の要約（衛兵戦）には足さない",
      sent(manager_send, "guard_battle_summarizer", original) is original)
app.in_colosseum_battle = 1
escaped = sent(manager_send, "guard_battle_summarizer", ask())
check("闘技場で逃げた（負けて切り上げた）試合の締めには足す",
      escaped[-1]["content"].endswith(module.NONLETHAL_SUMMARY_NOTE), escaped)
app.in_colosseum_battle = 0

inside = {}


def summarize(*args, **kwargs):
    inside["message"] = sent(manager_send, "guard_battle_summarizer", ask())
    return "要約"


check("試合の要約は素通しで返る", summarizer(summarize, "闘技場", "街") == "要約")
check("試合の要約の頼み（衛兵戦の名前で送られる）には足す",
      module.NONLETHAL_MARK in inside["message"][-1]["content"], inside)
check("要約が終われば印は下りる", module.NONLETHAL_MARK not in
      sent(manager_send, "guard_battle_summarizer", ask())[-1]["content"])


def broken(*args, **kwargs):
    raise RuntimeError("boom")


try:
    summarizer(broken)
except RuntimeError:
    pass
check("要約が落ちても印は下りる",
      sent(manager_send, "guard_battle_summarizer", original) is original)
lines = io.open(os.path.join(OUT_DIR, module.LOG_BASENAME), encoding="utf-8").read()
check("足した回はログに残る",
      "nonlethal: referee_player_attack_new_new (referee)" in lines
      and "nonlethal: guard_battle_summarizer (summary)" in lines, lines)
check("例外を漏らさない（描写）", not ctx.errors, ctx.errors)

# ---------------------------------------------------------------- 主人公と同じ名前
print("相手の名前が主人公や仲間と重ならない")
arena = Facility(config={"current_phase": 0, "enemy_data": {}})
app = App(Player(arena))
app.player.name = "ロラン・ベルク"
ally = Player(arena)
ally.name = "リュウ"
app.party = {"player": app.player, "95": ally}
module, ctx, manifest = fresh(app)


def named(name):
    def orig(self, enemy_id):
        return {"type": "normal", "data": {"name": name, "rank": 30}}
    return ctx.hooks["__main__:ColosseumMatchStart.generate_enemy_data"](orig, Manager(app), "0")


check("主人公と同じ名前は改名する",
      named("ロラン・ベルク")["data"]["name"] == "ロラン・ベルクの名を騙る闘士")
check("中黒と空白の違いも同じ名前に数える",
      named("ロラン ベルク")["data"]["name"] != "ロラン ベルク")
check("仲間と同じ名前も改名する", named("リュウ")["data"]["name"] == "リュウの名を騙る闘士")
check("重ならない名前はそのまま", named("白金の騎士")["data"]["name"] == "白金の騎士")
check("改名を記録する", "same name as the party" in io.open(os.path.join(OUT_DIR, module.LOG_BASENAME), encoding="utf-8").read())
told = generate(ctx, arena, 30)["location"]
check("生成の頼みに一行の名前を伝える",
      "闘士の名前に 「ロラン・ベルク」「リュウ」 を使ってはならない" in told.description,
      told.description)
check("頼みに足した文は施設に残らない", "闘士の名前に" not in arena.description, arena.description)
check("足すのは1度だけ", module.with_note(told, "闘士の名前に X", "闘士の名前に") is told)

print("窓口 defeat: ゲームが末尾へ戻した主人公を先頭へ並べ直す")
app.party = {"95": ally, "player": app.player}
defeat._state()["removed_player"] = app.player
defeat._ensure_player_back(app)
check("主人公が一覧の先頭へ戻る", list(app.party) == ["player", "95"], list(app.party))
check("並べ直しを記録する", any("moved to the front" in line for line in DEFEAT_LOG), DEFEAT_LOG)

# ---------------------------------------------------------------- 日本語の字（前の版と同じ）
print("日本語の頼みに足す文は前の版（1.24.0 の英語対応の前）と同じ字")
#: 前の版の定数の字（`git show` で読んだ前の版の `NONLETHAL_NOTE` / `NONLETHAL_SUMMARY_NOTE` をそのまま写した）。
OLD_NONLETHAL_NOTE = (
    "\n\n【闘技場の試合】\n"
    "これは観客の前で行う闘技場の試合で、殺し合いではない。"
    "これは描写の言葉づかいだけの指示で、攻撃・ダメージ・効果の判定は普段どおり出すこと。"
    "試合の決着はゲームが体力で判定する。"
    "体力が残っている者を描写の中で倒したり、試合を止めたり、決着させたりしない"
    "（戦闘ログにそう書かれていても、体力が残っていれば試合は続いている）。"
    "体力が尽きた者も死なず、気を失う・降参する・膝をついて退く・担ぎ出されるなどして試合から退く。"
    "絶命・惨殺・致命傷・遺体の描写はしない。")
OLD_NONLETHAL_SUMMARY_NOTE = (
    "\n\n【闘技場の試合】\n"
    "これは観客の前で行う闘技場の試合で、殺し合いではない。"
    "敗れた者も死なず、気を失う・降参する・担ぎ出されるなどして退いた。"
    "絶命・惨殺・致命傷・遺体の描写はしない。")
check("審判の一文が前の版と同じ字", module.NONLETHAL_NOTE == OLD_NONLETHAL_NOTE)
check("要約の一文が前の版と同じ字", module.NONLETHAL_SUMMARY_NOTE == OLD_NONLETHAL_SUMMARY_NOTE)
check("印は前の版と同じ字", module.NONLETHAL_MARK == "【闘技場の試合】")
check("既出の闘士の一文が前の版と同じ字",
      module.variety_note(["黄金の断罪者、アウレリウス", "ヴィオラ"])
      == "この闘技場には既に 「黄金の断罪者、アウレリウス」「ヴィオラ」 が出場している。"
         "名前も出自も戦い方もこれらとは重ならない、別の闘士を作ること。")
check("頭の句は前の版と同じ字", module.note_head(module.VARIETY_NOTE) == module.VARIETY_HEAD == "この闘技場には既に"
      and module.note_head(module.OWN_NAMES_NOTE) == module.OWN_NAMES_HEAD == "闘士の名前に")

# ---------------------------------------------------------------- 英語表示
print("英語表示: 審判と要約の英語の頼みには英語の一文を足す")
arena = Facility(config={"current_phase": 4, "enemy_data": {}})
app = App(Player(arena))
module, ctx, manifest = fresh(app)
module.NONLETHAL_NARRATION = True
EN_BATTLE_SEND = "scripts.llm.english.llm_manager_battle:send_request"
EN_MANAGER_SEND = "scripts.llm.english.llm_manager:send_request_with_no_structure"
check("英語の送り口にも窓口が立つ", EN_BATTLE_SEND in ctx.hooks and EN_MANAGER_SEND in ctx.hooks, sorted(ctx.hooks))
EN_NOTE = module.t(module.NONLETHAL_TEXT, _lang="en")
EN_SUMMARY = module.t(module.NONLETHAL_SUMMARY_TEXT, _lang="en")
EN_MARK = module.t(module.NONLETHAL_MARK, _lang="en")


def en_ask():
    """英語の審判の頼みの実物の形（英語表示の実機の記録の見出し）。"""
    return [{"role": "system", "content": "You are the referee."},
            {"role": "user", "content": "【Overall Instructions】\n...\n【Combat Log So Far】\nThe blade falls."}]


check("英語の一文は英語の印で始まり、日本語を含まない",
      EN_NOTE.startswith(EN_MARK + "\n") and EN_SUMMARY.startswith(EN_MARK + "\n")
      and EN_MARK == "【Colosseum Match】"
      and not any("぀" <= ch <= "ヿ" for ch in EN_NOTE + EN_SUMMARY), (EN_NOTE, EN_SUMMARY))
app.in_battle = app.in_colosseum_battle = 1
got = sent(ctx.hooks[EN_BATTLE_SEND], "referee_player_attack_new_new", en_ask())
check("英語の審判の最後の user に、空行で区切って英語の一文を足す",
      got[-1]["content"] == en_ask()[-1]["content"] + "\n\n" + EN_NOTE, got[-1]["content"])
check("英語の頼みに日本語の一文は足さない", module.NONLETHAL_MARK not in got[-1]["content"])
check("英語の印があれば二重に足さない", sent(ctx.hooks[EN_BATTLE_SEND], "referee_npc", got) is got)
# 英語表示の試合の締めは、日本語用の関数のプロンプトを英語の送り口で送る（151_ が貸す）。
ja_body = [{"role": "user", "content": "【戦闘のログ】\nAll enemies defeated.\n"}]
escaped = sent(ctx.hooks[EN_MANAGER_SEND], "guard_battle_summarizer", ja_body)
check("英語の送り口の締めには英語の一文を足す（本文が日本語の関数の物でも）",
      escaped[-1]["content"] == ja_body[-1]["content"] + "\n\n" + EN_SUMMARY, escaped[-1]["content"])
same = sent(ctx.hooks["scripts.llm.llm_manager_battle:send_request"], "referee_player_attack_new_new", ask())
check("日本語の送り口は前と同じ日本語の一文", same[-1]["content"] == "手" + OLD_NONLETHAL_NOTE, same[-1]["content"])
app.in_colosseum_battle = 0
check("英語でも闘技場の外の審判には足さない",
      sent(ctx.hooks[EN_BATTLE_SEND], "referee_player_attack_new_new", en_ask())[-1]["content"]
      == en_ask()[-1]["content"])
check("例外を漏らさない（英語の描写）", not ctx.errors, ctx.errors)

print("英語表示: 相手を作る頼みに足す文と改名は英語")
CATALOG_PATH = os.path.join(RUNTIME_DIR, "mods", "331_facility_investment", "catalog.py")
_spec = importlib.util.spec_from_file_location("facility_investment_catalog_for_334", CATALOG_PATH)
catalog331 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog331)
for lang in ("ja", "en"):
    names = ["Morvane the Hollow Maw", "黄金の断罪者、アウレリウス"]
    check("331 と同じ一文（{}）".format(lang),
          module.variety_note(names, lang) == catalog331.arena_variety_note(names, lang),
          (module.variety_note(names, lang), catalog331.arena_variety_note(names, lang)))
    check("331 と同じ頭の句（{}）".format(lang),
          module.note_head(module.VARIETY_NOTE, lang) == catalog331.arena_variety_head(lang))
check("英語の一文",
      module.variety_note(["Morvane the Hollow Maw", "Ghast"], "en")
      == 'This colosseum has already featured "Morvane the Hollow Maw", "Ghast". '
         "Create a different fighter whose name, origin, and fighting style overlap with none of them.",
      module.variety_note(["Morvane the Hollow Maw", "Ghast"], "en"))
arena = Facility(name="The Maw", config={"current_phase": 2, "enemy_data": {
    "1": {"data": {"name": "Morvane the Hollow Maw", "rank": 30}}}},
    description="Crowspire's greatest entertainment is its pit.")
app = App(Player(arena))
app.player.name = "Veyra Ashgrove"
app.party = {"player": app.player}
module, ctx, manifest = fresh(app)
with ml.i18n.override("en"):
    told = generate(ctx, arena, 44)["location"].description
    renamed = named("Veyra Ashgrove")["data"]["name"]
check("英語のプロンプトには英語の一文を足す",
      told == "Crowspire's greatest entertainment is its pit.\n"
              'This colosseum has already featured "Morvane the Hollow Maw". '
              "Create a different fighter whose name, origin, and fighting style overlap with none of them.\n"
              'The fighter must not be named "Veyra Ashgrove" (these are the names of the challenger\'s party).',
      told)
check("英語の世界では改名も英語（施設に保存される名前）", renamed == "The False Veyra Ashgrove", renamed)
with ml.i18n.override("en"):
    varied = module.vary_location(arena, ["Morvane the Hollow Maw"], "en")
    check("英語の一文が入っていれば二重に足さない（331 が先に足した形）",
          module.vary_location(varied, ["Ghast"], "en") is varied)
check("日本語の一文は英語の一文の印にならない（言語ごとに見分ける）",
      module.vary_location(varied, ["Ghast"], "ja") is not varied)

print("英語表示: 151_ が足した英語の関数と日本語用の関数の両方を包んでも、組み直しは1回")
_fake_modules = {}
for _name, _fn in (("scripts.llm.llm_manager", lambda *a, **k: None),
                   ("scripts.llm.english.llm_manager", lambda *a, **k: None)):
    _module = sys.modules.get(_name)
    _fake_modules[_name] = _module
    _new = _types.ModuleType(_name)
    _new.colosseum_enemy_generator = _fn
    _new.colosseum_battle_summarizer = _fn
    sys.modules[_name] = _new
try:
    arena = Facility(config={"current_phase": 0, "enemy_data": {}})
    app = App(Player(arena))
    module, ctx, manifest = fresh(app)
    EN_GEN = "scripts.llm.english.llm_manager:colosseum_enemy_generator"
    check("英語の関数も包む", EN_GEN in ctx.hooks
          and "scripts.llm.english.llm_manager:colosseum_battle_summarizer" in ctx.hooks, sorted(ctx.hooks))
    module.RANK_START_SCALE = 0.5
    getattr(sys, module.STATE_STORE_ATTR)["window"] = None     # 前の節で開いた試合の窓（sys に残る）を閉じる
    seen = {}

    def game_generator(location=None, area=None, world=None, npc_difficulty_level=None):
        seen.update(location=location, difficulty=npc_difficulty_level)
        return {"data": {"name": "闘士", "rank": npc_difficulty_level}}

    def lent_generator(*args, **kwargs):
        """151_ の関数の形: 日本語用の（包まれた）関数を呼ぶ。"""
        return ctx.hooks["scripts.llm.llm_manager:colosseum_enemy_generator"](game_generator, *args, **kwargs)

    ctx.hooks[EN_GEN](lent_generator, arena, {"name": "街"}, {"name": "世界"}, 30)
    check("格の組み直しは1回（30 の半分の 15）", seen["difficulty"] == 15, seen)
    module.RANK_START_SCALE = 1.0
    check("例外を漏らさない（二重の包み）", not ctx.errors, ctx.errors)
finally:
    for _name, _module in _fake_modules.items():
        if _module is None:
            sys.modules.pop(_name, None)
        else:
            sys.modules[_name] = _module

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OK")
