# -*- coding: utf-8 -*-
"""346_player_trait_effects をゲーム抜きで通す。

    python tools/tests/test_player_trait_effects.py

  決まり     … 返答の検算（一覧に無いもの・範囲の外を捨てる、同じ効果を足す、名前の揺れ）、重さ、寄せる
  頼み文     … severity は「渡さない」のときだけ載らない。変換の目印が付く
  能力値     … 変換の前は答えない。常に効く補正と、条件のときだけ効く補正。上限。主人公にだけ答える
  値段       … 買値・売値に割合を掛ける。効果が無ければ触らない
  控え       … 人物欄の行（121 との取り決め）。特質が変われば頼み直し、消えた特質は片付ける
  LLM        … 特質が載った頼みにだけ効果の一覧を足す。二重に足さない。変換の頼みには足さない
  読めない   … 返事が読めなければ何も控えない
  作成画面   … 特質ができたら頼む。表示の文。再生成は前の効果を添える。物語を始めた後は引き継いで頼み直さない
  英語       … 表示の文は渡した言語の表で引き、ja で読む頼み文と記録は原文のまま
"""
import importlib.util
import json
import os
import shutil
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "trait_effects"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml  # noqa: E402
from instantale_modloader import abilities, prices, ui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def find_mod(suffix):
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix) and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("cannot find *{} in {}: {}".format(suffix, MODS_DIR, matches))
    return os.path.join(MODS_DIR, matches[0])


def load(name, folder, path):
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[folder])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class FakeCtx:
    _mod = "346_player_trait_effects"

    def __init__(self, out_dir, mod_dir):
        self.out_dir = out_dir
        self.mod_dir = mod_dir
        self.state_dir = os.path.join(out_dir, "state")
        self.hooks = {}
        self.errors = []
        self.logs = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        return ml.read_json(path, default, report=self.log_exc)

    def write_json(self, path, data):
        return ml.write_json(path, data, report=self.log_exc)

    # 本物の `ctx.mod_name` は mod のフォルダ名。偽物は mod_dir から作る。
    @property
    def mod_name(self):
        return os.path.basename(self.mod_dir)

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def once(self, write, *args, **kw):
        return ml.ModContext.once(self, write, *args, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append(msg)

    def log_exc(self, msg):
        self.errors.append(msg)

    def superseded(self):
        return False              # 検査の中で注入し直しは起きない（窓口 `prompts` の送り口の見張りが聞く）

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, func)
            return func
        return decorator


class Person(object):
    def __init__(self, name, traits):
        self.name = name
        self.traits = traits
        self.profile = "坑道で育った測量士。"
        self.current_hp = 100
        self.max_hp = 100
        self.current_area = None


TRAITS = [
    {"name": "坑夫の勘", "description": "地下で罠や崩落の気配を察知できる。", "severity": 3},
    {"name": "煤の肺", "description": "呼吸器が弱く、持久戦で息切れしやすい。", "severity": -3},
    {"name": "値切りの目", "description": "相手の懐具合を見抜き、安く買い高く売る。", "severity": 2},
]

REPLY = {"traits": [
    {"name": "坑夫の勘", "effects": [{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"}],
     "note": ""},
    {"name": "煤の肺", "effects": [{"kind": "ability", "stat": "constitution", "amount": -2, "condition": "battle"}],
     "note": "密閉された場所では息が切れやすい"},
    {"name": "値切りの目", "effects": [{"kind": "price", "side": "buy", "percent": -5},
                                    {"kind": "price", "side": "sell", "percent": 5}], "note": ""},
]}


# ================================================================== 決まり
folder = find_mod("_player_trait_effects")
package = os.path.basename(folder)
sys.modules["scripts.languages"] = types.SimpleNamespace(language="ja")
pkg = types.ModuleType("mod346")
pkg.__path__ = [folder]
sys.modules["mod346"] = pkg
rules = load("mod346.rules", folder, os.path.join(folder, "rules.py"))

print("返答の検算")
fields = rules.read_traits(TRAITS)
check("特質を読む", [f[0] for f in fields] == ["坑夫の勘", "煤の肺", "値切りの目"] and fields[1][2] == -3)
check("名前の無い特質は捨てる", rules.read_traits([{"description": "x"}, "文字列", None]) == [])
check("印は文で変わる", rules.fingerprint(fields[0]) != rules.fingerprint(
    ("坑夫の勘", "地下で罠を察知できる。", 3)))
messy = {"traits": [
    {"name": " 坑夫の勘 ", "effects": [
        {"kind": "ability", "stat": "wisdom", "amount": "+2", "condition": "always"},
        {"kind": "ability", "stat": "wisdom", "amount": 9, "condition": "always"},
        {"kind": "ability", "stat": "luck", "amount": 2},
        {"kind": "ability", "stat": "dexterity", "amount": 0},
        {"kind": "ability", "stat": "dexterity", "amount": 1, "condition": "at_night"},
        {"kind": "resist", "percent": 30}]},
    {"name": "煤の肺（重い）", "effects": [{"kind": "price", "side": "buy", "percent": -50}], "note": "x" * 200},
    {"name": "知らない特質", "effects": [{"kind": "ability", "stat": "wisdom", "amount": 1}]},
]}
parsed = rules.normalize(messy, fields)
check("同じ能力値・条件は足して上限で止める",
      parsed["坑夫の勘"]["effects"] == [{"kind": "ability", "stat": "wisdom", "amount": 3, "condition": "always"}],
      parsed.get("坑夫の勘"))
check("名前の揺れは1つに決まるときだけ拾う", "煤の肺" in parsed and "知らない特質" not in parsed, list(parsed))
check("値段の割合は上限で止める", parsed["煤の肺"]["effects"][0]["percent"] == -rules.PERCENT_MAX)
check("性質の文は長さで切る", len(parsed["煤の肺"]["note"]) <= rules.NOTE_CHARS + 1)
check("形の違う返答は読めない", rules.normalize({"x": 1}, fields) is None and rules.normalize("文", fields) is None)
check("量は四捨五入した整数。NaN・無限大・真偽値は読めない",
      rules._int("+2.6") == 3 and rules._int(" -1.4 ") == -1 and rules._int(2) == 2
      and rules._int(float("inf")) is None and rules._int("nan") is None and rules._int(True) is None,
      [rules._int(v) for v in ("+2.6", " -1.4 ", 2, float("inf"), "nan", True)])
check("特質の severity が NaN・無限大なら読めない値（投げない）",
      [rules.trait_fields({"name": "煤", "severity": v})[2] for v in (float("inf"), float("nan"), 2.7)]
      == [None, None, 2],
      [rules.trait_fields({"name": "煤", "severity": v}) for v in (float("inf"), float("nan"), 2.7)])
check("効果は1つの特質に3つまで", len(rules.normalize({"traits": [{"name": "坑夫の勘", "effects": [
    {"kind": "ability", "stat": s, "amount": 1} for s in rules.STATS]}]}, fields)["坑夫の勘"]["effects"])
      == rules.EFFECTS_PER_TRAIT)
stacked = rules.normalize({"traits": [{"name": "坑夫の勘", "effects": [
    {"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "battle"},
    {"kind": "ability", "stat": "wisdom", "amount": 3, "condition": "quest"},
    {"kind": "ability", "stat": "wisdom", "amount": -1, "condition": "low_hp"}]}]}, fields)["坑夫の勘"]["effects"]
check("同じ能力値の利点は1つ（大きい方）、代償は別に1つ",
      stacked == [{"kind": "ability", "stat": "wisdom", "amount": 3, "condition": "quest"},
                  {"kind": "ability", "stat": "wisdom", "amount": -1, "condition": "low_hp"}], stacked)
tied = rules.normalize({"traits": [{"name": "坑夫の勘", "effects": [
    {"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "boss"},
    {"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"}]}]}, fields)["坑夫の勘"]["effects"]
check("同じ量なら効く場面の広い方", tied == [{"kind": "ability", "stat": "wisdom", "amount": 2,
                                              "condition": "always"}], tied)

print("重さ")
check("常に効く補正は量", rules.weight([{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"}]) == 2)
check("戦闘中・依頼中は 0.8", rules.weight([{"kind": "ability", "stat": "constitution", "amount": -2,
                                         "condition": "battle"}]) == -1.6
      and rules.weight([{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "quest"}]) == 1.6)
check("ボス戦 0.4・体力半分以下 0.6",
      rules.weight([{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "boss"}]) == 0.8
      and rules.weight([{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "low_hp"}]) == 1.2)
check("買値の値下げは得（-5% で 1）",
      rules.weight([{"kind": "price", "side": "buy", "percent": -5}]) == 1
      and rules.weight([{"kind": "price", "side": "sell", "percent": 5}]) == 1)
check("目安の重さは severity の半分", rules.target_weight(3) == 1.5 and rules.target_weight(-4) == -2)
big = [{"kind": "ability", "stat": "wisdom", "amount": 3, "condition": "always"},
       {"kind": "ability", "stat": "strength", "amount": 3, "condition": "always"}]
fitted, done = rules.fit_to_severity(big, 4)
check("寄せる: 同じ向きなら目安（severity の半分）まで縮める", done and rules.weight(fitted) == 2, fitted)
check("寄せる: 向きが逆なら触らない", rules.fit_to_severity(big, -3) == (big, False))
check("寄せる: 目安に近ければ触らない", rules.fit_to_severity(big, 12) == (big, False))
check("寄せる: 0 にはしない", all(e["amount"] for e in rules.fit_to_severity(big, 1)[0]))
check("量の上限は ±3", rules.clean_effect({"kind": "ability", "stat": "wisdom", "amount": 9})["amount"] == 3
      and rules.clean_effect({"kind": "ability", "stat": "wisdom", "amount": -7})["amount"] == -3)
guide_text = rules.build_messages("x", "", [("a", "b", 4)], "guide")[1]["content"]
check("頼み文: 目安は severity の半分、量は ±3", "severity の半分" in guide_text and "-3〜+3" in guide_text
      and "依頼の最中は 0.8" in guide_text)

print("頼み文")
guide = rules.build_messages("試験太郎", "経歴", fields, "guide")[1]["content"]
off = rules.build_messages("試験太郎", "経歴", fields, "off")[1]["content"]
check("目安として渡すと severity が載る", "severity: -3" in guide and "重さ" in guide)
check("渡さないと載らない", "severity" not in off)
check("変換の目印が付く", rules.CONVERTER_MARK in guide)
# 経歴はプロンプトの材料なので切らない（英語の経歴が 400 字で欠けていた）。
long_profile = ("Raised in the deep mining tunnels beneath the northern ridge, " * 10).strip()
whole = rules.build_messages("Test Taro", long_profile, fields, "guide", lang="en")[1]["content"]
check("経歴: 400 字を超えても全文が載る", len(long_profile) > 400 and long_profile in whole
      and long_profile + "…" not in whole, len(long_profile))
cut = rules.build_messages("Test Taro", long_profile, fields, "guide", profile_chars=50, lang="en")[1]["content"]
check("経歴: 字数を渡したときだけ切る", long_profile[:50] + "…" in cut and long_profile not in cut)

print("表示")
records = [rules.normalize(REPLY, fields)[name] for name in ("坑夫の勘", "煤の肺", "値切りの目")]
check("効果の文", [rules.summary(r) for r in records] == ["判断+2", "戦闘中耐久-2", "買値-5%・売値+5%"],
      [rules.summary(r) for r in records])
block = rules.note_block(list(zip(["坑夫の勘", "煤の肺", "値切りの目"], records)))
check("LLM へ足す文に効果と性質の文", block.startswith(rules.NOTE_HEAD) and "戦闘中耐久-2／密閉" in block, block)
check("効果も文も無ければ足さない", rules.note_block([("癖", {"effects": [], "note": ""})]) == "")

# ================================================================== MOD を通す
print("MOD")
shutil.rmtree(OUT_DIR, ignore_errors=True)
mod = load("mod346.player_trait_effects", folder, os.path.join(folder, "player_trait_effects.py"))
for attr in (abilities._REGISTRY_ATTR, mod.STORE_ATTR):
    if hasattr(sys, attr):
        delattr(sys, attr)
replies = []
asked = []


def fake_ask(ctx, manager, messages, **kw):
    asked.append(messages[-1]["content"])
    return replies.pop(0) if replies else None


mod.llm.ask = fake_ask
ml.llm.reset_requests()

player = Person("試験太郎", [dict(t) for t in TRAITS])
ally = Person("仲間", [dict(TRAITS[0])])
app = types.SimpleNamespace(world_dict={"world_data": {"name": "試験世界"}}, player=player,
                            current_quest_data=None, in_battle=None, in_boss_battle=None, world=None)
ui.find_app = lambda: app
ctx = FakeCtx(OUT_DIR, folder)
mod.apply(ctx)
toggle = ctx.hooks["scripts.hud.new_hud:InstanTaleHUD.toggle_character_sheet_visibility"]
state_path = os.path.join(ctx.state_dir, mod.STATE_DIRNAME, "試験世界×試験太郎.json")


def wait_for(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def stored():
    return ctx.read_json(state_path, None) or {}


# 頼みは背景のスレッドでこなし、処理中の世界には次の頼みを積まない（jobs.Worker.enqueue）。
# 返事を受け取った後も控えを書き終えるまでは処理中なので、頼みを積む前に前の頼みが
# 終わるのを待つ（CI のランナーで、待たずに積んだ頼みが捨てられ、後の返事がずれた）。
worker = sys.modules["mod346.player_trait_effects"].process_store(ctx)["worker"]


def settle():
    return wait_for(lambda: not worker._pending)


check("窓口に答えを置いた", package in abilities.owners(), abilities.owners())
check("変換の前は答えない", abilities.bonus(app, player) == {})
replies.append(json.dumps(REPLY, ensure_ascii=False))
toggle(lambda self: None, None)
check("変換して控える", wait_for(lambda: len(stored().get("traits", {})) == 3), stored())
check("頼みは1回", len(asked) == 1, len(asked))
check("常に効く補正", abilities.bonus(app, player) == {"wisdom": 2}, abilities.bonus(app, player))
app.in_battle = "normal"
check("内訳の名前", [row["label"] for row in abilities.breakdown(app, player)] == ["特性"], abilities.breakdown(app, player))
check("戦闘中だけ効く補正", abilities.bonus(app, player) == {"wisdom": 2, "constitution": -2},
      abilities.bonus(app, player))
app.in_battle = None
check("仲間には答えない", abilities.bonus(app, ally) == {})

print("条件")
legacy_fx = {"kind": "ability", "stat": "strength", "amount": 2, "condition": "dungeon"}
quest_fx = {"kind": "ability", "stat": "dexterity", "amount": 1, "condition": "quest"}
low_fx = {"kind": "ability", "stat": "charisma", "amount": 1, "condition": "low_hp"}
worlds = sys.modules["mod346.player_trait_effects"].process_store(ctx)["worlds"]
with worlds.lock:
    bucket = worlds.load("試験世界×試験太郎")
    first = bucket["traits"][rules.fingerprint(fields[0])]
    first["effects"] = first["effects"] + [legacy_fx, quest_fx, low_fx]
check("条件の名前は窓口の場面と同じ", set(rules.CONDITIONS) == set(abilities.SITUATIONS))
check("依頼の外では依頼中の補正は効かない", "dexterity" not in abilities.bonus(app, player)
      and "strength" not in abilities.bonus(app, player))
check("場面: 依頼の外", abilities.situations(app, player) == {"always"})
app.current_quest_data = {"id": 5}
check("依頼の最中に効く（前の版のダンジョンの条件も依頼中として効く）",
      abilities.bonus(app, player).get("dexterity") == 1 and abilities.bonus(app, player).get("strength") == 2,
      abilities.bonus(app, player))
player.current_hp = 50
check("体力が半分以下で効く", abilities.bonus(app, player).get("charisma") == 1, abilities.bonus(app, player))
check("場面: 依頼中・体力半分以下", abilities.situations(app, player) == {"always", "quest", "low_hp"})
player.current_hp, app.current_quest_data = 100, None
check("返答のダンジョンの条件は依頼中に直す",
      rules.clean_effect(legacy_fx)["condition"] == "quest" and rules.effect_text(legacy_fx) == "依頼中筋力+2")
check("人物欄の行は効果ごとに条件を持つ（値段はいつでも）",
      rules.display_row("x", {"effects": [legacy_fx, {"kind": "price", "side": "buy", "percent": -5}]})["effects"]
      == [{"text": "依頼中筋力+2", "condition": "quest"}, {"text": "買値-5%", "condition": "always"}])
with worlds.lock:
    first["effects"] = first["effects"][:1]
mod.STAT_CAP = 1
check("上限", abilities.bonus(app, player) == {"wisdom": 1})
mod.STAT_CAP = 10
mod.USE_ABILITIES = False
check("切れば答えない", abilities.bonus(app, player) == {})
mod.USE_ABILITIES = True

registry = sys.modules["instantale_modloader.prices"]._item_registry()
layer = next(entry[1] for entry in registry["adjust"] if entry[0] == package)
check("買値が下がる", layer(None, prices.BUY, 1000) == 950, layer(None, prices.BUY, 1000))
check("売値が上がる", layer(None, prices.SELL, 1000) == 1050, layer(None, prices.SELL, 1000))

data = stored()
check("人物欄の行（121 との取り決め）",
      data.get("display") == [
          {"name": "坑夫の勘", "text": "判断+2", "effects": [{"text": "判断+2", "condition": "always"}]},
          {"name": "煤の肺", "text": "戦闘中耐久-2",
           "effects": [{"text": "戦闘中耐久-2", "condition": "battle"}]},
          {"name": "値切りの目", "text": "買値-5%・売値+5%",
           "effects": [{"text": "買値-5%", "condition": "always"}, {"text": "売値+5%", "condition": "always"}]}],
      data.get("display"))
check("severity と重さと決まりの版を控える", data["traits"][rules.fingerprint(fields[1])]["weight"] == -1.6
      and data["traits"][rules.fingerprint(fields[1])]["rules"] == rules.RULES_VERSION)

print("LLM へ足す文")
# 英語の見出しと説明（lang/en.json の文）
EN_NOTE_HEAD = "【Effects of the protagonist's traits】"
EN_NOTE_GUIDE = ("The traits are reflected in the game's numbers as follows (the game adds the ability "
                 "modifiers to its calculations). Keep descriptions and judgments consistent with this, and "
                 "reflect the written qualities in judgments and descriptions when they come into play.")
JA_SEND = "scripts.llm.llm_manager:send_request_with_no_structure"
EN_SEND = "scripts.llm.english.llm_manager:send_request_with_no_structure"


def rewrite(texts, target=JA_SEND):
    """本文の並び `texts`（1つ目は system、残りは user）の頼みを、ローダの窓口の送り口の中身（`llm.send_through`）に
    偽の送信関数で通す。書き換えた後の本文の並びを返す（変わらなければ None。前の版の `wrap_outgoing` の書き換えと同じ形）。
    頼みの言語は送り口のモジュールで決まる（英語は `scripts.llm.english`）。"""
    messages = [{"role": "system" if index == 0 else "user", "content": text} for index, text in enumerate(texts)]
    sent = ml.llm.send_through(target, True, lambda manager_name, message: message,
                               ("conversation_starter", messages), {})
    out = [turn["content"] for turn in sent]
    return None if out == list(texts) else out


check("効果の一覧は窓口の後の段で足す（wrap_outgoing ではない）",
      package + "@prompts:late:*" in ml.llm.request_owners(), ml.llm.request_owners())
prompt = ["system", "- 特質: [{'name': '坑夫の勘', 'description': '地下で罠や崩落の気配を察知できる。'}]"]
out = rewrite(prompt)
check("特質が載った文の後ろに足す", out is not None and out[1].startswith(prompt[1]) and rules.NOTE_HEAD in out[1],
      out)
check("日本語: 足した結果は前と同じ字（本文の末尾の改行を削って空行1つ、見出し・説明・特質ごとの行）",
      out is not None and out == [prompt[0], prompt[1] + "\n\n" + "\n".join(
          [rules.NOTE_HEAD, rules.NOTE_GUIDE, "- 坑夫の勘: 判断+2", "- 煤の肺: 戦闘中耐久-2／密閉された場所では息が切れやすい",
           "- 値切りの目: 買値-5%・売値+5%"])]
      and rewrite(["system", prompt[1] + "\n\n"]) == out, out)
check("二重に足さない", rewrite(out) is None)
out_en = rewrite(prompt, EN_SEND)
check("英語の世界では英語の見出しと効果の文で足す",
      out_en is not None and EN_NOTE_HEAD in out_en[1] and rules.NOTE_HEAD not in out_en[1]
      and "- 坑夫の勘: WIS+2" in out_en[1], out_en)
check("英語の見出しでも二重に足さない", rewrite(out_en) is None)
check("特質が載っていなければ足さない", rewrite(["system", "ただの会話"]) is None)
check("変換の頼みには足さない", rewrite([rules.CONVERTER_MARK + " 坑夫の勘 地下で罠や崩落の気配"]) is None)
mod.NOTES_TO_AI = False
check("切れば足さない", rewrite(prompt) is None)
mod.NOTES_TO_AI = True

print("特質が変わる")
settle()
player.traits[0]["description"] = "地下で罠を察知できる。"
replies.append(json.dumps({"traits": [{"name": "坑夫の勘", "effects": [
    {"kind": "ability", "stat": "intelligence", "amount": 1, "condition": "quest"}], "note": ""}]},
    ensure_ascii=False))
toggle(lambda self: None, None)
check("文が変われば頼み直す", wait_for(lambda: len(asked) == 2) and wait_for(
    lambda: any(r["text"] == "依頼中知力+1" for r in stored().get("display", []))), stored().get("display"))
check("古い文の控えは片付ける", len(stored().get("traits", {})) == 3, list(stored().get("traits", {})))
player.traits = player.traits[1:]
toggle(lambda self: None, None)
check("消えた特質は片付ける", wait_for(lambda: len(stored().get("traits", {})) == 2), list(stored().get("traits", {})))
check("片付けても頼まない", len(asked) == 2, len(asked))

print("読めない返事")
settle()
player.traits.append({"name": "古傷", "description": "雨の日に膝が痛む。", "severity": -1})
replies.append("ふさわしい効果はありません")
toggle(lambda self: None, None)
check("読めなければ控えない", wait_for(lambda: len(asked) == 3) and len(stored().get("traits", {})) == 2)

print("決まりの版")
lung = rules.fingerprint(rules.read_traits([TRAITS[1]])[0])
with worlds.lock:
    worlds.load("試験世界×試験太郎")["traits"][lung]["rules"] = 1
replies.append(json.dumps({"traits": [{"name": "煤の肺", "effects": [
    {"kind": "ability", "stat": "constitution", "amount": -1, "condition": "battle"}], "note": ""}]},
    ensure_ascii=False))
before_asked = len(asked)
settle()
toggle(lambda self: None, None)
# 版を戻したのはメモリの控えだけで、ファイルの版は元から新しい。新しい返事の量で待つ
check("古い版で置き換えた特質は頼み直す",
      wait_for(lambda: (stored().get("traits", {}).get(lung, {}).get("effects") or [{}])[0].get("amount") == -1)
      and stored()["traits"][lung].get("rules") == rules.RULES_VERSION
      and len(asked) == before_asked + 1 and "煤の肺" in asked[-1] and "値切りの目" not in asked[-1],
      stored().get("traits", {}).get(lung))

print("戦闘の効果")
check("検算: 上限で止める", rules.clean_effect({"kind": "battle", "effect": "reduce", "percent": 40})
      == {"kind": "battle", "effect": "reduce", "percent": 15})
check("検算: 特効は相手が要る", rules.clean_effect({"kind": "battle", "effect": "slayer", "percent": 20}) is None
      and rules.clean_effect({"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"})
      == {"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"})
check("検算: 負の量と開いていない種類は捨てる",
      rules.clean_effect({"kind": "battle", "effect": "evade", "percent": -5}) is None
      and rules.clean_effect({"kind": "battle", "effect": "curse", "percent": 30}) is None)
check("重さ: 割合を重さ1あたりの％で割る（特効はボス戦で 0.4 倍）",
      rules.weight([{"kind": "battle", "effect": "critical", "percent": 10}]) == 2.0
      and rules.weight([{"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"}]) == 0.8)
check("同じ種類は足す", rules.normalize({"traits": [{"name": "a", "effects": [
    {"kind": "battle", "effect": "evade", "percent": 10}, {"kind": "battle", "effect": "evade", "percent": 10}]}]},
    [("a", "", 3)])["a"]["effects"] == [{"kind": "battle", "effect": "evade", "percent": 15}])
row = rules.display_row("鉄の皮膚", {"effects": [{"kind": "battle", "effect": "reduce", "percent": 15},
                                              {"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"}]})
check("表示: 名前と値、戦闘の効果は戦闘中（ボス戦の特効はボス戦）だけ色が付く",
      row["effects"] == [{"text": "軽減 受けるダメージ -15%", "condition": "battle"},
                         {"text": "特効 ボス戦 +20%", "condition": "boss"}], row)
prompt = rules.build_messages("x", "", [("a", "b", 3)])[1]["content"]
check("頼み文に戦闘の効果の一覧と重さが載る", "3. battle" in prompt and "reduce: 軽減" in prompt and "endure 25" in prompt)

print("英語の表示")
from instantale_modloader import i18n  # noqa: E402
shown_fx = {"effects": [{"kind": "ability", "stat": "wisdom", "amount": 2, "condition": "always"},
                        {"kind": "ability", "stat": "constitution", "amount": -2, "condition": "battle"},
                        {"kind": "price", "side": "buy", "percent": -5}]}
with i18n.override("en"):
    en_summary = rules.summary(shown_fx, "en")
    ja_summary = rules.summary(shown_fx, "ja")
check("英語: 能力値・条件・値段・区切りを表で引く", en_summary == "WIS+2, In battle: CON-2, Buy-5%", en_summary)
check("英語の画面でも ja で読む文（頼み文と記録）は原文のまま", ja_summary == "判断+2・戦闘中耐久-2・買値-5%", ja_summary)
check("英語: 人物欄の行も渡した言語で組む",
      rules.display_row("x", shown_fx, "en")["effects"][1] == {"text": "In battle: CON-2", "condition": "battle"})
check("日本語は原文のまま", rules.summary(shown_fx) == "判断+2・戦闘中耐久-2・買値-5%")
en_block = rules.note_block([("Mine Sense", shown_fx), ("Soot Lungs", {"effects": [], "note": "Coughs in closed rooms."})],
                            "en")
check("英語: LLM へ足す文は英語の見出し・説明・効果の文",
      en_block == "\n".join([EN_NOTE_HEAD, EN_NOTE_GUIDE,
                             "- Mine Sense: WIS+2, In battle: CON-2, Buy-5%",
                             "- Soot Lungs: Coughs in closed rooms."]), en_block)
# 前の版は表に無い言語で日本語の形を足していた（TECH.md §5.17 の落とし先に揃えた）
check("表に無い言語の LLM へ足す文は英語の形",
      rules.note_block([("癖", shown_fx)], "ru") == rules.note_block([("癖", shown_fx)], "en")
      and rules.note_block([("癖", shown_fx)], "ru") != rules.note_block([("癖", shown_fx)]))
ja_convert = rules.build_messages("x", "", [("a", "b", 3)])
en_convert = rules.build_messages("x", "", [("a", "b", 3)], lang="en")
check("日本語の変換のプロンプトは前のまま（note は 80字、言語の決まりなし）",
      "（80字まで）" in ja_convert[1]["content"]
      and rules.NOTE_LANGUAGE_RULE.split("{")[0] not in ja_convert[1]["content"]
      and ml.llm.LANGUAGE_RULE.split("{")[0] not in ja_convert[0]["content"])
check("英語の変換のプロンプトは note を英語・200字で書かせ、出力の言語の指示を足す",
      "（200字まで）" in en_convert[1]["content"]
      and rules.NOTE_LANGUAGE_RULE.format(language="英語") in en_convert[1]["content"]
      and en_convert[0]["content"].endswith(ml.llm.LANGUAGE_RULE.format(language="英語")), en_convert)
check("英語の性質の文の上限は 200字",
      len(rules.normalize({"traits": [{"name": "a", "effects": [], "note": "x" * 300}]},
                          [("a", "b", 3)], "en")["a"]["note"]) <= 201)
# 前の版は表に無い言語の倍率を日本語の値（1）にしていた。今は英語の値（TECH.md §5.17 の落とし先）
check("性質の文の上限: 日本語は 80字、英語と表に無い言語は英語の値（200字）",
      rules.note_chars("ja") == 80 and rules.note_chars("en") == 200
      and rules.note_chars("zh-Hant") == 200 and rules.note_chars("ru") == 200 and rules.note_chars("") == 80,
      [rules.note_chars(code) for code in ("ja", "en", "zh-Hant", "ru", "")])

print("戦闘の代償")
check("代償は4種類", set(rules.BATTLE_COSTS) == {"fragile", "falter", "unmend", "backlash"}, rules.BATTLE_COSTS)
check("検算: 代償も正の percent で持ち、上限で止める",
      rules.clean_effect({"kind": "battle", "effect": "fragile", "percent": 40})
      == {"kind": "battle", "effect": "fragile", "percent": 15}
      and rules.clean_effect({"kind": "battle", "effect": "falter", "percent": -5}) is None)
check("重さ: 代償は負に数える（脆さ 10% = -2、回復阻害 30% = -2、回復促進 20% = +2）",
      rules.weight([{"kind": "battle", "effect": "fragile", "percent": 10}]) == -2.0
      and rules.weight([{"kind": "battle", "effect": "unmend", "percent": 30}]) == -2.0
      and rules.weight([{"kind": "battle", "effect": "mend", "percent": 20}]) == 2.0)
check("どの代償も上限で重さ -3",
      all(rules.effect_weight({"kind": "battle", "effect": kind, "percent": rules.BATTLE_EFFECTS[kind][0]}) == -3.0
          for kind in rules.BATTLE_COSTS))
fitted, done = rules.fit_to_severity([{"kind": "battle", "effect": "backlash", "percent": 15}], -2)
check("寄せる: 負の severity に代償を縮める（-3 → 目安 -1）",
      done and fitted == [{"kind": "battle", "effect": "backlash", "percent": 5}], fitted)
row = rules.display_row("痛みを噛み殺す", {"effects": [{"kind": "battle", "effect": "backlash", "percent": 10},
                                                 {"kind": "battle", "effect": "falter", "percent": 5}]})
check("表示: 代償の名前と値",
      row["effects"] == [{"text": "反動 戦闘の後 最大体力の 10% を失う", "condition": "battle"},
                         {"text": "隙 攻撃が空を切る 5%", "condition": "battle"}], row)
check("頼み文に代償の一覧と負の重さが載る",
      "代償（percent は正の数で書く" in prompt and "fragile: 脆さ" in prompt and "backlash: 反動" in prompt
      and "重さは負に数える" in prompt and "daunt を付けない" in prompt)
check("頼み文の利点の一覧に代償が混ざらない",
      prompt.index("fragile: 脆さ") > prompt.index("代償（percent"))

player.traits.append({"name": "鉄の皮膚", "description": "刃も通りにくい硬い皮膚。ボスの大技にも怯まない。",
                      "severity": 4})
replies.append(json.dumps({"traits": [{"name": "鉄の皮膚", "effects": [
    {"kind": "battle", "effect": "reduce", "percent": 20},
    {"kind": "battle", "effect": "slayer", "percent": 20, "target": "boss"},
    {"kind": "battle", "effect": "unmend", "percent": 20}], "note": ""}]}, ensure_ascii=False))
settle()
toggle(lambda self: None, None)
skin = rules.fingerprint(rules.read_traits([player.traits[-1]])[0])
check("戦闘の効果の特質を控える", wait_for(lambda: skin in stored().get("traits", {})), list(stored().get("traits", {})))
from instantale_modloader import battle_effects  # noqa: E402
check("戦闘の窓口に答えを置いた（411 は読み込んでいない）", battle_effects.owners() == [package], battle_effects.owners())
check("主人公の戦闘の効果（代償も窓口へ答える）",
      battle_effects.effects_for(app, player) == {"reduce": 15, "slayer": {"boss": 20}, "unmend": 20},
      battle_effects.effects_for(app, player))
check("主人公でなければ答えない", battle_effects.effects_for(app, Person("仲間", [])) == {})
mod.USE_BATTLE = False
check("設定を切ると答えない", battle_effects.effects_for(app, player) == {})
mod.USE_BATTLE = True

battle_effects.install(ctx)
handle = ctx.hooks["__main__:BattlePhaseManager.handle_battle_situation"]
calc = ctx.hooks["__main__:BattlePhaseManager.calculate_battle_effect"]
instant = ctx.hooks["scripts.functions:get_instant_damage"]
foe = types.SimpleNamespace(name="ゴブリン", current_hp=50, max_hp=50, status={})
app.current_enemy_dict = {"ゴブリン1": foe}
app.party = {"player": player}
app.add_text = lambda text: None
ui.party_member_ids = lambda _app: []
seen = {}


def foe_turn(self, key, side, action):
    calc(lambda s, a: ({"試験太郎": 200},), self, action)
    seen["hit"] = instant(lambda attack, defense: attack, 200, 0)


handle(foe_turn, types.SimpleNamespace(app=app), "ゴブリン1", "敵側", {})
check("411 が無くても軽減が効く（200 → 170）", seen.get("hit") == 170, seen)

print("キャラ作成画面")
charamake = mod.charamake
creation = mod.process_store(ctx)["creation"]
check("作成画面の入口と特質の窓を包む",
      "scripts.create_world:StoryApp.apply_character_sheet" in ctx.hooks
      and "scripts.hud.hud_charamake:TraitPopup.__init__" in ctx.hooks)
settle()
stomach = types.SimpleNamespace(name="鉄の胃袋", description="腐りかけの物を食べても腹を壊さず、毒にも強い。", severity=3)
story = types.SimpleNamespace(character_vm=types.SimpleNamespace(name="作成太郎", backstory="鉱山の町の出",
                                                                  trait_1=stomach))
stomach_fp = rules.fingerprint(charamake.trait_of(story))
replies.append(json.dumps({"traits": [{"name": "鉄の胃袋", "effects": [
    {"kind": "ability", "stat": "constitution", "amount": 2, "condition": "quest"},
    {"kind": "battle", "effect": "resist", "percent": 20}], "note": ""}]}, ensure_ascii=False))
before_asked = len(asked)
check("特質ができたら頼む", creation.request(story) and creation.state_of(stomach_fp)[0] == "waiting")
check("返事が来たら控える（ファイルには書かない）",
      wait_for(lambda: creation.state_of(stomach_fp)[0] == "done") and len(asked) == before_asked + 1
      and "作成太郎" in asked[-1] and "鉱山の町の出" in asked[-1])
record = creation.state_of(stomach_fp)[1]
check("箱の下の1行", charamake.box_text("done", record, "ja") == "依頼中耐久+2・耐性 状態異常を防ぐ 20%",
      charamake.box_text("done", record, "ja"))
check("窓の行", charamake.popup_lines("done", record, "ja")
      == [("・依頼中耐久+2", False), ("・耐性 状態異常を防ぐ 20%", False)])
check("待つ間・効果なし・読めなかったときの表示",
      charamake.box_text("waiting", None, "ja") == "効果を確かめています…"
      and charamake.box_text("done", {"effects": []}, "ja") == "数値になる効果は無い"
      and "再生成" in charamake.box_text("failed", None, "ja") and charamake.box_text(None, None, "ja") == "")
with i18n.override("en"):
    check("英語: 作成画面の文",
          charamake.box_text("waiting", None, "en") == "Checking the effects…"
          and charamake.box_text("done", {"effects": []}, "en") == "No numeric effects"
          and charamake.popup_lines("done", record, "en")[0] == ("・On quests: CON+2", False)
          and charamake._texts("en")["regen"] == "Regenerate" and charamake._texts("en")["head"] == "Effects",
          charamake.popup_lines("done", record, "en"))
check("済んだ特質は頼み直さない", not creation.request(story) and len(asked) == before_asked + 1)
settle()                         # done になるのは仕事の途中。終わるまでは同じ特質の頼みを積まない
replies.append(json.dumps({"traits": [{"name": "鉄の胃袋", "effects": [
    {"kind": "battle", "effect": "resist", "percent": 30}], "note": ""}]}, ensure_ascii=False))
check("効果を再生成は前の効果を添えて頼み直す",
      creation.request(story, force=True) and wait_for(lambda: creation.state_of(stomach_fp)[0] == "done")
      and "前の置き換え: 依頼中耐久+2・耐性 状態異常を防ぐ 20%" in asked[-1]
      and creation.state_of(stomach_fp)[1]["effects"] == [{"kind": "battle", "effect": "resist", "percent": 30}],
      asked[-1][-400:])
odd = types.SimpleNamespace(character_vm=types.SimpleNamespace(
    name="作成太郎", backstory="", trait_1=types.SimpleNamespace(name="読めない特質", description="x", severity=1)))
odd_fp = rules.fingerprint(charamake.trait_of(odd))
check("読めなければ失敗として出し、自分からは頼み直さない",
      creation.request(odd) and wait_for(lambda: creation.state_of(odd_fp)[0] == "failed")
      and not creation.request(odd))
check("空の特質は頼まない", not creation.request(types.SimpleNamespace(character_vm=types.SimpleNamespace(
    name="", backstory="", trait_1=types.SimpleNamespace(name="", description="", severity=0)))))
creation.enabled = False
check("設定を切ると頼まない", not creation.request(story, force=True))
creation.enabled = True

# 物語を始めた後の照合で、同じ印の特質は作成画面の効果を引き継ぐ
settle()
player.traits[:] = [stomach.__dict__.copy()]
before_asked = len(asked)
toggle(lambda self: None, None)
check("物語を始めたら作成画面の効果を引き継ぎ、頼み直さない",
      wait_for(lambda: stored().get("traits", {}).get(stomach_fp, {}).get("effects")
               == [{"kind": "battle", "effect": "resist", "percent": 30}]) and len(asked) == before_asked,
      stored().get("traits", {}).get(stomach_fp))
check("引き継いだ後は作成画面の控えを捨てる",
      not creation.records and not creation.failed and creation.state_of(stomach_fp)[0] is None)

check("握り潰した例外が無い", not ctx.errors, ctx.errors[:2])
print()
if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("all checks passed")
