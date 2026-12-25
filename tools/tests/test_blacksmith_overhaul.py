# -*- coding: utf-8 -*-
"""351_blacksmith_overhaul の規則（`rules.py`）をゲーム抜きで通す。

    python tools/tests/test_blacksmith_overhaul.py

  幅       … レア度の倍率・段の割増・得意の上端。丁寧は上の半分、丁寧とふつうは今の値より下にしない、攻めは広げ、
             下限は今の値より下（0 まで。攻めても今の値を超えない品は下げない）
  説明     … 鍛え方の札の説明の替え方、払っても意味の無い鍛え方（ふつうと同じ丁寧・伸びない攻め）
  素材     … 幅の中で下限を押し上げる。品の価値と同じで上限（丁寧に打つ幅も潰れない）
  値段     … 素の値段（get_equipment_price × 0.9）、丁寧は 1.5 倍、好感度で値引き
  主       … Lv から★、★から打てる段、次の値引き
  打ち込み … 帯の区切り、印の往復、出来の平均、仕上がりの値
  得意     … LLM の答えの読み、店の棚からの仮の答え
  言語     … 日本語では原文のまま、英語では lang/en.json の訳（埋め込み・打ち込みのまとめ・既定の呼び名）。
             LLM へ渡す打ち込みのまとめは英語でも原文
"""
import importlib
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MODS_DIR = os.path.join(RUNTIME_DIR, "mods")
# rules.py は画面の原文に印を付けるためにローダの i18n を読む
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import i18n  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def load_rules():
    folder = next(name for name in os.listdir(MODS_DIR) if name.endswith("_blacksmith_overhaul"))
    path = os.path.join(MODS_DIR, folder, "rules.py")
    spec = importlib.util.spec_from_file_location("forge_rules", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load_rules()
cfg = rules.Config()

print("品の控え")
kept = {"first": 40, "name": "鉄の剣", "level": 2, "now": 50}
check("段と名前か値が合えば同じ品", rules.same_item(kept, "鉄の剣", 2, 50) and rules.same_item(kept, "銘つきの剣", 2, 50)
      and rules.same_item(kept, "鉄の剣", 2, 53))
check("段が違えば別の品（id の使い回し）", not rules.same_item(kept, "鉄の剣", 0, 50))
check("名前も値も違えば別の品", not rules.same_item(kept, "革の鎧", 2, 12))
check("控えが無ければ別の品", not rules.same_item(None, "鉄の剣", 0, 40))

print("幅")
base = rules.base_range([100, 110, 120], "rare", 1, False, cfg)
check("rare・1段目は ×1.05 ×1.04", abs(base[0] - 100 * 1.05 * 1.04) < 1e-6 and abs(base[1] - 120 * 1.05 * 1.04) < 1e-6,
      base)
fav = rules.base_range([100, 110, 120], "rare", 1, True, cfg)
check("得意は上端だけ +5%", abs(fav[0] - base[0]) < 1e-6 and abs(fav[1] - base[1] * 1.05) < 1e-6, fav)
check("知らないレア度は common", rules.base_range([100], "weird", 0, False, cfg) == (100.0, 100.0))
check("見本が無ければ None", rules.base_range([], "rare", 1, False, cfg) is None)
lo, hi = rules.way_range((100.0, 140.0), 90, rules.NORMAL, cfg)
check("ふつうは幅の全部", (lo, hi) == (100, 140), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 90, rules.CAREFUL, cfg)
check("丁寧は上の半分", (lo, hi) == (120, 140), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 130, rules.NORMAL, cfg)
check("ふつうは今の値より下にしない", (lo, hi) == (130, 140), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 150, rules.CAREFUL, cfg)
check("今の値が幅より上なら、丁寧も今の値のまま", (lo, hi) == (150, 150), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 130, rules.BOLD, cfg)
check("攻めは上下に 25% 広げ、下がりうる", (lo, hi) == (90, 150) and lo < 130, (lo, hi))
lo, hi = rules.way_range((132.0, 171.0), 120, rules.BOLD, cfg)
check("今の値が幅より下でも、攻めると今より下がりうる", lo < 120 and hi > 171, (lo, hi))
lo, hi = rules.way_range((20.0, 40.0), 3, rules.BOLD, cfg)
check("攻めても 0 より下にしない", lo == 0 and hi == 45, (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 200, rules.BOLD, cfg)
check("攻めても今の値を超えない品は、攻めても下げない", (lo, hi) == (200, 200), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 145, rules.BOLD, cfg)
check("攻めれば今の値を超えうる品は、下がりもする", lo < 145 < hi, (lo, hi))
lo, hi = rules.way_range((100.0, 100.0), 90, rules.BOLD, cfg)
check("見本が散らず今の値より上なら、攻めても下がらない", (lo, hi) == (90, 100), (lo, hi))

print("説明と押せない鍛え方")
check("下がりうる攻めは素の説明", rules.way_note(rules.BOLD, 90, 150, 130) == rules.WAY_NOTES[rules.BOLD])
check("下がらない攻めは説明を替える", rules.way_note(rules.BOLD, 90, 100, 90) == rules.NOTE_BOLD_SAFE)
check("今の値に張り付く幅は「伸びしろが無い」", rules.way_note(rules.CAREFUL, 150, 150, 150) == rules.NOTE_FLAT)
check("ふつうの説明はそのまま", rules.way_note(rules.NORMAL, 100, 140, 90) == rules.WAY_NOTES[rules.NORMAL])
flat = {w: rules.way_range((100.0, 140.0), 200, w, cfg) for w in rules.WAYS}
check("伸びない品はふつうだけ押せる",
      [rules.pointless(w, flat, 200) for w in rules.WAYS] == [rules.SAME_AS_NORMAL, None, rules.FLAT], flat)
same = {w: rules.way_range((100.0, 140.0), 130, w, cfg) for w in rules.WAYS}
check("丁寧の幅がふつうと同じなら押せない", rules.pointless(rules.CAREFUL, same, 130) == rules.SAME_AS_NORMAL, same)
usual = {w: rules.way_range((100.0, 140.0), 90, w, cfg) for w in rules.WAYS}
check("ふだんは3つとも押せる", [rules.pointless(w, usual, 90) for w in rules.WAYS] == [None, None, None], usual)

print("素材")
check("品の価値と同じ素材で上限 30%", rules.material_percent(77, 77, cfg) == 30)
check("価値 45 / 77 で 18%", rules.material_percent(45, 77, cfg) == 18)
check("価値が品より高くても 30% まで", rules.material_percent(200, 50, cfg) == 30)
check("素材なしは 0", rules.material_percent(0, 50, cfg) == 0)
lo, hi = rules.way_range((100.0, 140.0), 90, rules.NORMAL, cfg, material=30)
check("素材で下限を幅の 30% 押し上げる", (lo, hi) == (112, 140), (lo, hi))
lo, hi = rules.way_range((100.0, 140.0), 90, rules.CAREFUL, cfg, material=30)
check("丁寧に打つでも素材で幅が潰れない", lo < hi, (lo, hi))

print("値段")
check("ふつうは get_equipment_price × 0.9", rules.price_of(849, rules.NORMAL, 0) == 764)
check("丁寧は 1.5 倍", rules.price_of(849, rules.CAREFUL, 0) == 1146)
check("攻めはふつうと同じ", rules.price_of(849, rules.BOLD, 0) == 764)
check("好感度 30 で 5% 引き", rules.price_of(849, rules.NORMAL, 30) == round(849 * 0.9 * 0.95))
check("好感度 100 で 15% 引き", rules.discount_percent(100) == 15 and rules.discount_percent(99) == 10)

print("主")
check("Lv 54 は★4", rules.stars_of(54) == 4)
check("Lv が読めなければ★1", rules.stars_of(None) == 1)
check("★3 までは5段、★4 は6段、★5 は7段", [rules.cap_of(s) for s in (1, 3, 4, 5)] == [5, 5, 6, 7])
check("好感度 13 の次の値引きは 30 で 5%", rules.next_discount(13) == (30, 5))
check("好感度 100 なら次は無い", rules.next_discount(120) is None)
check("好感度は 100 まで上げる", rules.affinity_after(99, 2) == 100 and rules.affinity_after(40, 2) == 42)
check("100 より上に居る相手は下げない", rules.affinity_after(130, 2) == 130)

print("打ち込み")
check("中央は会心", rules.zone_of(0.5) == ("会心", 1.0))
check("0.41 は良", rules.zone_of(0.41)[0] == "良")
check("0.25 は並", rules.zone_of(0.25)[0] == "並")
check("端は鈍", rules.zone_of(0.0)[0] == "鈍" and rules.zone_of(1.0)[0] == "鈍")
check("印は往復する", rules.marker_at(0.5, 1.0) == 0.5 and abs(rules.marker_at(1.5, 1.0) - 0.5) < 1e-9
      and rules.marker_at(1.0, 1.0) == 1.0)
check("器用が高いほど印が遅い", rules.sweep_seconds(18) > rules.sweep_seconds(10))
check("出来の平均", abs(rules.quality_of([1.0, 0.75, 0.45]) - (2.2 / 3)) < 1e-9)
check("出来 1 は上端、0 は下端", rules.result_of(100, 140, 1.0) == 140 and rules.result_of(100, 140, 0.0) == 100)
check("揺れても幅の外に出ない", rules.result_of(100, 140, 0.98, 0.05) == 140)
check("打ち込みのまとめ", rules.strike_summary(["会心", "良", "会心"]) == "会心2・良1")

print("得意")
check("呼び名を鍵に", rules.normalize_favorite("片手の武器") == "small_weapon")
check("鍵のまま", rules.normalize_favorite("body_armor") == "body_armor")
check("知らない答えは None", rules.normalize_favorite("なんでも") is None)
check("店の棚で多い細分", rules.fallback_favorite("1", ["long_weapon", "small_weapon", "long_weapon"]) == "long_weapon")
check("棚が空なら主の id から決まる（同じ id は同じ答え）",
      rules.fallback_favorite("44") == rules.fallback_favorite("44") and rules.fallback_favorite("44") in rules.DETAILS)

print("品")
check("武器は攻撃力・防具は防御力", rules.stat_key("weapon") == "攻撃力" and rules.stat_key("wearable") == "防御力")
check("回復薬は鍛えられない", not rules.forgeable({"item_type": "healing_item"}))
check("補正の行に攻撃力と値段を出さない",
      rules.bonus_rows({"item_detail": "x", "攻撃力": 3, "売価": 9, "器用": "+4"}) == ["器用 +4"])

print("品の鍵（英語の世界）")
ja_attrs = {"item_detail": "small_weapon", "攻撃力": 30, "売価": 90, "器用": "+2"}
check("日本語: 今の値を原文の鍵で読む", rules.stat_value(ja_attrs, "攻撃力") == 30)
check("日本語: 原文の鍵へ書く", rules.write_stat(ja_attrs, "攻撃力", 45) == "攻撃力"
      and list(ja_attrs.items()) == [("item_detail", "small_weapon"), ("攻撃力", 45), ("売価", 90), ("器用", "+2")],
      ja_attrs)
rules.drop_prices(ja_attrs)
check("日本語: 値段の欄を外す", list(ja_attrs) == ["item_detail", "攻撃力", "器用"], ja_attrs)
en_attrs = {"item_detail": "small_weapon", "Attack": 30, "DEX": "+2", "Sell Price": 90}
check("英語: 今の値を Attack から読む", rules.stat_value(en_attrs, "攻撃力") == 30)
check("英語: Attack へ書き、原文の鍵を足さない", rules.write_stat(en_attrs, "攻撃力", 45) == "Attack"
      and "攻撃力" not in en_attrs and en_attrs["Attack"] == 45, en_attrs)
rules.drop_prices(en_attrs)
check("英語: Sell Price も外す", list(en_attrs) == ["item_detail", "Attack", "DEX"], en_attrs)
check("英語: 補正の行に Attack と値段を出さない",
      rules.bonus_rows({"item_detail": "x", "Attack": 3, "Sell Price": 9, "Buy price": 4, "DEX": "+4"})
      == ["DEX +4"])
mail = {"item_detail": "body_armor", "Buy Price": 100}
check("英語: 数の無い防具はゲームの綴りで書く（品のほかの鍵に合わせる）",
      rules.write_stat(mail, "防御力", 12) == "Defense" and mail.get("Defense") == 12, mail)
# 前の版が英語の品に原文の鍵を書き足した形
both = {"item_detail": "small_weapon", "Attack": 30, "DEX": "+2", "攻撃力": 45}
check("片付け: 原文の鍵の値（鍛えた後）を読む", rules.stat_value(both, "攻撃力") == 45)
check("片付け: 原文の鍵の値を Attack の位置へ移す", rules.tidy_stat(both, "攻撃力")
      and list(both.items()) == [("item_detail", "small_weapon"), ("Attack", 45), ("DEX", "+2")], both)
check("片付け: 2度目は何もしない", not rules.tidy_stat(both, "攻撃力"))
check("片付け: 日本語の品には何もしない", not rules.tidy_stat({"攻撃力": 3, "売価": 1}, "攻撃力"))
check("片付け: 辞書でなければ何もしない", not rules.tidy_stat(None, "攻撃力"))
both_again = {"item_detail": "small_weapon", "Attack": 30, "攻撃力": 45, "Sell Price": 90}
check("書くときも先に片付ける", rules.write_stat(both_again, "攻撃力", 50) == "Attack"
      and list(both_again.items()) == [("item_detail", "small_weapon"), ("Attack", 50), ("Sell Price", 90)],
      both_again)

print("言語")
# 入口は相対 import で同居のファイルを読むので、パッケージの名前を付け直して読む（ゲームは要らない）
FOLDER = os.path.join(MODS_DIR, next(name for name in os.listdir(MODS_DIR) if name.endswith("_blacksmith_overhaul")))
package = types.ModuleType("forge_pkg")
package.__path__ = [FOLDER]
sys.modules["forge_pkg"] = package
mod = importlib.import_module("forge_pkg.blacksmith_overhaul")
t = mod.t
check("打ち込みのまとめの数え方", rules.strike_counts(["良", "会心", rules.AUTO_NAME, "会心"])
      == [("会心", 2), ("良", 1), (rules.AUTO_NAME, 1)])
check("日本語: 打ち込みのまとめは原文の形", mod.strike_words(["会心", "良", "会心"]) == "会心2・良1")
check("日本語: 埋めた文は原文の形",
      t(mod.DONE_UP, item="剣", stat=t("攻撃力"), before=10, after=12) == "剣を鍛え直した。攻撃力は10から12になった。")
check("日本語: 既定の呼び名は原文", mod.display_name(mod.SMITH_FALLBACK, mod.SMITH_FALLBACK) == "鍛冶屋の主")
check("日本語: 主の一言のプロンプトに書く上限は 60 字", mod.finish_limit() == 60)
ja_prompt = mod.FINISH_PROMPT.format(owner="a", job="b", personality="c", speech="d", profile="e", player="f",
                                     item="g", strikes="h", stat="攻撃力", change="i", limit=mod.finish_limit())
check("日本語: 主の一言のプロンプトの決まりの行は今までと同じ",
      ja_prompt.endswith("決まり: 台詞だけを1〜2文、60字以内で書く。鍵括弧・名前・地の文・数字は書かない。"), ja_prompt)
from instantale_modloader import llm  # noqa: E402
ja_message = [{"role": "user", "content": ja_prompt}]
check("日本語: 言語の指示を足さない", llm.add_language_rule(ja_message) == ja_message)
check("日本語: 主の一言の括弧と句点を外す", mod.clean_finish_line("「いい仕上がりだ。」", "") == "いい仕上がりだ")
check("日本語: 名前の前置きを外す", mod.clean_finish_line("ブラム：大事に使え。", "ブラム") == "大事に使え")
ja_long = "よく打った" * 30
check("日本語: 長い一言も切らない（物語欄にだけ出す）", mod.clean_finish_line(ja_long, "") == ja_long)
languages = types.ModuleType("scripts.languages")
languages.language = "en"
sys.modules["scripts.languages"] = languages
i18n.reset()
try:
    check("英語: 埋めた文", t(mod.DONE_UP, item="Sword", stat=t("攻撃力"), before=10, after=12)
          == "You reforged Sword. Attack went from 10 to 12.", t(mod.DONE_UP))
    check("英語: 鍛え方の名前と説明", (t(rules.WAY_NAMES[rules.CAREFUL]), t(rules.WAY_NOTES[rules.BOLD]))
          == ("Careful", "Aims high. May end up lower"))
    check("英語: 打ち込みのまとめ", mod.strike_words(["会心", "良", "会心"]) == "Perfect ×2, Good ×1",
          mod.strike_words(["会心", "良", "会心"]))
    check("英語: LLM へ渡すまとめは原文のまま", rules.strike_summary(["会心", "良", "会心"]) == "会心2・良1")
    check("英語: 主の台詞の形", t(mod.SAY, name="Bram", line=t(mod.SMITH_CHEER["良"]))
          == 'Bram: "Not bad. Keep going"')
    check("英語: 既定の呼び名だけ訳し、人名はそのまま",
          (mod.display_name(mod.SMITH_FALLBACK, mod.SMITH_FALLBACK), mod.display_name("Bram", mod.SMITH_FALLBACK))
          == ("Blacksmith", "Bram"))
    check("英語: 代金の文（G は訳の中）", t(mod.PAID, fee="764") == "You paid 764G.")
    check("英語: 主の一言のプロンプトに書く上限は英語の値", mod.finish_limit() == 150, mod.finish_limit())
    en_message = llm.add_language_rule([{"role": "user", "content": "x"}])
    check("英語: 主の一言のプロンプトに言語の指示を足す",
          en_message[0]["content"] == "x\n" + llm.language_rule("en"), en_message)
    check("英語: 引用符を外し、文の句点は残す",
          mod.clean_finish_line('"Fine work. Use it well."', "") == "Fine work. Use it well.")
    check("英語: 曲がった引用符と名前の前置きも外す",
          mod.clean_finish_line("Bram: “Not bad.”", "Bram") == "Not bad.")
    long_line = mod.clean_finish_line("word " * 80, "")
    check("英語: 長い一言も切らない（物語欄にだけ出す）", long_line == ("word " * 80).strip(), long_line)
    languages.language = "zh-Hant"
    check("表の無い言語は en の訳", t(rules.DETAIL_NAMES["shield"]) == "Shield")
    # 表に無い言語の上限は英語の値（TECH.md §5.17。前の版は日本語の 60 字だった）
    check("表に無い言語: 主の一言のプロンプトに書く上限は英語の値",
          mod.finish_limit() == 150 and mod.finish_limit("zh-Hant") == 150 and mod.finish_limit("ja") == 60,
          mod.finish_limit())
finally:
    sys.modules.pop("scripts.languages", None)
    i18n.reset()

print("人生の記録")
# 記録の文は世界の言語で選ぶ（日本語の世界は前と同じ日本語の文、ほかは英語の文。前の版は英語の世界にも日本語の文を書いた）
check("人生の記録: 日本語の世界は日本語の文（前と同じ字）",
      mod.record_texts("ja") is None and mod.RECORD_MARK == "〈鍛冶の記録〉"
      and mod.RECORD_TEXT.format(player="P", area="A", place="店", item="剣", stat="攻撃力", before=10, after=12)
      == "PはAの店で剣を鍛え直した（攻撃力 10→12）。")
check("人生の記録: 英語の世界と表に無い言語は英語の文",
      mod.record_texts("en") is mod.RECORD_TEXTS["en"] and mod.record_texts("zh-Hant") is mod.RECORD_TEXTS["en"]
      and mod.record_texts("ru") is mod.RECORD_TEXTS["en"])
en_line = mod.RECORD_TEXTS["en"]["text"].format(player="Rin", area="Ash Town", place="Iron Forge", item="Sword",
                                                stat=t("攻撃力", _lang="en"), before=10, after=12)
check("人生の記録: 英語の文に日本語が残らない",
      en_line == "Rin reforged Sword at Iron Forge in Ash Town (Attack 10→12)."
      and not any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in en_line + mod.RECORD_TEXTS["en"]["mark"]),
      en_line)
from instantale_modloader import npcs  # noqa: E402
_hero = types.SimpleNamespace(life_log=[])
check("人生の記録: ローダの口で足す（ゲームが書く記録と同じ形）",
      npcs.add_life_record(None, _hero, en_line, mark=mod.RECORD_TEXTS["en"]["mark"], start=3, end=3)
      and _hero.life_log == [{"day_start": 3, "day_end": 3, "summarized_count": 0,
                              "content": "〈Smithing log〉" + en_line + "\n"}], _hero.life_log)
with open(os.path.join(FOLDER, "blacksmith_overhaul.py"), encoding="utf-8") as fh:
    _source = fh.read()
check("人生の記録: life_log へ直に足さず、ローダの npcs.add_life_record を使う",
      "npcs.add_life_record(" in _source and "life_log" not in _source.split("def record_life", 1)[1].split("\n    def ", 1)[0])

print("プロンプトの材料")
# 得意と主の一言のプロンプトに入れる人物と店の欄は切らない（`frames.short(x, None)`・`ui.facility_name(..., limit=None)`）
import ast  # noqa: E402

with open(os.path.join(FOLDER, "blacksmith_overhaul.py"), encoding="utf-8") as fh:
    source_tree = ast.parse(fh.read())


def calls_in(function_name, owner, attr):
    found = [node for node in ast.walk(source_tree) if isinstance(node, ast.FunctionDef) and node.name == function_name]
    return [node for fn in found for node in ast.walk(fn)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == attr
            and isinstance(node.func.value, ast.Name) and node.func.value.id == owner]


def is_none(node):
    return isinstance(node, ast.Constant) and node.value is None


for function_name in ("ask_favorite", "finish_line"):
    shorts = calls_in(function_name, "frames", "short")
    check("{}: 材料の欄を切らない".format(function_name),
          shorts and all(len(call.args) == 2 and is_none(call.args[1]) for call in shorts), len(shorts))
names = calls_in("ask_favorite", "ui", "facility_name")
check("ask_favorite: 店の名前を切らない", names and all(
    any(kw.arg == "limit" and is_none(kw.value) for kw in call.keywords) for call in names), len(names))

print("主の立ち絵")
import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as _folder:
    _file = os.path.join(_folder, "face.png")
    open(_file, "wb").close()
    _smith = types.SimpleNamespace(image_src={"face": _file, "fullbody": os.path.join(_folder, "gone.png")})
    check("ファイルが在る絵はパスを返す", mod.image_of(_smith, "face") == _file)
    check("パスがあってもファイルが無ければ None（白い四角を出さない）", mod.image_of(_smith, "fullbody") is None)
check("描かれていない人物は None", mod.image_of(types.SimpleNamespace(image_src={"face": None}), "face") is None
      and mod.image_of(types.SimpleNamespace(image_src=None), "face") is None and mod.image_of(None, "face") is None)

print("ゲームが強化のウィンドウを直に開くとき")
from modkit import BaseCtx  # noqa: E402

with tempfile.TemporaryDirectory() as _folder:
    class Ctx(BaseCtx):
        generation = "test"
        out_dir = state_dir = _folder
        mod_dir = FOLDER

        def logger(self, _name):
            return self.logs.append

        def superseded(self):
            return False

    ctx = Ctx()
    _kept = {name: getattr(mod.ui, name) for name in ("facility_type_of", "current_facility", "facility_owner", "find_hud")}
    _toggle_open = mod.panels.Toggle.open
    opened = []
    try:
        mod.panels.Toggle.open = lambda _self, app_, _make: opened.append(app_) or True
        mod.apply(ctx)
        toggle = ctx.hooks[mod.GAME_WINDOW_TARGET]
        calls = []

        def game(app, *args):
            calls.append(args)
            return "game"

        here = {"type": mod.BLACKSMITH_TYPE}
        owner = types.SimpleNamespace(name="ブラム", experience_level=10, image_src=None, relationship=None, config={})
        mod.ui.current_facility = lambda _app: types.SimpleNamespace(id="1", name="店")
        mod.ui.facility_type_of = lambda _facility: here["type"]
        mod.ui.facility_owner = lambda _app, _facility: ("7", owner)
        app = types.SimpleNamespace(is_popup_window_opened=False)
        hud = types.SimpleNamespace(visible_reinforcement_inventory_data={"TorF": False})
        mod.ui.find_hud = lambda _app: hud
        got = toggle(game, app, 0.01)
        check("鍛冶屋で開くときは、ゲームのウィンドウを出さず鍛冶場を開く",
              got is None and calls == [] and opened == [app] and ctx.errors == [], (got, calls, opened, ctx.errors))
        app.is_popup_window_opened = True
        hud.visible_reinforcement_inventory_data = {"TorF": True, "inventory": {}}
        check("閉じるときはゲームの処理のまま", toggle(game, app) == "game" and calls == [()] and len(opened) == 1, calls)
        hud.visible_reinforcement_inventory_data = {"TorF": False, "inventory": {}}
        check("ほかのウィンドウの印が立ったまま残っていても、開くときは鍛冶場を開く",
              toggle(game, app, 0.01) is None and calls == [()] and len(opened) == 2, (calls, opened))
        app.is_popup_window_opened = False
        opened.pop()
        here["type"] = "general_store"
        check("鍛冶屋でなければゲームの処理のまま", toggle(game, app, 0.01) == "game" and len(opened) == 1, calls)
    finally:
        mod.panels.Toggle.open = _toggle_open
        for name, fn in _kept.items():
            setattr(mod.ui, name, fn)

print()
if failures:
    print("{} failure(s)".format(len(failures)))
    sys.exit(1)
print("all ok")
