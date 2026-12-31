# -*- coding: utf-8 -*-
"""416_npc_status（話しかけずに見る、仲間のステータス）をゲーム抜きで通す。

    python tools/tests/test_npc_status.py

  中身 … 状態・関係・感情・能力値・スキル・装備・経歴の読み方。人物を書き換えない。欄の欠けた人物でも投げない
  入口 … ボタンを出す場面／開け閉め／415 から相手を選んで開く／「インベントリ」を出す条件と押したとき
"""
import copy
import importlib.util
import os
import sys

from modkit import BaseCtx, find_mod

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
OUT_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "out", "test", "npc_status"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import battle_effects, companions, dates, equipment, hudicons, i18n, outfits, sheet_text, ui  # noqa: E402

MOD_DIR, MOD = find_mod("_npc_status")
spec = importlib.util.spec_from_file_location("npc_status_mod", MOD, submodule_search_locations=[MOD_DIR])
mod = importlib.util.module_from_spec(spec)
sys.modules["npc_status_mod"] = mod
spec.loader.exec_module(mod)
sheet, window = mod.sheet, mod.window
failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Obj:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class FakeCtx(BaseCtx):
    generation = 1
    mod_dir, mod_name = MOD_DIR, "416_npc_status"

    def superseded(self):
        return False


ctx = FakeCtx(out_dir=OUT_DIR)
sword = Obj(name="鋼の長剣", item_type="weapon", attributes={"攻撃力": 120, "売価": 9}, image_src="剣.png", rarity="rare")
coat = Obj(name="外套", item_type="wearable", attributes={"Defense": 30}, image_src=None, rarity="common")


def person(npc_id="7", **changes):
    fields = dict(
        id=npc_id, name="ミナ" + npc_id, profile=" 薬師の娘 ", personality="静か", current_hp=30, max_hp=40, experience_level=5,
        status={"a": {"status_name": "毒"}, "b": {"status_name": "鼓舞"}},
        body_parts={"arms": {"stage": "hurt", "injury": 12}, "head": {"stage": "intact", "injury": 0}},
        ability_scores={"strength": 17, "dexterity": 12.0, "constitution": 9.5, "charisma": 8},
        skills={"通常攻撃": {"name": "通常攻撃"}, "逃げる": {"name": "逃げる"},
                "連撃": {"name": "連撃", "current_uses": 0, "max_uses": 7, "element": "wind", "description": "続けて斬る。"},
                "勘": {"name": "勘"}},
        inventory={"1": sword, "2": coat}, equipments={"weapon": sword, "wearable": "2"}, image_src={"face": "顔.png", "fullbody": None},
        relationship={"player": {"affinity": 42, "relationship": ["同行中"], "conversation_count": 3,
                                 "affinity_text": ["仲間だと感じている", "頼もしい"]}},
        life_log=[{"day_start": 367, "day_end": 395, "content": "霧を晴らした。\n"},
                  {"day_start": 437, "day_end": 437, "content": "['<会話>声をかけた。', '<クエスト開始>現場に着いた。']\n"},
                  {"day_start": 437, "day_end": 437, "content": "<旅の記録>['ヴェイン', 'ミナ']は「アビス」へ移動した。\n"},
                  {"day_start": 1, "day_end": 2, "content": "  "}])
    fields.update(changes)
    return Obj(**fields)


people = {}
app = Obj(player=Obj(id="player"), buttons=[], in_battle=False, current_enemy_dict={})
ui.party_member_ids = lambda _app: ["7", 8, "99"]
ui.character_of = lambda _app, npc_id: people.get(str(npc_id))
ui.character_name = lambda _app, npc_id, limit=None: people[str(npc_id)].name
battle_effects.boons = lambda _app, character: {"b"}
people.update({"7": person(), "8": person("8", image_src=None)})
for one in (companions, dates, sheet_text):
    one.reset()

print("[中身]")
plain = lambda value: repr({key: one for key, one in value.__dict__.items() if key not in ("inventory", "equipments")})
before, worn = plain(people["7"]), copy.copy(people["7"].equipments)
data = sheet.read(app, "7")
check("状態は、怪我・悪い状態・良い効果の順に並ぶ", data["status"] == "腕: 軽傷・毒・鼓舞" and data["ill"], data["status"])
well = person(body_parts={}, status={"b": {"status_name": "鼓舞"}})
check("良い効果だけなら、悪い状態とはみなさない", sheet.condition(app, well) == ("鼓舞", False))
check("何も無ければ良好", sheet.condition(app, person(body_parts={}, status={})) == ("良好", False))
check("関係と感情", data["relation"] == "同行中・好感度 42・会話 3回" and data["feelings"] == "仲間だと感じている・頼もしい", data)
check("同じ関係は1つにまとめる", sheet.relation(person(relationship={"player": {"relationship": ["同行中", "同行中", 3, " ", "仲間"]}})) == "同行中・仲間")
check("感情が1つの文でも読む", sheet.feelings(person(relationship={"player": {"affinity_text": "友人"}})) == "友人")
check("能力値は整数なら小数点を付けず、無い項目は飛ばす",
      data["abilities"] == [("筋力", 17, 0), ("器用", 12, 0), ("耐久", 9.5, 0), ("魅力", 8, 0)], data["abilities"])
check("スキルは誰でも持つ技を除き、残りの回数と属性を出す",
      data["skills"] == [("連撃", "残り 0/7・風属性", "続けて斬る。"), ("勘", "", "")], data["skills"])
sheet_text.on("t", ctx, lambda _app, _who: {"line": "格闘 ★1", "detail": {"name": "格闘", "effects": ["素手 +33"], "text": "慣れ"}})
check("ほかの MOD が足した項目も続ける", sheet.skill_rows(app, people["7"])[-1] == ("格闘 ★1", "", "素手 +33\n慣れ"))
sheet_text.reset()
check("装備欄が無ければ、品の種類で書く。属性の値は英語の綴りでも読む",
      [(row["slot"], row["name"], row["power"]) for row in data["gear"]]
      == [("武器", "鋼の長剣", "攻撃力 120"), ("防具", "外套", "防御力 30")], data["gear"])
equipment.declare(equipment.GEAR, lambda _app, _who: [("right_hand", sword), ("free1", coat), ("tail", coat)], owner="t")
check("装備欄があれば部位で書き、同じ品は1度だけ出す",
      [row["slot"] for row in sheet.gear_rows(app, people["7"])] == ["右手", "自由"])
equipment.forget("t")
check("紹介の前後の空白を外す", data["profile"] == "薬師の娘" and data["personality"] == "静か")
check("経歴は新しい順で、並びの表記をほどき、空の記録は出さない", data["history"] == [
    ("437日", "〈旅の記録〉ヴェイン、ミナは「アビス」へ移動した。"),
    ("437日", "〈会話〉声をかけた。\n〈クエスト開始〉現場に着いた。"), ("367～395日", "霧を晴らした。")], data["history"])
dates.provide("t", ctx, lambda _app, day: "{}年{}日".format(day // 365 + 1, day % 365))
check("暦の MOD があれば年月日で書く", [when for when, _text in sheet.history(app, people["7"])]
      == ["2年72日", "2年72日", "2年2日～2年30日"], sheet.history(app, people["7"]))
dates.reset()
check("並びに見えるだけの文は、そのまま出す", sheet.record_text("[未完") == "[未完" and sheet.record_text("[a, b]") == "[a, b]"
      and sheet.record_text("[2]と['花']") == "[2]と花" and sheet.record_text(None) == "" and sheet.record_text(["あ", ""]) == "あ")
check("日の無い記録は、日付を空にする", sheet.when(app, None, None) == "" and sheet.when(app, None, 5) == "5日")
quiet = sheet.read(app, "7", story=False)
check("設定を切ると性格と経歴を入れず、紹介は残す", (quiet["personality"], quiet["history"], quiet["profile"]) == ("", [], "薬師の娘"))
check("人物を書き換えない", before == plain(people["7"]) and worn == people["7"].equipments)
outfits.resolve, kept = lambda path, _app: "戦闘服/" + path, outfits.resolve
check("顔は今の服装の絵を出す", sheet.card(app, "7") == {"name": "ミナ7", "level": 5, "hp": (30, 40), "face": "戦闘服/顔.png"},
      sheet.card(app, "7"))
outfits.resolve = kept
people["8"] = Obj(id="8", name="影")
empty = sheet.read(app, "8")
check("欄の欠けた人物でも投げない", empty["hp"] is None and empty["portrait"] is None and sheet.card(app, "8")["face"] is None
      and not any(empty[key] for key in ("relation", "feelings", "abilities", "skills", "gear", "profile", "history")), empty)
people["8"] = Obj(id="8", name="影", life_log="壊れた記録", skills=[1], status=[], relationship={"player": None}, ability_scores=None,
                  image_src="絵.png", equipments=None, inventory=None, body_parts=None)
check("壊れた欄でも投げない", sheet.read(app, "8")["history"] == [])
with i18n.override("en"):
    english = sheet.read(app, "7")
check("英語の表示では英語の語で出す", english["status"] == "Arms: Minor wound, 毒, 鼓舞" and english["skills"][0][1] == "0/7 left, Wind"
      and [when for when, _text in english["history"]] == ["Day 437", "Day 437", "Days 367–395"], english)

with i18n.override("en"):
    poison = sheet_text.element_name("poison")
check("属性の毒は、ローダの表の別の意味の毒（Venom）と混ざらない", poison == "Poison", poison)

check("経歴の1件は120字まで全部出し、超えたら書き出しの60字にする",
      sheet.opening("あ" * 120) == "あ" * 120 and sheet.opening("あ" * 121) == "あ" * 60 + "…")

print("[入口]")
captured, views = {}, []
hudicons.add = lambda _ctx, key, press, **kw: captured.update(kw, key=key, press=press)
ui.scheduler = lambda _ctx, _tag: lambda fn: fn()


class View:
    def __init__(self, ids, chosen, read, kw):
        self.ids, self.chosen, self.read, self.kw, self.closed = ids, chosen, read, kw, False
        views.append(self)

    def dismiss(self):
        self.closed = True
        self.kw["on_dismiss"]()


def open_window(_app, ids, chosen, read, **kw):
    if captured.get("broken"):
        raise RuntimeError("no window")
    return View(ids, chosen, read, kw)


window.open_window = open_window
mod.apply(ctx)
press, visible = captured["press"], captured["visible"]
check("絵が3枚ある", len(captured["images"]) == 3 and all(os.path.isfile(path) for path in captured["images"]), captured["images"])
check("仲間が居ればボタンを出す", visible(app) and captured["label"]() == "仲間")
app.in_battle, app.current_enemy_dict = True, {"e": 1}
press(app)
check("戦闘中はボタンを出さず、415 からも開けない", not visible(app) and not views and not companions.available(companions.STATUS, app, "7"))
app.in_battle, app.current_enemy_dict = False, {}
press(app)
check("押すと先頭の仲間で開く。居ない人は並べない", len(views) == 1 and views[0].ids == ["7", "8"] and views[0].chosen == "7")
shown = views[0].read("7")["personality"]
mod.SHOW_STORY = False
check("設定「性格と経歴を出す」が画面の中身に効く", (shown, views[0].read("7")["personality"]) == ("静か", ""))
mod.SHOW_STORY = True
press(app)
check("もう一度押すと閉じる", len(views) == 1 and views[0].closed)
check("415 からは相手を選んで開く", companions.show(companions.STATUS, app, "8") is True and views[-1].chosen == "8")
check("仲間でない人は開けない", not companions.available(companions.STATUS, app, "99"))
can_trade, traded = views[-1].kw["can_trade"], []
check("受け渡しの MOD が無ければ「インベントリ」を出さない", not can_trade("8"))
companions.provide(companions.TRANSFER, "t", ctx, lambda _app, npc_id: traded.append((npc_id, views[-1].closed)) or True)
check("装備欄の MOD が無ければ「インベントリ」を出さない", not can_trade("8"))
equipment.declare(equipment.TOGGLE, lambda *_a: None, owner="t")
check("両方あれば出す", can_trade("8"))
views[-1].kw["on_trade"]("8")
check("押すと、画面を閉じてからその仲間の受け渡しを開く", traded == [("8", True)], traded)
equipment.forget("t")
captured["broken"] = True
check("開けなければ偽を返し、次は開ける", companions.show(companions.STATUS, app, "7") is False and len(ctx.errors) == 1)
captured["broken"] = False
check("開けなかった後も、押せば開く", press(app) is None and not views[-1].closed)
views[-1].dismiss()
people.clear()
check("仲間が居なければボタンを出さない", not visible(app) and not visible(None))
companions.reset()

if failures:
    print("{} check(s) failed".format(len(failures)))
    sys.exit(1)
print("all ok")
