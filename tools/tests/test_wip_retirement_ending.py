# -*- coding: utf-8 -*-
"""932_retirement_ending をゲーム抜きで通す。

    python tools/tests/test_wip_retirement_ending.py

  文     … 入力欄の文を1行に直す、候補の足し方、気持ちの文の読み方
  頼み   … 日本語・英語・繁体字の2つのプロンプトで、身分を買った文と冒険者の前提だけが替わる。引退の間のほかは触らない
  選択肢 … ギルドだけに出る。依頼を1件も片付けていなければ出ない
  日数   … 旅に出てからの日数は、世界の骨格の日付から数える
  引退   … ゲームのエピローグに自由権と書いた文を渡し、その間は待機表示を出す。失敗しても引退の間の印が残らず、選択肢を塗り直す
  案内   … 生き方を尋ねる文にだけ一行足す

偽のゲームは Kivy を使わない。画面の見た目は別に確かめる（ここでは渡す中身の辞書だけを見る）。
"""
import importlib
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "932_retirement_ending")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import choices, i18n, llm, prompts, text_filters, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


package = types.ModuleType("retirement_parts")
package.__path__ = [MOD_DIR]
sys.modules[package.__name__] = package
mod, rules = [importlib.import_module("retirement_parts." + name) for name in ("retirement_ending", "rules")]

# ゲームのプロンプトの、替わる所の前後（GAME.md §2.12.3 の3つの部品）
LOW_JA = ("冒険者とは危険極まりない使い捨ての肉体労働者。多くは身分を失ったり何らかの理由で定職につけないためにやむを得ずこの稼業を選ぶ。"
          "冒険者ギルドに登録し活動している限り、国に認められた民でなくとも都市での生活や制限付きの労働が認められるためだ。")
LOW_EN = ("In this world, adventurers are extremely dangerous, disposable manual laborers. Most of them have lost their "
          "social standing.{}As long as they are registered, they are allowed to live in the city, even if they are not "
          "recognized as full citizens of the nation.")
LOW_ZH = "冒險者是極度危險、用完即丟的肉體勞動者。只要登記並在冒險者公會活動，也能被允許在都市生活並從事受限制的勞動。"
PAGES = {
    ("ja", rules.EVALUATOR): "あなたはTRPGのゲームマスターだ。この世界の前提として、" + LOW_JA + "今、プレイヤーは役所に莫大な料金を支払って自由権を発行した。"
    "これは結婚の自由の無い身分だ。そして残された人生の生き方として'望み'を入力した。\n【情報】\n- 世界観: 平和",
    ("ja", rules.GENERATOR): "あなたはTRPGのゲームマスターだ。今、プレイヤーキャラは役所に莫大な料金を支払って自由権を発行した。これは結婚の自由の無い身分だ。"
    "そして残された人生の生き方として'望み'を入力した。\n【前提】\n- " + LOW_JA + "\n\n【世界の情報】\n- 世界観: 平和",
    ("en", rules.EVALUATOR): "You are the Game Master of a TRPG." + LOW_EN.format("") + "Now, the player has paid an enormous fee to "
    "the authorities to have freedom issued.This is a low status.And as the way they wish to live the rest of their life, "
    "they have entered 'wish'.\n【Information】\n- Worldview: calm",
    ("en", rules.GENERATOR): "You are the Game Master of a TRPG.Right now, the player character has paid an enormous fee to the "
    "authorities to have freedom. This is a low status. And as the way they wish to live the rest of their life, they have "
    "entered 'wish'.\n【Premise】\n- " + LOW_EN.format(" ") + "\n\n【World information】\n- Worldview: calm",
    ("zh-Hant", rules.EVALUATOR): "你是TRPG的遊戲主持人。本世界的前提是：" + LOW_ZH + "現在，玩家已向官署支付巨額費用，申辦了自由權。這表示低。"
    "接著，作為餘生的活法，輸入了「望」。\n【資訊】\n- 世界觀: 平",
    ("zh-Hant", rules.GENERATOR): "你是TRPG的遊戲主持人。現在，玩家角色已向官署支付巨額費用，申辦了自由權。這表示低。並以餘生的活法輸入了「望」。"
    "\n【前提】\n- " + LOW_ZH + "\n\n【世界資訊】\n- 世界觀: 平",
}
GONE = {"ja": ("莫大な料金", "使い捨て", "【前提】"), "en": ("enormous fee", "disposable", "【Premise】"),
        "zh-Hant": ("巨額", "用完即丟", "【前提】")}
KEPT = {"ja": ("。そして残された人生の生き方として'望み'", "平和"),
        "en": (". And as the way they wish to live the rest of their life, they have entered 'wish'", "calm"),
        "zh-Hant": ("餘生的活法", "平")}


class Spec(object):
    def __init__(self, name):
        self.cls_name = name


class Ctx(object):
    generation = 1

    def __init__(self):
        self.lines, self.errors = [], []

    def logger(self, _name):
        return self.lines.append

    def log_exc(self, text):
        import traceback
        self.errors.append(text + "\n" + traceback.format_exc())

    def superseded(self):
        return False


class Window(object):
    last = None

    def __init__(self, app, model, handlers, *, title, on_dismiss):
        self.model, self.on, self.title, self.on_dismiss = model, handlers, title, on_dismiss
        Window.last = self

    def dismiss(self):
        self.on_dismiss()


class View(object):
    def __init__(self, *names):
        self.names = names

    def find(self, name):
        return name if name in self.names else None


def person(name, text):
    return types.SimpleNamespace(name=name, image_src={"face": "faces/" + name}, relationship={
        "player": {"affinity": 60, "affinity_text": text, "relationship": ["同行中"]}})


class App(object):
    def __init__(self, done=30):
        self.player = types.SimpleNamespace(name="主人公", age=31, experience_level=12, gold=12345, image_src=None,
                                            current_area="1")
        self.world = types.SimpleNamespace(name="検査", days_elapsed=800, areas={}, characters={
            "1": person("甲", ["仲間だと感じている", "魅力"]), "2": person("乙", "警戒心がある")})
        self.save_data_dict, self.world_dict = {}, {}
        self.highest_cleared_quest_difficulty = done
        self.root = types.SimpleNamespace(current="hud")
        self.is_adding_text, self.is_button_enabled, self.is_popup_window_opened = False, True, False


hooks, calls, said, busy = {}, [], [], []


class Manager(object):
    """ゲームの EpilogueManager の代わり。起こしている間に、評価と生成のプロンプトを送る。"""
    fail = False

    def __init__(self, app, status):
        self.app, self.status = app, status

    def execute(self, text):
        busy.append("epilogue")
        self.app.root.current = "epilogue_screen"
        calls.append((self.status, text, [send("ja", name) for name in (rules.EVALUATOR, rules.GENERATOR)]))
        if Manager.fail:
            raise RuntimeError("no answer")


class Pages(object):
    def edit(self, func):
        hooks["edit"] = func
        return func


def send(lang, manager):
    """窓口の書き換えを通した後の system の本文。"""
    target = next(name for name, _part in llm.all_send_targets() if (llm.target_language(name) or "ja") == lang)
    req = llm.Request(manager, [{"role": "system", "content": PAGES[lang, manager]},
                                {"role": "user", "content": "go"}], None, False, target, "test")
    p = prompts.Prompt(req, mod.OWNER)
    hooks["edit"](p)
    return p.content(0)


def install():
    def run_phase(self, app, _text, fn, *args, label=None, busy_off_on_error=False, on_error=None):
        try:
            fn(app, *args)
        except Exception:
            on_error(app)
    ui.Screen.run_phase = run_phase
    ui.Screen.schedule = lambda self, fn, delay=0.0: fn() or True
    ui.Screen.say = lambda self, app, text: said.append(text)
    ui.Screen.refresh = lambda self, app: said.append("refresh")
    ui.Screen.busy_on = lambda self, app: busy.append("on")
    ui.Screen.busy_off = lambda self, app, restore=True: busy.append("off" if restore else "off, no repaint")
    mod.saves.read_world = lambda world, base="": {"world_data": {"days_elapsed": 0}}
    ui.party_member_ids = lambda app: ["1", "2"]
    ui.cls_of = lambda name: Manager if name == "EpilogueManager" else None
    choices.provide = lambda ctx, screen=None, **named: hooks.update(named)
    text_filters.on = lambda owner, ctx, fn, write=None: hooks.update(guide=fn)
    prompts.window = lambda *args, **named: Pages()
    mod.outfits.resolve = lambda path, app: path
    mod.window.RetireWindow = Window


def test_text():
    check("1行に直す", rules.plain(" 店を開く。\n\n 飯を出す。 \n") == "店を開く。飯を出す。")
    check("英語は行の間に空白を残す", rules.plain("Open a shop.\nCook.") == "Open a shop. Cook.")
    check("空白だけなら空", rules.plain(" \n　\n") == "" and rules.plain(None) == "")
    check("候補を足す", [rules.with_preset(text, "店を開く。") for text in ("", "帰る。\n", "店を開く。飯を出す。")]
          == ["店を開く。", "帰る。\n店を開く。", "店を開く。飯を出す。"])
    check("気持ちの文", [rules.feeling(row) for row in ({"affinity_text": ["一", "二"]}, {"affinity_text": "三"},
                                                 {"affinity_text": []}, {}, None)] == ["一", "三", "", "", ""])


def test_prompts():
    ctx = Ctx()
    mod.apply(ctx)
    store = mod.loader_state.process_store(mod.STORE_ATTR, {})
    check("引退の間でなければ触らない", all(send(*key) == text for key, text in PAGES.items()))
    store["active"] = {"age": 31, "money": "5円", "people": [("甲", "仲間だと感じている"), ("乙", "")]}
    for (lang, manager), text in PAGES.items():
        got = send(lang, manager)
        name = "{} {}".format(lang, manager)
        check(name + ": 身分の文と前提が消える", not any(word in got for word in GONE[lang]), got)
        check(name + ": 生き方と世界の説明は残る", all(word in got for word in KEPT[lang]), got)
        check(name + ": 引退の時点が末尾に付く", "31" in got and "5円" in got and "甲" in got.splitlines()[-1], got)
    check("足した文の言語", "引退の時点" in send("ja", rules.EVALUATOR) and "At the time" in send("en", rules.EVALUATOR))
    check("当たらなければ WARN", not [line for line in ctx.lines if "WARN" in line], ctx.lines)
    PAGES["ja", "broken"] = "別の文"
    send("ja", "broken")
    check("当たらない文は WARN を残す", any("WARN" in line for line in ctx.lines))
    del PAGES["ja", "broken"]
    store["active"] = None


def test_retire():
    ctx, app = Ctx(), App()
    mod.apply(ctx)
    guild = View("DisplayQuestChoice", "MovePhaseManager")
    check("ギルドだけに出る", [len(hooks["offer"](app, view)) for view in (guild, View("MovePhaseManager"), View())] == [1, 0, 0])
    check("依頼を片付けていなければ出ない", hooks["offer"](App(0), guild) == [] and hooks["offer"](App(None), guild) == [])
    button = hooks["offer"](app, guild)[0]
    check("出るの手前に置く", button.place == choices.before("MovePhaseManager") and button.text == "冒険者を引退する")
    button.on_press(app)
    win = Window.last
    check("主人公と同行者", (win.model["about"], [row["feeling"] for row in win.model["people"]])
          == (["31歳　Lv12", "旅に出て 2年"], ["仲間だと感じている", "警戒心がある"]), win.model)
    win.on["change"]("店を", {"1"})
    win.dismiss()
    button.on_press(app)
    check("書きかけは残る", (Window.last.model["text"], Window.last.model["chosen"]) == ("店を", {"1"}), Window.last.model)
    Window.last.on["retire"](" \n", {"1"})
    check("空では引退しない", calls == [])
    app.is_button_enabled = False
    Window.last.on["retire"]("店を開く。", {"1"})
    check("手が空いていなければ引退しない", calls == [])
    app.is_button_enabled = True
    Manager.fail = True
    Window.last.on["retire"]("店を開く。\n飯を出す。", {"1"})
    store = mod.loader_state.process_store(mod.STORE_ATTR, {})
    check("失敗したら知らせて塗り直し、印を下ろす", said == ["引退の物語を書けなかった。", "refresh"] and store["active"] is None, said)
    check("失敗したら元の画面へ戻す", app.root.current == "hud", app.root.current)
    check("失敗のときに待機表示を解くのは run_phase", busy == ["on", "epilogue"], busy)
    del busy[:]
    check("失敗しても書きかけは残る", store["draft"].get("text") == "店を", store["draft"])
    Manager.fail = False
    button.on_press(app)
    Window.last.on["retire"]("店を開く。\n飯を出す。", {"1"})
    status, text, pages = calls[-1]
    check("成功したらエピローグの画面のまま", app.root.current == "epilogue_screen", app.root.current)
    check("待つ間は待機表示を出し、終わったら塗らずに解く", busy == ["on", "epilogue", "off, no repaint"], busy)
    check("自由権と、1行に直した文を渡す", (status, text) == ("自由権", "店を開く。飯を出す。"), calls[-1][:2])
    i18n_game, mod.i18n.game = mod.i18n.game, lambda text: {"自由権": "Freedom"}.get(text, text)
    button.on_press(app)
    Window.last.on["retire"]("Open a shop.", set())
    mod.i18n.game = i18n_game
    check("身分の名前は画面の言語の語で渡す", calls.pop()[0] == "Freedom")
    check("選んだ人だけが伝わる", all("甲（主人公への気持ち: 仲間だと感じている）" in page and "乙" not in page for page in pages), pages)
    check("所持金も伝わる", all("12,345" in page for page in pages))
    check("引退の後は印も書きかけも無い", store["active"] is None and store["draft"] == {} and store["window"] is None)
    check("例外は無い", ctx.errors == [], ctx.errors)


def test_days():
    app, was = App(), mod.saves.read_world
    got = []
    for skeleton in ({"world_data": {"days_elapsed": 390}}, {"world_data": {"days_elapsed": 795}},
                     {"world_data": {"days_elapsed": 800}}, {"world_data": {"days_elapsed": 900}}, {"world_data": {}}, None):
        mod.saves.read_world = lambda world, base="", data=skeleton: data
        got.append(mod.model_of(app, {})["about"][1:])
    mod.saves.read_world = was
    check("世界の始まりではなく主人公の始まりから数える。分からなければ出さない",
          got == [["旅に出て 1年"], ["旅に出て 5日"], [], [], [], []], got)


def test_guide():
    guide = hooks["guide"]
    check("尋ねる文にだけ足す", guide("あなたは残された人生を...", None).startswith("あなたは残された人生を...\n（")
          and guide("残された人生を歩む。", None) == "残された人生を歩む。" and guide(None, None) is None)
    with i18n.override("en"):
        check("英語の案内", "type the life" in guide("You will spend the rest of your life...", None))


if __name__ == "__main__":
    install()
    for test in (test_text, test_prompts, test_retire, test_days, test_guide):
        print(test.__name__)
        test()
    print("失敗: {}".format(failures) if failures else "全部通った")
    sys.exit(1 if failures else 0)
