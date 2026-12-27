# -*- coding: utf-8 -*-
"""罪の記録を書く側と、罪を見て動く側をゲーム抜きで通す（336・339・354）。

    python tools/tests/test_crime_misdeeds.py

  自由行動の罪 … 要約の答えの読み。手配度が下がっていれば、答えによらず発覚
  裏の仕事     … 種類ごとの段階と、知れ渡り方
  仲間の考え   … 離脱が起きうる話と、判定の答えの読み
  ライバル     … 止めに来る条件・約束の行方・成長の割合（354）
  刺客の選び方 … 内心で反感を持つ人・よその勢力の一員は来ない（339）
"""
import importlib
import os
import shutil
import sys
import tempfile
import threading
import types

from modkit import BaseCtx, mod_folder

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import bonds, crimes, llm, showdown, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


def part_of(suffix, name):
    """MOD のフォルダをパッケージに見立てて、その中のモジュールを1つ読む。"""
    package = types.ModuleType("misdeeds_test" + suffix)
    package.__path__ = [mod_folder(suffix)]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + "." + name)


class Ctx(BaseCtx):
    def __init__(self, state_dir):
        self.state_dir = state_dir

    def log_exc(self, msg):
        raise AssertionError(msg)


def free_action():
    print("自由行動の罪")
    loot = part_of("_crime_overhaul", "loot")
    answer = {loot.CRIME_FIELD: "財布のすり取り", loot.TARGET_FIELD: "酔った冒険者", loot.LEVEL_FIELD: 2,
              loot.NOTICED_FIELD: 0}
    check("段階は答えより1つ小さい", loot.crime_of(answer) == ("財布のすり取り", "酔った冒険者", crimes.THEFT, crimes.SECRET),
          loot.crime_of(answer))
    check("罪なし・行いの無い答え・読めない答えは None",
          loot.crime_of(dict(answer, **{loot.LEVEL_FIELD: 0})) is None
          and loot.crime_of(dict(answer, **{loot.CRIME_FIELD: " "})) is None
          and loot.crime_of(dict(answer, **{loot.LEVEL_FIELD: "?"})) is None)
    check("知れ渡り方は 0〜2 で、欠けていれば秘密",
          [loot.crime_of(dict(answer, **{loot.NOTICED_FIELD: value}))[3] for value in (0, 1, 2, None)]
          == [crimes.SECRET, crimes.RUMOR, crimes.FOUND, crimes.SECRET])

    # 要約の包みを通す。手配度は、要約が返った後にゲームが下げる
    law, written, waiting = {"value": 10}, [], []
    ctx = Ctx(tempfile.mkdtemp(prefix="crime_misdeeds_"))
    env = types.SimpleNamespace(
        ctx=ctx, owner="336", write=lambda text: None, cfg=types.SimpleNamespace(LOOT_ENABLED=False),
        screen=types.SimpleNamespace(when_idle=lambda app, then, **kw: waiting.append(then)),
        area_difficulty=lambda a: 1, quest_reward=lambda d: 100, refresh_gold=lambda a: None,
        misdeed=lambda app, what, stage, spread, **kw: written.append((what, stage, spread, kw["area"], kw["seen"])))
    fakes = {"find_app": lambda: app, "gold_of": lambda a: 0, "current_area": lambda a: "5",
             "area_id_of": lambda area: area, "party_member_ids": lambda a: ["1"],
             "area_record": lambda player, area: law, "lawfulness_of": lambda record: record["value"]}
    app = types.SimpleNamespace(player=object())
    saved, saved_watch = {name: getattr(ui, name) for name in fakes}, llm.watch_aliases
    for name, fake in fakes.items():
        setattr(ui, name, fake)
    llm.watch_aliases = lambda *a, **k: None
    try:
        loot.install(env)
        summarizer = ctx.hooks[next(t for t in ctx.hooks if t.endswith(":" + loot.SUMMARIZER_TARGETS[0]))]

        def summed(noticed, drop):
            del written[:], waiting[:]
            law["value"] = 10

            def orig(*_args, **_kwargs):
                request = loot_pending(summarizer).request
                request["sent"], request["answer"] = True, dict(answer, **{loot.NOTICED_FIELD: noticed})
                return {"summary": "", "lawfulness_loss": 3}
            summarizer(orig)
            early = list(written)
            law["value"] -= drop
            for then in waiting:
                then()
            return early, written[0] if written else None
        early, row = summed(0, 0)
        check("画面が整うまで書かない（手配度がまだ下がっていない）", early == [], early)
        check("手配度が下がらなければ答えのとおり。居合わせた仲間と土地も渡す",
              row == ("財布のすり取り", crimes.THEFT, crimes.SECRET, "5", ["1"]), row)
        check("手配度が下がれば、答えによらず発覚", summed(0, 20)[1][2] == crimes.FOUND)
        check("噂", summed(1, 0)[1][2] == crimes.RUMOR)
    finally:
        llm.watch_aliases = saved_watch
        for name, real in saved.items():
            setattr(ui, name, real)
        shutil.rmtree(ctx.state_dir, ignore_errors=True)


def loot_pending(summarizer):
    """要約の包みが使うスレッドごとの控え。`orig` の中から、送信の代わりに答えを置く。"""
    for cell in summarizer.__closure__ or ():
        try:
            found = cell.cell_contents
        except ValueError:
            continue
        if hasattr(found, "request"):
            return found
        for inner in getattr(found, "__closure__", None) or ():
            if hasattr(getattr(inner, "cell_contents", None), "request"):
                return inner.cell_contents
    raise AssertionError("the pending request is not found")


def under_jobs():
    print("裏の仕事")
    misdeeds = part_of("_crime_overhaul", "misdeeds")
    underworld = part_of("_crime_overhaul", "underworld")
    check("全部の種類に段階がある", {kind["key"] for kind in underworld.KINDS} == set(misdeeds.JOB_STAGES),
          misdeeds.JOB_STAGES)
    check("証拠隠滅を頼んで噂になれば噂、手配度が下がれば発覚、どちらも無ければ秘密",
          (misdeeds.job_spread(True, True), misdeeds.job_spread(False, True), misdeeds.job_spread(False, False))
          == (crimes.RUMOR, crimes.FOUND, crimes.SECRET))
    check("前からの手配は重さで段階を決める", [misdeeds.old_stage(w) for w in (5, 20, 60)]
          == [crimes.THEFT, crimes.SABOTAGE, crimes.ROBBERY])


def companions():
    print("仲間の考え")
    conscience = part_of("_crime_overhaul", "conscience")
    check("盗みの話では離れない", not conscience.may_leave(crimes.THEFT, None, "turn", False))
    check("破壊工作からと、板挟みの話では離れうる", conscience.may_leave(crimes.SABOTAGE, None, "leave", False)
          and conscience.may_leave(None, "faction:f1", "turn", False))
    check("設定がオフの間と、裏稼業の冒険者は離れない", not conscience.may_leave(crimes.KILLING, None, "off", False)
          and not conscience.may_leave(crimes.KILLING, None, "turn", True))
    check("答えの読み。許していない離脱は不服、読めなければ None",
          [conscience.view_of(value, False) for value in ("accept", " Resent ", "leave", "?", None)]
          == ["accept", "resent", "resent", None, None] and conscience.view_of("leave", True) == "leave")


def rival():
    print("ライバル")
    reckoning = part_of("_rival_adventurer", "reckoning")
    check("罪の重さが届けば来る。約束の間は来ない。約束を破れば重さによらず来る",
          reckoning.comes({}, 15, 15) and not reckoning.comes({}, 14, 15)
          and not reckoning.comes({"promise": {"day": 1}}, 99, 15) and reckoning.comes({"broken": True}, 0, 15))
    check("必要な重さ 0 では来ない", not reckoning.comes({}, 5, 0))
    promised = {"promise": {"day": 100, "mark": 3}}
    days = reckoning.PROMISE_DAYS
    check("約束の行方", [reckoning.promise_result(promised, *args) for args in (
        (110, False, False), (110, True, False), (100 + days, False, True), (100 + days, False, False))]
        == [None, "broken", "broken", "kept"])
    check("約束が無ければ None", reckoning.promise_result({}, 200, True, True) is None)
    check("成長は日数に比例し、差の全部まで", reckoning.grow_share(0) == 0 and reckoning.grow_share(9999) == 1.0
          and reckoning.grow_share(reckoning.GROW_FULL_DAYS / 2.0) == 0.5)
    bucket = {}
    stop = reckoning.stop_of(bucket)
    check("控えの初期値", stop is bucket["stop"] and stop["losses"] == 0 and stop["promise"] is None)
    story = reckoning.Reckoning(types.SimpleNamespace())
    rows = [{"data": data} for data in ({"stance": 1}, {"stance": 1, "broken": True}, {"stance": 9, "last": True})]
    check("選択肢は 3つ → 約束を破れば1つ → 2度目も1つ（負ければ死ぬと書く）",
          [len(story.options(None, row)) for row in rows] == [3, 1, 1]
          and "負ければ死ぬ" in story.options(None, rows[2])[0][0])
    check("前に決着が付いていれば、勝ち負けによらず命懸け", [reckoning.is_last(s) for s in (
        {}, stop, {"losses": 1}, {"wins": 1}, {"losses": 0, "wins": 0, "day": 5})] == [False, False, True, True, False])
    keep = showdown.player_name
    showdown.player_name = lambda app, lang: "主人公"
    try:
        told = [story.fields(None, {"name": "好敵手", "data": data}, "ja")["again"]
                for data in ({"last": True}, {"last": True, "won": True}, {})]
    finally:
        showdown.player_name = keep
    check("前に負けたか勝ったかで、プロンプトの言い分が変わる", "裁きを受けさせた" in told[0]
          and "打ち負かされた" in told[1] and "裁き" not in told[1] and told[2] == "", told)
    check("2度目だけ見逃さない", [story.spares(None, row) for row in rows] == [True, True, False])
    check("態度は4段階に収める", story.stance(rows[2]) == len(reckoning.REASONS) - 1)

    check("負ければ死ぬ対決だけ、勝てばライバルが死ぬ", [story.slays(None, row) for row in rows] == [False, False, True])
    person, called = types.SimpleNamespace(config={"is_dead": True}), []
    kept = ui.character_of, showdown.say
    ui.character_of, showdown.say = lambda app, npc_id: person, lambda app, text: called.append(text)
    story.env.slain = lambda app, npc_id: called.append("slain")
    story.env.beaten = lambda app, npc_id: called.append("beaten")
    try:
        story.won(None, dict(rows[2], npc="9", name="好敵手"))
        person.config["is_dead"] = False
        story.won(None, dict(rows[0], npc="9", name="好敵手"))
        check("死んだら台帳を空にし、生きていれば休ませる", called[0] == "slain" and "二度と" in called[1]
              and called[2] == "beaten" and "深手" in called[3], called)
    finally:
        ui.character_of, showdown.say = kept

    order, passed = [], {}
    kept = showdown.speak, showdown.say, showdown.later, showdown.player_name
    showdown.speak, showdown.say = lambda *a, **k: order.append("speak"), lambda app, text: order.append("say")
    showdown.later = lambda app, label, fn, then=None: passed.update(fn=fn, then=then)
    showdown.player_name = lambda app, lang=None: "主人公"
    try:
        story.env.lost = lambda app, npc_id: order.append("lost")
        story.try_in_court = lambda app, row, event: order.append("trial")
        story.lost(None, dict(rows[0], npc="9", name="好敵手"))["then"](None)
        passed["fn"](None)
        check("負けを数えるのは、戦闘が片付いた後", order[0] == "lost")
        check("負けた後、台詞を待つ処理の中では裁判を始めない", order == ["lost", "speak"], order)
        passed["then"](None)
        check("待機表示を解いた後の処理で、引き渡しを知らせて裁判を始める", order[2:] == ["say", "trial"], order)
    finally:
        showdown.speak, showdown.say, showdown.later, showdown.player_name = kept


def rival_ledger():
    print("ライバルの台帳")
    rivalry, reckoning = part_of("_rival_adventurer", "rivalry"), part_of("_rival_adventurer", "reckoning")
    bucket = rivalry.new_bucket()
    bucket["rival"] = {"id": "9", "name": "好敵手", "chosen_day": 10}
    bucket["next_day"] = 400
    stop = reckoning.stop_of(bucket)
    for day, change in ((100, {"mark": 3, "day": 100}), (100, {"losses": 1}), (200, {"mark": 7, "day": 200}),
                        (200, {"promise": {"day": 200, "mark": 7}})):
        rivalry.keep_stop(bucket, day)
        stop.update(change)
    stop.update(grow_day=190, grow={"day": 90, "level": 5, "scores": {}}, grow_told=190)
    check("同じ日のセーブなら何も戻さない", rivalry.rewind(bucket, 200) is False and stop["promise"])
    check("日付をさかのぼったら、その後の対決と約束だけを忘れる", rivalry.rewind(bucket, 150)
          and (stop["losses"], stop["mark"], stop["day"], stop["promise"]) == (1, 3, 100, None)
          and reckoning.is_last(stop) and stop["grow_day"] is None and stop["grow"] is None, stop)
    check("依頼を狙う予定は、対決と一緒に消さない", bucket["next_day"] == 400)
    rivalry.rewind(bucket, 99)
    check("1度目の対決より前なら、次も1度目", not reckoning.is_last(stop) and stop["mark"] == 0 and stop["past"] == [], stop)
    rivalry.keep_stop(bucket, 100)
    bucket["away_until"] = 130
    stop["wins"] = 1
    rivalry.rewind(bucket, 99)
    check("負かした後の休みも戻る", bucket["away_until"] is None and stop["wins"] == 0)
    for day in range(300, 330):
        rivalry.keep_stop(bucket, day)
    check("控えは溜まり続けない", len(stop["past"]) == rivalry.STOP_PAST)

    print("ライバルの成長")
    clock, asked, told, book = {"day": 100}, [], [], rivalry.new_bucket()
    book["rival"] = {"id": "9", "name": "好敵手", "chosen_day": 10}
    env = types.SimpleNamespace(
        owner="354", write=lambda text: None, in_party=lambda app, npc_id: False, rival_name=lambda app, b: "好敵手",
        setting=lambda name: name == "RIVAL_GROWS", ledger=lambda app: ("k", book), rival_alive=lambda app, b: True,
        worlds=types.SimpleNamespace(lock=threading.RLock(), save=lambda key: None),
        screen=types.SimpleNamespace(when_idle=lambda app, then, **k: then()))
    fakes = {(showdown, "install"): lambda *a: None, (showdown, "provide"): lambda *a: None,
             (showdown, "block"): lambda *a: None, (showdown, "active"): lambda app: None,
             (showdown, "say"): lambda app, text: told.append(text), (ui, "game_day"): lambda app: clock["day"],
             (showdown, "strength_of"): lambda app, npc_id: {"level": 20, "scores": {"strength": 10}},
             (showdown, "match_strength"): lambda app, npc_id, share, start: asked.append((share, start)) or (20, 21)}
    kept = {spot: getattr(*spot) for spot in fakes}
    for spot, fake in fakes.items():
        setattr(spot[0], spot[1], fake)
    try:
        grow = reckoning.build(None, env)["days"]
        for clock["day"] in (100, 105, 110, 160, 220, 300):
            grow(None)
        check("始めた日からの割合で、始めた時の強さから育てる", [round(share, 3) for share, _start in asked] == [0.083, 0.5, 1.0, 1.0]
              and all(start["level"] == 20 and start["day"] == 100 for _share, start in asked), asked)
        check("腕を上げた知らせは30日に1度まで", len(told) == 4, told)
        clock["day"] = 50
        grow(None)
        check("日付をさかのぼったら、始めた日を取り直す", book["stop"]["grow"]["day"] == 50 and len(asked) == 4)
    finally:
        for spot, old in kept.items():
            setattr(spot[0], spot[1], old)


def reloads():
    print("待つ間に別のセーブを読み込んだとき")
    conscience = part_of("_crime_overhaul", "conscience")
    play, waits, log, rides = {"key": "W×P"}, [], [], {}
    nothing = lambda *a, **k: None  # noqa: E731
    screen = types.SimpleNamespace(when_idle=lambda a, then, **k: waits.append(then), say=lambda a, text: log.append("say"),
                                   paint_party=nothing)
    ledger = {}
    worlds = types.SimpleNamespace(lock=threading.RLock(), playthrough=lambda a: "k", load=lambda key: ledger, save=nothing)
    env = types.SimpleNamespace(ctx=types.SimpleNamespace(log_exc=nothing), owner="336", write=nothing, screen=screen,
                                worlds=worlds, cfg=types.SimpleNamespace(COMPANION_REACTION="turn"))
    app = types.SimpleNamespace()
    kept = [(holder, name, getattr(holder, name)) for holder, name in (
        (conscience.state, "playthrough_key"), (conscience.arrivals, "install"), (conscience.arrivals, "install_opening"),
        (conscience.arrivals, "on"), (conscience.modnpc, "install"), (conscience.modnpc, "register"),
        (conscience.talk_summary, "install"), (conscience.talk_summary, "ride"), (conscience.talks, "on"),
        (conscience.bonds, "leave"), (conscience.bonds, "part_company"), (conscience.bonds, "set_topic_view"),
        (conscience.bonds, "is_exempt"), (conscience.bonds, "topics"), (conscience.ui, "character_name"),
        (conscience.showdown, "player_name"), (conscience.showdown, "install"), (conscience.showdown, "declare_mode"),
        (conscience.bonds, "install"), (conscience.bonds, "exempt"))]
    for holder, name, _old in kept:
        setattr(holder, name, nothing)
    conscience.state.playthrough_key = lambda a: play["key"]
    conscience.talk_summary.ride = lambda owner, ctx, judge, settle, fields: rides.update(judge=judge, settle=settle)
    conscience.bonds.leave = lambda *a, **k: log.append("leave") or []
    conscience.bonds.set_topic_view = lambda *a, **k: log.append("view")
    conscience.bonds.topics = lambda a, npc_id: [{"key": "f", "scene": lambda lang: "場面"}]
    conscience.showdown.player_name = lambda a, lang=None: "主人公"
    try:
        conscience.install(env)
        for moment in ("判定を待つ間", "手が空くのを待つ間", ""):
            del waits[:], log[:]
            play["key"] = "W×P"
            ledger[conscience.STATE_KEY] = {"talk": {"npc": "2", "stage": None, "topic": "f"}}
            talk = {"app": app, "npc_id": "2", "name": "人物2", "player": "主人公", "status": "ok"}
            rides["judge"](talk)
            if moment == "判定を待つ間":
                play["key"] = "別×P"
            rides["settle"](talk, {conscience.VIEW_FIELD: "leave", conscience.WORDS_FIELD: "さよなら"})
            if moment == "手が空くのを待つ間":
                play["key"] = "別×P"
            for then in waits:
                then()
            check("{}に読み込んだら、決別を控えない".format(moment) if moment else "読み込んでいなければ決別を控える",
                  ("leave" in log) is (not moment), log)
    finally:
        for holder, name, old in kept:
            setattr(holder, name, old)


def senders():
    print("刺客の選び方")
    adventurers = part_of("_town_factions", "adventurers")
    rules = part_of("_town_factions", "rules")
    ctx = Ctx(tempfile.mkdtemp(prefix="crime_senders_"))
    ledger = {"factions": [{"id": "f1", "name": "同盟"}, {"id": "f2", "name": "騎士団"}], "towns": {"2": {"faction": "f1"}},
              "people": {"10": {"role": rules.MEMBER, "faction": "f1"}, "11": {"role": rules.MEMBER, "faction": "f2"},
                         "12": {"role": rules.DISSENTER, "town": "2"}, "13": {"role": rules.FOLLOWER, "town": "2"}}}
    pools, sent = [], []
    env = types.SimpleNamespace(
        ctx=ctx, owner="339", write=lambda text: None, worlds=None, rules=rules, ensure=lambda app: ledger,
        cfg=lambda: {}, prompt_text=lambda text, lang=None: text, notify=lambda key: None,
        pick_rng=types.SimpleNamespace(choice=lambda pool: pools.append(pool) or pool[0]))
    saved = showdown.candidates, showdown.install, showdown.launch, bonds.party, bonds.topic_view, ui.character_name
    showdown.install = lambda *a, **k: None
    showdown.candidates = lambda app, gap=None: [
        {"id": key, "former": key == "14", "level": 50} for key in ("10", "11", "12", "13", "14", "15")]
    showdown.launch = lambda app, owner, npc_id, data, **kw: sent.append((npc_id, data, kw["appear"])) or True
    ui.character_name = lambda app, npc_id: "人物" + str(npc_id)
    bonds.party = lambda app: ["10", "15"]
    try:
        tools = adventurers.install(env)
        check("差し向ける", tools["send"](None, ledger, ledger["factions"][0], 20, None) is True)
        check("よその勢力の一員と、内心で反感を持つ人は来ない",
              sorted(row["id"] for row in pools[0]) == ["10", "13", "14", "15"], pools[0])
        check("かつての仲間を先に並べ、名乗りも分ける", sent[0][0] == "14" and "かつての仲間" in sent[0][2], sent)
        showdown.candidates = lambda app, gap=None: []
        check("合う人が居なければ、新しい刺客に任せる",
              tools["send"](None, ledger, ledger["factions"][0], 20, None) is False)
        bonds.topic_view = lambda app, npc_id, key: bonds.RESENT if npc_id == "10" else None
        check("同じ勢力の仲間が不服のままなら、仲間の反応を見る", tools["split"](None, "f1") is True)
        check("よその勢力の刺客なら見ない", tools["split"](None, "f2") is False)
        bonds.topic_view = lambda app, npc_id, key: bonds.ACCEPT
        check("話し合って納得していれば見ない", tools["split"](None, "f1") is False)
    finally:
        (showdown.candidates, showdown.install, showdown.launch, bonds.party, bonds.topic_view,
         ui.character_name) = saved
        shutil.rmtree(ctx.state_dir, ignore_errors=True)


for scene in (free_action, under_jobs, companions, rival, rival_ledger, reloads, senders):
    scene()
print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
