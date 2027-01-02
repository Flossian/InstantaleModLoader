# -*- coding: utf-8 -*-
"""画面左下の MOD 用のボタンと、その一覧の行のアイコンを描く（ゲームのアイコンと同じ絵柄）。開発用。

    python tools\\draw_hud_icons.py                      # 下の表（ICONS）の画像を全部書き出す
    python tools\\draw_hud_icons.py icon_flag holdings   # 名前を付けた画像だけ
    python tools\\draw_hud_icons.py --sheet out\\hud_icons.png   # 見比べ用の一覧（8倍）も書く

絵柄はゲームの `Assets\\images\\icons\\interface\\dark_icon_*.png` に揃える:

  大きさ    32×32 のドット。物は絵の幅いっぱい（28 ドット前後）に描き、外側に1ドット以上空ける
  立体      正面の平らな塗りにせず、光の当たる明るい縁と暗い影の縁を付ける。部品の境には暗い線を入れる
  光        左上から
  質感      ドットごとに明るさと色味を少しずつ散らす
  輪郭      端のドットを暗い紫に寄せる
  ホバー時  絵の外側に1周白い縁
  押下時    通常時と同じ形を白一色で

一覧の行の絵は小さい（幅 1280 の画面では 26px）ので、細い線や小さな部品に頼らない。

16倍の大きさで面を重ねて塗り（`Paint`）、32×32 へ縮めてからドットの仕上げをする（`render`）。
乱数の種は絵ごとに固定なので、何度書き出しても同じ画像になる。
"""

import argparse
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
#: ドットの数と、塗るときの1ドットの大きさ。
N, Z = 32, 16
S = N * Z
WHITE = (255, 255, 255, 255)
NEIGHBORS = ((1, 0), (-1, 0), (0, 1), (0, -1))
#: 端のドットを寄せる色と、その強さ。
OUTLINE = (44, 36, 52)
OUTLINE_MIX = 0.42
#: 明るさの散らし（割合）と色味の散らし。
NOISE = 0.075
TINT = 7
#: 左右対称の絵を 40×40 で書き出すときに2つにする列（行も同じ）。中心に対して左右対称な8つ。
#: ゲームは 32×32 の画像を 40px へ伸ばすとき、4列に1列を2つにする。その並びは左右対称でない。
DOUBLED = (1, 5, 9, 13, 18, 22, 26, 30)


def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


class Paint:
    """座標は 32×32 のマス（小数可）。面ごとに、左上からの光の濃淡・明るい縁・暗い縁を付ける。"""

    def __init__(self):
        self.im = Image.new("RGB", (S, S), (0, 0, 0))
        self.a = Image.new("L", (S, S), 0)

    def mask(self, draw):
        m = Image.new("L", (S, S), 0)
        draw(ImageDraw.Draw(m))
        return m

    def poly(self, pts, *args, **kw):
        self.fill(self.mask(lambda d: d.polygon([(x * Z, y * Z) for x, y in pts], fill=255)), *args, **kw)

    def ell(self, cx, cy, rx, ry, *args, **kw):
        self.fill(self.mask(lambda d: d.ellipse([(cx - rx) * Z, (cy - ry) * Z, (cx + rx) * Z, (cy + ry) * Z],
                                                fill=255)), *args, **kw)

    def line(self, pts, width, *args, **kw):
        def draw(d):
            q = [(x * Z, y * Z) for x, y in pts]
            d.line(q, fill=255, width=int(width * Z), joint="curve")
            r = width * Z / 2
            for x, y in (q[0], q[-1]):
                d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        self.fill(self.mask(draw), *args, **kw)

    def fill(self, m, light, dark, rim=None, shade=None, ink=None, rim_w=1.0, ink_w=1.0, angle=(1, 1)):
        """`light`→`dark` を左上から右下へ。`rim` は光の当たる縁、`shade` は影の縁、`ink` は下の面との境の暗い線。"""
        box = m.getbbox()
        if not box:
            return
        if ink:
            fat = m.filter(ImageFilter.MaxFilter(int(ink_w * Z) * 2 + 1))
            self.im.paste(ink, (0, 0), ImageChops.multiply(fat, self.a.point(lambda v: 255 if v else 0)))
        x0, y0, x1, y1 = box
        ax, ay = angle
        g = Image.new("RGB", (S // 8, S // 8))
        px = g.load()
        lo = min(ax * x0, ax * x1) + min(ay * y0, ay * y1)
        hi = max(ax * x0, ax * x1) + max(ay * y0, ay * y1)
        for y in range(S // 8):
            for x in range(S // 8):
                t = (ax * x * 8 + ay * y * 8 - lo) / float(max(1, hi - lo))
                px[x, y] = mix(light, dark, max(0.0, min(1.0, t)))
        g = g.resize((S, S), Image.BILINEAR)
        self.im.paste(g, (0, 0), m)
        off = int(rim_w * Z * 0.75)
        if shade:
            moved = Image.new("L", (S, S), 0)
            moved.paste(m, (-off, -off))
            self.im.paste(shade, (0, 0), ImageChops.subtract(m, moved))
        if rim:
            moved = Image.new("L", (S, S), 0)
            moved.paste(m, (off, off))
            self.im.paste(rim, (0, 0), ImageChops.subtract(m, moved))
        self.a = ImageChops.lighter(self.a, m)

    def cut(self, m):
        self.a = ImageChops.subtract(self.a, m)

    def halo(self, m, width=1.0):
        """`m` の周りを透明に抜く（上に重ねる物との間を空ける）。"""
        self.cut(m.filter(ImageFilter.MaxFilter(int(width * Z) * 2 + 1)))

    def small(self, edge=0.5):
        """32×32 へ縮めた `{(x, y): 色}`。"""
        rgb = Image.new("RGB", (S, S), (0, 0, 0))
        rgb.paste(self.im, (0, 0), self.a)
        rgb = rgb.resize((N, N), Image.BOX)
        cover = self.a.resize((N, N), Image.BOX)
        out = {}
        for y in range(N):
            for x in range(N):
                c = cover.getpixel((x, y)) / 255.0
                if c >= edge:
                    out[(x, y)] = tuple(min(255, int(v / c)) for v in rgb.getpixel((x, y)))
        return out


STEEL = dict(light=(176, 182, 204), dark=(74, 78, 104), rim=(218, 222, 232), shade=(56, 58, 84), ink=(34, 32, 48))
BRASS = dict(light=(206, 160, 82), dark=(132, 88, 46), rim=(238, 208, 138), shade=(92, 58, 38), ink=(44, 28, 28))
WOOD = dict(light=(142, 98, 70), dark=(88, 56, 48), rim=(178, 130, 92), shade=(62, 40, 42), ink=(36, 26, 30))


def gear_pts(cx, cy, outer, inner, teeth, root, tip):
    """歯車の輪郭。`root` と `tip` は、歯の付け根と先の幅の半分（歯1つ分の角度に対する割合）。"""
    pts = []
    for i in range(teeth):
        a = i * 2 * math.pi / teeth
        w = 2 * math.pi / teeth
        for r, off in ((inner, -root), (outer, -tip), (outer, tip), (inner, root)):
            t = a + off * w
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


def gear():
    """左下の MOD 用のボタン（銀の歯車。歯は8枚。右下に金のプラス）。"""
    p = Paint()
    cx, cy = 14.0, 14.0
    p.poly(gear_pts(cx, cy, 12.4, 8.8, 8, 0.33, 0.24), **dict(STEEL, light=(188, 194, 214), rim=(228, 232, 240)))
    p.ell(cx, cy, 6.6, 6.6, (96, 100, 126), (158, 164, 186), rim=(62, 64, 90), shade=(190, 196, 212), rim_w=0.9)
    p.cut(p.mask(lambda d: d.ellipse([(cx - 3.3) * Z, (cy - 3.3) * Z, (cx + 3.3) * Z, (cy + 3.3) * Z], fill=255)))
    x, y, r, w = 24.0, 24.0, 6.0, 2.0
    plus = [(x - w, y - r), (x + w, y - r), (x + w, y - w), (x + r, y - w), (x + r, y + w), (x + w, y + w),
            (x + w, y + r), (x - w, y + r), (x - w, y + w), (x - r, y + w), (x - r, y - w), (x - w, y - w)]
    p.halo(p.mask(lambda d: d.polygon([(a * Z, b * Z) for a, b in plus], fill=255)), 1.0)
    p.poly(plus, (226, 178, 88), (164, 112, 52), rim=(246, 220, 150), shade=(116, 74, 40))
    return p


def house():
    """ローダの「家と施設」の行（斜めから見た家。左に扉のある壁、右に屋根と灯りの窓）。"""
    p = Paint()
    ink = (40, 28, 32)
    p.poly([(21, 4), (25, 5), (25, 13), (21, 13)], (128, 116, 118), (84, 74, 86), rim=(160, 146, 142),
           shade=(62, 54, 68), ink=ink)
    p.poly([(14, 16), (28, 14), (28, 25.5), (14, 29.5)], (128, 98, 76), (92, 68, 62), shade=(66, 48, 52), ink=ink)
    p.poly([(4, 13.5), (9.5, 5), (15.8, 17), (15.8, 29.6), (4, 26)], (196, 164, 122), (150, 116, 86),
           rim=(222, 194, 150), shade=(110, 82, 68), ink=ink)
    p.poly([(9, 3.2), (23, 2.6 + 3.2), (30, 15), (16.8, 18.4)], (176, 88, 68), (112, 52, 52), rim=(214, 128, 96),
           shade=(76, 38, 46), ink=ink, angle=(0.3, 1))
    for t in (0.36, 0.68):                        # 屋根瓦の段
        a = (9 + (16.8 - 9) * t, 3.2 + (18.4 - 3.2) * t)
        b = (23 + 7 * t, 5.8 + 9.2 * t)
        p.line([a, b], 0.8, (112, 54, 52), (86, 42, 46))
    p.line([(9.4, 4.2), (2.6, 15.2)], 2.2, (204, 112, 84), (150, 74, 60), rim=(230, 154, 112), ink=ink, ink_w=0.5)
    p.line([(9.6, 4.4), (16.2, 18.0)], 1.7, (156, 76, 62), (112, 52, 52))
    p.poly([(7, 20), (11.4, 21), (11.4, 28.6), (7, 27)], (98, 62, 48), (70, 44, 42), rim=(48, 32, 34), ink=None)
    p.ell(10.3, 24.6, 0.7, 0.7, (240, 206, 120), (240, 206, 120))
    p.poly([(19, 20), (24.6, 18.8), (24.6, 23.2), (19, 24.6)], (252, 222, 138), (222, 164, 78), ink=ink, ink_w=0.9)
    p.line([(21.8, 19.4), (21.8, 23.8)], 0.7, (120, 80, 52), (120, 80, 52))
    return p


def leaf(p, x, y, angle, length, width, tone, ink=(26, 34, 30)):
    """付け根 (x, y) から `angle` の向きに伸びる葉。`tone` は 0 が明るい葉、1 が暗い葉。"""
    ux, uy = math.cos(angle), math.sin(angle)
    left, right = [], []
    for i in range(13):
        t = i / 12.0
        w = width * math.sin(math.pi * t ** 0.85)
        px, py = x + ux * length * t, y + uy * length * t
        left.append((px - uy * w, py + ux * w))
        right.append((px + uy * w, py - ux * w))
    lights = (((158, 182, 96), (94, 126, 66)), ((124, 154, 80), (68, 98, 58)))[tone]
    p.poly(left + right[::-1], lights[0], lights[1], rim=((204, 216, 138), (160, 182, 104))[tone],
           shade=((64, 90, 54), (48, 72, 50))[tone], ink=ink, rim_w=0.8, ink_w=0.6)


def laurel():
    """`317_reputation` の行（月桂冠。上を開け、下を金のリボンで留める）。"""
    p = Paint()
    cx, cy, r = 16.0, 14.4, 9.4
    for side in (-1, 1):
        def at(deg, radius=r, side=side):
            t = math.radians(deg)
            return cx + side * radius * math.sin(t), cy + radius * math.cos(t)
        p.line([at(d) for d in range(4, 158, 6)], 1.5, (112, 104, 62), (78, 74, 50))
        for i in range(5):
            deg = 30 + i * 28
            x, y = at(deg)
            t = math.radians(deg)
            tx, ty = side * math.cos(t), -math.sin(t)          # 上へ向かう接線
            ox, oy = side * math.sin(t), math.cos(t)           # 外向き
            for out, tone in ((-0.62, 1), (0.72, 0)):
                p_angle = math.atan2(ty + oy * out, tx + ox * out)
                leaf(p, x, y, p_angle, 7.0 if tone == 0 else 5.6, 2.1 if tone == 0 else 1.7, tone)
    g = dict(BRASS)
    p.poly([(15.4, 24.6), (9.4, 21.8), (9.2, 27.6)], **g)
    p.poly([(16.6, 24.6), (22.6, 21.8), (22.8, 27.6)], **g)
    p.poly([(15, 25), (17, 25), (13.2, 30.4), (10.4, 29.4)], **g)
    p.poly([(15, 25), (17, 25), (21.6, 29.4), (18.8, 30.4)], **g)
    p.ell(16, 24.8, 2.2, 2.1, (240, 204, 120), (170, 118, 58), rim=(252, 230, 164), ink=(44, 28, 28), ink_w=0.6)
    return p


def rounded(p, pts, radius):
    """角を丸めた多角形のマスク。"""
    m = p.mask(lambda d: d.polygon([(x * Z, y * Z) for x, y in pts], fill=255))
    r = int(radius * Z)
    fat = m.filter(ImageFilter.GaussianBlur(r)).point(lambda v: 255 if v > 118 else 0)
    return fat


def caution():
    """`338_town_incidents` の行（注意の標識。JIS Z 8210 の「一般注意」の形）。左右対称に描く。"""
    p = Paint()
    p.fill(rounded(p, [(16, 0.6), (0.4, 30.4), (31.6, 30.4)], 1.1), (70, 52, 44), (36, 27, 30))
    p.fill(rounded(p, [(16, 3.4), (2.9, 28.9), (29.1, 28.9)], 0.7), (240, 202, 104), (188, 134, 58),
           rim=(250, 228, 160), shade=(136, 90, 46), angle=(0.25, 1))
    dark = dict(light=(58, 42, 38), dark=(38, 28, 32))
    p.poly([(13.9, 10.6), (18.1, 10.6), (17.1, 20.2), (14.9, 20.2)], **dark)
    p.ell(16, 23.8, 1.75, 1.75, **dark)
    return p


def flag():
    """`339_town_factions` の行（旗。波打つ赤い布に金の菱形の紋）。"""
    p = Paint()
    ink = (40, 24, 32)
    base, tip = (5.2, 29.6), (5.2, 3.0)
    p.line([base, tip], 2.4, **WOOD)

    def edge(t, top):
        x = 6.6 + t * 22.6
        wave = 1.9 * math.sin(t * 2 * math.pi * 0.98 + 0.25)
        return (x, (5.0 if top else 21.2 - 1.2 * t) + wave)
    n = 24
    top = [edge(i / n, True) for i in range(n + 1)]
    low = [edge(i / n, False) for i in range(n + 1)]
    notch = [(25.4, (top[-1][1] + low[-1][1]) / 2)]           # 燕尾
    p.poly(top + notch + low[::-1], (184, 72, 66), (122, 42, 50), rim=(220, 116, 94), shade=(82, 30, 42), ink=ink)
    for a, b, c1, c2 in ((0.30, 0.50, (118, 40, 50), (100, 34, 46)), (0.80, 0.93, (122, 42, 50), (96, 34, 44))):
        q = [edge(a + (b - a) * i / 6, True) for i in range(7)]
        r = [edge(a + (b - a) * i / 6, False) for i in range(7)]
        q = [(x, y + 1.0) for x, y in q]
        r = [(x, y - 0.8) for x, y in r]
        m = p.mask(lambda d: d.polygon([(x * Z, y * Z) for x, y in q + r[::-1]], fill=255))
        p.fill(ImageChops.multiply(m, p.a), c1, c2)
    cx, cy = 15.8, 12.7                                         # 菱の紋
    p.poly([(cx, cy - 4.6), (cx + 3.8, cy), (cx, cy + 4.6), (cx - 3.8, cy)], (236, 194, 104), (176, 122, 58),
           rim=(250, 226, 154), shade=(128, 80, 46), ink=(70, 26, 36), ink_w=0.6)
    p.ell(5.2, 3.4, 2.1, 2.1, (240, 204, 120), (160, 108, 54), rim=(252, 230, 164), ink=ink, ink_w=0.6)
    return p


def augment():
    """`350_body_augmentation` の行（胸像。向かって左が生身、右が機械で目が光る）。"""
    p = Paint()
    ink = (36, 28, 38)
    seam = 15.6

    def half(m, right):
        box = Image.new("L", (S, S), 0)
        d = ImageDraw.Draw(box)
        d.rectangle([int(seam * Z), 0, S, S] if right else [0, 0, int(seam * Z) - 1, S], fill=255)
        return ImageChops.multiply(m, box)

    skin = dict(light=(222, 172, 134), dark=(146, 98, 84), rim=(240, 204, 164), shade=(108, 70, 68))
    steel = dict(light=(170, 176, 198), dark=(78, 82, 108), rim=None, shade=(54, 56, 82))
    body = p.mask(lambda d: d.polygon([(x * Z, y * Z) for x, y in
                                       [(12, 19), (20, 19), (21, 22.4), (27, 24.4), (29.6, 27.6), (30, 30.2),
                                        (2, 30.2), (2.4, 27.6), (5, 24.4), (11, 22.4)]], fill=255))
    p.fill(half(body, False), **skin)
    p.fill(half(body, True), **steel)
    head = p.mask(lambda d: (d.ellipse([7.4 * Z, 1.8 * Z, 24.6 * Z, 17.6 * Z], fill=255),
                             d.polygon([(x * Z, y * Z) for x, y in
                                        [(7.9, 11), (24.1, 11), (22.6, 17.4), (18.4, 21.6), (13.6, 21.6),
                                         (9.4, 17.4)]], fill=255)))
    p.fill(half(head, False), ink=ink, **skin)
    p.fill(half(head, True), ink=ink, **steel)
    hair = p.mask(lambda d: d.polygon([(x * Z, y * Z) for x, y in
                                       [(7.2, 12.6), (6.8, 7), (9.4, 2.8), (13.4, 1.6), (15.6, 1.6), (15.6, 6.2),
                                        (12.6, 6.6), (9.8, 8.6), (9.2, 12.8)]], fill=255))
    p.fill(hair, (110, 74, 58), (72, 46, 44), rim=(146, 102, 74))
    p.line([(seam, 2.8), (seam, 29.6)], 1.1, (50, 48, 70), (44, 40, 60))
    p.poly([(10.8, 11.2), (13.8, 11.2), (13.8, 12.7), (10.8, 12.7)], (56, 36, 38), (56, 36, 38))
    p.ell(19.6, 11.8, 2.9, 2.9, (48, 50, 72), (40, 40, 60))      # 機械の目
    p.ell(19.6, 11.8, 1.75, 1.75, (190, 244, 246), (70, 178, 200))
    p.line([(18.2, 5.0), (22.2, 6.6)], 0.9, (64, 68, 94), (64, 68, 94))
    p.line([(13.0, 17.8), (seam, 17.8)], 0.9, (112, 66, 62), (112, 66, 62))
    for y in (17.2, 19.2):
        p.line([(17.4, y), (20.6, y)], 0.8, (54, 56, 80), (54, 56, 80))
    p.ell(23.6, 27.6, 1.5, 1.5, (206, 160, 84), (150, 100, 52), ink=ink, ink_w=0.5)
    return p


def turn(pts, cx, cy, deg):
    """点の並びを (cx, cy) の周りに回す。"""
    a = math.radians(deg)
    return [(cx + (x - cx) * math.cos(a) - (y - cy) * math.sin(a),
             cy + (x - cx) * math.sin(a) + (y - cy) * math.cos(a)) for x, y in pts]


def notebook():
    """`902_city_case` の行（書き付けの紙と虫眼鏡）。"""
    p = Paint()
    rot = lambda pts: turn(pts, 13, 15, -9)
    p.poly(rot([(4.4, 4.2), (18.6, 3.6), (22, 7), (22, 27), (4.4, 27)]), (232, 214, 172), (176, 146, 110),
           rim=(248, 238, 208), shade=(120, 92, 76))
    p.poly(rot([(18.6, 3.6), (22, 7), (18.6, 7)]), (170, 140, 106), (140, 110, 86))
    for y, x1 in ((8.6, 16.2), (12.6, 19.2), (16.6, 12.6), (20.6, 10.6)):
        p.line(rot([(7, y), (x1, y)]), 1.25, (126, 96, 82), (112, 82, 74))
    p.line([(24.2, 24.2), (28.8, 28.8)], 3.2, **WOOD)
    p.ell(19.4, 19.4, 7.4, 7.4, **BRASS)
    p.ell(19.4, 19.4, 5.0, 5.0, (182, 212, 220), (92, 134, 156), rim=(90, 60, 42), rim_w=0.7)
    p.line([(17.0, 18.2), (18.8, 16.4)], 1.3, (240, 250, 250), (240, 250, 250))
    return p


def party():
    """`415_party_status_outfits` の行（並んだ2人の胸像。奥が銀の髪に青い服、手前が金の髪に赤い服）。"""
    p = Paint()
    ink = (36, 28, 38)
    skin = dict(light=(236, 190, 152), dark=(172, 118, 98), rim=(248, 216, 180), shade=(130, 86, 78), ink=ink, ink_w=0.7)

    def bust(cx, top, cloth, hair):
        p.poly([(cx - 3.4, top + 12.6), (cx + 3.4, top + 12.6), (cx + 8.2, top + 16), (cx + 9, top + 21), (cx + 9, 30.4),
                (cx - 9, 30.4), (cx - 9, top + 21), (cx - 8.2, top + 16)], ink=ink, **cloth)
        p.poly([(cx - 2.2, top + 11), (cx + 2.2, top + 11), (cx, top + 16.4)], **skin)
        p.ell(cx, top + 7.2, 5.4, 6.2, **skin)
        p.poly([(cx - 6.4, top + 9), (cx - 6.2, top + 3.4), (cx - 3, top + 0.2), (cx + 2.6, top), (cx + 6, top + 3.2),
                (cx + 6.4, top + 9), (cx + 4.4, top + 8), (cx + 3.6, top + 4.8), (cx - 1, top + 5.6), (cx - 4.2, top + 5),
                (cx - 4.6, top + 8.4)], **hair)
        for x in (cx - 2.1, cx + 2.1):
            p.line([(x, top + 7.6), (x, top + 8.6)], 1.1, (58, 40, 48), (58, 40, 48))

    bust(21.8, 1.6, dict(light=(104, 134, 180), dark=(54, 72, 116), rim=(148, 176, 212), shade=(40, 52, 88)),
         dict(light=(190, 196, 212), dark=(116, 122, 148), rim=(226, 230, 238), shade=(84, 88, 114)))
    bust(10.2, 7.4, dict(light=(190, 76, 68), dark=(116, 42, 50), rim=(224, 122, 98), shade=(82, 30, 42)),
         dict(light=(236, 194, 104), dark=(170, 118, 56), rim=(250, 226, 154), shade=(124, 80, 46)))
    return p


def book():
    """`359_side_stories` の行（開いた本。革の表紙に、左は文の行、右は金の菱形の挿絵。赤いしおりが下へ垂れる）。"""
    p = Paint()
    cover = dict(rim=(190, 116, 74), shade=(66, 34, 34), ink=(34, 22, 28))
    page = dict(rim=(252, 242, 212), shade=(150, 118, 88), ink=(48, 32, 34))
    p.poly([(1.6, 8), (15, 9.5), (16, 10.5), (17, 9.5), (30.4, 8), (30.4, 26.4), (18, 27.4), (16, 29), (14, 27.4), (1.6, 26.4)],
           (158, 84, 54), (96, 48, 42), **cover)
    # 紙の束（下の段）と、いちばん上のページ
    left = [(3.4, 7), (7, 5), (11.4, 5), (16, 8), (16, 26.4), (11.4, 23.6), (7, 23.6), (3.4, 25)]
    right = [(32 - x, y) for x, y in left]
    for side in (left, right):
        p.poly([(x, y + 1.2) for x, y in side], (196, 168, 124), (152, 120, 88), ink=(48, 32, 34))
    p.poly(left, (240, 222, 180), (204, 174, 128), **page)
    p.poly(right, (232, 210, 164), (190, 156, 112), **page)
    p.poly([(14.4, 7.4), (16, 8.2), (17.6, 7.4), (17.6, 24.8), (16, 26), (14.4, 24.8)], (164, 130, 94), (126, 94, 72))
    ink = ((112, 80, 66), (96, 66, 58))
    for y, end in ((9.6, 12.8), (13, 12.8), (16.4, 11.4), (19.8, 12.8)):
        p.line([(6, y), (end, y + (0.9 if end > 12 else 0.6))], 1.3, *ink)
    p.poly([(23, 8.4), (27, 13.4), (23, 18.4), (19, 13.4)], (244, 196, 92), (190, 128, 54), rim=(255, 232, 158), shade=(136, 84, 44),
           ink=(112, 66, 48))
    p.line([(19.6, 21), (26.4, 20.2)], 1.3, *ink)
    p.poly([(20, 24.4), (23.4, 24.2), (23.4, 31), (21.7, 29.2), (20, 31)], (212, 66, 56), (150, 36, 42), rim=(236, 112, 90),
           shade=(104, 28, 38), ink=(40, 22, 30))
    return p


def _mod(folder, name):
    return os.path.join(ROOT, "runtime", "mods", folder, name)


def _asset(name):
    return os.path.join(ROOT, "runtime", "instantale_modloader", "assets", name)


#: (書き出す先のパス（拡張子と _hover / _click の前まで）, 描く関数, 乱数の種, 左右対称の絵か)
#: `354_rival_adventurer` の `icon_rival`（交差した2本の剣）はこのスクリプトで描いた絵ではないので、書き出さない。
ICONS = (
    (_asset("hud_mods"), gear, 11, False),
    (_mod("338_town_incidents", "icon_caution"), caution, 18, True),
    (_mod("339_town_factions", "icon_flag"), flag, 7, False),
    (_asset("holdings"), house, 13, False),
    (_mod("317_reputation", "icon_laurel"), laurel, 17, False),
    (_mod("350_body_augmentation", "icon_augment"), augment, 19, False),
    (_mod("359_side_stories", "icon_book"), book, 31, False),
    (_mod("415_party_status_outfits", "icon_party"), party, 29, False),
    (_mod("902_city_case", "icon_notebook"), notebook, 23, False),
)


def render(paint, seed):
    """`(通常時, ホバー時, 押下時)` の 32×32 の画像。"""
    rnd = random.Random(seed)
    cells = paint.small()
    normal = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for (x, y), color in sorted(cells.items()):
        light = 1 + rnd.uniform(-NOISE, NOISE)
        color = [value * light + rnd.uniform(-TINT, TINT) for value in color]
        if any((x + dx, y + dy) not in cells for dx, dy in NEIGHBORS):
            color = mix(color, OUTLINE, OUTLINE_MIX)
        normal.putpixel((x, y), tuple(max(0, min(255, int(value))) for value in color) + (255,))
    hover, click = normal.copy(), Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for y in range(N):
        for x in range(N):
            if (x, y) in cells:
                click.putpixel((x, y), WHITE)
            elif any((x + dx, y + dy) in cells for dx, dy in NEIGHBORS):
                hover.putpixel((x, y), WHITE)
    return normal, hover, click


def widen(image):
    """32×32 を 40×40 へ、`DOUBLED` の列と行を2つにして伸ばす。40px で表示しても左右対称のまま残る。"""
    order = [index for index in range(N) for _ in range(2 if index in DOUBLED else 1)]
    out = Image.new("RGBA", (len(order), len(order)), (0, 0, 0, 0))
    for y, sy in enumerate(order):
        for x, sx in enumerate(order):
            out.putpixel((x, y), image.getpixel((sx, sy)))
    return out


def main():
    names = [os.path.basename(head) for head, _fn, _seed, _even in ICONS]
    ap = argparse.ArgumentParser(description="画面左下の MOD 用のボタンと一覧の行のアイコンを書き出す")
    ap.add_argument("names", nargs="*", metavar="名前", help="書き出す画像（省くと全部）: " + " ".join(names))
    ap.add_argument("--sheet", help="見比べ用の一覧（8倍）の書き出し先")
    args = ap.parse_args()
    unknown = [name for name in args.names if name not in names]
    if unknown:
        ap.error("知らない名前: {}（あるのは {}）".format(" ".join(unknown), " ".join(names)))
    drawn = []
    for head, fn, seed, even in ICONS:
        if args.names and os.path.basename(head) not in args.names:
            continue
        images = render(fn(), seed)
        drawn.append(images)
        for suffix, image in zip(("", "_hover", "_click"), images):
            path = head + suffix + ".png"
            (widen(image) if even else image).save(path)
            print(path)
    if args.sheet:
        cell = N * 8 + 20
        sheet = Image.new("RGBA", (cell * 3, cell * len(drawn)), (8, 8, 10, 255))
        for row, images in enumerate(drawn):
            for col, image in enumerate(images):
                big = image.resize((N * 8, N * 8), Image.NEAREST)
                sheet.paste(big, (col * cell, row * cell), big)
        sheet.save(args.sheet)
        print(args.sheet)


if __name__ == "__main__":
    main()
