# -*- coding: utf-8 -*-
"""336_crime_overhaul の「裏稼業の冒険者」（裏の事務所で雇う冒険者）。

    python tools/tests/test_crime_outlaws.py

  決まり … 割り当て（同じ事務所で素性・得意な仕事・年恰好を重ねない）、名前の候補の選び方、一言の後始末、効果の数と文
  一覧   … 事務所の入口、通常の一覧（名前の下に得意分野）、口利きの出る条件、詳細の画面の中身
  作る   … LLM の答えから人物の項目と控えを組む。書けなければ何も置かない。待つ間に別のセーブが開かれたら捨てる
  会話   … 始まりの1行、会話の文脈、帰ってもらう、死んだ人の片付け、仲間の話で板挟みを打ち明けない
  買取   … 盗品のウィンドウが遅れて開いた回（`405_` が品の分類を待つ間）に「閉じた」と取り違えない
  効果   … 雇い賃・盗品の買い取り額・裏の仕事の手配度と上納・追手の発生率
"""
import json
import gc
import importlib
import importlib.util
import random
import os
import shutil
import sys
import tempfile
import time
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
from instantale_modloader import (board, bonds, choices, confinement, gates, imagegen, llm, modnpc, quest_ends, rumors, state,  # noqa: E402
                                  twin_windows, ui)

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              " ({})".format(detail) if detail and not cond else ""))
    if not cond:
        failures.append(name)


STATE = tempfile.mkdtemp(prefix="crime_outlaws_test_")
OUT = tempfile.mkdtemp(prefix="crime_outlaws_out_")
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
        self.name = self.world_name = "検査の世界"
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
rules = importlib.import_module(package.__name__ + ".outlaw_rules")
outlaws = importlib.import_module(package.__name__ + ".outlaws")
naming = importlib.import_module(package.__name__ + ".naming")
traits = importlib.import_module(package.__name__ + ".outlaw_traits")
office = importlib.import_module(package.__name__ + ".office")
common = importlib.import_module(package.__name__ + ".common")
ctx = Ctx()
entry.apply(ctx)
app = make_app(ctx)
ui.find_app = lambda *a, **k: app
check("apply で例外が無い", not ctx.errors, ctx.errors)

env = next(obj for obj in gc.get_objects() if isinstance(obj, common.Env) and obj.ctx is ctx)
cfg = env.cfg

# ================================================================ 決まり
print("[決まり] 割り当て・後始末・効果")
rng = random.Random(7)
for _ in range(60):
    members = []
    for _seat in range(rules.MEMBERS_MAX):
        plan = rules.draw(rng, members)
        # 控えは JSON を通って戻る
        members.append(json.loads(json.dumps(dict(plan, traits={key: plan[key] for key in rules.TRAIT_KEYS}))))
    if any(len({str(m[key]) for m in members}) != 3 for key in ("kind", "job", "look") + rules.TRAIT_KEYS) \
            or len({"woman" in m["look"] for m in members}) != 2:
        break
else:
    members = None
check("3人ともどの割り当ても違い、全員が同じ性別にならない（控えを読み直した後でも）", members is None, members)
rows = [rules.draw(rng) for _ in range(400)]
young = {look for look, _ja, flag in naming.LOOKS if flag}
unfit = {(text, bad) for kind in rules.KINDS for text, bad in kind["rows"] if bad}
check("年恰好に合わないいきさつは引かない", unfit and not any(
    row["row"] == text and (row["look"] in young) == (bad == rules.YOUNG) for row in rows for text, bad in unfit))
tokens = [rules.look_tokens(row) for row in rows]
check("見た目の語は年恰好が先頭。禿頭に髪の色を書かず、女にひげを付けない", all(
    words[0] == row["look"] and len(words) == (5 if row["style"] == traits.BALD else 6) for words, row in zip(tokens, rows))
      and any(row["style"] == traits.BALD for row in rows)
      and not any("woman" in row["look"] and (row["face"] in traits.BEARDS or row["style"] == traits.BALD) for row in rows))
place = {"overview": "世界の概要", "area": "土地", "notes": "様子", "language": "日本語"}
prompt = rules.build_prompt(rows[0], name="トール", difficulty=20, **place)
check("プロンプトに穴が残らない", "{" not in prompt and "}" not in prompt and rows[0]["creed"] in prompt
      and "人に知られている範囲だけ" in prompt and all(rows[0][key] in prompt for key in ("stance", "former", "quirk", "approach"))
      and traits.look_words(rows[0], 1)[-1] in prompt and "90字" in prompt
      and "25語" in rules.build_prompt(rows[0], name="トール", difficulty=20, lang="en", **place)
      and "名前: トール" in prompt and "世界の概要" in prompt, prompt)
HERE = {"area": "6", "name": "今の町", "notes": "様子。"}
TOWNS = [{"area": str(n), "name": "町{}".format(n), "notes": "説明{}。".format(n)} for n in range(7, 9)]
offices = []
for _ in range(400):
    members = []
    for _seat in range(rules.MEMBERS_MAX):
        members.append(json.loads(json.dumps({"origin": rules.draw(rng, members, HERE, TOWNS)["origin"]})))
    offices.append([m["origin"] for m in members])
flat = [row for group in offices for row in group]
check("出身は3種とも出て、地元の人は1つの事務所に1人まで。同じ出身を重ねない", {row["key"] for row in flat} == set(rules.ORIGIN_WEIGHTS)
      and all(sum(row["key"] == rules.LOCAL for row in group) < 2 for group in offices)
      and all(len({row["text"] for row in group if row["key"] == rules.ROOTLESS}) == sum(row["key"] == rules.ROOTLESS for row in group)
              and (len({row["area"] for row in group if row["key"] == rules.TOWN}) == min(2, sum(row["key"] == rules.TOWN for row in group)))
              for group in offices))
check("ほかに町が無い世界でも決まる", {rules.draw_origin(rng, [], {}, [])["key"] for _ in range(60)} == {rules.LOCAL, rules.ROOTLESS})
by_key = {key: rules.build_prompt(dict(rows[0], origin=next(row for row in flat if row["key"] == key)), name="トール", difficulty=20, **place)
          for key in (rules.LOCAL, rules.TOWN, rules.ROOTLESS)}
check("人物のプロンプトの出身。地元の人には、よその出来事を書く指示を入れない", "出身: この土地の生まれ。\n" in by_key[rules.LOCAL]
      and rules.ORIGIN_RULE not in by_key[rules.LOCAL] and "{" not in "".join(by_key.values()) and "。。" not in "".join(by_key.values())
      and "）。この土地の者ではなく" in by_key[rules.TOWN]
      and all(rules.ORIGIN_RULE in by_key[key] for key in (rules.TOWN, rules.ROOTLESS)), by_key[rules.TOWN])
check("会話の文脈に出身を入れる。決めていない頃の人物には入れない", [
    "出身：" in rules.note(dict({"kind": rules.EXPERT, "job": "smuggling"}, **extra), False, "主人公", "ja")
    for extra in ({"origin": {"key": rules.TOWN, "name": "隣の村"}}, {"origin": {"key": rules.ROOTLESS, "text": rules.ROOTLESS_TEXTS[0]}}, {})]
      == [True, True, False] and "born on the road" in rules.note(
          {"kind": rules.EXPERT, "job": "smuggling", "origin": {"key": rules.ROOTLESS, "text": rules.ROOTLESS_TEXTS[0]}}, False, "", "en"))
people = {"1": {"name": "マルテ", "current_area": 6}, "2": {"name": "オスカ", "current_area": "7"},
          "3": {"name": "マルテ", "current_area": "7"}, "4": {"name": None}, "mod:y:1": {"name": "鉄靴のヨルグ", "current_area": "6"}}
check("見本は今いる土地とほかの土地に分け、MOD の人物は入れない", naming.samples(rng, people, "6") == (["マルテ"], ["オスカ"]),
      naming.samples(rng, people, "6"))
check("決まった故郷の無い人物の見本は、全員をほかの土地として扱う", naming.samples(rng, people, None)[0] == []
      and set(naming.samples(rng, people, None)[1]) == {"マルテ", "オスカ"})
crowd = {str(n): {"name": "人{}".format(n), "current_area": "6" if n < 60 else "7"} for n in range(120)}
check("見本の人数の上限", [len(found) for found in naming.samples(rng, crowd, "6")] == [naming.LOCAL_MAX, naming.OTHERS_MAX])
prompt = naming.build_prompt("老いた女", ["マルテ"], [], **place)
check("名前のプロンプトに見本と年恰好が入る", "{" not in prompt and "この土地に居る人物の名前: マルテ" in prompt
      and "ほかの土地に居る人物の名前: （記録なし）" in prompt and "老いた女" in prompt
      and "世界の概要" in prompt, prompt)
check("決まった故郷の無い人物の名前は、この土地の生まれとして聞かない", "生まれ育った" in prompt
      and "生まれ育った" not in naming.build_prompt("老いた女", [], ["マルテ"], rootless=True, **place))
check("得意な仕事の表は裏の仕事の種類と同じ鍵", set(rules.SKILLS) == set(office.underworld.KIND_BY_KEY))
tidied = [naming.tidy_name(v, 24) for v in ("相馬（そうま）", "1. トール", "「風見」", None)]
check("名前の番号と読み仮名を落とす", tidied == ["相馬", "トール", "風見", ""], tidied)
used = ["行政官ガレス", "ルカス・ヘイデン", "村長 黒田", "Constable Mara Vex", "アン"]
check("既に居る人物と姓か名が重なる候補を外す",
      [naming.is_taken(name, used) for name in ("ガレス", "ドレン・ヘイデン", "黒田 朔也", "Mara Pell", "トール", "アンジェラ")]
      == [True, True, True, True, False, False])
check("候補から重ならない名前を選ぶ", all(
    naming.pick_name(random.Random(seed), "ガレス、アン、トール\n、ミロ（みろ）", used, 24) in ("トール", "ミロ") for seed in range(20)))
check("立ち絵の残っている名前は、ほかに候補があれば選ばない", [
    {naming.pick_name(random.Random(seed), value, [], 24, has_picture=lambda name: name == "ミロ") for seed in range(20)}
    for value in ("ミロ、トール", "ミロ")] == [{"トール"}, {"ミロ"}])
check("姓か名は全部重なるなら、同じ名前でないもの", naming.pick_name(rng, "アン、ガレス", used, 24) == "ガレス")
check("使える候補が無ければ空", [naming.pick_name(rng, value, used, 24) for value in ("アン", "", None)] == ["", "", ""])
leaked = ('「properties": {"names": {"title": "Names", "type": "string"}}, "required": ["names"], "title": "ModPersonNames", '
          '"type": "object"}, "names": "アルド、ベネット、コルビン、オーウェン、ケビン"}')
check("答えに混ざった JSON の断片を名前に採らない（§3.181）",
      {naming.pick_name(random.Random(seed), leaked, [], 24) for seed in range(60)} == {"ベネット", "コルビン", "オーウェン"})
check("JSON の断片しか無ければ空", [naming.pick_name(rng, value, [], 24) for value in (
    '"names": {"title": "Names", "type": "string"}}', "{'title': 'Names', 'type': 'string'}")] == ["", ""])
check("引用符で囲んだ名前と、読み仮名の付いた名前、引用符を含む名前は採る", [naming.pick_name(rng, value, [], 24) for value in (
    '"トール"', "相馬[そうま]", "Liam O'Brien")] == ["トール", "相馬", "Liam O'Brien"])
check("一言の両端のかぎ括弧と終わりの「。」を落とす", rules.tidy_line("「任せろ。」") == "任せろ")
check("両端が別々のかぎ括弧なら残す", [rules.tidy_line(text) for text in (
    "「旦那」と呼び、口癖は「毎度」", '"Boss" is what they call you, and they say "sure"', "「あの「鴉」を抜いた」")]
      == ["「旦那」と呼び、口癖は「毎度」", '"Boss" is what they call you, and they say "sure"', "あの「鴉」を抜いた"])
told = [rules.note(dict({"kind": rules.EXPERT, "job": "smuggling"}, **extra), False, "主人公", lang)
        for extra, lang in (({"selfish": True}, "ja"), ({"selfish": True}, "en"), ({}, "ja"))]
check("会話の文脈に、犯罪を悔いていないことを入れる。前に作った人物には入れない",
      "悔いていない" in told[0] and "You do not regret" in told[1] and "悔いていない" not in told[2], told)
check("会話の文脈に人柄と癖を入れる", "よく笑う" in rules.note(
    {"kind": rules.EXPERT, "job": "smuggling", "manner": "よく笑う"}, False, "主人公", "ja"))
RUN, SYN, PRO = ({"kind": kind, "job": "smuggling", "name": kind} for kind in (rules.RUNAWAY, rules.SYNDICATE, rules.EXPERT))
check("雇い賃", [rules.hire_price(1000, m["kind"], cfg) for m in (RUN, SYN, PRO)] == [500, 1000, 2000])
check("雇い賃は 1 を下回らない", rules.hire_price(0, rules.RUNAWAY, cfg) == 1)
check("追手は訳ありが居るときだけ、何人でも1回", [rules.hunter_chance(30, m, cfg) for m in ([], [SYN], [RUN], [RUN, RUN])]
      == [30, 30, 45.0, 45.0])
check("追手の発生率は 100 で止まる", rules.hunter_chance(90, [RUN], cfg) == 100.0)
check("盗品は組織の者が居るときだけ上がり、下がることは無い",
      [rules.fence_pct(p, m, cfg) for p, m in ((70, []), (70, [SYN]), (95, [SYN]))] == [70, 85, 95])
check("得意な仕事だけ手配度が減る。玄人が勝つ",
      [rules.job_loss(20, job, m, cfg)[0] for job, m in (("smuggling", []), ("robbery", [PRO]), ("smuggling", [RUN]),
                                                         ("smuggling", [RUN, PRO]))] == [20, 20, 10, 0])
check("組織の者は利点と代償が1つずつ", [tone for _t, tone in rules.effect_lines(rules.SYNDICATE, cfg)] == ["gain", "loss"])
intro = rules.intro_line(dict(RUN, job="jailbreak"), cfg)
check("始まりの1行", intro == "訳あり（得意な仕事は脱獄）：得意な仕事で下がる手配度が半分／雇い賃が相場の半額／"
      "連れている間、追手が来やすい（1.5倍）", intro)
entry.UNDERWORLD_ENABLED = entry.HUNTER_ENABLED = False
check("切ってある機能の効果は書かない", rules.intro_line(RUN, cfg) == "訳あり（得意な仕事は密輸）：雇い賃が相場の半額",
      rules.intro_line(RUN, cfg))
entry.UNDERWORLD_ENABLED = entry.HUNTER_ENABLED = True

# ================================================================ 偽の事務所
facility = types.SimpleNamespace(id="9", facility_type=office.OFFICE_FACILITY_TYPE, owner="1", name="裏の事務所",
                                 characters=[])
guild = types.SimpleNamespace(id="3", facility_type="ギルド", owner=None, name="ギルド", characters=[])
area = types.SimpleNamespace(id="6", name="街", adventurer_npcs=[], nodes={
    "1": types.SimpleNamespace(id="1", facilities={"9": facility, "3": guild})})
app.world.areas = {"6": area}
app.world.areas.update({key: types.SimpleNamespace(name=name, nodes={}, descriptions={"overview": name + "の様子。"})
                        for key, name in (("7", "隣の村"), ("8", "洞窟"), ("9", "種類の分からない土地"))})
# 土地の種類は、実行時の土地には無く、セーブの側にだけ在る
app.save_data_dict["areas"] = {key: {"size": size} for key, size in (("6", "town"), ("7", "village"), ("8", "dungeon"))}
app.player.current_area = area
app.player.location = facility
said, sent = [], []
ui.party_member_ids = lambda a: list(a.party)
env.screen.say = lambda a, line: said.append(line)
env.screen.when_idle = lambda a, then, **kw: then()
env.screen.busy_on = env.screen.busy_off = lambda a, **kw: None
env.screen.run_phase = lambda a, _text, work, **kw: work(a)
env.area_difficulty = lambda a: 20
made = {"n": 0}


def fake_create(a, owner, fields, area_id, facility_id, **kw):
    made["n"] += 1
    made.update(owner=owner, fields=fields, kw=kw)
    npc_id = "mod:x:{}".format(made["n"])
    a.world.characters[npc_id] = types.SimpleNamespace(
        name=fields["name"], config=dict(kw["config"]), location=facility, experience_level=fields["experience_level"],
        profile=fields["profile"], image_src={}, is_dead=False)
    return npc_id


def fake_unregister(owner, npc_id, app=None, write=None):
    sent.append(npc_id)
    app.world.characters.pop(npc_id, None)


settled = []


def fake_settle(a, npc_id, area_id, facility_id, **kw):
    settled.append(npc_id)
    a.world.characters[npc_id].location = facility
    return True


saved = (modnpc.create, modnpc.unregister, modnpc.settle, modnpc.snapshot_all, llm.ask, llm.create_structure)
modnpc.create, modnpc.unregister, modnpc.settle = fake_create, fake_unregister, fake_settle
modnpc.snapshot_all = lambda a, write=None: None
answer = {"profile": "経歴。", "secret": "秘密。", "personality": "気さく。", "speech_style": "俺。", "pitch": "「任せろ」",
          "creed": "約束は守る。", "manner": "よく笑う。", "look_description": "細身。"}
names = iter(("甲", "乙", "丙", "丁"))
llm.create_structure = lambda _ctx, name, *a, **k: name
prompts_sent = []


def fake_ask(_ctx, _manager, message, *a, structure=None, **k):
    prompts_sent.append(message[0]["content"])
    return {"names": "誰か、" + next(names)} if structure == "ModPersonNames" else dict(answer)


llm.ask = fake_ask
app.save_data_dict["npcs"] = {"1": {"name": "誰か", "current_area": "6"}, "mod:y:1": {"name": "鉄靴のヨルグ"}}
board_button = {"text": office.OFFICIAL_BOARD_LABEL + "（※未実装）", "spec": Spec(office.NOT_IMPLEMENTED_SPEC)}
leave = {"text": "出る", "spec": Spec("MovePhaseManager", ["1", "2", "3"])}


def at_office():
    choices.close_screen(app)
    app.player.location = facility
    app.buttons = [board_button, leave]
    app.refresh_choice_buttons()


def book():
    worlds = common._store()["worlds"]
    with worlds.lock:
        return worlds.load(worlds.playthrough(app)).setdefault("outlaws", {})


try:
    print("[一覧] 入口と通常の一覧")
    at_office()
    check("事務所の「出る」の前に入口", texts(app)[-2:] == [outlaws.ENTRY_LABEL, "出る"], texts(app))
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    check("誰も居なければ口利きとやめる", texts(app) == [outlaws.SEARCH_LABEL, office.BACK_LABEL], texts(app))
    for _ in range(3):
        app.press(index_of(app, outlaws.SEARCH_LABEL))
        FakeClock.tick()
    check("3人そろうと口利きは出ない", len(texts(app)) == 4 and texts(app)[-1] == office.BACK_LABEL
          and outlaws.SEARCH_LABEL not in texts(app), texts(app))
    where = {rules.LOCAL: ("舞台となる土地: 街\n", "この土地に居る人物の名前: 誰か\n"),
             rules.TOWN: ("舞台となる土地: 隣の村\n", "ほかの土地に居る人物の名前: 誰か\n"),
             rules.ROOTLESS: ("舞台となる土地: 街\n", "ほかの土地に居る人物の名前: 誰か\n")}
    check("名前は生まれた土地の人名に合わせ、人物は今いる土地で作る。洞窟は出身にならない", all(
        all(text in asked for text in where[m["origin"]["key"]]) and "舞台となる土地: 街\n" in made_of and "洞窟" not in made_of and "種類の分からない" not in made_of
        and "notes" not in m["origin"] for m, asked, made_of in zip(book().values(), prompts_sent[::2], prompts_sent[1::2])),
          [m["origin"] for m in book().values()])
    check("名前の見本はゲームが作った人物だけ。既に居る人の名前は選ばない",
          not any("鉄靴のヨルグ" in text for text in prompts_sent) and "名前: 甲\n" in prompts_sent[1]
          and [m["name"] for m in book().values()] == ["甲", "乙", "丙"], prompts_sent[:1])
    check("名前の下に得意分野だけを足す", texts(app)[0].startswith("甲 Lv") and texts(app)[0].split("\n")[1]
          == "得意分野:" + rules.job_name(book()["mod:x:1"]["job"]), texts(app))
    check("ギルドの名簿に載せずに作る", made["kw"]["enrolled"] is False and made["fields"]["job"] == "adventure", made)
    check("控えに持つもの", book()["mod:x:1"]["pitch"] == "任せろ" and book()["mod:x:1"]["office"] == "9"
          and book()["mod:x:1"]["manner"] == "よく笑う" and set(book()["mod:x:1"]["traits"]) == set(rules.TRAIT_KEYS)
          and len({m["kind"] for m in book().values()}) == 3, book())
    check("見た目の語は割り当てから作る", made["fields"]["look"][0] == made["fields"]["category"]
          and len(made["fields"]["look"]) in (5, 6), made)
    check("呼んだときの文", said[-1] == "丙が事務所に現れた。\n「任せろ」", said)
    app.save_game()
    check("一覧で保存すると、セーブには事務所の選択肢が残る", app.written[-1][-1] == "出る"
          and outlaws.ENTRY_LABEL not in app.written[-1], app.written[-1])
    app.press(index_of(app, office.BACK_LABEL))
    FakeClock.tick()
    check("「やめる」で事務所へ", outlaws.ENTRY_LABEL in texts(app), texts(app))
    env.fence["broker"] = "1"
    app.is_popup_window_opened = True
    app.refresh_choice_buttons()
    check("盗品の窓の間は入口を出さない", outlaws.ENTRY_LABEL not in texts(app), texts(app))
    env.fence["broker"], app.is_popup_window_opened = None, False
    entry.OUTLAW_ENABLED = False
    at_office()
    check("切ると入口が出ない", outlaws.ENTRY_LABEL not in texts(app), texts(app))
    entry.OUTLAW_ENABLED = True

    print("[作る] 書けなかったとき")
    book().pop("mod:x:3")
    app.world.characters.pop("mod:x:3")
    llm.ask = lambda *a, **k: None
    at_office()
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    app.press(index_of(app, outlaws.SEARCH_LABEL))
    FakeClock.tick()
    check("答えが無ければ誰も増えず、理由の文が出る", len(book()) == 2 and said[-1] == outlaws.NOBODY_TEXT, said[-1])

    print("[作る] 待つ間に別のセーブが開かれたとき")
    hero = app.save_data_dict["player_data"]
    released, shots = [], []
    saved_off, saved_shot = env.screen.busy_off, modnpc.snapshot_all
    env.screen.busy_off = lambda a, restore=True: released.append(restore)
    modnpc.snapshot_all = lambda a, write=None: shots.append(hero["name"])

    def call_with(asking, detail=None):
        """口利きを1回頼む。戻り値は (作った人数, 出た文, 待機表示の解き方, 控えを写した回)。"""
        choices.close_screen(app)
        at_office()
        app.press(index_of(app, outlaws.ENTRY_LABEL))
        FakeClock.tick()
        llm.ask = asking
        if detail is not None:
            app.generate_npc_detail = detail
        count = made["n"]
        del said[:], released[:], shots[:]
        app.press(index_of(app, outlaws.SEARCH_LABEL))
        FakeClock.tick()
        hero["name"] = "主人公"
        app.__dict__.pop("generate_npc_detail", None)
        return made["n"] - count, list(said), list(released), list(shots)

    def switched_ask(_ctx, _manager, _message, *a, structure=None, **k):
        if structure == "ModPersonNames":
            return {"names": "戊"}
        hero["name"] = "別の主人公"
        return dict(answer)
    made_now, lines, off, _shots = call_with(switched_ask)
    check("項目を書かせる間に別のセーブが開かれたら、誰も作らず文も出さない",
          made_now == 0 and len(lines) == 1 and len(book()) == 2, (made_now, lines))
    check("待機表示は解き、開いた先の選択肢を塗り直す", off == [True], off)
    hero["name"] = "別の主人公"
    check("開いた先の控えには何も足さない", book() == {}, book())
    hero["name"] = "主人公"

    def plain_ask(_ctx, _manager, _message, *a, structure=None, **k):
        return {"names": "戊"} if structure == "ModPersonNames" else dict(answer)

    def switched_detail(_character):
        hero["name"] = "別の主人公"
    made_now, lines, off, taken = call_with(plain_ask, switched_detail)
    fifth = "mod:x:{}".format(made["n"])
    check("詳細生成の間に開かれたら、文を出さず、開いた先の人物を控えに写さない",
          made_now == 1 and len(lines) == 1 and off == [True] and taken == [], (made_now, lines, off, taken))
    check("作った人は前のセーブの控えに残る", book().get(fifth, {}).get("name") == "戊", book())
    book().pop(fifth, None)
    app.world.characters.pop(fifth, None)
    env.screen.busy_off, modnpc.snapshot_all, llm.ask = saved_off, saved_shot, fake_ask
    choices.close_screen(app)

    print("[買取] ウィンドウが遅れて開く")
    hud = types.SimpleNamespace(visible_twin_inventory_data={"TorF": False})
    saved_fence = (ui.find_hud, ui.facility_owner)
    ui.find_hud = lambda a=None: hud
    broker = app.world.characters["1"]
    broker.inventory = {"元": types.SimpleNamespace(name="帳簿")}
    ui.facility_owner = lambda a, f: ("1", broker)
    app.function_correspond_to_input = Spec("FreeAction")
    app.set_buttons_to_normal = at_office
    app.normalize_shop_inventory_prices = lambda *a: None
    app.player.inventory = {"壺": types.SimpleNamespace(name="壺")}
    env.stolen_entry = lambda a, item: {"name": item.name}
    held = []
    # `405_` と同じく、ゲームの関数はすぐ戻り、画面は後で見える
    app.toggle_twin_inventory_window = lambda *a: held.append(a)
    env.screen.start_phase = lambda a, phase, text: phase.execute(text) or True
    env.screen.schedule = lambda fn, *a, **k: fn()

    def show():
        hud.visible_twin_inventory_data = {"TorF": True}
        call = gates.Call(twin_windows.SHOWN, hud, (), {}, app=app, situation="shop", label_text=held[-1][2])
        twin_windows.GATES[twin_windows.SHOWN].run(call, lambda: None)

    at_office()
    app.press(index_of(app, "盗品を売る"))
    app.refresh_choice_buttons()
    check("画面が見えるまでは「閉じた」とみなさない", len(held) == 1 and env.fence["broker"] == "1" and env.fence["opening"], env.fence)
    show()
    check("見えたら開いたと扱い、入力欄を値切りへ向ける", not env.fence["opening"]
          and app.function_correspond_to_input.cls_name == "ShoppingNegotiateManager", env.fence)
    broker.inventory["売"] = types.SimpleNamespace(name="壺")
    app.refresh_choice_buttons()
    check("開いている間は片付けない", "売" in broker.inventory)
    hud.visible_twin_inventory_data = {"TorF": False}
    app.refresh_choice_buttons()
    check("閉じたら、売った品だけを主の持ち物から外す", list(broker.inventory) == ["元"] and not env.fence["broker"]
          and app.function_correspond_to_input.cls_name == "FreeAction", (list(broker.inventory), env.fence))
    at_office()
    app.press(index_of(app, "盗品を売る"))
    app.player.location = guild
    app.refresh_choice_buttons()
    check("開かないまま事務所を離れたら、開く途中の印を下ろす", not env.fence["broker"] and not env.fence["opening"], env.fence)
    hud.visible_twin_inventory_data = {"TorF": False}
    app.player.inventory = {}
    ui.find_hud, ui.facility_owner = saved_fence

    print("[詳細の画面] 中身と、開けないとき")
    window = types.ModuleType(package.__name__ + ".outlaw_window")
    opened = []
    window.open_window = lambda a, model, **kw: opened.append((model, kw)) or types.SimpleNamespace(dismiss=lambda: None)
    sys.modules[window.__name__] = window
    package_window = getattr(package, "outlaw_window", None)
    package.outlaw_window = window

    def reopen(a):
        app.press(index_of(a, outlaws.ENTRY_LABEL))
        FakeClock.tick()
        return opened[-1][0]
    entry.OUTLAW_VIEW = "window"
    app.party = ["player", "mod:x:2"]
    at_office()
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    model = opened[-1][0] if opened else {}
    check("詳細の画面を開く。雇っている人も数え、同行中と分かる", model.get("count") == 2
          and [c["hired"] for c in model["cards"]] == [False, True] and model["broker"] == "誰か", model)
    check("人柄の一文を出し、無い頃に作った人には性格の文を出す", model["cards"][0]["manner"] == "よく笑う", model)
    kept_manner = book()["mod:x:1"].pop("manner")
    app.world.characters["mod:x:1"].personality = "気さく。よく喋る。"
    old_card = next(card for card in reopen(app)["cards"] if card["id"] == "mod:x:1")
    check("性格の文に替わる", old_card["manner"] == "気さく。よく喋る", old_card)
    book()["mod:x:1"]["manner"] = kept_manner
    check("一覧には切り替えない", outlaws.ENTRY_LABEL in texts(app), texts(app))
    opened[-1][1]["on_dismiss_person"]("mod:x:2")
    check("雇っている人には帰ってもらえない", sent == [] and "mod:x:2" in book(), sent)

    # 待機表示は選択肢を「...」に塗る。詳細の画面は後ろの選択肢を組み直さないので、開き直す前に塗り直す。
    order = []
    saved_repaint, choices.repaint = choices.repaint, lambda a: order.append("repaint")
    saved_open, window.open_window = window.open_window, lambda a, model, **kw: order.append("window")
    llm.ask = lambda *a, **k: None
    opened[-1][1]["on_search"]()
    FakeClock.tick()
    check("口利きの後は、選択肢を塗り直してから詳細の画面を開き直す", order == ["repaint", "window"], order)
    choices.repaint, window.open_window, llm.ask = saved_repaint, saved_open, fake_ask

    faces, drew = [], []
    saved_draw = (imagegen.creature_module, imagegen.draw_portrait, env.screen.schedule, imagegen.saves.worlds_dir)
    worlds_dir = tempfile.mkdtemp(prefix="crime_outlaws_worlds_")
    imagegen.saves.worlds_dir = lambda *a: worlds_dir
    imagegen.creature_module = lambda *a: object()
    env.screen.schedule = lambda fn, *a, **k: fn()

    def fake_draw(world, name, category, words):
        drew.append((world, name, category, words))
        return {"face": name + ".png", "fullbody": "x"} if name == "甲" else None
    imagegen.draw_portrait = fake_draw
    window.open_window = lambda a, model, **kw: opened.append((model, kw)) or types.SimpleNamespace(
        dismiss=lambda: None, set_face=lambda npc_id, path: faces.append((npc_id, path)))
    for person in app.world.characters.values():
        person.category, person.look = "old man", ["old man", "scar"]
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    deadline = time.monotonic() + 5
    while len(faces) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    check("顔の無い人の立ち絵を裏で1枚ずつ描き、開いている画面に入れる",
          [row[1:] for row in drew] == [(n, "old man", ["old man", "scar"]) for n in ("甲", "乙")]
          and faces == [("mod:x:1", "甲.png"), ("mod:x:2", None)], (drew, faces))
    check("描いている間と分かるようにする", all(card["drawing"] for card in opened[-1][0]["cards"]), opened[-1][0])

    def failing_draw(world, name, category, words):
        if name == "甲":
            raise RuntimeError("no portrait")
        return {"face": name + ".png", "fullbody": "x"}
    imagegen.draw_portrait = failing_draw
    del faces[:]
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    deadline = time.monotonic() + 5
    while len(faces) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    check("1人の立ち絵で例外が出ても、残りの人を描く", faces == [("mod:x:1", None), ("mod:x:2", "乙.png")]
          and len(ctx.errors) == 1, (faces, ctx.errors))
    ctx.errors.clear()
    imagegen.draw_portrait = fake_draw

    spec = importlib.util.spec_from_file_location(package.__name__ + ".real_window", os.path.join(MOD_DIR, "outlaw_window.py"))
    real_window = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real_window)
    try:
        real_window._Board.set_face(types.SimpleNamespace(faces={}, kit=None), "mod:x:9", "x.png")
        missing = None
    except Exception as exc:
        missing = repr(exc)
    check("カードの無い人の絵が届いても落ちない", missing is None, missing)

    def broken(*a, **k):
        raise RuntimeError("no kivy")
    window.open_window = broken
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    check("開けなければ通常の一覧に落とす", texts(app)[0].startswith("甲 Lv") and len(ctx.errors) == 1, ctx.errors)
    ctx.errors.clear()
    check("雇っている人は一覧に並ばない", not any(text.startswith("乙") for text in texts(app)), texts(app))
    entry.OUTLAW_VIEW = "mystery"
    at_office()
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    check("知らない値は通常の一覧にして記録に残す", texts(app)[0].startswith("甲 Lv")
          and any("unknown OUTLAW_VIEW" in str(line) for line in ctx.lines), texts(app))
    entry.OUTLAW_VIEW = "list"

    print("[会話] 始まりの1行・文脈・ギルドの一覧・別れた後")
    layer = next(row for row in modnpc.layers_for("mod:x:1") if row["owner"].endswith(":outlaws"))
    start = layer["on"]["conversation_start"]
    del said[:]
    start({"app": app, "npc_id": "mod:x:1"})
    start({"app": app, "npc_id": "mod:x:2"})
    start({"app": app, "npc_id": "1"})
    check("待っている人との会話でだけ1行出す", len(said) == 1 and "得意な仕事は" in said[0], said)
    text = layer["notes"]({"app": app, "npc_id": "mod:x:2", "lang": "ja"})
    check("雇われていることが会話の文脈に入る", "雇われて同行している" in text and "秘密。" in text, text)
    check("ほかの人物には足さない", layer["notes"]({"app": app, "npc_id": "1", "lang": "ja"}) is None)
    app.party = ["player"]
    app.world.characters["mod:x:2"].location = guild
    guild_list = [{"text": n, "spec": Spec("ConversationStartManager", [i])} for n, i in (("甲", "mod:x:1"), ("乙", "mod:x:2"), ("誰か", "1"))]
    listing, choices.listing = choices.listing, lambda: choices.LISTING_ADVENTURER
    try:
        app.player.location = guild
        app.buttons = list(guild_list)
        app.refresh_choice_buttons()
        check("ギルドの一覧には、そこに居る人だけが残る", texts(app) == ["乙", "誰か"], texts(app))
    finally:
        choices.listing = listing
    at_office()
    app.press(index_of(app, outlaws.ENTRY_LABEL))
    FakeClock.tick()
    check("事務所の一覧を開くと、別れた人が戻っている", settled == ["mod:x:2"] and any(x.startswith("乙") for x in texts(app)),
          (settled, texts(app)))

    print("[会話] 帰ってもらう")
    choices.close_screen(app)
    end = {"text": "会話を終える", "spec": Spec("ConversationEndManager", ["mod:x:1"])}
    app.in_conversation = "mod:x:1"
    app.buttons = [end]
    app.refresh_choice_buttons()
    check("会話に「帰ってもらう」", texts(app) == [outlaws.DISMISS_LABEL, "会話を終える"], texts(app))
    app.press(0)
    FakeClock.tick()
    check("確かめる", texts(app) == [outlaws.DISMISS_YES, outlaws.DISMISS_NO], texts(app))
    app.press(1)
    FakeClock.tick()
    check("やめておくで会話に戻る", texts(app)[-1] == "会話を終える" and sent == [], texts(app))
    app.press(0)
    FakeClock.tick()

    def end_conversation(a, _end, follow, **kw):
        a.in_conversation = False
        a.buttons = [board_button, leave]
        follow(a)
    env.screen.end_conversation = end_conversation
    pictures = os.path.join(worlds_dir, state.world_key(app), "characters", "甲")
    os.makedirs(pictures)
    other = os.path.join(worlds_dir, state.world_key(app), "characters", "乙")
    os.makedirs(other)
    app.press(0)
    FakeClock.tick()
    check("帰った人の立ち絵のフォルダだけを消す", not os.path.exists(pictures) and os.path.isdir(other))
    check("世界と控えから外し、一覧へ戻る", sent == ["mod:x:1"] and list(book()) == ["mod:x:2"]
          and texts(app)[0].startswith("乙 Lv") and outlaws.SEARCH_LABEL in texts(app), (sent, texts(app)))

    print("[会話] 死んだ人の片付け")

    def reopen():
        choices.close_screen(app)
        at_office()
        app.press(index_of(app, outlaws.ENTRY_LABEL))
        FakeClock.tick()
    ghost = "mod:x:90"
    app.world.characters[ghost] = types.SimpleNamespace(
        name="己", config={"is_dead": True}, location=facility, experience_level=10, profile="", image_src={}, is_dead=True)
    book()[ghost] = dict(book()["mod:x:2"], name="己")
    grave = os.path.join(worlds_dir, state.world_key(app), "characters", "己")
    os.makedirs(grave)
    del sent[:]
    app.party = ["player", ghost]
    reopen()
    check("まだパーティに居る間は外さない（席は空く）", sent == [] and ghost in book() and os.path.isdir(grave)
          and not any(text.startswith("己") for text in texts(app)), (sent, texts(app)))
    app.party = ["player"]
    reopen()
    check("パーティから外れたら、世界と控えから外し、立ち絵も消す",
          sent == [ghost] and list(book()) == ["mod:x:2"] and not os.path.exists(grave) and os.path.isdir(other), (sent, book()))

    print("[会話] 仲間が話したいこと")
    waiting = next(fn for fn in gc.get_objects() if isinstance(fn, types.FunctionType)
                   and fn.__qualname__ == "install.<locals>.waiting" and fn.__module__ == package.__name__ + ".conscience")
    saved_bonds = (bonds.party, bonds.topics, bonds.unspoken)
    bonds.party = lambda a: ["mod:x:2", "1"]
    bonds.topics = lambda a, npc_id: [{"key": "faction:f1", "scene": lambda lang: ""}]
    bonds.unspoken = lambda a, npc_id, days=0: None
    try:
        rows = waiting(app)
        check("板挟みを打ち明けるのは、裏稼業の冒険者でない仲間だけ", [row["npc"] for row in rows] == ["1"], rows)
        bonds.topics = lambda a, npc_id: []
        bonds.unspoken = lambda a, npc_id, days=0: {"stage": 2, "rows": [{"id": "c1"}]} if npc_id == "mod:x:2" else None
        rows = waiting(app)
        check("仕事の感想は今までどおり話す", [row["npc"] for row in rows] == ["mod:x:2"], rows)
    finally:
        bonds.party, bonds.topics, bonds.unspoken = saved_bonds

    print("[効果] 雇い賃・裏の仕事")
    book()["mod:x:2"].update(kind=rules.RUNAWAY, job="smuggling", name="乙")
    price = ctx.hook("scripts.functions:get_npc_employ_price")
    app.in_conversation = "mod:x:2"
    check("話している間だけ雇い賃に割合を掛ける", price(lambda level: 1000, 5) == 500, price(lambda level: 1000, 5))
    app.in_conversation = "1"
    check("ほかの人物の雇い賃は変えない", price(lambda level: 1000, 5) == 1000)
    app.in_conversation = False
    record = {"lawfulness": 10}
    ui.quest_of = lambda a, qid: a.world.quests.get(str(qid))
    ui.area_record = lambda character, area_id: record
    env.quest_reward = lambda difficulty: 2000

    def finish(kind, job="smuggling", coverup=False):
        """密輸の仕事（5倍・手配度 -10）を、その素性の1人を連れて片付ける。帰還の中でパーティは解散する。"""
        record["lawfulness"], app.player.gold, app.party = 10, 0, ["player", "mod:x:2"]
        book()["mod:x:2"].update(kind=kind, job=job)
        worlds = common._store()["worlds"]
        with worlds.lock:
            worlds.load(worlds.playthrough(app))["underworld"] = {
                "101": {"kind": "smuggling", "area": "6", "mult": 5.0, "loss": 10, "client": "1", "coverup": coverup}}
        app.world.quests = {"101": types.SimpleNamespace(id="101", quest_title="仕事", difficulty=20,
                                                         config={"status": "incomplete"})}
        note = board.notes(app, "101")
        end = next(row for owner, row in quest_ends.GATE.entries() if owner.endswith(":underworld"))
        call = types.SimpleNamespace(app=app, quest_id="101", memo=None)
        call.memo = end["before"](call)
        app.party = ["player"]
        text = "2000ゴールドの報酬を受け取った。"
        for handler in env.text_filters:
            text, _drop = handler(text)
        app.player.gold += 2000
        del said[:]
        end["after"](call)
        return note, app.player.gold, record["lawfulness"]

    note, gold, law = finish(rules.RUNAWAY)
    check("訳あり: 得意な仕事で下がる手配度が半分", (gold, law) == (10000, 5) and note["rows"] == [("手配度", "-5", "loss")],
          (note, gold, law))
    note, gold, law = finish(rules.EXPERT)
    check("玄人: 得意な仕事では手配されず、証拠隠滅の選択肢も出ない", (gold, law) == (10000, 10)
          and note["rows"] == [("手配度", "±0", "gain")] and note["options"] == [], (note, gold, law))
    check("玄人: 手配されなかった理由を本文に出す", any("乙の手際で" in line for line in said), said)
    note, gold, law = finish(rules.EXPERT, "robbery")
    check("玄人でも、得意でない仕事では元のまま", (gold, law) == (10000, 0), (gold, law))
    note, gold, law = finish(rules.SYNDICATE, "robbery")
    check("組織の者: 掛けた後の報酬から1割を納める", (gold, law) == (9000, 0)
          and ("組織への上納", "-10%", "loss") in note["rows"], (note, gold, law))
    check("組織の者: 納めた額を本文に出す", "報酬のうち1,000ゴールドが、乙の組織へ渡った。" in said, said)
    told = []
    rumors.listen("test", ctx, lambda a, r: told.append(r) or True, lambda a, r: [("教会の評価", "-5", "loss")])
    saved_rng, entry._RNG = entry._RNG, types.SimpleNamespace(random=lambda: 0.3)
    for kind in (rules.RUNAWAY, rules.SYNDICATE, rules.EXPERT):
        note, gold, law = finish(kind, "robbery", coverup=True)
        check("{}: 得意でない仕事でも、証拠隠滅の噂の確率が半分".format(kind),
              note["options"][0]["note"] == "手配されないが、25%で噂になる" and told == [] and law == 10, (note, told, law))
    entry.OUTLAW_ENABLED = False
    note, gold, law = finish(rules.EXPERT, coverup=True)
    check("連れていない（効果を切った）と元の確率で流れる",
          note["options"][0]["note"] == "手配されないが、50%で噂になる" and len(told) == 1, (note, told))
    entry._RNG = saved_rng
    rumors.reset()
    note, gold, law = finish(rules.EXPERT)
    check("切ると、雇っている人の効果も止まる", (gold, law) == (10000, 0), (gold, law))
    entry.OUTLAW_ENABLED = True
finally:
    modnpc.create, modnpc.unregister, modnpc.settle, modnpc.snapshot_all, llm.ask, llm.create_structure = saved
    imagegen.creature_module, imagegen.draw_portrait, env.screen.schedule, imagegen.saves.worlds_dir = saved_draw
    shutil.rmtree(worlds_dir, ignore_errors=True)
check("例外が無い", not ctx.errors, ctx.errors)

choices.reset()
confinement.reset()
shutil.rmtree(STATE, ignore_errors=True)
shutil.rmtree(OUT, ignore_errors=True)
print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
