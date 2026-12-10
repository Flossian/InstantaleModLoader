# -*- coding: utf-8 -*-
"""340_shop_lineup をゲーム抜きで通す。

    python tools/tests/test_shop_lineup.py

確認するもの:

  入口     … 店の `choices["売買する"]` を写し、ゲームの宿屋と鍛冶屋の `choices` の先頭に足す（`出る` は残る）。
             施設ごとに別の dict にする。店より先に生まれた宿屋は、店が生まれた時点で足す
  除外     … MOD が建てた施設（`mod:` の施設・主が `mod:` の NPC）と、宿屋・鍛冶屋以外には足さない
  見回り   … 注入より前に生まれていた施設は、選択肢の組み直しの前に世界ごとに1回見回って足す
  素データ … `world_dict` に施設か主が無い宿屋（セーブエディタで足した宿）では入口とボタンを外す。
             揃ったら足し直し、施設の画面のボタンに欠けていれば先頭に入れる（1度だけ）。鍛冶屋の画面にも入れる
  会話     … 宿屋・鍛冶屋の主との会話のボタンの先頭に入れる（1度だけ）。主でない人・店の主・素データに無い宿屋の主には入れない
  傾向     … 店の売買の間だけ、ゲームのプロンプトの2文を店の種類ごとの文へ差し替える。
             雑貨屋の2文目と、店でない施設・MOD の施設は差し替えない。終わったら目印を下ろす。
             品は種類で落とさない（混入は可）。差し替えはローダの窓口の後の段で、英語のプロンプトには英語の文
             （日本語の結果は前の版と同じ字）
  窓口     … 傾向の一文を窓口 `shop_lineup` に出す（312 の入れ替えが聞く）
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import types
import weakref

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "shop_lineup"))

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml                      # noqa: E402
from instantale_modloader import llm                   # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


FACILITY_INIT = "__main__:Facility.__init__"
SHOP_TARGET = "__main__:ShoppingStartManagerRemake.execute"
REFRESH_TARGET = "__main__:InstantaleApp.refresh_choice_buttons"

class PhaseSpec:
    """ゲームの `PhaseSpec`（`cls_name` と `args`）。"""

    def __init__(self, cls_name, args=()):
        self.cls_name = cls_name
        self.args = list(args)

    def __eq__(self, other):
        return isinstance(other, PhaseSpec) and (self.cls_name, self.args) == (other.cls_name, other.args)


SHOP_SPEC = PhaseSpec("ShoppingStartManagerRemake")
MOVE_SPEC = PhaseSpec("MovePhaseManager")

GAME_SENTENCE_1 = ("必ず最低バリュー段階の武器と防具をそれぞれ一つずつ生成し、"
                   "また許可されたリストの各段階ごとの回復アイテムを一つずつ生成する。"
                   "それに加えて自由にいくつか作成する。")
GAME_SENTENCE_2 = "必ず武器と防具をそれぞれ一つずつ生成する。"


class Facility:
    """ゲームの施設。`__init__` の中身は検査が `orig` として演じる。"""


def make_facility(ctx, facility_id, facility_type, owner, hooked=True):
    facility = Facility.__new__(Facility)

    def orig(self, *args, **kwargs):
        self.id = facility_id
        self.name = "テスト" + facility_type
        self.facility_type = facility_type
        self.owner = owner
        self.config = {"level_of_detail": 0}
        if facility_type in ("general_store", "specialty_shop"):
            self.choices = {"売買する": SHOP_SPEC, "出る": MOVE_SPEC}
        else:
            self.choices = {"出る": MOVE_SPEC}
        return None

    if hooked:
        ctx.hooks[FACILITY_INIT](orig, facility, None, None, {})
    else:
        orig(facility)
    return facility


class Node:
    def __init__(self, facilities):
        self.id = "0"
        self.facilities = {f.id: f for f in facilities}


class Area:
    def __init__(self, area_id, facilities):
        self.id = area_id
        self.name = "テストの街"
        self.nodes = {"0": Node(facilities)}


class FakeCtx:
    _mod = "340_shop_lineup"
    # 窓口に名乗る持ち主の名前（本物は apply() の間だけフォルダ名）。
    mod_name = _mod

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.hooks = {}
        self.errors = []
        self.logs = []

    def out_path(self, *parts):
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name, **kw):
        return ml.ModContext.logger(self, name, **kw)

    def log(self, msg, level="INFO"):
        self.logs.append(msg)

    def log_exc(self, msg):
        self.errors.append(msg)

    def resolve(self, target):
        """ローダの窓口が送り口を包むときに引く（偽の ctx では何も引かない）。"""
        return None, None, object()

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


#: 品揃えの頼みの送り口（日本語用と英語）。差し替えはローダの窓口の後の段（`prompts.window(late=True)`）に預けてある。
SHOP_SEND = "scripts.llm.llm_manager:send_request"
SHOP_SEND_EN = "scripts.llm.english.llm_manager:send_request"
SHOP_MANAGER = "shop_item_generator_ordinary"


def rewrite(texts, site=None, manager=SHOP_MANAGER, target=SHOP_SEND):
    """品揃えの頼み1回ぶんの送信をローダの窓口（`llm.send_through`）に通す。本文が替われば並び、替わらなければ None。

    前の版は送り口の書き換え（`llm.wrap_outgoing` の `rewrite(texts, site)`）を直に呼んでいた。`site` はその名残。
    """
    sent = []
    message = [{"role": "user", "content": text} for text in texts]
    llm.send_through(target, False, lambda manager_name, message, structure=None: sent.append(message) or "ok",
                     (manager, message, None), {})
    out = [turn["content"] for turn in sent[0]]
    return None if out == list(texts) else out


def setup():
    shutil.rmtree(OUT_DIR, ignore_errors=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    folder = os.path.join(MODS_DIR, "340_shop_lineup")
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        entry = json.load(fh)["entry"]
    spec = importlib.util.spec_from_file_location("shop_lineup_mod", os.path.join(folder, entry))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if hasattr(sys, module.STORE_ATTR):
        delattr(sys, module.STORE_ATTR)
    # 売買の前後と雛形から並べる前後はローダの窓口 `shopping` が包む。偽の ctx は世代を持たないので、
    # 包みの印と登録を忘れさせないと、新しい ctx に包みが渡らない。
    from instantale_modloader import shopping
    shopping.reset()
    llm.reset_requests()
    ctx = FakeCtx(OUT_DIR)
    module.apply(ctx)
    return module, ctx


def log_text():
    path = os.path.join(OUT_DIR, "shop_lineup.log")
    if not os.path.exists(path):
        return ""
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


print("入口")
module, ctx = setup()
shop = make_facility(ctx, "3", "general_store", "1")
inn = make_facility(ctx, "7", "inn", "4")
check("宿屋の先頭に 売買する", list(inn.choices) == ["売買する", "出る"], inn.choices)
check("値は店の写し", inn.choices["売買する"] == SHOP_SPEC, inn.choices)
check("出るはそのまま", inn.choices["出る"] is MOVE_SPEC, inn.choices)
check("店は触らない", list(shop.choices) == ["売買する", "出る"], shop.choices)
other = make_facility(ctx, "8", "inn", "5")
check("施設ごとに別の dict", other.choices is not inn.choices)
check("入口を写した記録", "entry: copied" in log_text(), log_text())

print("店より先に生まれた宿屋")
module, ctx = setup()
early = make_facility(ctx, "7", "inn", "4")
check("店が無い間は足さない", list(early.choices) == ["出る"], early.choices)
make_facility(ctx, "3", "general_store", "1")
check("店が生まれた時点で足す", list(early.choices) == ["売買する", "出る"], early.choices)

print("除外")
mod_inn = make_facility(ctx, "mod:331_facility_investment:inn", "inn", "4")
check("MOD の施設には足さない", list(mod_inn.choices) == ["出る"], mod_inn.choices)
mod_owner = make_facility(ctx, "9", "inn", "mod:331_facility_investment:keeper")
check("主が MOD の NPC なら足さない", list(mod_owner.choices) == ["出る"], mod_owner.choices)
no_owner = make_facility(ctx, "10", "inn", None)
check("主が居なければ足さない", list(no_owner.choices) == ["出る"], no_owner.choices)
guild = make_facility(ctx, "11", "guild", "6")
check("宿屋・鍛冶屋以外には足さない", list(guild.choices) == ["出る"], guild.choices)
smith = make_facility(ctx, "12", "blacksmith", "7")
check("鍛冶屋にも足す", list(smith.choices) == ["売買する", "出る"], smith.choices)

def module_store():
    return getattr(sys, "_instantale_shop_lineup_store")


class FakeWorld(object):
    """ゲームの World と同じく弱い参照を取れる世界（SimpleNamespace は取れない）。"""

    def __init__(self, **kw):
        self.__dict__.update(kw)


print("見回り（注入より前に生まれた施設）")
module, ctx = setup()
old_shop = make_facility(ctx, "3", "general_store", "1", hooked=False)
old_inn = make_facility(ctx, "7", "inn", "4", hooked=False)
area = Area("0", [old_shop, old_inn])
world = FakeWorld(name="テスト世界", areas={"0": area}, characters={})
player = types.SimpleNamespace(name="テストプレイヤー", current_area="0", location=old_inn)
app = types.SimpleNamespace(world=world, player=player, buttons=[])
refresh = ctx.hooks[REFRESH_TARGET]
refresh(lambda self, *a, **k: "drawn", app)
check("見回りで宿屋に足す", list(old_inn.choices) == ["売買する", "出る"], old_inn.choices)
check("見回りの記録", "sweep: '売買する' added to {'inn': 1}" in log_text(), log_text())
refresh(lambda self, *a, **k: "drawn", app)
check("同じ世界は2度見回らない", log_text().count("sweep:") == 1, log_text())
check("見回った世界は弱く持つ", isinstance(module_store()["swept"], weakref.ref), module_store()["swept"])
app.world = FakeWorld(name="テスト世界", areas={"0": area}, characters={})
refresh(lambda self, *a, **k: "drawn", app)
check("別の世界に替わったら見回る", log_text().count("sweep:") == 2, log_text())
check("例外を出していない", not ctx.errors, ctx.errors)

print("素データに無い宿屋（セーブエディタで足した宿）")
module, ctx = setup()
shop2 = make_facility(ctx, "3", "general_store", "1")
listed = make_facility(ctx, "7", "inn", "4")
edited = make_facility(ctx, "228", "inn", "98")
area2 = Area("8", [shop2, listed, edited])
world2 = types.SimpleNamespace(name="テスト世界2", areas={"8": area2}, characters={})
world_dict = {"areas": {"8": {"nodes": {"0": {"facilities": {"3": {}, "7": {}}}}}},
              "npcs": {"1": {}, "4": {}}}
player2 = types.SimpleNamespace(name="テストプレイヤー", current_area="8", location=edited)
app2 = types.SimpleNamespace(world=world2, player=player2, world_dict=world_dict,
                             buttons=[{"text": "売買する", "spec": None}])
spec_cls = __import__("instantale_modloader.ui", fromlist=["ui"]).spec_cls_name
buttons2 = [{"text": t, "cls": c} for t, c in (("売買する", "ShoppingStartManagerRemake"),
                                              ("宿泊する(3ヵ月)", "DisplayVacationChoice"),
                                              ("出る", "MovePhaseManager"))]


class Spec:
    def __init__(self, cls_name):
        self.cls_name = cls_name


for entry in buttons2:
    entry["spec"] = Spec(entry.pop("cls"))
app2.buttons = buttons2
refresh2 = ctx.hooks[REFRESH_TARGET]
refresh2(lambda self, *a, **k: "drawn", app2)
check("素データに無い宿屋は入口を外す", list(edited.choices) == ["出る"], edited.choices)
check("組み直す前のボタンからも外す", [e["text"] for e in app2.buttons] == ["宿泊する(3ヵ月)", "出る"],
      [e["text"] for e in app2.buttons])
check("外した記録", "withheld at inn 228" in log_text(), log_text())
# 素データが後から揃った（エディタで写した）。組み直しで足し直し、組み終わったボタンにも入れる。
world_dict["areas"]["8"]["nodes"]["0"]["facilities"]["228"] = {}
world_dict["npcs"]["98"] = {}
refresh2(lambda self, *a, **k: "drawn", app2)
check("揃ったら入口を足し直す", list(edited.choices) == ["売買する", "出る"], edited.choices)
check("その画面のボタンにも入れる", [e["text"] for e in app2.buttons] == ["売買する", "宿泊する(3ヵ月)", "出る"],
      [e["text"] for e in app2.buttons])
refresh2(lambda self, *a, **k: "drawn", app2)
check("2度は入れない", [e["text"] for e in app2.buttons].count("売買する") == 1, app2.buttons)
app2.buttons = [{"text": "相部屋(10円)", "spec": Spec("VacationStartManager")}]
edited.choices = {"出る": MOVE_SPEC}
refresh2(lambda self, *a, **k: "drawn", app2)
check("宿屋の画面でなければボタンには入れない", [e["text"] for e in app2.buttons] == ["相部屋(10円)"],
      app2.buttons)
player2.location = listed
refresh2(lambda self, *a, **k: "drawn", app2)
check("素データに在る宿屋は入口を残す", list(listed.choices) == ["売買する", "出る"], listed.choices)
world_dict["npcs"].pop("4")
player2.location = listed
app2.buttons = []
refresh2(lambda self, *a, **k: "drawn", app2)
check("主が素データに無ければ外す", list(listed.choices) == ["出る"], listed.choices)
from instantale_modloader import save_lookup  # noqa: E402
app2.save_data_dict = {"areas": world_dict["areas"], "npcs": {"1": {}, "4": {}, "98": {}}}
with save_lookup.redirected(app2, "test"):
    app2.buttons = []
    refresh2(lambda self, *a, **k: "drawn", app2)
check("差し替えの間も本来の世界で判断する", list(listed.choices) == ["出る"], listed.choices)
save_lookup.reset()
check("例外を出していない（素データ）", not ctx.errors, ctx.errors)

# 売買を直す MOD（146）が窓口に名乗っていれば、素データに無い宿屋でも入口を出す。
save_lookup.reset()
save_lookup.cover("146_fix_save_only_entities", ctx, "shopping")
listed.choices = {"出る": MOVE_SPEC}
player2.location = listed
app2.buttons = []
refresh2(lambda self, *a, **k: "drawn", app2)
check("直す MOD が居れば素データに無くても入口を足す", list(listed.choices) == ["売買する", "出る"], listed.choices)
save_lookup.reset()

print("宿屋の主との会話")
module, ctx = setup()
shop3 = make_facility(ctx, "3", "general_store", "1")
inn3 = make_facility(ctx, "7", "inn", "4")
area3 = Area("9", [shop3, inn3])
world3 = types.SimpleNamespace(name="テスト世界3", areas={"9": area3}, characters={})
world_dict3 = {"areas": {"9": {"nodes": {"0": {"facilities": {"3": {}, "7": {}}}}}},
               "npcs": {"1": {}, "4": {}, "5": {}}}
player3 = types.SimpleNamespace(name="テストプレイヤー", current_area="9", location=inn3)


def talk_buttons(partner):
    end = Spec("ConversationEndManager")
    end.args = [partner, None, ""]
    return [{"text": "この話から依頼を作る（テスト）", "spec": Spec("QuestFromConversation")},
            {"text": "会話を終了する", "spec": end}]


app3 = types.SimpleNamespace(world=world3, player=player3, world_dict=world_dict3,
                             buttons=talk_buttons("4"))
refresh3 = ctx.hooks[REFRESH_TARGET]
refresh3(lambda self, *a, **k: "drawn", app3)
check("主との会話の先頭に 売買する", [e["text"] for e in app3.buttons]
      == ["売買する", "この話から依頼を作る（テスト）", "会話を終了する"], [e["text"] for e in app3.buttons])
check("値は店の写し（会話）", app3.buttons[0]["spec"] == SHOP_SPEC, app3.buttons[0])
check("会話に入れた記録", "in the conversation with owner 4 at inn 7" in log_text(), log_text())
refresh3(lambda self, *a, **k: "drawn", app3)
check("会話でも2度は入れない", [e["text"] for e in app3.buttons].count("売買する") == 1, app3.buttons)
app3.buttons = talk_buttons("5")
refresh3(lambda self, *a, **k: "drawn", app3)
check("主でない人との会話には入れない", "売買する" not in [e["text"] for e in app3.buttons],
      [e["text"] for e in app3.buttons])
player3.location = shop3
app3.buttons = talk_buttons("1")
refresh3(lambda self, *a, **k: "drawn", app3)
check("店の主との会話は触らない（ゲームが足す）", "売買する" not in [e["text"] for e in app3.buttons],
      [e["text"] for e in app3.buttons])
world_dict3["npcs"].pop("4")
player3.location = inn3
app3.buttons = talk_buttons("4")
refresh3(lambda self, *a, **k: "drawn", app3)
check("素データに無い宿屋の主との会話には入れない", "売買する" not in [e["text"] for e in app3.buttons],
      [e["text"] for e in app3.buttons])
check("例外を出していない（会話）", not ctx.errors, ctx.errors)

print("鍛冶屋の画面と主との会話")
module, ctx = setup()
shop4 = make_facility(ctx, "3", "general_store", "1")
smith4 = make_facility(ctx, "20", "blacksmith", "9")
area4 = Area("5", [shop4, smith4])
world4 = types.SimpleNamespace(name="テスト世界4", areas={"5": area4}, characters={})
world_dict4 = {"areas": {"5": {"nodes": {"0": {"facilities": {"3": {}, "20": {}}}}}},
               "npcs": {"1": {}, "9": {}}}
player4 = types.SimpleNamespace(name="テストプレイヤー", current_area="5", location=smith4)
app4 = types.SimpleNamespace(world=world4, player=player4, world_dict=world_dict4,
                             buttons=[{"text": "装備の強化", "spec": Spec("EquipmentReinforcementStart")},
                                      {"text": "出る", "spec": Spec("MovePhaseManager")},
                                      {"text": "会話する", "spec": Spec("DisplayTalkChoice")}])
refresh4 = ctx.hooks[REFRESH_TARGET]
refresh4(lambda self, *a, **k: "drawn", app4)
check("鍛冶屋の画面の先頭に 売買する", [e["text"] for e in app4.buttons] == ["売買する", "装備の強化", "出る", "会話する"],
      [e["text"] for e in app4.buttons])
check("鍛冶屋の画面に入れた記録", "on the current screen at blacksmith 20" in log_text(), log_text())
app4.buttons = talk_buttons("9")
refresh4(lambda self, *a, **k: "drawn", app4)
check("鍛冶屋の主との会話の先頭に 売買する", app4.buttons[0]["text"] == "売買する",
      [e["text"] for e in app4.buttons])
check("例外を出していない（鍛冶屋）", not ctx.errors, ctx.errors)

print("英語の画面（差し込むボタンの字はゲームの訳の表で引く）")
_languages = types.ModuleType("scripts.languages")
_languages.language = "en"
_languages.tr = lambda text: {"売買する": "Trade"}.get(text, text)
_saved_languages = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = _languages
try:
    app4.buttons = [{"text": "Equipment Upgrade", "spec": Spec("EquipmentReinforcementStart")},
                    {"text": "Leave", "spec": Spec("MovePhaseManager")},
                    {"text": "Talk", "spec": Spec("DisplayTalkChoice")}]
    refresh4(lambda self, *a, **k: "drawn", app4)
    check("英語: 鍛冶屋の画面の先頭に Trade", [e["text"] for e in app4.buttons][0] == "Trade",
          [e["text"] for e in app4.buttons])
    check("英語: 施設の choices の鍵は原文のまま", "売買する" in smith4.choices, list(smith4.choices))
finally:
    if _saved_languages is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = _saved_languages

print("主との会話の LLM（返答の種類に売買を足す）")
TALK = "scripts.llm.llm_manager:conversation_facilitator"
TALK_AFTER = "scripts.llm.llm_manager:conversation_facilitator_after_retrieval"
SMITH_TEXT = ("  - 雑談や質問の場合: casual_responseとして返答を記述。acceptedはnull。\n"
              "  - 装備強化依頼の場合: 装備の強化を請け負う。upgrade_responseとして返答を記述。\n"
              "  - それ以外のあらゆる要求や取引: casual_responseとして返答を記述する。\n")
smith_owner = types.SimpleNamespace(name="テスト鍛冶師")
stranger = types.SimpleNamespace(name="テスト客")
world4.characters = {"9": smith_owner, "1": stranger}
seen_talk = {}


def talk_orig(*args, **kwargs):
    seen_talk["args"], seen_talk["kwargs"] = args, kwargs
    return "reply"


def talk_args(character, response_list=None, text=SMITH_TEXT):
    return ["msgs", {}, player4, character, "世界観", {}, "", [],
            list(response_list or ["casual_response", "upgrade_response"]), [], text, None]


saved_find_app, module.ui.find_app = module.ui.find_app, lambda: app4
try:
    player4.location = smith4
    check("会話の包みを2つ登録", TALK in ctx.hooks and TALK_AFTER in ctx.hooks, sorted(ctx.hooks))
    check("会話の返りはそのまま", ctx.hooks[TALK](talk_orig, *talk_args(smith_owner)) == "reply")
    got = seen_talk["args"]
    check("鍛冶屋の主: 返答の種類に selling_response", got[8] == ["casual_response", "upgrade_response", "selling_response"], got[8])
    check("鍛冶屋の主: 説明の1行を「それ以外」の前に入れる",
          got[10] == SMITH_TEXT.replace("  - それ以外", module.SELLING_LINE + module.SELLS["blacksmith"] + "\n  - それ以外"),
          got[10])
    check("会話に足した記録", "talk: added selling_response to conversation_facilitator with the owner of blacksmith"
          in log_text(), log_text())
    ctx.hooks[TALK](talk_orig, *talk_args(stranger))
    check("主でない人には足さない", seen_talk["args"][8] == ["casual_response", "upgrade_response"]
          and seen_talk["args"][10] == SMITH_TEXT, seen_talk["args"][8])
    after = talk_args(smith_owner)
    del after[9]                       # `_after_retrieval` は negotiate_response_list を受けない
    ctx.hooks[TALK_AFTER](talk_orig, *after)
    check("取り出しの後の会話にも足す", "selling_response" in seen_talk["args"][8]
          and module.SELLING_LINE in seen_talk["args"][9], seen_talk["args"][8:10])
    kw = dict(zip(("messages", "character_life_log", "player", "character_instance"), talk_args(smith_owner)[:4]))
    kw.update(response_list=["casual_response"], response_prompt_instruction=SMITH_TEXT)
    ctx.hooks[TALK](talk_orig, **kw)
    check("名前付きで来ても足す", seen_talk["kwargs"]["response_list"] == ["casual_response", "selling_response"]
          and module.SELLING_LINE in seen_talk["kwargs"]["response_prompt_instruction"], seen_talk["kwargs"])
    ctx.hooks[TALK](talk_orig, *talk_args(smith_owner, ["casual_response", "selling_response"],
                                          SMITH_TEXT + module.SELLING_LINE + "\n"))
    check("既にあれば二重に足さない", seen_talk["args"][8].count("selling_response") == 1
          and seen_talk["args"][10].count("selling_response") == 1, seen_talk["args"][8:11])
    player4.location = shop4
    world4.characters["1"] = stranger
    ctx.hooks[TALK](talk_orig, *talk_args(stranger, ["casual_response", "selling_response"]))
    check("店の主は触らない（ゲームが足す）", seen_talk["args"][10] == SMITH_TEXT, seen_talk["args"][10])
    player4.location = smith4
    smith4.choices = {key: value for key, value in smith4.choices.items() if key != "売買する"}
    ctx.hooks[TALK](talk_orig, *talk_args(smith_owner))
    check("入口を外した施設の主には足さない", "selling_response" not in seen_talk["args"][8], seen_talk["args"][8])
finally:
    module.ui.find_app = saved_find_app
check("説明の文に「それ以外」の行が無ければ末尾に足す",
      module.add_selling(["casual_response"], "  - 雑談", "inn")[1]
      == "  - 雑談\n" + module.SELLING_LINE + module.SELLS["inn"] + "\n")
check("例外を出していない（会話の LLM）", not ctx.errors, ctx.errors)

print("品揃えの傾向")
late_owners = [owner for owner in llm.request_owners() if owner.startswith(module.OWNER + "@prompts:late:")]
check("窓口の後の段に品揃えの頼みの名前で1つ登録", late_owners == [
    module.OWNER + "@prompts:late:shop_additional_item_generator_ordinary,shop_item_generator_ordinary"], late_owners)
prompt ="【指示】\n" + GAME_SENTENCE_1 + "\n【現在地】\nテスト{kind}"
prompt_2 = "【指示】\n" + GAME_SENTENCE_2 + "\n【エリアの構造】"
check("売買の外では差し替えない", rewrite([prompt], "chat") is None)


class Manager:
    def __init__(self, app):
        self.app = app


seen = {}


def make_orig(kind):
    def orig(self, choice_text):
        seen["texts"] = rewrite([prompt.format(kind=kind), prompt_2, "関係の無い頼み"], "chat")
        return "shopping"
    return orig


def shop_at(kind, facility_id="30", owner="8", orig=None):
    facility = make_facility(ctx, facility_id, kind, owner, hooked=False)
    facility.config = {"goods": [{"item_category": {"type": "weapon"}}, {"item_category": {"type": "healing_item"}}]}
    app5 = types.SimpleNamespace(world=world4, player=types.SimpleNamespace(location=facility, current_area="5"))
    seen.clear()
    result = ctx.hooks[SHOP_TARGET]((orig or make_orig)(kind), Manager(app5), "売買する")
    return result, seen.get("texts")


result, texts = shop_at("inn")
check("orig の戻り値をそのまま返す", result == "shopping", result)
check("宿屋: 1文目を料理・飲み物・酒の文へ", GAME_SENTENCE_1 not in texts[0] and "料理・飲み物・酒" in texts[0]
      and "回復薬" in texts[0], texts[0])
check("宿屋: 2文目も差し替える", GAME_SENTENCE_2 not in texts[1] and "料理" in texts[1], texts[1])
check("ほかの文はそのまま", texts[2] == "関係の無い頼み", texts[2])
check("終わりの記録（種類の内訳）", "done at inn 30: rewrites=2 dropped=0 goods=2" in log_text(), log_text())
check("店の名前がプロンプトに載っていたかの記録", "shop name in prompt: yes" in log_text(), log_text())
# 前の版（送り口で `str.replace`）の結果と同じ字（前の版の宿屋の文の写し）
check("日本語: 宿屋の差し替えの結果は前の版と同じ字", texts[0] == prompt.format(kind="inn").replace(
    GAME_SENTENCE_1,
    "ここは宿なので、並べる品は料理・飲み物・酒が中心になる。回復薬も少しだけ置き、ほかの品が少し混じってもよい。"
    "許可されたリストの各段階ごとに、食料か飲み物（酒を含む）の回復アイテムを一つずつ生成する。"
    "それに加えて、この宿で出てきそうな料理・飲み物・酒を自由にいくつか作成し、回復薬も一つか二つ作成する。")
      and texts[1] == prompt_2.replace(
          GAME_SENTENCE_2,
          "ここは宿なので、並べる品は料理・飲み物・酒が中心になる。回復薬も少しだけ置き、ほかの品が少し混じってもよい。"
          "この宿で出てきそうな料理と、飲み物か酒をそれぞれ一つずつ生成する。"), texts)
check("日本語: 武器と防具を作らない一文も前の版と同じ字",
      module.tendency_of("inn", mixed=False) == "ここは宿なので、並べる品は料理・飲み物・酒が中心になる。"
      "回復薬も少しだけ置き、ほかの品が少し混じってもよい。武器と防具は作らない。")
check("終わったら目印を下ろす", rewrite([prompt], "chat") is None)

# 英語のプロンプト（地図の英語の行。exe の定数）。目印の英語の形は手で直した表（`data/prompt_map_fixes.json`）の行で、
# 表にまだ無いときのために検査の中で足す
from instantale_modloader import prompts as prompts_window  # noqa: E402
EN_SENTENCE_1 = ("Always generate one weapon and one piece of armor at the lowest value tier, and also one healing item "
                 "for each tier in the allowed value list. In addition to that, you may freely create several more items.")
EN_SENTENCE_2 = "Always generate one weapon and one piece of armor."
EN_HEAD = ("Right now, the player has executed the trade command.Create the items that the person in front of them "
           "would be likely to offer, appropriate to the current location.")
en_prompt = EN_HEAD + EN_SENTENCE_1 + "\n[Current location]\nテスト{kind}"
en_prompt_2 = EN_HEAD + EN_SENTENCE_2 + "\n【Area structure】"


def en_orig(kind):
    def orig(self, choice_text):
        seen["texts"] = rewrite([en_prompt.format(kind=kind), en_prompt_2], target=SHOP_SEND_EN)
        return "shopping"
    return orig


_fixes = json.loads(json.dumps(prompts_window._tables()[1]))
_fixes.setdefault("en", {}).setdefault("*", {}).update({GAME_SENTENCE_1: EN_SENTENCE_1, GAME_SENTENCE_2: EN_SENTENCE_2})
prompts_window._DATA["fixes"] = _fixes
try:
    _r, texts = shop_at("inn", facility_id="31", orig=en_orig)
finally:
    prompts_window.reset()
EN_INN = ("This is an inn, so the goods should center on food, drinks and liquor. "
          "Keep a few healing potions as well; a few other items may be mixed in.")
check("英語: 宿屋の2文を英語の傾向の文へ", texts == [
    en_prompt.format(kind="inn").replace(EN_SENTENCE_1, EN_INN + " For each tier in the allowed value list, generate one "
                                         "healing item that is food or drink (including liquor). In addition to that, "
                                         "freely create several dishes, drinks and liquors this inn would likely serve, "
                                         "and also create one or two healing potions."),
    en_prompt_2.replace(EN_SENTENCE_2, EN_INN + " Generate one dish and one drink or liquor this inn would likely serve.")],
      texts)
check("英語: 終わりの記録", "done at inn 31: rewrites=2" in log_text() and "inn at shop_item_generator_ordinary@en"
      in log_text(), log_text()[-400:])
check("英語: 武器と防具を作らない一文は空白でつなぐ", module.tendency_of("inn", mixed=False, lang="en")
      == EN_INN + " Do not make weapons or armor.")
check("表に無い言語（zh-Hant・ru）の文は英語", module.tendency_of("blacksmith", lang="zh-Hant")
      == module.tendency_of("blacksmith", lang="en") and module.replacements("inn", lang="ru")
      == module.replacements("inn", lang="en") and module.tendency_of("blacksmith", lang="en").startswith("This is a blacksmith"))
check("日本語の値は lang を省いたときと同じ", module.replacements("specialty_shop", lang="ja")
      == module.replacements("specialty_shop"))

# 足す文は、差し替える文のある送信でだけ聞く。売買では繋ぎ、一括生成では繋がない。
from instantale_modloader import shop_lineup  # noqa: E402
note_calls = []


def counted_note(facility):
    note_calls.append(facility)
    return "部品も並べる。"


shop_lineup.add_note("926_test", ctx, counted_note)
result, texts = shop_at("medical_facility", facility_id="35")
check("売買: 足す文を傾向の後ろに繋ぐ", "部品も並べる。" in texts[0] and "部品も並べる。" in texts[1], texts)
check("売買: 足す文を聞くのは1回", len(note_calls) == 1, len(note_calls))
facility35 = make_facility(ctx, "35", "medical_facility", "8", hooked=False)
facility35.config = {"goods": []}


def plain_orig(self, choice_text):
    seen["texts"] = rewrite(["関係の無い頼み", "別の頼み"], "chat")
    return "shopping"


del note_calls[:]
ctx.hooks[SHOP_TARGET](plain_orig, Manager(types.SimpleNamespace(
    world=world4, player=types.SimpleNamespace(location=facility35, current_area="5"))), "売買する")
check("売買: 差し替える文の無い送信では足す文を聞かない", not note_calls and seen.get("texts") is None,
      (len(note_calls), seen.get("texts")))
_r, texts = shop_at("blacksmith")
check("鍛冶屋: 武器と防具が中心", "武器と防具が中心" in texts[0] and GAME_SENTENCE_1 not in texts[0], texts[0])
check("鍛冶屋: 混入は可と頼む", "混じってもよい" in texts[0], texts[0])
_r, texts = shop_at("medical_facility")
check("診療所: 回復薬・ポーション・薬", "回復薬・ポーション・薬" in texts[0], texts[0])
_r, texts = shop_at("specialty_shop")
check("専門店: 看板に合う品", "店の名前と説明に合う" in texts[0] and "看板に合う品を二つ" in texts[1], texts)
_r, texts = shop_at("general_store")
check("雑貨屋: 幅広く", "幅広く" in texts[0] and GAME_SENTENCE_1 not in texts[0], texts[0])
check("雑貨屋: 2文目はゲームのまま", texts[1] == prompt_2, texts[1])
_r, texts = shop_at("guild")
check("店でない施設は差し替えない", texts is None, texts)
_r, texts = shop_at("blacksmith", facility_id="mod:331_facility_investment:smith")
check("MOD の施設は差し替えない", texts is None, texts)

print("世界の一括生成の店の仕事")
BULK_TARGET = "scripts.world_bulk_backend:GameGenerationBackend.generate"
bulk_world = {"areas": {"0": {"nodes": {"0": {"facilities": {
    "5": {"name": "テスト診療所", "facility_type": "medical_facility", "owner": "8", "config": {}},
    "6": {"name": "テスト役場", "facility_type": "administrative_office", "owner": "9", "config": {}}}}}}}}


def bulk_orig(kind):
    def orig(self, task, world):
        seen["texts"] = rewrite([prompt.format(kind=kind), prompt_2], "chat")
        world["areas"]["0"]["nodes"]["0"]["facilities"][task.ids[2]]["config"]["goods"] = [
            {"item_category": {"type": "healing_item"}}]
        return "made"
    return orig


seen.clear()
del note_calls[:]
task = types.SimpleNamespace(kind="shop", ids=("0", "0", "5", 1), label="テスト診療所 (1/3)")
result = ctx.hooks[BULK_TARGET](bulk_orig("診療所"), object(), task, bulk_world)
check("一括生成: orig の戻り値をそのまま返す", result == "made", result)
check("一括生成: 診療所の傾向へ差し替える", "回復薬・ポーション・薬" in (seen.get("texts") or [""])[0], seen)
check("一括生成: 足す文は繋がず、聞きもしない",
      "部品も並べる。" not in "".join(seen.get("texts") or []) and not note_calls, (seen, len(note_calls)))
shop_lineup.withdraw_note("926_test")
check("一括生成: 終わりの記録", "bulk done at medical_facility 5 'テスト診療所 (1/3)': rewrites=2 dropped=0 goods=1" in log_text(),
      log_text())
check("一括生成: 終わったら目印を下ろす", rewrite([prompt], "chat") is None)
seen.clear()
ctx.hooks[BULK_TARGET](bulk_orig("役場"), object(), types.SimpleNamespace(kind="shop", ids=("0", "0", "6", 1)), bulk_world)
check("一括生成: 店でない施設は差し替えない", seen.get("texts") is None, seen)
seen.clear()
ctx.hooks[BULK_TARGET](lambda self, task, world: "npc", object(), types.SimpleNamespace(kind="npc", ids=("3",)), bulk_world)
check("一括生成: 店の仕事でなければ触らない", seen.get("texts") is None and not ctx.errors, (seen, ctx.errors))

print("合わない武器・防具（設定 MIXED_GEAR）")
ITEM_TARGET = "__main__:ShoppingStartManagerRemake.generate_item_in_shopping"
made = []


def gear_orig(kind):
    def orig(self, choice_text):
        seen["texts"] = rewrite([prompt.format(kind=kind), prompt_2], "chat")
        hook = ctx.hooks[ITEM_TARGET]
        for name, cat in (("剣", "weapon"), ("胸当て", "wearable"), ("煮込み", "healing_item"), ("鉄くず", "material")):
            hook(lambda s, item_data, *a, **k: made.append(item_data["item_name"]), self,
                 {"item_name": name, "item_category": {"type": cat}}, None, 1)
        return "shopping"
    return orig


def gear_shop(kind):
    facility = make_facility(ctx, "40", kind, "8", hooked=False)
    facility.config = {}
    app6 = types.SimpleNamespace(world=world4, player=types.SimpleNamespace(location=facility, current_area="5"))
    seen.clear()
    del made[:]
    ctx.hooks[SHOP_TARGET](gear_orig(kind), Manager(app6), "売買する")
    return facility


check("既定は混ぜる", module.MIXED_GEAR is True)
gear_shop("inn")
check("既定: 宿屋でも武器・防具を作る", made == ["剣", "胸当て", "煮込み", "鉄くず"], made)
check("既定: 作らないとは頼まない", "武器と防具は作らない" not in seen["texts"][0], seen["texts"][0])
module.MIXED_GEAR = False
inn6 = gear_shop("inn")
check("切: 宿屋は武器と防具を作らないと頼む", "武器と防具は作らない" in seen["texts"][0]
      and "武器と防具は作らない" in seen["texts"][1], seen["texts"])
check("切: 宿屋で返ってきた武器・防具は作らない（素材は残す）", made == ["煮込み", "鉄くず"], made)
check("切: 外した記録", "dropped '剣' (weapon) at inn 40" in log_text() and "dropped=2" in log_text(), log_text())
TEMPLATE_TARGET = "__main__:ShoppingStartManagerRemake.set_item_from_world_data"
keeper = types.SimpleNamespace(inventory=types.SimpleNamespace(inventory={"old": types.SimpleNamespace(name="前の剣", item_type="weapon")}))


def template_orig(kind):
    def orig(self, choice_text):
        def lay(s, shop_owner_instance, next_tier):
            stock = shop_owner_instance.inventory.inventory
            for key, name, cat in (("n1", "短剣", "weapon"), ("n2", "胸当て", "wearable"), ("n3", "薬草", "healing_item")):
                stock[key] = types.SimpleNamespace(name=name, item_type=cat)
        ctx.hooks[TEMPLATE_TARGET](lay, self, keeper, 1)
        return "shopping"
    return orig


def template_shop(kind):
    facility = make_facility(ctx, "41", kind, "8", hooked=False)
    facility.config = {}
    app7 = types.SimpleNamespace(world=world4, player=types.SimpleNamespace(location=facility, current_area="5"))
    keeper.inventory.inventory = {"old": types.SimpleNamespace(name="前の剣", item_type="weapon")}
    ctx.hooks[SHOP_TARGET](template_orig(kind), Manager(app7), "売買する")
    return sorted(keeper.inventory.inventory)


check("切: 雛形から並べた武器・防具も外す（前からの品は残す）", template_shop("medical_facility") == ["n3", "old"],
      template_shop("medical_facility"))
check("切: 雛形から外した記録", "dropped '短剣' (weapon) from the stock template at medical_facility 41" in log_text(),
      log_text())
check("切: 鍛冶屋の雛形は外さない", template_shop("blacksmith") == ["n1", "n2", "n3", "old"], keeper.inventory.inventory)

# 棚が空から並べた回（初めて開いた店）で武器・防具を外したら、傾向の品を 2〜6 品足す。
asked_fill = []


def fake_ask(ctx_, manager, messages, **kw):
    asked_fill.append(messages[0]["content"])
    return {"items": [
        {"item_name": "足した薬", "description": "", "item_type": "healing_item", "item_sub_type": "medicine",
         "value": 99, "item_appearance": "a jar", "rarity": "common"},
        {"item_name": "足した剣", "description": "", "item_type": "weapon", "item_sub_type": "small",
         "value": 30, "item_appearance": "a sword", "rarity": "common"},
        {"item_name": "足した札", "description": "", "item_type": "consumable", "item_sub_type": "nope",
         "value": "x", "item_appearance": "a charm", "rarity": "odd"},
        {"item_name": "足した茶", "description": "", "item_type": "healing_item", "item_sub_type": "drink",
         "value": 20, "item_appearance": "tea", "rarity": "rare"},
        {"item_name": "足した包帯", "description": "", "item_type": "utility", "item_sub_type": "tool",
         "value": 20, "item_appearance": "bandage", "rarity": "common"},
        {"item_name": "足した軟膏", "description": "", "item_type": "healing_item", "item_sub_type": "medicine",
         "value": 20, "item_appearance": "salve", "rarity": "common"}]}


built = []


def fill_shop(kind, start_empty=True):
    facility = make_facility(ctx, "42", kind, "8", hooked=False)
    facility.config = {"goods": [{"value": 31, "stock_tier": 1, "item_type": "weapon"}, {"value": 33, "stock_tier": 1, "item_type": "healing_item", "name": "雛形の湿布"}, {"value": 50, "stock_tier": 2}]}
    stock = {} if start_empty else {"old": types.SimpleNamespace(name="前の薬", item_type="healing_item")}

    def maker(*fields):
        built.append(fields)
        fields[-1].inventory.inventory["m{}".format(len(built))] = types.SimpleNamespace(name=fields[0], item_type=fields[2])
    app8 = types.SimpleNamespace(world=world4, player=types.SimpleNamespace(location=facility, current_area="5"),
                                 generate_item_from_item_data=maker)
    keeper.inventory.inventory = stock

    def orig(self, choice_text):
        def lay(s, shop_owner_instance, next_tier):
            for key, name, cat in (("n1", "短剣", "weapon"), ("n3", "薬草", "healing_item")):
                shop_owner_instance.inventory.inventory[key] = types.SimpleNamespace(name=name, item_type=cat)
        ctx.hooks[TEMPLATE_TARGET](lay, self, keeper, 1)
        return "shopping"
    del asked_fill[:]
    del built[:]
    ctx.hooks[SHOP_TARGET](orig, Manager(app8), "売買する")


saved_ask, saved_structure, saved_randint = llm.ask, llm.create_structure, module.random.randint
llm.ask = fake_ask
llm.create_structure = lambda *a, **k: object()
module.random.randint = lambda lo, hi: hi
try:
    fill_shop("medical_facility")
    names = sorted(item.name for item in keeper.inventory.inventory.values())
    check("足す: 初めての棚で武器を外したら傾向の品を足す", "足した薬" in names and "足した茶" in names and "短剣" not in names, names)
    check("足す: 頼みは 2〜6 の上限の数・段の値・傾向・棚の品", asked_fill and "あと6個" in asked_fill[0]
          and "[31, 33, 31, 33, 31, 33]" in asked_fill[0] and "回復薬・ポーション" in asked_fill[0]
          and "武器と防具は作らない" in asked_fill[0] and "雛形の湿布" in asked_fill[0], asked_fill)
    check("足す: 頼みの語彙に武器・防具が無い", asked_fill and "weapon:" not in asked_fill[0] and "wearable:" not in asked_fill[0])
    check("足す: 返ってきた武器は作らない", all(f[2] != "weapon" for f in built), built)
    check("足す: 外れた値は寄せる（価値 1〜76・段の値・細分・希少度）",
          built[0][4] == 76 and built[1][3] == "food" and built[1][4] == 31 and built[1][6] == "common", built)
    check("足す: 記録", "filled 5 of 6 item(s) at medical_facility 42" in log_text(), log_text())
    fill_shop("medical_facility", start_empty=False)
    check("足す: 前から品のある棚には足さない", asked_fill == [] and built == [], (asked_fill, built))
    module.MIXED_GEAR = True
    fill_shop("medical_facility")
    check("足す: 混ぜる設定なら足さない", asked_fill == [] and built == [], (asked_fill, built))
    module.MIXED_GEAR = False
    fill_shop("medical_facility")
    check("足す: 日本語の頼みは「日本語で」のまま・言語の指示なし",
          asked_fill and "- item_name: 日本語で。" in asked_fill[0] and "- description: 日本語で1〜2文。" in asked_fill[0]
          and llm.language_rule("en") not in asked_fill[0], asked_fill)
    from instantale_modloader import i18n  # noqa: E402
    with i18n.override("en"):
        fill_shop("medical_facility")
        check("英語: 足す頼みは名前と説明を英語で書かせる", asked_fill and "- item_name: 英語で。" in asked_fill[0]
              and "- description: 英語で1〜2文。" in asked_fill[0], asked_fill)
        check("英語: 足す頼みの末尾に出力の言語の指示", asked_fill and asked_fill[0].endswith(llm.language_rule("en")), asked_fill)
        tidy_name = "A" * 70
        saved_fake = fake_ask
        llm.ask = lambda *a, **k: (asked_fill.append(a[2][0]["content"]), {"items": [
            {"item_name": tidy_name, "description": "", "item_type": "healing_item", "item_sub_type": "medicine",
             "value": 20, "item_appearance": "a jar", "rarity": "common"}]})[1]
        fill_shop("medical_facility")
        names = [item.name for item in keeper.inventory.inventory.values()]
        check("英語: 品の名前は 80 字まで残す（日本語の 40 字で切らない）", tidy_name in names, names)
        llm.ask = saved_fake
finally:
    llm.ask, llm.create_structure, module.random.randint = saved_ask, saved_structure, saved_randint
gear_shop("medical_facility")
check("切: 診療所も外す", made == ["煮込み", "鉄くず"], made)
gear_shop("blacksmith")
check("切: 鍛冶屋は外さない", made == ["剣", "胸当て", "煮込み", "鉄くず"], made)
gear_shop("specialty_shop")
check("切: 専門店は外さない（看板が武器のこともある）", made == ["剣", "胸当て", "煮込み", "鉄くず"], made)
from instantale_modloader import shop_lineup  # noqa: E402
check("切: 窓口が宿屋の武器・防具を並べない種類として出す", shop_lineup.excluded_of(inn6) == ("weapon", "wearable"),
      shop_lineup.excluded_of(inn6))
check("切: 窓口の傾向にも一文が入る", "武器と防具は作らない" in (shop_lineup.lineup_of(inn6)[0] or ""))
module.MIXED_GEAR = True
check("入: 雛形の武器・防具も外さない", template_shop("medical_facility") == ["n1", "n2", "n3", "old"], keeper.inventory.inventory)
check("入: 窓口は並べない種類を出さない", shop_lineup.excluded_of(inn6) == (), shop_lineup.excluded_of(inn6))
check("例外を出していない（武器・防具）", not ctx.errors, ctx.errors)

print("窓口 shop_lineup")
from instantale_modloader import shop_lineup  # noqa: E402
inn5 = make_facility(ctx, "31", "inn", "8", hooked=False)
text, by = shop_lineup.lineup_of(inn5)
check("宿屋の傾向を出す", text == module.LINEUPS["inn"]["tendency"] and by == "340_shop_lineup", (text, by))
check("店でない施設には口を出さない", shop_lineup.lineup_of(make_facility(ctx, "32", "guild", "8", hooked=False)) == (None, None))

print("窓口 shop_lineup の足す文")
from instantale_modloader import ui  # noqa: E402
medic = make_facility(ctx, "33", "medical_facility", "8", hooked=False)
shop_lineup.add_note("926_test", ctx, lambda f: "部品も並べる。" if ui.facility_type_of(f) == "medical_facility" else None)
shop_lineup.add_note("927_test", ctx, lambda f: (_ for _ in ()).throw(RuntimeError("boom")))
check("足す文: 診療所だけ", shop_lineup.notes_of(medic) == "部品も並べる。" and shop_lineup.notes_of(inn5) == "",
      (shop_lineup.notes_of(medic), shop_lineup.notes_of(inn5)))
text, by = shop_lineup.lineup_of(medic)
check("足す文: lineup_of の返り値には入れない（読む側が notes_of で繋ぐ）",
      text == module.LINEUPS["medical_facility"]["tendency"], text)
shop_lineup.add_note("928_test", ctx, lambda f: "義肢も並べる" if ui.facility_type_of(f) == "medical_facility" else None)
check("足す文: 句点で終わらない文には「。」を足す", shop_lineup.notes_of(medic) == "部品も並べる。義肢も並べる。",
      shop_lineup.notes_of(medic))
shop_lineup.withdraw_note("928_test")
shop_lineup.add_note("929_test", ctx, lambda f: ("Also parts" if shop_lineup.note_language() == "en" else None)
                     if ui.facility_type_of(f) == "medical_facility" else None)
check("足す文: lang を渡すと聞いている間 note_language がその言語で、英語は頭に空白と「.」",
      shop_lineup.notes_of(medic, lang="en").endswith(" Also parts.") and shop_lineup.note_language() == "ja"
      and shop_lineup.notes_of(medic) == "部品も並べる。", shop_lineup.notes_of(medic, lang="en"))
shop_lineup.withdraw_note("929_test")
check("足す文: 傾向の無い店は (None, None) のまま",
      shop_lineup.lineup_of(make_facility(ctx, "34", "guild", "8", hooked=False)) == (None, None))
pairs = module.replacements("medical_facility", notes=shop_lineup.notes_of(medic))
check("足す文: 340 の差し替えの文にも繋ぐ", pairs and all("部品も並べる。" in new for _old, new in pairs), pairs)
check("足す文: 投げた登録は数えない", shop_lineup.note_owners() == ["926_test", "927_test"]
      and shop_lineup.notes_of(medic) == "部品も並べる。")
shop_lineup.withdraw_note("927_test")
shop_lineup.withdraw_note("926_test")
check("足す文: 下げたら足さない", shop_lineup.notes_of(medic) == "")
check("例外を出していない（最後）", not ctx.errors, ctx.errors)
shop_lineup.reset()

print("英語の世界（店の鍵は Trade、主の説明の文は英語）")
EN_OTHER = "  - For any other request or deal: write the reply in casual_response.\n"
EN_TABLE = {
    "売買する": {"ja": "売買する", "en": "Trade"},
    "出る": {"ja": "出る", "en": "Leave"},
    module.OTHER_LINES[0]: {"ja": module.OTHER_LINES[0], "en": EN_OTHER},
}
_en_languages = types.SimpleNamespace(
    language="en", tr=lambda text: EN_TABLE.get(text, {}).get("en", text),
    translate_dict=EN_TABLE, pattern_dict=[])
_saved_languages = sys.modules.get("scripts.languages")
sys.modules["scripts.languages"] = _en_languages
i18n.reset()
try:
    module, ctx = setup()
    en_shop = make_facility(ctx, "3", "general_store", "1", hooked=False)
    en_shop.choices = {"Trade": SHOP_SPEC, "Leave": MOVE_SPEC}
    ctx.hooks[FACILITY_INIT](lambda self, *a, **k: None, en_shop, None, None, {})
    en_inn = make_facility(ctx, "7", "inn", "4", hooked=False)
    en_inn.choices = {"Leave": MOVE_SPEC}
    ctx.hooks[FACILITY_INIT](lambda self, *a, **k: None, en_inn, None, None, {})
    check("英語: 宿屋の先頭に店と同じ鍵 Trade", list(en_inn.choices) == ["Trade", "Leave"], en_inn.choices)
    check("英語: 値は店の写し", en_inn.choices.get("Trade") == SHOP_SPEC, en_inn.choices)
    check("英語: 写した鍵の記録", "entry: copied 'Trade'" in log_text(), log_text())
    check("英語: 店は触らない", list(en_shop.choices) == ["Trade", "Leave"], en_shop.choices)
    en_smith = make_facility(ctx, "12", "blacksmith", "7", hooked=False)
    en_smith.choices = {"Trade": SHOP_SPEC, "Leave": MOVE_SPEC}
    ctx.hooks[FACILITY_INIT](lambda self, *a, **k: None, en_smith, None, None, {})
    check("英語: 既に Trade のある施設には二重に足さない", list(en_smith.choices) == ["Trade", "Leave"], en_smith.choices)
    with i18n.override("en"):
        en_text = ("  - For small talk or questions: write the reply in casual_response.\n"
                   "  - For upgrade requests: write the reply in upgrade_response.\n" + EN_OTHER)
        kinds, text, changed = module.add_selling(["casual_response"], en_text, "blacksmith", llm.prompt_language())
        check("英語: 返答の種類に selling_response", changed and kinds == ["casual_response", "selling_response"], kinds)
        check("英語: 英語の1行を「For any other request」の行の前に入れる",
              text == en_text.replace(EN_OTHER, "  - For trade offers: write the reply in selling_response."
                                      " This smithy sells weapons and armor, and also buys items from customers."
                                      "\n" + EN_OTHER), text)
        check("英語: 英語の説明の文に日本語の行を入れない", module.SELLING_LINE not in text, text)
    check("日本語のプロンプトには日本語の行（言語の引数が ja）",
          module.add_selling(["casual_response"], SMITH_TEXT, "blacksmith", "ja")[1]
          == SMITH_TEXT.replace("  - それ以外", module.SELLING_LINE + module.SELLS["blacksmith"] + "\n  - それ以外"))
    check("例外を出していない（英語の世界）", not ctx.errors, ctx.errors)
finally:
    if _saved_languages is None:
        sys.modules.pop("scripts.languages", None)
    else:
        sys.modules["scripts.languages"] = _saved_languages
    i18n.reset()
    shop_lineup.reset()

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("OK")
