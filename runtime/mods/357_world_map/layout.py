# -*- coding: utf-8 -*-
"""街を地図の上に並べる計算と、名札・現在地の印の置き場所（Kivy もゲームも使わない）。

座標は横 `W`・縦 `H` の地図での画素で、左上が (0, 0)。
"""
import math
import random
import zlib

from . import atlas

W, H = 1536, 1024
#: 街の絵の幅（画素）。
WIDTHS = {"village": 184, "town": 227, "city": 287}
EDGES = (.105, .895, .155, .82)      # 街の中心を置ける範囲（左・右・上・下）
TRIES = 32000               # 配置の案を試す回数 × 道の本数
REFINE = 1800               # 選んだ案の街を、1つずつ動かして良くする回数
QUICK = (100, 800)          # 位置だけを決めるときの、案の数と動かす回数（画面を開く途中で計算するので、止まって見えない量にする）


def _tree(towns):
    """最初の街を根にした木。`(根, 近い順の深さ, 子)`。離れた島は、根の子として扱う。"""
    keys = sorted(towns, key=atlas._order)
    near = {k: [] for k in keys}
    for road in atlas.edges(towns):
        a, b = road.split("-")
        near[a].append(b)
        near[b].append(a)
    root = keys[0]
    hop, kids, queue = {root: 0}, {k: [] for k in keys}, [root]
    for start in keys:
        if start not in hop:
            hop[start] = 1
            kids[root].append(start)
            queue.append(start)
        while queue:
            here = queue.pop(0)
            for other in sorted(near[here], key=atlas._order):
                if other not in hop:
                    hop[other] = hop[here] + 1
                    kids[here].append(other)
                    queue.append(other)
    # 子どうしがつながる世界（環状）は、つながりを順にたどった並びにする
    for parent, rest in kids.items():
        rest, order = list(rest), []
        while rest:
            here = next((c for c in rest if sum(n in rest for n in near[c]) < 2), rest[0])
            while here is not None:
                order.append(here)
                rest.remove(here)
                here = next((n for n in near[here] if n in rest), None)
        kids[parent] = order
    return root, hop, kids


def _crossing(p, q, r, s):
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return side(p, q, r) * side(p, q, s) < 0 and side(r, s, p) * side(r, s, q) < 0


def arrange(towns, seed, quick=False):
    """街の中心 `{id: (x, y)}`。最初の街を中央に置いて放射状に並べ、道が重ならず長く見える案を選ぶ。

    `quick` が真なら、試す回数を `QUICK` に減らす。"""
    if not towns:
        return {}
    rng = random.Random(seed)
    root, hop, kids = _tree(towns)
    if len(towns) == 1:
        return {root: (W * .5, H * .48)}
    roads = [tuple(r.split("-")) for r in atlas.edges(towns)]
    far = max(hop.values())
    keys = list(hop)
    crowd = min(1.0, math.sqrt(9.0 / len(keys)))     # 街が多いほど、詰めて並べる

    def share(key):
        def leaves(k):
            return sum(map(leaves, kids[k])) or 1

        def depth(k):
            return 1 + max([depth(c) for c in kids[k]], default=0)
        return leaves(key) * (1 + .25 * depth(key))
    shares = {k: share(k) for k in keys}

    def inside(x, y):
        return min(W * EDGES[1], max(W * EDGES[0], x)), min(H * EDGES[3], max(H * EDGES[2], y))

    def attempt():
        pos = {root: (W * (.5 + rng.uniform(-.06, .06)), H * (.49 + rng.uniform(-.05, .05)))}
        cx, cy = pos[root]
        start = rng.uniform(0, 360)

        def put(key, low, high):
            total = sum(shares[c] for c in kids[key]) or 1
            at, swirl = low, rng.uniform(-34, 34)
            for child in kids[key]:
                wide = (high - low) * shares[child] / total
                mid = at + wide / 2 + rng.uniform(-14, 14) + swirl * (hop[child] > 1)
                turn, reach = math.radians(mid), (hop[child] / far) ** .85 * rng.uniform(.9, 1.1)
                pos[child] = inside(cx + W * .4816 * reach * math.cos(turn), cy + H * .4704 * reach * math.sin(turn))
                put(child, mid - wide / 2, mid + wide / 2)
                at += wide
        put(root, start, start + 360)
        return pos

    def score(pos):
        gaps = [math.hypot((pos[a][0] - pos[b][0]) / 375, (pos[a][1] - pos[b][1]) / 335) / crowd
                for i, a in enumerate(keys) for b in keys[:i]]
        gap, bad = min(gaps), sum(1.4 * (.95 - g) + 3 * max(0, .78 - g) for g in gaps if g < .95)
        bad += sum(_crossing(pos[a], pos[b], pos[c], pos[d])
                  for i, (a, b) in enumerate(roads) for c, d in roads[:i] if not {a, b} & {c, d})
        longest = 0
        for a, b in roads:
            (ax, ay), (bx, by) = pos[a], pos[b]
            dx, dy = bx - ax, by - ay
            length = max(1.0, math.hypot(dx, dy))
            longest = max(longest, length / H)
            for k in keys:                       # 道が無関係な街のそばを通らない
                if k not in (a, b):
                    x, y = pos[k]
                    t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (length * length)))
                    away = math.hypot(ax + dx * t - x, ay + dy * t - y) / (H * .19 * crowd)
                    bad += (1 - away) * 2.4 + .8 if away < 1 else 0
            # 街の絵と名札の外に、道の見える長さを残す
            across, up = dx / length, dy / length
            hidden = sum(1 / max(1e-3, math.hypot(across / 130, up / tall)) for tall in (130, 102)) * crowd
            bad += max(0, 85 - (length - hidden)) / 85 * .7
        xs, ys = [p[0] / W for p in pos.values()], [p[1] / H for p in pos.values()]
        return min(gap, 1.5) * 2 - 3 * bad + max(xs) - min(xs) + max(ys) - min(ys) - .9 * longest

    tries, steps = QUICK if quick else (max(1000, TRIES // max(1, len(roads))), REFINE * (1 + len(keys) // 10))
    best = max((attempt() for _ in range(tries)), key=score)
    top = score(best)
    for step in range(steps):
        key, reach = rng.choice(keys), 150 * (1 - step / steps) + 12
        x, y = best[key]
        moved = dict(best)
        moved[key] = inside(x + rng.gauss(0, reach), y + rng.gauss(0, reach))
        mark = score(moved)
        if mark > top:
            best, top = moved, mark
    return best


def bends(towns, pos, seed, roads=None):
    """道の途中で通る点 `{道の鍵: (x, y)}`。まっすぐに見えないように横へずらし、関係のない街から離れる側と量を選ぶ。

    `roads` は決める道の鍵（無ければ全部）。"""
    out = {}
    for road in atlas.edges(towns) if roads is None else roads:
        a, b = road.split("-")
        (ax, ay), (bx, by) = pos[a], pos[b]
        rng = random.Random("{}:{}".format(seed, road))
        found = []
        for side in (-1, 1):
            for lean in (rng.uniform(.07, .13), .18, .24):
                middle = ((ax + bx) / 2 - (by - ay) * lean * side, (ay + by) / 2 + (bx - ax) * lean * side)
                line = atlas.curve([pos[a], middle, pos[b]], 10)
                clear = min([math.hypot(x - px, (y - py) * 1.15) for k, (px, py) in pos.items() if k not in (a, b) for x, y in line],
                            default=W)
                inside = 40 < middle[0] < W - 40 and 40 < middle[1] < H - 60
                found.append((min(clear, 185) - lean * 60 + rng.random() * 4 - (0 if inside else 100), middle))
        out[road] = max(found)[1]
    return out


def late_bends(towns, places, known, seed, own=False):
    """曲がりを保存していない道（地図を作った後に開いた道）の、途中で通る点 `{道の鍵: [[x, y]]}`。絵の左上からの割合。

    `places` は画面に出す街の位置、`known` は保存してある曲がり。`own`（自分で用意した絵）では、書いていない道はまっすぐ引く決まりなので、
    ほかの街の絵に掛かる道だけを曲げる。画面を描くたびに呼ばれるので、要る道だけを計算する。"""
    roads = [r for r in atlas.edges(towns) if r not in known and all(k in places for k in r.split("-"))]
    if own:
        roads = [r for r in roads if _blocked(r, towns, places)]
    if not roads:
        return {}
    found = bends(towns, {k: (p["x"] * W, p["y"] * H) for k, p in places.items()}, zlib.crc32(str(seed).encode("utf-8")), roads)
    return {road: [[x / W, y / H]] for road, (x, y) in found.items()}


def _blocked(road, towns, places):
    """まっすぐ引くと、ほかの街の絵に掛かるか。"""
    ends = road.split("-")
    line = atlas.resample([(places[k]["x"], places[k]["y"]) for k in ends], .004)
    others = [(p["x"], p["y"]) + tuple(v * .4 for v in atlas.town_box(p, towns[k].get("size"))) for k, p in places.items() if k not in ends]
    return len(atlas.outside(line, others)) < len(line)


def positions(towns, seed):
    """街の位置と道の曲がりだけを決める（自分で用意した絵に、初めて名前を重ねるとき）。メインスレッドで呼ばれる。"""
    seed = zlib.crc32(str(seed).encode("utf-8"))
    pos = arrange(towns, seed, quick=True)
    bend = bends(towns, pos, seed)
    return {"towns": {k: {"x": round(x / W, 4), "y": round(y / H, 4)} for k, (x, y) in pos.items()}, "groups": [],
            "roads": {r: [[round(x / W, 4), round(y / H, 4)]] for r, (x, y) in bend.items()}, "dark": False}


def tag_spots(places, dots, here, room, tag_height, pin):
    """名札と現在地の印の置き場所。道と、ほかの街・名札に重ならない所を選ぶ。

    `places` は `{id: (中心x, 中心y, 絵の幅の半分, 絵の高さの半分, 名札の幅)}`、`dots` は街の絵の外に見える道の点、
    `room` は地図の `(幅, 高さ)`、`pin` は現在地の印の `(幅の半分, 高さ)`。
    戻り値は `({id: (名札の中心x, 上端y)}, (印の先端x, y) か None)`。
    """
    def hits(x0, y0, x1, y1):
        return sum(x0 < x < x1 and y0 < y < y1 for x, y in dots)

    spots, boxes, wide_room, high_room = {}, [], room[0], room[1]
    for key, (x, y, w, h, wide) in places.items():
        half, found = wide / 2.0, []
        choices = ((0, y + h), (-w * .6, y + h * .97), (w * .6, y + h * .97), (0, y - h - tag_height * 1.05),
                   (-half - 8, y + h * .9), (half + 8, y + h * .9))
        for rank, (shift, top) in enumerate(choices):
            cx = min(max(x + shift, half + 2), wide_room - half - 2)
            top = min(max(top, 2), high_room - tag_height - 2)
            box = (cx - half, top, cx + half, top + tag_height)
            cost = hits(*box) * 3 + rank * 2 + (40 if key == here and rank == 3 else 0)
            cost += sum(60 for b in boxes if b[0] < box[2] and box[0] < b[2] and b[1] < box[3] and box[1] < b[3])
            cost += sum(40 for other, (ox, oy, ow, oh, _t) in places.items() if other != key
                        and abs(ox - cx) < ow + half and abs(oy - top - tag_height / 2.0) < oh + tag_height / 2.0)
            found.append((cost, rank, cx, top, box))
        _cost, _rank, cx, top, box = min(found)
        spots[key] = (cx, top)
        boxes.append(box)
    if here not in places:
        return spots, None
    x, y, w, h, _wide = places[here]
    half, tall = pin

    def price(x0, y0, x1, y1):
        return hits(x0, y0, x1, y1) + sum(60 for b in boxes if b[0] < x1 and x0 < b[2] and b[1] < y1 and y0 < b[3])
    at = min(((price(x + dx - half, y - h * up - tall, x + dx + half, y - h * up) + abs(dx) / (w * 8 + 1), dx, up)
              for dx, up in ((0, 1), (-w * .62, .62), (w * .62, .62))))
    return spots, (x + at[1], y - h * at[2])
