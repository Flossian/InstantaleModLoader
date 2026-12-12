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
ゲームが画面を開いたときと同じ順で棚に置いてみて、印の付いた品のうち入らないものを店主の持ち物から外す。
外すのは印の付いた品だけで、前からある品は触らない（既にあふれている棚はそのまま）。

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
        """売買の画面を組む手前。印の付いた品のうち棚に入らないものを外す。"""
        fresh_items = dict(made)
        made.clear()
        if call.situation != SHOP_SITUATION or not fresh_items:
            return
        stock = items.inventory_of(call.left)
        if not stock:
            return
        fresh = {key for key, item in stock.items() if fresh_items.get(id(item)) is item}
        for key in misfits(stock, fresh) if fresh else ():
            item = stock.pop(key)
            write("removed {!r} ({}x{}): no room on the {}x{} shelf".format(
                getattr(item, "name", key), *(_size(item) + (COLS, ROWS))))

    twin_windows.on(owner_name, ctx, (twin_windows.OPEN,), before=before_window, write=write)
