# -*- coding: utf-8 -*-
"""359_side_stories（5章つづきのサイドストーリー。開発中）をゲーム抜きで通す。

    python tools/tests/test_side_stories.py

  規則   … 街をめぐる順／題材の抽選／筋のプロンプト／答えの読み方／難易度／所持品の空き
  控え   … 始める・章を終える・やめる／古いセーブを開いたときの巻き戻し／依頼の行方の反映
  流れ   … 作る → 表紙 → 始める → 章の街の掲示板で依頼ができる → 片付ける → 5章 → 旅の証を受け取る
           ／作れない場面／しくじり／作っている間に別のセーブを開く／ロード／やめる
  画面   … 本編と物語の中身（先の章を出さない・達成した章の結末）
"""
import copy
import functools
import importlib.util
import json
import os
import random
import shutil
import sys
import threading

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_side_stories")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import (board, choices, equipment, hudicons, i18n, items, llm, loads, quest_bands, quest_claims, quest_ends,  # noqa: E402
                                  quest_generation, state as loader_state, ui)

MOD_DIR, MOD = find_mod("_side_stories")
MOD_NAME = "side_stories_mod"
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rules = load(MOD_NAME + "_rules", os.path.join(MOD_DIR, "rules.py"))
LENGTHS = rules.LENGTHS["ja"]
TOWNS = [("0", "東の町"), ("1", "西の町"), ("2", "南の町"), ("3", "北の町"), ("4", "谷の町")]


def answer_of(**changes):
    out = {name: name + "の文" for name in rules.HEAD + rules.TAIL}
    for index in range(rules.CHAPTERS):
        out["chapter{}".format(index + 1)] = {
            name: "{}章の{}".format(index + 1, name) if name != "quest_title" else "第{}章: 題{}".format(index + 1, index + 1)
            for name in rules.CHAPTER}
    out.update(changes)
    return out


GIFTS = {kind: {name: kind + name for name in rules.GIFT_FIELDS} for kind in rules.GIFTS}

# ================================================================ 規則
print("[規則] 筋を作る")
rng = random.Random(1)
ring = {"0": ["1", "4"], "1": ["0", "2"], "2": ["1", "3"], "3": ["2", "4"], "4": ["3", "0"]}
for _ in range(20):
    path = rules.route(ring, "0", rng)
    if not (path[0] == "0" and len(set(path)) == 5 and all(b in ring[a] for a, b in zip(path, path[1:]))):
        break
else:
    path = None
check("今いる街から、つながった街を1つずつめぐる", path is None, path)
star = {"0": ["1", "2", "3", "4"], "1": ["0"], "2": ["0"], "3": ["0"], "4": ["0"]}
check("行き止まりでも、まだ通っていない街へ続ける", all(len(set(rules.route(star, "1", rng))) == 5 for _ in range(20)))
check("街が足りなくても5章になる", len(rules.route({"0": ["1"], "1": ["0"]}, "0", rng)) == 5
      and rules.route({"0": []}, "0", rng) == ["0"] * 5 and rules.route({"0": ["9"]}, "0", rng) == ["0"] * 5)
used = []
for _ in range(12):
    used.append(rules.pick_theme(rng, rules.WORLD, used))
check("題材は一巡するまで同じものが出ない", len(set(used[:6])) == len(set(used[6:])) == 6, used)
hero = {"name": "{主人公}", "profile": "元は{騎士}", "personality": "静か"}
towns = [(name, name + "の紹介") for _id, name in TOWNS]
for kind in rules.THEMES:
    for theme in rules.THEMES[kind]:
        text = rules.story_prompt(rng, kind, theme, "", LENGTHS, "ja", hero, "霧の世界", towns)
        rest = text.replace(hero["name"], "").replace(hero["profile"], "")
        if "{" in rest or "}" in rest or not all(name in text for _id, name in TOWNS) or len(rules.THEMES[kind][theme][4]) != 5:
            check("題材 {} のプロンプトに埋め残しが無い".format(theme), False, rest)
seen = set()
for seed in range(60):
    drawn = rules.draw(random.Random(seed), rules.SELF)
    seen.update(one for one in rules.THINGS + rules.EVENTS + rules.POSTS + rules.FOES if one in drawn)
    check("敵の型は1〜4章で重ならず、5章は黒幕", sum(one in drawn for one in rules.FOES) == 4 and "chapter5 の foe は、黒幕自身" in drawn) \
        if seed == 0 else None
check("抽選の語はどれも出る", seen == set(rules.THINGS + rules.EVENTS + rules.POSTS + rules.FOES))
text = rules.story_prompt(rng, rules.SELF, "kin", "", LENGTHS, "ja", hero, "霧の世界", towns)
check("自分の物語は、物・出来事・立場・敵の型を抽選して最後に足す", "今回の物語の決まり" in text
      and "- answer は、{}の経歴".format(hero["name"]) in text and "villain の今の立場は" in text and "- chapter4 の foe は" in text)
text = rules.story_prompt(rng, rules.WORLD, "war", "", LENGTHS, "ja", hero, "霧の世界", towns)
check("世界の物語は、物と敵の型だけ", "- key は、" in text and "- chapter1 の foe は" in text
      and "経歴に書かれていない" not in text and "今の立場" not in text)
check("題材を書いた物語には、抽選を足さない", all("今回の物語の決まり" not in rules.story_prompt(
    rng, kind, "", "竜を倒す", LENGTHS, "ja", hero, "霧の世界", towns) for kind in rules.THEMES))
text = rules.story_prompt(rng, rules.SELF, "", "{妹}を探す", LENGTHS, "ja", hero, "霧の世界", towns)
check("書いた題材が、波括弧ごとそのまま入る", "題材: {妹}を探す\n" in text and "性格: 静か" in text, text)
text = rules.story_prompt(rng, rules.WORLD, "war", "", rules.LENGTHS["en"], "en", hero, "霧の世界", towns[:1] * 5)
check("世界の物語には性格を渡さない・同じ街の紹介は1回", "性格" not in text and text.count("東の町の紹介") == 1, text)

print("[規則] 答えの読み方")
story = rules.read_story(answer_of(), TOWNS, LENGTHS)
check("5章を読み、街は経路のもの、題の頭の章の番号は外す", [one["town"] for one in story["chapters"]] == [t[1] for t in TOWNS]
      and [one["quest_title"] for one in story["chapters"]] == ["題1", "題2", "題3", "題4", "題5"], story)
check("数字で始まるだけの題は削らない", rules.NUMBERED.sub("", "三つ子の塔") == "三つ子の塔"
      and rules.NUMBERED.sub("", "Chapter 2: The Mill") == "The Mill")
bad = [None, "文", {}, answer_of(answer=" "), answer_of(chapter3=None), answer_of(chapter3=dict(answer_of()["chapter3"], found=3))]
check("欠けた・空・型違いの答えは使わない", all(rules.read_story(one, TOWNS, LENGTHS) is None for one in bad))
check("暴走した長さは切る", len(rules.read_story(answer_of(ending="あ" * 9000), TOWNS, LENGTHS)["ending"]) <= 401)
check("旅の証は3品そろって使う", rules.read_gifts(GIFTS, (60, 80))["armor"]["name"] == "armorname"
      and rules.read_gifts(dict(GIFTS, armor={}), (60, 80)) is None and rules.read_gifts(None, (60, 80)) is None)

print("[規則] 数")
check("難易度は Lv から1段ずつ上がり、1と上限に収まる", [rules.difficulty(20, i, 100) for i in range(5)] == [19, 20, 21, 22, 23]
      and rules.difficulty(1, 0, 100) == 1 and rules.difficulty(99, 4, 100) == 100)
check("武器の種類を読む", rules.weapon_sub("large_weapon") == "large" and rules.weapon_sub("shield") is None
      and rules.weapon_sub(None) is None)
check("所持品の空きは上の段から", rules.free_spot([], (1, 1)) == (0, 5) and rules.free_spot([((0, 5), (1, 1))], (1, 1)) == (1, 5))
check("大きい品は入る所へ", rules.free_spot([((0, 0), (4, 5))], (2, 2)) is None
      and rules.free_spot([((0, 2), (4, 4))], (4, 2)) == (0, 0))
check("位置の無い品が入る分も空けておく", rules.free_spot([((0, 0), (4, 5)), (None, (3, 1))], (1, 1)) == (3, 5)
      and rules.free_spot([((0, 0), (4, 5)), (None, (4, 1))], (1, 1)) is None)

# ================================================================ 控え
print("[控え] 進める・戻す")


def begun(day=100):
    bucket = rules.new_bucket()
    bucket["draft"] = dict(rules.read_story(answer_of(), TOWNS, LENGTHS), theme="kin", kind=rules.SELF, wish="")
    return bucket, rules.start(bucket, day)


bucket, story = begun()
check("始めると番号が付き、用意は空になり、題材を覚える", story["id"] == "1" and bucket["draft"] is None and bucket["themes"] == ["kin"]
      and rules.active(bucket) is story and rules.current(story) == 0)
bucket["draft"] = copy.deepcopy(story)
check("進行中の物語があれば、次は始められない", rules.start(bucket, 101) is None)
bucket["draft"] = None
for index in range(5):
    story["chapters"][index].update(quest=str(50 + index), made=101 + index * 10, request="依頼文")
    rules.finish(story, index, 105 + index * 10, "結末", "相手", "洞窟")
story.update(gifts=[{}] * 3, taken=1, taken_day=150)
check("5章を終えると物語も終わる", story["status"] == rules.DONE and story["ended"] == 145 and rules.active(bucket) is None)
check("書いて読み直しても同じ", rules.normalize(json.loads(json.dumps(bucket))) == (bucket, False))
check("壊れた控えは空から", rules.normalize([1]) == (rules.new_bucket(), True)
      and rules.normalize({"stories": [3, {"chapters": []}], "draft": 1, "themes": [4]})[0] == rules.new_bucket())
check("後の日なら変えない", not rules.rewind(bucket, 150) and not rules.rewind(bucket, None))
check("受け取る前の日なら、また選べる", rules.rewind(bucket, 149) and "taken" not in story and len(story["gifts"]) == 3)
check("5章を終える前の日なら、5章に戻る", rules.rewind(bucket, 144) and story["status"] == rules.ACTIVE
      and rules.current(story) == 4 and story["chapters"][4]["quest"] == "54" and "gifts" not in story
      and "result" not in story["chapters"][4])
check("章の依頼ができる前の日なら、依頼も外す", rules.rewind(bucket, 114) and rules.current(story) == 1
      and story["chapters"][1]["quest"] == "51" and "quest" not in story["chapters"][2] and rules.rewind(bucket, 110)
      and "quest" not in story["chapters"][1])
story.update(status=rules.QUIT, ended=112)
check("やめる前の日なら、続きから", rules.rewind(bucket, 111) and story["status"] == rules.ACTIVE)
story.update(status=rules.QUIT, ended=112)
second = dict(copy.deepcopy(story), id="2", status=rules.ACTIVE, day=111)
bucket["stories"].append(second)
rules.rewind(bucket, 111)
check("戻しても、進行中の物語は1本だけ", [one["status"] for one in bucket["stories"]] == [rules.QUIT, rules.ACTIVE])
check("始める前の日なら、物語ごと無かったことになる", rules.rewind(bucket, 99) and bucket["stories"] == [])

print("[控え] 依頼の行方")
bucket, story = begun()
story["chapters"][0].update(quest="50", made=101)
check("依頼が残っていれば変えない", not rules.settle(bucket, 102, lambda one: "incomplete"))
check("依頼が消えていれば、作り直せる", rules.settle(bucket, 102, lambda one: None) and "quest" not in story["chapters"][0])
story["chapters"][0].update(quest="50", made=101)
check("片付いていれば章を終える", rules.settle(bucket, 102, lambda one: "completed") and rules.current(story) == 1)
check("終えた章の依頼が消えていても変えない", not rules.settle(bucket, 102, lambda one: None))
check("終えた章の依頼が片付いていなければ、その章に戻る", rules.settle(bucket, 102, lambda one: "incomplete")
      and rules.current(story) == 0 and story["chapters"][0]["quest"] == "50")
for index in range(5):
    story["chapters"][index].update(quest=str(50 + index), made=102)
    rules.finish(story, index, 102)
bucket["draft"] = dict(copy.deepcopy(story), theme="home")
rules.start(bucket, 102)
for _ in range(2):                                  # 2回目の読み取りで、戻した物語をやめた扱いにしない
    rules.rewind(bucket, 102)
    rules.settle(bucket, 102, lambda one: "incomplete" if one.get("quest") == "54" else "completed")
check("終えた日の、終える前のセーブなら、その物語の続きに戻り、後から始めた物語は無くなる",
      [(one["id"], one["status"], rules.current(one)) for one in bucket["stories"]] == [("1", rules.ACTIVE, 4)], bucket["stories"])
story.update(taken=1, taken_day=102, taken_id="item_30")
check("受け取った品の番号まで進んだセーブでは、受け取ったまま", not rules.untake(bucket, 31) and not rules.untake(bucket, None)
      and story["taken"] == 1)
check("受け取る前のセーブなら、また選べる", rules.untake(bucket, 30) and not {"taken", "taken_day", "taken_id"} & set(story))


# ================================================================ 流れ（本体）
class Obj:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class DisplayQuestChoice:
    prompts = []
    during = None

    def __init__(self, app):
        self.app = app

    def generate_random_quest(self):
        app = self.app
        DisplayQuestChoice.prompts.append(CTX.hook("scripts.llm.llm_manager_world_generate:random_quest_generator")(
            lambda *a, **k: (a[4], a[6]), "世界", "町", "概要", "構造", "周辺の描写", "周り", 10))
        if DisplayQuestChoice.during is not None:
            DisplayQuestChoice.during()
        if app.fail_quest:
            return
        qid = str(app.next_quest)
        app.next_quest += 1
        data = {"quest_title": "生成された題", "id": qid, "quest_type": "normal_quest", "difficulty": 1,
                "request_summary": "困っています " + qid, "boss": {"data": {"name": "敵" + qid}}, "area": {"name": "洞窟" + qid},
                "neighboring_settlement_id": app.player.current_area, "config": {"status": "incomplete"}}
        app.world.quests[qid] = Obj(**copy.deepcopy(data))
        app.save_data_dict["quests"][qid] = data


class Item(Obj):
    pass


class InstantaleApp:
    def __init__(self):
        areas = {}
        for key, name in TOWNS:
            guild = Obj(id="1" + key, name=name + "ギルド", facility_type="guild", owner=None)
            areas[key] = Obj(id=key, name=name, connections=ring[key], nodes={"0": Obj(facilities={guild.id: guild})},
                             descriptions={"overview": name + "の紹介"}, quests=[])
        areas["9"] = Obj(id="9", name="古い洞窟", connections=[], nodes={}, descriptions={}, quests=[])
        sword = Item(id="7", name="剣", item_type="weapon", attributes={"item_detail": "large_weapon"}, grid_pos=[0, 4],
                     width_slots=1, height_slots=2)
        self.player = Obj(current_area="0", name="検査の主人公", profile="元は騎士", personality="静か", experience_level=20,
                          location=areas["0"].nodes["0"].facilities["10"], inventory={"7": sword}, story_achievements=["街が落ち着いた"],
                          area_history={})
        self.world = Obj(areas=areas, quests={}, characters={}, days_elapsed=100, story={
            "world_situation": "世界に霧が広がる", "current_rumor": "霧の噂", "story_flow": "先の筋の秘密"},
            story_quests={str(i): Obj(quest_title="本編{}".format(i), request_summary="本編の依頼{}".format(i), boss=None, area=None,
                                      neighboring_settlement_id=str(i), config={"status": "completed" if i == 0 else "incomplete"})
                          for i in range(5)})
        self.save_data_dict = {"world_data": {"world_name": "物語の検査世界", "days_elapsed": 100},
                               "player_data": {"name": "検査の主人公"}, "quests": {}, "areas": {}}
        self.world_dict = {"quests": {}, "world_data": {"world_name": "物語の検査世界", "overview": "霧の多い世界"}}
        self.party, self.texts, self.current_quest_data, self.next_quest, self.fail_quest = [], [], None, 50, False
        self.item_calls, self.fail_item = [], False

    def generate_item_from_item_data(self, name, description, kind, sub, value, look, rarity, holder):
        self.item_calls.append((name, kind, sub, value, rarity))
        if self.fail_item:
            raise RuntimeError("cannot make")
        # 高いレア度の品の名前を付け直すMODがある構成を真似る
        item = Item(id="1", name="鉄の品", description="付け直した説明", item_type=kind, attributes={"item_detail": sub}, rarity=rarity,
                    width_slots=1, height_slots=2, grid_pos=None, value=value)
        holder.inventory["1"] = item
        return item, "1"


APP = None
CTX = None
ASKED = []
REPLY = {}


class FakeCtx(BaseCtx):
    def __init__(self):
        self.out_dir, self.state_dir, self.mod_dir = OUT_DIR, STATE_DIR, MOD_DIR
        self.hooks, self.errors, self.generation = {}, [], random.random()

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


def when_idle(self, app, then, cancel_if=None, **kw):
    if cancel_if is None or not cancel_if():
        then()


ui.Screen.when_idle = when_idle
ui.Screen.say = lambda self, app, text, *a, **k: app.texts.append(text)
ui.Screen.schedule = lambda self, fn, delay=0.0: fn()
ui.find_app = lambda: APP
ui.busy_signals = lambda app: BUSY[:]
ui.cls_of = lambda name: {"DisplayQuestChoice": DisplayQuestChoice}.get(name)
ui.rarity_text_color = lambda _rarity: (1, 1, 1, 1)
choices.ready = lambda _app: READY[0]
equipment.worn = lambda app, holder, **_k: [("right", app.player.inventory["7"])] if "7" in app.player.inventory else []
equipment.gear = equipment.worn
items.made_item = lambda _entry, result, _args, _kwargs: result[0]
items.to_dict = lambda item: json.loads(json.dumps({k: v for k, v in item.__dict__.items() if k != "id"}))
OFFERS = []
choices.provide = lambda ctx, screen, offer=None, **kw: OFFERS.__setitem__(slice(None), [offer]) if offer else None
BUSY, READY, NOTIFIED, BOARD, ENDING, ARRIVED = [], [True], [], {}, [], threading.Event()
hudicons.notify = lambda key, on=True, playthrough=None: NOTIFIED.append(playthrough)
hudicons.add = lambda ctx, key, on_press, **kw: None
quest_generation.on_board = lambda owner, ctx, plan, write=None: (quest_generation.install(ctx, write), BOARD.update(plan=plan))


def rebuild(app, owner, records, write=None):
    if app.fail_item:
        return 0
    for key, data in records.items():
        owner.inventory[key] = Item(id=key, **data)
    return len(records)


items.rebuild = rebuild


def fake_ask(_ctx, manager, messages, **_kw):
    ASKED.append((manager, messages))
    if REPLY.get("during"):
        REPLY["during"]()
    return copy.deepcopy(REPLY["story" if manager == "mod_side_story" else "gifts"])


llm.ask = fake_ask
llm.create_structure = lambda *a, **k: object()
WINDOWS, PRESSED = [], []


def fresh(app=None):
    """`(module, ctx, app)`。画面は描かず、渡される中身とボタンの処理だけを使う。`app` を渡すと、保存して起動し直した形。"""
    global APP, CTX
    for name in list(sys.modules):
        if name.startswith(MOD_NAME + ".") or name == MOD_NAME:
            sys.modules.pop(name, None)
    module = load(MOD_NAME, MOD)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    if app is None:
        shutil.rmtree(STATE_DIR, ignore_errors=True)
    else:
        loader_state.write_held(app)
    quest_generation.reset()
    quest_ends.reset()
    loads.reset()
    CTX, APP = FakeCtx(), app or InstantaleApp()
    REPLY.clear()
    REPLY.update(story=answer_of(), gifts=GIFTS)
    del ASKED[:], NOTIFIED[:], WINDOWS[:], BUSY[:]
    READY[0], DisplayQuestChoice.during, DisplayQuestChoice.prompts = True, None, []
    module._RNG.seed(3)
    module.window.StoryWindow = lambda app, model_of, handlers, on_dismiss: WINDOWS.append((model_of, handlers)) or Obj(
        refresh=lambda: None, dismiss=on_dismiss)
    pressed = PRESSED
    del pressed[:]
    hudicons.add = lambda ctx, key, on_press, **kw: pressed.append(on_press)
    module.apply(CTX)
    if app is None:
        pressed[0](APP)
    return module, CTX, APP


def model(tab=None):
    return WINDOWS[-1][0](tab)


def do(module, name, *args):
    out = WINDOWS[-1][1][name](*args)
    module._store()["worker"].jobs.join()
    return out


def bucket_of(module, app):
    store = module._store()["worlds"]
    return store.load(store.playthrough(app))


def go(app, area):
    app.player.current_area = area
    app.player.location = app.world.areas[area].nodes["0"].facilities["1" + area]


def open_board(app):
    """掲示板を開く。貼り出された知らせ、作らせるものが無ければ None。"""
    make = BOARD["plan"](app)
    return make() if make else None


def complete(app, quest_id, told="依頼を片付けた。", meanwhile=None):
    """依頼を片付けて帰る。`meanwhile` は、ゲームが依頼を片付けた後、帰り着くまでの間にすること。"""
    quest = app.world.quests.get(quest_id) or app.world.story_quests[quest_id]
    if told:
        CTX.hook("scripts.llm.llm_manager:quest_summarizer")(
            lambda quest_data: {"summary_for_party": "仲間の経歴", "summary_for_area": told}, quest)
    app.current_quest_data = quest

    def end(_self):
        quest.config["status"] = "completed"
        if quest_id in app.save_data_dict["quests"] and quest is app.world.quests.get(quest_id):
            app.save_data_dict["quests"][quest_id]["config"]["status"] = "completed"
        app.current_quest_data = None
        if meanwhile is not None:
            meanwhile()
    CTX.hook("__main__:QuestEndManager.execute")(end, Obj(app=app))


print("[流れ] 作って始める")
module, ctx, app = fresh()
page = model()
check("始めは本編が開き、札は本編と新しい物語", [one[1] for one in page["tabs"]] == ["本編", "＋ 新しい物語"] and page["tab"] == "main", page)
check("新しい物語の画面は作れる状態", model("new")["page"]["kind"] == "new" and model("new")["page"]["why"] is None)
view, module._store()["view"] = module._store()["view"], None    # 画面を閉じて待つ
do(module, "create", rules.SELF, "")
prompt = ASKED[0][1][-1]["content"]
check("筋のプロンプトに、世界・経歴・性格・街の紹介が入る", all(word in prompt for word in (
    "霧の多い世界", "元は騎士", "静か", "東の町の紹介")) and "先の筋の秘密" not in prompt, prompt)
page = model()
check("できたら知らせの点が付き、表紙が開く", page["page"]["kind"] == "cover" and page["page"]["town"] == "東の町"
      and len(NOTIFIED) == 1, page)
module._store()["view"] = view
check("表紙に、真相や黒幕を渡さない", set(page["page"]["story"]) == {"title", "opening", "kind", "wish"})
theme = bucket_of(module, app)["draft"]["theme"]
do(module, "create", rules.SELF, "")
check("作り直すと、題材も変わる", len(ASKED) == 2 and bucket_of(module, app)["draft"]["theme"] != theme)
do(module, "discard")
check("やめると、作る画面に戻る", model("new")["page"]["kind"] == "new")
do(module, "create", rules.WORLD, "革命")
check("書いた題材で作る", "題材: 革命\n" in ASKED[-1][1][-1]["content"])
check("始める前の掲示板は、何もしない", BOARD["plan"](app) is None)
story_id = do(module, "begin")
check("始めると、行き先が出る", story_id == "1" and app.texts[-2:] == [
    "「titleの文」の物語が始まった。", "東の町の「東の町ギルド」で掲示板を開くと、この章の依頼が貼り出される。"], app.texts)
page = model("new")["page"]
check("進めている間は、次の物語を作れない", page["kind"] == "new" and "titleの文" in page["why"], page)
do(module, "create", rules.SELF, "")
check("押しても問い合わせない", len(ASKED) == 3)

print("[流れ] 章の依頼")
go(app, "2" if bucket_of(module, app)["stories"][0]["chapters"][0]["area"] != "2" else "3")
check("ほかの街の掲示板には出ない", BOARD["plan"](app) is None)
route = [one["area"] for one in bucket_of(module, app)["stories"][0]["chapters"]]
for index, area in enumerate(route):
    go(app, area)
    line = open_board(app)
    quest_id = str(50 + index)
    chapter = bucket_of(module, app)["stories"][0]["chapters"][index]
    brief, difficulty = DisplayQuestChoice.prompts[-1]
    quest = app.world.quests[quest_id]
    if index == 0:
        check("掲示板を開くと依頼ができ、知らせが出る", line == "「titleの文」1章の依頼が貼り出されている。" and chapter["quest"] == "50", line)
        check("筋の中身を依頼の生成に渡す", all(chapter[name] in brief for name in ("situation", "place", "foe", "quest_title"))
              and "これまでに" not in brief and "黒幕" not in brief, brief)
        check("次に開いても、もう作らない", BOARD["plan"](app) is None and app.next_quest == 51)
        check("ほかの冒険者には取らせない", quest_claims.reserved(app) == {"50"}, quest_claims.reserved(app))
        check("難易度は、街の難易度を上げ下げするMODに動かさせない", quest_bands.fixed(app) == {"50": app.world.quests["50"].difficulty},
              quest_bands.fixed(app))
        entries = [{"text": name, "spec": Obj(cls_name="QuestChoiceManager", args=args)} for name, args in (
            ("本編の依頼", ("story_quest", "50")), ("題1", ("settlement_quest", "50")), ("ほかの依頼", ("settlement_quest", "7")))]
        shown = OFFERS[0](app, Obj(buttons=entries))
        check("掲示板で、メインストーリーとサイドストーリーを見分けられる（id が重なっても取り違えない）",
              [one.text for one in shown] == ["本編の依頼\n（メインストーリー）", "題1\n（サイドストーリー）"], [one.text for one in shown])
        entries[0]["text"], entries[1]["text"] = [one.text for one in shown]
        check("印は二重に付けない", OFFERS[0](app, Obj(buttons=entries)) is None)
        check("掲示板の画面にも種類を渡す", board.notes(app, "50")["kind"] == "サイドストーリー" and board.notes(app, "7")["kind"] is None
              and board.notes(app, "50", story=True)["kind"] is None)
        page = model("1")["page"]
        check("画面は1章を開き、先の章は伏せる", page["at"] == 1 and [one["state"] for one in page["scenes"]]
              == ["done", "now"] + ["dark"] * 5 and "困っています 50" in str(page) and "2章のfound" not in str(page)
              and "1章のfound" not in str(page) and "endingの文" not in str(page), page)
    if index == 1:
        check("2章からは、前の章で分かったことも渡す", "1章のfound" in brief, brief)
    if index == 4:
        check("5章には黒幕を渡す", "この物語の黒幕: villainの文" in brief, brief)
    check("{}章の依頼の題と難易度は、両方の格納先に書く".format(index + 1), quest.quest_title == "題{}".format(index + 1)
          and quest.difficulty == app.save_data_dict["quests"][quest_id]["difficulty"] == 19 + index)
    app.world.days_elapsed += 5
    REPLY["during"] = (lambda: ARRIVED.wait(10)) if index == 4 else None     # 旅の証は、帰り着くまでできない
    complete(app, quest_id, "相手を退けた{}。".format(index + 1), meanwhile=(lambda: ENDING.__setitem__(slice(None), [model("1")["page"]["scenes"][-1]]))
             if index in (1, 4) else None)
    check("{}章が終わり、知らせと結末が残る（帰る途中で画面を開いても）".format(index + 1),
          "「titleの文」の{}章を終えた。".format(index + 1) in app.texts[-3:]
          and bucket_of(module, app)["stories"][0]["chapters"][index].get("result") == "相手を退けた{}。".format(index + 1),
          app.texts[-3:])
    if index == 4:
        ARRIVED.set()
        module._store()["worker"].jobs.join()
        check("帰る途中で画面を開いても、旅の証は用意中と出て、問い合わせは1回だけ", ENDING[0]["making"] and not ENDING[0]["gifts"]
              and [one[0] for one in ASKED].count("mod_side_story_gifts") == 1, ENDING)
    if index == 0:
        check("片付けると、分かったことと次の街が出る", app.texts[-3:-1] == ["「titleの文」の1章を終えた。", "分かったこと: 1章のfound"]
              and app.texts[-1].startswith("次の章は、" + dict(TOWNS)[route[1]]), app.texts)
        scene = model("1")["page"]["scenes"][1]
        check("達成した章は、依頼・結末・分かったこと・討った相手を見られる", [row[:2] for row in scene["rows"]] == [
            ("依頼", "困っています 50"), ("結末", "相手を退けた1。"), ("分かったこと", "1章のfound")] and scene["foe"] == "敵50", scene)
        check("取らせない依頼から外れる", quest_claims.reserved(app) == set() and quest_bands.fixed(app) == {})
module._store()["worker"].jobs.join()
check("終わると、結末の案内が出る", "物語が終わった" in app.texts[-1], app.texts[-1])

print("[流れ] 旅の証")
check("画面を開いている間にできた物には、点を付けない", len(NOTIFIED) == 1, NOTIFIED)
check("3品は、装備と同じ種類の武器・防具・装身具で、伝説の品", [call[1:] for call in app.item_calls][0] == ("weapon", "large", 23, "legendary")
      and app.item_calls[1][1] == "wearable" and app.item_calls[1][2] in rules.ARMORS
      and app.item_calls[2][1:3] == ("wearable", "accessory"), app.item_calls)
check("問い合わせは1回だけ・真相とあらすじを渡す", [one[0] for one in ASKED].count("mod_side_story_gifts") == 1
      and "answerの文" in ASKED[-1][1][-1]["content"])
page = model()
scene = page["page"]["scenes"][-1]
check("受け取るまでは、開くと結末が出る", page["tab"] == "1" and page["page"]["at"] == 6 and len(scene["gifts"]) == 3
      and scene["taken"] is None and scene["rows"] == [("", "endingの文", "text")], page)
check("選ぶまで持ち物は増えない", list(app.player.inventory) == ["7"])
BUSY.append("busy")
check("手がふさがっている間は受け取れない", "今は受け取れない" in do(module, "take", "1", 1) and len(app.player.inventory) == 1)
del BUSY[:]
app.player.inventory["8"] = Item(id="8", name="箱", grid_pos=[0, 0], width_slots=4, height_slots=6)
check("空きが無ければ、そう言って渡さない", "空きが無い" in do(module, "take", "1", 1) and len(app.player.inventory) == 2
      and "taken" not in bucket_of(module, app)["stories"][0])
del app.player.inventory["8"]
app.fail_item = True
check("作れなければ、受け取ったことにしない", "受け取れなかった" in do(module, "take", "1", 1)
      and "taken" not in bucket_of(module, app)["stories"][0])
app.fail_item = False
check("受け取ると、所持品に入る", do(module, "take", "1", 1) is None and len(app.player.inventory) == 2
      and [item.name for item in app.player.inventory.values()][-1] == "armorname" and "armorname" in app.texts[-1])
do(module, "take", "1", 0)
check("2つ目は受け取れない", len(app.player.inventory) == 2)
page = model()
check("終わった物語は札に残り、次を作れる", [one[0] for one in page["tabs"]] == ["main", "1", "new"] and page["tab"] == "main"
      and model("new")["page"]["why"] is None and model("1")["page"]["scenes"][-1]["taken"] == 1)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] ロードと前のセーブ")
loader_state.write_held(app)                        # ゲームの保存
kept = copy.deepcopy(bucket_of(module, app))
quests, app.world.quests = app.world.quests, {"50": app.world.quests["50"], "51": copy.deepcopy(app.world.quests["51"])}
app.world.quests["51"].config["status"] = "incomplete"
app.world.days_elapsed = 107
page = model("1")
check("前の日のセーブでは、その日の章まで戻る", page["page"]["at"] == 2 and "gifts" not in bucket_of(module, app)["stories"][0], page)
app.world.days_elapsed, app.world.quests = 125, quests
SETTLED = loads._settled_store()["hooks"][module.OWNER]["fn"]
load_target = next(key for key in CTX.hooks if "load" in key.lower())
CTX.hook(load_target)(lambda *a, **k: None, app)
READY[0] = False
check("保存せずに元のセーブを開き直せば、控えは元のまま", bucket_of(module, app)["stories"] == kept["stories"],
      bucket_of(module, app)["stories"][0]["status"])
check("ロードの途中は、依頼が揃っていなくても章を戻さない", (app.world.quests.clear(), model("1"))[1]["page"]["at"] == 6)
READY[0] = True
check("終えた章の依頼が消えていても、物語は終わったまま", model("1")["page"]["at"] == 6)

taken_id = bucket_of(module, app)["stories"][0]["taken_id"]
number = int(taken_id.rpartition("_")[2])
app.save_data_dict["index"] = {"item": number + 1}        # 手元の番号は、ゲームが読み込むときに進めてしまう
SAVED = {"index": {"item": number + 1}}
module.saves.read_save, read_save = (lambda _world: SAVED), module.saves.read_save
SETTLED(Obj(app=app))
check("受け取った後のセーブを開いても、受け取ったまま", model("1")["page"]["scenes"][-1]["taken"] == 1)
SAVED["index"]["item"] = number
SETTLED(Obj(app=app))
check("同じ日の、受け取る前のセーブを開くと、また選べる", model("1")["page"]["scenes"][-1]["taken"] is None
      and len(model("1")["page"]["scenes"][-1]["gifts"]) == 3)
module.saves.read_save = read_save

print("[流れ] 世界を開き直す・ギルドの無い街")
module, ctx, app = fresh()
do(module, "create", rules.SELF, "")
do(module, "begin")
open_board(app)
DURING = []
CTX.hook(loads.TARGETS[loads.WORLD])(lambda *_a, **_k: DURING.append(quest_bands.fixed(app)), Obj(), {}, app)
check("世界を組み立てる間は、前の世界の難易度を渡さない", DURING == [{}], DURING)
loads._settled_store()["hooks"][module.OWNER]["fn"](Obj(app=app))
check("開き終わると、また渡す", quest_bands.fixed(app) == {"50": 19}, quest_bands.fixed(app))
complete(app, "50")
chapter = bucket_of(module, app)["stories"][0]["chapters"][1]
home, other = chapter["area"], next(key for key, _name in TOWNS if key != chapter["area"])
go(app, other)
check("章の街でなければ、貼り出さない", BOARD["plan"](app) is None)
facilities = app.world.areas[home].nodes["0"].facilities
facilities.clear()
check("まだ施設の無い街は、着くまで待つ", BOARD["plan"](app) is None)
facilities["99"] = Obj(id="99", name="宿", facility_type="inn", owner=None)
check("ギルドが無いと分かった街の章は、ほかの街へ案内する", model("1")["page"]["scenes"][2]["rows"][-1][1]
      == "ほかの街の冒険者ギルドで掲示板を開くと、この章の依頼が貼り出される。", model("1")["page"]["scenes"][2])
check("ほかの街の掲示板に貼り出し、その街を案内する", open_board(app) and "{0}の「{0}ギルド」の掲示板に".format(dict(TOWNS)[other])
      in model("1")["page"]["scenes"][2]["rows"][-1][1], model("1")["page"]["scenes"][2])
do(module, "leave", "1")
for _ in range(5):
    do(module, "create", rules.SELF, "")
    if home in [one["area"] for one in bucket_of(module, app)["draft"]["chapters"]]:
        check("ギルドの無い街は、めぐる街に選ばない", False, home)
        break
else:
    check("ギルドの無い街は、めぐる街に選ばない", True)
check("エラーなし", not ctx.errors, ctx.errors)

print("[流れ] やめる")
module, ctx, app = fresh()
do(module, "create", rules.SELF, "")
do(module, "begin")
open_board(app)
module, ctx, app = fresh(app)
app.world.quests["50"].difficulty = 41               # ロードの途中に、別のMODが上乗せした
check("起動し直した直後は、まだ窓口に無い", quest_bands.fixed(app) == {})
loads._settled_store()["hooks"][module.OWNER]["fn"](Obj(app=app))
check("ロードが済むと、窓口に置き、難易度を戻す", quest_bands.fixed(app) == {"50": 19} and app.world.quests["50"].difficulty == 19,
      (quest_bands.fixed(app), app.world.quests["50"].difficulty))
PRESSED[0](app)
app.current_quest_data = app.world.quests["50"]
check("章の依頼の最中は、やめられない", model("1")["page"]["scenes"][0]["quit"] is False)
do(module, "leave", "1")
check("押しても変わらない", bucket_of(module, app)["stories"][0]["status"] == rules.ACTIVE)
check("依頼の最中は、新しい物語も作れない", "進めている間" in model("new")["page"]["why"])
app.current_quest_data = None
do(module, "leave", "1")
check("やめても、開いている掲示板の依頼はその場では消さない", "50" in app.world.quests
      and app.texts[-1] == "「titleの文」の物語をやめた。" and board.notes(app, "50")["kind"] is None and quest_claims.reserved(app) == set())
BOARD["plan"](app)
check("次に掲示板を開くと、やめた物語の依頼は消える", "50" not in app.world.quests and "50" not in app.save_data_dict["quests"])
check("やめた物語は札から消え、次を作れる", [one[0] for one in model()["tabs"]] == ["main", "new"] and model("new")["page"]["why"] is None)

print("[流れ] 作れない場面としくじり")
module, ctx, app = fresh()
app.player.current_area = "9"
check("街の外では作れない", "街に戻ると" in model("new")["page"]["why"])
app.player.current_area = "0"
app.current_quest_data = Obj(quest_title="別", config={})
app.world.quests["40"] = app.current_quest_data
app.current_quest_data.id = "40"
check("依頼の最中は作れない", "依頼の最中" in model("new")["page"]["why"], model("new")["page"])
app.current_quest_data = None
REPLY["story"] = {}
do(module, "create", rules.SELF, "妹")
check("書けなければ、そう出して、もう一度押せる", model("new")["page"]["failed"] and model("new")["page"]["why"] is None)
REPLY["story"] = answer_of()
REPLY["during"] = lambda: setattr(app, "world", copy.copy(app.world))
do(module, "create", rules.SELF, "")
check("作っている間に別のセーブを開いたら捨てる", bucket_of(module, app)["draft"] is None and not model("new")["page"]["making"])
REPLY["during"] = None
do(module, "create", rules.SELF, "")
do(module, "begin")
app.fail_quest = True
check("依頼を作れなければ、次に開いたときに作り直す", open_board(app) is None and BOARD["plan"](app) is not None)
app.fail_quest = False
DisplayQuestChoice.during = lambda: do(module, "leave", "1")
check("作っている間にやめたら、依頼は残さない", open_board(app) is None and "50" not in app.world.quests, app.world.quests)
DisplayQuestChoice.during = None
do(module, "create", rules.SELF, "")
do(module, "begin")
REPLY["gifts"] = None
for index in range(5):
    go(app, bucket_of(module, app)["stories"][-1]["chapters"][index]["area"])
    open_board(app)
    complete(app, str(51 + index), None)
module._store()["worker"].jobs.join()
scene = model("2")["page"]["scenes"]
check("結末が無くても進み、無い欄は出さない", [row[0] for row in scene[1]["rows"]] == ["依頼", "分かったこと"], scene[1])
check("旅の証を用意できなければ、もう一度頼める", scene[-1]["gifts"] == [] and not scene[-1]["making"])
REPLY["gifts"] = GIFTS
do(module, "again", "2")
check("もう一度で用意できる", len(model("2")["page"]["scenes"][-1]["gifts"]) == 3)
check("エラーなし", not ctx.errors, ctx.errors)

print("[画面] 本編")
module, ctx, app = fresh()
page = model("main")["page"]
check("達成した章といまの章だけを見せ、先は伏せる", page["at"] == 2 and [one["state"] for one in page["scenes"]]
      == ["done", "done", "now", "dark", "dark", "dark"], page)
check("達成した章は、依頼と結末（MOD を入れる前に達成していても読める）", [row[:2] for row in page["scenes"][1]["rows"]] == [
    ("依頼", "本編の依頼0"), ("結末", "街が落ち着いた")], page["scenes"][1])
check("いまの章は、依頼・噂・ギルド", [row[1] for row in page["scenes"][2]["rows"]] == [
    "本編の依頼1", "霧の噂", "西の町の「西の町ギルド」の掲示板に、この章の依頼が貼り出されている。"], page["scenes"][2])
check("先の筋は出さない", "先の筋の秘密" not in str(page) and "本編2" not in str(page), page)
for index in range(1, 5):
    app.player.story_achievements.append("結末{}".format(index))
    complete(app, str(index))
page = model("main")["page"]
check("全部終えると、最後の章の結末が開く", page["at"] == 5 and page["scenes"][5]["rows"][1] == ("結末", "結末4", "text"), page["scenes"][5:])
check("本編の依頼を終えても、物語の控えは変わらない", bucket_of(module, app) == rules.new_bucket())
app.world.story_quests = {}
check("本編の無い世界では、札を出さない", [one[0] for one in model()["tabs"]] == ["new"])
check("エラーなし", not ctx.errors, ctx.errors)

print("[文] 訳とゲームの関数")
words = json.load(open(os.path.join(MOD_DIR, "lang", "en.json"), encoding="utf-8"))
check("英語のプロンプトは英語の表で埋まる", "{" not in words[module.BRIEF].format(
    player="A", title="B", number=1, situation="C", place="D", foe="E", more="", quest="F"))
with i18n.override("en"):
    check("英語表示でも画面の中身を組める", model("main")["tabs"] == [] or model("new")["tabs"][-1][1] == "+ New Story")

shutil.rmtree(STATE_DIR, ignore_errors=True)
print()
print("{} failure(s)".format(len(failures)) if failures else "all ok")
sys.exit(1 if failures else 0)
