# -*- coding: utf-8 -*-
"""ローダの窓口 `showdown`（世界に居る人物との対決）をゲーム抜きで通す。

    python tools/tests/test_showdown.py

  強さ         … 主人公に寄せて育てる。下げない・得意不得意の形は保つ・差の一部だけも埋められる
  候補         … 亡くなった人・休養中・同行者・外すと決めた人を除き、Lv の差で絞る（かつての仲間は絞らない）
  仲間の反応   … 許されていない行動は共に戦う。敵対は1人まで。id を写さない答えは並び順で当てる
  許される行動 … 不服の仲間だけが離れうる。敵対は強盗か殺しで不服のときだけ
  決着         … 勝っても相手は死なず休む。死亡の印は終了処理の前に外す。体力と手配度は戦う前へ戻す
  斬りかかる   … 会話中に対決の相手へ斬りかかったら、ゲームの戦闘を抜いて、受けて立つのと同じ処理へ進める
  自由入力の戦闘 … 受けて立ったときと同じく、相手の強さを揃え、仲間の離脱と敵対を反映する
  去らせる     … 支払いと知らせは会話を閉じた後。待つ間に別のセーブを読み込んだら何も起こさない
  負け         … かつての仲間は1度だけ見逃す。2度目は止めない（ゲームオーバー）
  寝返りへの負け … 相手を倒した後で寝返った仲間に負けたら、相手に負けたことにしない。相手は休む
  加入した相手 … 会話中に相手がパーティに入っても、同行者のまま敵になることは無い
  敵の率       … 敵に回った仲間の体力は元のまま
  閉じ方       … 次の場面へ進まない処理の後は、選択肢を描き直す。戦わずに済めば、相手の側に付くと決めた仲間も離れるだけ
  次の場面     … 待機表示を解いてから始め、元の選択肢を描き直さない
  読み直し     … 待つ間に別のセーブを読み込んだら取りやめる。同じセーブなら仲間に聞き直す
"""
import json
import os
import shutil
import sys
import tempfile
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import absences, bonds, choices, crimes, defeat, npcs, showdown, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


class Ctx(BaseCtx):
    def __init__(self, state_dir):
        self.state_dir = state_dir

    def log_exc(self, msg):
        raise AssertionError(msg)


def person(key, level, strength=20, constitution=10):
    scores = {"strength": strength, "constitution": constitution, "intelligence": 10}
    return types.SimpleNamespace(id=key, name="人物" + key, config={}, experience_level=level, ability_scores=dict(scores),
                                 original_ability_scores=dict(scores), max_hp=100, original_max_hp=100, current_hp=100,
                                 attack_power=1, magic_power=1, personality="", speech_style="", profile="")


NOW = {"day": 100, "party": [], "law": 10}
PEOPLE = {"1": person("1", 10), "2": person("2", 48), "3": person("3", 60), "4": person("4", 50), "5": person("5", 49)}
app = types.SimpleNamespace(player=person("player", 50, 40, 40), in_conversation=None, in_battle=None,
                            world=types.SimpleNamespace(characters=PEOPLE))
app.remove_party_member = lambda npc_id: NOW["party"].remove(npc_id)
app.get_party_leave_facility = lambda character: None
RECORD = {}
FAKES = {
    "game_day": lambda a: NOW["day"], "party_member_ids": lambda a: ["player"] + NOW["party"],
    "current_area": lambda a: "5", "area_id_of": lambda area: area, "area_name": lambda a, area: "土地" + str(area),
    "character_of": lambda a, npc_id: PEOPLE.get(str(npc_id)), "player_name": lambda a, fallback="": "主人公",
    "character_name": lambda a, npc_id: "人物" + str(npc_id),
    "world_areas": lambda a: {"5": types.SimpleNamespace(adventurer_npcs=["1", "2", "3", "4", "5"])},
    "area_record": lambda player, area: RECORD, "lawfulness_of": lambda record: NOW["law"],
    "set_lawfulness": lambda record, value: NOW.__setitem__("law", value)}


class Screen(object):
    """進行の部品が使う画面の代わり。会話を閉じる処理は、その場で続きを呼ぶ。"""

    def __init__(self):
        self.said, self.busy = [], 0

    def say(self, _app, text):
        self.said.append(text)

    def busy_on(self, _app):
        self.busy = 1

    def busy_off(self, _app, restore=True):
        self.busy = 0
        self.restored = restore

    def schedule(self, fn, delay=0.0):
        fn()

    def paint_party(self, _app):
        pass

    def end_conversation(self, app, entry, go, end_text=None, on_abort=None):
        go(app)

    def when_idle(self, app, then, **_kw):
        then()

    def run_phase(self, app, _text, body, **_kw):
        body(app)


class Model(types.SimpleNamespace):
    """LLM の答えのモデルの代わり。"""

    def __init__(self, data):
        super().__init__(**data)

    def model_dump(self):
        return dict(vars(self))


class Story(showdown.Challenger):
    def __init__(self):
        self.log = []

    def sender(self, app, row, lang):
        return "雇い主"

    def scale(self, app, row):
        return 200, 30

    def won(self, app, row):
        self.log.append("won")

    def escaped(self, app, row):
        self.log.append("escaped")

    def called_off(self, app, row, how):
        self.log.append(how)


def tools_of(ctx):
    tools = object.__new__(showdown._Tools)
    tools.ctx, tools.generation, tools.write, tools.screen = ctx, "g", lambda text: None, Screen()
    tools.save_soon = lambda app, why: None
    return tools


def begin(npc_id, former=True, phase=showdown.TALK, react=()):
    row = {"owner": "m", "npc": npc_id, "name": "人物" + npc_id, "phase": phase, "data": {"former": former},
           "react": list(react), "fight": None, "day": NOW["day"]}
    showdown._put(app, row)
    return showdown.active(app)


def main():
    ctx = Ctx(tempfile.mkdtemp(prefix="showdown_"))
    for module in (crimes, absences, bonds, showdown):
        setattr(sys, module._KEY_OVERRIDE_ATTR, "W×P")
        module._stores.bind(ctx, None)

    print("強さ")
    low = PEOPLE["1"]
    check("差の一部だけ埋める", showdown.match_strength(app, "1", 0.5) == (10, 30), low.experience_level)
    check("残りを埋める", showdown.match_strength(app, "1") == (30, 50))
    scores = low.ability_scores
    check("能力値は同じ倍率なので、得意なものは得意なまま", scores["strength"] > scores["constitution"], scores)
    check("体力はゲームの式で組み直す", low.max_hp == int(round(scores["constitution"] * 4 * 11.0)), low.max_hp)
    before = dict(PEOPLE["3"].ability_scores)
    showdown.match_strength(app, "3")
    check("主人公より高い Lv は下げない", PEOPLE["3"].experience_level == 60 and
          all(PEOPLE["3"].ability_scores[key] >= before[key] for key in before))
    check("寄せる差が無ければ None", showdown.match_strength(app, "3") is None)

    PEOPLE["9"] = slow = person("9", 20, 14, 9)
    slow.original_ability_scores["intelligence"] = slow.ability_scores["intelligence"] = 12
    app.player.ability_scores["intelligence"] = 16
    begun = showdown.strength_of(app, "9")
    for passed in range(10, 121, 10):
        showdown.match_strength(app, "9", passed / 120.0, begun)
    goal = sum(app.player.ability_scores.values()) / 3.0
    grown = slow.ability_scores
    check("少しずつ育てても、期間の終わりには Lv も能力値も揃う", slow.experience_level == 50
          and abs(sum(grown.values()) / 3.0 - goal) < 1, (slow.experience_level, grown, goal))
    check("得意と不得意の比率は崩れない", all(abs(grown[key] / float(begun["scores"][key]) - goal / (35 / 3.0)) < 0.1
                                               for key in grown), grown)
    check("揃った後は動かない", showdown.match_strength(app, "9", 1.0, begun) is None)
    del PEOPLE["9"]
    app.player.ability_scores["intelligence"] = 10

    print("候補")
    ids = lambda **kw: [row["id"] for row in showdown.candidates(app, **kw)]  # noqa: E731
    check("Lv の近い順", ids()[0] in ("1", "4") and ids()[-1] == "3", ids())
    check("Lv の差で絞る", "3" not in ids(gap=5) and "2" in ids(gap=5), ids(gap=5))
    PEOPLE["2"].relationship = {"player": {"relationship": ["家族"]}}
    bonds._write_person(app, "2", {"first": 1})
    check("主人公の家族は、かつて同行していても入らない", "2" not in ids(), ids())
    PEOPLE["2"].relationship = {}
    bonds._stores.bucket(app)[1]["people"].pop("2")
    PEOPLE["4"].config["is_dead"] = True
    absences.rest(app, "5", 30)
    NOW["party"] = ["2"]
    showdown.block("rival", ctx, lambda a: ["1"])
    check("亡くなった人・休養中・同行者・外すと決めた人は入らない", ids() == ["3"], ids())
    PEOPLE["4"].config["is_dead"] = False
    absences.end(app, "5")
    showdown.block("rival", ctx, lambda a: [])
    bonds._write_person(app, "3", {"first": 1})
    check("かつての仲間は Lv の差で落とさない", "3" in ids(gap=5)
          and next(r for r in showdown.candidates(app) if r["id"] == "3")["former"], ids(gap=5))

    print("仲間の反応")
    allowed = {"2": ["stay", "leave", "turn"], "4": ["stay"], "5": ["stay", "leave", "turn"]}
    replies = [{"id": "2", "act": "turn", "line": "止めます"}, {"id": "4", "act": "leave", "line": "さらば"},
               {"id": "5", "act": "turn", "line": "私も"}]
    got = {r["id"]: r for r in showdown.read_reactions({"replies": replies}, allowed)}
    check("敵対は1人まで。2人目からは離脱", got["2"]["act"] == "turn" and got["5"]["act"] == "leave", got)
    check("許されていない行動は共に戦う。食い違う台詞は出さない", got["4"] == {"id": "4", "act": "stay", "line": ""}, got)
    for name, broken in (("空", ["", "", ""]), ("混ざり物", [": 2", "4", "5"]), ("重なり", ["2", "2", "2"])):
        rows = [dict(row, id=key) for row, key in zip(replies, broken)]
        check("id が{}でも、件数がそろえば並び順で当てる".format(name),
              [r["act"] for r in showdown.read_reactions({"replies": rows}, allowed)] == ["turn", "stay", "leave"])
    check("件数が足りず id も合わなければ、共に戦う",
          [r["act"] for r in showdown.read_reactions({"replies": [{"id": "", "act": "turn"}]}, allowed)] == ["stay"] * 3)
    check("答えが無ければ、全員共に戦う", [r["act"] for r in showdown.read_reactions(None, allowed)] == ["stay"] * 3)

    print("許される行動")
    story, tools = Story(), tools_of(ctx)
    showdown.provide("m", ctx, story)
    showdown._window()["tools"] = tools
    row = begin("3")
    check("不満の無い仲間は共に戦うだけ", tools.allowed(app, row, "2") == ["stay"])
    bonds.set_view(app, "2", crimes.SABOTAGE, bonds.RESENT)
    check("破壊工作で不服なら離脱まで", tools.allowed(app, row, "2") == ["stay", "leave"])
    bonds.set_view(app, "2", crimes.ROBBERY, bonds.RESENT)
    check("強盗で不服なら敵対も", tools.allowed(app, row, "2") == ["stay", "leave", "turn"])
    showdown.declare_mode("m", ctx, lambda: "leave")
    check("設定が「離脱まで」なら敵対しない", tools.allowed(app, row, "2") == ["stay", "leave"])
    showdown.declare_mode("m", ctx, lambda: "off")
    check("設定がオフなら共に戦うだけ", tools.allowed(app, row, "2") == ["stay"])
    showdown.declare_mode("m", ctx, lambda: "turn")
    bonds.set_view(app, "2", crimes.KILLING, bonds.ACCEPT)
    check("納得している仲間は寝返らない", tools.allowed(app, row, "2") == ["stay"])
    crimes.record(app, "町長の暗殺", crimes.KILLING, spread=crimes.FOUND, seen=[])
    NOW["party"] = ["2", "4"]
    check("その場で初めて罪を知った仲間は離脱まで", tools.allowed(app, row, "4") == ["stay", "leave"])

    print("決着")
    row = begin("3")
    foe, built = PEOPLE["3"], types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3"])
    foe.max_hp = foe.original_max_hp = foe.current_hp = 500
    tools.battle_built(built)
    check("戦う前の体力と手配度を控える", row["phase"] == showdown.FIGHT and row["fight"]["law"] == 10
          and row["fight"]["hp"]["3"]["original_max_hp"] == 500, row)
    foe.max_hp, foe.current_hp, foe.config["is_dead"], NOW["law"] = 1000, 0, True, 0
    ended = types.SimpleNamespace(app=app, end_type="won")
    tools.battle_ending(ended)
    check("終了処理の前に死亡の印を外す（処理の中で保存される）", foe.config["is_dead"] is False and row["downed"])
    tools.battle_ended(ended)
    check("体力と手配度が戦う前へ戻る", (foe.max_hp, foe.current_hp, NOW["law"]) == (500, 500, 10),
          (foe.max_hp, foe.current_hp, NOW["law"]))
    check("相手は休養に入り、対決は終わる", absences.is_away(app, "3") and story.log == ["won"]
          and showdown.active(app) is None, story.log)
    absences.end(app, "3")
    del story.log[:]
    begin("3")
    tools.battle_built(built)
    tools.battle_ended(types.SimpleNamespace(app=app, end_type="escaped"))
    check("逃げたら休養に入らない", story.log == ["escaped"] and not absences.is_away(app, "3"), story.log)
    row = begin("3", phase=showdown.FIGHT)
    tools.battle_built(types.SimpleNamespace(app=app, enemy_type="random", enemy_content=None))
    check("別の戦闘が始まったら、前の対決は終わり", showdown.active(app) is None)

    print("命を懸けた対決")
    story.slays = lambda a, r: True
    party, NOW["party"] = NOW["party"], []
    for hp, dead in ((0, True), (5, False)):
        absences.end(app, "3")
        absences.end(app, "4")
        for key in ("3", "4"):
            PEOPLE[key].config["is_dead"] = False
        begin("3")
        tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3", "4"]))
        for key in ("3", "4"):
            PEOPLE[key].config["is_dead"], PEOPLE[key].current_hp = dead, hp
        tools.battle_ending(ended)
        saved_mark = PEOPLE["3"].config["is_dead"], PEOPLE["4"].config["is_dead"]
        tools.battle_ended(ended)
        if dead:
            check("体力が尽きた相手は死んだまま。敵に回った仲間は死なず休む", saved_mark == (True, False)
                  and npcs.is_dead(PEOPLE["3"]) and PEOPLE["3"].current_hp == 0 and not absences.is_away(app, "3")
                  and not npcs.is_dead(PEOPLE["4"]) and absences.is_away(app, "4"), saved_mark)
        else:
            check("勝って終わったなら、体力が残って見えても死ぬ", npcs.is_dead(PEOPLE["3"]) and PEOPLE["3"].current_hp == 0
                  and not absences.is_away(app, "3"), PEOPLE["3"].current_hp)
            PEOPLE["3"].config["is_dead"] = False
    begin("3")
    PEOPLE["3"].current_hp = 50
    tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3"]))
    tools.battle_ended(types.SimpleNamespace(app=app, end_type="escaped"))
    check("逃げたら相手は死なない", not npcs.is_dead(PEOPLE["3"]))
    for free in (False, True):
        PEOPLE["3"].current_hp = PEOPLE["3"].max_hp = 50
        begin("3")
        tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3"]))
        double = types.SimpleNamespace(id=None, name="人物3", current_hp=1)      # 読み直した後の敵は別の実体
        app.current_enemy_dict = {"人物31": double}
        tools.watch_enemy(types.SimpleNamespace(app=app))
        app.current_enemy_dict, double.current_hp = {}, 0
        done = types.SimpleNamespace(app=app, end_type=None if free else "won")
        tools.battle_ending(done)
        tools.battle_ended(done)
        check("読み直した後に倒しても死ぬ（勝敗の値が無い終わり方{}）".format("でも" if free else "でない回"),
              npcs.is_dead(PEOPLE["3"]) and not absences.is_away(app, "3"))
        PEOPLE["3"].config["is_dead"] = False
    app.current_enemy_dict = {}
    del story.slays
    NOW["party"] = party
    absences.end(app, "3")
    absences.end(app, "4")

    print("自由入力から始まった戦闘")
    party, NOW["party"] = NOW["party"], ["4"]
    for act, react, asking in (("turn", "側に付く", False), ("leave", "離れる", False), ("turn", "", True)):
        NOW["party"] = ["4"]
        PEOPLE["1"].experience_level, content = 10, ["1"]
        bonds._write_person(app, "4", {"left": None})
        begin("1", react=[{"id": "4", "act": act, "line": "止めます"}])
        if asking:
            showdown.active(app)["react"] = showdown.ASKING
        tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=content))
        if asking:
            tools.show_reactions(app, showdown.active(app), [{"id": "4", "act": act, "line": "遅れた台詞"}])
            check("仲間の答えが間に合わなければ、全員が共に戦う", NOW["party"] == ["4"] and content == ["1"]
                  and "人物4「遅れた台詞」" not in tools.screen.said)
        else:
            check("相手の強さを揃え、{}と決めた仲間も反映する".format(react), PEOPLE["1"].experience_level == 50
                  and NOW["party"] == [] and content == (["1", "4"] if act == "turn" else ["1"])
                  and bonds.parting(app, "4")["attacked"] is (act == "turn"), (content, NOW["party"]))
        showdown.finish(app)
    bonds._write_person(app, "4", {"left": None})
    NOW["party"], app.in_conversation = [], "1"
    PEOPLE["120"], PEOPLE["122"] = person("120", 30), person("122", 30)
    for content, last, swapped in ((["122"], 121, True), (["120"], 121, False), (["122"], None, False), (["122", "120"], 121, False)):
        PEOPLE["122"].config.clear()
        row, made = begin("1"), list(content)
        row["last_id"] = last
        tools.battle_built(types.SimpleNamespace(app=app, obj=types.SimpleNamespace(enemy_content=made),
                                                 enemy_type="specific", enemy_content=made))
        check("その場で作られた敵 → 本物の相手に差し替え、写しは退場" if swapped else "前から居る人物なら触らない {} {}".format(content, last),
              (made == ["1"] and row["phase"] == showdown.FIGHT and npcs.is_dead(PEOPLE["122"])) if swapped
              else (made == content and row["phase"] == showdown.TALK and not npcs.is_dead(PEOPLE["122"])), (made, row["phase"]))
        showdown.finish(app)
    check("人物の番号は大きい順に見る", showdown.last_character(app) == 122)

    print("会話中に斬りかかる")
    saved_fight, fought = tools.fight, []
    tools.fight = lambda a: fought.append(1)
    PEOPLE["122"].name = "似せた人物"
    battle = lambda *names: {"type": "start_battle", "player_opponents": list(names), "player_allies": []}  # noqa: E731
    say, make = {"type": "npc_say"}, {"type": "generate_npc"}
    forms = {"辞書": dict, "モデル": Model, "文字列": json.dumps}
    for form, build in forms.items():
        for names, taken in ((["人物1"], True), (["似せた人物"], True), (["まだ居ない人物"], True), (["人物5"], False), (["人物1", "人物5"], True)):
            row = begin("1")
            row["last_id"] = 121
            PEOPLE["122"].config.clear()
            del fought[:]
            req = types.SimpleNamespace(app=app, result=build({"think": "", "narration": "斬りかかった", "finished": False,
                                                               "process": [say, make, battle(*names)]}))
            tools.take_over(req)
            got = showdown.llm.as_dict(req.result)
            check("{}: {} なら{}".format(form, names, "引き取り、戦闘だけ抜いて行動を終わらせる" if taken else "ゲームに任せる"),
                  (len(got["process"]), got["finished"], len(fought)) == ((1, True, 1) if taken else (3, False, 0))
                  and got["narration"] == "斬りかかった", (got, fought))
            check("{}: 退場するのは、代わりに作られた人物だけ {}".format(form, names),
                  npcs.is_dead(PEOPLE["122"]) is (names == ["似せた人物"]) and not npcs.is_dead(PEOPLE["5"]))
            showdown.finish(app)
    saved_idle = tools.screen.when_idle
    for name, change, goes in (("ゲームが会話を閉じた", lambda row: setattr(app, "in_conversation", False), True),
                               ("別の相手との会話に移った", lambda row: setattr(app, "in_conversation", "5"), False),
                               ("対決が終わった", lambda row: showdown.finish(app), False)):
        row, app.in_conversation, waits = begin("1"), "1", []
        del fought[:]
        tools.screen.when_idle = lambda a, then, cancel_if=None, **_kw: waits.append((then, cancel_if))
        tools.take_over(types.SimpleNamespace(app=app, result={"process": [battle("人物1")], "finished": False}))
        change(row)
        then, cancel_if = waits[0]
        check("待つ間に{} → {}".format(name, "戦いへ進む" if goes else "取りやめる"), bool(cancel_if()) is not goes, cancel_if())
        showdown.finish(app)
    tools.screen.when_idle, app.in_conversation = saved_idle, "1"
    del fought[:]
    row = begin("1")
    req = types.SimpleNamespace(app=app, result={"process": [say], "finished": False})
    tools.take_over(req)
    check("戦闘を始めない答えは触らない", req.result == {"process": [say], "finished": False} and not fought)
    app.in_conversation = "5"
    req = types.SimpleNamespace(app=app, result={"process": [battle("人物1")], "finished": False})
    tools.take_over(req)
    check("別の相手との会話なら触らない", not fought and len(req.result["process"]) == 1)
    print("会話中に相手がパーティに入る")
    app.in_conversation = "1"
    join = lambda name: {"type": "join_to_player_party", "target": name}  # noqa: E731
    for form, build in forms.items():
        row = begin("1")
        row["last_id"] = 121
        PEOPLE["122"].config.clear()
        req = types.SimpleNamespace(app=app, result=build({"think": "", "narration": "", "finished": False, "process": [
            join("人物1"), join("似せた人物"), join("人物5"), say, battle("似せた人物")]}))
        tools.take_over(req)
        got = showdown.llm.as_dict(req.result)["process"]
        check("{}: 相手の加入だけを抜き、ほかの人物の加入は残す".format(form),
              [showdown.frames.field(step, "target") for step in got] == ["人物5", None], got)
        showdown.finish(app)
    tools.fight = saved_fight
    began, saved_entry, saved_cls = [], showdown._Tools.end_entry_of, ui.cls_of
    showdown._Tools.end_entry_of, ui.cls_of = lambda self, a: {}, lambda name: lambda a, kind, foes: list(foes)
    tools.screen.start_phase = lambda a, phase, text: began.append((phase, list(NOW["party"])))
    try:
        NOW["party"] = ["1", "5"]
        begin("1")
        tools.fight(app)
        check("先の返事で加わっていた相手は、隊から外してから戦う", began == [(["1"], ["5"])], began)
    finally:
        showdown._Tools.end_entry_of, ui.cls_of = saved_entry, saved_cls
    tools.fight = saved_fight
    showdown.finish(app)
    del PEOPLE["120"], PEOPLE["122"]
    NOW["party"], app.in_conversation = party, None

    print("負け")
    begin("3")
    tools.battle_built(built)
    foe.current_hp = 1
    answer = tools.fallen(app)
    check("かつての仲間は、とどめを刺さない", isinstance(answer, dict) and answer["hp"] == 1 and bonds.spared(app, "3"))
    saved_compose, tools.compose = tools.compose, lambda *a, **k: "今回だけだ"
    answer["then"](app)
    tools.compose = saved_compose
    check("去り際の台詞と結果を出し、対決は終わる", "人物3「今回だけだ」" in tools.screen.said
          and any("とどめを刺さず" in line for line in tools.screen.said) and showdown.active(app) is None,
          tools.screen.said)
    begin("3")
    tools.battle_built(built)
    check("2度目は止めない（ゲームオーバー）", tools.fallen(app) is None and showdown.active(app) is None)
    begin("4", former=False)
    tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["4"]))
    check("仲間だったことの無い冒険者は、1度目から止めない", tools.fallen(app) is None)
    check("対決の外の負けには口を出さない", tools.fallen(app) is None)

    print("相手を倒した後、敵に回った仲間に負ける")
    for spares, last in ((True, False), (False, False), (True, True)):
        for key in ("3", "4"):
            absences.end(app, key)
            PEOPLE[key].config["is_dead"], PEOPLE[key].current_hp = False, 50
        lost, story.lost = [], lambda a, r: lost.append(1)
        story.spares, story.slays = lambda a, r: spares, lambda a, r: last
        row = begin("3")
        tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3", "4"]))
        PEOPLE["3"].current_hp, PEOPLE["3"].config["is_dead"] = 0, True
        del story.log[:], tools.screen.said[:]
        answer = tools.fallen(app)
        name = "生き延びる対決={} 命懸け={}: ".format(spares, last)
        if spares:
            check(name + "終了処理が保存する前に、死亡の印を外す", npcs.is_dead(PEOPLE["3"]) is last)
            answer["then"](app)
            check(name + "相手に負けたことにせず、相手は休む", not lost and story.log == ["escaped"]
                  and absences.is_away(app, "3") is not last and npcs.is_dead(PEOPLE["3"]) is last
                  and not absences.is_away(app, "4") and showdown.active(app) is None, (lost, story.log))
            check(name + "見逃したのは寝返った仲間", tools.screen.said == ["人物4は倒れた主人公にとどめを刺さず、去っていった。"],
                  tools.screen.said)
        else:
            check(name + "ゲームオーバー", answer is None and not lost and showdown.active(app) is None)
        del story.lost, story.spares, story.slays
    PEOPLE["3"].config["is_dead"] = False
    absences.end(app, "3")

    print("切った後の登録")
    combat, lifecycle = showdown.combat, showdown.sys.modules["instantale_modloader"]._lifecycle
    combat.declare_enemy(combat.ENEMY_HP, lambda a, enemy: 300, owner=showdown.OWNER)
    combat.declare_enemy(combat.ENEMY_HP, lambda a, enemy: 200, owner="319_x")
    check("今の世代で使っていれば残す", not lifecycle._forget_stale_showdown("g") and showdown.OWNER in combat.owners())
    check("今の世代で使う MOD が無ければ、敵の率の登録を外す", lifecycle._forget_stale_showdown("h")
          and combat.owners() == ["319_x"] and showdown._window()["tools"] is None, combat.owners())
    combat.forget("319_x")
    showdown._window()["tools"] = tools

    print("敵の率")
    row = begin("3")
    tools.battle_built(types.SimpleNamespace(app=app, enemy_type="specific", enemy_content=["3", "4"]))
    check("相手には筋の率", tools.enemy_rates(app, PEOPLE["3"]) == (200, 30))
    check("敵に回った仲間の体力は元のまま", tools.enemy_rates(app, PEOPLE["4"]) == (100, 30))
    check("ほかの敵には答えない", tools.enemy_rates(app, PEOPLE["5"]) is None)
    showdown.finish(app)
    check("対決が無ければ答えない", tools.enemy_rates(app, PEOPLE["3"]) is None)

    print("閉じ方")
    painted = []
    saved_repaint, choices.repaint = choices.repaint, lambda a: painted.append(1)
    saved_entry, showdown._Tools.end_entry_of = showdown._Tools.end_entry_of, lambda self, a: {}
    try:
        NOW["party"] = ["2", "4"]
        begin("3", react=[{"id": "2", "act": "leave", "line": "ここまでです"}, {"id": "4", "act": "stay", "line": ""}])
        order = []
        tools.close(app, lambda a: order.append(showdown.active(a)), None)
        check("続きを呼ぶ前に対決の控えは消える", order == [None])
        check("離脱を選んだ仲間が抜け、決別が残る", NOW["party"] == ["4"]
              and bonds.parting(app, "2")["words"] == "ここまでです" and not bonds.parting(app, "2")["attacked"])
        check("続きを渡しても、次の場面へ進まなければ描き直す", painted == [1], painted)
        begin("3")
        tools.close(app, lambda a: None, None, moves_on=True)
        check("次の場面へ進むなら描き直さない", painted == [1], painted)
    finally:
        choices.repaint, showdown._Tools.end_entry_of = saved_repaint, saved_entry

    print("戦わずに済んだとき")
    saved_entry, showdown._Tools.end_entry_of = showdown._Tools.end_entry_of, lambda self, a: {}
    try:
        for fighting in (False, True):
            NOW["party"] = ["4"]
            bonds._write_person(app, "4", {"left": None})
            begin("3", react=[{"id": "4", "act": "turn", "line": "止めます"}])
            foes = tools.part(app, showdown.active(app), fighting)
            check("戦えば命を狙ったと控える" if fighting else "戦わなければ、離れただけと控える",
                  bonds.parting(app, "4")["attacked"] is fighting and foes == (["4"] if fighting else [])
                  and ("側に付く" in bonds.parting(app, "4")["why"]
                       or "側に立つ" in bonds.parting(app, "4")["why"]) is fighting, bonds.parting(app, "4"))
        bonds._write_person(app, "4", {"left": None})
    finally:
        showdown._Tools.end_entry_of = saved_entry
    showdown.finish(app)

    print("次の場面")
    order, painted = [], []
    saved_repaint, choices.repaint = choices.repaint, lambda a: painted.append(1)
    saved_key = getattr(sys, showdown._KEY_OVERRIDE_ATTR)
    real_key = showdown.state.playthrough_key
    play = {"key": "W×P"}
    showdown.state.playthrough_key = lambda a: play["key"]
    try:
        showdown.later(app, "", lambda a: order.append(("fn", tools.screen.busy)),
                       lambda a: order.append(("then", tools.screen.busy)))
        check("待機表示を解いてから次の場面を始め、描き直さない",
              order == [("fn", 1), ("then", 0)] and tools.screen.restored is False and not painted, (order, painted))
        showdown.later(app, "", lambda a: order.append("only"))
        check("次の場面が無ければ、元の選択肢を描き直す", order[-1] == "only" and tools.screen.restored and painted == [1], painted)
        del order[:]
        showdown.later(app, "", lambda a: play.update(key="別×P"), lambda a: order.append("then"))
        check("台詞を待つ間に別のセーブを読み込んだら、次の場面を始めない", not order and not tools.screen.busy, order)

        print("読み直し")
        waits = []
        real_idle, tools.screen.when_idle = tools.screen.when_idle, lambda a, then, **kw: waits.append((then, kw))
        play["key"] = "W×P"
        showdown.later(app, "", lambda a: order.append("late"))
        play["key"] = "別×P"
        waits[-1][0]()
        check("手が空くのを待つ間に別のセーブを読み込んだら、決着の台詞も出さない", not order and waits[-1][1]["cancel_if"](), order)
        play["key"] = "W×P"
        real = ui.cls_of, showdown.arrivals.offer, showdown.arrivals.withdraw, showdown.modfacility.is_top_screen
        ui.cls_of, showdown.arrivals.offer = lambda name: object, lambda *a: None
        showdown.arrivals.withdraw, showdown.modfacility.is_top_screen = lambda *a: None, lambda buttons: True
        try:
            check("対決が無ければ始められる", not showdown.engaged(app) and showdown.launch(app, "m", "3"))
            check("待っている間は、ほかの対決を入れない", showdown.engaged(app) and not showdown.launch(app, "m", "4"))
            play["key"] = "別×P"
            waits[-1][0]()
            check("呼び止めを待つ間に別のセーブを読み込んだら取りやめる", showdown.active(app) is None and not showdown.engaged(app))
        finally:
            ui.cls_of, showdown.arrivals.offer, showdown.arrivals.withdraw, showdown.modfacility.is_top_screen = real
            tools.screen.when_idle = real_idle
        play["key"] = "W×P"
        del painted[:]
        old = begin("3")
        old["react"] = showdown.ASKING
        new = begin("3")
        new["react"] = showdown.ASKING
        tools.show_reactions(app, old, [])
        check("仲間の答えを待つ間に同じセーブを読み直したら、選択肢を組み直して聞き直す",
              painted == [1] and new["react"] == showdown.ASKING, (painted, new["react"]))
        new["react"] = []
        tools.show_reactions(app, old, [])
        check("もう決まっていれば何もしない", painted == [1], painted)
    finally:
        showdown.state.playthrough_key, choices.repaint = real_key, saved_repaint
        setattr(sys, showdown._KEY_OVERRIDE_ATTR, saved_key)

    print("戦わずに去らせる")
    keys = showdown.state.playthrough_key
    gold = {"value": 5000}
    real_ui = ui.gold_of, ui.add_gold, tools.compose, tools.screen.end_conversation
    ui.gold_of, ui.add_gold = lambda a: gold["value"], lambda a, value, refresh=False: gold.update(value=gold["value"] + value)
    story.price, story.persuade_chance = lambda a, r: 1000, lambda a, r: 100
    saved_entry, showdown._Tools.end_entry_of = showdown._Tools.end_entry_of, lambda self, a: {}
    play = {"key": "W×P"}
    showdown.state.playthrough_key = lambda a: play["key"]
    try:
        tools.compose = lambda *a, **k: "わかった"
        tools.screen.end_conversation = lambda a, entry, go, end_text=None, on_abort=None: on_abort("timed out")
        del story.log[:], tools.screen.said[:]
        row = begin("3")
        story.pay(app, row)
        check("会話を閉じられなければ、金は減らず知らせも出ない", gold["value"] == 5000 and not tools.screen.said
              and not story.log and showdown.active(app) is row, (gold, tools.screen.said))
        story.persuade(app, row)
        check("説得に応じた後に閉じられなければ、もう一度閉じられる", not story.log
              and "思いとどまらせる" in [label for label, _fn in story.options(app, row)])
        tools.screen.end_conversation = real_ui[3]
        story.persuade(app, row)
        check("閉じ直すと去る", story.log == ["persuaded"] and showdown.active(app) is None, story.log)
        story.pay(app, begin("3"))
        check("閉じた後に1度だけ払う", gold["value"] == 4000 and story.log[-1] == "paid", gold)

        def load_another(*_a, **_k):
            play["key"] = "別×P"
            showdown.finish(app)
            return "わかった"
        tools.compose = load_another
        del story.log[:], tools.screen.said[:]
        story.persuade(app, begin("3"))
        check("台詞を待つ間に別のセーブを読み込んだら、何も起こさない", not story.log and not tools.screen.said
              and not showdown._window()["closing"] and not tools.screen.busy, tools.screen.said)
        tools.leave_talk(app, lambda a: story.log.append("went on"))
        check("対決が無ければ、待機表示を残さない", not story.log and not showdown._window()["closing"] and not tools.screen.busy)
        play["key"] = "W×P"
        begin("3")

        def load_while_closing(a, entry, go, end_text=None, on_abort=None):
            play["key"] = "別×P"
            go(a)
        tools.screen.end_conversation = load_while_closing
        tools.leave_talk(app, lambda a: story.log.append("went on"))
        check("会話を閉じる間に別のセーブを読み込んだら、続きを始めない", not story.log and not showdown._window()["closing"])
    finally:
        ui.gold_of, ui.add_gold, tools.compose = real_ui[:3]
        tools.screen.end_conversation = real_ui[3]
        showdown.state.playthrough_key, showdown._Tools.end_entry_of = keys, saved_entry
        del story.price, story.persuade_chance
    showdown.finish(app)

    print("選択肢")
    row = begin("3")
    labels = [label for label, _fn in story.options(app, row)]
    check("かつての仲間には3つ", len(labels) == 3 and labels[1] == "思いとどまらせる", labels)
    row["data"]["persuaded"] = True
    bonds._write_person(app, "3", {"left": {"day": 1, "why": "", "words": "", "attacked": True}})
    check("説得は1度きりで、決別した人は金では動かない", len(story.options(app, row)) == 1)
    check("見ず知らずの冒険者とは戦うだけ", len(story.options(app, begin("4", former=False))) == 1)
    showdown.finish(app)
    shutil.rmtree(ctx.state_dir, ignore_errors=True)


saved_ui = {name: getattr(ui, name) for name in FAKES}
saved_other = npcs.affinity_of, defeat.surrendering, choices.repaint
for fake_name, fake in FAKES.items():
    setattr(ui, fake_name, fake)
npcs.affinity_of = lambda a, npc_id: 0
defeat.surrendering = lambda: False
choices.repaint = lambda a: None
try:
    main()
finally:
    npcs.affinity_of, defeat.surrendering, choices.repaint = saved_other
    for fake_name, real in saved_ui.items():
        setattr(ui, fake_name, real)
print()
if failures:
    print("{} 件失敗".format(len(failures)))
    sys.exit(1)
print("all ok")
