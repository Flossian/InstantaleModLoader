# -*- coding: utf-8 -*-
"""332_training_custom.py をゲーム抜きで通す。

    python tools/tests/test_training_custom.py

（開発中は `916_training_custom` / `test_wip_training_custom.py` だった。）

偽の app / PhaseSpec / DisplayTrainingChoice / TrainingStartManager /
TrainingPhaseManager を差し込み、次を確認する。

  既定   … 素の設定（300G・3年・1年365日）では表示も所持金も日数も1つも動かない
  代金   … 設定した額でゲームが引き落とす（引数の差し替え）。ボタンもその額で出る。
           代金を引数から取らないビルドでは、差額をその場で戻して WARN を残す
  拒否   … 手持ちが設定額に満たないと、押した時点で断って訓練を始めない
  年数   … 1回の修行の年数を増やすと、ゲーム自身が残り年数をその数から数える
  期間   … 段の実行中だけ `elapse_days` に渡る数が「ベース期間 × 倍率」になる。
           ゲームが数える年数（残り年数・並ぶ選択肢）はそのまま。窓の外の日数送りには触らない
  倍率   … 修行内容ごとに倍率を変えられる。知らない種類はゲームの言う年数が倍率の代わりに立つ
  表示   … ボタンは実際に進む期間で出る。素の設定（ベース1年）ではゲームの表示と同じ文字列
  文言   … 「あと3年間」「一年間、ひたすら鍛錬した」も実際の期間になる。
           AI の描写（文の途中の漢数字）と訓練の外の文言には触らない
  頼み文 … AI へ出ていく頼み文の年数（「残り訓練年数: 3年」など実測の4つ）も実際の期間に。
           人生ログ（「3年間の過酷な基礎訓練」）と土地との縁（「合計2年暮らしている」）は触らない
  再訓練 … 卒業した施設の2回目（実測では断られる）を、施設の `config["trained"]` を
           たたむことで通す。既定ではたたまない。卒業でまた立った印も次の回までにたたむ
  個別   … ワールド個別の控えがある世界では一括設定を上書きし、消せば戻る
  窓口   … ローダの `durations` に訓練の暦を置く（活動ごとの年数は素の値のまま）

偽ゲームの形は実測に合わせてある（`231_probe_training`。GAME.md §2.17）:
代金は `TrainingStartManager.execute` で引かれて日数は進まず、
暦は各段の `TrainingPhaseManager.execute` で「活動の年数 × 365 日」が1回で進む。
活動の年数と残り年数の減り方は**ゲームの内側**に在るので、偽物もその形にしてある
（引数には出てこない ＝ MOD は触れない）。
"""
import importlib.util
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import durations             # noqa: E402


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if not matches:
        raise SystemExit("cannot find *{} in {}".format(suffix, MODS_DIR))
    if len(matches) > 1:
        raise SystemExit("ambiguous: {} in {}".format(matches, MODS_DIR))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return os.path.join(folder, entry)


MOD = find_mod("_training_custom")

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽ゲーム
#: 実測の値（GAME.md §2.17）。
GAME_PRICE = 300
GAME_COURSE_YEARS = 3
GAME_DAYS_PER_YEAR = 365

#: 修行内容。**年数はゲームの内側の表**で、引数には出てこない（実測どおり）。
ACTIVITIES = (("simple", "ただ鍛える", 1),
              ("fundamental", "基礎を積む", 2),
              ("train_skill", "技を磨く", 2),
              ("learn_new_skill", "新たな技を学ぶ", 3))
YEARS_OF = dict((key, years) for key, _name, years in ACTIVITIES)

START_TEXT = "訓練を受ける({}G)".format(GAME_PRICE)
PHASE_LOG = "一年間、ひたすら鍛錬した。0の経験値を得た。"

#: 1段の結果の文言が使う漢数字（実測は `一年間` / `二年間` / `二年`）。
KANJI = {1: "一", 2: "二", 3: "三"}

#: 1段の結果の言い回しは修行内容で違う（実測。全4種とも見た）。
#: **「間」が付かない形があり、年を言わない形もある。**
#:
#:   ただ鍛える     `一年間、ひたすら鍛錬した。0の経験値を得た。`
#:   基礎を積む     `二年を基礎能力の向上に費やした。筋力が上昇した。`
#:   技を磨く       `二年間、技を磨くことに費やした。`
#:   新たな技を学ぶ `新たな技の習得を模索した...` → `スキル「…」を習得した。`（年を言わない）
PHASE_TEXTS = {
    "simple": "{}年間、ひたすら鍛錬した。0の経験値を得た。",
    "fundamental": "{}年を基礎能力の向上に費やした。筋力が上昇した。",
    "train_skill": "{}年間、技を磨くことに費やした。",
    # ゲームは2文に分けて出すが、直す/直さないの判断は1文ずつなので1つにまとめてある。
    "learn_new_skill": "新たな技の習得を模索した...スキル「証明の刃」を習得した。",
}
PHASE_TEXT_DEFAULT = "{}年間、ひたすら鍛錬した。0の経験値を得た。"

#: AI へ渡る頼み文の実測（`output_data` の training_conversation_starter /
#: conversation_facilitator）。前の2つは直す側、後の2つは触らない側。
PROMPT_SAMPLES = (
    "【訓練所の情報】\n- 残り訓練年数: 3年\n- プロフィール: 剣の師範。",
    "今、プレイヤーが訓練施設での訓練を開始しました。"
    "これは費用と3年の時間を費やす代わりに経験値の獲得ができるシステムです。",
    "- 入学の希望を受けた場合: 3年間を費やし、経験値の獲得ができる。",
    "【訓練の記録】\n新たな技の会得に3年を費やした...スキル「証明の刃」を習得した。",
)
KEEP_SAMPLES = (
    "ミツバは指導者レオンのもとで3年間の過酷な基礎訓練を終えた。",
    "- この土地との縁:現在、この土地に合計2年暮らしている。新参だ。",
    "- この土地との縁:3年前まで、この土地に合計3年暮らしていた。",
)


class Facility:
    """訓練所。**断りの根は `config["trained"]`**（実測）。"""

    def __init__(self, name="土地F6の風", trained=False):
        self.id = "mod:331_facility_investment:6-1"
        self.name = name
        # 一度も卒業していない施設は**キー自体を持たない**（実測）。
        self.config = {"level_of_detail": 0}
        if trained:
            self.config["trained"] = True


class World:
    def __init__(self):
        self.areas = {}
        self.name = "テスト世界"


class Player:
    def __init__(self, gold=100000):
        self.gold = gold
        self.age = 20
        #: 立ち位置。遊んでいる最中は施設の実体（GAME.md §2.7）。
        self.location = Facility()


class PhaseSpec:
    def __init__(self, cls_name, args):
        self.cls_name = cls_name
        self.args = list(args)

    def to_dict(self):
        return {"cls_name": self.cls_name, "args": list(self.args)}


def phase_buttons(remaining, log):
    """残り年数に**収まる活動だけ**が並ぶ（実測どおり）。"""
    entries = [{"text": "{}({}年)".format(name, years),
                "spec": PhaseSpec("TrainingPhaseManager", [key, remaining, log])}
               for key, name, years in ACTIVITIES if years <= remaining]
    if not entries:
        entries = [{"text": "やった",
                    "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}]
    return entries


class DisplayTrainingChoice:
    def __init__(self, app, training_type):
        self.app = app
        self.training_type = training_type

    def execute(self, choice_text):
        self.update_button_display()
        return None

    def update_button_display(self):
        self.app.buttons = [
            {"text": START_TEXT,
             "spec": PhaseSpec("TrainingStartManager",
                               [GAME_COURSE_YEARS, GAME_PRICE])},
            {"text": "やめる", "spec": PhaseSpec("JustSetButtonToNormalPhase", [])},
        ]
        self.app.refresh_choice_buttons(reset_page=True)


class TrainingStartManager:
    """年月と代金を払って教わる。代金はここで1回引かれ、日数は進まない（実測）。"""

    #: 代金を引数から引くビルド（実測はこちら）。False は別の場所で額を決めるビルド。
    charge_from_args = True

    def __init__(self, app, training_years, training_price):
        self.app = app
        self.training_years = training_years
        self.training_price = training_price

    def execute(self, choice_text):
        # 卒業した施設の2回目は断る（実測。代金も日数も動かない）。
        # 見ているのは施設に立つ印で、プレイヤー側の値ではない。
        # **キーの有無**で見る（`False` を入れても断られた。実機）。
        if "trained" in (getattr(self.app.player.location, "config", None) or {}):
            self.app.add_text("十分に学んだ。これ以上ここで得るものはないだろう。")
            self.app.buttons = [
                {"text": "訓練する",
                 "spec": PhaseSpec("DisplayTrainingChoice", ["訓練"])},
                {"text": "出る",
                 "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}]
            self.app.refresh_choice_buttons(reset_page=True)
            return None
        price = self.training_price if type(self).charge_from_args else GAME_PRICE
        if self.app.player.gold < price:
            self.app.add_text("金が足りない...")
            return None
        self.app.player.gold -= price
        self.training_start()
        return None

    def training_start(self):
        """支度（主の絵と背景）をしてから修行の選択肢を並べる。

        実測の `TrainingStartManager.training_start(self)` に当たる。
        **代金はここでは引かない**（引くのは `execute` の側）。
        """
        self.app.background = "training"          # 支度（実機では主の絵と背景）
        self.app.add_text("訓練を開始した。")
        # AI の描写（漢数字・文の途中）。**書き換えてはいけない**側の実測文。
        self.app.add_text("これからの三年間、私が責任を持ってあなたの研鑽を"
                          "お手伝いいたしましょう。")
        # 実機のビルドは、この1行だけ**差し替える前の回数**で書く
        # （VERIFICATION.md §3.64 の #13）。`stale_start_years` でその癖を再現する。
        said = getattr(self.app, "stale_start_years", None) or self.training_years
        self.app.add_text("あと{}年間。どうする？".format(said))
        self.app.buttons = phase_buttons(self.training_years, "")
        self.app.refresh_choice_buttons(reset_page=True)


class TrainingPhaseManager:
    """その1段。活動の年数 × 365 日が1回で進み、残り年数がその年数ぶん減る。"""

    def __init__(self, app, training_type, remaining_years, training_log):
        self.app = app
        self.training_type = training_type
        self.remaining_years = remaining_years
        self.training_log = training_log

    def execute(self, choice_text):
        years = YEARS_OF.get(self.training_type, 1)
        # 1段の結果（漢数字・行頭）。修行内容ごとの実測の形（`PHASE_TEXTS`）。
        self.app.add_text(
            PHASE_TEXTS.get(self.training_type, PHASE_TEXT_DEFAULT).format(
                KANJI[years]))
        self.app.elapse_days(years * GAME_DAYS_PER_YEAR)
        left = self.remaining_years - years
        if left <= 0:
            config = getattr(self.app.player.location, "config", None)
            if isinstance(config, dict):
                config["trained"] = True
            self.app.add_text("訓練を終えた。卒業だ...")
            self.app.buttons = [{"text": "やった",
                                 "spec": PhaseSpec("JustSetButtonToNormalPhase", [])}]
        else:
            self.app.add_text("残り{}年間。どうする？".format(left))
            self.app.buttons = phase_buttons(left, PHASE_LOG)
        self.app.refresh_choice_buttons(reset_page=True)
        return None


class JustSetButtonToNormalPhase:
    def __init__(self, app, *args):
        self.app = app

    def execute(self, choice_text):
        return None


class InstantaleApp:
    def __init__(self, world):
        self.world = world
        self.player = Player()
        self.buttons = []
        self.display_button_map = None
        self.to_display_buttons = []
        self.texts = []
        #: 日付は世界に1つ（`world.days_elapsed`）。ローダの `ui.game_day` が読む名前。
        self.days_elapsed = 0
        self.elapsed = []
        self.refreshes = 0
        #: 支度で切り替わる背景。`training_start()` が置く（実機ではここが空のままだった）。
        self.background = None
        #: ゲーム自身の保存を呼んだ回数（連携 API `choices` が、押下を握った後に呼ぶ）。
        self.saves = 0

    def save_game(self, *args, **kwargs):
        self.saves += 1

    def add_text(self, context):
        self.texts.append(context)

    def elapse_days(self, days):
        self.elapsed.append(days)
        self.days_elapsed += days
        return None

    def process_choice(self, function, choice_text=""):
        return function.execute(choice_text)

    def refresh_choice_buttons(self, reset_page=False):
        self.refreshes += 1
        self.to_display_buttons = [entry["text"] for entry in self.buttons]

    def on_button_press(self, button_index):
        entry = self.buttons[button_index]
        data = entry["spec"].to_dict()
        cls = getattr(sys.modules["__main__"], data["cls_name"], None)
        if cls is None:
            return None
        return self.process_choice(cls(self, *data["args"]), entry.get("text"))


BASES = {"app": InstantaleApp, "choice": DisplayTrainingChoice,
         "start": TrainingStartManager, "phase": TrainingPhaseManager}


class FakeClock:
    def __init__(self):
        self.onces = []

    def schedule_interval(self, callback, timeout):
        pass

    def schedule_once(self, callback, timeout=0):
        self.onces.append(callback)

    def settle(self):
        for _ in range(8):
            pending, self.onces = self.onces, []
            if not pending:
                return
            for callback in pending:
                callback(0.0)


def install_fake_kivy():
    clock = FakeClock()
    kivy = types.ModuleType("kivy")
    kivy_clock = types.ModuleType("kivy.clock")
    kivy_clock.Clock = clock
    sys.modules["kivy"] = kivy
    sys.modules["kivy.clock"] = kivy_clock
    sys.modules.pop("kivy.app", None)
    return clock


class FakeCtx:
    _seq = 0

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []
        self.logs = []
        # 世代は apply() ごとに違う（本物の `ctx.generation`）。
        # ローダの日数送りの関所は世代で「もう立てたか」を見るので、
        # ここが同じ値だと 2本目以降の apply() で関所が立たない（durations.install）。
        FakeCtx._seq += 1
        self.generation = FakeCtx._seq

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    # ログは本物の `ctx.logger` をそのまま借りる（`314_` のテストと同じ理由）。
    _mod = None
    # 窓口に名乗る持ち主の名前（本物は apply() の間だけフォルダ名）。偽物は mod_dir を持たないので None。
    mod_name = None

    def logger(self, name, **kw):
        import instantale_modloader as _ml
        return _ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def read_json(self, path, default=None):
        return ml.read_json(path, default, report=self.log_exc)

    # `llm.wrap_outgoing` はクラウド（APIキー）側の別名も包む。
    # **その別名が引ければ見張りスレッドは立たない**ので、偽の `llm_manager` を
    # 返してその場で当てさせる（`315_` の検査と同じ理由）。
    manager = types.SimpleNamespace(
        send_request=lambda *a, **k: None,
        send_request_with_no_structure=lambda *a, **k: None)

    def resolve(self, target):
        name = target.rpartition(":")[2].rsplit(".", 1)[-1]
        owner = self.manager if "llm_manager" in target else None
        return owner, name, getattr(owner, name, None)

    def superseded(self):
        return False              # テスト中に注入し直しは起きない

    def wrap(self, target, **kw):
        """同じ対象に2枚当たったら層にする（本物は後から当てたほうが外側）。"""
        def decorator(func):
            previous = self.hooks.get(target)
            if previous is None:
                self.hooks[target] = func
                return func

            def layered(orig, this, *args, _prev=previous, _func=func, **kwargs):
                def inner(obj, *a, **kw2):
                    return _prev(orig, obj, *a, **kw2)
                return _func(inner, this, *args, **kwargs)

            self.hooks[target] = layered
            return func
        return decorator


def load_mod(path=MOD, name="training_custom_mod"):
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=[os.path.dirname(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def install(hooks, targets):
    for target, owner, name in targets:
        hook = hooks.get(target)
        if hook is None:
            continue
        original = getattr(owner, name)

        def make(hook=hook, original=original):
            def method(self, *args, **kwargs):
                return hook(original, self, *args, **kwargs)
            return method

        setattr(owner, name, make())


CLOCK = install_fake_kivy()
LOG_PATH = os.path.join(OUT_DIR, "training_custom.log")


def read_log():
    try:
        with io.open(LOG_PATH, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def setup(configure=None, charge_from_args=True, gold=100000, graduated=False):
    """mod を適用し、訓練所の選択肢が開いた状態の app を返す。

    `graduated=True` は卒業済みの施設（印が立っていて、実測では2回目を断る）。
    """
    app_cls = type("InstantaleApp", (BASES["app"],), {})
    choice_cls = type("DisplayTrainingChoice", (BASES["choice"],), {})
    start_cls = type("TrainingStartManager", (BASES["start"],),
                     {"charge_from_args": charge_from_args})
    phase_cls = type("TrainingPhaseManager", (BASES["phase"],), {})

    main = sys.modules["__main__"]
    main.InstantaleApp = app_cls
    main.DisplayTrainingChoice = choice_cls
    main.TrainingStartManager = start_cls
    main.TrainingPhaseManager = phase_cls
    main.JustSetButtonToNormalPhase = JustSetButtonToNormalPhase
    main.PhaseSpec = PhaseSpec

    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)

    module = load_mod()
    if configure is not None:
        configure(module)
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    install(ctx.hooks, (
        ("__main__:DisplayTrainingChoice.update_button_display", choice_cls,
         "update_button_display"),
        ("__main__:InstantaleApp.on_button_press", app_cls, "on_button_press"),
        ("__main__:TrainingStartManager.__init__", start_cls, "__init__"),
        ("__main__:TrainingStartManager.execute", start_cls, "execute"),
        ("__main__:TrainingPhaseManager.__init__", phase_cls, "__init__"),
        ("__main__:TrainingPhaseManager.execute", phase_cls, "execute"),
        ("__main__:InstantaleApp.elapse_days", app_cls, "elapse_days"),
        ("__main__:InstantaleApp.add_text", app_cls, "add_text"),
    ))

    app = app_cls(World())
    app.player.gold = gold
    if graduated:
        app.player.location.config["trained"] = True
    else:
        app.player.location.config.pop("trained", None)
    main.current_app = app
    app.process_choice(choice_cls(app, "訓練"), "訓練する")
    CLOCK.settle()
    return module, ctx, app, choice_cls


def texts_of(app):
    return [entry.get("text") for entry in app.buttons]


def press(app, text):
    for index, entry in enumerate(app.buttons):
        if entry.get("text") == text:
            app.on_button_press(index)
            CLOCK.settle()
            return
    raise AssertionError("no such button: {!r} in {}".format(text, texts_of(app)))


def specs_of(app):
    return [(entry["spec"].cls_name, list(entry["spec"].args))
            for entry in app.buttons if "spec" in entry]


# ================================================================ 自己検証
# 注入のたびに apply の中で回していた確かめ（固定の入力）をここへ移した（TECH.md §6.1）。
print("[自己検証] ラベルの読み書き・日数の式・文言の書き換え")
module, ctx, app, choice_cls = setup()
check("注入のときには自己検証を回さない",
      not any("verified:" in m or "VERIFY FAILED" in m for _l, m in ctx.logs), ctx.logs[-3:])
# 通貨の表記は `130_` が差し替えていることがあるので、見本も同じ表記へ通してから突き合わせる
check("代金のテンプレートを埋める",
      module.fmt(module.START_BUTTON, name="訓練を受ける", price=500, years=3)
      == module.ui.rewrite_coins("訓練を受ける(500G)"))
check("知らない名前は残る", module.fmt("{name}と{typo}", name="訓練") == "訓練と{typo}")
check("ラベルの名前を読む",
      (module.plain_name("訓練を受ける(300G)"), module.plain_name("ただ鍛える(1年)"),
       module.plain_name("やった")) == ("訓練を受ける", "ただ鍛える", "やった"))
check("ラベルの年数を読む",
      (module.phase_years("ただ鍛える(1年)"), module.phase_years("新たな技を学ぶ(3年)"),
       module.phase_years("やった")) == (1, 3, None))
check("ベース期間の表（期間名を明示で渡す）",
      tuple(module.base_days(name) for name in
            ("1ヵ月", "2ヵ月", "3ヵ月", "6ヵ月", "1年", "そんな期間は無い"))
      == (30, 60, 90, 180, 365, 365))
check("長さの言い方",
      (module.length_text(365), module.length_text(1095), module.length_text(30),
       module.length_text(540), module.length_text(7)) == ("1年", "3年", "1ヵ月", "18ヵ月", "7日"))
check("知らない修行内容はゲームの年数が倍率の代わりに立つ",
      (module.phase_days("no_such_activity", game_days=1095)[1],
       module.phase_days("no_such_activity", years=2)[1],
       module.factor_of("no_such_activity", 4)) == (3, 2, 4))
check("AI の描写と段の外の行頭の漢数字には触らない",
      (module.reword("これからの三年間、私が責任を持ってお手伝いいたしましょう。"),
       module.reword("一年間、ひたすら鍛錬した。0の経験値を得た。", "simple")) == (None, None))

# ================================================================ 既定
print("[既定] 素の設定では表示も所持金も日数も1つも動かない")
module, ctx, app, choice_cls = setup()
check("訓練のボタンは素のまま", texts_of(app)[0] == START_TEXT, texts_of(app))
gold_before = app.player.gold
press(app, START_TEXT)
check("代金は素の300G", gold_before - app.player.gold == 300, app.player.gold)
check("修行内容も素のまま",
      texts_of(app) == ["ただ鍛える(1年)", "基礎を積む(2年)", "技を磨く(2年)",
                        "新たな技を学ぶ(3年)"], texts_of(app))
check("spec と args には触らない",
      specs_of(app)[0] == ("TrainingPhaseManager", ["simple", 3, ""]), specs_of(app))
press(app, "新たな技を学ぶ(3年)")
check("暦も素のまま（3年 × 365日）", app.elapsed == [1095], app.elapsed)
check("卒業までいく", texts_of(app) == ["やった"], texts_of(app))
check("文言も1文字も変わらない",
      "あと3年間。どうする？" in app.texts
      and "新たな技の習得を模索した...スキル「証明の刃」を習得した。" in app.texts
      and module.reword("一年間、ひたすら鍛錬した。", "simple", phase=True) is None,
      app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 代金
print("[代金] 設定した額でゲームが引き落とす（引数の差し替え）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "TRAINING_PRICE", 5000))
check("ボタンも設定額で出る", texts_of(app)[0] == "訓練を受ける(5000G)", texts_of(app))
check("spec の args は素のまま（セーブに入る側は触らない）",
      specs_of(app)[0] == ("TrainingStartManager", [3, 300]), specs_of(app))
gold_before = app.player.gold
press(app, "訓練を受ける(5000G)")
check("代金は設定額", gold_before - app.player.gold == 5000, app.player.gold)
check("ログに1回の引き落としとして残る", "price: charged 5000" in read_log(), read_log())
check("修行はいつもどおり始まる", texts_of(app)[0] == "ただ鍛える(1年)", texts_of(app))
check("エラーなし", not ctx.errors, ctx.errors)

print("[代金] 0 にすればタダ")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "TRAINING_PRICE", 0))
gold_before = app.player.gold
press(app, texts_of(app)[0])
check("1Gも動かない", app.player.gold == gold_before, app.player.gold)

print("[代金] 引数から引かないビルドでは、差額をその場で戻して WARN を残す")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "TRAINING_PRICE", 50), charge_from_args=False)
gold_before = app.player.gold
press(app, texts_of(app)[0])
check("所持金は設定額しか減らない", gold_before - app.player.gold == 50, app.player.gold)
check("WARN が残る", "WARN price: the game charged its own 300" in read_log(),
      read_log())
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 拒否
print("[拒否] 手持ちが設定額に満たないと、押した時点で断って訓練を始めない")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "TRAINING_PRICE", 5000), gold=1000)
press(app, "訓練を受ける(5000G)")
check("所持金は動かない", app.player.gold == 1000, app.player.gold)
check("画面もそのまま", texts_of(app)[0] == "訓練を受ける(5000G)", texts_of(app))
check("断りの一言が出る",
      any("足りない" in text for text in app.texts), app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 年数
print("[年数] 1回の修行の年数を増やすと、ゲーム自身がその数から数える")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "COURSE_YEARS", 6))
press(app, START_TEXT)
check("残り年数は設定した6年",
      specs_of(app)[0] == ("TrainingPhaseManager", ["simple", 6, ""]), specs_of(app))
press(app, "新たな技を学ぶ(3年)")
check("3年使っても卒業しない（残り3年）",
      texts_of(app) == ["ただ鍛える(1年)", "基礎を積む(2年)", "技を磨く(2年)",
                        "新たな技を学ぶ(3年)"], texts_of(app))
press(app, "新たな技を学ぶ(3年)")
check("2段目で卒業", texts_of(app) == ["やった"], texts_of(app))
check("暦は3年ぶんが2回", app.elapsed == [1095, 1095], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

print("[引数] キーワード引数で作られても、年数と代金を来た側に合わせて差し替える（版15）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "COURSE_YEARS", 6), setattr(m, "TRAINING_PRICE", 5000)))
start = sys.modules["__main__"].TrainingStartManager(app=app, training_years=GAME_COURSE_YEARS,
                                                     training_price=GAME_PRICE)
check("年数はキーワード引数でも 6 に", start.training_years == 6, start.training_years)
check("代金はキーワード引数でも 5000 に", start.training_price == 5000, start.training_price)

# ================================================================ 日数
print("[期間] ベース期間を変えると、段の暦とボタンの表示が一緒に変わる")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
press(app, START_TEXT)
check("ボタンは実際に進む期間で並ぶ",
      texts_of(app) == ["ただ鍛える(1ヵ月)", "基礎を積む(2ヵ月)", "技を磨く(2ヵ月)",
                        "新たな技を学ぶ(3ヵ月)"], texts_of(app))
check("spec と args は素のまま（セーブに入る側は触らない）",
      specs_of(app)[0] == ("TrainingPhaseManager", ["simple", 3, ""]), specs_of(app))
press(app, "ただ鍛える(1ヵ月)")
check("1倍の修行は30日", app.elapsed == [30], app.elapsed)
check("暦も30日だけ進む", app.days_elapsed == 30, app.days_elapsed)
press(app, "基礎を積む(2ヵ月)")
check("2倍の修行は60日", app.elapsed == [30, 60], app.elapsed)
check("残り年数の減り方はゲームのまま（1年+2年で卒業）",
      texts_of(app) == ["やった"], texts_of(app))
check("エラーなし", not ctx.errors, ctx.errors)

module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "3ヵ月"))
press(app, START_TEXT)
check("3ヵ月ベースでは 3/6/6/9ヵ月",
      texts_of(app) == ["ただ鍛える(3ヵ月)", "基礎を積む(6ヵ月)", "技を磨く(6ヵ月)",
                        "新たな技を学ぶ(9ヵ月)"], texts_of(app))
press(app, "新たな技を学ぶ(9ヵ月)")
check("3倍の修行は270日", app.elapsed == [270], app.elapsed)

print("[期間] 訓練の外の日数送りには触らない")
app.elapse_days(90)
check("素の90日がそのまま通る", app.elapsed == [270, 90], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 倍率
print("[倍率] 修行内容ごとに倍率を変えられる（ゲームが数える年数は動かない）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "SIMPLE_FACTOR", 6),
                         setattr(m, "LEARN_NEW_SKILL_FACTOR", 1)))
press(app, START_TEXT)
check("倍率どおりの長さで並ぶ",
      texts_of(app) == ["ただ鍛える(6ヵ月)", "基礎を積む(2ヵ月)", "技を磨く(2ヵ月)",
                        "新たな技を学ぶ(1ヵ月)"], texts_of(app))
press(app, "新たな技を学ぶ(1ヵ月)")
check("1倍にした修行は30日", app.elapsed == [30], app.elapsed)
check("それでも3年ぶん使って卒業する（年数はゲームの勘定）",
      texts_of(app) == ["やった"], texts_of(app))
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "SIMPLE_FACTOR", 6)))
press(app, START_TEXT)
press(app, "ただ鍛える(6ヵ月)")
check("6倍にした修行は180日", app.elapsed == [180], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

print("[倍率] 知らない修行内容では、ゲームの言う年数が倍率の代わりに立つ")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
check("elapse_days に来た日数から（730日 = 2年 → 2倍）",
      module.phase_days("meditate", game_days=730) == (60, 2),
      module.phase_days("meditate", game_days=730))
check("ボタンの (N年) から（3年 → 3倍）",
      module.phase_days("meditate", years=3) == (90, 3),
      module.phase_days("meditate", years=3))
check("どちらも無ければ1倍", module.phase_days("meditate") == (30, 1),
      module.phase_days("meditate"))

# ================================================================ 文言
print("[文言] 「あと3年間」も実際の期間になる（AI の描写には触らない）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
press(app, START_TEXT)
check("残りの量が期間で出る", "あと3ヵ月。どうする？" in app.texts, app.texts)
check("AI の描写は素のまま",
      "これからの三年間、私が責任を持ってあなたの研鑽をお手伝いいたしましょう。"
      in app.texts, app.texts)
press(app, "ただ鍛える(1ヵ月)")
check("1段の結果も期間で出る",
      "1ヵ月、ひたすら鍛錬した。0の経験値を得た。" in app.texts, app.texts)
check("次の残りも期間で出る", "残り2ヵ月。どうする？" in app.texts, app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[文言] 倍率が素の比と違うときは幅で出す（選び方で長さが変わるため）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "SIMPLE_FACTOR", 6)))
press(app, START_TEXT)
check("最短と最長が出る", "あと3ヵ月〜18ヵ月。どうする？" in app.texts, app.texts)
check("6倍の段の結果はその長さ", module.reword("一年間、ひたすら鍛錬した。",
                                              "simple", phase=True)
      == "6ヵ月、ひたすら鍛錬した。",
      module.reword("一年間、ひたすら鍛錬した。", "simple", phase=True))

print("[文言] 「間」の無い言い方も直す（実機 2026-09-16。基礎を積む）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
press(app, START_TEXT)
press(app, "基礎を積む(2ヵ月)")
check("`二年を…費やした` が期間になる",
      "2ヵ月を基礎能力の向上に費やした。筋力が上昇した。" in app.texts, app.texts)
check("残りの量も期間になる", "残り1ヵ月。どうする？" in app.texts, app.texts)
# 文の途中の漢数字（AI の描写）はこの回も触らない。
check("描写の三年間はそのまま",
      "これからの三年間、私が責任を持ってあなたの研鑽をお手伝いいたしましょう。"
      in app.texts, app.texts)
check("別の意味の年には当てない",
      module.reword("三年後には一人前になれるだろう。", "simple", phase=True) is None)
# 実機の卒業のセリフ（training_custom.log）。行頭でも、ゲームの段の結果の語尾が続かない AI の文には当てない
check("AI の卒業のセリフの行頭の年は触らない",
      module.reword("二年間、実に精進されましたな。", "simple", phase=True) is None)
check("段の結果の種類は語尾から引く（技を磨く段）",
      module.reword("二年間、技を磨くことに費やした。", "simple", phase=True)
      == module.reword("二年間、技を磨くことに費やした。", "train_skill", phase=True))
# 頼み文の【訓練の記録】は漢数字（実際の training_conversation_starter）
record = module.reprompt("【訓練の記録】\n二年間、技を磨くことに費やした。一年間、ひたすら鍛錬した。",
                         phase=True)
check("頼み文の訓練の記録の漢数字の年も直す", record is not None and "二年間" not in record
      and "一年間" not in record, record)
check("エラーなし", not ctx.errors, ctx.errors)

print("[文言] 切れば素のゲームの言い方のまま")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "PERIOD_WORDING", False)))
press(app, START_TEXT)
check("年のまま残る", "あと3年間。どうする？" in app.texts, app.texts)
press(app, "ただ鍛える(1ヵ月)")
check("暦は縮んでいる（文言だけがゲームのまま）", app.elapsed == [30], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

print("[文言] 開始の1行が素の回数のままのビルドでも、設定した回数で読み替える")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "COURSE_YEARS", 6)))
app.stale_start_years = 3                     # ゲームは差し替え前の3を書く
press(app, START_TEXT)
check("設定した6回ぶんで出る", "あと6ヵ月。どうする？" in app.texts, app.texts)
check("素の3で出さない", "あと3ヵ月。どうする？" not in app.texts, app.texts)
check("読み替えたことがログに残る",
      "the start line still said 3 year(s)" in read_log(), read_log()[-400:])
press(app, "ただ鍛える(1ヵ月)")
check("2行目以降はゲームの数のまま（5回ぶん）",
      "残り5ヵ月。どうする？" in app.texts, app.texts)
check("エラーなし", not ctx.errors, ctx.errors)

print("[文言] 回数を変えていなければ読み替えない")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
app.stale_start_years = 3
press(app, START_TEXT)
check("素のままなら3回ぶん", "あと3ヵ月。どうする？" in app.texts, app.texts)
check("読み替えのログも出ない",
      "the start line still said" not in read_log()[-400:], read_log()[-400:])

print("[頼み文] 残りの量の錨も設定した回数で読み替える")
check("6回ぶんで書き換わる",
      module.reprompt("- 残り訓練年数: 3年", budget=6)
      == "- 残り訓練期間: 6ヵ月",
      module.reprompt("- 残り訓練年数: 3年", budget=6))
check("渡さなければ書かれている数のまま",
      module.reprompt("- 残り訓練年数: 3年")
      == "- 残り訓練期間: 3ヵ月",
      module.reprompt("- 残り訓練年数: 3年"))

print("[文言] ベース期間が素のままでも、回数を変えていれば開始の1行は読み替える")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "COURSE_YEARS", 6))
app.stale_start_years = 3
press(app, START_TEXT)
check("素の長さのまま数だけ直る", "あと6年間。どうする？" in app.texts, app.texts)
check("素の3では出さない", "あと3年間。どうする？" not in app.texts, app.texts)
check("頼み文の錨も数だけ直る",
      module.reprompt("- 残り訓練年数: 3年", budget=6) == "- 残り訓練期間: 6年",
      module.reprompt("- 残り訓練年数: 3年", budget=6))
check("渡さなければ素のまま触らない",
      module.reprompt("- 残り訓練年数: 3年") is None,
      module.reprompt("- 残り訓練年数: 3年"))
check("エラーなし", not ctx.errors, ctx.errors)

print("[文言] 訓練の外の文言には触らない")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
app.add_text("あと3年間。どうする？")
check("窓の外は素通し", app.texts[-1] == "あと3年間。どうする？", app.texts[-1])

# ================================================================ 再訓練
print("[再訓練] 切れば印をたたまない（素のゲームのまま断られる）")
module, ctx, app, choice_cls = setup(
    graduated=True, configure=lambda m: setattr(m, "ALLOW_RETRAIN", False))
gold_before = app.player.gold
press(app, START_TEXT)
check("ゲームの断りがそのまま出る",
      "十分に学んだ。これ以上ここで得るものはないだろう。" in app.texts, app.texts)
check("印は立ったまま", app.player.location.config.get("trained") is True,
      app.player.location.config)
check("修行の選択肢は並ばない",
      not [t for t in texts_of(app) if "鍛える" in (t or "")], texts_of(app))
check("所持金も動かない", app.player.gold == gold_before, app.player.gold)
check("エラーなし", not ctx.errors, ctx.errors)

print("[再訓練] 既定（ON）では印をたたんで、ゲームがいつもどおり進める")
module, ctx, app, choice_cls = setup(graduated=True)
check("既定は ON（この MOD を入れると受けられる。他の設定と違い素の値ではない）",
      module.ALLOW_RETRAIN is True, module.ALLOW_RETRAIN)
gold_before = app.player.gold
press(app, START_TEXT)
check("印がキーごと落ちる", "trained" not in app.player.location.config,
      app.player.location.config)
check("他の項目は残る", app.player.location.config.get("level_of_detail") == 0,
      app.player.location.config)
check("断りの文言は出ない",
      not any("十分に学んだ" in t for t in app.texts), app.texts)
check("支度もゲームがする（背景が置かれる）", app.background == "training",
      app.background)
check("修行の選択肢はゲームが組む",
      texts_of(app) == ["ただ鍛える(1年)", "基礎を積む(2年)", "技を磨く(2年)",
                        "新たな技を学ぶ(3年)"], texts_of(app))
check("代金もゲームが引く", gold_before - app.player.gold == 300, app.player.gold)
check("ログに残る", "dropped the 'trained' mark" in read_log(), read_log())
press(app, "ただ鍛える(1年)")
check("押せば暦が進む", app.elapsed == [365], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

print("[再訓練] 卒業でまた立った印も、そのまま立たせておかない")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "ALLOW_RETRAIN", True))
press(app, START_TEXT)
press(app, "新たな技を学ぶ(3年)")
check("卒業した", texts_of(app) == ["やった"], texts_of(app))
check("印は残っていない", "trained" not in app.player.location.config,
      app.player.location.config)

print("[再訓練] 期間と代金の設定はそのまま効く")
module, ctx, app, choice_cls = setup(
    graduated=True, configure=lambda m: (setattr(m, "ALLOW_RETRAIN", True),
                                         setattr(m, "BASE_PERIOD", "1ヵ月"),
                                         setattr(m, "TRAINING_PRICE", 1000)))
gold_before = app.player.gold
press(app, "訓練を受ける(1000G)")
check("選択肢は設定した期間で並ぶ",
      texts_of(app) == ["ただ鍛える(1ヵ月)", "基礎を積む(2ヵ月)", "技を磨く(2ヵ月)",
                        "新たな技を学ぶ(3ヵ月)"], texts_of(app))
check("代金も設定額", gold_before - app.player.gold == 1000, app.player.gold)
press(app, "新たな技を学ぶ(3ヵ月)")
check("暦も設定どおり", app.elapsed == [90], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

print("[再訓練] False が入っていてもキーごと落とす（実機で踏んだ形）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "ALLOW_RETRAIN", True))
app.player.location.config["trained"] = False
press(app, START_TEXT)
check("キーが消える", "trained" not in app.player.location.config,
      app.player.location.config)
check("訓練も始まる", texts_of(app)[0] == "ただ鍛える(1年)", texts_of(app))

print("[再訓練] 印を持たない施設では何もしない")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "ALLOW_RETRAIN", True))
press(app, START_TEXT)
check("ゲームの流れは変わらない", texts_of(app)[0] == "ただ鍛える(1年)", texts_of(app))
check("ログにも何も足さない", "dropped the" not in read_log(), read_log())
check("エラーなし", not ctx.errors, ctx.errors)

print("[再訓練] 施設が読めないときは黙って諦めず WARN を残す")
module, ctx, app, choice_cls = setup(
    graduated=True, configure=lambda m: setattr(m, "ALLOW_RETRAIN", True))
app.player.location = None
press(app, START_TEXT)
check("WARN が残る", "cannot read the config" in read_log(), read_log())
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 頼み文
print("[頼み文] AI へ出ていく年数も実際の期間になる（過去の記録には触らない）")
module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
said = [module.reprompt(text) for text in PROMPT_SAMPLES[:3]]
check("残り訓練年数が期間になる",
      said[0] == "【訓練所の情報】\n- 残り訓練期間: 3ヵ月\n- プロフィール: 剣の師範。",
      said[0])
check("費用と3年の時間も直る", said[1] and "費用と3ヵ月の時間を費やす" in said[1], said[1])
check("会話の勧誘の説明も直る",
      said[2] == "- 入学の希望を受けた場合: 3ヵ月を費やし、経験値の獲得ができる。", said[2])
record = module.reprompt(PROMPT_SAMPLES[3], "learn_new_skill", phase=True)
check("訓練の記録は段の長さで直る（段の中だけ）",
      record and "新たな技の会得に3ヵ月を費やした" in record, record)
record = module.reprompt(PROMPT_SAMPLES[3], "simple", phase=True)
check("新たな技の記録は、別の段で卒業しても新たな技の段の長さで直る",
      record and "新たな技の会得に3ヵ月を費やした" in record, record)
check("頭の無い「N年を費やした」は今の段の長さのまま",
      module.reprompt("3年を費やした", "simple", phase=True) == "1ヵ月を費やした",
      module.reprompt("3年を費やした", "simple", phase=True))
check("段の外では訓練の記録に触らない",
      module.reprompt(PROMPT_SAMPLES[3]) is None,
      module.reprompt(PROMPT_SAMPLES[3]))
for text in KEEP_SAMPLES:
    check("過去の記録は触らない: {}...".format(text[:16]),
          module.reprompt(text, "simple", phase=True) is None,
          module.reprompt(text, "simple", phase=True))

# 送信の書き換えは窓口 `prompts` の後の段（前の版は `llm.wrap_outgoing`。TECH.md §5.18）。
# 頼みはローダの窓口の送り口の中身（`llm.send_through`）に偽の送信関数で通す。言語は送り口のモジュールで決まる。
JA_SEND = "scripts.llm.llm_manager:send_request_with_no_structure"
EN_SEND = "scripts.llm.english.llm_manager:send_request_with_no_structure"


def send_prompt(module, texts, target=JA_SEND):
    """本文の並び `texts`（1つ目は system、残りは user）を送り、送られた本文の並びを返す。"""
    messages = [{"role": "system" if index == 0 else "user", "content": text} for index, text in enumerate(texts)]
    sent = module.llm.send_through(target, True, lambda manager_name, message: message,
                                   ("training_conversation_starter", messages), {})
    return [turn["content"] for turn in sent]


check("送信の書き換えは窓口の後の段",
      any(owner.endswith("@prompts:late:*") and "training_custom" in owner
          for owner in module.llm.request_owners()), module.llm.request_owners())
check("送信: 日本語の頼みは本文ごとに reprompt と同じ字（段の外の記録と空の本文は触らない）",
      send_prompt(module, ["前置き", PROMPT_SAMPLES[0], "", PROMPT_SAMPLES[3]])
      == ["前置き", said[0], "", PROMPT_SAMPLES[3]],
      send_prompt(module, ["前置き", PROMPT_SAMPLES[0], "", PROMPT_SAMPLES[3]]))
check("送信: 英語の送り口の頼みには日本語の錨を当てない",
      send_prompt(module, ["前置き", PROMPT_SAMPLES[0]], EN_SEND) == ["前置き", PROMPT_SAMPLES[0]])

print("[頼み文] 素の設定では1文字も変えない・切れば何もしない")
module, ctx, app, choice_cls = setup()
check("素の設定では触らない",
      all(module.reprompt(text) is None for text in PROMPT_SAMPLES), PROMPT_SAMPLES)
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "LLM_PERIOD_WORDING", False)))
check("切れば何もしない", module.reprompt(PROMPT_SAMPLES[0]) is None,
      module.reprompt(PROMPT_SAMPLES[0]))

# ================================================================ 表示
print("[表示] テンプレートを変えれば日数でも倍率でも出せる")
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "PHASE_BUTTON", "{name}({days}日)")))
press(app, START_TEXT)
check("実日数で並ぶ",
      texts_of(app) == ["ただ鍛える(30日)", "基礎を積む(60日)", "技を磨く(60日)",
                        "新たな技を学ぶ(90日)"], texts_of(app))
press(app, "ただ鍛える(30日)")
check("押せば実日数どおり進む", app.elapsed == [30], app.elapsed)
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ ワールド個別設定
print("[個別] 控えがある世界では一括設定を上書きし、消せば戻る（控えは同梱の tool.py が書く）")
module, ctx, app, choice_cls = setup()
world_file = os.path.join(ctx.state_dir, module.SETTINGS_DIRNAME,
                          app.world.name + ".json")
os.makedirs(os.path.dirname(world_file), exist_ok=True)
with io.open(world_file, "w", encoding="utf-8") as fh:
    fh.write('{"TRAINING_PRICE": 1200, "BASE_PERIOD": "1ヵ月", '
             '"SIMPLE_FACTOR": "6"}')
app.process_choice(choice_cls(app, "訓練"), "訓練する")
CLOCK.settle()
check("代金は控えの値", texts_of(app)[0] == "訓練を受ける(1200G)", texts_of(app))
gold_before = app.player.gold
press(app, "訓練を受ける(1200G)")
check("引き落としも控えの値", gold_before - app.player.gold == 1200, app.player.gold)
check("ベース期間も控えの値", texts_of(app)[0] == "ただ鍛える(1ヵ月)", texts_of(app))
press(app, "ただ鍛える(1ヵ月)")
check("型の違う倍率は一括設定のまま（6倍にはならず1倍の30日）",
      app.elapsed == [30], app.elapsed)
os.remove(world_file)
app.process_choice(choice_cls(app, "訓練"), "訓練する")
CLOCK.settle()
check("控えを消せば一括設定へ戻る", texts_of(app)[0] == START_TEXT, texts_of(app))
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 窓口
print("[窓口] ローダの durations に訓練の暦を置く（TECH.md §3.3.2）")
module, ctx, app, choice_cls = setup()
plan = durations.training(app)
check("素のままなら素の値（365日・3年）",
      (plan["days_per_year"], plan["course_years"]) == (365, 3), plan)
check("活動ごとの年数は素の値のまま",
      plan["activity_years"] == {"simple": 1, "fundamental": 2,
                                 "train_skill": 2, "learn_new_skill": 3}, plan)
check("置いたのはこの MOD", bool(plan["source"]), plan)
module, ctx, app, choice_cls = setup(
    configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"),
                         setattr(m, "COURSE_YEARS", 10),
                         setattr(m, "LEARN_NEW_SKILL_FACTOR", 4)))
plan = durations.training(app)
check("ベース期間が days_per_year、倍率が activity_years に入る",
      (plan["days_per_year"], plan["course_years"],
       plan["activity_years"]["learn_new_skill"]) == (30, 10, 4), plan)
check("1段の日数も窓口から引ける（4倍 × 30日）",
      durations.training_days(app, "learn_new_skill") == 120,
      durations.training_days(app, "learn_new_skill"))
check("エラーなし", not ctx.errors, ctx.errors)

# ================================================================ 英語
print("[英語] 既定の形のボタンと断りの一言は lang/en.json で引き、手で書いた形は書いたまま（TECH.md §5.17）")
from instantale_modloader import i18n  # noqa: E402

with i18n.override("en"):
    module, ctx, app, choice_cls = setup(
        configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
    press(app, START_TEXT)
    check("長さは英語（1 と 2 以上で語形を分ける）",
          texts_of(app) == ["ただ鍛える (1 month)", "基礎を積む (2 months)", "技を磨く (2 months)",
                            "新たな技を学ぶ (3 months)"], texts_of(app))
    # 日本語のプロンプトの長さは画面の言語に引かれない（プロンプトの言語で選ぶ。英語のプロンプトは下の節）。
    reworded = module.reprompt(PROMPT_SAMPLES[0], lang="ja")
    check("日本語のプロンプトの書き換えは原文の長さのまま（画面の言語に引かれない）",
          reworded is not None and "残り訓練期間: 3ヵ月" in reworded, reworded)
    module, ctx, app, choice_cls = setup(
        configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"), setattr(m, "PHASE_BUTTON", "{name}【{length}】")))
    press(app, START_TEXT)
    check("手で書いた形は長さも原文のまま", texts_of(app)[0] == "ただ鍛える【1ヵ月】", texts_of(app))
    module, ctx, app, choice_cls = setup(
        configure=lambda m: setattr(m, "TRAINING_PRICE", 5000), gold=1000)
    press(app, "訓練を受ける(5000G)")
    check("断りの一言も英語", "(Not enough for the 5000G training fee: you have 1000G)" in app.texts, app.texts)

    # 英語のゲームが組む段のボタン（ゲームの訳の表の字）。素の設定では書き換えない。
    ENGLISH_PHASES = {"simple": "Train only (1 year)", "fundamental": "Build basics (2 years)",
                      "train_skill": "Hone skills (2 years)", "learn_new_skill": "Learn new skills (3 years)"}
    plain_phase_buttons = phase_buttons

    def english_phase_buttons(remaining, log):
        entries = plain_phase_buttons(remaining, log)
        for entry in entries:
            if entry["spec"].cls_name == "TrainingPhaseManager":
                entry["text"] = ENGLISH_PHASES.get(entry["spec"].args[0], entry["text"])
        return entries

    phase_buttons = english_phase_buttons
    try:
        module, ctx, app, choice_cls = setup()
        press(app, START_TEXT)
        check("素の設定では英語のゲームの字のまま",
              texts_of(app) == list(ENGLISH_PHASES.values()), texts_of(app))
        module, ctx, app, choice_cls = setup(
            configure=lambda m: setattr(m, "BASE_PERIOD", "3ヵ月"))
        press(app, START_TEXT)
        check("期間を変えれば英語の字で長さが替わる",
              texts_of(app)[:2] == ["Train only (3 months)", "Build basics (6 months)"], texts_of(app))
    finally:
        phase_buttons = plain_phase_buttons

print("[英語] 英語のゲームの訓練のボタン（括弧の無い `Receive training for 300G`）は額の所だけ替える（i18n.game_patterns）")
import re as _re  # noqa: E402
import types as _types  # noqa: E402

BS = chr(92)
#: ゲームの訳の表の行（英語の置き換えは out/language_probe/pattern_dict.json と同じ文）。
EN_START_ROWS = [(_re.compile(r"訓練を受ける\((\d+)G\)"),
                  {"ja": "訓練を受ける(" + BS + "1G)", "en": "Receive training for " + BS + "1G"})]
languages = _types.ModuleType("scripts.languages")
languages.language = "en"
languages.translate_dict = {}
languages.pattern_dict = EN_START_ROWS
languages.tr = lambda text: EN_START_ROWS[0][0].sub(EN_START_ROWS[0][1]["en"], text, count=1)
sys.modules["scripts.languages"] = languages
plain_start_text = START_TEXT
START_TEXT = "Receive training for 300G"
try:
    module, ctx, app, choice_cls = setup(configure=lambda m: setattr(m, "TRAINING_PRICE", 500))
    check("額だけ替わる（括弧を足さない）", texts_of(app)[0] == "Receive training for 500G", texts_of(app))
    gold_before = app.player.gold
    press(app, "Receive training for 500G")
    check("代金は設定額", gold_before - app.player.gold == 500, app.player.gold)
    module, ctx, app, choice_cls = setup()
    check("素の代金なら英語のゲームの字のまま", texts_of(app)[0] == "Receive training for 300G", texts_of(app))
    module, ctx, app, choice_cls = setup(
        configure=lambda m: (setattr(m, "TRAINING_PRICE", 500), setattr(m, "START_BUTTON", "{name}【{price}G】")))
    check("手で書いた形はその形で（前と同じ埋め方）",
          texts_of(app)[0] == module.fmt("{name}【{price}G】", name="Receive training for 300G", price=500),
          texts_of(app))
    check("表の形に合わない字は None", module.translated_start_label("Train", 500) is None)
    check("エラーなし", not ctx.errors, ctx.errors)
finally:
    START_TEXT = plain_start_text
    sys.modules.pop("scripts.languages", None)
check("日本語のゲームでは表の訳の形を使わない（日本語のボタンは前の埋め方）",
      module.translated_start_label("訓練を受ける(300G)", 500) is None
      and module.translated_start_label("Receive training for 300G", 500) is None)

module, ctx, app, choice_cls = setup(
    configure=lambda m: setattr(m, "TRAINING_PRICE", 5000), gold=1000)
press(app, "訓練を受ける(5000G)")
check("日本語の断りは原文のまま", "（訓練の代金5000Gに足りない ― 手持ち1000G）" in app.texts, app.texts)

# ================================================================ 英語の本文とプロンプト
print("[英語] 英語のゲームの本文の1行（訳した後の文）とゲームの英語のプロンプトも実際の期間に")
#: ゲームの訳の表の行（英語は out/language_probe/translate_dict.json・pattern_dict.json と同じ文）。
EN_TEXTS = {
    "あと3年間。どうする？": "Three years remain. What will you do?",
    "一年間、ひたすら鍛錬した。": "You trained relentlessly for a year.",
    "二年を基礎能力の向上に費やした。": "You spent two years improving your basic abilities.",
    "二年間、技を磨くことに費やした。": "You spent two years honing your techniques.",
    "訓練を開始した。": "You began training.",
    "訓練を終えた。卒業だ...": "Your training is over. You've graduated...",
}
EN_LEFT_ROW = (_re.compile(r"残り(\d+)年間。何をする？"),
               {"ja": "残り" + BS + "1年間。何をする？",
                "en": "You have " + BS + "1 years remaining. What will you do?"})
#: 偽ゲームは段の後の1行を「どうする？」で書く（実物は「何をする？」）ので、偽の tr は両方を訳す。
EN_LEFT_FAKE = _re.compile(r"残り(\d+)年間。(?:何をする|どうする)？")


def english_tr(text):
    """偽の `tr`。表の文で始まる行はその所を訳す（偽ゲームは段の結果の後ろに続けて書くため）。"""
    for source, english in EN_TEXTS.items():
        if text.startswith(source):
            return english + text[len(source):]
    match = EN_LEFT_FAKE.match(text)
    if match is not None:
        return "You have {} years remaining. What will you do?".format(match.group(1)) + text[match.end():]
    return EN_START_ROWS[0][0].sub(EN_START_ROWS[0][1]["en"], text, count=1)


def english_setup(configure=None, **kwargs):
    """英語のゲーム。本文の1行は訳してから `add_text` に渡る（実機の英語の訓練の記録と同じ順）。"""
    result = setup(configure=configure, **kwargs)
    app_cls = type(result[2])
    hooked = app_cls.add_text
    app_cls.add_text = lambda self, context, _hooked=hooked: _hooked(self, english_tr(context))
    return result


def starts(app, head):
    return any(isinstance(text, str) and text.startswith(head) for text in app.texts)


languages = _types.ModuleType("scripts.languages")
languages.language = "en"
languages.translate_dict = dict((source, {"ja": source, "en": english}) for source, english in EN_TEXTS.items())
languages.pattern_dict = EN_START_ROWS + [EN_LEFT_ROW]
languages.tr = english_tr
sys.modules["scripts.languages"] = languages
plain_start_text, plain_phase_buttons = START_TEXT, phase_buttons
START_TEXT, phase_buttons = "Receive training for 300G", english_phase_buttons
try:
    print("  [本文] ベース1ヵ月")
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
    press(app, START_TEXT)
    check("開始の1行が期間で出る（単数と複数は lang/en.json の長さ）",
          "You have 3 months remaining. What will you do?" in app.texts, app.texts)
    check("ゲームの英語の1行は消える", "Three years remain. What will you do?" not in app.texts, app.texts)
    check("AI の描写は素のまま",
          "これからの三年間、私が責任を持ってあなたの研鑽をお手伝いいたしましょう。" in app.texts, app.texts)
    check("ボタンも英語の期間", texts_of(app)[0] == "Train only (1 month)", texts_of(app))
    press(app, "Train only (1 month)")
    check("1段の結果も期間で出る（1 は単数）", starts(app, "You trained relentlessly for 1 month."), app.texts)
    check("次の残りも期間で出る", "You have 2 months remaining. What will you do?" in app.texts, app.texts)
    press(app, "Build basics (2 months)")
    check("基礎を積む段の結果も直る", starts(app, "You spent 2 months improving your basic abilities."), app.texts)
    check("卒業の1行は素のまま", "Your training is over. You've graduated..." in app.texts, app.texts)
    check("書き換えがログに残る",
          "text: 'Three years remain. What will you do?' -> 'You have 3 months remaining." in read_log(),
          read_log()[-600:])
    check("エラーなし", not ctx.errors, ctx.errors)

    print("  [本文] ベース3ヵ月の技を磨く段")
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "BASE_PERIOD", "3ヵ月"))
    press(app, START_TEXT)
    press(app, "Hone skills (6 months)")
    check("技を磨く段の結果も直る", starts(app, "You spent 6 months honing your techniques."), app.texts)
    check("残り1は単数", "You have 3 months remaining. What will you do?" in app.texts, app.texts)

    print("  [本文] 倍率が素の比と違うときは幅で出す")
    module, ctx, app, choice_cls = english_setup(
        configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"), setattr(m, "SIMPLE_FACTOR", 6)))
    press(app, START_TEXT)
    check("最短と最長が出る", "You have 3 months to 18 months remaining. What will you do?" in app.texts, app.texts)

    print("  [本文] 開始の1行が素の回数のままでも、設定した回数で読み替える")
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "COURSE_YEARS", 6))
    app.stale_start_years = 3
    press(app, START_TEXT)
    check("素の長さのまま数だけ直る", "You have 6 years remaining. What will you do?" in app.texts, app.texts)
    check("読み替えたことがログに残る", "the start line still said 3 year(s)" in read_log(), read_log()[-400:])

    print("  [本文] 素の設定・切った設定・窓の外では触らない")
    module, ctx, app, choice_cls = english_setup()
    press(app, START_TEXT)
    press(app, "Train only (1 year)")
    check("素の設定ではゲームの英語のまま",
          "Three years remain. What will you do?" in app.texts
          and starts(app, "You trained relentlessly for a year.")
          and "You have 2 years remaining. What will you do?" in app.texts, app.texts)
    module, ctx, app, choice_cls = english_setup(
        configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"), setattr(m, "PERIOD_WORDING", False)))
    press(app, START_TEXT)
    check("切ればゲームの英語のまま", "Three years remain. What will you do?" in app.texts, app.texts)
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
    app.add_text("あと3年間。どうする？")
    check("窓の外は素通し", app.texts[-1] == "Three years remain. What will you do?", app.texts[-1])
    check("AI の英語の描写には当たらない",
          module.reword_translated("Three years of posts and rope have made you stand straighter.",
                                   "simple", phase=True) is None)
    check("段の結果は段の外では直さない",
          module.reword_translated("You trained relentlessly for a year.", "simple") is None)
    check("英語のボタンの年数も読む（種類が読めないときの予備）",
          (module.phase_years("Train only (1 year)"), module.phase_years("Learn new skills (3 years)"))
          == (1, 3))

    print("  [プロンプト] ゲームの英語のプロンプトの年数（英語の錨と英語の長さ）")
    EN_PROMPTS = (
        "[Training Facility Info]\n- Name: Ashen Hearth Training Hall\n- Remaining training period: 3 years\n",
        "This is a system where, in exchange for paying a fee and spending three years, "
        "they can gain experience, improve their basic stats, and learn skills.",
        "  - For requests to enter or enroll in a training facility: Explain, as casual_response, "
        "that it is a 3-year system to gain experience, improve basic abilities, and learn skills.",
        "  - For requests to enter the training facility or school: this is a three-year program "
        "for gaining experience, basic stats, and skills.",
    )
    EN_RECORD = ("[Training Log]\nYou trained relentlessly for a year.You gained 20 experience points."
                 "You spent two years improving your basic abilities.You spent two years honing your techniques."
                 "You spent three years mastering new techniques...")
    EN_KEEP = ("Three years of posts and rope have made you stand straighter.",
               "Life log: {'90 days ago': 'She spent three years in the archives.'}",
               "- Ties to this land: has lived here for a total of 2 years.")
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
    check("プロンプトの言語は英語", module.llm.prompt_language() == "en", module.llm.prompt_language())
    said = [module.reprompt(text) for text in EN_PROMPTS]
    check("残りの訓練期間が期間になる",
          said[0] == EN_PROMPTS[0].replace("period: 3 years", "period: 3 months"), said[0])
    check("システムの説明の three years も直る",
          said[1] is not None and "paying a fee and spending 3 months, they can" in said[1], said[1])
    check("会話の勧誘の説明も直る",
          said[2] is not None and "that it is a system lasting 3 months to gain experience" in said[2], said[2])
    check("卒業した後の断りの説明も直る",
          said[3] is not None and "this is a program lasting 3 months for gaining experience" in said[3], said[3])
    record = module.reprompt(EN_RECORD, "simple", phase=True)
    check("訓練の記録は段ごとの長さで直る（段の中だけ）",
          record == ("[Training Log]\nYou trained relentlessly for 1 month.You gained 20 experience points."
                     "You spent 2 months improving your basic abilities.You spent 2 months honing your techniques."
                     "You spent 3 months mastering new techniques..."), record)
    check("段の外では訓練の記録に触らない", module.reprompt(EN_RECORD) is None, module.reprompt(EN_RECORD))
    check("送信: 英語の送り口の頼みは英語の錨で直す（窓口の後の段）",
          send_prompt(module, ["System", EN_PROMPTS[0], EN_RECORD], EN_SEND)
          == ["System", said[0], EN_RECORD], send_prompt(module, ["System", EN_PROMPTS[0], EN_RECORD], EN_SEND))
    for text in EN_KEEP:
        check("過去の記録と AI の文は触らない: {}...".format(text[:20]),
              module.reprompt(text, "simple", phase=True) is None, module.reprompt(text, "simple", phase=True))
    check("残りの量は設定した回数で読み替える",
          module.reprompt("- Remaining training period: 3 years", budget=6)
          == "- Remaining training period: 6 months",
          module.reprompt("- Remaining training period: 3 years", budget=6))
    check("日本語の錨は英語のプロンプトに当てない", module.reprompt(PROMPT_SAMPLES[0]) is None,
          module.reprompt(PROMPT_SAMPLES[0]))
    check("言語を渡せば日本語のプロンプトは前のまま",
          module.reprompt(PROMPT_SAMPLES[0], lang="ja")
          == "【訓練所の情報】\n- 残り訓練期間: 3ヵ月\n- プロフィール: 剣の師範。",
          module.reprompt(PROMPT_SAMPLES[0], lang="ja"))
    module, ctx, app, choice_cls = english_setup(
        configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"), setattr(m, "SIMPLE_FACTOR", 6)))
    check("幅は to でつなぐ",
          module.reprompt(EN_PROMPTS[0]) == EN_PROMPTS[0].replace("period: 3 years", "period: 3 months to 18 months"),
          module.reprompt(EN_PROMPTS[0]))
    module, ctx, app, choice_cls = english_setup(configure=lambda m: setattr(m, "COURSE_YEARS", 6))
    check("ベース期間が素のままなら数だけ直る",
          module.reprompt(EN_PROMPTS[0], budget=6) == EN_PROMPTS[0].replace("3 years", "6 years"),
          module.reprompt(EN_PROMPTS[0], budget=6))
    module, ctx, app, choice_cls = english_setup()
    check("素の設定では触らない",
          all(module.reprompt(text) is None for text in EN_PROMPTS + (EN_RECORD,))
          and module.reprompt(EN_RECORD, "simple", phase=True) is None)
    module, ctx, app, choice_cls = english_setup(
        configure=lambda m: (setattr(m, "BASE_PERIOD", "1ヵ月"), setattr(m, "LLM_PERIOD_WORDING", False)))
    check("切れば何もしない", module.reprompt(EN_PROMPTS[0]) is None, module.reprompt(EN_PROMPTS[0]))
    check("エラーなし", not ctx.errors, ctx.errors)
finally:
    START_TEXT, phase_buttons = plain_start_text, plain_phase_buttons
    sys.modules.pop("scripts.languages", None)

print("[英語] 日本語のゲームでは英語の書き換えを使わない")
module, ctx, app, choice_cls = setup(configure=lambda m: setattr(m, "BASE_PERIOD", "1ヵ月"))
check("訳した文の書き換えは何もしない",
      all(module.reword_translated(text, "simple", phase=True) is None
          for text in ("Three years remain. What will you do?", "You trained relentlessly for a year.",
                       "You have 2 years remaining. What will you do?")))
check("プロンプトは日本語の錨だけ（英語のプロンプトには当てない）",
      module.reprompt("- Remaining training period: 3 years") is None
      and module.reprompt(PROMPT_SAMPLES[0]) == "【訓練所の情報】\n- 残り訓練期間: 3ヵ月\n- プロフィール: 剣の師範。")
press(app, START_TEXT)
check("日本語の本文は前のまま", "あと3ヵ月。どうする？" in app.texts, app.texts)

# ================================================================ まとめ
print()
if failures:
    print("FAILED: {}".format(failures))
    raise SystemExit(1)
print("all ok")
