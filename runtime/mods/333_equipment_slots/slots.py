# -*- coding: utf-8 -*-
"""装備欄の決まりごと。画面にもゲームにも触らない。

装備欄は本体の `InventoryGrid`（6列×10行）で、部位はその上の矩形（`REGIONS`）。
品の位置（マスの座標）から部位を引き、本体に渡す1つを選ぶところまでをここに置き、
ゲーム抜きで確かめられるようにしてある（`tools\\tests\\test_equipment_slots.py`）。
"""

from instantale_modloader import i18n, items

COLS, ROWS = 6, 10

#: 部位 -> (x, y, 幅, 高さ)。y は上から。手と胴は縦4マス（武器は最大 1×4）。
#: 並びは拾うとき・同点のときの優先（右手が先）。
#: 部位の外のマスは見せず、ドロップも受けない（`UNUSED_CELLS`）。
#:
#:             ［ 頭 ］
#:     ［左手］［ 胴 ］［右手］
#:     ［    ］［    ］［    ］
#:     ［ 腕 ］［ 脚 ］［装飾］
#:     ［自由］［自由］［装飾］
REGIONS = {
    "head": (2, 0, 2, 2),
    "right_hand": (4, 2, 2, 4),
    "left_hand": (0, 2, 2, 4),
    "body": (2, 2, 2, 4),
    "arms": (0, 6, 2, 2),
    "legs": (2, 6, 2, 2),
    "accessory1": (4, 6, 2, 2),
    "accessory2": (4, 8, 2, 2),
    "free1": (0, 8, 2, 2),
    "free2": (2, 8, 2, 2),
}


def _unused_cells():
    used = set()
    for rx, ry, rw, rh in REGIONS.values():
        used.update((x, y) for x in range(rx, rx + rw) for y in range(ry, ry + rh))
    return tuple((x, y) for y in range(ROWS) for x in range(COLS) if (x, y) not in used)


#: 部位の外のマス。
UNUSED_CELLS = _unused_cells()

#: 部位の札の原文。画面に出す所で `t()` に通す（英語は lang/en.json）。
LABELS = {
    "head": i18n.mark("頭"), "left_hand": i18n.mark("左手"), "right_hand": i18n.mark("右手"),
    "body": i18n.mark("胴"), "arms": i18n.mark("腕"), "legs": i18n.mark("脚"),
    "accessory1": i18n.mark("装飾"), "accessory2": i18n.mark("装飾"),
    "free1": i18n.mark("自由"), "free2": i18n.mark("自由"),
}

#: 部位 -> 入る種類。`FREE` の部位は手（武器・盾）以外の防具なら何でも入る。
FREE = "free"
KIND_OF = {
    "head": "head", "body": "body", "arms": "arms", "legs": "legs",
    "left_hand": "hand", "right_hand": "hand",
    "accessory1": "accessory", "accessory2": "accessory",
    "free1": FREE, "free2": FREE,
}


#: 能力値（本体に渡す1つ・合算・窓口 `combat`）に数える部位。自由枠は着けるだけで数えない。
STAT_REGIONS = tuple(name for name in REGIONS if KIND_OF[name] != FREE)


def takes(name, kind):
    """部位 `name` に種類 `kind` の品が入るか。"""
    region_kind = KIND_OF.get(name)
    if region_kind == FREE:
        return kind is not None and kind != "hand"
    return kind is not None and region_kind == kind

#: `attributes['item_detail']` → 種類。武器は種類を問わず手。盾も手。
WEARABLE_KIND = {
    "shield": "hand",
    "headgear": "head",
    "clothing": "body",
    "body_armor": "body",
    "gauntlets": "arms",
    "legwear": "legs",
    "leg_armor": "legs",
    "accessory": "accessory",
}

#: 本体が読む鍵と、そのとき比べる能力値。
#: 能力値の名前は原文。品からは `stat_of` がローダの `items.attr_get` で読む
#: （英語の世界の品の `Attack` / `Defense` も同じ鍵と読む。TECH.md §3.3.40 の「アイテムの属性のキー」）。
GAME_KEYS = (("weapon", "攻撃力"), ("wearable", "防御力"))


def detail_of(item):
    attrs = getattr(item, "attributes", None)
    if isinstance(attrs, dict):
        value = attrs.get("item_detail")
        if isinstance(value, str):
            return value
    return ""


def kind_of(item):
    """この品が入る種類。装備できない品は None。"""
    item_type = getattr(item, "item_type", None)
    if item_type == "weapon":
        return "hand"
    if item_type == "wearable":
        # ponytail: 知らない item_detail は装飾扱い。種類が増えたら表へ足す
        return WEARABLE_KIND.get(detail_of(item), "accessory")
    return None


def stat_of(item, name):
    """品の能力値 `name`（原文の鍵）。読めなければ 0.0。品に在る綴り（英語の世界の `Attack` など）から読む。"""
    attrs = getattr(item, "attributes", None)
    if not isinstance(attrs, dict):
        return 0.0
    try:
        return float(items.attr_get(attrs, name, 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def size_of(item):
    try:
        return (max(1, int(getattr(item, "width_slots", 1) or 1)),
                max(1, int(getattr(item, "height_slots", 1) or 1)))
    except (TypeError, ValueError):
        return (1, 1)


def cell_of_index(index):
    """`current_slots` の添字 → (x, y)。添字は y * COLS + x。"""
    return index % COLS, index // COLS


def top_left(current_slots):
    """占有マスの添字の並びから左上のマス。空なら None。"""
    try:
        indices = [int(i) for i in current_slots]
    except (TypeError, ValueError):
        return None
    if not indices:
        return None
    return cell_of_index(min(indices))


def region_at(x, y):
    """そのマスを含む部位。部位の外なら None。"""
    for name, (rx, ry, rw, rh) in REGIONS.items():
        if rx <= x < rx + rw and ry <= y < ry + rh:
            return name
    return None


def fits(item, x, y):
    """左上を (x, y) に置いたとき、品がその部位に収まるか。収まる部位か None。"""
    name = region_at(x, y)
    if name is None:
        return None
    rx, ry, rw, rh = REGIONS[name]
    w, h = size_of(item)
    if x + w > rx + rw or y + h > ry + rh:
        return None
    return name


def accepts(item, x, y, occupied):
    """ドロップを受けるか。`occupied` は {部位: 別の品の id}。理由の文字列か、通れば None。"""
    kind = kind_of(item)
    if kind is None:
        return "not equipment"
    name = fits(item, x, y)
    if name is None:
        return "outside a region"
    if not takes(name, kind):
        return "wrong region {} for {}".format(name, kind)
    if occupied.get(name):
        return "region {} occupied".format(name)
    return None


def combined(slots, items, game_key, percent):
    """合算。最高値の品はそのまま、残りの同じ種類の品に percent/100 を掛けて足す。

    (最高の品, 合算した値)。候補が無ければ (None, 0.0)。品が1つなら `best` と同じ値になる
    （合算を切っても入れても、1つだけ装備した主人公の数字は変わらない）。
    """
    stat = dict(GAME_KEYS)[game_key]
    chosen = best(slots, items, game_key)
    if chosen is None:
        return None, 0.0
    rest = 0.0
    for name in STAT_REGIONS:
        item = items.get(slots.get(name))
        if item is None or item is chosen or getattr(item, "item_type", None) != game_key:
            continue
        rest += stat_of(item, stat)
    return chosen, stat_of(chosen, stat) + rest * float(percent) / 100.0


def slots_from_positions(positions, items):
    """{id: (x, y)} → {部位: id}。部位の外の品は無視する。"""
    slots = {}
    for item_id, pos in positions.items():
        item = items.get(item_id)
        if item is None or not isinstance(pos, (list, tuple)) or len(pos) < 2:
            continue
        name = fits(item, int(pos[0]), int(pos[1]))
        if name is not None and name not in slots:
            slots[name] = item_id
    return slots


def corner(name):
    """部位の左上のマス (x, y)。"""
    return REGIONS[name][:2]


def goes_into(item, name):
    """その部位に入る品か（種類と大きさ）。"""
    return name in REGIONS and takes(name, kind_of(item)) and fits(item, *corner(name)) == name


def rearranged(slots, items, key, name):
    """品 `key` を部位 `name` へ入れた後の `({部位: 鍵}, 所持品へ戻す品の鍵 | None)`。

    居た品は、入れる品の元の部位に入るならそこへ移る（左右の手の持ち替え）。入らなければ所持品へ戻す。
    """
    after = {region: held for region, held in slots.items() if held != key}
    source = next((region for region, held in slots.items() if held == key), None)
    out = after.get(name)
    after[name] = key
    if out is not None and source is not None and goes_into(items[out], source):
        after[source], out = out, None
    return after, out


def free_cell(held, item, cols=4, rows=6):
    """所持品のマス目で、この品が入る空き (x, 下からの y)。無ければ None。`held` は今ある品の並び。

    位置の無い品（ゲームは位置を決めずに品を作る。GAME.md §2.13.1.6）・重なる品・はみ出す品も、
    空きへ置かれるものとしてマスを数える。数えないと、満杯の所持品に空きがあると答える。
    """
    taken, later = set(), []

    def cells(x, y, size):
        return {(x + dx, y + dy) for dx in range(size[0]) for dy in range(size[1])}

    def first(size):
        for y in range(rows - size[1], -1, -1):
            for x in range(cols - size[0] + 1):
                if not taken & cells(x, y, size):
                    return x, y
        return None

    for other in held:
        pos, size = getattr(other, "grid_pos", None), size_of(other)
        try:
            x, y = int(pos[0]), int(pos[1])
        except (TypeError, ValueError, IndexError):
            later.append(size)
            continue
        here = cells(x, y, size)
        if x < 0 or y < 0 or x + size[0] > cols or y + size[1] > rows or here & taken:
            later.append(size)
        else:
            taken |= here
    for size in sorted(later, key=lambda one: -one[0] * one[1]):
        spot = first(size)
        if spot is not None:
            taken |= cells(spot[0], spot[1], size)
    return first(size_of(item))


def fit_scale(item, name):
    """部位いっぱいに広げる倍率（縦横比は保つ）。1×1 を 2×2 の部位に置けば 2、1×4 の剣は 1。"""
    _rx, _ry, rw, rh = REGIONS[name]
    w, h = size_of(item)
    return max(1, min(rw // w, rh // h))


def best(slots, items, game_key):
    """本体の `equipments[game_key]` に渡す1つ。合算せず最高値のみ。

    `weapon` は手にある武器の中で攻撃力が最高のもの。
    `wearable` は自由枠を除く全部位の防具（盾を含む）の中で防御力が最高のもの。
    候補が無ければ None。同点は REGIONS の並びで先のもの。
    """
    stat = dict(GAME_KEYS)[game_key]
    chosen, top = None, None
    for name in STAT_REGIONS:
        item = items.get(slots.get(name))
        if item is None or getattr(item, "item_type", None) != game_key:
            continue
        value = stat_of(item, stat)
        if top is None or value > top:
            chosen, top = item, value
    return chosen
