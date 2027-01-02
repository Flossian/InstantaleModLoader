# -*- coding: utf-8 -*-
"""装備と所持品の画面の計算。ゲームにも画面にも触らない（`tools/tests/test_inventory_overhaul.py`）。

所持品のマスは 4×6。位置はゲームの `grid_pos` と同じ (x, 下からの y)。
"""
from instantale_modloader import i18n, items

COLS, ROWS = 4, 6

#: 装備欄の部位の置き場。部位 -> (横のマス, 横の間の数, 縦のマス, 縦の間の数, 幅, 高さ)。縦は上から。
#: 左手 | 頭・胴・腕と脚 | 右手。下の段に装飾2つと自由枠2つ。
DOLL = {
    "left_hand": (0, 0, 0, 0, 2, 4),
    "head": (2.5, 1, 0, 0, 1, 1),
    "body": (2, 1, 1, 0, 2, 2),
    "arms": (2, 1, 3, 0, 1, 1),
    "legs": (3, 1, 3, 0, 1, 1),
    "right_hand": (4, 2, 0, 0, 2, 4),
    "accessory1": (0, 0, 4.5, 1, 1, 1),
    "accessory2": (1, 0, 4.5, 1, 1, 1),
    "free1": (2, 1, 4, 1, 2, 2),
    "free2": (4, 2, 4, 1, 2, 2),
    # 装備欄の MOD が無いときの、ゲームの2枠
    "weapon": (0, 0, 1, 0, 2, 4),
    "wearable": (2, 1, 2, 0, 2, 2),
}
#: 装備欄の大きさ。(マス, 間の数)。
DOLL_WIDTH, DOLL_HEIGHT = (6, 2), (6, 1)
GAME_DOLL_WIDTH = (4, 1)


def doll_width(names):
    """その部位の並びの装備欄の幅 `(マス, 間の数)`。部位が無ければ 0。"""
    if not names:
        return 0, 0
    return GAME_DOLL_WIDTH if "weapon" in names else DOLL_WIDTH

#: 品の種類の名前。鍵は `item_detail`。
KIND_NAMES = {
    "small_weapon": i18n.mark("小型の武器"), "medium_weapon": i18n.mark("中型の武器"),
    "large_weapon": i18n.mark("大型の武器"), "long_weapon": i18n.mark("長柄の武器"),
    "throwable_weapon": i18n.mark("投げる武器"), "throwable": i18n.mark("投げる武器"),
    "headgear": i18n.mark("頭の防具"), "body_armor": i18n.mark("鎧"), "clothing": i18n.mark("服"),
    "gauntlets": i18n.mark("腕の防具"), "legwear": i18n.mark("脚の防具"), "leg_armor": i18n.mark("脚の防具"),
    "shield": i18n.mark("盾"), "accessory": i18n.mark("装飾品"),
    "food": i18n.mark("食べ物"), "drink": i18n.mark("飲み物"), "plant": i18n.mark("草木"),
    "mushroom": i18n.mark("きのこ"), "medicine": i18n.mark("医薬品"), "potion": i18n.mark("ポーション"),
    "scroll": i18n.mark("巻物"), "tool": i18n.mark("道具"), "document": i18n.mark("書物"),
    "creature": i18n.mark("生き物"), "creature_part": i18n.mark("生き物の素材"),
    "ore": i18n.mark("鉱石"), "metal": i18n.mark("金属"), "gem": i18n.mark("宝石"),
    "treasure": i18n.mark("財宝"), "relic": i18n.mark("遺物"), "scrap": i18n.mark("廃材"),
    "magical_material": i18n.mark("魔法の素材"), "liquid_material": i18n.mark("液体の素材"),
    "other_material": i18n.mark("素材"),
}

#: 整頓の並び。ほかの種類は後ろ。
TYPE_ORDER = ("weapon", "wearable", "healing_item", "consumable", "utility", "material")
#: 能力の一覧に出さない属性（種類と値段は別の行に出す）。
PRICE_KEYS = ("売価", "買価")


def size_of(item):
    out = []
    for name in ("width_slots", "height_slots"):
        value = getattr(item, name, 1)
        out.append(value if isinstance(value, int) and value > 0 else 1)
    return out[0], out[1]


def spot_of(item):
    """品の `grid_pos`。読めなければ None。"""
    pos = getattr(item, "grid_pos", None)
    try:
        return int(pos[0]), int(pos[1])
    except (TypeError, ValueError, IndexError):
        return None


def cells(spot, size):
    return {(spot[0] + dx, spot[1] + dy) for dx in range(size[0]) for dy in range(size[1])}


def inside(spot, size, cols=COLS):
    return spot[0] >= 0 and spot[1] >= 0 and spot[0] + size[0] <= cols and spot[1] + size[1] <= ROWS


def first_free(used, size, cols=COLS):
    """上の段の左から見た、最初の空き。無ければ None。"""
    for y in range(ROWS - size[1], -1, -1):
        for x in range(cols - size[0] + 1):
            if not cells((x, y), size) & used:
                return x, y
    return None


def layout(things):
    """品の位置 `({id(品): (x, y)}, 列の数)`。

    `grid_pos` が使える品はその位置、重なる・はみ出す・無い品は空きへ置く。
    それでも入らない品は右に列を足して置く（足した列は画面の上だけのもの）。
    """
    used, out, later = set(), {}, []
    for item in things:
        spot, size = spot_of(item), size_of(item)
        if spot is not None and inside(spot, size) and not cells(spot, size) & used:
            out[id(item)] = spot
            used |= cells(spot, size)
        else:
            later.append(item)
    cols = COLS
    for item in sorted(later, key=lambda one: -size_of(one)[0] * size_of(one)[1]):
        size = size_of(item)
        size = (size[0], min(ROWS, size[1]))
        spot = first_free(used, size, cols)
        while spot is None:
            cols += 1
            spot = first_free(used, size, cols)
        out[id(item)] = spot
        used |= cells(spot, size)
    return out, cols


def free_count(things):
    """空いているマスの数。"""
    return max(0, COLS * ROWS - sum(size_of(item)[0] * size_of(item)[1] for item in things))


def room_for(things, item, wish=None):
    """`item` を置くマス。`wish` が空いていればそこ、埋まっていれば最初の空き。無ければ None。

    `things` に `item` が入っていれば、その場所は空いているものとして見る。
    """
    spots, _cols = layout([one for one in things if one is not item])
    used = set()
    for one in things:
        if one is not item:
            used |= cells(spots[id(one)], size_of(one))
    size = size_of(item)
    if wish is not None and inside(wish, size) and not cells(wish, size) & used:
        return tuple(wish)
    return first_free(used, size)


def tidy(things):
    """整頓した後の位置 `{id(品): (x, y)}`。全部は入らないときは None（動かさない）。

    大きい品から左上へ詰め、同じ大きさの品は種類・レア度の順に並べる。
    """
    def order(item):
        w, h = size_of(item)
        kind = getattr(item, "item_type", None)
        detail = (getattr(item, "attributes", None) or {}).get("item_detail") or ""
        return (-h, -w, TYPE_ORDER.index(kind) if kind in TYPE_ORDER else len(TYPE_ORDER), str(detail),
                -items.rarity_rank(item), str(getattr(item, "name", "")))
    used, out = set(), {}
    for item in sorted(things, key=order):
        size = size_of(item)
        spot = first_free(used, size)
        if spot is None:
            return None
        out[id(item)] = spot
        used |= cells(spot, size)
    return out


def stat_name(item):
    """装備の品が動かす数。武器は `attack`、身に着ける品は `defense`、ほかは None。"""
    return {"weapon": "attack", "wearable": "defense"}.get(getattr(item, "item_type", None))


def best_region(slots, item, look):
    """その人の装備欄で、品を入れると値が最もよくなる部位 `(部位, 見込み)`。入る部位が無ければ None。

    `slots` は `equipment.slots` の答え、`look(部位)` は `equipment.preview` の答え。
    同じ値なら空いている部位、それも同じなら並びで先の部位。
    """
    stat = stat_name(item)
    found = []
    for index, (region, _label, held) in enumerate(slots):
        seen = look(region)
        if stat is not None and seen is not None:
            found.append((seen[stat][1], held is None, -index, region, seen))
    if not found:
        return None
    top = max(found, key=lambda row: row[:3])
    return top[3], top[4]


def stat_rows(attributes):
    """品の能力 `[(名前, 値), ...]`（品に書かれた並び）。種類・値段・0 の疲労負荷は除く。"""
    out = []
    for key, value in (attributes or {}).items():
        if key == "item_detail" or any(items.attr_is(key, name) for name in PRICE_KEYS):
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            continue
        if items.attr_is(key, "疲労負荷") and not value:
            continue
        out.append((str(key), str(value)))
    return out


def price_of(attributes):
    """品に付いている値段 `(鍵, 額)`。売価を先に見る。無ければ None。"""
    for name in PRICE_KEYS:
        value = items.attr_get(attributes or {}, name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return name, int(round(value))
    return None
