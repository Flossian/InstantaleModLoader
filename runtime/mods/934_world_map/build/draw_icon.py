# -*- coding: utf-8 -*-
"""一覧の行のアイコン（折り目のある地図）を描く。`python runtime\\mods\\934_world_map\\build\\draw_icon.py`"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, os.pardir, os.pardir, "tools"))
from draw_hud_icons import Paint, render  # noqa: E402


def folded_map():
    p = Paint()
    light = dict(rim=(248, 236, 202), shade=(122, 92, 72), ink=(50, 36, 38))
    p.poly([(2, 7), (11, 3.5), (11, 25), (2, 28.5)], (230, 208, 160), (186, 154, 110), **light)
    p.poly([(11, 3.5), (21, 7.5), (21, 29), (11, 25)], (196, 168, 122), (150, 118, 86), **light)
    p.poly([(21, 7.5), (30, 4), (30, 25.5), (21, 29)], (230, 208, 160), (180, 148, 106), **light)
    p.poly([(3.6, 20), (10, 16), (10, 23.6), (3.6, 26)], (126, 150, 92), (88, 112, 72))
    p.poly([(22.4, 11), (28.6, 8), (28.6, 14), (22.4, 17)], (110, 146, 168), (72, 104, 132))
    for x, y in ((6.2, 12.2), (9.4, 13), (13.4, 13.6), (16.4, 16.4), (19, 19.4)):
        p.ell(x, y, 0.95, 0.95, (110, 62, 46), (92, 50, 42))
    for ends in ([(22.8, 19.4), (27.8, 23.4)], [(27.8, 18.4), (22.8, 24.4)]):
        p.line(ends, 2.0, (214, 72, 54), (160, 40, 38))
    return p


if __name__ == "__main__":
    for suffix, image in zip(("", "_hover", "_click"), render(folded_map(), 29)):
        image.save(os.path.join(HERE, os.pardir, "icon_map" + suffix + ".png"))
