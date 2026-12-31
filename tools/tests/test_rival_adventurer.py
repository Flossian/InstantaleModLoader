# -*- coding: utf-8 -*-
"""354_rival_adventurer をゲーム抜きで通す。

    python tools/tests/test_rival_adventurer.py

偽の app / World / Area / Character / 依頼を差し込み、次を確認する。

  部品     … いちばん Lv の近い冒険者を選ぶ／手の届く依頼だけ狙う／成功率は 10〜95% に収まる
             ／態度の段は勝ち数と好感度で上がり、下がらない／記録は新しい順に3件
             ／添え字は題名の括弧を削らずに剥がせる
  現れる   … 掲示板では現れない。片付けた依頼が2件に届いてから、片付けるたびに抽選する。
             外れたら次の片付けでまた引く
  語り     … 文型（LLM 切・失敗）か LLM の語りを1度だけ出す。317 の二つ名、性格・功績を頼み文に使う。
             張り合う理由を本人に渡す
  狙う     … その街の依頼に狙いを付ける。
             ストーリークエスト・片付いた依頼・301 が会話から作った依頼は狙わない
  掲示板   … 狙われた依頼に添え字が付く。描き直しても増えない。狙いを知らせる文は1度だけ
  先を越す … 期限が来るとライバルが片付け、依頼は掲示板から消える。status は書かない。
             未完了の数から引く。Lv が上がる（実行時と素データ）。知らせる文は1度だけ
  しくじる … 外れたら依頼は残り、休みの間は狙わない。設定で切れば必ず片付ける
  先取り   … 狙われた依頼をプレイヤーが片付けたらプレイヤーの勝ち。態度が1段和らぎ、知らせる
  和らぐ   … 好感度で態度が上がる。知らせるのは次に掲示板を開いたとき。下がらない
  同行     … ライバルが仲間になったら狙いを取り下げる
  居なくなる … 死んだら台帳を空にし、次の片付けで別の冒険者を引く
  会話     … ライバル本人には理由・態度・勝敗・最近の取り合い・狙い、その街の住人には噂を足す
  ロード   … 台帳より古いセーブなら、その後の出来事を忘れる
  狙いの直し … 主人公の Lv に近い依頼から狙う
  勝負     … ギルドで持ちかけ、受けると始まる。依頼を片付けるか日を過ごすたびにライバルが1回挑む。
             先に着いた方の勝ち。挑んでいる依頼を先に片付けると空振り。品か金を渡し、負ければ払う。
             断る・降りる・仲間になって流れる・古いセーブで忘れる・画面の中身・英語
  3人まで  … 主人公が選んで加える・外す。狙い・勝負・対決は全員で1つずつ動く。外した人の態度と戦績は残る
  周回     … 背景の仕事の間に別の周回を開いたら捨て、元の周回を読み込んだときに頼み直す
  保存     … 決着で金か品が動いたら1回だけ保存する
  控え     … state/rival_adventurer/<世界×主人公>.json
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import threading
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_rival_adventurer")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import gates, i18n, modnpc, state, talk_affinity, ui  # noqa: E402
from instantale_modloader import board as quest_board  # noqa: E402


MOD_DIR, MOD = find_mod("_rival_adventurer")
MOD_NAME = "rival_adventurer_mod"

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
class PhaseSpec:
    def __init__(self, cls_name, args):
        self.cls_name = cls_name
        self.args = list(args)

    def to_dict(self):
        return {"cls_name": self.cls_name, "args": list(self.args)}


class Area:
    def __init__(self, area_id, name, adventurer_npcs=()):
        self.id = area_id
        self.name = name
        self.nodes = {}
        self.adventurer_npcs = list(adventurer_npcs)


class Character:
    def __init__(self, character_id, name, level):
        self.id = character_id
        self.name = name
        self.experience_level = level
        self.profile = "{}の経歴。".format(name)
        self.config = {"is_dead": False}


class World:
    def __init__(self, areas, characters, quests, days):
        self.areas = areas
        self.characters = characters
        self.quests = quests
        self.days_elapsed = days


class Player:
    def __init__(self, area, level):
        self.current_area = area
        self.experience_level = level
        self.name = "検査の主人公"


class InstantaleApp:
    """`__main__` のクラスとして `ui.find_app()` に見つけてもらう。"""

    def __init__(self, world, player, save_data_dict):
        self.world = world
        self.player = player
        self.save_data_dict = save_data_dict
        self.world_dict = save_data_dict
        self.game_variables = {"party": ["player"]}
        self.current_quest_data = None
        self.texts = []
        self.buttons = []

    def add_text(self, text):
        self.texts.append(text)

    def elapse_days(self, days):
        self.world.days_elapsed += days
        self.save_data_dict["world_data"]["days_elapsed"] = self.world.days_elapsed

    def refresh_choice_buttons(self, *args, **kwargs):
        return None

    def process_choice(self, function, choice_text=""):
        self.chosen = getattr(self, "chosen", [])
        self.chosen.append((function, choice_text))


class ConversationStartManager:
    """ゲームの会話の始まり。`ui.cls_of` に見つけてもらう。"""

    def __init__(self, app, character_id):
        self.app = app
        self.character_id = character_id


class Facility:
    def __init__(self, facility_id, facility_type, name):
        self.id = facility_id
        self.facility_type = facility_type
        self.name = name


class Phase:
    def __init__(self, app):
        self.app = app


class Board:
    """`DisplayQuestChoice` の代役。"""

    def __init__(self, app):
        self.app = app

    def get_active_quest_count(self):
        area_id = ui.area_id_of(ui.current_area(self.app))
        # ストーリークエストはゲームでは `story_quests` の側に居て数に入らない（GAME.md §2.9）。
        return sum(1 for quest in self.app.world.quests.values()
                   if quest["neighboring_settlement_id"] == area_id
                   and quest["config"]["status"] == "incomplete"
                   and quest["quest_type"] != "story_quest")


class QuestEnd:
    def __init__(self, app):
        self.app = app


APP = None


class FakeCtx(BaseCtx):
    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path) if os.path.splitext(path)[1]
                    else path, exist_ok=True)
        return path

    def wrap(self, target, **kw):
        """同じ対象に何本でも積む（modnpc の関所も包む）。この MOD のものは最後。"""
        def decorator(func):
            self.hooks.setdefault(target, []).append(func)
            return func
        return decorator

    def hook(self, target):
        return self.hooks[target][-1]


class FixedRng:
    """`random()` だけ決まった値を返す乱数。ほかは本物に任せる。"""

    def __init__(self, value, seed=1):
        import random
        self.value = value
        self.inner = random.Random(seed)

    def random(self):
        return self.value

    def __getattr__(self, name):
        return getattr(self.inner, name)


def load_mod():
    for name in [name for name in sys.modules if name == MOD_NAME or name.startswith(MOD_NAME + ".")]:
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(
        MOD_NAME, MOD, submodule_search_locations=[os.path.dirname(MOD)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[MOD_NAME] = module
    spec.loader.exec_module(module)
    return module


def fresh_mod(roll=0.0, keep_state=False, **settings):
    """MOD を読み直して apply する。`roll` は成否の乱数（小さいほど成功）。

    既定でライバルは必ず現れ（確率 100%）、語りは文型（LLM 切）にする。
    """
    settings.setdefault("RIVAL_CHANCE_PERCENT", 100)
    settings.setdefault("INTRO_USE_LLM", False)
    settings.setdefault("CONTEST_ENABLED", False)       # 勝負は scene_contest_* で入れる
    settings.setdefault("CONTEST_USE_LLM", False)
    module = load_mod()
    if not keep_state:
        if hasattr(sys, module.STORE_ATTR):
            delattr(sys, module.STORE_ATTR)
        if os.path.isdir(STATE_DIR):
            shutil.rmtree(STATE_DIR)
    modnpc.registry().clear()
    for name, value in settings.items():
        setattr(module, name, value)
    module._store()["rng"] = FixedRng(roll)
    ctx = FakeCtx(OUT_DIR, STATE_DIR)
    # 窓口（arrivals / durations / loads）の包みは1つの世代に1枚。偽の ctx を作り直すたびに忘れさせる
    # （忘れさせないと2つ目の ctx には関所が包まれず、フックが無い）
    gates.reset_all()
    module.apply(ctx)
    return module, ctx


# 手が空くのを待たずにその場で走らせる（Kivy の Clock が無いので）。
ui.Screen.when_idle = lambda self, app, then, **kw: then()


# ---------------------------------------------------------------- 舞台作り
WORLD_NAME = "ライバルの検査世界"


def quest(quest_id, area_id, title, difficulty, status="incomplete", kind="normal_quest"):
    return {"quest_title": title, "difficulty": difficulty,
            "neighboring_settlement_id": area_id, "quest_type": kind, "id": quest_id,
            "config": {"status": status, "level_of_detail": 1}}


def make_world(days=100, player_level=30, cleared=2):
    """街0（冒険者3人・依頼3件）と街1（冒険者1人・依頼1件）。片付いた依頼を `cleared` 件。"""
    areas = {"0": Area("0", "始まりの街", ["10", "11", "12"]),
             "1": Area("1", "灰の都", ["13"])}
    levels = {"10": 5, "11": 28, "12": 60, "13": 33}
    characters = {npc_id: Character(npc_id, "冒険者{}".format(npc_id), level)
                  for npc_id, level in levels.items()}
    characters["11"].personality = "負けず嫌い"
    quests = {
        "1": quest("1", "0", "古城（北）の亡霊", 30),
        "3": quest("3", "0", "ストーリークエスト", 25, kind="story_quest"),
        "4": quest("4", "0", "竜の巣", 70),
        "5": quest("5", "1", "灰の狼", 31),
    }
    for index in range(cleared):
        qid = str(90 + index)
        quests[qid] = quest(qid, "1", "片付いた依頼{}".format(index), 20, status="completed")
    npcs = {npc_id: {"name": c.name, "experience_level": c.experience_level,
                     "config": {"is_dead": False}}
            for npc_id, c in characters.items()}
    save = {"world_data": {"world_name": WORLD_NAME, "days_elapsed": days,
                           "overview": "剣と魔法の世界"},
            "player_data": {"name": "検査の主人公"},
            "npcs": npcs}
    world = World(areas, characters, quests, days)
    app = InstantaleApp(world, Player(areas["0"], player_level), save)
    app.player.area_history = {"1": {"achievements": ["検査の主人公が灰の狼の群れを退けた。"]}}
    return app


def use(app):
    global APP
    APP = app


def finish_quest(ctx, module, app, quest_id=None):
    """依頼を1件片付ける（`QuestEndManager.execute`）。背景の語りも待つ。"""
    app.current_quest_data = app.world.quests.get(quest_id) if quest_id else None

    def finish(self):
        app.current_quest_data = None
        if quest_id:
            app.world.quests[quest_id]["config"]["status"] = "completed"

    ctx.hook("__main__:QuestEndManager.execute")(finish, QuestEnd(app))
    worker = module._store()["worker"]
    if worker is not None:
        worker.drain(10.0)


def appear(ctx, module, app):
    """ライバルを出す（片付けた依頼が足りている世界で、もう1件片付けて当てる）。"""
    app.world.quests["80"] = quest("80", "1", "通りがかりの依頼", 10)
    finish_quest(ctx, module, app, "80")


def open_board(ctx, app):
    """掲示板を開き、依頼のボタンを並べて描き直す（ゲームの順）。"""
    ctx.hook("__main__:DisplayQuestChoice.__init__")(lambda self, app: None, Board(app), app)
    area_id = ui.area_id_of(ui.current_area(app))
    app.buttons = [{"text": q["quest_title"],
                    "spec": PhaseSpec("QuestChoiceManager", ["settlement_quest", qid])}
                   for qid, q in sorted(app.world.quests.items())
                   if q["neighboring_settlement_id"] == area_id
                   and q["config"]["status"] == "incomplete"
                   and q["quest_type"] != "story_quest"]
    app.buttons.append({"text": "やめる", "spec": PhaseSpec("JustSetButtonToNormalPhase", [])})
    redraw(ctx, app)


def redraw(ctx, app):
    ctx.hook("__main__:InstantaleApp.refresh_choice_buttons")(
        InstantaleApp.refresh_choice_buttons, app)


def board_texts(app):
    return [entry["text"] for entry in app.buttons]


def active_count(ctx, app):
    return ctx.hook("__main__:DisplayQuestChoice.get_active_quest_count")(
        Board.get_active_quest_count, Board(app))


def elapse(ctx, app, days):
    ctx.hook("__main__:InstantaleApp.elapse_days")(InstantaleApp.elapse_days, app, days)


def bucket_of(module, app):
    store = module._store()["worlds"]
    return store.load(store.playthrough(app))


def notes_for(app, npc_id):
    layer = [l for l in modnpc.layers(modnpc.ANY) if l["owner"].endswith("_rival_adventurer")]
    return layer[0]["notes"]({"app": app, "npc_id": npc_id, "site": "conversation_starter"})


def ready(**settings):
    """MOD を読み、世界を作り、ライバルを出したところまで。"""
    module, ctx = fresh_mod(**settings)
    app = make_world()
    use(app)
    appear(ctx, module, app)
    return module, ctx, app


# ---------------------------------------------------------------- 場面
def scene_pure():
    print("[部品]")
    module = load_mod()
    rivalry = sys.modules[MOD_NAME + ".rivalry"]
    check("理由の末尾の句点・波線・からだを落とす",
          [rivalry.bare_reason(text, "。〜～") for text in ("許せないからだ。", "見せつけたい〜", "妬ましいから", None)]
          == ["許せない", "見せつけたい", "妬ましい", ""])
    rng = FixedRng(0.0)
    check("いちばん Lv の近い人", rivalry.pick_rival([("1", 5), ("2", 28), ("3", 60)], 30, rng) == "2")
    check("Lv が読めない人は選ばない", rivalry.pick_rival([("1", None)], 30, rng) is None)
    check("同じ街に Lv の近い人が居れば、その人を先に選ぶ",
          rivalry.pick_rival([("1", 22), ("2", 30)], 30, rng, local=["1"]) == "1")
    check("同じ街の人の Lv が離れていれば、ほかの街から選ぶ",
          rivalry.pick_rival([("1", 5), ("2", 30)], 30, rng, local=["1"]) == "2")
    check("手の届く依頼だけ", rivalry.pick_target([("a", 50), ("b", 70)], 40, 10, rng) == "a")
    check("届く依頼が無ければ狙わない", rivalry.pick_target([("b", 70)], 40, 10, rng) is None)
    check("成功率の上限", rivalry.success_chance(99, 1, 60, 3) == 0.95)
    check("成功率の下限", rivalry.success_chance(1, 99, 60, 3) == 0.10)
    check("同じ Lv なら基準", rivalry.success_chance(30, 30, 60, 3) == 0.60)
    check("勝ち数から見た段", [rivalry.stance_from_wins(n, 1) for n in (0, 1, 2, 5)] == [0, 1, 2, 3])
    check("好感度から見た段", [rivalry.stance_from_affinity(a, 30) for a in (0, 29, 30, 65, 200)]
          == [0, 0, 1, 2, 3])
    check("好感度が読めなければ 0", rivalry.stance_from_affinity(None, 30) == 0)
    bucket = rivalry.new_bucket()
    bucket["rival"] = {"id": "1", "stance": 2}
    check("段は下げない", rivalry.raise_stance(bucket, 1) is None and rivalry.stance_of(bucket) == 2)
    for n in range(5):
        rivalry.push_history(bucket, "依頼{}".format(n), rivalry.RIVAL_WON, n, 3)
    check("記録は新しい順に3件", [r["title"] for r in rivalry.history_of(bucket)]
          == ["依頼4", "依頼3", "依頼2"])
    rivalry.push_topic(bucket, rivalry.TOPIC_INTRO, "", 0, 3)
    for kind in (rivalry.TOPIC_TAKEN, rivalry.TOPIC_LOST, rivalry.TOPIC_CLEANUP):
        rivalry.push_topic(bucket, kind, "依頼", 1, 3)
    check("初対面の種はほかの種に押し出されない",
          [t["kind"] for t in rivalry.topics_of(bucket)] == ["cleanup", "lost", "taken", "intro"]
          and rivalry.next_topic(bucket)["kind"] == "intro",
          rivalry.topics_of(bucket))
    rivalry.push_topic(bucket, rivalry.TOPIC_TAKEN, "依頼2", 2, 2)
    check("初対面のほかは上限まで（新しい順）",
          [t["kind"] for t in rivalry.topics_of(bucket)] == ["taken", "cleanup", "intro"],
          rivalry.topics_of(bucket))
    rivalry.taken_of(bucket)["5"] = {"area": "0", "day": 100, "title": "依頼5"}
    check("当日の決着は噂になる", [q for q, _row, _ago in rivalry.rumors_in(bucket, "0", 100, 90)]
          == ["5"])
    check("日数 0 なら当日の決着も噂にしない", rivalry.rumors_in(bucket, "0", 100, 0) == [])
    pattern =module.suffix_pattern(module.TARGET_SUFFIX)
    marked = "古城（北）の亡霊" + rivalry.format_text(module.TARGET_SUFFIX, name="冒険者11", days=12)
    check("添え字だけ剥がす（題名の括弧は残す）", pattern.sub("", marked) == "古城（北）の亡霊",
          pattern.sub("", marked))


def scene_draw():
    print("[現れる]")
    talk_affinity.reset()
    module, ctx = fresh_mod()
    app = make_world(cleared=0)
    use(app)
    open_board(ctx, app)
    check("掲示板を開いてもライバルは現れない", bucket_of(module, app).get("rival") is None)
    check("ライバルが居なければ会話の上限に口を出さない",
          talk_affinity.ceiling(app, "11", 60) == (60, None))
    app.world.quests["81"] = quest("81", "1", "一件目", 10)
    finish_quest(ctx, module, app, "81")
    check("1件目では抽選しない", bucket_of(module, app).get("rival") is None)
    app.world.quests["82"] = quest("82", "1", "二件目", 10)
    finish_quest(ctx, module, app, "82")
    rival = bucket_of(module, app).get("rival") or {}
    check("2件目で抽選して当たる", rival.get("id") == "11", rival)
    check("最初は見下している", rival.get("stance") == 0, rival)
    check("ライバルとの会話で上げられるのは 30 まで",
          talk_affinity.ceiling(app, "11", 60) == (30, module.OWNER),
          talk_affinity.ceiling(app, "11", 60))
    check("ライバル以外には口を出さない", talk_affinity.ceiling(app, "12", 60) == (60, None))
    check("上限は狭めるだけ", talk_affinity.ceiling(app, "11", 20) == (20, None))

    module, ctx = fresh_mod(RIVAL_CHANCE_PERCENT=0)
    app = make_world(cleared=5)
    use(app)
    for qid in ("83", "84", "85"):
        app.world.quests[qid] = quest(qid, "1", "依頼" + qid, 10)
        finish_quest(ctx, module, app, qid)
    check("外れ続ければ現れない", bucket_of(module, app).get("rival") is None)
    module.RIVAL_CHANCE_PERCENT = 100
    app.world.quests["86"] = quest("86", "1", "依頼86", 10)
    finish_quest(ctx, module, app, "86")
    check("外れた後も次の片付けでまた引く", (bucket_of(module, app).get("rival") or {}).get("id") == "11")
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_intro():
    print("[登場の語り]")
    module, ctx, app = ready()
    rival = bucket_of(module, app)["rival"]
    check("文型の語りが出る（LLM 切）", any("値踏み" in t for t in app.texts), app.texts)
    check("二つ名が無ければ活躍の噂", "活躍の噂" in rival.get("intro", ""), rival.get("intro"))
    check("理由も文型で入る", "格の違い" in (rival.get("reason") or ""), rival.get("reason"))
    before = len(app.texts)
    open_board(ctx, app)
    check("語りは1度だけ", not any("値踏み" in t for t in app.texts[before:]), app.texts[before:])

    # 317 の二つ名があれば使う。317 の控えは周回（世界×主人公）ごとなので周回の鍵で読む。
    # 世界名だけの控えは読まない（移すのは 317。移す前に読むと前の主人公の名を使いうる）。
    # 控えのフォルダは `fresh_mod` が消すので、当て直した後に作る。
    folder = os.path.join(STATE_DIR, "reputation")
    module, ctx = fresh_mod()
    app = make_world()
    use(app)
    os.makedirs(folder, exist_ok=True)
    with io.open(os.path.join(folder, state.world_filename(state.world_key(app))), "w",
                 encoding="utf-8") as fh:
        json.dump({"epithet": {"epithet": "前の主人公の名"}}, fh, ensure_ascii=False)
    appear(ctx, module, app)
    rival = bucket_of(module, app)["rival"]
    check("世界名だけの 317 の控えは読まない",
          "前の主人公の名" not in rival.get("intro", ""), rival.get("intro"))
    module, ctx = fresh_mod()
    app = make_world()
    use(app)
    os.makedirs(folder, exist_ok=True)
    with io.open(os.path.join(folder, state.world_filename(state.playthrough_key(app))), "w",
                 encoding="utf-8") as fh:
        json.dump({"epithet": {"epithet": "秩序の剣"}}, fh, ensure_ascii=False)
    appear(ctx, module, app)
    rival = bucket_of(module, app)["rival"]
    check("二つ名を語りに使う", "「秩序の剣」の二つ名" in rival.get("intro", ""), rival.get("intro"))

    # LLM が書いた語りと理由
    module, ctx = fresh_mod(INTRO_USE_LLM=True)
    asked = []

    def fake_ask(ctx_, name, messages, **kw):
        asked.append(messages[0]["content"])
        return {"narration": "掲示板の前で、冒険者11が鼻で笑った。「噂ほどじゃなさそうだな」",
                "reason": "噂ばかり先行する新顔に格の違いを見せつけたいから"}

    saved = (module.llm.ask, module.llm.create_structure)
    module.llm.ask = fake_ask
    module.llm.create_structure = lambda *a, **k: object()
    try:
        app = make_world()
        use(app)
        appear(ctx, module, app)
        rival = bucket_of(module, app)["rival"]
        check("LLM に1回だけ頼む", len(asked) == 1, len(asked))
        check("頼み文に人物の性格", asked and "負けず嫌い" in asked[0], asked[:1])
        check("頼み文に功績の文", asked and "灰の狼の群れを退けた" in asked[0], asked[:1])
        check("LLM の語りが出る", any("鼻で笑った" in t for t in app.texts), app.texts)
        check("理由の「から」を落とす",
              rival.get("reason") == "噂ばかり先行する新顔に格の違いを見せつけたい", rival.get("reason"))
        note = notes_for(app, "11")
        check("理由が本人に渡る",
              note and "理由は、噂ばかり先行する新顔に格の違いを見せつけたいから。" in note, note)

        # 語りは物語欄と控えだけなので長くても捨てない。理由は全文を控え、会話に入れるときだけ切る。
        long_intro = "掲示板の前で、冒険者11が鼻で笑った。" + "古びた外套の裾を払い、値踏みするように眺めた。" * 15
        long_reason = "噂ばかり先行する新顔に、" + "この街で長く積み上げてきた" * 16 +"格の違いを見せつけたい"
        module.llm.ask = lambda *a, **k: {"narration": long_intro, "reason": long_reason + "から"}
        module, ctx = fresh_mod(INTRO_USE_LLM=True)
        app = make_world()
        use(app)
        appear(ctx, module, app)
        rival = bucket_of(module, app)["rival"]
        check("300 字を超える語りも捨てずに出す",
              len(long_intro) > 300 and rival.get("intro") == long_intro and long_intro in app.texts, len(long_intro))
        check("80 字を超える理由も全文を控える",
              len(long_reason) > 80 and rival.get("reason") == long_reason, rival.get("reason"))
        note = notes_for(app, "11") or ""
        check("会話に入れる理由は上限（80 字）で切る",
              long_reason[:module.REASON_CHARS] + "…" in note and long_reason not in note, note)
        with i18n.override("en"):
            note = notes_for(app, "11") or ""
            check("英語の会話では英語の上限（200 字）で切る",
                  len(long_reason) > module.REASON_CHARS_BY_LANGUAGE["en"]
                  and long_reason[:module.REASON_CHARS_BY_LANGUAGE["en"]] + "…" in note
                  and long_reason not in note, note)
        # 表に無い言語は英語の上限と英語のつなぎ（TECH.md §5.17。前の版は上限が日本語の 80 字だった）
        with i18n.override("zh-Hant"):
            note = notes_for(app, "11") or ""
            check("表に無い言語の会話では英語の上限（200 字）で切る",
                  long_reason[:module.REASON_CHARS_BY_LANGUAGE["en"]] + "…" in note, note)
        check("つなぎの表: 日本語の空文字も引ける（t.pick の _empty）",
              module.t.pick(module.NOTE_JOINERS, _lang="ja", _empty=True) == ""
              and module.t.pick(module.NOTE_JOINERS, _lang="zh-Hant", _empty=True) == " "
              and module.t.pick(module.ITEM_JOINERS, _lang="zh-Hant") == ", ")
        module.llm.ask = lambda *a, **k: {"narration": "x" * (module.INTRO_RUNAWAY_CHARS + 1), "reason": "r"}
        module, ctx = fresh_mod(INTRO_USE_LLM=True)
        app = make_world()
        use(app)
        appear(ctx, module, app)
        check("暴走した語りだけは文型に降りる", "値踏み" in bucket_of(module, app)["rival"].get("intro", ""),
              bucket_of(module, app)["rival"].get("intro", "")[:80])

        module.llm.ask = lambda *a, **k: None
        module, ctx = fresh_mod(INTRO_USE_LLM=True)
        app = make_world()
        use(app)
        appear(ctx, module, app)
        check("LLM が返らなければ文型", "値踏み" in bucket_of(module, app)["rival"].get("intro", ""))
        check("例外が無い", not ctx.errors, ctx.errors)
    finally:
        # `module.llm` はローダのモジュールそのもの。後の場面に持ち越さない。
        module.llm.ask, module.llm.create_structure = saved


def scene_aim():
    print("[狙う・掲示板]")
    module, ctx, app = ready()
    open_board(ctx, app)
    bucket = bucket_of(module, app)
    target = bucket.get("target") or {}
    check("その街の手の届く依頼を狙う", target.get("quest") == "1", target)
    check("期限は 20〜40 日後", 120 <= target.get("due_day", 0) <= 140, target)
    texts = board_texts(app)
    check("狙われた依頼に添え字", texts[0].startswith("古城（北）の亡霊（冒険者11が狙っている"), texts)
    redraw(ctx, app)
    check("描き直しても添え字は1つ", board_texts(app)[0].count("が狙っている") == 1, board_texts(app))
    check("狙いを知らせる文が出る", any("目を付けた" in t for t in app.texts), app.texts)
    check("名前の前は「冒険者の」", any(t.startswith("冒険者の冒険者11が、掲示板の") for t in app.texts), app.texts)
    before = len(app.texts)
    open_board(ctx, app)
    check("知らせる文は1度だけ", len(app.texts) == before, app.texts[before:])
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_english():
    print("[英語の画面]")
    with i18n.override("en"):
        module, ctx, app = ready()
        check("文型の語りが英語で出る",
              any("is sizing up" in t and "rumors of 検査の主人公's exploits" in t for t in app.texts), app.texts)
        reason = bucket_of(module, app)["rival"].get("reason") or ""
        # 理由はライバル本人の会話（ゲームの英語のプロンプト）に渡るので、英語表示では英語の文（TECH.md §5.3）
        check("本人に渡す理由は英語の文", reason == "you heard rumors of 検査の主人公's exploits and want to show who is better",
              reason)
        open_board(ctx, app)
        texts = board_texts(app)
        check("添え字が英語で付く（題名との間に空白）",
              texts[0].startswith("古城（北）の亡霊 (冒険者11 is after it, "), texts)
        redraw(ctx, app)
        check("描き直しても英語の添え字は1つ", board_texts(app)[0].count("is after it") == 1, board_texts(app))
        check("狙いを知らせる文が英語で出る",
              any(t.startswith("The adventurer 冒険者11 seems to have set eyes on") for t in app.texts), app.texts)
        # 「受けて立つ」はローダの文言。MOD の翻訳表で引くと日本語のまま出る
        reckoning = module_part(module, "reckoning").Reckoning
        labels = [label for label, _fn in reckoning.options(object.__new__(reckoning), app, {"data": {}})]
        check("対決の選択肢が全部英語で出る",
              labels == ["Accept the challenge", "Promise to atone for your crimes", "Give yourself up"], labels)
    redraw(ctx, app)
    texts = board_texts(app)
    check("日本語に戻すと英語の添え字を剥がして原文の添え字を付ける",
          texts[0].startswith("古城（北）の亡霊（冒険者11が狙っている") and "is after it" not in texts[0], texts)
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_english_prompts():
    print("[英語のプロンプト（ゲームの英語の会話のプロンプトに入る文。TECH.md §5.3）]")
    from instantale_modloader import arrivals
    arrivals.reset()
    guild = Facility("g0", "guild", "始まりの会館")
    # 英語の世界のゲームは英語のモジュールの第一声の関数を呼ぶ。窓口はそちらにも包みを立て、`call.lang` に "en" を渡す
    english_name = "scripts.llm.english.llm_manager"
    english_module = types.ModuleType(english_name)
    english_module.conversation_starter = lambda messages, *a, **k: "en"
    sys.modules[english_name] = english_module
    with i18n.override("en"):
        try:
            module, ctx, app = ready()
        finally:
            sys.modules.pop(english_name, None)
        check("訳を引く印の原文が設定の既定値と同じ",
              all(module.PROMPT_SETTING_DEFAULTS[name] == getattr(module, name) for name in module.PROMPT_SETTING_DEFAULTS))
        chosen = arrive(ctx, app, guild)
        line = opening(ctx, app, target=english_name + ":conversation_starter") if chosen else ""
        check("英語: 第一声の状況と用件", line == (
            "<Situation: You spotted 検査の主人公, who had just come into 始まりの会館, and called out to them first. "
            "Your business: to introduce yourself to 検査の主人公 for the first time, as their rival. "
            "Say the first line that stops them>"), line)
        open_board(ctx, app)
        note = notes_for(app, "11") or ""
        check("英語: 本人に理由・勝敗・態度・狙いを英語の文で（空白でつなぐ）", note.startswith(
            "As a fellow adventurer, you see 検査の主人公 as a rival. "
            "Your reason: you heard rumors of 検査の主人公's exploits and want to show who is better. "
            "In the race for quests so far, you have finished first 0 time(s), and 検査の主人公 0 time(s). "
            "You look down on 検査の主人公 as beneath you")
            and " You are currently after \"古城（北）の亡霊\" and intend to finish it within about " in note, note)
        check("英語: 日本語の文は入らない", "あなた" not in note and "。" not in note, note)
        elapse(ctx, app, 45)
        note = notes_for(app, "11") or ""
        check("英語: 最近の取り合い", "Recent races for quests: you finished \"古城（北）の亡霊\" first." in note, note)
        rumor = notes_for(app, "10") or ""
        check("英語: 住人の噂", rumor.startswith(
            "In this land, there is a rumor that the adventurer 冒険者11 finished \"古城（北）の亡霊\" ("), rumor)
        saved = module.RIVAL_NOTE
        module.RIVAL_NOTE = "手で書いた{player}の文。"
        try:
            check("英語: 手で書いた設定の文は書いたまま", (notes_for(app, "11") or "").startswith("手で書いた検査の主人公の文。"))
        finally:
            module.RIVAL_NOTE = saved
    note = notes_for(app, "11") or ""
    check("日本語に戻すと日本語の文", note.startswith("あなたは同じ冒険者として検査の主人公を張り合う相手と見ている。"), note)
    check("例外が無い", not ctx.errors, ctx.errors)


class _Owner:
    def superseded(self):
        return False


def scene_reserved_and_story():
    print("[主人公だけの依頼と、id の重なるストーリークエスト]")
    from instantale_modloader import quest_claims
    quest_claims.reset()
    module, ctx, app = ready()
    quest_claims.declare_reserved("road", _Owner(), lambda app_: ["1"])
    open_board(ctx, app)
    check("主人公だけの依頼は狙わない", (bucket_of(module, app).get("target") or {}).get("quest") != "1",
          bucket_of(module, app).get("target"))
    quest_claims.reset()
    module, ctx, app = ready()
    open_board(ctx, app)
    check("前提: 依頼1を狙っている", bucket_of(module, app)["target"]["quest"] == "1", bucket_of(module, app)["target"])
    count = len(app.texts)
    story = quest("1", "0", "物語の一幕", 30, kind="story_quest")
    app.current_quest_data = story

    def finish(self):
        app.current_quest_data = None

    ctx.hook("__main__:QuestEndManager.execute")(finish, QuestEnd(app))
    check("id が同じストーリークエストを片付けても、狙いは残る", (bucket_of(module, app)["target"] or {}).get("quest") == "1",
          bucket_of(module, app)["target"])
    check("  勝ちにもならない", app.texts[count:] == [], app.texts[count:])
    check("例外なし", not ctx.errors, ctx.errors)


def scene_urgent():
    print("[急ぎの依頼を先に狙う・窓口 quest_claims]")
    from instantale_modloader import quest_claims
    quest_claims.reset()
    module, ctx, app = ready()
    urgent = [{"quest": "5", "area": "1", "why": "疫病（悪化）"}]
    quest_claims.declare_urgent("events", _Owner(), lambda app_: urgent)
    open_board(ctx, app)
    target = bucket_of(module, app).get("target") or {}
    check("いる街ではなく、急ぎの依頼（よその街）を狙う", target.get("quest") == "5"
          and target.get("area") == "1", target)
    check("いる街の掲示板には添え字が付かない", not any("が狙っている" in t for t in board_texts(app)),
          board_texts(app))
    rows = quest_claims.claims(app)
    check("狙っている依頼を窓口に置く", [(r["quest"], r["state"], r["by"]) for r in rows]
          == [("5", quest_claims.AIMING, "冒険者11")], rows)
    elapse(ctx, app, 45)
    done = quest_claims.claim_of(app, "5")
    check("片付けたら片付けた行になる（名前つき）", done and done["state"] == quest_claims.DONE
          and done["by"] == "冒険者11", done)
    import threading
    import time
    worlds = module._store()["worlds"]
    held, release = threading.Event(), threading.Event()

    def hold_lock():
        with worlds.lock:                   # 別のスレッドが控えを書いている最中
            held.set()
            release.wait(5)

    holder = threading.Thread(target=hold_lock)
    holder.start()
    held.wait(5)
    started = time.monotonic()
    copied = quest_claims.claim_of(app, "5")
    release.set()
    holder.join(5)
    check("ほかのスレッドが錠を持っていても待たず、前の写しで答える", time.monotonic() - started < 1
          and copied and copied["state"] == quest_claims.DONE, copied)
    check("例外が無い", not ctx.errors, ctx.errors)

    quest_claims.reset()
    module, ctx, app = ready()
    quest_claims.declare_urgent("events", _Owner(), lambda app_: [{"quest": "4", "area": "0", "why": "x"}])
    open_board(ctx, app)
    target = bucket_of(module, app).get("target") or {}
    check("手の届かない急ぎは狙わず、いつもの狙いに戻る", target.get("quest") == "1", target)

    quest_claims.reset()
    module, ctx, app = ready(URGENT_FIRST=False)
    quest_claims.declare_urgent("events", _Owner(), lambda app_: urgent)
    open_board(ctx, app)
    target = bucket_of(module, app).get("target") or {}
    check("切れば急ぎを見ない", target.get("quest") == "1", target)
    quest_claims.reset()


def scene_skip_conversation_quest():
    print("[会話から作った依頼は狙わない]")
    # 301 の控えは周回（世界×主人公）の鍵の下を読む。世界名だけの鍵の分は読まない
    # （移すのは 301。依頼の id は作り直した周回で振り直されるので、前の主人公の分かもしれない）。
    clients = os.path.join(STATE_DIR, "quest_clients.json")
    module, ctx = fresh_mod()
    app = make_world()
    use(app)
    os.makedirs(STATE_DIR, exist_ok=True)
    with io.open(clients, "w", encoding="utf-8") as fh:
        json.dump({state.world_key(app): {"1": {"npc_id": "10", "npc_name": "依頼人"}}},
                  fh, ensure_ascii=False)
    appear(ctx, module, app)
    open_board(ctx, app)
    target = bucket_of(module, app).get("target")
    check("世界名だけの鍵の 301 の控えは読まない", target is not None, target)
    module, ctx = fresh_mod()
    app = make_world()
    use(app)
    os.makedirs(STATE_DIR, exist_ok=True)
    with io.open(clients, "w", encoding="utf-8") as fh:
        json.dump({state.playthrough_key(app): {"1": {"npc_id": "10", "npc_name": "依頼人"}}},
                  fh, ensure_ascii=False)
    appear(ctx, module, app)
    open_board(ctx, app)
    target = bucket_of(module, app).get("target")
    check("301 の依頼しか届かないので狙わない", target is None, target)


def scene_kept_off():
    print("[掲示板に出さない依頼（窓口 board）は狙わない・隠さない]")
    # 336 の裏の仕事のように、他の MOD がギルドの掲示板から隠して自分の入口で受けさせる依頼。
    quest_board.reset()
    try:
        quest_board.declare_kept_off("336_test", None, lambda app: ["1"])
        module, ctx = fresh_mod()
        app = make_world()
        use(app)
        appear(ctx, module, app)
        open_board(ctx, app)
        target = bucket_of(module, app).get("target")
        check("窓口に置かれた依頼しか届かないので狙わない", target is None, target)
        check("例外が無い", not ctx.errors, ctx.errors)

        # 窓口ができる前に片付けたことにしていた依頼（台帳に残っている）は、隠さず数からも引かない
        quest_board.reset()
        module, ctx, app = ready()
        open_board(ctx, app)
        elapse(ctx, app, 45)
        bucket = bucket_of(module, app)
        check("（前提）窓口が無ければ片付ける", "1" in bucket.get("taken", {}), bucket.get("taken"))
        quest_board.declare_kept_off("336_test", None, lambda app: ["1"])
        open_board(ctx, app)
        check("台帳に残っていても隠さない", any(t.startswith("古城") for t in board_texts(app)),
              board_texts(app))
        check("未完了の数から引かない", active_count(ctx, app) == 2, active_count(ctx, app))

        # 狙っていた依頼が後から窓口に置かれたら、狙いを取り下げる
        quest_board.reset()
        module, ctx, app = ready()
        open_board(ctx, app)
        check("（前提）狙っている", (bucket_of(module, app).get("target") or {}).get("quest") == "1",
              bucket_of(module, app).get("target"))
        quest_board.declare_kept_off("336_test", None, lambda app: ["1"])
        elapse(ctx, app, 1)
        check("窓口に置かれたら狙いを取り下げる", bucket_of(module, app).get("target") is None,
              bucket_of(module, app).get("target"))
        check("例外が無い（取り下げ）", not ctx.errors, ctx.errors)
    finally:
        quest_board.reset()


def scene_taken():
    print("[先を越す]")
    module, ctx, app = ready()
    open_board(ctx, app)
    check("掲示板を開いた時点の未完了は2件", active_count(ctx, app) == 2, active_count(ctx, app))
    elapse(ctx, app, 45)
    bucket = bucket_of(module, app)
    check("ライバルが片付けた", "1" in bucket.get("taken", {}), bucket)
    check("依頼の status は書かない", app.world.quests["1"]["config"]["status"] == "incomplete")
    check("Lv が上がる（実行時）", app.world.characters["11"].experience_level == 29)
    check("Lv が上がる（素データ）", app.save_data_dict["npcs"]["11"]["experience_level"] == 29)
    check("勝ち数", bucket["score"]["rival"] == 1, bucket["score"])
    check("取り合いの記録", bucket["history"][0]["outcome"] == "rival", bucket["history"])
    open_board(ctx, app)
    check("掲示板から消える", not any(t.startswith("古城") for t in board_texts(app)), board_texts(app))
    check("未完了の数から引く", active_count(ctx, app) == 1, active_count(ctx, app))
    check("先を越された文が出る", any("剥がされている" in t for t in app.texts), app.texts)
    before = len(app.texts)
    open_board(ctx, app)
    check("先を越された文は1度だけ", not any("剥がされている" in t for t in app.texts[before:]),
          app.texts[before:])
    check("間を置く間は次を狙わない", bucket.get("target") is None, bucket.get("target"))
    elapse(ctx, app, 10)
    check("間が明けても、届かない依頼（竜の巣 70）しか無ければ狙わない",
          bucket.get("target") is None, bucket.get("target"))
    app.world.quests["6"] = quest("6", "0", "街道の盗賊", 35)
    elapse(ctx, app, 1)
    check("届く依頼が出れば次を狙う", (bucket.get("target") or {}).get("quest") == "6",
          bucket.get("target"))
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_failure():
    print("[しくじる]")
    module, ctx, app = ready(roll=0.99)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    bucket = bucket_of(module, app)
    check("外れたら依頼は残る", "1" not in bucket.get("taken", {}), bucket.get("taken"))
    check("休みに入る", bucket.get("away_until") == 175, bucket.get("away_until"))
    check("Lv は上がらない", app.world.characters["11"].experience_level == 28)
    open_board(ctx, app)
    check("休みの間は狙わない", bucket.get("target") is None, bucket.get("target"))
    check("しくじった文が出る", any("しくじって" in t for t in app.texts), app.texts)
    note = notes_for(app, "11")
    check("本人は怪我を知っている", note and "怪我" in note, note)
    check("本人はしくじった依頼を覚えている",
          note and "「古城（北）の亡霊」はあなたがしくじった" in note, note)

    # 休み明けに同じ依頼を狙い直して片付けた。しくじりの記録は残さない。
    module, ctx, app = ready(roll=0.99)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    bucket = bucket_of(module, app)
    check("しくじりを控える", (bucket.get("failure") or {}).get("quest") == "1", bucket.get("failure"))
    module._store()["rng"].value = 0.0      # 次は成功させる
    elapse(ctx, app, 200)      # 休み明け。狙い直す
    elapse(ctx, app, 60)       # 期限が来て片付ける
    bucket = bucket_of(module, app)
    check("同じ依頼を後で片付けた", "1" in bucket.get("taken", {}), bucket.get("taken"))
    check("片付けたらしくじりの記録を消す", bucket.get("failure") is None, bucket.get("failure"))
    app.texts[:] = []
    open_board(ctx, app)
    check("掲示板でしくじった文を出さない", not any("しくじって" in t for t in app.texts), app.texts)

    # 前の版の控え（片付けた依頼にしくじりの記録が残っている）でも、しくじりは知らせない。
    rivalry = sys.modules[MOD_NAME + ".rivalry"]
    stale = {"taken": {"1": {"area": "0", "title": "t", "day": 1, "told": True}},
             "failure": {"quest": "1", "area": "0", "title": "t", "day": 1, "told": False}}
    check("前の版の控えでも、片付けた依頼のしくじりは知らせない", rivalry.untold_in(stale, "0") == [],
          rivalry.untold_in(stale, "0"))

    module, ctx, app = ready(roll=0.99, FAILURE_ENABLED=False)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    check("切れば必ず片付ける", "1" in bucket_of(module, app).get("taken", {}))


def scene_player_wins():
    print("[先取り・態度]")
    module, ctx, app = ready()
    open_board(ctx, app)
    note = notes_for(app, "11")
    check("初めは見下す文", note and "見下していて" in note, note)
    finish_quest(ctx, module, app, "1")
    bucket = bucket_of(module, app)
    check("プレイヤーの勝ち", bucket["score"]["player"] == 1, bucket["score"])
    check("狙いは消える", bucket.get("target") is None)
    check("先に片付けた文が出る", any("先に片付けた" in t for t in app.texts), app.texts)
    check("1勝で態度が1段和らぐ", bucket["rival"]["stance"] == 1, bucket["rival"])
    check("和らいだことを知らせる", any("棘が抜けた" in t for t in app.texts), app.texts)
    note = notes_for(app, "11")
    check("一目置く文に替わる", note and "認め始めていて" in note and "見下して" not in note, note)
    check("本人は先を越された依頼を覚えている",
          note and "「古城（北）の亡霊」は検査の主人公に先を越された" in note, note)
    before = len(app.texts)
    open_board(ctx, app)
    check("和らいだ知らせは繰り返さない", not any("棘が抜けた" in t for t in app.texts[before:]),
          app.texts[before:])
    elapse(ctx, app, 45)
    check("片付いた依頼は取られない", "1" not in bucket.get("taken", {}))

    print("[尻拭い]")
    module, ctx, app = ready(roll=0.99)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    check("ライバルがしくじった", (bucket_of(module, app).get("failure") or {}).get("quest") == "1")
    finish_quest(ctx, module, app, "1")
    bucket = bucket_of(module, app)
    check("尻拭いの文が出る", any("代わりに片付けた" in t for t in app.texts), app.texts)
    check("尻拭いで1段和らぐ", bucket["rival"]["stance"] == 1, bucket["rival"])
    check("和らいだことを知らせる", any("棘が抜けた" in t for t in app.texts), app.texts)
    check("先取りには数えない", bucket["score"]["player"] == 0, bucket["score"])
    note = notes_for(app, "11")
    check("本人は尻拭いされたことを覚えている",
          note and "「古城（北）の亡霊」はあなたがしくじった後、検査の主人公に片付けられた" in note, note)
    app.world.quests["1"]["config"]["status"] = "incomplete"
    finish_quest(ctx, module, app, "1")
    check("1つのしくじりにつき1度だけ", bucket["rival"]["stance"] == 1, bucket["rival"])

    module, ctx, app = ready(roll=0.99, CLEANUP_SOFTENS=False)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    finish_quest(ctx, module, app, "1")
    bucket = bucket_of(module, app)
    check("切れば尻拭いでは和らがない", bucket["rival"]["stance"] == 0, bucket["rival"])
    check("切っても尻拭いの文は出る", any("代わりに片付けた" in t for t in app.texts), app.texts)

    print("[掲示板の経路で和らいだ知らせ]")
    module, ctx, app = ready()
    open_board(ctx, app)
    app.world.quests["1"]["config"]["status"] = "completed"   # 依頼の終わりの包みを通らずに片付いた
    elapse(ctx, app, 1)
    bucket = bucket_of(module, app)
    check("先取りに数える", bucket["score"]["player"] == 1 and bucket["rival"]["stance"] == 1,
          bucket["score"])
    check("知らせはまだ出していない印のまま", bucket["rival"]["stance_told"] is False, bucket["rival"])
    open_board(ctx, app)
    check("次に掲示板を開いたときに知らせる", any("棘が抜けた" in t for t in app.texts), app.texts)

    print("[会話で和らぐ]")
    module, ctx, app = ready()
    app.world.characters["11"].relationship = {"player": {"affinity": 65}}
    note = notes_for(app, "11")
    bucket = bucket_of(module, app)
    check("好感度 65 で2段", bucket["rival"]["stance"] == 2, bucket["rival"])
    check("会話の文にすぐ効く", note and "対等な好敵手" in note, note)
    check("会話の最中には知らせない", not any("格下とは見ていない" in t for t in app.texts))
    open_board(ctx, app)
    check("次に掲示板を開いたときに知らせる", any("格下とは見ていない" in t for t in app.texts),
          app.texts)
    app.world.characters["11"].relationship = {"player": {"affinity": 0}}
    notes_for(app, "11")
    check("好感度が下がっても段は戻らない", bucket["rival"]["stance"] == 2)


def scene_party():
    print("[同行]")
    module, ctx, app = ready()
    open_board(ctx, app)
    app.game_variables["party"].append("11")
    elapse(ctx, app, 5)
    bucket = bucket_of(module, app)
    check("仲間になったら狙いを取り下げる", bucket.get("target") is None, bucket.get("target"))
    check("ライバルはそのまま", (bucket.get("rival") or {}).get("id") == "11")
    check("同行中は噂を足さない", notes_for(app, "10") is None)


def scene_gone():
    print("[居なくなる]")
    module, ctx, app = ready()
    open_board(ctx, app)
    elapse(ctx, app, 45)
    check("死ぬ前に依頼を1件片付けている", "1" in bucket_of(module, app)["taken"])
    check("片付けた依頼に名前を残す", bucket_of(module, app)["taken"]["1"].get("by") == "冒険者11")
    app.world.characters["11"].config["is_dead"] = True
    elapse(ctx, app, 1)
    bucket = bucket_of(module, app)
    check("死んだら台帳を空にする", bucket.get("rival") is None and bucket["score"]["rival"] == 0
          and bucket["history"] == [], bucket)
    check("片付けた依頼は残す", "1" in bucket["taken"], bucket["taken"])
    open_board(ctx, app)
    check("掲示板には戻らない", not any(t.startswith("古城") for t in board_texts(app)), board_texts(app))
    rumor = notes_for(app, "10")
    check("ライバルが居なくても噂は残る", rumor and "冒険者11" in rumor, rumor)
    app.world.quests["87"] = quest("87", "1", "依頼87", 10)
    finish_quest(ctx, module, app, "87")
    rival = bucket_of(module, app).get("rival") or {}
    check("次の片付けで別の冒険者を引く", rival.get("id") in ("10", "12", "13"), rival)
    check("選び直しても片付けた依頼は残す", "1" in bucket_of(module, app)["taken"])
    rumor = notes_for(app, "12" if rival.get("id") != "12" else "10")
    check("噂は片付けた本人の名前のまま", rumor and "冒険者11" in rumor, rumor)


def scene_notes():
    print("[会話]")
    module, ctx, app = ready()
    open_board(ctx, app)
    note = notes_for(app, "11")
    check("本人に勝敗", note and "0回" in note, note)
    check("本人に狙い", note and "古城（北）の亡霊" in note, note)
    check("片付ける前は噂が無い", notes_for(app, "10") is None)
    elapse(ctx, app, 45)
    rumor = notes_for(app, "10")
    check("その街の住人に噂", rumor and "冒険者11" in rumor and "古城（北）の亡霊" in rumor, rumor)
    app.player.current_area = app.world.areas["1"]
    check("別の街では噂にしない", notes_for(app, "13") is None)


def scene_load():
    print("[ロード]")
    module, ctx, app = ready()
    open_board(ctx, app)
    elapse(ctx, app, 45)
    check("片付けた状態", "1" in bucket_of(module, app).get("taken", {}))
    # 片付ける前の日付のセーブを読んだ
    module, ctx = fresh_mod(keep_state=True)
    old = make_world(days=110)
    use(old)
    ctx.hook("__main__:InstantaleApp.load_game_new")(lambda self: None, old)
    redraw(ctx, old)
    bucket = bucket_of(module, old)
    check("後の出来事を忘れる", "1" not in bucket.get("taken", {}), bucket.get("taken"))
    check("記録も巻き戻す", bucket.get("history") == [], bucket.get("history"))
    check("忘れた決着が決めた「次に狙ってよい日」も忘れる", bucket.get("next_day") is None,
          bucket.get("next_day"))
    check("ライバルは残る", (bucket.get("rival") or {}).get("id") == "11")


def scene_store():
    print("[控え]")
    module, ctx, app = ready()
    open_board(ctx, app)
    key = state.playthrough_key(app)
    path = os.path.join(STATE_DIR, "rival_adventurer", state.world_filename(key))
    check("控えのファイル", os.path.isfile(path), path)
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    check("鍵の並び", list(data) == ["rival", "target", "taken", "failure", "score", "history",
                                    "topics", "away_until", "next_day", "declined", "redraw",
                                    "contest", "contests", "record", "next_contest_day", "stop",
                                    "asked", "others", "former"], list(data))
    check("ライバルの鍵の並び", list(data["rival"])[:4] == ["id", "name", "chosen_day", "stance"],
          list(data["rival"]))


def arrive(ctx, app, facility, area="0", other=None):
    """施設に着く。番号送りはローダの到着の関所が行う。

    `other` はほかの MOD の申し出 `(持ち主, 優先度)`。着いた最中に出す（関所は着くたびに申し出を空にする）。
    """
    from instantale_modloader import arrivals
    app.player.location = facility
    app.player.current_area = app.world.areas[area]
    app.buttons = []
    app.chosen = []
    if other is not None:
        arrivals.on(other[0], ctx, (arrivals.FACILITY,),
                    before=lambda call: arrivals.offer(call.app, other[0], other[1]))
    try:
        ctx.hook("__main__:MovePhaseManager.move_phase")(lambda self: None, Phase(app))
    finally:
        if other is not None:
            arrivals.off(other[0], (arrivals.FACILITY,))
    return app.chosen


def opening(ctx, app, npc_id="11", target="scripts.llm.llm_manager:conversation_starter"):
    """第一声の頼み文に渡る最後の1件。"""
    seen = {}
    ctx.hook(target)(
        lambda messages, *a, **k: seen.setdefault("messages", messages),
        [{"role": "user", "content": "<行動: 話しかける>"}], {}, app.player,
        app.world.characters[npc_id])
    return seen["messages"][-1]["content"]


def scene_approach():
    print("[ギルドで声をかける]")
    from instantale_modloader import arrivals
    arrivals.reset()
    guild = Facility("g0", "guild", "始まりの会館")
    inn = Facility("i0", "inn", "灯り亭")
    module, ctx, app = ready()
    check("初対面の種がある", [t["kind"] for t in bucket_of(module, app)["topics"]] == ["intro"])
    check("宿では声をかけない", not arrive(ctx, app, inn))
    chosen = arrive(ctx, app, guild)
    check("ギルドに入ると声をかける", len(chosen) == 1 and chosen[0][0].character_id == "11"
          and chosen[0][1] == "冒険者11", chosen)
    # 第一声の文の言語は窓口が渡すリクエストの言語（`call.lang`）で選ぶ（画面の言語ではない）。話題の文も同じ言語
    reserved = arrivals._openings()[module.OWNER]["text"]
    english_line = reserved(types.SimpleNamespace(app=app, lang="en"))
    check("英語のプロンプトの第一声は英語の文と英語の話題（画面が日本語でも）",
          english_line.startswith("<Situation: You spotted ")
          and "Your business: to introduce yourself to " in english_line and "名乗り" not in english_line,
          english_line)
    with i18n.override("en"):
        japanese_line = reserved(types.SimpleNamespace(app=app, lang="ja"))
    check("日本語のプロンプトの第一声は日本語（画面が英語でも）",
          "あなたの方から声をかけた" in japanese_line and "名乗りを上げに来た" in japanese_line, japanese_line)
    line = opening(ctx, app)
    check("第一声はライバルの方から", "あなたの方から声をかけた" in line and "名乗りを上げに来た" in line,
          line)
    check("読み替えは1回だけ", opening(ctx, app) == "<行動: 話しかける>")
    check("種は1回で使い切る", bucket_of(module, app)["topics"] == [])
    check("種が無ければ声をかけない", not arrive(ctx, app, guild))
    check("ほかの人との会話の第一声は変えない", opening(ctx, app, "10") == "<行動: 話しかける>")

    open_board(ctx, app)
    finish_quest(ctx, module, app, "1")
    chosen = arrive(ctx, app, guild)
    check("先を越されたら言いに来る", len(chosen) == 1, chosen)
    line = opening(ctx, app)
    check("用件は先を越された依頼", "古城（北）の亡霊" in line and "先に片付けられ" in line, line)

    print("[声をかけない・譲る]")
    module, ctx, app = ready()
    check("ライバルの居ない街のギルドでは声をかけない",
          not arrive(ctx, app, Facility("g1", "guild", "灰の会館"), area="1"))
    check("優先度の高いほかの申し出には譲る",
          not arrive(ctx, app, guild, other=("someone_else", 20)))
    check("譲ったら種は残る", [t["kind"] for t in bucket_of(module, app)["topics"]] == ["intro"])
    chosen = arrive(ctx, app, guild, other=("300_event_facility_arrival", 0))
    check("300 の申し出には勝つ", len(chosen) == 1, chosen)
    check("勝った後も申し出は残す（300 が後から確かめても譲る）",
          arrivals.winner(app) == "354_rival_adventurer", arrivals.offers(app))

    print("[声かけの取りこぼし]")
    module, ctx, app = ready()
    bucket_of(module, app)["rival"]["intro"] = ""
    check("登場の語りが書けるまで声をかけない", not arrive(ctx, app, guild))
    bucket_of(module, app)["rival"]["intro"] = "語り"

    def boom(function, choice_text=""):
        raise RuntimeError("phase machine said no")

    app.process_choice = boom
    arrive(ctx, app, guild)
    check("会話を始められなければ種は残る",
          [t["kind"] for t in bucket_of(module, app)["topics"]] == ["intro"],
          bucket_of(module, app)["topics"])
    del app.process_choice
    ctx.errors[:] = []
    arrive(ctx, app, guild)
    check("第一声の前は種を残す", [t["kind"] for t in bucket_of(module, app)["topics"]] == ["intro"],
          bucket_of(module, app)["topics"])
    # 第一声の予約はローダの窓口 `arrivals.opening` が持つ。期限を過ぎたことにする
    arrivals._openings()[module.OWNER]["at"] -= module.APPROACH_TTL + 1
    check("印が古ければ第一声は変えない", opening(ctx, app) == "<行動: 話しかける>")
    check("第一声を読み替えられなければ種は残る",
          [t["kind"] for t in bucket_of(module, app)["topics"]] == ["intro"],
          bucket_of(module, app)["topics"])

    app.world.characters["11"].config["is_dead"] = True
    arrive(ctx, app, guild)
    key = module._store()["worlds"].playthrough(app)
    path = os.path.join(STATE_DIR, "rival_adventurer", state.world_filename(key))
    with io.open(path, encoding="utf-8") as fh:
        check("居なくなったら台帳を書く（声かけの経路でも）", json.load(fh)["rival"] is None)

    module, ctx, app = ready(APPROACH_CHANCE_PERCENT=0)
    check("確率 0 なら声をかけない", not arrive(ctx, app, guild))
    module, ctx, app = ready()
    check("声をかける確率の既定は 30%", module.APPROACH_CHANCE_PERCENT == 30, module.APPROACH_CHANCE_PERCENT)
    module._store()["rng"].value = 0.30
    check("抽選に外れたら声をかけない", not arrive(ctx, app, guild))
    module._store()["rng"].value = 0.29
    check("外れた種は残り、次に入ったときに当たれば声をかける", arrive(ctx, app, guild))
    module, ctx, app = ready()
    app.game_variables["party"].append("11")
    check("仲間にしている間は声をかけない", not arrive(ctx, app, guild))
    arrivals.reset()


def scene_tool():
    print("[設定画面の部品]")
    spec = importlib.util.spec_from_file_location("rival_tool", os.path.join(MOD_DIR, "tool.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        declared = set(json.load(fh)["settings"])
    placed = set(tool.text_keys()) | set(tool.number_keys())
    check("全部の設定がどこかのタブに載る", declared == placed,
          (sorted(declared - placed), sorted(placed - declared)))
    check("文と数の振り分けが重ならない", not set(tool.text_keys()) & set(tool.number_keys()))
    check("見本に仮の値が入る", tool.sample_of("{name}が{title}") == "リオが古城の亡霊")
    check("知らない変数は残す", tool.sample_of("{nope}") == "{nope}")
    # 属性・添字つきの書き方（`{title.x}`）は AttributeError / TypeError になる。
    # 設定の欄に何を書かれても、見本も本番の文も落とさない。
    broken = ("{title.x}", "{nope.x}", "{title[x]}", "{days[0]}")
    check("見本は書き崩した文型でも落ちない",
          all(tool.sample_of(t) == "（{ } の対応が崩れています）" for t in broken),
          [tool.sample_of(t) for t in broken])
    check("本番の文型も書き崩した文型なら空にする",
          all(tool.rivalry.format_text(t, title="古城の亡霊", days=3) == "" for t in broken))
    check("欄の改行を落とす", tool.one_line("一行目\n二行目\n") == "一行目二行目")
    check("ライバル前の様子", "まだ現れていない" in tool.describe({"rival": None}))
    module, ctx, app = ready(roll=0.99)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    finish_quest(ctx, module, app, "1")
    text = tool.describe(bucket_of(module, app))
    check("様子に名前と態度", "冒険者11" in text and "1 一目置く" in text, text)
    check("様子に取り合いの記録", "しくじった後をプレイヤーが片付けた" in text, text)
    check("様子に話の種", "話の種: " in text and "尻拭いされた（「古城（北）の亡霊」）" in text, text)
    files = tool.modtool.state_files(STATE_DIR, tool.STATE_DIRNAME)
    check("様子の控えの一覧", len(files) == 1 and files[0][1].endswith(".json"), files)


def scene_redraw():
    print("[選び直す（設定画面）]")
    spec = importlib.util.spec_from_file_location("rival_tool", os.path.join(MOD_DIR, "tool.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    rivalry = tool.rivalry
    empty = rivalry.new_bucket()
    check("ライバルが居なければ名前は無く、印だけ立つ", rivalry.decline_rival(empty) is None
          and empty["redraw"] is True and empty["declined"] == [])

    module, ctx, app = ready()
    open_board(ctx, app)
    elapse(ctx, app, 45)
    check("片付けた状態", "1" in bucket_of(module, app).get("taken", {}))
    # 設定画面のボタンと同じ処理（ゲームは閉じている）
    files = tool.modtool.state_files(STATE_DIR, tool.STATE_DIRNAME)
    bucket = tool.modtool.read_json(files[0][1])
    name = rivalry.decline_rival(bucket)
    tool.modtool.write_json("", files[0][1], rivalry.order_bucket(bucket))
    written = tool.modtool.read_json(files[0][1])
    check("今のライバルを外し、二度と選ばない人に入れる", name == "冒険者11" and written["rival"] is None
          and written["declined"] == ["11"] and written["redraw"] is True, written)
    check("片付けた依頼は残す", "1" in written.get("taken", {}), written.get("taken"))
    check("様子の文に選び直しの印", "選び直す" in tool.describe(written)
          and "選び直した人（二度と選ばない）: 1人" in tool.describe(written), tool.describe(written))

    # ゲームを起動し直して読み込む（覚えていた中身は捨てる）
    delattr(sys, module.STORE_ATTR)
    module, ctx = fresh_mod(keep_state=True)
    again = make_world(days=200)
    use(again)
    ctx.hook("__main__:InstantaleApp.load_game_new")(lambda self: None, again)
    redraw(ctx, again)
    bucket = bucket_of(module, again)
    rival = bucket.get("rival") or {}
    check("読み込んだらすぐ別の冒険者を選ぶ", rival.get("id") not in (None, "11"), rival)
    check("選び直しの印は下ろす・外した人は覚えたまま", bucket.get("redraw") is False
          and bucket.get("declined") == ["11"], bucket)
    check("片付けた依頼はそのまま", "1" in bucket.get("taken", {}), bucket.get("taken"))
    check("初対面の話の種が付く", any(t.get("kind") == "intro" for t in bucket.get("topics") or []),
          bucket.get("topics"))
    log = io.open(os.path.join(OUT_DIR, module.LOG_BASENAME), encoding="utf-8").read()
    check("ログに選び直しの印", "draw[redraw]: chose" in log and "1 declined" in log)
    check("例外が無い", not ctx.errors, ctx.errors)

    # 普段の抽選でも、外した人は選ばない
    module, ctx, app = ready()
    bucket = bucket_of(module, app)
    bucket["declined"] = ["11", "13"]
    rivalry.reset_rival(bucket)
    check("台帳を空にしても外した人は残る", bucket["declined"] == ["11", "13"], bucket)
    app.world.quests["81"] = quest("81", "0", "追加の依頼", 10)
    finish_quest(ctx, module, app, "81")
    rival = bucket_of(module, app).get("rival") or {}
    check("普段の抽選でも外した人は選ばない", rival.get("id") not in (None, "11", "13"), rival)


# ---------------------------------------------------------------- 勝負
class Item:
    def __init__(self, name, value):
        self.name, self.value, self.attributes = name, value, {}


def contest_ready(accept=True, **settings):
    """ライバルが現れ、勝負を持ちかけたところまで。`accept` なら受ける。"""
    settings.setdefault("CONTEST_ENABLED", True)
    module, ctx, app = ready(**settings)
    app.player.gold = 5000
    app.player.inventory = {}
    app.saves = 0
    app.save_game = lambda: setattr(app, "saves", app.saves + 1)
    app.on_button_press = lambda index: setattr(app, "pressed", index)
    duel = module_part(module, "duel")
    calls = duels_of(module)
    if accept:
        calls.hear(app)
        calls.accept(app)
    return module, ctx, app, calls, duel


def module_part(module, name):
    return sys.modules["{}.{}".format(MOD_NAME, name)]


def duels_of(module):
    """`duel.build` が返した束（入口が `apply()` の中で持つもの）。"""
    return module_part(module, "duel").BUILT


def clear_new(ctx, module, app, number, area="0"):
    qid = str(200 + number)
    app.world.quests[qid] = quest(qid, area, "主人公の依頼{}".format(number), 30)
    finish_quest(ctx, module, app, qid)


def stay(ctx, app, days=30):
    """宿に泊まる（`VacationStartManager.execute` の中で日数が進む）。"""
    class Stay:
        def __init__(self):
            self.app = app
            self.months, self.quality = 1, "bunk"

    ctx.hook("__main__:VacationStartManager.execute")(
        lambda self, *a: elapse(ctx, app, days) if days else None, Stay())


def contest_of(module, app):
    return bucket_of(module, app).get("contest")


def scene_contest_pure():
    print("[勝負の部品]")
    load_mod()
    contests, rivalry = (sys.modules[MOD_NAME + "." + name] for name in ("contest", "rivalry"))
    rng = FixedRng(0.0)
    quests = [("a", 3), ("b", 28), ("c", 33), ("d", 60)]
    check("主人公の Lv に近い依頼から狙う",
          {rivalry.pick_target(quests, 80, 10, rng, near=30) for _ in range(30)} == {"b", "c"})
    check("近い依頼が手に届かなければ、届く中で近いもの", rivalry.pick_target(quests, 20, 10, rng, near=70) == "b")
    check("見込みは幅に収める", [contests.chance(p, 40, 75) for p in (10, 60, 95)] == [0.40, 0.60, 0.75])
    check("幅が逆さでも均す", contests.chance(95, 75, 40) == 0.75)
    for goal in range(2, 6):
        bucket = rivalry.new_bucket()
        bucket["contest"] = contests.new_contest(goal, "0", 1, 100)
        contests.start(bucket["contest"], 1)
        contest, end = bucket["contest"], None
        while end is None:
            contest["current"] = {"quest": None, "title": "x"}
            if contests.player_cleared(contest, "q", "x", 1) == contests.WIN:
                end = contests.WIN
            elif contests.attempt(contest, True, 1)[0] == contests.LOSS:
                end = contests.LOSS
        check("{}件の勝負: 日を過ごさずに片付け続ければ主人公が先に着く".format(goal), end == contests.WIN)
    contest = contests.new_contest(3, "0", 1, 100)
    check("7日溜まるまでは挑まない", [contests.pass_days(contest, n, 7) for n in (3, 3, 1, 90, 6)]
          == [False, False, True, True, False])
    kinds = {"weapon": ("small", "large"), "wearable": ("shield",)}
    made = contests.tidy_item({"item_name": "「古い剣」", "item_type": "staff", "rarity": "mythic"}, 30, kinds, ("rare",), 40)
    check("語彙から外れた品は寄せる", (made["name"], made["item_type"], made["item_sub_type"], made["rarity"])
          == ("古い剣", "weapon", "small", "rare"), made)
    check("名前の無い品・長すぎる名前は品にしない",
          contests.tidy_item({"item_name": " "}, 1, kinds, ("rare",), 40) is None
          and contests.tidy_item({"item_name": "あ" * 41}, 1, kinds, ("rare",), 40) is None)


def scene_contest_offer():
    print("[勝負を持ちかける]")
    module, ctx, app, calls, duel = contest_ready(accept=False)
    contest = contest_of(module, app)
    check("ライバルが現れると勝負を用意する", contest and contest["state"] == "offer" and contest["ready"], contest)
    check("賭ける金は報酬の割合（読めなければ Lv から）", contest["stake"]["gold"] == 600, contest["stake"])
    model = calls.model_of(app)
    check("聞くまで画面に持ちかけの話を出さない", model["state"] == "idle" and model["can_ask"], model)
    check("聞くまで本人の会話にも入れない（前の勝負の品と取り違えない）", "返事を待っている" not in notes_for(app, "11"),
          notes_for(app, "11"))
    guild = Facility("g", "guild", "冒険者ギルド")
    arrive(ctx, app, guild)
    check("最初は名乗り", len(app.chosen) == 1 and "名乗り" in opening(ctx, app), app.chosen)
    arrive(ctx, app, guild)
    said = opening(ctx, app) if app.chosen else ""
    check("次に入ると勝負を挑まれる", "先に3件片付けた方の勝ち" in said and "600ゴールド" in said, said)
    check("聞いたことになる", contest_of(module, app)["told"] is True)
    check("もう一度は挑まない", arrive(ctx, app, guild) == [])
    check("返事を待っていることを本人が知っている", "返事を待っている" in notes_for(app, "11"), notes_for(app, "11"))
    model = calls.model_of(app)
    check("画面に受けるかどうかが出る", model["state"] == "offer" and model["goal"] == 3
          and model["lanes"]["player"] == [("", "")] * 3, model)
    before = app.player.gold
    model = calls.decline(app)
    bucket = bucket_of(module, app)
    check("断ると記録に残り、間を置く", bucket["contests"][0]["result"] == "declined"
          and bucket["next_contest_day"] == 130 and bucket["contest"] is None, bucket["contests"])
    check("断っても金と勝ち負けは動かない", app.player.gold == before and bucket["record"] == {"win": 0, "loss": 0})
    check("画面は次までの日数を出す", model["state"] == "idle" and model["wait"] == 30 and not model["can_ask"], model)
    elapse(ctx, app, 29)
    check("間が過ぎるまで用意しない", contest_of(module, app) is None)
    elapse(ctx, app, 1)
    check("間が過ぎたらまた用意する", (contest_of(module, app) or {}).get("state") == "offer")
    module.CONTEST_ENABLED = False
    arrive(ctx, app, Facility("g", "guild", "冒険者ギルド"))
    check("用意した後に切れば、持ちかけを取り下げる", contest_of(module, app) is None)
    module, ctx, app, calls, duel = contest_ready(accept=False, CONTEST_ENABLED=False)
    check("切れば持ちかけない", contest_of(module, app) is None)
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_contest_run():
    print("[勝負の途中]")
    module, ctx, app, calls, duel = contest_ready()          # 成否の乱数 0.0: ライバルは必ず片付ける
    contest = contest_of(module, app)
    check("受けると始まる", contest["state"] == "on" and contest["start_day"] == 100, contest)
    check("主人公の Lv に近い依頼に挑む", contest["current"]["quest"] == "1", contest["current"])
    check("始まりを知らせて保存する", any("勝負が始まった" in text for text in app.texts) and app.saves >= 1, app.texts[-2:])
    open_board(ctx, app)
    check("期限つきの狙いは付けない", bucket_of(module, app)["target"] is None)
    check("掲示板に挑んでいる印", "古城（北）の亡霊（冒険者11が挑んでいる）" in board_texts(app), board_texts(app))
    redraw(ctx, app)
    check("描き直しても増えない", "古城（北）の亡霊（冒険者11が挑んでいる）" in board_texts(app), board_texts(app))
    from instantale_modloader import quest_claims
    check("挑んでいる依頼を窓口に置く", [(row["quest"], row["state"]) for row in quest_claims.claims(app)]
          == [("1", quest_claims.AIMING)], quest_claims.claims(app))
    model = calls.model_of(app)
    check("画面に見込みと挑んでいる依頼", model["current"] == {"title": "古城（北）の亡霊", "difficulty": 30, "percent": 54,
                                              "listed": True, "area": ""}, model["current"])
    elapse(ctx, app, 3)
    check("3日では挑まない", contest_of(module, app)["rival"] == [])
    elapse(ctx, app, 5)
    contest = contest_of(module, app)
    check("日を過ごすと1回挑む", [row["title"] for row in contest["rival"]] == ["古城（北）の亡霊"], contest["rival"])
    check("片付けた依頼は掲示板から消える", "1" in bucket_of(module, app)["taken"])
    open_board(ctx, app)
    check("消えた依頼を二重に知らせない", not any("剥がされている" in text for text in app.texts), app.texts[-3:])
    check("掲示板に手の届く依頼が無ければ、掲示板の外の仕事", contest["current"]["quest"] is None
          and contest["current"]["title"] in duel.UNLISTED, contest["current"])
    count = len(app.texts)
    stay(ctx, app)
    contest = contest_of(module, app)
    check("宿に泊まると1回だけ挑む（中の日数と二重に数えない）", len(contest["rival"]) == 2, contest["rival"])
    check("宿の間に進んだことを知らせる", any("0対2" in text for text in app.texts[count:]), app.texts[count:])
    stay(ctx, app, days=0)
    check("泊まれなかったら挑まない", len(contest_of(module, app)["rival"]) == 2)
    text = notes_for(app, "11")
    check("本人が途中の様子を知っている", "あなたが2件、検査の主人公が0件" in text and "いま挑んでいるのは" in text, text)
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready()
    clear_new(ctx, module, app, 1)
    contest = contest_of(module, app)
    check("依頼を片付けると1件進み、ライバルも1回挑む", len(contest["player"]) == 1 and len(contest["rival"]) == 1, contest)
    app.world.quests["6"] = quest("6", "0", "沼地の毒蛇", 30)
    contest["current"] = {"quest": "6", "title": "沼地の毒蛇", "difficulty": 30, "area": "0"}
    finish_quest(ctx, module, app, "6")
    contest = contest_of(module, app)
    check("挑んでいる依頼を先に片付けると空振り", len(contest["player"]) == 2 and len(contest["rival"]) == 1, contest)
    check("空振りを知らせる", any("空振り" in text for text in app.texts), app.texts[-3:])
    check("次に挑む依頼を選び直す", contest["current"] is not None and contest["current"]["quest"] != "6", contest["current"])
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready()
    held, at_once = [], ui.Screen.when_idle
    ui.Screen.when_idle = lambda self, app, then, **kw: held.append(then)
    try:
        clear_new(ctx, module, app, 1)
        elapse(ctx, app, 7)
    finally:
        ui.Screen.when_idle = at_once
    check("依頼からの帰りの日数では、もう1回は挑まない", len(contest_of(module, app)["rival"]) == 1, contest_of(module, app))
    for then in held:
        then()
    elapse(ctx, app, 7)
    check("手が空いた後の日数は数える", len(contest_of(module, app)["rival"]) == 2, contest_of(module, app))
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    app.world.quests["6"] = quest("6", "0", "沼地の毒蛇", 32)
    level = app.world.characters["11"].experience_level
    stay(ctx, app)
    contest = contest_of(module, app)
    check("しくじれば進まず、Lv も上がらない", contest["rival"] == []
          and app.world.characters["11"].experience_level == level, contest)
    check("しくじった依頼は残り、ほかの依頼へ移る", "1" not in bucket_of(module, app)["taken"]
          and contest["current"]["quest"] == "6", contest["current"])
    check("怪我で休まない", bucket_of(module, app)["away_until"] is None)


def scene_contest_end():
    print("[勝負の決着]")
    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    for number in range(3):
        clear_new(ctx, module, app, number)
    bucket = bucket_of(module, app)
    row = bucket["contests"][0]
    check("先に3件で勝ち", row["result"] == "win" and len(row["player"]) == 3 and bucket["contest"] is None, row)
    check("品が無ければ金を受け取る", app.player.gold == 5600 and row["gold"] == 600, (app.player.gold, row))
    check("態度が1段和らぐ", bucket["rival"]["stance"] == 1)
    check("勝ちを数える", bucket["record"] == {"win": 1, "loss": 0}, bucket["record"])
    check("負けたことで声をかけてくる種", bucket["topics"][0]["kind"] == "beaten", bucket["topics"])
    check("住人の噂になる", "3対0で勝った" in (notes_for(app, "10") or ""), notes_for(app, "10"))
    check("本人が勝ち負けを知っている", "検査の主人公が1回勝っている" in notes_for(app, "11"), notes_for(app, "11"))
    model = calls.model_of(app)
    check("画面に前回の結果とこれまで", model["state"] == "idle" and model["result"] == "win" and model["past"][0]["me"] == 3
          and model["lanes"]["player"][0] == ("主人公の依頼0", "done"), model)
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    stake = {"name": "潮鳴りの短剣", "description": "", "item_type": "weapon", "item_sub_type": "small",
             "item_appearance": "a dagger", "rarity": "rare", "value": 28}
    contest_of(module, app)["stake"]["item"] = dict(stake)
    made = []

    def maker(name, description, item_type, sub, value, appearance, rarity, obtainer):
        made.append((name, item_type, sub, value, rarity))
        item = Item(name, value)
        obtainer.inventory["item_1"] = item
        return item, "item_1"

    app.generate_item_from_item_data = maker
    for number in range(3):
        clear_new(ctx, module, app, number)
    check("勝てば品を受け取る", made == [("潮鳴りの短剣", "weapon", "small", 28, "rare")] and "item_1" in app.player.inventory, made)
    check("品なら金は動かない", app.player.gold == 5000, app.player.gold)
    check("受け取ったことを知らせる", any("約束の「潮鳴りの短剣」" in text for text in app.texts), app.texts[-3:])

    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    contest_of(module, app)["stake"]["item"] = dict(stake)
    app.generate_item_from_item_data = lambda *a: None
    for number in range(3):
        clear_new(ctx, module, app, number)
    row = bucket_of(module, app)["contests"][0]
    check("品が作れなければ金に替える", app.player.gold == 5600 and row["item"] == "" and row["gold"] == 600, row)

    module, ctx, app, calls, duel = contest_ready()
    app.player.gold = 200
    for _ in range(3):
        stay(ctx, app)
    bucket = bucket_of(module, app)
    check("先に着かれたら負け", bucket["contests"][0]["result"] == "loss" and bucket["record"]["loss"] == 1, bucket["contests"])
    check("払うのは手持ちまで", app.player.gold == 0 and bucket["contests"][0]["gold"] == 200, app.player.gold)
    check("負けても態度は下がらない", bucket["rival"]["stance"] == 0)
    check("住人の噂になる", "負けた" in (notes_for(app, "10") or ""), notes_for(app, "10"))
    check("次までは間を置く", bucket["contest"] is None and bucket["next_contest_day"] == 220, bucket["next_contest_day"])

    module, ctx, app, calls, duel = contest_ready()
    model = calls.give_up(app)
    bucket = bucket_of(module, app)
    check("降りると負けになり、払う", bucket["record"]["loss"] == 1 and app.player.gold == 4400
          and model["past"][0]["result"] == "quit", (bucket["record"], app.player.gold))
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready()
    app.game_variables["party"].append("11")
    elapse(ctx, app, 10)
    bucket = bucket_of(module, app)
    check("仲間になったら流れる", bucket["contest"] is None and bucket["contests"][0]["result"] == "void"
          and bucket["record"] == {"win": 0, "loss": 0} and app.player.gold == 5000, bucket["contests"])

    module, ctx, app, calls, duel = contest_ready()
    stay(ctx, app)
    contests = module_part(module, "contest")
    bucket = bucket_of(module, app)
    contests.rewind(bucket, 100)
    check("古いセーブでは後の1件を忘れる", bucket["contest"]["rival"] == [], bucket["contest"])
    contests.rewind(bucket, 99)
    check("始める前のセーブなら勝負ごと忘れる", bucket["contest"] is None)


def scene_contest_llm():
    print("[勝負の品と一言（LLM）]")
    from instantale_modloader import llm
    asked, real = [], (llm.ask, llm.create_structure)
    answers = {"line": "「今夜のうちに抜いてやる」", "item_name": "潮鳴りの短剣", "item_description": "海辺で拾った。",
               "item_type": "weapon", "item_sub_type": "small", "item_appearance": "a dagger", "rarity": "epic"}
    llm.create_structure = lambda ctx, name, fields, **kw: (name, sorted(fields))
    llm.ask = lambda ctx, manager, message, **kw: asked.append((manager, message[0]["content"])) or dict(answers)
    try:
        module, ctx, app, calls, duel = contest_ready(accept=False, CONTEST_USE_LLM=True)
        module._store()["worker"].drain(10.0)
        rivalry = module_part(module, "rivalry")
        contest = contest_of(module, app)
        check("品と一言を1回で書かせる", [m for m, _p in asked] == [duel.MANAGER_OFFER], [m for m, _p in asked])
        check("素性と決まりを渡す", "負けず嫌い" in asked[0][1] and "先に3件" in asked[0][1] and "600ゴールド" in asked[0][1])
        check("品が決まる", contest["stake"]["item"]["name"] == "潮鳴りの短剣" and contest["stake"]["item"]["value"] == 28
              and contest["line"] == "「今夜のうちに抜いてやる」" and contest["ready"], contest)
        calls.hear(app)
        for kind in (rivalry.TOPIC_TRIUMPH, rivalry.TOPIC_TAKEN):
            rivalry.push_topic(bucket_of(module, app), kind, "", 1, 5)
        calls.accept(app)
        kinds = [row["kind"] for row in bucket_of(module, app)["topics"]]
        check("受けると、前の勝負の種だけ下げる", "triumph" not in kinds and "taken" in kinds, kinds)
        module._store()["worker"].drain(10.0)
        check("受けたときの一言", contest_of(module, app)["line"] == "「今夜のうちに抜いてやる」"
              and "勝負を受けた" in asked[-1][1], contest_of(module, app)["line"])
        clear_new(ctx, module, app, 1)
        module._store()["worker"].drain(10.0)
        check("依頼とライバルの1回をまとめて1つの場面に", "主人公の依頼1" in asked[-1][1] and "古城（北）の亡霊" in asked[-1][1]
              and len(asked) == 3, asked[-1][1])
        llm.ask = lambda ctx, manager, message, **kw: None
        stay(ctx, app)
        module._store()["worker"].drain(10.0)
        check("返らなければ決まった文", "次へ向かった" in contest_of(module, app)["line"], contest_of(module, app)["line"])
        check("例外が無い", not ctx.errors, ctx.errors)
        module, ctx, app, calls, duel = contest_ready(accept=False, CONTEST_USE_LLM=True)
        module._store()["worker"].drain(10.0)
        contest = contest_of(module, app)
        check("品を書けなければ金を賭ける", contest["ready"] and contest["stake"]["item"] is None, contest)
    finally:
        llm.ask, llm.create_structure = real


def scene_contest_english():
    print("[勝負の英語]")
    real = i18n.locale
    module, ctx, app, calls, duel = contest_ready()
    try:
        i18n.locale = lambda: "en"
        open_board(ctx, app)
        check("掲示板の印", "古城（北）の亡霊 (冒険者11 is on it)" in board_texts(app), board_texts(app))
        i18n.locale = real
        redraw(ctx, app)
        check("言語を戻しても剥がせる", "古城（北）の亡霊（冒険者11が挑んでいる）" in board_texts(app), board_texts(app))
    finally:
        i18n.locale = real


# ---------------------------------------------------------------- 3人まで
def entry(npc_id, **more):
    """1人ぶんの控え。"""
    row = sys.modules[MOD_NAME + ".rivalry"].new_person()
    row["rival"] = {"id": npc_id, "name": "冒険者" + npc_id, "chosen_day": 1, "stance": 0}
    row.update(more)
    return row


def scene_many_pure():
    print("[3人まで: 台帳]")
    load_mod()
    contests, rivalry, pick, faces = (sys.modules[MOD_NAME + "." + name] for name in ("contest", "rivalry", "pick", "faces"))
    bucket = rivalry.new_bucket()
    with rivalry.focused(bucket, "1") as here:
        check("居ない人は前に出せない", here is False)
    for npc_id in "123":
        rivalry.enter(bucket, entry(npc_id))
    check("加えた順に並ぶ", rivalry.ids(bucket) == ["1", "2", "3"] and rivalry.id_of(bucket) == "1", rivalry.ids(bucket))
    with rivalry.focused(bucket, "3"):
        bucket["away_until"] = 9
        with rivalry.focused(bucket, "2"):
            bucket["away_until"] = 5
            check("重ねて前に出しても全員が見える", rivalry.ids(bucket) == ["1", "2", "3"], rivalry.ids(bucket))
        check("内側を抜けると外側の人に戻る", rivalry.id_of(bucket) == "3" and bucket["away_until"] == 9)
    check("抜けると元の人に戻る", rivalry.id_of(bucket) == "1" and bucket["away_until"] is None
          and rivalry.person(bucket, "2")["away_until"] == 5 and rivalry.person(bucket, "3")["away_until"] == 9)
    check("書いて読み直しても同じ", rivalry.ids(json.loads(json.dumps(rivalry.order_bucket(bucket)))) == ["1", "2", "3"])
    with rivalry.focused(bucket, "2"):
        rivalry.reset_rival(bucket)
    check("途中の人が居なくなっても、先頭はそのまま", rivalry.ids(bucket) == ["1", "3"] and rivalry.id_of(bucket) == "1")
    bucket["next_contest_day"] = 50
    rivalry.reset_rival(bucket)
    check("先頭が居なくなれば次の人が前に出る", rivalry.ids(bucket) == ["3"] and bucket["away_until"] == 9
          and bucket["next_contest_day"] == 50, bucket)
    bucket["stop"] = dict(rivalry.new_stop(), mark=7)
    check("外す", rivalry.bench(bucket, "3") and rivalry.ids(bucket) == [] and bucket["declined"] == ["3"]
          and bucket["next_contest_day"] == 50, bucket)
    check("居ない人は外せない", rivalry.bench(bucket, "3") is False)
    check("新しい人は、前に問われた罪を数えない", rivalry.add(bucket, "4", "冒険者4", 20, 3) == (True, False)
          and bucket["stop"]["mark"] == 7 and bucket["topics"][0]["kind"] == "called", bucket)
    check("前に外した人は続きから", rivalry.add(bucket, "3", "冒険者3", 21, 3) == (True, True)
          and rivalry.person(bucket, "3")["away_until"] == 9 and rivalry.person(bucket, "3")["topics"] == []
          and bucket["former"] == {} and bucket["declined"] == [], bucket)
    rivalry.add(bucket, "5", "冒険者5", 22, 3)
    check("4人目は加えない", rivalry.add(bucket, "6", "冒険者6", 22, 3) == (False, False) and len(rivalry.ids(bucket)) == 3)
    check("同じ人は加えない", rivalry.add(bucket, "5", "冒険者5", 22, 3) == (False, False))
    for kind in ("taken", "lost", "cleanup", "beaten"):
        rivalry.push_topic(bucket, kind, "", 23, 3)
    check("指名された種は、ほかの種が溜まっても落ちない", rivalry.next_topic(bucket)["kind"] == "called", bucket["topics"])
    rivalry.person(bucket, "3")["target"] = {"quest": "1", "due_day": 30}
    check("誰かが狙っていれば、ほかの人は狙わない", not rivalry.may_aim(bucket, 25))
    rivalry.person(bucket, "3")["target"] = None
    check("誰も狙っていなければ狙える", rivalry.may_aim(bucket, 25))
    rivalry.person(bucket, "5")["contest"] = contests.new_contest(3, "0", 24, 10)
    contests.start(rivalry.person(bucket, "5")["contest"], 24)
    check("誰かが勝負をしていれば狙わない・次の話もしない", not rivalry.may_aim(bucket, 25)
          and not contests.may_talk(bucket, 60))
    check("古いセーブなら、その後に加えた人と勝負を忘れる", rivalry.rewind(bucket, 21) | contests.rewind_all(bucket, 21)
          and rivalry.ids(bucket) == ["4", "3"] and contests.anyone_running(bucket) is None, bucket)

    people = [{"id": str(n), "level": level, "area": area, "town": "街" + area, "seat": seat}
              for n, (level, area, seat) in enumerate([(9, "0", None), (31, "1", None), (28, "0", None), (70, "1", 0)])]
    order = lambda mode: [[head, [row["id"] for row in rows]] for head, rows in pick.arrange(people, mode, 30, "0")]  # noqa: E731
    check("レベルの近い順（今のライバルが先頭）", order(pick.NEAR) == [["", ["3", "1", "2", "0"]]], order(pick.NEAR))
    check("街ごと（いま居る街が先）", order(pick.TOWNS) == [["街0", ["2", "0"]], ["街1", ["3", "1"]]], order(pick.TOWNS))
    check("いま居る街だけ", order(pick.HERE) == [["", ["2", "0"]]], order(pick.HERE))
    check("誰も居なければ空", pick.arrange([], pick.NEAR, 30, "0") == [])
    left, top, right, bottom = faces.crop_box(704, 1408)
    check("顔は立ち絵の上の中央から、枠と同じ形に切る", 0 < left and right < 704 and top > 0 and bottom < 704
          and abs((right - left) / (bottom - top) - faces.SIZE[0] / faces.SIZE[1]) < 0.02, (left, top, right, bottom))


def scene_many_older_save():
    print("[3人まで: 日付の戻ったセーブ・問い終えた罪]")
    load_mod()
    contests, rivalry = (sys.modules[MOD_NAME + "." + name] for name in ("contest", "rivalry"))

    def pair():
        bucket = rivalry.new_bucket()
        rivalry.enter(bucket, entry("1"))
        rivalry.add(bucket, "2", "冒険者2", 20, 3)
        return bucket
    bucket = pair()
    rivalry.bench(bucket, "2")
    rivalry.rewind(bucket, 15)
    rivalry.add(bucket, "2", "冒険者2", 16, 3)
    rivalry.rewind(bucket, 17)
    check("加えた日より前へ戻ってから加え直した人は、次のロードで消えない", rivalry.ids(bucket) == ["1", "2"], rivalry.ids(bucket))

    for later, title in ((False, "外した人"), (True, "後から加えた人")):
        bucket = pair()
        rivalry.person(bucket, "2")["rival"]["chosen_day"] = 19 if later else 1
        with rivalry.focused(bucket, "2"):
            bucket["contest"] = contests.new_contest(3, "0", 20, 10)
            contests.finish(bucket, contests.DECLINED, 20, 30)
        if not later:
            rivalry.bench(bucket, "2")
        contests.rewind_all(bucket, 18) | rivalry.rewind(bucket, 18)
        check(title + "との勝負を忘れたら、その間も忘れる", contests.may_talk(bucket, 18), bucket)

    bucket = rivalry.new_bucket()
    rivalry.enter(bucket, entry("1", stop=dict(rivalry.new_stop(), mark=7, day=30)))
    rivalry.reset_rival(bucket)
    rivalry.enter(bucket, entry("2"), 40)
    check("問うた人が死んでも、次の人は同じ罪を問わない", (bucket["stop"] or {}).get("mark") == 7, bucket)
    rivalry.bench(bucket, "2")
    rivalry.enter(bucket, entry("3"), 41)
    check("全員を外した後の抽選の人も問わない", (bucket["stop"] or {}).get("mark") == 7, bucket)
    rivalry.person(bucket, "3")["rival"]["chosen_day"] = 41
    rivalry.rewind(bucket, 29)
    check("問う前の日付へ戻れば、問い終えたことも忘れる", rivalry.ids(bucket) == [] and bucket["asked"] == [], bucket)


def scene_pick():
    print("[3人まで: 選ぶ・加える・外す]")
    module, ctx, app, calls, duel = contest_ready(accept=False)
    guild, roster = Facility("g", "guild", "冒険者ギルド"), calls.roster
    model = roster.model_of(app)
    check("今のライバルと選べる人が並ぶ", [(row["id"], row["seat"]) for row in model["people"]]
          == [("11", 0), ("10", None), ("12", None), ("13", None)] and model["count"] == 1 and model["auto"], model)
    row = model["people"][0]
    check("画面に出す中身", (row["level"], row["town"], row["personality"], row["stance"], row["met"])
          == (28, "始まりの街", "負けず嫌い", 0, False), row)
    check("経歴は出さない（隠し事が書かれている）", "経歴" not in json.dumps(model, ensure_ascii=False))
    app.game_variables["party"].append("10")
    app.world.characters["12"].config["is_dead"] = True
    check("仲間と亡くなった人は選べない", [row["id"] for row in roster.model_of(app)["people"]] == ["11", "13"])
    app.game_variables["party"].remove("10")
    app.world.characters["12"].config["is_dead"] = False
    app.texts[:] = []
    model = roster.add(app, "13")
    module._store()["worker"].drain(10.0)
    rivalry = module_part(module, "rivalry")
    bucket = bucket_of(module, app)
    added = rivalry.person(bucket, "13")
    check("加える", model["count"] == 2 and rivalry.ids(bucket) == ["11", "13"] and added["rival"]["called"] is True, bucket)
    check("こちらから名指しした場面として出す", any("冒険者13の名を挙げた" in text for text in app.texts)
          and "名指しされ" in added["rival"]["reason"], (app.texts, added["rival"]))
    check("その人の勝負も用意する", (added["contest"] or {}).get("ready") is True, added["contest"])
    check("加えた人の街では、その人が話しかけてくる", arrive(ctx, app, Facility("g1", "guild", "灰の会館"), area="1")
          and app.chosen[0][0].character_id == "13")
    line = opening(ctx, app, "13")
    check("用件は指名されたこと", "名指ししたと聞き" in line, line)
    check("使った種はその人のものだけ下がる", added["topics"] == [] and bucket["topics"][0]["kind"] == "intro", bucket["topics"])
    check("本人には自分の戦績を渡す", "張り合う相手と見ている" in (notes_for(app, "13") or ""), notes_for(app, "13"))
    model, npc_id = roster.auto(app)
    module._store()["worker"].drain(10.0)
    check("おまかせは、レベルの近い人から", npc_id in ("10", "12") and model["count"] == 3 and model["auto"] is False,
          (npc_id, model["count"]))
    left = ({"10", "12"} - {npc_id}).pop()
    check("3人そろったら加えない", roster.add(app, left)["count"] == 3)
    app.player.current_area = app.world.areas["0"]
    model = calls.turn_to(app, "13")
    check("画面は見ている人に切り替わる", model["name"] == "冒険者13" and [row["id"] for row in model["people"]]
          == ["11", "13", npc_id] and model["people"][1]["home"] == "灰の都", model)
    added["rival"]["stance"], added["record"], added["target"] = 2, {"win": 1, "loss": 4}, {"quest": "5", "title": "灰の狼"}
    model = roster.bench(app, "13")
    check("外す", model["count"] == 2 and "13" in bucket["former"] and bucket["former"]["13"]["target"] is None, bucket)
    row = next(row for row in model["people"] if row["id"] == "13")
    check("外した人の態度と戦績は残る", row["before"] and row["stance"] == 2 and row["record"] == {"win": 1, "loss": 4}, row)
    app.texts[:] = []
    roster.add(app, "13")
    again = rivalry.person(bucket, "13")
    check("指名し直すと続きから（登場の語りはもう出さない）", again["rival"]["stance"] == 2 and again["record"]["loss"] == 4
          and again["topics"] == [] and any("また" in text for text in app.texts), (again, app.texts))
    for npc_id in list(rivalry.ids(bucket)):
        roster.bench(app, npc_id)
    check("全員を外すと、一覧から選ぶ画面を開ける", rivalry.ids(bucket) == [] and calls.model_of(app) is None
          and calls.listed(app), bucket)
    spoken = arrive(ctx, app, guild)
    check("外した人は話しかけてこない", not spoken, spoken)
    app.world.quests["300"] = quest("300", "0", "その後の依頼", 10)
    finish_quest(ctx, module, app, "300")
    check("外した人は抽選で選ばれない", rivalry.ids(bucket) in ([], [left]), rivalry.ids(bucket))
    data = module._store()["worlds"]
    with io.open(data.path(data.playthrough(app)), encoding="utf-8") as fh:
        saved = json.load(fh)
    check("外した人の控えもファイルに残る", set(saved["former"]) >= {"11", "13"}, list(saved["former"]))
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx = fresh_mod()
    app = make_world(cleared=0)
    use(app)
    check("依頼を片付ける前でも指名できる", calls_of_pick(module).listed(app)
          and calls_of_pick(module).roster.add(app, "12")["count"] == 1)
    module._store()["worker"].drain(10.0)
    check("指名した人は、画面にすぐ出る", calls_of_pick(module).model_of(app)["name"] == "冒険者12")
    check("例外が無い", not ctx.errors, ctx.errors)


calls_of_pick = duels_of


def three(**settings):
    """ライバルが3人（11 と 12 が街0、13 が街1）。11 が先頭。"""
    module, ctx, app, calls, duel = contest_ready(accept=False, **settings)
    for npc_id in ("12", "13"):
        calls.roster.add(app, npc_id)
        module._store()["worker"].drain(10.0)
    return module, ctx, app, calls, module_part(module, "rivalry"), bucket_of(module, app)


def scene_many_contest():
    print("[3人まで: 勝負は1つずつ]")
    module, ctx, app, calls, rivalry, bucket = three()
    contests = module_part(module, "contest")
    guild = Facility("g", "guild", "冒険者ギルド")
    spoken = []
    for _visit in range(6):
        if arrive(ctx, app, guild):
            npc_id = app.chosen[0][0].character_id
            spoken.append((npc_id, "先に3件" in opening(ctx, app, npc_id)))
    check("街に居る人が1人ずつ話しかけてくる（初対面が先）", spoken == [("11", False), ("12", False), ("11", True), ("12", True)],
          spoken)
    check("別の街の人は話しかけてこない", "13" not in [npc_id for npc_id, _contest in spoken])
    calls.turn_to(app, "12")
    model = calls.accept(app)
    check("見ている人との勝負が始まる", model["id"] == "12" and model["state"] == "on"
          and contests.running(rivalry.person(bucket, "12")) is not None, model)
    check("返事をしていないほかの話は、聞く前に戻る", rivalry.person(bucket, "11")["contest"]["told"] is False)
    model = calls.turn_to(app, "11")
    check("ほかの人の画面には、いま受けられる話が出ない", model["state"] == "idle" and model["other"] == "冒険者12"
          and not model["pending"] and not model["can_ask"], model)
    calls.hear(app)
    calls.accept(app)
    check("勝負の最中に、ほかの人の話は受けられない", contests.running(rivalry.person(bucket, "11")) is None)
    check("勝負の途中の人は外せない・ほかの人は外せる", calls.roster.bench(app, "12")["count"] == 3
          and calls.roster.bench(app, "13")["count"] == 2)
    check("勝負の間は、誰も話しかけてこない", not arrive(ctx, app, guild))
    stay(ctx, app)
    counts = {row["rival"]["id"]: len((row["contest"] or {}).get("rival") or []) for row in rivalry.everyone(bucket)}
    check("1回の宿泊で挑むのは勝負の相手だけ・1回だけ", counts == {"11": 0, "12": 1}, counts)
    check("勝負の間は誰も依頼を狙わない", all(row["target"] is None for row in rivalry.everyone(bucket)))
    clear_new(ctx, module, app, 1)
    model = calls.turn_to(app, "12")
    check("依頼を片付けると、勝負の相手の画面が進む", len([1 for _t, mark in model["lanes"]["player"] if mark == "done"]) == 1
          and len([1 for _t, mark in model["lanes"]["rival"] if mark == "done"]) == 2, model["lanes"])
    clear_new(ctx, module, app, 2)
    check("決着はその人の戦績に付く", rivalry.person(bucket, "12")["record"] == {"win": 0, "loss": 1}
          and rivalry.person(bucket, "11")["record"] == {"win": 0, "loss": 0}, bucket)
    model = calls.turn_to(app, "11")
    check("決着の後の間は全員で共通", model["wait"] == 30 and not model["pending"], model)
    said = arrive(ctx, app, guild)
    check("負けた話をしに来るのは勝った人だけ", said and said[0][0].character_id == "12", said)
    opening(ctx, app, "12")
    check("間が空くまで、ほかの人も持ちかけない", not arrive(ctx, app, guild))
    app.player.current_area = app.world.areas["0"]
    check("噂はいちばん新しい勝負の1件", "冒険者12と依頼の数を競い" in (notes_for(app, "10") or ""), notes_for(app, "10"))
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, rivalry, bucket = three()
    calls.turn_to(app, "12")
    calls.hear(app)
    calls.accept(app)
    app.player.location = Facility("g", "guild", "冒険者ギルド")
    app.game_variables["party"].append("12")
    clear_new(ctx, module, app, 1)
    check("相手が仲間になれば流れ、ほかの人は残る", rivalry.person(bucket, "12")["contests"][0]["result"] == "void"
          and rivalry.ids(bucket) == ["11", "12", "13"], bucket)
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_many_view():
    print("[3人まで: 画面の対象・話の取り下げ・噂]")
    module, ctx, app, calls, rivalry, bucket = three()
    contests, duels = module_part(module, "contest"), module_part(module, "duel")
    real, opened = (duels.window.open_window, duels.pick.open_window), []
    screen = types.SimpleNamespace(dismiss=lambda *a, **k: None)
    duels.window.open_window = lambda app, model, **kw: opened.append((model, kw)) or (screen, lambda model: None)
    duels.pick.open_window = lambda app, model, **kw: opened.append((model, kw)) or screen
    try:
        calls.turn_to(app, "13")
        rivalry.person(bucket, "13")["contest"]["told"] = True
        app.player.current_area = app.world.areas["1"]
        calls.accept(app)
        app.player.current_area = app.world.areas["0"]
        calls.shelf["who"] = None
        calls.opener(app, lambda: None)
        model, on = opened[-1]
        check("一覧から開くと、勝負の相手が出る", model["id"] == "13" and model["state"] == "on", model)
        model = on["on_quit"]()
        check("降りた後も、その相手の画面のまま", model["id"] == "13" and model["result"] == "quit" and model["line"], model)
        on["on_dismiss"]()
        check("閉じれば忘れる", calls.shelf["who"] is None)

        views = []
        for left in (True, False):
            if not left:
                for npc_id in list(rivalry.ids(bucket)):
                    calls.roster.bench(app, npc_id)
            calls.pick_opener(app, lambda: None)
            calls.shelf["back"] = True
            count = len(opened)
            opened[-1][1]["on_dismiss"]()
            views.append(len(opened) - count)
            calls.close()
        check("選ぶ画面を閉じると勝負の画面へ戻る。全員を外していれば何も開かない", views == [1, 0], views)
    finally:
        duels.window.open_window, duels.pick.open_window = real
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, rivalry, bucket = three()
    contests = module_part(module, "contest")
    app.game_variables["party"].append("12")
    clear_new(ctx, module, app, 1)
    check("始める前の話が仲間入りで消えても、ほかの人は待たない", rivalry.person(bucket, "12")["contest"] is None
          and rivalry.person(bucket, "12")["contests"] == [] and contests.may_talk(bucket, ui.game_day(app)), bucket)
    app.game_variables["party"].remove("12")

    app.player.current_area = app.world.areas["0"]
    model = calls.turn_to(app, "11")
    check("休む前は、こちらから持ちかけられる", model["can_ask"], model)
    first = rivalry.person(bucket, "11")
    first["contest"]["told"] = True
    first["away_until"] = ui.game_day(app) + 30
    model = calls.turn_to(app, "11")
    check("休んでいる人の話は取り下げる", first["contest"] is None and model["state"] == "idle" and not model["can_ask"], model)
    calls.accept(app)
    check("休んでいる人とは始められない", contests.anyone_running(bucket) is None)
    first["away_until"] = None

    day = ui.game_day(app)
    second = rivalry.person(bucket, "13")
    second["contests"] = [{"result": "win", "day": day, "area": "0", "goal": 3, "player": ["a"] * 3, "rival": ["b"], "item": ""}]
    bucket["taken"]["900"] = {"area": "0", "title": "北の見張り", "day": day, "told": True, "by": "冒険者13"}
    calls.roster.bench(app, "13")
    said = notes_for(app, "10") or ""
    check("外した人の勝負と依頼は、ほかの人が噂にする", "冒険者13と依頼の数を競い" in said and "北の見張り" in said, said)
    said = notes_for(app, "13") or ""
    check("外した当人には、自分のことを噂として渡さない", "冒険者13" not in said, said)
    app.game_variables["party"].append("13")
    said = notes_for(app, "10") or ""
    check("外した人を仲間にしている間は、噂にしない", "冒険者13" not in said, said)
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_opponents():
    print("[ギルドの「ライバルと勝負する」と、相手を選ぶ一覧]")
    module, ctx, app, calls, rivalry, bucket = three()
    duels, contests = module_part(module, "duel"), module_part(module, "contest")
    leave = {"text": "出る", "spec": PhaseSpec("MovePhaseManager", [])}
    view = types.SimpleNamespace(buttons=[leave], partner=None, end_entry=None)
    build = calls.screens[duels.OPPONENTS_SCREEN]
    offered = lambda: [row.text for row in calls.offer_buttons(app, view) or []]         # noqa: E731
    listed = lambda: [row.text for row in build(app, view, None) or []]                  # noqa: E731
    app.buttons, app.player.current_area = [leave], app.world.areas["0"]
    app.player.location = Facility("g", "guild", "冒険者ギルド")
    check("既定では、ギルドにボタンを出さない", module.GUILD_BUTTON_ENABLED is False and not offered(), offered())
    module.GUILD_BUTTON_ENABLED = True
    check("ボタンは1つで、相手の名前は入らない", offered() == ["ライバルと勝負する"], offered())
    check("一覧は、この街に居るライバルの名前と「やめる」", listed() == ["冒険者11", "冒険者12", "やめる"], listed())

    talk = types.SimpleNamespace(buttons=[leave], partner="11", end_entry=leave)
    talked = [row.text for row in calls.offer_buttons(app, talk) or []]
    module.GUILD_BUTTON_ENABLED = False
    check("設定でボタンを切ると、ギルドに出さず、開いたままの一覧も閉じる", not offered() and build(app, view, None) is None)
    check("切っても、会話の「勝負の話をする」と画面左下の一覧は変わらない", talked == ["勝負の話をする"] and
          [row.text for row in calls.offer_buttons(app, talk) or []] == talked
          and [duels.hudicons.label_text(row) for row in duels.hudicons.menu_entries(app)
               if row["key"] == duels.ICON_KEY] == ["ライバル冒険者"], talked)
    module.GUILD_BUTTON_ENABLED = True

    real = (duels.choices.open_screen, duels.choices.close_screen, duels.window.open_window)
    seen, opened = [], []
    window = types.SimpleNamespace(dismiss=lambda *a, **k: None)
    frames_later = []
    clock = types.ModuleType("kivy.clock")
    clock.Clock = types.SimpleNamespace(schedule_once=lambda fn, delay=0: frames_later.append(fn))
    real_clock = {name: sys.modules.get(name) for name in ("kivy", "kivy.clock")}
    sys.modules.update({"kivy": types.ModuleType("kivy"), "kivy.clock": clock})

    def next_frame():
        due, frames_later[:] = frames_later[:], []
        for fn in due:
            fn(0)

    duels.choices.open_screen = lambda app, owner, name, *a, **k: seen.append(("open", owner, name))
    duels.choices.close_screen = lambda app, owner=None, **k: seen.append(("close", owner))
    duels.window.open_window = lambda app, model, **kw: opened.append(model["id"]) or (window, lambda model: None)
    try:
        calls.offer_buttons(app, view)[0].on_press(app)
        check("ボタンを押すと、相手を選ぶ一覧を開く", seen == [("open", module.OWNER, duels.OPPONENTS_SCREEN)] and not opened, seen)
        rows = build(app, view, None)
        rows[1].on_press(app)
        check("名前を押すと一覧を閉じる。勝負の画面は、施設の選択肢が戻るまで待つ",
              seen[1:] == [("close", module.OWNER)] and not opened, (seen, opened))
        next_frame()
        check("次のフレームで、その人の勝負の画面を開く", opened == ["12"], opened)
        calls.close()
        rows[-1].on_press(app)
        next_frame()
        check("「やめる」は一覧を閉じるだけ", seen[2:] == [("close", module.OWNER)] and opened == ["12"], (seen, opened))
    finally:
        duels.choices.open_screen, duels.choices.close_screen, duels.window.open_window = real
        for name, before in real_clock.items():
            if before is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = before

    rivalry.person(bucket, "11")["away_until"] = ui.game_day(app) + 30
    check("休んでいる人は並ばない", listed() == ["冒険者12", "やめる"], listed())
    rivalry.person(bucket, "11")["away_until"] = None
    app.player.current_area = app.world.areas["1"]
    check("別の街のギルドでは、その街に居る人だけ", listed() == ["冒険者13", "やめる"], listed())
    app.player.current_area = app.world.areas["0"]
    calls.turn_to(app, "12")
    calls.hear(app)
    calls.accept(app)
    app.player.current_area = app.world.areas["1"]
    check("勝負の途中の相手は、別の街に居ても並ぶ", contests.anyone_running(bucket) is not None
          and listed() == ["冒険者12", "冒険者13", "やめる"], listed())
    app.player.location = Facility("s", "general_store", "雑貨屋")
    check("ギルドの外では出さない", not offered() and build(app, view, None) is None)
    app.player.location = Facility("g", "guild", "冒険者ギルド")
    for npc_id in ("11", "13"):
        calls.roster.bench(app, npc_id)
    check("相手が1人でも、一覧から選ぶ", offered() == ["ライバルと勝負する"] and listed() == ["冒険者12", "やめる"], listed())
    label = lambda: [duels.hudicons.label_text(row) for row in duels.hudicons.menu_entries(app)      # noqa: E731
                     if row["key"] == duels.ICON_KEY]
    titles = label()
    calls.give_up(app)
    calls.roster.bench(app, "12")
    check("画面左下の一覧の題は、ライバルが居ても居なくても同じ", titles == label() == ["ライバル冒険者"], (titles, label()))
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_many_rounds():
    print("[3人まで: 狙いも1つずつ]")
    module, ctx, app, calls, rivalry, bucket = three(CONTEST_ENABLED=False)
    aims = lambda: [(row["rival"]["id"], row["target"]["quest"]) for row in rivalry.everyone(bucket) if row["target"]]  # noqa: E731
    open_board(ctx, app)
    check("狙うのは1人だけ・居る街の人が先", len(aims()) == 1 and aims()[0][0] == "11", aims())
    check("札はその人の名前", any("冒険者11が狙っている" in text for text in board_texts(app)), board_texts(app))
    elapse(ctx, app, 60)
    check("片付けると、その人の戦績に付く", rivalry.person(bucket, "11")["score"]["rival"] == 1
          and rivalry.person(bucket, "12")["score"]["rival"] == 0, bucket)
    check("知らせは1度だけ", tell_count(ctx, app, "貼り紙が剥がされている") == 1)
    app.game_variables["party"].append("11")
    check("仲間にしている人の噂だけ外す", "片付けたと噂" not in (notes_for(app, "10") or ""), notes_for(app, "10"))
    app.game_variables["party"].remove("11")
    check("仲間でなければ噂になる", "冒険者11が" in (notes_for(app, "10") or ""), notes_for(app, "10"))
    for row in rivalry.everyone(bucket):
        row["target"] = None
    bucket["next_day"] = None
    rivalry.person(bucket, "11")["away_until"] = 10 ** 6
    app.player.current_area = app.world.areas["1"]
    open_board(ctx, app)
    check("休んでいる人が居れば、ほかの人が狙う", aims() == [("13", "5")], aims())
    finish_quest(ctx, module, app, "5")
    check("先に片付けると、狙っていた人の態度が和らぐ", rivalry.person(bucket, "13")["rival"]["stance"] == 1
          and rivalry.person(bucket, "12")["rival"]["stance"] == 0, bucket)
    app.world.characters["11"].config["is_dead"] = True
    elapse(ctx, app, 1)
    check("1人が亡くなっても、ほかの人はそのまま", rivalry.ids(bucket) == ["12", "13"], rivalry.ids(bucket))
    text = tool_part().describe(json.loads(json.dumps(rivalry.order_bucket(bucket))))
    check("設定画面の様子に全員が出る", "冒険者12" in text and "冒険者13" in text and text.count("態度: ") == 2, text)
    check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, rivalry, bucket = three(CONTEST_ENABLED=False)
    module._store()["rng"].value = 0.99
    open_board(ctx, app)
    elapse(ctx, app, 45)
    first = rivalry.person(bucket, "11")
    check("しくじって休むのは当人だけ", first["failure"] and first["away_until"] > ui.game_day(app)
          and rivalry.person(bucket, "12")["away_until"] is None, bucket)
    elapse(ctx, app, 11)
    check("休んでいる間も、ほかの人は狙う", aims() and aims()[0][0] != "11", (aims(), bucket["next_day"]))
    check("例外が無い", not ctx.errors, ctx.errors)


def tell_count(ctx, app, words):
    """掲示板を2回開いて、その言葉の入った知らせが出た数。"""
    app.texts[:] = []
    app.player.current_area = app.world.areas["0"]
    open_board(ctx, app)
    open_board(ctx, app)
    return sum(1 for text in app.texts if words in text)


def tool_part():
    spec = importlib.util.spec_from_file_location("rival_tool", os.path.join(MOD_DIR, "tool.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def scene_many_stop():
    print("[3人まで: 止めに来るのは1人ずつ]")
    module, ctx, app, calls, rivalry, bucket = three(CONTEST_ENABLED=False)
    part = module_part(module, "reckoning")
    rows, came = [], []
    real = (part.crimes, part.showdown.launch, part.wanted.total_weight, part.showdown.say)
    part.crimes = types.SimpleNamespace(
        weight=lambda app, since_id=0: sum(row["w"] for row in rows if row["id"] > since_id),
        last_id=lambda app: max([row["id"] for row in rows] or [0]), public=lambda app, unsettled=False: list(rows),
        settle=lambda app, how="": rows.clear())
    part.wanted.total_weight = lambda player: 0
    part.showdown.say = lambda app, text: app.texts.append(text)
    part.showdown.launch = lambda app, owner, npc_id, data, **kw: came.append((npc_id, data["last"], data["broken"])) or True
    env = part.showdown._window()["stories"][module.OWNER + ":reckoning"][1].env
    street = Facility("s", "inn", "灯り亭")
    part.modfacility = types.SimpleNamespace(is_top_screen=lambda buttons: True)

    def visit():
        came[:] = []
        arrive(ctx, app, street)
        return list(came)
    try:
        check("罪が軽ければ来ない・外せる", visit() == [] and calls.roster.model_of(app)["held"] is False)
        rows.append({"id": 1, "w": 15})
        model = calls.roster.model_of(app)
        check("止めに来る重さに届いたら、誰も外せない", model["held"] and calls.roster.bench(app, "13")["count"] == 3, model["held"])
        check("来るのは1人（加えた順）", visit() == [("11", False, False)], came)
        env.came(app, "11")
        active, part.showdown.active = part.showdown.active, lambda app: {"owner": module.OWNER + ":reckoning", "npc": "11"}
        check("対決の最中は、相手を外せない", calls.roster.bench(app, "11")["count"] == 3
              and calls.roster.model_of(app)["held"])
        part.showdown.active = lambda app: {"owner": "336:hunter", "npc": "9"}
        check("ほかの筋の対決なら外せる", not calls.roster.model_of(app)["held"])
        part.showdown.active = active
        env.beaten(app, "11")
        check("同じ罪で、ほかの人は来ない", visit() == [] and not calls.roster.model_of(app)["held"], came)
        rows.append({"id": 2, "w": 15})
        check("次の罪では、対決をしたことのある人が先（命懸け）", visit() == [("11", True, False)], came)
        app.game_variables["party"].append("11")
        check("その人が来られなければ、ほかの人が来る", visit() == [("12", False, False)], came)
        app.game_variables["party"].remove("11")
        env.came(app, "12")
        env.promised(app, "12")
        check("約束の間は、誰も外せない・誰も来ない", calls.roster.model_of(app)["held"] and visit() == [], came)
        rows.append({"id": 3, "w": 15})
        check("約束を破れば、約束した人が来る", visit() == [("12", False, True)], came)
        check("約束を破った知らせ", any("冒険者12との約束を破った" in text for text in app.texts), app.texts)
        app.world.characters["12"].config["is_dead"] = True
        env.slain(app, "12")
        check("討った人だけが台帳から消える", rivalry.ids(bucket) == ["11", "13"], rivalry.ids(bucket))
        module.RIVAL_STOP_ENABLED = False
        check("対決を切っていれば、罪があっても外せる", calls.roster.bench(app, "13")["count"] == 1)
    finally:
        part.crimes, part.showdown.launch, part.wanted.total_weight, part.showdown.say = real
    check("例外が無い", not ctx.errors, ctx.errors)


def swap_world(app, name="別の世界"):
    """同じ app のまま、別の世界×主人公を開いた形にする。人物の id は同じで、名前が違う。戻す関数を返す。"""
    kept = {key: getattr(app, key) for key in ("world", "player", "save_data_dict", "world_dict") if hasattr(app, key)}
    other = make_world(days=900, player_level=80)
    other.save_data_dict["world_data"]["world_name"] = name
    other.save_data_dict["player_data"]["name"] = other.player.name = "別の主人公"
    for character in other.world.characters.values():
        character.name = "別の世界の" + character.name
    for key in kept:
        setattr(app, key, getattr(other, key))
    return lambda: [setattr(app, key, value) for key, value in kept.items()]


def load_again(ctx, app):
    """いまの世界をゲームのロードで読み直した形にする。"""
    ctx.hook("__main__:InstantaleApp.load_game_new")(lambda self: None, app)
    redraw(ctx, app)


def scene_older_save_keeps_file():
    print("[前のセーブを開いただけでは、台帳のファイルを変えない]")
    from instantale_modloader import state
    module, ctx, app = ready()
    worlds = module._store()["worlds"]
    key = worlds.playthrough(app)
    today = app.world.days_elapsed
    module.RIVAL_CHANCE_PERCENT = 0

    def rival(bucket):
        return (bucket.get("rival") or {}).get("id")

    def on_disk():
        return rival(ctx.read_json(worlds.path(key)))
    chosen = rival(worlds.load(key))
    check("（ライバルが居る）", chosen is not None and on_disk() == chosen, on_disk())
    app.world.days_elapsed = today - 50
    load_again(ctx, app)
    check("前のセーブでは、後の日に加わった人を外す", rival(worlds.load(key)) is None, worlds.load(key))
    check("ファイルには残っている", on_disk() == chosen, on_disk())
    app.world.days_elapsed = today
    load_again(ctx, app)
    check("元のセーブに戻せば残っている", rival(worlds.load(key)) == chosen)
    app.world.days_elapsed = today - 50
    load_again(ctx, app)
    check("前のセーブのまま保存したら書く", state.write_held(app) == ["rival_adventurer"] and on_disk() is None, on_disk())
    check("エラーなし", not ctx.errors, ctx.errors)


def held_llm():
    """返事を止めておける LLM。`(頼まれたプロンプト, 頼まれた合図, 返す合図, 元へ戻す関数)`。"""
    from instantale_modloader import llm
    asked, started, gate = [], threading.Event(), threading.Event()
    real = (llm.ask, llm.create_structure)

    def ask(ctx, manager, message, **kw):
        asked.append(message[0]["content"])
        started.set()
        gate.wait(10.0)
        return None

    def undo():
        gate.set()
        llm.ask, llm.create_structure = real
    llm.create_structure = lambda ctx, name, fields, **kw: (name,)
    llm.ask = ask
    return asked, started, gate, undo


def scene_other_playthrough():
    print("[背景の仕事の間に、別の周回を開く]")
    for waiting in (False, True):
        label = "（行列待ち）" if waiting else "（返事待ち）"
        asked, started, gate, undo = held_llm()
        try:
            module, ctx = fresh_mod(INTRO_USE_LLM=True, CONTEST_ENABLED=True)
            app = make_world()
            use(app)
            app.world.quests["80"] = quest("80", "1", "通りがかりの依頼", 10)
            ctx.hook("__main__:QuestEndManager.execute")(
                lambda self: app.world.quests["80"]["config"].update(status="completed"), QuestEnd(app))
            started.wait(10.0)
            worlds = module._store()["worlds"]
            key, npc_id = worlds.playthrough(app), "11"
            if waiting:
                npc_id = "12"
                duels_of(module).roster.add(app, npc_id)
            back = swap_world(app)
            gate.set()
            module._store()["worker"].drain(10.0)
            row = module_part(module, "rivalry").person(worlds.load(key), npc_id)
            check("語りを元の周回へ書かない" + label, not row["rival"].get("intro") and row.get("contest") is None, row)
            check("別の周回の人物で頼まない" + label, not any("別の世界の" in text for text in asked), asked[-1])
            back()
            load_again(ctx, app)
            module._store()["worker"].drain(10.0)
            row = module_part(module, "rivalry").person(worlds.load(key), npc_id)
            check("元の周回を読み込むと頼み直す" + label, "冒険者" + npc_id in (row["rival"].get("intro") or "")
                  and "別の世界の" not in row["rival"]["intro"], row["rival"])
            check("例外が無い" + label, not ctx.errors, ctx.errors)
        finally:
            undo()

    for waiting in (False, True):
        label = "（行列待ち）" if waiting else "（返事待ち）"
        module, ctx, app, calls, duel = contest_ready(accept=False)
        asked, started, gate, undo = held_llm()
        try:
            module.CONTEST_USE_LLM = True
            worlds = module._store()["worlds"]
            key = worlds.playthrough(app)
            contest = contest_of(module, app)
            contest.update(ready=False, line="")
            job = {"kind": "offer", "app": app, "key": key, "rival": "11"}
            if waiting:
                back = swap_world(app)
                gate.set()
                duel_worker(module, job)
                check("別の周回では品を頼まない" + label, not asked, asked)
            else:
                module._store()["worker"].enqueue(job)
                started.wait(10.0)
                back = swap_world(app)
                gate.set()
                module._store()["worker"].drain(10.0)
            contest = worlds.load(key)["contest"]
            check("賭けを元の周回へ書かない" + label, not contest["ready"] and contest["line"] == "", contest)
            back()
            load_again(ctx, app)
            module._store()["worker"].drain(10.0)
            check("元の周回を読み込むと、賭けも頼み直す" + label, worlds.load(key)["contest"]["ready"])
            check("例外が無い" + label, not ctx.errors, ctx.errors)
        finally:
            undo()


def duel_worker(module, job):
    worker = module._store()["worker"]
    worker.enqueue(job)
    worker.drain(10.0)


def scene_contest_saved():
    print("[決着で金か品が動いたら保存する]")
    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    for number in range(2):
        clear_new(ctx, module, app, number)
    before = app.saves
    seen = []
    app.save_game = lambda: (seen.append(app.player.gold), setattr(app, "saves", app.saves + 1))
    clear_new(ctx, module, app, 2)
    check("勝って金を受け取った後に1回", app.saves == before + 1 and seen == [5600], (before, app.saves, seen))

    module, ctx, app, calls, duel = contest_ready(roll=0.99)
    contest_of(module, app)["stake"]["item"] = {
        "name": "潮鳴りの短剣", "description": "", "item_type": "weapon", "item_sub_type": "small",
        "item_appearance": "a dagger", "rarity": "rare", "value": 28}

    def maker(name, description, item_type, sub, value, appearance, rarity, obtainer):
        obtainer.inventory["item_1"] = Item(name, value)
        return obtainer.inventory["item_1"], "item_1"

    app.generate_item_from_item_data = maker
    app.save_game = lambda: (seen.append(sorted(app.player.inventory)), setattr(app, "saves", app.saves + 1))
    before, seen[:] = app.saves, []
    for number in range(3):
        clear_new(ctx, module, app, number)
    check("品を受け取った後に1回", app.saves == before + 1 and seen == [["item_1"]], (before, app.saves, seen))

    for label, spend in (("宿に泊まって", lambda: stay(ctx, app)), ("日を過ごして", lambda: elapse(ctx, app, 7))):
        module, ctx, app, calls, duel = contest_ready()
        before = app.saves
        for _ in range(2):
            spend()
        check(label + "も、決着までは保存しない", app.saves == before, (before, app.saves))
        spend()
        check(label + "負けて払った後に1回", app.saves == before + 1 and app.player.gold == 4400,
              (before, app.saves, app.player.gold))
        check("例外が無い", not ctx.errors, ctx.errors)

    module, ctx, app, calls, duel = contest_ready(CONTEST_STAKE_PERCENT=0)
    before = app.saves
    for _ in range(3):
        stay(ctx, app)
    check("何も動かなければ保存しない", app.saves == before and contest_of(module, app) is None, (before, app.saves))


def scene_suffix_brackets():
    print("[括弧の入った名前の添え字]")
    module, ctx, app = ready()
    app.world.characters["11"].name = "レオン（影）"
    open_board(ctx, app)
    for _ in range(3):
        redraw(ctx, app)
    texts = [text for text in board_texts(app) if text.startswith("古城")]
    check("描き直しても狙いの添え字は1つ", len(texts) == 1 and texts[0].count("レオン（影）") == 1
          and texts[0].startswith("古城（北）の亡霊（"), texts)
    bucket_of(module, app)["target"] = None
    redraw(ctx, app)
    check("狙いが無くなれば剥がれ、題名の括弧は残る", "古城（北）の亡霊" in board_texts(app), board_texts(app))

    module, ctx, app, calls, duel = contest_ready(accept=False)
    app.world.characters["11"].name = "レオン（影）"
    calls.accept(app)
    contest_of(module, app)["current"] = {"quest": "1", "area": "0", "title": "古城（北）の亡霊", "difficulty": 30}
    open_board(ctx, app)
    for _ in range(3):
        redraw(ctx, app)
    texts = [text for text in board_texts(app) if text.startswith("古城")]
    check("勝負で挑んでいる添え字も1つ", texts == ["古城（北）の亡霊（レオン（影）が挑んでいる）"], texts)
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_party_rumors():
    print("[ライバルを仲間にしている間の噂]")
    module, ctx, app = ready()
    bucket_of(module, app)["taken"]["1"] = {"area": "0", "title": "昔の依頼", "day": 95, "told": True, "by": "先代の冒険者"}
    app.game_variables["party"].append("11")
    check("ほかの人の片付けた依頼は噂になる", "昔の依頼" in (notes_for(app, "10") or ""), notes_for(app, "10"))
    bucket_of(module, app)["taken"]["1"]["by"] = "冒険者11"
    check("仲間の片付けた依頼は噂にしない", notes_for(app, "10") is None, notes_for(app, "10"))


def scene_contest_hidden_quest():
    print("[掲示板に出さない依頼は勝負に数えない]")
    quest_board.reset()
    try:
        module, ctx, app, calls, duel = contest_ready(roll=0.99)
        hidden = ["300"]
        quest_board.declare_kept_off("336_test", ctx, lambda a: list(hidden))
        app.world.quests["300"] = quest("300", "0", "裏の仕事", 30)
        app.current_quest_data = app.world.quests["300"]

        def finish(self):
            app.current_quest_data = None
            app.world.quests["300"]["config"]["status"] = "completed"
            hidden.clear()              # 出さない側の MOD が、終わりの処理の中で記録を片付ける
        ctx.hook("__main__:QuestEndManager.execute")(finish, QuestEnd(app))
        contest = contest_of(module, app)
        check("どちらの件数も動かない", contest["player"] == [] and contest["rival"] == [], contest)
        clear_new(ctx, module, app, 1)
        check("掲示板の依頼は数える", len(contest_of(module, app)["player"]) == 1, contest_of(module, app))
        check("例外が無い", not ctx.errors, ctx.errors)
    finally:
        quest_board.reset()


def scene_contest_moved_rival():
    print("[用意した後にライバルが街を移った勝負]")
    from instantale_modloader import arrivals
    for by_view in (False, True):
        arrivals.reset()
        module, ctx, app, calls, duel = contest_ready(accept=False)
        app.world.areas["0"].adventurer_npcs.remove("11")
        app.world.areas["1"].adventurer_npcs.append("11")
        check("（前提）用意した街は元の街", contest_of(module, app)["area"] == "0", contest_of(module, app))
        app.player.current_area = app.world.areas["1"]
        if by_view:
            calls.hear(app)
        else:
            bucket_of(module, app)["topics"] = []
            chosen = arrive(ctx, app, Facility("g1", "guild", "灰の会館"), area="1")
            check("（前提）勝負を持ちかけに来る", len(chosen) == 1 and "勝負" in opening(ctx, app), chosen)
        contest = contest_of(module, app)
        check("勝負の街は持ちかけた街（{}）".format("画面で聞く" if by_view else "声かけ"),
              contest["told"] and contest["area"] == "1", contest)
        check("例外が無い", not ctx.errors, ctx.errors)


def scene_returning_flag():
    print("[依頼の終わりが途切れても、日数を数える・放棄の帰りは数えない]")
    from instantale_modloader import quest_ends

    def boom(self):
        raise RuntimeError("検査の例外")

    module, ctx, app, calls, duel = contest_ready()
    app.current_quest_data = app.world.quests["3"]
    try:
        ctx.hook("__main__:QuestEndManager.execute")(boom, QuestEnd(app))
    except RuntimeError:
        pass
    check("例外で終わった依頼は件数に入れない", contest_of(module, app)["player"] == [], contest_of(module, app))
    elapse(ctx, app, 7)
    check("その後の日数は数える", len(contest_of(module, app)["rival"]) == 1, contest_of(module, app))

    # 手が空くのを待つ処理を溜めておく（ゲームでは、終わりの処理が全部済んだ後に来る）
    waiting, real = [], ui.Screen.when_idle
    ui.Screen.when_idle = lambda self, app, then, **kw: waiting.append(then)

    def settle_down():
        while waiting:
            waiting.pop(0)()

    try:
        module, ctx, app, calls, duel = contest_ready()
        settle_down()
        calls.quest_ending()
        calls.quest_ended(None)
        elapse(ctx, app, 7)
        check("app が読めなくても下りる", len(contest_of(module, app)["rival"]) == 1, contest_of(module, app))

        module, ctx, app, calls, duel = contest_ready()
        settle_down()
        quest_ends.on_retire("344_test", ctx, after=lambda call: elapse(ctx, app, 14))
        ctx.hook("__main__:QuestRetireManager.execute")(lambda self: None, types.SimpleNamespace(app=app))
        quest_ends.off_retire("344_test")
        settle_down()
    finally:
        ui.Screen.when_idle = real
    check("放棄の帰りの日数は数えない", contest_of(module, app)["rival"] == [], contest_of(module, app))
    elapse(ctx, app, 7)
    check("放棄の後の日数は数える", len(contest_of(module, app)["rival"]) == 1, contest_of(module, app))
    check("例外が無い", not ctx.errors, ctx.errors)


def scene_rest_reason():
    print("[休んでいる訳]")
    module, ctx, app, calls, duel = contest_ready(accept=False)
    window, rivalry = module_part(module, "window"), module_part(module, "rivalry")
    story = module_part(module, "reckoning").showdown._window()["stories"][module.OWNER + ":reckoning"][1].env
    bucket = bucket_of(module, app)
    bucket["rival"]["intro_told"] = True
    story.beaten(app, "11")
    model = calls.model_of(app)
    check("対決で負けた休みは、しくじりと書かない", model["away"] == 30 and model["away_failed"] is False, model)
    bucket["failure"] = {"quest": "1", "area": "0", "title": "古城", "day": 90, "told": True, "until": 120}
    check("前のしくじりの記録が残っていても同じ", calls.model_of(app)["away_failed"] is False)
    check("しくじりの休みと取り違えて本人に渡さない", "しくじって怪我" not in (notes_for(app, "11") or ""), notes_for(app, "11"))
    bucket["away_until"] = 120
    check("しくじった休みは今までどおり", calls.model_of(app)["away_failed"] is True
          and "しくじって怪我" in notes_for(app, "11"), notes_for(app, "11"))
    check("休む日の無い記録も、しくじりの休みと読む", rivalry.resting_failure(
        {"away_until": 120, "failure": {"day": 90}}, 100) == {"day": 90})
    with i18n.override("en"):
        check("文に訳がある", window.t(window.MOVE_BEATEN, days=3) == "Hurt and resting for about 3 more days.",
              window.t(window.MOVE_BEATEN, days=3))

    module, ctx, app = ready(roll=0.99)
    open_board(ctx, app)
    elapse(ctx, app, 45)
    bucket = bucket_of(module, app)
    check("しくじりに休む日を控える", bucket["failure"]["until"] == bucket["away_until"], bucket["failure"])


def scene_tool_text():
    print("[設定画面の説明と設定の数]")
    with io.open(os.path.join(MOD_DIR, "tool.py"), encoding="utf-8") as fh:
        source = fh.read()
    with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as fh:
        declared = json.load(fh)["settings"]
    check("冒頭の件数が宣言と同じ", "宣言の設定は {} 項目".format(len(declared)) in source, len(declared))
    check("設定の注記にも指名がある", "指名" in declared["APPROACH_CHANCE_PERCENT"]["note"]["ja"],
          declared["APPROACH_CHANCE_PERCENT"]["note"])


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    scene_pure()
    scene_draw()
    scene_intro()
    scene_aim()
    scene_english()
    scene_english_prompts()
    scene_urgent()
    scene_reserved_and_story()
    scene_skip_conversation_quest()
    scene_kept_off()
    scene_taken()
    scene_failure()
    scene_player_wins()
    scene_party()
    scene_gone()
    scene_notes()
    scene_load()
    scene_older_save_keeps_file()
    scene_store()
    scene_approach()
    scene_tool()
    scene_redraw()
    for scene in (scene_contest_pure, scene_contest_offer, scene_contest_run, scene_contest_end, scene_contest_llm,
                  scene_contest_english, scene_many_pure, scene_many_older_save, scene_pick,
                  scene_many_contest, scene_many_view, scene_opponents, scene_many_rounds, scene_many_stop,
                  scene_other_playthrough, scene_contest_saved, scene_suffix_brackets, scene_party_rumors,
                  scene_contest_hidden_quest, scene_contest_moved_rival, scene_returning_flag, scene_rest_reason,
                  scene_tool_text):
        scene()
    print()
    if failures:
        print("FAILED: {}".format(failures))
        return 1
    print("all ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
