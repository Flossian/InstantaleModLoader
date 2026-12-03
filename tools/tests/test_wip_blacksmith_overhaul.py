# -*- coding: utf-8 -*-
"""927_blacksmith_overhaul（開発中）の規則（`rules.py`）をゲーム抜きで通す。

    python tools/tests/test_wip_blacksmith_overhaul.py

  幅       … レア度の倍率・段の割増・得意の上端。丁寧は上の半分、丁寧とふつうは今の値より下にしない、攻めは広げ、
             下限は今の値より下（0 まで。攻めても今の値を超えない品は下げない）
  説明     … 鍛え方の札の説明の替え方、払っても意味の無い鍛え方（ふつうと同じ丁寧・伸びない攻め）
  素材     … 幅の中で下限を押し上げる。品の価値と同じで上限（丁寧に打つ幅も潰れない）
  値段     … 素の値段（get_equipment_price × 0.9）、丁寧は 1.5 倍、好感度で値引き
  主       … Lv から★、★から打てる段、次の値引き
  打ち込み … 帯の区切り、印の往復、出来の平均、仕上がりの値
  得意     … LLM の答えの読み、店の棚からの仮の答え
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODS_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime", "mods"))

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
sword, armor = object(), object()
worn = rules.worn_ids({"weapon": "12", "wearable": armor, "a": True, "b": None, "c": "999"}, {"12": sword, "13": armor})
check("装備中: ロード直後の id の文字列は持ち物から引き当てる", worn == {id(sword), id(armor)}, worn)
check("装備中: 辞書でなければ空", rules.worn_ids(None, {"12": sword}) == set())

print()
if failures:
    print("{} failure(s)".format(len(failures)))
    sys.exit(1)
print("all ok")
