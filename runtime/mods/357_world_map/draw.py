# -*- coding: utf-8 -*-
"""地図を1枚描く（numpy と Pillow。Kivy もゲームも使わない）。

    image, data = draw.make(towns, choice, seed, design)

`towns` は `{id: {"name", "size", "links"}}`、`choice` は `choose.py` の答え。`data` は `atlas.py` の map.json と同じ形。

1. 街を並べる（`layout.arrange`）
2. 地面: 世界ごとに1つの色を基調にし、近い街の土地の色を淡く混ぜる。陸の縁と水際は線で区切る
3. 水: 沼・湖・海を選んだ街の周りだけ、低い所を水にする
4. 部品: 街の絵を置き、空いた所を、その場所に近い街の部品から抽選して埋める

ここで描くのは絵地図。ほかのデザインは `designs.py` が、1 と、2・3 の形（`shape`）を使って描く。
"""
import json
import os
import random
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import atlas, catalog, layout

W, H = layout.W, layout.H
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, "parts")
HALF = 2                    # 街との距離の計算は、縦横を 1/2 の細かさで行う
ROW_NEAR = 82               # 舗装の無い土地で、家並みを置く範囲（街の絵の縁から）
ROW_MORE = 2.5              # その範囲で、家並みを選ぶ重みの倍率
CANDIDATES = 20000          # 部品を置いてみる回数（大きい部品・小さい部品・隙間用で使い回す）
GAP_SCALE = .60             # 隙間を埋める部品の縮め方
FILL_SCALE = .78            # 周りの部品の縮め方（街の絵を主役にする）
LIVELY_REACH = 1.6          # 華やかな街の、部品を置く持ち場の広さ（ほかの街を 1 とする）
RINGS = (110, 75)           # 傾向が正反対の街どうしで、絵の縁からその街の部品だけを置く幅（華やかな街・廃墟やスラム）
SHADOW = 26                 # 街の絵の周りに敷く影の幅
NEON_MOST = .5              # 街の傾向に合う部品のうち、ネオンの建物が占めてよい割合（残りは普通の建物）
OWN_SOIL = .55              # 街に選ばれた地面の色を、基調の色へ混ぜる割合。上げると街ごとの継ぎはぎに見える
TUFTS = 9000                # 草むらと小石の線を置いてみる回数
#: 夜景の、明かり以外の明るさ・明かりの色の強さ・にじみの強さ。周りを暗くしすぎると、光る街だけが浮く。
NIGHT = np.array((.76, .78, .85), np.float32)
VIVID, GLOW = 1.04, .72
SHADE = {"沼": (.62, .78, .55)}


def _boxes():
    with open(os.path.join(PARTS, "boxes.json"), encoding="utf-8") as fh:
        return json.load(fh)


class Parts(object):
    """部品の絵。使うシートだけを読む。"""

    def __init__(self):
        self.boxes, self.sheets = _boxes(), {}

    def get(self, sheet, index):
        page = self.sheets.get(sheet)
        if page is None:
            with Image.open(os.path.join(PARTS, sheet + ".png")) as image:
                page = self.sheets[sheet] = image.convert("RGBA")
        x, y, w, h = self.boxes[sheet][index]
        return page.crop((x, y, x + w, y + h))

    def size(self, sheet, index):
        return self.boxes[sheet][index][2:]


def _resize(field, width, height):
    return np.asarray(Image.fromarray(field.astype(np.float32), "F").resize((width, height), Image.BILINEAR))


def _noise(seed, cell, salt, octaves=4, width=W, height=H):
    rng = np.random.default_rng((seed, salt))
    out, amp, total = np.zeros((height, width), np.float32), 1., 0.
    for step in range(octaves):
        c = cell / 2. ** step
        if c < 3:
            break
        grid = rng.random((int(height / c) + 3, int(width / c) + 3)).astype(np.float32)
        image = Image.fromarray(grid, "F").resize((int(grid.shape[1] * c), int(grid.shape[0] * c)), Image.BICUBIC)
        out += amp * np.asarray(image)[:height, :width]
        total += amp
        amp *= .5
    return out / total


def _blur(mask, size):
    return np.asarray(Image.fromarray((mask.clip(0, 1) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(size)), np.float32) / 255


def _cut(field, level):
    """`level` より高い所を 1 にする。境目だけを1画素ほどぼかす（元の値の傾きが緩くても、縁がぼけない）。"""
    gy, gx = np.gradient(field)
    return np.clip((field - level) / np.maximum(np.hypot(gx, gy), 1e-3) * .8 + .5, 0, 1)


def _rings(mask, rows):
    """形の外側に沿う線。`rows` は `(離れ具合, 濃さ)`。"""
    return np.maximum.reduce([power * np.clip(1 - np.abs(_blur(mask, size) - .18) * size * .9, 0, 1) for size, power in rows])


def _lay(target, color, amount):
    """`amount`（0〜1）の濃さで色を重ねる。"""
    return target * (1 - amount[..., None]) + np.asarray(color, np.float32) * amount[..., None]


def _tone(part, color, amount, bright, fade):
    """部品を土地の色へ少し寄せ、裾を地面になじませる。"""
    a = np.asarray(part, np.float32).copy()
    lum = a[..., :3].mean(-1, keepdims=True)
    color = np.asarray(color, np.float32)
    a[..., :3] = (a[..., :3] * (1 - amount) + lum * color / max(1., float(color.mean())) * amount) * bright
    if fade:
        h = a.shape[0]
        a[..., 3] *= np.clip((h - np.arange(h)) / (h * fade), 0, 1)[:, None]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")


def _chill(part, wall):
    """昼の色で描いた建物の壁を、夜の街の色へ寄せる。窓や看板の明かりは、元の色のまま残す。"""
    a = np.asarray(part, np.float32).copy()
    rgb = a[..., :3]
    top, mean = rgb.max(-1), rgb.mean(-1, keepdims=True)
    lit = (np.clip((top - 175) / 40, 0, 1) * np.clip(((top - rgb.min(-1)) / np.maximum(top, 1) - .35) / .15, 0, 1))[..., None]
    a[..., :3] = (mean + (rgb - mean) * .7) * np.asarray(wall, np.float32) * (1 - lit) + rgb * lit
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")


def _fit(part, width, flip=False):
    if flip:
        part = part.transpose(Image.FLIP_LEFT_RIGHT)
    return part.resize((max(1, int(width)), max(1, int(part.height * width / part.width))), Image.LANCZOS)


def _shadow(art):
    """街の絵の下に影を敷いて、地面から浮かせる。絵は上下左右に `SHADOW` ずつ大きくなる。"""
    mask = Image.new("L", (art.width + 2 * SHADOW, art.height + 2 * SHADOW))
    mask.paste(art.getchannel("A"), (SHADOW, SHADOW))
    base = Image.new("RGBA", mask.size, (18, 14, 12, 0))
    base.putalpha(mask.filter(ImageFilter.GaussianBlur(11)).point(lambda v: int(v * .72)))
    base.alpha_composite(art, (SHADOW, SHADOW))
    return base


def _night(art, shining=True, drawn=False, windows=False):
    """`(明かり以外を暗くした絵, 明かりだけを残した絵)`。`shining` が偽なら、全体を暗くする。

    `drawn` は初めから夜の色で描いてある絵（暗くしない）。`windows` が真なら、窓とかがり火の色だけを明かりにする（紅葉や旗を光らせない）。
    明かりは、明るくて色の濃い所（窓・ネオン・看板）。"""
    a = np.asarray(art, np.float32).copy()
    rgb = a[..., :3]
    top = rgb.max(-1)
    lit = np.clip((top - 165) / 40, 0, 1) * np.clip(((top - rgb.min(-1)) / np.maximum(top, 1) - .30) / .16, 0, 1)
    lit *= rgb[..., 1] < np.maximum(rgb[..., 0], rgb[..., 2]) + 4       # 草木の緑は光らせない
    if windows:
        lit *= (top > 205) & (rgb[..., 1] > rgb[..., 0] * .55) & (rgb[..., 2] < rgb[..., 0] * .72)
    lit = lit[..., None] * shining
    mean = rgb.mean(-1, keepdims=True)
    vivid = (mean + (rgb - mean) * 1.25) * VIVID
    a[..., :3] = rgb * (1.12 if drawn else NIGHT) * (1 - lit) + vivid * lit
    glow = np.dstack([vivid * lit, a[..., 3]])
    return tuple(Image.fromarray(v.clip(0, 255).astype(np.uint8), "RGBA") for v in (a, glow))


class _Painter(object):
    dark = line = None      # 暗い絵か（None なら紙で決まる）・道の線と縁の色

    def __init__(self, towns, choice, seed, spots=None):
        self.towns, self.choice, self.seed = towns, choice, zlib.crc32(str(seed).encode("utf-8"))
        self.paper = catalog.PAPERS[choice["paper"]]
        self.rng = random.Random(self.seed)
        self.parts, self.chilled = Parts(), {}
        self.keys = sorted(towns, key=atlas._order)
        self.pos = spots or layout.arrange(towns, self.seed)
        self.bend = layout.bends(towns, self.pos, self.seed)
        self.crowd = min(1.0, (9.0 / max(1, len(towns))) ** .5) if len(towns) > 9 else 1.0
        self.lines = {}
        for road, middle in self.bend.items():
            a, b = road.split("-")
            self.lines[road] = atlas.resample(atlas.curve([self.pos[a], middle, self.pos[b]]), 6)
        self.dims = {}
        for key in self.keys:
            part = catalog.TOWN_PARTS[choice["places"][key]["picture"]]
            w, h = self.parts.size(part["sheet"], part["index"])
            wide = layout.WIDTHS[towns[key]["size"]] * (.5 + .5 * self.crowd)
            wide = min(wide, wide * 1.05 * w / h)       # 縦に長い絵は、高さで揃える
            self.dims[key] = (wide / 2., wide * h / w / 2.)

        self.rings = {k: RINGS[0 if self.lively(k) else 1] for k in self.keys if self.theme(k) in catalog.CLASHES}
        self.night = {k for k in self.keys if self.paper.get("dark") and self.genre(k) in catalog.NIGHT}
        if len(self.night) * 2 > len(self.keys):
            self.night = set(self.keys)        # 過半が夜景なら、森や村だけ昼に見えないように全体を夜にする

    def part(self, sheet, index, key):
        """街 `key` の側に置く部品の絵。夜の街では、昼の色の建物を夜の色へ寄せる。"""
        wall = self.paper.get("wall") if key in self.night else None
        plain = sheet in catalog.DAYLIT or any(sheet == catalog.ALTERNATES.get(s) for s in catalog.DAYLIT)
        if not wall or not plain:
            return self.parts.get(sheet, index)
        if (sheet, index) not in self.chilled:
            self.chilled[sheet, index] = _chill(self.parts.get(sheet, index), wall)
        return self.chilled[sheet, index]

    def genre(self, key):
        return catalog.TOWN_PARTS[self.place(key)["picture"]]["genre"]

    def place(self, key):
        return self.choice["places"][key]

    # ------------------------------------------------------------ 地面
    def shape(self):
        """陸・水・土地の色の分布を決める（塗りはしない）。戻り値は `(街ごとの混ざり方, 沼の範囲)`。"""
        paper, seed = self.paper, self.seed
        w2, h2 = W // HALF, H // HALF
        yy, xx = (v.astype(np.float32) * HALF for v in np.mgrid[0:h2, 0:w2])

        def rough(cell, salt, octaves):
            return _noise(seed, cell / HALF, salt, octaves, w2, h2) - .5
        x = xx + rough(260, 1, 4) * 230 + rough(60, 3, 3) * 60
        y = yy + rough(260, 2, 4) * 230 + rough(60, 4, 3) * 60
        far = np.stack([np.hypot(x - self.pos[k][0], (y - self.pos[k][1]) * 1.15) for k in self.keys])
        mix = 1 / (far / 90 + .35) ** 4
        mix /= mix.sum(0)
        near = mix ** 3.4
        near /= near.sum(0)
        self.near = self.claims(xx + (x - xx) * .4, yy + (y - yy) * .4)
        tones = {k: np.array(catalog.GROUNDS[self.place(k)["ground"]][0], np.float32) * paper["land"] for k in self.keys}
        # 石畳は街の近くだけに敷き、離れた所は草地に戻す
        paved = {k: np.clip(1.9 - far[i] / 120, 0, 1) for i, k in enumerate(self.keys) if catalog.GROUNDS[self.place(k)["ground"]][1] == "slab"}
        plain = np.array(catalog.GROUNDS["枯れ草"][0], np.float32) * paper["land"]
        self.paved = sum((mix[i] * paved[k] for i, k in enumerate(self.keys) if k in paved), np.zeros((h2, w2), np.float32))
        color = sum(mix[i][..., None] * (tones[k] if k not in paved else tones[k] * paved[k][..., None] + plain * (1 - paved[k][..., None]))
                    for i, k in enumerate(self.keys))
        # 陸: 街と道の近く
        land = np.exp(-(far.min(0) / 235) ** 2)
        dry = np.zeros((h2, w2), np.float32)      # 道の通る所。水にしない
        for road, line in self.lines.items():
            a, b = (self.pos[k] for k in road.split("-"))
            for start, end in ((a, self.bend[road]), (self.bend[road], b)):
                land = np.maximum(land, .8 * np.exp(-(self.off(x, y, start, end) / 120) ** 2))
                dry = np.maximum(dry, np.exp(-(self.off(xx, yy, start, end) / 46) ** 2))
        edge = np.minimum(np.minimum(xx, W - xx), np.minimum(yy, H - yy))
        land *= np.clip((edge - 14 + rough(150, 12, 4) * 120) / 95, 0, 1) ** .7
        alpha = np.clip((land - .16) * 4.2, 0, 1)
        core = np.exp(-np.min(np.stack([np.hypot((xx - self.pos[k][0]) / (self.dims[k][0] * .82),
                                                 (yy - self.pos[k][1] - self.dims[k][1] * .3) / (self.dims[k][1] * .82))
                                        for k in self.keys]), 0) ** 2 * .7)
        # 水
        pool = np.full((h2, w2), -9., np.float32)
        kinds = {k: self.place(k)["water"] for k in self.keys}
        out = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
        lakes = [1 - np.hypot(x - cx, (y - cy) * 1.35) / 150 for cx, cy in (self.lake(k) for k in self.keys if kinds[k] == "湖")]
        seas = [mix[i] for i, k in enumerate(self.keys) if kinds[k] == "海"]
        bogs = [near[i] for i, k in enumerate(self.keys) if kinds[k] == "沼"]
        if lakes:
            pool = np.maximum(pool, np.maximum.reduce(lakes) * .62 + rough(130, 8, 4) * .5 - .10 - 1.2 * core - .9 * dry)
        if seas:
            pool = np.maximum(pool, sum(seas) * 1.15 + rough(130, 8, 4) * .9 - .74 + (out - .30) * 1.1 - 1.2 * core - .9 * dry)
        bog = np.zeros_like(pool)
        if bogs:
            wet = np.maximum.reduce(bogs) * .9 + rough(66, 9, 3) * 2.0 - .98 - 1.2 * core - .5 * dry
            bog = (wet > pool).astype(np.float32)
            pool = np.maximum(pool, wet)
        up = lambda v: _resize(v, W, H)        # noqa: E731
        self.alpha, pool, bog = up(alpha), up(pool), up(bog)
        self.water = np.clip(pool * 16, 0, 1) * (self.alpha > .5)
        self.color = np.stack([up(color[..., c]) for c in range(3)], -1)
        return mix, bog

    def ground(self):
        paper, seed = self.paper, self.seed
        mix, bog = self.shape()
        ink = np.array(paper["ink"], np.float32)
        fine = np.random.default_rng(1).random((H, W)).astype(np.float32)
        # 陸: 明るさは世界の基調に揃え、街ごとの土地の色は色みだけを混ぜる
        soil = np.array(paper["soil"], np.float32)
        own = self.color * (soil.mean() / np.maximum(self.color.mean(-1, keepdims=True), 1)) ** .75
        self.color = land = soil * (1 - OWN_SOIL) + own * OWN_SOIL
        wide, small = _noise(seed, 210, 61, 4), _noise(seed, 90, 62, 4)
        shade = np.ones((H, W), np.float32)             # 濃淡は、ぼかさずに塗り分ける
        for area, amount in ((.44 - wide, -.075), (.36 - wide, -.075), (wide - .58, .075), (small - .60, .05), (.38 - small, -.05)):
            shade *= 1 + amount * np.clip(area * 24 + .5, 0, 1)
        land = self.textures(land * (shade * (.975 + .05 * fine))[..., None], mix, fine)
        if self.night:
            self.cars *= np.clip(_resize(sum(mix[i] for i, k in enumerate(self.keys) if k in self.night), W, H), 0, 1)[..., None]
        land = self.tufts(land, mix)
        # 水
        wet = _cut(_blur(self.water, 1.5), .5) * (self.alpha > .3)
        deep = np.array(paper["water"], np.float32) * (1.14 - .30 * np.clip((_blur(wet, 16) - .5) * 2, 0, 1))[..., None]
        deep = _lay(deep, deep * np.array(SHADE["沼"], np.float32) * 1.25, bog)
        deep = _lay(deep, (255, 255, 255), _rings(1 - wet, ((6, .7), (13, .45), (21, .28))) * wet * (1 - .7 * bog) * (.3 if paper.get("dark") else .55))
        land = land * (1 - wet[..., None]) + deep * wet[..., None]
        land = _lay(land, ink, .75 * np.clip(1 - np.abs(_blur(wet, 1.2) - .5) * 2.4, 0, 1))
        # 陸の外と、陸の縁
        edge = _cut(_blur(self.alpha, 2), .5)
        self.cars *= ((1 - wet) * edge)[..., None]          # 車の光を水の上に出さない
        base, stain = np.array(paper["base"], np.float32), paper["stain"]
        back = _lay(np.broadcast_to(base, land.shape), stain, np.clip((_noise(seed, 320, 11, 4) - .35) * 1.6, 0, 1) * .55)
        back = back * ((.985 + .03 * _noise(seed, 24, 64, 2)) * (.985 + .03 * fine))[..., None]
        back = _lay(back, stain, np.clip(_blur(edge, 60) * 1.7, 0, 1) * .75)
        back = _lay(back, paper["ripple"], _rings(edge, ((6, .36), (12, .22), (20, .12))) * (1 - edge))
        land = land * (1 - .36 * np.clip(1 - _blur(edge, 7), 0, .5))[..., None]
        rgb = back * (1 - edge[..., None]) + land * edge[..., None]
        return _lay(rgb, ink, .85 * np.clip(1.25 - np.abs(_blur(edge, 1.3) - .5) * 2.6, 0, 1))

    def tufts(self, land, mix):
        """草地には草むら、荒れ地には小石を、細い線で散らす。"""
        image = Image.fromarray(land.clip(0, 255).astype(np.uint8), "RGB")
        pen, rng, tone = ImageDraw.Draw(image, "RGBA"), np.random.default_rng((self.seed, 77)), np.asarray(image).copy()
        soft = sum((mix[i] for i, k in enumerate(self.keys) if catalog.GROUNDS[self.place(k)["ground"]][1] == "soft"), np.zeros_like(mix[0]))
        clump = _noise(self.seed, 70, 63, 3)
        for x, y, u, v in zip(rng.uniform(8, W - 8, TUFTS), rng.uniform(8, H - 8, TUFTS), rng.random(TUFTS), rng.random(TUFTS)):
            i, j = int(y), int(x)
            if self.alpha[i, j] < .7 or self.water[i, j] > .2 or self.built[i, j] > .4 or clump[i, j] < .50 + .12 * v:
                continue
            color = tuple(min(255, int(c * (.66 if u < .8 else 1.2))) for c in tone[i, j]) + (190,)
            if soft[i // HALF, j // HALF] > .5:
                for dx, tall in ((-3, 4), (0, 6), (3, 4)):
                    pen.line((x + dx * .5, y, x + dx, y - tall * (.7 + .6 * v)), fill=color, width=1)
            else:
                size = 1 + 2 * v
                pen.arc((x - size * 1.6, y - size, x + size * 1.6, y + size), 180, 360, fill=color, width=1)
        return np.asarray(image, np.float32)

    def lively(self, key):
        return self.theme(key) in catalog.LIVELY

    def theme(self, key):
        return catalog.TOWN_PARTS[self.place(key)["picture"]]["theme"]

    def outside(self, key, x, y):
        """街の絵の縁からの距離。絵の内側は 0。"""
        return np.maximum(0, np.hypot(x - self.pos[key][0], (y - self.pos[key][1]) * 1.15) - self.dims[key][0])

    def claims(self, x, y):
        """部品をどの街の物から選ぶかの割合。

        中心からの距離で分けると、絵の大きい街ほど外側に残る帯が細くなるので、絵の縁からの距離で分ける。
        """
        away = np.stack([self.outside(k, x, y) / (LIVELY_REACH if self.lively(k) else 1.) for k in self.keys])
        near = 1 / (away / 60 + .5) ** 10
        return near / near.sum(0)

    @staticmethod
    def off(x, y, a, b):
        """線分 a-b までの距離。"""
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = np.clip(((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy + 1e-6), 0, 1)
        return np.hypot(x - a[0] - dx * t, y - a[1] - dy * t)

    def lake(self, key):
        """湖の中心。道とほかの街から最も離れた向きの、街のすぐ隣。"""
        x, y = self.pos[key]
        reach = self.dims[key][0] + 95
        best = None
        for step in range(24):
            turn = step * np.pi / 12
            cx, cy = x + reach * np.cos(turn), y + reach * .8 * np.sin(turn)
            clear = min([np.hypot(px - cx, py - cy) for line in self.lines.values() for px, py in line[::4]]
                        + [np.hypot(self.pos[k][0] - cx, self.pos[k][1] - cy) * .7 for k in self.keys if k != key] + [170.])
            clear -= 0 if 60 < cx < W - 60 and 60 < cy < H - 60 else 200
            if best is None or clear > best[0]:
                best = (clear, cx, cy)
        return best[1:]

    def textures(self, rgb, mix, fine):
        """地面の種類ごとの模様（ひび割れ・石畳・コンクリート・道路と区画）。"""
        how = {k: catalog.GROUNDS[self.place(k)["ground"]][1] for k in self.keys}
        used, seed, dark = set(how.values()), self.seed, self.paper["land"] * (.92 if self.paper.get("dark") else 1)
        self.built = np.zeros((H, W), np.float32)
        self.cars = np.zeros((H, W, 3), np.float32)      # 道路を走る車の光（夜景のときだけ使う）
        if used == {"soft"}:
            return rgb
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        wobble = (_noise(seed, 46, 21, 3) - .5) * .5
        a, b = xx + (_noise(seed, 260, 1, 2) - .5) * 26, yy + (_noise(seed, 260, 2, 2) - .5) * 26
        grime = .80 + .36 * _noise(seed, 70, 22, 4)
        shades = np.random.default_rng((seed, 5)).random((97, 97)).astype(np.float32)

        def area(*names):
            part = sum(mix[i] for i, k in enumerate(self.keys) if how[k] in names) if used & set(names) else None
            return None if part is None else np.clip((_resize(part, W, H) + wobble - .42) * 7, 0, 1) * np.clip((self.alpha - .45) * 3, 0, 1)

        def slabs(size, wide):
            """斜めの升目。`(線の濃さ, 升ごとの明るさ)`。間隔は不ぞろいにする。"""
            near, index = [], []
            for turn, value in enumerate((a + 2 * b, a - 2 * b)):
                rng = np.random.default_rng((seed, int(size), turn))
                lines = np.cumsum(rng.choice((.62, .8, 1, 1.3, 1.75), int(9 * W / size)) * size) - 3 * W
                at = np.searchsorted(lines, value.ravel()).reshape(value.shape)
                last = len(lines) - 1
                near.append(np.minimum(np.abs(value - lines[np.clip(at - 1, 0, last)]), np.abs(lines[np.clip(at, 0, last)] - value)))
                index.append(at % 97)
            return np.clip(wide - np.minimum(*near) + .5, 0, 1), shades[index[0], index[1]]

        dry = area("dry")
        if dry is not None:
            crack = np.clip(1 - np.abs(_noise(seed, 74, 23, 4) - .5) * 150, 0, 1) * (_noise(seed, 150, 24, 2) > .44)
            rgb = rgb * (1 + dry * ((_noise(seed, 40, 25, 4) - .5) * .6 + (fine - .5) * .12))[..., None]
            rgb = _lay(rgb, np.array((92, 74, 60)) * dark, crack * dry * .5)
        stone = area("slab")
        if stone is not None:
            stone = stone * np.clip((_resize(self.paved, W, H) + wobble * .6 - .3) * 5, 0, 1)
            line, cell = slabs(26, .8)
            rgb = rgb * (1 + stone * (cell - .5) * .16)[..., None]
            rgb = _lay(rgb, np.array((96, 88, 78)) * dark, line * stone * .45)
        plain = area("concrete")
        if plain is not None:
            line, cell = slabs(58, 1.1)
            rgb = _lay(rgb, np.array((160, 154, 144), np.float32) * dark * ((.86 + .2 * cell) * grime)[..., None], plain * .9)
            rgb = _lay(rgb, np.array((94, 88, 82)) * dark, line * plain * .8)
            self.built = np.maximum(self.built, plain)
        city = area("city")
        if city is not None:
            street, cell = slabs(104, 7.5)
            lane, _cell = slabs(104, .8)
            small, small_cell = slabs(34, .7)
            rgb = _lay(rgb, np.array((142, 138, 131), np.float32) * dark * ((.84 + .26 * cell + .14 * (small_cell - .5)) * grime)[..., None], city * .92)
            rgb = _lay(rgb, np.array((100, 95, 90)) * dark, small * city * .55)
            rgb = _lay(rgb, np.array((106, 104, 102), np.float32) * dark * grime[..., None], street * city)
            rgb = _lay(rgb, np.array((212, 202, 176)) * dark, lane * ((a % 26) < 13) * city * .35)
            self.built = np.maximum(self.built, city)
            lane, _cell = slabs(104, 2.6)
            busy = lane * (_noise(seed, 9, 31, 1) > .56) * (_noise(seed, 120, 32, 2) > .40) * city
            warm = _noise(seed, 60, 33, 1)[..., None] > .5
            one, two = self.paper.get("cars") or ((255, 176, 84), (255, 96, 70))
            self.cars = busy[..., None] * np.where(warm, np.array(one, np.float32), np.array(two, np.float32))
        if self.paper.get("street"):
            rgb = _lay(rgb, 0, self.built) + rgb * np.array(self.paper["street"], np.float32) * self.built[..., None]
        return rgb

    # ------------------------------------------------------------ 部品
    def fill(self):
        """街の絵と、間を埋める部品。

        `[(下端の y, 左, 上, 絵, 街の id, 街の絵か, 明かりを光らせるか, 初めから夜の色か)]`。"""
        rng, items, taken = self.rng, [], np.zeros((H, W), bool)
        paper = self.paper
        for key in self.keys:
            x, y = self.pos[key]
            w, h = self.dims[key]
            part = catalog.TOWN_PARTS[self.place(key)["picture"]]
            art = _tone(_fit(self.part(part["sheet"], part["index"], key), w * 2),
                        catalog.GROUNDS[self.place(key)["ground"]][0], min(.12, paper["tint"]), paper["art"], 0)
            items.append((y + h * 1.02, int(x - w), int(y - h), art, key, True, True,
                          part["sheet"] in catalog.DRAWN_DARK))
            self.block(taken, x - w * 1.12, y - h * .9, x + w * 1.12, y + h * 1.22, ellipse=True)
        for line in self.lines.values():
            for x, y in line:
                self.block(taken, x - 13, y - 13, x + 13, y + 13)
        tags, pin = layout.tag_spots(
            {k: self.pos[k] + self.dims[k] + (sum(24 if ord(c) > 255 else 14 for c in self.towns[k]["name"]) + 28,) for k in self.keys},
            self.visible(), self.keys[0], (W, H), 36, (20, 58))
        for key, (x, top) in tags.items():
            half = sum(12 if ord(c) > 255 else 7 for c in self.towns[key]["name"]) + 18
            self.block(taken, x - half, top - 3, x + half, top + 40)
        spots = [(rng.uniform(20, W - 20), rng.uniform(60, H - 12), rng.random(), rng.random(), rng.random())
                 for _ in range(CANDIDATES)]
        put, tables = [], {k: self.table(k) for k in self.keys}
        for big, scale in ((True, 1.), (False, 1.), (True, GAP_SCALE), (False, GAP_SCALE)):
            for spot in spots:
                self.try_put(spot, big, scale, taken, put, tables, items)
        return sorted(items, key=lambda v: v[0])

    def table(self, key):
        """その街の周りの部品と、抽選の重み。街の傾向に合う物が `THEME_SHARE` を占め、正反対の物は外す。

        先に挙げた物ほど多く、1つだけ置く物は少なく。戻り値は `(行, 空いた所を埋める部品)`。
        """
        theme = self.theme(key)
        fitting, around = catalog.THEMES[theme], self.place(key)["around"]
        clash = catalog.CLASHES.get(theme, ())
        same = [c for c in around if c in fitting]
        same += [c for c in fitting if c not in same]           # 選ばれた物を先に
        rest = [c for c in around if c not in fitting and c not in clash and catalog.FILL_PARTS[c]["sheet"] not in clash]

        def rows(codes, share):
            out = [(c, catalog.FILL_PARTS[c], (1., .8, .62, .5, .4)[min(rank, 4)] * (.35 if catalog.FILL_PARTS[c]["same"] >= 200 else 1))
                   for rank, c in enumerate(codes)]
            neon = sum(row[2] for row in out if row[1]["sheet"] == "neon")
            other = sum(row[2] for row in out) - neon
            if neon * (1 - NEON_MOST) > other * NEON_MOST > 0:
                less = other * NEON_MOST / (neon * (1 - NEON_MOST))
                out = [(c, part, weight * (less if part["sheet"] == "neon" else 1)) for c, part, weight in out]
            total = sum(row[2] for row in out) or 1.
            return [(c, part, weight * share / total) for c, part, weight in out]
        out = rows(same, catalog.THEME_SHARE) + rows(rest, 1 - catalog.THEME_SHARE)
        built = catalog.GROUNDS[self.place(key)["ground"]][1] in catalog.BUILT
        mass = next((row for row in out if row[1]["same"] == 0 and (row[1]["how"] in ("wood", "soft") or built and row[1]["how"] == "row")), None)
        code = catalog.MASS[self.place(key)["ground"]]
        return out, mass or (code, catalog.FILL_PARTS[code], 0)

    @staticmethod
    def block(taken, x0, y0, x1, y1, ellipse=False):
        x0, y0, x1, y1 = (int(max(0, v)) for v in (x0, y0, x1, y1))
        if not ellipse:
            taken[y0:y1, x0:x1] = True
            return
        area = taken[y0:y1, x0:x1]
        if area.size:
            yy, xx = np.mgrid[0:area.shape[0], 0:area.shape[1]]
            area |= ((xx / (area.shape[1] / 2.) - 1) ** 2 + (yy / (area.shape[0] / 2.) - 1) ** 2) < 1

    def visible(self):
        """街の絵の外に見える道の点。"""
        out = []
        for road, line in self.lines.items():
            out += atlas.outside(line, [(self.pos[k][0], self.pos[k][1], self.dims[k][0], self.dims[k][1] * 1.1) for k in road.split("-")])
        return out

    def try_put(self, spot, big, scale, taken, put, tables, items):
        x, y, u1, u2, u3 = spot
        i, j = int(y), int(x)
        if self.alpha[i, j] < .8:
            return
        near, total, key = self.near[:, i // HALF, j // HALF], 0., self.keys[-1]
        for index, share in enumerate(near):
            total += float(share)
            if u1 < total:
                key = self.keys[index]
                break
        if self.rings:
            ring = min((float(self.outside(k, x, y)) / wide, k) for k, wide in self.rings.items())
            if ring[0] < 1:
                key = ring[1]
        table, mass = tables[key]
        away = np.hypot(x - self.pos[key][0], (y - self.pos[key][1]) * 1.2) - self.dims[key][0]
        if self.built[i, j] < .5 and away <= ROW_NEAR:
            table = [(code, part, weight * (ROW_MORE if part["how"] == "row" else 1)) for code, part, weight in table]
        pick = u2 * sum(row[2] for row in table)
        for code, part, weight in table:
            pick -= weight
            if pick < 0:
                break
        else:
            return
        if (part["how"] == "row" and self.built[i, j] < .5 and away > (200 if self.genre(key) in catalog.NIGHT else ROW_NEAR)) or (part["same"] and any(
                p[3] == code and np.hypot(p[0] - x, p[1] - y) < part["same"] for p in put)):
            code, part, _weight = mass         # 離れた家並みは名前の無い街に見え、同じ畑が並ぶと目立つ
        how = part["how"]
        if (self.water[i, j] > .9) != (how == "sea"):
            return
        if (part["low"] >= 100) != big or (scale < 1 and (part["same"] or how not in ("wood", "row", "soft", "field"))):
            return
        wide = (part["low"] + (part["high"] - part["low"]) * u3) * scale * FILL_SCALE
        sheet = part["sheet"]
        other = catalog.ALTERNATES.get(sheet)
        if other and int(u3 * 1000) % 2:
            sheet = other
        w0, h0 = self.parts.size(sheet, part["index"])
        tall = wide * h0 / w0
        left, top = int(x - wide / 2), int(y - tall)
        if left < 4 or top < 4 or left + wide > W - 4:
            return
        if taken[top + int(tall * .12):i, left + int(wide * .08):left + int(wide * .92)].any():
            return
        foot = slice(int(y - tall * .3), i), slice(left + int(wide * .1), left + int(wide * .9))
        wet = self.water[foot].mean()
        if how == "sea" and self.water[top:i, left:int(left + wide)].mean() < .8:
            return
        if self.alpha[foot].mean() < .8 or how != "sea" and (not .12 < wet < .8 if how == "shore" else wet > (.45 if how == "reed" else .08)):
            return
        for px, py, pw, pcode, phow in put:
            both, dx, dy = (pw + wide) * .5, abs(px - x), abs(py - y)
            if how == "row" and phow == "row":
                if dx < both * .62 and dy < both * .30:
                    return
            elif dx < both * (.56 if how == "wood" else .74) and dy < both * (.27 if pcode == code else .62 if "item" in (how, phow) else .42):
                return
        put.append((x, y, wide, code, how))
        fade = .24 if how in ("soft", "field", "reed", "sea") else .10
        items.append((y, left, top, _tone(_fit(self.part(sheet, part["index"], key), wide, u3 * 7 % 1 < .5),
                                          self.paper["water"] if how == "sea" else self.color[i, j], self.paper["tint"], self.paper["art"], fade), key, False,
                      part["sheet"] in catalog.LIT or code in catalog.LIT, part["sheet"] in catalog.DRAWN_DARK))

    # ------------------------------------------------------------ まとめ
    @staticmethod
    def lay(canvas, art, left, top):
        """端からはみ出す分を切って重ねる。"""
        x, y = max(0, -left), max(0, -top)
        if x < art.width and y < art.height:
            canvas.alpha_composite(art, (max(0, left), max(0, top)), (x, y))

    @staticmethod
    def shine(canvas, light):
        """明かりを周りへにじませる。"""
        light = light.convert("RGB")
        glow = sum(np.asarray(light.filter(ImageFilter.GaussianBlur(size)), np.float32) * power
                   for size, power in ((3, .6 * GLOW), (12, 1.0 * GLOW), (46, 2.2 * GLOW)))
        base = np.asarray(canvas.convert("RGB"), np.float32)
        return Image.fromarray((255 - (255 - base) * (1 - glow.clip(0, 235) / 255)).clip(0, 255).astype(np.uint8), "RGB")

    def paint(self):
        rgb = self.ground()
        canvas = Image.fromarray(rgb.clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
        items = self.fill()
        light = Image.new("RGBA", canvas.size, (0, 0, 0, 255))
        if self.night:
            cars = self.cars.clip(0, 255).astype(np.uint8)
            canvas = Image.fromarray(np.maximum(np.asarray(canvas.convert("RGB")), cars), "RGB").convert("RGBA")
            light = Image.fromarray(cars, "RGB").convert("RGBA")
        for _bottom, left, top, art, key, town, shining, drawn in items:
            if key in self.night:
                art, glow = _night(art, shining, drawn, town and self.genre(key) not in catalog.NIGHT)
                self.lay(light, glow, left, top)
            elif self.night:
                self.lay(light, Image.merge("RGBA", [Image.new("L", art.size)] * 3 + [art.getchannel("A")]), left, top)
            if town:
                art, left, top = _shadow(art), left - SHADOW, top - SHADOW
            self.lay(canvas, art, left, top)
        if self.night:
            canvas = self.shine(canvas, light)
        return canvas.convert("RGB"), self.data()

    def data(self):
        """`map.json` の形の、街の位置と道の曲がり。"""
        towns = {}
        for key in self.keys:
            (x, y), (w, h) = self.pos[key], self.dims[key]
            towns[key] = {"x": round(x / W, 4), "y": round(y / H, 4), "w": round(2 * w / W, 4), "h": round(2 * h / H, 4)}
        roads = {road: [[round(x / W, 4), round(y / H, 4)]] for road, (x, y) in self.bend.items()}
        out = {"towns": towns, "groups": [], "roads": roads, "dark": bool(self.paper.get("dark") if self.dark is None else self.dark)}
        return dict(out, line=list(self.line)) if self.line else out


def make(towns, choice, seed, design=atlas.PICTURE, places=None):
    """`(絵, map.json の内容)`。

    `places` は前に描いた地図の街の位置（`{id: {"x", "y"}}`）。街の顔ぶれが同じなら、そのまま使う（デザインを替えても街が動かないように）。"""
    spots = {k: (places[k]["x"] * W, places[k]["y"] * H) for k in towns} if places and set(places) == set(towns) else None
    if design == atlas.PICTURE:
        return _Painter(towns, choice, seed, spots).paint()
    from . import designs
    return designs.DRAWERS[design](towns, choice, seed, spots).paint()
