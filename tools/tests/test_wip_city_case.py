# -*- coding: utf-8 -*-
"""902_city_case をゲーム抜きで通す。

    python tools/tests/test_wip_city_case.py

実機でしか分からないこと以外は、ここで確かめる。

  筋       … 役ごとの嘘の本数、嘘を崩す話が1つずつ在ること、犯人は3本・濃い容疑者は2本まで崩せること
  文       … 定型文が自分の検査を通ること、AI への指定に嘘かどうかが載らないこと
  控え     … 聞く・手に入れる・突きつける・口を閉ざす・告発の判定・期限
  事件簿   … 信用の段と報酬、外した事件の真相が後から漏れること
  通し     … 偽のゲームで、依頼を受けてから自白・誤認・打ち切りまで。人物と台帳が片付くこと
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
import time
import types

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
    def __init__(self, character_id, name, category="middle-aged man",
                 profile="素性のある人物。", personality="無口。"):
        self.id = character_id
        self.name = name
        self.category = category
        self.profile = profile
        self.personality = personality
        self.config = {"level_of_detail": 2, "is_player": False,
                       "is_dead": False, "difficulty_level": 4}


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
from instantale_modloader import state as loader_state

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

class FakeCtx:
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

    # ログは本物の `ctx.logger` をそのまま借りる。
    # ここを自前で書くと、
    # 検査だけが別のログ処理を通ることになる（`write_json` と同じ理由）。
    _mod = None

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

    # JSON の出し入れも本物をそのまま借りる（`logger` と同じ理由）。
    def read_json(self, path, default=None):
        import instantale_modloader as _ml
        return _ml.read_json(path, default, report=self.log_exc)

    def write_json(self, path, data, *, indent=1):
        import instantale_modloader as _ml
        return _ml.write_json(path, data, indent=indent, report=self.log_exc)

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
    return {"nights": BOOK["nights"], "stays": BOOK["stays"], "ties": talk["ties"],
            "secrets": talk["secrets"], "axes": axes, "talk": talk}


# ================================================================== 筋
print("[筋] 役ごとの嘘の本数と、嘘を崩す話が条件どおりに組まれる")
rng = random.Random(902)
TRIED = 0
for count, venues, shop in ((4, 3, True), (4, 2, False), (3, 2, True), (3, 1, False), (5, 3, True)):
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
    orders = lines_mod.orders_for(drawn, rules, who, NAMES, VENUES, "焼けた小屋の持ち主", "灯り用の油", composed)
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
check("施設の主の話は容疑者を名指ししない",
      all(not any(name in composed["cards"][o["id"]] for name in NAMES) for o in fact_orders))
voice = writer_mod.build_voice_prompt({"name": NAMES[0], "job": "魚売り", "profile": "p", "personality": "q"},
                                      lines_mod.orders_for(drawn, rules, 0, NAMES, VENUES, "v", "灯り用の油", composed))
check("1人ぶんのプロンプトに別の容疑者の供述が載らない",
      all(composed["statements"][other][slot]["text"] not in voice or
          composed["statements"][other][slot]["text"] == composed["statements"][0][slot]["text"]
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

# ================================================================== 控え
print("\n[控え] 聞く・手に入れる・突きつける・告発する")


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
check("1本では告発が通らない", case_mod.judge(c1, "b") == case_mod.THIN)
case_mod.present(c1, "k2", "b", "means", day=1)
check("2本崩した無実の者を告発すると誤認", case_mod.judge(c1, "b") == case_mod.MISTAKEN)
check("崩していない犯人を告発しても通らない", case_mod.judge(c1, "a") == case_mod.THIN)
case_mod.present(c1, "k1", "a", "place", day=1)
case_mod.present(c1, "k3", "a", "tie", day=1)
check("犯人を2本崩して告発すると解決", case_mod.judge(c1, "a") == case_mod.SOLVED)
out = case_mod.present(c1, "k4", "a", "means", day=1)
check("3本崩すと自白する", out["confessed"] and out["retort"] == "やった", out)
check("無実の者は3本に届かない", all(sum(1 for e in s["statements"] if e["lie"]) < 3
                               for s in c1["suspects"] if s["id"] != "a"))
c2 = mini_case()
case_mod.hear(c2, "c")
case_mod.obtain(c2, "k2")
for _n in range(case_mod.ALARM_LIMIT - 1):
    case_mod.present(c2, "k2", "c", "tie", day=3)
check("上限の手前では口を閉ざさない", case_mod.can_confront(c2, "c", 3))
out = case_mod.present(c2, "k2", "c", "tie", day=3)
check("的外れを重ねると口を閉ざす", out["silenced"] and not case_mod.can_confront(c2, "c", 4), out)
check("日数が経てばまた話す", case_mod.can_confront(c2, "c", 3 + case_mod.SILENT_DAYS))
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
case_mod.close(c1, "a", case_mod.SOLVED, case_mod.CONFESSED)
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
check("画面の中身に、嘘かどうかと崩す先が入らない",
      "lie" not in json.dumps(shown) and "breaks" not in json.dumps(shown))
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
        self.text = ""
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
    for module in (behaviors, graphics, utils, clock):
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
    check("入口が None を返したら（決着）画面を閉じる", shown.opened is False and len(calls) == 3, calls)
    idle = window_mod.open_window(fake_app, view_mod.build(case_mod.empty(), record_mod.empty()))
    check("事件も記録も無いときは、その旨だけを出す", window_mod.NO_CASE in texts_in(idle))
finally:
    for name in FAKE_KIVY:
        sys.modules.pop(name, None)
    window_mod._CLASSES.clear()

# ================================================================== 通し（LLM なし）
print("\n[通し] ギルドで受けて、聞き込み、突きつけて自白させる（定型文）")
OPENED = []


class FakeView:
    def __init__(self, model, on_present, on_dismiss):
        self.model, self.on_present, self.on_dismiss, self.open = model, on_present, on_dismiss, True

    def dismiss(self):
        if self.open:
            self.open = False
            if self.on_dismiss is not None:
                self.on_dismiss()


def fake_open_window(app, model, *, on_present=None, on_dismiss=None, write=None):
    view = FakeView(model, on_present, on_dismiss)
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
    """相手の居る施設で「問い詰める」を押し、話を突きつける。戻り値は描き直しの中身（決着なら None）。"""
    visit(ctx, app, where_is(places, npc_id))
    label = mod.CONFRONT_LABEL.format(name=app.world.characters[str(npc_id)].name)
    press(ctx, app, label)
    out = OPENED[-1].on_present(card_id, str(npc_id), slot)
    settle_clock()
    return out


def play_to(ctx, app, places, stop=None, spare=None):
    """控えの答えを見ながら最後まで遊ぶ。`stop(case)` が真になったらそこで止める。

    `spare` を渡すと、その相手の3本目は崩さない（自白させずに進める）。進めなくなったら、そこで返す。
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
                if not case_mod.statement(case, npc_id, slot)["broken"] and not (
                        npc_id == spare and case_mod.broken_count(case, npc_id) >= 2):
                    confront(ctx, app, places, case, card["id"], npc_id, slot)
                    moved = True
                    break
            if moved:
                break
        if not moved and not case_mod.waiting_owners(case_of(ctx)):
            if spare is not None:
                return case_of(ctx)
            raise AssertionError("stuck: nothing left to present")
    raise AssertionError("the case did not end")


saved_llm, mod.USE_LLM = mod.USE_LLM, False
ctx = FakeCtx()
clean_record(ctx)
mod.apply(ctx)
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
check("進行中はギルドに告発と手帳が出て、噂は出ない",
      mod.ACCUSE_LABEL in app.labels() and mod.NOTEBOOK_LABEL in app.labels()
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

final = play_to(ctx, app, places)
check("最後まで崩すと事件が閉じる", not case_mod.is_active(final), final.get("stage"))
check("控えは空に戻る", final == case_mod.empty(), final)
book = book_of_playthrough(ctx)
check("事件簿に解決（自白）として残る",
      len(book["cases"]) == 1 and book["cases"][0]["verdict"] == case_mod.SOLVED
      and book["cases"][0]["ending"] == case_mod.CONFESSED, book["cases"])
check("記録には名前で残る", all(s["name"] for s in book["cases"][0]["suspects"]), book["cases"][0]["suspects"])
check("報酬を受け取る", app.player.gold == gold_before + mod.REWARD_GOLD, app.player.gold)
check("信用が上がる", book["trust"] == record_mod.GAIN_CONFESSED, book["trust"])
check("容疑者は全員、世界から消える", set(app.world.characters) == before_npcs,
      set(app.world.characters) - before_npcs)
check("台帳も空に戻る", cast_of(ctx) == [], cast_of(ctx))
check("決着の画面は閉じる", not OPENED[-1].open)
check("例外が出ていない", not ctx.errors, ctx.errors)
visit(ctx, app, places["guild"])
check("決着の後は、また噂を聞ける", mod.START_LABEL in app.labels(), app.labels())

# ---------------------------------------------------------------- 誤認・足りない告発・打ち切り・期限
print("\n[告発] 2本崩した無実の者を告発すると誤認になる")
press(ctx, app, mod.START_LABEL)
case = case_of(ctx)
heavy = next(s["id"] for s in case["suspects"]
             if s["id"] != case["culprit"] and sum(1 for e in s["statements"] if e["lie"]) == 2)
visit(ctx, app, places["guild"])
press(ctx, app, mod.ACCUSE_LABEL)
refresh_for(ctx, app)
check("告発の画面に容疑者が並ぶ",
      sum(1 for label in app.labels() if str(label).startswith(mod.ACCUSE_ONE_PREFIX)) == mod.SUSPECT_COUNT,
      app.labels())
press_mark(ctx, app, mod.ACCUSE_PREFIX + heavy)
check("崩していない相手の告発は通らず、事件は続く",
      case_mod.is_active(case_of(ctx)) and case_of(ctx)["thin"] == 1
      and any(mod.THIN_TEXT in str(t) for t in app.texts))
press(ctx, app, mod.LEAVE_LABEL)
refresh_for(ctx, app)
app.world.days_elapsed = 3 + 3 + mod.DEADLINE_DAYS + 1
visit(ctx, app, places["guild"])
case = case_of(ctx)
check("期限を過ぎると犯人がもう一度動く",
      case["strikes"] == 1 and any("また起きた" in str(t) for t in app.texts), case.get("strikes"))
visit(ctx, app, places["guild"])
check("同じ期限では二度数えない", case_of(ctx)["strikes"] == 1)
def heavy_of(found):
    return next(s["id"] for s in found["suspects"]
                if s["id"] != found["culprit"] and sum(1 for e in s["statements"] if e["lie"]) == 2)


# 濃い容疑者の2本目が犯人の3本目の言い直しからしか出ない筋では、自白のほうが先になる。
# そういう筋に当たったら打ち切って、次の事件で試す
for _try in range(40):
    case = case_of(ctx)
    heavy = heavy_of(case)
    play_to(ctx, app, places, stop=lambda found: case_mod.broken_count(found, heavy) >= 2, spare=case["culprit"])
    if case_mod.broken_count(case_of(ctx), heavy) >= 2:
        break
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.ACCUSE_LABEL)
    refresh_for(ctx, app)
    press(ctx, app, mod.GIVE_UP_LABEL)
    visit(ctx, app, places["guild"])
    press(ctx, app, mod.START_LABEL)
check("濃い容疑者は2本まで崩せる", case_mod.broken_count(case_of(ctx), heavy) == 2)
strikes_then = case_of(ctx)["strikes"]
trust_then = book_of_playthrough(ctx)["trust"]
gold_before = app.player.gold
visit(ctx, app, places["guild"])
press(ctx, app, mod.ACCUSE_LABEL)
refresh_for(ctx, app)
press_mark(ctx, app, mod.ACCUSE_PREFIX + heavy)
book = book_of_playthrough(ctx)
check("誤認として閉じる",
      not case_mod.is_active(case_of(ctx)) and book["cases"][-1]["verdict"] == case_mod.MISTAKEN, book["cases"][-1])
check("誤認では報酬が出ず、信用が下がる",
      app.player.gold == gold_before and book["trust"] == max(0, trust_then - record_mod.LOSS_MISTAKEN), book)
check("誤認でも容疑者は全員消える", set(app.world.characters) == before_npcs)
check("重ねられた事件の数が記録に残る", book["cases"][-1]["strikes"] == strikes_then)

print("\n[打ち切り] 諦めると事件が消え、人物も消える")
visit(ctx, app, places["guild"])
press(ctx, app, mod.START_LABEL)
visit(ctx, app, places["guild"])
press(ctx, app, mod.ACCUSE_LABEL)
refresh_for(ctx, app)
press(ctx, app, mod.GIVE_UP_LABEL)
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
visit(ctx, app, places["guild"])
press(ctx, app, mod.ACCUSE_LABEL)
refresh_for(ctx, app)
press(ctx, app, mod.GIVE_UP_LABEL)

print("\n[前の形] 特徴の照合で絞る形の控えは打ち切る")
clean_record(ctx)
save_case(ctx, {"stage": "investigating", "world": "テスト世界", "area": "0", "culprit": "900",
                "suspects": [{"id": "900", "tell": "", "claim": ""}], "clues": []})
ctx = FakeCtx()
mod.apply(ctx)
app, places = fresh_world()
visit(ctx, app, places["guild"])
check("前の形の事件は消え、噂から始め直せる",
      case_of(ctx) == case_mod.empty() and mod.START_LABEL in app.labels(), (case_of(ctx), app.labels()))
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
check("作った NPC もその並びで書かれている",
      len(GENERATED) >= mod.SUSPECT_COUNT and all(tuple(data) == SAVE_NPC_FIELDS for data in GENERATED),
      len(GENERATED))
check("knowledge はリスト（辞書ではない）", all(isinstance(data.get("knowledge"), list) for data in GENERATED))

print("\n[人物] 作れなければ事件を始めない")
COLLIDING_IDS["on"] = True
ctxc, appc, _pc = boot()
press(ctxc, appc, mod.START_LABEL)
casec = case_of(ctxc)
check("採番が進まない実装でも、同じ人物を並べない（始めない）",
      casec["stage"] == case_mod.NONE or len(set(case_mod.suspect_ids(casec))) == len(casec["suspects"]),
      case_mod.suspect_ids(casec))
COLLIDING_IDS["on"] = False
GENERATE_FAILS["on"] = True
ctxb, appb, _pb = boot()
before_b = set(appb.world.characters)
press(ctxb, appb, mod.START_LABEL)
check("生成に失敗したら事件を始めない", case_of(ctxb)["stage"] == case_mod.NONE, case_of(ctxb)["stage"])
check("作りかけの人物を残さない", set(appb.world.characters) == before_b and cast_of(ctxb) == [])
GENERATE_FAILS["on"] = False

print("\n[人物] 作った瞬間に名前を付け替えられても、文と台帳はゲーム上の名前に揃う")
RENAMING["on"] = True
ctxr, appr, _pr = boot()
press(ctxr, appr, mod.START_LABEL)
RENAMING["on"] = False
caser = case_of(ctxr)
actual_r = {sid: appr.world.characters[sid].name for sid in case_mod.suspect_ids(caser)}
check("事件が始まり、全員が付け替え後の名前で居る",
      caser["stage"] != case_mod.NONE and len(actual_r) == mod.SUSPECT_COUNT
      and all(name.startswith("付け替え") for name in actual_r.values()), actual_r)
word_cards_r = [card for card in caser["cards"] if card.get("giver")]
check("言い直しから出る話の出どころと文は、付け替え後の名前で書かれている",
      bool(word_cards_r) and all(card["source"] == actual_r[card["giver"][0]] for card in word_cards_r)
      and all(any(name in card["text"] for name in actual_r.values()) for card in word_cards_r),
      [(card["source"], card["text"]) for card in word_cards_r])
check("台帳の名前も付け替え後のもの（後始末で本人と認められる）",
      sorted(entry["name"] for entry in cast_of(ctxr)) == sorted(actual_r.values()), cast_of(ctxr))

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
baseline = len(appr.world_dict["npcs"])
counts = []
for _round in range(5):
    visit(ctxr, appr, placesr["guild"])
    press(ctxr, appr, mod.START_LABEL)
    during = len(appr.world_dict["npcs"])
    play_to(ctxr, appr, placesr)
    counts.append((during, len(appr.world_dict["npcs"])))
check("事件中は容疑者のぶんだけ増える",
      all(during == baseline + mod.SUSPECT_COUNT for during, _after in counts), (baseline, counts))
check("決着すれば必ず元の人数に戻る", all(after == baseline for _during, after in counts), (baseline, counts))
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
check("進行中の事件の人物は掃除されない", all(i in appk.world_dict["npcs"] for i in alive))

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

ctxp, appp, placesp = boot()
press(ctxp, appp, mod.START_LABEL)
casep = case_of(ctxp)
guarded = next(i for i in case_mod.suspect_ids(casep) if i != casep["culprit"])
appp.party = [guarded, "player"]
play_to(ctxp, appp, placesp)
check("パーティーに居る容疑者は残る", guarded in appp.world_dict["npcs"])
check("それ以外の人物は消える",
      not [i for i in case_mod.suspect_ids(casep) if i != guarded and i in appp.world_dict["npcs"]])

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

print("\n[ログ] 何が起きたか残る")
with io.open(ctx.out_path(mod.LOG_BASENAME), "rb") as fh:
    fh.seek(LOG_START)
    log_now = fh.read().decode("utf-8", "replace")
check("事件を組んだ記録と決着の記録が残る", "case opened" in log_now and "case closed" in log_now)
check("フックの中で例外が出ていない",
      not any(c.errors for c in (ctx, ctxc, ctxb, ctxn, ctx1, ctxr, ctxl, ctxk, ctxw, ctxp, ctx3)))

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
    return {"facts": [mean + TAIL for mean in means]}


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
    module = types.ModuleType("scripts.llm.llm_manager")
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
    check("施設の主の話は1リクエスト", sum(1 for text in SENT if "件目:" in text) == 1)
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
