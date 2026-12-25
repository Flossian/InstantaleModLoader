# -*- coding: utf-8 -*-
"""336_crime_overhaul の裁判（court.py）と脱獄の後始末（prison.py）を、偽の env に載せて流れで通す。

    python tools/tests/test_crime_court.py

  取引と無罪 … 司法取引を持ちかけて無罪放免になったら、締め出しは放免の日から数える
               （ボタンは窓口 `choices` の宣言型の口。介入は `offer`、無罪放免の判決の画面は `claim`）
  無罪の道   … 前の送りで開いた道は、閉じた送りで控えから外す。判決の後に裁判の画面へ戻ったら判決を読み直す
  英語の裁判 … 英語の送信関数の求刑と判決の頼みを英語の目印で見分け、足す文は英語にする
  脱獄       … 決行の戦闘の最中に注入し直してメモリの控えを失っても、戦闘の終わりに牢を出た後の始末をする
"""
import importlib
import os
import sys
import threading
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import choices, i18n, llm, ui  # noqa: E402

matches = sorted(name for name in os.listdir(MODS_DIR) if name.endswith("_crime_overhaul"))
if len(matches) != 1:
    raise SystemExit("cannot find exactly one *_crime_overhaul: {}".format(matches))
package = types.ModuleType("crime_overhaul_court_parts")
package.__path__ = [os.path.join(MODS_DIR, matches[0])]
sys.modules[package.__name__] = package
entry = importlib.import_module(package.__name__ + ".crime_overhaul")
court = importlib.import_module(package.__name__ + ".court")
prison = importlib.import_module(package.__name__ + ".prison")
trial = importlib.import_module(package.__name__ + ".trial")

failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name,
                              " ({})".format(detail) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 偽のゲーム
class Player:
    def __init__(self):
        self.name = "検査の主人公"
        self.records = {"0": {"lawfulness": -60, "achievements": []}}


class App:
    def __init__(self):
        self.player = Player()
        self.area = "0"
        self.day = 100
        self.gold = 10000
        self.buttons = []


APP = App()
ui.find_app = lambda *a, **k: APP
ui.saver = lambda ctx, write, tag: (lambda app, why=None: None)
ui.spec_cls_name = lambda entry: ((entry or {}).get("spec") or {}).get("cls_name")
ui.spec_args = lambda entry: ((entry or {}).get("spec") or {}).get("args")
ui.current_area = lambda app: getattr(app, "area", None)
ui.area_id_of = lambda area: str(area) if area is not None else None
ui.area_record = lambda player, area_id: player.records.get(str(area_id))
ui.lawfulness_of = lambda record: (record or {}).get("lawfulness")
ui.lawfulness_by_area = lambda player: {k: v.get("lawfulness") for k, v in player.records.items()}


def set_lawfulness(record, value):
    record["lawfulness"] = value
    return True


ui.set_lawfulness = set_lawfulness
ui.game_day = lambda app: app.day
ui.gold_of = lambda app: app.gold
ui.add_gold = lambda app, delta: setattr(app, "gold", app.gold + delta) or app.gold
ui.money = lambda value: str(value)
ui.rewrite_coins = lambda text: text
ui.battle_on_screen = lambda app: False
ui.world_areas = lambda app: {}
llm.watch_aliases = lambda ctx, targets, install, label=None: [install(t) for t in targets]


class Ctx(BaseCtx):
    _seq = 0

    def __init__(self):
        self.hooks = {}
        self.errors = []
        self.mod_dir = os.path.join(MODS_DIR, matches[0])
        self.mod_name = matches[0]
        # 世代は apply() ごとに違う（本物の `ctx.generation`）。ローダの窓口（`battles`）の包みは世代ごとに1枚なので、
        # 同じ値だと作り直した ctx に包みが渡らない。
        Ctx._seq += 1
        self.generation = "court-test-{}".format(Ctx._seq)

    def wrap(self, target, required=True, safe=False):
        def deco(fn):
            self.hooks.setdefault(target, []).append(fn)
            return fn
        return deco

    def log_exc(self, message):
        import traceback
        self.errors.append(message + "\n" + traceback.format_exc())

    def log(self, *_a, **_k):
        pass

    def on_ready(self, fn):
        pass


class Worlds:
    def __init__(self):
        self.lock = threading.RLock()
        self.data = {}

    def playthrough(self, app):
        return "検査の世界×" + app.player.name

    def load(self, key):
        return self.data.setdefault(key, {})

    def save(self, key):
        pass


class Screen:
    def __init__(self):
        self.said = []

    def button(self, text, mark=None):
        return {"text": text, "mark": mark, "spec": None}

    def mark_of(self, entry):
        return (entry or {}).get("mark")

    def prune_stale(self, buttons, heads):
        pass

    def say(self, app, text):
        self.said.append(text)

    def schedule(self, fn):
        fn()

    def make_spec(self, name, args):
        return {"cls_name": name, "args": list(args)}

    def apply_buttons(self, *_a, **_k):
        pass

    def when_idle(self, app, fn, **_k):
        fn()


def make_env():
    env = types.SimpleNamespace()
    env.ctx = Ctx()
    env.write = lambda line: env.lines.append(line)
    env.lines = []
    env.screen = Screen()
    env.worlds = Worlds()
    env.cfg = entry._Settings()
    env.refreshers, env.pressers = [], {}
    env.offers, env.claims, env.screens, env.labels = [], [], {}, []
    env.on_refresh = env.refreshers.append
    env.on_press = lambda head, fn: env.pressers.__setitem__(head, fn)
    env.on_offer = env.offers.append
    env.on_claim = env.claims.append
    env.on_screen = env.screens.__setitem__
    env.on_labels = env.labels.append
    env.screen_open = lambda app, name: False
    env.take_carry = lambda app: {}
    env.quest_reward = lambda difficulty: 100
    env.area_difficulty = lambda app: 10
    env.refresh_gold = lambda app: None
    env.area_label = lambda app, area_id: "検査の町"
    env.owner = matches[0]
    env.prison_event = lambda *a, **k: None
    env.atoned = []
    env.atone = lambda app, area_id, how: env.atoned.append((str(area_id), how))
    return env


def trial_screen(sought=None):
    sought = sought or {"sentencing_request": {"type": "imprisonment", "years": 5}}
    return [{"text": "わかりました", "spec": {"cls_name": trial.TRIAL_SPEC, "args": [sought, "窃盗", "店で盗んだ"]}},
            {"text": "濡れ衣だ", "spec": {"cls_name": trial.TRIAL_SPEC, "args": [sought, "窃盗", "店で盗んだ"]}}]


def verdict_screen(years):
    return [{"text": "はい", "spec": {"cls_name": trial.PRISON_SPEC, "args": [years, "窃盗", "店で盗んだ"]}}]


def judge(env, plea, manager=trial.JUDGE_MANAGER):
    """判事の頼みを送る（court の包みを通す）。`manager` は頼みの名前（窓口が頼みの名前で絞る）。"""
    sent = []
    hook = env.ctx.hooks[court.SEND_TARGET][-1]
    message = [{"role": "user", "content": "被告'検査の主人公'の釈明は'{}'です".format(plea)}]
    hook(lambda *a, **k: sent.append(a), manager, message)
    return sent[-1][1][0]["content"] if sent else ""


def refresh(env, buttons):
    """組み直し（窓口と同じ順）: 今の口の refresh → claim（あればそれだけ）→ offer。並んだボタンを返す。

    ボタンは `{"text", "choice"}`（宣言型の口のボタン）か、ゲームのボタンそのもの。
    """
    for fn in env.refreshers:
        fn(APP, buttons)
    view = choices.View(APP, buttons)
    for fn in env.claims:
        picked = fn(APP, view)
        if picked:
            return [{"text": c.text, "choice": c} for c in picked]
    shown = list(buttons)
    for fn in env.offers:
        for c in fn(APP, view) or ():
            shown.append({"text": c.text, "choice": c})
    return shown


def press(buttons, text):
    """並んだボタンのうち文言が `text` で始まる宣言型のボタンを押す。"""
    found = next(b for b in buttons if "choice" in b and b["text"].startswith(text))
    return found["choice"].on_press(APP)


# ================================================================ 取引と無罪
print("[取引と無罪] 司法取引を持ちかけて無罪放免になった")
env = make_env()
prison.install(env)                     # apply と同じく prison が先（締め出しを始める口 `env.start_ban` を置く）
court.install(env)
key = env.worlds.playthrough(APP)
env.worlds.load(key)["underworld_done"] = 1          # 裏の仕事を片付けたことがある（取引を持ちかけられる）
game = trial_screen()
buttons = refresh(env, game)
check("裁判の画面に司法取引のボタン", any(b["text"] == trial.PLEA_LABEL and "choice" in b for b in buttons),
      [b.get("text") for b in buttons])
check("介入のボタンはゲームの一覧に足さない（窓口が組む）", len(game) == 2, [b.get("text") for b in game])
press(buttons, trial.PLEA_LABEL)
check("取引の締め出しは牢を出てから数える控え", env.worlds.load(key).get("underworld_ban_after") is not None)
check("使った介入は組み直すと出ない", trial.PLEA_LABEL not in [b["text"] for b in refresh(env, trial_screen())])
content = judge(env, "その夜は宿で寝ていて、店の主人も私を見ていないと証言している")
check("書いた釈明で無罪の道が開く", trial.NOTE_ACQUIT in content)
game = verdict_screen(0)
buttons = refresh(env, game)
check("0年の判決は無罪放免の1つだけにする（claim）", [b.get("text") for b in buttons] == [trial.ACQUIT_LABEL])
check("ゲームの判決のボタンは書き換えない（セーブには判決のボタンが残る）",
      [b.get("text") for b in game] == ["はい"], game)
check("組み直しても無罪放免の1つだけ", [b.get("text") for b in refresh(env, verdict_screen(0))]
      == [trial.ACQUIT_LABEL])
APP.day = 120
press(buttons, trial.ACQUIT_LABEL)
bucket = env.worlds.load(key)
check("放免の日から締め出しを数え、控えは残さない",
      bucket.get("underworld_ban") == 120 + int(env.cfg.TRIAL_PLEA_BAN_DAYS)
      and "underworld_ban_after" not in bucket, bucket)
check("その土地の手配度は平常へ", APP.player.records["0"]["lawfulness"] == trial.NORMAL_LAWFULNESS)

# ================================================================ 無罪の道
print("[無罪の道] 開いた道は、閉じた送りで外す")
APP.player.name = "二人目"
env = make_env()
court.install(env)
key = env.worlds.playthrough(APP)
refresh(env, trial_screen())
judge(env, "その夜は宿で寝ていて、店の主人も私を見ていないと証言している")
check("長い釈明で開く", env.worlds.load(key)["court"]["acquit"] == "open")
judge(env, "濡れ衣だ")
check("落ちる前の送りで開いた道は、短い釈明の送りでは残さない", env.worlds.load(key)["court"]["acquit"] is None,
      env.worlds.load(key)["court"])
buttons = refresh(env, verdict_screen(0))
check("閉じた後の0年は無罪放免へ差し替えない", trial.ACQUIT_LABEL not in [b.get("text") for b in buttons],
      [b.get("text") for b in buttons])

print("[無罪の道] 判決の後に、同じ裁判の画面のセーブを読んだ")
APP.player.name = "三人目"
env = make_env()
court.install(env)
key = env.worlds.playthrough(APP)
refresh(env, trial_screen())
judge(env, "その夜は宿で寝ていて、店の主人も私を見ていないと証言している")
refresh(env, verdict_screen(0))
check("1回目は無罪放免", env.worlds.load(key)["court"]["applied"] is True)
refresh(env, trial_screen())
check("同じ裁判の画面に戻ったら、判決をまだ読んでいない形に戻す",
      env.worlds.load(key)["court"]["applied"] is False and env.worlds.load(key)["court"]["acquit"] is None)
judge(env, "その夜は宿で寝ていて、店の主人も私を見ていないと証言している")
buttons = refresh(env, verdict_screen(0))
check("判事がまた0年を返せば、もう一度無罪放免にする", [b.get("text") for b in buttons] == [trial.ACQUIT_LABEL],
      [b.get("text") for b in buttons])
check("例外が無い（裁判）", not env.ctx.errors, env.ctx.errors)

print("[無罪の道] 日本語の判事の頼みに ' と \" が両方入っても見分ける")
APP.player.name = "三人目の二"
env = make_env()
court.install(env)
key = env.worlds.playthrough(APP)
refresh(env, trial_screen())
content = judge(env, "その夜は\"宿\"で寝ていて、店の主人も私を見ていないと証言している")
check("本文で探すので、表記の \\' に替わっても判事の頼みと分かる",
      trial.NOTE_ACQUIT in content and "【情状】" in content, content)

# ================================================================ 英語の裁判
print("[英語の裁判] 英語のプロンプトの目印で求刑と判決の頼みを見分ける")
APP.player.name = "Test Hero"
APP.player.records["0"]["lawfulness"] = -60
env = make_env()
court.install(env)
key = env.worlds.playthrough(APP)
env.worlds.load(key)["underworld_done"] = 1
EN_TARGET = llm.language_target(court.SEND_TARGET, "en")
check("英語の送信関数にも包みが立つ", EN_TARGET in env.ctx.hooks, sorted(env.ctx.hooks))
# 英語の世界（ゲームの訳の表を偽のモジュールで置く。裁判の画面のボタンの字は実機の英語の表の訳）
EN_TEXTS = {"わかりました": {"ja": "わかりました", "en": "All right."},
            "濡れ衣だ": {"ja": "濡れ衣だ", "en": "It's a false accusation."}}
saved_languages = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = types.SimpleNamespace(
    language="en", tr=lambda text: (EN_TEXTS.get(text) or {}).get("en") or text,
    translate_dict=EN_TEXTS, pattern_dict=[])
i18n.reset()
saved_life_log = court.life_log_text
court.life_log_text = lambda app, character: "Arrived by carriage; took two quests."


def send_en(system, user, manager=trial.JUDGE_MANAGER):
    """英語の送信関数で頼みを送り、送られた本文（user）を返す。`manager` は頼みの名前。"""
    sent = []
    hook = env.ctx.hooks[EN_TARGET][-1]
    message = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    hook(lambda *a, **k: sent.append(a), manager, message)
    return sent[-1][1][1]["content"] if sent else ""


# 求刑の指示の行はゲームの英語のプロンプトの1行の実物（目印の英語の形はローダの地図から引く）
EN_PROSECUTOR = ("You are the game master of a TRPG.【Instructions】\n"
                 "The player character 'Test Hero' has been arrested and is now on trial.\n"
                 "Using the information below, judge the crime harshly and decide the content of the prosecutor's "
                 "sentencing request. The line of dialogue must be in a frank, straightforward tone, no more than "
                 "about 12 words, and must include a specific sentencing request (e.g., 'Given the extreme "
                 "viciousness of this crime, I seek 20 years in prison!').")
EN_JUDGE = ("You are the game master of a TRPG.【Instructions】\n"
            "The player character 'Test Hero' has been arrested and is now on trial.\n"
            "Using the information below, judge the crime harshly and decide both the judge's line and the final "
            "sentence.")
EN_FACTS = ("【Criminal act】\n- Name: Theft\n- Details: You stole from a shop.\n\n"
            "【Information about Test Hero】\n- Profile: A wandering sell-sword.\n"
            "- Overview of life log: <scripts.characters.Character object at 0x000001ABCDEF0123>\n\n"
            "【Area information】\n- Area name: Testford")


def en_judge_user(plea):
    return ("The prosecutor's sentencing request is '{'prosecutor_statement': \"Test Hero robbed Testford's "
            "market; the law must answer.\", 'sentencing_request': {'type': 'imprisonment', 'years': 5}}'.\n"
            "'Test Hero's explanation is '" + plea + "'.\n" + EN_FACTS)


refresh(env, trial_screen())
check("ほかの頼みの名前なら、求刑の形でも触らない（窓口が頼みの名前で絞る）",
      send_en(EN_PROSECUTOR, EN_FACTS, manager="x") == EN_FACTS)
user = send_en(EN_PROSECUTOR, EN_FACTS, manager=trial.PROSECUTOR_MANAGER)
check("英語の求刑の頼み: 人生の記録を直す", "- Overview of life log: Arrived by carriage" in user
      and "Character object" not in user, user)
check("英語の求刑の頼み: 情状は英語", "【Circumstances】\n- Wanted severity: " in user and "【情状】" not in user, user)
check("英語の求刑の頼みを直したと記録する",
      "court: fixed the life log in the prosecutor's request" in env.lines, env.lines)
buttons = refresh(env, trial_screen())
lawyer_text = trial.t(trial.LAWYER_LABEL, cost="100")      # 依頼の報酬 100 × 100%
check("裁判の画面に介入のボタン（英語の世界でも spec で見分ける。字は英語）",
      lawyer_text != trial.LAWYER_LABEL.format(cost="100")
      and any(b["text"] == lawyer_text and "choice" in b for b in buttons), [b.get("text") for b in buttons])
press(buttons, lawyer_text)
message = [{"role": "user", "content": en_judge_user("All right.")}]
check("この形は str(message) では目印が外れる（' が \\' に替わる）", trial.judge_mark("en") not in str(message))
user = send_en(EN_JUDGE, en_judge_user("All right."))
check("英語の判事の頼み: 弁護人の一文は英語", "【Defense counsel】" in user and "【弁護人】" not in user, user)
check("英語の判事の頼み: 素のボタンの訳の文言では無罪の道を開かない",
      "court: acquittal closed (no written plea)" in env.lines and "【Acquittal】" not in user, env.lines)
check("英語の判事の頼みを直したと記録する", "court: fixed the life log in the judge's request" in env.lines)
user = send_en(EN_JUDGE, en_judge_user("I was at the inn all night, and the innkeeper will swear to it."))
check("英語の判事の頼み: 書いた釈明で無罪の道が開き、一文は英語",
      "【Acquittal】" in user and trial.NOTE_ACQUIT not in user
      and env.worlds.load(key)["court"]["acquit"] == "open", user)
user = send_en(EN_JUDGE, en_judge_user("I am innocent."))
check("英語の判事の頼み: 短い釈明（英語の字数の下限より短い）では開かない",
      "court: acquittal closed (plea shorter than {})".format(int(env.cfg.TRIAL_ACQUITTAL_MIN_CHARS) * 3)
      in env.lines and env.worlds.load(key)["court"]["acquit"] is None, env.lines[-3:])
check("英語の送信関数でも日本語の頼みの形は触らない（目印はその言語のもの）",
      send_en("判決を下してください", "被告'Test Hero'の釈明は'無実だ'です") == "被告'Test Hero'の釈明は'無実だ'です")
court.life_log_text = saved_life_log
if saved_languages is None:
    sys.modules.pop("scripts.languages", None)
else:
    sys.modules["scripts.languages"] = saved_languages
i18n.reset()
check("例外が無い（英語の裁判）", not env.ctx.errors, env.ctx.errors)

# ================================================================ 脱獄
print("[脱獄] 決行の戦闘の最中に注入し直してメモリの控えを失った")
APP.player.name = "四人目"
APP.player.records["0"]["lawfulness"] = -60
env = make_env()
prison.install(env)
key = env.worlds.playthrough(APP)
bucket = env.worlds.load(key)
bucket["jail_break"] = {"area": "0", "prep": 2}         # 決行の控え（戦闘が始まった後に立つ）
bucket["underworld_ban_after"] = 30
APP.day = 200
end_hook = env.ctx.hooks["__main__:BattleEndManager.end_phase"][-1]
end_hook(lambda self, *a: None, types.SimpleNamespace(app=APP, end_type="escape"))
bucket = env.worlds.load(key)
check("決行の控えから牢を出た後の始末をする（控えを消す）", "jail_break" not in bucket, bucket)
check("締め出しを数え始める", bucket.get("underworld_ban") == 230 and "underworld_ban_after" not in bucket, bucket)
check("その土地の手配度を下げる", APP.player.records["0"]["lawfulness"] == -60 - int(env.cfg.JAILBREAK_LOSS),
      APP.player.records["0"])
check("脱獄の知らせを出す", any(line == prison.jailbreak.ESCAPED_TEXT for line in env.screen.said),
      env.screen.said)
said = list(env.screen.said)
end_hook(lambda self, *a: None, types.SimpleNamespace(app=APP, end_type="win"))
check("控えの無い戦闘の終わりでは何もしない", env.screen.said == said)
check("例外が無い（脱獄）", not env.ctx.errors, env.ctx.errors)

print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
