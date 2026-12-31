# -*- coding: utf-8 -*-
"""338_town_incidents の「街の人の頼み」（`pleas.py`）をゲーム抜きで通す。

    python tools/tests/test_town_pleas.py

  規則   … 誰が頼むか（段・当事者の順・宿屋／ギルド／役所・設定）／声かけは段に1回／断り・引き受け／巻き戻し／表の項目
  流れ   … 施設に入ると声をかける／塞がっていれば次に回す／答えずに終えても選択肢が残る／引き受けると依頼を作る
           ／掲示板に出ていればその依頼を引き受ける／断ったら別の人が次の段で頼む／話せない主・手配中の役所
  窓口   … quest_clients（別の依頼を作らせない）／quest_claims（主人公だけの依頼）
  会話   … 頼んでいる・引き受けた・断られた・間に合わなかった、を文で伝える（日本語と英語）
"""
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
STATE_DIR = os.path.join(OUT_DIR, "state_town_pleas")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import (absences, arrivals, choices, i18n, llm, modnpc, quest_claims,  # noqa: E402
                                  quest_clients, ui)

MOD_DIR, MOD = find_mod("_town_incidents")
MOD_NAME = "town_pleas_mod"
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


rules = load(MOD_NAME + "_rules", os.path.join(MOD_DIR, "incidents.py"))


class Rng:
    value = 0.0

    def random(self):
        return self.value


def event_of(key, stage, bucket=None, day=100, area="0"):
    event = rules.start(bucket if bucket is not None else rules.new_bucket(), day, area, "始まりの町",
                        rules.KIND_BY_KEY[key], Rng())
    event["status"], event["stage"] = rules.ACTIVE, stage
    return event


# ================================================================ 規則
print("[規則] 誰が頼むか")
ALL = set(rules.ASKER_TYPES)


def roles(key, stage, present=ALL, **options):
    event = event_of(key, stage)
    return {name: role for name in rules.ASKER_TYPES
            for role in [rules.plea_role(event, name, present, **options)] if role}


check("兆しでは誰も頼まない", roles("outlaws", 1) == {}, roles("outlaws", 1))
check("悪化では当事者だけ", roles("outlaws", 2) == {"general_store": rules.PARTY}, roles("outlaws", 2))
check("当事者は左から順に、主の居る最初の施設",
      roles("outlaws", 2, ALL - {"general_store"}) == {"specialty_shop": rules.PARTY})
check("当事者の施設が無ければ宿屋", roles("epidemic", 2, {"inn", "guild"}) == {"inn": rules.PARTY})
check("深刻では宿屋・ギルド・役所も", roles("outlaws", 3) == {
    "general_store": rules.PARTY, "inn": rules.INN, "guild": rules.GUILD, "administrative_office": rules.OFFICE},
    roles("outlaws", 3))
check("宿屋が当事者なら、深刻でも当事者として頼む", roles("anomaly", 3)["inn"] == rules.PARTY)
check("締め付けの強化は、深刻でも役所が頼まない", "administrative_office" not in roles("crackdown", 3)
      and roles("crackdown", 3)["guild"] == rules.GUILD, roles("crackdown", 3))
check("良い出来事では頼まない", roles("harvest", 2) == {} and roles("boom", 3) == {})
check("設定: 当事者を切る", roles("outlaws", 2, party=False) == {}
      and "general_store" not in roles("outlaws", 3, party=False) and "inn" in roles("outlaws", 3, party=False))
check("設定: 当事者を切っても、深刻の宿屋は宿屋として頼む", roles("anomaly", 3, party=False)["inn"] == rules.INN)
check("設定: 宿屋・ギルド・役所を切る", roles("outlaws", 3, town=False) == {"general_store": rules.PARTY})
check("同梱の困り事は全部、当事者の施設が書いてある",
      all(kind["askers"] for kind in rules.KINDS if not rules.is_good(kind)),
      [kind["key"] for kind in rules.KINDS if not rules.is_good(kind) and not kind["askers"]])

print("[規則] 声かけ・断り・引き受けの記録")
event = event_of("outlaws", 2)
check("まだ頼まれていない", rules.may_plead(event) and rules.open_plea(event, "10") is None)
rules.add_plea(event, "10", rules.PARTY, 110)
check("1つの段に1回（ほかの頼み手も来ない）", not rules.may_plead(event) and roles("outlaws", 2)
      and rules.plea_role(event, "general_store", ALL) is None)
check("答えを待っているのは声をかけた人だけ", rules.open_plea(event, "10") is not None
      and rules.open_plea(event, "11") is None)
event["stage"] = 3
check("段が変わると前の頼みは消え、また誰かが頼める", rules.open_plea(event, "10") is None and rules.may_plead(event))
rules.add_plea(event, "11", rules.INN, 160)["declined"] = 161
check("断ったら答えは待っていない", rules.open_plea(event, "11") is None and rules.refused(event, "11")
      and not rules.refused(event, "10"))
event = event_of("outlaws", 2)
rules.add_plea(event, "10", rules.PARTY, 110)
rules.take_plea(event, "10", 111)
check("引き受けたら、段が変わっても誰も頼まない", rules.taken_of(event) == {"npc": "10", "day": 111}
      and rules.open_plea(event, "10") is None and not rules.may_plead(dict(event, stage=3)))
kept = rules.order_event(event)
check("控えに書いて読み直しても同じ", json.loads(json.dumps(kept))["taken"] == rules.taken_of(event)
      and kept["pleas"] == rules.pleas_of(event), kept)
old = rules.order_event({key: value for key, value in event.items() if key not in ("pleas", "taken")})
check("前の版の控えは、頼みの無い出来事として読む", old["pleas"] == [] and old["taken"] is None
      and rules.may_plead(old), old)
check("記録を忘れると、また頼みに来る", rules.forget_taken(event) and rules.may_plead(event) and not event["pleas"])

print("[規則] 古いセーブを読んだときの巻き戻し")
bucket = rules.new_bucket()
event = event_of("outlaws", 3, bucket)
rules.add_plea(event, "10", rules.PARTY, 110)["declined"] = 120
rules.add_plea(event, "11", rules.INN, 160)
event["pleas"][1]["stage"] = 3
rules.take_plea(event, "11", 170)
check("引き受けた日より前なら、引き受けていない", rules.rewind(bucket, 165) and rules.taken_of(event) is None
      and rules.open_plea(event, "11") is not None, event)
check("声をかけた日より前なら、声をかけていない", rules.rewind(bucket, 130) and len(event["pleas"]) == 1
      and rules.refused(event, "10"), event)
check("断った日より前なら、断っていない", rules.rewind(bucket, 115) and not rules.refused(event, "10"), event)
check("記録より後の日なら変えない", not rules.rewind(bucket, 200))

print("[規則] 表の項目")
base = {"key": "feud", "name": "a", "what": "b", "quest": "c",
        "stages": [{"name": "一", "tone": "bad", "arrive": "a"},
                   {"name": "二", "tone": "bad", "arrive": "b", "into": "悪化する"}]}
kind, why = rules.parse_kind(base)
check("書かなければ宿屋が当事者で、役所も頼む", kind["askers"] == () and kind["office"] is True
      and rules.party_type(kind, ALL) == "inn", why)
kind, why = rules.parse_kind(dict(base, askers="guild", office_asks=False))
check("1つだけなら並びにしなくても読む", kind["askers"] == ("guild",) and kind["office"] is False, why)
kind, why = rules.parse_kind(dict(base, askers=["pub"]))
check("施設の種類の書き間違い", kind is None and "askers" in why[0], why)
kind, why = rules.parse_kind(dict(base, office_asks="no"))
check("office_asks の書き間違い", kind is None and "office_asks" in why[0], why)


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
                characters[npc_id] = Obj(id=npc_id, name=name, location=facility, config={})
        area = Obj(id="0", name="始まりの町", nodes={"0": Obj(facilities=facilities)},
                   descriptions={"overview": "町"}, quests=[])
        self.world = Obj(areas={"0": area}, quests={}, characters=characters, days_elapsed=100)
        self.player = Obj(current_area="0", name="検査の主人公", gold=0, location=facilities["104"],
                          area_history={"0": {"residency": {"total_days": 30, "last_stay_end": 90}, "lawfulness": 10}})
        self.save_data_dict = {"world_data": {"world_name": "頼みの検査世界", "days_elapsed": 100},
                               "player_data": {"name": "検査の主人公"}, "quests": {},
                               "areas": {"0": {"size": "town", "quests": []}}}
        self.world_dict = {"quests": {}, "world_data": {"world_name": "頼みの検査世界"}}
        self.party, self.buttons, self.texts, self.opened, self.current_quest_data = [], [], [], [], None
        self.next_quest, self.fail_quest, self.in_conversation = 50, False, False
        self.starter_fails = False

    def process_choice(self, function, choice_text=""):
        if isinstance(function, ConversationStartManager):
            if self.starter_fails:
                raise RuntimeError("cannot start")
            messages = [{"role": "user", "content": "<状況: 話しかけた>"}]
            HOOKS("scripts.llm.llm_manager:conversation_starter")(
                lambda m, *a, **k: self.opened.append((function.npc_id, m[-1]["content"])) or "やあ",
                messages, "世界", "場所", self.world.characters[function.npc_id])
            self.talk(function.npc_id)
        elif hasattr(function, "execute"):
            function.execute(choice_text)

    def talk(self, npc_id):
        self.in_conversation = True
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
        return self.hooks[target][-1]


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
ui.cls_of = lambda name: {"DisplayQuestChoice": DisplayQuestChoice,
                          "ConversationStartManager": ConversationStartManager}.get(name)


def fresh(key="outlaws", stage=2, **settings):
    """出来事を1つ起こした世界。`(module, ctx, app, 出来事)`。"""
    global APP, CTX
    for name in list(sys.modules):
        if name.startswith(MOD_NAME + ".") or name == MOD_NAME:
            sys.modules.pop(name, None)
    module = load(MOD_NAME, MOD)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    shutil.rmtree(STATE_DIR, ignore_errors=True)
    modnpc.registry().clear()
    quest_claims.reset()
    quest_clients.reset()
    for name, value in dict({"USE_LLM": False}, **settings).items():
        setattr(module, name, value)
    CTX = FakeCtx()
    APP = InstantaleApp()
    module.apply(CTX)
    DisplayQuestChoice.prompts, DisplayQuestChoice.during = [], None
    del BUSY[:]
    store = module._store()["worlds"]
    playthrough = store.playthrough(APP)
    bucket = store.load(playthrough)
    event = event_of(key, stage, bucket)
    store.save(playthrough)
    return module, CTX, APP, event


def enter(app, facility_id):
    """施設に入る（会話中なら終えてから）。始まった会話の相手の id を返す。始まらなければ None。"""
    app.hang_up()
    count = len(app.opened)
    facility = app.world.areas["0"].nodes["0"].facilities[facility_id]

    def move(self):
        app.player.location = facility
    HOOKS(arrivals.MOVE_TARGET)(move, Obj(app=app))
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


ACCEPT, DECLINE = "頼みを引き受ける", "頼みを断る"

print("[流れ] 悪化: 当事者の施設に入ると声をかけられ、引き受けると依頼ができる")
module, ctx, app, event = fresh()
check("設定の既定はどちらもオン", module.ASK_PARTY is True and module.ASK_TOWN is True)
check("当事者でない施設では声をかけられない", [enter(app, fid) for fid in ("104", "101", "100", "103")] == [None] * 4,
      app.opened)
check("雑貨屋に入ると、主が話しかけてくる", enter(app, "102") == "12", app.opened)
opening = app.opened[-1][1]
check("第一声の状況に、場所・出来事・理由・頼みたいことが入る",
      all(word in opening for word in ("店主ミレナの所に入ってきた検査の主人公", "無法者の横行", "悪化",
                                       "立ち行かず困っている", "討伐する依頼")) and opening.endswith(">"), opening)
check("会話に答えの選択肢が2つ出る", labels(module, app) == [ACCEPT, DECLINE], labels(module, app))
check("ほかの相手との会話には出ない", labels(module, app, "11") == [])
note = note_of(app, "12")
check("会話の間は、返事を待っていることを伝える", "まだ返事をもらっていない" in note and "報酬の額や期限" in note, note)
check("頼んでいる相手との会話から、別の依頼は作らせない", quest_clients.held(app, "12")[1] == module.OWNER
      and quest_clients.held(app, "11") == (None, None), quest_clients.held(app, "12"))
check("答えずに会話を終えて入り直しても、もう声はかけてこない", enter(app, "102") is None)
check("話しかければ、選択肢はまた出る", labels(module, app, "12") == [ACCEPT, DECLINE])
press(module, app, ACCEPT)
check("待機表示を出して依頼を1つ作らせた", BUSY == ["on", "off"] and app.next_quest == 51 and event["quest"] == "50",
      (BUSY, app.next_quest, event["quest"]))
check("依頼の生成に出来事を伝え、頼んだ人のことは伝えない", "無法者の横行" in DisplayQuestChoice.prompts[-1]
      and "ミレナ" not in DisplayQuestChoice.prompts[-1], DisplayQuestChoice.prompts)
check("会話のやり取りは、依頼の生成に渡さない", "状況:" not in DisplayQuestChoice.prompts[-1])
check("依頼人は生成のまま（頼んだ人は話をつないだだけ）", app.world.quests["50"].client_name == "誰か"
      and app.save_data_dict["quests"]["50"]["client_name"] == "誰か" and quest_clients.client_of(app, "50") is None)
check("引き受けたことと、依頼の題を出す", app.texts[-2:] == ["店主ミレナの頼みを引き受けた。", "「依頼50」の話がまとまった。依頼は支部長の所の掲示板から受けられる。"],
      app.texts)
check("選択肢は消える", labels(module, app, "12") == [])
check("ほかの冒険者に片付けさせない", quest_claims.reserved(app) == {"50"}, quest_claims.reserved(app))
check("引き受けた後の会話からも、別の依頼は作らせない", quest_clients.held(app, "12")[0] is not None)
check("引き受けたことと、受ける所を会話で知っている", "支部長の所の掲示板に出してあり" in note_of(app, "12")
      and "依頼人ではなく" in note_of(app, "12"), note_of(app, "12"))
event["stage"] = 3
check("深刻になっても、もう誰も頼みに来ない", [enter(app, fid) for fid in ("100", "101", "102", "103")] == [None] * 4)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 掲示板に出ている依頼は、それを引き受ける")
module, ctx, app, event = fresh(stage=3)
HOOKS("__main__:DisplayQuestChoice.execute")(lambda self, *a: "board", DisplayQuestChoice(app), "クエスト掲示板")
check("（前提）掲示板で依頼ができている", event["quest"] == "50", event)
check("深刻: 宿屋の主も頼みに来る", enter(app, "101") == "11")
opening = app.opened[-1][1]
check("掲示板の依頼の題で頼む", "客足が途絶えて" in opening and "依頼「依頼50」" in opening, opening)
del BUSY[:]
press(module, app, ACCEPT)
check("作り直さず、依頼人も替えない", app.next_quest == 51 and BUSY == [] and event["taken"]["npc"] == "11"
      and app.world.quests["50"].client_name == "誰か" and app.texts[-1] == "「依頼50」の話がまとまった。依頼は支部長の所の掲示板から受けられる。",
      (app.next_quest, BUSY, app.texts))
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 断る")
module, ctx, app, event = fresh()
enter(app, "102")
press(module, app, DECLINE)
check("断ったと出て、選択肢は消える", app.texts[-1] == "店主ミレナの頼みを断った。" and labels(module, app, "12") == [], app.texts)
check("依頼は作らない・別の依頼を止める印も下りる", app.next_quest == 50 and quest_clients.held(app, "12") == (None, None))
check("断られたことを、その人は会話で知っている", "断られた" in note_of(app, "12"), note_of(app, "12"))
check("同じ段では、もう頼まれない", enter(app, "102") is None)
event["stage"] = 3
check("深刻になっても、断った相手はもう頼まない", enter(app, "102") is None)
check("別の人が頼みに来る（ギルド）", enter(app, "100") == "10" and "腕を見込んでいる" in app.opened[-1][1], app.opened)
check("1つの段に1回（役所は来ない）", enter(app, "103") is None)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 塞がっているときは次に回す")
module, ctx, app, event = fresh()
app.in_battle = True
check("戦闘の最中は声をかけない", enter(app, "102") is None and rules.may_plead(event), event.get("pleas"))
app.in_battle = False
app.hang_up()
arrivals.on("test_rival", ctx, (arrivals.FACILITY,), leave=lambda call: arrivals.offer(app, "test_rival", 20))
check("同じ到着で刺客などが話すなら譲る", enter(app, "102") is None and rules.may_plead(event), app.opened)
arrivals.off("test_rival")
app.starter_fails = True
check("会話を始められなければ数えない", enter(app, "102") is None and rules.may_plead(event)
      and not arrivals.openings(), event.get("pleas"))
check("（始められなかったことはログに残す）", len(ctx.errors) == 1, ctx.errors)
del ctx.errors[:]
app.starter_fails = False
check("次に入ったときに声をかける", enter(app, "102") == "12" and not rules.may_plead(event))
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 話せない主と、手配中の役所")
module, ctx, app, event = fresh()
milena = app.world.characters["12"]
milena.location = app.world.areas["0"].nodes["0"].facilities["101"]
check("主がその施設に居なければ、次の当事者（この街では宿屋）が頼む", enter(app, "102") is None and enter(app, "101") == "11")
module, ctx, app, event = fresh()
app.world.characters["12"].config["is_dead"] = True
check("主が死んでいれば頼まない", enter(app, "102") is None)
module, ctx, app, event = fresh()
saved_party, ui.party_member_ids = ui.party_member_ids, lambda _app: ["12"]
check("主が仲間になっていれば頼まない", enter(app, "102") is None)
ui.party_member_ids = saved_party
saved_away, absences.is_away = absences.is_away, lambda _app, npc_id: str(npc_id) == "12"
check("主が休養・旅の間は頼まない", enter(app, "102") is None)
absences.is_away = saved_away
quest_clients.decline("test_case", ctx, lambda _app, npc_id: "suspect" if npc_id == "12" else None)
check("後で居なくなる人物は頼まない", enter(app, "102") is None)
module, ctx, app, event = fresh(stage=3)
app.player.area_history["0"]["lawfulness"] = -5
check("この街で手配中なら、役所は頼まない", enter(app, "103") is None)
app.player.area_history["0"]["lawfulness"] = 0
check("手配が解ければ頼む", enter(app, "103") == "13" and "街として正式に" in app.opened[-1][1])
module, ctx, app, event = fresh(stage=3, ASK_TOWN=False)
check("設定を切れば、宿屋・ギルド・役所は頼まない", [enter(app, f) for f in ("100", "101", "103")] == [None] * 3
      and enter(app, "102") == "12")
module, ctx, app, event = fresh(ASK_PARTY=False)
check("設定を切れば、当事者は頼まない", enter(app, "102") is None)
module, ctx, app, event = fresh()
event["quest"] = "70"
app.world.quests["70"] = Obj(id="70", quest_title="片付いた依頼", config={"status": "completed"})
check("依頼が片付いていれば頼まない", enter(app, "102") is None)
app.world.quests["70"].config["status"] = "incomplete"
quest_claims.declare("test_rival", ctx, lambda _app: [{"quest": "70", "by": "ガラン", "state": quest_claims.DONE}])
check("ほかの冒険者が片付けていれば頼まない", enter(app, "102") is None)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] 依頼の生成のしくじりと、待つ間の変化")
module, ctx, app, event = fresh()
enter(app, "102")
app.fail_quest = True
press(module, app, ACCEPT)
check("作れなければ引き受けていないことにし、選択肢を残す", rules.taken_of(event) is None and BUSY == ["on", "off"]
      and "もう一度引き受ければ" in app.texts[-1] and labels(module, app) == [ACCEPT, DECLINE], (app.texts, BUSY))
app.fail_quest = False


def ends_meanwhile():
    rules.end(module._store()["worlds"].load(module._store()["worlds"].playthrough(app)), event, 101, rules.END_NATURAL)


DisplayQuestChoice.during = ends_meanwhile
press(module, app, ACCEPT)
check("作っている間に出来事が終われば、依頼を残さない", app.next_quest == 51 and "50" not in app.world.quests
      and rules.taken_of(event) is None and event["quest"] is None, (app.world.quests, event))
module, ctx, app, event = fresh()
enter(app, "102")
chosen = provider(module)(app, choices.View(app, app.buttons))


def another_save():
    app.world = Obj(**vars(app.world))          # 読み込みのたびに作り直される世界の実体


DisplayQuestChoice.during = another_save
texts = len(app.texts)
chosen[0].on_press(app)
check("待つ間に別のセーブが開かれたら、記録も一言も出さず待機表示だけ解く", BUSY == ["on", "leave"]
      and rules.taken_of(event) is None and app.texts[texts:] == ["店主ミレナの頼みを引き受けた。"], (BUSY, app.texts))
DisplayQuestChoice.during = None
module, ctx, app, event = fresh()
enter(app, "102")
press_again = []
stale = provider(module)(app, choices.View(app, app.buttons))
DisplayQuestChoice.during = lambda: press_again or (press_again.append(labels(module, app)), stale[0].on_press(app), stale[1].on_press(app))
stale[0].on_press(app)
check("その間は選択肢を出さず、待機表示を解かず、失敗とも断ったとも出さない", press_again == [[]] and BUSY == ["on", "off"]
      and len(app.texts) == 2, (press_again, BUSY, app.texts))
check("作っている間にもう一度押されても、依頼は1つ", app.next_quest == 51 and event["quest"] == "50", app.next_quest)
DisplayQuestChoice.during = None
stale[1].on_press(app)
check("引き受けた後に届いた「断る」は効かない", rules.taken_of(event) is not None and not rules.refused(event, "12"))
check("エラーなし", not ctx.errors, ctx.errors)

print("[会話] 間に合わなかった・片付いた後")
module, ctx, app, event = fresh()
enter(app, "102")
press(module, app, ACCEPT)
bucket = module._store()["worlds"].load(module._store()["worlds"].playthrough(app))
rules.end(bucket, event, 110, rules.END_NATURAL)
module._store()["worlds"].save(module._store()["worlds"].playthrough(app))
check("自然に収まったら、間に合わなかったことを知っている", "間に合わなかったこと" in note_of(app, "12"), note_of(app, "12"))
check("ほかの人は知らない", "頼みごと" not in note_of(app, "11"))
check("終わった依頼は予約と印から外れる", quest_claims.reserved(app) == set()
      and quest_clients.held(app, "12") == (None, None))
with i18n.override("en"):
    english = note_of(app, "12", "en")
check("英語のプロンプトには英語の文", "You know" in english and "was not in time" in english, english)
app.world.days_elapsed = 110 + 400
app.save_data_dict["world_data"]["days_elapsed"] = 510
check("1年を過ぎれば触れない", "頼みごと" not in note_of(app, "12"))
app.world.days_elapsed = app.save_data_dict["world_data"]["days_elapsed"] = 111
event["end_by"] = rules.END_PLAYER
check("街での行動で収まった回は礼を言う", "礼を言う" in note_of(app, "12"), note_of(app, "12"))
app.world.quests["50"].config["status"] = "completed"
app.save_data_dict["quests"]["50"]["config"]["status"] = "completed"
check("依頼を片付けた回も礼を言う", "礼を言う" in note_of(app, "12"), note_of(app, "12"))
check("エラーなし", not ctx.errors, ctx.errors)

print("[英語] 声かけの文に日本語が混ざらない")
saved_lang, llm.prompt_language = llm.prompt_language, lambda *a, **k: "en"
try:
    for role, fid in ((rules.PARTY, "102"), (rules.INN, "101"), (rules.GUILD, "100"), (rules.OFFICE, "103")):
        for stage in (2, 3) if role == rules.PARTY else (3,):
            module, ctx, app, event = fresh(stage=stage)
            for fid_, facility in app.world.areas["0"].nodes["0"].facilities.items():
                facility.name = "Place" + fid_
            for character in app.world.characters.values():
                character.name = "Someone"
            app.world.areas["0"].name = event["area_name"] = "Town"
            app.player.name = "Hero"           # 周回の鍵（セーブの名前）は変えない
            env_scene = module.pleas.t(module.pleas.REASONS[module.pleas.key_of(event, role)], _lang="en",
                                       facility="Place", player="Hero")
            check("理由の文（{} {}段）".format(role, stage), env_scene.isascii(), env_scene)
            enter(app, fid)
            with i18n.override("en"):
                asking = note_of(app, OWNERS[[row[0] for row in OWNERS].index(fid)][2], "en")
            check("返事を待つ間の文", asking.isascii() and "You are asking Hero" in asking, ascii(asking))
            check("エラーなし", not ctx.errors, ctx.errors)
finally:
    llm.prompt_language = saved_lang

print("[窓口] 引き受けた日の、引き受ける前のセーブを読んだ")
from instantale_modloader import loads  # noqa: E402
module, ctx, app, event = fresh()
enter(app, "102")
press(module, app, ACCEPT)
app.world.quests.clear()
app.save_data_dict["quests"].clear()
check("（引き受けた記録がある）", rules.taken_of(event) is not None)
settle = loads._settled_store()["hooks"][module.OWNER]["fn"]
settle(Obj(app=app))
check("依頼が世界に無ければ、引き受けていないことにして、また頼みに来る", rules.taken_of(event) is None
      and rules.may_plead(event), event)
app.hang_up()
check("また声をかけてくる", enter(app, "102") == "12")
press(module, app, ACCEPT)
settle(Obj(app=app))
check("依頼があれば、引き受けたまま", rules.taken_of(event) is not None)
app.world.quests[str(event["quest"])].quest_title = "関係の無い猫探し"
settle(Obj(app=app))
check("同じ id が別の依頼に振られていれば、自分の依頼とみなさない", event["quest"] is None and rules.taken_of(event) is None, event)
app.hang_up()
check("その依頼を頼まず、新しく頼む", enter(app, "102") == "12" and "猫探し" not in app.opened[-1][1], app.opened[-1])
event["quest"] = "50"
quest_claims.declare("354_test", ctx, lambda _app: [{"quest": "50", "state": quest_claims.DONE, "by": "赤毛"}])
app.world.quests["50"] = Obj(id="50", quest_title="x", config={"status": "incomplete"})
check("ほかの冒険者が片付けた後は、選択肢を出さない", labels(module, app) == [], labels(module, app))
quest_claims.withdraw("354_test")
module, ctx, app, event = fresh()
quest_clients.hold("936_test", ctx, lambda _app, npc_id: "a personal request" if npc_id == "12" else None)
check("ほかの頼みごとの返事を待っている人は、頼みに来ない", enter(app, "102") is None and rules.may_plead(event))
quest_clients.withdraw_hold("936_test")
check("済めば頼みに来る", enter(app, "102") == "12")
check("エラーなし", not ctx.errors, ctx.errors)

print("[保存] 前のセーブを開いただけでは、記録のファイルを変えない")
from instantale_modloader import state as loader_state  # noqa: E402
module, ctx, app, event = fresh()
worlds = module._store()["worlds"]
key = worlds.playthrough(app)
worlds.save(key)
started, today = event["started"], app.world.days_elapsed


def reload_at(day):
    app.world.days_elapsed = day
    ctx.hooks[loads.TARGETS[loads.LOAD]][-1](lambda self: None, app)
    settle(Obj(app=app))
    return [row["id"] for row in worlds.load(key)["events"]]


def on_disk():
    return [row["id"] for row in ctx.read_json(worlds.path(key))["events"]]


settle = loads._settled_store()["hooks"][module.OWNER]["fn"]
check("前のセーブでは、後で起きた出来事を外す", reload_at(started - 1) == [])
check("ファイルには残っている", on_disk() == [event["id"]])
check("元のセーブに戻せば残っている", reload_at(today) == [event["id"]])
reload_at(started - 1)
check("前のセーブのまま保存したら書く", loader_state.write_held(app) == ["town_incidents"] and on_disk() == [])
check("エラーなし", not ctx.errors, ctx.errors)
shutil.rmtree(STATE_DIR, ignore_errors=True)

print()
if failures:
    print("FAILED: {}".format(failures))
    raise SystemExit(1)
print("all ok")
