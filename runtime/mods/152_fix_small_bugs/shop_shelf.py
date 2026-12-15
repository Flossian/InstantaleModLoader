# -*- coding: utf-8 -*-
"""修正: 店の品を作るとき、ゲームが棚のマスの空きを見ない。

## 原因（GAME.md §2.13.1.6）

店に並ぶのは店主の持ち物で、売買の画面の棚は 4×6 のグリッド（§2.13）。
ゲームは品を作るときに位置を決めず、売買の画面を開いたときに空いているマスへ置く。
品を作る処理は棚の空きを見ないので、初めの品揃えと売買のたびに足す品が 24マスを超えることがある。
入らない品は位置の無いまま持ち物に残る。

## 直し方

品が入る経路は、売買の処理（窓口 `shopping` の ENTER）の中のゲームの生成（`generate_item_in_shopping`・
雛形から並べる `set_item_from_world_data`・売れた品の作り直し。最後のものは生成の入口を通らず品を直に組む。GAME.md §2.13.1.3）と、
売買の処理の前に MOD が生成の入口で作る品（`312_` の入れ替え）がある。
売買の処理の最中に組まれた品（窓口 `items` の BUILD）と、生成の入口で生まれた品（`items.on_made`）に印を付けておく。
売買の画面を開く手前（窓口 `twin_windows` の OPEN の前。メインスレッドで、ゲームが持ち物の辞書を回す前）に、
ゲームが画面を開いたときと同じ順で棚に置いてみる。全部入るなら何もしない（ゲームの並べ方のまま）。

入らない品があるときは、位置の無い品の並べ方を探して位置（`grid_pos`）を先に書く。
ゲームは位置のある品をその位置に置く（GAME.md §2.13.1.6）。
ゲームの順で詰めると、背の高い武器の脇に隙間が残り、合計が24マスに収まる棚でも入らない品が出ていた
（VERIFICATION.md §3.158）。
並べ方を探しても全部は入らないときは、印の付いた品をできるだけ少なく外す。
外す数が同じなら、外すマスの少ない方、それも同じなら持ち物の後ろの品から外す。
外すのは印の付いた品だけで、前からある品は触らない（既にあふれている棚はそのまま）。
印の無い品だけでも入らない棚は、ゲームの順で入らない印の付いた品を外す。

置く順はセーブの位置から読んだもの（GAME.md §2.13.1.6）:
位置のある品を先に置き、位置の無い品は持ち物の順に、上の段から・段の中は左から見て、
品の上の端が入る最初のマスへ置く。
"""
from instantale_modloader import items, shopping, twin_windows, ui

LOG_BASENAME = "shop_shelf.log"

#: 売買の画面の場面名（窓口 `twin_windows` の `call.situation`）。
SHOP_SITUATION = "shop"
#: 印を付ける生成の出どころ。セーブからの組み直し（`generated/dict`）は新しい品ではない。
SOURCES = (items.GENERATED, items.GENERATED_READY_MADE)
#: 売買の画面の棚の列と段（`InventoryGrid` の cols / rows。GAME.md §2.13）。
COLS = 4
ROWS = 6


def _size(item):
    """幅と高さ（マス）。読めなければ 1。"""
    out = []
    for name in ("width_slots", "height_slots"):
        value = getattr(item, name, None)
        out.append(value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 1)
    return tuple(out)


def _pos(item):
    """`grid_pos`（左下の角。段は下から数える）。無い・読めなければ None。"""
    pos = getattr(item, "grid_pos", None)
    if isinstance(pos, (list, tuple)) and len(pos) == 2 and all(
            isinstance(v, int) and not isinstance(v, bool) for v in pos):
        return pos[0], pos[1]
    return None


def _cells(x, y, w, h):
    return {(cx, cy) for cx in range(x, x + w) for cy in range(y, y + h)}


def find_spot(taken, w, h, cols=COLS, rows=ROWS):
    """上の段から・段の中は左から見て、品の上の端が入る最初の位置（左下の角）。無ければ None。"""
    for top in range(rows - 1, -1, -1):
        y = top - h + 1
        if y < 0:
            break
        for x in range(cols - w + 1):
            if not (_cells(x, y, w, h) & taken):
                return x, y
    return None


def misfits(stock, fresh, cols=COLS, rows=ROWS):
    """持ち物 `stock`（`{鍵: 品}`）を棚に置いてみて、入らなかった品のうち `fresh` の鍵にあるものの並び。"""
    taken = set()
    pending = []
    for key, item in stock.items():
        pos = _pos(item)
        if pos is None:
            pending.append(key)
            continue
        w, h = _size(item)
        taken |= {(cx, cy) for cx, cy in _cells(pos[0], pos[1], w, h) if 0 <= cx < cols and 0 <= cy < rows}
    out = []
    for key in pending:
        w, h = _size(stock[key])
        spot = find_spot(taken, w, h, cols, rows)
        if spot is None:
            if key in fresh:
                out.append(key)
            continue
        taken |= _cells(spot[0], spot[1], w, h)
    return out


def _scan(cols=COLS, rows=ROWS):
    """マスを見る順（上の段から・段の中は左から）。段は下から数える。"""
    return [(x, y) for y in range(rows - 1, -1, -1) for x in range(cols)]


def pack(taken, sizes, cols=COLS, rows=ROWS):
    """`taken` の空きに、大きさ `sizes`（`(幅, 高さ)` の並び）の品を全部置ける並べ方を探す。

    置ければ `sizes` と同じ順の位置（左下の角）の並び、置けなければ None。
    見る順で最初の空きのマスは、品の左上の角になるか空きのまま残るかのどちらかなので、
    そのマスごとに「どの大きさの品を置くか・空けるか」を選んで深さ優先で探す（同じ大きさの品は区別しない）。
    """
    order = _scan(cols, rows)
    bit = {cell: 1 << n for n, cell in enumerate(order)}
    mask = 0
    for cell in taken:
        mask |= bit.get(cell, 0)
    shapes = sorted(set(sizes), key=lambda wh: (-wh[0] * wh[1], -wh[1], -wh[0]))
    counts = tuple(sum(1 for size in sizes if size == shape) for shape in shapes)
    need = sum(w * h * c for (w, h), c in zip(shapes, counts))
    slack = len(order) - bin(mask).count("1") - need
    if slack < 0:
        return None
    full = (1 << len(order)) - 1
    failed = set()

    def search(mask, counts, slack):
        if not any(counts):
            return []
        if mask == full or (mask, counts) in failed:
            return None
        free = ~mask & full
        n = (free & -free).bit_length() - 1             # 見る順で最初の空きのマス
        x, top = order[n]
        for index, ((w, h), count) in enumerate(zip(shapes, counts)):
            y = top - h + 1
            if not count or y < 0 or x + w > cols:
                continue
            cover = 0
            for cell in _cells(x, y, w, h):
                cover |= bit[cell]
            if mask & cover:
                continue
            rest = search(mask | cover, counts[:index] + (count - 1,) + counts[index + 1:], slack)
            if rest is not None:
                return [((w, h), (x, y))] + rest
        if slack > 0:
            rest = search(mask | (1 << n), counts, slack - 1)
            if rest is not None:
                return rest
        failed.add((mask, counts))
        return None

    found = search(mask, counts, slack)
    if found is None:
        return None
    spots = {}
    for shape, spot in found:
        spots.setdefault(shape, []).append(spot)
    return [spots[size].pop(0) for size in sizes]


def arrange(stock, fresh, cols=COLS, rows=ROWS):
    """棚に全部入るように並べ方を探す。`(位置を書く {鍵: 位置}, 外す鍵の並び)`。

    ゲームの順で全部入るなら `({}, [])`（触らない）。並べ方を探しても入らないときは、
    `fresh` の鍵の品を少なく外して入る並べ方を探す。印の無い品だけでも入らなければ、
    位置は書かず、ゲームの順で入らない `fresh` の品を外す（`misfits`）。
    """
    if not misfits(stock, set(stock), cols, rows):
        return {}, []
    taken = set()
    pending = []
    for key, item in stock.items():
        pos = _pos(item)
        if pos is None:
            pending.append(key)
            continue
        w, h = _size(item)
        taken |= {(cx, cy) for cx, cy in _cells(pos[0], pos[1], w, h) if 0 <= cx < cols and 0 <= cy < rows}
    sizes = {key: _size(stock[key]) for key in pending}
    removable = [key for key in pending if key in fresh]
    #: 入るかどうかは残す品の大きさの組だけで決まるので、組ごとに1回だけ探す。
    tried = {}

    def fits(keep):
        shape = tuple(sorted(sizes[key] for key in keep))
        if shape not in tried:
            tried[shape] = pack(taken, list(shape), cols, rows) is not None
        return tried[shape]

    if not fits([key for key in pending if key not in removable]):
        return {}, misfits(stock, fresh, cols, rows)
    # 外す品は大きさごとの数で選ぶ。同じ大きさなら持ち物の後ろの品から外す
    groups = {}
    for key in removable:
        groups.setdefault(sizes[key], []).append(key)
    shapes = list(groups)

    def counts_of(total, index=0):
        """大きさごとに外す数の組（合計が `total`）。"""
        if index == len(shapes):
            if total == 0:
                yield ()
            return
        for count in range(min(total, len(groups[shapes[index]])) + 1):
            for rest in counts_of(total - count, index + 1):
                yield (count,) + rest

    #: 外さないと入らないマスの数。外す品のマスがこれに届かない組は、探すまでもなく入らない。
    over = sum(w * h for w, h in sizes.values()) - (cols * rows - len(taken))
    for total in range(len(removable) + 1):
        choices = []
        for counts in counts_of(total):
            if sum(count * shape[0] * shape[1] for shape, count in zip(shapes, counts)) < over:
                continue
            drop = [key for shape, count in zip(shapes, counts) for key in (groups[shape][-count:] if count else [])]
            choices.append(((sum(w * h for w, h in (sizes[key] for key in drop)),
                             sorted(-pending.index(key) for key in drop)), drop))
        choices.sort(key=lambda choice: choice[0])
        for _rank, drop in choices:
            keep = [key for key in pending if key not in drop]
            if fits(keep):
                return dict(zip(keep, pack(taken, [sizes[key] for key in keep], cols, rows))), drop
    return {}, misfits(stock, fresh, cols, rows)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    owner_name = ctx.mod_name or "152_fix_small_bugs"
    #: 前に売買の画面を開いてから生まれた品（id(品) -> 品）。画面を開くたびに空にする。
    made = {}
    #: 売買の処理（窓口 `shopping` の ENTER の orig）の最中か。
    busy = {"on": False}

    def mark(item, obtainer, app):
        """店の品に印を付ける。主人公の品には付けない。"""
        player = getattr(app or ui.find_app(), "player", None)
        if item is not None and (obtainer is None or obtainer is not player):
            made[id(item)] = item

    def born(call):
        """生成の入口で品が生まれた（売買の処理の外で MOD が作る品も。ワーカースレッドのこともある）。"""
        mark(call.item, call.obtainer, call.app)

    items.on_made(ctx, born, owner=owner_name, sources=SOURCES, write=write)

    def built(call):
        """品が組まれた。売買の処理の最中に組まれた品だけを見る（セーブの読み込みでも通るため）。"""
        if busy["on"]:
            mark(call.item, call.obtainer or getattr(call.item, "obtainer", None), None)

    items.on(owner_name, ctx, (items.BUILD,), after=built, write=write)

    def enter_before(_call):
        busy["on"] = True

    def enter_after(_call):
        busy["on"] = False

    shopping.on(owner_name, ctx, (shopping.ENTER,), before=enter_before, after=enter_after, always=True, write=write)

    def before_window(call):
        """売買の画面を組む手前。入らない品があれば並べ方を探し、それでも入らない印の付いた品を外す。"""
        fresh_items = dict(made)
        made.clear()
        if call.situation != SHOP_SITUATION or not fresh_items:
            return
        stock = items.inventory_of(call.left)
        if not stock:
            return
        fresh = {key for key, item in stock.items() if fresh_items.get(id(item)) is item}
        if not fresh:
            return
        spots, drop = arrange(stock, fresh)
        if spots:
            for key, (x, y) in spots.items():
                stock[key].grid_pos = [x, y]
            write("arranged {} goods so that more fit on the {}x{} shelf".format(len(spots), COLS, ROWS))
        for key in drop:
            item = stock.pop(key)
            write("removed {!r} ({}x{}): no room on the {}x{} shelf".format(
                getattr(item, "name", key), *(_size(item) + (COLS, ROWS))))

    twin_windows.on(owner_name, ctx, (twin_windows.OPEN,), before=before_window, write=write)
