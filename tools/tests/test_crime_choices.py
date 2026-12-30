# -*- coding: utf-8 -*-
"""336_crime_overhaul の選択肢を、ローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に載せて通す。

    python tools/tests/test_crime_choices.py

336 を丸ごと apply し、窓口の包み（組み直し・押下・保存）を偽のゲームに載せて流す。

  脱獄   … 服役の画面に「脱獄を試みる」。押すと一覧（MOD だけの画面）。一覧で保存するとセーブには年ごとの画面が残り、
           読み直しても一覧に戻る。「やめる」で年ごとの画面に戻る。年ごとの画面が替われば一覧は閉じる。
           一覧の間は牢の中だと窓口 `confinement` に知らせる
  事務所 … 公式の「裏の依頼掲示板」の枠を同じ場所で差し替える（ゲームのボタンは書き換えない。保存の間は元に戻る）。
           押すと裏の仕事の一覧（MOD だけの画面）。依頼のボタンの押下はゲームへ流す。
           作ってから 30 日経った仕事は、日数が進んだ後に取り下げる（受けている最中と片付けた仕事は除く）
  前の版 … 前の版の印（`mod_crime_incentive_action`）のボタンは、自前のものは外し、ゲームのボタンからは印だけ外す
"""
import importlib
import os
import shutil
import sys
import tempfile
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)


class FakeClock(object):
    onces, intervals = [], []

    @staticmethod
    def schedule_once(fn, delay=0):
        FakeClock.onces.append(fn)

    @staticmethod
    def schedule_interval(fn, interval):
        FakeClock.intervals.append(fn)

    @staticmethod
    def tick():
        onces, FakeClock.onces = FakeClock.onces, []
        for fn in onces:
            fn(0)


kivy = types.ModuleType("kivy")
kivy_clock = types.ModuleType("kivy.clock")
kivy_clock.Clock = FakeClock
kivy.clock = kivy_clock
sys.modules.setdefault("kivy", kivy)
sys.modules["kivy.clock"] = kivy_clock

import instantale_modloader as ml  # noqa: E402
from instantale_modloader import choices, confinement, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              " ({})".format(detail) if detail and not cond else ""))
    if not cond:
        failures.append(name)


STATE = tempfile.mkdtemp(prefix="crime_choices_test_")
OUT = tempfile.mkdtemp(prefix="crime_choices_out_")
matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_crime_overhaul"))
MOD_DIR = os.path.join(MODS_DIR, matches[0])


class Ctx(BaseCtx):
    def __init__(self):
        self._mod = matches[0]
        self.mod_dir = MOD_DIR
        self.mod_name = matches[0]
        self.generation = "g1"
        self.hooks = {}
        self.errors = []
        self.state_dir = STATE
        self.lines = []

    def wrap(self, target, **kw):
        def deco(fn):
            self.hooks.setdefault(target, []).append(fn)
            return fn
        return deco

    def hook(self, target):
        """同じ対象を包んだフックを、本物と同じく重ねて呼ぶ（先に包んだものが内側）。

        最後の1枚だけを呼ぶと、窓口 `choices` の包みを先に立てたとき（追手が入口で最初に預ける）に
        保存の包みが呼ばれない。本物のローダでは `choices` の包みは 336 より前の MOD が立てるので内側にある。
        """
        layers = list(self.hooks[target])

        def call(orig, *args, **kwargs):
            inner = orig
            for fn in layers:
                inner = (lambda fn, below: lambda *a, **k: fn(below, *a, **k))(fn, inner)
            return inner(*args, **kwargs)
        return call

    def logger(self, name, **kw):
        return self.lines.append

    def log(self, line, **kw):
        self.lines.append(line)

    def log_exc(self, line):
        import traceback
        self.errors.append(line + "\n" + traceback.format_exc())

    def on_ready(self, fn):
        pass

    def state_path(self, *parts):
        path = os.path.join(STATE, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def out_path(self, *parts):
        path = os.path.join(OUT, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        return ml.read_json(path, default)

    def write_json(self, path, data, indent=1):
        return ml.write_json(path, data, indent=indent)


class Spec(object):
    def __init__(self, cls_name, args=()):
        self.cls_name, self.args = cls_name, list(args)


main = sys.modules["__main__"]
main.PhaseSpec = Spec


class World(object):
    def __init__(self):
        self.characters = {"1": types.SimpleNamespace(name="誰か", config={}, relationship={})}
        self.world_name = "検査の世界"
        self.quests = {}


def make_app(ctx):
    app = types.SimpleNamespace()
    app.world = World()
    app.player = types.SimpleNamespace(name="主人公", location=None, inventory={}, gold=5000)
    app.save_data_dict = {"player_data": {"name": "主人公"}}
    app.party = ["player"]
    app.in_conversation = False
    app.to_display_buttons = []
    app.buttons = []
    app.pressed = []
    app.written = []

    def refresh_choice_buttons(reset_page=False):
        ctx.hook(choices.REFRESH_TARGET)(
            lambda self, *a, **k: setattr(app, "to_display_buttons", [b.get("text") for b in app.buttons]), app)

    def save_game():
        ctx.hook(choices.SAVE_TARGET)(lambda self: app.written.append([b.get("text") for b in app.buttons]), app)

    def press(index):
        return ctx.hook(choices.PRESS_TARGET)(lambda self, i: app.pressed.append(app.buttons[i].get("text")), app, index)

    app.refresh_choice_buttons = refresh_choice_buttons
    app.save_game = save_game
    app.press = press
    app.process_choice = lambda phase, text: app.pressed.append(("phase", type(phase).__name__, text))
    return app


def texts(app):
    return [b.get("text") for b in app.buttons]


def index_of(app, text):
    return next(i for i, b in enumerate(app.buttons) if str(b.get("text") or "").startswith(text))


choices.reset()
confinement.reset()
package = types.ModuleType("crime_overhaul_choices_parts")
package.__path__ = [MOD_DIR]
sys.modules[package.__name__] = package
entry = importlib.import_module(package.__name__ + ".crime_overhaul")
prison = importlib.import_module(package.__name__ + ".prison")
jailbreak = importlib.import_module(package.__name__ + ".jailbreak")
office = importlib.import_module(package.__name__ + ".office")
common = importlib.import_module(package.__name__ + ".common")
ctx = Ctx()
entry.apply(ctx)
app = make_app(ctx)
ui.find_app = lambda *a, **k: app
check("apply で例外が無い", not ctx.errors, ctx.errors)

# ================================================================ 脱獄
print("[脱獄] 服役の画面と、MOD だけの画面の一覧")
serve = {"text": jailbreak.SERVE_TEXT, "spec": Spec(jailbreak.SERVE_SPEC, [3, "窃盗", "店で盗んだ", 5])}
year = [serve]
app.buttons = list(year)
app.refresh_choice_buttons()
menu_label = jailbreak.MENU_LABEL.format(prep=0, max=entry.JAILBREAK_PREP_MAX)
check("服役の画面に「脱獄を試みる」（「服役する」の後ろ）", texts(app)[:2] == [jailbreak.SERVE_TEXT, menu_label], texts(app))
app.press(index_of(app, "脱獄を試みる"))
FakeClock.tick()
check("押すと一覧（備え・決行・やめる）", jailbreak.BACK_LABEL in texts(app) and jailbreak.SERVE_TEXT not in texts(app)
      and any(t.startswith("脱獄を決行する") for t in texts(app)), texts(app))
check("一覧の間は牢の中だと知らせる", bool(confinement.why(app)[0]), confinement.why(app))
app.save_game()
check("一覧で保存すると、セーブには年ごとの画面（「服役する」）が残る", app.written[-1] == [jailbreak.SERVE_TEXT],
      app.written)
# ロード: 世界が入れ替わり、セーブの一覧（年ごとの画面）が戻る。メモリの控えは消えた（起動し直した）形
app.world = World()
app.buttons = [{"text": jailbreak.SERVE_TEXT, "spec": Spec(jailbreak.SERVE_SPEC, [3, "窃盗", "店で盗んだ", 5])}]
choices._store()["opened"].clear()
app.refresh_choice_buttons()
check("読み直しても一覧に戻る", jailbreak.BACK_LABEL in texts(app) and jailbreak.SERVE_TEXT not in texts(app), texts(app))
app.press(index_of(app, jailbreak.BACK_LABEL))
FakeClock.tick()
check("「やめる」で年ごとの画面に戻る", texts(app)[:2] == [jailbreak.SERVE_TEXT, menu_label], texts(app))
check("戻った後は牢の中だと知らせない（年ごとの画面は服役のボタンで分かる）", not confinement.why(app)[0],
      confinement.why(app))
app.press(index_of(app, "脱獄を試みる"))
FakeClock.tick()
app.buttons[:] = []                         # ゲームが別の画面へ進んだ（年ごとの画面ではない）
app.buttons.append({"text": "出る", "spec": Spec("MovePhaseManager", ["1", "2", "3"])})
app.refresh_choice_buttons()
check("年ごとの画面が替われば一覧は閉じる", choices.opened(app) is None and texts(app) == ["出る"], texts(app))

# ================================================================ 事務所
print("[事務所] 公式の枠の差し替えと、裏の仕事の一覧")
facility = types.SimpleNamespace(id="9", facility_type=office.OFFICE_FACILITY_TYPE, owner="1", name="裏の事務所")
app.player.location = facility
board = {"text": office.OFFICIAL_BOARD_LABEL + "（※未実装）", "spec": Spec(office.NOT_IMPLEMENTED_SPEC)}
leave = {"text": "出る", "spec": Spec("MovePhaseManager", ["1", "2", "3"])}
unlocked = office.underworld.unlocked
office.underworld.unlocked = lambda weight, pct: [office.underworld.KINDS[0]]   # 種類が1つ解禁されている
try:
    app.buttons = [board, leave]
    app.refresh_choice_buttons()
    check("公式の枠を同じ場所で差し替える", texts(app) == [office.OFFICIAL_BOARD_LABEL, "出る"]
          and choices.ours(app.buttons[0]) and app.buttons[0]["spec"] is board["spec"], texts(app))
    check("ゲームのボタンは書き換えない", board["text"] == office.OFFICIAL_BOARD_LABEL + "（※未実装）", board)
    app.save_game()
    check("保存の間は元の枠に戻る", app.written[-1] == [office.OFFICIAL_BOARD_LABEL + "（※未実装）", "出る"], app.written)
    app.press(0)
    FakeClock.tick()
    check("押すと裏の仕事の一覧（探す・やめる）", texts(app) == [office.SEARCH_LABEL, office.BACK_LABEL], texts(app))
    app.save_game()
    check("一覧で保存すると、セーブには事務所の選択肢が残る",
          app.written[-1] == [office.OFFICIAL_BOARD_LABEL + "（※未実装）", "出る"], app.written)
    app.press(1)
    FakeClock.tick()
    check("「やめる」で事務所の選択肢に戻る", texts(app) == [office.OFFICIAL_BOARD_LABEL, "出る"], texts(app))
    # 盗品の窓を開いている間は、fence が選択肢を「出る」「会話する」に絞る。絞った並びを「公式の枠が無い」と記録しない
    import gc  # noqa: E402
    env = next(obj for obj in gc.get_objects() if isinstance(obj, common.Env) and obj.ctx is ctx)
    no_way = [line for line in ctx.lines if "no way in" in str(line)]
    env.fence["broker"] = "1"
    app.is_popup_window_opened = True          # 売買の窓が開いている（閉じていると fence が控えを片付ける）
    try:
        app.buttons = [leave]
        app.refresh_choice_buttons()
        check("盗品の窓の間は、絞った並びを公式の枠が無いと記録しない",
              [line for line in ctx.lines if "no way in" in str(line)] == no_way and texts(app) == ["出る"], ctx.lines[-3:])
    finally:
        env.fence["broker"] = None
        app.is_popup_window_opened = False
    app.buttons = [leave]
    app.refresh_choice_buttons()
    check("窓を閉じた後に本当に枠が無ければ記録する",
          len([line for line in ctx.lines if "no way in" in str(line)]) == len(no_way) + 1, ctx.lines[-3:])
    app.buttons = [board, leave]
    app.refresh_choice_buttons()
    with common._store()["worlds"].lock:
        key = common._store()["worlds"].playthrough(app)
        common._store()["worlds"].load(key)["underworld"] = {"77": {"kind": "smuggle", "area": ""}}
    app.world.quests = {"77": types.SimpleNamespace(quest_title="密輸の仕事", config={"status": "incomplete"})}
    ui_quest_of = ui.quest_of
    ui.quest_of = lambda a, qid: a.world.quests.get(str(qid))
    try:
        app.press(0)
        FakeClock.tick()
        check("片付けていない仕事はゲームの依頼のボタンの写しで並ぶ", texts(app)[0] == "密輸の仕事"
              and ui.spec_cls_name(app.buttons[0]) == office.QUEST_CHOICE_SPEC, texts(app))
        app.pressed[:] = []
        app.press(0)
        check("依頼のボタンの押下はゲームへ流す", app.pressed == ["密輸の仕事"], app.pressed)
    finally:
        ui.quest_of = ui_quest_of
    choices.close_screen(app)
finally:
    office.underworld.unlocked = unlocked

print("[事務所] 受注期限（作ってから {} 日で取り下げる）".format(office.OLD_DEADLINE_DAYS))
from instantale_modloader import durations  # noqa: E402


def days_after():
    """日数が進んだ後の処理（ローダの日数の関所に置いた 336 の登録）を呼ぶ。"""
    entry = next(entry for owner, entry in durations.DAYS_HOOKS.entries() if owner.endswith(":underworld"))
    entry["after"](types.SimpleNamespace(app=app, memo=None))


with common._store()["worlds"].lock:
    key = common._store()["worlds"].playthrough(app)
    bucket = common._store()["worlds"].load(key)
    bucket["underworld"] = {"90": {"kind": "smuggle", "area": "", "day": 100},       # 期限に届く
                            "91": {"kind": "smuggle", "area": "", "day": 101},       # 1日足りない
                            "94": {"kind": "smuggle", "area": "", "day": 10, "limit": 120},   # 期限に届く
                            "95": {"kind": "smuggle", "area": "", "day": 11, "limit": 120},   # 1日足りない
                            "92": {"kind": "smuggle", "area": "", "day": 100},       # 受けている最中
                            "93": {"kind": "smuggle", "area": ""}}                    # 版3までの控え（作った日が無い）
app.world.quests = {qid: types.SimpleNamespace(id=qid, quest_title="仕事" + qid, config={"status": "incomplete"})
                    for qid in ("90", "91", "92", "93", "94", "95")}
app.save_data_dict["quests"] = {qid: {"id": qid} for qid in app.world.quests}
app.world.days_elapsed = 130
app.current_quest_data = {"id": "92"}
ui_quest_of = ui.quest_of
ui.quest_of = lambda a, qid: a.world.quests.get(str(qid))
try:
    days_after()
    jobs = common._store()["worlds"].load(key)["underworld"]
    check("{} 日経った仕事は世界から片付け、控えからも外す".format(office.OLD_DEADLINE_DAYS),
          "90" not in jobs and "90" not in app.world.quests and "90" not in app.save_data_dict["quests"],
          (sorted(jobs), sorted(app.world.quests)))
    check("期限の控えがある仕事は、その日数で見る", "94" not in jobs and "95" in jobs, sorted(jobs))
    jobs.pop("95")
    check("期限に届いていない仕事は残る", "91" in jobs and "91" in app.world.quests, sorted(jobs))
    check("受けている最中の仕事は取り下げない", "92" in jobs and "92" in app.world.quests, sorted(jobs))
    check("作った日の無い控えは、見た日を作った日にする", jobs.get("93", {}).get("day") == 130, jobs.get("93"))
    app.current_quest_data = None
    days_after()
    check("帰還した後の見回りで、期限の過ぎた仕事を取り下げる", "92" not in jobs and "92" not in app.world.quests
          and "91" in jobs and "93" in jobs, sorted(jobs))
    app.world.quests["91"].config["status"] = "completed"
    app.world.days_elapsed = 200
    days_after()
    check("片付けた仕事は取り下げない（帰還の側で片付く）", "91" in app.world.quests and "93" not in app.world.quests,
          sorted(app.world.quests))
finally:
    ui.quest_of = ui_quest_of
    app.current_quest_data = None
    del app.world.days_elapsed
    app.save_data_dict.pop("quests", None)
    with common._store()["worlds"].lock:
        common._store()["worlds"].load(key).pop("underworld", None)

print("[事務所] 依頼人の窓口と、片付いた依頼の控え")
from instantale_modloader import board as loader_board  # noqa: E402
from instantale_modloader import quest_clients  # noqa: E402
with common._store()["worlds"].lock:
    key = common._store()["worlds"].playthrough(app)
    bucket = common._store()["worlds"].load(key)
    bucket["underworld"] = {"77": {"kind": "smuggle", "area": "", "client": "1"},
                            "76": {"kind": "smuggle", "area": ""}}           # 版3までの控え（依頼人の id が無い）
    bucket["rescue"] = {"quest": "80", "area": "", "name": "手引き役", "title": "処刑場からの脱出", "client": "5"}
    common.remember_past(bucket, "78", "済んだ密輸", client="1")
    common.remember_past(bucket, "79", "前の周回の題", client="1")
check("片付いた依頼の控えに題と依頼人を残す",
      bucket[common.PAST_KEY]["78"] == {"title": "済んだ密輸", "client": "1", "name": ""}, bucket.get(common.PAST_KEY))
app.world.quests = {"77": types.SimpleNamespace(quest_title="密輸の仕事", config={"status": "incomplete"}),
                    "78": types.SimpleNamespace(quest_title="済んだ密輸", config={"status": "completed"}),
                    "79": types.SimpleNamespace(quest_title="別の依頼", config={"status": "completed"}),
                    # 版3までに片付けた裏の仕事（控えに無い）。依頼人の欄は事務所の主（人物 1「誰か」）の名前
                    "81": types.SimpleNamespace(quest_title="古い密輸", client_name="誰か", config={"status": "completed"}),
                    "82": types.SimpleNamespace(quest_title="表の依頼", client_name="別人", config={"status": "completed"}),
                    "83": types.SimpleNamespace(quest_title="受けていない依頼", client_name="誰か",
                                                config={"status": "incomplete"})}
app.world.areas = {"6": types.SimpleNamespace(nodes={"1": types.SimpleNamespace(facilities={"9": facility})})}
ui_quest_of = ui.quest_of
ui.quest_of = lambda a, qid: a.world.quests.get(str(qid))
try:
    rows = {row["quest"]: row for row in quest_clients.clients(app)}
    check("進行中の裏の仕事の依頼人（事務所の主）を置く", rows.get("77", {}).get("npc_id") == "1", rows)
    check("依頼人の id が無い控えは置かない", "76" not in rows, rows)
    check("処刑場からの脱出の手引き役を置く",
          rows.get("80", {}).get("npc_id") == "5" and rows["80"].get("npc_name") == "手引き役", rows)
    check("片付いた依頼の依頼人も置く", rows.get("78", {}).get("npc_id") == "1", rows)
    check("題の変わった id（作り直した周回）は置かない", "79" not in rows, rows)
    hidden = loader_board.kept_off(app)
    check("片付いた裏の仕事も掲示板に出さない依頼に数える", {"76", "77", "78", "80"} <= hidden and "79" not in hidden,
          sorted(hidden))
    check("控えに無い片付いた古い仕事（依頼人の欄が事務所の主）も数える", "81" in hidden, sorted(hidden))
    check("依頼人の欄がほかの人物の依頼と、片付いていない依頼は数えない", "82" not in hidden and "83" not in hidden,
          sorted(hidden))
    check("古い仕事の依頼人は事務所の主", rows.get("81", {}).get("npc_id") == "1", rows)
finally:
    del app.world.areas
    ui.quest_of = ui_quest_of
    with common._store()["worlds"].lock:
        for name in ("underworld", "rescue", common.PAST_KEY):
            bucket.pop(name, None)

# ---------------------------------------------------------------- 証拠隠滅と、片付けた件数での解禁
print("[裏の仕事] 証拠隠滅と、片付けた件数での解禁")
from instantale_modloader import quest_ends, rumors  # noqa: E402

UNDER = office.underworld
check("種類は片付けた件数で増える", [[row["key"] for row in UNDER.unlocked(done, 100)][-1] for done in (0, 1, 2, 3, 4, 6)]
      == ["grave_robbing", "grave_robbing", "jailbreak", "jailbreak", "robbery", "assassination"])
check("件数の調整 0 で全種類", len(UNDER.unlocked(0, 0)) == len(UNDER.KINDS))
check("証拠隠滅は手配度 10 につき 1 割、全額は超えない",
      [UNDER.coverup_pct(*row) for row in ((10, 10), (30, 10), (0, 10), (30, 100))] == [10.0, 30.0, 0.0, 100.0])


def board_quest(qid, status="incomplete", **more):
    return types.SimpleNamespace(id=qid, quest_title="仕事" + qid, difficulty=20, config={"status": status}, **more)


def finish(qid, paid=2000):
    """ゲームが依頼を終えて報酬を払うところまでを流し、足された本文を返す。"""
    end = next(row for owner, row in quest_ends.GATE.entries() if owner.endswith(":underworld"))
    call = types.SimpleNamespace(app=app, quest_id=qid, memo=None)
    call.memo = end["before"](call)
    said.append(entry_text("{}ゴールドの報酬を受け取った。".format(paid)))
    app.player.gold += paid
    app.world.quests[qid].config["status"] = "completed"
    end["after"](call)


def entry_text(text):
    for handler in env.text_filters:
        text, _drop = handler(text)
    return text


said = []
record = {"lawfulness": 10}
worlds = common._store()["worlds"]
saved = (ui.quest_of, ui.area_record, env.screen.say, env.screen.when_idle, env.quest_reward)
saved_roll = (entry._RNG, env.job_done)
ui.quest_of = lambda a, qid: a.world.quests.get(str(qid))
ui.area_record = lambda character, area_id: record
env.screen.say = lambda a, line: said.append(line)
env.screen.when_idle = lambda a, then, **kw: then()
env.quest_reward = lambda difficulty: 2000
try:
    with worlds.lock:
        key = worlds.playthrough(app)
        bucket = worlds.load(key)
        bucket.pop("underworld_done", None)
        bucket["underworld"] = {"101": {"kind": "smuggling", "area": "6", "mult": 5.0, "loss": 10, "client": "1"},
                                "102": {"kind": "grave_robbing", "area": "6", "mult": 5.0, "loss": 10, "client": "1"},
                                "103": {"kind": "robbery", "area": "6", "mult": 8.0, "loss": 20, "client": "1", "coverup": True}}
    app.world.quests = {qid: board_quest(qid) for qid in ("101", "102", "103")}
    app.player.gold = 0
    note = loader_board.notes(app, "101")
    check("はじめは払わない。下がる手配度が出る", note["rows"] == [("手配度", "-10", "loss")]
          and note["options"][0]["pct"] == 10.0 and not note["options"][0]["on"], note)
    start = {"text": "受ける", "spec": Spec(office.QUEST_START_SPEC, [office.QUEST_TYPE, "101"])}
    app.player.location = None
    app.buttons = [start, {"text": "やめとく", "spec": Spec("Back")}]
    app.refresh_choice_buttons()
    check("ゲームの受注の選択肢では「受ける」の後ろに出る",
          texts(app) == ["受ける", "証拠隠滅：頼まない（手配度 -10）", "やめとく"], texts(app))
    app.press(1)
    FakeClock.tick()
    check("押すと入れ替わり、額が出る", texts(app)[1] == "証拠隠滅：頼む（-1,000ゴールド・手配されない）", texts(app))
    note = loader_board.notes(app, "101")
    check("掲示板の事情も同じ控えを見る", note["rows"] == [("手配度", "±0", "gain")] and note["options"][0]["on"], note)
    check("次に作る仕事のために選び方を覚える", bucket.get("underworld_coverup") is True, bucket)
    check("ほかの仕事の選び方は変わらない", not loader_board.notes(app, "102")["options"][0]["on"])
    app.buttons = [{"text": "受ける", "spec": Spec(office.QUEST_START_SPEC, [office.QUEST_TYPE, "999"])}]
    app.refresh_choice_buttons()
    check("裏の仕事でない依頼には出さない", texts(app) == ["受ける"], texts(app))

    finish("101")
    check("払うと、倍率を掛けた報酬から引き、手配度は下がらない", app.player.gold == 9000 and record["lawfulness"] == 10,
          (app.player.gold, record))
    check("報酬の文は元の額で、証拠隠滅の行が続く", said[0] == "10000ゴールドの報酬を受け取った。"
          and said[1].startswith("証拠隠滅の費用に1,000ゴールドを払った。") and len(said) == 2, said)
    del said[:]
    finish("102")
    check("払わなければ全額で、手配度が下がる", app.player.gold == 19000 and record["lawfulness"] == 0,
          (app.player.gold, record))
    check("2件片付けると、増えた種類を事務所の主が知らせる",
          said[-1] == "誰かから言伝が届いた。「いい腕だ。次からは破壊工作・脱獄の手引きの仕事も回してやる」", said)
    entry.UNDERWORLD_COVERUP_ENABLED = False
    check("設定を切ると選べない", loader_board.notes(app, "103")["options"] == []
          and loader_board.notes(app, "103")["rows"] == [("手配度", "-20", "loss")], loader_board.notes(app, "103"))
    finish("103")
    check("設定を切ると、前に入れた仕事も手配される", record["lawfulness"] == -20 and app.player.gold == 35000,
          (app.player.gold, record))
    check("件数を控える", bucket["underworld_done"] == 3, bucket)
    # ---- 証拠隠滅の噂（ローダの窓口 `rumors`）
    entry.UNDERWORLD_COVERUP_ENABLED = True
    told = []
    rumors.reset()
    rumors.listen("test", ctx, lambda a, r: told.append(r) or True, lambda a, r: [("教会の評価", "-10", "loss")])
    app.world.quests["107"] = board_quest("107")
    app.world.quests["108"] = board_quest("108")
    bucket["underworld"] = {"107": {"kind": "robbery", "area": "6", "mult": 8.0, "loss": 20, "client": "1"},
                            "108": {"kind": "robbery", "area": "6", "mult": 8.0, "loss": 20, "client": "1", "coverup": True}}
    plain, hushed = loader_board.notes(app, "107"), loader_board.notes(app, "108")
    check("噂を聞く MOD が居れば、頼む前から噂になる確率が出る",
          plain["options"][0]["note"] == "手配されないが、50%で噂になる" and plain["rows"] == [("手配度", "-20", "loss")], plain)
    check("頼むと、噂で下がるものが確率つきで条件に並ぶ",
          hushed["rows"] == [("手配度", "±0", "gain"), ("教会の評価", "-10（50%）", "loss")] and told == [], hushed)
    entry.UNDERWORLD_RUMOR_PCT = 0
    never = loader_board.notes(app, "108")
    check("確率 0 なら噂のことを出さない", never["options"][0]["note"] == "片付けても手配されない"
          and never["rows"] == [("手配度", "±0", "gain")], never)
    entry.UNDERWORLD_RUMOR_PCT = 100
    check("必ず噂になるなら、下がるものに確率を添えない",
          loader_board.notes(app, "108")["rows"][1] == ("教会の評価", "-10", "loss"), loader_board.notes(app, "108"))
    entry.UNDERWORLD_RUMOR_PCT = 50
    app.buttons = [{"text": "受ける", "spec": Spec(office.QUEST_START_SPEC, [office.QUEST_TYPE, "108"])}]
    app.refresh_choice_buttons()
    check("ゲームの受注の選択肢にも噂になると出る", "手配されないが50%で噂になる" in texts(app)[1], texts(app))
    del said[:]
    before_law = record["lawfulness"]
    marks = []
    env.job_done = lambda a, job, area_id, seen, **kw: marks.append((kw["rumored"], kw["lowered"]))
    entry._RNG = types.SimpleNamespace(random=lambda: 0.5)
    app.world.quests["109"] = board_quest("109")
    bucket["underworld"]["109"] = {"kind": "robbery", "area": "6", "mult": 8.0, "loss": 20, "client": "1", "coverup": True}
    finish("109")
    check("外れた回は噂が流れず、手配度も動かず、秘密の罪になる", told == [] and record["lawfulness"] == before_law
          and marks == [(False, False)], (told, record, marks))
    check("外れた回は、噂にもならなかったと出る", any(line.endswith("噂にもならなかった。") for line in said), said)
    del said[:]
    entry._RNG = types.SimpleNamespace(random=lambda: 0.49)
    finish("108")
    check("当たった回は噂の罪になる", marks[-1] == (True, False), marks)
    check("片付けると噂が1回流れ、手配度は動かない", [(r["area"], r["weight"], r["what"]) for r in told] == [("6", 20, "強盗")]
          and record["lawfulness"] == before_law, (told, record))
    check("本文に噂が流れたと出る", any(line.endswith("何も掴めなかったが、街には噂が流れた。") for line in said), said)
    finish("107")
    check("頼まなければ噂は流れず、手配される", len(told) == 1 and record["lawfulness"] == before_law - 20, (told, record))
    rumors.reset()
    check("聞く MOD が居なければ前の文のまま", loader_board.notes(app, "108") is not None
          and office.underworld.prompt_name(office.underworld.KIND_BY_KEY["smuggling"], "en") != "密輸")
    # 噂になる回でも、受け取る MOD が誰も居なければ、噂の罪にも「噂が流れた」にもしない
    env.job_done = lambda a, job, area_id, seen, **kw: marks.append((kw["rumored"], kw["lowered"]))
    app.world.quests["110"] = board_quest("110")
    bucket["underworld"]["110"] = {"kind": "robbery", "area": "6", "mult": 8.0, "loss": 20, "client": "1", "coverup": True}
    finish("110")
    check("噂を受け取った街が無ければ、秘密の罪のまま", marks[-1] == (False, False)
          and not any("噂が流れた" in line for line in said[-1:]), (marks, said[-1:]))
    for quest_id in ("107", "108", "109", "110"):
        app.world.quests.pop(quest_id)

    bucket.pop("underworld_done")
    app.world.areas = {"6": types.SimpleNamespace(nodes={"1": types.SimpleNamespace(facilities={"9": facility})})}
    app.world.quests["104"] = board_quest("104", "completed", client_name="誰か")
    app.world.quests["105"] = board_quest("105", client_name="誰か")
    bucket["underworld"] = {"105": {"kind": "smuggling", "area": "6", "mult": 5.0, "loss": 10, "client": "1"}}
    common.remember_past(bucket, "106", "仕事106", name="手引き役")
    app.world.quests["106"] = board_quest("106", "completed")
    finish("105")
    check("件数の控えが無ければ、セーブに残る片付いた仕事（前の版の分も）から数える。脱出は数えない",
          bucket["underworld_done"] == 5, bucket["underworld_done"])
finally:
    entry.UNDERWORLD_COVERUP_ENABLED = True
    entry._RNG, env.job_done = saved_roll
    ui.quest_of, ui.area_record, env.screen.say, env.screen.when_idle, env.quest_reward = saved
    app.world.quests = {}
    app.world.areas = {}
    with worlds.lock:
        for name in ("underworld", "underworld_done", "underworld_coverup", common.PAST_KEY):
            bucket.pop(name, None)

# ================================================================ 待つ間に別のセーブ
print("[別のセーブ] ゲームが依頼を作る間に、別のセーブが開かれた")
rescue = importlib.import_module(package.__name__ + ".rescue")
HERE_SAVE, HERE_WORLD = app.save_data_dict, getattr(app, "world_dict", None)


class SlowBoard:
    """依頼の生成。待つ間に、同じ番号の依頼を持つ別のセーブが開かれ、増えたように見える。"""

    def __init__(self, a):
        self.app = a

    def generate_random_quest(self):
        if swap["on"]:
            app.world, app.world_dict = World(), {"world_data": {"world_name": "別の世界"}}
            app.save_data_dict = {"player_data": {"name": "別の主人公"}, "world_data": {"world_name": "別の世界"}}
        app.world.quests = dict(getattr(app.world, "quests", None) or {}, **{"31": board_quest("31", client_name="誰か")})


def reopen():
    app.world, app.world_dict, app.save_data_dict = World(), HERE_WORLD, HERE_SAVE
    choices._store()["opened"].clear()
    app.world.quests = {}


swap, left, begun, spoke = {"on": True}, [], [], []
patched = {"cls_of": lambda name, _real=ui.cls_of: {"DisplayQuestChoice": SlowBoard,
                                                    "QuestStartManager": lambda a, kind, qid: qid}.get(name) or _real(name),
           "quest_of": lambda a, qid: a.world.quests.get(str(qid)), "quest_ids": lambda a: list(a.world.quests)}
kept = {name: getattr(ui, name) for name in patched}
screens = {"busy_leave": lambda a: left.append(1), "busy_on": lambda a: None, "busy_off": lambda a, **k: None,
           "say": lambda a, line: spoke.append(line), "run_phase": lambda a, text, fn, *args, **k: fn(a, *args),
           "when_idle": lambda a, fn, cancel_if=None, **k: None if cancel_if and cancel_if() else fn(),
           "start_phase": lambda a, phase, text, **k: begun.append(phase) or True}
kept_screen = {name: getattr(env.screen, name) for name in screens}
unlocked, office.underworld.unlocked = office.underworld.unlocked, lambda weight, pct: [office.underworld.KINDS[0]]
rescuer, rescue.rescuer_of = rescue.rescuer_of, lambda a, name: ("1", "恩人", 90)


def opened_bucket():
    with worlds.lock:
        return worlds.load(worlds.playthrough(app))


def search():
    app.player.location = facility
    app.buttons = [dict(board), dict(leave)]
    app.refresh_choice_buttons()
    if office.SEARCH_LABEL not in texts(app):       # 前の回の一覧が開いたままなら、読み直しても一覧に戻る
        app.press(0)
        FakeClock.tick()
    app.press(index_of(app, office.SEARCH_LABEL))
    FakeClock.tick()


def escape():
    app.player.location = None
    app.buttons = [{"text": "嫌だ！", "spec": Spec(rescue.DEATH_SPEC)}]
    app.refresh_choice_buttons()
    app.press(index_of(app, "恩人") if any(t.startswith("恩人") for t in texts(app)) else len(app.buttons) - 1)
    FakeClock.tick()


try:
    for name, fake in patched.items():
        setattr(ui, name, fake)
    for name, fake in screens.items():
        setattr(env.screen, name, fake)
    for label, act, field in (("裏の仕事", search, "underworld"), ("処刑場からの脱出", escape, "rescue")):
        swap["on"] = False
        reopen()
        del left[:]
        opened_bucket().pop(field, None)
        act()
        check(label + ": そのままなら控えに書く", "31" in str(opened_bucket().get(field)) and not left, (opened_bucket(), left, ctx.errors))
        swap["on"] = True
        reopen()
        del left[:]
        home = opened_bucket()
        home.pop(field, None)
        home.pop("custody", None)
        del begun[:], spoke[:]
        act()
        said_after = [line for line in spoke if "31" in line]
        check(label + ": 開いた先の控えにも前の周回にも書かず、待機だけを解く",
              worlds.playthrough(app).endswith("別の主人公") and opened_bucket() is not home and not opened_bucket().get(field) and not home.get(field)
              and left == [1] and not begun and not said_after, (opened_bucket(), home, left, begun, spoke))
        check(label + ": 前の周回に牢の中の印を残さない", not home.get("custody") and not opened_bucket().get("custody"), home)
finally:
    office.underworld.unlocked, rescue.rescuer_of = unlocked, rescuer
    for name, fn in kept_screen.items():
        setattr(env.screen, name, fn)
    for name, fn in kept.items():
        setattr(ui, name, fn)
    reopen()
    app.world.areas = {}
check("例外が無い（別のセーブ）", not ctx.errors, ctx.errors)

# ================================================================ 前の版
print("[前の版] セーブから戻った前の版の印")
app.player.location = None
surrender = {"text": "大人しく捕まる", "spec": Spec("TrialStartManager", ["罪状", "出来事"]),
             common.MARK: "encounter:surrender"}
old = {"text": "盗品を売る", "spec": Spec(ui.SAFE_CLS), common.MARK: "fence:open"}
app.buttons = [surrender, old, {"text": "抵抗する！", "spec": Spec("BattleStartManager", ["guard", None])}]
app.refresh_choice_buttons()
check("前の版の印の自前のボタンは外し、ゲームのボタンからは印だけ外す",
      "盗品を売る" not in texts(app) and "大人しく捕まる" in texts(app) and common.MARK not in surrender, texts(app))
check("例外が無い", not ctx.errors, ctx.errors)

choices.reset()
# ---- 引数の渡し方（版5）: キーワード引数で呼ばれても受け取った形のまま渡す
shapes = []


def record_shape(*a, **kw):
    shapes.append((len(a), sorted(kw)))
    return None


ctx.hook("__main__:InstantaleApp.add_text")(record_shape, app, context="ただの一文。")
check("本文のフック：キーワード引数の形のまま渡す",
      shapes == [(1, ["context"])], shapes)          # 位置は self（app）だけ
shapes.clear()
generator_names = ("world_overview", "settlement_name", "settlement_overview",
                   "settlement_structure_description", "area_description", "quest_difficulty")
ctx.hook("scripts.llm.llm_manager_world_generate:random_quest_generator")(
    record_shape, **dict(zip(generator_names, ("世界", "町", "概要", "構造", "描写", 30))))
check("依頼の生成のフック：キーワード引数の形のまま渡す",
      shapes == [(0, sorted(generator_names))], shapes)

confinement.reset()
shutil.rmtree(STATE, ignore_errors=True)
shutil.rmtree(OUT, ignore_errors=True)
print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
