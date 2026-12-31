# -*- coding: utf-8 -*-
"""931_quest_board をゲーム抜きで通す。

    python tools/tests/test_wip_quest_board.py

  決まり … 手ごわさの段、減るスタミナ、依頼人の言葉の分け方と囲み方、絵を探す順、外へ出るパスを断る
  画面   … 偽のゲームで、掲示板の一覧が並ぶと開く・選ぶ・受ける（受注の選択肢まで続けて押す）・探す・×で「やめる」を押す・
           一覧でなくなると閉じる・ストーリークエストは別の表から引く
  裏     … MOD だけの一覧（窓口 `board.listing`）では題・探すボタン・倍率・「やめる」を読み分ける
  絵     … 絵の無い行き先を選んだ依頼から1枚ずつ描き（途中で選び直せば、次はその依頼）、描けたら描き直す。描けなければ止める。離れたら残りは描かない
  探す   … 生成の間も画面を開いたまま「生成中」を出し、一覧が戻ると増えた依頼を選ぶ。受ける・探すは受け付けず、閉じれば開き直す
  離れ方 … 手が空いていない間に閉じたら、空いてから「やめる」を押し、その間は開き直さない。押下の例外は外へ出さない
  受注   … 受ける前に長い本文が挟まっても待ち、手が空いてから諦めるまでを数える
  組み立て … 画面の中身を組めなければ、空の画面を残さず、閉じた知らせも出さない
  押し方 … いまのページに出ていないボタンも押せて、地図は元に戻る

偽のゲームは Kivy を使わない。画面の絵は別に確かめる（ここでは描く中身の辞書だけを見る）。
"""
import importlib
import os
import sys
import threading
import types
from time import sleep as real_sleep

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "931_quest_board")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import board, choices, imagegen, quest_claims, text_filters, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


package = types.ModuleType("quest_board_parts")
package.__path__ = [MOD_DIR]
sys.modules[package.__name__] = package
mod, rules = [importlib.import_module("quest_board_parts." + name) for name in ("quest_board", "rules")]
RealWindow = mod.window.BoardWindow


class Spec(object):
    def __init__(self, name, *args):
        self.cls_name, self.args = name, args


class Ctx(BaseCtx):
    generation = 1

    def __init__(self):
        self.lines, self.errors = [], []

    def logger(self, _name):
        return self.lines.append

    def log_exc(self, text):
        import traceback
        self.errors.append(text + "\n" + traceback.format_exc())


class Window(object):
    """画面の代わり。描いた中身だけを持つ。"""
    last = None

    def __init__(self, app, model, handlers, *, title, on_dismiss):
        self.model, self.on, self.title, self.gone, self.on_dismiss = model, handlers, title, False, on_dismiss
        Window.last = self

    def render(self, model):
        self.model = model

    def dismiss(self):
        self.gone = True
        self.on_dismiss()


def button(text, name, *args):
    return {"text": text, "spec": Spec(name, *args)}


def quest(title, difficulty, **more):
    out = {"quest_title": title, "client_name": "依頼人", "request_summary": "頼む", "client_statement": "- 一\n・二\n",
           "difficulty": difficulty, "area": {"name": "森", "locations": [{"name": "奥"}]},
           "enemies": [{"type": "normal", "data": {"name": "鼠", "size": "tiny"}}] * 2,
           "boss": {"type": "boss", "data": {"name": "主", "size": "small"}}}
    out.update(more)
    return out


class App(object):
    """ギルドの掲示板だけを持つ偽のゲーム。"""

    def __init__(self):
        self.player = types.SimpleNamespace(experience_level=20, physical_integrity=8, max_physical_integrity=10)
        self.world = types.SimpleNamespace(
            name="検査", characters={"1": object()}, quests={"1": quest("狼退治", 25), "2": quest("護衛", 60)},
            story_quests={"1": quest("序章", 14)})
        self.save_data_dict, self.world_dict = {}, {}
        self.is_adding_text, self.is_button_enabled, self.is_popup_window_opened = False, True, False
        self.display_button_map, self.pressed, self.refuse = None, [], False
        self.board()

    def show(self, buttons):
        self.buttons = buttons
        self.display_button_map = list(range(min(len(buttons), 8)))
        hooks.get("after", lambda _app: None)(self)

    def board(self):
        self.show([button("狼退治（ガランが狙っている・あと3日）", "QuestChoiceManager", "settlement_quest", "1"),
                   button("護衛", "QuestChoiceManager", "settlement_quest", "2"),
                   button("序章", "QuestChoiceManager", "story_quest", "1"),
                   button("クエストを探す", "QuestSearchManager"), button("やめる", "JustSetButtonToNormalPhase")])

    def on_button_press(self, slot):
        entry = self.buttons[self.display_button_map[slot]]
        hooks["intercept"](self, entry, slot)
        self.pressed.append(entry["text"])
        name = entry["spec"].cls_name
        if name == "QuestChoiceManager" and not self.refuse:
            self.show([button("受ける", "QuestStartManager", *entry["spec"].args), button("やめとく", "Back")])
        elif name == "QuestSearchManager":
            self.world.quests["3"] = quest("新しい依頼", 41)
            text_filters.tell_shown(text_filters.filter_text("新しい依頼が貼り出された。", self), self)
            self.buttons.insert(2, button("新しい依頼", "QuestChoiceManager", "settlement_quest", "3"))
            self.show(self.buttons)
        elif name in ("JustSetButtonToNormalPhase", "QuestStartManager"):
            self.show([button("出る", "MovePhaseManager")])


hooks, queue, clock = {}, [], {"now": 0.0}


def settle(limit=2000):
    """予約を順に走らせる。時計は予約の遅れの分だけ進める。"""
    while queue and limit:
        fn, delay = queue.pop(0)
        clock["now"] += delay
        fn()
        limit -= 1
    return limit > 0


def install():
    ui.Screen.schedule = lambda self, fn, delay=0.0: queue.append((lambda: self.guarded(fn), delay)) or True
    ui.spec_cls_name = lambda entry: getattr(entry.get("spec"), "cls_name", None)
    ui.spec_args = lambda entry: list(entry["spec"].args)
    ui.find_hud = lambda app: object()
    ui.current_facility = lambda app: "guild"
    ui.facility_name = lambda app, facility, limit=40: "組合"
    choices.provide = lambda ctx, screen=None, **named: hooks.update(named)
    text_filters.install = lambda ctx, write=None: None
    imagegen.take_turns = lambda ctx: None
    imagegen.background_module = lambda *_a: None
    mod.window.BoardWindow = Window
    mod.time = types.SimpleNamespace(monotonic=lambda: clock["now"])
    sys.modules["scripts.functions"] = types.SimpleNamespace(get_quest_reward=lambda value: value * 100)


def test_rules():
    check("手ごわさの段", [rules.danger(value, 20) for value in (9, 10, 30, 31, 40, 41)]
          == ["easy", "even", "even", "hard", "hard", "deadly"])
    check("レベルが読めなければ段も無い", rules.danger(10, None) is None and rules.danger(None, 1) is None)
    check("素のゲームの減り方", (rules.game_cost(10, 10), rules.game_cost(6, 10), rules.game_cost(3, 10)) == (5, 5, 3))
    check("言葉の分け方", rules.statements("- 一\n・二\n\n* 三") == ["一", "二", "三"] and rules.statements(None) == [])
    form = "「{text}」"
    check("言葉を囲む", [rules.quoted(text, form) for text in ("頼む。", "「頼む」", "「黒刃」が来る。", "「甲」と「乙」")]
          == ["「頼む」", "「頼む」", "「『黒刃』が来る」", "「『甲』と『乙』」"])
    check("英語の言葉は文の終わりを残す", rules.quoted("Help us.", '"{text}"') == '"Help us."')
    check("英語でも、もう囲まれていれば囲み直さない", [rules.quoted(text, '"{text}"') for text in ('"Help us."', "“Help us.”", '"A" and "B"', '"')]
          == ['"Help us."', "“Help us.”", '""A" and "B""', '"""'])
    check("絵は入口だけを探す（奥の場所の名前はほかの依頼と重なる）", rules.entrances({"name": "森", "locations": [{"name": "奥"}]})
          == ["森 - 入口", "森 - Entrance", "森 - Вход"] and rules.entrances({}) == [] and rules.entrances(None) == [])
    check("外へ出るパスは断る", rules.inside("a", "..", "x") is None and rules.inside("a", "b/c") is None
          and rules.inside("a", "b") == os.path.join("a", "b"))


def test_guild():
    ctx, app = Ctx(), App()
    ui.find_app = lambda: app
    quest_claims.declare_urgent("events", ctx, lambda a: [
        {"quest": "2", "area": "1", "kind": "街の出来事", "why": "襲来（悪化）", "note": "悪くなる"}, {"quest": "1", "why": "x"}])
    quest_claims.declare("rival", ctx, lambda a: [
        {"quest": "2", "area": "1", "by": "剣士", "state": quest_claims.AIMING},
        {"quest": "1", "area": "1", "by": "剣士", "state": quest_claims.DONE}])
    mod.apply(ctx)
    board.declare_notes("cost", ctx, lambda a, q: {"stamina": 7} if q == "1" else None, story=True)
    app.is_button_enabled = False
    app.board()
    for _ in range(5):
        queue.pop(0)[0]()
    check("手が空くまで開かない", Window.last is None)
    app.is_button_enabled = True
    settle()
    win = Window.last
    check("掲示板が並ぶと開く", win is not None and win.title == "依頼掲示板", ctx.errors)
    wolf, guard, story = win.model["quests"]
    check("題は依頼の題。ボタンに足された文と、何の急ぎかの無い行は札にしない", (wolf["title"], wolf["tags"], wolf["urgent"])
          == ("狼退治", [], None), wolf["tags"])
    check("街の出来事の札と添え文。主人公のほかに狙っている人物の札",
          guard["tags"] == [("街の出来事: 襲来（悪化）", "loss"), ("剣士が狙っている", "loss")]
          and guard["urgent"]["note"] == "悪くなる", guard["tags"])
    check("画像生成の部品が無ければ絵は無し", not wolf["picture"] and not wolf["drawing"])
    check("ストーリークエストは別の表から引く", story["difficulty"] == 14 and story["tags"] == [("メインストーリー", "gold")], story)
    check("ストーリークエストも、減るスタミナを窓口に聞く", story["cost"] == 7, story["cost"])
    check("報酬と手ごわさと減るスタミナ", (wolf["reward"], wolf["danger"], wolf["cost"]) == ("2,500G", "even", 5),
          (wolf["reward"], wolf["danger"], wolf["cost"]))
    check("探すだけが点線の枠（やめるは出さない）", [(row["text"], row["plus"]) for row in win.model["others"]]
          == [("クエストを探す", True)], win.model["others"])
    check("最初の依頼を選んでいる", wolf["selected"] and not guard["selected"])

    win.on["select"](("settlement_quest", "2"))
    check("選び直すと同じ画面を描き直す", Window.last is win and win.model["quests"][1]["selected"])

    win.on["press"](win.model["others"][0]["index"])
    check("探すと、画面を開いたままゲームのボタンを押す", not win.gone and app.pressed == ["クエストを探す"], app.pressed)
    settle()
    check("戻ってきたら同じ画面を描き直し、増えた依頼を選ぶ", Window.last is win and not win.gone and not win.model["busy"]
          and [row["title"] for row in win.model["quests"] if row["selected"]] == ["新しい依頼"])
    check("本文の知らせを出す", list(win.model["notices"]) == ["新しい依頼が貼り出された。"], win.model["notices"])

    app.pressed = []
    win.on["accept"](("settlement_quest", "2"))
    settle()
    check("受けると受注の選択肢まで続けて押す", app.pressed == ["護衛", "受ける"], app.pressed)
    check("受けた後は開かない", win.gone and Window.last is win)

    app.board()
    settle()
    win, app.pressed, app.refuse = Window.last, [], True
    win.on["accept"](("settlement_quest", "1"))
    settle()
    check("断られたら掲示板に戻る", Window.last is not win and not Window.last.gone and app.pressed
          == ["狼退治（ガランが狙っている・あと3日）"], app.pressed)
    app.refuse = False

    app.pressed, win = [], Window.last
    win.dismiss()
    settle()
    check("×で「やめる」を押す", app.pressed == ["やめる"] and Window.last is win, app.pressed)

    app.show([button("密書", "QuestChoiceManager", "settlement_quest", "1")])
    settle()
    Window.last.dismiss()
    app.show([button("荷", "QuestChoiceManager", "settlement_quest", key) for key in "23"]
             + [button("やめる", "JustSetButtonToNormalPhase")])
    settle()
    check("離れた後に別の掲示板を開くと、最初の依頼を選ぶ", [row["selected"] for row in Window.last.model["quests"]]
          == [True, False])
    Window.last.dismiss()
    settle()

    app.board()
    settle()
    Window.last.on["select"](("settlement_quest", "2"))
    Window.last.dismiss()
    settle()
    app.board()
    settle()
    check("同じ掲示板を開き直しても、最初の依頼を選ぶ", [row["selected"] for row in Window.last.model["quests"]]
          == [True, False, False], Window.last.model["quests"])

    before, app.pressed = Window.last, []
    mod.apply(ctx)
    settle()
    check("注入し直すと前の画面を閉じ、「やめる」は押さない", before.gone and app.pressed == [], app.pressed)

    app.player.physical_integrity = 5
    app.board()
    settle()
    win, app.pressed = Window.last, []
    check("見出しにレベルとスタミナ", win.model["state"] == [("Lv", "20", None), ("スタミナ", "5/10", None)],
          win.model["state"])
    app.show([button("出る", "MovePhaseManager")])
    settle()
    check("一覧でなくなると閉じ、何も押さない", win.gone and app.pressed == [], app.pressed)

    mod.ENABLED = False
    app.board()
    settle()
    check("設定を切ると開かない", Window.last is win)
    mod.ENABLED = True
    check("例外を出していない", not ctx.errors, ctx.errors)


def test_underworld():
    ctx, app = Ctx(), App()
    ui.find_app = lambda: app
    mod.apply(ctx)
    board.declare_listing("crime", ctx, lambda a: {"title": "裏の依頼掲示板", "search": "裏の仕事を探す"} if a.back else None)
    board.declare_notes("crime", ctx, lambda a, q: {"kind": "密輸", "mult": 5.0, "days": 12, "stamina": 2,
                                                    "summary": "運ぶ", "rows": [("手配度", "-10", "loss")]})
    app.back = True
    own = {choices.CHOICE_KEY: {}}
    app.show([dict(button("密書", "QuestChoiceManager", "settlement_quest", "1"), **own),
              dict(button("裏の仕事を探す", "JustSetButtonToNormalPhase"), **own),
              dict(button("やめる", "JustSetButtonToNormalPhase"), **own)])
    settle()
    win = Window.last
    job = win.model["quests"][0]
    check("題は一覧の題", win.title == "裏の依頼掲示板", win.title)
    check("種類・日数・倍率・手配度", job["tags"] == [("密輸", None), ("あと12日", None)] and job["reward"] == "12,500G"
          and job["cost"] == 2 and job["summary"] == "運ぶ" and job["rows"] == [("手配度", "-10", "loss")], job)
    check("探すと「やめる」を読み分ける", [(row["text"], row["plus"]) for row in win.model["others"]]
          == [("裏の仕事を探す", True)], win.model["others"])
    state = {"on": False}

    def turn(_app):
        state["on"] = not state["on"]
    board.declare_notes("coverup", ctx, lambda a, q: {"options": [
        {"text": "証拠隠滅を頼む", "note": "手配されない", "pct": 10.0, "on": state["on"], "press": turn}]})
    win.on["select"](("settlement_quest", "1"))
    job = win.model["quests"][0]
    check("受ける前に選べること。入れるまで報酬は変わらない", job["reward"] == "12,500G"
          and [(row["text"], row["fee"], row["on"]) for row in job["options"]] == [("証拠隠滅を頼む", "-1,250G", False)], job)
    win.on["option"](job["options"][0]["press"])
    job = win.model["quests"][0]
    check("入れると、その場で報酬から引いて描き直す", Window.last is win and job["reward"] == "11,250G"
          and job["options"][0]["on"], job)
    win.on["option"](job["options"][0]["press"])
    check("もう一度押すと戻る", win.model["quests"][0]["reward"] == "12,500G", win.model["quests"][0])
    board.withdraw("coverup")
    board.declare_notes("crime", ctx, lambda a, q: {"summary": ""})
    win.on["select"](("settlement_quest", "1"))
    check("見せる概要が無ければ、元の概要に戻さない", win.model["quests"][0]["summary"] == "", win.model["quests"][0])
    app.pressed = []
    win.dismiss()
    check("×で最後の「やめる」を押す", app.pressed == ["やめる"], app.pressed)
    app.back = False
    check("例外を出していない", not ctx.errors, ctx.errors)


def test_pictures():
    hooks.clear()                   # 前の検査の世代は、偽の ctx が用済みにならないので外す
    del queue[:]
    mod._store().update(window=None, painter=None)
    ctx, app = Ctx(), App()
    ui.find_app = lambda: app
    app.world.quests["2"]["area"] = {"name": "谷"}
    app.world.story_quests["1"]["area"] = {"name": "塔"}
    have, asked, gate = set(), [], threading.Event()
    imagegen.background_module = lambda *_a: object()
    mod.picture_in = lambda _app, _kind, names, _file: next((name for name in names if name in have), None)

    def paint(world, area, place):
        asked.append((world, area, place))
        gate.wait(5)
        if area == "塔":
            raise RuntimeError("no")
        have.add(place)
        return place
    imagegen.draw_background = paint
    mod.apply(ctx)
    app.board()
    settle()
    win, painter = Window.last, mod._store()["painter"]
    check("絵の無い依頼は描いている途中", [row["drawing"] for row in win.model["quests"]] == [True] * 3)
    have.add("森 - 入口")
    win.on["select"](("settlement_quest", "2"))
    check("描いている途中の絵はまだ使わない", win.model["quests"][0]["picture"] is None)
    gate.set()
    painter.drain()
    settle()
    rows = win.model["quests"]
    check("選んだ依頼から1枚ずつ、同じ場所は1回だけ", asked == [("検査", area, area + " - 入口") for area in ("森", "谷", "塔")],
          asked)
    check("描けたら出す。描けなければ無し", [(row["picture"], row["drawing"]) for row in rows]
          == [("森 - 入口", False), ("谷 - 入口", False), (None, False)], rows)
    win.on["select"](("settlement_quest", "1"))
    check("描けなかった後は頼み直さない", painter.drain() and len(asked) == 3 and len(ctx.errors) == 1, (asked, ctx.errors))

    have.clear()
    gate.clear()
    del asked[:]
    win.dismiss()
    settle()
    app.board()
    settle()
    win = Window.last
    check("離れて開き直すと、また描く", [row["drawing"] for row in win.model["quests"]] == [True] * 3)
    while not asked:
        real_sleep(0.01)
    win.on["accept"](("settlement_quest", "1"))
    gate.set()
    painter.drain()
    settle()
    check("受けたら残りは描かない", len(asked) == 1, asked)
    mod.DRAW_PICTURES = False
    app.board()
    settle()
    check("設定を切ると描かない", not any(row["drawing"] for row in Window.last.model["quests"]) and len(asked) == 1, asked)
    mod.DRAW_PICTURES = True


def test_picture_order():
    """1枚目を描いている間に選び直すと、次に描くのは選んだ依頼の行き先。"""
    asked, started, gate = [], threading.Event(), threading.Event()
    imagegen.background_module = lambda *_a: object()
    mod.picture_in = lambda *_a: None

    def paint(_world, area, _place):
        asked.append(area)
        started.set()
        gate.wait(5)
        return os.path.abspath(__file__)
    imagegen.draw_background = paint
    ctx, _app, win = fresh("森", "谷", "塔")
    started.wait(5)
    win.on["select"](("story_quest", "1"))
    gate.set()
    mod._store()["painter"].drain()
    settle()
    check("途中で選んだ依頼の絵を先に描く", asked == ["森", "塔", "谷"], asked)
    check("→ 全部の絵が出る", all(row["picture"] for row in Window.last.model["quests"]) and not ctx.errors, ctx.errors)
    imagegen.background_module = lambda *_a: None


def test_slow_take():
    ctx, app, win = fresh()
    app.pressed, press_button = [], app.on_button_press

    def slow(slot):
        """受けるのを押すと、長い本文が流れてから受注の選択肢が並ぶ。"""
        app.on_button_press, app.is_adding_text = press_button, True
        held.append(lambda: press_button(slot))
    held, app.on_button_press = [], slow
    win.on["accept"](("settlement_quest", "2"))
    began = clock["now"]
    while clock["now"] < began + mod.TAKE_WAIT * 2:
        fn, delay = queue.pop(0)
        clock["now"] += delay
        fn()
    check("長い本文の間は、諦めず掲示板も開かない", Window.last is win and win.gone)
    app.is_adding_text = False
    queue.append((held[0], 1.0))
    settle()
    check("→ 選択肢が並んだら「受ける」を押す", app.pressed == ["護衛", "受ける"] and not any("WARN" in line for line in ctx.lines),
          (app.pressed, ctx.lines))

    app.board()
    settle()
    win, app.on_button_press = Window.last, lambda _slot: setattr(app, "is_adding_text", True)
    win.on["accept"](("settlement_quest", "2"))
    check("手が空かないままなら、いつかは諦める", settle(20000) and any("WARN gave up" in line for line in ctx.lines), ctx.lines[-2:])


def test_broken_window():
    """中身を組めないとき、開いた画面を閉じ、閉じた知らせ（「やめる」を押す）は出さない。"""
    opened, told = [], []

    class View(object):
        def __init__(self, on_dismiss):
            self.gone, self.told = False, on_dismiss

        def dismiss(self):
            self.gone = True
            self.told()

    class Half(RealWindow):
        broken = True

        def add_state(self):
            pass

        def render(self, _model):
            if self.broken:
                raise ValueError("part")

    def open_window(_app, _title, _build, *, on_dismiss, **_more):
        opened.append(View(on_dismiss))
        return opened[-1]
    real, mod.window.panels.open_window = mod.window.panels.open_window, open_window
    try:
        try:
            Half(None, {}, {}, title="", on_dismiss=lambda: told.append(1))
            raised = False
        except ValueError:
            raised = True
        check("組めなければ画面を閉じて投げ直す", raised and opened[-1].gone and not told, (raised, told))
        Half.broken = False
        Half(None, {}, {}, title="", on_dismiss=lambda: told.append(1)).dismiss()
        check("組めた画面は、閉じたら知らせる", told == [1], told)
    finally:
        mod.window.panels.open_window = real


def fresh(*areas):
    """前の検査の世代を外した、開いている掲示板。行き先の名前を置き換えられる。"""
    hooks.clear()
    del queue[:]
    mod._store().update(window=None, painter=None)
    ctx, app = Ctx(), App()
    for row, area in zip([app.world.quests["1"], app.world.quests["2"], app.world.story_quests["1"]], areas):
        row["area"] = {"name": area}
    ui.find_app = lambda: app
    mod.apply(ctx)
    app.board()
    settle()
    return ctx, app, Window.last


def test_pictures_again():
    asked, fails, real = [], [True], os.path.abspath(__file__)
    imagegen.background_module = lambda *_a: object()
    mod.picture_in = lambda *_a: None

    def paint(_world, area, _place):
        asked.append(area)
        return None if fails[0] else real
    imagegen.draw_background = paint
    ctx, app, win = fresh("森", "森", "森")
    painter = mod._store()["painter"]
    painter.drain()
    settle()
    check("描けなければ止める", asked == ["森"] and not any(row["drawing"] for row in win.model["quests"]), asked)
    fails[0] = False
    win.on["accept"](("settlement_quest", "1"))
    settle()
    app.board()
    settle()
    painter.drain()
    settle()
    check("受けて戻ってきたら、もう一度試す", asked == ["森", "森"], asked)
    check("置き場が名前から引けない絵も、描いた場所のものを出す", [row["picture"] for row in Window.last.model["quests"]]
          == [real] * 3, Window.last.model["quests"])
    for _ in range(3):
        Window.last.on["select"](("settlement_quest", "2"))
        painter.drain()
        settle()
    check("→ 同じ絵を描き続けない", asked == ["森", "森"], asked)

    fails[0] = True
    ctx, app, win = fresh("森", "森", "森")
    mod._store()["painter"].drain()
    app.show([button("出る", "MovePhaseManager")])
    settle()
    fails[0] = False
    app.board()
    settle()
    mod._store()["painter"].drain()
    check("一覧でなくなって閉じた後も、もう一度試す", asked == ["森"] * 4, asked)
    app.is_adding_text = True
    queue.pop(0)[0]()
    for _ in range(3):
        queue.pop(0)[0]()
    check("手が空いていない間は描き直しを待つ", Window.last.model["quests"][0]["drawing"])
    app.is_adding_text = False
    settle()
    check("→ 空いたら描けた絵を出す", Window.last.model["quests"][0]["picture"] == real, Window.last.model["quests"][0])
    check("例外を出していない", not ctx.errors, ctx.errors)
    imagegen.background_module = lambda *_a: None


def test_searching():
    """探している間。一覧が仮の札に替わり、手が空いて見える間を挟んで、一覧が戻る。"""
    ctx, app, win = fresh()
    found = [button("狼退治", "QuestChoiceManager", "settlement_quest", "1"),
             button("護衛", "QuestChoiceManager", "settlement_quest", "2"), button("クエストを探す", "QuestSearchManager"),
             button("やめる", "JustSetButtonToNormalPhase")]
    app.show(found)
    settle()
    made = button("新しい依頼", "QuestChoiceManager", "settlement_quest", "3")

    def begin(slot):
        app.pressed.append(app.buttons[app.display_button_map[slot]]["text"])
        app.is_button_enabled = False
        app.show([button("..", "Loading")] * 4)

    def steps(count):
        for _ in range(count):
            fn, delay = queue.pop(0)
            clock["now"] += delay
            fn()
    app.on_button_press = begin

    def search():
        app.pressed = []
        app.show(found)
        settle()
        Window.last.on["press"](next(row["index"] for row in Window.last.model["others"] if row["plus"]))
        steps(10)
        return Window.last
    win = search()
    check("生成の間も画面は開いたまま、前の一覧と生成中の枠を出す", not win.gone and win.model["busy"]
          and [row["title"] for row in win.model["quests"]] == ["狼退治", "護衛"]
          and [row["making"] for row in win.model["others"]] == [True], win.model["others"])
    win.on["select"](("settlement_quest", "2"))
    check("生成の間も選び直せる", not win.gone and win.model["busy"] and win.model["quests"][1]["selected"])
    win.on["accept"](("settlement_quest", "2"))
    win.on["press"](2)
    check("生成の間は、受ける・探すを受け付けない", not win.gone and app.pressed == ["クエストを探す"], app.pressed)
    app.is_button_enabled = True
    steps(3)
    check("一覧が戻る前に手が空いて見えても閉じない", not win.gone and win.model["busy"])
    app.world.quests["3"] = quest("新しい依頼", 41)
    app.show(found[:2] + [made] + found[2:])
    settle()
    check("一覧が戻ると、同じ画面で増えた依頼を選ぶ", Window.last is win and not win.gone and not win.model["busy"]
          and [row["title"] for row in win.model["quests"] if row["selected"]] == ["新しい依頼"], win.model["quests"])

    win = search()
    app.is_button_enabled = True
    app.show(found)
    settle()
    check("見つからなければ、少し待って元の一覧に戻る", not win.gone and not win.model["busy"]
          and [row["making"] for row in win.model["others"]] == [False])

    win = search()
    win.dismiss()
    steps(5)
    check("生成の間に閉じたら画面だけ閉じ、「やめる」は押さない", Window.last is win and app.pressed == ["クエストを探す"], app.pressed)
    app.is_button_enabled = True
    app.show(found[:2] + [made] + found[2:])
    settle()
    check("→ 依頼ができると開き直し、それを選ぶ", Window.last is not win and not Window.last.gone
          and [row["title"] for row in Window.last.model["quests"] if row["selected"]] == ["新しい依頼"])

    win = search()
    app.is_button_enabled = True
    app.show([button("出る", "MovePhaseManager")])
    settle()
    check("一覧に戻らなければ閉じる", win.gone and not ctx.errors, ctx.errors)


def test_leaving():
    text_filters.on("rename", Ctx(), lambda text, _app: text.replace("貼り出された", "届いた"))         # 先に登録した MOD
    ctx, app, win = fresh()
    win.on["press"](win.model["others"][0]["index"])
    settle()
    win = Window.last
    text_filters.tell_shown("探している……\nSearching...", app)
    win.on["select"](("settlement_quest", "1"))
    check("済んだ知らせは出さない（英語の ... も）", not any("earch" in line or "探して" in line for line in win.model["notices"]),
          win.model["notices"])
    check("知らせは、ほかの MOD が直した後の文", list(win.model["notices"]) == ["新しい依頼が届いた。"], win.model["notices"])
    text_filters.off("rename")
    app.show([button("狼退治", "QuestChoiceManager", "settlement_quest", "1"), button("奥へ", "MovePhaseManager"),
              button("やめる", "JustSetButtonToNormalPhase")])
    settle()
    win.on["press"](win.model["others"][0]["index"])
    app.board()
    settle()
    win = Window.last
    check("探すほかのボタンで離れた後も、最初の依頼を選ぶ", win.model["quests"][0]["selected"], win.model["quests"])
    app.pressed, app.is_adding_text = [], True
    win.dismiss()
    app.board()
    for _ in range(5):
        queue.pop(0)[0]()
    check("手が空くまで「やめる」を押さず、開き直さない", app.pressed == [] and Window.last is win, app.pressed)
    app.is_adding_text = False
    settle()
    check("→ 空いたら押す", app.pressed == ["やめる"] and Window.last is win, app.pressed)

    app.board()
    settle()
    check("その後は、また開く", Window.last is not win and not Window.last.gone)
    real = mod.reward_of, mod.press
    mod.reward_of = mod.press = lambda *_a: 1 / 0
    try:
        Window.last.on["select"](("settlement_quest", "2"))
        Window.last.on["press"](Window.last.model["others"][0]["index"])
        check("選ぶ・探すの例外は記録するだけで、外へ出さない", len(ctx.lines + ctx.errors) and len(ctx.errors) == 2, ctx.errors)
        settle()
        mod.reward_of = real[0]
        app.board()
        settle()
        Window.last.dismiss()
        check("閉じるの例外も同じ", len(ctx.errors) == 3, ctx.errors)
    finally:
        mod.reward_of, mod.press = real


def test_press():
    app = App()
    app.buttons += [button("九つ目", "Other")] * 5
    before = app.display_button_map = [0, 1, 2, 3, 4, "next"]
    app.pressed = []
    mod.press(app, 7)
    check("ページに出ていないボタンを押して地図を戻す", app.pressed == ["九つ目"] and app.display_button_map is before,
          (app.pressed, app.display_button_map))


if __name__ == "__main__":
    install()
    for test in (test_rules, test_guild, test_underworld, test_pictures, test_pictures_again, test_picture_order,
                 test_searching, test_leaving, test_slow_take, test_broken_window, test_press):
        print(test.__name__)
        test()
    print("\n" + ("FAILED: {}".format(failures) if failures else "all ok"))
    sys.exit(1 if failures else 0)
