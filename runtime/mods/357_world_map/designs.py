# -*- coding: utf-8 -*-
"""絵地図のほかのデザイン（numpy と Pillow。Kivy もゲームも使わない）。

どのデザインも、街の位置・陸と水の形・AI の選択は絵地図（`draw.py`）と同じ物を使い、描き方だけを変える。

| デザイン | 街 | 地形 |
|---|---|---|
| `Simple` | 二重丸 | 段で塗り分けた高さと等高線。山と木は小さな記号 |
| `Holo` | 四角の塊を並べた区画図（`blocks`） | 真上から見た六角のマス目 |
| `Etch` | 絵地図と同じ絵を、1色の線画に直した物 | 紙の色のまま。海岸に横線 |
| `Star` | 星 | 夜空。陸は淡い線だけ |
"""
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import atlas, catalog
from .draw import H, W, _blur, _cut, _lay, _noise, _Painter, _rings

#: 山の記号を置く地面と、木の記号を置く地面（シンプル）。
ROCKY = ("荒れ地", "岩場", "黒い岩地", "赤い土", "灰の土地", "月面", "氷原")
WOODED = ("草地", "森の緑", "湿地", "桃色の大地", "黄色の大地", "空色の大地", "紫の大地", "雪原")
MARKS = 5200                # 山と木の記号を置いてみる回数
CYAN, AMBER = (84, 214, 240), (255, 176, 66)
HEX = 15                    # 六角のマスの半径
PLATE = {"village": 43, "town": 61, "city": 82}     # 街を載せる六角の台の半径（ホログラム）
#: 街区の細かさと道の幅（ホログラム）。
LOTS = {"village": (8, 5), "town": (8.5, 3.6), "city": (9, 3.4)}
#: 街区を空き地にする割合。
EMPTY = {"village": .28, "town": .05, "city": .03}


def _image(field):
    return Image.fromarray(np.clip(field, 0, 255).astype(np.uint8), "RGB")


def _screen(a, b):
    """光を重ねる（足しても白を超えない）。"""
    return 255 - (255 - a) * (255 - b) / 255


def _glow(image, rows):
    """光をにじませる。`rows` は `(広がり, 強さ)`。"""
    return sum(np.asarray(image.filter(ImageFilter.GaussianBlur(size)), np.float32) * power for size, power in rows).clip(0, 255)


def _contour(field, gap, wide=1.):
    """等高線。"""
    value = field / gap
    gy, gx = np.gradient(value)
    return np.clip(wide - np.abs(value - np.round(value)) / np.maximum(np.hypot(gx, gy), 1e-4), 0, 1)


def _outline(mask, blur, wide=1.25):
    """形の縁の線。"""
    return np.clip(wide - np.abs(_blur(mask, blur) - .5) * 2.6, 0, 1)


def _tint(color, amount):
    return tuple(int(v * amount) for v in color)


def _hexagon(x, y, radius):
    return [(x + radius * np.sin(turn), y + radius * np.cos(turn)) for turn in np.arange(6) * np.pi / 3]


class _Design(_Painter):
    dark = True
    line = None             # 道の線と縁の色。None なら絵地図と同じ

    def forms(self):
        """陸・水・高さの形を決める。"""
        mix, _bog = self.shape()
        self.textures(np.zeros((H, W, 3), np.float32), mix, np.zeros((H, W), np.float32))       # `fill` の使う `built` を決める
        self.edge = _cut(_blur(self.alpha, 2), .5)
        self.wet = _cut(_blur(self.water, 1.5), .5) * (self.alpha > .3)
        ridge = np.clip(1 - np.abs(2 * _noise(self.seed, 300, 5, 4) - 1), 0, 1)
        self.high = .6 * _noise(self.seed, 260, 6, 4) + .4 * ridge ** 1.6
        land = self.edge * (1 - self.wet)       # 水ぎわに残る細い筋は消す
        shape = Image.fromarray((land * 255).astype(np.uint8), "L").filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(11))
        self.land = np.minimum(land, np.asarray(shape, np.float32) / 255)

    def size(self, key):
        return self.towns[key]["size"]

    def marks(self, radius):
        """絵の代わりに印を置くデザインで、街の大きさを印に合わせる。"""
        for key in self.keys:
            self.dims[key] = (radius[self.size(key)],) * 2


class Simple(_Design):
    def paint(self):
        self.forms()
        paper, wet, edge = self.paper, self.wet, self.edge
        self.dark = bool(paper.get("dark"))
        soil, ink = np.array(paper["soil"], np.float32), paper["ink"]
        own = self.color * (soil.mean() / np.maximum(self.color.mean(-1, keepdims=True), 1)) ** .8
        land = (soil * .68 + own * .32) * (1 + (np.floor(self.high * 9) / 9 - .45) * .26)[..., None]
        land = _lay(land, ink, _contour(self.high, 1 / 9.) * .20)
        sea = np.array(paper["water"], np.float32) * (1.12 - .22 * np.clip((_blur(wet, 16) - .5) * 2, 0, 1))[..., None]
        sea = _lay(sea, (255, 255, 255), _rings(1 - wet, ((6, .7), (13, .45), (21, .28))) * wet * (.3 if self.dark else .5))
        land = land * (1 - wet[..., None]) + sea * wet[..., None]
        land = _lay(land, ink, .7 * np.clip(1 - np.abs(_blur(wet, 1.2) - .5) * 2.4, 0, 1))
        back = np.broadcast_to(np.array(paper["base"], np.float32), land.shape)
        back = _lay(back, paper["stain"], np.clip(_blur(edge, 60) * 1.7, 0, 1) * .6)
        back = _lay(back, paper["ripple"], _rings(edge, ((6, .36), (12, .22), (20, .12))) * (1 - edge))
        rgb = _lay(back * (1 - edge[..., None]) + land * edge[..., None], ink, .85 * _outline(edge, 1.3))
        self.marks({"village": 13, "town": 18, "city": 25})
        # 記号と印は2倍の大きさで描いて縮める
        image = _image(rgb).resize((W * 2, H * 2), Image.LANCZOS)
        pen = ImageDraw.Draw(image)
        self.symbols(pen, rgb)
        for key in self.keys:
            self.ring(pen, key)
        return image.resize((W, H), Image.LANCZOS), self.data()

    def ring(self, pen, key):
        """街の印。都市は金の丸を入れた二重丸、街は二重丸、村は小さい点の丸。"""
        x, y, radius, size = self.pos[key][0] * 2, self.pos[key][1] * 2, self.dims[key][0] * 1.6, self.size(key)
        dark, white = _tint(self.paper["ink"], .8), (236, 226, 206) if self.dark else (250, 244, 228)

        def disc(r, color):
            pen.ellipse((x - r, y - r, x + r, y + r), fill=color)
        disc(radius + 5, dark)
        disc(radius, white)
        if size == "village":
            disc(radius * .4, dark)
        else:
            disc(radius * .55 + 3, dark)
            disc(radius * .55, (196, 150, 62) if size == "city" else white)

    def symbols(self, pen, rgb):
        """山と木の記号。その場所に近い街の地面で、どちらを置くかを決める。"""
        rng, ink = np.random.default_rng((self.seed, 5)), tuple(self.paper["ink"])
        clump, put = _noise(self.seed, 120, 55, 3), []
        road = np.array([point for line in self.lines.values() for point in line], np.float32).reshape(-1, 2)
        leaf = (92, 104, 92) if self.dark else (96, 128, 84)
        spots = zip(rng.uniform(30, W - 30, MARKS), rng.uniform(40, H - 20, MARKS), rng.random(MARKS), rng.random(MARKS))
        for x, y, u, v in sorted(spots, key=lambda spot: spot[1]):
            i, j = int(y), int(x)
            around = slice(max(0, i - 26), i + 8), slice(max(0, j - 16), j + 16)
            if self.edge[around].min() < .9 or self.wet[around].max() > .1:
                continue
            if any(abs(self.pos[k][0] - x) < 92 and abs(self.pos[k][1] - y) < 66 for k in self.keys) \
                    or (len(road) and np.hypot(road[:, 0] - x, road[:, 1] - y + 8).min() < 24):
                continue
            ground = self.place(self.keys[int(self.near[:, i // 2, j // 2].argmax())])["ground"]
            hill = (ground in ROCKY and clump[i, j] > .50) or self.high[i, j] > .73
            if not hill and clump[i, j] < (.53 if ground in WOODED else .66):
                continue
            gap = 30 if hill else 13
            if any(abs(a - x) < (gap + wide) * .525 and abs(b - y) < (gap + wide) * .31 for a, b, wide in put):
                continue
            put.append((x, y, gap))
            x, y, tone = x * 2, y * 2, rgb[i, j].clip(0, 255)
            if hill:
                wide, tall = 26 + 12 * u, 30 + 18 * v
                peak = (x + 4 * (u - .5), y - tall)
                pen.polygon([(x - wide, y), peak, (x + wide, y)], fill=tuple(int(min(255, c * 1.10)) for c in tone))
                pen.polygon([peak, (x + wide, y), (x + wide * .22, y), (x + wide * .05, y - tall * .45)], fill=_tint(tone, .72))
                pen.line([(x - wide, y), peak, (x + wide, y)], fill=ink, width=3, joint="curve")
            else:
                r = 9 + 3 * u
                pen.line((x, y, x, y - 8), fill=ink, width=3)
                pen.ellipse((x - r, y - 8 - r * 2, x + r, y - 6), fill=tuple(int(a * .55 + b * .45) for a, b in zip(tone, leaf)), outline=ink, width=2)


class Holo(_Design):
    line = ("#ffb042", "#2c1602")

    def paint(self):
        self.forms()
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        away = np.hypot(xx - W / 2, yy - H / 2)
        back = np.array((4, 9, 15), np.float32) + np.array((3, 22, 32), np.float32) * np.clip(1 - away / 900, 0, 1)[..., None]
        light = np.asarray(self.cells(), np.float32)
        coast = np.clip(1.3 - np.abs(_blur(self.land, 2.2) - .5) * 2.6, 0, 1)
        light = _lay(light, (90, 240, 255), coast)
        turn = (np.arctan2(yy - H / 2, xx - W / 2) + .9) % (2 * np.pi)          # レーダーの光
        sweep = np.clip(1 - turn / 1.1, 0, 1) ** 2 * np.clip(turn / .02, 0, 1) * (away < 620)
        light = light + np.array((20, 110, 120), np.float32) * (sweep * .36)[..., None]
        image = _image(light)
        self.scale(ImageDraw.Draw(image, "RGBA"))
        plates = Image.new("RGBA", (W * 3, H * 3))                              # 街は3倍の大きさで描いて縮める
        pen = ImageDraw.Draw(plates)
        for key in self.keys:
            self.town(pen, key, 3)
        image = Image.alpha_composite(image.convert("RGBA"), plates.resize((W, H), Image.LANCZOS)).convert("RGB")
        light = _screen(np.asarray(image, np.float32), _glow(image, ((2, .45), (9, .45), (30, .40)))) * (.86 + .14 * (yy % 3 < 2))[..., None]
        return _image(_screen(back, light)), self.data()

    def cells(self):
        """六角のマス目。陸は高い所ほど明るく塗り、海は線だけ。"""
        image = Image.new("RGB", (W * 2, H * 2))
        pen, step = ImageDraw.Draw(image), HEX * 3 ** .5
        for row in range(int(H / (HEX * 1.5)) + 2):
            y = row * HEX * 1.5
            for column in range(int(W / step) + 2):
                x = (column + row % 2 / 2.) * step
                i, j = min(H - 1, int(y)), min(W - 1, int(x))
                shape = [(a * 2, b * 2) for a, b in _hexagon(x, y, HEX - 1.6)]
                if self.land[i, j] > .5:
                    e = np.floor(np.clip((self.high[i, j] - .25) * 2, 0, 1) * 5) / 5
                    pen.polygon(shape, fill=(int(3 + 7 * e), int(15 + 44 * e), int(24 + 54 * e)), outline=(int(6 + 18 * e), int(42 + 66 * e), int(56 + 74 * e)))
                else:
                    pen.polygon(shape, outline=(6, 24, 34))
        return image.resize((W, H), Image.LANCZOS)

    @staticmethod
    def scale(pen):
        """中心からの距離の輪と目盛り。"""
        x, y = W / 2., H / 2.
        for r in (200, 410, 620):
            pen.ellipse((x - r, y - r, x + r, y + r), outline=(70, 190, 210, 80), width=1)
        for step in range(72):
            c, s, far = np.cos(step * np.pi / 36), np.sin(step * np.pi / 36), 636 if step % 6 == 0 else 627
            pen.line((x + 620 * c, y + 620 * s, x + far * c, y + far * s), fill=(90, 220, 240, 150), width=1)

    def town(self, pen, key, k):
        """六角の台と、その上の区画図。高い塊ほど明るく、中心になる建物は橙。"""
        (x, y), size = self.pos[key], self.size(key)
        radius = PLATE[size] * (.5 + .5 * self.crowd)
        pen.polygon([(a * k, b * k) for a, b in _hexagon(x, y, radius)], fill=(5, 17, 26, 240), outline=(110, 240, 255, 255), width=2 * k)
        pen.polygon([(a * k, b * k) for a, b in _hexagon(x, y, radius * 1.09)], outline=(70, 190, 215, 130), width=k)
        rows = blocks(np.random.default_rng((self.seed, zlib.crc32(key.encode("utf-8")))), kind(self.place(key)["picture"]), size)
        for x0, y0, x1, y1, high, main in sorted(rows, key=lambda row: row[4]):         # 重なる塊は、高い方を上に描く
            light, color = min(1., .25 + high * .85), AMBER if main else CYAN
            pen.rectangle([(x + x0 * radius) * k, (y + y0 * radius) * k, (x + x1 * radius) * k, (y + y1 * radius) * k],
                          fill=_tint(color, .20 + .62 * light) + (255,), outline=_tint(color, .72 + .28 * light) + (255,), width=k)
        self.dims[key] = (radius * 1.02, radius * 1.1)


def kind(code):
    """街の絵の名前から、塊の並べ方。当てはまる語が無ければ、道で区切った街区だけの `grid`。"""
    name = catalog.TOWN_PARTS[code]["name"]
    return next((what for what, words in catalog.PLANS if any(word in name for word in words.split())), "grid")


def _split(rng, box, least, gap):
    """四角を道で割っていく。"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if max(w, h) < least * 2 + gap or (max(w, h) < least * 2.6 and rng.random() < .35):
        return [box]
    share = rng.uniform(.36, .64)
    if w > h * rng.uniform(.8, 1.25):
        at = x0 + w * share
        parts = (x0, y0, at - gap / 2, y1), (at + gap / 2, y0, x1, y1)
    else:
        at = y0 + h * share
        parts = (x0, y0, x1, at - gap / 2), (x0, at + gap / 2, x1, y1)
    return [row for part in parts for row in _split(rng, part, least, gap)]


def _inside(x, y):
    """六角の台（半径 1）の、縁を少し残した内側か。"""
    return abs(x) <= .762 and abs(y) <= (1 - abs(x) * .577) * .88


def _trim(box, hold, gap, deep=0):
    """六角の縁や、中央の塊（中心から `hold`）に掛かる区画を割って、入る分だけ残す。"""
    x0, y0, x1, y1 = box
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    if all(_inside(a, b) for a in (x0, x1) for b in (y0, y1)) and max(abs(x) - (x1 - x0) / 2, abs(y) - (y1 - y0) / 2) >= hold:
        return [box]
    if deep > 2 or max(x1 - x0, y1 - y0) < gap * 2.5:
        return []
    cut = gap * .3
    parts = ((x0, y0, x - cut, y1), (x + cut, y0, x1, y1)) if x1 - x0 > y1 - y0 else ((x0, y0, x1, y - cut), (x0, y + cut, x1, y1))
    return [row for part in parts for row in _trim(part, hold, gap, deep + 1)]


def blocks(rng, what, size):
    """街を作る四角の塊 `[(左, 上, 右, 下, 高さ, 中心の建物か)]`。台の中心を原点、台の半径を 1 とする。"""
    least, gap = (value / PLATE[size] for value in LOTS[size])
    reach, hold, out = .86, 0., []          # 街区を敷く範囲と、中央に空ける幅

    def square(r, high, main, x=0., y=0.):
        out.append((x - r, y - r, x + r, y + r, high, main))
    if what == "wall":
        far, thick = .56, .075
        out += [(-far, -far, far, -far + thick, .22, False), (-far, far - thick, -.12, far, .22, False), (.12, far - thick, far, far, .22, False),
                (-far, -far, -far + thick, far, .22, False), (far - thick, -far, far, far, .22, False)]
        for x, y in ((-far, -far), (far, -far), (-far, far), (far, far)):
            square(thick, .42, False, x, y)
        square(.20, .55, True), square(.10, 1., True)
        reach, hold = far - thick - gap, .20 + gap
    elif what == "pyramid":
        for step, r in enumerate((.56, .43, .30, .17, .07)):
            square(r, .18 + .2 * step, step > 1)
        hold = .56 + gap
    elif what == "ring":
        for step in range(14):
            square(.095, .30 + .12 * (step % 2), False, .60 * np.cos(step * np.pi / 7), .60 * np.sin(step * np.pi / 7))
        square(.20, .45, True), square(.10, .95, True)
        reach, hold = .44, .20 + gap
    elif what == "tower":
        square(.17, .75, True), square(.094, 1.25, True)
        hold = .17 + gap
    lots = [row for box in _split(rng, (-reach, -reach, reach, reach), least * (1.5 if what == "plant" else 1), gap) for row in _trim(box, hold, gap)]
    empty = EMPTY[size] + (0 if what != "ruin" else .08 if size == "village" else .30)
    rows = []
    for x0, y0, x1, y1 in lots:
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        if min(x1 - x0, y1 - y0) * PLATE[size] < 3.2 or (what == "port" and y > .12) or rng.random() < empty:
            continue
        middle = max(0., 1 - np.hypot(x, y))
        high = {"tower": .12 + .75 * middle ** 1.6, "wall": .16, "pyramid": .10, "ring": .14, "plant": .22,
                "ruin": .05 + .45 * rng.random() ** 1.5}.get(what, .12 + .42 * middle) * rng.uniform(.65, 1.3)
        rows.append([x0, y0, x1, y1, min(high, .2) if size == "village" else high, False])
    if hold == 0:                           # 中央に決まった塊の無い街は、中心に近い建物を目立たせる
        for row in sorted(rows, key=lambda r: np.hypot(r[0] + r[2], r[1] + r[3]))[:3 if size == "city" else 1]:
            row[4:] = [row[4] + .15 if what == "ruin" else max(row[4], .3 if size == "village" else .62), True]
    if what == "port":
        out += [(x - .045, .18, x + .045, rng.uniform(.42, .58), .05, False) for x in np.linspace(-.5, .5, 3 if size == "village" else 4)]
    return out + [tuple(row) for row in rows]


class Etch(_Design):
    dark = False
    line = ("#96281a", "#f0e2c0")

    def paint(self):
        self.forms()
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ink, land, blot = np.array((66, 44, 28), np.float32), self.land, _noise(self.seed, 300, 11, 4)
        rgb = np.array((232, 217, 182), np.float32) * ((.93 + .12 * blot) * (.985 + .03 * _noise(self.seed, 20, 64, 2)))[..., None]
        away = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
        rgb = _lay(rgb, (150, 112, 66), np.clip((away - .42) * 1.5 + (blot - .5) * .3, 0, .45))
        rgb = _lay(rgb, ink, (np.abs(yy % 5 - 2) < .75) * (1 - land) * np.clip(_blur(land, 16) * 2.4 - .05, 0, 1) * .55)      # 海岸の横線
        gy, gx = np.gradient(self.high)
        rgb = _lay(rgb, ink, (np.abs((xx + yy) % 6 - 3) < .8) * land * np.clip((gx + gy) * 260 - .35, 0, 1) * .22)              # 斜面の斜線
        canvas = _image(_lay(rgb, ink, .95 * _outline(land, 1.2, 1.3))).convert("RGBA")
        for _bottom, left, top, art, _key, town, _shining, _drawn in self.fill():
            self.lay(canvas, self.engrave(art, ink, town), left, top)
        image = canvas.convert("RGB")
        pen, color = ImageDraw.Draw(image), _tint(ink, 1)
        pen.rectangle((12, 12, W - 13, H - 13), outline=color, width=4)
        pen.rectangle((21, 21, W - 22, H - 22), outline=color, width=1)
        return image, self.data()

    @staticmethod
    def engrave(art, ink, town):
        """絵を、紙とインクの2色の濃淡に直す。周りの部品は街より薄くする。"""
        a = np.asarray(art, np.float32)
        grey = a[..., :3] @ np.array((.35, .5, .15), np.float32)
        seen = grey[a[..., 3] > 128]
        low, high = np.percentile(seen, (4, 82)) if seen.size else (0, 255)
        light = np.clip((grey - low) / max(20, high - low), 0, 1)[..., None] ** .72
        if not town:
            light = .22 + .78 * light
        color = ink * (1 - light) + np.array((238, 225, 194), np.float32) * light
        return Image.fromarray(np.dstack([color, a[..., 3]]).clip(0, 255).astype(np.uint8), "RGBA")


class Star(_Design):
    line = ("#eccc84", "#0e1028")
    GOLD = (190, 160, 96)

    def paint(self):
        self.forms()
        land, seed = self.land, self.seed
        rgb = np.zeros((H, W, 3), np.float32) + np.array((13, 17, 44), np.float32)
        rgb = _lay(rgb, (58, 44, 112), np.clip((_noise(seed, 420, 41, 5) - .42) * 2.6, 0, .75))         # 星雲
        rgb = _lay(rgb, (24, 88, 122), np.clip((_noise(seed, 300, 42, 5) - .5) * 2.4, 0, .55))
        rgb = _lay(rgb + np.array((22, 24, 34), np.float32) * land[..., None], (150, 170, 230), _contour(self.high, 1 / 8.) * land * .13)
        rgb = _lay(rgb, (236, 204, 132), .55 * _outline(land, 1.1, 1.1))
        rgb = _lay(rgb, (120, 150, 220), _rings(land, ((8, .3), (16, .16))) * (1 - land))
        light = Image.new("RGB", (W, H))
        pen = ImageDraw.Draw(light)
        self.sky(pen)
        self.marks({"village": 15, "town": 21, "city": 29})
        for key in self.keys:
            self.star(pen, key)
        shown = _screen(np.asarray(light, np.float32), _glow(light, ((3, .8), (16, 1.8))))
        image = _image(_screen(rgb.clip(0, 255), shown))
        pen = ImageDraw.Draw(image)
        pen.rectangle((12, 12, W - 13, H - 13), outline=self.GOLD, width=2)
        pen.rectangle((19, 19, W - 20, H - 20), outline=(110, 94, 66), width=1)
        for key in self.keys:
            self.dims[key] = (self.dims[key][0] * 1.9,) * 2         # 道は、印を囲む輪の外から引く
        return image, self.data()

    def sky(self, pen):
        """小さな星と、天球図の輪と放射状の線。"""
        rng = np.random.default_rng((self.seed, 9))
        for x, y, power in zip(rng.uniform(0, W, 1500), rng.uniform(0, H, 1500), rng.random(1500) ** 5):
            tone, r = int(70 + 185 * power), .4 + 1.3 * power
            pen.ellipse((x - r, y - r, x + r, y + r), fill=(tone, tone, min(255, tone + 20)))
        x, y = W / 2., H / 2.
        for r in (150, 300, 455, 610):
            pen.ellipse((x - r, y - r, x + r, y + r), outline=(58, 56, 60), width=1)
        for step in range(24):
            c, s = np.cos(step * np.pi / 12), np.sin(step * np.pi / 12)
            pen.line((x + 150 * c, y + 150 * s, x + 610 * c, y + 610 * s), fill=(30, 31, 42), width=1)

    def star(self, pen, key):
        """街の星。村は4本、街と都市は8本の光で、都市は輪が二重になる。"""
        (x, y), size = self.pos[key], self.size(key)
        radius, rays, points = self.dims[key][0] * 1.25, 4 if size == "village" else 8, []
        for step in range(rays * 2):
            turn = step * np.pi / rays - np.pi / 2
            r = radius * (.22 if step % 2 else 1.25 if rays == 4 or step % 4 == 0 else .62)
            points.append((x + r * np.cos(turn), y + r * np.sin(turn)))
        pen.polygon(points, fill=(255, 240, 200))
        for r, wide in ((1.5, 1), (1.75, 2))[:2 if size == "city" else 1]:
            pen.ellipse((x - radius * r, y - radius * r, x + radius * r, y + radius * r), outline=self.GOLD, width=wide)


DRAWERS = {"simple": Simple, "holo": Holo, "etch": Etch, "star": Star}
assert set(DRAWERS) == set(atlas.DESIGNS) - {atlas.PICTURE}
