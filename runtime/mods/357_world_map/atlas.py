# -*- coding: utf-8 -*-
"""地図のデータの読み書きと、画面に渡す内容の組み立て（Kivy もゲームも使わない）。

世界ごとのフォルダ（`state/world_map/<世界名>/`）に置く。

| ファイル | 中身 | 書くのは |
|---|---|---|
| `map.png`（jpg・jpeg・webp も可） | 自分で用意した絵。あればこれを表示し、自動では作らない | 遊ぶ人 |
| `map.json` | `map.png` の上の街の位置 | 「位置を直す」 |
| `made.png` | 自動で作った絵地図 | `draw.py` |
| `made.json` | `made.png` の上の街の位置と、選んだ部品 | `draw.py` |
| `made_<デザイン>.png`・`.json` | ほかのデザインの絵と、同じ内容のデータ。そのデザインを選んだときに作る | `designs.py` |
| `view.json` | 選んでいるデザイン | 「デザイン」 |

自動の絵のデータには、何回目に作った地図か（`take`）も入れる。`take` が最も大きい物が今の地図で、それより小さい絵は作り直す前の物なので表示しない。

位置はすべて絵の左上を (0, 0)、右下を (1, 1) とする割合。

    {"towns":  {"<土地の id>": {"x", "y": 街の絵の中心, "w", "h": 街の絵の大きさ, "group": 勢力の名前}},
     "groups": [{"name": 勢力の名前, "color": "#rrggbb"}],
     "roads":  {"<小さい id>-<大きい id>": [[x, y], ...]},     道の途中の曲がり。無ければまっすぐ引く
     "dark":   暗い絵か（道の線を明るくする）,
     "line":   ["#rrggbb", "#rrggbb"]  道の線とその縁の色。無ければ `dark` で決まる}

道のつながりはファイルに書かず、ゲームの `Area.connections` から引く。
"""
import collections
import json
import os
import re

from instantale_modloader import i18n

t = i18n.translator(__file__)

OWN_IMAGES = ("map.png", "map.jpg", "map.jpeg", "map.webp")
OWN, MADE, MADE_IMAGE, VIEW = "map.json", "made.json", "made.png", "view.json"
#: 自動で作る地図のデザイン。
PICTURE = "picture"
DESIGNS = {PICTURE: i18n.mark("絵地図"), "simple": i18n.mark("シンプル"), "holo": i18n.mark("ホログラム"), "etch": i18n.mark("銅版画風"), "star": i18n.mark("星図")}

SIZE_NAMES = {"village": i18n.mark("村"), "town": i18n.mark("街"), "city": i18n.mark("都市")}
#: 位置を決めていない街の、絵の大きさの初めの値。
SIZE_BOX = {"village": (0.10, 0.08), "town": (0.13, 0.09), "city": (0.18, 0.15)}
NO_GROUP = (0.6, 0.6, 0.6, 1)
#: 窓口 `factions` の勢力に、並び順に付ける色。
GROUP_COLORS = ("#d6b454", "#6292d6", "#ce7a46", "#6fb37a", "#b07cc6", "#d06a78", "#58b5b8", "#a3b04e", "#8f86e0", "#b98a6a")
#: どの勢力にも属さない街の呼び名。
NEUTRAL = i18n.mark("中立")


# ---------------------------------------------------------------- ファイル
def folder(world, root):
    """その世界のフォルダ。フォルダ名にできない世界名なら None。"""
    if not isinstance(world, str) or not world.strip() or world in (".", "..", "_") \
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', world):
        return None
    return os.path.join(root, world)


def _first(world, root, names):
    base = folder(world, root)
    for name in names if base else ():
        path = os.path.join(base, name)
        if os.path.isfile(path):
            return path
    return None


def own_image(world, root):
    """自分で用意した絵のパス。無ければ None。"""
    return _first(world, root, OWN_IMAGES)


def made_names(design):
    """そのデザインの `(絵, データ)` のファイル名。"""
    return (MADE_IMAGE, MADE) if design == PICTURE else ("made_{}.png".format(design), "made_{}.json".format(design))


def made_image(world, root, design=PICTURE):
    """自動で作った絵のパス。無ければ None。"""
    return _first(world, root, made_names(design)[:1])


def _unit(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def clean(data):
    """読んだ辞書のうち、形の合うものだけを残す（手で書き換えるファイルなので）。"""
    data = data if isinstance(data, dict) else {}
    out = {"towns": {}, "groups": [], "roads": {}, "dark": data.get("dark") is True}
    towns, groups, roads = data.get("towns"), data.get("groups"), data.get("roads")
    for key, town in (towns.items() if isinstance(towns, dict) else ()):
        if isinstance(town, dict) and _unit(town.get("x")) and _unit(town.get("y")):
            kept = {"x": town["x"], "y": town["y"]}
            kept.update({k: town[k] for k in ("w", "h") if _unit(town.get(k)) and town[k] > 0})
            if isinstance(town.get("group"), str):
                kept["group"] = town["group"]
            out["towns"][str(key)] = kept
    for group in groups if isinstance(groups, list) else ():
        if isinstance(group, dict) and isinstance(group.get("name"), str) and rgba(group.get("color")):
            out["groups"].append({"name": group["name"], "color": group["color"]})
    for key, points in (roads.items() if isinstance(roads, dict) else ()):
        if isinstance(points, list) and all(isinstance(p, list) and len(p) == 2 and _unit(p[0]) and _unit(p[1])
                                            for p in points):
            out["roads"][str(key)] = points
    line = data.get("line")
    if isinstance(line, list) and len(line) == 2 and all(rgba(color) for color in line):
        out["line"] = line
    return out


def read(world, root, name):
    """ファイルの中身そのまま。無ければ None。壊れていれば例外（呼び側がログに書く。上書きで消さないため空にしない）。"""
    path = _first(world, root, (name,))
    if path is None:
        return None
    with open(path, encoding="utf-8-sig") as fh:
        return json.load(fh)


def load(world, root, name):
    """位置のデータ。ファイルが無ければ空。"""
    return clean(read(world, root, name))


def replace(files):
    """`[(パス, 書く関数)]` をまとめて置き換える。

    `書く関数(仮のパス)` に全部書かせてから置き換えるので、書く途中で止まれば、どのファイルも元のまま残る。"""
    for path, write in files:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write(path + ".tmp")
    for path, _write in files:
        os.replace(path + ".tmp", path)


def _writer(data):
    def write(temp):
        with open(temp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    return write


def save(world, root, name, data):
    """位置のデータを書く。"""
    replace([(os.path.join(folder(world, root), name), _writer(data))])


def save_made(world, root, image, data, design=PICTURE):
    """自動で作った絵と位置を一緒に書く（新しい絵に、前の位置が残らないように）。"""
    base, (picture, places) = folder(world, root), made_names(design)
    replace([(os.path.join(base, picture), lambda temp: image.save(temp, "PNG")), (os.path.join(base, places), _writer(data))])


def merged(raw, data):
    """ファイルの中身 `raw` のうち、街の位置だけを `data` の物に替えた辞書。

    `clean` が外した項目（書き間違えた色や道など）も、手で書いた物なので残す。"""
    raw = raw if isinstance(raw, dict) else {}
    rows = raw.get("towns") if isinstance(raw.get("towns"), dict) else {}
    towns = dict(rows)
    for key, place in data["towns"].items():
        towns[key] = dict(rows[key] if isinstance(rows.get(key), dict) else {}, **place)
    return dict(dict(data, **raw), towns=towns)


# ---------------------------------------------------------------- 計算
def rgba(text):
    """`#rrggbb` を 0〜1 の色に。形が違えば None。"""
    if not isinstance(text, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        return None
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (1, 3, 5)) + (1,)


def _order(key):
    return (0, int(key), "") if key.isdigit() else (1, 0, key)


def road_key(a, b):
    return "{}-{}".format(*sorted((str(a), str(b)), key=_order))


def edges(towns):
    """`{id: {"links": [...]}}` から、道の鍵の並び。片側にだけ書かれたつながりも1本に数える。"""
    found = {road_key(key, other) for key, town in towns.items() for other in town["links"]
             if other in towns and other != key}
    return sorted(found, key=lambda k: [_order(part) for part in k.split("-")])


def route(towns, start, goal):
    """`start` から `goal` までの、通る街が最も少ない道筋（両端を含む）。つながっていなければ空。"""
    if start not in towns or goal not in towns:
        return []
    near = collections.defaultdict(list)
    for key in edges(towns):
        a, b = key.split("-")
        near[a].append(b)
        near[b].append(a)
    came, queue = {start: None}, collections.deque([start])
    while queue:
        here = queue.popleft()
        if here == goal:
            path = []
            while here is not None:
                path.append(here)
                here = came[here]
            return path[::-1]
        for other in near[here]:
            if other not in came:
                came[other] = here
                queue.append(other)
    return []


def curve(points, steps=24):
    """点をすべて通るなめらかな線（Catmull-Rom）。"""
    points = [tuple(p) for p in points]
    if len(points) < 3:
        return points
    ends = [points[0]] + points + [points[-1]]
    out = [points[0]]
    for i in range(1, len(ends) - 2):
        p0, p1, p2, p3 = ends[i - 1:i + 3]
        for step in range(1, steps + 1):
            t = step / float(steps)
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                    + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def resample(points, gap):
    """線の上を `gap` ごとに区切った点。"""
    if len(points) < 2 or gap <= 0:
        return list(points)
    out, left = [points[0]], gap
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        done = 0.0
        while length - done >= left:
            done += left
            left = gap
            out.append((x0 + (x1 - x0) * done / length, y0 + (y1 - y0) * done / length))
        left -= length - done
    return out


def outside(points, ellipses):
    """どの楕円 `(中心x, 中心y, 半径x, 半径y)` にも入らない点だけ（街の絵の上に道を引かないため）。"""
    return [(x, y) for x, y in points
            if all(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1 for cx, cy, rx, ry in ellipses)]


def town_box(place, size):
    """街の絵の大きさ `(w, h)`。決めていなければ街の大きさごとの初めの値。"""
    w, h = SIZE_BOX.get(size, SIZE_BOX["town"])
    return place.get("w", w), place.get("h", h)


def moved(place, x, y):
    """位置だけを動かした写し（絵の外へは出さない）。"""
    return dict(place, x=round(min(1.0, max(0.0, x)), 4), y=round(min(1.0, max(0.0, y)), 4))


# ---------------------------------------------------------------- 画面に渡す内容
def sides(data, towns, factions=None):
    """街に勢力の名前・色・主人公への態度を付け、画面の上に並べる `[(勢力の名前, 色)]` を返す。

    `factions` はローダの窓口 `factions` の答え。`map.json` に勢力を書いてあれば、名前と色はそちらを使い、態度は同じ名前の勢力だけに付ける。"""
    rows = {row["id"]: row for row in (factions or {}).get("factions") or ()}
    owner = {key: rows[side] for key, side in ((factions or {}).get("towns") or {}).items() if side in rows and key in towns}
    if data["groups"]:
        groups = [(g["name"], rgba(g["color"])) for g in data["groups"]]
        names, colors = {key: place.get("group") or "" for key, place in data["towns"].items()}, dict(groups)
        attitude = {row["name"]: row for row in rows.values()}
        for key, town in towns.items():
            name = names.get(key, "")
            town.update(group=name, color=colors.get(name, NO_GROUP), attitude=attitude.get(name))
        return groups
    held = [row for row in rows.values() if any(own is row for own in owner.values())]
    colors = {row["id"]: rgba(GROUP_COLORS[i % len(GROUP_COLORS)]) for i, row in enumerate(held)}
    for key, town in towns.items():
        row = owner.get(key)
        town.update(group=row["name"] if row else t(NEUTRAL) if held else "", color=colors[row["id"]] if row else NO_GROUP, attitude=row)
    groups = [(row["name"], colors[row["id"]]) for row in held]
    return groups + [(t(NEUTRAL), NO_GROUP)] if held and len(owner) < len(towns) else groups


def build(world, image, data, towns, here, place_name="", own=False, factions=None):
    """画面に渡す内容。`towns` は `{id: {"name", "size", "overview", "links", "band"}}`、`here` は現在地の街の id か None。

    `image` は絵のパス（まだ無ければ None）、`own` は自分で用意した絵か、`factions` は `sides` と同じ。"""
    groups = sides(data, towns, factions)
    for town in towns.values():
        town["kind"] = t(SIZE_NAMES[town["size"]]) if town.get("size") in SIZE_NAMES else ""
    return {"world": world, "image": image, "data": data, "towns": towns, "own": own, "here": here if here in towns else None,
            "place": place_name, "groups": groups,
            "unplaced": sorted((k for k in towns if k not in data["towns"]), key=_order)}
