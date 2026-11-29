# -*- coding: utf-8 -*-
"""作業台の規則（表と式）。Kivy もゲームも読まない（`tools/tests` から直に試す）。

素のクラフトの実測は GAME.md §2.14.2。素は

    素材の合計 = いちばん高い素材の値段 ＋ ほかの素材の値段の合計 × 0.25
    成果物の値段 = 素材の合計 × calculate_modification(種別, 素材の合計)
    成果物の価値 = 値段からレベルへの換算

で価値を決める。この MOD は同じ関数を何度か呼んで価値の幅を出し、案の方向で幅のどこに落ちるかを決める。
"""

# ---------------------------------------------------------------- 表
RARITIES = ("common", "rare", "magical", "epic", "legendary", "mythic")
#: レア度の倍率（攻撃力・防御力の見込みに使う。GAME.md §2.13.4）。
RARITY_MULT = {"common": 1.0, "rare": 1.05, "magical": 1.1, "epic": 1.2, "legendary": 1.33, "mythic": 1.44}

#: 装備の種別と、見込みに出す数の名前。
STAT_KEYS = {"weapon": "攻撃力", "wearable": "防御力"}
EQUIPMENT = tuple(STAT_KEYS)
VALUE_LABEL = "価値"
MATERIAL = "material"
UTILITY = "utility"

#: 種別の呼び名（案の札の右上）。
TYPE_NAMES = {"weapon": "武器", "wearable": "防具", "healing_item": "回復", "consumable": "消耗品",
              "utility": "道具", "material": "素材"}

#: ほかの素材が合計に効く割合（素のクラフトと同じ）。
REST_SHARE = 0.25
#: 副産物の値段は、成果物と同じ式の値段をこの数で割る（素のクラフトと同じ）。
BYPRODUCT_DIVISOR = 5.0

#: 置ける数。
MATERIAL_SLOTS = 4
#: 置き場の大きさ（幅, 高さ。マス）。品は持ち物と同じ大きさで置く。
ZONES = {"base": (2, 4), "material": (4, 4), "tool": (1, 2)}

#: 案の方向。
SAFE, KEEN, BOLD = "safe", "keen", "bold"
SLANTS = (SAFE, KEEN, BOLD)
SLANT_NAMES = {SAFE: "堅実", KEEN: "標準", BOLD: "大胆"}
#: 案の方向ごとの、幅の中で落ちる範囲（0 が幅の下端、1 が上端）。大胆は幅の外まで広げる。
SLANT_SPAN = {SAFE: (0.35, 0.75), KEEN: (0.0, 1.0), BOLD: (-0.5, 1.3)}
#: LLM に渡す、案の方向の説明。
SLANT_BRIEFS = {
    SAFE: "土台の形と使い道を変えず、素材で確実に良くする。土台が無ければ、素材から無理なく作れる物。"
          "置かれた品が素材（material）だけなら、新しい素材（material）にする",
    KEEN: "素材の性質をいちばん強く引き出す。土台があれば種類は変えない",
    BOLD: "素材を大胆に作り替える。土台と違う種類の品になってもよい",
}


class Config(object):
    """設定の数（入口が mod.json の値で作る）。"""

    def __init__(self, tool_max=30, bold_rarity=1, two_cards_below=12):
        self.tool_max = max(0, int(tool_max))
        self.bold_rarity = max(0, int(bold_rarity))
        self.two_cards_below = max(0, int(two_cards_below))


# ---------------------------------------------------------------- 小さな道具
def number(value, default=0):
    """数に読む。読めなければ `default`。真偽は数に数えない。"""
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return value
    try:
        return float(str(value).strip().replace("+", "").replace("%", ""))
    except (TypeError, ValueError):
        return default


def rarity_of(value):
    return value if value in RARITIES else RARITIES[0]


def rarity_rank(value):
    return RARITIES.index(rarity_of(value))


def is_equipment(item_type):
    return item_type in EQUIPMENT


def stat_label(item_type):
    return STAT_KEYS.get(item_type, VALUE_LABEL)


# ---------------------------------------------------------------- 素材の合計
def total_price(prices):
    """素材の合計。いちばん高い値段に、ほかの値段の合計の 1/4 を足す。"""
    found = sorted((float(v) for v in (number(p, None) for p in prices) if v is not None), reverse=True)
    if not found:
        return 0.0
    return found[0] + sum(found[1:]) * REST_SHARE


def shares(prices):
    """品ごとに、値段のうち合計へ効く分（渡した順）。いちばん高い1つ（同じ値段なら先の品）がそのまま、ほかは 1/4。

    読めない値段は 0。足すと `total_price` と同じ数になる。
    """
    found = [number(p, None) for p in prices]
    known = [p for p in found if p is not None]
    if not known:
        return [0.0 for _ in found]
    top = found.index(max(known))
    return [0.0 if p is None else (float(p) if i == top else float(p) * REST_SHARE) for i, p in enumerate(found)]


def added_by(prices, price):
    """`price` の品を足したときに合計が増える分。"""
    if number(price, None) is None:
        return 0.0
    return total_price(list(prices) + [price]) - total_price(prices)


def card_count(dexterity, intelligence, cfg):
    """出る案の数。器用と知力の平均が `two_cards_below` 未満なら2つ、それ以上は3つ。"""
    average = (number(dexterity, 10) + number(intelligence, 10)) / 2.0
    return 2 if average < cfg.two_cards_below else 3


def slants_for(count):
    return SLANTS[:max(1, min(len(SLANTS), int(count)))]


# ---------------------------------------------------------------- 価値の幅
def tool_lift(tool_value, level, cfg):
    """道具が下限を押し上げる割合（幅に対する %）。道具の価値が素材の合計のレベル以上で上限。"""
    tool_value = number(tool_value, 0)
    if tool_value <= 0 or cfg.tool_max <= 0:
        return 0
    ratio = min(1.0, tool_value / float(max(1, number(level, 1))))
    return int(round(cfg.tool_max * ratio))


def slant_range(lo, hi, slant, lift=0):
    """案の方向ごとの価値の幅 `(下, 上)`。`lo`・`hi` は素の式の幅、`lift` は道具の押し上げ（%）。

    幅が 0（見本がどれも同じ価値）でも、大胆だけは上下に1ずつ広げる。
    """
    lo, hi = int(round(min(lo, hi))), int(round(max(lo, hi)))
    width = hi - lo
    a, b = SLANT_SPAN.get(slant, SLANT_SPAN[KEEN])
    low = lo + a * width
    high = lo + b * width
    if slant == BOLD and width == 0:
        low, high = lo - 1, hi + 1
    if lift:
        low = low + (high - low) * min(100, max(0, lift)) / 100.0
    low, high = int(round(low)), int(round(high))
    return max(1, min(low, high)), max(1, high)


def pick_value(low, high, roll):
    """幅の中の1点。`roll` は 0〜1。"""
    low, high = int(min(low, high)), int(max(low, high))
    roll = min(1.0, max(0.0, float(roll)))
    return max(1, int(round(low + (high - low) * roll)))


def stat_range(spec_lo, spec_hi, rarity):
    """装備の攻撃力・防御力の見込み `(下, 上)`。`spec_lo` は幅の下の価値の見本、`spec_hi` は上の価値の見本。"""
    if not spec_lo or not spec_hi:
        return None
    mult = RARITY_MULT[rarity_of(rarity)]
    return int(round(min(spec_lo) * mult)), int(round(max(spec_hi) * mult))


# ---------------------------------------------------------------- レア度
def card_rarity(slant, base_rarity, material_rarities, cfg):
    """できる品のレア度。

    堅実は土台のレア度（土台が無ければ、素材の最高より1つ下）。標準は置いた品の最高。
    大胆は最高より `bold_rarity` 段上。
    """
    ranks = [rarity_rank(r) for r in material_rarities if r in RARITIES]
    best = max(ranks) if ranks else 0
    if base_rarity in RARITIES:
        best_all = max(best, rarity_rank(base_rarity))
    else:
        best_all = best
    if slant == SAFE:
        rank = rarity_rank(base_rarity) if base_rarity in RARITIES else max(0, best - 1)
    elif slant == BOLD:
        rank = min(len(RARITIES) - 1, best_all + cfg.bold_rarity)
    else:
        rank = best_all
    return RARITIES[rank]


# ---------------------------------------------------------------- LLM の返事
def _text(value, limit):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return value[:limit]


def tidy_candidates(raw, slants, item_types, base=None, materials_only=False):
    """LLM の返事から案の並びを作る。`{slant: 案}`。使えない案は落とす。

    `raw` は `{"candidates": [{slant, item_name, description, item_appearance, item_type, sub_type, method,
    byproduct_name, byproduct_description, byproduct_appearance, byproduct_sub_type}]}`。
    `base` は土台の `{item_type, sub_type}`。堅実・標準は土台の種類に戻す。
    `materials_only`（土台が無く、置いた品が素材だけ）なら、堅実の案は素材にする。
    """
    rows = raw.get("candidates") if isinstance(raw, dict) else None
    if not isinstance(rows, (list, tuple)):
        return {}
    out = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        slant = row.get("slant")
        if slant not in slants:
            slant = slants[index] if index < len(slants) else None
        if slant is None or slant in out:
            continue
        name = _text(row.get("item_name"), 40)
        appearance = _text(row.get("item_appearance"), 240)
        if not name or not appearance:
            continue
        item_type = row.get("item_type")
        sub_type = row.get("sub_type")
        if base and slant != BOLD and base.get("item_type") in item_types:
            item_type = base["item_type"]
            if base.get("sub_type") in item_types[item_type]:
                sub_type = base["sub_type"]
        if not base and materials_only and slant == SAFE and MATERIAL in item_types:
            item_type = MATERIAL
            if sub_type not in item_types[MATERIAL]:
                sub_type = "other_material" if "other_material" in item_types[MATERIAL] else item_types[MATERIAL][0]
        if item_type not in item_types:
            continue
        if sub_type not in item_types[item_type]:
            sub_type = item_types[item_type][0]
        card = {"slant": slant, "name": name, "description": _text(row.get("description"), 200),
                "appearance": appearance, "item_type": item_type, "sub_type": sub_type,
                "method": _text(row.get("method"), 60), "byproduct": None}
        by_name = _text(row.get("byproduct_name"), 40)
        by_look = _text(row.get("byproduct_appearance"), 240)
        if by_name and by_look and by_name != name:
            by_sub = row.get("byproduct_sub_type")
            if by_sub not in item_types.get(MATERIAL, ()):
                by_sub = "other_material" if "other_material" in item_types.get(MATERIAL, ()) else None
            if by_sub:
                card["byproduct"] = {"name": by_name, "description": _text(row.get("byproduct_description"), 200),
                                     "appearance": by_look, "sub_type": by_sub}
        out[slant] = card
    return out


# ---------------------------------------------------------------- 絵
#: 品の絵の置き場（ゲームの相対パス。GAME.md §2.13）。
IMAGE_DIR = "Assets/images/item_candidates_dark"


def image_folder(item_type, sub_type):
    """生成の入口の細分（`small`・`herb`）を、絵のフォルダの名前（`small_weapon`・`plant`）に直す。"""
    if not isinstance(sub_type, str) or not sub_type:
        return None
    if item_type == "weapon":
        return sub_type + "_weapon"
    if sub_type == "herb":
        return "plant"
    return sub_type


def image_path(folder, key):
    """絵の鍵から、品の `image_src` と同じ書き方のパス。"""
    if not folder or not isinstance(key, str) or not key:
        return None
    return "{}/{}/{}.png".format(IMAGE_DIR, folder, key)


#: 絵の置き場の大きさ（マス）。ゲームの品でいちばん大きい幅と高さ。
WELL_CELLS = (2, 4)
#: 細分ごとの品の大きさ（幅, 高さ。マス）。ここに無い細分は 1×1（GAME.md §2.13）。
CELLS = {("weapon", "medium"): (1, 2), ("weapon", "large"): (1, 3), ("weapon", "long"): (1, 4),
         ("wearable", "body_armor"): (2, 2), ("wearable", "shield"): (2, 2)}


def cells_of(item_type, sub_type):
    """案の品が持ち物で占めるマス（幅, 高さ）。できる前の品には大きさが無いので、細分から出す。"""
    return CELLS.get((item_type, sub_type), (1, 1))


# ---------------------------------------------------------------- 置き場
def pack(sizes, cols, rows):
    """品を置き場に詰める。`sizes` は (幅, 高さ) の並び。置いた順に、上の段の左から空きを探す。

    返すのは品ごとの (x, y)（y は上から）。どれかが入らなければ None。
    """
    used = [[False] * rows for _ in range(cols)]
    out = []
    for w, h in sizes:
        w, h = max(1, int(w)), max(1, int(h))
        spot = next(((x, y) for y in range(rows - h + 1) for x in range(cols - w + 1)
                     if all(not used[i][j] for i in range(x, x + w) for j in range(y, y + h))), None)
        if spot is None:
            return None
        for i in range(spot[0], spot[0] + w):
            for j in range(spot[1], spot[1] + h):
                used[i][j] = True
        out.append(spot)
    return out


def fits(role, sizes):
    """`role` の置き場に `sizes` の品がみな入るか。素材は数の上限も見る。"""
    cols, rows = ZONES[role]
    limit = MATERIAL_SLOTS if role == "material" else 1
    return len(sizes) <= limit and pack(sizes, cols, rows) is not None


# ---------------------------------------------------------------- 組み合わせ
def item_sign(key, info):
    """案を使い回す鍵に入れる、置いた品1つの印。持ち物の辞書の鍵と品の中身。

    持ち物の鍵はセーブごとの連番なので、別の世界やセーブでは同じ鍵が別の品を指す。中身も入れて見分ける。
    """
    info = info if isinstance(info, dict) else {}
    return "|".join(str(part) for part in (key, info.get("name"), info.get("item_type"), info.get("value"),
                                           info.get("rarity"), info.get("description")))


def combo_key(base, materials, tool, text):
    """案を使い回す鍵。置いた品の印（`item_sign`）と入力文。"""
    return (str(base or ""), tuple(sorted(str(m) for m in materials)), str(tool or ""), " ".join((text or "").split()))
