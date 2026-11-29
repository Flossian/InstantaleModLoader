# -*- coding: utf-8 -*-
"""928_craft_overhaul（開発中）の規則（`rules.py`）をゲーム抜きで通す。

    python tools/tests/test_wip_craft_overhaul.py

  合計     … いちばん高い値段 ＋ ほかの 1/4（素のクラフトの実測の値と突き合わせる）
  効き方   … 品ごとに合計へ効く分と、品を足したときに増える分
  案の数   … 器用と知力の平均で2つか3つ
  幅       … 堅実は幅の中、標準は幅そのまま、大胆は幅の外まで。道具は下限を押し上げる
  レア度   … 堅実は土台、標準は最高、大胆は最高より上
  返事     … 使えない案を落とす。堅実・標準は土台の種類に戻す。残る物の読み
  絵       … 生成の細分を絵のフォルダ名に直す。絵のパスの組み方。案の品の大きさ。案を使い回す鍵
  置き場   … 品を持ち物と同じ大きさで詰める。素材は4つまでで、置き場に収まる限り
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

print("合計")
check("2つ: 350 と 204 で 401（実測）", rules.total_price([204, 350]) == 401.0, rules.total_price([204, 350]))
check("3つ: 169・60・36 で 193（実測）", rules.total_price([169, 60, 36]) == 193.0)
check("1つはそのまま", rules.total_price([305]) == 305.0)
check("空は 0", rules.total_price([]) == 0.0)
check("読めない値段は数えない", rules.total_price([100, None, "x"]) == 100.0)
check("記号の付いた値段は読んだ数で数える", rules.total_price([100, "5%"]) == 101.25
      and sum(rules.shares([100, "5%"])) == rules.total_price([100, "5%"]))

print("効き方")
check("いちばん高い1つがそのまま、ほかは 1/4", rules.shares([204, 350, 60]) == [51.0, 350.0, 15.0])
check("足すと合計と同じ", sum(rules.shares([169, 60, 36])) == rules.total_price([169, 60, 36]))
check("同じ値段なら先の品がそのまま", rules.shares([848, 848]) == [848.0, 212.0])
check("読めない値段は 0", rules.shares([100, None]) == [100.0, 0.0])
check("空は空", rules.shares([]) == [])
check("安い品を足すと 1/4 だけ増える", rules.added_by([350], 204) == 51.0)
check("いちばん高い品を足すと、前の品が 1/4 に下がる", rules.added_by([204], 350) == 350 + 51 - 204)
check("読めない値段は増やさない", rules.added_by([350], None) == 0.0)

print("案の数")
check("平均 12 未満は2つ", rules.card_count(10, 13, cfg) == 2)
check("平均 12 以上は3つ", rules.card_count(12, 12, cfg) == 3)
check("2つなら堅実と標準", rules.slants_for(2) == (rules.SAFE, rules.KEEN))
check("3つなら大胆まで", rules.slants_for(3) == rules.SLANTS)

print("幅")
check("標準は幅そのまま", rules.slant_range(50, 60, rules.KEEN) == (50, 60))
safe = rules.slant_range(50, 60, rules.SAFE)
check("堅実は幅の中", 50 < safe[0] <= safe[1] < 60, safe)
bold = rules.slant_range(50, 60, rules.BOLD)
check("大胆は幅の外まで", bold[0] < 50 and bold[1] > 60, bold)
check("大胆は幅が 0 でも上下に広がる", rules.slant_range(40, 40, rules.BOLD) == (39, 41))
check("幅は 1 より下がらない", rules.slant_range(1, 2, rules.BOLD)[0] >= 1)
check("逆さに渡しても同じ", rules.slant_range(60, 50, rules.KEEN) == (50, 60))
check("道具は下限を押し上げる", rules.slant_range(50, 60, rules.KEEN, lift=30) == (53, 60))
check("道具は上限を動かさない", rules.slant_range(50, 60, rules.BOLD, lift=30)[1] == bold[1])
check("道具の価値が合計のレベル以上で上限", rules.tool_lift(80, 60, cfg) == 30)
check("道具の価値が半分なら半分", rules.tool_lift(30, 60, cfg) == 15)
check("道具が無ければ 0", rules.tool_lift(0, 60, cfg) == 0)
check("幅の下端・上端・まん中", (rules.pick_value(50, 60, 0), rules.pick_value(50, 60, 1),
                          rules.pick_value(50, 60, 0.5)) == (50, 60, 55))
check("装備の見込みはレア度の倍率が掛かる", rules.stat_range([100, 110], [120, 130], "mythic") == (144, 187))
check("見本が無ければ見込みを出さない", rules.stat_range([], [120], "common") is None)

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
check("方向の名前", rules.SLANT_NAMES == {rules.SAFE: "堅実", rules.KEEN: "標準", rules.BOLD: "大胆"})

print()
if failures:
    print("FAILED: {}".format(len(failures)))
    sys.exit(1)
print("all passed")
