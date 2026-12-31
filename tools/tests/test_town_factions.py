# -*- coding: utf-8 -*-
"""339_town_factions をゲーム抜きで通す。

    python tools/tests/test_town_factions.py

確認するもの:

  規則     … 点数と段の対応／根拠の照合（空白と括弧を無視・短すぎる根拠は認めない）
             ／台帳を組む（根拠の無い勢力・街・関係は捨てる・勢力が2つ未満なら作らない・平和な世界の下限）
             ／初回の判定を点数に起こす（呼び名は判定した段のときだけ）／会話の判定（1日1回・敵対する勢力へ響く）
             ／情勢（1段まで・設定の関係は2回押されて動く・逆向きで数え直す・平和な世界の下限）
  材料     … 街だけを拾う・素の案内文と周辺の土地の文を入れる・338 の出来事を「前回から」で読む
  流れ     … 世界ごとに有効にするまで何もしない／読み込みで台帳を作る（抽出 → 初回の判定）
             ／勢力が1つの世界では作らず、読み込みのたびに作り直さない
             ／会話の構え（相手の名簿の街の勢力・仲間には足さない・中立には足さない）と情勢の噂
             ／要約に相乗りして見られ方を動かす（337 と同じ要約に2本乗っても送信は1回）
             ／338 の出来事を片付けると、依頼の中身の判定で勢力ごとに上がる・下がる（答えが無ければ次の日数送りで聞き直す）
             ／日数が進み、間隔が来たら情勢を進める
"""
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import types

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test"))
STATE_DIR = os.path.join(OUT_DIR, "state_town_factions")

if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import (durations, factions, hudicons, llm, loads, modfacility, modnpc,  # noqa: E402
                                  quest_ends, talk_summary, ui)


MOD_DIR, MOD = find_mod("_town_factions")
MOD_NAME = "town_factions_mod"
#: 英語の世界のゲームが呼ぶ要約の関数。要約の窓口はリクエストの言語（`talk["lang"]`）をこのモジュールの言語で渡す
EN_RESOLVER_TARGET = "scripts.llm.english.llm_manager:conversation_resolver"
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load_package():
    for name in list(sys.modules):
        if name == MOD_NAME or name.startswith(MOD_NAME + "."):
            sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(
        MOD_NAME, MOD, submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[MOD_NAME] = module
    spec.loader.exec_module(module)
    return module


module = load_package()
rules = sys.modules[MOD_NAME + ".rules"]
material = sys.modules[MOD_NAME + ".material"]
view = sys.modules[MOD_NAME + ".view"]

# ================================================================ 規則
print("[規則] 点数と段")
check("段の境目", [rules.standing_stage(s) for s in (-100, -61, -60, -21, -20, 19, 20, 59, 60, 100)]
      == [-2, -2, -1, -1, 0, 0, 1, 1, 2, 2])
check("数を均す", [rules.to_int(v, -2, 2) for v in (5, "-1", "+2", "1.0", None, True, float("nan"))]
      == [2, -1, 2, 1, None, None, None])

print("[規則] 根拠の照合")
MATERIAL = "白の教団は遺物を罪の証として排除する。\n灰の結社は 古代文明を崇拝し、白の教団と敵対する。"
check("原文にあれば通る", rules.evidence_ok("遺物を罪の証として排除", MATERIAL))
check("空白と括弧は無視する", rules.evidence_ok("「灰の結社は古代文明を崇拝し」", MATERIAL))
check("原文に無ければ落とす", not rules.evidence_ok("白の教団は世界を支配している", MATERIAL))
check("短すぎる根拠は認めない", not rules.evidence_ok("灰の結", MATERIAL)
      and rules.evidence_ok("灰の結社", MATERIAL))
check("途中を省いた根拠は切れ目ごとに照合する",
      rules.evidence_ok("白の教団は...古代文明を崇拝し", MATERIAL)
      and rules.evidence_ok("灰の結社は… 白の教団と敵対する。", MATERIAL)
      and not rules.evidence_ok("白の教団は...世界を支配している", MATERIAL))
check("短い語をつないだ根拠は認めない", not rules.evidence_ok("白の...敵対", MATERIAL)
      and not rules.evidence_ok("...", MATERIAL))

print("[規則] 台帳を組む")
EXTRACTED = {
    "factions": [
        {"name": "白の教団", "kind": "宗教組織", "note": "遺物を罪とみなす", "evidence": "遺物を罪の証として排除"},
        {"name": "灰の結社", "kind": "結社", "note": "古代を崇める", "evidence": "古代文明を崇拝し"},
        {"name": "魔王軍", "kind": "軍", "note": "", "evidence": "魔王軍が北に攻めてくる"}],
    "towns": [{"town_id": "1", "faction": "灰の結社", "evidence": "灰の結社は古代文明を崇拝し"},
              {"town_id": "0", "faction": "灰の結社", "evidence": "古代文明を崇拝し"},
              {"town_id": "7", "faction": "白の教団", "evidence": "白の教団は遺物を罪"},
              {"town_id": "9", "faction": "白の教団", "evidence": "白の教団は遺物を罪"},
              {"town_id": "4", "faction": "工房", "evidence": "白の教団は遺物を罪"},
              {"town_id": "8", "faction": "白の教団", "evidence": "どこにも無い文章です"}],
    "relations": [{"a": "白の教団", "b": "灰の結社", "stage": -2, "evidence": "白の教団と敵対する"}],
    "peaceful": "false"}
EXTRACTED["factions"].append({"name": "東の街の支配勢力", "kind": "組み立てた名前", "note": "",
                              "evidence": "遺物を罪の証として排除"})
ledger, dropped = rules.build_ledger(EXTRACTED, MATERIAL, ["0", "1", "4", "7", "8"], day=100)
check("設定に無い呼び名の勢力は捨てる", any("東の街の支配勢力" in d and "name" in d for d in dropped), dropped)
EXTRACTED["factions"].pop()
STAND_IN = MATERIAL + "\n冒険者の代わりに、端末で依頼を請ける契約屋がいる。契約屋の組合は白の教団と取引する。"
row = {"name": "契約屋", "kind": "", "note": "", "evidence": "端末で依頼を請ける契約屋がいる"}
_l, dropped2 = rules.build_ledger(dict(EXTRACTED, factions=EXTRACTED["factions"] + [row]), STAND_IN,
                                  ["1"], day=1)
check("冒険者に当たる人々は勢力にしない", any("契約屋" in d and "adventurers" in d for d in dropped2)
      and [f["name"] for f in _l["factions"]] == ["白の教団", "灰の結社"], dropped2)
check("冒険者と同じ文でなければ落とさない", not rules.is_adventurer_stand_in("白の教団", STAND_IN))
GUILD = "谷の中心地で、ギルド『氷の輪』の支部が置かれ、冒険者と交易隊の宿場を兼ねる。"
check("名前の付いた冒険者ギルドは勢力にしない", rules.is_adventurer_stand_in("氷の輪", GUILD))
check("冒険者の無い文のギルドは落とさない",
      not rules.is_adventurer_stand_in("金秤", "商人ギルド『金秤』が港を仕切る。"))
GENERAL = MATERIAL + "\n裏通りでは金貸しが幅をきかせる。"
row = {"name": "金貸し", "name_type": "一般", "kind": "", "note": "", "evidence": "裏通りでは金貸しが幅をきかせる"}
_l, dropped3 = rules.build_ledger(dict(EXTRACTED, factions=EXTRACTED["factions"] + [row]), GENERAL,
                                  ["1"], day=1)
check("一般の呼び名は勢力にしない", any("金貸し" in d and "general" in d for d in dropped3)
      and [f["name"] for f in _l["factions"]] == ["白の教団", "灰の結社"], dropped3)
check("根拠の無い勢力は捨てる", [f["name"] for f in ledger["factions"]] == ["白の教団", "灰の結社"]
      and any("魔王軍" in d for d in dropped), (ledger["factions"], dropped))
check("街の勢力（知らない街・知らない勢力・根拠の無い街は捨てる）",
      ledger["towns"] == {"1": {"faction": "f2", "evidence": "灰の結社は古代文明を崇拝し"},
                          "7": {"faction": "f1", "evidence": "白の教団は遺物を罪"}}, ledger["towns"])
check("勢力の名前の無い根拠の街は捨てる", any(d.startswith("town 0:") and "does not name" in d
                                            for d in dropped), dropped)
NAMED = MATERIAL + "\n土地F2と土地F3を治める「灰の結社」は、秩序を重んじる。\n東の港町土地F7は霧に包まれている。"
by_town = dict(EXTRACTED, towns=[
    {"town_id": "2", "faction": "灰の結社", "evidence": "東の港町土地F7は霧に包まれている"},
    {"town_id": "3", "faction": "灰の結社", "evidence": "東の港町土地F7は霧に包まれている"},
    {"town_id": "5", "faction": "白の教団", "evidence": "東の港町土地F7は霧に包まれている"}])
named, dropped4 = rules.build_ledger(by_town, NAMED, ["2", "3", "5"], day=1,
                                     town_names={"2": "土地F2", "3": "土地F3", "5": "土地F7"})
check("根拠に勢力の名前が無くても、設定に勢力と街を1文で結ぶ文があればそれを根拠にする",
      named["towns"].get("2") == {"faction": "f2",
                                  "evidence": "土地F2と土地F3を治める「灰の結社」は、秩序を重んじる"}
      and named["towns"].get("3", {}).get("faction") == "f2", (named["towns"], dropped4))
check("勢力と街を結ぶ文が無ければ、今までどおり捨てる",
      "5" not in named["towns"] and any(d.startswith("town 5:") and "does not name" in d
                                        for d in dropped4), dropped4)
check("街の名前が渡されなければ救わない（今までの形）",
      rules.build_ledger(by_town, NAMED, ["2", "3", "5"], day=1)[0]["towns"] == {})
check("1字の名前では文を探さない", rules.sentence_naming(NAMED, "灰の結社", "カ") is None)
by_name = dict(by_town, towns=[dict(row, town_id=name) for row, name in
                               zip(by_town["towns"], ("土地F2", "土地F3", "地図に無い街"))])
named3, _d3 = rules.build_ledger(by_name, NAMED, ["2", "3", "5"], day=1,
                                 town_names={"2": "土地F2", "3": "土地F3", "5": "土地F7"})
check("街を名前で返しても id に引く（知らない名前は捨てる）",
      sorted(named3["towns"]) == ["2", "3"], named3["towns"])
check("id と名前のどちらでもない街は引かない",
      rules.town_id_of("9", {"2"}, {"2": "土地F2"}) is None and rules.town_id_of("", {"2"}, {"2": ""}) is None)
reworded = dict(EXTRACTED, towns=[
    {"town_id": "2", "faction": "灰の結社", "evidence": "土地F2は結社の支配下にある"},
    {"town_id": "5", "faction": "灰の結社", "evidence": "土地F7は結社の支配下にある"}])
named2, dropped5 = rules.build_ledger(reworded, NAMED, ["2", "5"], day=1,
                                      town_names={"2": "土地F2", "5": "土地F7"})
check("言い換えた根拠でも、勢力と街を1文で結ぶ文があれば救う",
      named2["towns"].get("2", {}).get("faction") == "f2" and "5" not in named2["towns"]
      and any(d == "town 5: evidence not found" for d in dropped5), (named2["towns"], dropped5))
check("設定の関係", ledger["relations"]["f1|f2"]["stage"] == -2
      and ledger["relations"]["f1|f2"]["from_setting"], ledger["relations"])
check("見られ方は中立から", all(r["score"] == 0 for r in ledger["standing"].values()))
check("作った日", ledger["made_day"] == 100 and ledger["status"] == rules.READY)
peaceful = dict(EXTRACTED, peaceful="true")
check("平和な世界は緊張より下げない",
      rules.build_ledger(peaceful, MATERIAL, ["1"], day=1)[0]["relations"]["f1|f2"]["stage"] == -1)
one = {"factions": EXTRACTED["factions"][:1], "towns": [], "relations": []}
lone, _ = rules.build_ledger(one, MATERIAL, ["1"], day=1)
check("勢力が1つなら作らない", lone["status"] == rules.NONE and not lone["factions"], lone)

print("[規則] 初回の判定")
rules.apply_initial_standing(ledger, {"standings": [
    {"faction": "白の教団", "stage": -2, "title": "異端の拾い屋", "reason": "白の教団の街で追われている"},
    {"faction": "灰の結社", "stage": 0, "title": "使い走り", "reason": "特になし"},
    {"faction": "知らない勢力", "stage": 2, "title": "x", "reason": "x"}]})
check("段の真ん中の点数", ledger["standing"]["f1"]["score"] == -80
      and ledger["standing"]["f2"]["score"] == 0, ledger["standing"])
check("中立には呼び名を持たせない", ledger["standing"]["f2"]["title"] == "")
check("段階の名前は呼び名にしない", rules.title_of({"title": "盟友"}) == ""
      and rules.title_of({"title": " 異端の拾い屋 "}) == "異端の拾い屋")
stance = rules.stance_text(ledger, "f1", "検査の主人公")
check("構えの文と呼び名", "白の教団に属する者" in stance and "敵とみなして" in stance
      and "「異端の拾い屋」" in stance, stance)
check("中立には構えを足さない", rules.stance_text(ledger, "f2", "検査の主人公") == "")
ledger["standing"]["f1"]["score"] = -40
check("段が変われば呼び名は外す", "異端の拾い屋" not in rules.stance_text(ledger, "f1", "検査の主人公")
      and "信用していない" in rules.stance_text(ledger, "f1", "検査の主人公"))

print("[規則] 会話の判定")
ledger["standing"]["f1"]["score"] = 0
moves = rules.plan_talk(ledger, "f2", 2, gain_per_step=5, loss_per_step=8, gained_today=False)
check("上がる（敵対する勢力から半分引く）", moves == [("f2", 0, 10, "gain"), ("f1", 0, -5, "echo")], moves)
check("今日はもう上げた", rules.plan_talk(ledger, "f2", 1, gain_per_step=5, loss_per_step=8,
                                         gained_today=True) == [("f2", 0, 0, "daily")])
check("下がる方は響かない", rules.plan_talk(ledger, "f2", -2, gain_per_step=5, loss_per_step=8,
                                           gained_today=True) == [("f2", 0, -16, "loss")])
check("0 は動かない", rules.plan_talk(ledger, "f2", 0, gain_per_step=5, loss_per_step=8,
                                      gained_today=False) == [])
ledger["standing"]["f2"]["score"] = 98
check("上限で止まる", rules.plan_gain(ledger, "f2", 10)[0] == ("f2", 98, 100, "gain"))

print("[規則] 手配と敵対の上限")
cap_book = {"factions": [{"id": "f1"}, {"id": "f2"}],
            "towns": {"0": {"faction": "f1"}, "1": {"faction": "f2"}},
            "relations": {"f1|f2": {"stage": -2}},
            "standing": {"f1": {"score": -40}, "f2": {"score": 0}}}
check("上がる先の上限（手配なし・手配・手配度 -40 以下）",
      [rules.gain_ceiling(cap_book, "f1", laws) for laws in ({"0": 10}, {"0": -39}, {"0": -40}, {})]
      == [100, -21, -61, 100])
moves = rules.plan_talk(cap_book, "f1", 2, gain_per_step=15, loss_per_step=8, gained_today=False,
                        ceiling=rules.gain_ceiling(cap_book, "f1", {"0": -5}))
check("手配されていれば緊張の上端で止まり、響きは上がった分から", moves
      == [("f1", -40, -21, "gain"), ("f2", 0, -10, "echo")], moves)
cap_book["standing"]["f1"]["score"] = -21
check("上限にいれば動かない（響きも無い）",
      rules.plan_gain(cap_book, "f1", 10, ceiling=-21) == [("f1", -21, -21, "capped")])
cap_book["standing"]["f1"]["score"] = -76
rules.apply_moves(cap_book, rules.plan_talk(cap_book, "f1", -1, gain_per_step=5, loss_per_step=8,
                                            gained_today=False))
check("-81 以下で敵対が外れない印", cap_book["standing"]["f1"]["score"] == -84
      and cap_book["standing"]["f1"].get("locked") and not cap_book["standing"]["f2"].get("locked"))
rules.apply_moves(cap_book, rules.plan_gain(cap_book, "f1", 30,
                                            ceiling=rules.gain_ceiling(cap_book, "f1", {"0": 10})))
check("手配が無くなっても敵対の上端まで", cap_book["standing"]["f1"]["score"] == -61
      and rules.standing_stage(-61) == -2, cap_book["standing"])

print("[規則] 情勢")
plan = rules.plan_trend(ledger, "f1", "f2", +1)
check("設定の関係は1回目では動かない", plan["after"] == -2 and plan["push"] == 1, plan)
rules.apply_trend(ledger, "f1", "f2", plan, day=130)
plan = rules.plan_trend(ledger, "f1", "f2", +1)
check("2回目で1段動く", plan["after"] == -1 and plan["push"] == 0, plan)
rules.apply_trend(ledger, "f1", "f2", plan, day=160)
check("段と日を書く", ledger["relations"]["f1|f2"]["stage"] == -1
      and ledger["relations"]["f1|f2"]["updated_day"] == 160)
plan = rules.plan_trend(ledger, "f1", "f2", -1)
rules.apply_trend(ledger, "f1", "f2", plan, day=190)
plan2 = rules.plan_trend(ledger, "f1", "f2", +1)
check("逆向きに押されたら数え直す", plan["push"] == -1 and plan2["push"] == 1 and plan2["after"] == -1,
      (plan, plan2))
loose = {"peaceful": False, "relations": {"f1|f2": {"stage": 0, "push": 0, "from_setting": False}}}
check("設定に無い関係はすぐ動く", rules.plan_trend(loose, "f2", "f1", -1)["after"] == -1)
loose["peaceful"] = True
loose["relations"]["f1|f2"]["stage"] = -1
check("平和な世界は緊張より下げない", rules.plan_trend(loose, "f1", "f2", -1)["why"] == "at the limit")
check("知らない組", rules.plan_trend(loose, "f1", "f9", 1) is None)
check("間隔", rules.trend_due(100, 130, 30) and not rules.trend_due(100, 129, 30)
      and not rules.trend_due(None, 500, 30) and not rules.trend_due(100, 500, 0))

print("[規則] 手で直した台帳")
hand = rules.empty_ledger()
hand.update(status=rules.READY, made_day=5, factions=[
    {"id": "f1", "name": "魔王の軍勢"}, {"id": "f2", "name": "ルミナ王国"}, {"id": "f3", "name": "黄昏の商会"},
    {"id": "f3", "name": "二つ目の f3"}, {"id": "", "name": "id の無い勢力"}],
    standing={"f1": {"score": "-40"}, "f2": {"score": 150}},
    relations={"f2|f1": {"stage": -2, "push": 0, "from_setting": True}, "f1|f9": {"stage": 1}},
    towns={"1": {"faction": "f2"}, "2": {"faction": "f9"}},
    people={"30": {"town": "1", "faction": "f9", "role": "other"}, "31": {"town": "1", "faction": "f2", "role": "member"}})
fixed = rules.repair(hand)
check("同じ id・id の無い勢力を外す", [f["name"] for f in hand["factions"]] == ["魔王の軍勢", "ルミナ王国", "黄昏の商会"],
      hand["factions"])
check("見られ方の無い勢力は中立で足し、点数は範囲の整数に均す",
      hand["standing"]["f3"]["score"] == 0 and hand["standing"]["f1"]["score"] == -40
      and hand["standing"]["f2"]["score"] == 100, hand["standing"])
check("全部の組を揃える（並びを直し、無い組は中立、知らない勢力の組は外す）",
      sorted(hand["relations"]) == ["f1|f2", "f1|f3", "f2|f3"] and hand["relations"]["f1|f2"]["stage"] == -2
      and hand["relations"]["f1|f2"]["from_setting"] is True
      and hand["relations"]["f1|f3"] == {"stage": 0, "push": 0, "from_setting": False, "evidence": "",
                                         "updated_day": 5}, hand["relations"])
check("知らない勢力を指す街と住人を外す", hand["towns"] == {"1": {"faction": "f2"}}
      and list(hand["people"]) == ["31"], (hand["towns"], hand["people"]))
check("直したことを並べる", len(fixed) >= 8 and any("f1|f9" in line for line in fixed), fixed)
plan = rules.plan_trend(hand, "f3", "f1", -1)
rules.apply_trend(hand, "f3", "f1", plan, day=40)
check("足した組で情勢が動く", hand["relations"]["f1|f3"]["stage"] == -1, hand["relations"]["f1|f3"])
check("揃った台帳は直さない", rules.repair(hand) == [])
check("作る前の台帳には触らない", rules.repair(rules.empty_ledger()) == [])

print("[規則] 勢力の刺客")
check("確率は敵対なら敵対の値、緊張なら緊張の値、それより上は 0",
      rules.hunter_rate(-2, 20, 0) == 20 and rules.hunter_rate(-1, 20, 0) == 0
      and rules.hunter_rate(-1, 20, 15) == 15 and rules.hunter_rate(0, 20, 15) == 0
      and rules.hunter_rate(-2, 150, 0) == 100 and rules.hunter_rate(-2, "x", 0) == 0)
check("次の刺客までの日数", rules.hunter_due(None, 50, 10) and not rules.hunter_due(45, 50, 10)
      and rules.hunter_due(40, 50, 10) and not rules.hunter_due(40, None, 10))


class GapRng(object):
    def __init__(self, value):
        self.value, self.asked = value, []

    def randint(self, low, high):
        self.asked.append((low, high))
        return self.value


check("次の刺客までの日数は基準から前後に引く", rules.roll_hunter_gap(45, 15, 30, GapRng(10)) == 55
      and rules.roll_hunter_gap(45, 15, 30, GapRng(-15)) == 30)
check("ずらしても最低の日数は空ける", rules.roll_hunter_gap(30, 15, 30, GapRng(-15)) == 30
      and rules.roll_hunter_gap(10, 0, 30, GapRng(0)) == 30)
check("ばらつき 0 なら乱数を引かない", (lambda rng: rules.roll_hunter_gap(45, 0, 30, rng) == 45 and not rng.asked)(GapRng(5)))
check("刺客のレベルは主人公 + 差、手配度が 10 下がるごとに足す（平常の手配度では足さない）",
      rules.hunter_target_level(84, 10, 5, 2) == 89 and rules.hunter_target_level(84, -40, 5, 2) == 97
      and rules.hunter_target_level(84, -45, 5, 2) == 97 and rules.hunter_target_level(84, -170, 5, 0) == 89)
check("土地から決まるレベルより弱くしない", rules.hunter_target_level(10, 10, 0, 2, floor_level=51) == 51
      and rules.hunter_target_level(None, None, 5, 2) == 6)
check("レベルは主人公 + 上限を超えない（手配度の分も土地のレベルも止まる）",
      rules.hunter_target_level(72, -170, 5, 2, max_above=15) == 87
      and rules.hunter_target_level(10, 10, 0, 2, floor_level=51, max_above=15) == 25
      and rules.hunter_target_level(72, -40, 5, 2, max_above=15) == 85
      and rules.hunter_target_level(72, -170, 5, 2) == 111)
check("主人公のレベルが float でも切り捨てて使う（1 に倒さない）",
      rules.hunter_target_level(72.0, -40, 0, 1, max_above=15) == 76
      and rules.hunter_target_level(72.9, 10, 0, 1) == 72 and rules.hunter_target_level(True, 10, 0, 1) == 1)
check("仲間の数で刺客の HP を増やす倍率", rules.party_hp_factor(0, 75) == 1.0 and rules.party_hp_factor(2, 75) == 2.5
      and rules.party_hp_factor(2, 0) == 1.0 and rules.party_hp_factor(-1, 75) == 1.0)
check("レベルはゲームの上限まで、超えた分は係数の比で強くする",
      rules.hunter_level_and_boost(89) == (89, 1.0) and rules.hunter_level_and_boost(100) == (100, 1.0)
      and rules.hunter_level_and_boost(121) == (100, 126 / 105.0))
check("控えた日数はいまの範囲に収める（無ければ基準）",
      rules.hunter_gap_of({"hunter_gap": 59}, 45, 15, 30) == 59
      and rules.hunter_gap_of({"hunter_gap": 59}, 45, 5, 30) == 50
      and rules.hunter_gap_of({"hunter_gap": 12}, 45, 15, 30) == 30
      and rules.hunter_gap_of({}, 45, 15, 30) == 45 and rules.hunter_gap_of({}, 10, 0, 30) == 30)
pack = {"hunters": {"91": {"faction": "f1", "status": "escaped", "day": 30},
                    "90": {"faction": "f1", "status": "dead", "day": 10},
                    "92": {"faction": "f2", "status": "ready", "day": 5},
                    "93": {"faction": "f1", "status": "ready", "day": 40}}}
check("待っている刺客はその勢力の生きている古い順", rules.waiting_hunter(pack, "f1", lambda i: True) == "91"
      and rules.waiting_hunter(pack, "f1", lambda i: i != "91") == "93"
      and rules.waiting_hunter(pack, "f3", lambda i: True) is None)
check("討ったときの見られ方の動き", rules.hunter_loss({"standing": {"f1": {"score": -70}}}, "f1", 10)
      == [("f1", -70, -80, rules.HUNTER)] and rules.hunter_loss({"standing": {}}, "f1", 10) == [])
check("手配度はゲームが下げた分を重ねない", rules.wanted_after(10, 10, 10) == 0 and rules.wanted_after(10, 0, 10) == 0
      and rules.wanted_after(10, -5, 10) == -5 and rules.wanted_after(None, 10, 10) == 10
      and rules.wanted_after(10, 10, 0) == 10)
check("逃げた後の手配度は戦闘の前より下げない", rules.wanted_after_escape(0, -10) == 0
      and rules.wanted_after_escape(0, 5) == 5 and rules.wanted_after_escape(None, -10) == -10)

# ================================================================ 材料
print("[材料]")
SAVE = {
    "world_data": {"world_name": "勢力の検査世界", "days_elapsed": 100,
                   "overview": "白の教団は遺物を罪の証として排除する。灰の結社は古代文明を崇拝し、白の教団と敵対する。工房は中立。",
                   "structure_description": "中心から三方へ道が伸びる。",
                   "story": {"world_situation": "各地で遺物が暴走している。"}},
    "player_data": {"name": "検査の主人公"},
    "areas": {"0": {"name": "中央の町", "size": "town",
                    "descriptions": {"overview": "街道の要衝。", "area_description": "丘陵に囲まれた土地。"}},
              "1": {"name": "東の村", "size": "village",
                    "descriptions": {"overview": "灰の結社の監視が行き届いた村。"}},
              "7": {"name": "北の巡礼町", "size": "town",
                    "descriptions": {"overview": "白の教団が管理する巡礼の町。"}},
              "20": {"name": "地下墓地", "size": "dungeon", "descriptions": {"overview": "暗い"}}},
    # 店や施設の主は名簿に載らず、生まれた街（initial_location）で住まいが分かる
    "npcs": {"30": {"name": "中央の町の宿屋", "job": "inn", "profile": "街道の宿を営む。",
                    "initial_location": {"area": "0", "facility": "1"}},
             "31": {"name": "東の村の番人", "job": "guard", "profile": "灰の結社の監視役。",
                    "initial_location": {"area": "1", "facility": "2"}},
             "37": {"name": "北の巡礼町の司祭", "job": "church", "profile": "白の教団の司祭。",
                    "initial_location": {"area": "7", "facility": "3"}},
             "38": {"name": "酒場の主", "job": "inn", "profile": "教団の説教を嫌う。", "personality": "皮肉屋。",
                    "initial_location": {"area": "7", "facility": "4"}},
             "39": {"name": "古物商", "job": "general_store", "profile": "金にしか興味が無い。",
                    "initial_location": {"area": "7", "facility": "5"}},
             "40": {"name": "結社の使い", "job": "adventure", "profile": "灰の結社に通じている。",
                    "initial_location": {"area": "7", "facility": "6"}}}}
towns = material.towns_of(SAVE)
check("街だけを拾う", [t[0] for t in towns] == ["0", "1", "7"], towns)
text = material.extract_material(SAVE)
check("素の案内文と周辺の土地の文を入れる", "灰の結社の監視が行き届いた村" in text and "丘陵に囲まれた土地" in text
      and "暗い" not in text, text)
INCIDENTS = {"events": [
    {"id": 1, "area": "1", "kind": "bandits", "status": "ended", "end_by": "player", "started": 80,
     "ended": 110, "text": {"name": "盗賊の横行"}},
    {"id": 2, "area": "7", "kind": "plague", "status": "active", "stage": 2, "started": 120,
     "stage_day": 125, "text": {"name": "疫病"}},
    {"id": 3, "area": "0", "kind": "fire", "status": "ended", "end_by": "natural", "started": 10,
     "ended": 40}]}
lines = material.incidents_since(INCIDENTS, 100, towns)
check("前回からの出来事だけ", lines == ["- 東の村の盗賊の横行は冒険者が片付けた", "- 北の巡礼町で疫病（悪化）"],
      lines)
GOOD_EVENTS = {"events": [
    {"area": "7", "kind": "boom", "status": "active", "stage": 2, "stage_name": "過熱", "good": True,
     "started": 120, "text": {"name": "銀の熱"}},
    {"area": "1", "kind": "festival", "status": "ended", "end_by": "natural", "good": True,
     "started": 90, "ended": 130, "text": {"name": "灯の祭"}}]}
lines = material.incidents_since(GOOD_EVENTS, 100, towns)
check("良い出来事は段の名前と「落ち着いた」で読む（338 版2）",
      lines == ["- 北の巡礼町で銀の熱（良い出来事・過熱）", "- 東の村の灯の祭は落ち着いた"], lines)

# ================================================================ 流れ
class Area:
    def __init__(self, area_id, name, residents=()):
        self.id = area_id
        self.name = name
        self.nodes = {}
        self.resident_npcs = list(residents)
        self.adventurer_npcs = []


class World:
    def __init__(self):
        self.areas = {"0": Area("0", "中央の町", ["30"]), "1": Area("1", "東の村", ["31"]),
                      "7": Area("7", "北の巡礼町", ["37"])}
        self.characters = {}
        self.days_elapsed = 100


class Player:
    def __init__(self):
        self.name = "検査の主人公"
        self.profile = "白の教団に故郷を追われた元・拾い屋。"
        self.current_area = "0"
        self.area_history = {"7": {"lawfulness": -160, "achievements": []},
                             "1": {"lawfulness": 10, "achievements": ["東の村の遺跡で遺物を回収した"]}}


class Character:
    def __init__(self, character_id, name):
        self.id = character_id
        self.name = name


class PhaseSpec:
    """ゲームの `PhaseSpec` の代わり（`ui.cls_of` は `__main__` から引く。この検査が `__main__`）。"""

    def __init__(self, cls_name, args):
        self.cls_name, self.args = cls_name, list(args)

    def to_dict(self):
        return {"cls_name": self.cls_name, "args": list(self.args)}


class InstantaleApp:
    def __init__(self):
        self.world = World()
        self.player = Player()
        self.save_data_dict = json.loads(json.dumps(SAVE))
        self.world_dict = self.save_data_dict
        self.party = ["player"]
        self.texts = []

    def add_text(self, text):
        self.texts.append(text)

    def elapse_days(self, days):
        self.world.days_elapsed += days
        self.save_data_dict["world_data"]["days_elapsed"] = self.world.days_elapsed


class FakeCtx(BaseCtx):
    def __init__(self):
        # 窓口の持ち主名は本物の ctx と同じくフォルダ名（mod_dir の basename）。
        self.mod_dir = MOD_DIR
        self.mod_name = os.path.basename(MOD_DIR)
        self.out_dir = OUT_DIR
        self.state_dir = STATE_DIR
        self.hooks = {}
        self.errors = []
        self.logs = []
        self.generation = object()
        self.ready = []

    def state_path(self, *parts):
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path) if os.path.splitext(path)[1] else path, exist_ok=True)
        return path

    def log_exc(self, msg):
        import traceback
        self.errors.append(msg + "\n" + traceback.format_exc())

    def resolve(self, target):
        return None, None, object()

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks.setdefault(target, []).append(func)
            return func
        return decorator

    def hook(self, target):
        return self.hooks[target][-1]

    def on_ready(self, fn):
        self.ready.append(fn)


# ---- LLM の代わり
class FakeModel:
    fields = ()

    def __init__(self, **data):
        missing = [name for name in self.fields if name not in data]
        if missing:
            raise ValueError("missing {}".format(missing))
        for name in self.fields:
            setattr(self, name, data[name])

    @classmethod
    def model_validate(cls, data):
        return cls(**data)

    def model_dump(self):
        return {name: getattr(self, name) for name in self.fields}


def create_model(model_name, /, __base__=FakeModel, **fields):
    """pydantic と同じく型の名前は位置だけで受ける（項目に name を持てる）。"""
    return type(model_name, (__base__,), {"fields": tuple(__base__.fields) + tuple(fields), "specs": dict(fields)})


Result = create_model("Result", summary=(str, ...))
MANAGER = types.ModuleType("scripts.llm.llm_manager")
MANAGER.create_model = create_model
sys.modules[MANAGER.__name__] = MANAGER

ASKED = []
ANSWERS = {}
#: 聞いたときに渡した型（件数の上限の確かめ）。
SHAPES = []
#: grammar で縛る経路か（`llm.is_grammar_runtime` の代わり。手元の config.json に左右されないように固定する）。
GRAMMAR = {"on": False}
llm.is_grammar_runtime = lambda *a, **k: GRAMMAR["on"]


#: 住人の立場の答え（頼みに並んだ id ごと。書いていない id は一員）。
PEOPLE_ROLES = {"38": ("dissenter", ""), "39": ("indifferent", ""), "40": ("other", "灰の結社")}


def people_answer(message):
    ids = re.findall(r"^- id (\S+):", message[1]["content"], re.M)
    return {"people": [{"id": npc_id, "reason": "人物紹介から", "role": PEOPLE_ROLES.get(npc_id, ("member", ""))[0],
                        "faction": PEOPLE_ROLES.get(npc_id, ("member", ""))[1]} for npc_id in ids]}


def fake_ask(ctx, manager_name, message, *, timeout, structure=None, **kw):
    ASKED.append((manager_name, message))
    SHAPES.append(structure)
    answer = ANSWERS.get(manager_name)
    return answer(message) if callable(answer) else answer


llm.ask = fake_ask
APP = None
ui.find_app = lambda *a, **k: APP
ui.party_member_ids = lambda app: [m for m in getattr(app, "party", []) if m != "player"]

EXTRACT_ANSWER = {
    "factions": [{"name": "白の教団", "kind": "宗教組織", "note": "遺物を罪とみなす", "evidence": "遺物を罪の証として排除する"},
                 {"name": "灰の結社", "kind": "結社", "note": "古代を崇める", "evidence": "灰の結社は古代文明を崇拝し"}],
    "towns": [{"town_id": "1", "faction": "灰の結社", "evidence": "灰の結社の監視が行き届いた村"},
              {"town_id": "7", "faction": "白の教団", "evidence": "白の教団が管理する巡礼の町"}],
    "relations": [{"a": "白の教団", "b": "灰の結社", "stage": -2, "evidence": "白の教団と敵対する"}],
    "peaceful": "false"}
#: 最初の立ち位置の答え。途中導入（調整）では adjust を、新しいキャラ（出自）では stage を読む。
STANDING_ANSWER = {"standings": [
    {"faction": "白の教団", "stage": -2, "adjust": 0, "title": "異端の拾い屋", "reason": "北の巡礼町で追われている"},
    {"faction": "灰の結社", "stage": 1, "adjust": 1, "title": "腕利きの拾い屋", "reason": "東の村で遺物を回収した"}]}


def fresh(enable=True):
    global APP, module, rules
    module = load_package()
    rules = sys.modules[MOD_NAME + ".rules"]
    for attr in (module.STORE_ATTR, module.SETTINGS_STORE_ATTR):
        if hasattr(sys, attr):
            delattr(sys, attr)
    if os.path.isdir(STATE_DIR):
        shutil.rmtree(STATE_DIR)
    modnpc.registry().clear()
    talk_summary.reset()
    del ASKED[:]
    ANSWERS.clear()
    ANSWERS.update({module.MANAGER_EXTRACT: EXTRACT_ANSWER, module.MANAGER_STANDING: STANDING_ANSWER,
                    module.MANAGER_PEOPLE: people_answer})
    APP = InstantaleApp()
    ctx = FakeCtx()
    module.apply(ctx)
    worker = module._store()["worker"]
    worker.enqueue = lambda job: worker.run(job)
    if enable:
        settings = getattr(sys, module.SETTINGS_STORE_ATTR)
        from instantale_modloader.state import world_key
        record = settings.load(world_key(APP))
        record["ENABLED"] = True
        record["TREND_SPREAD_DAYS"] = 0     # 間隔を決まった日数で見る（ばらつきは「情勢の間隔のばらつき」で見る）
        settings.save(world_key(APP))
    return module, ctx, APP


def ledger_of(app):
    store = module._store()["worlds"]
    return store.load(store.playthrough(app), fresh=True)


def notes_fn():
    for entry in modnpc.registry().values():
        for layer in entry.get("layers") or []:
            if layer.get("owner") == module.OWNER and callable(layer.get("notes")):
                return layer["notes"]
    return None


def request_hook(ctx, target):
    """送り口 `target` の、ローダの窓口（`llm.on_request`）の包み。

    実機ではローダが全 MOD の適用の後に一番外側へ立てるが、この偽の ctx では最初の登録の時に立つ。
    刺客の戦闘の締めの窓口（`prompts.window`）が要約の窓口より先に登録されるので、並びの最後とは限らない。
    """
    return next(fn for fn in ctx.hooks[target] if getattr(fn, "__module__", "") == llm.__name__)


SYSTEM = {"role": "system", "content": "会話を要約して下さい。"}
SPOKE = [{"role": "user", "content": "<行動: 話しかける>"},
         {"role": "user", "content": "古代の遺産は素晴らしい。灰の結社の研究に協力したい"}]
SENT = []


def close(ctx, character, answer, target=None):
    """会話を閉じる。要約の送信は足した項目に answer を入れて返す。"""
    def game_send(manager_name, message, structure, **kw):
        SENT.append((manager_name, message, structure))
        data = {"summary": "要約"}
        for name in structure.fields:
            if name != "summary":
                data[name] = answer.get(name)
        return structure(**data)

    def resolver(player, messages_, life_log, character_instance, emotion, worldview):
        # 同じ送信の境目には 339 の世界の生成と刺客の戦闘の締めの窓口（`prompts.window`）も載る。要約の窓口の包みを呼ぶ
        summary_hook = next(fn for fn in ctx.hooks[talk_summary.SEND_TARGET]
                            if getattr(fn, "__module__", "") == talk_summary.__name__)
        return summary_hook(game_send, "conversation_resolver", [dict(SYSTEM)] + SPOKE, Result)

    return ctx.hook(target or talk_summary.RESOLVER_TARGET)(resolver, APP.player, SPOKE, {}, character, "", "")


print("[窓] 中身を組む")
written, changed = rules.record_moves(
    {"history": []}, [("f2", 40, 50, "gain"), ("f1", -80, -85, "echo")], day=3, kind="talk", reason="r")
check("段階が変わらない動きは changed にならない", (written, changed) == (2, False))
book = {"history": []}
written, changed = rules.record_moves(book, [("f2", 50, 62, "gain"), ("f2", 62, 62, "capped")], day=3,
                                      kind="incident", incident="土地F6の疫病")
check("段階が変わる動きと、動かなかった回を書かないこと", (written, changed) == (1, True)
      and book["history"][0]["incident"] == "土地F6の疫病")
book = {"history": []}
for i in range(rules.HISTORY_LIMIT + 5):
    rules.add_history(book, {"day": i})
check("来歴は新しい40件まで", len(book["history"]) == rules.HISTORY_LIMIT and book["history"][0]["day"] == 5)
LEDGER = {
    "status": rules.READY, "peaceful": False,
    "factions": [{"id": "f1", "name": "白翼騎士団", "kind": "軍事組織", "note": "異端を許さない。"},
                 {"id": "f2", "name": "黄金商会", "kind": "商人の連合", "note": ""},
                 {"id": "f3", "name": "霧の船団", "kind": "海賊", "note": ""}],
    "towns": {"0": {"faction": "f1"}, "1": {"faction": "f2"}, "2": {"faction": "f3"}},
    "relations": {"f1|f3": {"stage": -2}, "f1|f2": {"stage": 1}, "f2|f3": {"stage": -1}},
    "standing": {"f1": {"score": -21}, "f2": {"score": 40, "title": "有能な傭兵", "title_stage": 1},
                 "f3": {"score": -85, "locked": True, "title": "裏切り者", "title_stage": -1}},
    "events": [
        {"day": -400, "a": "f1", "b": "f2", "direction": 1, "before": 0, "after": 0, "rumor": "古い噂"},
        {"day": -30, "a": "f1", "b": "f3", "direction": -1, "before": -2, "after": -2, "rumor": "没収したらしい"},
        {"day": 50, "a": "f2", "b": "f3", "direction": 1, "before": -1, "after": -1, "rumor": "歩み寄ったらしい"},
        {"day": 60, "a": "f1", "b": "f2", "direction": 1, "before": 0, "after": 1, "rumor": "援護したらしい"}],
    "history": [
        {"day": 40, "faction": "f2", "before": 15, "after": 25, "kind": "incident", "incident": "土地F5の疫病"},
        {"day": 40, "faction": "f3", "before": -60, "after": -65, "kind": "echo", "by": "f2"},
        {"day": 97, "faction": "f3", "before": -45, "after": -85, "kind": "talk", "reason": "掟を嘲った"},
        {"day": 98, "faction": "f3", "before": -85, "after": -85, "kind": "reconcile"}]}
model = view.build(LEDGER, day=100, here="0", area_names={"0": "土地F3", "1": "土地F5", "2": "土地F7"},
                   laws={"0": -5})
cards = {c["name"]: c for c in model["cards"]}
check("現在地と影響下の勢力", model["here"] == "土地F3（白翼騎士団の影響下）", model["here"])
check("札の段階・影響下の街・他勢力との関係（悪い順）", cards["白翼騎士団"]["stage"] == -1
      and cards["白翼騎士団"]["towns"] == ["土地F3"]
      and cards["白翼騎士団"]["relations"] == [("霧の船団", -2), ("黄金商会", 1)], cards["白翼騎士団"])
check("手配の上限に届いていれば手配の行", cards["白翼騎士団"]["cautions"] == [view.WANTED_TEXT])
check("縛りの行。呼び名は付けた段階と違えば出さない", cards["霧の船団"]["cautions"] == [view.LOCKED_TEXT]
      and cards["霧の船団"]["title"] == "" and cards["黄金商会"]["title"] == "有能な傭兵", cards["霧の船団"])
low = view.build(dict(LEDGER, standing=dict(LEDGER["standing"], f1={"score": -50})), day=100,
                 area_names={}, laws={"0": -5})
check("上限に届く前は手配の行を出さない", low["cards"][0]["cautions"] == [], low["cards"][0])
rumors = model["rumors"]
check("噂は新しい順で、1年より前は出さない", [r["text"] for r in rumors]
      == ["援護したらしい", "歩み寄ったらしい", "没収したらしい"], [r["text"] for r in rumors])
check("段が変わった噂は関係を段の色で", rumors[0]["when"] == "40日前" and rumors[0]["follow"]
      == [("これにより、白翼騎士団と黄金商会は", None), ("友好関係", 1), ("となったようだ。", None)], rumors[0])
check("1回目で段が変わらないときは兆し", rumors[1]["follow"]
      == [("これにより、黄金商会と霧の船団の関係には改善の兆しが見えるようだ。", None)], rumors[1])
check("端にいるときは溝が深まった", rumors[2]["follow"]
      == [("これにより、白翼騎士団と霧の船団の溝は一層深まったようだ。", None)], rumors[2])
history = model["history"]
check("来歴は新しい順", [h["when"] for h in history] == ["2日前", "3日前", "60日前", "60日前"], history)
check("縛りが解けた来歴", history[0]["pieces"] == [("説得が実り、霧の船団の敵意に和らぐ余地が生まれたようだ。", None)])
check("会話で段階が変わった来歴は前と後の段階を段階の色で、理由も", history[1]["pieces"]
      == [("会話により、霧の船団の態度は", None), ("緊張", -1), ("から", None), ("敵対", -2), ("となった。", None)]
      and history[1]["reason"] == "掟を嘲った", history[1])
check("響きの来歴", history[2]["pieces"] == [("黄金商会への働きが伝わり、霧の船団の態度は", None), ("緊張", -1),
                                            ("から", None), ("敵対", -2), ("となった。", None)], history[2])
check("出来事の来歴（段階が変わったとき）", history[3]["pieces"]
      == [("土地F5の疫病を解決したことで、黄金商会の態度は", None), ("中立", 0), ("から", None), ("友好", 1),
          ("となった。", None)], history[3])
check("段階が変わらなければ評価が上がった・下がったと、今の段階",
      view.pieces_of(LEDGER, {"faction": "f2", "before": 40, "after": 45, "kind": "talk"})
      == [("会話により、黄金商会の評価が上がった（", None), ("友好", 1), ("のまま）。", None)])
check("作っている途中・勢力が無い・作れなかったときは一文", [view.build({"status": st})["message"]
                                                     for st in (None, rules.NONE, rules.FAILED)]
      == [view.MESSAGES[None], view.MESSAGES[rules.NONE], view.MESSAGES[rules.FAILED]])

print("[画面] 英語で引ける（lang/en.json）")
from instantale_modloader import i18n  # noqa: E402
hunter_mod = sys.modules[MOD_NAME + ".hunter"]
window_mod = sys.modules[MOD_NAME + ".window"]
with i18n.override("en"):
    en_model = view.build(LEDGER, day=100, here="0", area_names={"0": "土地F3", "1": "土地F5", "2": "土地F7"},
                          laws={"0": -5})
    en_message = view.build({"status": None})["message"]
    en_labels = (window_mod.t(window_mod.TITLE), hunter_mod.t(hunter_mod.FIGHT_LABEL),
                 hunter_mod.t(hunter_mod.WIN_TEXT, faction="白の教団", title=hunter_mod.shown_title("刺客")),
                 hunter_mod.shown_title("異端審問官"))
en_cards = {c["name"]: c for c in en_model["cards"]}
check("英語: 現在地と影響下の勢力（名前は訳さない）", en_model["here"] == "土地F3 (under 白翼騎士団)", en_model["here"])
check("英語: 札の注意の行", en_cards["白翼騎士団"]["cautions"]
      == ["Relations cannot improve any further until your wanted status is lifted."], en_cards["白翼騎士団"])
check("英語: 噂の日付と添え書き（段の色の部品の並びは日本語と同じ）", en_model["rumors"][0]["when"] == "40d ago"
      and en_model["rumors"][0]["follow"]
      == [("As a result, 白翼騎士団 and 黄金商会 now appear to be ", None), ("Friendly", 1), (".", None)],
      en_model["rumors"][0])
check("英語: 来歴（段階の名前を前後に）", en_model["history"][1]["pieces"]
      == [("After a conversation, 霧の船団's attitude went from ", None), ("Tense", -1), (" to ", None),
          ("Hostile", -2), (".", None)], en_model["history"][1])
check("英語: 作っている途中の一文", en_message == "Loading. Open this again later.", en_message)
check("英語: ウィンドウの題・刺客のボタン・討った後の行。LLM が付けた肩書きは書いたまま",
      en_labels == ("Factions & Affairs", "Accept the challenge",
                    "News that you slew 白の教団's Assassin will soon spread through 白の教団.", "異端審問官"), en_labels)
check("英語で引いた後も段の名前（プロンプトと照合に使う）は原文のまま、日本語の画面も原文のまま",
      rules.STANDING_NAMES[2] == "盟友" and view.when_text(100, 60) == "40日前"
      and hunter_mod.t(hunter_mod.FIGHT_LABEL) == "受けて立つ")

print("[流れ] 有効にするまで何もしない")
module, ctx, app = fresh(enable=False)
for fn in ctx.ready:
    fn()
check("台帳を作らない", not ASKED and ledger_of(app).get("status") is None, ASKED)
check("会話に足さない", notes_fn()({"app": app, "npc_id": "37"}) is None)
check("左下の一覧に行を出さない（登録はしてあり、出すかはその場で聞く）", module.ICON_KEY in hudicons.keys()
      and module.ICON_KEY not in [e["key"] for e in hudicons.menu_entries(app)], hudicons.keys())
check("窓口 factions に答えない", factions.current(app) is None, factions.current(app))

print("[流れ] 読み込みで台帳を作る")
module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
book = ledger_of(app)
check("抽出 → 初回の判定の順に2回聞く",
      [m for m, _ in ASKED] == [module.MANAGER_EXTRACT, module.MANAGER_STANDING], [m for m, _ in ASKED])
check("台帳ができる", book["status"] == rules.READY and book["towns"]["7"]["faction"] == "f1", book)
rows = [e for e in hudicons.menu_entries(app) if e["key"] == module.ICON_KEY]
check("有効な世界では左下の一覧に「勢力と情勢」の行", rows and rows[0]["label"] == "勢力と情勢"
      and rows[0]["images"][0].endswith("icon_flag.png"), rows)
check("途中導入は土台に調整（教団は手配 -160 で -80 のまま、結社は功績1件 +10 から +1 段階で 40）",
      book["standing"]["f1"]["score"] == -80 and book["standing"]["f2"]["score"] == 40
      and book["standing"]["f2"]["baseline"] == 10 and book["standing"]["f2"]["adjust"] == 1,
      book["standing"])
told, count = factions.current(app), len(ASKED)
check("窓口 factions に、街の勢力と主人公への態度を答える", told["towns"] == {k: v["faction"] for k, v in book["towns"].items()}
      and {f["id"]: (f["name"], f["stage"], f["label"]) for f in told["factions"]}["f1"] == ("白の教団", -2, "敵対")
      and all(f["color"] == module.window.STAGE_COLORS[f["stage"]] for f in told["factions"]) and len(ASKED) == count, told)
check("情勢の起点は作った日", book["trend"]["last_day"] == 100)
standing_prompt = ASKED[1][1][1]["content"]
check("調整の材料（経歴・土台・その街の功績と手配）", "白の教団に故郷を追われた" in standing_prompt
      and "手配度 -160" in standing_prompt and "遺物を回収した" in standing_prompt
      and "土台の段階: 敵対" in standing_prompt, standing_prompt)
check("調整の頼みを使う", ASKED[1][1][0]["content"] == material.ADJUST_SYSTEM)
del ASKED[:]
for fn in ctx.ready:
    fn()
check("作った後は台帳を聞き直さず、勢力の街ごとに住人の立場を1回ずつ聞く",
      [m for m, _ in ASKED] == [module.MANAGER_PEOPLE, module.MANAGER_PEOPLE], [m for m, _ in ASKED])
people_prompt = ASKED[1][1][1]["content"]
check("立場の材料は街の勢力と住人の人物紹介（名簿に無い店の主も生まれた街で拾う）",
      "この街で力を持つ勢力: 白の教団" in people_prompt and "- id 38: 酒場の主（inn）" in people_prompt
      and "教団の説教を嫌う" in people_prompt and "中央の町の宿屋" not in people_prompt, people_prompt)
book = ledger_of(app)
check("住人の立場を台帳に書く", {k: (v["role"], v["faction"]) for k, v in book["people"].items()}
      == {"31": ("member", "f2"), "37": ("member", "f1"), "38": ("dissenter", "f1"),
          "39": ("indifferent", "f1"), "40": ("other", "f2")}, book["people"])
del ASKED[:]
for fn in ctx.ready:
    fn()
check("決めた後は聞かない", not ASKED, ASKED)


print("[流れ] 会話の構えと噂")
notes = notes_fn()
text = notes({"app": app, "npc_id": "37", "site": "conversation_starter"}) or ""
check("白の教団の町の住人は敵対", "白の教団に属する者" in text and "「異端の拾い屋」" in text, text)
text = notes({"app": app, "npc_id": "31"}) or ""
check("灰の結社の村の住人は好意", "灰の結社に属する者" in text and "好意" in text, text)
check("勢力の無い町の住人には足さない", notes({"app": app, "npc_id": "30"}) is None)
app.player.current_area = "7"
text = notes({"app": app, "npc_id": "99"}) or ""
check("住まいの分からない相手は、いま居る街の勢力に従う住人", "この街を治める白の教団の者たちは、検査の主人公を敵とみなしている" in text
      and "一員ではない" in text, text)
text = notes({"app": app, "npc_id": "38"}) or ""
check("面従腹背の住人は、内心の反感と、勢力の敵意を嫌う理由にしないこと", "表向き白の教団に従っているが" in text
      and "嫌う理由にはならない" in text and "本音を出さない" in text and "属する者" not in text, text)
check("無関心の住人には足さない", notes({"app": app, "npc_id": "39"}) is None)
text = notes({"app": app, "npc_id": "40"}) or ""
check("他の勢力寄りは、その勢力からの見られ方を表に出さない形で", "心は灰の結社の側にあり" in text
      and "灰の結社に属する者として" in text and "白の教団" not in text, text)
worlds = module._store()["worlds"]
with worlds.lock:
    worlds.load(worlds.playthrough(app))["people"]["40"]["open"] = True
    worlds.save(worlds.playthrough(app))
text = notes({"app": app, "npc_id": "40"}) or ""
check("公然と他の勢力の者なら、その勢力の者として周りも知っている形で（呼び名も）",
      "灰の結社の者としてこの街にいて、周りもそれを知っている" in text and "心は" not in text
      and "「腕利きの拾い屋」" in text, text)
with worlds.lock:
    worlds.load(worlds.playthrough(app))["people"]["40"]["open"] = False
    worlds.save(worlds.playthrough(app))
app.party.append("37")
check("仲間には足さない", notes({"app": app, "npc_id": "37"}) is None)
app.party.remove("37")
check("MOD の NPC には足さない", notes({"app": app, "npc_id": "mod:330_real_estate:keeper"}) is None)

print("[流れ] 要約に相乗りして見られ方を動かす")
close(ctx, Character("31", "東の村の番人"), {"faction_change": 2, "faction_reason": "灰の結社に協力的"})
book = ledger_of(app)
check("送信は1回で勢力の項目を足す", len(SENT) == 1 and "faction_change" in SENT[0][2].fields
      and "灰の結社に属している" in SENT[0][1][0]["content"], SENT[-1][2].fields)
check("灰の結社 +10・敵対する白の教団 -5", book["standing"]["f2"]["score"] == 50
      and book["standing"]["f1"]["score"] == -85, book["standing"])
close(ctx, Character("31", "東の村の番人"), {"faction_change": 2, "faction_reason": "また"})
check("同じ日に2回目は上がらない", ledger_of(app)["standing"]["f2"]["score"] == 50)
close(ctx, Character("31", "東の村の番人"), {"faction_change": -1, "faction_reason": "侮辱"})
check("下がる方は効く", ledger_of(app)["standing"]["f2"]["score"] == 42)
check("-81 以下になった勢力に印", ledger_of(app)["standing"]["f1"].get("locked") is True)
history = ledger_of(app)["history"]
check("会話の来歴（上がった・響き・下がった。1日1回で止まった回は書かない）",
      [(h["kind"], h["faction"], h["before"], h["after"]) for h in history]
      == [("talk", "f2", 40, 50), ("echo", "f1", -80, -85), ("talk", "f2", 50, 42)], history)
check("会話の来歴に理由、響きに上がった勢力", history[0]["reason"] == "灰の結社に協力的"
      and history[1]["by"] == "f2" and history[1]["reason"] == "", history)
app.world.days_elapsed += 1
app.player.area_history["1"]["lawfulness"] = -5
close(ctx, Character("31", "東の村の番人"), {"faction_change": 2, "faction_reason": "協力的"})
check("手配されている街の勢力は緊張より上へ上がらない（もう上にいれば動かず、響きも無い）",
      ledger_of(app)["standing"]["f2"]["score"] == 42 and ledger_of(app)["standing"]["f1"]["score"] == -85,
      ledger_of(app)["standing"])
app.player.area_history["1"]["lawfulness"] = 10
app.world.days_elapsed -= 1
del SENT[:]
close(ctx, Character("30", "中央の町の宿屋"), {"faction_change": 2})
check("勢力の無い相手の要約には足さない", SENT[0][2] is Result)
before = {k: v["score"] for k, v in ledger_of(app)["standing"].items()}
for npc_id, name in (("38", "酒場の主"), ("39", "古物商"), ("99", "通りすがり")):
    del SENT[:]
    close(ctx, Character(npc_id, name), {"faction_change": -2})
    check("一員でない相手（{}）との会話は見られ方を動かさない".format(name), SENT[0][2] is Result)
check("動いていない", {k: v["score"] for k, v in ledger_of(app)["standing"].items()} == before)
app.world.days_elapsed += 1
del SENT[:]
close(ctx, Character("40", "結社の使い"), {"faction_change": 1, "faction_reason": "結社の理念に共感"})
check("他の勢力寄りの相手は、その勢力の者として判定する", "灰の結社に属している" in SENT[0][1][0]["content"]
      and ledger_of(app)["standing"]["f2"]["score"] == before["f2"] + 5, ledger_of(app)["standing"])
app.world.days_elapsed -= 1

print("[規則] 住人の立場")
people_ledger = {"factions": [{"id": "f1", "name": "白の教団"}, {"id": "f2", "name": "灰の結社"}],
                 "towns": {"7": {"faction": "f1"}}, "standing": {"f1": {"score": -50}}}
rows, problems = rules.read_people({"people": [
    {"id": "1", "role": "member", "faction": ""},
    {"id": "2", "role": "member", "faction": "灰の結社"},
    {"id": "3", "role": "other", "faction": "貴族"},
    {"id": "4", "role": "面従腹背", "faction": ""},
    {"id": "9", "role": "member", "faction": ""},
    {"id": "5", "role": "wizard", "faction": ""}]}, people_ledger, "7", ["1", "2", "3", "4", "5", "6"])
check("別の勢力の一員と答えたら他の勢力寄り", rows["2"]["role"] == "other" and rows["2"]["faction"] == "f2")
check("無い勢力の他の勢力寄りは従う住人", rows["3"]["role"] == "follower" and rows["3"]["faction"] == "f1")
check("日本語の立場も読む", rows["4"]["role"] == "dissenter")
check("一員と答えて勢力が別なら公然の他の勢力寄り", rows["2"].get("open") is True)
by_field, _ = rules.read_people({"people": [
    {"id": "1", "role": "follower", "faction": "灰の結社", "open": ""},
    {"id": "2", "role": "other", "faction": "灰の結社", "open": "true"},
    {"id": "3", "role": "member", "faction": "灰の結社", "open": "false"},
    {"id": "4", "role": "member", "faction": "白の教団", "open": ""}]}, people_ledger, "7", ["1", "2", "3", "4"])
check("勢力の欄が別の勢力なら、役が何でも他の勢力寄り（役より勢力の欄を信じる）",
      [(by_field[i]["role"], by_field[i]["faction"], by_field[i].get("open")) for i in "1234"]
      == [("other", "f2", False), ("other", "f2", True), ("other", "f2", False), ("member", "f1", None)], by_field)
negated, _ = rules.read_people({"people": [
    {"id": "1", "role": "other", "faction": "灰の結社", "open": "知られていない"},
    {"id": "2", "role": "other", "faction": "灰の結社", "open": "公然ではない"},
    {"id": "3", "role": "other", "faction": "灰の結社", "open": "公然"},
    {"id": "4", "role": "other", "faction": "灰の結社", "open": "周りに知られている"}]},
    people_ledger, "7", ["1", "2", "3", "4"])
check("open の否定の答えは公然と読まない",
      [negated[i].get("open") for i in "1234"] == [False, False, True, True], negated)
check("公然の他の勢力寄りは会話で見られ方を動かす立場", rules.OTHER_OPEN in rules.JUDGING_ROLES)
check("公然の他の勢力寄りは中立でも、その勢力の者だと足す", rules.stance_text(
    dict(people_ledger, standing={"f2": {"score": 0}}), "f2", "主人公", rules.OTHER_OPEN)
      == "あなたは灰の結社の者としてこの街にいて、周りもそれを知っている。")
check("読めない立場と答えに無い住人は従う住人（聞き直さない）", rows["5"]["role"] == "follower"
      and rows["6"]["role"] == "follower" and rows["6"].get("missing") is True)
check("頼んでいない id は書かない", "9" not in rows and any("unknown id" in p for p in problems), problems)
check("決めていない住人は勢力の街だけ数える",
      rules.unjudged({"towns": {"7": {"faction": "f1"}}, "people": {"1": {"town": "7"}}}, {"7": ["1", "2"], "0": ["3"]})
      == {"7": ["2"]})
check("住まいが変わった住人は決め直す",
      rules.unjudged({"towns": {"7": {"faction": "f1"}, "1": {"faction": "f2"}},
                      "people": {"1": {"town": "1", "role": "member"}}}, {"7": ["1"]}) == {"7": ["1"]})
check("従う住人は中立なら足さない", rules.stance_text(dict(people_ledger, standing={"f1": {"score": 0}}),
                                             "f1", "主人公", rules.FOLLOWER) == "")
check("面従腹背は中立でも内心を足す", "表向き白の教団に従っているが" in rules.stance_text(
    dict(people_ledger, standing={"f1": {"score": 0}}), "f1", "主人公", rules.DISSENTER))
text = rules.stance_text(dict(people_ledger, standing={"f1": {"score": 50}}), "f1", "主人公", rules.DISSENTER)
check("勢力が好意的なら、それを好く理由にしない", "好意を持つ理由にはならない" in text, text)

print("[流れ] 337 と同じ要約に乗る")
affinity_dir = [n for n in os.listdir(MODS_DIR) if n.endswith("_conversation_affinity")][0]
spec = importlib.util.spec_from_file_location(
    "affinity_mod", os.path.join(MODS_DIR, affinity_dir, "conversation_affinity.py"))
affinity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(affinity)
affinity.apply(ctx)
del SENT[:]
keeper = Character("31", "東の村の番人")
keeper.relationship = {"player": {"affinity": 10}}
app.world.days_elapsed += 1
close(ctx, keeper, {"faction_change": 1, "faction_reason": "a", "affinity_change": 1,
                    "affinity_reason": "b"})
check("2本乗っても送信は1回", len(SENT) == 1 and {"faction_change", "affinity_change"}
      <= set(SENT[0][2].fields), SENT[0][2].fields)
check("両方が動く", ledger_of(app)["standing"]["f2"]["score"] == 47
      and keeper.relationship["player"]["affinity"] == 10 + 2 + affinity.CONTACT_GAIN,
      (ledger_of(app)["standing"], keeper.relationship))
talk_summary.withdraw(affinity.OWNER)

print("[流れ] 日数が進む")
incidents_dir = os.path.join(STATE_DIR, "town_incidents")
os.makedirs(incidents_dir, exist_ok=True)
store = module._store()["worlds"]
key = store.playthrough(app)
with io.open(os.path.join(incidents_dir, key + ".json"), "w", encoding="utf-8") as fh:
    json.dump(INCIDENTS, fh, ensure_ascii=False)
ANSWERS[module.MANAGER_TREND] = {"happened": "true", "a": "灰の結社", "b": "白の教団", "direction": "+1",
                                 "rumor": "白の教団と灰の結社が遺跡の扱いで話し合いを始めたらしい", "reason": "疫病"}
ANSWERS[module.MANAGER_INCIDENT] = {"results": [
    {"faction": "白の教団", "reason": "関わりが無い", "change": 0},
    {"faction": "灰の結社", "reason": "治める村の盗賊が居なくなった", "change": 1}]}
before = ledger_of(app)["standing"]["f2"]["score"]
del ASKED[:]
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 10)
book = ledger_of(app)
check("片付けた出来事の街の勢力が上がる", book["standing"]["f2"]["score"] == before + 10, book["standing"])
check("出来事の来歴に街と出来事の名前と理由。もう -81 以下の勢力へは響かない", book["history"][-1]["kind"] == "incident"
      and book["history"][-1]["incident"] == "街の盗賊の横行" and book["history"][-2]["day"] < book["history"][-1]["day"]
      and book["history"][-1]["reason"] == "治める村の盗賊が居なくなった",
      book["history"][-2:])
check("終わった出来事を数えた印に残す（進行中は残さない）",
      book["trend"]["incidents"] == {"1": "player", "3": "natural"}, book["trend"]["incidents"])
shown = []
original_open = module.window.open_window
module.window.open_window = lambda app_, model, **_kw: shown.append(model)
solved = json.loads(json.dumps(INCIDENTS, ensure_ascii=False))
solved["events"].append(dict(solved["events"][0], id=99, status="ended", end_by="player"))
with io.open(os.path.join(incidents_dir, key + ".json"), "w", encoding="utf-8") as fh:
    json.dump(solved, fh, ensure_ascii=False)
hudicons._store()["icons"][module.ICON_KEY]["on_press"](app)
module.window.open_window = original_open
opened = ledger_of(app)
check("画面を開くと、日が進む前でも片付けた出来事を数える", shown and "99" in opened["trend"]["incidents"],
      (len(shown), opened["trend"]["incidents"]))
with io.open(os.path.join(incidents_dir, key + ".json"), "w", encoding="utf-8") as fh:
    json.dump(INCIDENTS, fh, ensure_ascii=False)
before = opened["standing"]["f2"]["score"] - 10
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("二度は上げない", ledger_of(app)["standing"]["f2"]["score"] == before + 10)
check("間隔の前は情勢を進めない", not any(m == module.MANAGER_TREND for m, _ in ASKED))
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 30)
book = ledger_of(app)
trend_prompt = [msg for m, msg in ASKED if m == module.MANAGER_TREND]
check("間隔が来たら情勢を1回", len(trend_prompt) == 1, [m for m, _ in ASKED])
check("情勢の材料に前回からの出来事", trend_prompt and "北の巡礼町で疫病（悪化）" in trend_prompt[0][1]["content"],
      trend_prompt[0][1]["content"] if trend_prompt else "")
check("材料に入れた行を控える（次の情勢で、同じ日の後の分と見分ける）", "- 北の巡礼町で疫病（悪化）" in book["trend"]["told"], book["trend"])
check("設定の関係は1回では動かない", book["relations"]["f1|f2"]["stage"] == -2
      and book["relations"]["f1|f2"]["push"] == 1, book["relations"])
check("起きたことを記録して起点を進める", book["events"][-1]["rumor"].startswith("白の教団と灰の結社")
      and book["trend"]["last_day"] == 142, (book["events"], book["trend"]))
text = notes({"app": app, "npc_id": "30"}) or ""
check("噂を会話に足す", "【各地の噂】白の教団と灰の結社が" in text, text)
app.world.days_elapsed += 200
check("日が経てば噂は消える", "各地の噂" not in (notes({"app": app, "npc_id": "30"}) or ""))
ANSWERS[module.MANAGER_TREND] = {"happened": "false", "a": "", "b": "", "direction": "0",
                                 "rumor": "", "reason": ""}
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("何も起きない回", len(ledger_of(app)["events"]) == 1 and ledger_of(app)["trend"]["last_day"] == 343)
kept_told = ledger_of(app)["trend"]["told"]
ANSWERS[module.MANAGER_TREND] = None
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 30)
check("答えが無かった回は、材料を集める起点を進めない", (ledger_of(app)["trend"]["last_day"], ledger_of(app)["trend"]["since"]) == (373, 343)
      and ledger_of(app)["trend"]["told"] == kept_told, ledger_of(app)["trend"])
ANSWERS[module.MANAGER_TREND] = {"happened": "遺跡の扱いをめぐって口論になったが、最後は握手して別れた。",
                                 "a": "灰の結社", "b": "白の教団", "direction": "+1",
                                 "rumor": "灰の結社と白の教団が握手したらしい", "reason": "x"}
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 30)
check("答えが来たら、起点の控えは要らない", "since" not in ledger_of(app)["trend"], ledger_of(app)["trend"])
check("happened に出来事の文を書いた答えも起きた回として読む", len(ledger_of(app)["events"]) == 2
      and ledger_of(app)["events"][-1]["rumor"].startswith("灰の結社と白の教団"), ledger_of(app)["events"])

print("[流れ] 情勢の間隔のばらつき")
module, ctx, app = fresh()
from instantale_modloader.state import world_key  # noqa: E402
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
settings.load(world_key(app))["TREND_SPREAD_DAYS"] = 10
settings.save(world_key(app))
ROLLS, ROLLED = [7, -4, 9], []


class FixedRng(object):
    def randint(self, low, high):
        ROLLED.append((low, high))
        return ROLLS.pop(0) if ROLLS else low


module.RNG = FixedRng()
ANSWERS[module.MANAGER_TREND] = {"happened": "true", "a": "灰の結社", "b": "白の教団", "direction": "+1",
                                 "rumor": "噂", "reason": "x"}
notes_fn()({"app": app, "npc_id": "30"})
check("台帳を作るときにずらす日数を引く（前後どちらにも）", ledger_of(app)["trend"]["extra"] == 7 and ROLLED == [(-10, 10)],
      (ledger_of(app)["trend"], ROLLED))
start = ledger_of(app)["trend"]["last_day"]


def advance(days):
    del ASKED[:]
    ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, days)
    return any(m == module.MANAGER_TREND for m, _ in ASKED)


check("間隔＋足した日数の前は動かない", not advance(36))
check("間隔＋足した日数で動く", advance(1) and ledger_of(app)["trend"]["last_day"] == start + 37)
check("動いたらずらす日数を引き直す", ledger_of(app)["trend"]["extra"] == -4 and len(ROLLED) == 2, ROLLED)
check("引き直した日数で次を待つ（短い方にもずれる）", not advance(25) and advance(1))
book = ledger_of(app)
book["trend"]["extra"] = 9
settings.load(world_key(app))["TREND_SPREAD_DAYS"] = 2
settings.save(world_key(app))
check("ばらつきを狭めたら、引いてある日数も狭めた幅で見る", not advance(31) and advance(1))
book = ledger_of(app)
book["trend"]["extra"] = -9
check("短い方も狭めた幅で見る", not advance(27) and advance(1))
check("間隔は1日より短くしない", rules.trend_due(0, 1, 30, extra=-40) and not rules.trend_due(0, 0, 30, extra=-40))
book = ledger_of(app)
del book["trend"]["extra"]
settings.load(world_key(app))["TREND_SPREAD_DAYS"] = 10
settings.save(world_key(app))
ROLLS[:] = [5]
check("足す日数を持たない台帳（版4まで）は日数が進んだときに引く", not advance(1)
      and ledger_of(app)["trend"]["extra"] == 5, ledger_of(app)["trend"])
check("例外が無い（ばらつき）", not ctx.errors, ctx.errors)
module.RNG = __import__("random").Random()

print("[流れ] 読み込みの包みが拾えなかったとき")
module, ctx, app = fresh()
from instantale_modloader import choices  # noqa: E402
provider = choices._store()["providers"].get(module.OWNER)
check("選択肢の組み直しに登録した", provider is not None and callable(provider.get("refresh")))
provider["refresh"](app, [])
check("組み直しで台帳を作る", ledger_of(app)["status"] == rules.READY
      and [m for m, _ in ASKED] == [module.MANAGER_EXTRACT, module.MANAGER_STANDING])
provider["refresh"](app, [])
check("同じ周回では二度確かめない", len(ASKED) == 2)

print("[流れ] 手で直した台帳")
# ゲームを閉じて台帳を手で直し、BOM 付きで保存した形。組の書き漏らしは情勢で落ちていた
store = module._store()["worlds"]
key = store.playthrough(app)
book = json.loads(json.dumps(ledger_of(app)))
book["factions"].append({"id": "f3", "name": "黒鉄の商会", "kind": "商人の組合", "note": "", "evidence": "",
                         "source": "manual"})
book["relations"] = {"f3|f1": {"stage": -2, "push": 0, "from_setting": True, "evidence": "", "updated_day": 0}}
book["towns"]["9"] = {"faction": "f9", "evidence": ""}
with io.open(store.path(key), "wb") as fh:
    fh.write(b"\xef\xbb\xbf" + json.dumps(book, ensure_ascii=False, indent=1).encode("utf-8"))
with store.lock:
    store._buckets.pop(key, None)          # 起動し直した形（読んだ控えを持っていない）
del ASKED[:]
notes_fn()({"app": app, "npc_id": "30"})
book = ledger_of(app)
check("BOM 付きでも作り直さない", book["status"] == rules.READY
      and module.MANAGER_EXTRACT not in [m for m, _ in ASKED]
      and [f["id"] for f in book["factions"]] == ["f1", "f2", "f3"], ([m for m, _ in ASKED], book["factions"]))
check("読み込みで組と見られ方を埋めて書き戻す", sorted(book["relations"]) == ["f1|f2", "f1|f3", "f2|f3"]
      and book["relations"]["f1|f3"]["stage"] == -2 and book["standing"]["f3"]["score"] == 0
      and "9" not in book["towns"], (book["relations"], book["standing"], book["towns"]))
with io.open(store.path(key), encoding="utf-8") as fh:
    check("書き戻したファイルは BOM なしで揃っている", sorted(json.load(fh)["relations"]) == ["f1|f2", "f1|f3", "f2|f3"])
ANSWERS[module.MANAGER_TREND] = {"happened": "true", "a": "黒鉄の商会", "b": "灰の結社", "direction": "-1",
                                 "rumor": "黒鉄の商会が灰の結社との取引を絞ったらしい", "reason": "x"}
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 40)
book = ledger_of(app)
check("足した勢力の組でも情勢が進む", book["events"] and book["events"][-1]["a"] in ("f2", "f3")
      and book["relations"]["f2|f3"]["stage"] == -1, (book["events"], book["relations"]))
check("例外が無い（手で直した台帳）", not ctx.errors, ctx.errors)

print("[流れ] 勢力の刺客（会話のボタンと戦闘の後）")
module, ctx, app = fresh()
notes_fn()({"app": app, "npc_id": "30"})
store = module._store()["worlds"]
key = store.playthrough(app)
with store.lock:
    book = store.load(key)
    rules.hunters_of(book).update({
        "90": {"faction": "f1", "name": "ヴァルド", "title": "異端審問官", "town": "7", "status": "met", "day": 100},
        "91": {"faction": "f1", "name": "ゼイン", "title": "異端審問官", "town": "7", "status": "met", "day": 100}})
    before_score = book["standing"]["f1"]["score"]
    store.save(key)
for npc_id, name in (("90", "ヴァルド"), ("91", "ゼイン")):
    app.world.characters[npc_id] = Character(npc_id, name)
    app.world.characters[npc_id].config = {"is_dead": False}
    app.world.characters[npc_id].current_hp = 300
app.player.current_area = "7"
end_entry = {"text": "会話を終了する", "spec": PhaseSpec("ConversationEndManager", ["90", None, "<行動: 会話を終了する>"])}
app.buttons = [{"text": "売買する", "spec": PhaseSpec("ShoppingStartManagerRemake", [])}, end_entry]
hunter_provider = choices._store()["providers"][module.OWNER + ":hunter"]
picked = hunter_provider["claim"](app, choices.View(app, app.buttons))
check("刺客との会話は「受けて立つ」だけ（ゲームの終了のボタンの spec のまま文言だけ変えて出す）",
      [c.text for c in picked or []] == ["受けて立つ"] and picked[0].base is end_entry, picked)
buttons = list(app.buttons)
choices.compose(app, buttons)
check("窓口が組むと「受けて立つ」だけが並び、ゲームのボタンは書き換えない",
      [b["text"] for b in buttons] == ["受けて立つ"] and buttons[0]["spec"] is end_entry["spec"]
      and end_entry["text"] == "会話を終了する", buttons)
check("保存の前に外すと、ゲームの一覧（売買する・会話を終了する）に戻る",
      choices.strip(buttons) == ([app.buttons[0], end_entry], True), choices.strip(buttons))
other = [{"text": "会話を終了する", "spec": PhaseSpec("ConversationEndManager", ["30", None, "x"])}]
check("ほかの相手の会話は握らない", hunter_provider["claim"](app, choices.View(app, other)) is None)
ended, covered = [], []
screen_cls = ui.Screen
original_end = screen_cls.end_conversation
original_busy = (screen_cls.busy_on, screen_cls.busy_off)
screen_cls.end_conversation = lambda self, app_, entry, follow_up, **kw: ended.append((entry, kw.get("end_text"), follow_up))
screen_cls.busy_on = lambda self, app_: covered.append("on")
screen_cls.busy_off = lambda self, app_, restore=True: covered.append(("off", restore))
try:
    picked[0].on_press(app)
    check("「受けて立つ」を押すと、ゲームの終了のボタンで会話を閉じてから戦う", ended
          and ended[0][0] is end_entry and "ヴァルドの挑戦を受けて立ち" in ended[0][1], ended)
    check("閉じる前から待機表示で覆う（会話の前の選択肢を見せない）", covered == ["on"], covered)
    started = []
    original_start = screen_cls.start_phase
    screen_cls.start_phase = lambda self, app_, phase, text: started.append(text)
    original_cls_of = ui.cls_of
    ui.cls_of = lambda name: (lambda app_, kind, ids: ("battle", kind, ids)) if name == "BattleStartManager" else None
    try:
        ended[0][2](app)
    finally:
        screen_cls.start_phase = original_start
        ui.cls_of = original_cls_of
    check("戦闘を始めるところで、元の選択肢を塗らずに解く", covered[-1] == ("off", False) and started, (covered, started))
finally:
    screen_cls.end_conversation = original_end
    screen_cls.busy_on, screen_cls.busy_off = original_busy
text = notes_fn()({"app": app, "npc_id": "90"}) or ""
check("刺客の会話に使命と勢力の構えを足す", "【刺客】あなたは白の教団の異端審問官" in text and "白の教団に属する者として" in text, text)


class Phase(object):
    def __init__(self, app, end_type=None):
        self.app, self.end_type = app, end_type


start_hook = ctx.hook("__main__:BattleStartManager.__init__")
end_hook = ctx.hook("__main__:BattleEndManager.end_phase")
start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", ["90"])
check("刺客との戦闘を見分ける", ledger_of(app)["hunters"]["90"]["status"] == "fighting")

# 戦闘の締めの頼み（`guard_battle_summarizer`）の決め打ちの2文を、刺客との勝負に差し替える（窓口の後の段。TECH.md §5.18）。
# 頼みの文は地図（exe の定数）の日本語と英語の行
from instantale_modloader import prompts as prompts_window  # noqa: E402
GUARD_JA = ("あなたはダークファンタジーTRPGのゲームマスターである。文体は常体。"
            "プレイヤーキャラはこのエリアで犯罪者として指名手配されている。"
            "先ほど衛兵に発見されて戦闘が始まり、そして終了した。以下の指示に従って生成を行え。")
GUARD_EN = ("You are the game master of a dark fantasy TRPG. Write in a plain, non-polite narrative style. "
            "The player character is wanted as a criminal in this area. Just now, they were spotted by the guards, "
            "a battle began, and then it ended. Follow the instructions below to generate the output.")
summary_sent = []


def summary_send(manager_name, message, structure=None, **kw):
    summary_sent.append((manager_name, message))
    return {"ok": True}


request_hook(ctx, "scripts.llm.llm_manager:send_request")(
    summary_send, "guard_battle_summarizer",
    [{"role": "system", "content": GUARD_JA}, {"role": "user", "content": "戦闘の記録"}], None)
# 前の版（送り口で日本語の2文を `str.replace`）の結果と同じ字
check("日本語: 締めの頼みの2文を刺客との勝負に差し替える（前の版と同じ字）",
      summary_sent[-1][1][0]["content"] == GUARD_JA.replace(
          "プレイヤーキャラはこのエリアで犯罪者として指名手配されている。",
          "プレイヤーキャラは白の教団から敵とみなされている。").replace(
          "先ほど衛兵に発見されて戦闘が始まり、そして終了した。",
          "先ほど白の教団の異端審問官であるヴァルドに勝負を挑まれ、受けて立って戦闘が始まり、そして終了した。")
      and summary_sent[-1][1][1]["content"] == "戦闘の記録", summary_sent[-1])
request_hook(ctx, "scripts.llm.llm_manager:send_request")(
    summary_send, "guard_npc_generator", [{"role": "system", "content": GUARD_JA}], None)
check("ほかの頼みには当てない", summary_sent[-1][1][0]["content"] == GUARD_JA)
# 英語の目印は手で直した表の行（`data/prompt_map_fixes.json`）。表にまだ無いときのために検査の中で足す
_tables = prompts_window._tables()
_fixes = json.loads(json.dumps(_tables[1]))
_fixes.setdefault("en", {}).setdefault("guard_battle_summarizer", {}).update({
    "プレイヤーキャラはこのエリアで犯罪者として指名手配されている。": "The player character is wanted as a criminal in this area.",
    "先ほど衛兵に発見されて戦闘が始まり、そして終了した。":
        "Just now, they were spotted by the guards, a battle began, and then it ended."})
prompts_window._DATA["fixes"] = _fixes
try:
    request_hook(ctx, "scripts.llm.english.llm_manager:send_request")(
        summary_send, "guard_battle_summarizer", [{"role": "system", "content": GUARD_EN}], None)
finally:
    prompts_window.reset()
check("英語: 締めの頼みの2文を英語の文で差し替える",
      summary_sent[-1][1][0]["content"] == (
          "You are the game master of a dark fantasy TRPG. Write in a plain, non-polite narrative style. "
          "The player character is regarded as an enemy by 白の教団. "
          "Just now, ヴァルド, 白の教団's 異端審問官, challenged them; they accepted, a battle began, and then it ended. "
          "Follow the instructions below to generate the output."), summary_sent[-1])
check("英語: 既定の肩書きは英語の語", [text for _old, text in hunter_mod.summary_lines(
    {"faction_name": "白の教団", "title": hunter_mod.DEFAULT_TITLE, "name": "ヴァルド"}, "en")][1]
      == "Just now, ヴァルド, 白の教団's Assassin, challenged them; they accepted, a battle began, and then it ended.")
check("表に無い言語（zh-Hant）の差し替える文は英語", [text for _old, text in hunter_mod.summary_lines(
    {"faction_name": "F", "title": "T", "name": "N"}, "zh-Hant")][0] == "The player character is regarded as an enemy by F.")
app.world.characters["90"].current_hp = 0
end_hook(lambda self: None, Phase(app, "won"))
book = ledger_of(app)
check("勝ったら刺客は死ぬ", book["hunters"]["90"]["status"] == "dead"
      and app.world.characters["90"].config["is_dead"] is True, book["hunters"]["90"])
check("勝ったら勢力の見られ方が下がり、来歴に刺客の名", book["standing"]["f1"]["score"] == max(-100, before_score - 10)
      and book["history"][-1]["kind"] == "hunter" and book["history"][-1]["incident"] == "白の教団の異端審問官",
      (book["standing"]["f1"], book["history"][-1:]))
check("勝ったら街の手配度が下がる", app.player.area_history["7"]["lawfulness"] == -170,
      app.player.area_history["7"])
check("勝ったら勢力に伝わることを1行出す", app.texts[-1:] == ["白の教団の異端審問官を討ったことは、白の教団の者たちにもすぐに伝わるだろう。"],
      app.texts)
start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", ["91"])


def game_end_escaped(self):
    app.player.area_history["7"]["lawfulness"] -= 10      # ゲームは衛兵との戦闘として、逃げても 10 下げる


end_hook(game_end_escaped, Phase(app, "escaped"))
check("逃げたら刺客は生きていて、また現れる", ledger_of(app)["hunters"]["91"]["status"] == "escaped"
      and app.world.characters["91"].config["is_dead"] is False)
check("逃げたらゲームが下げた手配度を戦闘の前へ戻す", app.player.area_history["7"]["lawfulness"] == -170,
      app.player.area_history["7"])
start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", ["91"])
start_hook(lambda self, *a, **k: None, Phase(app), app, "guard", None)
end_hook(lambda self: None, Phase(app, "won"))
check("刺客でない戦闘が後に始まれば前の印を持ち越さない", ledger_of(app)["hunters"]["91"]["status"] == "fighting")
check("例外が無い（刺客）", not ctx.errors, ctx.errors)

print("[流れ] 刺客との戦闘の途中で起動し直す")
# 台帳（state\）は残り、印はメモリと一緒に消える。続きの戦闘はセーブのボタンから始まり `BattleStartManager` を通らない
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["92"] = {"faction": "f1", "name": "ミラ", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["92"] = Character("92", "ミラ")
app.world.characters["92"].config = {"is_dead": False}
app.world.characters["92"].current_hp = 300
start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", ["92"])
check("戦闘の印を台帳の行にも写す", ledger_of(app)["hunters"]["92"].get("fight", {}).get("wanted") == -170,
      ledger_of(app)["hunters"]["92"])


def reapplied():
    """起動し直した（注入し直した）後。台帳は残したまま当て直す。"""
    again = FakeCtx()
    module.apply(again)
    # ロードの後はローダの窓口 `loads` に預けてある（包むのはローダの1枚。刺客の after_load もそこに乗る）
    check("起動し直すと刺客もロードの窓口に登録し直す",
          module.OWNER + ":hunter" in loads.owners(loads.LOAD), loads.owners(loads.LOAD))
    load_hook = again.hook(loads.TARGETS[loads.LOAD])
    return again, load_hook, again.hook("__main__:BattleEndManager.end_phase")


ctx2, load_hook, end_hook2 = reapplied()
app.current_enemy_dict = {"ミラ": app.world.characters["92"]}
load_hook(lambda self, *a, **k: None, app)
end_hook2(game_end_escaped, Phase(app, "escaped"))
check("起動し直した後に逃げても、刺客は逃げた扱いで手配度は戦闘の前へ戻る",
      ledger_of(app)["hunters"]["92"]["status"] == "escaped" and "fight" not in ledger_of(app)["hunters"]["92"]
      and app.player.area_history["7"]["lawfulness"] == -170,
      (ledger_of(app)["hunters"]["92"], app.player.area_history["7"]))
start_hook2 = ctx2.hook("__main__:BattleStartManager.__init__")
start_hook2(lambda self, *a, **k: None, Phase(app), app, "specific", ["92"])
ctx3, load_hook3, end_hook3 = reapplied()
app.current_enemy_dict = {"ミラ": app.world.characters["92"]}
app.world.characters["92"].current_hp = 0
end_hook3(lambda self: None, Phase(app, "won"))     # 読み込みを通らない注入し直しでも、戦闘の終わりで立て直す
check("注入し直した後に勝っても、刺客は死ぬ", ledger_of(app)["hunters"]["92"]["status"] == "dead"
      and app.world.characters["92"].config["is_dead"] is True, ledger_of(app)["hunters"]["92"])
# ロードの直後にはまだ敵が戻っていない（実機）。戦闘の画面を組み直すときに立て直す。敵は名前の鍵で、id は None（実機）
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["94"] = {"faction": "f1", "name": "ネロ", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["94"] = Character("94", "ネロ")
app.world.characters["94"].config = {"is_dead": False}
app.world.characters["94"].current_hp = 300
before_fight = app.player.area_history["7"]["lawfulness"]
ctx3.hook("__main__:BattleStartManager.__init__")(lambda self, *a, **k: None, Phase(app), app, "specific", ["94"])
ctx4, load_hook4, end_hook4 = reapplied()
app.current_enemy_dict = {}
load_hook4(lambda self, *a, **k: None, app)            # 読み込んだ時点では敵が居ない
restored = Character(None, "ネロ")
app.current_enemy_dict = {"ネロ": restored}
app.in_battle = "normal"
choices._store()["providers"][module.OWNER + ":hunter"]["refresh"](app, [])
end_hook4(game_end_escaped, Phase(app, "escaped"))
check("戦闘の画面の組み直しで立て直す（敵は名前の鍵・id は None）",
      ledger_of(app)["hunters"]["94"]["status"] == "escaped"
      and app.player.area_history["7"]["lawfulness"] == before_fight,
      (ledger_of(app)["hunters"]["94"], app.player.area_history["7"]))
# 続きの戦闘の画面は組み直しを通らない。読み込んですぐ「逃げる」を押しても、押した時点（敵はまだ居る）で立て直す
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["96"] = {"faction": "f1", "name": "イーダ", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["96"] = Character("96", "イーダ")
app.world.characters["96"].config = {"is_dead": False}
app.world.characters["96"].current_hp = 300
before_fight = app.player.area_history["7"]["lawfulness"]
ctx4.hook("__main__:BattleStartManager.__init__")(lambda self, *a, **k: None, Phase(app), app, "specific", ["96"])
ctx5, _load_hook5, end_hook5 = reapplied()
app.current_enemy_dict = {"イーダ": Character(None, "イーダ")}
app.in_battle = "normal"
check("押下は握らない", choices._store()["providers"][module.OWNER + ":hunter"]["intercept"](app, {}, 3) is None)
app.current_enemy_dict = {}                             # ゲームは逃げると敵を空にしてから戦闘を終える
end_hook5(game_end_escaped, Phase(app, "escaped"))
check("戦闘の画面で押した時点で立て直す",
      ledger_of(app)["hunters"]["96"]["status"] == "escaped"
      and app.player.area_history["7"]["lawfulness"] == before_fight,
      (ledger_of(app)["hunters"]["96"], app.player.area_history["7"]))
app.in_battle = None
check("例外が無い（起動し直し）", not ctx2.errors and not ctx3.errors and not ctx4.errors and not ctx5.errors,
      (ctx2.errors, ctx3.errors, ctx4.errors, ctx5.errors))

# 名前だけの一致は、戦った街に居るときに限る（別の戦闘の同じ名前の敵に印を立てない）
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["91"] = {"faction": "f1", "name": "ユナ", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["91"] = Character("91", "ユナ")
app.world.characters["91"].config = {"is_dead": False}
app.world.characters["91"].current_hp = 300
ctx5.hook("__main__:BattleStartManager.__init__")(lambda self, *a, **k: None, Phase(app), app, "specific", ["91"])
ctx6, _load_hook6, end_hook6 = reapplied()
app.player.current_area = "1"
app.current_enemy_dict = {"ユナ": Character(None, "ユナ")}
app.in_battle = "normal"
choices._store()["providers"][module.OWNER + ":hunter"]["refresh"](app, [])
end_hook6(game_end_escaped, Phase(app, "escaped"))
check("別の街の戦闘の同じ名前の敵では立て直さない", ledger_of(app)["hunters"]["91"]["status"] == "fighting",
      ledger_of(app)["hunters"]["91"])
app.player.current_area = "7"
app.current_enemy_dict = {"ユナ": Character(None, "ユナ")}
choices._store()["providers"][module.OWNER + ":hunter"]["refresh"](app, [])
end_hook6(game_end_escaped, Phase(app, "escaped"))
check("戦った街に居れば名前の一致で立て直す", ledger_of(app)["hunters"]["91"]["status"] == "escaped",
      ledger_of(app)["hunters"]["91"])

# 手配度の記録が無い街。戦闘でゲームが記録を作って下げても、逃げた後は素の平常値（10）へ戻す
app.player.current_area = "0"
app.player.area_history.pop("0", None)
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["90"] = {"faction": "f1", "name": "セラ", "title": "異端審問官", "town": "0",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["90"] = Character("90", "セラ")
app.world.characters["90"].config = {"is_dead": False}
app.world.characters["90"].current_hp = 300
start6 = ctx6.hook("__main__:BattleStartManager.__init__")
start6(lambda self, *a, **k: None, Phase(app), app, "specific", ["90"])
app.player.area_history["0"] = {"lawfulness": 0, "achievements": []}     # ゲームが逃走で作って 10 下げた形
app.current_enemy_dict = {}
end_hook6(game_end_escaped, Phase(app, "escaped"))
check("記録の無い街から逃げたら手配度を素の平常値へ戻す", app.player.area_history["0"]["lawfulness"] == 10,
      app.player.area_history["0"])
app.player.area_history.pop("0", None)
app.player.current_area = "7"
app.in_battle = None
check("例外が無い（街と記録）", not ctx6.errors, ctx6.errors)
ctx5, end_hook5 = ctx6, end_hook6       # 後ろの節は ctx5 の包みを呼ぶ。当て直した今の世代に付け替える（窓口の答えは今の世代のもの）

print("[流れ] 刺客は雇えない ModNPC（作る → 受けて立つ → 討つと世界から消える）")


class Facility:
    def __init__(self, facility_id):
        self.id, self.characters, self.owner = facility_id, [], None


def build_hunter(**fields):
    made = Character(None, None)
    made.__dict__.update({k: v for k, v in fields.items() if k != "inventory"})
    made.config = dict(fields.get("config") or {}, is_dead=False)
    made.max_hp = made.original_max_hp = made.current_hp = 100
    return made


module, ctx, app = fresh()
notes_fn()({"app": app, "npc_id": "30"})
hunter_mod = sys.modules[MOD_NAME + ".hunter"]
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
from instantale_modloader.state import world_key  # noqa: E402
record = settings.load(world_key(app))
record["HUNTER_HOSTILE_RATE"], record["HUNTER_WARY_RATE"], record["HUNTER_GAP_DAYS"] = 100, 100, 0
record["HUNTER_GAP_SPREAD_DAYS"], record["HUNTER_GAP_MIN_DAYS"] = 0, 0
settings.save(world_key(app))
store = module._store()["worlds"]
key = store.playthrough(app)
with store.lock:
    book = store.load(key)
    book["towns"]["7"] = {"faction": "f1"}
    book["standing"]["f1"].update(score=-100, title_stage=-2)
    store.save(key)
gate = Facility("70")
app.world.areas["7"].nodes["0"] = types.SimpleNamespace(facilities={"70": gate})
app.player.current_area, app.player.location, app.buttons = "7", gate, []
detailed = []


def fill_detail(character):
    """ゲームの詳細生成。埋めた後に実体を作り直して名簿を差し替える（実機）。"""
    npc_id = next(k for k, v in app.world.characters.items() if v is character)
    detailed.append(npc_id)
    again = build_hunter(**character.__dict__)
    app.world.characters[npc_id] = again


app.generate_npc_detail = fill_detail
waits = []
kept = (modnpc.gate_is_live, ui.Screen.when_idle, ui.Screen.busy_on, ui.Screen.busy_off, sys.modules.get("scripts.characters"))
modnpc.gate_is_live = lambda: True
ui.Screen.when_idle = lambda self, app_, fn, **k: waits.append(k.get("tag"))
ui.Screen.busy_on = lambda self, app_: None
ui.Screen.busy_off = lambda self, app_, restore=True: None
sys.modules["scripts.characters"] = types.SimpleNamespace(Character=build_hunter)
globals()["ConversationStartManager"] = type("ConversationStartManager", (), {})
ANSWERS[hunter_mod.MANAGER_NAME] = {"title": "異端審問官", "name": "ヴァルド", "profile": "経歴", "personality": "冷徹",
                                    "speech_style": "短い", "look_description": "長身", "category": "middle-aged man",
                                    "look": "middle-aged man, scar"}
try:
    ctx.hook("__main__:MovePhaseManager.move_phase")(lambda self, *a, **k: None, Phase(app))
    rows = ledger_of(app).get("hunters") or {}
    hunter_id = next(iter(rows), "")
    check("作った刺客は雇えない ModNPC で、台帳にその id で載る", modnpc.is_unhireable(hunter_id) and detailed == [hunter_id]
          and rows[hunter_id]["status"] == "ready", (rows, detailed))
    person = app.world.characters.get(hunter_id)
    check("着いた施設に居る（詳細を埋めて作り直された実体のほう）", getattr(person, "location", None) is gate
          and hunter_id in gate.characters, getattr(person, "location", None))
    check("強さは作り直された実体に付ける（控えにも入る）",
          (modnpc._persisted_entry(app, module.OWNER, hunter_id) or {}).get("snapshot", {}).get("experience_level")
          == person.experience_level)
    hidden = modnpc.hide(app)
    seen = (list(app.world.characters), list(app.save_data_dict["npcs"]), list(gate.characters))
    modnpc.restore(app, hidden)
    check("保存の間は名簿・素データ・施設のどれにも出ない", not any(hunter_id in one for one in seen), seen)
    check("呼び止めを待つ", waits == ["hunter"], waits)
    text = notes_fn()({"app": app, "npc_id": hunter_id}) or ""
    check("会話に使命と勢力の構えを足す（雇えない MOD の人物でも、刺客なら勢力の一員）",
          "【刺客】" in text and "白の教団に属する者として" in text, text)
    start_hook, end_hook = (ctx.hook("__main__:BattleStartManager.__init__"), ctx.hook("__main__:BattleEndManager.end_phase"))
    start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", [hunter_id])
    end_hook(lambda self: None, Phase(app, "escaped"))
    check("逃げたら世界に残る", ledger_of(app)["hunters"][hunter_id]["status"] == "escaped"
          and hunter_id in app.world.characters)
    start_hook(lambda self, *a, **k: None, Phase(app), app, "specific", [hunter_id])
    end_hook(lambda self: None, Phase(app, "won"))
    check("討ったら世界・施設・控えから消え、台帳には討ったことが残る",
          hunter_id not in app.world.characters and hunter_id not in gate.characters
          and hunter_id not in app.save_data_dict["npcs"] and hunter_id not in modnpc.registry()
          and modnpc._persisted_entry(app, module.OWNER, hunter_id) is None
          and ledger_of(app)["hunters"][hunter_id]["status"] == "dead", ledger_of(app)["hunters"])
    check("誰にでも効く層（会話の構え）は残る", notes_fn() is not None)
    check("例外が無い（ModNPC の刺客）", not ctx.errors, ctx.errors)
finally:
    modnpc.gate_is_live, ui.Screen.when_idle, ui.Screen.busy_on, ui.Screen.busy_off = kept[:4]
    del globals()["ConversationStartManager"]
    if kept[4] is None:
        sys.modules.pop("scripts.characters", None)
    else:
        sys.modules["scripts.characters"] = kept[4]

print("[流れ] 仲間の数で刺客の HP を増やす")
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["98"] = {"faction": "f1", "name": "ヴィゴ", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
app.world.characters["98"] = Character("98", "ヴィゴ")
app.world.characters["98"].config = {"is_dead": False}
app.world.characters["98"].max_hp = 1000
app.world.characters["98"].current_hp = 1000
app.world.characters["30"] = app.world.characters.get("30") or Character("30", "カイ")
app.world.characters["31"] = app.world.characters.get("31") or Character("31", "ルナ")
saved_party = app.party
app.party = ["player", "30", "31"]
saved_ids = ui.party_member_ids
ui.party_member_ids = lambda a: [m for m in a.party if m != "player"]
try:
    ctx5.hook("__main__:BattleStartManager.__init__")(lambda self, *a, **k: None, Phase(app), app, "specific", ["98"])
    hunter98 = app.world.characters["98"]
    check("仲間2人なら戦闘の間の HP は 2.5 倍", hunter98.max_hp == 2500 and hunter98.current_hp == 2500,
          (hunter98.max_hp, hunter98.current_hp))
    check("戻す値を台帳の印にも写す", ledger_of(app)["hunters"]["98"]["fight"].get("base_hp") == 1000,
          ledger_of(app)["hunters"]["98"])
    hunter98.current_hp = 1250
    end_hook5(game_end_escaped, Phase(app, "escaped"))
    check("決着で元の HP に戻し、減った割合は保つ", hunter98.max_hp == 1000 and hunter98.current_hp == 500,
          (hunter98.max_hp, hunter98.current_hp))
finally:
    app.party = saved_party
    ui.party_member_ids = saved_ids
check("例外が無い（仲間の数）", not ctx5.errors, ctx5.errors)

print("[流れ] 敵の体力と一撃に率を掛ける MOD（319）が居るとき")
from instantale_modloader import combat as combat_window  # noqa: E402
combat_window.declare(combat_window.ENEMY_SCALER, lambda a, h: True, owner="319_battle_tactics")
with store.lock:
    book = store.load(key)
    rules.hunters_of(book)["99"] = {"faction": "f1", "name": "ウルス", "title": "異端審問官", "town": "7",
                                     "status": "met", "day": 100}
    store.save(key)
hunter99 = Character("99", "ウルス")
hunter99.config = {"is_dead": False}
hunter99.max_hp = hunter99.original_max_hp = hunter99.current_hp = 1000
app.world.characters["99"] = hunter99
app.party = ["player", "30", "31"]
saved_ids = ui.party_member_ids
ui.party_member_ids = lambda a: [m for m in a.party if m != "player"]
try:
    ctx5.hook("__main__:BattleStartManager.__init__")(lambda self, *a, **k: None, Phase(app), app, "specific", ["99"])
    check("319 が居れば自分では伸ばさない", hunter99.max_hp == 1000, hunter99.max_hp)
    other_enemy = Character(None, "衛兵")
    check("窓口に刺客の体力の率を答える（刺客の率 × 仲間の分）",
          combat_window.enemy_percent(combat_window.ENEMY_HP, app, hunter99, 250) == 125 * 2.5
          and combat_window.enemy_percent(combat_window.ENEMY_HP, app, Character(None, "ウルス"), 250) == 125 * 2.5
          and combat_window.enemy_percent(combat_window.ENEMY_HP, app, other_enemy, 250) == 250)
    check("窓口に刺客の一撃の率を答える（ほかの敵は 319 の既定のまま）",
          combat_window.enemy_percent(combat_window.ENEMY_DAMAGE, app, hunter99, 12) == 20
          and combat_window.enemy_percent(combat_window.ENEMY_DAMAGE, app, other_enemy, 12) == 12)
    # 319 が伸ばした（元の HP まで 3 つとも）。刺客は戦闘の後も残る人物なので、決着で元へ戻す
    hunter99.original_max_hp = hunter99.max_hp = 3125
    hunter99.current_hp = 1250
    end_hook5(game_end_escaped, Phase(app, "escaped"))
    check("決着で 319 の分も戻す（元の HP まで）。減った割合は保つ",
          (hunter99.original_max_hp, hunter99.max_hp, hunter99.current_hp) == (1000, 1000, 400),
          (hunter99.original_max_hp, hunter99.max_hp, hunter99.current_hp))
finally:
    app.party = saved_party
    ui.party_member_ids = saved_ids
    combat_window.forget("319_battle_tactics")
check("戦っていなければ答えない", combat_window.enemy_percent(combat_window.ENEMY_DAMAGE, app, hunter99, 12) == 12)
check("例外が無い（319 が居るとき）", not ctx5.errors, ctx5.errors)

print("[流れ] 次の刺客までの日数は現れた日から")
module, ctx, app = fresh()
notes_fn()({"app": app, "npc_id": "30"})
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
from instantale_modloader.state import world_key  # noqa: E402
record = settings.load(world_key(app))
record["HUNTER_HOSTILE_RATE"], record["HUNTER_WARY_RATE"], record["HUNTER_GAP_DAYS"] = 100, 100, 10
record["HUNTER_GAP_SPREAD_DAYS"], record["HUNTER_GAP_MIN_DAYS"] = 0, 0
settings.save(world_key(app))
store = module._store()["worlds"]
key = store.playthrough(app)
with store.lock:
    book = store.load(key)
    book["towns"]["7"] = {"faction": "f1"}
    book["standing"]["f1"]["score"] = -100
    rules.hunters_of(book)["95"] = {"faction": "f1", "name": "ゼルダ", "title": "異端審問官", "town": "7",
                                     "status": "escaped", "day": 90}
    store.save(key)
app.world.characters["95"] = Character("95", "ゼルダ")
app.world.characters["95"].config = {"is_dead": False}
app.player.current_area = "7"
app.player.location = types.SimpleNamespace(id="70")
app.buttons = []
waits, talks = [], []
app.process_choice = lambda phase, text: talks.append(text)
saved_ui = (ui.Screen.when_idle, ui.cls_of, modfacility.is_top_screen)
top = {"ok": False}
ui.Screen.when_idle = lambda self, app_, then, **kw: waits.append((then, kw.get("cancel_if")))
ui.cls_of = lambda name: (lambda app_, npc_id: ("phase", npc_id))
modfacility.is_top_screen = lambda buttons: top["ok"]
move = ctx.hook("__main__:MovePhaseManager.move_phase")
try:
    move(lambda self, *a, **k: None, Phase(app))
    check("逃げた刺客も抽選が当たれば呼び止めを待つ", len(waits) == 1)
    check("待っている間は次の刺客までの日数を書かない", "hunter_day" not in ledger_of(app), ledger_of(app).get("hunter_day"))
    move(lambda self, *a, **k: None, Phase(app))
    check("待っている間の次の到着では呼び止めを重ねない", len(waits) == 1)
    waits[-1][0]()                      # 着いた先が衛兵の画面だった（取りやめ）
    check("取りやめたら日数を使わず、逃げたまま", "hunter_day" not in ledger_of(app)
          and ledger_of(app)["hunters"]["95"]["status"] == "escaped" and not talks, ledger_of(app)["hunters"]["95"])
    move(lambda self, *a, **k: None, Phase(app))
    check("取りやめの後の到着でまた呼び止めを待つ", len(waits) == 2)
    top["ok"] = True
    waits[-1][0]()
    check("現れたら日数を書く", ledger_of(app).get("hunter_day") == app.world.days_elapsed
          and ledger_of(app)["hunters"]["95"]["status"] == "met" and talks == ["ゼルダ"],
          (ledger_of(app).get("hunter_day"), ledger_of(app)["hunters"]["95"], talks))
    check("現れたら次の刺客までの日数を引いて控える（ばらつき 0・最低 0 で基準 10）",
          ledger_of(app).get("hunter_gap") == 10, ledger_of(app).get("hunter_gap"))
    from instantale_modloader import arrivals  # noqa: E402
    check("呼び止めたら、その刺客との会話の第一声をローダの窓口に予約する",
          (module.OWNER + ":hunter", "95") in arrivals.openings(), arrivals.openings())
    # 第一声の文の言語は窓口が渡すリクエストの言語（`call.lang`）で選ぶ（画面の言語ではない）
    reserved = arrivals._openings()[module.OWNER + ":hunter"]["text"]
    english_opening = reserved(types.SimpleNamespace(app=app, lang="en"))
    with i18n.override("en"):
        japanese_opening = reserved(types.SimpleNamespace(app=app, lang="ja"))
    check("英語のプロンプトの第一声は英語（画面が日本語でも）",
          english_opening.startswith("<Situation: While ") and "As 白の教団's 異端審問官" in english_opening
          and "You have challenged" in english_opening and "以前にも" not in english_opening, english_opening)
    check("日本語のプロンプトの第一声は日本語（画面が英語でも）",
          japanese_opening.startswith("<状況: ") and "以前にも" in japanese_opening, japanese_opening)
    sent_opening = []
    ctx.hook(arrivals.OPENING_TARGET)(lambda *a, **k: sent_opening.append(k["messages"][-1]["content"]),
                                      messages=[{"role": "user", "content": "<行動: 話しかける>"}],
                                      character_instance=app.world.characters["95"])
    check("その刺客との会話の第一声は、前にも挑んだ刺客の名乗りに差し替わる",
          sent_opening and "白の教団の異端審問官" in sent_opening[0] and "以前にも" in sent_opening[0], sent_opening)
    with store.lock:
        book = store.load(key)
        book["hunters"]["95"]["status"] = "escaped"
        store.save(key)
    move(lambda self, *a, **k: None, Phase(app))
    check("現れてから日数が経つまでは、逃げた刺客も現れない", len(waits) == 2)
    # 同じ勢力の不服の仲間が居ると、呼び止めは窓口 `showdown` が進める
    from instantale_modloader import bonds, combat, showdown  # noqa: E402
    with store.lock:
        book = store.load(key)
        book["hunters"]["95"]["status"] = "ready"
        book.pop("hunter_day", None)
        store.save(key)
    kept_showdown = showdown.launch, showdown.engaged, bonds.party, bonds.topic_view
    launches, engaged = [], {"on": True}
    showdown.launch = lambda app_, owner, npc_id, data=None, **kw: launches.append((npc_id, data, kw)) or True
    showdown.engaged = lambda app_: engaged["on"]
    bonds.party, bonds.topic_view = lambda app_: ["31"], lambda app_, npc_id, key_: bonds.RESENT
    with store.lock:
        book = store.load(key)
        book.setdefault("people", {})["31"] = {"faction": "f1", "role": rules.MEMBER, "town": "7"}
        store.save(key)
    said = []
    kept_say, ui.Screen.say = ui.Screen.say, lambda self, app_, text: said.append(text)
    try:
        count = len(waits)
        move(lambda self, *a, **k: None, Phase(app))
        check("ほかの対決があれば、刺客はこの回を見送る", len(waits) == count)
        engaged["on"] = False
        move(lambda self, *a, **k: None, Phase(app))
        waits[-1][0]()
        check("不服の仲間が居れば showdown に任せる", len(waits) == count + 1 and [row[0] for row in launches] == ["95"],
              (len(waits), launches))
        check("会話が始まるまでは、現れたと控えず、登場の文も出さない", ledger_of(app)["hunters"]["95"]["status"] == "ready"
              and "hunter_day" not in ledger_of(app) and not said and "ゼルダ" in launches[0][2]["appear"],
              (ledger_of(app)["hunters"]["95"], said))
        check("街を離れたら取りやめる理由を渡す", launches[0][2]["cancel_if"]() is None)
        showdown._story(module.OWNER + ":made").started(app, {"npc": "95", "data": launches[0][1]})
        check("会話が始まったら現れたと控える", ledger_of(app)["hunters"]["95"]["status"] == "met"
              and ledger_of(app).get("hunter_day") == app.world.days_elapsed, ledger_of(app)["hunters"]["95"])
        story = showdown._story(module.OWNER + ":adventurer")
        kept_scaler = combat.enemy_scaler
        bonds.party = lambda app_: []
        try:
            combat.enemy_scaler = lambda: ""
            check("319 が無ければ、冒険者の刺客にも体力の率を掛けない", story.scale(app, {"data": {}})[0] == 100)
            combat.enemy_scaler = lambda: "319"
            check("319 があれば、設定の率を使う", story.scale(app, {"data": {}})[0] == 125)
        finally:
            combat.enemy_scaler = kept_scaler
    finally:
        showdown.launch, showdown.engaged, bonds.party, bonds.topic_view = kept_showdown
        ui.Screen.say = kept_say
finally:
    ui.Screen.when_idle, ui.cls_of, modfacility.is_top_screen = saved_ui
check("例外が無い（日数）", not ctx.errors, ctx.errors)

print("[世界を作るとき]")
WORLD_PROMPT = "面白そうな世界の概要を生成してください。\n【構造のルール】\n- 3層\n\n【注意】\n- 命名において…"
added = material.with_world_organizations(WORLD_PROMPT)
check("【注意】の前に【勢力】を足す", added is not None and added.index("【勢力】") < added.index("【注意】")
      and "2〜4つ" in added and added.startswith("面白そうな"), added)
check("二度は足さない", material.with_world_organizations(added) is None)
check("世界の生成でない頼みには足さない", material.with_world_organizations("会話を要約して下さい。") is None)
check("【注意】が無ければ末尾", material.with_world_organizations("【構造のルール】\n- x").endswith(
    material.WORLD_ORGANIZATIONS))

module, ctx, app = fresh(enable=False)
module.ORGANIZE_NEW_WORLDS = True
SENT_WORLD = []


def world_send(manager_name, message, structure=None, **kw):
    SENT_WORLD.append((manager_name, message))
    return {"ok": True}


# 世界の生成の頼みはローダの窓口（`prompts.window`）に預けてある。llm_manager の送り口の包みを呼ぶ
send_hook = request_hook(ctx, module.GENERATE_TARGETS[0])
send_hook(world_send, "create_world_overview",
          [{"role": "system", "content": "スキーマ"}, {"role": "user", "content": WORLD_PROMPT}], None)
check("世界の生成の頼みに足す", "【勢力】" in SENT_WORLD[-1][1][1]["content"]
      and SENT_WORLD[-1][1][0]["content"] == "スキーマ")
send_hook(world_send, "create_story", [{"role": "user", "content": WORLD_PROMPT}], None)
check("ほかの頼みには足さない", "【勢力】" not in SENT_WORLD[-1][1][0]["content"])
written = []
ctx.hook(module.WORLD_SAVE_TARGET)(lambda file_path, data: written.append(file_path),
                                   "C:/x/worlds/新しい世界/world_data.json",
                                   {"world_data": {"name": "新しい世界"}})
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
check("作った世界の勢力を有効にする", written and settings.load("新しい世界", fresh=True).get("ENABLED") is True)
module.ORGANIZE_NEW_WORLDS = False
del SENT_WORLD[:]
send_hook(world_send, "create_world_overview", [{"role": "user", "content": WORLD_PROMPT}], None)
check("設定を切っていれば足さない", "【勢力】" not in SENT_WORLD[-1][1][0]["content"])
# 日本語の段は前の版と同じ字（前の版の定数の写し）で、【注意】の前に入る
OLD_WORLD_ORGANIZATIONS = """【勢力】
- この世界の世界観に沿った組織を2〜4つ設ける。数は世界観に合わせて決める
- 組織とは、国・教団・企業・結社・一族など、固有の名前を持つ一つのまとまり。同じ仕事や身分の人々をまとめた呼び名（〜屋・〜業者など）は組織にしない
- 冒険者（またはそれに当たる人々）とそのギルド・組合は組織にしない。ギルドに組織のような名前を付けない
- 組織の名前はこの世界の言葉で付け、どの世界にもありそうな名前に寄せない
- 手順2の地理の説明（structure_description）の後半に、各組織の名前・性格・力の及ぶ地域・組織どうしの関係（対立・協力・緊張など）を書く
- 各エリアの拠点の概要文に、その拠点で力を持つ組織の名前を書く。どの組織にも属さない拠点があってもよい
- 組織はこの世界の住人が知っている存在として書く
"""
check("日本語: 足す段と足した頼みは前の版と同じ字", material.WORLD_ORGANIZATIONS == OLD_WORLD_ORGANIZATIONS
      and material.with_world_organizations(WORLD_PROMPT)
      == WORLD_PROMPT.replace("【注意】", OLD_WORLD_ORGANIZATIONS + "\n【注意】", 1)
      and material.with_world_organizations("【構造のルール】\n- x  \n")
      == "【構造のルール】\n- x\n\n" + OLD_WORLD_ORGANIZATIONS)
# 英語の世界の生成の頼み（英語表示の実機の記録を縮めた文）。目印の英語の形は窓口が地図（exe の定数）から引き直す
WORLD_PROMPT_EN = ("Please generate an overview of an interesting world.\n[Procedure]\n"
                   "2. Explain the world's detailed structure, the geographical relationships, and the names and "
                   "information of each region in natural language.\n\n"
                   "[Structure Rules]\n- For game system reasons, the world consists of three layers.\n\n"
                   "[Area Generation Elements]\n1. Generate the name of a single settlement that serves as the base.\n\n"
                   "[Notes]\n- When naming things, do not include readings or translations in parentheses.")
added_en = material.with_world_organizations(WORLD_PROMPT_EN, "en")
check("英語: [Notes] の前に英語の段を足す", added_en is not None
      and added_en.index("[Factions]\n- Establish 2 to 4 organizations") < added_en.index("[Notes]")
      and added_en.startswith(WORLD_PROMPT_EN.split("[Notes]")[0] + "[Factions]")
      and added_en.endswith("this world\n\n[Notes]\n- When naming things, do not include readings or translations "
                            "in parentheses."), added_en)
check("英語: 日本語の文は入らない", added_en is not None and not re.search("[぀-ヿ一-鿿]", added_en),
      added_en)
check("英語: 二度は足さない", material.with_world_organizations(added_en, "en") is None)
check("英語: 世界の生成でない頼みには足さない", material.with_world_organizations("Summarize the conversation.", "en") is None)
check("表に無い言語（zh-Hant）の段は英語", "[Factions]\n" in (material.with_world_organizations(
    "【構造のルール】\n- x\n\n【注意】\n- y", "zh-Hant") or ""))
module.ORGANIZE_NEW_WORLDS = True
request_hook(ctx, "scripts.llm.english.llm_manager_world_generate:send_request")(
    world_send, "create_world_overview",
    [{"role": "system", "content": "You are responsible for generating the world itself."},
     {"role": "user", "content": WORLD_PROMPT_EN}], None)
check("英語: 英語の送り口の世界の生成の頼みにも足す", SENT_WORLD[-1][1][1]["content"] == added_en
      and SENT_WORLD[-1][1][0]["content"] == "You are responsible for generating the world itself.", SENT_WORLD[-1])
module.ORGANIZE_NEW_WORLDS = False

print("[流れ] 新しいキャラは出自から")
module, ctx, app = fresh()
app.player.area_history = {"0": {"lawfulness": 10, "achievements": [], "residency": {"total_days": 3}}}
for fn in ctx.ready:
    fn()
book = ledger_of(app)
check("出自の頼みを使う", ASKED[1][1][0]["content"] == material.STANDING_SYSTEM
      and "白の教団に故郷を追われた" in ASKED[1][1][1]["content"])
check("出自の判定の段をそのまま使う", book["standing"]["f1"]["score"] == -80
      and book["standing"]["f2"]["score"] == 40, book["standing"])

print("[流れ] 設定に勢力が無い世界に組織を設ける")
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = {"factions": [], "towns": [], "relations": [], "peaceful": "false"}
ANSWERS[module.MANAGER_DESIGN] = {"factions": [
    {"name": "灯守の会", "kind": "結社", "note": "灯を守る", "towns": ["0", "1"]},
    {"name": "潮騒商会", "kind": "商会", "note": "港を握る", "towns": ["1", "7", "99"]}],
    "relations": [{"a": "灯守の会", "b": "潮騒商会", "stage": -1}], "peaceful": "false"}
for fn in ctx.ready:
    fn()
check("切っていれば設けない", ledger_of(app)["status"] == rules.NONE
      and module.MANAGER_DESIGN not in [m for m, _ in ASKED])
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = {"factions": [], "towns": [], "relations": [], "peaceful": "false"}
ANSWERS[module.MANAGER_DESIGN] = {"factions": [
    {"name": "灯守の会", "kind": "結社", "note": "灯を守る", "towns": ["0", "1"]},
    {"name": "潮騒商会", "kind": "商会", "note": "港を握る", "towns": ["1", "7", "99"]}],
    "relations": [{"a": "灯守の会", "b": "潮騒商会", "stage": -1}], "peaceful": "false"}
ANSWERS[module.MANAGER_STANDING] = {"standings": []}
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
from instantale_modloader.state import world_key  # noqa: E402
record = settings.load(world_key(app))
record["ADD_ORGANIZATIONS"] = True
settings.save(world_key(app))
for fn in ctx.ready:
    fn()
book = ledger_of(app)
check("抽出で勢力が無ければ設計を聞く", [m for m, _ in ASKED] == [
    module.MANAGER_EXTRACT, module.MANAGER_DESIGN, module.MANAGER_STANDING], [m for m, _ in ASKED])
check("設計した組織で台帳を作る（街は先の組織が勝つ・知らない街は捨てる）",
      book["status"] == rules.READY and [f["name"] for f in book["factions"]] == ["灯守の会", "潮騒商会"]
      and book["towns"] == {"0": {"faction": "f1", "evidence": ""}, "1": {"faction": "f1", "evidence": ""},
                            "7": {"faction": "f2", "evidence": ""}}, book["towns"])
check("設計した関係は動きにくい", book["relations"]["f1|f2"] == dict(
    book["relations"]["f1|f2"], stage=-1, from_setting=True))
by_name_design = rules.build_designed_ledger(
    {"factions": [{"name": "Pale Mother Covenant", "towns": ["Wightwood", "Nowhere"]},
                  {"name": "Crow Syndicate", "towns": ["7"]}]},
    ["1", "7"], day=1, town_names={"1": "Wightwood", "7": "Crowspire"})
check("設計の街を名前で返しても id に引く（英語のゲームの答え）",
      by_name_design["towns"] == {"1": {"faction": "f1", "evidence": ""}, "7": {"faction": "f2", "evidence": ""}},
      by_name_design["towns"])
check("答えが無い調整は土台のまま（f2 は手配 -160 で -80）",
      book["standing"]["f2"]["score"] == -80 and book["standing"]["f1"]["score"] == 10, book["standing"])

print("[規則] 最初の立ち位置")
records = rules.town_records({"0": {"achievements": ["a"] * 7, "residency": {"total_days": 120},
                                    "lawfulness": 10},
                              "1": {"achievements": [], "residency": {"total_days": 5}, "lawfulness": -5},
                              "2": {"achievements": [], "lawfulness": -150},
                              "3": {"achievements": ["a"] * 5, "residency": {"total_days": 229},
                                    "lawfulness": -170},
                              "4": {"achievements": ["a"] * 5, "residency": {"total_days": 100},
                                    "lawfulness": -20}})
check("街ごとの記録", records["0"]["days"] == 120 and len(records["0"]["deeds"]) == 7
      and records["2"]["days"] == 0 and records["1"]["law"] == -5)
check("新しいキャラの見分け", rules.is_new_character({"0": {"deeds": [], "days": 10, "law": 10}})
      and not rules.is_new_character({"0": {"deeds": [], "days": 120, "law": 10}})
      and not rules.is_new_character({"0": {"deeds": [], "days": 1, "law": -1}}))
toy = {"factions": [{"id": "f1", "name": "甲"}, {"id": "f2", "name": "乙"}, {"id": "f3", "name": "丙"},
                    {"id": "f4", "name": "丁"}, {"id": "f5", "name": "戊"}],
       "towns": {"0": {"faction": "f1"}, "1": {"faction": "f2"}, "2": {"faction": "f3"},
                 "3": {"faction": "f4"}, "4": {"faction": "f5"}}, "standing": {}}
base = rules.baseline_scores(toy, records)
by_name = {"霧送りの御堂": "f2", "灰の結社": "f1"}
check("名前の後ろの括弧書きを外して引く", rules.faction_id_of(by_name, "霧送りの御堂（祈祷教団）") == "f2"
      and rules.faction_id_of(by_name, "霧送りの御堂 (教団)") == "f2"
      and rules.faction_id_of(by_name, "「灰の結社」") == "f1"
      and rules.faction_id_of(by_name, "知らない勢力") is None)
check("土台の点数（功績は上限 50・顔なじみ +10／手配 -40・重い手配 -80）",
      base["f1"][0] == 60 and base["f2"][0] == -40 and base["f3"][0] == -80, base)
check("手配は功績で打ち消さない（重い手配は功績5件でも敵対・軽い手配は緊張の上端まで）",
      base["f4"][0] == -80 and base["f4"][1]["cap"] == -2
      and base["f5"][0] == -21 and base["f5"][1]["cap"] == -1 and base["f1"][1]["cap"] is None, base)
edge = rules.baseline_scores({"factions": [{"id": "f1"}, {"id": "f2"}],
                              "towns": {"0": {"faction": "f1"}, "1": {"faction": "f2"}}},
                             {"0": {"deeds": ["a"] * 5, "days": 100, "law": -40},
                              "1": {"deeds": ["a"] * 5, "days": 100, "law": -39}})
check("敵対の境目は手配度 -40", edge["f1"][0] == -80 and edge["f2"][0] == -21, edge)
rules.apply_adjusted_standing(toy, base, {"standings": [
    {"faction": "丁", "adjust": 1, "title": "x", "reason": "x"},
    {"faction": "戊", "adjust": 1, "title": "x", "reason": "x"},
    {"faction": "乙", "adjust": -1, "title": "仇", "reason": "x"},
    {"faction": "甲", "adjust": 1, "title": "恩人", "reason": "x"}]})
check("調整も手配の上限より上へ動かさない（下げるのと手配の無い勢力は動く）",
      [rules.standing_stage(toy["standing"][f]["score"]) for f in ("f4", "f5", "f2", "f1")]
      == [-2, -1, -2, 2] and toy["standing"]["f4"]["adjust"] == 0, toy["standing"])

print("[流れ] 勢力が1つの世界")
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = {"factions": EXTRACT_ANSWER["factions"][:1], "towns": [],
                                   "relations": [], "peaceful": "true"}
for fn in ctx.ready:
    fn()
check("作らない印を残す", ledger_of(app)["status"] == rules.NONE
      and [m for m, _ in ASKED] == [module.MANAGER_EXTRACT])
module._store()["failed"].clear()
for fn in ctx.ready:
    fn()
check("読み込み直しても聞き直さない", len(ASKED) == 1)
check("会話に足さない", notes_fn()({"app": app, "npc_id": "37"}) is None)

print("[流れ] 件数の上限は grammar で縛る経路（内蔵の llama.cpp と OpenAI 互換サーバー）だけに付ける")
try:
    import pydantic                     # noqa: F401  ゲームの中では読み込み済み。339 は sys.modules から引く
except ImportError:
    pydantic = None
if pydantic is None:
    print("  skip pydantic が無い")
else:
    limits = {}
    for grammar in (True, False):
        GRAMMAR["on"] = grammar
        module, ctx, app = fresh()
        ANSWERS[module.MANAGER_EXTRACT] = {"factions": EXTRACT_ANSWER["factions"][:1], "towns": [],
                                           "relations": [], "peaceful": "true"}
        del SHAPES[:]
        for fn in ctx.ready:
            fn()
        made = [shape for shape in SHAPES if getattr(shape, "__name__", "") == "FactionExtract"]
        spec = made[0].specs["factions"][0] if made else None
        limits[grammar] = [getattr(bound, "max_length", None) for item in getattr(spec, "__metadata__", ())
                           for bound in getattr(item, "metadata", ())]
    GRAMMAR["on"] = False
    check("grammar の経路では勢力の並びに上限 8", limits[True] == [module.LIST_LIMITS["factions"]], limits)
    check("それ以外は上限を付けない", limits[False] == [], limits)

print("[流れ] 抽出が答えない")
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = None
for fn in ctx.ready:
    fn()
check("失敗の印", ledger_of(app)["status"] == rules.FAILED)
for fn in ctx.ready:
    fn()
check("同じ読み込みの間は聞き直さない", len(ASKED) == 1)
ANSWERS[module.MANAGER_EXTRACT] = EXTRACT_ANSWER
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("読み込み直したらすぐもう一度試す", ledger_of(app)["status"] == rules.READY)
check("例外が無い", not ctx.errors, ctx.errors)

print("[流れ] 敵対が外れない印を会話で外す")
module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
app.player.area_history["7"]["lawfulness"] = 10      # 手配の上限と分けるため、手配は解いておく
app.player.current_area = "7"
worlds = module._store()["worlds"]
key = worlds.playthrough(app)
with worlds.lock:
    book = worlds.load(key)
    book["standing"]["f1"].update(score=-70, locked=True)
    worlds.save(key)
del SENT[:]
close(ctx, Character("37", "巡礼町の司祭"), {"faction_change": 2, "faction_reconcile": "false"})
check("印のある相手には納得の判定を頼む", "faction_reconcile" in SENT[0][2].fields
      and "許しがたい敵" in SENT[0][1][0]["content"], SENT[0][1][0]["content"][-300:])
check("納得しなければ敵対の上端で止まる", ledger_of(app)["standing"]["f1"]["score"] == -61
      and ledger_of(app)["standing"]["f1"].get("locked"), ledger_of(app)["standing"])
app.world.days_elapsed += 1
close(ctx, Character("37", "巡礼町の司祭"), {"faction_change": 2, "faction_reconcile": "true"})
check("納得させたら印が外れ、上限なしで上がる", ledger_of(app)["standing"]["f1"]["score"] == -51
      and not ledger_of(app)["standing"]["f1"].get("locked"), ledger_of(app)["standing"])
del SENT[:]
app.player.current_area = "0"
close(ctx, Character("31", "東の村の番人"), {"faction_change": 0, "faction_reconcile": "true"})
check("印の無い相手には頼まない", "許しがたい敵" not in SENT[0][1][0]["content"])
check("例外が無い（印）", not ctx.errors, ctx.errors)

print("[規則] 関係の根拠は両方の勢力の名前を含む原文")
LOOSE = "白の教団は遺物を罪の証として排除する。\n灰の結社は古代文明を崇拝し、遺跡を守る。\n【街の一覧】"
loose_answer = {"factions": EXTRACTED["factions"][:2], "towns": [], "peaceful": "false",
                "relations": [{"a": "白の教団", "b": "灰の結社", "stage": -2, "evidence": "【街の一覧】"}]}
loose, dropped6 = rules.build_ledger(loose_answer, LOOSE, ["1"], day=1)
check("無関係な原文（材料の見出し）を根拠にした関係は捨てる", not loose["relations"]["f1|f2"]["from_setting"]
      and loose["relations"]["f1|f2"]["stage"] == 0
      and any("does not name both" in d for d in dropped6), (loose["relations"], dropped6))
one_name = dict(loose_answer, relations=[dict(loose_answer["relations"][0], evidence="白の教団は遺物を罪の証として排除する")])
check("片方の名前だけの根拠も捨てる", not rules.build_ledger(one_name, LOOSE, ["1"], day=1)[0]
      ["relations"]["f1|f2"]["from_setting"])
BOTH = LOOSE + "\n白の教団と灰の結社は長く争っている。"
rescued, _d = rules.build_ledger(loose_answer, BOTH, ["1"], day=1)
check("設定に2つの名前を1文で結ぶ文があれば、それを根拠にする",
      rescued["relations"]["f1|f2"]["from_setting"]
      and rescued["relations"]["f1|f2"]["evidence"] == "白の教団と灰の結社は長く争っている", rescued["relations"])

print("[規則] 暦が台帳より前に戻った")
book = rules.empty_ledger()
book.update(status=rules.READY, made_day=100, factions=[{"id": "f1", "name": "甲"}, {"id": "f2", "name": "乙"}],
            standing={"f1": {"score": -90, "locked": True}, "f2": {"score": 10}},
            relations={"f1|f2": {"stage": -1, "push": 0}}, gained={"f2": 250})
book["history"] = [{"day": 150, "faction": "f2", "before": 0, "after": 10, "kind": rules.TALK},
                   {"day": 250, "faction": "f1", "before": -70, "after": -90, "kind": rules.TALK}]
book["events"] = [{"day": 260, "a": "f1", "b": "f2", "direction": -1, "before": 0, "after": -1,
                   "rumor": "争いが始まったらしい"}]
book["trend"]["last_day"] = 260
check("戻っていなければ何もしない", rules.rewind(book, 300) is False)
check("戻ったら後で起きたことを外す", rules.rewind(book, 200) is True)
check("見られ方を来歴の前へ戻す（その動きで付いた敵対の印も外す）",
      book["standing"]["f1"] == {"score": -70} and book["standing"]["f2"]["score"] == 10, book["standing"])
check("勢力どうしの関係も戻し、噂も外す", book["relations"]["f1|f2"]["stage"] == 0 and book["events"] == [])
check("情勢の起点と1日1回の印も戻す", book["trend"]["last_day"] == 200 and book["gained"] == {}
      and [h["day"] for h in book["history"]] == [150], book)
check("台帳がその日より後に作られていれば作り直す", rules.rewind(dict(book, made_day=300), 200) == "rebuild")
# 印は上がっても外れない。前から付いていた印は、後の日の下がる動きを戻しても残す
locked_book = rules.empty_ledger()
locked_book.update(status=rules.READY, made_day=0, factions=[{"id": "f1", "name": "甲"}],
                   standing={"f1": {"score": -93, "locked": True}})
locked_book["history"] = [{"day": 10, "faction": "f1", "before": 0, "after": -90, "kind": rules.TALK},
                          {"day": 20, "faction": "f1", "before": -90, "after": -61, "kind": rules.INCIDENT},
                          {"day": 30, "faction": "f1", "before": -61, "after": -77, "kind": rules.TALK},
                          {"day": 40, "faction": "f1", "before": -77, "after": -93, "kind": rules.TALK}]
rules.rewind(locked_book, 35)
check("移動の前から付いていた敵対の印は巻き戻しで外さない",
      locked_book["standing"]["f1"] == {"score": -77, "locked": True}, locked_book["standing"])
hunter_book = rules.empty_ledger()
hunter_book.update(status=rules.READY, made_day=0, hunter_day=180)
check("後の日の刺客の日だけでも巻き戻す", rules.rewind(hunter_book, 120) is True
      and hunter_book["hunter_day"] == 120, hunter_book.get("hunter_day"))

print("[流れ] 勢力の無い世界に、後から組織を設ける設定を入れた")
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = {"factions": [], "towns": [], "relations": [], "peaceful": "false"}
for fn in ctx.ready:
    fn()
check("切っている間は勢力なし", ledger_of(app)["status"] == rules.NONE
      and not ledger_of(app)["organize_asked"])
ANSWERS[module.MANAGER_DESIGN] = None
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
record = settings.load(world_key(app))
record["ADD_ORGANIZATIONS"] = True
settings.save(world_key(app))
del ASKED[:]
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("設定を入れて読み込み直したら設計を聞く", [m for m, _ in ASKED] == [
    module.MANAGER_EXTRACT, module.MANAGER_DESIGN], [m for m, _ in ASKED])
check("設計が答えなければ「勢力なし」で固めず、失敗の印", ledger_of(app)["status"] == rules.FAILED)
ANSWERS[module.MANAGER_DESIGN] = {"factions": [
    {"name": "灯守の会", "kind": "結社", "note": "灯を守る", "towns": ["0"]},
    {"name": "潮騒商会", "kind": "商会", "note": "港を握る", "towns": ["7"]}],
    "relations": [], "peaceful": "false"}
ANSWERS[module.MANAGER_STANDING] = {"standings": []}
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("読み込み直したら試し直して組織を設ける", ledger_of(app)["status"] == rules.READY
      and [f["name"] for f in ledger_of(app)["factions"]] == ["灯守の会", "潮騒商会"], ledger_of(app))
ANSWERS[module.MANAGER_DESIGN] = {"factions": [], "relations": [], "peaceful": "false"}
module, ctx, app = fresh()
ANSWERS[module.MANAGER_EXTRACT] = {"factions": [], "towns": [], "relations": [], "peaceful": "false"}
ANSWERS[module.MANAGER_DESIGN] = {"factions": [], "relations": [], "peaceful": "false"}
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
record = settings.load(world_key(app))
record["ADD_ORGANIZATIONS"] = True
settings.save(world_key(app))
for fn in ctx.ready:
    fn()
del ASKED[:]
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("設計を聞いて組織が2つに満たなければ、読み込み直しても聞き直さない",
      ledger_of(app)["status"] == rules.NONE and ledger_of(app)["organize_asked"] and not ASKED, ASKED)

print("[流れ] 台帳を作る前に終わった出来事は数えない")
module, ctx, app = fresh()
store = module._store()["worlds"]
key = store.playthrough(app)
incidents_dir = os.path.join(STATE_DIR, "town_incidents")
os.makedirs(incidents_dir, exist_ok=True)
with io.open(os.path.join(incidents_dir, key + ".json"), "w", encoding="utf-8") as fh:
    json.dump(INCIDENTS, fh, ensure_ascii=False)
for fn in ctx.ready:
    fn()
before = ledger_of(app)["standing"]["f2"]["score"]
check("作ったときに、終わっている出来事を数えた印に入れる",
      ledger_of(app)["trend"]["incidents"] == {"1": "player", "3": "natural"}, ledger_of(app)["trend"])
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("最初の日数送りでまとめて上げない", ledger_of(app)["standing"]["f2"]["score"] == before
      and not [h for h in ledger_of(app)["history"] if h["kind"] == "incident"], ledger_of(app)["history"])
revived = json.loads(json.dumps(INCIDENTS))
revived["events"][0].update(status="active", ended=None, end_by=None)
with io.open(os.path.join(incidents_dir, key + ".json"), "w", encoding="utf-8") as fh:
    json.dump(revived, fh, ensure_ascii=False)
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("古いセーブで進行中へ戻った出来事は、数えた印を外す（もう一度片付けたら数える）",
      "1" not in ledger_of(app)["trend"]["incidents"], ledger_of(app)["trend"]["incidents"])

print("[規則] 片付けた出来事の判定")
RIVALS = {"factions": [{"id": "f1", "name": "白の教団"}, {"id": "f2", "name": "灰の結社"}],
          "relations": {"f1|f2": {"stage": -2}}, "towns": {},
          "standing": {"f1": {"score": 30}, "f2": {"score": 0}}}
check("向きの付いた勢力だけを読む（名前の後ろの括弧は外す・範囲に収める）", rules.read_incident({"results": [
    {"faction": "白の教団（宗教組織）", "reason": "手先を倒した", "change": -3},
    {"faction": "灰の結社", "reason": "無関係", "change": 0},
    {"faction": "知らない組", "reason": "x", "change": 1}]}, RIVALS, {"f1", "f2"}) == {"f1": (-1, "手先を倒した")})
check("どの勢力も関わらない答えは空", rules.read_incident({"results": [
    {"faction": "灰の結社", "reason": "", "change": 0}]}, RIVALS, {"f1", "f2"}) == {})
check("読めない答えは None（答えが無かったのと同じ）", [rules.read_incident(answer, RIVALS, {"f1", "f2"}) for answer in (
    None, {}, {"results": "なし"}, {"results": [{"faction": "知らない組", "change": 1}]},
    {"results": [{"faction": "灰の結社", "change": "?"}]})] == [None] * 5)
check("街も治めず、依頼にも名前の出ない勢力は動かさない", rules.read_incident({"results": [
    {"faction": "白の教団", "reason": "秩序が戻った", "change": 1},
    {"faction": "灰の結社", "reason": "村が助かった", "change": 1}]}, RIVALS, {"f2"}) == {"f2": (1, "村が助かった")})
check("文に名前の出る勢力", rules.named_factions(RIVALS, "【街】東の村（この街で力を持つ勢力: 灰の結社）") == {"f2"})
check("下がる動き", rules.plan_incident(RIVALS, "f1", -1, 10, {"f1": 0}) == [("f1", 30, 20, "incident")])
check("上がる動きは対立する勢力へ響く", rules.plan_incident(RIVALS, "f2", 1, 10, {"f2": 0})
      == [("f2", 0, 10, "incident"), ("f1", 30, 25, "echo")])
check("自分の判定が付いた勢力へは響きを重ねない", rules.plan_incident(RIVALS, "f2", 1, 10, {"f1": 0, "f2": 0})
      == [("f2", 0, 10, "incident")])
check("下がるのは敵対が外れなくなる線の手前まで", rules.plan_incident(
    dict(RIVALS, standing={"f1": {"score": -75}}), "f1", -1, 10, {}) == [("f1", -75, -80, "incident")])

check("響きも、敵対が外れなくなる線の手前まで", rules.plan_incident(
    dict(RIVALS, standing={"f1": {"score": -79}, "f2": {"score": 0}}), "f2", 1, 10, {})
    == [("f2", 0, 10, "incident"), ("f1", -79, -80, "echo")])

print("[材料] 片付けた依頼")
SOLVED = {"id": 7, "area": "1", "area_name": "東の村", "kind": "hoarding", "stage": 2, "status": "ended",
          "end_by": "player", "quest": "60",
          "text": {"name": "薬の買い占め", "summary_1": "薬が減った", "summary_2": "薬が消えた", "quest": "薬を取り戻す"}}
QUEST = {"quest_title": "蔵の薬", "client_name": "村の薬師", "request_summary": "灰の結社の蔵から薬を取り戻す",
         "client_statement": "結社が買い占めている", "config": {"status": "completed"},
         "enemies": [{"type": "normal", "data": {"name": "蔵の見張り", "description": "灰の結社の下っ端"}}, {"data": {}}],
         "boss": {"type": "boss", "data": {"name": "蔵の主", "description": "灰の結社の幹部"}}}
READY_LEDGER = dict(RIVALS, towns={"1": {"faction": "f2"}})
text = material.incident_text(READY_LEDGER, towns, SOLVED, QUEST)
check("街の勢力・出来事の様子・依頼の中身・敵とボスが入る", all(part in text for part in (
    "【街】東の村（この街で力を持つ勢力: 灰の結社）", "【起きていた出来事】薬の買い占め\n薬が消えた", "【片付けた依頼】蔵の薬",
    "内容: 灰の結社の蔵から薬を取り戻す", "依頼人の話: 結社が買い占めている", "- 蔵の見張り: 灰の結社の下っ端",
    "依頼の最後に倒した相手:\n- 蔵の主: 灰の結社の幹部")), text)
check("依頼が読めなければ、338 の控えの依頼の文を使う",
      "内容: 薬を取り戻す" in material.incident_text(READY_LEDGER, towns, SOLVED), text)
check("敵とボスが無い・形が違っても落ちない", "倒した相手" not in material.incident_text(
    READY_LEDGER, towns, SOLVED, {"enemies": "なし", "boss": None}))

print("[流れ] 片付けた依頼の中身で、街の勢力が下がることもある")
module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
incidents_path = os.path.join(STATE_DIR, "town_incidents", module._store()["worlds"].playthrough(app) + ".json")
os.makedirs(os.path.dirname(incidents_path), exist_ok=True)


def put_events(*events):
    with io.open(incidents_path, "w", encoding="utf-8") as fh:
        json.dump({"events": list(events)}, fh, ensure_ascii=False)


def quest_end():
    ctx.hook(quest_ends.TARGET)(lambda self: None, types.SimpleNamespace(app=app))


def scores():
    return {k: v["score"] for k, v in ledger_of(app)["standing"].items()}


def judged():
    return [m for m, _ in ASKED].count(module.MANAGER_INCIDENT)


app.save_data_dict["quests"] = {"60": QUEST}
put_events(SOLVED)
before = scores()
del ASKED[:]
ANSWERS[module.MANAGER_INCIDENT] = None
quest_end()
check("答えが無ければ点を動かさず、判定を待つ並びに残す", judged() == 1 and scores() == before
      and ledger_of(app)["trend"]["to_judge"] == ["7"], ledger_of(app)["trend"])
quest_end()
check("日が進むまでは聞き直さない", judged() == 1, judged())
ANSWERS[module.MANAGER_INCIDENT] = {"results": [
    {"faction": "灰の結社", "reason": "買い占めの蔵を潰された", "change": -1},
    {"faction": "白の教団", "reason": "関わりが無い", "change": 0}]}
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
book = ledger_of(app)
check("日数が進むと聞き直し、街の勢力でも元凶なら下がる", judged() == 2 and book["standing"]["f2"]["score"] == before["f2"] - 10
      and book["standing"]["f1"]["score"] == before["f1"] and book["trend"]["to_judge"] == [], book)
check("来歴に理由が残り、画面の文は「評価が下がった」か段階の変化", book["history"][-1]["reason"] == "買い占めの蔵を潰された"
      and "東の村の薬の買い占めを解決したことで" in "".join(p[0] for p in module.view.pieces_of(book, book["history"][-1])),
      book["history"][-1])
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("判定が済んだら聞かない", judged() == 2, judged())

put_events(SOLVED, dict(SOLVED, id=8))
ANSWERS[module.MANAGER_INCIDENT] = {"results": [{"faction": "灰の結社", "reason": "", "change": 0}]}
before = scores()
quest_end()
check("どの勢力も関わらなければ動かさず、待ちからは外す", judged() == 3 and scores() == before
      and ledger_of(app)["trend"]["to_judge"] == [], ledger_of(app)["trend"])

put_events(SOLVED, dict(SOLVED, id=8), dict(SOLVED, id=9))
ANSWERS[module.MANAGER_INCIDENT] = None
quest_end()
put_events(SOLVED, dict(SOLVED, id=8), dict(SOLVED, id=9, status="active", end_by=None))
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("古いセーブで進行中へ戻った出来事は、判定の待ちからも外す", ledger_of(app)["trend"]["to_judge"] == [] and judged() == 4,
      (ledger_of(app)["trend"], judged()))


def reloaded(_message):
    app.save_data_dict["player_data"]["name"] = "別の主人公"
    return {"results": [{"faction": "灰の結社", "reason": "x", "change": 1}]}


put_events(SOLVED, dict(SOLVED, id=8), dict(SOLVED, id=10))
player_name = app.save_data_dict["player_data"]["name"]
ANSWERS[module.MANAGER_INCIDENT] = reloaded
before = scores()
quest_end()
app.save_data_dict["player_data"]["name"] = player_name
check("答えを待つ間に別のセーブを読んだら動かさず、待ちに残す", scores() == before
      and ledger_of(app)["trend"]["to_judge"] == ["10"], (scores(), before, ledger_of(app)["trend"]))
check("例外が無い", not ctx.errors, ctx.errors[:1])

print("[普通の依頼] 規則と材料")
quest_body = material.quest_text(QUEST)
check("依頼の文に街を治める勢力は書かない", "この街で力を持つ" not in quest_body and "内容: 灰の結社の蔵から薬を取り戻す" in quest_body,
      quest_body)
asked_text = material.quest_messages(READY_LEDGER, towns, quest_body, {"f2"})[1]["content"]
check("判定する勢力は名前の出たものだけ", asked_text.endswith("【判定する勢力】灰の結社"), asked_text[-60:])
check("触れたものが「なし」なら動かさない（英語・空も）", [rules.read_incident({"results": [
    {"faction": "灰の結社", "touched": touched, "reason": "x", "change": 1}]}, RIVALS, {"f2"})
    for touched in ("なし", "「なし」。", "None", "", "奪われた荷")] == [{}, {}, {}, {}, {"f2": (1, "x")}])
wrong = [text for text in ("特になし", "該当なし", "該当するものはなし", "なし（名前が出ただけ）", "（なし）", "なし。噂に出るだけ",
                           "Not applicable", "None (only mentioned)", "N/A") if not rules.is_nothing(text)]
check("「なし」の言い方と、後ろの補足を読む", not wrong, wrong)
wrong = [text for text in ("（蔵の主）", "蔵の主（幹部）", "None of the guards", "No. 3 warehouse", "器の無い者", None) if rules.is_nothing(text)]
check("触れたものが書いてあれば「なし」と読まない", not wrong, wrong)
rewound = dict(json.loads(json.dumps(RIVALS)), made_day=1, trend={"last_day": 1, "incidents": {}, "quests_to_judge": [
    {"id": "1", "day": 5}, {"id": "2", "day": 9}]}, events=[], history=[{"day": 9, "faction": "f1", "before": 0, "after": 0}])
rules.rewind(rewound, 5)
check("暦が戻ったら、後の日に果たした依頼を待ちから外す", [r["id"] for r in rewound["trend"]["quests_to_judge"]] == ["1"],
      rewound["trend"])
rewound = dict(json.loads(json.dumps(RIVALS)), made_day=1, trend={"last_day": 1, "incidents": {}, "quests_to_judge": [
    {"id": "2", "day": 9}]}, events=[], history=[])
JUDGED_ROWS = [{"id": "3", "title": "蔵", "day": 4, "text": "本文", "judged": 9}, {"id": "4", "title": "橋", "day": 4, "text": "", "judged": 5},
               {"id": "5", "title": "塔", "day": 8, "text": "", "judged": 9}]
undone = dict(json.loads(json.dumps(RIVALS)), made_day=1, events=[], history=[], trend={
    "last_day": 1, "incidents": {"7": "player", "8": "player"}, "incidents_judged": {"7": 9, "8": 5}, "quests_judged": JUDGED_ROWS})
rules.rewind(undone, 5)
check("判定だけが後の日だった依頼は待ちへ戻し、後の日に果たした分は忘れる",
      undone["trend"]["quests_to_judge"] == [{"id": "3", "title": "蔵", "day": 4, "text": "本文"}]
      and [r["id"] for r in undone["trend"]["quests_judged"]] == ["4"], undone["trend"])
check("判定だけが後の日だった街の出来事は、数えた印を外す", undone["trend"]["incidents"] == {"8": "player"}
      and undone["trend"]["incidents_judged"] == {"8": 5}, undone["trend"])
check("後の日の記録が待ちの依頼だけでも外す", rules.rewind(rewound, 5) is True and rewound["trend"]["quests_to_judge"] == [],
      rewound["trend"])

print("[普通の依頼] 流れ")
module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
from instantale_modloader import board  # noqa: E402

BOARD_QUEST = dict(QUEST, id="70", quest_title="蔵の番人")
app.save_data_dict["quests"] = {"70": BOARD_QUEST}


def finish(quest):
    """依頼を終わらせる。ゲームは `orig` の中で今の依頼を片付ける。"""
    app.current_quest_data = dict(quest)

    def orig(self):
        app.current_quest_data = None
    ctx.hook(quest_ends.TARGET)(orig, types.SimpleNamespace(app=app))


def quest_asked():
    return [m for m, _ in ASKED].count(module.MANAGER_QUEST)


def waiting_quests():
    return [row["id"] for row in ledger_of(app)["trend"].get("quests_to_judge") or []]


QUEST_ANSWER = {"results": [{"faction": "灰の結社", "touched": "蔵の主", "reason": "幹部を討たれた", "change": -1}]}
before = scores()
del ASKED[:]
ANSWERS[module.MANAGER_QUEST] = None
finish(BOARD_QUEST)
check("答えが無ければ動かさず待ちに残す", quest_asked() == 1 and scores() == before and waiting_quests() == ["70"],
      ledger_of(app)["trend"])
ANSWERS[module.MANAGER_QUEST] = QUEST_ANSWER
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
book = ledger_of(app)
check("日数が進むと聞き直し、手先を倒された勢力が設定の点だけ下がる", quest_asked() == 2
      and book["standing"]["f2"]["score"] == before["f2"] - module.QUEST_GAIN and waiting_quests() == [], book["standing"])
line = "".join(p[0] for p in module.view.pieces_of(book, book["history"][-1]))
check("来歴に依頼の題名と理由", line.startswith("依頼「蔵の番人」を果たしたことで、灰の結社の")
      and book["history"][-1]["reason"] == "幹部を討たれた", (line, book["history"][-1]))

before, count = scores(), quest_asked()
finish(BOARD_QUEST)
check("同じ日の古いセーブへ戻って果たし直しても、二度は数えない", quest_asked() == count and waiting_quests() == []
      and scores() == before, (quest_asked(), waiting_quests()))


def forget_judged():
    """同じ依頼を次の場面でも使えるように、判定が済んだ控えを消す。"""
    store_ = module._store()["worlds"]
    store_.load(store_.playthrough(app))["trend"].pop("quests_judged", None)
    store_.save(store_.playthrough(app))


forget_judged()
plain = {"id": "71", "quest_title": "村はずれの狼", "request_summary": "狼を討つ", "config": {"status": "completed"}}
app.save_data_dict["quests"]["71"] = plain
finish(plain)
check("勢力の名前が出ない依頼は聞かない", quest_asked() == count and waiting_quests() == [], ledger_of(app)["trend"])
finish(dict(BOARD_QUEST, quest_title="塔の約束"))
check("id の重なるストーリークエストは数えない", quest_asked() == count, quest_asked())
app.save_data_dict["quests"]["72"] = dict(BOARD_QUEST, id="72", config={"status": "incomplete"})
finish(app.save_data_dict["quests"]["72"])
check("片付いていない依頼は数えない", quest_asked() == count, quest_asked())
board.declare_kept_off("test_underworld", ctx, lambda _app: ["70"])
finish(BOARD_QUEST)
check("掲示板に出さない依頼（裏の仕事）は数えない", quest_asked() == count, quest_asked())
board.withdraw("test_underworld")
board.declare_kept_off("test_favor", ctx, lambda _app: ["70"], secret=False)
finish(BOARD_QUEST)
check("掲示板に出さなくても、知られてよい依頼（個人の頼み）は数える", quest_asked() == count + 1, quest_asked())
board.withdraw("test_favor")
forget_judged()
before, count = scores(), quest_asked()
incidents_path = os.path.join(STATE_DIR, "town_incidents", module._store()["worlds"].playthrough(app) + ".json")
os.makedirs(os.path.dirname(incidents_path), exist_ok=True)
put_events(dict(SOLVED, quest="70"))
ANSWERS[module.MANAGER_INCIDENT] = {"results": [{"faction": "灰の結社", "reason": "", "change": 0}]}
finish(BOARD_QUEST)
check("街の出来事の依頼は、出来事として1回だけ聞く", quest_asked() == count and judged() == 1, (quest_asked(), judged()))
put_events()
check("ここまで点は動いていない", scores() == before, (scores(), before))

ANSWERS[module.MANAGER_QUEST] = None
finish(BOARD_QUEST)
app.save_data_dict["quests"]["70"] = dict(BOARD_QUEST, config={"status": "incomplete"})
count = quest_asked()
ANSWERS[module.MANAGER_QUEST] = QUEST_ANSWER
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("同じ日の古いセーブで片付ける前へ戻った依頼は、聞かずに外す", quest_asked() == count and waiting_quests() == []
      and scores() == before, (quest_asked(), waiting_quests()))
app.save_data_dict["quests"]["70"] = BOARD_QUEST
gain, module.QUEST_GAIN = module.QUEST_GAIN, 0
finish(BOARD_QUEST)
check("動く量が 0 なら聞かない", quest_asked() == count and waiting_quests() == [], quest_asked())
module.QUEST_GAIN = gain


def loaded_again(_message):
    app.world = types.SimpleNamespace(**vars(app.world))
    return QUEST_ANSWER


before = scores()
ANSWERS[module.MANAGER_QUEST] = loaded_again
finish(BOARD_QUEST)
check("答えを待つ間に同じセーブを読み直したら動かさず、待ちに残す", scores() == before and waiting_quests() == ["70"],
      (scores(), before, waiting_quests()))
app.save_data_dict["quests"]["73"] = dict(BOARD_QUEST, id="73", quest_title="橋の番人")
UNREADABLE = {"results": [{"faction": "知らない勢力", "touched": "蔵", "reason": "x", "change": -1}]}
ANSWERS[module.MANAGER_QUEST] = lambda message: QUEST_ANSWER if "橋の番人" in str(message) else UNREADABLE
count = quest_asked()
finish(app.save_data_dict["quests"]["73"])
check("答えの読めない1件は残し、次の1件は判定する", waiting_quests() == ["70"] and quest_asked() == count + 2
      and scores()["f2"] == before["f2"] - module.QUEST_GAIN, (waiting_quests(), quest_asked() - count, scores()))
ANSWERS[module.MANAGER_QUEST] = UNREADABLE
count, before = quest_asked(), scores()
for _turn in range(4):
    ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("3回読めなければ、動かさずに待ちから外す", quest_asked() == count + 2 and waiting_quests() == [] and scores() == before,
      (quest_asked() - count, ledger_of(app)["trend"]))
put_events(dict(SOLVED, id=20, quest="70"))
ANSWERS[module.MANAGER_INCIDENT] = UNREADABLE
count = judged()
quest_end()
for _turn in range(4):
    ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
check("街の出来事の判定も3回で止める", judged() == count + 3 and ledger_of(app)["trend"]["to_judge"] == [] and scores() == before,
      (judged() - count, ledger_of(app)["trend"]))
check("例外が無い（普通の依頼）", not ctx.errors, ctx.errors[:1])

print("[指名の依頼] 規則")
commission = sys.modules[MOD_NAME + ".commission"]


def book_of(relation=-2, score=40, **more):
    """勢力が3つの台帳。f1 と f2 の仲が `relation`、f2 からの見られ方が `score`。f3 は街を持たない。"""
    return dict({"status": rules.READY, "made_day": 1, "events": [], "history": [], "trend": {"last_day": 1, "incidents": {}},
                 "factions": [{"id": "f1", "name": "白の教団", "kind": "宗教組織", "note": "遺物を罪とみなす。"},
                              {"id": "f2", "name": "灰の結社", "kind": "結社", "note": "古代を崇める"},
                              {"id": "f3", "name": "工房", "kind": "", "note": ""}],
                 "towns": {"1": {"faction": "f2"}, "7": {"faction": "f1"}},
                 "relations": {"f1|f2": {"stage": relation}, "f1|f3": {"stage": 0}, "f2|f3": {"stage": 0}},
                 "standing": {"f1": {"score": 0}, "f2": {"score": score}, "f3": {"score": 0}}}, **more)


def comm_row(**more):
    return dict({"quest": "60", "title": "白い塔を落とせ", "faction": "f2", "rival": "f1", "kind": "strike", "town": "1",
                 "day": 10, "status": rules.OPEN, "ended": None}, **more)


class Dice(object):
    def __init__(self, *values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0) if len(self.values) > 1 else self.values[0]


check("友好以上の勢力が、治めている街で指名する", commission.caller(book_of(), "1", 10, 30, {}) == "f2"
      and commission.caller(book_of(score=19), "1", 10, 30, {}) is None)
check("よその勢力の街には出さず、どの勢力も治めていない街には出す", commission.caller(book_of(), "7", 10, 30, {}) is None
      and commission.caller(book_of(), "0", 10, 30, {}) == "f2")
smith = book_of(score=0)
smith["standing"]["f3"]["score"] = 60
check("街を持たない勢力は、争っていない勢力の街に出す", commission.caller(smith, "7", 10, 30, {}) == "f3")
smith["relations"]["f1|f3"]["stage"] = -1
check("→ 緊張している勢力の街には出さない", commission.caller(smith, "7", 10, 30, {}) is None
      and commission.caller(smith, "1", 10, 30, {}) == "f3")
check("その勢力の街で手配されていれば来ない", commission.caller(book_of(), "1", 10, 30, {"1": -5}) is None)
check("間隔が 0 なら来ない", commission.caller(book_of(), "1", 10, 0, {}) is None)
check("出ている間は重ねない", commission.caller(book_of(commissions=[comm_row()]), "1", 90, 30, {}) is None)
closed = book_of(commissions=[comm_row(status=rules.DONE, ended=20)])
check("片付いてから間隔を空ける", commission.caller(closed, "1", 49, 30, {}) is None
      and commission.caller(closed, "1", 50, 30, {}) == "f2")

rolls = [commission.choose(book_of(relation), "f2", percent, module.random.Random(seed))
         for relation in (-2, -1, 0) for percent in (0, 70, 100) for seed in range(60)]
check("種類と相手はいつも組になる", all(kind["rival"] == (rival == "f1") for kind, rival in rolls)
      and {rival for _kind, rival in rolls} == {None, "f1"})
hostile = [commission.choose(book_of(-2), "f2", 100, module.random.Random(seed)) for seed in range(300)]
tense = [commission.choose(book_of(-1), "f2", 100, module.random.Random(seed)) for seed in range(300)]
check("敵対なら拠点の襲撃まで、緊張なら襲撃のほか全部", {kind["key"] for kind, _r in hostile}
      == {kind["key"] for kind in commission.KINDS if kind["rival"]}
      and {kind["key"] for kind, _r in tense} == {kind["key"] for kind in commission.KINDS if kind["rival"]} - {"strike"})
check("張り合う勢力が無ければ、いつも内輪の揉め事", all(rival is None for _kind, rival in
      [commission.choose(book_of(0), "f2", 100, module.random.Random(seed)) for seed in range(60)]))
check("前と同じ種類は続けない", all(kind["key"] != "strike" for kind, _r in
      [commission.choose(closed, "f2", 100, module.random.Random(seed)) for seed in range(100)]))

fight_brief = commission.brief_text(book_of(), "f2", commission.KIND_BY_KEY["strike"], "f1", "ja")
check("相手のある依頼の頼み：依頼主・相手・関係・敵とボス", all(part in fight_brief for part in (
    "灰の結社が、腕を見込んだ冒険者を名指しして", "「拠点の襲撃」：白の教団の拠点へ正面から攻め込み", "灰の結社と敵対の関係にある白の教団",
    "依頼主が灰の結社であることと、相手が白の教団であること", "enemies には拠点を守る白の教団の戦闘員や見張りを",
    "boss には拠点を預かる白の教団の幹部を")), fight_brief)
own_brief = commission.brief_text(book_of(), "f2", commission.KIND_BY_KEY["traitor"], None, "ja")
check("内輪の依頼の頼み：ほかの勢力の名前を出させない", "ほかの勢力（白の教団、工房）は関わらせず" in own_brief
      and "相手が" not in own_brief, own_brief)
en_book = book_of(factions=[{"id": "f1", "name": "White Order", "kind": "church", "note": "It bans relics."},
                            {"id": "f2", "name": "Ashen Society", "kind": "society", "note": "It worships the past"},
                            {"id": "f3", "name": "Workshop", "kind": "", "note": ""}])
en_briefs = [commission.brief_text(en_book, "f2", kind, "f1" if kind["rival"] else None, "en")
             for kind in commission.KINDS]
check("英語の頼みに日本語の文と埋まらない欄が残らない", all("{" not in text and not re.search("[ぁ-ん]", text) for text in en_briefs),
      en_briefs[:1])
check("日本語の頼みに埋まらない欄が残らない", all("{" not in commission.brief_text(
    book_of(), "f2", kind, "f1" if kind["rival"] else None, "ja") for kind in commission.KINDS))
check("向きは依頼主が上、相手が下", {f: change for f, (change, _why) in commission.changes_of(book_of(), comm_row()).items()}
      == {"f2": 1, "f1": -1}
      and list(commission.changes_of(book_of(), comm_row(rival=None, kind="gang"))) == ["f2"])

back = book_of(commissions=[comm_row(day=3, status=rules.DONE, ended=9), comm_row(quest="61", day=8)])
check("暦が戻ったら、後の日に出た分は消し、後の日に片付いた分は出ている依頼へ戻す", rules.rewind(back, 5)
      and [(r["quest"], r["status"], r["ended"]) for r in back["commissions"]] == [("60", rules.OPEN, None)], back["commissions"])
fought = book_of(commissions=[comm_row(status=rules.DONE, ended=20), comm_row(quest="61", rival=None, status=rules.DONE, ended=20),
                              comm_row(quest="62", status=rules.DONE, ended=5)])
check("よその勢力を相手にした分だけ、情勢の材料に入る", material.commissions_since(fought, 10, {"strike": "拠点の襲撃"})
      == ["- 主人公が灰の結社の指名を受け、白の教団を相手に「拠点の襲撃」を果たした（依頼「白い塔を落とせ」）"])
told = material.commissions_since(fought, 20, {"strike": "拠点の襲撃"})
check("情勢が動いた後の同じ日に果たした分は次の材料に入り、前に入れた分は重ねない", len(told) == 1
      and material.commissions_since(fought, 20, {"strike": "拠点の襲撃"}, told) == [], told)
check("待つ間に果たして材料に入った分は、後の日でも重ねない", material.commissions_since(fought, 15, {"strike": "拠点の襲撃"}, told) == [])
bare = commission.brief_text(book_of(), "f3", commission.KIND_BY_KEY["traitor"], None, "ja")
check("種類も説明も無い勢力の紹介", "工房は、この土地で力を持つ勢力の一つ。" in bare or "工房はこの土地で力を持つ勢力の一つ。" in bare, bare)
same_day = {"events": [dict(INCIDENTS["events"][0], ended=100)]}
line = material.incidents_since(same_day, 90, towns)
check("街の出来事も同じ（前の材料の控えが無い台帳では、その日の分を入れない）", len(line) == 1
      and material.incidents_since(same_day, 100, towns, []) == line
      and material.incidents_since(same_day, 100, towns, line) == [] and material.incidents_since(same_day, 100, towns) == [], line)

print("[指名の依頼] 流れ")
from instantale_modloader import arrivals, choices as loader_choices, quest_claims, quest_generation  # noqa: E402

module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
commission = sys.modules[MOD_NAME + ".commission"]
real_screen = {name: getattr(ui.Screen, name) for name in ("when_idle", "say", "busy_on", "busy_off")}
real_cls_of, real_guild, real_facility = ui.cls_of, ui.find_guild, ui.facility_name
ui.Screen.when_idle = lambda self, app_, then, **kw: then()
ui.Screen.say = lambda self, app_, text: app_.texts.append(text)
ui.Screen.busy_on = lambda self, app_: None
ui.Screen.busy_off = lambda self, app_, restore=True: None
ui.find_guild = lambda area, *a: ("guild", "node") if area is not None and area.id in ("0", "1", "7") else (None, None)
ui.facility_name = lambda app_, facility, *a: "渡り鳥の館" if facility else ""
briefs = []


class DisplayQuestChoice:
    """掲示板。生成の頼みを通してから、依頼を1つ足す。"""

    def __init__(self, app_):
        self.app = app_

    def generate_random_quest(self):
        briefs.append(ctx.hook(quest_generation.TARGET)(lambda *a, **k: a[4], "世界", "町", "概要", "構造", "周辺", 10))
        quest_id = str(80 + len(briefs))
        quest = {"id": quest_id, "quest_title": "指名{}".format(quest_id), "request_summary": "白の教団を討つ。灰の結社の依頼。",
                 "config": {"status": "incomplete"}, "neighboring_settlement_id": self.app.player.current_area}
        self.app.world.quests[quest_id] = quest
        self.app.save_data_dict.setdefault("quests", {})[quest_id] = quest

    def execute(self, choice_text=""):
        return "board"


ui.cls_of = lambda name: DisplayQuestChoice if name == "DisplayQuestChoice" else real_cls_of(name)
app.world.quests = {}
app.reopened = []
app.process_choice = lambda function, text: app.reopened.append(text)
app.player.current_area = "1"
app.player.area_history["1"]["lawfulness"] = 10
worlds_store = module._store()["worlds"]


def set_standing(**scores_):
    key_ = worlds_store.playthrough(app)
    book_ = worlds_store.load(key_)
    for faction_, score_ in scores_.items():
        book_["standing"][faction_]["score"] = score_
    worlds_store.save(key_)


def open_board():
    return ctx.hook(quest_generation.BOARD_TARGET)(lambda self, *a: self.execute(*a), DisplayQuestChoice(app), "クエスト掲示板")


def comm_rows():
    return [(r["quest"], r["status"]) for r in ledger_of(app).get("commissions") or []]


def pass_days(days):
    ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, days)


set_standing(f2=0, f1=0)
check("友好でなければ、掲示板はゲームのまま", open_board() == "board" and not briefs and not comm_rows())
set_standing(f2=40, f1=0)
module.COMMISSION_RIVAL_PERCENT = 100
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
from instantale_modloader.state import world_key  # noqa: E402
record = settings.load(world_key(app))
record.update(COMMISSION_RIVAL_PERCENT=100, TREND_DAYS=0)
settings.save(world_key(app))
ctx.hook(arrivals.AREA_TARGET)(lambda self: None, types.SimpleNamespace(app=app))
ctx.hook(arrivals.AREA_TARGET)(lambda self: None, types.SimpleNamespace(app=app))
waiting = [text for text in app.texts if "頼みたいことがある" in text]
check("着いた街に指名してくる勢力があれば、1回だけ知らせる", waiting
      == ["灰の結社が検査の主人公に頼みたいことがあるという。渡り鳥の館の掲示板で、指名の依頼を受けられる。"], app.texts)
key_ = worlds_store.playthrough(app)


def forget_told():
    book_ = worlds_store.load(key_)
    book_["commission_told"] = {}
    worlds_store.save(key_)
    del app.texts[:]


def told_lines():
    return [text for text in app.texts if "頼みたいことがある" in text]


forget_told()
idle_now, ui.Screen.when_idle = ui.Screen.when_idle, lambda self, app_, then, **kw: None
pass_days(1)
check("知らせが取りやめになったら、知らせた印を付けない", not told_lines() and not ledger_of(app)["commission_told"], app.texts)
ui.Screen.when_idle = idle_now
at_days = []


def travel(self):
    pass_days(1)
    at_days.extend(told_lines())


# 出発する街でも知らせの出る状態で移る（出発地で知らせていれば at_days に入る）
ctx.hook(arrivals.AREA_TARGET)(travel, types.SimpleNamespace(app=app))
check("移動の間に進んだ日数では知らせず、着いた街で知らせる", at_days == [] and len(told_lines()) == 1, (at_days, app.texts))
card = next(c for c in view.build(ledger_of(app), asks={"f2": "x"})["cards"] if c["name"] == "灰の結社")
check("勢力のカードに行を渡す", card["ask"] == "x", card)
result = open_board()
row = ledger_of(app)["commissions"][-1]
check("掲示板を開くと依頼を作らせ、開き直す", result is None and app.reopened == ["クエスト掲示板"] and len(briefs) == 1
      and (row["quest"], row["faction"], row["rival"], row["town"], row["status"]) == ("81", "f2", "f1", "1", rules.OPEN), row)
check("生成の頼みに指名の注文が入る", "【勢力からの指名依頼】" in briefs[0] and "灰の結社" in briefs[0] and "白の教団" in briefs[0])
check("生成の頼みに主人公の名前は入れない（相手の家名に使われるため）", app.player.name not in briefs[0], briefs[0])
check("貼り出された知らせ", app.texts[-1] == "掲示板に、灰の結社から検査の主人公を名指しした依頼が貼り出されている。", app.texts)
check("もう一度開いても重ねない", open_board() == "board" and len(briefs) == 1)
check("主人公だけの依頼として窓口に置く", quest_claims.reserved(app) == {"81"})
told = board.notes(app, "81")
check("掲示板の事情：種類・相手・動く評価・日数", told["kind"].startswith("指名依頼：") and told["days"] == durations.quest_deadline_days(app)
      and [r for r in told["rows"] if r[2]] == [("灰の結社の評価", "+10", "gain"), ("白の教団の評価", "-10", "loss")]
      and ("相手", "白の教団", None) in told["rows"], told)
check("ほかの依頼には何も添えない", board.notes(app, "82")["rows"] == [])
provided = next(r["offer"] for k, r in loader_choices._store()["providers"].items() if r.get("offer") and "commission" in str(k))
buttons = [{"text": "【25】指名81", "spec": PhaseSpec("QuestChoiceManager", ["settlement_quest", "81"])},
           {"text": "【25】別の依頼", "spec": PhaseSpec("QuestChoiceManager", ["settlement_quest", "80"])}]
marked = provided(app, types.SimpleNamespace(buttons=buttons)) or []
check("ゲームの掲示板では、題の後ろに印を付けた写しを出す", [c.text for c in marked] == ["【25】指名81（指名）"], marked)
story = [{"text": "塔の約束", "spec": PhaseSpec("QuestChoiceManager", ["story_quest", "81"])}]
check("id の重なるストーリークエストには印を付けない", not provided(app, types.SimpleNamespace(buttons=story)))
record.update(ENABLED=False)
settings.save(world_key(app))
check("この世界で勢力を切ると、札も「（指名）」も主人公だけの扱いも出さない", not quest_claims.reserved(app)
      and board.notes(app, "81")["rows"] == [] and not provided(app, types.SimpleNamespace(buttons=buttons)))
before = scores()
app.world.quests["81"]["config"]["status"] = "completed"
finish(app.world.quests["81"])
off_rows = comm_rows()
record.update(ENABLED=True)
settings.save(world_key(app))
open_board()
check("勢力を切っている間に果たした分は、入れ直してもさかのぼって数えない", off_rows == [("81", rules.UNCOUNTED)]
      and scores() == before and comm_rows() == off_rows, (off_rows, comm_rows(), scores()))
app.world.quests["81"]["config"]["status"] = "incomplete"
book_ = worlds_store.load(key_)
book_["commissions"][0].update(status=rules.OPEN, ended=None)
worlds_store.save(key_)

before = scores()
del ASKED[:]
app.world.quests["81"]["config"]["status"] = "completed"
finish(app.world.quests["81"])
book = ledger_of(app)
check("果たすと、依頼主から上がり、相手から下がる（LLM には聞かない）", scores() == dict(before, f2=before["f2"] + 10, f1=before["f1"] - 10)
      and not ASKED and comm_rows() == [("81", rules.DONE)], (before, scores(), ASKED[:1]))
line = "".join(p[0] for p in module.view.pieces_of(book, book["history"][-1]))
check("来歴に題名と理由", line.startswith("指名の依頼「指名81」を果たしたことで、白の教団の")
      and "灰の結社の側に立ち" in book["history"][-1]["reason"], (line, book["history"][-1]))
finish(app.world.quests["81"])
check("二重に数えない", scores() == dict(before, f2=before["f2"] + 10, f1=before["f1"] - 10) and not ASKED)
check("片付いた直後は次が来ない", open_board() == "board" and len(briefs) == 1)

pass_days(30)
check("間隔が空くと、次の指名が来たことを街に居ても知らせる", len([x for x in app.texts if "頼みたいことがある" in x]) == 2, app.texts)
open_board()
check("次の依頼を作らせる", comm_rows()[-1] == ("82", rules.OPEN) and len(briefs) == 2, comm_rows())
row = ledger_of(app)["commissions"][-1]
limit = row["limit"]
check("期限は、宿泊1回に3分の1の余裕を足した日数で、作ったときに控える", limit == durations.quest_deadline_days(app) >= 120, row)
pass_days(limit - 1)
check("期限の前日までは取り下げない", comm_rows()[-1] == ("82", rules.OPEN) and "82" in app.world.quests)
app.current_quest_data = app.world.quests["82"]
real_current = ui.current_quest_id
ui.current_quest_id = lambda app_: "82"
pass_days(1)
check("受けている最中は、期限を過ぎても取り下げない", comm_rows()[-1] == ("82", rules.OPEN) and "82" in app.world.quests)
ui.current_quest_id = real_current
app.current_quest_data = None
before = scores()
pass_days(1)
app.world.quests["82"] = app.save_data_dict["quests"]["82"] = {"id": "82", "quest_title": "指名82", "config": {"status": "incomplete"}}
open_board()
check("取り下げた依頼が古いセーブに残っていたら、もう一度片付ける", "82" not in app.world.quests
      and "82" not in app.save_data_dict["quests"] and comm_rows()[-1] == ("82", rules.WITHDRAWN), comm_rows())
check("期限を過ぎたら世界から片付け、見られ方は動かさない", comm_rows()[-1] == ("82", rules.WITHDRAWN) and "82" not in app.world.quests
      and "82" not in app.save_data_dict["quests"] and scores() == before
      and any("「指名82」は、取り下げられた" in x for x in app.texts), (comm_rows(), app.texts[-2:]))
pass_days(30)
open_board()
set_standing(f2=0)
pass_days(1)
check("友好でなくなったら取り下げる", comm_rows()[-1] == ("83", rules.WITHDRAWN) and "83" not in app.world.quests, comm_rows())
set_standing(f2=40)
pass_days(30)
open_board()
app.world.quests.pop("84")
app.save_data_dict["quests"].pop("84")
pass_days(1)
check("世界から消された依頼は控えからも外す", "84" not in [q for q, _s in comm_rows()], comm_rows())


def switched_board(self):
    app.world = types.SimpleNamespace(**vars(app.world))


count = len(comm_rows())
plain_generate, DisplayQuestChoice.generate_random_quest = DisplayQuestChoice.generate_random_quest, switched_board
real_leave, ui.Screen.busy_leave = ui.Screen.busy_leave, lambda self, app_: None
app.is_button_enabled = True
check("作らせる間に別のセーブが開かれたら、控えず開き直さない", open_board() is None and len(comm_rows()) == count)
DisplayQuestChoice.generate_random_quest, ui.Screen.busy_leave = plain_generate, real_leave
record.update(COMMISSION_GAP_DAYS=0)
settings.save(world_key(app))
pass_days(60)
count = len(briefs)
check("間隔を 0 にすると来ない", open_board() == "board" and len(briefs) == count)
check("例外が無い（指名の依頼）", not ctx.errors, ctx.errors[:1])
for name, fn in real_screen.items():
    setattr(ui.Screen, name, fn)
ui.cls_of, ui.find_guild, ui.facility_name = real_cls_of, real_guild, real_facility

print("[流れ] 答えを待つ間に別のセーブを読んだ")
module, ctx, app = fresh()


def switched(_message):
    app.save_data_dict["player_data"]["name"] = "別の主人公"
    return EXTRACT_ANSWER


ANSWERS[module.MANAGER_EXTRACT] = switched
for fn in ctx.ready:
    fn()
app.save_data_dict["player_data"]["name"] = "検査の主人公"
check("前の周回の台帳を、いまの app の主人公と日付で書かない", ledger_of(app)["status"] is None
      and module.MANAGER_STANDING not in [m for m, _ in ASKED], ledger_of(app)["status"])
ANSWERS[module.MANAGER_EXTRACT] = EXTRACT_ANSWER
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("その周回を読み込み直したら作る", ledger_of(app)["status"] == rules.READY)

print("[流れ] 世界の生成が途中で止まった後に、別の世界を遊ぶ")
module, ctx, app = fresh(enable=False)
module.ORGANIZE_NEW_WORLDS = True
send_hook = request_hook(ctx, module.GENERATE_TARGETS[0])
send_hook(world_send, "create_world_overview", [{"role": "user", "content": WORLD_PROMPT}], None)
existing = os.path.join(OUT_DIR, "worlds", "既存の世界", "world_data.json")
os.makedirs(os.path.dirname(existing), exist_ok=True)
with io.open(existing, "w", encoding="utf-8") as fh:
    fh.write("{}")
ctx.hook(module.WORLD_SAVE_TARGET)(lambda file_path, data: None, existing,
                                   {"world_data": {"name": "既存の世界"}})
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
check("遊んでいる世界の保存では、その世界の勢力を有効にしない",
      settings.load("既存の世界", fresh=True).get("ENABLED") is not True)
module.ORGANIZE_NEW_WORLDS = False
send_hook(world_send, "create_world_overview", [{"role": "user", "content": WORLD_PROMPT}], None)
ctx.hook(module.WORLD_SAVE_TARGET)(lambda file_path, data: None, "C:/x/worlds/次の世界/world_data.json",
                                   {"world_data": {"name": "次の世界"}})
check("設定を切って作った次の新しい世界にも、前の印を持ち越さない",
      settings.load("次の世界", fresh=True).get("ENABLED") is not True)
check("例外が無い（後から足した場面）", not ctx.errors, ctx.errors)

# 刺客の会話の始まり（`hunter.py`）：キーワード引数で呼ばれても受け取った形のまま渡す（版7）
starter_hooks = ctx.hooks.get("scripts.llm.llm_manager:conversation_starter") or []
shapes = []
if starter_hooks:
    starter_hooks[-1](lambda *a, **k: shapes.append((len(a), sorted(k))),
                      messages=[{"role": "user", "content": "<行動: 話しかける>"}], character_life_log="")
check("刺客の会話の始まりのフック：キーワード引数の形のまま渡す",
      shapes == [(0, ["character_life_log", "messages"])], (len(starter_hooks), shapes))


print("[英語] ゲームの英語のプロンプトに入る文は英語、自前の頼みには出力の言語の指示（TECH.md §5.3）")
JA_WORDS = ("属する者", "この街を治める", "表向き", "【追加の判定", "【各地の噂】", "【刺客】")
# -- 日本語の文は前と同じ
check("日本語: 根拠の長さ・項目の言語・段の名前の照合は前と同じ",
      material.extract_messages("材料")[0]["content"] == material.EXTRACT_SYSTEM
      and "10〜60字" in material.EXTRACT_SYSTEM
      and rules.title_of({"title": "Ally"}) == "Ally" and rules.title_of({"title": "盟友"}) == ""
      and not rules.is_general_name("general") and rules.is_general_name("一般の呼び名"))
check("日本語: 刺客の頼みの項目は「日本語。」", "- title: 日本語。" in hunter_mod.PROMPT.format(
    faction="", kind="", note="", player="", title_line="", town="", notes="", difficulty=0, taken="",
    categories="", language="日本語"))
# 要約の窓口は、読み込まれている言語別のモジュールの要約の関数も包む（`llm.language_targets`）。英語の部品を先に置く
_english_manager = types.ModuleType("scripts.llm.english.llm_manager")
_english_manager.conversation_resolver = lambda *a, **k: None
sys.modules[_english_manager.__name__] = _english_manager
module, ctx, app = fresh()
sys.modules.pop(_english_manager.__name__, None)
with i18n.override("en"):
    hunter_mod = sys.modules[MOD_NAME + ".hunter"]
    check("英語: 根拠の長さだけ英語の値に替える", "25〜150字" in material.extract_messages("材料")[0]["content"]
          and "10〜60字" not in material.extract_messages("材料")[0]["content"])
    check("英語: 段の名前の英語は呼び名にしない・一般の呼び名の英語を読む・呼び名は台帳に全文、プロンプトでは 50",
          rules.title_of({"title": "Ally"}) == "" and rules.title_of({"title": "Relic Thief"}) == "Relic Thief"
          and len(rules.title_of({"title": "x" * 80})) == 80 and len(rules.title_for_prompt("x" * 80)) == 50
          and rules.is_general_name("General term") and not rules.is_general_name("proper"))
    english_material = ("The White Order purges relics as proof of sin. The Ash Society worships the ancients!"
                        " Ash Society and White Order are sworn enemies.")
    check("英語: 文の区切りは「.」「!」の後ろでも切り、根拠は10字から",
          rules.sentence_naming(english_material, "Ash Society", "White Order")
          == "Ash Society and White Order are sworn enemies."
          and not rules.evidence_ok("Ash Socie", english_material)
          and rules.evidence_ok("Ash Society", english_material))
    check("英語: 主人公は冒険者に当たると書いた文の判定も文ごと", not rules.is_adventurer_stand_in(
        "Ash Society", english_material))
    for fn in ctx.ready:
        fn()
    extract_asked = [message for manager, message in ASKED if manager == module.MANAGER_EXTRACT]
    check("英語: 自前の頼みに出力の言語の指示を足す", extract_asked
          and extract_asked[0][0]["content"].startswith(material.EXTRACT_SYSTEM.split("10〜60字")[0])
          and "英語" in extract_asked[0][0]["content"][len(material.EXTRACT_SYSTEM):], extract_asked[:1])
    for fn in ctx.ready:
        fn()
    notes = notes_fn()
    text = notes({"app": app, "npc_id": "37"}) or ""
    check("英語: 一員の構えと呼び名", "As one who belongs to 白の教団, you regard 検査の主人公 as an enemy. " in text
          and "Among the people of 白の教団, 検査の主人公 is called \"異端の拾い屋\"." in text, text)
    check("英語: 日本語の文は入らない", not any(word in text for word in JA_WORDS), text)
    app.player.current_area = "7"
    text = notes({"app": app, "npc_id": "99"}) or ""
    check("英語: 従う住人", text.startswith("The people of 白の教団, who rule this town, regard 検査の主人公 as an enemy. "
                                       "You are not a member of 白の教団"), text)
    text = notes({"app": app, "npc_id": "38"}) or ""
    check("英語: 面従腹背は文の間を空白でつなぐ",
          text == "On the surface you obey 白の教団, but inwardly you resent 白の教団. "
                  "That the people of 白の教団 regard 検査の主人公 as an enemy is no reason for you to dislike 検査の主人公. "
                  "You do not show your true feelings where others can see.", text)
    worlds = module._store()["worlds"]
    with worlds.lock:
        book = worlds.load(worlds.playthrough(app))
        book["events"].append({"day": ui.game_day(app), "rumor": "A skirmish broke out on the border."})
        rules.hunters_of(book)["96"] = {"faction": "f1", "name": "ヴァルド", "title": hunter_mod.DEFAULT_TITLE,
                                        "town": "7", "status": "met", "day": 100}
        worlds.save(worlds.playthrough(app))
    text = notes({"app": app, "npc_id": "30"}) or ""
    check("英語: 噂の節", text.endswith("【Rumors from around the land】A skirmish broke out on the border.\n"
                                      "This is a rumor that has spread around the land, and you have heard it too."), text)
    app.world.characters["96"] = Character("96", "ヴァルド")
    text = notes({"app": app, "npc_id": "96"}) or ""
    check("英語: 刺客の使命（既定の肩書きは英語の語）", text.startswith(
        "【Assassin】You are 白の教団's Assassin. On 白の教団's orders, you have come to strike down 検査の主人公"), text)
    # 足す文の言語はローダが渡すリクエストの言語（`info["lang"]`）。画面が英語でも日本語のプロンプトには日本語
    text = notes({"app": app, "npc_id": "96", "lang": "ja"}) or ""
    check("英語の画面でも日本語のプロンプトには日本語の刺客の使命", text.startswith("【刺客】あなたは白の教団の刺客。"), text)
    text = notes({"app": app, "npc_id": "38", "lang": "ja"}) or ""
    check("英語の画面でも日本語のプロンプトには日本語の構え", text.startswith("あなたは表向き白の教団に従っているが")
          and "On the surface" not in text, text)
    text = notes({"app": app, "npc_id": "30", "lang": "ja"}) or ""
    check("英語の画面でも日本語のプロンプトには日本語の噂の節", "【各地の噂】A skirmish broke out on the border." in text
          and "Rumors from around the land" not in text, text)
    check("英語: 刺客の会話を閉じる記法", hunter_mod.end_text("ヴァルド", "en")
          == "<Action: Accepted ヴァルド's challenge, and a fight began>", hunter_mod.end_text("ヴァルド", "en"))
    check("日本語: 刺客の会話を閉じる記法は前と同じ字", hunter_mod.end_text("ヴァルド", "ja")
          == hunter_mod.END_TEXT.format(name="ヴァルド") == "<行動: ヴァルドの挑戦を受けて立ち、戦いになった>")
    del SENT[:]
    app.world.days_elapsed += 1
    long_reason = "They helped the society with its research " * 6          # 252 字（前の版の英語の上限 200 を超える）
    close(ctx, Character("31", "東の村の番人"), {"faction_change": 1, "faction_reason": long_reason},
          target=EN_RESOLVER_TARGET)
    judged = SENT[0][1][0]["content"] if SENT else ""
    check("英語: 要約に足す判定の文", "【Additional judgment: faction】\n東の村の番人 belongs to 灰の結社. "
          "About 灰の結社: 結社. 古代を崇める\n" in judged and "【追加の判定" not in judged, judged)
    talked = [row for row in ledger_of(app)["history"] if row["kind"] == "talk"][-1:]
    check("英語: 理由は全文で書く（行き先は画面の来歴の行だけ）", talked and talked[0]["reason"] == long_reason.strip(),
          talked)
    app.world.days_elapsed -= 1
check("英語の場面で例外が無い", not ctx.errors, ctx.errors)
hunter_mod = sys.modules[MOD_NAME + ".hunter"]
check("日本語に戻すと刺客の使命は日本語", (notes_fn()({"app": app, "npc_id": "96"}) or "").startswith(
    "【刺客】あなたは白の教団の刺客。"))
_text = notes_fn()({"app": app, "npc_id": "96", "lang": "en"}) or ""
check("日本語の画面でも英語のプロンプトには英語の刺客の使命", _text.startswith("【Assassin】You are 白の教団's Assassin."), _text)
_text = notes_fn()({"app": app, "npc_id": "38", "lang": "en"}) or ""
check("日本語の画面でも英語のプロンプトには英語の構え", _text.startswith("On the surface you obey 白の教団"), _text)
# 訳の表に無い言語のプロンプトには英語の文を空白でつないで足す（lang/en.json。TECH.md §5.17）
_text = notes_fn()({"app": app, "npc_id": "38", "lang": "zh-Hant"}) or ""
check("表に無い言語のプロンプトには英語の構え", _text.startswith("On the surface you obey 白の教団, but inwardly")
      and ". That the people of" in _text, _text)


print("[字数] 画面と控えには全文、プロンプトに入れるときだけ切る")
_rules = rules
# -- 呼び名: 台帳と画面は全文（用心の上限 200 字）、会話の文脈と刺客のプロンプトでは言語ごとの字数
long_title = "灰の遺跡から禁じられた遺物を拾い集める異端の拾い屋の頭目"          # 28 字（プロンプトの上限 20 を超える）
check("呼び名は台帳に全文（段階の名前は捨てる判定は残す）", _rules.title_of({"title": long_title}) == long_title
      and _rules.title_of({"title": "盟友"}) == "")
check("呼び名の用心の上限は 200 字", len(_rules.title_of({"title": "あ" * 300})) == _rules.TITLE_KEEP_CHARS == 200)
check("プロンプトの呼び名は日本語 20 字・英語 50 字（行の無い言語は英語の値。TECH.md §5.17）",
      _rules.title_for_prompt(long_title, "ja") == long_title[:20]
      and len(_rules.title_for_prompt("x" * 80, "en")) == 50 and len(_rules.title_for_prompt("x" * 80, "ru")) == 50)
_ledger = {"factions": [{"id": "f1", "name": "白の教団"}],
           "standing": {"f1": {"score": -90, "title": long_title, "title_stage": _rules.standing_stage(-90)}}}
_text = _rules.stance_text(_ledger, "f1", "検査の主人公", _rules.MEMBER, "ja")
check("会話の文脈の呼び名は 20 字で切る", "「{}」".format(long_title[:20]) in _text and long_title not in _text, _text)
_text = _rules.stance_text(dict(_ledger, standing={"f1": dict(_ledger["standing"]["f1"], title="R" * 70)}),
                           "f1", "Hero", _rules.MEMBER, "en")
check("英語の会話の文脈の呼び名は 50 字で切る", "\"{}\"".format("R" * 50) in _text and "R" * 51 not in _text, _text)
_model = view.build(dict(LEDGER, standing=dict(LEDGER["standing"], f2={"score": 40, "title": long_title,
                                                                      "title_stage": 1})),
                    day=100, area_names={}, laws={})
check("勢力の画面の呼び名は全文", [c["title"] for c in _model["cards"] if c["name"] == "黄金商会"] == [long_title],
      [c["title"] for c in _model["cards"]])
# -- 理由・出来事の呼び名: 行き先は画面と控えだけなので切らない
long_reason = "白の教団の掟を公然と嘲り、" * 12                                 # 156 字（前の版の上限 80・200 を超える字も含む）
_book = {"history": []}
_rules.record_moves(_book, [("f2", 50, 62, "gain")], day=3, kind="talk", reason=long_reason * 2)
_rules.record_moves(_book, [("f2", 62, 70, "gain")], day=4, kind="incident", incident="北の巡礼町の" + "疫病" * 40)
check("来歴の理由と出来事の呼び名は全文", _book["history"][0]["reason"] == long_reason * 2
      and _book["history"][1]["incident"] == "北の巡礼町の" + "疫病" * 40, _book["history"])
_model = view.build(dict(LEDGER, history=list(LEDGER["history"]) + [
    {"day": 99, "faction": "f3", "before": -45, "after": -85, "kind": "talk", "reason": long_reason}]),
    day=100, area_names={}, laws={})
check("勢力の画面の来歴の理由は全文", _model["history"][0]["reason"] == long_reason, _model["history"][0])
_ledger = _rules.apply_initial_standing(
    {"factions": [{"id": "f1", "name": "白の教団"}], "standing": {}},
    {"standings": [{"faction": "白の教団", "stage": -1, "title": "", "reason": long_reason * 2}]})
check("最初の判定の理由は控えに全文", _ledger["standing"]["f1"]["reason"] == long_reason * 2)
_rows, _problems = _rules.read_people({"people": [{"id": "5", "role": "member", "reason": long_reason}]},
                                      {"factions": [{"id": "f1", "name": "白の教団"}], "towns": {"7": {"faction": "f1"}}},
                                      "7", ["5"])
check("住人の立場の理由は控えに全文", _rows["5"]["reason"] == long_reason, _rows)
# -- 噂: 台帳と画面は全文、会話の文脈と情勢の頼みの材料では言語ごとの字数
long_rumor = "白の教団と灰の結社が遺跡の扱いをめぐって長い話し合いを続けているらしい。" * 8   # 296 字
check("プロンプトの噂は日本語 200 字・英語 500 字", _rules.rumor_for_prompt(long_rumor, "ja") == long_rumor[:200]
      and len(_rules.rumor_for_prompt("w" * 600, "en")) == 500)
_text = material.trend_material({}, dict(LEDGER, events=list(LEDGER["events"]) + [
    {"day": 99, "a": "f1", "b": "f2", "direction": 1, "before": 1, "after": 1, "rumor": long_rumor}]),
    incidents=[], standings=[])
check("情勢の頼みの材料の噂は 200 字で切る", "- " + long_rumor[:200] + "\n" in _text and long_rumor not in _text)
_model = view.build(dict(LEDGER, events=list(LEDGER["events"]) + [
    {"day": 99, "a": "f1", "b": "f2", "direction": 1, "before": 1, "after": 1, "rumor": long_rumor}]),
    day=100, area_names={}, laws={})
check("勢力の画面の噂は全文", _model["rumors"][0]["text"] == long_rumor, _model["rumors"][0])

module, ctx, app = fresh()
notes_fn()({"app": app, "npc_id": "30"})
ANSWERS[module.MANAGER_TREND] = {"happened": "true", "a": "灰の結社", "b": "白の教団", "direction": "+1",
                                 "rumor": long_rumor, "reason": long_reason * 2}
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 40)
_event = (ledger_of(app)["events"] or [{}])[-1]
check("情勢の噂と理由は台帳に全文", _event.get("rumor") == long_rumor and _event.get("reason") == long_reason * 2,
      _event)
_text = notes_fn()({"app": app, "npc_id": "30"}) or ""
check("会話の文脈の噂は 200 字で切る", "【各地の噂】" + long_rumor[:200] + "\n" in _text and long_rumor not in _text, _text)
close(ctx, Character("31", "東の村の番人"), {"faction_change": 2, "faction_reason": long_reason})
_talked = [row for row in ledger_of(app)["history"] if row["kind"] == "talk"][-1:]
check("会話の判定の理由は来歴に全文（前の版は 80 字で切っていた）", _talked and _talked[0]["reason"] == long_reason,
      _talked)

# -- 刺客の人物の欄: 名前と欄は言語ごとの字数、街の様子は切らない、呼び名はプロンプトの字数で切る
from instantale_modloader import npcs as npcs_mod  # noqa: E402
long_notes = "白い石畳の巡礼町。" * 80                                            # 720 字（前の版は 600 字で切っていた）
made_fields = []
saved_npcs = (modnpc.create, npcs_mod.area_notes)
saved_busy = (ui.Screen.busy_on, ui.Screen.busy_off)
modnpc.create = lambda app_, owner_, fields, *a, **k: made_fields.append(fields)      # None を返して作るのはやめる
npcs_mod.area_notes = lambda area: long_notes                                   # 刺客の install が掴む前に置く
ui.Screen.busy_on = lambda self, app_: None
ui.Screen.busy_off = lambda self, app_, restore=True: None
module, ctx, app = fresh()
notes_fn()({"app": app, "npc_id": "30"})
hunter_mod = sys.modules[MOD_NAME + ".hunter"]
settings = getattr(sys, module.SETTINGS_STORE_ATTR)
from instantale_modloader.state import world_key  # noqa: E402
record = settings.load(world_key(app))
record["HUNTER_HOSTILE_RATE"], record["HUNTER_WARY_RATE"], record["HUNTER_GAP_DAYS"] = 100, 100, 0
record["HUNTER_GAP_SPREAD_DAYS"], record["HUNTER_GAP_MIN_DAYS"] = 0, 0
settings.save(world_key(app))
store = module._store()["worlds"]
key = store.playthrough(app)
with store.lock:
    book = store.load(key)
    book["towns"]["7"] = {"faction": "f1"}
    book["standing"]["f1"].update(score=-100, title=long_title, title_stage=-2)
    store.save(key)
app.player.current_area = "7"
app.player.location = types.SimpleNamespace(id="70")
app.buttons = []
move = ctx.hook("__main__:MovePhaseManager.move_phase")


def make_hunter(answer):
    del made_fields[:], ASKED[:]
    ANSWERS[hunter_mod.MANAGER_NAME] = answer
    move(lambda self, *a, **k: None, Phase(app))
    asked = [message for manager, message in ASKED if manager == hunter_mod.MANAGER_NAME]
    return (made_fields[0] if made_fields else {}), (asked[0][0]["content"] if asked else "")


try:
    fields, prompt = make_hunter({"title": "異端審問官", "name": "ヴァルド" + "ド" * 30, "profile": "経" * 450,
                                  "personality": "性" * 450, "speech_style": "口" * 200, "look_description": "見" * 450,
                                  "category": "middle-aged man", "look": "middle-aged man, scar"})
    check("日本語: 刺客の名前は 24 字・欄は 400 字・口調は 120 字（前の版のまま）",
          len(fields.get("name", "")) == 24 and fields.get("profile") == "白の教団の異端審問官。" + "経" * 400
          and len(fields.get("personality", "")) == 400 and len(fields.get("look_description", "")) == 400
          and len(fields.get("speech_style", "")) == 120, {k: len(str(v)) for k, v in fields.items()})
    check("刺客の頼みに街の様子を切らずに入れる", long_notes in prompt, len(prompt))
    check("刺客の頼みの呼び名は 20 字で切る", "「{}」と呼んでいる".format(long_title[:20]) in prompt
          and long_title not in prompt, prompt[:400])
    with i18n.override("en"):
        en_name = "Valdric of the Ashen Tribunal"                                 # 29 字（日本語の上限 24 を超える）
        fields, prompt = make_hunter({"title": "Inquisitor", "name": en_name, "profile": "p" * 1000,
                                      "personality": "q" * 600, "speech_style": "s" * 400,
                                      "look_description": "r" * 700, "category": "middle-aged man",
                                      "look": "middle-aged man, scar"})
        check("英語: 刺客の名前は 40 字まで残す", fields.get("name") == en_name and hunter_mod.text_limit("name") == 40,
              fields.get("name"))
        check("英語: profile 900（頭の勢力と肩書きは別）・personality 500・look_description 600・口調 300",
              fields.get("profile") == "白の教団's Inquisitor. " + "p" * 900
              and len(fields.get("personality", "")) == 500 and len(fields.get("look_description", "")) == 600
              and len(fields.get("speech_style", "")) == 300, {k: len(str(v)) for k, v in fields.items()})
    check("表に無い言語の欄は英語の値", hunter_mod.text_limit("name", "ru") == 40
          and hunter_mod.text_limit("profile", "ja") == 400)
finally:
    modnpc.create, npcs_mod.area_notes = saved_npcs
    ui.Screen.busy_on, ui.Screen.busy_off = saved_busy
check("例外が無い（字数の場面）", not ctx.errors, ctx.errors)

print("[表に無い言語] 字数・区切り・英語の答えの読みは英語の値（前の版は日本語の値）")
rules = sys.modules[MOD_NAME + ".rules"]
material = sys.modules[MOD_NAME + ".material"]
_saved_prompt_language = llm.prompt_language
llm.prompt_language = lambda: "zh-Hant"
try:
    check("zh-Hant: 根拠の長さ・最短の字数は英語の値", "25〜150字" in material.extract_messages("材料")[0]["content"]
          and rules.evidence_min_chars() == 10)
    check("zh-Hant: 文の区切りは英語の区切り（。と改行でも切る）",
          rules.sentences("Ash Society rules. White Order。灰") == ["Ash Society rules.", "White Order", "灰"])
    check("zh-Hant: 一般の呼び名と段の名前の英語も読む", rules.is_general_name("General term")
          and rules.title_of({"title": "Ally"}) == "" and len(rules.title_for_prompt("x" * 80)) == 50)
finally:
    llm.prompt_language = _saved_prompt_language
llm.prompt_language = lambda: "ja"
try:
    check("日本語: 根拠の長さ・最短の字数・区切り・答えの読みは前と同じ",
          material.extract_messages("材料")[0]["content"] == material.EXTRACT_SYSTEM
          and rules.evidence_min_chars() == 4 and rules.sentences("a. b。c") == ["a. b", "c"]
          and not rules.is_general_name("General term") and rules.title_of({"title": "Ally"}) == "Ally")
finally:
    llm.prompt_language = _saved_prompt_language


print("[流れ] 証拠の無い行いの噂（窓口 rumors）")
from instantale_modloader import rumors  # noqa: E402

book = {"standing": {"f1": {"score": 0}, "f2": {"score": 0}}, "history": [], "status": rules.READY,
        "factions": [{"id": "f1", "name": "灰の結社"}], "towns": {"7": {"faction": "f1"}}}
check("点数を重さの分だけ下げる", rules.plan_rumor(book, "f1", 10) == [("f1", 0, -10, "rumor")])
for score, want in ((-75, -80), (-80, None), (-95, None)):
    book["standing"]["f1"]["score"] = score
    moves = rules.plan_rumor(book, "f1", 10)
    check("噂だけでは敵対が外れない線まで落ちない（{}）".format(score),
          moves == ([("f1", score, want, "rumor")] if want is not None else []), moves)
check("勢力の無い街・0 の割合では動かない", rules.plan_rumor(book, None, 10) == [] and rules.plan_rumor(book, "f1", 0) == [])
rules.apply_moves(book, [("f1", -75, -80, "rumor")])
check("敵対の縛りは付かない", not rules.is_locked(book, "f1"))
line = "".join(text for text, _tone in view.pieces_of(book, {"faction": "f1", "before": 0, "after": -30, "kind": "rumor",
                                                             "incident": "密輸"}))
check("来歴の文", line == "密輸に関わったという噂が流れ、灰の結社の態度は中立から緊張となった。", line)

module, ctx_r, app = fresh()
for fn in ctx_r.ready:
    fn()
store_r = module._store()["worlds"]
key_r = store_r.playthrough(app)
with store_r.lock:
    ledger_r = store_r.load(key_r)
    town_r, faction_r = next((town, row["faction"]) for town, row in sorted(ledger_r["towns"].items()) if row.get("faction"))
    ledger_r["standing"][faction_r] = {"score": 0}
    others_r = {f: row.get("score") for f, row in ledger_r["standing"].items() if f != faction_r}
    store_r.save(key_r)
rows = rumors.preview(app, town_r, 20, "強盗", "t")
check("受ける前に、下がる見られ方の行を出す", len(rows or ()) == 1 and rows[0][0].endswith("の評価") and rows[0][1:] == ("-10", "loss"), rows)
check("先に聞いただけでは動かない", ledger_of(app)["standing"][faction_r]["score"] == 0)
check("噂を受け取る", len(rumors.spread(app, town_r, 20, "強盗", "t")) == 1)
after_r = ledger_of(app)
check("その街の勢力だけが重さの半分下がる", after_r["standing"][faction_r]["score"] == -10
      and {f: row.get("score") for f, row in after_r["standing"].items() if f != faction_r} == others_r, after_r["standing"])
check("来歴に残る", after_r["history"][-1]["kind"] == "rumor" and after_r["history"][-1]["incident"] == "強盗", after_r["history"])
check("勢力の無い土地の噂は受け取らない", rumors.preview(app, "999", 20, "強盗", "t") is None
      and rumors.spread(app, "999", 20, "強盗", "t") == [])
check("例外が無い（噂）", not ctx_r.errors, ctx_r.errors)

print("[保存] 前のセーブを開いただけでは、台帳のファイルを変えない")
from instantale_modloader import state as loader_state  # noqa: E402
module, ctx, app = fresh()
for fn in ctx.ready:
    fn()
store = module._store()["worlds"]
key = store.playthrough(app)
today, asked = ui.game_day(app), len(ASKED)
ctx.hook(durations.DAYS_TARGET)(lambda self, d: self.elapse_days(d), app, 1)
book = store.load(key)
book["events"].append({"day": today + 1, "a": "f1", "b": "f2", "direction": 1, "before": -2, "after": -1, "rumor": "噂"})
store.save(key)


def on_disk():
    return ctx.read_json(store.path(key))


def reload_at(days):
    app.elapse_days(days)
    ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
    return store.load(key)


check("前のセーブでは、後の日の噂を外す", reload_at(-1)["events"] == [])
check("ファイルには残っている", len(on_disk()["events"]) == 1)
check("元のセーブに戻せば残っている", len(reload_at(1)["events"]) == 1)
check("台帳より前のセーブでは作り直す", reload_at(-40)["made_day"] == today - 39)
check("作り直した台帳も、ファイルにはまだ書かない", on_disk()["made_day"] == today)
check("元のセーブに戻せば、元の台帳", reload_at(40)["made_day"] == today)
reload_at(-1)
check("前のセーブのまま保存したら書く", loader_state.write_held(app) == [module.STATE_DIRNAME] and on_disk()["events"] == [])

print("[保存] 台帳を作り直す間に、同じ世界の元のセーブを開き直した")
app.elapse_days(1)
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
newer = app.world


def opened_newer(_message):
    ANSWERS[module.MANAGER_EXTRACT] = EXTRACT_ANSWER
    app.world = types.SimpleNamespace(**dict(vars(newer), days_elapsed=today + 1))
    ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
    return EXTRACT_ANSWER


ANSWERS[module.MANAGER_EXTRACT] = opened_newer
app.world = types.SimpleNamespace(**dict(vars(newer), days_elapsed=today - 39))
ctx.hook(loads.TARGETS[loads.LOAD])(lambda self: None, app)
check("古いセーブから作った台帳で上書きしない", store.load(key)["made_day"] == today and on_disk()["made_day"] == today,
      (store.load(key).get("made_day"), today))
check("作っている印が残らない", module._store()["busy"] == set(), module._store()["busy"])
check("例外が無い（保存）", not ctx.errors, ctx.errors)

print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
