# -*- coding: utf-8 -*-
"""352_craft_overhaul の規則（`rules.py`）をゲーム抜きで通す。

    python tools/tests/test_craft_overhaul.py

  素材     … 素材のレベルは、いちばん高い価値 ＋ ほかの 5%。品ごとに効く分と、品を足したときに増える分
  案の数   … 器用と知力の平均で2つか3つ
  到達点   … 腕（器用と知力の平均 ＋ 熟練）× レベル係数 を、武器の強さの表でレベルに直す
  相性     … 活きる順から ◎○△ を付ける。割合はいちばん価値の高い品が重い
  幅       … 伸び × 方向の倍率。大胆だけ素材のレベルを割る。到達点を超えた素材は伸びない。道具は下限を押し上げる
  熟練     … 伸びが出た回は進み、出ない回は3回に1回。★に上がる回数
  レア度   … 堅実は土台、標準は最高、大胆は最高より上
  返事     … 使えない案を落とす。堅実・標準は土台の種類に戻す。残る物の読み
  絵       … 生成の細分を絵のフォルダ名に直す。絵のパスの組み方。案の品の大きさ。案を使い回す鍵
  置き場   … 品を持ち物と同じ大きさで詰める。素材は4つまでで、置き場に収まる限り
  言語     … 日本語では原文のまま、英語では lang/en.json の訳（埋め込み・種類の行・見込みの行）。
             品の属性の鍵はゲームの表で引く。LLM へ渡す呼び名は英語でも原文
  選ぶ     … 案を選んだとき、替わるのは行・下の欄・「これを作る」・相性の印だけ。案の中身が違えば替えずに偽を返す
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
    folder = next(name for name in os.listdir(MODS_DIR) if name.endswith("_craft_overhaul"))
    path = os.path.join(MODS_DIR, folder, "rules.py")
    spec = importlib.util.spec_from_file_location("craft_rules", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load_rules()
cfg = rules.Config()
TYPES = {"weapon": ("small", "medium", "large", "long", "throwable"),
         "wearable": ("headgear", "body_armor", "gauntlets"),
         "healing_item": ("potion", "medicine"),
         "material": ("metal", "scrap", "other_material")}

print("素材")
check("2つ: 45 と 33 で 46.65", abs(rules.material_level([33, 45]) - 46.65) < 1e-9, rules.material_level([33, 45]))
check("1つはそのまま", rules.material_level([63]) == 63.0)
check("空は 0", rules.material_level([]) == 0.0)
check("読めない価値は数えない", rules.material_level([40, None, "x"]) == 40.0)
check("いちばん高い1つがそのまま、ほかは 5%", rules.shares([20, 40, 60]) == [1.0, 2.0, 60.0])
check("足すと素材のレベルと同じ", abs(sum(rules.shares([35, 8, 12])) - rules.material_level([35, 8, 12])) < 1e-9)
check("同じ価値なら先の品がそのまま", rules.shares([40, 40]) == [40.0, 2.0])
check("読めない価値は 0", rules.shares([40, None]) == [40.0, 0.0])
check("空は空", rules.shares([]) == [])
check("低い品を足すと 5% だけ増える", abs(rules.added_by([40], 20) - 1.0) < 1e-9)
check("いちばん高い品を足すと、前の品が 5% に下がる", abs(rules.added_by([20], 40) - (40 + 1 - 20)) < 1e-9)
check("読めない価値は増やさない", rules.added_by([40], None) == 0.0)

print("案の数")
check("平均 12 未満は2つ", rules.card_count(10, 13, cfg) == 2)
check("平均 12 以上は3つ", rules.card_count(12, 12, cfg) == 3)
check("2つなら堅実と標準", rules.slants_for(2) == (rules.SAFE, rules.KEEN))
check("3つなら大胆まで", rules.slants_for(3) == rules.SLANTS)

print("到達点")
TABLE = {level: level * 4.3 for level in range(1, 77)}          # 武器の強さはレベル1あたり 4.3 前後（GAME.md §2.13.2）
check("腕は平均 × レベル係数", rules.arm(27, 16, 0, 16.4) == 21.5 * 16.4)
check("熟練の★ひとつは能力値 2 つ分", rules.arm(11, 11, 5, 1.0) == 21.0)
check("Lv77・平均 11 は 37", rules.reach(rules.arm(11, 11, 0, 16.4), TABLE) == 37, rules.reach(rules.arm(11, 11, 0, 16.4), TABLE))
check("同じ主人公が★5 で 72", rules.reach(rules.arm(11, 11, 5, 16.4), TABLE) == 72, rules.reach(rules.arm(11, 11, 5, 16.4), TABLE))
check("Lv77・平均 30 は 76 で止まる", rules.reach(rules.arm(30, 30, 5, 16.4), TABLE) == 76)
check("腕が足りなくても 1 より下がらない", rules.reach(0.5, TABLE) == 1)
NOISY = {level: level * 4.3 * (1.1 if level % 2 else 0.9) for level in range(1, 77)}
smooth = rules.smooth_table(NOISY)
check("散った見本を直線に均す", all(smooth[level] < smooth[level + 1] for level in range(1, 76))
      and abs(smooth[40] - 40 * 4.3) < 4, smooth[40])
check("均した表なら、散りで到達点がほとんど動かない",
      abs(rules.reach(310, smooth) - rules.reach(310, TABLE)) <= 1, rules.reach(310, smooth))
check("見本が1つなら均さない", rules.smooth_table({5: 20}) == {5: 20})

print("相性")
check("1位が ◎、最下位が △、間が ○", rules.marks_of([2, 3, 1], 3) == ["△", "◎", "○"])
check("品が1つなら ○", rules.marks_of([1], 1) == ["○"])
check("2つなら ◎ と △", rules.marks_of([2, 1], 2) == ["△", "◎"])
check("並びに無い品は後ろへ付ける", rules.marks_of([3], 3) == ["○", "△", "◎"])
check("読めない並びは番号の順", rules.marks_of(None, 3) == ["◎", "○", "△"]
      and rules.marks_of(["x", 9, 0], 2) == ["◎", "△"])
check("同じ番号は1回だけ数える", rules.marks_of([2, 2, 1, 3], 3) == ["○", "◎", "△"])
check("品が無ければ空", rules.marks_of([1], 0) == [])
check("非数・無限大の番号は読み飛ばす", rules.marks_of(["nan", float("inf"), "-inf", 2], 2) == ["△", "◎"]
      and rules.whole("NaN") is None and rules.whole("3") == 3)
check("いちばん価値の高い品が ◎ なら割合が高い",
      abs(rules.rate_of(["◎", "△"], [35, 8]) - 0.52) < 1e-9 and abs(rules.rate_of(["△", "◎"], [35, 8]) - 0.28) < 1e-9)
check("1つだけなら ○ の割合", rules.rate_of(["○"], [35]) == 0.4)
check("案を出す前は、付き方の下から上まで", [round(v, 2) for v in rules.rate_bounds([35, 8])] == [0.28, 0.52])
check("品が1つなら幅が無い", rules.rate_bounds([35]) == (0.4, 0.4))

print("幅")
# 素材のレベル 35・到達点 83 → 伸びの余地 48
keen = rules.gain_range(35, 83, 0.5, 0.5, rules.KEEN)
check("標準は伸びの 0.8〜1.2 倍", keen == (54, 64), keen)
safe = rules.gain_range(35, 83, 0.5, 0.5, rules.SAFE)
check("堅実は標準の幅の中", keen[0] < safe[0] <= safe[1] < keen[1], safe)
bold = rules.gain_range(35, 83, 0.5, 0.5, rules.BOLD)
check("大胆は素材のレベルを割り、標準より上まで届く", bold[0] < 35 and bold[1] > keen[1], bold)
check("堅実と標準は素材のレベルを割らない", safe[0] >= 35 and keen[0] >= 35)
wide = rules.gain_range(35, 83, 0.28, 0.52, rules.BOLD)
check("割合に幅があるとき、大胆の下は高い割合で出す", wide[0] == int(round(35 + 48 * 0.52 * -0.2)), wide)
check("到達点を超えた素材は伸びない", rules.gain_range(80, 76, 0.6, 0.6, rules.KEEN) == (80, 80)
      and rules.gain_range(80, 76, 0.6, 0.6, rules.SAFE) == (80, 80))
check("そのとき大胆だけ上下に振れる", rules.gain_range(80, 76, 0.6, 0.6, rules.BOLD) == (78, 82))
check("ほかの品の分は到達点までしか足さない", rules.material_level([72, 70], 73) == 73.0
      and rules.material_level([45, 33], 73) == rules.material_level([45, 33]))
check("到達点より上の品は、品を足しても上がらない", rules.material_level([80, 11], 76) == 80.0
      and rules.material_level([80, 76, 76, 76, 76], 76) == 80.0
      and rules.gain_range(rules.material_level([80, 11], 76), 76, 0.6, 0.6, rules.KEEN) == (80, 80))
check("到達点に届いた品に品を足して作り直しても、到達点のまま",
      rules.gain_range(rules.material_level([76, 76, 76], 76), 76, 0.6, 0.6, rules.SAFE) == (76, 76))
check("止まった分は、足したときに増える分にも出る", rules.added_by([72], 70, 73) == 1.0 and rules.added_by([80], 70, 76) == 0.0)
check("幅は 1 より下がらない", rules.gain_range(1, 40, 0.6, 0.6, rules.BOLD)[0] >= 1)
check("道具は下限を押し上げる", rules.gain_range(35, 83, 0.5, 0.5, rules.KEEN, lift=30) == (57, 64))
check("道具は上限を動かさない", rules.gain_range(35, 83, 0.5, 0.5, rules.BOLD, lift=30)[1] == bold[1])
# 案を出す前の見込みは、割合の幅の中のどの案の札より下限が高くならず、上限が低くならない
for slant in (rules.SAFE, rules.KEEN, rules.BOLD):
    for lift in (0, 10, 30):
        span = rules.gain_range(34, 76, 0.28, 0.52, slant, lift=lift)
        cards = [rules.gain_range(34, 76, r / 100.0, r / 100.0, slant, lift=lift) for r in range(28, 53)]
        check("道具ありの見込みの下限は案の札の下限以下（{} 押し上げ {}）".format(slant, lift),
              span[0] <= min(c[0] for c in cards) and span[1] >= max(c[1] for c in cards), (span, cards[0], cards[-1]))
check("作り直すと到達点に近づいて止まる",
      [rules.gain_range(v, 60, 0.6, 0.6, rules.KEEN)[1] <= 60 + 6 for v in (10, 40, 52, 57, 59)] == [True] * 5
      and rules.gain_range(60, 60, 0.6, 0.6, rules.KEEN) == (60, 60))
check("道具の価値が素材のレベル以上で上限", rules.tool_lift(80, 60, cfg) == 30)
check("道具の価値が半分なら半分", rules.tool_lift(30, 60, cfg) == 15)
check("道具が無ければ 0", rules.tool_lift(0, 60, cfg) == 0)
check("幅の下端・上端・まん中", (rules.pick_value(50, 60, 0), rules.pick_value(50, 60, 1),
                          rules.pick_value(50, 60, 0.5)) == (50, 60, 55))
check("装備の見込みはレア度の倍率が掛かる", rules.stat_range([100, 110], [120, 130], "mythic") == (144, 187))
check("見本が無ければ見込みを出さない", rules.stat_range([], [120], "common") is None)

print("残る物")
# ゲームの表の形: 装備の値段はほかの種別のちょうど5倍、レベルへの換算はその逆（実機の値。価値 55 で 2238 と 447）
OTHER = {20: 94.0, 30: 169.0, 45: 350.0, 55: 447.0, 57: 479.0, 76: 929.0, 4: 18.8, 9: 33.8, 15: 70.0, 19: 89.4, 32: 185.8}


def price_of(item_type, value):
    return OTHER[value] * (5 if rules.is_equipment(item_type) else 1)


def level_of(item_type, price):
    table = {v: p * (5 if rules.is_equipment(item_type) else 1) for v, p in OTHER.items()}
    return max([v for v, p in table.items() if p <= price + 1e-9] or [1])


check("値段はいつも素材の表で引く（装備の表で引くと、できた品と同じ価値に戻る）",
      rules.byproduct_value(55, price_of, level_of) == 19 and level_of(rules.MATERIAL, price_of("weapon", 55) / 5) == 55)
check("素材を作った回の数は前と同じ（価値 57 で 20）", rules.byproduct_value(57, price_of, level_of) == 20)
check("値段が読めなければ None", rules.byproduct_value(55, lambda t, v: None, level_of) is None)

print("熟練")
check("★に上がる回数は 3・8・15・25・40",
      [rules.stars_of(n) for n in (0, 2, 3, 7, 8, 15, 25, 39, 40, 99)] == [0, 0, 1, 1, 2, 3, 4, 4, 5, 5])
check("次の★までの回数", rules.to_next(0) == 3 and rules.to_next(3) == 5 and rules.to_next(40) is None)
check("次の★までの進みは、その段の中で数える",
      [rules.skill_progress(n) for n in (0, 1, 3, 7, 24, 40, 99)] == [(0, 3), (1, 3), (0, 5), (4, 5), (9, 10), (1, 1), (1, 1)])
record = rules.new_skill()
rules.skill_after(record, True)
check("伸びが出た回は1つ進む", record == {"count": 1, "idle": 0}, record)
rules.skill_after(record, False)
rules.skill_after(record, False)
check("伸びが出ない回は進まない", record == {"count": 1, "idle": 2}, record)
rules.skill_after(record, False)
check("3回目で1つ進む", record == {"count": 2, "idle": 0}, record)
check("壊れた記録は 0 から数える", rules.skill_after({"count": "x"}, True) == {"count": 1, "idle": 0}
      and rules.skill_count(None) == 0)

print("レア度")
check("堅実は土台", rules.card_rarity(rules.SAFE, "rare", ["legendary"], cfg) == "rare")
check("堅実で土台が無ければ、素材の最高より1つ下", rules.card_rarity(rules.SAFE, None, ["epic", "common"], cfg) == "magical")
check("標準は置いた品の最高", rules.card_rarity(rules.KEEN, "rare", ["legendary", "common"], cfg) == "legendary")
check("標準は土台が最高なら土台", rules.card_rarity(rules.KEEN, "mythic", ["rare"], cfg) == "mythic")
check("大胆は最高より1つ上", rules.card_rarity(rules.BOLD, "rare", ["epic"], cfg) == "legendary")
check("大胆は mythic で止まる", rules.card_rarity(rules.BOLD, "mythic", ["rare"], cfg) == "mythic")
check("素材が無いときは common から", rules.card_rarity(rules.KEEN, None, [], cfg) == "common")

print("返事")
raw = {"candidates": [
    {"slant": "safe", "item_name": "霧の剣", "description": "説明", "item_appearance": "A sword.",
     "item_type": "wearable", "sub_type": "gauntlets", "method": "鱗を埋める",
     "byproduct_name": "削り屑", "byproduct_description": "屑", "byproduct_appearance": "Dust.",
     "byproduct_sub_type": "metal"},
    {"slant": "keen", "item_name": "", "description": "", "item_appearance": "x", "item_type": "weapon",
     "sub_type": "small", "method": "", "byproduct_name": "", "byproduct_description": "",
     "byproduct_appearance": "", "byproduct_sub_type": ""},
    {"slant": "bold", "item_name": "霧の胸甲", "description": "説明", "item_appearance": "A cuirass.",
     "item_type": "wearable", "sub_type": "nothing", "method": "溶かす",
     "byproduct_name": "柄", "byproduct_description": "", "byproduct_appearance": "A hilt.",
     "byproduct_sub_type": "unknown"},
    {"slant": "bold", "item_name": "二つ目", "description": "", "item_appearance": "x", "item_type": "weapon",
     "sub_type": "small", "method": "", "byproduct_name": "", "byproduct_description": "",
     "byproduct_appearance": "", "byproduct_sub_type": ""}]}
cards = rules.tidy_candidates(raw, rules.SLANTS, TYPES, {"item_type": "weapon", "sub_type": "small"})
check("名前の無い案は落とす", rules.KEEN not in cards)
check("堅実は土台の種類に戻す", cards[rules.SAFE]["item_type"] == "weapon" and cards[rules.SAFE]["sub_type"] == "small")
check("大胆は種類を変えてよい", cards[rules.BOLD]["item_type"] == "wearable")
check("知らない細分は種類の最初の細分", cards[rules.BOLD]["sub_type"] == "headgear")
check("同じ方向の2つ目は捨てる", cards[rules.BOLD]["name"] == "霧の胸甲")
check("残る物を読む", cards[rules.SAFE]["byproduct"] == {"name": "削り屑", "description": "屑", "appearance": "Dust.",
                                                 "sub_type": "metal"})
check("残る物の知らない細分は other_material", cards[rules.BOLD]["byproduct"]["sub_type"] == "other_material")
check("活きる順が無ければ空の並び", cards[rules.SAFE]["order"] == [])
ordered = rules.tidy_candidates({"candidates": [dict(raw["candidates"][0], use_order=[2, "x", 1])]}, rules.SLANTS, TYPES)
check("活きる順は読める番号だけ残す", ordered[rules.SAFE]["order"] == [2, 1], ordered[rules.SAFE]["order"])
odd = rules.tidy_candidates({"candidates": [dict(raw["candidates"][0], use_order=["NaN", "inf", 1.0])]}, rules.SLANTS, TYPES)
check("活きる順の非数・無限大は落とす", odd[rules.SAFE]["order"] == [1], odd[rules.SAFE]["order"])
check("読めない返事は空", rules.tidy_candidates(None, rules.SLANTS, TYPES) == {}
      and rules.tidy_candidates({"candidates": "x"}, rules.SLANTS, TYPES) == {})
no_base = rules.tidy_candidates(raw, rules.SLANTS, TYPES)
check("土台が無ければ返事の種類のまま", no_base[rules.SAFE]["item_type"] == "wearable")
unknown = rules.tidy_candidates({"candidates": [dict(raw["candidates"][0], item_type="vehicle")]}, rules.SLANTS, TYPES)
check("知らない種類の案は落とす", unknown == {})
only = rules.tidy_candidates(raw, rules.SLANTS, TYPES, None, materials_only=True)
check("素材だけなら堅実の案は素材", only[rules.SAFE]["item_type"] == "material"
      and only[rules.SAFE]["sub_type"] == "other_material")
check("素材だけでも大胆は返事の種類のまま", only[rules.BOLD]["item_type"] == "wearable")
kept = rules.tidy_candidates({"candidates": [dict(raw["candidates"][0], item_type="material", sub_type="metal")]},
                             rules.SLANTS, TYPES, None, materials_only=True)
check("素材だけで、返事が素材の細分ならそのまま", kept[rules.SAFE]["sub_type"] == "metal")
with_base = rules.tidy_candidates(raw, rules.SLANTS, TYPES, {"item_type": "weapon", "sub_type": "small"},
                                  materials_only=True)
check("土台があれば土台の種類が先", with_base[rules.SAFE]["item_type"] == "weapon")
by_order = rules.tidy_candidates({"candidates": [dict(raw["candidates"][0], slant="堅実")]}, rules.SLANTS, TYPES)
check("方向の名前が読めなければ並び順で決める", rules.SAFE in by_order)
long_card = dict(raw["candidates"][0], item_name="N" * 90, description="D" * 600, method="M" * 200,
                 byproduct_name="B" * 90, byproduct_description="E" * 600)
ja_cut = rules.tidy_candidates({"candidates": [long_card]}, rules.SLANTS, TYPES)[rules.SAFE]
check("日本語の字数で切る（今までと同じ 40・200）",
      (len(ja_cut["name"]), len(ja_cut["description"]),
       len(ja_cut["byproduct"]["name"]), len(ja_cut["byproduct"]["description"])) == (40, 200, 40, 200), ja_cut)
check("作り方は切らない（画面の札が幅で詰める）", ja_cut["method"] == "M" * 200, ja_cut["method"])
en_cut = rules.tidy_candidates({"candidates": [long_card]}, rules.SLANTS, TYPES, cuts=rules.IDEA_CUTS["en"])[rules.SAFE]
check("英語の字数で切る（80・500）",
      (len(en_cut["name"]), len(en_cut["description"]),
       len(en_cut["byproduct"]["name"]), len(en_cut["byproduct"]["description"])) == (80, 500, 80, 500), en_cut)
check("英語でも作り方は切らない", en_cut["method"] == "M" * 200, en_cut["method"])

print("絵と組み合わせ")
check("武器の細分は _weapon を付ける", rules.image_folder("weapon", "small") == "small_weapon")
check("herb は plant", rules.image_folder("healing_item", "herb") == "plant")
check("ほかはそのまま", rules.image_folder("wearable", "gauntlets") == "gauntlets")
check("細分が無ければ None", rules.image_folder("weapon", None) is None)
check("絵のパス", rules.image_path("small_weapon", "k1") == "Assets/images/item_candidates_dark/small_weapon/k1.png")
check("鍵が無ければ None", rules.image_path("small_weapon", None) is None and rules.image_path(None, "k") is None)
check("中型の武器は 1×2、長物は 1×4", rules.cells_of("weapon", "medium") == (1, 2)
      and rules.cells_of("weapon", "long") == (1, 4))
check("鎧と盾は 2×2", rules.cells_of("wearable", "body_armor") == (2, 2) and rules.cells_of("wearable", "shield") == (2, 2))
check("ほかは 1×1", rules.cells_of("weapon", "small") == (1, 1) and rules.cells_of("material", "metal") == (1, 1))
check("どの大きさも絵の置き場に収まる", all(w <= rules.WELL_CELLS[0] and h <= rules.WELL_CELLS[1]
                                     for w, h in rules.CELLS.values()))
sword = {"name": "剣", "item_type": "weapon", "value": 30, "rarity": "rare", "description": "d"}
check("品の印は、同じ鍵でも中身が違えば別", rules.item_sign("item_10", sword)
      != rules.item_sign("item_10", dict(sword, name="盾")))
check("品の印は、同じ鍵と同じ中身なら同じ", rules.item_sign("item_10", sword) == rules.item_sign("item_10", dict(sword)))
check("相性の鍵は入力文と道具によらない", rules.items_key("a", ["c", "b"]) == rules.items_key("a", ["b", "c"])
      and rules.items_key(None, ["b"]) != rules.items_key("b", []))
check("組み合わせの鍵は素材の順によらない", rules.combo_key("a", ["c", "b"], None, " x  y ")
      == rules.combo_key("a", ["b", "c"], "", "x y"))

print("置き場")
check("置いた順に、上の段の左から", rules.pack([(1, 1), (1, 1), (2, 2)], 4, 4) == [(0, 0), (1, 0), (2, 0)])
check("縦に長い品の隣に次の品", rules.pack([(1, 4), (2, 2), (1, 1)], 4, 4) == [(0, 0), (1, 0), (3, 0)])
check("入らなければ None", rules.pack([(2, 2), (2, 2), (2, 2), (2, 2), (1, 1)], 4, 4) is None)
check("置き場より大きい品は None", rules.pack([(2, 2)], 1, 2) is None)
check("空は空", rules.pack([], 4, 4) == [])
check("土台はどの大きさの品も1つ", all(rules.fits("base", [size]) for size in list(rules.CELLS.values()) + [(1, 1)]))
check("土台に2つは入らない", not rules.fits("base", [(1, 1), (1, 1)]))
check("素材は4つまで", rules.fits("material", [(1, 1)] * 4) and not rules.fits("material", [(1, 1)] * 5))
check("素材は 2×2 を4つまで", rules.fits("material", [(2, 2)] * 4))
check("素材は長物4つも入る", rules.fits("material", [(1, 4)] * 4))
check("道具は 1×2 まで", rules.fits("tool", [(1, 2)]) and not rules.fits("tool", [(2, 2)]))
check("離したマスは、はみ出さない位置へ寄せる", rules.clamp_spot((3, 3), (2, 2), 4, 4) == (2, 2))
check("離したマスが収まればそのまま", rules.clamp_spot((1, 2), (1, 1), 4, 4) == (1, 2))
check("負のマスは 0 へ", rules.clamp_spot((-1, -2), (1, 1), 4, 4) == (0, 0))
check("置きたい位置を守る", rules.arrange([((1, 1), (3, 3)), ((2, 2), (0, 1))], 4, 4) == [(3, 3), (0, 1)])
check("位置の無い品は上の段の左から", rules.arrange([((1, 1), (0, 0)), ((1, 1), None)], 4, 4) == [(0, 0), (1, 0)])
check("重なった品は空きへ回す", rules.arrange([((2, 2), (0, 0)), ((1, 1), (1, 1))], 4, 4) == [(0, 0), (2, 0)])
check("はみ出す位置は空きへ回す", rules.arrange([((2, 2), (3, 3))], 4, 4) == [(0, 0)])
check("位置を守ると入らなくなる品は None", rules.arrange([((2, 2), (1, 1)), ((4, 4), None)], 4, 4) is None)
check("位置の無い並びは pack と同じ",
      rules.arrange([((1, 4), None), ((2, 2), None), ((1, 1), None)], 4, 4) == rules.pack([(1, 4), (2, 2), (1, 1)], 4, 4))
check("空は空", rules.arrange([], 4, 4) == [])
check("方向の名前", rules.SLANT_NAMES == {rules.SAFE: "堅実", rules.KEEN: "標準", rules.BOLD: "大胆"})
sword, armor = object(), object()
worn = rules.worn_ids({"weapon": "12", "wearable": armor, "a": True, "b": None, "c": "999"}, {"12": sword, "13": armor})
check("身に着けている品: ロード直後の id の文字列は持ち物から引き当てる", worn == {id(sword), id(armor)}, worn)
check("身に着けている品: 辞書でなければ空", rules.worn_ids(None, {"12": sword}) == set())

print("言語")
# 入口は相対 import で同居のファイルを読むので、パッケージの名前を付け直して読む（ゲームは要らない）
FOLDER = os.path.join(MODS_DIR, next(name for name in os.listdir(MODS_DIR) if name.endswith("_craft_overhaul")))
package = types.ModuleType("craft_pkg")
package.__path__ = [FOLDER]
sys.modules["craft_pkg"] = package
mod = importlib.import_module("craft_pkg.craft_overhaul")
win = importlib.import_module("craft_pkg.window")
t = mod.t
STAT = {"label": "攻撃力", "lo": 40, "hi": 52, "now": None}
check("日本語: 種類の行は原文の形", mod.kind_text("rare", "weapon") == "rare・武器" and mod.kind_text(None, "odd") == "common・odd")
check("日本語: 見込みの行は原文の形", mod.stat_text(STAT) == "攻撃力 40〜52"
      and mod.stat_text(dict(STAT, now=38)) == "攻撃力 38 → 40〜52")
check("日本語: 埋めた文は原文の形", t(mod.MADE_WITH, name="霧の剣", left="削り屑") == "霧の剣を作った。削り屑が残った。"
      and t(mod.SUBTITLE, dex=12, int=14) == "器用 12・知力 14・熟練 ")
check("日本語: 画面の見出しと札は原文", (t(win.TOP_CHANGE, before=40, after=42), t(win.ROLE_TITLES["base"]))
      == ("　40 → 42", "土台"))
check("日本語: 入力文の上限は今までと同じ 200 字", mod.request_text_limit() == 200, mod.request_text_limit())
# 表に無い言語は英語の値（TECH.md §5.17。前の版は日本語の値だった）
check("表に無い言語: 入力文の上限と字数は英語の値", mod.request_text_limit("zh-Hant") == 500
      and mod.idea_cuts("zh-Hant") == rules.IDEA_CUTS["en"] and mod.idea_cuts() == rules.IDEA_CUTS["ja"],
      (mod.request_text_limit("zh-Hant"), mod.idea_cuts("zh-Hant")))
ja_idea = mod.idea_prompt("S", "safe", "T", "M")
check("日本語: 案のプロンプトの言語と字数の行は今までと同じ",
      "- item_name: 日本語の品の名前。12字以内。置かれた品と同じ名前にしない。\n" in ja_idea
      and "- description: 品の説明を日本語で1〜2文。出来上がった品そのものを書く" in ja_idea
      and "は method に書き、ここには書かない。" in ja_idea
      and "- method: どう作るかを日本語で1文、20字以内。\n" in ja_idea
      and "- byproduct_name: 作った後に残る物（削り屑・取り換えた部品など）の日本語の名前。残らなければ空の文字列。\n" in ja_idea
      and "- byproduct_description: 残る物の説明を日本語で1文。残らなければ空の文字列。\n" in ja_idea
      and "{" not in ja_idea, ja_idea)
check("日本語: 値段の鍵と細分は行に出さない",
      mod.is_hidden_attribute("売価") and mod.is_hidden_attribute("item_detail") and not mod.is_hidden_attribute("攻撃力"))
check("英語の世界の値段の鍵も行に出さない",
      mod.is_hidden_attribute("Sell Price") and mod.is_hidden_attribute("Buy price") and not mod.is_hidden_attribute("Attack"))
languages = types.ModuleType("scripts.languages")
languages.language = "ja"
languages.tr = lambda text: {"攻撃力": "Attack"}.get(text, text) if languages.language == "en" else text
sys.modules["scripts.languages"] = languages
i18n.reset()
try:
    with i18n.override("en"):
        languages.language = "en"
        check("英語: 種類の行", mod.kind_text("rare", "weapon") == "rare, Weapon", mod.kind_text("rare", "weapon"))
        check("英語: 表に無い種別は種別の名前のまま", mod.type_name("odd") == "odd" and mod.type_name(None) == "")
        check("英語: 見込みの行（数の名前はゲームの表）", mod.stat_text(dict(STAT, now=38)) == "Attack 38 → 40–52",
              mod.stat_text(dict(STAT, now=38)))
        check("英語: 作った文", t(mod.MADE_WITH, name="Mist Blade", left="Shavings")
              == "You crafted Mist Blade. Shavings was left over.")
        check("英語: 見出しの行", t(mod.SUBTITLE, dex=12, int=14) == "Dex 12, Int 14, Skill ")
        check("英語: 案の方向と値の名前", (t(rules.SLANT_NAMES[rules.BOLD]), t(rules.VALUE_LABEL)) == ("Bold", "Value"))
        check("英語: 画面の札", (t(win.ROLE_TITLES["tool"]), t(win.TOP_TICK, top=60), t(win.TOP_CHANGE, before=40, after=42))
              == ("Tool", "Ceiling 60", "  40 → 42"))
        check("英語: LLM へ渡す呼び名は原文のまま", mod.ROLE_NAMES["material"] == "素材" and mod.NO_TEXT == "特になし")
        en_idea = mod.idea_prompt("S", "safe", "T", "M")
        check("英語: 案のプロンプトは英語で書かせ、英語の字数の上限",
              "- item_name: 英語の品の名前。28字以内。" in en_idea and "- method: どう作るかを英語で1文、50字以内。" in en_idea
              and "日本語" not in en_idea, en_idea)
        check("英語: 案の文を切る字数は英語の値", mod.idea_cuts() == rules.IDEA_CUTS["en"])
        check("英語: 入力文の上限は英語の値", mod.request_text_limit() == 500, mod.request_text_limit())
finally:
    sys.modules.pop("scripts.languages", None)
    i18n.reset()

print("プロンプトの材料")
# 置いた品の説明はプロンプトの材料なので切らない（`item_line` の `frames.short(x, None)`）
import ast  # noqa: E402

with open(os.path.join(FOLDER, "craft_overhaul.py"), encoding="utf-8") as fh:
    source_tree = ast.parse(fh.read())
item_lines = [node for node in ast.walk(source_tree) if isinstance(node, ast.FunctionDef) and node.name == "item_line"]
shorts = [node for fn in item_lines for node in ast.walk(fn)
          if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "short"]
check("置いた品の説明を切らない", shorts and all(
    len(call.args) == 2 and isinstance(call.args[1], ast.Constant) and call.args[1].value is None for call in shorts),
    len(shorts))

print("案を選ぶ")


class Node(object):
    """Kivy のウィジェットの代わり（親子だけ）。`children` は Kivy と同じく後に足した物が先。"""

    def __init__(self, name):
        self.name, self.parent, self.children = name, None, []
        self.width, self.size_hint_x, self.text, self.color = 400, 1, "", None

    def add_widget(self, child, index=0):
        assert child.parent is None
        child.parent = self
        self.children.insert(index, child)

    def remove_widget(self, child):
        self.children.remove(child)
        child.parent = None


spec = importlib.util.spec_from_file_location("craft_window", os.path.join(FOLDER, "window.py"))
craft_window = importlib.util.module_from_spec(spec)
spec.loader.exec_module(craft_window)


def cards_of(chosen, **more):
    return [dict({"key": key, "name": "案" + key, "chosen": key == chosen, "enabled": True,
                  "marks_by_key": {"1": mark, "2": "△"}}, **more)
            for key, mark in (("safe", "○"), ("keen", "◎"), ("bold", "△"))]


def bench(cards):
    """案を出した直後の画面。下の欄は選んだ案の分だけ在る。"""
    win = object.__new__(craft_window.BenchWindow)
    built = []

    def make(kind):
        def build(*args, **_kwargs):
            built.append((kind, args[0].get("key")))
            return Node("{} {}".format(kind, args[0].get("key") or args[0].get("text")))
        return build
    win.idea_row, win.detail_block = make("row"), make("detail")
    win.make_button = make("make")
    box = Node("box")
    rows = {card["key"]: win.idea_row(card) for card in cards}
    shown = next(card for card in cards if card["chosen"])
    win.details = {"cards": cards, "cell": 64, "blocks": {}}
    button = win.make_button(shown)
    for node in list(rows.values()) + [win.idea_detail(shown), button]:
        box.add_widget(node)
    win.ideas = {"cards": cards, "rows": rows, "shown": shown["key"], "make": button}
    win.badges = {"1": Node("badge"), "2": Node("badge")}
    for key, mark in shown["marks_by_key"].items():
        win.badges[key].text = mark
    del built[:]
    return win, box, built


def names(box):
    return [node.name for node in reversed(box.children)]


win, box, built = bench(cards_of("safe"))
win.prepare_details()
check("残りの案の下の欄を先に作る", built == [("detail", "keen"), ("detail", "bold")], built)
check("先に作った欄は、出している欄と同じ幅", win.details["blocks"]["keen"].width == 400
      and win.details["blocks"]["keen"].size_hint_x is None)
del built[:]
check("選ぶと真を返す", win.choose(cards_of("keen")) is True)
check("作り直すのは、選びが替わった行と「これを作る」だけ",
      built == [("row", "safe"), ("row", "keen"), ("make", "keen")], built)
check("並びは変わらない", names(box) == ["row safe", "row keen", "row bold", "detail keen", "make keen"], names(box))
check("差し替えた欄は列の幅に合う", win.details["blocks"]["keen"].size_hint_x == 1)
check("相性の印が選んだ案の物になる", win.badges["1"].text == "◎" and win.badges["1"].color == craft_window.GOLD
      and win.badges["2"].text == "△", win.badges["1"].text)
del built[:]
win.choose(cards_of("safe"))
check("前の案に戻しても下の欄を作り直さない", not [kind for kind, _key in built if kind == "detail"]
      and names(box)[3:] == ["detail safe", "make safe"], names(box))

win, box, built = bench(cards_of("safe"))
check("先に作る前に選んでも、その場で作って替える", win.choose(cards_of("bold")) is True
      and names(box)[3:] == ["detail bold", "make bold"], names(box))
win, box, built = bench(cards_of("safe"))
check("案の中身が違えば偽を返して何も替えない", win.choose(cards_of("keen", enabled=False)) is False
      and not built and names(box)[3:] == ["detail safe", "make safe"], built)
win.badges.pop("2")
check("印を付ける品が違えば偽を返す", win.choose(cards_of("keen")) is False and not built)
win.ideas = {"cards": [], "rows": {}, "shown": None, "make": None}
check("案を出していなければ偽を返す", win.choose(cards_of("keen")) is False)
win.prepare_details()
check("案を消した後に、残りの欄を作らない", not built, built)

print()
if failures:
    print("FAILED: {}".format(len(failures)))
    sys.exit(1)
print("all passed")
