# -*- coding: utf-8 -*-
"""353_unarmed_combat をゲーム抜きで通す。

    python tools/tests/test_unarmed_combat.py

  規則     … 素手の値（攻撃力・★・籠手、魔法は魔力）、★の段、籠手の選び方、物理か魔法か、能力欄の書き換え、審判への一言
  素点     … 1手の中で素手の主人公の武器の攻撃力 1 だけを差し替える。武器を持つ・1手の外・1 でない値は触らない
  魔法     … 魔力の手は魔力だけ。熟練に数えない
  籠手     … 装備欄の MOD が無いとき、本体の防具の枠の籠手を数える
  熟練     … 素手の物理の手ごとに1回。★が上がった手の後に1行。記録は世界と主人公の組ごと。本体が投げた手は数えない
  能力欄   … 素手なら Atk の括弧の 0 を素手の値に。武器を持てば触らない
  人物欄   … 素手の主人公の人物欄にだけ、スキルの箱の1行と説明の1件（窓口 sheet_text）。★5 は回数を出さない
  審判     … 主人公の手番の送信にだけ一言を足す。戦闘の外と設定オフでは足さない
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "unarmed_combat"))
STATE_DIR = os.path.join(OUT_DIR, "state")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import battles, combat, gates, llm, sheet_text, status_text, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix) and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot find one *{} in {}: {}".format(suffix, MODS_DIR, matches))
    folder = os.path.join(MODS_DIR, matches[0])
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    return folder, os.path.join(folder, entry)


def load(name, folder, path):
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


folder, entry_path = find_mod("_unarmed_combat")
pkg = types.ModuleType("mod353")
pkg.__path__ = [folder]
sys.modules["mod353"] = pkg
rules = load("mod353.rules", folder, os.path.join(folder, "rules.py"))
mod = load("mod353.unarmed_combat", folder, entry_path)

# ---------------------------------------------------------------- 規則
print("規則")
check("レベル係数は (Lv+5)/5", rules.level_factor(60) == 13.0 and rules.level_factor(None) == 1.0)
check("★0・籠手なしは攻撃力そのまま", rules.unarmed_value(420, 70, 0) == 420.0)
check("★ひとつは筋力 2 × レベル係数", rules.unarmed_value(208, 60, 5) == 208 + 5 * 2 * 13)
check("籠手は防御力 × 割合", rules.unarmed_value(208, 60, 0, 255, 50) == 208 + 127.5)
check("魔法は魔力だけ（★も籠手も足さない）", rules.unarmed_value(300, 60, 5, 255, 50, physical=False) == 300.0)
check("読めない能力・0 以下は None",
      rules.unarmed_value(None, 60, 0) is None and rules.unarmed_value(0, 60, 0) is None)
check("★の段は 20・60・120・200・300",
      [rules.stars_of(n) for n in (0, 19, 20, 59, 60, 120, 199, 200, 300, 999)] == [0, 0, 1, 1, 2, 3, 3, 4, 5, 5])
check("次の★までの回数", rules.to_next(0) == 20 and rules.to_next(65) == 55 and rules.to_next(300) is None)
check("次の★の段", rules.next_step(0) == 20 and rules.next_step(20) == 60 and rules.next_step(299) == 300
      and rules.next_step(300) is None)
check("★と籠手の上乗せ", abs(rules.star_bonus(77, 1) - 32.8) < 1e-9 and rules.gauntlet_bonus(300, 50) == 150.0
      and rules.shown(658.8) == 659)
check("記録の回数は読めなければ 0", rules.skill_count({"count": "x"}) == 0 and rules.skill_count(None) == 0)


class Item(object):
    def __init__(self, name, item_type, attributes):
        self.name, self.item_type, self.attributes = name, item_type, attributes


SWORD = Item("鉄の剣", "weapon", {"攻撃力": 255, "item_detail": "long_weapon"})
GLOVES = Item("革の籠手", "wearable", {"防御力": 120, "item_detail": "gauntlets"})
IRON_GLOVES = Item("鉄の籠手", "wearable", {"防御力": 255, "item_detail": "gauntlets"})
MAIL = Item("鎖帷子", "wearable", {"防御力": 300, "item_detail": "body_armor"})
check("籠手はいちばん防御力の高い1つ", rules.gauntlet_of([GLOVES, MAIL, IRON_GLOVES]) == (IRON_GLOVES, 255.0))
check("籠手が無ければ (None, 0)", rules.gauntlet_of([MAIL, SWORD]) == (None, 0.0))
EN_GLOVES = Item("Hide Gloves", "wearable", {"item_detail": "gauntlets", "Defense": 90, "Sell Price": 40})
check("英語の世界の籠手は Defense から読む", rules.gauntlet_of([MAIL, EN_GLOVES]) == (EN_GLOVES, 90.0)
      and rules.stat_of(EN_GLOVES, rules.DEFENSE) == 90.0)
check("物理か魔法か", rules.kind_of_power(420, 420, 300) == "physical"
      and rules.kind_of_power(300.0, 420, 300) == "magical"
      and rules.kind_of_power(999, 420, 300) == "unknown"
      and rules.kind_of_power(300, 300, 300) == "physical")
check("能力欄は Atk の (+0) だけ書き換える",
      rules.restate_attack("HP:10/10\nAtk:420(+0)\nDef:30(+0)", 480.4) == "HP:10/10\nAtk:420(+480)\nDef:30(+0)")
check("能力欄の (+255) は触らない", rules.restate_attack("Atk:420(+255)", 480) == "Atk:420(+255)")
check("審判への一言は目印のある送信の末尾へ1度だけ",
      rules.add_note(["sys", "今、プレイヤーであるエリスは攻撃した"], "今、プレイヤーであるエリスは", "【素手】")
      == ["sys", "今、プレイヤーであるエリスは攻撃した\n\n【素手】"]
      and rules.add_note(["今、プレイヤーであるエリスは\n\n【素手】"], "今、プレイヤーであるエリスは", "【素手】") is None
      and rules.add_note(["別の送信"], "今、プレイヤーであるエリスは", "【素手】") is None)


# ---------------------------------------------------------------- フック
class FakeCtx(object):
    _mod = "353_unarmed_combat"
    mod_name = _mod

    def __init__(self):
        self.hooks = {}
        self.errors = []
        self.logs = []
        self.out_dir = OUT_DIR
        self.state_dir = STATE_DIR

    def out_path(self, *parts):
        path = os.path.join(OUT_DIR, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def state_path(self, *parts):
        path = os.path.join(STATE_DIR, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    read_json = ml.ModContext.read_json
    write_json = ml.ModContext.write_json

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def superseded(self):
        return False

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


#: 英語の審判に足す籠手つきの1行（lang/en.json の文。前は MOD の言語ごとの表 NOTES に在った）。
EN_NOTE_GAUNTLET = ("【Unarmed】{name} has no weapon and is fighting bare-handed while wearing {gauntlet} "
                    "(unarmed mastery ★{stars}/5). "
                    "Turn any weapon attack into punches and kicks, and narrate magic and other actions as the input describes.")


def log_text():
    path = os.path.join(OUT_DIR, mod.LOG_BASENAME)
    if not os.path.exists(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def fresh():
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR)
    gates.reset_all()
    llm.reset_requests()
    status_text.reset()
    sheet_text.reset()
    combat.forget("333_equipment_slots")
    mod._store()["worlds"] = None
    ctx = FakeCtx()
    mod.apply(ctx)
    return ctx


def hero(equipments=None, level=60, attack=208, magic=150):
    return types.SimpleNamespace(name="エリス", experience_level=level, attack_power=attack, magic_power=magic,
                                 equipments=dict(equipments or {}), inventory={})


def app_with(player, in_battle=1):
    said = []
    app = types.SimpleNamespace(player=player, world=types.SimpleNamespace(name="試験の世界"),
                                world_dict=None, save_data_dict=None, in_battle=in_battle,
                                add_text=said.append)
    return app, said


BASE = "scripts.functions:get_base_damage_value"
TURN = battles.TARGETS[battles.ACTION]


def base_value(c, w):
    return 2 * (c * w) ** 0.5


def strike(ctx, app, power, weapon=1, raise_in_turn=False):
    """1手を流し、その中で素点を1回計算する。素点の戻りを返す。"""
    got = {}

    def game_turn(self, *args, **kwargs):
        got["base"] = ctx.hooks[BASE](base_value, power, weapon)
        if raise_in_turn:
            raise RuntimeError("the game's turn failed")

    try:
        ctx.hooks[TURN](game_turn, types.SimpleNamespace(app=app), "エリス", "味方陣営", {})
    except RuntimeError:
        pass
    return got.get("base")


saved_find_app = ui.find_app
try:
    print("素点")
    ctx = fresh()
    player = hero()
    app, said = app_with(player)
    ui.find_app = lambda: app
    check("素手の物理は 2 × 攻撃力（★0・籠手なし）", abs(strike(ctx, app, 208) - 2 * 208) < 1e-9)
    check("1手の外は触らない", ctx.hooks[BASE](base_value, 208, 1) == base_value(208, 1))
    player.equipments["weapon"] = SWORD
    check("武器を持てば触らない", abs(strike(ctx, app, 208, 255) - base_value(208, 255)) < 1e-9)
    check("武器の枠が 1 で渡っても、武器を持っていれば触らない", abs(strike(ctx, app, 208, 1) - base_value(208, 1)) < 1e-9)
    player.equipments.pop("weapon")
    check("1 でない武器の攻撃力は触らない", abs(strike(ctx, app, 208, 40) - base_value(208, 40)) < 1e-9)
    check("記録に素手の行", "bare hand: physical 208 x 1 -> 208 (stars 0)" in log_text(), log_text())
    check("何も握り潰していない", not ctx.errors, ctx.errors)

    print("魔法")
    ctx = fresh()
    player = hero(equipments={"wearable": IRON_GLOVES})
    app, said = app_with(player)
    ui.find_app = lambda: app
    check("魔力の手は魔力だけ", abs(strike(ctx, app, 150) - 2 * 150) < 1e-9)
    check("魔法は熟練に数えない", "blow:" not in log_text(), log_text())

    print("籠手")
    check("本体の防具の枠の籠手を 50% 足す",
          abs(strike(ctx, app, 208) - base_value(208, 208 + 255 * 0.5)) < 1e-9, log_text())
    check("記録に籠手", "gauntlet 255 at 50%" in log_text(), log_text())
    player.equipments["wearable"] = MAIL
    check("籠手でない防具は足さない", abs(strike(ctx, app, 208) - 2 * 208) < 1e-9)
    mod.GAUNTLET_PERCENT = 0
    player.equipments["wearable"] = IRON_GLOVES
    check("割合 0 なら籠手は効かない", abs(strike(ctx, app, 208) - 2 * 208) < 1e-9)
    mod.GAUNTLET_PERCENT = 50

    print("熟練")
    ctx = fresh()
    player = hero()
    app, said = app_with(player)
    ui.find_app = lambda: app
    for _ in range(19):
        strike(ctx, app, 208)
    check("19回では★0のまま、何も言わない", said == [] and "count 19 stars 0 -> 0" in log_text(), log_text()[-300:])
    strike(ctx, app, 208)
    check("20回目で★1、手の後に1行", said == ["格闘の熟練が★1になった。"], said)
    check("★1 で素手の値が筋力 2 つ分上がる", abs(strike(ctx, app, 208) - base_value(208, 208 + 2 * 13)) < 1e-9)
    path = os.path.join(STATE_DIR, mod.STATE_DIRNAME)
    files = os.listdir(path) if os.path.isdir(path) else []
    check("記録は世界と主人公の組のファイル", len(files) == 1 and "エリス" in files[0] and "試験の世界" in files[0], files)
    with io.open(os.path.join(path, files[0]), encoding="utf-8") as fh:
        check("記録の回数", json.load(fh) == {"count": 21}, files)
    before = log_text().count("blow:")
    strike(ctx, app, 208, raise_in_turn=True)
    check("本体が投げた手は数えない", log_text().count("blow:") == before)
    def two_targets(self, *args, **kwargs):
        ctx.hooks[BASE](base_value, 208, 1)
        ctx.hooks[BASE](base_value, 208, 1)

    ctx.hooks[TURN](two_targets, types.SimpleNamespace(app=app), "エリス", "味方陣営", {})
    with io.open(os.path.join(path, files[0]), encoding="utf-8") as fh:
        check("2つの相手を殴った手は1回", json.load(fh) == {"count": 22})
    other, _said = app_with(hero(), in_battle=1)
    other.player.name = "ミナ"
    ui.find_app = lambda: other
    check("別の主人公は★0から", abs(strike(ctx, other, 208) - 2 * 208) < 1e-9)
    check("何も握り潰していない", not ctx.errors, ctx.errors)

    print("能力欄")
    ctx = fresh()
    player = hero(equipments={"wearable": IRON_GLOVES})
    app, said = app_with(player)
    ui.find_app = lambda: app
    text = "HP:300/300\nAtk:208(+0)\nDef:30(+255)"
    check("素手なら Atk の 0 を素手の値に", status_text.restate(text, app) == "HP:300/300\nAtk:208(+336)\nDef:30(+255)",
          status_text.restate(text, app))
    player.equipments["weapon"] = SWORD
    check("武器を持てば触らない", status_text.restate("Atk:208(+255)", app) == "Atk:208(+255)")
    check("何も握り潰していない", not ctx.errors, ctx.errors)

    print("人物欄")
    ctx = fresh()
    player = hero(equipments={"wearable": IRON_GLOVES})
    app, said = app_with(player)
    ui.find_app = lambda: app
    check("窓口 sheet_text のスキルの箱に登録する", sheet_text.owners() == [mod.OWNER], sheet_text.owners())
    rows = sheet_text.entries(app, player)
    check("素手・★0 は「★0(回数/次の段)」", [r["line"] for r in rows] == ["格闘 ★0(0/20)"], rows)
    check("★0 の説明は籠手と次の★まで（★の上乗せは出さない）",
          rows and rows[0]["detail"]["effects"] == [{"text": "鉄の籠手: 素手の攻撃 +128"},
                                                    {"text": "次の★まで素手で 20 回"}], rows)
    for _ in range(21):
        strike(ctx, app, 208)
    rows = sheet_text.entries(app, player)
    check("★1・21回は「★1(21/60)」", [r["line"] for r in rows] == ["格闘 ★1(21/60)"], rows)
    check("説明は名前・★の上乗せ・籠手・次の★まで・説明の文",
          rows and rows[0]["detail"] == {"name": "格闘の熟練 ★1",
                                         "effects": [{"text": "素手の攻撃 +26"}, {"text": "鉄の籠手: 素手の攻撃 +128"},
                                                     {"text": "次の★まで素手で 39 回"}],
                                         "text": mod.SHEET_TEXT}, rows)
    mod.GAUNTLET_PERCENT = 0
    rows = sheet_text.entries(app, player)
    check("籠手の割合 0 なら籠手の行を出さない",
          rows and [e["text"] for e in rows[0]["detail"]["effects"]] == ["素手の攻撃 +26", "次の★まで素手で 39 回"],
          rows)
    mod.GAUNTLET_PERCENT = 50
    from instantale_modloader import state as loader_state
    record = mod._store()["worlds"].load(loader_state.playthrough_key(app))
    record["count"] = 300
    rows = sheet_text.entries(app, player)
    check("★5 は回数を出さず、次の★までも出さない",
          [r["line"] for r in rows] == ["格闘 ★5"]
          and [e["text"] for e in rows[0]["detail"]["effects"]] == ["素手の攻撃 +130", "鉄の籠手: 素手の攻撃 +128"],
          rows)
    from instantale_modloader import i18n
    record["count"] = 21
    with i18n.override("en"):
        rows = sheet_text.entries(app, player)
        check("英語: スキルの箱の1行と説明",
              [r["line"] for r in rows] == ["Unarmed ★1(21/60)"]
              and rows[0]["detail"]["name"] == "Unarmed mastery ★1"
              and [e["text"] for e in rows[0]["detail"]["effects"]]
              == ["Unarmed attack +26", "鉄の籠手: Unarmed attack +128", "Unarmed hits to next ★: 39"]
              and rows[0]["detail"]["text"].startswith("Rises with each unarmed attack"), rows)
        check("英語: 審判へ送る一言は原文のまま", mod.NOTE.startswith("【素手】"))
    record["count"] = 300
    check("ほかの人物の人物欄には出さない", sheet_text.entries(app, hero()) == [])
    player.equipments["weapon"] = SWORD
    check("武器を持てば出さない", sheet_text.entries(app, player) == [])
    check("何も握り潰していない", not ctx.errors, ctx.errors)

    print("審判")
    ctx = fresh()
    player = hero(equipments={"wearable": IRON_GLOVES})
    app, said = app_with(player)
    ui.find_app = lambda: app
    # 審判への一言は窓口 `prompts` の後の段（TECH.md §5.18）。送信はローダの窓口の送り口の中身（`llm.send_through`）に
    # 偽の送信関数で通す。言語はその送り口のモジュールで決まる（英語は `scripts.llm.english`）。
    check("審判への一言は窓口の後の段（wrap_outgoing ではない）",
          mod.OWNER + "@prompts:late:*" in llm.request_owners() and llm.CHAT_TARGET not in ctx.hooks,
          (llm.request_owners(), sorted(ctx.hooks)))

    def send(content, target="scripts.llm.llm_manager_battle:send_request"):
        return llm.send_through(target, False, lambda manager_name, message, structure=None: message,
                                ("referee_player_attack_new_new", [{"role": "user", "content": content}], None),
                                {})[-1]["content"]

    def send_en(content):
        return send(content, "scripts.llm.english.llm_manager_battle:send_request")

    sent = send("今、プレイヤーであるエリスは剣を振るった")
    check("主人公の手番に一言を足す", sent.endswith(mod.NOTE_GAUNTLET.format(name="エリス", gauntlet="鉄の籠手", stars=0)),
          sent)
    check("日本語: 足した結果は前と同じ字（空行1つで続ける）",
          sent == "今、プレイヤーであるエリスは剣を振るった\n\n"
          + mod.NOTE_GAUNTLET.format(name="エリス", gauntlet="鉄の籠手", stars=0), sent)
    check("ほかの送信は触らない", send("別の頼み") == "別の頼み")
    req = types.SimpleNamespace(manager_name="referee_npc", lang="ja",
                                message=[{"role": "system", "content": "今、プレイヤーであるエリスは"},
                                         {"role": "user", "content": "本文\n"}, {"role": "user", "content": ""}])
    prompt = ml.prompts.Prompt(req, mod.OWNER)
    check("末尾の本文は空でない本文の最後（前の版の wrap_outgoing と同じ。末尾の改行は削らない）",
          rules.add_prompt_note(prompt, "今、プレイヤーであるエリスは", "一言")
          and [turn["content"] for turn in prompt.messages] == ["今、プレイヤーであるエリスは", "本文\n\n\n一言", ""]
          and not rules.add_prompt_note(prompt, "今、プレイヤーであるエリスは", "一言"),
          prompt.messages)
    with i18n.override("en"):
        en_turn = "Right now, the player エリス has used the skill 'Normal Attack'.Referring to the combat log"
        sent = send_en(en_turn)
        check("英語: 英語の審判の主人公の手番に英語の一言を足す",
              sent == en_turn + "\n\n" + EN_NOTE_GAUNTLET.format(name="エリス", gauntlet="鉄の籠手", stars=0), sent)
        check("英語: 一言は英語の文で、日本語の見出しを入れない",
              "【Unarmed】エリス has no weapon" in sent and "【素手】" not in sent, sent)
        check("英語: 会話の始まりの文（Right now, the player character）には足さない",
              send_en("Right now, the player character 'エリス' has chosen 'Talk'")
              == "Right now, the player character 'エリス' has chosen 'Talk'")
    check("日本語: 目印と一言は原文のまま",
          mod.t(mod.NOTE, _lang="ja") == mod.NOTE and mod.t(mod.NOTE_GAUNTLET, _lang="ja") == mod.NOTE_GAUNTLET
          and mod.PLAYER_TURN_MARKERS["ja"] == mod.PLAYER_TURN_MARKER == "今、プレイヤーである{}は")
    app.in_battle = 0
    check("戦闘の外は足さない", send("今、プレイヤーであるエリスは") == "今、プレイヤーであるエリスは")
    app.in_battle = 1
    mod.REFEREE_NOTE = False
    check("設定オフなら足さない", send("今、プレイヤーであるエリスは") == "今、プレイヤーであるエリスは")
    mod.REFEREE_NOTE = True
    player.equipments["weapon"] = SWORD
    check("武器を持てば足さない", send("今、プレイヤーであるエリスは") == "今、プレイヤーであるエリスは")
    check("何も握り潰していない", not ctx.errors, ctx.errors)
finally:
    ui.find_app = saved_find_app

print()
if failures:
    print("{} failure(s)".format(len(failures)))
    sys.exit(1)
print("all ok")
