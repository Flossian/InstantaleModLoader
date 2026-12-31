# -*- coding: utf-8 -*-
"""936_personal_requests（個人の頼み。開発中）をゲーム抜きで通す。

    python tools/tests/test_wip_personal_requests.py

  規則   … 頼める間柄／間隔／抽選の偏り／答えの読み方／控えの出し入れ／巻き戻し
  流れ   … 施設に入ると裏で事情を書かせ、その人が話しかけてくる／離れていれば次に会ったとき／仲間からの頼み
           ／引き受けると依頼ができて受注画面が開く／「やめとく」の後に開き直す／断る／しくじりと別のセーブ
  掲示板 … 片付くまで掲示板と未完了の数から外し、片付けた後は外さない
  会話   … 頼んでいる・引き受けた・断られた・果たした、を文で伝える（日本語と英語）
"""
import functools
import importlib.util
import json
import os
import random
import shutil
import sys

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_personal_requests")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import (absences, arrivals, board, choices, i18n, llm, modnpc, npcs, quest_claims, quest_clients,  # noqa: E402
                                  ui)

MOD_DIR, MOD = find_mod("_personal_requests")
MOD_NAME = "personal_requests_mod"
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rules = load(MOD_NAME + "_rules", os.path.join(MOD_DIR, "rules.py"))
ANSWER = {"reason": "弟子が山の炭焼き小屋に通えなくなった。", "request": "炭焼き小屋の猿を追い払ってほしい",
          "place": "北の山の炭焼き小屋", "enemy": "小屋の食べ物に味をしめた猿の群れ"}

# ================================================================ 規則
print("[規則] 誰が・いつ頼むか")
check("3回話していて、好感度が0なら頼める", rules.is_close(3, 0) and rules.is_close(10, 40))
check("2回以下・マイナス・読めない値では頼まない",
      not any(rules.is_close(*pair) for pair in ((2, 50), (9, -1), (None, 5), (5, None), (True, 5))))
bucket = rules.new_bucket()
check("最初の1回はすぐ来る", rules.is_due(bucket, 5, 30) and not rules.is_due(bucket, None, 30))
bucket["last"] = 100
check("間隔が空くまで来ない", not rules.is_due(bucket, 129, 30) and rules.is_due(bucket, 130, 30))
rng = random.Random(1)
used = []
for _ in range(20):
    used.append(rules.pick(rng, rules.SEEDS, used))
check("きっかけは一巡するまで同じものが出ない", len(set(used[:10])) == 10 and len(set(used[10:])) == 10, used)
bucket = rules.new_bucket()
bucket["rows"] = [{"npc": "1", "status": rules.DONE}]
check("前に頼んだ人より、まだの人が先", {rules.pick_person(rng, bucket, ["1", "2"]) for _ in range(10)} == {"2"})

print("[規則] 答えの読み方")
check("4つの欄を読み、文末の句点は外す", rules.read_answer(ANSWER, (80, 50))["reason"] == ANSWER["reason"][:-1])
check("欄が欠けた・空・型違い・辞書でない答えは使わない", all(rules.read_answer(bad, (80, 50)) is None for bad in (
    None, "text", {}, dict(ANSWER, place=" "), dict(ANSWER, enemy=3))))
check("暴走した長さは切る", len(rules.read_answer(dict(ANSWER, place="あ" * 9000), (80, 50))["place"]) <= 201)

check("英語の答えの終わりのピリオドも外す", rules.read_answer(dict(ANSWER, reason="He is late."), (400, 100))["reason"] == "He is late")

print("[規則] 控え")
bucket = rules.new_bucket()
answer = rules.read_answer(ANSWER, (80, 50))
one = rules.add_ready(bucket, "10", "甲", rules.SEEDS[0], "人", answer, 100)
two = rules.add_ready(bucket, "11", "乙", rules.SEEDS[1], "人", answer, 101)
check("用意しただけの頼みは1つ", bucket["rows"] == [two] and bucket["seeds"] == list(rules.SEEDS[:2]), bucket)
rules.ask(bucket, two, 102)
three = rules.add_ready(bucket, "10", "甲", rules.SEEDS[2], "人", answer, 140)
check("次を用意しただけでは、前の頼みは消えない", rules.find(bucket, "11", rules.ASKED) is two)
rules.ask(bucket, three, 141)
check("次に頼まれたら、返事をしていない頼みは消える", bucket["rows"] == [three] and bucket["last"] == 141, bucket)
rules.take(three, 50, "依頼", "0", "町", 143)
check("書いて読み直しても同じ", rules.normalize(json.loads(json.dumps(bucket))) == (bucket, False))
check("壊れた控えは空から", rules.normalize([1]) == (rules.new_bucket(), True)
      and rules.normalize({"rows": [3, {"npc": "1", "status": "?"}], "last": "x"})[0] == rules.new_bucket())
many = rules.new_bucket()
for day in range(80):
    row = rules.add_ready(many, str(day), "人", rules.SEEDS[0], "人", answer, day)
    rules.ask(many, row, day)
    if day == 0:
        rules.take(row, 1, "依頼", "0", "町", day)
    else:
        row["status"] = rules.DONE
check("控えは増え続けず、引き受け中の頼みは残る", len(many["rows"]) <= rules.MAX_ROWS + 2      # 引き受け中の1件と、いま頼んだ1件
      and rules.find(many, "0", rules.TAKEN) is not None and len(many["seeds"]) <= 30, len(many["rows"]))

print("[規則] 古いセーブを読んだときの巻き戻し")
bucket = rules.new_bucket()
row = rules.add_ready(bucket, "10", "甲", rules.SEEDS[0], "人", answer, 100)
rules.ask(bucket, row, 102)
rules.take(row, 50, "依頼", "0", "町", 104)
row.update(status=rules.DONE, ended=110)
check("後の日なら変えない", not rules.rewind(bucket, 110))
check("片付けた日より前なら、引き受けたまま", rules.rewind(bucket, 105) and row["status"] == rules.TAKEN, row)
check("引き受けた日より前なら、返事待ち", rules.rewind(bucket, 103) and row["status"] == rules.ASKED and "quest" not in row)
row.update(status=rules.REFUSED, refused=103)
check("断った日より前なら、返事待ち", rules.rewind(bucket, 102) and row["status"] == rules.ASKED, row)
check("頼まれた日より前なら、まだ話していない", rules.rewind(bucket, 101) and row["status"] == rules.READY
      and bucket["last"] is None, bucket)
check("用意した日より前なら、何も無い", rules.rewind(bucket, 99) and bucket["rows"] == [])


# ================================================================ 流れ（本体）
class Obj:
    def __init__(self, **fields):
        self.__dict__.update(fields)


OWNERS = (("100", "guild", "10", "支部長"), ("101", "inn", "11", "女将"), ("102", "general_store", "12", "店主ミレナ"),
          ("103", "administrative_office", "13", "町長"), ("104", "location", None, None))


class ConversationStartManager:
    def __init__(self, app, npc_id):
        self.app, self.npc_id = app, npc_id


class PhaseSpec:
    def __init__(self, cls_name, *args):
        self.cls_name, self.args = cls_name, list(args)


class QuestChoiceManager:
    opened = []

    def __init__(self, app, quest_type, quest_id):
        self.row = (quest_type, quest_id)

    def execute(self, choice_text=""):
        QuestChoiceManager.opened.append(self.row)


class DisplayQuestChoice:
    prompts = []
    during = None

    def __init__(self, app):
        self.app = app

    def generate_random_quest(self):
        app = self.app
        DisplayQuestChoice.prompts.append(HOOKS("scripts.llm.llm_manager_world_generate:random_quest_generator")(
            lambda *a, **k: a[4], "世界", "町", "概要", "構造", "周辺の描写", 10))
        if DisplayQuestChoice.during is not None:
            DisplayQuestChoice.during()
        if app.fail_quest:
            return
        qid = str(app.next_quest)
        app.next_quest += 1
        data = {"quest_title": "依頼" + qid, "id": qid, "quest_type": "normal_quest", "client_name": "誰か",
                "neighboring_settlement_id": "0", "quest_area_id": "9", "config": {"status": "incomplete"}}
        app.world.quests[qid] = Obj(**data)
        app.save_data_dict["quests"][qid] = dict(data)

    def execute(self, choice_text=""):
        return "board"


class InstantaleApp:
    def __init__(self):
        facilities, characters = {}, {"900": Obj(id="900", name="通行人", config={})}
        for fid, kind, npc_id, name in OWNERS:
            facility = facilities[fid] = Obj(id=fid, name=name + "の所" if name else "通り", facility_type=kind,
                                             owner=npc_id)
            if npc_id:
                characters[npc_id] = Obj(id=npc_id, name=name, location=facility, config={}, profile=name + "の来歴",
                                         personality="穏やか",
                                         relationship={"player": {"affinity": 0, "conversation_count": 0}})
        area = Obj(id="0", name="始まりの町", nodes={"0": Obj(facilities=facilities)},
                   descriptions={"overview": "町"}, quests=[])
        self.world = Obj(areas={"0": area}, quests={}, characters=characters, days_elapsed=100)
        self.player = Obj(current_area="0", name="検査の主人公", gold=0, location=facilities["104"],
                          area_history={"0": {"residency": {"total_days": 30, "last_stay_end": 90}, "lawfulness": 10}})
        self.save_data_dict = {"world_data": {"world_name": "頼みの検査世界", "days_elapsed": 100},
                               "player_data": {"name": "検査の主人公"}, "quests": {},
                               "areas": {"0": {"size": "town", "quests": []}}}
        self.world_dict = {"quests": {}, "world_data": {"world_name": "頼みの検査世界", "overview": "霧の多い世界"}}
        self.party, self.buttons, self.texts, self.opened, self.current_quest_data = [], [], [], [], None
        self.next_quest, self.fail_quest, self.in_conversation = 50, False, False
        self.starter_fails = False

    def process_choice(self, function, choice_text=""):
        if isinstance(function, ConversationStartManager):
            if self.starter_fails:
                raise RuntimeError("cannot start")
            messages = [{"role": "user", "content": "<状況: 話しかけた>"}]
            package = "scripts.llm.english." if llm.prompt_language() == "en" else "scripts.llm."
            HOOKS(package + "llm_manager:conversation_starter")(
                lambda m, *a, **k: self.opened.append((function.npc_id, m[-1]["content"])) or "やあ",
                messages, "世界", "場所", self.world.characters[function.npc_id])
            self.talk(function.npc_id)
        elif hasattr(function, "execute"):
            function.execute(choice_text)

    def talk(self, npc_id):
        self.in_conversation, self.partner = npc_id, npc_id
        self.buttons = [{"text": "会話を終了する", "spec": PhaseSpec("ConversationEndManager", npc_id)}]

    def hang_up(self):
        self.in_conversation, self.buttons = False, []

    def refresh_choice_buttons(self, reset_page=False):
        pass


APP = None
CTX = None


def HOOKS(target):
    return CTX.hook(target)


class FakeCtx(BaseCtx):
    def __init__(self):
        self.out_dir, self.state_dir = OUT_DIR, STATE_DIR
        self.hooks, self.errors, self.generation = {}, [], random.random()

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path) if os.path.splitext(path)[1] else path, exist_ok=True)
        return path

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, []).append(func)
            return func
        return decorator

    def hook(self, target):
        layers = self.hooks[target]

        def call(orig, *args, **kwargs):            # 登録した順に内側から重ねる（ローダと同じ）
            for layer in layers:
                orig = functools.partial(layer, orig)
            return orig(*args, **kwargs)
        return call


BUSY = []


def when_idle(self, app, then, cancel_if=None, **kw):
    if cancel_if is None or not cancel_if():
        then()


ui.Screen.when_idle = when_idle
ui.Screen.say = lambda self, app, text: app.texts.append(text)
ui.Screen.schedule = lambda self, fn, delay=0.0: fn()
ui.Screen.busy_on = lambda self, app: BUSY.append("on")
ui.Screen.busy_off = lambda self, app, restore=True: BUSY.append("off")
ui.Screen.busy_leave = lambda self, app: BUSY.append("leave")
ui.find_app = lambda: APP
ui.cls_of = lambda name: {"DisplayQuestChoice": DisplayQuestChoice, "QuestChoiceManager": QuestChoiceManager,
                          "ConversationStartManager": ConversationStartManager}.get(name)


def end_conversation(self, app, entry, follow_up, end_text=None, on_abort=None, **kw):
    if app.stuck:
        on_abort("timed out")
        return False
    app.ended.append(end_text)
    app.hang_up()
    follow_up(app)
    return True


ui.Screen.end_conversation = end_conversation
ui.Screen.is_busy = lambda self: BUSY[-1:] == ["on"]
ui.Screen.start_phase = lambda self, app, phase, text, fallback=None: phase.execute(text)
ASKED = []
REPLY = {"value": ANSWER, "during": None}


def fake_ask(_ctx, _manager, messages, **_kw):
    ASKED.append(messages)
    if REPLY["during"] is not None:
        REPLY["during"]()
    return REPLY["value"]


llm.ask = fake_ask
llm.create_structure = lambda *a, **k: object()


def fresh(close=("12",), **settings):
    """`close` の人物とだけ親しい世界。`(module, ctx, app)`。"""
    global APP, CTX
    for name in list(sys.modules):
        if name.startswith(MOD_NAME + ".") or name == MOD_NAME:
            sys.modules.pop(name, None)
    module = load(MOD_NAME, MOD)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    shutil.rmtree(STATE_DIR, ignore_errors=True)
    modnpc.registry().clear()
    quest_clients.reset()
    board.reset()
    for name, value in settings.items():
        setattr(module, name, value)
    CTX = FakeCtx()
    APP = InstantaleApp()
    APP.stuck, APP.ended = False, []
    for npc_id in close:
        APP.world.characters[npc_id].relationship["player"]["conversation_count"] = 3
    module._RNG.seed(3)
    module.apply(CTX)
    DisplayQuestChoice.prompts, DisplayQuestChoice.during, QuestChoiceManager.opened = [], None, []
    del BUSY[:], ASKED[:]
    REPLY.update(value=ANSWER, during=None)
    return module, CTX, APP


def days(app, count):
    app.world.days_elapsed += count
    app.save_data_dict["world_data"]["days_elapsed"] = app.world.days_elapsed


def rows(module, app):
    store = module._store()["worlds"]
    return store.load(store.playthrough(app))["rows"]


def enter(app, facility_id):
    """施設に入る（会話中なら終えてから）。始まった会話の相手の id を返す。始まらなければ None。"""
    app.hang_up()
    count = len(app.opened)
    facility = app.world.areas["0"].nodes["0"].facilities[facility_id]

    def move(self):
        app.player.location = facility
    HOOKS(arrivals.MOVE_TARGET)(move, Obj(app=app))
    module._store()["worker"].jobs.join()
    return app.opened[-1][0] if len(app.opened) > count else None


def provider(module):
    return next(row["offer"] for key, row in choices._store()["providers"].items()
                if row.get("offer") and module.__name__ == row["offer"].__module__)


def labels(module, app, npc_id=None):
    if npc_id is not None:
        app.talk(npc_id)
    return [choice.text for choice in provider(module)(app, choices.View(app, app.buttons)) or []]


def press(module, app, text):
    chosen = [c for c in provider(module)(app, choices.View(app, app.buttons)) or [] if c.text == text]
    chosen[0].on_press(app)


def note_of(app, npc_id, code="ja"):
    out = []
    for entry in modnpc.registry().values():
        for layer in entry.get("layers") or []:
            if callable(layer.get("notes")):
                out.append(layer["notes"]({"app": app, "npc_id": npc_id, "lang": code}) or "")
    return "\n".join(out)


ACCEPT, DECLINE, OPEN = "頼みを引き受ける", "頼みを断る", "頼まれた依頼を受ける（話を終える）"

print("[流れ] 施設に入ると、親しい人が事情を話して頼んでくる")
module, ctx, app = fresh()
settings = json.load(open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8"))["settings"]["ASK_EVERY"]
check("設定の値と既定は本体と同じ", settings["values"] == list(module.INTERVALS) == list(settings["value_labels"])
      and settings["default"] == module.ASK_EVERY, settings)
check("親しくない人しか居なければ、問い合わせもしない", enter(app, "101") is None and not ASKED)
check("雑貨屋に入ると、主が話しかけてくる", enter(app, "102") == "12" and len(ASKED) == 1, (app.opened, ASKED))
prompt = ASKED[0][-1]["content"]
check("事情のプロンプトに、世界・名前・立場・紹介・性格・きっかけ・敵の種類が入る", all(word in prompt for word in (
    "霧の多い世界", "名前: 店主ミレナ", "「店主ミレナの所」の主", "店主ミレナの来歴", "穏やか", "80字まで"))
    and any(seed in prompt for seed in rules.SEEDS) and any("敵は" + kind in prompt for kind in rules.KINDS)
    and "{" not in prompt, prompt)
opening = app.opened[-1][1]
check("第一声の状況に、場所と事情が入る", "店主ミレナの所に入ってきた検査の主人公" in opening
      and all(value.rstrip("。") in opening for value in ANSWER.values()) and opening.endswith(">"), opening)
check("会話に答えの選択肢が2つ出る", labels(module, app) == [ACCEPT, DECLINE], labels(module, app))
check("ほかの相手との会話には出ない", labels(module, app, "11") == [])
check("返事を待っていることを会話で知っている", "まだ返事をもらっていない" in note_of(app, "12") and note_of(app, "11") == "")
check("その人との会話から、別の依頼は作らせない", quest_clients.held(app, "12")[1] == module.OWNER
      and quest_clients.held(app, "11") == (None, None))
check("答えずに終えて入り直しても、もう声はかけてこない", enter(app, "102") is None and len(ASKED) == 1)
check("話しかければ、選択肢はまた出る", labels(module, app, "12") == [ACCEPT, DECLINE])

print("[流れ] 引き受ける")
press(module, app, ACCEPT)
check("依頼が1つでき、受注画面が開く", app.next_quest == 51 and QuestChoiceManager.opened == [("settlement_quest", "50")],
      QuestChoiceManager.opened)
brief = DisplayQuestChoice.prompts[-1]
check("依頼の生成に、人物と事情を渡す", all(word in brief for word in ("「店主ミレナ」", "店主ミレナの来歴", "炭焼き小屋", "猿の群れ")), brief)
check("依頼人はその人（両方の格納先）", app.world.quests["50"].client_name == "店主ミレナ"
      and app.save_data_dict["quests"]["50"]["client_name"] == "店主ミレナ")
check("会話は、依頼の話を聞くために切り上げる", len(app.ended) == 1 and "依頼の話" in app.ended[0], app.ended)
check("待機表示は解けている", BUSY.count("on") and BUSY[-1] == "off", BUSY)
check("「やめとく」の後、話しかければ依頼を開ける", labels(module, app, "12") == [OPEN], labels(module, app))
press(module, app, OPEN)
check("同じ依頼の受注画面が開く", QuestChoiceManager.opened == [("settlement_quest", "50")] * 2 and app.next_quest == 51)
check("引き受けた後も、別の依頼は作らせない", quest_clients.held(app, "12")[0] is not None)
check("引き受けてもらったことを知っている", "引き受けてくれた" in note_of(app, "12"))
app.player.current_area = "1"
app.world.areas["1"] = Obj(id="1", name="隣町", nodes={}, descriptions={}, quests=[])
check("ほかの街では開けない（仲間から頼まれた場合）", labels(module, app, "12") == [])
app.player.current_area = "0"
app.stuck = True
app.talk("12")
press(module, app, OPEN)
check("会話を閉じられなければ、そう言って選択肢を残す", "切り出せない" in app.texts[-1] and labels(module, app) == [OPEN]
      and BUSY[-1] == "off", app.texts)
app.stuck = False

print("[掲示板] 片付くまで出さない")
other = {"text": "別", "spec": PhaseSpec("QuestChoiceManager", "settlement_quest", "7")}
story = {"text": "筋", "spec": PhaseSpec("QuestChoiceManager", "story_quest", "50")}
listing = [other, {"text": "頼み", "spec": PhaseSpec("QuestChoiceManager", "settlement_quest", "50")}, story]
refresh = next(row["refresh"] for row in choices._store()["providers"].values()
               if row.get("refresh") and row["refresh"].__module__ == module.__name__)
refresh(app, listing)
check("掲示板の並びからだけ外す（id の同じストーリークエストは残す）", listing == [other, story], listing)
count = HOOKS("__main__:DisplayQuestChoice.get_active_quest_count")
check("未完了の数からも引く", count(lambda self: 3, DisplayQuestChoice(app)) == 2)
check("掲示板に出さない依頼として窓口に置く", board.kept_off(app) == {"50"})
check("誰がやったか知られてよい依頼として置く", board.secret(app) == set())
check("ほかの冒険者には片付けさせない", quest_claims.reserved(app) == {"50"})
asker = app.world.characters["12"]
shop, inn = app.world.areas["0"].nodes["0"].facilities["102"], app.world.areas["0"].nodes["0"].facilities["101"]


def on_board():
    """掲示板に出していて、その人との会話から別の依頼を作ってよいか。"""
    return board.kept_off(app) == set() and quest_clients.held(app, "12") == (None, None) \
        and count(lambda self: 3, DisplayQuestChoice(app)) == 3 and quest_claims.reserved(app) == {"50"}


asker.location = Obj(id="900")
check("頼んだ人が街に居なければ、掲示板に出す", on_board())
saved_ids, ui.party_member_ids = ui.party_member_ids, lambda _app: ["12"]
check("同行中なら出さない", not on_board() and board.kept_off(app) == {"50"})
ui.party_member_ids = saved_ids
asker.location, inn.characters = inn, ["12"]
check("同じ街の別の所に居れば出さない", board.kept_off(app) == {"50"})
asker.location, inn.characters = shop, []
saved_away, absences.is_away = absences.is_away, lambda _app, npc_id: npc_id == "12"
check("休んで姿を見せない間も出す", on_board())
absences.is_away = saved_away
saved_dead, npcs.is_dead = npcs.is_dead, lambda character: character is asker
check("亡くなったら出す", on_board())
npcs.is_dead = saved_dead
check("会えるようになれば戻す", board.kept_off(app) == {"50"} and quest_clients.held(app, "12")[0] is not None)
check("依頼人の分かる依頼として窓口に置く", (quest_clients.client_of(app, "50") or {}).get("npc_id") == "12")
days(app, 40)
check("引き受けている人は、次の頼みごとをしない", enter(app, "102") is None and len(ASKED) == 1)
for quest in (app.world.quests["50"].config, app.save_data_dict["quests"]["50"]["config"]):
    quest["status"] = "completed"
check("片付けたら、すぐ掲示板の対象に戻る", board.kept_off(app) == set()
      and count(lambda self: 3, DisplayQuestChoice(app)) == 3)

print("[会話] 片付けた後")
note = note_of(app, "12")
check("礼と、その後の暮らしを話す", "果たしてくれた" in note and "自分の暮らしがどうなったか" in note, note)
check("依頼人の控えは残る・別の依頼を止める印は下りる", quest_clients.client_of(app, "50") is not None
      and quest_clients.held(app, "12") == (None, None) and labels(module, app, "12") == [])
with i18n.override("en"):
    english = note_of(app, "12", "en")
check("英語のプロンプトには英語の文", "did what you asked" in english, english)
days(app, 361)
check("1年を過ぎれば触れない", note_of(app, "12") == "")
check("間隔が空けば、また頼んでくる", enter(app, "102") == "12" and len(ASKED) == 2)
rows(module, app)[0]["ended"] = app.world.days_elapsed - 70
rows(module, app)[1].update(status=rules.REFUSED, refused=app.world.days_elapsed - 40)
check("断られたことを忘れた後も、前に果たしてくれたことは覚えている", "果たしてくれた" in note_of(app, "12"), note_of(app, "12"))
rows(module, app)[1]["status"] = rules.ASKED
app.world.quests["50"].config["status"] = "incomplete"
check("片付けた日の、片付ける前のセーブを読んだら、引き受けたままに戻す", labels(module, app, "12") == [ACCEPT, DECLINE]
      and rows(module, app)[0]["status"] == rules.TAKEN and board.kept_off(app) == {"50"}, rows(module, app))
check("きっかけは前と違う", rows(module, app)[0]["seed"] != rows(module, app)[1]["seed"])
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 断る")
module, ctx, app = fresh()
enter(app, "102")
press(module, app, DECLINE)
check("断ったと出て、選択肢は消える", app.texts[-1] == "店主ミレナの頼みを断った。" and labels(module, app, "12") == [])
check("依頼は作らず、好感度も変えない", app.next_quest == 50 and quest_clients.held(app, "12") == (None, None)
      and app.world.characters["12"].relationship["player"]["affinity"] == 0)
check("断られたことを知っている（30日まで）", "断られた" in note_of(app, "12"))
days(app, 29)
check("間隔が空くまでは誰も頼まない", enter(app, "102") is None and len(ASKED) == 1)
days(app, 2)
check("31日後には触れない", note_of(app, "12") == "")
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 答えないまま、次の頼みの頃になった")
module, ctx, app = fresh()
enter(app, "102")
days(app, 30)
check("親しい人が1人だけでも、また頼んでくる。前の頼みは消える", enter(app, "102") == "12" and len(ASKED) == 2
      and [row["status"] for row in rows(module, app)] == [rules.ASKED], rows(module, app))

print("[流れ] 用意してから会うまでに、頼める間柄でなくなった")
module, ctx, app = fresh()
hall = app.world.areas["0"].nodes["0"].facilities["104"]
REPLY["during"] = lambda: setattr(app.player, "location", hall)
enter(app, "102")
REPLY["during"] = None
bond = app.world.characters["12"].relationship["player"]
bond["affinity"] = -30
check("嫌われていれば、話しかけてこない", enter(app, "102") is None and rows(module, app)[0]["status"] == rules.READY)
bond["affinity"] = 0
quest_clients.hold("338_test", ctx, lambda _app, npc_id: "a plea" if npc_id == "12" else None)
check("街の出来事を頼んでいる間も、話しかけてこない", enter(app, "102") is None)
quest_clients.withdraw_hold("338_test")
check("済めば話しかけてくる", enter(app, "102") == "12" and not ctx.errors, ctx.errors)

print("[流れ] 書き上がる前に離れた・塞がっている")
module, ctx, app = fresh()
halls = app.world.areas["0"].nodes["0"].facilities
REPLY["during"] = lambda: setattr(app.player, "location", halls["104"])
check("書いている間に出ていれば、話しかけない", enter(app, "102") is None and rows(module, app)[0]["status"] == rules.READY)
REPLY["during"] = None
check("ほかの施設では何も起きない", enter(app, "101") is None and len(ASKED) == 1)
app.in_battle = True
check("戦闘の最中は話しかけない", enter(app, "102") is None)
app.in_battle = False
arrivals.on("test_rival", ctx, (arrivals.FACILITY,), leave=lambda call: arrivals.offer(app, "test_rival", 5))
check("街の出来事の頼みが同じときにあれば譲る", enter(app, "102") is None and rows(module, app)[0]["status"] == rules.READY)
arrivals.off("test_rival")
app.starter_fails = True
check("会話を始められなければ、頼まれたことにしない", enter(app, "102") is None
      and rows(module, app)[0]["status"] == rules.READY and len(ctx.errors) == 1)
del ctx.errors[:]
app.starter_fails = False
check("次に会ったときに話しかけてくる", enter(app, "102") == "12" and len(ASKED) == 1, app.opened)
module, ctx, app = fresh(close=("12", "11"))
REPLY["during"] = lambda: setattr(app.player, "location", app.world.areas["0"].nodes["0"].facilities["104"])
enter(app, "102")
REPLY["during"] = None
days(app, 30)
check("長く会わなければ忘れ、ほかの人が頼む", enter(app, "101") == "11" and [r["npc"] for r in rows(module, app)] == ["11"],
      rows(module, app))
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 頼める人")
module, ctx, app = fresh()
relation = app.world.characters["12"].relationship["player"]
relation["affinity"] = -1
check("嫌われていれば頼まれない", enter(app, "102") is None)
relation["affinity"] = 0
app.world.characters["12"].config["is_dead"] = True
check("死んでいれば頼まれない", enter(app, "102") is None)
app.world.characters["12"].config["is_dead"] = False
saved_away, absences.is_away = absences.is_away, lambda _app, npc_id: str(npc_id) == "12"
check("休養・旅の間は頼まれない", enter(app, "102") is None)
absences.is_away = saved_away
quest_clients.decline("test_case", ctx, lambda _app, npc_id: "suspect" if npc_id == "12" else None)
check("依頼人にならない人物は頼まない", enter(app, "102") is None)
quest_clients.withdraw_decline("test_case")
quest_clients.hold("test_case", ctx, lambda _app, npc_id: "a plea" if npc_id == "12" else None)
check("街の出来事で頼んでいる最中の人は、個人の頼みをしない", enter(app, "102") is None and not ASKED)
quest_clients.withdraw_hold("test_case")
module.ASK_EVERY = "頼まれない"
check("設定「頼まれない」", enter(app, "102") is None and not ASKED)
module.ASK_EVERY = "30日"
guest = app.world.characters["900"]
guest.relationship = {"player": {"affinity": 5, "conversation_count": 4}}
guest.location = app.world.areas["0"].nodes["0"].facilities["104"]
guest.location.characters = ["900"]
check("主でない、その場に居る人も頼む", enter(app, "104") == "900" and "立場: 始まりの町に居る冒険者" in ASKED[-1][-1]["content"],
      ASKED)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 仲間からの頼み")
module, ctx, app = fresh()
saved_party, ui.party_member_ids = ui.party_member_ids, lambda _app: ["player", "12"]
check("仲間は、どの施設に入ったときでも頼む", enter(app, "101") == "12", app.opened)
check("仲間としての立場と、一緒に入った状況で話す", "立場: 検査の主人公と旅をしている仲間" in ASKED[-1][-1]["content"]
      and "検査の主人公と一緒に女将の所に入った" in app.opened[-1][1], app.opened[-1][1])
ui.party_member_ids = saved_party
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] しくじりと、待つ間の変化")
module, ctx, app = fresh()
REPLY["value"] = None
check("事情を書けなければ、何も言わない", enter(app, "102") is None and rows(module, app) == [] and len(ASKED) == 1)
REPLY["value"] = ANSWER
check("同じ日にはもう書かせない", enter(app, "102") is None and len(ASKED) == 1)
days(app, 1)
check("日が変われば試す", enter(app, "102") == "12" and len(ASKED) == 2)
app.fail_quest = True
press(module, app, ACCEPT)
check("依頼を作れなければ、もう一度引き受けられる", "もう一度引き受ければ" in app.texts[-1]
      and labels(module, app) == [ACCEPT, DECLINE] and BUSY == ["on", "off"], (app.texts, BUSY))
app.fail_quest = False
stale = provider(module)(app, choices.View(app, app.buttons))
again = []
DisplayQuestChoice.during = lambda: again or (again.append(1), stale[0].on_press(app))
stale[0].on_press(app)
check("作っている間にもう一度押されても、依頼は1つ", app.next_quest == 51)
stale[1].on_press(app)
check("引き受けた後に届いた「断る」は効かない", rows(module, app)[-1]["status"] == rules.TAKEN)


def another_save():
    app.world = Obj(**vars(app.world))          # 読み込みのたびに作り直される世界の実体


module, ctx, app = fresh()
REPLY["during"] = another_save
check("書いている間に別のセーブが開かれたら、何も残さない", enter(app, "102") is None and rows(module, app) == [])
REPLY["during"] = None
enter(app, "102")
DisplayQuestChoice.during = another_save
texts = len(app.texts)
press(module, app, ACCEPT)
check("依頼を作る間に別のセーブが開かれたら、待機表示だけ解く", BUSY == ["on", "leave"] and not QuestChoiceManager.opened
      and rows(module, app)[-1]["status"] == rules.ASKED and len(app.texts) == texts + 1, (BUSY, app.texts))
DisplayQuestChoice.during = None
app.talk("12")
press(module, app, ACCEPT)
quest_id = rows(module, app)[-1]["quest"]
app.world.quests.pop(quest_id)
app.save_data_dict["quests"].pop(quest_id)
check("依頼が世界から消えていれば、また引き受けられる", labels(module, app, "12") == [ACCEPT, DECLINE])
press(module, app, ACCEPT)
quest_id = rows(module, app)[-1]["quest"]
app.world.quests[quest_id].quest_title = app.save_data_dict["quests"][quest_id]["quest_title"] = "別の依頼"
check("同じ id が別の依頼になっていても、取り違えない", board.kept_off(app) == set()
      and labels(module, app, "12") == [ACCEPT, DECLINE])
check("エラーなし", not ctx.errors, ctx.errors)

print("[保存] 前のセーブを開いただけでは、記録のファイルを変えない")
from instantale_modloader import loads, state as loader_state  # noqa: E402
module, ctx, app = fresh()
enter(app, "102")
worlds = module._store()["worlds"]
key = worlds.playthrough(app)
today, kept = app.world.days_elapsed, [row["npc"] for row in rows(module, app)]


def reload_at(day):
    app.world.days_elapsed = day
    ctx.hooks[loads.TARGETS[loads.LOAD]][-1](lambda self: None, app)
    labels(module, app, "12")
    note_of(app, "12")
    enter(app, "101")
    return [row["npc"] for row in worlds.load(key)["rows"] if row["day"] <= today]


def on_disk():
    return [row["npc"] for row in ctx.read_json(worlds.path(key))["rows"]]


check("（頼みがある）", kept == ["12"] and on_disk() == ["12"], (kept, on_disk()))
bucket = worlds.load(key)
module.ASK_EVERY = "頼まれない"
check("前のセーブでは、後の日の頼みを外す", reload_at(today - 50) == [], worlds.load(key))
check("ファイルには残っている", on_disk() == ["12"], on_disk())
check("元のセーブに戻せば残っている", reload_at(today) == ["12"], worlds.load(key))
reload_at(today - 50)
check("前のセーブのまま保存したら書く", loader_state.write_held(app) == ["personal_requests"] and on_disk() == [], on_disk())
check("エラーなし", not ctx.errors, ctx.errors)

print("[英語] プロンプトに入る文に日本語が混ざらない")
saved_lang, llm.prompt_language = llm.prompt_language, lambda *a, **k: "en"
# 英語のプロンプトのモジュール（在るものだけが包まれる。`llm.language_targets`）
sys.modules["scripts.llm.english.llm_manager"] = Obj(conversation_starter=lambda *a, **k: None)
saved_rule, llm.add_language_rule = llm.add_language_rule, lambda messages, *a, **k: messages
try:
    for party in (False, True):
        module, ctx, app = fresh()
        ui.party_member_ids = (lambda _app: ["12"]) if party else saved_party
        REPLY["value"] = {name: "text" for name in rules.FIELDS}
        for facility in app.world.areas["0"].nodes["0"].facilities.values():
            facility.name = "Place"
        for character in app.world.characters.values():
            character.name, character.profile = "Someone", "A person"
        app.world.areas["0"].name, app.player.name = "Town", "Hero"
        enter(app, "102")
        check("第一声の状況（{}）".format("仲間" if party else "主"), app.opened and app.opened[-1][1].isascii(),
              ascii(app.opened))
        check("字数は英語の分", "200字まで" in ASKED[-1][-1]["content"])
        for status in (rules.ASKED, rules.TAKEN, rules.DONE, rules.REFUSED):
            row = rows(module, app)[-1]
            row.update(status=status, ended=100, refused=100, quest="60", title="Quest")
            app.world.quests["60"] = Obj(id="60", quest_title="Quest", config={"status": "incomplete"})
            text = note_of(app, "12", "en")
            check("会話の文（{}）".format(status), text and text.isascii(), ascii(text))
        rows(module, app)[-1]["status"] = rules.ASKED
        press(module, app, next(label for label in labels(module, app, "12")))
        check("依頼の生成に渡す文", DisplayQuestChoice.prompts and "[Origin of This Quest" in DisplayQuestChoice.prompts[-1]
              and DisplayQuestChoice.prompts[-1].split("[Origin", 1)[1].isascii(), ascii(DisplayQuestChoice.prompts))
        check("エラーなし", not ctx.errors, ctx.errors)
finally:
    llm.prompt_language, llm.add_language_rule, ui.party_member_ids = saved_lang, saved_rule, saved_party
shutil.rmtree(STATE_DIR, ignore_errors=True)

print()
if failures:
    print("FAILED: {}".format(failures))
    raise SystemExit(1)
print("all ok")
