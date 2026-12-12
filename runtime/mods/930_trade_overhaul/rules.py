# -*- coding: utf-8 -*-
"""商談台の式。ゲームにも Kivy にも触らない（検査は `tools/tests/test_wip_trade_overhaul.py`）。

額の向き: 差し引き `net` は主人公が払う側を正にする（買う合計 − 売る合計）。値切りは `net` を下げる。
下げ幅の割合は、台に載せた品の額の合計（買う合計 ＋ 売る合計）を 100% とする。
"""
from instantale_modloader import i18n

BUY, SELL = "buy", "sell"
#: 買う台・売る台のマス（列, 段）。段は、いちばん長い品（4マス）が入る数。
TRAY = (6, 4)
#: 値段の目印（主人公に得・損・変わらない）。
GAIN, LOSS, EVEN = "gain", "loss", "even"

# ------------------------------------------------------------ 値切り
PATIENCE = 3
#: 下げ幅 0% のときの見込みと、1% 下げるごとに減る分。
BASE_CHANCE = 85.0
CHANCE_PER_PERCENT = 4.0
CHANCE_MIN, CHANCE_MAX = 3, 95
#: 断られたとき、出目が見込みをこの数まで超えただけなら、店主が間の額を言い返す。
COUNTER_MARGIN = 35
#: 言い分の重み（LLM が -3〜3 で答える）1つあたりの見込み。
WORDS_STEP = 5
WORDS_LIMIT = 3
TRY_PENALTY = 10
STAR_CHANCE = 4
TONE_CHANCE = 12


def clamp(value, low, high):
    return max(low, min(high, value))


def modifiers(charisma, affinity, tone, tries, stars, words=None):
    """見込みに足す分 `[(鍵, 数), …]`。鍵は画面の呼び名を引くのに使う（`trade_overhaul.CHANCE_LABELS`）。"""
    rows = [("charisma", int(round(clamp(((charisma if charisma is not None else 10) - 10) * 1.5, -20, 20)))),
            ("affinity", int(round(clamp((affinity or 0) / 5.0, -15, 15)))),
            ("tone", int(clamp(tone or 0, -1, 1)) * TONE_CHANCE)]
    if stars:
        rows.append(("stars", int(stars) * STAR_CHANCE))
    if tries:
        rows.append(("tries", -TRY_PENALTY * int(tries)))
    if words is not None:
        rows.append(("words", int(clamp(words, -WORDS_LIMIT, WORDS_LIMIT)) * WORDS_STEP))
    return rows


def chance(percent, rows):
    """応じる見込み（%）。`percent` は元の差し引きからの下げ幅の割合。"""
    total = BASE_CHANCE - CHANCE_PER_PERCENT * max(0.0, float(percent)) + sum(amount for _key, amount in rows)
    return int(round(clamp(total, CHANCE_MIN, CHANCE_MAX)))


def step_of(volume):
    """持ちかける額の刻み。額の合計の 1% 前後の、きりのよい数。"""
    want = max(1.0, float(volume) / 100.0)
    unit = 1
    while unit * 10 <= want:
        unit *= 10
    for times in (5, 2, 1):
        if unit * times <= want:
            return unit * times
    return unit


def asked_net(list_net, volume, ratio, most, standing):
    """つまみの位置 `ratio`（0〜1）の差し引き。1 で `most` % 下げた額。今の額より損な額にはならない。"""
    cut = float(volume) * float(most) / 100.0 * clamp(float(ratio), 0.0, 1.0)
    step = step_of(volume)
    return min(standing, list_net - int(round(cut / step)) * step)


def percent_of(list_net, volume, net):
    return 100.0 * (list_net - net) / volume if volume > 0 else 0.0


def counter_net(standing, asked, share):
    """店主が言い返すときの、今の額と持ちかけた額の間の額。差が小さくて言い返せないなら None。

    `share` は 0〜1 の出目。LLM に台詞を頼む前に決め、台詞の額と取り決める額を揃える。
    """
    gap = standing - asked
    if gap < 4:
        return None
    return standing - max(1, int(gap * (0.25 + 0.35 * clamp(share, 0.0, 1.0))))


def settle(roll, odds, standing, asked, patience, share):
    """持ちかけの結果 `(答え, 新しい今の額, 残りの根気)`。答えは "accept" / "counter" / "refuse"。

    `roll` は 0〜100、`share` は 0〜1 の出目。応じたら今の額は持ちかけた額になる。
    断られると根気が1つ減り、惜しかった回は店主が今の額と持ちかけた額の間（`counter_net`）を言い返す。
    """
    if roll < odds:
        return "accept", asked, patience
    left = max(0, patience - 1)
    countered = counter_net(standing, asked, share)
    if roll - odds <= COUNTER_MARGIN and countered is not None:
        return "counter", countered, left
    return "refuse", standing, left


def split(deal, net):
    """取り決めた差し引き `net` になるように、品ごとの額を割り振る。`deal` は `[(向き, 額), …]`。

    下げ幅を額の大きさに比べて分け、買う品は安く、売る品は高くする。端数は余りの大きい品から1ずつ配るので、
    合計は `net` と必ず一致する。買う品の額は 0 を下回らない（下げ幅の上限は額の合計の半分まで）。
    """
    volume = sum(price for _side, price in deal)
    before = sum(price if side == BUY else -price for side, price in deal)
    cut = int(before - net)
    if not deal or volume <= 0 or cut == 0:
        return [price for _side, price in deal]
    raw = [cut * price / float(volume) for _side, price in deal]
    parts = [int(value // 1) for value in raw]
    order = sorted(range(len(deal)), key=lambda index: raw[index] - parts[index], reverse=True)
    for index in order[:cut - sum(parts)]:
        parts[index] += 1
    return [price - part if side == BUY else price + part for (side, price), part in zip(deal, parts)]


# ------------------------------------------------------------ 並べ方
def arrange(entries, cols, rows):
    """品を並べる。`entries` は ((幅, 高さ), 置きたい位置 or None) の並び（位置の y は上から）。

    置きたい位置に置けない品は、上の段の左から空きを探す。返すのは品ごとの (x, y)。入らない品があれば None。
    """
    used = set()
    out = [None] * len(entries)

    def cells(x, y, w, h):
        return {(i, j) for i in range(x, x + w) for j in range(y, y + h)}

    def free(x, y, w, h):
        return x >= 0 and y >= 0 and x + w <= cols and y + h <= rows and not (cells(x, y, w, h) & used)

    later = []
    for index, (size, spot) in enumerate(entries):
        w, h = max(1, int(size[0])), max(1, int(size[1]))
        if spot is not None and free(int(spot[0]), int(spot[1]), w, h):
            out[index] = (int(spot[0]), int(spot[1]))
            used |= cells(out[index][0], out[index][1], w, h)
        else:
            later.append((index, w, h))
    for index, w, h in later:
        spot = next(((x, y) for y in range(rows - h + 1) for x in range(cols - w + 1) if free(x, y, w, h)), None)
        if spot is None:
            return None
        out[index] = spot
        used |= cells(spot[0], spot[1], w, h)
    return out


def arrange_spill(entries, cols, rows):
    """`arrange` と同じ並べ方で、入らない品は右に足した列へ置く。返すのは (品ごとの (x, y), 列の数)。

    ゲームは店の品をマスの空きを見ずに作るので、棚の品が `cols`×`rows` を超えることがある（はみ出した品は
    ゲームでも位置が空のまま）。置きたい位置に置ける品を先に置き、残りは大きい品から空きへ、それでも入らない品は
    右に列を足して置く。足した列は画面の上だけのもの（ゲームのマスには無い）。
    下に段を足すと、品の詳細の欄を押し上げて画面に収まらなかったので、横に足す。
    """
    got = arrange(entries, cols, rows)
    if got is not None:
        return got, cols
    used = set()
    out = [None] * len(entries)
    total = cols

    def cells(x, y, w, h):
        return {(i, j) for i in range(x, x + w) for j in range(y, y + h)}

    def free(x, y, w, h):
        return x >= 0 and y >= 0 and x + w <= total and y + h <= rows and not (cells(x, y, w, h) & used)

    later = []
    for index, (size, spot) in enumerate(entries):
        w, h = max(1, int(size[0])), min(rows, max(1, int(size[1])))
        if spot is not None and free(int(spot[0]), int(spot[1]), w, h):
            out[index] = (int(spot[0]), int(spot[1]))
            used |= cells(out[index][0], out[index][1], w, h)
        else:
            later.append((index, w, h))
    later.sort(key=lambda row: (-row[1] * row[2], -row[2]))
    for index, w, h in later:
        while True:
            spot = next(((x, y) for y in range(rows - h + 1) for x in range(total - w + 1) if free(x, y, w, h)), None)
            if spot is not None:
                break
            total += 1
        out[index] = spot
        used |= cells(spot[0], spot[1], w, h)
    return out, total


def receive(staying, coming, cols, rows):
    """残る品の間に、受け取る品を大きい順に置けるか。`staying` は `[((幅, 高さ), (x, 上からの y)), …]`。"""
    order = sorted(coming, key=lambda size: (-size[0] * size[1], -size[1]))
    return arrange(list(staying) + [(size, None) for size in order], cols, rows) is not None


# ------------------------------------------------------------ 店主の探し物・目玉・お得意さま
#: 品の種類。鍵は控えと LLM への頼みに使う。`details` は品の `item_detail`。`rates` は買い取りの倍率の下と上、
#: `count` は引き取る数の下と上。高い品ほど倍率と数を抑える。
KINDS = {
    "weapon": {"name": i18n.mark("武器"), "rates": (1.3, 1.6), "count": (1, 1), "details": (
        "small_weapon", "medium_weapon", "large_weapon", "long_weapon", "throwable_weapon")},
    "armor": {"name": i18n.mark("防具"), "rates": (1.3, 1.6), "count": (1, 1), "details": (
        "headgear", "body_armor", "legwear", "gauntlets", "shield")},
    "accessory": {"name": i18n.mark("装身具"), "rates": (1.3, 1.6), "count": (1, 1), "details": ("accessory",)},
    "clothing": {"name": i18n.mark("衣類"), "rates": (1.5, 2.0), "count": (1, 2), "details": ("clothing",)},
    "food": {"name": i18n.mark("食料"), "rates": (1.6, 2.2), "count": (2, 3), "details": ("food", "mushroom")},
    "drink": {"name": i18n.mark("飲み物"), "rates": (1.6, 2.2), "count": (2, 3), "details": ("drink",)},
    "plant": {"name": i18n.mark("草木"), "rates": (1.6, 2.2), "count": (2, 3), "details": ("plant", "herb")},
    "medicine": {"name": i18n.mark("薬"), "rates": (1.5, 2.0), "count": (1, 2), "details": ("medicine", "potion")},
    "tool": {"name": i18n.mark("道具"), "rates": (1.5, 2.0), "count": (1, 2), "details": ("tool",)},
    "document": {"name": i18n.mark("書物"), "rates": (1.5, 2.0), "count": (1, 2), "details": ("document", "scroll")},
    "creature": {"name": i18n.mark("生き物の素材"), "rates": (1.6, 2.2), "count": (2, 3), "details": (
        "creature", "creature_part")},
    "metal": {"name": i18n.mark("鉱石・金属"), "rates": (1.6, 2.2), "count": (2, 3), "details": ("ore", "metal")},
    "gem": {"name": i18n.mark("宝石"), "rates": (1.3, 1.6), "count": (1, 1), "details": ("gem",)},
    "treasure": {"name": i18n.mark("骨董・財宝"), "rates": (1.3, 1.6), "count": (1, 1), "details": (
        "treasure", "relic")},
    "scrap": {"name": i18n.mark("廃材"), "rates": (1.6, 2.2), "count": (2, 3), "details": ("scrap",)},
    "other": {"name": i18n.mark("変わった素材"), "rates": (1.5, 2.0), "count": (1, 2), "details": (
        "magical_material", "liquid_material", "other_material")},
}
SEEK_COUNT = 2
SEEK_DAYS = (12, 24)
SPECIAL_DAYS = 10
#: お得意さまの ★ が付く点（取引した日に1点、探し物を渡すと1つにつき1点）。
STAR_AT = (3, 8, 16)
#: ★ で目玉が2品になる段と、探し物の倍率に足す段・量。
STAR_SPECIAL, STAR_SEEK, SEEK_BONUS = 2, 3, 0.2


def kind_of(detail):
    """品の `item_detail` から種類の鍵。表に無ければ None。"""
    return next((key for key, row in KINDS.items() if detail in row["details"]), None)


def stars_of(points):
    return sum(1 for need in STAR_AT if (points or 0) >= need)


def star_progress(points):
    """次の ★ までの `(済んだ点, 要る点)`。もう無ければ `(1, 1)`。"""
    points = int(points or 0)
    last = 0
    for need in STAR_AT:
        if points < need:
            return points - last, need - last
        last = need
    return 1, 1


def seek_rate(row, stars):
    return round(float(row.get("rate") or 1.0) + (SEEK_BONUS if stars >= STAR_SEEK else 0.0), 1)


def live_seeks(shop, day):
    """今も探している品。期限を過ぎた・数が揃った・日付が巻き戻った（前のセーブを読んだ）ものは外す。"""
    found = shop.get("seek") or {}
    made, until = found.get("made"), found.get("until")
    if not isinstance(day, int) or not isinstance(made, int) or not isinstance(until, int) or not made <= day < until:
        return []
    return [row for row in found.get("rows") or ()
            if isinstance(row, dict) and row.get("kind") in KINDS and int(row.get("left") or 0) > 0]


def seek_due(shop, day):
    """探し物を決め直す頃か。数が揃って空になっても、期限までは次を出さない。"""
    found = shop.get("seek") or {}
    made, until = found.get("made"), found.get("until")
    return not isinstance(made, int) or not isinstance(until, int) or not made <= day < until


def make_seeks(answers, barred, day, rng):
    """探し物を決める。`answers` は LLM の答え `[{"kind", "reason"}, …]`、`barred` は店に並んでいる種類。

    使えない答え（知らない種類・店に並んでいる・重なった）は飛ばし、足りない分は理由なしで種類を選ぶ。
    """
    rows, seen = [], set(barred)
    for answer in answers or ():
        kind = str((answer or {}).get("kind") or "").strip().lower()
        if kind in KINDS and kind not in seen and len(rows) < SEEK_COUNT:
            seen.add(kind)
            rows.append({"kind": kind, "reason": " ".join(str(answer.get("reason") or "").split())})
    rest = [kind for kind in KINDS if kind not in seen]
    while len(rows) < SEEK_COUNT and rest:
        rows.append({"kind": rest.pop(rng.randrange(len(rest))), "reason": ""})
    for row in rows:
        table = KINDS[row["kind"]]
        row["rate"] = round(rng.uniform(*table["rates"]), 1)
        row["left"] = rng.randint(*table["count"])
    return {"made": day, "until": day + rng.randint(*SEEK_DAYS), "rows": rows}


def special_due(shop, day, ids):
    """目玉を決め直す頃か。`ids` は今の棚の品の id。

    期限の間でも、決めたときの棚の品が1つも残っていなければ決め直す（312 の入れ替えで品の id が全部替わる）。
    目玉が買われただけなら、ほかの品が残っているので決め直さない。
    """
    found = shop.get("special") or {}
    made, until = found.get("made"), found.get("until")
    if not isinstance(made, int) or not isinstance(until, int) or not made <= day < until:
        return True
    shelf = found.get("shelf")
    return bool(shelf) and not set(shelf) & set(ids)


def make_specials(ids, stars, day, percent, rng):
    """目玉の品。`ids` は店の品の id（決めたときの棚として `shelf` に控える）。"""
    count = 2 if stars >= STAR_SPECIAL else 1
    pool = sorted(ids)
    picked = [pool.pop(rng.randrange(len(pool))) for _ in range(min(count, len(pool)))]
    return {"made": day, "until": day + SPECIAL_DAYS, "ids": picked, "percent": int(percent), "shelf": sorted(ids)}


def live_specials(shop, day):
    """今の目玉 `{品の id: 値引きの %}`。"""
    found = shop.get("special") or {}
    made, until = found.get("made"), found.get("until")
    if not isinstance(day, int) or not isinstance(made, int) or not isinstance(until, int) or not made <= day < until:
        return {}
    return {str(ident): int(found.get("percent") or 0) for ident in found.get("ids") or ()}


def patience_left(shop, day):
    """その日の残りの根気。日が変わると戻る（画面を開き直しただけでは戻らない）。"""
    found = shop.get("haggle") or {}
    used = int(found.get("used") or 0) if found.get("day") == day else 0
    return max(0, PATIENCE - used)


def spend_patience(shop, day, left):
    shop["haggle"] = {"day": day, "used": PATIENCE - left}


def forgettable(shop, day):
    """消してよい控えか（訪ねただけの店が溜まらないように）。取引の点・探し物・目玉・その日に使った根気があれば残す。"""
    return (not shop.get("points") and seek_due(shop, day) and not live_specials(shop, day)
            and patience_left(shop, day) == PATIENCE)


def record_deal(shop, day, sold_kinds):
    """取引の後。探し物の残りの数とお得意さまの点を進める。渡した探し物の数を返す。"""
    delivered = 0
    rows = live_seeks(shop, day)
    for kind in sold_kinds:
        row = next((row for row in rows if row["kind"] == kind and row["left"] > 0), None)
        if row is not None:
            row["left"] -= 1
            delivered += 1
    points = int(shop.get("points") or 0) + delivered
    if shop.get("last") != day:
        points += 1
        shop["last"] = day
    shop["points"] = points
    return delivered
