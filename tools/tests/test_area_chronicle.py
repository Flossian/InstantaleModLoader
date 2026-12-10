# -*- coding: utf-8 -*-
"""321_area_chronicle をゲーム抜きで通す。

    python tools/tests/test_area_chronicle.py

偽の世界（`Area.descriptions` 付き）と偽の LLM を差し込み、次を確認する。

  素の関数  … achievements の均し・返答の読み分け・膨張の線・控えの並び
  クリア    … QuestEndManager.execute の後に編纂が走り、
              descriptions が**新しい dict で**差し替わる。
              元の dict は書き換えない（world_data.json へ焼かれる側かもしれない）
  保険      … クリアを取りこぼしても、到着の照合で `done` の遅れから立ち直る
  読めない  … 壊れた返答では前の文面が残り、`done` も進まない（次で再挑戦）
  膨張      … 元の2倍を超えた欄は捨てて前の文面を残す。もう片方は受ける
  絞り      … 新しい功績が多いときは直近 RECENT_DEEDS 件だけを頼み文に載せる
  ロード    … World.__init__ の後に `state\\` の文面が当て直される
  第一声    … 既定 OFF では触らない。ON なら**複製の** profile に1行を足す。
              年代記の無い土地では足さない
  名乗り    … mod.json の既定値とコードの定数が一致する
"""
import importlib.util
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                                   # noqa: E402
from instantale_modloader import gates                              # noqa: E402
from instantale_modloader import i18n                               # noqa: E402
from instantale_modloader import llm as llm_module                  # noqa: E402
from instantale_modloader import modnpc                             # noqa: E402
from instantale_modloader import ui as ui_module                    # noqa: E402
from instantale_modloader.state import PLAYTHROUGH_SEP            # noqa: E402

QUEST_END = "__main__:QuestEndManager.execute"
WORLD_INIT = "__main__:World.__init__"
AREA_MOVE = "__main__:AreaMoveManager.execute"
ELAPSE = "__main__:InstantaleApp.elapse_days"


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
    return matches[0], folder, os.path.join(folder, entry)


MOD_FOLDER, MOD_DIR, MOD = find_mod("_area_chronicle")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
OVERVIEW0 = "深い霧に閉ざされた湿地の町。"
FACILITIES0 = ("町の中心には古い宿があり、旅人は霧を恐れて長居しない。\n"
               "商店の棚は薄く、霧の主の噂が交易を細らせている。")


class Area(object):
    def __init__(self, area_id, name, overview=OVERVIEW0, facilities=FACILITIES0):
        self.id = area_id
        self.name = name
        self.nodes = {}
        self.descriptions = {"overview": overview, "facilities": facilities}


class Character(object):
    def __init__(self, name, area_history=None, current_area=None, profile=""):
        self.name = name
        self.area_history = area_history
        self.current_area = current_area
        self.profile = profile


class World(object):
    def __init__(self, areas, days_elapsed=100):
        self.name = "テスト世界"
        self.areas = areas
        self.quests = {}
        self.days_elapsed = days_elapsed


class App(object):
    def __init__(self, player, world):
        self.player = player
        self.world = world
        self.world_dict = {"world_data": {"world_name": world.name}}
        self.current_quest_data = None


def make_app(achievements=("霧の主を討ち、湿地の霧は晴れた",), area_id="3"):
    history = {area_id: {"achievements": list(achievements), "lawfulness": 10}}
    areas = {"3": Area("3", "霧の湿地"), "7": Area("7", "遠い港")}
    player = Character("旅人リン", area_history=history, current_area=area_id)
    return App(player, World(areas))


class FakeLLM(object):
    """`ask` だけを差し替える。

    他の名前は本物の `instantale_modloader.llm` へ渡す
    （`parse_json` のような素の関数までここに写すと、
    本物を直したときにこちらだけ古くなる）。
    """

    def __getattr__(self, name):
        return getattr(llm_module, name)

    def __init__(self, replies):
        self.replies = list(replies)
        self.asked = []

    def ask(self, ctx, manager_name, message, *, timeout=None, structure=None,
            max_tokens=None, label="llm", write=None):
        self.asked.append({"manager": manager_name, "message": message,
                           "timeout": timeout})
        return self.replies.pop(0) if self.replies else None


class FakeCtx(object):
    _mod = MOD_FOLDER
    # mod_dir を持たない偽物なので、持ち主名は MOD の予備の名前になる（本物の ctx.mod_name は apply の外で None）
    mod_name = None

    def __init__(self):
        self.out_dir = OUT_DIR
        self.state_dir = STATE_DIR
        self.hooks = {}
        self.errors = []
        self.logs = []
        self.ready = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        return ml.read_json(path, default, report=self.log_exc)

    def write_json(self, path, data):
        return ml.write_json(path, data, report=self.log_exc)

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def once(self, write, *args, **kw):
        return ml.ModContext.once(self, write, *args, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def on_ready(self, fn, **kw):
        self.ready.append(fn)
        return True

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


def load_mod(name="area_chronicle_mod"):
    for key in list(sys.modules):
        if key == name or key.startswith(name + "."):
            del sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        name, MOD, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fresh_mod(app, replies=(), **settings):
    """mod を読み直して当て直す。`sys` に置いた入れ物（ワーカーと控え）も落とす。"""
    module = load_mod()
    for key, value in settings.items():
        setattr(module, key, value)
    module.CHECK_INTERVAL = 0.0          # 検査では間引かない
    module.WAIT_POLL = 0.01              # 要約待ちの間隔も詰める
    module.llm = FakeLLM(replies)
    if hasattr(sys, module.STATE_STORE_ATTR):
        delattr(sys, module.STATE_STORE_ATTR)
    ui_module.find_app = lambda: app
    # 窓口の包みは1つの世代に1枚なので、偽の ctx を作り直すたびに忘れさせる（gates.reset_all）。
    # modnpc の関所の印も同じ理由で落とす
    gates.reset_all()
    if hasattr(sys, modnpc.INSTALLED_ATTR):
        delattr(sys, modnpc.INSTALLED_ATTR)
    ctx = FakeCtx()
    module.apply(ctx)
    return module, ctx


def store_of(module):
    return getattr(sys, module.STATE_STORE_ATTR)


def drain(module, timeout=10.0):
    return store_of(module)["worker"].drain(timeout)


def clear_quest(app, area_id="3"):
    """クリアの体裁を作る。`current_quest_data` に依頼を置いてフックを呼ぶ形。"""
    app.current_quest_data = {"quest_title": "霧の主の討伐",
                              "neighboring_settlement_id": area_id,
                              "config": {"status": "completed"}}
    return types.SimpleNamespace(app=app)


#: 控えは周回（世界×主人公）ごと。主人公は `make_app` の「旅人リン」。
PLAYTHROUGH = "テスト世界" + PLAYTHROUGH_SEP + "旅人リン"


def cache_path(module, key):
    from instantale_modloader.state import world_filename
    return os.path.join(STATE_DIR, module.STATE_DIRNAME, world_filename(key))


def read_cache(module, world=PLAYTHROUGH):
    path = cache_path(module, world)
    if not os.path.exists(path):
        return None
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def drop_other_playthroughs(world, keep):
    """`STATE_DIR` のどのフォルダからも、`world` の `keep` 以外の周回のファイルを消す。"""
    from instantale_modloader.state import PLAYTHROUGH_SEP, world_filename
    own = world_filename(keep)
    for folder in os.listdir(STATE_DIR):
        path = os.path.join(STATE_DIR, folder)
        if not os.path.isdir(path):
            continue
        for name in os.listdir(path):
            if name.startswith(world + PLAYTHROUGH_SEP) and name != own:
                os.remove(os.path.join(path, name))


def clear_cache(module):
    path = os.path.join(STATE_DIR, module.STATE_DIRNAME)
    if os.path.isdir(path):
        for name in os.listdir(path):
            os.remove(os.path.join(path, name))


REPLY = json.dumps({"overview": "霧の晴れた湿地の町。",
                    "facilities": "町の中心には古い宿があり、旅人の行き来が戻りつつある。\n"
                                  "商店の棚には品が増え、交易の再開が噂されている。"},
                   ensure_ascii=False)
REPLY2 = json.dumps({"overview": "盗賊の消えた湿地の町。",
                     "facilities": "街道が開き、商店の棚はさらに賑わっている。"},
                    ensure_ascii=False)


def prompt_of(module, index=0):
    return module.llm.asked[index]["message"][0]["content"]


# ------------------------------------------------------------------ 検査
def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    saved_find_app = ui_module.find_app
    try:
        return run()
    finally:
        ui_module.find_app = saved_find_app


def run():
    module = load_mod()

    print("素の関数")
    check("achievements を文字列に均す",
          module.achievements_of({"achievements": ["霧は晴れた", 7, ""]})
          == ["霧は晴れた", "7"])
    check("読めない記録は空のリスト",
          module.achievements_of(None) == []
          and module.achievements_of({"achievements": "1件だけの文字列"})
          == ["1件だけの文字列"])
    check("clean_text が行ごとに空白を畳む",
          module.clean_text("  a  b \n\n c　d ") == "a b\nc d")
    check("acceptable が空と膨張を弾く",
          not module.acceptable("", "元の文", 100)
          and module.acceptable("x" * 200, "元の文", 100)
          and not module.acceptable("x" * 201, "元の文", 100))
    check("JSON の返答を読む",
          module.parse_result(REPLY)["overview"] == "霧の晴れた湿地の町。")
    check("囲み付きの返答も読む",
          module.parse_result("```json\n" + REPLY + "\n```") is not None)
    check("片方の欄しか無い返答は在る方だけ受ける",
          module.parse_result('{"overview": "概要だけ"}')
          == {"overview": "概要だけ", "facilities": ""})
    check("素の文章は受けない（どちらの欄か決められない）",
          module.parse_result("霧が晴れました。") is None
          and module.parse_result("{こわれた json") is None
          and module.parse_result(None) is None)
    check("控えの並びが RECORD_KEYS の順",
          list(module.ordered_record({"done": 1, "area": "3", "extra": 9,
                                      "name": "霧の湿地"}))
          == ["area", "name", "done", "extra"])
    messages = module.build_messages({
        "area_name": "霧の湿地", "overview": OVERVIEW0,
        "facilities": FACILITIES0, "deeds": ["霧の主を討った"]})
    body = messages[0]["content"]
    check("頼み文に現行の案内文と新しい功績が載る",
          OVERVIEW0 in body and "霧を恐れて長居しない" in body
          and "- 霧の主を討った" in body)
    check("頼み文が長さの上限を言う", "字以内" in body)
    check("日本語の世界では出力の言語の指示を足さない（前と同じ1通）",
          len(messages) == 1 and "英語" not in body and body.endswith('"facilities": "書き直した土地の様子"}'))
    with i18n.override("en"):
        english = module.build_messages({"area_name": "Fallow Rest", "overview": "short",
                                         "facilities": "short", "deeds": ["cleared the graveyard"]})
        text = english[0]["content"]
        check("英語の世界では頼み文は日本語のまま、出力の言語の指示を1行足す",
              text.endswith(llm_module.language_rule("en")) and "あなたは「Fallow Rest」" in text, text[-80:])
        check("英語の世界の長さの底は英語の値（概要 250・土地の様子 750）",
              "概要は250字以内、土地の様子は750字以内" in text, text)
        check("第一声の1行は既定のままなら英語（【Region information】を指す）",
              module.mention_text(module.MENTION_TEXT).startswith("Recent changes in this land")
              and "【Region information】" in module.mention_text(module.MENTION_TEXT))
        check("手で書いた1行は書いたまま", module.mention_text("自分の文") == "自分の文")
    check("日本語の世界の第一声の1行は設定のまま", module.mention_text(module.MENTION_TEXT) == module.MENTION_TEXT)
    check("底の表に無い言語は英語の値", module.floor_of(module.OVERVIEW_FLOORS, "ru") == module.OVERVIEW_FLOORS["en"])
    check("日本語の底は前と同じ値", module.floor_of(module.OVERVIEW_FLOORS, "ja") == module.OVERVIEW_FLOOR
          and module.floor_of(module.FACILITIES_FLOORS, "ja") == module.FACILITIES_FLOOR)

    print("クリアで編纂が走る")
    clear_cache(module)
    app = make_app()
    module, ctx = fresh_mod(app, replies=(REPLY,))
    area = app.world.areas["3"]
    before = area.descriptions
    ctx.hooks[QUEST_END](lambda self: None, clear_quest(app))
    check("編纂が終わる", drain(module))
    check("manager_name が自前", module.llm.asked
          and module.llm.asked[0]["manager"] == module.MANAGER_COMPILE)
    check("timeout をキーワードで渡している",
          module.llm.asked[0]["timeout"] == module.COMPILE_TIMEOUT)
    check("descriptions が差し替わる",
          area.descriptions["overview"] == "霧の晴れた湿地の町。"
          and "品が増え" in area.descriptions["facilities"])
    check("元の dict は書き換えない（骨格と共有されうる側）",
          area.descriptions is not before
          and before["overview"] == OVERVIEW0)
    cache = read_cache(module)
    check("控えに done と文面が入る",
          cache and cache["3"]["done"] == 1
          and cache["3"]["overview"] == "霧の晴れた湿地の町。")
    check("控えの並びが固定", list(cache["3"]) == list(module.RECORD_KEYS))
    check("エラーが出ていない", not ctx.errors, ctx.errors)

    print("取りこぼしの保険（到着の照合）")
    clear_cache(module)
    app = make_app()
    module, ctx = fresh_mod(app, replies=(REPLY,))
    ctx.hooks[AREA_MOVE](lambda self, choice: None,
                         types.SimpleNamespace(app=app), None)
    check("到着の照合だけでも編纂が走る", drain(module) and module.llm.asked)
    check("done が進む", read_cache(module)["3"]["done"] == 1)
    asked = len(module.llm.asked)
    ctx.hooks[ELAPSE](lambda self, days: None, app, 1)
    drain(module)
    check("織り込み済みなら何もしない", len(module.llm.asked) == asked)

    print("読めない返答")
    clear_cache(module)
    app = make_app()
    module, ctx = fresh_mod(app, replies=("こわれた返答", REPLY))
    area = app.world.areas["3"]
    ctx.hooks[QUEST_END](lambda self: None, clear_quest(app))
    drain(module)
    check("前の文面が残る", area.descriptions["overview"] == OVERVIEW0)
    check("done は進まない（次で再挑戦できる）", read_cache(module) is None)
    ctx.hooks[ELAPSE](lambda self, days: None, app, 1)
    drain(module)
    check("次の照合で立ち直る",
          area.descriptions["overview"] == "霧の晴れた湿地の町。"
          and read_cache(module)["3"]["done"] == 1)

    print("膨張の却下")
    clear_cache(module)
    app = make_app()
    bloated = json.dumps({"overview": "長" * 500,
                          "facilities": "町は静けさを取り戻した。"},
                         ensure_ascii=False)
    module, ctx = fresh_mod(app, replies=(bloated,))
    area = app.world.areas["3"]
    ctx.hooks[QUEST_END](lambda self: None, clear_quest(app))
    drain(module)
    check("膨らんだ欄は前の文面のまま",
          area.descriptions["overview"] == OVERVIEW0)
    check("もう片方の欄は受ける",
          area.descriptions["facilities"] == "町は静けさを取り戻した。")
    check("受けた組で done が進む", read_cache(module)["3"]["done"] == 1)

    print("功績の絞り")
    clear_cache(module)
    deeds = ["功績その{}".format(n) for n in range(1, 9)]
    app = make_app(achievements=deeds)
    module, ctx = fresh_mod(app, replies=(REPLY,), RECENT_DEEDS=2)
    ctx.hooks[QUEST_END](lambda self: None, clear_quest(app))
    drain(module)
    body = prompt_of(module)
    check("直近2件だけが頼み文に載る",
          "功績その7" in body and "功績その8" in body
          and "功績その6" not in body)
    check("done は総数まで進む", read_cache(module)["3"]["done"] == 8)

    print("待ちの後に書き足された功績")
    # 待ちを抜けた後、頼み文の功績を読むまでの間にゲームが1件書き足した回。
    # 頼み文に入れた件数を控えるので、次の照合で同じ1件を二度織り込まない
    clear_cache(module)
    app = make_app()
    module, ctx = fresh_mod(app, replies=(REPLY, REPLY))
    saved_area_record = ui_module.area_record
    calls = []

    def late_area_record(player, area_id):
        calls.append(area_id)
        if len(calls) == 2:
            player.area_history["3"]["achievements"].append("霧の底で古い祠を見つけた")
        return saved_area_record(player, area_id)

    ui_module.area_record = late_area_record
    try:
        ctx.hooks[QUEST_END](lambda self: None, clear_quest(app))
        drain(module)
    finally:
        ui_module.area_record = saved_area_record
    check("書き足された1件も頼み文に載り、done はその件数まで進む",
          "古い祠" in prompt_of(module) and read_cache(module)["3"]["done"] == 2,
          read_cache(module))
    asked = len(module.llm.asked)
    ctx.hooks[ELAPSE](lambda self, days: None, app, 1)
    drain(module)
    check("次の照合で同じ功績を織り込み直さない", len(module.llm.asked) == asked,
          len(module.llm.asked))

    print("ロード時の当て直し")
    app2 = make_app()                      # 素の文面で作り直した世界
    module, ctx = fresh_mod(app2)          # 控えは前の検査のものが残っている
    world2 = app2.world
    save_dict = {"world_data": {"world_name": "テスト世界"},
                 "player_data": {"name": "旅人リン"}}
    ctx.hooks[WORLD_INIT](lambda self, d, a: None, world2, save_dict, app2)
    check("控えの文面が当たる",
          world2.areas["3"].descriptions["overview"] == "霧の晴れた湿地の町。")
    check("控えの無い土地は素のまま",
          world2.areas["7"].descriptions["overview"] == OVERVIEW0)

    print("同じ世界で作り直した主人公")
    app3 = make_app()
    module, ctx = fresh_mod(app3)
    other = {"world_data": {"world_name": "テスト世界"},
             "player_data": {"name": "別の旅人"}}
    ctx.hooks[WORLD_INIT](lambda self, d, a: None, app3.world, other, app3)
    check("前の主人公の書き直しは当たらない",
          app3.world.areas["3"].descriptions["overview"] == OVERVIEW0)

    print("世界名だけの控え（前の版）")
    kept = read_cache(module)
    clear_cache(module)
    # 別の主人公の周回が在る世界では移さない（ローダの state.adopt）。`out\test\state` は
    # 他の検査と共有なので、この世界の別の周回（他の検査の残り）を先に片付ける
    drop_other_playthroughs("テスト世界", PLAYTHROUGH)
    old_path = cache_path(module, "テスト世界")
    os.makedirs(os.path.dirname(old_path), exist_ok=True)
    with io.open(old_path, "w", encoding="utf-8") as fh:
        json.dump(kept, fh, ensure_ascii=False)
    app4 = make_app()
    module, ctx = fresh_mod(app4)
    ctx.hooks[WORLD_INIT](lambda self, d, a: None, app4.world, save_dict, app4)
    check("見つけた時点の主人公のものとして当たる",
          app4.world.areas["3"].descriptions["overview"] == "霧の晴れた湿地の町。")
    check("周回のファイルへ移り、世界名だけのファイルは消える",
          read_cache(module) == kept and not os.path.exists(old_path))

    print("第一声への差し込み")
    npc = Character("店主", profile="口の固い店主。")
    seen = {}

    def orig(*args, **kwargs):
        seen["args"] = args
        seen["kwargs"] = kwargs
        seen["times"] = seen.get("times", 0) + 1
        return "第一声"

    def starter(site="conversation_starter"):
        """ローダの modnpc の頼み文の関所（`_wrap_prompt`）が引数を束ねた後の手順をなぞる。

        本物の関所は `scripts.llm.llm_manager` の署名で引数を束ねるので、ゲーム抜きでは素通りする。
        ここでは束ねた結果（`character_instance`）から先、層の notes を繋いで複製へ足すところを通す。
        """
        args = {"character_instance": npc}
        stack = modnpc.layers_for("npc-1")
        if stack:
            info = {"site": site, "app": app2, "npc_id": "npc-1",
                    "character": npc, "args": args}
            modnpc.apply_notes(info, stack)
        return orig(**args)

    def mine():
        return [layer for layer in modnpc.layers_for("npc-1")
                if layer["owner"] == "321_area_chronicle"]

    # 既定 OFF（controls は前の検査の控えが残ったまま＝年代記は在る）
    module, ctx = fresh_mod(app2)
    check("既定 OFF では modnpc に層を積まない", not mine(), mine())
    starter()
    check("既定 OFF では触らない", seen["kwargs"]["character_instance"] is npc)
    # ON ＋ 年代記あり
    module, ctx = fresh_mod(app2, MENTION_IN_STARTER=True)
    check("ON なら modnpc に誰にでも効く層（ANY）を積む",
          len(mine()) == 1 and callable(mine()[0]["notes"]), mine())
    starter()
    got = seen["kwargs"]["character_instance"]
    check("複製の profile に1行が足される",
          got is not npc and got.profile.endswith(module.MENTION_TEXT)
          and got.profile.startswith("口の固い店主。"))
    check("本体の NPC は変わらない", npc.profile == "口の固い店主。")
    starter("conversation_facilitator")
    check("第一声以外の頼み文には足さない",
          seen["kwargs"]["character_instance"] is npc)
    # ON ＋ 年代記なし
    clear_cache(module)
    module, ctx = fresh_mod(app2, MENTION_IN_STARTER=True)
    starter()
    check("年代記の無い土地では足さない", seen["kwargs"]["character_instance"] is npc)
    check("本体は必ず1回だけ呼ばれる", seen["times"] == 4)
    # 後の検査に層を残さない（登録簿は sys に残る）
    modnpc.unregister("321_area_chronicle", modnpc.ANY)

    print("名乗り")
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    module = load_mod()
    wrong = [key for key, decl in manifest["settings"].items()
             if getattr(module, key, object()) != decl["default"]]
    check("mod.json の既定値とコードの定数が一致する", not wrong, wrong)
    check("宣言した設定は全部コードに在る",
          all(hasattr(module, key) for key in manifest["settings"]))

    print()
    if failures:
        print("FAILED: " + ", ".join(failures))
        return 1
    print("all good")
    return 0


if __name__ == "__main__":
    sys.exit(main())
