# -*- coding: utf-8 -*-
"""902_city_case をゲーム抜きで通す。

    python tools/tests/test_wip_city_case.py

実機でしか分からないこと以外は、ここで確かめる。

  筋       … 役ごとの嘘の本数、嘘を崩す話が1つずつ在ること、犯人は3本・濃い容疑者は2本まで崩せること
  文       … 定型文が自分の検査を通ること、AI への指定に嘘かどうかが載らないこと
  控え     … 聞く・手に入れる・突きつける・口を閉ざす・覚え書き・名指しの判定・期限
  事件簿   … 信用の段と報酬、外した事件の真相が後から漏れること
  通し     … 偽のゲームで、依頼を受けてから名指し（自白・誤認）・打ち切りまで。人物と台帳が片付くこと
  LLM      … リクエストが分かれること、検査に落ちた1本だけ定型文になること、途切れた書き込みの続き
  名乗り   … mod.json の既定値とコードの定数が一致すること
"""
import ast
import re
import traceback
import importlib.util
import io
import json
import os
import random
import sys
import threading
import time
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
#: 控えと台帳の置き場（本番は配布フォルダ直下の `state/`）。
STATE_DIR = os.path.join(OUT_DIR, "state")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


def find_mod(suffix):
    # 普段は `tools/tests/` に居るので `runtime/mods` から探す。
    # 隣に `mod.json` が在るときはそちらを優先する。
    # MOD と同じフォルダへ置いた形（`local/` や `discontinued/` に居るあいだ）でも
    # そのまま走るようにしておく。
    here_manifest = os.path.join(HERE, "mod.json")
    if os.path.isfile(here_manifest):
        with io.open(here_manifest, encoding="utf-8") as fh:
            return HERE, os.path.join(HERE, json.load(fh)["entry"])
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


MOD_DIR, MOD = find_mod("_city_case")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
GUILD = "guild"
INN = "inn"
MARKET = "underworld_office"
EXIT_TEXT = "出る"


class PhaseSpec:
    def __init__(self, cls_name, args):
        self.cls_name = cls_name
        self.args = list(args)

    def to_dict(self):
        # **印は書かれない。**
        # これが残骸の重複を生む（`ui.Screen.prune_stale`）。
        return {"cls_name": self.cls_name, "args": list(self.args)}


class JustSetButtonToNormalPhase:
    def __init__(self, app, *args):
        self.app = app

    def execute(self, choice_text):
        return None


class ConversationStartManager:
    """会話を起こす側。**`300_` が実証した経路**（GAME.md §2.5）。"""

    def __init__(self, app, character_id):
        self.app = app
        self.character_id = character_id

    def execute(self, choice_text):
        self.app.conversations.append(self.character_id)
        return None


class ConversationEndManager:
    """会話を閉じる側。閉じた後に「分かったこと」が出る。"""

    def __init__(self, app, *args):
        self.app = app

    def execute(self, choice_text=""):
        return None


class MovePhaseManager:
    """施設の出口。**施設の選択肢である目印**として mod が spec で見る。"""

    def __init__(self, app, *args):
        self.app = app

    def execute(self, choice_text):
        return None


class Facility:
    def __init__(self, facility_id, name, facility_type, owner=None,
                 characters=()):
        self.id = facility_id
        self.name = name
        self.facility_type = facility_type
        self.owner = owner
        self.characters = list(characters)
        self.config = {"level_of_detail": 0}


class Node:
    def __init__(self, facilities):
        self.facilities = {f.id: f for f in facilities}


class Area:
    def __init__(self, area_id, name, facilities):
        self.id = area_id
        self.name = name
        self.nodes = {"0": Node(facilities)}


class Character:
    """ゲームの `scripts.characters.Character` の代役。

    ローダの `modnpc` はセーブの項目名の引数で直に組む（`modnpc.build`）ので、知らない引数も属性として受ける。
    """

    def __init__(self, id=None, name="", category="middle-aged man",
                 profile="素性のある人物。", personality="無口。", config=None, **rest):
        self.id = id
        self.name = name
        self.category = category
        self.profile = profile
        self.personality = personality
        self.config = dict(config) if isinstance(config, dict) else {
            "level_of_detail": 2, "is_player": False, "is_dead": False, "difficulty_level": 4}
        self.location = None
        for key, value in rest.items():
            setattr(self, key, value)


def crowd(character_id, name="混乱する村人たち"):
    """個人ではない登場人物。**犯人に選んではいけない。**

    実機で `混乱する村人たち` が犯人に選ばれた。
    世界には群衆や戦闘から生えた相手が混ざる。
    """
    return Character(character_id, name, category="crowd of villagers",
                     profile="", personality="")


class World:
    def __init__(self, areas, characters):
        self.name = "テスト世界"
        self.areas = areas
        self.characters = characters
        self.generated = []
        #: 既存 NPC の素データ。
        #: **MOD はここを見つけて書けなければならない。**
        self.npcs = {cid: {"name": c.name, "id": cid} for cid, c in characters.items()}

    #: World 自身が握る素データ（`save_data_dict` 相当）。
    #: **`app.world_dict` とは別物。**
    save = None

    def generate_character(self, character_id, character_value):
        """**セーブに在るデータを id で引いて `Character` を組む側。**

        世界に無い id を渡すと `KeyError`（実機で踏んだ）。
        だから MOD は先に `world_dict['npcs'][id]` へ書いてから呼ぶ。
        その順序を守っているかを、本物と同じ落ち方で検査する。
        """
        if GENERATE_FAILS["on"]:
            raise RuntimeError("generation is unavailable in this build")
        # **実機では `app.world_dict` とは別の辞書を読む**（実測）。
        # MOD が心当たりを全部書くことを検査したいので、
        # ここも World 自身が持つ辞書から引く。
        npcs = self.npcs
        if character_id not in npcs:
            raise KeyError(character_id)
        data = npcs[character_id]
        self.generated.append((character_id, data))
        GENERATED.append(data)
        if RENAMING["on"]:
            # 名前の重なりを直す MOD の再現: 作った瞬間に別の名前へ付け替える
            data["name"] = "付け替え{}".format(character_id)
        if COLLIDING_IDS["on"]:
            # **実行時の名簿に載らない実装**の再現。
            # 載らないと次の採番が進まず、2人目が1人目を上書きする（実機で3人とも
            # 47 になった）。
            return None
        self.characters[character_id] = Character(
            character_id, data.get("name", "?"),
            category=data.get("category", "middle-aged man"),
            profile=data.get("profile", ""),
            personality=data.get("personality", ""))
        return self.characters[character_id]


#: 主人公の名。控えの鍵（世界×主人公）に入る。
PLAYER_NAME = "テストプレイヤー"


class Player:
    def __init__(self, area, location):
        self.name = PLAYER_NAME
        self.current_area = area
        self.location = location
        self.gold = 1000


class InstantaleApp:
    def elapse_days(self, days):
        """ゲームの日送り。暦は世界に1つ（`world.days_elapsed`）。"""
        self.elapsed.append(days)
        self.world.days_elapsed = (getattr(self.world, "days_elapsed", 0) or 0) + days

    def __init__(self, world, player):
        self.world = world
        self.player = player
        # セーブそのもの。
        # **NPC を作る経路がここへ書く**（実セーブのキーに合わせてある。
        # `209_` の world survey より）。
        self.world_dict = {"npcs": {}, "areas": {}, "quests": {}}
        world.save = self.world_dict
        self.moved = []
        CURRENT_WORLD["world"] = world
        CURRENT_WORLD["ids"] = tuple(world.characters)
        self.buttons = []
        self.display_button_map = None
        self.to_display_buttons = []
        self.texts = []
        self.process_choice_calls = []
        self.conversations = []
        self.is_button_enabled = True
        self.is_adding_text = False
        self.saves = 0              # MOD のボタンの後に呼ばれた保存（事件の開始・決着・打ち切り）
        self.elapsed = []           # `elapse_days` に渡った日数
        self.is_popup_window_opened = False
        for flag in ("in_battle", "in_boss_battle", "in_colosseum_battle",
                     "in_conversation", "in_free_input",
                     "in_action_in_conversation", "in_shopping"):
            setattr(self, flag, False)

    def save_game(self):
        self.saves += 1

    def add_text(self, context):
        self.texts.append(context)

    def update_ui(self, *args):
        return None

    def process_choice(self, function, choice_text=""):
        self.process_choice_calls.append((type(function).__name__, choice_text))
        return function.execute(choice_text)

    def refresh_choice_buttons(self, reset_page=False):
        self.to_display_buttons = [entry["text"] for entry in self.buttons]

    def display_button_load(self, dt):
        return None

    # -- テスト用の道具 ----------------------------------------------------
    def facility_screen(self):
        self.buttons = [{"text": EXIT_TEXT,
                         "spec": PhaseSpec("MovePhaseManager", ["0", "1", "0"])}]
        self.refresh_choice_buttons()
        return self.buttons

    def labels(self):
        return [entry.get("text") for entry in self.buttons]

    def move_npc_to_facility(self, character_id, character_instance,
                             target_facility, target_node=None,
                             register_facility=True):
        """`302_` が実証した配置の経路。名簿に id を足す。"""
        self.moved.append((character_id, getattr(target_facility, "id", None)))
        target_facility.characters.append(character_id)

    def go(self, facility):
        self.player.location = facility


#: 生成が使えないビルドの再現（`generate_character` を失敗させる）。
GENERATE_FAILS = {"on": False}
#: 採番が進まない実装の再現（実機で踏んだ）。
COLLIDING_IDS = {"on": False, "value": "47"}
GENERATED = []
RENAMING = {"on": False}


def install_save_area_json():
    """`save_area_json.generate_npc` は**作る側ではなかった**（実測）。

    呼んでも `world_dict` にも `world.characters` にも何も現れない。
    MOD が誤ってこちらへ戻らないよう、
    呼ばれたら記録だけして何もしないものを置いておく（世界丸ごとを返すところまで本物どおり）。
    """
    module = types.ModuleType("save_area_json")
    calls = []

    def generate_npc(npc_data, world_dict, area_id, facility_id, job=""):
        calls.append((area_id, facility_id))
        return world_dict

    module.generate_npc = generate_npc
    module.calls = calls
    sys.modules["save_area_json"] = module
    return module


#: いま試している世界（偽の生成から触るため）。
CURRENT_WORLD = {"world": None, "ids": ()}
SAVE_AREA = install_save_area_json()

def install_fake_hud():
    name = "scripts.hud.new_hud"
    module = types.ModuleType(name)

    class InstanTaleHUD:
        def __init__(self):
            self.buttons = [types.SimpleNamespace(text="") for _ in range(4)]

    module.InstanTaleHUD = InstanTaleHUD
    sys.modules.setdefault("scripts.hud", types.ModuleType("scripts.hud"))
    sys.modules[name] = module


install_fake_hud()


# ---------------------------------------------------------------- mod を読む
def load_mod(name="city_case_mod"):
    """本番と同じ形（**パッケージとして**）読み込む（`_load_mod_file` と同じ）。

    `submodule_search_locations` を渡すのも、
    `exec_module` の**前に** `sys.modules` へ登録するのもローダと同じ。
    これが無いと mod の中の `from . import case` が落ちる。
    """
    spec = importlib.util.spec_from_file_location(
        name, MOD, submodule_search_locations=[os.path.dirname(MOD)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


mod = load_mod()
from instantale_modloader import modnpc
from instantale_modloader import state as loader_state

# 容疑者はローダの `modnpc` の人物。偽の環境で動くように、人物のクラスと保存の関所を据える
# （関所はゲームの `save_game` に当てるもので、偽の環境では立たない）。
sys.modules["scripts.characters"] = types.SimpleNamespace(Character=Character)
modnpc.gate_is_live = lambda: True
modnpc.registry().clear()
for _attr in (modnpc.INSTALLED_ATTR, modnpc.STORE_ATTR):
    if hasattr(sys, _attr):
        delattr(sys, _attr)
_modnpc_state = os.path.join(STATE_DIR, modnpc.STATE_DIRNAME)
if os.path.isdir(_modnpc_state):
    for _name in os.listdir(_modnpc_state):
        os.remove(os.path.join(_modnpc_state, _name))


def conversation_functions(module):
    """会話の頼み文の関数（引数の並びはリコンの署名）。ローダの `modnpc` は引数を名前で束ねる。"""
    def conversation_starter(messages, character_life_log, player, character_instance,
                             character_relationship, worldview, world_story, area_residency,
                             area_achievements):
        return None

    def conversation_facilitator(messages, character_life_log, player, character_instance, worldview,
                                 world_story, area_residency, area_achievements, response_list,
                                 negotiate_response_list, response_prompt_instruction, retrieved_knowledge,
                                 job_knowledge="", reply_only=False):
        return None

    def conversation_facilitator_after_retrieval(messages, character_life_log, player, character_instance,
                                                 worldview, world_story, area_residency, area_achievements,
                                                 response_list, response_prompt_instruction,
                                                 retrieved_knowledge):
        return None

    module.conversation_starter = conversation_starter
    module.conversation_facilitator = conversation_facilitator
    module.conversation_facilitator_after_retrieval = conversation_facilitator_after_retrieval
    return module


def install_conversation_module():
    module = conversation_functions(types.ModuleType("scripts.llm.llm_manager"))
    parent = sys.modules.setdefault("scripts", types.ModuleType("scripts"))
    llm_parent = sys.modules.setdefault("scripts.llm", types.ModuleType("scripts.llm"))
    llm_parent.llm_manager = module
    parent.llm = llm_parent
    sys.modules["scripts.llm.llm_manager"] = module


install_conversation_module()

#: ログは追記なので、この回に書かれた分だけを見るための起点。
_log_file = os.path.join(OUT_DIR, mod.LOG_BASENAME)
LOG_START = os.path.getsize(_log_file) if os.path.exists(_log_file) else 0

case_mod = sys.modules["city_case_mod.case"]
ledger_mod = sys.modules["city_case_mod.ledger"]
world_mod = sys.modules["city_case_mod.world"]
patterns_mod = sys.modules["city_case_mod.patterns"]
plot_mod = sys.modules["city_case_mod.plot"]
lines_mod = sys.modules["city_case_mod.lines"]
writer_mod = sys.modules["city_case_mod.writer"]
record_mod = sys.modules["city_case_mod.record"]
view_mod = sys.modules["city_case_mod.view"]
window_mod = sys.modules["city_case_mod.window"]

#: 事件の材料。
#: **本番と同じ経路で読む**（`patterns/*.json` → 足りない束は同梱）。
BOOK = patterns_mod.load(MOD_DIR, defaults=mod.BUILT_IN)
CAST_POOL = BOOK["cast"]

class FakeCtx(BaseCtx):
    api = 1
    version = "test"
    _seq = 0

    def __init__(self):
        self.hooks = {}
        self.mod_dir = MOD_DIR
        # 窓口に名乗る持ち主の名前（本物は apply() の間 MOD のフォルダ名）。
        self.mod_name = os.path.basename(MOD_DIR)
        # 注入の世代（本物の `ctx.generation`）。ローダの窓口（`talks`）は世代ごとに1回だけ包むので、
        # ここが同じ値だと作り直した ctx に包みが渡らない。
        FakeCtx._seq += 1
        self.generation = FakeCtx._seq
        self.config = {}
        self.errors = []

    def out_path(self, name):
        os.makedirs(OUT_DIR, exist_ok=True)
        return os.path.join(OUT_DIR, name)

    def logger(self, name, *, tag=None, stamp=True, label=None):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, tag=tag, stamp=stamp,
                                     label=label)

    #: `WorldStore` がフォルダを数えるのに見る（`own=False` の道）。
    state_dir = STATE_DIR

    def state_path(self, *parts):
        """永続データの置き場。本番と同じく out/ とは**別のフォルダ**にする。

        本番と同じく可変長で受ける。
        `WorldStore` は `state_path(フォルダ名, ファイル名)` の形で呼ぶ。
        """
        path = os.path.join(STATE_DIR, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def wrap(self, target, **kwargs):
        def decorator(fn):
            self.hooks[target] = fn
            return fn
        return decorator

    patch = wrap

    #: 注入し直されたか。
    #: 検証では常に「今の世代が現役」。
    #: 真を入れると、書き上がった素材を捨てて降りる側（`compose`）を通せる。
    superseded_now = False

    def superseded(self):
        return self.superseded_now

    def log(self, *args, **kwargs):
        return None

    def log_exc(self, *args, **kwargs):
        """**握り潰さない。**

        本番の `ctx.log_exc` はゲームを落とさないために例外を飲むが、
        検証で同じことをすると「何も起きない」だけが見えて原因が分からなくなる。
        ここでは必ず出す。
        """
        self.errors.append(args[0] if args else "")
        traceback.print_exc()

    def on_ready(self, fn, **kwargs):
        return True

    def setting(self, name, default=None):
        return getattr(mod, name, default)


def fresh_world():
    guild = Facility("1", "ギルド", GUILD, owner="10",
                     characters=["10", "20", "21", "22"])
    inn = Facility("2", "宿屋", INN, owner="11", characters=["11", "20"])
    market = Facility("3", "闇市", MARKET, owner="12", characters=["12", "21"])
    area = Area("0", "テストの町", [guild, inn, market])
    characters = {cid: Character(cid, "NPC" + cid)
                  for cid in ("10", "11", "12", "20", "21", "22")}
    world = World({"0": area}, characters)
    player = Player(area, guild)
    app = InstantaleApp(world, player)
    return app, {"guild": guild, "inn": inn, "market": market}


def install(ctx, app):
    """フックを本物と同じ順で当てる（`refresh` の前に挿す）。"""
    def refresh(reset_page=False):
        hook = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
        return hook(lambda self, rp=False: InstantaleApp.refresh_choice_buttons(
            self, rp), app, reset_page)
    return refresh


def press(ctx, app, text):
    """画面の文字列でボタンを押す（ゲームの `on_button_press` を通す）。"""
    for index, entry in enumerate(app.buttons):
        if entry.get("text") == text:
            hook = ctx.hooks["__main__:InstantaleApp.on_button_press"]
            return hook(lambda self, i, *a, **k: None, app, index)
    raise AssertionError("no button {!r} in {}".format(text, app.labels()))


def talk_to(ctx, app, npc_id):
    """その人物と会話する。**話しかけ方は問わない** ―
    こちらのボタンからでも、ゲーム本来の「会話する」からでも同じ経路。"""
    hook = ctx.hooks["scripts.llm.llm_manager:conversation_facilitator"]
    character = app.world.characters[npc_id]
    seen = {}

    def fake(*args, **kwargs):
        seen["args"], seen["kwargs"] = args, kwargs
        return None

    hook(fake, "m", "log", "p", character, "w", "s", "r", "a", [], [],
         "instr", "既存の知識")
    return seen


def greet(ctx, app, npc_id):
    """会話に**入るだけ**（第一声）。プレイヤーはまだ何も尋ねていない。

    実機ではこの後すぐ抜けられる。
    そのとき何も手に入らないことが要点。
    """
    hook = ctx.hooks["scripts.llm.llm_manager:conversation_starter"]
    character = app.world.characters[npc_id]
    seen = {}

    def fake(messages, *args, **kwargs):
        seen["messages"] = messages
        return None

    hook(fake, [{"role": "user", "content": "はじめまして"}],
         "log", "p", character, "rel", "w", "s", "a", "ach")
    return seen


def end_conversation(ctx, app):
    """会話を閉じる。**分かったことはここで出る。**

    相手の分からないマネージャ（`in_conversation_id` を持たない版）を模す。
    """
    hook = ctx.hooks["__main__:ConversationEndManager.execute"]
    manager = ConversationEndManager(app)
    return hook(lambda self, *a, **k: None, manager)


def end_conversation_with(ctx, app, npc_id):
    """**誰との**会話が閉じたのかが分かる版。

    実機の
    `ConversationEndManager.__init__(self, app, in_conversation_id, ...)` に合わせる。
    これがあると、印を付けた相手と閉じた会話が同じかを突き合わせられる。
    """
    hook = ctx.hooks["__main__:ConversationEndManager.execute"]
    manager = ConversationEndManager(app)
    manager.in_conversation_id = str(npc_id)
    return hook(lambda self, *a, **k: None, manager)


def press_mark(ctx, app, mark):
    """印でボタンを押す。

    根拠のボタンは文言が事件ごとに変わる（AI が書いた事実の文が入るうえ、
    長ければ畳まれる）ので、文字列では指せない。
    印は材料の id を持っているのでこちらで指す。
    """
    for index, entry in enumerate(app.buttons):
        if entry.get(mod.MARK) == mark:
            hook = ctx.hooks["__main__:InstantaleApp.on_button_press"]
            return hook(lambda self, i, *a, **k: None, app, index)
    raise AssertionError("no button marked {!r} in {}".format(
        mark, [(e.get("text"), e.get(mod.MARK)) for e in app.buttons]))

def refresh_for(ctx, app):
    """その app のボタンを組み直す（`install` を通していない場面で使う）。"""
    hook = ctx.hooks["__main__:InstantaleApp.refresh_choice_buttons"]
    return hook(lambda self, *a, **k: None, app)


def state_files(ctx, suffix):
    """`state/city_case/` に在る控えの場所（どの世界・周回のものも）。"""
    folder = os.path.join(STATE_DIR, mod.STATE_DIRNAME)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [os.path.join(folder, name) for name in names
            if name.endswith(suffix)
            and (suffix != ".json" or not name.endswith(mod.CAST_SUFFIX))]


def playthrough_of(world, player=PLAYER_NAME):
    """控えの鍵（世界×主人公）。MOD は `state.playthrough_key(app)` で同じものを引く。"""
    return world + loader_state.PLAYTHROUGH_SEP + player


def record_path(world, suffix=".json", player=PLAYER_NAME):
    """その周回の控え（`suffix` が `CAST_SUFFIX` なら台帳）の場所。"""
    return os.path.join(STATE_DIR, mod.STATE_DIRNAME, loader_state.world_filename(
        playthrough_of(world, player), suffix))


def read_record(path, kind):
    if not os.path.exists(path):
        return None
    data = json.loads(io.open(path, encoding="utf-8").read())
    return data if isinstance(data, kind) else None


def case_of(ctx):
    """いまの事件の控え。無ければ空の事件。

    検査は1世界・1人の主人公しか作らないので、その周回のファイルを名指しで読む。
    フォルダの先頭を拾うと、移す前の世界名だけの控えが残っていたときにそちらを読む。
    """
    data = read_record(record_path("テスト世界"), dict)
    return data if data is not None and "stage" in data else case_mod.empty()


def save_case(ctx, case, player=PLAYER_NAME):
    """控えを直に書く（古い控えを置いて読ませる検査で使う）。

    置き場所は控え自身が持つ世界名と、検査の主人公の名から決める。
    `app` はまだ無い時点で書くので、`state.playthrough_key` は使えない。
    `player=None` は周回の鍵へ切り替える前の、世界名だけの控えとして書く。
    """
    assert case.get("world"), case
    key = case["world"] if player is None else playthrough_of(case["world"], player)
    path = ctx.state_path(mod.STATE_DIRNAME, loader_state.world_filename(key))
    io.open(path, "w", encoding="utf-8").write(
        json.dumps(case, ensure_ascii=False, indent=2))
    # **プロセス側の棚も捨てる。** これは「MOD が動き出す前からディスクに在った
    # 控え」を作っている場面で、前の節が読んだキャッシュが残っていると
    # `WorldStore` はファイルを読み直さない（`load` は覚えたものを返す）。
    if hasattr(sys, mod.STORE_ATTR):
        delattr(sys, mod.STORE_ATTR)
    return path


def case_of_world(ctx, world, player=PLAYER_NAME):
    """世界と主人公を名指しして控えを読む（複数の世界・周回を並べる検査で使う）。"""
    data = read_record(record_path(world, player=player), dict)
    return data if data is not None else case_mod.empty()


def cast_of(ctx, player=PLAYER_NAME):
    """この MOD が作った NPC の台帳（周回ごとに1ファイル）。"""
    data = read_record(record_path("テスト世界", mod.CAST_SUFFIX, player), list)
    return data if data is not None else []


def drop_other_playthroughs(world):
    """`STATE_DIR` のどのフォルダからも、`world` の別の主人公の周回のファイルを消す。

    `out/test/state` は他の検査と共有で、他の検査の主人公の周回が残っている。
    在ると、世界名だけの控えは移されない（ローダの `WorldStore.adopt`）。
    この検査の主人公の事件と台帳は残す。
    """
    own = playthrough_of(world)
    for folder in os.listdir(STATE_DIR):
        path = os.path.join(STATE_DIR, folder)
        if not os.path.isdir(path):
            continue
        for name in os.listdir(path):
            if name.startswith(world + loader_state.PLAYTHROUGH_SEP) \
                    and name not in (loader_state.world_filename(own),
                                     loader_state.world_filename(own, mod.CAST_SUFFIX)):
                os.remove(os.path.join(path, name))


def clean_record(ctx):
    """控えと台帳の両方を消す。**節どうしを独立させる。**

    台帳（`<世界>×<主人公>.cast.json`）も消さないと、
    前の節が作って決着させずに放り出したキャストが残り、後の節の検査に混ざる。
    実際に混ざった。

    **`WorldStore` のキャッシュも捨てる。** ファイルだけ消しても、
    控えはプロセス側の棚（`mod.STORE_ATTR`）に残っていて次の節から見える。
    """
    for path in state_files(ctx, ".json") + state_files(ctx, mod.CAST_SUFFIX):
        os.remove(path)
    if hasattr(sys, mod.STORE_ATTR):
        delattr(sys, mod.STORE_ATTR)


def book_of_playthrough(ctx):
    """事件簿（周回ごとに1ファイル）。無ければ空。"""
    data = read_record(record_path("テスト世界", mod.RECORD_SUFFIX), dict)
    return data if data is not None else record_mod.empty()


def rules_for(axes):
    talk = BOOK["talk"]
    return {"night": BOOK["night"], "ties": talk["ties"],
            "secrets": talk["secrets"], "axes": axes, "talk": talk}


# ================================================================== 筋
print("[筋] 役ごとの嘘の本数と、嘘を崩す話が条件どおりに組まれる")
rng = random.Random(902)
TRIED = 0
for count, venues, shop in ((4, 3, True), (4, 2, False), (3, 2, True), (3, 1, False), (5, 3, True), (6, 3, True)):
    bad, unreachable, short = [], 0, 0
    for _round in range(200):
        axes = patterns_mod.draw_axes(BOOK, rng, patterns_mod.axes_wanted(count))
        rules = rules_for(axes)
        drawn, _why = plot_mod.draw(rng, count, venues, shop, rules)
        if drawn is None:
            short += 1
            continue
        TRIED += 1
        bad += plot_mod.check(drawn, rules)
        if plot_mod.breaks_for(drawn, drawn["culprit"], plot_mod.LIES_CULPRIT) is None \
                or plot_mod.breaks_for(drawn, drawn["heavy"], plot_mod.LIES_HEAVY) is None:
            unreachable += 1
        for who in range(count):
            lies = len(plot_mod.lies_of(drawn, who))
            want = 3 if who == drawn["culprit"] else 2 if who == drawn["heavy"] else 1
            if lies != want:
                bad.append("lies {} != {}".format(lies, want))
    label = "{}人・施設{}・店{}".format(count, venues, "あり" if shop else "なし")
    check("{}: 200回とも組める".format(label), short == 0, short)
    check("{}: 検算に落ちる筋が出ない".format(label), not bad, bad[:3])
    check("{}: 犯人は3本、濃い容疑者は2本まで崩せる".format(label), unreachable == 0, unreachable)
check("2人では組まない", plot_mod.lay(rng, 2, 2, True, rules_for(BOOK["axes"][:1]))[0] is None)

print("\n[筋] 言い直しで別の事情を語るか濁すかは、役で変わらない")
told = {True: [0, 0], False: [0, 0]}
kinds_ok, named = True, 0
for _round in range(600):
    axes = patterns_mod.draw_axes(BOOK, rng, patterns_mod.axes_wanted(4))
    drawn, _why = plot_mod.draw(rng, 4, 3, True, rules_for(axes))
    for who, slot in plot_mod.lies_of(drawn):
        row = told[who == drawn["culprit"]]
        row[0] += 1
        row[1] += 1 if drawn["statements"][who][slot].get("secret") else 0
    kinds = [row["tie"]["tie"] for row in drawn["statements"]]
    kinds_ok = kinds_ok and len(set(kinds)) == 4
    for card in drawn["cards"]:
        if card["kind"] == plot_mod.WORD and not card.get("tie") and not card.get("axis"):
            named += 1
rates = {key: row[1] / float(row[0]) for key, row in told.items()}
check("犯人の嘘にも別の事情が付く", told[True][1] > 0, told)
check("別の事情が付く割合は、犯人と無実の者で同じ（差 0.05 未満）",
      abs(rates[True] - rates[False]) < 0.05, rates)
check("濁す言い直しも両方に出る", 0.2 < 1 - rates[True] < 0.5 and 0.2 < 1 - rates[False] < 0.5, rates)
check("関わりの供述は、人物ごとに別の種類を否定する", kinds_ok)
check("言い直しから出る話は、関わりの種類か特徴1つで相手を言う", named == 0, named)

# ================================================================== 文
print("\n[文] 定型文は自分の検査を通り、AI への指定は嘘かどうかを載せない")
axes = patterns_mod.draw_axes(BOOK, rng, 3)
rules = rules_for(axes)
drawn, _why = plot_mod.draw(rng, 4, 3, True, rules)
NAMES = ["魚売りのトーゴ", "門番あがりのノラ", "流れ者のミレイユ", "薬売りのハシム"]
VENUES = {0: "潮見亭", 1: "鉄槌の鍛冶場", 2: "ゴードン雑貨店"}
words, _facts, hints, _looks, shorts = patterns_mod.tables_for(axes)
composed = lines_mod.compose(drawn, rules, rng, NAMES, VENUES, "焼けた小屋の持ち主", "灯り用の油", words)
dropped, shapes = [], set()
for who in range(4):
    orders = lines_mod.orders_for(drawn, rules, who, NAMES, VENUES, "焼けた小屋の持ち主", "灯り用の油", composed,
                                  hints, ("男", "女"))
    shapes.add(json.dumps({slot: {part: sorted(orders[slot][part]) for part in orders[slot]}
                           for slot in orders}, sort_keys=True))
    for slot in lines_mod.SLOTS:
        for part, key in (("say", "text"), ("back", "retort")):
            why = lines_mod.accept(composed["statements"][who][slot][key], orders[slot][part])
            if why:
                dropped.append((who, slot, part, why))
check("定型文の供述と言い直しが検査を通る", not dropped, dropped)
check("指定の形は嘘をつく者も正直な者も同じ", len(shapes) == 1, shapes)
check("指定に嘘かどうかの項目が無い",
      "lie" not in json.dumps(lines_mod.orders_for(drawn, rules, 0, NAMES, VENUES, "v", "i", composed)))
fact_orders = lines_mod.fact_orders(drawn, rules, NAMES, VENUES, {}, "灯り用の油", composed, hints, ("男", "女"))
check("施設の主と店の主の話の定型文が検査を通る",
      all(lines_mod.accept(order["mean"], order) is None for order in fact_orders),
      [(o["id"], lines_mod.accept(o["mean"], o)) for o in fact_orders])
check("言い直しから出る話は AI に頼まない",
      {o["id"] for o in fact_orders} == {c["id"] for c in drawn["cards"] if c["kind"] != plot_mod.WORD})
check("どの話も容疑者を名指ししない",
      all(not any(name in text for name in NAMES) for text in composed["cards"].values()),
      composed["cards"])
check("言い直しの指定は、どの容疑者の名前も入れさせない",
      all(not any(name in orders_x[slot]["back"]["must"] for name in NAMES)
          and all(name in orders_x[slot]["back"]["avoid"] for i, name in enumerate(NAMES) if i != who_x)
          for who_x in range(4)
          for orders_x in [lines_mod.orders_for(drawn, rules, who_x, NAMES, VENUES, "v", "灯り用の油", composed,
                                                hints, ("男", "女"))]
          for slot in lines_mod.SLOTS))
voice = writer_mod.build_voice_prompt({"name": NAMES[0], "job": "魚売り", "profile": "p", "personality": "q"},
                                      lines_mod.orders_for(drawn, rules, 0, NAMES, VENUES, "v", "灯り用の油", composed))
check("1人ぶんのプロンプトに別の容疑者の供述が載らない",
      all(composed["statements"][other][slot]["text"] not in voice or
          composed["statements"][other][slot]["text"] in composed["statements"][0][slot]["text"]
          for other in (1, 2, 3) for slot in ("place",)), voice[:200])
good_voice = {}
for slot in lines_mod.SLOTS:
    good_voice[slot] = composed["statements"][0][slot]["text"]
    good_voice[slot + "_back"] = composed["statements"][0][slot]["retort"]
good_voice.update(miss="何の話だ", confession="……やったのは自分だ")
orders0 = lines_mod.orders_for(drawn, rules, 0, NAMES, VENUES, "焼けた小屋の持ち主", "灯り用の油", composed)
check("検査を通った項目は全部読む", len(writer_mod.read_voice(good_voice, orders0)) == 8)
leaky = dict(good_voice, place=good_voice["place"] + " " + NAMES[1] + "も居た")
got = writer_mod.read_voice(leaky, orders0)
check("別の容疑者に触れた1本だけ落とす", "place" not in got and len(got) == 7, sorted(got))
outside = dict(good_voice, place=good_voice["place"] + " 正しくはその建物の近くを歩いていた")
got = writer_mod.read_voice(outside, orders0)
check("居場所を施設の外へ言い換えた1本は落とす（主の話と食い違わなくなる）",
      "place" not in got and len(got) == 7, sorted(got))
tie_ids = {tie["id"]: tie for tie in BOOK["talk"]["ties"]}
own_tie = drawn["statements"][0]["tie"]["tie"]
other_tie = next(tie for tie in BOOK["talk"]["ties"] if tie["id"] != own_tie)
swapped = dict(good_voice, tie=other_tie["deny"].format(victim="焼けた小屋の持ち主"))
got = writer_mod.read_voice(swapped, orders0)
check("関わりの供述が別の種類の否定に変わった1本は落とす", "tie" not in got and len(got) == 7, sorted(got))
vague = dict(good_voice, tie="焼けた小屋の持ち主とは関わりが無い")
got = writer_mod.read_voice(vague, orders0)
check("関わりの供述から種類の語が消えた1本は落とす", "tie" not in got and len(got) == 7, sorted(got))
all_words, _f, all_hints, _l, _s = patterns_mod.tables_for(BOOK["axes"])
check("特徴の語は、認める語のどれかを含む（定型文が自分の検査に落ちない）",
      all(any(hint in all_words[key] for hint in all_hints.get(key, ())) for key in all_words),
      [key for key in all_words if not any(hint in all_words[key] for hint in all_hints.get(key, ()))])
check("関わりの種類は否定の文に見分ける語を持つ",
      all(any(hint in tie["deny"] for hint in tie["hints"]) and "{name}" not in tie["fact"]
          for tie in tie_ids.values()), tie_ids)

# ================================================================== 控え
print("\n[控え] 聞く・手に入れる・突きつける・名指しする")


def mini_case():
    """犯人 a（3本とも嘘）、濃い容疑者 b（居場所と品が嘘）、c（関わりだけ嘘）。"""
    def st(place, tie, means, venue="inn"):
        return [{"slot": "place", "text": "p", "lie": place, "retort": "rp", "venue": venue},
                {"slot": "tie", "text": "t", "lie": tie, "retort": "rt", "venue": None},
                {"slot": "means", "text": "m", "lie": means, "retort": "rm", "venue": None}]
    suspects = [{"id": "a", "tell": "", "miss": "何だ", "confession": "やった", "statements": st(True, True, True)},
                {"id": "b", "tell": "", "miss": "何だ", "confession": "", "statements": st(True, False, True)},
                {"id": "c", "tell": "", "miss": "何だ", "confession": "", "statements": st(False, True, False, "bar")}]
    cards = [{"id": "k1", "kind": "venue", "text": "宿の様子", "source": "宿", "owner": "11", "venue": "inn",
              "breaks": [["a", "place"], ["b", "place"]], "giver": None},
             {"id": "k2", "kind": "sale", "text": "店の話", "source": "店", "owner": "12", "venue": "shop",
              "breaks": [["b", "means"]], "giver": None},
             {"id": "k3", "kind": "word", "text": "a の関わり", "source": "b", "owner": None, "venue": None,
              "breaks": [["a", "tie"]], "giver": ["b", "place"]},
             {"id": "k4", "kind": "word", "text": "a の品", "source": "b", "owner": None, "venue": None,
              "breaks": [["a", "means"]], "giver": ["b", "means"]},
             {"id": "k5", "kind": "word", "text": "c の関わり", "source": "a", "owner": None, "venue": None,
              "breaks": [["c", "tie"]], "giver": ["a", "place"]}]
    return case_mod.build("テスト世界", "0", "a", suspects, cards, 500, day=1, deadline_days=10)


c1 = mini_case()
check("組んだ直後は進行中", case_mod.is_active(c1) and c1["form"] == case_mod.FORM)
check("供述を聞く前は、施設の様子の話は出ない", [c["id"] for c in case_mod.offered_by(c1, "11")] == [])
check("店の話は供述を聞く前でも出る", [c["id"] for c in case_mod.offered_by(c1, "12")] == ["k2"])
check("聞いていない相手には突きつけられない",
      case_mod.present(c1, "k2", "b", "means", day=1)["result"] == "void")
check("供述を聞く", case_mod.hear(c1, "c") and not case_mod.hear(c1, "c"))
check("別の施設を挙げた供述では、宿の話は出ない", case_mod.offered_by(c1, "11") == [])
case_mod.hear(c1, "a")
case_mod.hear(c1, "b")
check("宿を挙げた供述を聞くと、宿の主の話が出る", [c["id"] for c in case_mod.offered_by(c1, "11")] == ["k1"])
check("持っていない話は突きつけられない", case_mod.present(c1, "k1", "a", "place", day=1)["result"] == "void")
case_mod.obtain(c1, "k1")
case_mod.obtain(c1, "k2")
check("手に入れた話は持ち主からもう出ない", case_mod.offered_by(c1, "11") == [])
out = case_mod.present(c1, "k1", "c", "place", day=1)
check("正直な供述には効かない（的外れ）", out["result"] == "miss" and out["retort"] == "何だ", out)
check("的外れは警戒を上げる", case_mod.suspect_by_id(c1, "c")["alarm"] == 1 and c1["misses"] == 1)
out = case_mod.present(c1, "k1", "b", "place", day=1)
check("嘘の供述は崩れ、言い直しから話が出る",
      out["result"] == "broken" and out["retort"] == "rp" and out["gained"]["id"] == "k3", out)
check("崩れた供述にはもう突きつけられない", case_mod.present(c1, "k1", "b", "place", day=1)["result"] == "void")
own = case_mod.OWN
check("話を1つ置いただけでは、相手が誰でも名指しは通らない",
      case_mod.judge(c1, "b", {"place": own}) == case_mod.THIN and case_mod.judge(c1, "a", {"tie": "k3"}) == case_mod.THIN)
check("持っていない話・別の枠の話・施設の主の人数の話は、置いた数に入らない",
      case_mod.placed_well(c1, "b", {"place": own, "tie": "k5", "means": "k3"}) == {"place": own}
      and case_mod.placed_well(c1, "b", {"means": "k1"}) == {} and case_mod.proof_slot(case_mod.card_by_id(c1, "k1")) is None)
case_mod.present(c1, "k2", "b", "means", day=1)
check("2本崩した無実の者を名指しすると誤認",
      case_mod.judge(c1, "b", {"place": own, "means": "k2"}) == case_mod.MISTAKEN
      and case_mod.right_ones(c1, "b", {"place": own, "means": "k2"}) == [])
out = case_mod.present(c1, "k1", "a", "place", day=1)
check("犯人の供述も、無実の者の供述と同じ形で崩れる", set(out) == {"result", "slot", "retort", "gained", "silenced"}, out)
check("犯人でも、合っている話が1つでは言い逃れられる",
      case_mod.judge(c1, "a", {"place": own, "means": "k2"}) == case_mod.MISTAKEN)
check("供述を崩していなくても、合う話を2つ置けば当たる",
      case_mod.judge(c1, "a", {"place": own, "tie": "k3"}) == case_mod.SOLVED)
case_mod.present(c1, "k3", "a", "tie", day=1)
out = case_mod.present(c1, "k4", "a", "means", day=1)
check("3本崩しても、問い詰めの場では自白しない", out["result"] == "broken" and out["retort"] == "rm", out)
FULL = {"place": own, "tie": "k3", "means": "k4"}
check("3つとも合うのは犯人だけ", case_mod.right_ones(c1, "a", FULL) == ["place", "tie", "means"]
      and case_mod.right_ones(c1, "b", FULL) == [])
c_o = mini_case()
c_o["crime_band"] = 1
for who_o, span_o in (("a", [0, 1]), ("b", [1, 1]), ("c", [0, 0])):
    case_mod.statement(c_o, who_o, "place")["span"] = span_o
check("聞いていない相手の言い分は「機会」に置けない", not case_mod.open_at_crime(c_o, "c"))
for who_o in ("a", "b", "c"):
    case_mod.hear(c_o, who_o)
check("事件の刻に居たと言う施設が崩れていなければ、「機会」に置けない", not case_mod.open_at_crime(c_o, "a"))
check("事件の刻のことを言っていない者は、崩さなくても置ける", case_mod.open_at_crime(c_o, "c"))
case_mod.obtain(c_o, "k1")
case_mod.present(c_o, "k1", "b", "place", day=1)
check("崩した居場所の供述は、無実の者のものでも置ける", case_mod.open_at_crime(c_o, "b"))
check("覚え書きは押すたびに ？・○・×・無し と変わる",
      [case_mod.next_mark(c_o, "a") for _n in range(5)] == ["?", "o", "x", None, "?"] and c_o["marks"] == {"a": "?"})
c_b = mini_case()
case_mod.hear(c_b, "a")
case_mod.statement(c_b, "a", "place")["back"] = "bar"
check("言い直しで言った施設は、崩れるまで行き先に出ない", "bar" not in case_mod.named_venues(c_b))
case_mod.statement(c_b, "a", "place")["broken"] = True
check("崩れたら、言い直しで言った施設も行き先に入る", case_mod.named_venues(c_b) == {"inn", "bar"})
check("無実の者は3本に届かない", all(sum(1 for e in s["statements"] if e["lie"]) < 3
                               for s in c1["suspects"] if s["id"] != "a"))
c2 = mini_case()
case_mod.hear(c2, "c")
case_mod.obtain(c2, "k2")
for _n in range(case_mod.ALARM_LIMIT - 1):
    case_mod.present(c2, "k2", "c", "tie", day=3)
check("上限の手前では口を閉ざさない", case_mod.can_confront(c2, "c", 3))
out = case_mod.present(c2, "k2", "c", "tie", day=3)
check("的外れを重ねると、その日は口を閉ざす", out["silenced"] and not case_mod.can_confront(c2, "c", 3), out)
check("日が替わればまた話す", case_mod.SILENT_DAYS == 1 and case_mod.can_confront(c2, "c", 4))
check("期限の前は動かない", not case_mod.strike_due(c2, 10) and case_mod.days_left(c2, 4) == 7)
check("期限が来たら犯人がもう一度動く",
      case_mod.strike_due(c2, 11) and case_mod.strike(c2, 11, 10) == 1 and c2["deadline"] == 21)
check("前の形の控えは進行中と見なさない",
      case_mod.is_stale({"stage": case_mod.INVESTIGATING, "clues": []})
      and not case_mod.is_active({"stage": case_mod.INVESTIGATING, "clues": []}))

# ================================================================== 事件簿
print("\n[事件簿] 信用の段・報酬・後から漏れる真相")
rb = record_mod.empty()
check("最初はよそ者で等倍", record_mod.rank_of(rb)["name"] == "よそ者" and record_mod.reward_for(500, rb) == 500)
check("期限を過ぎるたびに報酬が減り、下限で止まる",
      record_mod.reward_for(500, rb, 1) == 400 and record_mod.reward_for(500, rb, 9) == 200)
case_mod.close(c1, "a", case_mod.SOLVED, case_mod.CONFESSED, FULL)
check("決着の控えに、置いた話と合っていた枠が残る", c1["placed"] == FULL and len(c1["right"]) == 3)
entry, change = record_mod.add(rb, c1, {"a": "甲", "b": "乙", "c": "丙"}, day=5, reward=500, town="町")
check("自白させると信用が上がる", change == record_mod.GAIN_CONFESSED and rb["trust"] == change, rb)
check("段が上がると報酬に倍率が掛かる", record_mod.rank_of(rb)["index"] == 1 and record_mod.reward_for(500, rb) == 550)
check("当てた事件の真相は最初から見える", record_mod.revealed(entry, 5))
c3 = mini_case()
case_mod.close(c3, "b", case_mod.MISTAKEN, case_mod.ACCUSED)
entry, change = record_mod.add(rb, c3, {"a": "甲", "b": "乙", "c": "丙"}, day=6, reward=0)
check("誤認は信用が下がる", change == -record_mod.LOSS_MISTAKEN and rb["trust"] == 1, rb["trust"])
check("外した事件の真相は日数が経ってから",
      not record_mod.revealed(entry, 6) and record_mod.revealed(entry, 6 + record_mod.REVEAL_DAYS))
rows = view_mod.record_rows(rb, 6)
check("画面の中身も、漏れる前は真犯人を出さない",
      not any(s["culprit"] for s in rows[0]["suspects"]) and any(s["culprit"] for s in rows[1]["suspects"]), rows)
check("信用は 0 より下がらない",
      record_mod.add(record_mod.empty(), c3, {}, day=1)[1] < 0 and record_mod.trust_of({"trust": -5}) == 0)
shown = view_mod.build(c2, rb, names={"a": "甲", "b": "乙", "c": "丙"}, day=4)
HIDDEN_WORDS = ('"lie"', "breaks", "real", "culprit\": true")
def leaks(model):
    """画面の中身のうち、進行中の事件の部分に混ざってはならない語。"""
    said = json.dumps({key: value for key, value in model.items() if key != "records"}, ensure_ascii=False)
    return [word for word in HIDDEN_WORDS if word in said]


check("画面の中身に、嘘かどうかと崩す先と本当の居場所が入らない", leaks(shown) == [], leaks(shown))
check("名指しの画面の中身にも入らない",
      leaks(view_mod.build(c2, rb, names={"a": "甲", "b": "乙", "c": "丙"}, day=4, naming=True)) == [])
check("聞いていない相手の供述は画面に出さない",
      [len(row["statements"]) for row in shown["suspects"]] == [0, 0, 3], shown["suspects"])

# ================================================================== 画面
print("\n[画面] 手帳・問い詰め・事件簿を代用の部品で組み、押下の流れを通す")


class FakeCanvas:
    def __init__(self, nested=True):
        if nested:
            self.before, self.after = FakeCanvas(False), FakeCanvas(False)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeWidget:
    """Kivy の部品の代わり。渡された属性を持ち、子と bind を覚えるだけ。"""

    def __init__(self, **kwargs):
        self.children, self.binds, self.canvas = [], {}, FakeCanvas()
        self.x = self.y = 0
        self.width = self.height = 100
        self.pos, self.size, self.texture_size = (0, 0), (100, 100), (10, 10)
        self.text, self.text_size, self.padding = "", (None, None), 0
        self.font_name, self.font_size, self.outline_width = "", 1, None
        self.__dict__.update(kwargs)

    def add_widget(self, widget):
        self.children.append(widget)

    def clear_widgets(self):
        self.children = []

    def bind(self, **kwargs):
        for name, fn in kwargs.items():
            self.binds.setdefault(name, []).append(fn)

    def setter(self, name):
        return lambda _widget, value: setattr(self, name, value)

    def texture_update(self):
        return None

    def open(self):
        self.opened = True

    def dismiss(self):
        self.opened = False
        for fn in self.binds.get("on_dismiss", []):
            fn(self)

    def fire(self, name="on_release"):
        for fn in list(self.binds.get(name, [])):
            fn(self)


class FakeShape:
    def __init__(self, *args, **kwargs):
        self.pos, self.size, self.rectangle = (0, 0), (0, 0), (0, 0, 0, 0)
        self.__dict__.update(kwargs)


def install_fake_widgets():
    names = {"kivy.uix.label": ["Label"], "kivy.uix.boxlayout": ["BoxLayout"], "kivy.uix.gridlayout": ["GridLayout"],
             "kivy.uix.scrollview": ["ScrollView"], "kivy.uix.button": ["Button"], "kivy.uix.modalview": ["ModalView"],
             "kivy.uix.widget": ["Widget"], "kivy.uix.anchorlayout": ["AnchorLayout"], "kivy.uix.image": ["Image"]}
    made = ["kivy", "kivy.uix"]
    sys.modules["kivy"] = types.ModuleType("kivy")
    sys.modules["kivy.uix"] = types.ModuleType("kivy.uix")
    for module_name, classes in names.items():
        module = types.ModuleType(module_name)
        for cls in classes:
            setattr(module, cls, type(cls, (FakeWidget,), {}))
        sys.modules[module_name] = module
        made.append(module_name)
    behaviors = types.ModuleType("kivy.uix.behaviors")
    behaviors.ButtonBehavior = type("ButtonBehavior", (object,), {})
    graphics = types.ModuleType("kivy.graphics")
    graphics.Color = graphics.Rectangle = graphics.Line = FakeShape
    utils = types.ModuleType("kivy.utils")
    utils.escape_markup = lambda text: str(text).replace("[", "&bl;").replace("]", "&br;")
    clock = types.ModuleType("kivy.clock")
    clock.Clock = types.SimpleNamespace(create_trigger=lambda fn, _delay=0: (lambda *a: fn()),
                                        schedule_once=lambda fn, _delay=0: fn(0))
    core, core_text = types.ModuleType("kivy.core"), types.ModuleType("kivy.core.text")
    # 折り返しの組み（`panels.kinsoku`）が字の幅を測る部品。幅 0 と答えるので、文は折り返されない。
    core_text.Label = type("Label", (), {"__init__": lambda self, **_kw: None, "get_extents": lambda self, _text: (0, 0)})
    for module in (behaviors, graphics, utils, clock, core, core_text):
        sys.modules[module.__name__] = module
        made.append(module.__name__)
    return made


def walk(widget):
    yield widget
    for child in getattr(widget, "children", []):
        for found in walk(child):
            yield found


def texts_in(widget):
    return " ".join(str(getattr(w, "text", "")) for w in walk(widget))


def press_rows(widget):
    return [w for w in walk(widget) if type(w).__name__ == "PressRow"]


def row_with(widget, text):
    return next(row for row in press_rows(widget) if text in texts_in(row))


FAKE_KIVY = install_fake_widgets()
window_mod._CLASSES.clear()
try:
    sc = mini_case()
    for npc in ("a", "b", "c"):
        case_mod.hear(sc, npc)
    case_mod.obtain(sc, "k1")
    case_mod.obtain(sc, "k2")
    case_mod.present(sc, "k1", "b", "place", day=1)
    SC_NAMES = {"a": "甲", "b": "乙", "c": "丙"}
    fake_app = types.SimpleNamespace()
    closed = []
    shown = window_mod.open_window(fake_app, view_mod.build(sc, rb, names=SC_NAMES, day=2, leads=["宿　主"],
                                                            accuse_at="ギルド"),
                                   on_dismiss=lambda: closed.append(1))
    seen = texts_in(shown)
    check("手帳に容疑者3人と手に入れた話が出る",
          all(name in seen for name in SC_NAMES.values()) and "宿の様子" in seen and "a の関わり" in seen, seen[:300])
    check("崩れた供述には言い直しが添えられる", "rp" in seen)
    check("手帳では供述を押して突きつけられない（タブの2つだけが押せる）", len(press_rows(shown)) == 2)
    row_with(shown, "事件簿").fire()
    seen = texts_in(shown)
    check("事件簿に切り替えると、信用の段と決着した事件が出る",
          "ギルドの信用" in seen and "解決" in seen and "誤認" in seen and "宿の様子" not in seen, seen[:300])
    check("漏れる前の真相は伏せる", window_mod.HIDDEN_TRUTH in seen)
    shown.dismiss()
    check("閉じたことが入口へ伝わる", closed == [1])

    calls = []

    def on_present(card_id, npc_id, slot):
        calls.append((card_id, npc_id, slot))
        if len(calls) >= 3:
            return None
        out = case_mod.present(sc, card_id, npc_id, slot, day=2)
        return view_mod.build(sc, rb, names=SC_NAMES, day=2, confront=npc_id,
                              flash=dict(out, name=SC_NAMES[npc_id], gained_text=(out["gained"] or {}).get("text", "")))

    shown = window_mod.open_window(fake_app, view_mod.build(sc, rb, names=SC_NAMES, day=2, confront="a"),
                                   on_present=on_present)
    seen = texts_in(shown)
    check("問い詰めの画面は相手1人の供述と手持ちの話だけ", "甲" in seen and "乙" not in seen and "店の話" in seen, seen[:300])
    row_with(shown, "「p」").fire()
    check("話を選ぶ前に供述を押しても突きつけない", calls == [])
    row_with(shown, "店の話").fire()
    row_with(shown, "「p」").fire()
    check("話を選んでから供述を押すと突きつける", calls == [("k2", "a", "place")], calls)
    check("的外れの結果が描き直しに出る", view_mod.FLASH_HEADS["miss"] in texts_in(shown), texts_in(shown)[:200])
    row_with(shown, "宿の様子").fire()
    row_with(shown, "「p」").fire()
    seen = texts_in(shown)
    check("崩れた結果と、言い直しから出た話が描き直しに出る",
          view_mod.FLASH_HEADS["broken"] in seen and "c の関わり" in seen, seen[:300])
    check("崩れた供述はもう押せない", not any("「p」" in texts_in(row) for row in press_rows(shown)))
    row_with(shown, "宿の様子").fire()
    row_with(shown, "「t」").fire()
    check("入口が None を返したら（事件がもう無い）画面を閉じる", shown.opened is False and len(calls) == 3, calls)
    nc = mini_case()
    nc["bands"], nc["crime_band"] = ["宵", "夜半", "明け方"], 1
    NC_SPANS = {"a": [0, 1], "b": [1, 1], "c": [1, 2]}
    for suspect in nc["suspects"]:
        said = suspect["statements"][0]
        said.update({"at": "宿屋" if said["venue"] == "inn" else "酒場", "span": NC_SPANS[suspect["id"]],
                     "saw": "見た" + suspect["id"]})
    # 本当の居場所: a はどこにも居ない（言い直しでは酒場を騙る）、b は酒場、c は言い分どおり酒場
    case_mod.statement(nc, "a", "place").update({"real": None, "real_at": "", "back": "bar", "back_at": "酒場", "why": "嘘の訳a"})
    case_mod.statement(nc, "b", "place").update({"real": "bar", "real_at": "酒場", "back": "bar", "back_at": "酒場", "why": "嘘の訳b"})
    case_mod.statement(nc, "c", "place").update({"real": "bar", "real_at": "酒場", "back": None, "back_at": "", "why": ""})
    nc["cards"][0].update({"place": "宿屋", "counts": [0, 0, 0]})
    nc["cards"].append({"id": "k9", "kind": "venue", "text": "酒場の様子", "source": "酒場　主", "owner": "13", "venue": "bar",
                        "breaks": [], "giver": None, "have": False, "place": "酒場", "counts": [0, 2, 1]})
    table = view_mod.night_of(nc, SC_NAMES, {})
    check("供述を聞く前は、言い分も施設も表に出ない",
          all(row["span"] is None for row in table["people"]) and table["venues"] == [])
    case_mod.hear(nc, "c")
    case_mod.obtain(nc, "k9")
    check("全員の話を聞くまでは、黙っている者の居る枠を出さない",
          view_mod.night_of(nc, SC_NAMES, {})["clashes"] == [] and not view_mod.night_of(nc, SC_NAMES, {})["everyone"])
    for npc in ("a", "b"):
        case_mod.hear(nc, npc)
    table = view_mod.night_of(nc, SC_NAMES, {})
    check("聞いた言い分が、施設と刻の範囲つきで並ぶ",
          [row["span"] for row in table["people"]] == [[0, 1], [1, 1], [1, 2]]
          and [row["name"] for row in table["venues"]] == ["宿屋", "酒場"], table)
    check("主の話を聞く前は、その施設の人数も食い違いも出ない",
          not table["venues"][0]["have"] and [c["place"] for c in table["clashes"]] == ["酒場"], table["clashes"])
    case_mod.obtain(nc, "k1")
    table = view_mod.night_of(nc, SC_NAMES, {})
    check("言い分が多い枠は赤、主の言う人数が多い枠は青の食い違いに出る",
          [(c["band"], c["place"], c["claimed"], c["said"], c["kind"]) for c in table["clashes"]]
          == [("宵", "宿屋", 1, 0, "short"), ("夜半", "宿屋", 2, 0, "short"), ("夜半", "酒場", 1, 2, "extra")],
          table["clashes"])
    check("表の中身に、嘘かどうかと本当の居場所は載らない",
          not any(word in json.dumps(table) for word in ('"lie"', "breaks", "real", "back")), table)
    case_mod.present(nc, "k1", "b", "place", day=1)
    table = view_mod.night_of(nc, SC_NAMES, {})
    check("崩れた供述は、言い直した施設で数え直す（黙っていた者が名乗ると青が消える）",
          [(c["place"], c["claimed"], c["said"], c["kind"]) for c in table["clashes"]]
          == [("宿屋", 1, 0, "short"), ("宿屋", 1, 0, "short")], table["clashes"])
    row_b = table["people"][1]
    check("崩れた者の行は、言い直した施設と取り下げた施設を持つ", (row_b["place"], row_b["dropped"]) == ("酒場", "宿屋"), row_b)
    case_mod.present(nc, "k1", "a", "place", day=1)
    table = view_mod.night_of(nc, SC_NAMES, {})
    check("犯人が別の施設を騙ると、そこの人数が合わなくなる",
          ("夜半", "酒場", 3, 2, "short") in [(c["band"], c["place"], c["claimed"], c["said"], c["kind"])
                                          for c in table["clashes"]], table["clashes"])
    for npc in ("a",):
        case_mod.statement(nc, npc, "place")["broken"] = False
    nc["cards"][0]["source"] = "宿屋　主人"
    check("施設の行の出どころは主の名前だけ（施設の名前を重ねない）",
          view_mod.night_of(nc, SC_NAMES, {})["venues"][0]["source"] == "主人")
    rolled = view_mod.build(nc, rb, names=SC_NAMES, day=2, confront="b",
                            flash={"result": "miss", "name": "乙", "retort": "r", "day_passed": True})
    shown = window_mod.open_window(fake_app, rolled)
    check("突きつけて日が替わったら、結果の帯にそう出る", window_mod.DAY_PASSED_NOTE in texts_in(shown))
    shown.dismiss()
    still = view_mod.build(nc, rb, names=SC_NAMES, day=2, confront="b",
                           flash={"result": "miss", "name": "乙", "retort": "r"})
    shown = window_mod.open_window(fake_app, still)
    check("日が替わっていなければ出ない", window_mod.DAY_PASSED_NOTE not in texts_in(shown))
    shown.dismiss()
    shown = window_mod.open_window(fake_app, view_mod.build(nc, rb, names=SC_NAMES, day=2, accuse_at="ギルド"))
    check("刻の在る事件では「あの晩」のタブが足される", len(press_rows(shown)) == 3)
    row_with(shown, "あの晩").fire()
    seen = texts_in(shown)
    check("「あの晩」の表に、言い分・居合わせた相手の一言・主の言う人数・食い違いが出る",
          "宿屋" in seen and "見たa" in seen and window_mod.NIGHT_CRIME in seen and "言い分は 1人" in seen
          and "夜半の宿屋" in seen and "「宿屋に居た」は取り下げた" in seen and "rp" not in seen, seen[:400])
    check("表は、夜半の居場所が在るかどうかを言わない", "裏" not in seen and "怪しい" not in seen)
    shown.dismiss()

    turned = []

    def on_mark(npc_id):
        turned.append(npc_id)
        case_mod.next_mark(nc, npc_id)
        return view_mod.build(nc, rb, names=SC_NAMES, day=2, accuse_at="ギルド", tab=view_mod.NIGHT)
    shown = window_mod.open_window(fake_app, on_mark(nc["suspects"][0]["id"]), on_mark=on_mark)
    turned[:] = []
    next(row for row in press_rows(shown) if texts_in(row).strip() == "？").fire()
    check("覚え書きを押すと印が進む", turned == ["a"] and "○" in texts_in(shown), (turned, texts_in(shown)[:300]))
    shown.dismiss()

    named = []

    def on_name(npc_id, placed):
        named.append((npc_id, placed))
        return None
    case_mod.obtain(nc, "k2")
    case_mod.present(nc, "k1", "a", "place", day=1)
    shown = window_mod.open_window(fake_app, view_mod.build(nc, rb, names=SC_NAMES, day=2, naming=True), on_mark=on_mark,
                                   on_name=on_name)
    seen = texts_in(shown)
    check("名指しの画面に、3つの枠と結果の表が出る",
          all(word in seen for word in ("機会", "動機", "品", window_mod.STAKE_ALL, window_mod.STAKE_NONE,
                                        window_mod.NAMING_PICK)), seen[:400])
    portraits = [row for row in press_rows(shown) if texts_in(row).strip() == ""]
    portraits[0].fire()
    check("相手を選ぶと、置く話の数を促す", "話を 2つ以上置く" in texts_in(shown), texts_in(shown)[-300:])
    row_with(shown, "甲の言い分").fire()
    row_with(shown, "a の関わり").fire()
    seen = texts_in(shown)
    check("2つ置くと名指しできる。合っているかは出ない",
          "甲を名指しする（置いた話 2つ）" in seen and window_mod.TRUTH_WRONG not in seen, seen[-300:])
    row_with(shown, "を名指しする").fire()
    check("1回目の押下では決めない", named == [] and window_mod.NAMING_SURE in texts_in(shown), named)
    row_with(shown, window_mod.NAMING_SURE).fire()
    check("2回目で名指しし、画面を閉じる",
          named == [("a", {"place": case_mod.OWN, "tie": "k3"})] and shown.opened is False, named)

    tr = json.loads(json.dumps(nc))
    case_mod.close(tr, "a", case_mod.SOLVED, case_mod.ACCUSED, {"place": case_mod.OWN, "tie": "k3"})
    tr_book = record_mod.empty()
    record_mod.add(tr_book, tr, SC_NAMES, day=4, reward=500)
    truth = tr_book["cases"][0]["truth"]
    check("真相に、本当の居場所と決め手が残る",
          [(p["name"], p["said"], p["at"], p["lie"]) for p in truth["people"]]
          == [("甲", "宿屋", "", True), ("乙", "宿屋", "酒場", True), ("丙", "酒場", "酒場", False)]
          and [(p["slot"], p["placed"], p["right"]) for p in truth["proofs"]]
          == [("place", True, True), ("tie", True, True), ("means", False, False)], truth)
    shown = window_mod.open_window(fake_app, view_mod.build(case_mod.empty(), tr_book, day=4, replay=True))
    seen = texts_in(shown)
    check("決着の直後は、真相の画面で開く",
          window_mod.TRUTH_PROOFS in seen and window_mod.TRUTH_CRIME in seen and "嘘の訳b" in seen
          and "事件の場に立っていた" in seen, seen[:400])
    row_with(shown, window_mod.TRUTH_BACK).fire()
    check("事件簿へ戻れて、事件簿からまた開ける", window_mod.TRUTH_BUTTON in texts_in(shown))
    row_with(shown, window_mod.TRUTH_BUTTON).fire()
    check("事件簿から真相を開ける", window_mod.TRUTH_PROOFS in texts_in(shown))
    shown.dismiss()
    case_mod.close(tr, "b", case_mod.MISTAKEN, case_mod.ACCUSED, {"place": case_mod.OWN, "means": "k2"})
    record_mod.add(tr_book, tr, SC_NAMES, day=4)
    check("外した事件の真相は、漏れるまで画面の中身にも入らない",
          view_mod.record_rows(tr_book, 4)[0]["truth"] is None
          and view_mod.record_rows(tr_book, 4 + record_mod.REVEAL_DAYS)[0]["truth"] is not None)
    old_book = {"cases": [dict(tr_book["cases"][0])], "trust": 1}
    del old_book["cases"][0]["truth"]
    shown = window_mod.open_window(fake_app, view_mod.build(case_mod.empty(), old_book, day=9, replay=True))
    check("前の版の記録（真相を写していない）でも事件簿は開く",
          window_mod.TRUTH_BUTTON not in texts_in(shown) and "ギルドの信用" in texts_in(shown))
    shown.dismiss()
    idle = window_mod.open_window(fake_app, view_mod.build(case_mod.empty(), record_mod.empty()))
    check("事件も記録も無いときは、その旨だけを出す", window_mod.NO_CASE in texts_in(idle))

    # 英語（lang/en.json）。中身の呼び方は原文のまま来て、描く所で引く
    from instantale_modloader import i18n
    with i18n.override("en"):
        shown = window_mod.open_window(fake_app, view_mod.build(nc, rb, names=SC_NAMES, day=2, accuse_at="ギルド"))
        seen = texts_in(shown)
        check("英語では手帳の見出しとタブが英語になる",
              "Evidence" in seen and "Where to ask" in seen and "That Night" in seen and "手に入れた話" not in seen,
              seen[:400])
        check("英語では供述の種類の呼び方と崩した供述の数が英語になる",
              "Whereabouts that night" in seen and "Naming" in seen and "with 2 or more accounts" in seen,
              seen[:400])
        row_with(shown, "Casebook").fire()
        seen = texts_in(shown)
        check("英語では事件簿の信用の段と決着の語が英語になる",
              "Guild Trust" in seen and "Outsider" in seen and "Solved" in seen and "Mistaken" in seen, seen[:400])
        shown.dismiss()
        rolled = view_mod.build(nc, rb, names=SC_NAMES, day=2, confront="b",
                                flash={"result": "miss", "name": "乙", "retort": "r", "day_passed": True})
        shown = window_mod.open_window(fake_app, rolled)
        seen = texts_in(shown)
        check("英語では突きつけた結果の見出しと台詞の形が英語になる",
              "No contradiction" in seen and '乙: "r"' in seen and "The day changed" in seen, seen[:400])
        shown.dismiss()
        check("英語ではボタンの文言と接頭辞が揃う",
              mod.t(mod.NAME_LABEL) == "Name the culprit"
              and mod.t(mod.CONFRONT_LABEL, name="甲").startswith(mod.t(mod.CONFRONT_PREFIX)))
        check("英語の世界でも、会話に差し込む供述の種類の呼び方は原文のまま",
              view_mod.SLOT_LABELS["place"] == "あの晩の居場所")
        check("掃除の文言に原文と英語の訳の両方が入る",
              mod.START_LABEL in mod.our_labels() and "Hear an intriguing rumor" in mod.our_labels()
              and "Name the culprit" in mod.our_labels())
    check("日本語では原文のまま", mod.t(mod.CONFRONT_LABEL, name="甲") == "問い詰める ― 甲"
          and "Hear an intriguing rumor" in mod.our_labels())
finally:
    for name in FAKE_KIVY:
        sys.modules.pop(name, None)
    window_mod._CLASSES.clear()

# ================================================================== 通し（LLM なし）
print("\n[通し] ギルドで受けて、聞き込み、突きつけて、名指しする（定型文）")
OPENED = []


class FakeView:
    def __init__(self, model, on_present, on_dismiss, on_mark=None, on_name=None):
        self.model, self.on_present, self.on_dismiss, self.open = model, on_present, on_dismiss, True
        self.on_mark, self.on_name = on_mark, on_name

    def dismiss(self):
        if self.open:
            self.open = False
            if self.on_dismiss is not None:
                self.on_dismiss()


def fake_open_window(app, model, *, on_present=None, on_mark=None, on_name=None, on_dismiss=None, write=None):
    view = FakeView(model, on_present, on_dismiss, on_mark, on_name)
    OPENED.append(view)
    return view


window_mod.open_window = fake_open_window


#: 偽の Clock を入れている間だけ、予約（会話の後の書き留め・組み直し）を進める。
TICK = {"clock": None}


def settle_clock():
    clock = TICK["clock"]
    for _ in range(4 if clock is not None else 0):
        clock.run_due()


def where_is(places, npc_id):
    for facility in places.values():
        if str(npc_id) in [str(member) for member in facility.characters]:
            return facility
    return None


def visit(ctx, app, facility):
    app.go(facility)
    app.facility_screen()
    refresh_for(ctx, app)


def ask(ctx, app, npc_id):
    """話しかけて何か尋ね、会話を閉じる。差し込まれた知識を返す。"""
    seen = talk_to(ctx, app, str(npc_id))
    end_conversation_with(ctx, app, npc_id)
    settle_clock()
    return seen["args"][11]


def confront(ctx, app, places, case, card_id, npc_id, slot):
    """相手の居る施設で「問い詰める」を押し、話を突きつける。戻り値は描き直しの中身。"""
    visit(ctx, app, where_is(places, npc_id))
    label = mod.CONFRONT_LABEL.format(name=app.world.characters[str(npc_id)].name)
    press(ctx, app, label)
    out = OPENED[-1].on_present(card_id, str(npc_id), slot)
    settle_clock()
    return out


def proofs_for(case, npc_id):
    """その相手の供述を崩す話を、名指しの枠に当てはめたもの（持っている分だけ）。"""
    placed = {"place": case_mod.OWN} if case_mod.open_at_crime(case, npc_id) else {}
    for card in case_mod.held(case):
        for who, slot in card["breaks"]:
            if who == str(npc_id) and slot != "place":
                placed[slot] = card["id"]
    return placed


def name_at_guild(ctx, app, places, npc_id, placed):
    """ギルドで「犯人を名指しする」を押し、枠に話を置いて名指しする。"""
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.NAME_LABEL)
    out = OPENED[-1].on_name(str(npc_id), placed)
    settle_clock()
    return out


def quit_case(ctx, app, places):
    """ギルドで手を引く（確かめの画面を通る）。"""
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.QUIT_LABEL)
    refresh_for(ctx, app)
    press(ctx, app, mod.GIVE_UP_LABEL)


def play_to(ctx, app, places, stop=None):
    """控えの答えを見ながら最後まで遊ぶ。`stop(case)` が真になったらそこで止める。

    全部の嘘を崩したら、ギルドで犯人を名指しする。
    """
    for _step in range(60):
        case = case_of(ctx)
        if not case_mod.is_active(case) or (stop is not None and stop(case)):
            return case
        for suspect in case["suspects"]:
            if not suspect["heard"]:
                ask(ctx, app, suspect["id"])
        case = case_of(ctx)
        for owner in case_mod.waiting_owners(case):
            ask(ctx, app, owner)
        case = case_of(ctx)
        moved = False
        for card in case_mod.held(case):
            for npc_id, slot in card["breaks"]:
                if not case_mod.statement(case, npc_id, slot)["broken"]:
                    confront(ctx, app, places, case, card["id"], npc_id, slot)
                    moved = True
                    break
            if moved:
                break
        if not moved and not case_mod.waiting_owners(case_of(ctx)):
            case = case_of(ctx)
            placed = proofs_for(case, case["culprit"])
            if len(placed) != 3:
                raise AssertionError("stuck: the culprit is not proven: {}".format(placed))
            name_at_guild(ctx, app, places, case["culprit"], placed)
    raise AssertionError("the case did not end")


saved_llm, mod.USE_LLM = mod.USE_LLM, False
ctx = FakeCtx()
clean_record(ctx)
mod.apply(ctx)
from instantale_modloader import hudicons as _hudicons, i18n as _i18n  # noqa: E402
_icon = _hudicons._store()["icons"].get(mod.ICON_KEY) or {}
_ja_label = _hudicons.label_text(_icon) if _icon else None
with _i18n.override("en"):
    _en_label = _hudicons.label_text(_icon) if _icon else None
check("アイコンの名前は出すたびに今の言語で引き直す",
      callable(_icon.get("label_fn")) and _ja_label == mod.t(mod.window.TITLE) and _en_label != _ja_label,
      (_ja_label, _en_label))
app, places = fresh_world()
app.world.days_elapsed = 3
before_npcs = set(app.world.characters)
gold_before = app.player.gold
visit(ctx, app, places["guild"])
check("ギルドに噂のボタンが出る", mod.START_LABEL in app.labels(), app.labels())
visit(ctx, app, places["inn"])
check("ギルド以外には出ない", mod.START_LABEL not in app.labels(), app.labels())
visit(ctx, app, places["guild"])
press(ctx, app, mod.START_LABEL)
case = case_of(ctx)
check("事件が始まる", case_mod.is_active(case), case.get("stage"))
check("容疑者が人数ぶん作られる",
      len(case["suspects"]) == mod.SUSPECT_COUNT
      and set(case_mod.suspect_ids(case)) == set(app.world.characters) - before_npcs, case_mod.suspect_ids(case))
check("作った人物は台帳に載る", sorted(str(r.get("id")) for r in cast_of(ctx)) == sorted(case_mod.suspect_ids(case)),
      cast_of(ctx))
lies = {s["id"]: sum(1 for e in s["statements"] if e["lie"]) for s in case["suspects"]}
check("嘘は犯人3本・1人が2本・残りが1本",
      lies[case["culprit"]] == 3 and sorted(lies.values()) == [1] * (mod.SUSPECT_COUNT - 2) + [2, 3], lies)
check("期限が置かれる", case["deadline"] == 3 + mod.DEADLINE_DAYS, case.get("deadline"))
check("LLM を切ると、書かせる指定を控えに置かない", "orders" not in case)
check("事件の開始でゲームを保存する", app.saves >= 1, app.saves)
check("あらましと容疑者の居場所を本文に出す",
      any(mod.ROSTER_HEAD_TEXT in str(t) for t in app.texts) and any(mod.NOTED_TEXT in str(t) for t in app.texts))
visit(ctx, app, places["guild"])
check("進行中はギルドに名指し・手帳・手を引くが出て、噂は出ない",
      all(label in app.labels() for label in (mod.NAME_LABEL, mod.NOTEBOOK_LABEL, mod.QUIT_LABEL))
      and mod.START_LABEL not in app.labels(), app.labels())

first = case["suspects"][0]
greeting = greet(ctx, app, first["id"])["messages"][-1]["content"]
check("第一声では供述の中身を言わせない",
      first["statements"][0]["text"] not in greeting and "尋ねられるまで" in greeting, greeting)
end_conversation_with(ctx, app, first["id"])
check("会話に入って抜けるだけでは供述は手帳に入らない", not case_of(ctx)["suspects"][0]["heard"])
visit(ctx, app, where_is(places, first["id"]))
check("供述を聞く前は問い詰められない",
      not any(str(label).startswith(mod.CONFRONT_PREFIX) for label in app.labels()), app.labels())
knowledge = ask(ctx, app, first["id"])
check("尋ねると供述3本が知識に差し込まれる",
      all(entry["text"] in str(knowledge) for entry in first["statements"]), knowledge)
check("差し込む文に嘘かどうかを書かない", "嘘" not in str(knowledge))
check("会話を閉じると供述が手帳に入る", case_of(ctx)["suspects"][0]["heard"])
visit(ctx, app, where_is(places, first["id"]))
check("供述を聞いた相手の居る施設に、問い詰めるボタンが出る",
      mod.CONFRONT_LABEL.format(name=app.world.characters[first["id"]].name) in app.labels(), app.labels())

case = case_of(ctx)
owner_card = next(card for card in case["cards"] if card["kind"] == "venue")
told = ask(ctx, app, owner_card["owner"])
named = owner_card["venue"] in case_mod.named_venues(case)
check("施設の主は、その施設を挙げた供述を聞いた後にだけ様子を語る",
      (owner_card["text"].rstrip("。") in str(told[-1] if isinstance(told, list) else told)) == named, told)

before_mark = case_of(ctx)
visit(ctx, app, places["guild"])
press(ctx, app, mod.NOTEBOOK_LABEL)
marked = OPENED[-1].on_mark(first["id"])
check("手帳で付けた覚え書きが控えに残り、刻は過ぎない",
      case_of(ctx)["marks"] == {first["id"]: "?"} and marked["suspects"][0]["mark"] == "?"
      and case_of(ctx).get("ticks") == before_mark.get("ticks"), case_of(ctx)["marks"])
broke_all = play_to(ctx, app, places, stop=lambda found: case_mod.broken_count(found, found["culprit"]) >= 3)
check("犯人の3本を崩しただけでは決着しない", case_mod.is_active(broke_all) and "confessed" not in str(broke_all["stage"]))
final = play_to(ctx, app, places)
check("名指しすると事件が閉じる", not case_mod.is_active(final), final.get("stage"))
check("控えは空に戻る", final == case_mod.empty(), final)
book = book_of_playthrough(ctx)
check("事件簿に解決（自白）として残る",
      len(book["cases"]) == 1 and book["cases"][0]["verdict"] == case_mod.SOLVED
      and book["cases"][0]["ending"] == case_mod.CONFESSED, book["cases"])
check("記録には名前で残る", all(s["name"] for s in book["cases"][0]["suspects"]), book["cases"][0]["suspects"])
# 自白までに刻を使って期限を過ぎることがある。過ぎた回数は事件簿に残るので、そこから数える
late = book["cases"][0].get("strikes", 0)
check("報酬を受け取る（期限を過ぎた回数ぶん減る）",
      app.player.gold == gold_before + record_mod.reward_for(mod.REWARD_GOLD, record_mod.empty(), late),
      (app.player.gold, late))
check("信用が上がる", book["trust"] == record_mod.trust_change(case_mod.SOLVED, case_mod.CONFESSED, late) > 0,
      (book["trust"], late))
check("調べた刻のぶんだけ暦が進む", sum(app.elapsed) == app.world.days_elapsed - 3 and sum(app.elapsed) >= 1,
      (app.elapsed, app.world.days_elapsed))
check("容疑者は全員、世界から消える", set(app.world.characters) == before_npcs,
      set(app.world.characters) - before_npcs)
check("台帳も空に戻る", cast_of(ctx) == [], cast_of(ctx))
check("名指しの画面は閉じ、あの晩の真相が開く",
      not OPENED[-2].open and OPENED[-1].open and OPENED[-1].model["replay"] == 0
      and OPENED[-1].model["records"][0]["truth"] is not None, OPENED[-1].model.get("replay"))
OPENED[-1].dismiss()
check("例外が出ていない", not ctx.errors, ctx.errors)
visit(ctx, app, places["guild"])
check("決着の後は、また噂を聞ける", mod.START_LABEL in app.labels(), app.labels())

# ---------------------------------------------------------------- 誤認・足りない名指し・打ち切り・期限
print("\n[名指し] 無実の者を名指しすると誤認になる")
press(ctx, app, mod.START_LABEL)
out_n = name_at_guild(ctx, app, places, case_of(ctx)["culprit"], {})
check("話を置かない名指しは通らず、事件は続く",
      case_mod.is_active(case_of(ctx)) and case_of(ctx)["thin"] == 1 and out_n["naming"]
      and any(mod.THIN_TEXT in str(t) for t in app.texts))
app.world.days_elapsed = 3 + 3 + mod.DEADLINE_DAYS + 20
visit(ctx, app, places["guild"])
case = case_of(ctx)
check("期限を過ぎると犯人がもう一度動く",
      case["strikes"] == 1 and any("また起きた" in str(t) for t in app.texts), case.get("strikes"))
visit(ctx, app, places["guild"])
check("同じ期限では二度数えない", case_of(ctx)["strikes"] == 1)
heavy = next(s["id"] for s in case["suspects"]
             if s["id"] != case["culprit"] and sum(1 for e in s["statements"] if e["lie"]) == 2)
play_to(ctx, app, places, stop=lambda found: case_mod.broken_count(found, heavy) >= 2)
case = case_of(ctx)
placed_h = proofs_for(case, heavy)
for card in case_mod.held(case):         # 居場所が崩れていない筋では、ほかの者の話を置いて2つにする
    if len(placed_h) < 2 and case_mod.proof_slot(card):
        placed_h.setdefault(case_mod.proof_slot(card), card["id"])
check("濃い容疑者は2本まで崩せて、名指しもできる",
      case_mod.broken_count(case, heavy) == 2 and len(placed_h) >= 2, placed_h)
trust_then = book_of_playthrough(ctx)["trust"]
gold_before = app.player.gold
visit(ctx, app, places["guild"])
strikes_then = case_of(ctx)["strikes"]     # ギルドへ戻った時点で日が替わり、期限を過ぎることがある
opened_then = len(OPENED)
name_at_guild(ctx, app, places, heavy, placed_h)
book = book_of_playthrough(ctx)
check("誤認として閉じる",
      not case_mod.is_active(case_of(ctx)) and book["cases"][-1]["verdict"] == case_mod.MISTAKEN, book["cases"][-1])
check("誤認では報酬が出ず、信用が下がる",
      app.player.gold == gold_before and book["trust"] == max(0, trust_then - record_mod.LOSS_MISTAKEN), book)
check("誤認では真相の画面を開かない", len(OPENED) == opened_then + 1 and not OPENED[-1].open)
check("誤認でも容疑者は全員消える", set(app.world.characters) == before_npcs)
check("重ねられた事件の数が記録に残る", book["cases"][-1]["strikes"] == strikes_then)

print("\n[打ち切り] 手を引くと事件が消え、人物も消える")
visit(ctx, app, places["guild"])
press(ctx, app, mod.START_LABEL)
visit(ctx, app, places["guild"])
press(ctx, app, mod.QUIT_LABEL)
refresh_for(ctx, app)
check("手を引く前に確かめる",
      mod.GIVE_UP_LABEL in app.labels() and mod.NAME_LABEL not in app.labels() and case_mod.is_active(case_of(ctx)),
      app.labels())
press(ctx, app, mod.LEAVE_LABEL)
refresh_for(ctx, app)
visit(ctx, app, places["guild"])
check("やめれば事件は続く", case_mod.is_active(case_of(ctx)) and mod.QUIT_LABEL in app.labels(), app.labels())
quit_case(ctx, app, places)
book = book_of_playthrough(ctx)
check("打ち切りとして記録に残る",
      not case_mod.is_active(case_of(ctx)) and book["cases"][-1]["ending"] == case_mod.ABANDONED)
check("打ち切りでも容疑者は全員消える", set(app.world.characters) == before_npcs and cast_of(ctx) == [])

print("\n[口を閉ざす] 的外れを重ねた相手は問い詰められなくなる")
visit(ctx, app, places["guild"])
press(ctx, app, mod.START_LABEL)
case = case_of(ctx)
for suspect in case["suspects"]:
    ask(ctx, app, suspect["id"])
for owner in case_mod.waiting_owners(case_of(ctx)):
    ask(ctx, app, owner)
case = case_of(ctx)
card = case_mod.held(case)[0]
target = next(s for s in case["suspects"] for e in s["statements"]
              if [s["id"], e["slot"]] not in card["breaks"] and not e["lie"])
slot = next(e["slot"] for e in target["statements"] if [target["id"], e["slot"]] not in card["breaks"])
model = None
for _n in range(case_mod.ALARM_LIMIT):
    model = confront(ctx, app, places, case, card["id"], target["id"], slot)
row = next(r for r in model["suspects"] if r["id"] == target["id"])
check("画面の中身に、口を閉ざしていることが出る", row["silent"] and row["silent_days"] == case_mod.SILENT_DAYS, row)
visit(ctx, app, where_is(places, target["id"]))
check("口を閉ざした相手には問い詰めるボタンが出ない",
      mod.CONFRONT_LABEL.format(name=app.world.characters[target["id"]].name) not in app.labels(), app.labels())
check("口を閉ざした相手は、会話でもその件を話さない",
      "何も話さない" in str(ask(ctx, app, target["id"])))
quit_case(ctx, app, places)

print("\n[前の形] 特徴の照合で絞る形の控えは打ち切る")
clean_record(ctx)
save_case(ctx, {"stage": "investigating", "world": "テスト世界", "area": "0", "culprit": "900",
                "suspects": [{"id": "900", "tell": "", "claim": ""}], "clues": []})
ctx = FakeCtx()
mod.apply(ctx)
app, places = fresh_world()
from instantale_modloader import ui as _loader_ui  # noqa: E402
idle, real_when_idle = [], _loader_ui.Screen.when_idle
_loader_ui.Screen.when_idle = lambda self, a, then, **kw: idle.append(then)
try:
    visit(ctx, app, places["guild"])
    visit(ctx, app, places["guild"])
finally:
    _loader_ui.Screen.when_idle = real_when_idle
check("前の形の事件は消え、噂から始め直せる",
      case_of(ctx) == case_mod.empty() and mod.START_LABEL in app.labels(), (case_of(ctx), app.labels()))
check("打ち切ったことは、描画の途中には書かず、手が空いてから本文で1度だけ知らせる",
      len(idle) == 1 and mod.DROPPED_TEXT not in str(app.texts), (idle, app.texts))
idle[0]()
check("→ 知らせの文", mod.DROPPED_TEXT in str(app.texts), app.texts)
check("居合わせた人物には手を出さない", set(app.world.characters) == before_npcs)
# ================================================================== 人物・控え・後始末（前の形から引き継いだ確認）
def boot(clean=True):
    """ctx と世界を作り直して、ギルドの画面まで進める。"""
    made_ctx = FakeCtx()
    if clean:
        clean_record(made_ctx)
    mod.apply(made_ctx)
    made_app, made_places = fresh_world()
    visit(made_ctx, made_app, made_places["guild"])
    return made_ctx, made_app, made_places


def stub_case(world, culprit):
    """いまの形の、中身の無い進行中の事件（置き場と移し替えを見るだけの控え）。"""
    return case_mod.build(world, "0", culprit, [{"id": culprit, "tell": "t", "statements": []}], [], 500)


print("\n[人物] セーブの項目の並び順を崩さない")
# 下の並びは実際のセーブから起こしたもので、MOD 側の定義は見ていない
# （見ると「自分と同じか」を確かめるだけの検査になる）。
SAVE_NPC_FIELDS = (
    "name", "id", "category", "profile", "personality", "look_description",
    "speech_style", "job", "state", "ability_scores", "experience_level",
    "experience_point", "original_max_hp", "max_hp", "current_hp", "age",
    "skills", "equipments", "weakness", "location", "inventory", "image_src",
    "look", "memory", "life_log", "current_log", "relationship",
    "initial_location", "config", "current_area", "current_location",
    "knowledge", "display_position_in_battle",
)
check("下地が33項目を漏らさず持っている", set(world_mod.NEW_NPC_TEMPLATE) == set(SAVE_NPC_FIELDS),
      (sorted(set(SAVE_NPC_FIELDS) - set(world_mod.NEW_NPC_TEMPLATE)),
       sorted(set(world_mod.NEW_NPC_TEMPLATE) - set(SAVE_NPC_FIELDS))))
check("下地の並びがゲームのセーブと1つずつ一致する", tuple(world_mod.NEW_NPC_TEMPLATE) == SAVE_NPC_FIELDS)

print("\n[人物] 容疑者はローダの modnpc の人物で、セーブには書かれない")
ctxm, appm, placesm = boot()
npcs_before_m, roster_before_m = dict(appm.world_dict["npcs"]), set(appm.world.characters)
press(ctxm, appm, mod.START_LABEL)
casem = case_of(ctxm)
ids_m = case_mod.suspect_ids(casem)
check("容疑者の id は `mod:902_city_case:…` で、事件ごとの印と番号を持つ",
      len(ids_m) == mod.SUSPECT_COUNT and len(set(ids_m)) == len(ids_m)
      and all(modnpc.is_mod_npc(i) and modnpc.owner_of_id(i) == world_mod.OWNER for i in ids_m), ids_m)
check("実行時の名簿には載る", set(appm.world.characters) - roster_before_m == set(ids_m))
# 素データの辞書には、ゲームの詳細生成の書き込み先としてローダが写しを置く。保存の間はローダが隠す。
added_m = sorted(set(appm.world_dict["npcs"]) - set(npcs_before_m))
check("素データの辞書に増えるのはローダが置く写しだけで、採番される id（整数）は増えない",
      set(added_m) <= set(ids_m) and not [i for i in added_m if str(i).isdigit()], added_m)
check("全員がこの町の施設に立っていて、控えの置き場所と同じ",
      all(world_mod.stands_at(appm, s["id"], casem["area"], s["spot"]) for s in casem["suspects"])
      and all(where_is(placesm, s["id"]) is not None and where_is(placesm, s["id"]).id == s["spot"]
              for s in casem["suspects"]), [(s["id"], s.get("spot")) for s in casem["suspects"]])
check("立て直しに使う初期値を控えている（推理用の項目は混ぜない）",
      all(s["fields"].get("name") and "traits" not in s["fields"] and "tell" not in s["fields"]
          for s in casem["suspects"]))
check("ローダの控えに居る", all(modnpc._persisted_entry(appm, world_mod.OWNER, i) is not None for i in ids_m))
check("台帳にも控える（立てる途中で落ちたときの掃除用）", sorted(ledger_mod.ids(cast_of(ctxm))) == sorted(ids_m))
from instantale_modloader import quest_clients  # noqa: E402
check("容疑者は依頼人にならないと窓口に伝える（会話から依頼を作る MOD が選択肢を出さない）",
      all(quest_clients.declined(appm, i)[1] == world_mod.OWNER for i in ids_m))
check("町の住人とほかの MOD の人物は断らない",
      all(quest_clients.declined(appm, i) == (None, None) for i in roster_before_m)
      and quest_clients.declined(appm, modnpc.make_id("331_facility_investment", "keeper-2-1")) == (None, None))

# 世界を読み直す: 施設も名簿も別のオブジェクトになる。注入し直しも同時に模す（新しい ctx）
ctxm2 = FakeCtx()
mod.apply(ctxm2)
appm2, placesm2 = fresh_world()
modnpc.forget()
visit(ctxm2, appm2, placesm2["guild"])
casem2 = case_of(ctxm2)
check("読み直した世界にも、同じ id の容疑者が同じ施設に立つ",
      case_mod.suspect_ids(casem2) == ids_m and all(i in appm2.world.characters for i in ids_m)
      and all(where_is(placesm2, s["id"]) is not None and where_is(placesm2, s["id"]).id == s["spot"]
              for s in casem2["suspects"]),
      [(s["id"], getattr(where_is(placesm2, s["id"]), "id", None), s["spot"]) for s in casem2["suspects"]])
check("名前は控えのまま", [appm2.world.characters[i].name for i in ids_m]
      == [appm.world.characters[i].name for i in ids_m])
first_m = casem2["suspects"][0]
check("読み直した後も話を聞ける", bool(ask(ctxm2, appm2, first_m["id"])) and case_of(ctxm2)["suspects"][0]["heard"])
play_to(ctxm2, appm2, placesm2)
check("決着すると名簿からもローダの控えからも消える",
      not [i for i in ids_m if i in appm2.world.characters]
      and not [i for i in ids_m if modnpc._persisted_entry(appm2, world_mod.OWNER, i) is not None]
      and cast_of(ctxm2) == [])

print("\n[人物] 作れなければ事件を始めない")
real_stand = world_mod.stand_suspect
stand_calls = []


def failing_stand(app, npc_id, area, facility, world=None, write=None):
    stand_calls.append(npc_id)
    if len(stand_calls) >= 3:
        return False
    return real_stand(app, npc_id, area, facility, world=world, write=write)


world_mod.stand_suspect = failing_stand
try:
    ctxb, appb, _pb = boot()
    before_b = set(appb.world.characters)
    press(ctxb, appb, mod.START_LABEL)
finally:
    world_mod.stand_suspect = real_stand
check("3人目を立てられなければ事件を始めない", case_of(ctxb)["stage"] == case_mod.NONE and len(stand_calls) == 3,
      (case_of(ctxb)["stage"], stand_calls))
check("作りかけの人物を残さない（名簿・台帳・ローダの控え）",
      set(appb.world.characters) == before_b and cast_of(ctxb) == []
      and not [i for i in stand_calls if modnpc._persisted_entry(appb, world_mod.OWNER, i) is not None],
      (sorted(set(appb.world.characters) - before_b), cast_of(ctxb)))

print("\n[人物] 作った瞬間に名前を付け替えられても、文と台帳はゲーム上の名前に揃う")


def renaming_stand(app, npc_id, area, facility, world=None, write=None):
    stood = real_stand(app, npc_id, area, facility, world=world, write=write)
    # 名前の重なりを直す MOD の再現: 立った瞬間に別の名前へ付け替える
    app.world.characters[npc_id].name = "付け替え{}".format(npc_id.rsplit("-", 1)[-1])
    return stood


world_mod.stand_suspect = renaming_stand
try:
    ctxr, appr, _pr = boot()
    press(ctxr, appr, mod.START_LABEL)
finally:
    world_mod.stand_suspect = real_stand
caser = case_of(ctxr)
actual_r = {sid: appr.world.characters[sid].name for sid in case_mod.suspect_ids(caser)}
check("事件が始まり、全員が付け替え後の名前で居る",
      caser["stage"] != case_mod.NONE and len(actual_r) == mod.SUSPECT_COUNT
      and all(name.startswith("付け替え") for name in actual_r.values()), actual_r)
word_cards_r = [card for card in caser["cards"] if card.get("giver")]
check("言い直しから出る話の出どころは付け替え後の名前で、言い直しの文は誰の名前も言わない",
      bool(word_cards_r) and all(card["source"] == actual_r[card["giver"][0]] for card in word_cards_r)
      and all(any(name in entry["retort"] for name in actual_r.values()) is False
              for suspect in caser["suspects"] for entry in suspect["statements"]),
      [(card["source"], card["text"]) for card in word_cards_r])
play_to(ctxr, appr, _pr)

print("\n[設置] 主の居る施設が無い町では始めない")
ctxn = FakeCtx()
clean_record(ctxn)
mod.apply(ctxn)
bare_guild = Facility("1", "ギルド", GUILD, owner=None, characters=[])
bare_area = Area("0", "主の居ない町", [bare_guild])
# 人物が0人の世界は、窓口がロードの途中と見て選択肢を足さない。主ではない人物を1人置く
appn = InstantaleApp(World({"0": bare_area}, {"20": Character("20", "NPC20")}), Player(bare_area, bare_guild))
visit(ctxn, appn, bare_guild)
press(ctxn, appn, mod.START_LABEL)
check("断りの文を出して、事件も人物も作らない",
      case_of(ctxn)["stage"] == case_mod.NONE and any(mod.NO_PLACE_TEXT in str(t) for t in appn.texts)
      and set(appn.world.characters) == {"20"}, appn.texts)
one_guild = Facility("1", "ギルド", GUILD, owner="10", characters=["10"])
one_area = Area("0", "施設が1つの町", [one_guild])
ctx1 = FakeCtx()
clean_record(ctx1)
mod.apply(ctx1)
app1 = InstantaleApp(World({"0": one_area}, {"10": Character("10", "NPC10")}), Player(one_area, one_guild))
visit(ctx1, app1, one_guild)
press(ctx1, app1, mod.START_LABEL)
check("施設が1つ・店なしの町でも事件を組める", case_mod.is_active(case_of(ctx1)), case_of(ctx1).get("stage"))
check("その事件も最後まで崩せる", not case_mod.is_active(play_to(ctx1, app1, {"guild": one_guild})))

print("\n[設置] セーブをロードした直後でも、旗が立ちっぱなしでも出る")
ctxl2 = FakeCtx()
clean_record(ctxl2)
mod.apply(ctxl2)
appl2, placesl2 = fresh_world()
appl2.player.location = str(placesl2["guild"].id)       # ロード直後は施設ではなく id の文字列
check("id の文字列でも施設の種類が引ける", world_mod.facility_type(appl2) == GUILD, world_mod.facility_type(appl2))
appl2.facility_screen()
refresh_for(ctxl2, appl2)
check("ロード直後でもギルドにボタンが出る", mod.START_LABEL in appl2.labels(), appl2.labels())
appl2.player.location = "存在しない施設"
check("引き当てられなくても落ちない", world_mod.facility_type(appl2) == "", world_mod.facility_type(appl2))
ctxf, appf, placesf = boot()
appf.in_shopping = True                 # セーブに焼かれて下りない旗
visit(ctxf, appf, placesf["guild"])
check("旗が立っていても施設の画面なら出る", mod.START_LABEL in appf.labels(), appf.labels())
appf.buttons = [{"text": "何か", "spec": None}]
refresh_for(ctxf, appf)
check("施設の画面でなければ足さない", len(appf.buttons) == 1, appf.labels())

print("\n[控え] 世界ごと・主人公ごとに分かれ、世界名だけの控えはいまの周回へ移る")
clean_record(FakeCtx())
ctxw3 = FakeCtx()
path_here = save_case(ctxw3, stub_case("テスト世界", "20"))
path_there = save_case(ctxw3, stub_case("別の世界", "30"))
check("世界ごとに別のファイル", path_here != path_there)
mod.apply(ctxw3)
appw3, placesw3 = fresh_world()
visit(ctxw3, appw3, placesw3["guild"])
check("居る世界の事件が読める", case_mod.is_active(case_of_world(ctxw3, "テスト世界")))
check("別の世界の事件を捨てない", os.path.exists(path_there), path_there)
clean_record(ctxw3)

ctxa2 = FakeCtx()
clean_record(ctxa2)
drop_other_playthroughs("テスト世界")
legacy_case_path = save_case(ctxa2, stub_case("テスト世界", "20"), player=None)
legacy_cast_path = ctxa2.state_path(mod.STATE_DIRNAME, loader_state.world_filename("テスト世界", mod.CAST_SUFFIX))
io.open(legacy_cast_path, "w", encoding="utf-8").write(json.dumps([{"id": "20", "name": "NPC20"}], ensure_ascii=False))
mod.apply(ctxa2)
appa2, placesa2 = fresh_world()
visit(ctxa2, appa2, placesa2["guild"])
moved_case = case_of(ctxa2)
check("世界名だけの事件が、いまの主人公の周回のファイルへ移る",
      case_mod.is_active(moved_case) and moved_case.get("culprit") == "20", moved_case.get("stage"))
check("世界名だけの台帳も移る", ledger_mod.ids(cast_of(ctxa2)) == ["20"], cast_of(ctxa2))
check("移した後、世界名だけのファイルは残らない",
      not os.path.exists(legacy_case_path) and not os.path.exists(legacy_cast_path))
check("移した事件の人物は掃除されない", "20" in appa2.world.characters)
clean_record(ctxa2)

ctxp2 = FakeCtx()
clean_record(ctxp2)
save_case(ctxp2, stub_case("テスト世界", "20"), player="前の主人公")
earlier_cast = ctxp2.state_path(mod.STATE_DIRNAME, loader_state.world_filename(
    playthrough_of("テスト世界", "前の主人公"), mod.CAST_SUFFIX))
io.open(earlier_cast, "w", encoding="utf-8").write(json.dumps([{"id": "22", "name": "NPC22"}], ensure_ascii=False))
mod.apply(ctxp2)
appp2, placesp2 = fresh_world()
visit(ctxp2, appp2, placesp2["guild"])
check("前の主人公の事件は続いていない（新しい噂を聞ける）",
      not case_mod.is_active(case_of(ctxp2)) and mod.START_LABEL in appp2.labels(), appp2.labels())
check("前の主人公の台帳で今の NPC を消さない", "22" in appp2.world.characters)
check("前の主人公の事件と台帳はそのまま残る",
      case_mod.is_active(case_of_world(ctxp2, "テスト世界", "前の主人公")) and os.path.exists(earlier_cast))
clean_record(ctxp2)

print("\n[後始末] 繰り返してもセーブが太らず、置き去りは掃除する")
ctxr, appr, placesr = boot()
baseline, roster_base = len(appr.world_dict["npcs"]), len(appr.world.characters)
counts, rosters, seen_ids = [], [], []
for _round in range(5):
    visit(ctxr, appr, placesr["guild"])
    press(ctxr, appr, mod.START_LABEL)
    during = len([i for i in appr.world_dict["npcs"] if not modnpc.is_mod_npc(i)])
    standing = len(appr.world.characters)
    seen_ids += case_mod.suspect_ids(case_of(ctxr))
    play_to(ctxr, appr, placesr)
    counts.append((during, len(appr.world_dict["npcs"])))
    rosters.append((standing, len(appr.world.characters)))
check("事件中も採番される NPC は増えず、決着すればローダの写しも素データの辞書から消える",
      all(during == baseline and after == baseline for during, after in counts), (baseline, counts))
check("名簿は事件中だけ容疑者のぶん増え、決着すれば元の人数に戻る",
      all(standing == roster_base + mod.SUSPECT_COUNT and after == roster_base for standing, after in rosters),
      (roster_base, rosters))
check("事件ごとに別の id になる", len(set(seen_ids)) == 5 * mod.SUSPECT_COUNT, len(set(seen_ids)))
check("ローダの控えにも残らない",
      not [i for i in seen_ids if modnpc._persisted_entry(appr, world_mod.OWNER, i) is not None])
check("台帳も溜まらない", not ledger_mod.ids(cast_of(ctxr)), cast_of(ctxr))
check("事件簿には5件ぶん残る", len(book_of_playthrough(ctxr)["cases"]) == 5)

ctxl = FakeCtx()
clean_record(ctxl)
mod.apply(ctxl)
appl, placesl = fresh_world()
survivors = sorted(appl.world.characters)
stray, stray_name = "900", CAST_POOL[0]["name"]          # 台帳より前に作られた者（下地の名前をそのまま持つ）
appl.world_dict["npcs"][stray] = dict(world_mod.NEW_NPC_TEMPLATE, id=stray, name=stray_name)
appl.world.characters[stray] = types.SimpleNamespace(
    id=stray, name=stray_name,
    config={"level_of_detail": 2, "is_player": False, "is_dead": False, "difficulty_level": 4})
visit(ctxl, appl, placesl["guild"])
check("下地の名前の置き去りは名前で拾って掃除される", stray not in appl.world_dict["npcs"])
check("元から居た NPC は巻き添えにならない", all(cid in appl.world.characters for cid in survivors))

ctxk, appk, placesk = boot()
press(ctxk, appk, mod.START_LABEL)
alive = list(case_mod.suspect_ids(case_of(ctxk)))
mod.apply(ctxk)                  # 読み直しを模して掃除をもう一度走らせる
visit(ctxk, appk, placesk["guild"])
check("進行中の事件の人物は掃除されない", all(i in appk.world.characters for i in alive)
      and sorted(ledger_mod.ids(cast_of(ctxk))) == sorted(alive))
play_to(ctxk, appk, placesk)

# 立てる途中で落ちた人物: 事件の控えには無く、台帳とローダの控えにだけ残っている
ctxo, appo, placeso = boot()
orphan = world_mod.suspect_id("deadbeef", 0)
world_mod.register_suspect(orphan, {"name": "置き去りの人", "experience_level": 9,
                                    "ability_scores": {key: 10 for key in (
                                        "strength", "dexterity", "constitution", "intelligence", "wisdom",
                                        "charisma")}})
world_mod.stand_suspect(appo, orphan, "0", "2")
io.open(record_path("テスト世界", mod.CAST_SUFFIX), "w", encoding="utf-8").write(
    json.dumps([{"id": orphan, "name": "置き去りの人"}], ensure_ascii=False))
if hasattr(sys, mod.STORE_ATTR):        # ゲームを起動し直した形: 棚のキャッシュが無く、台帳はファイルから読む
    delattr(sys, mod.STORE_ATTR)
ctxo2 = FakeCtx()
mod.apply(ctxo2)
visit(ctxo2, appo, placeso["guild"])
check("事件に載っていない台帳の人物は、名簿・ローダの控え・台帳から片付く",
      orphan not in appo.world.characters and modnpc._persisted_entry(appo, world_mod.OWNER, orphan) is None
      and cast_of(ctxo2) == [], (orphan in appo.world.characters, cast_of(ctxo2)))

ctxw = FakeCtx()
clean_record(ctxw)
appw, placesw = fresh_world()
reused, vanished = "901", "902"
appw.world_dict["npcs"][reused] = dict(world_mod.NEW_NPC_TEMPLATE, id=reused, name="雑貨屋のトマ")
appw.world.characters[reused] = types.SimpleNamespace(
    id=reused, name="雑貨屋のトマ",
    config={"level_of_detail": 2, "is_player": False, "is_dead": False, "difficulty_level": 4})
cast_path = ctxw.state_path(mod.STATE_DIRNAME, loader_state.world_filename(
    loader_state.playthrough_key(appw), mod.CAST_SUFFIX))
io.open(cast_path, "w", encoding="utf-8").write(json.dumps(
    [{"id": reused, "name": CAST_POOL[1]["name"]}, {"id": vanished, "name": CAST_POOL[2]["name"]}],
    ensure_ascii=False))
mod.apply(ctxw)
visit(ctxw, appw, placesw["guild"])
check("同じ id を振られた別人は掃除されない",
      reused in appw.world_dict["npcs"] and reused in appw.world.characters)
check("もう居ない者と別人になった者は台帳から外れる", not ledger_mod.ids(cast_of(ctxw)), cast_of(ctxw))

# 犯人を町に残す設定: 事件の人物のままにせず、本物の住人に作り替えてセーブに書く
mod.ARREST_CULPRIT = False
try:
    ctxp, appp, placesp = boot()
    npcs_before_p = set(appp.world_dict["npcs"])
    press(ctxp, appp, mod.START_LABEL)
    casep = case_of(ctxp)
    culprit_p = casep["culprit"]
    culprit_name_p = appp.world.characters[culprit_p].name
    culprit_spot_p = case_mod.suspect_by_id(casep, culprit_p)["spot"]
    play_to(ctxp, appp, placesp)
finally:
    mod.ARREST_CULPRIT = True
settled_p = sorted(set(appp.world_dict["npcs"]) - npcs_before_p)
check("残す設定では、犯人だけが本物の住人としてセーブに書かれる",
      len(settled_p) == 1 and appp.world_dict["npcs"][settled_p[0]].get("name") == culprit_name_p,
      [(i, appp.world_dict["npcs"][i].get("name")) for i in settled_p])
check("事件の人物としての id は消え、容疑者は全員ローダの控えから消える",
      not [i for i in case_mod.suspect_ids(casep) if i in appp.world.characters
           or modnpc._persisted_entry(appp, world_mod.OWNER, i) is not None])
check("残った住人は元の施設に居て、台帳には「残す」と控える",
      bool(settled_p) and where_is(placesp, settled_p[0]) is not None
      and where_is(placesp, settled_p[0]).id == culprit_spot_p
      and ledger_mod.ids(cast_of(ctxp), kept=True) == settled_p and not ledger_mod.ids(cast_of(ctxp), kept=False),
      cast_of(ctxp))
ctxp3 = FakeCtx()
mod.apply(ctxp3)
visit(ctxp3, appp, placesp["guild"])
check("次の掃除でも、残した住人は消えない", bool(settled_p) and settled_p[0] in appp.world_dict["npcs"])

print("\n[安全] ゲームのものに触らず、残骸を増やさない")


def live_strings(path):
    """実際に使われる文字列だけを集める（docstring は数えない）。"""
    with io.open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), feature_version=(3, 10))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc is not None:
                docstrings.add(doc)
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value not in docstrings}


used_strings = set()
for name in sorted(os.listdir(MOD_DIR)):
    if name.endswith(".py"):
        used_strings |= live_strings(os.path.join(MOD_DIR, name))
check("flag_set を使わない（施設の config に残るため）", "flag_set" not in used_strings)
check("自由施設に触らない", not [s for s in used_strings if "free_facility" in s]
      and not [t for t in ctxp.hooks if "free_facility" in t])
check("effect / elapse / call_phase も使わない", not ({"effect", "elapse", "call_phase"} & used_strings))
ctx3, app3, places3 = boot()
app3.facility_screen()
app3.buttons.insert(0, {"text": mod.START_LABEL, "spec": PhaseSpec("JustSetButtonToNormalPhase", [])})
refresh_for(ctx3, app3)
check("印を失った残骸は1つに戻る", app3.labels().count(mod.START_LABEL) == 1, app3.labels())
app3.buttons.insert(0, {"text": mod.OLD_LABELS[0], "spec": PhaseSpec("JustSetButtonToNormalPhase", [])})
refresh_for(ctx3, app3)
check("前の版が出していたボタンの残骸も落とす", mod.OLD_LABELS[0] not in app3.labels(), app3.labels())

marks = {}
for folder in sorted(os.listdir(MODS_DIR)):
    path = os.path.join(MODS_DIR, folder, "mod.json")
    if not os.path.isfile(path):
        continue
    with io.open(path, encoding="utf-8") as fh:
        entry = json.load(fh).get("entry")
    source_path = os.path.join(MODS_DIR, folder, entry or "")
    if not os.path.isfile(source_path):
        continue
    with io.open(source_path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MARK = "):
                marks.setdefault(line.split("=", 1)[1].strip(), []).append(folder)
                break
check("ボタンの印のキーが他の MOD と衝突していない",
      all(len(owners) == 1 for owners in marks.values()) and '"{}"'.format(mod.MARK) in marks,
      {key: owners for key, owners in marks.items() if len(owners) > 1})

print("\n[世界の鍵] ロード直後でも引け、話の持ち主と案内先は同じ施設を指す")
_loading = types.SimpleNamespace(world=None, world_dict={"world_data": {"world_name": "灰の街"}})
check("`app.world` がまだ無くてもセーブ側から引ける", world_mod.world_name(_loading) == "灰の街")
check("どちらからも引けなければ空文字",
      world_mod.world_name(types.SimpleNamespace(world=None, world_dict={})) == "")
guild_s = Facility("1", "ギルド", GUILD, owner="10", characters=["10"])
inn_free = Facility("2", "主の居ない宿", INN, owner=None)
inn_kept = Facility("4", "主の居る宿", INN, owner="11", characters=["11"])
market_free = Facility("5", "主の居ない闇市", MARKET, owner=None)
area_s = Area("0", "町", [guild_s, inn_free, inn_kept, market_free])
app_s = InstantaleApp(World({"0": area_s}, {cid: Character(cid, "NPC" + cid) for cid in ("10", "11")}),
                      Player(area_s, guild_s))
check("話の持ち主は主の居る宿の主", world_mod.owner_in(app_s, "0", INN) == "11")
check("案内先も同じ宿", world_mod.place_name(app_s, "0", INN) == "主の居る宿")
check("主の居ない種類は挙げる施設にしない",
      MARKET not in world_mod.facility_types_in(app_s, "0") and INN in world_mod.facility_types_in(app_s, "0"))

print("\n[あの晩] 主の人数は本当に居た者を数え、聞いただけでは犯人が決まらない")
rng_s = random.Random(11)
seen_s = {True: [0, 0], False: [0, 0]}
bad_s, fakes_s, extra_s, empty_s = [], 0, 0, 0
for _round in range(300):
    axes_s = patterns_mod.draw_axes(BOOK, rng_s, patterns_mod.axes_wanted(4))
    drawn_s, _why = plot_mod.draw(rng_s, 4, 3, True, rules_for(axes_s))
    rows_s = [row["place"] for row in drawn_s["statements"]]
    claims_s = {who: (row["venue"], tuple(row["span"])) for who, row in enumerate(rows_s)}
    real_s = {who: (row["real"], tuple(row["span"])) for who, row in enumerate(rows_s)}
    sights_s = {who: (row["saw"] or {}).get("who") for who, row in enumerate(rows_s)}
    counts_s = {card["venue"]: card["counts"] for card in drawn_s["cards"] if card["kind"] == plot_mod.VENUE}
    left_s = plot_mod.suspects_left(claims_s, counts_s, sights_s)
    if len(left_s) < 2 or drawn_s["culprit"] not in left_s:
        bad_s.append("left")
    for who, row in enumerate(rows_s):
        tally = seen_s[row["lie"]]
        tally[0] += 1
        tally[1] += 1 if row["saw"] else 0
        if not row["lie"] and not plot_mod.honest_sight(real_s, who, sights_s[who]):
            bad_s.append("honest sight")
        if row["lie"]:
            if not plot_mod.short_bands(claims_s, counts_s, who):
                bad_s.append("no shortage")
            if not any(counts_s[row["venue"]][band] for band in range(plot_mod.BANDS)
                       if plot_mod.covers(row["span"], band)):
                bad_s.append("empty bands")
    culprit_s, heavy_s = drawn_s["culprit"], drawn_s["heavy"]
    if real_s[culprit_s][0] is not None or not plot_mod.covers(real_s[culprit_s][1], plot_mod.CRIME):
        bad_s.append("culprit seen")
    if rows_s[heavy_s]["lie"] and real_s[heavy_s][0] is None:
        bad_s.append("heavy alone")
    back_s = rows_s[culprit_s]["back"]
    # 全員が言い直した後の名乗り。犯人が別の施設を騙った事件では、そこの事件の刻の人数が合わない
    told_s = {who: (row["back"] if row["lie"] else row["venue"], tuple(row["span"])) for who, row in enumerate(rows_s)}
    over_s = [venue for venue in counts_s if plot_mod.head_counts(told_s, venue) != counts_s[venue]]
    if over_s != ([] if back_s is None else [back_s]):
        bad_s.append("second lie")
    fakes_s += back_s is not None
    extra_s += any(counts_s[venue][band] > plot_mod.head_counts(claims_s, venue)[band]
                   for venue in counts_s for band in range(plot_mod.BANDS))
    empty_s += sum(1 for card in drawn_s["cards"] if card["kind"] == plot_mod.VENUE and not card["breaks"])
check("300件とも、話を全部聞いた時点では犯人でありうる者が2人以上残る（本当の犯人を含む）", "left" not in bad_s, bad_s[:3])
check("正直な者の「見た」は、本当の居場所と合う", "honest sight" not in bad_s)
check("居場所の嘘は、挙げた刻のどれかで主の人数と食い違う", "no shortage" not in bad_s)
check("誰も居なかった刻だけを挙げた嘘は無い（見た瞬間に分からない）", "empty bands" not in bad_s)
check("犯人は事件の刻にどの施設にも居ない", "culprit seen" not in bad_s)
check("濃い容疑者の居場所の嘘は、別の施設で裏が取れる", "heavy alone" not in bad_s)
check("全員が言い直した後に人数の合わない施設は、犯人の騙った先だけ", "second lie" not in bad_s)
check("犯人が別の施設を騙る事件と、認める事件の両方が出る", 40 < fakes_s < 200, fakes_s)
check("居たのに黙っている者の居る枠（青）が出る事件が在る", extra_s > 60, extra_s)
check("正直な者しか挙げていない施設にも主の話が在る", empty_s > 0, empty_s)
rate_s = {key: tally[1] / float(tally[0]) for key, tally in seen_s.items()}
check("誰かを見たと言う割合は、嘘をつく者と正直な者で近い（差 0.15 未満）",
      abs(rate_s[True] - rate_s[False]) < 0.15, rate_s)
check("1人しか残らない組は、候補の絞り込みが1人と答える",
      plot_mod.suspects_left({0: (0, (1, 1)), 1: (0, (1, 1)), 2: (0, (0, 0))}, {0: [1, 1, 0]},
                             {0: 1, 1: None, 2: None}) == {0})
swapped_s = json.loads(json.dumps(drawn_s))
venue_card_s = next(card for card in swapped_s["cards"] if card["kind"] == plot_mod.VENUE)
venue_card_s["counts"][1] += 1
check("人数の合わない筋は検算に落ちる",
      any("人数" in why for why in plot_mod.check(swapped_s, rules_for(axes_s))),
      plot_mod.check(swapped_s, rules_for(axes_s)))
night_s = BOOK["night"]
check("刻は3つで、互いの語を含まない",
      len(night_s["bands"]) == 3 and lines_mod.band_words(night_s) == ["宵", "夜半", "明け方"])
check("主の話は刻ごとの人数を言う",
      lines_mod.counts_text(night_s, rng_s, "宿", [1, 2, 0]) == "あの晩、宿に居た客は、宵が一人、夜半が二人、明け方が無しだ")
check("3つの刻とも居なければ、誰も居なかったと言う",
      lines_mod.counts_text(night_s, rng_s, "宿", [0, 0, 0]) == "あの晩、宿に客は一人も居なかった")
spec_s = {"bands": ["宵", "夜半", "明け方"], "want": [["一人", "ひとり"], ["二人"], ["無し", "誰も"]],
          "others": [["二人", "三人"], ["一人", "ひとり", "三人"], ["一人", "ひとり", "二人", "三人"]]}
check("人数の言い換えは通る",
      lines_mod.counts_wrong("宵はひとりだけ、夜半になると二人に増えて、明け方には誰も残っていなかったよ", spec_s) is None)
check("人数を取り違えた文は落ちる",
      lines_mod.counts_wrong("宵は二人、夜半は一人、明け方は誰も居なかった", spec_s) is not None)
check("刻の順が入れ替わった文は落ちる",
      lines_mod.counts_wrong("夜半は二人、宵は一人、明け方は誰も居なかった", spec_s) is not None)
check("刻が抜けた文は落ちる", lines_mod.counts_wrong("宵は一人、夜半は二人だった", spec_s) is not None)

print("\n[主の話] 1件に1項目で受け、件数のずれで話が入れ替わらない")
orders_f = [{"id": "k1", "speaker": "宿の主", "mean": "あの日は早じまいだった", "must": ["宿"], "any": ["早じまい"]},
            {"id": "k2", "speaker": "店の主", "mean": "品は一つ出た", "must": ["品"]}]
prompt_f = writer_mod.build_facts_prompt(orders_f, crime="盗み")
counted_f = [{"id": "k9", "speaker": "宿の主", "mean": "宵が一人、夜半が二人、明け方が無しだ",
              "counts": {"bands": ["宵", "夜半", "明け方"], "want": [["一人"], ["二人"], ["無し"]],
                         "others": [["二人"], ["一人"], ["一人", "二人"]]}}]
check("人数の話のプロンプトは、刻の語の順を守るよう言う",
      "次の語をこの順に必ず入れ、それぞれの人数を変えないこと: 宵／夜半／明け方" in writer_mod.build_facts_prompt(counted_f))
check("人数を取り違えて返った話は落とす",
      writer_mod.read_facts({"fact_1": "宵が二人、夜半が二人、明け方が無しだ"}, counted_f) == {}
      and writer_mod.read_facts({"fact_1": "宵は一人で、夜半には二人、明け方は無しだったよ"}, counted_f)
      == {"k9": "宵は一人で、夜半には二人、明け方は無しだったよ"})
check("プロンプトは項目名で1件ずつ頼む", "■ fact_1 … 宿の主が語る" in prompt_f and "■ fact_2 … 店の主が語る" in prompt_f)
check("項目名で読む", writer_mod.read_facts({"fact_1": "宿は早じまいだったよ", "fact_2": "品は一つ出たね"}, orders_f)
      == {"k1": "宿は早じまいだったよ", "k2": "品は一つ出たね"})
check("余計な項目は読まない、欠けた項目は落とす",
      writer_mod.read_facts({"fact_1": "宿は早じまいだったよ", "fact_3": "品は一つ出たね", "facts": ["品"]}, orders_f)
      == {"k1": "宿は早じまいだったよ"})
check("容疑者のプロンプトは口癖を1つまでと言う",
      "口癖や決まった言い出しは、8つのうち1つにだけ使う" in voice)

print("\n[刻] 話を聞く・問い詰めるたびに1刻過ぎ、使い切ると日が替わる")
c_t = mini_case()
c_t["deadline"] = 5
check("始めは今日の刻が全部残っている", case_mod.ticks_left(c_t) == case_mod.TICKS_PER_DAY)
for _n in range(case_mod.TICKS_PER_DAY - 1):
    due_t = case_mod.spend(c_t)
check("使い切る手前では日は替わらない", due_t == 0 and case_mod.ticks_left(c_t) == 1, (due_t, c_t.get("ticks")))
check("使い切ると1日ぶんが積まれ、刻は戻る",
      case_mod.spend(c_t) == 1 and case_mod.ticks_left(c_t) == case_mod.TICKS_PER_DAY)
check("まだ送っていない日数は、期限までの日数から引いて見せる", case_mod.days_left(c_t, 2) == 2)
check("取り出すと 0 に戻る", case_mod.take_days_due(c_t) == 1 and case_mod.days_left(c_t, 2) == 3)
saved_llm_t, mod.USE_LLM = mod.USE_LLM, False
ctx_t, app_t, places_t = boot()
app_t.world.days_elapsed = 3
press(ctx_t, app_t, mod.START_LABEL)
case_t = case_of(ctx_t)
first_t = case_t["suspects"][0]["id"]
ask(ctx_t, app_t, first_t)
for suspect_t in case_t["suspects"][1:]:
    ask(ctx_t, app_t, suspect_t["id"])
check("容疑者の供述を聞くのは刻を使わない",
      len(case_mod.heard(case_of(ctx_t))) == mod.SUSPECT_COUNT and not case_of(ctx_t).get("ticks"),
      case_of(ctx_t).get("ticks"))
owner_t = case_mod.waiting_owners(case_of(ctx_t))[0]
ask(ctx_t, app_t, owner_t)
check("施設の主から話を聞くと1刻過ぎる", case_of(ctx_t).get("ticks") == 1, case_of(ctx_t).get("ticks"))
ask(ctx_t, app_t, owner_t)
check("同じ主にもう一度話しても刻は過ぎない", case_of(ctx_t).get("ticks") == 1, case_of(ctx_t).get("ticks"))
case_t = case_of(ctx_t)
card_t = case_mod.held(case_t)[0]
honest_t = next(s["id"] for s in case_t["suspects"]
                if [s["id"], "tie"] not in [list(b) for b in card_t["breaks"]])
for _n in range(case_mod.TICKS_PER_DAY - 1):
    confront(ctx_t, app_t, places_t, case_t, card_t["id"], honest_t, "tie")
visit(ctx_t, app_t, places_t["guild"])
check("4刻使うと日が替わる（ゲームの日送りを1日ぶん呼ぶ）",
      app_t.elapsed == [1] and app_t.world.days_elapsed == 4 and not case_of(ctx_t).get("days_due"),
      (app_t.elapsed, app_t.world.days_elapsed, case_of(ctx_t).get("days_due")))
check("日が替わったことを本文に出す", any(mod.DAY_PASSED_TEXT in str(t) for t in app_t.texts))
for owner_t in case_mod.waiting_owners(case_of(ctx_t)):
    ask(ctx_t, app_t, owner_t)
case_t = case_of(ctx_t)
before_t = case_t.get("ticks", 0)
card_t = case_mod.held(case_t)[0]
honest_t = next(s["id"] for s in case_t["suspects"]
                if [s["id"], "tie"] not in [list(b) for b in card_t["breaks"]])
shown_t = confront(ctx_t, app_t, places_t, case_t, card_t["id"], honest_t, "tie")
check("的外れでも1刻過ぎる",
      (case_of(ctx_t).get("ticks", 0) + 4 * len(app_t.elapsed) + 4 * (case_of(ctx_t).get("days_due") or 0))
      == before_t + 4 + 1, (case_of(ctx_t).get("ticks"), app_t.elapsed, before_t))
check("画面の中身に今日の残りの刻が載る",
      shown_t["ticks_per_day"] == case_mod.TICKS_PER_DAY
      and shown_t["ticks_left"] == case_mod.ticks_left(case_of(ctx_t)), shown_t.get("ticks_left"))
check("フックの中で例外が出ていない（刻）", not ctx_t.errors, ctx_t.errors)
mod.USE_LLM = saved_llm_t

print("\n[区画] 区画が何組も在る町では、主人公の居る区画の中だけで組む")
far_inn = Facility("20", "遠い宿", INN, owner="12", characters=["12"])
far_gate = Facility("21", "遠い入口", "entrance")
near_gate = Facility("30", "入口", "entrance")
near_guild = Facility("31", "近いギルド", GUILD, owner="10", characters=["10"])
near_inn = Facility("32", "近い宿", INN, owner="11", characters=["11"])
near_store = Facility("33", "近い店", "general_store", owner="13", characters=["13"])
near_home = Facility("mod:330_real_estate:2", "自分の家", "location")
area_n = Area("0", "町", [])
far_node, near_node = Node([far_gate, far_inn]), Node([near_gate, near_guild, near_inn, near_store, near_home])
far_node.id, near_node.id = "8", "20"
far_node.entrance_facility, near_node.entrance_facility = "21", "30"
area_n.nodes = {"8": far_node, "20": near_node}
app_n = InstantaleApp(World({"0": area_n}, {cid: Character(cid, "NPC" + cid) for cid in ("10", "11", "12", "13")}),
                      Player(area_n, near_guild))
check("主人公の居る区画が引ける", world_mod.node_id(app_n) == "20", world_mod.node_id(app_n))
check("区画を言わなければ土地の最初の宿（前からの動き）", world_mod.owner_in(app_n, "0", INN) == "12")
check("区画を言えば、その中の宿の主", world_mod.owner_in(app_n, "0", INN, node="20") == "11")
check("案内先も同じ区画の宿", world_mod.place_name(app_n, "0", INN, node="20") == "近い宿")
check("置き場所の候補は同じ区画の施設だけ（MOD が足した施設は入れない）",
      [fid for fid, _kind in world_mod.facilities_in(app_n, "0", node="20")] == ["30", "31", "32", "33"])
check("無い区画を言われたら土地の全部を見る", len(world_mod.facilities_in(app_n, "0", node="99")) == 6)
ctxq = FakeCtx()
clean_record(ctxq)
mod.apply(ctxq)
saved_llm_q, mod.USE_LLM = mod.USE_LLM, False
seen_spots = set()
for _round in range(6):
    visit(ctxq, app_n, near_guild)
    press(ctxq, app_n, mod.START_LABEL)
    case_q = case_of(ctxq)
    spots_q = [fid for s in case_q.get("suspects", [])
               for fid, f in list(far_node.facilities.items()) + list(near_node.facilities.items())
               if s["id"] in [str(m) for m in f.characters]]
    seen_spots.add(tuple(spots_q))
    if _round == 0:
        check("事件の控えに区画が残る", case_q.get("node") == "20", case_q.get("node"))
        check("容疑者は全員、主人公の居る区画に立つ",
              len(spots_q) == mod.SUSPECT_COUNT and all(fid in near_node.facilities for fid in spots_q), spots_q)
        check("町の入口には立たせない", "30" not in spots_q, spots_q)
        check("話の持ち主は同じ区画の主",
              all(card["owner"] in ("10", "11", "13") for card in case_q["cards"] if card.get("owner")),
              [card.get("owner") for card in case_q.get("cards", [])])
    quit_case(ctxq, app_n, {"guild": near_guild})
mod.USE_LLM = saved_llm_q
check("立つ場所の並びは事件ごとに変わる", len(seen_spots) > 1, seen_spots)
check("フックの中で例外が出ていない（区画）", not ctxq.errors, ctxq.errors)

print("\n[ログ] 何が起きたか残る")
with io.open(ctx.out_path(mod.LOG_BASENAME), "rb") as fh:
    fh.seek(LOG_START)
    log_now = fh.read().decode("utf-8", "replace")
check("事件を組んだ記録と決着の記録が残る", "case opened" in log_now and "case closed" in log_now)
check("フックの中で例外が出ていない",
      not any(c.errors for c in (ctx, ctxm, ctxm2, ctxb, ctxn, ctx1, ctxr, ctxl, ctxk, ctxo, ctxo2, ctxw, ctxp, ctxp3, ctx3)))

mod.USE_LLM = saved_llm

# ================================================================== 通し（LLM あり）
print("\n[LLM] リクエストを分けて送り、検査を通った文だけを載せる")
TAIL = "……そういうことだ"
SENT = []
PEOPLE = [{"name": "縄綯いのセシル", "job": "縄綯い", "profile": "港で縄を綯って暮らす。",
           "personality": "無口。", "look": "rope"},
          {"name": "湯屋のミナ", "job": "湯屋", "profile": "湯を沸かす。", "personality": "世話好き。", "look": "towel"},
          {"name": "荷改めのトビー", "job": "荷改め", "profile": "荷を検める。", "personality": "細かい。", "look": "ledger"},
          {"name": "鍛冶のガルド", "job": "鍛冶", "profile": "鉄を打つ。", "personality": "無骨。", "look": "hammer"}]


def fake_reply(message):
    """プロンプトを読んで、指定どおりの中身に決まった尻尾を付けて返す偽の LLM。"""
    text = message[0]["content"] if isinstance(message, list) else str(message)
    SENT.append(text)
    if "■ 容疑者" in text:
        return {"premise": "夜のうちに小屋が焼かれた。", "people": PEOPLE}
    means = re.findall(r"中身: (.+)", text)
    if "■ place" in text:
        keys = [key for slot in lines_mod.SLOTS for key in (slot, slot + "_back")]
        out = {key: mean + TAIL for key, mean in zip(keys, means)}
        out["tie"] = "世話になっている"              # 否定になっていないので検査に落ちる
        out.update(miss="何の話か分からん", confession="……そうだ、やった")
        return out
    return {writer_mod.fact_key(index): mean + TAIL for index, mean in enumerate(means)}


class FakeClock:
    """`Clock.schedule_once` を手で進められる形にする。"""

    def __init__(self):
        self.pending = []

    def schedule_once(self, fn, delay=0):
        self.pending.append((delay, fn))

    def schedule_interval(self, fn, poll):
        return None

    def run_due(self, upto=None):
        ready = [(d, f) for d, f in self.pending if upto is None or d <= upto]
        self.pending = [(d, f) for d, f in self.pending if (d, f) not in ready]
        for _delay, fn in sorted(ready, key=lambda pair: pair[0]):
            fn(0)
        return len(ready)


def install_fake_llm(reply):
    module = conversation_functions(types.ModuleType("scripts.llm.llm_manager"))
    module.create_model = lambda model_name, **fields: {"__model__": model_name, "fields": sorted(fields)}
    module.send_request = lambda manager_name, message, structure, **kwargs: reply(message)
    parent = sys.modules.setdefault("scripts", types.ModuleType("scripts"))
    llm_parent = sys.modules.setdefault("scripts.llm", types.ModuleType("scripts.llm"))
    llm_parent.llm_manager = module
    parent.llm = llm_parent
    sys.modules["scripts.llm.llm_manager"] = module


def install_fake_clock():
    clock = FakeClock()
    module = types.ModuleType("kivy.clock")
    module.Clock = clock
    parent = sys.modules.setdefault("kivy", types.ModuleType("kivy"))
    parent.clock = module
    sys.modules["kivy.clock"] = module
    return clock


def pump(clock, done, tries=80):
    for _ in range(tries):
        clock.run_due(upto=0)
        if done():
            return True
        time.sleep(0.05)
    return False


clock = install_fake_clock()
TICK["clock"] = clock
install_fake_llm(fake_reply)
try:
    check("偽の Clock が入った（非同期の経路を通す）", mod.has_clock())
    ctx = FakeCtx()
    clean_record(ctx)
    mod.apply(ctx)
    app, places = fresh_world()
    visit(ctx, app, places["guild"])
    app.is_button_enabled = True
    press(ctx, app, mod.START_LABEL)
    check("最初のリクエストを待つ間はボタンが押せない", app.is_button_enabled is False)
    check("まだ事件は始まっていない", not case_mod.is_active(case_of(ctx)))
    check("事件が始まるまで待てる", pump(clock, lambda: case_mod.is_active(case_of(ctx))))
    check("最初のリクエストは人となりだけ（供述の指定を載せない）",
          "■ 容疑者" in SENT[0] and "中身:" not in SENT[0], SENT[0][:120])
    check("返ってきたらボタンが戻る", app.is_button_enabled is True)
    case = case_of(ctx)
    check("書かせた名前で容疑者が立つ",
          sorted(app.world.characters[i].name for i in case_mod.suspect_ids(case))
          == sorted(p["name"] for p in PEOPLE))
    check("残りの文は裏で書き終わる", pump(clock, lambda: "orders" not in case_of(ctx)), case_of(ctx).get("orders"))
    case = case_of(ctx)
    voices = [text for text in SENT if "■ place" in text]
    check("容疑者1人につき1リクエスト", len(voices) == mod.SUSPECT_COUNT, len(voices))
    check("1リクエストに載る人物は1人",
          all(sum(1 for p in PEOPLE if "【人物】" + p["name"] in text) == 1 for text in voices))
    check("施設の主の話は1リクエスト", sum(1 for text in SENT if "■ fact_1 " in text) == 1)
    check("リクエストに嘘かどうかを書かない", not any("嘘" in text for text in SENT))
    check("検査を通った供述は書かせた文になる",
          all(entry["text"].endswith(TAIL) for s in case["suspects"] for e in [0]
              for entry in s["statements"] if entry["slot"] != "tie"))
    check("検査に落ちた1本だけ定型文のまま",
          all(entry["text"] != "世話になっている" and not entry["text"].endswith(TAIL)
              for s in case["suspects"] for entry in s["statements"] if entry["slot"] == "tie"))
    check("施設の主の話も書かせた文になる",
          all(card["text"].endswith(TAIL) for card in case["cards"] if card["owner"] is not None), case["cards"])
    check("言い直しから出る話は定型文のまま",
          all(not card["text"].endswith(TAIL) for card in case["cards"] if card["owner"] is None))
    check("書かせても筋は変わらない（犯人は3本とも嘘）",
          sum(1 for e in case_mod.suspect_by_id(case, case["culprit"])["statements"] if e["lie"]) == 3)
    final = play_to(ctx, app, places)
    check("書かせた事件も最後まで崩せる", not case_mod.is_active(final))
    check("例外が出ていない", not ctx.errors, ctx.errors)

    # 書かせる間に別のセーブが開かれた。同じ土地の id でも、返った文で事件を始めない
    for label, came_back in (("返った後", True), ("返らないまま期限が来た後", False)):
        ctx = FakeCtx()
        clean_record(ctx)
        mod.apply(ctx)
        app, places = fresh_world()
        visit(ctx, app, places["guild"])
        gate = threading.Event()
        install_fake_llm(lambda message: (gate.wait(5), fake_reply(message))[1])
        app.is_button_enabled = True
        press(ctx, app, mod.START_LABEL)
        app.world = fresh_world()[0].world
        app.texts[:] = []
        if came_back:
            gate.set()
        else:
            clock.run_due()                     # 期限の予約まで進める
        pump(clock, lambda: app.is_button_enabled is not False, tries=20)
        gate.set()
        pump(clock, lambda: False, tries=6)
        check("別のセーブが開かれたら事件を始めず、本文にも出さずに待機を解く（{}）".format(label),
              not case_mod.is_active(case_of(ctx)) and not app.texts and app.is_button_enabled is not False,
              (app.texts, app.is_button_enabled, ctx.errors))
    install_fake_llm(fake_reply)

    # 途中で途切れた書き込みは、残った指定から続ける
    SENT[:] = []
    ctx = FakeCtx()
    clean_record(ctx)
    mod.apply(ctx)
    app, places = fresh_world()
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.START_LABEL)
    ctx.superseded_now = True                    # 人となりが返る前に注入し直された体
    pump(clock, lambda: False, tries=4)
    check("古い世代は事件を始めない", not case_mod.is_active(case_of(ctx)))
    ctx = FakeCtx()
    mod.apply(ctx)
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.START_LABEL)
    pump(clock, lambda: case_mod.is_active(case_of(ctx)))
    pump(clock, lambda: "orders" not in case_of(ctx))
    half = case_of(ctx)
    keep = sorted(case_mod.suspect_ids(half))[:2]
    half["orders"] = {"voices": {npc: {"person": {"name": app.world.characters[npc].name},
                                       "orders": lines_mod.orders_for(drawn, rules, 0, NAMES, VENUES, "v", "i", composed)}
                                 for npc in keep}, "facts": []}
    save_case(ctx, half)
    SENT[:] = []
    ctx = FakeCtx()
    mod.apply(ctx)
    visit(ctx, app, places["guild"])
    check("読み直した後、残った指定のぶんだけ送り直す",
          pump(clock, lambda: "orders" not in case_of(ctx)) and len(SENT) == 2, len(SENT))
finally:
    TICK["clock"] = None
    for name in ("kivy.clock", "kivy", "scripts.llm.llm_manager", "scripts.llm"):
        sys.modules.pop(name, None)

# ================================================================== 名乗り
print("\n[名乗り] mod.json とコードの既定値が一致する")
with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
    manifest = json.load(fh)
for name, spec in manifest["settings"].items():
    check("{} の既定値".format(name), getattr(mod, name, None) == spec["default"],
          (getattr(mod, name, None), spec["default"]))
check("画面に出さない定数を設定に出していない", "PLOT_ATTEMPTS" not in manifest["settings"])
check("自前のボタンの印が他の MOD と別", mod.MARK == "mod_city_case_action")

print("\n失敗 {} 件".format(len(failures)))
if failures:
    for name in failures:
        print("  - " + name)
    sys.exit(1)
print("すべて通った")
