# -*- coding: utf-8 -*-
"""作業台の規則（表と式）。Kivy もゲームも読まない（`tools/tests` から直に試す）。

素のクラフトの実測は GAME.md §2.14.2（強さは主人公の器用とレベルだけで決まる）。この MOD は式を替える。

    腕           = (器用と知力の平均 ＋ 熟練の★ × 2) × (Lv + 5) ÷ 5
    到達点       = 武器の強さが 腕 × 0.9 に当たるレベル（76 まで）
    素材のレベル = いちばん高い品の価値 ＋ ほかの品の価値の合計 × 0.05
    伸び         = (到達点 − 素材のレベル) × 相性の割合
    できる品の価値 = 素材のレベル ＋ 伸び × 案の方向の倍率

相性は、LLM が案ごとに答えた「品の持ち味が活きる順」から付ける（1位 ◎・最下位 △・間 ○）。
熟練は、作った回数で上がる★（0〜5）。

画面に出る呼び名は `i18n.mark` で印を付けた日本語の原文のまま持つ。
画面の言語に引くのは使う所（入口と `window.py`）の `t()`（TECH.md §5.17）。
"""

from instantale_modloader import i18n

# ---------------------------------------------------------------- 表
RARITIES = ("common", "rare", "magical", "epic", "legendary", "mythic")
#: レア度の倍率（攻撃力・防御力の見込みに使う。GAME.md §2.13.4）。
RARITY_MULT = {"common": 1.0, "rare": 1.05, "magical": 1.1, "epic": 1.2, "legendary": 1.33, "mythic": 1.44}

#: 装備の種別と、見込みに出す数の名前（品の `attributes` の鍵。画面ではゲームの表で引く `i18n.game`）。
STAT_KEYS = {"weapon": "攻撃力", "wearable": "防御力"}
EQUIPMENT = tuple(STAT_KEYS)
VALUE_LABEL = i18n.mark("価値")
MATERIAL = "material"
UTILITY = "utility"

#: 種別の呼び名（案の札の右上）。
TYPE_NAMES = {"weapon": i18n.mark("武器"), "wearable": i18n.mark("防具"), "healing_item": i18n.mark("回復"),
              "consumable": i18n.mark("消耗品"), "utility": i18n.mark("道具"), "material": i18n.mark("素材")}

#: ほかの品の価値が素材のレベルに効く割合。
REST_SHARE = 0.05
#: 相性の割合を平均するときの、いちばん価値の高い品のほかの重み。
REST_WEIGHT = 0.25
#: 相性の印と、伸びに掛ける割合。
BEST, GOOD, POOR = "◎", "○", "△"
MARK_RATES = {BEST: 0.6, GOOD: 0.4, POOR: 0.2}
#: 到達点の上限（武器の強さは 76 より上で伸びない。GAME.md §2.13.2）と、腕に掛ける割合（素のクラフトと同じ）。
REACH_CAP = 76
ARM_RATE = 0.9
#: 熟練の★に上がる回数、★ひとつが能力値いくつ分か、伸びの出ない回が何回に1回数えられるか。
SKILL_STEPS = (3, 8, 15, 25, 40)
SKILL_ABILITY = 2
IDLE_EVERY = 3
#: 副産物の値段は、できた品と同じ価値の素材の値段をこの数で割る（素のクラフトの「1/5」に合わせた）。
BYPRODUCT_DIVISOR = 5.0

#: 置ける数。
MATERIAL_SLOTS = 4
#: 置き場の大きさ（幅, 高さ。マス）。品は持ち物と同じ大きさで置く。
ZONES = {"base": (2, 4), "material": (4, 4), "tool": (1, 2)}

#: 案の方向。
SAFE, KEEN, BOLD = "safe", "keen", "bold"
SLANTS = (SAFE, KEEN, BOLD)
SLANT_NAMES = {SAFE: i18n.mark("堅実"), KEEN: i18n.mark("標準"), BOLD: i18n.mark("大胆")}
#: 案の方向ごとの、伸びに掛ける倍率の下と上。大胆は下が負（素材のレベルを割る）。
SLANT_GAIN = {SAFE: (0.94, 1.10), KEEN: (0.8, 1.2), BOLD: (-0.2, 1.4)}
#: 素材のレベルが到達点以上のとき、大胆が上下に振れる幅。
BOLD_SWING = 2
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


# ---------------------------------------------------------------- 素材のレベル
def material_level(values, top=None):
    """素材のレベル。いちばん高い価値に、ほかの価値の合計の 5% を足す。

    `top`（到達点）を渡すと、ほかの品の分は到達点までしか足さない（いちばん高い価値が到達点より上なら、その価値のまま）。
    止めないと、到達点を超えた品に安い品を足して作り直すたびに、価値が上がり続ける。
    """
    found = sorted((float(v) for v in (number(p, None) for p in values) if v is not None), reverse=True)
    if not found:
        return 0.0
    level = found[0] + sum(found[1:]) * REST_SHARE
    if number(top, None) is not None and level > float(top):
        level = max(found[0], float(top))
    return level


def _top_index(found):
    known = [v for v in found if v is not None]
    return found.index(max(known)) if known else None


def shares(values):
    """品ごとに、価値のうち素材のレベルへ効く分（渡した順）。いちばん高い1つ（同じ価値なら先の品）がそのまま、ほかは 5%。

    読めない価値は 0。足すと、到達点で止める前の `material_level` と同じ数になる。
    """
    found = [number(p, None) for p in values]
    top = _top_index(found)
    if top is None:
        return [0.0 for _ in found]
    return [0.0 if p is None else (float(p) if i == top else float(p) * REST_SHARE) for i, p in enumerate(found)]


def added_by(values, value, top=None):
    """`value` の品を足したときに素材のレベルが増える分。"""
    if number(value, None) is None:
        return 0.0
    return material_level(list(values) + [value], top) - material_level(values, top)


def card_count(dexterity, intelligence, cfg):
    """出る案の数。器用と知力の平均が `two_cards_below` 未満なら2つ、それ以上は3つ。"""
    average = (number(dexterity, 10) + number(intelligence, 10)) / 2.0
    return 2 if average < cfg.two_cards_below else 3


def slants_for(count):
    return SLANTS[:max(1, min(len(SLANTS), int(count)))]


# ---------------------------------------------------------------- 到達点
def arm(dexterity, intelligence, stars, level_rate):
    """腕。器用と知力の平均に熟練の★の分を足し、レベル係数（(Lv + 5) ÷ 5）を掛ける。"""
    average = (number(dexterity, 10) + number(intelligence, 10)) / 2.0
    return (average + max(0, int(stars)) * SKILL_ABILITY) * max(0.0, float(number(level_rate, 1.0)))


def smooth_table(table):
    """レベルごとの武器の強さの見本 `{レベル: 強さ}` を、直線に均した表にして返す。

    ゲームの関数は同じレベルでも1割ほど散るので、見本のままだと到達点が起動のたびに数レベル動く。
    強さはレベルにほぼ比例して伸びる（GAME.md §2.13.2）ので、最小二乗の直線で均す。見本が2つ未満ならそのまま返す。
    """
    points = [(float(level), float(value)) for level, value in table.items()]
    if len(points) < 2:
        return dict(table)
    mean_x = sum(x for x, _y in points) / len(points)
    mean_y = sum(y for _x, y in points) / len(points)
    spread = sum((x - mean_x) ** 2 for x, _y in points)
    if spread <= 0:
        return dict(table)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in points) / spread
    if slope <= 0:
        return dict(table)
    return {level: mean_y + slope * (float(level) - mean_x) for level in table}


def reach(arm_value, table):
    """到達点。武器の強さが 腕 × 0.9 以下に収まる、いちばん高いレベル（1〜`REACH_CAP`）。

    `table` は `{レベル: 武器の強さ}`（レベルが上がると下がらない並び）。
    """
    limit = float(arm_value) * ARM_RATE
    found = 1
    for level in sorted(table):
        if level > REACH_CAP or table[level] > limit:
            break
        found = max(found, int(level))
    return found


# ---------------------------------------------------------------- 相性
def whole(value):
    """整数に読む。読めない値・無限大・非数は None。"""
    found = number(value, None)
    if found is None or found != found or found in (float("inf"), float("-inf")):
        return None
    return int(found)


def marks_of(order, count):
    """品ごとの相性の印（渡した品の順）。`order` は、持ち味が活きる順に並べた品の番号（1 始まり）。

    1位が ◎、最下位が △、間が ○。品が1つなら ○。`order` に無い品は、番号の順に後ろへ付ける。
    """
    count = int(count)
    if count <= 0:
        return []
    if count == 1:
        return [GOOD]
    seen = []
    for entry in order if isinstance(order, (list, tuple)) else ():
        n = whole(entry)
        if n is None:
            continue
        index = n - 1
        if 0 <= index < count and index not in seen:
            seen.append(index)
    seen += [index for index in range(count) if index not in seen]
    marks = [GOOD] * count
    marks[seen[0]] = BEST
    marks[seen[-1]] = POOR
    return marks


def rate_of(marks, values):
    """相性の割合（0〜1）。品ごとの印の割合を、いちばん価値の高い品を 1・ほかを 0.25 の重みで平均する。"""
    found = [number(v, None) for v in values]
    top = _top_index(found)
    total, weight_sum = 0.0, 0.0
    for index, mark in enumerate(marks):
        weight = 1.0 if index == top or top is None else REST_WEIGHT
        total += MARK_RATES.get(mark, MARK_RATES[GOOD]) * weight
        weight_sum += weight
    return total / weight_sum if weight_sum else MARK_RATES[GOOD]


def rate_bounds(values):
    """案を出す前の、相性の割合の下と上。印の付き方（◎ と △ が1つずつ）をみな試す。"""
    count = len(values)
    if count <= 1:
        return MARK_RATES[GOOD], MARK_RATES[GOOD]
    found = []
    for best in range(count):
        for poor in range(count):
            if best == poor:
                continue
            marks = [GOOD] * count
            marks[best], marks[poor] = BEST, POOR
            found.append(rate_of(marks, values))
    return min(found), max(found)


# ---------------------------------------------------------------- 価値の幅
def tool_lift(tool_value, level, cfg):
    """道具が下限を押し上げる割合（幅に対する %）。道具の価値が素材のレベル以上で上限。"""
    tool_value = number(tool_value, 0)
    if tool_value <= 0 or cfg.tool_max <= 0:
        return 0
    ratio = min(1.0, tool_value / float(max(1, number(level, 1))))
    return int(round(cfg.tool_max * ratio))


def gain_range(level, top, rate_lo, rate_hi, slant, lift=0):
    """案の方向ごとの価値の幅 `(下, 上)`。`level` は到達点で止めた素材のレベル（`material_level(values, top)`）。

    伸びは (到達点 − 素材のレベル) × 相性の割合。方向ごとの倍率（`SLANT_GAIN`）を掛けて素材のレベルに足す。
    大胆だけは下の倍率が負で、素材のレベルを割る。素材のレベルが到達点以上なら伸びず、大胆だけ上下に振れる。
    `lift` は道具の押し上げ（その割合での幅に対する %）。
    割合に幅があるとき（案を出す前の見込み）、下は両端の割合それぞれで押し上げた下限の小さい方。
    下と上の割合をまたいだ幅に押し上げを掛けると、案の札に出る下限より高く出る。
    """
    base = int(round(float(level)))
    room = max(0.0, float(top) - float(level))
    a, b = SLANT_GAIN.get(slant, SLANT_GAIN[KEEN])
    share = min(100, max(0, lift or 0)) / 100.0
    if room <= 0:
        low, high = (base - BOLD_SWING, base + BOLD_SWING) if slant == BOLD else (base, base)
        low = low + (high - low) * share
    else:
        # 押し上げた下限は 素材のレベル ＋ 伸びしろ × 割合 × (a ＋ (b − a) × 押し上げ)。割合に対して一次なので両端を見る
        coef = a + (b - a) * share
        low = float(level) + room * min(rate_lo * coef, rate_hi * coef)
        high = float(level) + room * rate_hi * b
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


def byproduct_value(value, price_of, level_of):
    """残る物の価値。できた品と同じ価値の素材の値段の 1/5 を、素材の表でレベルに直す。読めなければ None。

    `price_of(種別, 価値)` と `level_of(種別, 値段)` はゲームの値段の表を引く関数。
    値段はできた品の種別でなく、いつも素材の表で引く。装備の表はほかの種別のちょうど5倍なので、
    装備の表で引いて 1/5 にし素材の表で直すと、5で割った分が打ち消されて、できた品と同じ価値になる。
    """
    price = price_of(MATERIAL, value)
    if number(price, None) is None:
        return None
    return level_of(MATERIAL, float(price) / BYPRODUCT_DIVISOR)


# ---------------------------------------------------------------- 熟練
def new_skill():
    return {"count": 0, "idle": 0}


def skill_count(record):
    return max(0, int(number((record or {}).get("count"), 0)))


def stars_of(count):
    """熟練の★（0〜5）。数えた回数が `SKILL_STEPS` の段に届いた数。"""
    return sum(1 for step in SKILL_STEPS if int(count) >= step)


def to_next(count):
    """次の★までの回数。★がいちばん上なら None。"""
    for step in SKILL_STEPS:
        if int(count) < step:
            return step - int(count)
    return None


def skill_progress(count):
    """次の★までの進み `(進んだ回数, その段に要る回数)`。★がいちばん上なら `(1, 1)`（満ちた帯）。"""
    count = int(count)
    low = 0
    for step in SKILL_STEPS:
        if count < step:
            return count - low, step - low
        low = step
    return 1, 1


def skill_after(record, grew):
    """1回作った後の熟練の記録（`record` を書き換えて返す）。

    伸びが出た回（`grew`）は1つ進む。伸びが出ない回は `IDLE_EVERY` 回に1回だけ進む。
    """
    record["count"] = skill_count(record)
    record["idle"] = max(0, int(number(record.get("idle"), 0)))
    if grew:
        record["count"] += 1
    else:
        record["idle"] += 1
        if record["idle"] >= IDLE_EVERY:
            record["idle"] = 0
            record["count"] += 1
    return record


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
def _text(value, limit=None):
    """空白を1つに畳み、`limit` 字で切る。`limit` が None なら切らない。"""
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return value if limit is None else value[:limit]


#: 案の文を切る字数（LLM の答えの読み取り）。言語ごとに持ち、入口（`craft_overhaul.idea_cuts`）が引いて `tidy_candidates` に渡す。
#: 英語は、同じ内容が英語で収まる長さとして、全角1字を英字2.5字ほどと見積もった値。
#: 作り方（`method`）は画面の札にだけ出し、札が幅に合わせて詰めるので切らない。
IDEA_CUTS = {"ja": {"name": 40, "description": 200},
             "en": {"name": 80, "description": 500}}


def tidy_candidates(raw, slants, item_types, base=None, materials_only=False, cuts=None):
    """LLM の返事から案の並びを作る。`{slant: 案}`。使えない案は落とす。

    `raw` は `{"candidates": [{slant, item_name, description, item_appearance, item_type, sub_type, method,
    byproduct_name, byproduct_description, byproduct_appearance, byproduct_sub_type, use_order}]}`。
    `use_order`（品の番号の並び）は案の `order` にそのまま入れる（印に直すのは `marks_of`）。
    `base` は土台の `{item_type, sub_type}`。堅実・標準は土台の種類に戻す。
    `materials_only`（土台が無く、置いた品が素材だけ）なら、堅実の案は素材にする。
    `cuts` は文を切る字数（`IDEA_CUTS` の1行）。省けば日本語の値。
    """
    cut = dict(IDEA_CUTS["ja"], **(cuts or {}))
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
        name = _text(row.get("item_name"), cut["name"])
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
        card = {"slant": slant, "name": name, "description": _text(row.get("description"), cut["description"]),
                "appearance": appearance, "item_type": item_type, "sub_type": sub_type,
                "method": _text(row.get("method")), "byproduct": None,
                "order": [whole(n) for n in row.get("use_order") if whole(n) is not None]
                if isinstance(row.get("use_order"), (list, tuple)) else []}
        by_name = _text(row.get("byproduct_name"), cut["name"])
        by_look = _text(row.get("byproduct_appearance"), 240)
        if by_name and by_look and by_name != name:
            by_sub = row.get("byproduct_sub_type")
            if by_sub not in item_types.get(MATERIAL, ()):
                by_sub = "other_material" if "other_material" in item_types.get(MATERIAL, ()) else None
            if by_sub:
                card["byproduct"] = {"name": by_name,
                                     "description": _text(row.get("byproduct_description"), cut["description"]),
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
    """品を置き場に詰める。`sizes` は (幅, 高さ) の並び。置いた順に、上の段の左から空きを探す（位置の無い品を並べるとき）。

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


def clamp_spot(cell, size, cols, rows):
    """離したマス `cell`（x, y。y は上から）を、品 `size`（幅, 高さ）が置き場からはみ出さない位置に寄せる。"""
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    x = max(0, min(int(cell[0]), cols - w))
    y = max(0, min(int(cell[1]), rows - h))
    return x, y


def arrange(entries, cols, rows):
    """品を置き場に並べる。`entries` は ((幅, 高さ), 置きたい位置 or None) の並び（位置の y は上から）。

    置きたい位置が置き場に収まり、先の品と重ならなければそこに置く。位置の無い品と置けなかった品は、
    後から `pack` と同じく上の段の左から空きを探す。返すのは品ごとの (x, y)。どれかが入らなければ None。
    """
    used = [[False] * rows for _ in range(cols)]
    out = [None] * len(entries)

    def free(x, y, w, h):
        if x < 0 or y < 0 or x + w > cols or y + h > rows:
            return False
        return all(not used[i][j] for i in range(x, x + w) for j in range(y, y + h))

    def take(x, y, w, h):
        for i in range(x, x + w):
            for j in range(y, y + h):
                used[i][j] = True

    later = []
    for index, (size, spot) in enumerate(entries):
        w, h = max(1, int(size[0])), max(1, int(size[1]))
        if isinstance(spot, (list, tuple)) and len(spot) >= 2 and free(int(spot[0]), int(spot[1]), w, h):
            take(int(spot[0]), int(spot[1]), w, h)
            out[index] = (int(spot[0]), int(spot[1]))
        else:
            later.append((index, w, h))
    for index, w, h in later:
        spot = next(((x, y) for y in range(rows - h + 1) for x in range(cols - w + 1) if free(x, y, w, h)), None)
        if spot is None:
            return None
        take(spot[0], spot[1], w, h)
        out[index] = spot
    return out


def fits(role, sizes):
    """`role` の置き場に `sizes` の品がみな入るか。素材は数の上限も見る。"""
    cols, rows = ZONES[role]
    limit = MATERIAL_SLOTS if role == "material" else 1
    return len(sizes) <= limit and pack(sizes, cols, rows) is not None


def worn_ids(equipments, inventory):
    """ゲームの装備の辞書（`equipments`）にある品の `id()`。

    セーブから読んだ直後の値は品の id の文字列なので、持ち物（`inventory`）から引き当てる（ローダの `equipment.worn` と同じ）。
    引けない値・真偽値・None は数えない。
    """
    found = set()
    if not isinstance(equipments, dict):
        return found
    inventory = inventory if isinstance(inventory, dict) else {}
    for value in equipments.values():
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, (str, int)):
            value = inventory.get(str(value))
            if value is None:
                continue
        found.add(id(value))
    return found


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


def items_key(base, materials):
    """相性を使い回す鍵。土台と素材の印だけ（入力文と道具は入れない。文を変えても相性は変わらない）。"""
    return (str(base or ""), tuple(sorted(str(m) for m in materials)))
