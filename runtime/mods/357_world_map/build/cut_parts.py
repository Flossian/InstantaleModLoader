# -*- coding: utf-8 -*-
"""マゼンタか緑の背景に描かれた一枚絵（assets/world_map/*.png）から部品を切り出し、parts/ に書く。

    python runtime/mods/357_world_map/build/cut_parts.py

一枚絵は横4つ × 縦3段（部品が8個のシートは縦2段）。境目は、等分した線の近くで部品がいちばん少ない列・行を探して決める。
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
SHEETS = os.path.normpath(os.path.join(MOD, os.pardir, os.pardir, os.pardir, "assets", "world_map"))
sys.path.insert(0, MOD)
import catalog  # noqa: E402

#: 背景の色。桃色や紫のネオンがある絵は、緑の背景で描く。
KEYS = {"magenta": np.array((253, 1, 252), np.float32), "green": np.array((1, 253, 1), np.float32)}
TOWN_WIDTH = 350            # 地図で使う最大の幅（`layout.WIDTHS` の都市）より大きく
COLORS = 255
#: 桃色の物が描かれていないシート（煙に背景の色が混ざった所を、灰色に戻してよい）。`(シート, 番号)` は1つだけの指定。
NO_PINK = {"medieval", "medievalrow", "steam", "frontier", "frontier_alt", "urban", "ruin", "postapoc", "dark", "darkland",
           "future", ("modern", 6), ("future2", 6), ("medieval2", 9), ("bleak", 0), ("bleak", 5), ("bleak", 11), ("legend", 0), ("legend", 4), ("wreck", 1),
           ("heroic", 0), ("grim", 5), ("steam2", 3), ("steam2", 6), ("steam2", 8), ("steam2", 9)}
#: 桃色と紫の物が1つも無いシート（細い隙間に残った背景の色を、全体から引いてよい）。
NO_PURPLE = {"medieval2", "bleak", "desert", "asia", "north", "legend", "wreck", "homes", "lands", "heroic", "grim", "modern2", "steam2", "school", "academy"}
#: その中で、紫の物が描いてある部品（ぶどうの房・夜の看板）。
PURPLE = {("heroic", 10), ("modern2", 4)}
#: 縁がまっすぐな部品を、切れた絵とみなさないシート（柵や崖が枠いっぱいに描いてある）。
KEEP_EDGE = {"bleak", "desert", "asia", "north", "legend", "wreck", "homes", "lands", "heroic", "grim", "modern2", "steam2", "school", "academy", "campus"}

#: 風景ごと四角く描いてある部品（左右と下の縁を崩して、地面へ溶かす）。
SCENES = {("modern2", i) for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)} | {("steam2", i) for i in (7, 8, 10, 11)}
#: 周りの部品より色が鮮やかなシートの、彩度に掛ける割合。
MUTED = {"modern2": .80, "school": .86, "academy": .88, "campus": .80}


def spread(mask, times):
    """真の範囲を上下左右へ `times` 画素広げる。"""
    mask = mask.copy()
    for _ in range(times):
        wide = mask.copy()
        wide[1:] |= mask[:-1]
        wide[:-1] |= mask[1:]
        wide[:, 1:] |= mask[:, :-1]
        wide[:, :-1] |= mask[:, 1:]
        mask = wide
    return mask


def clear(image):
    """背景の色を透明にする。絵にもともとある桃色や紫（緑の背景なら草木の緑）は残す。"""
    a = np.asarray(image.convert("RGB"), np.float32)
    green = a[2:12, 2:12].mean((0, 1)).argmax() == 1
    key, spill = (KEYS["green"], (0, 1, 0)) if green else (KEYS["magenta"], (1, 0, 1))

    def excess(rgb):
        """背景の色に寄っている強さ。"""
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        return g - np.maximum(r, b) if green else np.minimum(r, b) - g
    m = excess(a)
    alpha = 1 - np.clip((m - 14) / 222, 0, 1)
    alpha = np.where(alpha < .06, 0, alpha)
    # 背景の混ざりは赤と青が同じ強さで強い。絵の桃色や紫は、どちらかに寄る
    keep = ~spread(m > 190, 3) & ((m < 8) | (m < 75) & (np.abs(a[..., 0] - a[..., 2]) > 38))
    alpha = np.where(keep, 1, alpha)
    color = np.clip((a - (1 - alpha[..., None]) * key) / np.maximum(alpha, .06)[..., None], 0, 255)
    color -= np.maximum(excess(color) - 6, 0)[..., None] * np.array(spill, np.float32)
    return np.where(keep[..., None], a, color), alpha


def plain_smoke(cell):
    """煙に混ざった背景の桃色を、同じ明るさの灰色にする。"""
    r, g, b = (cell[..., i] for i in range(3))
    smoke = (np.maximum(r, b) > 125) & (r - g > 4) & (r - g < 75) & (b - g > -14)
    light = cell[..., :3].mean(-1, keepdims=True) * np.array((1.01, 1, .97), np.float32)
    cell[..., :3] = np.where(smoke[..., None], light, cell[..., :3])
    return cell


def valley(amount, at, reach=46):
    """`at` の近くで、部品がいちばん少ない位置。"""
    part = np.convolve(np.pad(amount[at - reach:at + reach + 1].astype(float), 3, mode="edge"), np.ones(7) / 7, "valid")
    low = np.flatnonzero(part <= part.min() + .01)
    return at - reach + int(low[np.argmin(abs(low - reach))])


def rough(cell, seed):
    """縁がまっすぐ切れている絵の左右を、不ぞろいに崩す。"""
    h, w = cell.shape[:2]
    jag = np.random.default_rng(seed).random((2, h // 14 + 3))
    for side in (0, 1):
        if (cell[:, 3 if side == 0 else w - 4, 3] > 128).mean() > .30:
            depth = np.interp(np.arange(h) / 14, np.arange(jag.shape[1]), jag[side]) * w * .10
            x = np.arange(w)[None] if side == 0 else np.arange(w)[None, ::-1]
            cell[..., 3] *= np.clip((x - depth[:, None]) / 6, 0, 1)
    return cell


def melt(cell, seed):
    """四角く切り取られた風景の、左右と下の縁を不ぞろいに崩してぼかす。"""
    h, w = cell.shape[:2]
    rng = np.random.default_rng(seed)

    def depth(length):
        wave = np.interp(np.arange(length) / 26, np.arange(length // 26 + 3), rng.random(length // 26 + 3))
        return w * (.005 + .065 * wave + .02 * np.interp(np.arange(length) / 7, np.arange(length // 7 + 3), rng.random(length // 7 + 3)))

    ink = cell[..., 3] > 40
    x, y = np.arange(w)[None], np.arange(h)[:, None]
    bottom = h - 1 - ink[::-1].argmax(0)[None]
    for gap in (x - depth(h)[:, None], w - 1 - x - depth(h)[:, None], bottom - y - depth(w)[None]):
        cell[..., 3] *= np.clip(gap / (w * .035), 0, 1)
    return cell


def feather(image):
    """畑などの縁を、内側へ向かってぼかす。"""
    alpha = image.getchannel("A")
    pad = Image.new("L", (alpha.width + 60, alpha.height + 60))
    pad.paste(alpha, (30, 30))
    soft = pad.filter(ImageFilter.GaussianBlur(alpha.width * .035)).crop((30, 30, 30 + alpha.width, 30 + alpha.height))
    a, s = np.asarray(alpha, np.float32), np.asarray(soft, np.float32)
    image.putalpha(Image.fromarray(np.minimum(a, np.clip((s - 120) * 2.1, 0, 255)).astype(np.uint8)))
    return image


def thin_fog(cell):
    """霧ごと描かれた黒い森の霧を、暗く薄くする（並べたときに四角く見えるため）。"""
    h, w = cell.shape[:2]
    x, y = np.abs(np.linspace(-1, 1, w))[None], np.linspace(0, 1, h)[:, None]
    fog = (cell[..., :3].mean(-1) > 78) & (np.ptp(cell[..., :3], axis=-1) < 26)
    cell[..., 3] *= np.where(fog, np.clip(1.15 - x ** 2 * 1.3 - np.clip(.45 - y, 0, 1) * 1.3, 0, 1) * .38, 1)
    cell[..., :3] = np.where(fog[..., None], cell[..., :3] * .62, cell[..., :3])
    return cell


def thin_water(cell):
    """水ごと描かれたサンゴや屋根の水を薄くする（地図の水の色が見えるように）。"""
    dry = np.clip((cell[..., 0] - cell[..., 2] + 45) / 45, 0, 1)
    dry = np.asarray(Image.fromarray((dry * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255
    h, w = cell.shape[:2]
    x, y = np.linspace(-1, 1, w)[None], np.linspace(-1, 1, h)[:, None]
    cell[..., 3] *= np.maximum(dry, .14 * np.clip((1 - np.maximum(abs(x), abs(y))) * 5 - .4, 0, 1))
    return cell


def cut(sheet, rows, count=12):
    """一枚絵を `count` 個に切って返す。`rows` は埋める部品の行（街の絵なら None）。"""
    color, alpha = clear(Image.open(os.path.join(SHEETS, sheet + ".png")))
    height, width = alpha.shape
    on = alpha > .25
    lines = count // 4
    ys = [0] + [valley(on.sum(1), at) for at in ((512,) if lines == 2 else (345, 657))] + [height]
    out = []
    for r in range(lines):
        band = on[ys[r]:ys[r + 1]].sum(0)
        xs = [0] + [valley(band, at) for at in (388, 765, 1148)] + [width]
        for c in range(4):
            box = slice(ys[r], ys[r + 1]), slice(xs[c], xs[c + 1])
            cell = np.dstack([color[box], alpha[box] * 255])
            ink = cell[..., 3] > 40
            y, x = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
            cell = cell[y[0]:y[-1] + 1, x[0]:x[-1] + 1].copy()
            if sheet not in KEEP_EDGE:
                cell = rough(cell, r * 4 + c)
            if sheet in NO_PURPLE and (sheet, r * 4 + c) not in PURPLE:
                cell[..., (0, 2)] -= np.maximum(np.minimum(cell[..., 0], cell[..., 2]) - cell[..., 1] - 3, 0)[..., None]
            if sheet in NO_PINK or (sheet, r * 4 + c) in NO_PINK:
                cell = plain_smoke(cell)
            if (sheet, r * 4 + c) == ("darkland", 2):
                cell = thin_fog(cell)
            if sheet in MUTED:
                grey = cell[..., :3].mean(-1, keepdims=True)
                cell[..., :3] = grey + (cell[..., :3] - grey) * MUTED[sheet]
            if (sheet, r * 4 + c) in SCENES:
                cell = melt(cell, r * 4 + c)
            row = rows[r * 4 + c] if rows else None
            if row and row[1] == "sea":
                cell = thin_water(cell)
            image = Image.fromarray(cell.clip(0, 255).astype(np.uint8), "RGBA")
            if row and row[1] == "field":
                image = feather(image)
            target = TOWN_WIDTH if row is None else row[3] + 6
            if image.width > target:
                image = image.resize((target, max(1, round(image.height * target / image.width))), Image.LANCZOS)
            out.append(image)
    return out


def main():
    target = os.path.join(MOD, "parts")
    os.makedirs(target, exist_ok=True)
    jobs = [(s, None) for s in catalog.TOWNS] + [(s, v[2]) for s, v in catalog.FILLS.items()]
    jobs += [(alt, catalog.FILLS[s][2]) for s, alt in catalog.ALTERNATES.items()]
    only, boxes, total = set(sys.argv[1:]), {}, 0
    for sheet, rows in jobs:
        if only and sheet not in only:
            continue
        images = cut(sheet, rows, len(rows or catalog.TOWNS[sheet][2]))
        cell_w, cell_h = max(i.width for i in images) + 2, max(i.height for i in images) + 2
        page = Image.new("RGBA", (cell_w * 4, cell_h * 3))
        boxes[sheet] = []
        for i, image in enumerate(images):
            x, y = i % 4 * cell_w, i // 4 * cell_h
            page.paste(image, (x, y))
            boxes[sheet].append([x, y, image.width, image.height])
        path = os.path.join(target, sheet + ".png")
        page.quantize(COLORS, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)
        total += os.path.getsize(path)
    table = {}
    if only:                    # 一部のシートだけなら、ほかのシートの箱は残す
        with open(os.path.join(target, "boxes.json"), encoding="utf-8") as fh:
            table = json.load(fh)
    table.update(boxes)
    with open(os.path.join(target, "boxes.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(table, fh, separators=(",", ":"), sort_keys=True)
        fh.write("\n")
    print("{} 枚 {:.1f} MB".format(len(boxes), total / 1e6))


if __name__ == "__main__":
    main()
