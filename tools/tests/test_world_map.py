# -*- coding: utf-8 -*-
"""357_world_map をゲーム抜きで通す。

    python tools/tests/test_world_map.py

  道と読み書き … つながり・道筋・曲線。手で書き換えられた位置のデータから、形の合うものだけを読む
  ゲームから   … 街の一覧・適正Lv・現在地
  並べ方       … 街が重ならない。名札と印が道をよける。離れた島も1街だけの世界も通る
  選び方       … 一覧に無い答え・抜けた街・重なった絵を直す。AI が使えなくても全部の街が決まる
  描画         … 部品の箱が絵の中にある。1枚描いて、保存した位置で読み直せる（Pillow と numpy があるとき）
  デザイン     … 替えても街は動かず、AI も呼ばない。描いてあれば描き直さない。作り直した後は、前の絵を出さない
  配線         … 絵が無ければ1度だけ作り始める。自分の絵があれば、AI も描画も呼ばない
"""
import collections
import importlib
import json
import os
import shutil
import sys
import threading
import time
import types

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
RUNTIME_DIR = os.path.join(ROOT, "runtime")
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "357_world_map")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import hudicons  # noqa: E402

package = types.ModuleType("world_map_parts")
package.__path__ = [MOD_DIR]
sys.modules[package.__name__] = package
atlas, catalog, choose, layout, window, entry = [
    importlib.import_module("world_map_parts." + name) for name in ("atlas", "catalog", "choose", "layout", "window", "world_map")]

OUT = os.path.join(ROOT, "out", "test", "world_map")
failures = []


def check(name, cond, detail=""):
    print("  {}  {}{}".format("ok  " if cond else "FAIL", name, " ({!r})".format(detail) if not cond else ""))
    if not cond:
        failures.append(name)


def towns(**links):
    return {k[1:]: {"name": k, "links": [str(v) for v in to], "size": "town"} for k, to in links.items()}


# ---- 道
graph = towns(_0=[1, 10], _1=[0, 2], _2=[1], _10=[], _3=[99])
check("片側だけのつながりも1本、無い相手は数えない", atlas.edges(graph) == ["0-1", "0-10", "1-2"], atlas.edges(graph))
check("道の鍵は数の順", atlas.road_key("10", "2") == "2-10")
check("最短の道筋", atlas.route(graph, "10", "2") == ["10", "0", "1", "2"])
check("つながらない街は空", atlas.route(graph, "0", "3") == [] and atlas.route(graph, "0", "77") == [])
line = atlas.curve([(0, 0), (0.5, 1), (1, 0)])
check("曲線は点をすべて通る", all(any(abs(x - a) + abs(y - b) < 1e-9 for x, y in line) for a, b in ((0, 0), (0.5, 1), (1, 0))))
dots = atlas.resample([(0, 0), (4, 0), (4, 5)], 2)
check("等間隔に区切る（折れ目をまたぐ）", dots == [(0, 0), (2, 0), (4, 0), (4, 2), (4, 4)], dots)
check("街の絵の中の点を外す", atlas.outside([(0, 0), (3, 0)], [(0, 0, 2, 1)]) == [(3, 0)])

# ---- 読み書き
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, "甲"))
check("絵が無ければ None", atlas.own_image("甲", OUT) is None and atlas.made_image("甲", OUT) is None)
check("フォルダ名にできない世界名", all(atlas.folder(n, OUT) is None for n in ("..", "a/b", "a\\b", "", None, "_")))
check("ファイルが無ければ空", atlas.load("甲", OUT, atlas.OWN) == {"towns": {}, "groups": [], "roads": {}, "dark": False})
raw = {"towns": {"0": {"x": 0.5, "y": 0.5, "w": 0.1, "h": 0, "group": "乙"}, "1": {"x": 2, "y": 0}, "2": None},
       "groups": [{"name": "乙", "color": "#ff0000"}, {"name": "丙", "color": "red"}],
       "roads": {"0-1": [[0.1, 0.2]], "0-2": [[1]]}}
atlas.save("甲", OUT, atlas.OWN, atlas.clean(raw))
back = atlas.load("甲", OUT, atlas.OWN)
check("形の合うものだけ残り、往復で変わらない", back == {
    "towns": {"0": {"x": 0.5, "y": 0.5, "w": 0.1, "group": "乙"}},
    "groups": [{"name": "乙", "color": "#ff0000"}], "roads": {"0-1": [[0.1, 0.2]]}, "dark": False}, back)
colored = {"line": ["#ffb042", "#2c1602"]}
check("道の色は、2つとも色として読めるときだけ使う", atlas.clean(colored).get("line") == colored["line"]
      and not any("line" in atlas.clean({"line": value}) for value in (None, ["#ffb042"], ["#ffb042", "red"], "#ffb042", [1, 2])))
mistaken = dict(raw, memo="手書き", groups=[{"name": "乙", "color": "#f00"}])
kept = atlas.merged(mistaken, dict(atlas.clean(mistaken), towns={"0": {"x": 0.2, "y": 0.3}}))
check("位置を保存しても、手で書いた項目は残る", kept["groups"] == mistaken["groups"] and kept["roads"] == raw["roads"] and kept["memo"] == "手書き"
      and kept["towns"]["0"] == dict(raw["towns"]["0"], x=0.2, y=0.3) and kept["towns"]["1"] == raw["towns"]["1"], kept)
check("map.json がまだ無ければ、そのまま書く", atlas.merged(None, back) == back)


class Canvas(object):
    def __init__(self, body):
        self.body = body

    def save(self, path, _kind):
        with open(path, "wb") as fh_:
            fh_.write(self.body)


atlas.save_made("甲", OUT, Canvas(b"1"), {"take": 1})
try:
    atlas.save_made("甲", OUT, Canvas(b"2"), {"take": {2}})       # JSON にできない値で、2つ目の書き込みを失敗させる
except TypeError:
    pass
with open(atlas.made_image("甲", OUT), "rb") as fh:
    check("絵と位置は、片方だけ新しくならない", fh.read() == b"1" and atlas.read("甲", OUT, atlas.MADE) == {"take": 1})
check("絵の外へは動かせない", atlas.moved({"x": 0, "y": 0, "w": 0.1}, -1, 1.5) == {"x": 0.0, "y": 1.0, "w": 0.1})
model = atlas.build("甲", "x.png", back, towns(_0=[1], _1=[0]), "14", "洞窟")
check("位置の無い街と、街でない現在地", model["unplaced"] == ["1"] and model["here"] is None)
check("勢力の色", model["towns"]["0"]["color"] == (1.0, 0.0, 0.0, 1) and model["towns"]["1"]["color"] == atlas.NO_GROUP)
told = {"factions": [{"id": "f0", "name": "街の無い組", "label": "中立", "color": None}, {"id": "f1", "name": "乙", "label": "友好", "color": (0, 1, 0, 1)},
                     {"id": "f2", "name": "丁", "label": "敵対", "color": (1, 0, 0, 1)}], "towns": {"0": "f1", "1": "f2", "77": "f0"}, "by": "x"}
three = towns(_0=[1], _1=[0], _2=[])
model = atlas.build("甲", "x.png", atlas.clean(None), three, "0", factions=told)
check("窓口の勢力: 街を持つ勢力に色を付け、属さない街は中立", [name for name, _c in model["groups"]] == ["乙", "丁", atlas.NEUTRAL]
      and [three[k]["group"] for k in "012"] == ["乙", "丁", atlas.NEUTRAL] and len({three[k]["color"] for k in "012"}) == 3
      and [(three[k]["attitude"] or {}).get("label") for k in "012"] == ["友好", "敵対", None] and model["data"]["groups"] == [], model)
two = towns(_0=[1], _1=[0])
check("全部の街に勢力があれば、中立を並べない", [name for name, _c in atlas.build("甲", "x.png", atlas.clean(None), two, "0", factions=told)["groups"]] == ["乙", "丁"])
model = atlas.build("甲", "x.png", back, two, "0", factions=told)
check("手で書いた勢力を優先し、同じ名前の勢力の態度だけを足す", model["groups"] == [("乙", (1.0, 0.0, 0.0, 1))]
      and (two["0"]["group"], two["0"]["attitude"]["label"]) == ("乙", "友好") and (two["1"]["group"], two["1"]["attitude"]) == ("", None), model)
for none in (None, {"factions": [], "towns": {}, "by": "x"}, {"factions": told["factions"], "towns": {}, "by": "x"}):
    model = atlas.build("甲", "x.png", atlas.clean(None), two, "0", factions=none)
    check("勢力が無ければ、何も出さない", model["groups"] == [] and all(t["group"] == "" and t["attitude"] is None and t["color"] == atlas.NO_GROUP for t in two.values()))


# ---- ゲームのデータから
def area(key, name, links=()):
    return types.SimpleNamespace(id=key, name=name, connections=list(links))


live = {"0": area("0", "町", ["1"]), "1": area("1", "村", ["0"]), "9": area("9", "洞窟")}
quest = {"quest_area_id": "9", "neighboring_settlement_id": "1", "difficulty": 4}
app = types.SimpleNamespace(
    world=types.SimpleNamespace(areas=live, quests={"5": quest}), player=types.SimpleNamespace(current_area=live["0"]),
    world_dict={"world_data": {"name": "甲", "overview": "騎士と王国の世界"}},
    save_data_dict={"areas": {"0": {"size": "town", "descriptions": {"overview": "説明"}}, "1": {"size": "village"},
                              "9": {"size": "dungeon"}}})
functions = sys.modules["scripts.functions"] = types.ModuleType("scripts.functions")
functions.get_quest_difficulties = lambda a, _w: {"0": [3, 1, 7], "1": [4]}.get(a.id, [])
found = entry.towns_of(app)
check("依頼先は街に数えない", sorted(found) == ["0", "1"])
check("適正Lv は難易度 + 1", (found["0"]["band"], found["1"]["band"]) == ("2〜8", "5"))
check("現在地", entry.where(app, found) == ("0", "町"))
app.player.current_area = live["9"]
check("依頼先に居る間は依頼を出した街", entry.where(app, found) == ("1", "洞窟（村の近く）"), entry.where(app, found))


# ---- 並べ方
def chain(count, extra=()):
    links = {str(i): {str(i - 1), str(i + 1)} & {str(n) for n in range(count)} for i in range(count)}
    for a, b in extra:
        links[a].add(b)
    return {k: {"name": "街" + k, "links": sorted(v), "size": ("city", "town", "village")[int(k) % 3], "overview": ""}
            for k, v in links.items()}


nine = {str(k): {"name": "街{}".format(k), "links": [str(v) for v in to], "size": size, "overview": words}
        for k, to, size, words in ((0, (1, 4, 7), "city", "王国の城"), (1, (0, 2), "town", "海辺の港町"), (2, (1, 3), "village", ""),
                                   (3, (2,), "city", "大聖堂"), (4, (0, 5), "town", "鉱山の町"), (5, (4, 6), "village", "湖のほとり"),
                                   (6, (5,), "city", ""), (7, (0, 8), "town", ""), (8, (7,), "village", "沼の村"))}
pos = layout.arrange(nine, 7)
near = min(((pos[a][0] - pos[b][0]) ** 2 + (pos[a][1] - pos[b][1]) ** 2) ** 0.5 for a in pos for b in pos if a != b)
check("9街が重ならず、地図の中に収まる", near > 190 and all(0 < x < layout.W and 0 < y < layout.H for x, y in pos.values()), near)
check("同じ種なら同じ並び", pos == layout.arrange(nine, 7))
lonely = dict(chain(3), **{"9": {"name": "島", "links": [], "size": "town", "overview": ""}})
check("離れた島・1街だけ・街の無い世界", len(layout.arrange(lonely, 1)) == 4 and len(layout.arrange(chain(1), 1)) == 1
      and layout.arrange({}, 1) == {})
spots, pin = layout.tag_spots({"0": (500, 500, 100, 80, 160)}, [(500, y) for y in range(585, 800, 3)] + [(500, y) for y in range(200, 420, 3)],
                              "0", (1000, 1000), 30, (11, 33))
box = (spots["0"][0] - 80, spots["0"][1], spots["0"][0] + 80, spots["0"][1] + 30)
check("名札と現在地の印は、真下と真上の道をよける", not box[0] < 500 < box[2] and abs(pin[0] - 500) > 11, (spots, pin))
spots, pin = layout.tag_spots({"1": (500, 380, 100, 20, 160), "0": (500, 500, 100, 80, 160)}, [], "0", (1000, 1000), 30, (11, 33))
check("現在地の印は、真上の街の名札をよける", abs(pin[0] - spots["1"][0]) > 80 or pin[1] - 33 >= spots["1"][1] + 30 or pin[1] <= spots["1"][1], (spots, pin))
check("現在地が地図に無ければ印は無い", layout.tag_spots({}, [], None, (10, 10), 3, (1, 3)) == ({}, None))
full = chain(16, [("0", str(i)) for i in range(2, 16)] + [("3", "9"), ("5", "14")])
check("街も道も多い世界で、街が端の同じ点に重なっても止まらない", all(len(layout.arrange(full, seed)) == 16 for seed in range(4)))
start = layout.positions(nine, "甲")
check("自分の絵に重ねる初めの位置", set(start["towns"]) == set(nine) and atlas.clean(start) == start)
# 地図を作った後に開いた道。1 は 0 と 2 の間にある
row3 = {str(k): {"name": "街{}".format(k), "links": [], "size": "city", "overview": ""} for k in range(4)}
row3["0"]["links"], row3["3"]["links"] = ["2", "3"], ["0", "9"]
at = {"0": {"x": .2, "y": .5}, "1": {"x": .5, "y": .5}, "2": {"x": .8, "y": .5}, "3": {"x": .2, "y": .15}}
late = layout.late_bends(row3, at, {}, "甲:1")
check("保存した曲がりの無い道だけを、同じ種なら同じ形に曲げる", set(late) == {"0-2", "0-3"} and late == layout.late_bends(row3, at, {}, "甲:1")
      and set(layout.late_bends(row3, at, {"0-2": [[.5, .3]]}, "甲:1")) == {"0-3"} and layout.late_bends(row3, at, {"0-2": [], "0-3": []}, "甲:1") == {}, late)
check("自分で用意した絵では、ほかの街の絵に掛かる道だけを曲げる", set(layout.late_bends(row3, at, {}, "甲", True)) == {"0-2"}
      and abs(late["0-2"][0][1] - .5) > .05, late)
check("位置を決めていない街への道は曲げない", layout.late_bends(row3, {"0": at["0"]}, {}, "甲:1") == {})

# ---- 選び方
codes = set(catalog.TOWN_PARTS) | set(catalog.FILL_PARTS)
check("部品の記号は重ならない", len(codes) == sum(len(v[2]) for v in list(catalog.TOWNS.values()) + list(catalog.FILLS.values())), len(codes))
check("地面・時代の表は一覧の物だけを指す", set(catalog.MASS) == set(catalog.GROUNDS) and set(catalog.MASS.values()) <= set(catalog.FILL_PARTS)
      and set(catalog.GENRES) == set(catalog.GENRE_WORDS)
      and all(p in catalog.PAPERS and g in catalog.GROUNDS and set(a) <= set(catalog.FILL_PARTS) for p, a, g in catalog.GENRES.values()))
check("どの街の絵にも傾向があり、傾向は一覧の部品だけを指す", all(len(catalog.TOWN_THEMES[s].split()) == len(v[2]) for s, v in catalog.TOWNS.items())
      and {p["theme"] for p in catalog.TOWN_PARTS.values()} == set(catalog.THEMES)
      and all(set(v) <= set(catalog.FILL_PARTS) for v in catalog.THEMES.values()) and set(catalog.CLASHES) <= set(catalog.THEMES))
with open(os.path.join(MOD_DIR, "parts", "boxes.json"), encoding="utf-8") as fh:
    boxes = json.load(fh)
check("どの部品にも箱がある", set(boxes) == set(catalog.TOWNS) | set(catalog.FILLS) | set(catalog.ALTERNATES.values())
      and all(len(boxes[s]) == len(v[2]) for s, v in list(catalog.TOWNS.items()) + list(catalog.FILLS.items())) and all(os.path.isfile(os.path.join(MOD_DIR, "parts", s + ".png")) for s in boxes))


def sound(choice, towns_):
    return choice["paper"] in catalog.PAPERS and set(choice["places"]) == set(towns_) and all(
        p["picture"] in catalog.TOWN_PARTS and p["ground"] in catalog.GROUNDS and p["water"] in catalog.WATERS
        and p["around"] and set(p["around"]) <= set(catalog.FILL_PARTS) for p in choice["places"].values())


plain = choose.by_words("騎士と王国の世界", nine)
check("言葉だけで全部の街が決まる", sound(plain, nine) and len({p["picture"] for p in plain["places"].values()}) == 9, plain)
check("港町には港の絵と海", (plain["places"]["1"]["picture"], plain["places"]["1"]["water"]) == ("ME06", "海"), plain["places"]["1"])
check("世界の時代を語で見分ける", [choose.genre_of(t) for t in ("宇宙船と惑星", "侍と城下", "何でもない", "砂漠の隊商", "仙人と武侠")] == ["space", "wa", "medieval", "desert", "asia"])
check("時代の名前は、地面や夜景の表と食い違わない", {p["genre"] for p in catalog.TOWN_PARTS.values()} == {v[1] for v in catalog.TOWNS.values()}
      and set(catalog.UNPAVED) | set(catalog.RECENT) | {"近世"} == {v[1] for v in catalog.TOWNS.values()} and not set(catalog.UNPAVED) & set(catalog.RECENT))
check("街が絵より多くても決まる", sound(choose.by_words("", chain(30)), chain(30)))
for broken in (None, {}, {"places": None}, {"places": ["x", {"town": "無い街"}, {"town": None, "picture": 3, "around": "NA01"}], "paper": 1},
               {"paper": ["白い紙"], "places": [{"town": "街0", "ground": ["草地"], "water": {"a": 1}, "around": [["NA01"], None]}]}):
    done, taken = choose.settle(broken, "", nine)
    check("壊れた答え {!r} でも決まる".format(broken), sound(done, nine) and taken == 0)
future, _taken = choose.settle({"paper": "明るい羊皮紙", "places": [{"town": "街" + str(i), "picture": "SK0{}".format(i + 1)} for i in range(8)]}, "", nine)
check("近未来の街が過半なら、紙は夜の街。宇宙なら暗い土", future["paper"] == catalog.CITY_NIGHT
      and choose.settle({"places": [{"town": "街" + str(i), "picture": "SC0{}".format(i + 1)} for i in range(8)]}, "", nine)[0]["paper"] == "暗い土" and future["places"]["7"]["picture"] == "SK08", future["paper"])
check("言葉だけでも、近未来は摩天楼・宇宙は華やかな街を選ぶ", all(any(p["picture"].startswith(code) for p in choose.by_words(words, nine)["places"].values())
      for code, words in (("SK", "サイバー企業とネオン"), ("SC", "宇宙船と惑星"))))
check("夜の街の紙は、AI に見せる一覧に載せない", catalog.CITY_NIGHT in catalog.PAPERS and catalog.CITY_NIGHT not in choose.messages("甲", "", nine)[0]["content"])
mega = {str(i): {"name": name, "links": [], "size": "town", "overview": words} for i, (name, words) in enumerate((
    ("コア", "金融の中心"), ("ゲート", "夜の店が並ぶ"), ("ヒル", "ゴシック建築の丘"), ("里", "山あい"), ("ベイ", ""), ("ドック", ""), ("ノード", "")))}
mega_rows = [("NO01", "市街"), ("NE02", "市街"), ("DA05", "市街"), ("WA08", "枯れ草"), ("SK01", "砂地"), ("FU03", "荒れ地"), ("FU09", "荒れ地")]
mega_done, mega_taken = choose.settle({"places": [{"town": mega[str(i)]["name"], "picture": code, "ground": ground} for i, (code, ground) in enumerate(mega_rows)]}, "", mega)
got = [mega_done["places"][str(i)]["picture"] for i in range(7)]
check("近未来の市街に選ばれた昔の絵は、近未来の絵に直す", catalog.TOWN_PARTS[got[0]]["genre"] == "近未来", got)
check("説明に昔の建物がある街と、市街でない街の、昔の絵は残す", (got[2], got[3]) == ("DA05", "WA08"), got)
check("街の絵の代わりにネオンの建物を書かれた街は、ネオンの街の絵にする", catalog.TOWN_PARTS[got[1]]["theme"] == "neon" and mega_taken == 6, (got, mega_taken))
check("ネオンの大都市は市街に建て、ほかの街の地面は変えない", [mega_done["places"][str(i)]["ground"] for i in (4, 5, 6)] == ["市街", "荒れ地", "荒れ地"])
done, taken = choose.settle({"paper": "白い紙", "places": [
    {"town": "街0", "picture": "ME01 城", "ground": "市街", "water": "湖", "around": ["na06", "ZZ99", "NA06", "MR01"]},
    {"town": "街3（都市）", "picture": "ME01", "ground": "無い地面", "water": "川", "around": []},
    {"town": "街4", "picture": "FU01", "ground": "市街", "water": "なし", "around": ["NA0%d" % i for i in range(1, 9)]}]}, "", nine)
place = done["places"]
check("記号の後ろの文・小文字を読み、無い記号を捨てる", place["0"]["picture"] == "ME01" and place["0"]["around"] == ["NA06", "MR01"], place["0"])
check("重なった街の絵は、同じ時代の別の絵にする", place["3"]["picture"] != "ME01" and place["3"]["picture"].startswith("ME"), place["3"])
check("中世の街に車の道路を敷かない。近未来には敷く", (place["0"]["ground"], place["4"]["ground"]) == ("石畳", "市街"))
check("周りの部品は5つまで", len(place["4"]["around"]) == 5 and taken == 3 and sound(done, nine))
codes_only = [{"town": "ME{:02d}".format(12 - i), "picture": "ME{:02d}".format(12 - i)} for i in range(9)]
done, taken = choose.settle({"places": codes_only}, "", nine)
rows = [{"town": "街{}".format(i), "picture": code, "around": ["MR01", "HO01", "HO05", "HO09", "NA06"]} for i, code in enumerate(("WA01", "AS01", "DE01", "ME01", "MO01", "DE05"))]
homes = [" ".join(p["around"]) for _k, p in sorted(choose.settle({"places": rows}, "", nine)[0]["places"].items())][:6]
check("よその土地の家並みを、街の周りに置かない", homes == ["HO09 NA06", "HO05 NA06", "HO01 NA06", "MR01 HO01 NA06", "MR01 HO05 HO09 NA06", "MR01 HO01 NA06"], homes)
check("土地の決まった部品の表は、一覧の物だけを指す", set(catalog.HOMES) <= set(catalog.FILL_PARTS)
      and {g for v in catalog.HOMES.values() for g in v} <= {p["genre"] for p in catalog.TOWN_PARTS.values()})
check("街の名前の代わりに絵の記号を書かれても、数が合えば並び順で使う", taken == 9 and done["places"]["0"]["picture"] == "ME12", taken)
check("名前が合わず数も違えば使わない", choose.settle({"places": codes_only[:8]}, "", nine)[1] == 0)
many = {str(i): {"name": "街{}".format(i), "links": [], "size": "town", "overview": ""} for i in range(12)}
done, taken = choose.settle({"places": [{"town": "街10", "picture": "ME05"}, {"town": "街10", "picture": "ME06"}]}, "", many)
check("名前の一部が同じ街を取り違えない", taken == 1 and done["places"]["10"]["picture"] == "ME05", done["places"]["10"])
long_names = {str(i): {"name": name, "links": [], "size": "town", "overview": ""} for i, name in enumerate(("北の街アルタ", "南の街ベルタ", "西の街ガンマ"))}
short_done, short_taken = choose.settle({"places": [{"town": "ベルタ", "picture": "ME05"}, {"town": "の街", "picture": "ME06"}]}, "", long_names)
check("縮めた名前でも、1つの街に決まれば使う", short_taken == 1 and short_done["places"]["1"]["picture"] == "ME05", (short_taken, short_done["places"]))
dream = {str(i): {"name": name, "links": [], "size": size, "overview": words} for i, (name, size, words) in enumerate((
    ("お菓子の村", "village", "お菓子でできた村"), ("まどろみのティー・タウン", "town", "お茶会の街"), ("エメラルドの塔町", "city", "緑の光の都市"),
    ("きのこ傘の村", "village", ""), ("アビス・シティータワー", "town", ""), ("丘の町", "town", "")))}
dream_said = {"places": [{"town": dream[str(i)]["name"], "picture": code, "around": ["NE03", "NA06"]} for i, code in enumerate(("FA05", "FA05", "FU02", "FA09", "FA04", "FA04"))]}
done_dream, dream_taken = choose.settle(dream_said, "童話の世界", dream)
got = [done_dream["places"][str(i)]["picture"] for i in range(6)]
check("街の名前にある物は、AI が外しても合う絵に直す", got[:4] == ["FA01", "FA05", "FA03", "MA09"] and got[4] == "FA04" and got[5] not in got[:5] and dream_taken == 6, got)
check("直した街はログに出せる", choose.changed(dream_said, done_dream, dream)[:2] == ["お菓子の村 FA05>FA01", "エメラルドの塔町 FU02>FA03"], choose.changed(dream_said, done_dream, dream))
check("童話の街の周りに、ネオンのビルを置かない", all("NE03" not in p["around"] and p["around"] for p in done_dream["places"].values()))
check("AI が使えなくても、名前にある物に合う絵を選ぶ", [choose.by_words("お菓子とおもちゃの童話", dream)["places"][str(i)]["picture"] for i in range(4)] == got[:4])
neon = {str(i): {"name": name, "links": [], "size": "town", "overview": ""} for i, name in enumerate(("エメラルド区", "二番街", "三番街"))}
check("近未来の世界に、名前だけで童話の絵を混ぜない", choose.settle({"places": [{"town": t["name"], "picture": "SK0{}".format(int(k) + 1)} for k, t in neon.items()]}, "", neon)[0]["places"]["0"]["picture"] == "SK01")
clash = {"0": {"name": "丘の街", "links": [], "size": "city", "overview": "丘の上"}, "1": {"name": "大聖堂の都", "links": [], "size": "city", "overview": ""},
         "2": {"name": "鍛冶の都市", "links": [], "size": "city", "overview": "工房の煙突が並ぶ"}, "3": {"name": "川の街", "links": [], "size": "city", "overview": ""}}
got = [p["picture"] for _k, p in sorted(choose.settle({"places": [{"town": t["name"], "picture": {"0": "ME02", "1": "ME02"}.get(k, "ME03")} for k, t in clash.items()]}, "", clash)[0]["places"].items())]
check("重なった絵は、並び順でなく、名前と説明に合う街が使う", got[1:3] == ["ME02", "ME03"] and len(set(got)) == 4, got)
check("アポストロフィの字形が違っても照合する", choose.settle({"places": [{"town": "Mire's End", "picture": "DA09"}]}, "", {
    "0": {"name": "Mire\u2019s End", "links": [], "size": "village", "overview": ""}, "1": {"name": "Crow", "links": [], "size": "town", "overview": ""}})[0]["places"]["0"]["picture"] == "DA09")
own_words = {str(i): {"name": name, "links": [], "size": size, "overview": ""} for i, (name, size) in enumerate((
    ("白壁の街アルセ", "town"), ("炭焼きの村ドロタ", "village"), ("トランプの王国", "city"), ("測量の街リンゼ", "town")))}
got = choose.by_words("騎士と王国の世界", own_words)["places"]
check("後から足した絵も、名前で選ぶ", [got[k]["picture"] for k in sorted(got)] == ["MD05", "MD10", "MD04", "BL08"], got)
glass = {"0": dict(own_words["0"], name="硝子町"), "1": dict(own_words["1"], name="二番街"), "2": dict(own_words["2"], name="三番街")}
check("近未来の世界の硝子の町", choose.settle({"places": [{"town": t["name"], "picture": "SK0{}".format(int(k) + 1)} for k, t in glass.items()]}, "", glass)[0]["places"]["0"]["picture"] == "BL09")
check("部品ごとの規模と時代の表は、シートの数と一覧に合う", all(len(v.split()) == len(catalog.TOWNS[s][2]) and set(v.split()) <= set(atlas.SIZE_NAMES) for s, v in catalog.SIZES.items())
      and set(catalog.OTHER_GENRE) | set(catalog.ALSO_GENRE) <= set(catalog.TOWN_PARTS)
      and set(catalog.OTHER_GENRE.values()) | set(catalog.ALSO_GENRE.values()) <= {v[1] for v in catalog.TOWNS.values()})
check("名前の語の表は、一覧の絵だけを指す", all(set(codes.split()) <= set(catalog.TOWN_PARTS) for _words, codes in catalog.NAME_WORDS))
kept_choice = json.loads(json.dumps(done))
check("保存した選択は、そのまま使える", choose.recall(kept_choice, "", many) == done)
grown = choose.recall(dict(kept_choice, places={"10": kept_choice["places"]["10"], "3": {"picture": "ZZ99", "around": 5}, "4": None}), "", many)
check("後からできた街や壊れた項目は、言葉で選ぶ", sound(grown, many) and grown["places"]["10"] == done["places"]["10"], grown)
check("選択が残っていなければ None", [choose.recall(v, "", many) for v in (None, {}, {"places": []}, {"places": {"99": {}}})] == [None] * 4)
sent = choose.messages("甲", "概要" * 900, dict(nine, **{"0": dict(nine["0"], overview="説明" * 400)}))
check("長い説明は切って送り、全部の街を書く", [m["role"] for m in sent] == ["system", "user"] and len(sent[1]["content"]) < 1800
      and all("- 街{}（".format(k) in sent[1]["content"] for k in nine), len(sent[1]["content"]))
check("一覧に全部の記号が載る", all(c in sent[0]["content"] for c in codes))

raw_nine = [{"town": "街%d" % i, "picture": "ME%02d" % (i + 1)} for i in range(9)]
modern_words = {k: dict(t, overview="警察と会社と商店街") for k, t in nine.items()}
got = choose.settle({"places": [dict(r, around=["NE01"]) for r in raw_nine]}, "", modern_words)[0]["places"].values()
check("使える部品が答えに無くても、中世の街の周りにビルを置かない", all(p["around"] and not any(
    catalog.FILL_PARTS[c]["sheet"] in catalog.RECENT_FILLS for c in p["around"]) for p in got), list(got))
got = choose.settle({"places": [{"town": "街%d" % i, "picture": "SK%02d" % (i + 1)} for i in range(8)]}, "", nine)[0]["places"]["8"]
check("答えから抜けた街も、ほかの街と同じ時代の絵にする", catalog.TOWN_PARTS[got["picture"]]["genre"] == "近未来", got)
got = choose.settle({"places": [{"town": "街0", "picture": "ME05"}, {"town": "街1", "picture": "ME06"}, {"town": "街2", "picture": "BL12"},
                                {"town": "街3", "picture": "BL12"}]}, "", {k: nine[k] for k in "0123"})[0]["places"]
check("2つの時代に合う絵が重なったら、世界の時代の絵に替える", sorted(catalog.TOWN_PARTS[got[k]["picture"]]["genre"] for k in "23") == ["中世", "近未来"], got)
got = choose.by_name({str(i): dict(nine["0"], name=n) for i, n in enumerate(("亀裂の街", "ワタリガラスの砦", "マインツ", "ロマインの丘"))}, {}, "中世")
check("別の意味の語には当てない", got == {}, got)
got = choose.by_name({str(i): dict(nine["0"], name=n) for i, n in enumerate(("亀の街", "水晶の町", "マイン・タウン"))}, {}, "魔法")
check("その物の名前には当てる", len(got) == 3 and choose.by_name({"0": dict(nine["0"], name="ガラスの町")}, {}, "近未来") == {"0": "BL09"}, got)
got = {era: choose.by_name({str(i): dict(nine["0"], name=n) for i, n in enumerate(("迷宮都市", "海賊の入り江", "獣人の里", "団地", "帝都"))}, {}, era) for era in ("中世", "現代")}
check("作品でよく見る街も、名前で選ぶ。時代の違う絵と、様子の決まらない名前には当てない", got["中世"] == {"0": "HE01", "1": "HE08", "2": "HE10"} and got["現代"] == {"3": "MN08"}, got)
school = {era: choose.by_name({str(i): dict(nine["0"], name=n) for i, n in enumerate(names)}, {}, era) for era, names in (
    ("現代", ("旧校舎", "桜寮", "体育館", "市立図書館", "青葉学園", "白百合女学院", "温室", "茶寮", "リバプール")), ("魔法", ("紅獅子寮", "蒼鷺寮", "温室と薬草園", "大図書館", "魔導学園", "旧校舎")))}
check("学園の施設も、名前で選ぶ。現代の校舎と魔法の学園を取り違えない", school["現代"] == {"0": "SA07", "1": "SA08", "2": "SA05", "3": "SA09", "4": "SA01", "5": "SA04", "6": "AC09"}
      and {k: school["魔法"].get(k) for k in "01235"} == {"0": "AC05", "1": "AC06", "2": "AC09", "3": "AC08", "5": "SA07"} and school["魔法"]["4"][:2] == "AC", school)
check("学校生活の世界は現代、魔法の学園は魔法の世界として扱う", choose.genre_of("高校生の部活と文化祭") == "modern" and choose.genre_of("魔導学園で魔法を学ぶ") == "magic")
got = collections.Counter(p["picture"] for p in choose.by_words("侍と城下", chain(24))["places"].values())
check("絵を使い切ったら、同じ絵に偏らない", max(got.values()) <= 2, got)

# ---- 英語の世界
english = {k: {"name": n, "size": z, "overview": o, "links": []} for k, n, z, o in (
    ("0", "Emerald City", "city", "The capital, ruled from a palace of green stone."),
    ("1", "Frosthold", "town", "A walled town in the snow."),
    ("2", "Saltmarsh", "village", "Fishermen live here. Small docks line the coast."),
    ("3", "Old Windmill", "village", "Wheat fields all around."),
    ("4", "Gravemoor", "town", "A graveyard town where the undead walk."))}
picked = choose.by_words("A kingdom of knights, guilds and adventurers.", english)["places"]
check("英語の名前にある物に合う絵を選ぶ", picked["0"]["picture"] == "FA03" and picked["1"]["picture"] in "FA06 NO08 NO12 SP11 WR11".split()
      and picked["3"]["picture"] in ("MA12", "ST09", "DA11", "GR12"), {k: p["picture"] for k, p in picked.items()})
check("英語の説明から、水と近い絵を選ぶ", picked["2"]["water"] == "海" and "港" in catalog.TOWN_PARTS[picked["2"]["picture"]]["name"] + "港" * ("漁" in catalog.TOWN_PARTS[picked["2"]["picture"]]["name"]),
      picked["2"])
check("英語の説明から、世界の時代を見分ける", [choose.genre_of(choose._words(text)) for text in (
    "Knights serve the kingdom.", "Hackers fight megacorporations under the neon.", "Survivors hide in bunkers from the radiation.", "A sheriff rides the steam railway.",
    "Nomads cross the desert to the oasis.")] == ["medieval", "future", "postapoc", "steam", "desert"])
check("一般の語には当たらない", choose._words("They keep an open space to train soldiers by the lake shore.").split(".")[1].split() == ["湖"],
      choose._words("They keep an open space to train soldiers by the lake shore."))
check("空や雲や rustic が名前に付くだけの街は、AI の選んだ絵を変えない", not any(
    choose.by_name({"0": {"name": name, "size": "town", "overview": ""}}, {"0": "ME06"}, main)
    for name in ("Sky Harbor", "Cloudy Bay", "Port Cloudmere", "Rustic Falls") for main in ("中世", "現代")))
check("空に浮く街と錆びた街の名前には当てる", all("天空" in choose._words(name) for name in ("Skyhold", "Sky City", "Castle in the Clouds"))
      and all("錆" in choose._words(name) for name in ("Rusty Gate", "Rustwater")))
check("日本語の文には、英語の語があっても足さない", choose._words("PORT と呼ばれる街") == "PORT と呼ばれる街")
check("英語の語の先は、日本語の表にある語だけ", all(any(word in text for text in
      [names for _c, _g, rows in catalog.TOWNS.values() for names in rows] + list(catalog.GENRE_WORDS.values()) + [words for words, _codes in catalog.NAME_WORDS]
      + [row[0] for _c, _g, rows in catalog.FILLS.values() for row in rows] + ["海"]) for _e, japanese in catalog.ENGLISH_WORDS for word in japanese.split()),
      [word for _e, japanese in catalog.ENGLISH_WORDS for word in japanese.split() if not any(word in text for text in
       [names for _c, _g, rows in catalog.TOWNS.values() for names in rows] + list(catalog.GENRE_WORDS.values()) + [words for words, _codes in catalog.NAME_WORDS]
       + [row[0] for _c, _g, rows in catalog.FILLS.values() for row in rows])])

# ---- 描画
try:
    numpy = importlib.import_module("numpy")
    importlib.import_module("PIL")
    drawable = True
except ImportError:
    drawable = False
    print("  --    Pillow か numpy が無いので、描画は通さない")
if drawable:
    draw = importlib.import_module("world_map_parts.draw")
    done["places"]["1"]["water"], done["places"]["8"]["water"] = "海", "沼"
    image, data = draw.make(nine, done, "甲:1")
    check("1枚描けて、位置のデータがそのまま読める", image.size == (layout.W, layout.H) and image.mode == "RGB"
          and atlas.clean(json.loads(json.dumps(data))) == data and set(data["towns"]) == set(nine))
    again, _data = draw.make(nine, done, "甲:1")
    check("同じ種なら同じ絵", image.tobytes() == again.tobytes())
    designs = importlib.import_module("world_map_parts.designs")
    center = {k: (t["x"], t["y"]) for k, t in data["towns"].items()}
    for design in designs.DRAWERS:
        shown, spec = draw.make(nine, done, "甲:1", design, data["towns"])
        check("{}: 描けて、街の位置と道は絵地図と同じ".format(design), shown.size == image.size and shown.mode == "RGB" and shown.tobytes() != image.tobytes()
              and atlas.clean(json.loads(json.dumps(spec))) == spec and {k: (t["x"], t["y"]) for k, t in spec["towns"].items()} == center
              and spec["roads"].keys() == data["roads"].keys(), spec)
    linked = {k: dict(t, links=t["links"] + ["6"] if k == "0" else t["links"]) for k, t in nine.items()}
    check("道が増えた後にデザインを替えても、街は動かない", {k: (t["x"], t["y"]) for k, t in draw.make(linked, done, "甲:1", "star", data["towns"])[1]["towns"].items()} == center)
    check("街が増えていれば、並べ直す", len(draw.make(dict(chain(10)), choose.by_words("", chain(10)), "甲:1", "star", data["towns"])[1]["towns"]) == 10)
    check("1街だけの世界も、どのデザインでも描ける", all(draw.make(chain(1), choose.by_words("", chain(1)), "乙", design)[0].size == image.size for design in designs.DRAWERS))
    plans = {code: designs.kind(code) for code in catalog.TOWN_PARTS}
    check("塊の並べ方は、どれかの街の絵に使われる", set(plans.values()) == {what for what, _words in catalog.PLANS} | {"grid"}, set(plans.values()))
    odd = []
    for plan in sorted(set(plans.values())):
        for size in atlas.SIZE_NAMES:
            for number in range(20):
                squares = designs.blocks(numpy.random.default_rng(number), plan, size)
                if not squares or not any(row[5] for row in squares) or not all(
                        x0 < x1 and y0 < y1 and abs(x) < .87 and abs(y) + abs(x) * .577 < 1.01 for x0, y0, x1, y1, _h, _m in squares for x in (x0, x1) for y in (y0, y1)):
                    odd.append((plan, size, number))
    check("塊は六角の台に収まり、中心の建物がある", not odd, odd[:5])
    picked = {"paper": "暗い土", "places": {k: {"picture": "SK01" if k == "0" else "FU04", "ground": "市街", "water": "なし", "around": ["NE01", "RU02", "UR02", "DT05"]} for k in nine}}
    painter = draw._Painter(nine, picked, "甲:1")
    rows = {k: {code: weight for code, _part, weight in painter.table(k)[0]} for k in ("0", "3")}
    shares = [sum(w for c, w in rows[k].items() if c in catalog.THEMES[theme]) for k, theme in (("0", "neon"), ("3", "ruin"))]
    check("街の傾向に合う部品が大半を占め、正反対の部品は外れる", min(shares) >= catalog.THEME_SHARE - 1e-6 and "RU02" not in rows["0"] and "NE01" not in rows["3"]
          and "UR02" not in rows["0"] and "DT05" in rows["0"], (shares, rows))
    glow = {code: weight for code, part, weight in painter.table("0")[0] if part["sheet"] == "neon"}
    check("ネオンの街の周りにも、普通の建物が半分ほど入る", 0 < sum(glow.values()) <= draw.NEON_MOST + 1e-6, glow)
    painter.ground()
    placed, put_one = [], painter.try_put

    def spy(spot, big, scale, taken, put, *rest):
        count = len(put)
        put_one(spot, big, scale, taken, put, *rest)
        placed.extend(put[count:])
    painter.try_put = spy
    painter.fill()
    beside = [code for x, y, _wide, code, _how in placed if painter.outside("0", x, y) < 60]
    wrecks = [code for code in beside if catalog.FILL_PARTS[code]["sheet"] == "ruin"]
    check("華やかな街のすぐ外側に、隣の廃墟の部品が入らない", len(beside) >= 5 and not wrecks, (len(beside), wrecks))
    painter = draw._Painter(nine, {"paper": "明るい羊皮紙", "places": {k: {"picture": "ME0{}".format(int(k) + 1), "ground": "草地", "water": "海", "around": ["LA11", "LA10", "NB08"]} for k in nine}}, "甲:1")
    painter.ground()
    placed, put_one = [], painter.try_put
    painter.try_put = spy
    painter.fill()
    afloat = {code: [painter.water[int(y), int(x)] > .9 for x, y, _wide, c, _how in placed if c == code] for code in ("LA10", "LA11")}
    dry = [code for x, y, _wide, code, how in placed if how != "sea" and painter.water[int(y), int(x)] > .9]
    check("サンゴ礁と水没した家並みは水の上だけに、ほかの部品は水の上に置かない", all(v and all(v) for v in afloat.values()) and not dry, (afloat, dry))
    night = {"paper": "暗い土", "places": {k: dict(p, picture="FU0{}".format(int(k) + 1), ground="市街", water="なし") for k, p in done["places"].items()}}
    dark = numpy.asarray(draw.make(nine, night, "甲:1")[0], float)
    day = numpy.asarray(draw.make(nine, dict(night, paper="古びた羊皮紙"), "甲:1")[0], float)
    check("近未来の街は、暗い紙では夜景になる", dark.mean() < day.mean() * .75 and dark.max() > 230, (dark.mean(), day.mean()))
    city = {"paper": catalog.CITY_NIGHT, "places": {k: dict(p, water="海") for k, p in night["places"].items()}}
    painter = draw._Painter(nine, city, "甲:1")
    painter.ground()
    lights = painter.cars.max(-1)
    check("道路の光は水の上に出ない", lights.max() > 200 and painter.water.max() > .9 and lights[painter.water > .99].max() < 60, lights[painter.water > .99].max())
    plain = numpy.asarray(painter.parts.get("urban", 1), float)
    cold, walls = numpy.asarray(painter.part("urban", 1, "0"), float), plain[..., 3] > 200
    check("夜の街では、昼の色の建物を青い夜の色に寄せ、ネオンの建物は変えない", (cold - plain)[walls][:, 2].mean() > 15 > (cold - plain)[walls][:, 0].mean()
          and numpy.array_equal(numpy.asarray(painter.part("neon", 0, "0")), numpy.asarray(painter.parts.get("neon", 0))))
    painter = draw._Painter(nine, night, "甲:1")
    check("ほかの紙では、建物の色を変えない", numpy.array_equal(numpy.asarray(painter.part("urban", 1, "0")), plain.astype("uint8")))
    check("1街だけの世界も描ける", draw.make(chain(1), choose.by_words("", chain(1)), "乙")[0].size == image.size)


# ---- 配線
class Ctx(BaseCtx):
    mod_dir = MOD_DIR
    generation = 1
    out_dir = OUT

    def state_path(self, *parts):
        path = os.path.join(OUT, "state", *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path


shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
root = os.path.join(OUT, "state", "world_map")
opened, asked, drawn, styles = [], [], [], []
entry.window = types.SimpleNamespace(open_window=lambda _app, model, **kw: opened.append((model, kw)) or types.SimpleNamespace(dismiss=lambda: None))
entry.llm = types.SimpleNamespace(create_structure=lambda _ctx, name, fields, label="": types.SimpleNamespace(name=name),
                                  ask=lambda _ctx, name, messages, **kw: asked.append((name, kw["structure"].name)))


class Picture(object):
    def save(self, path, _kind):
        with open(path, "wb") as fh_:
            fh_.write(b"made")


sys.modules["world_map_parts.draw"] = package.draw = types.SimpleNamespace(
    make=lambda towns_, choice, seed, design, places: time.sleep(.2) or drawn.append(seed) or styles.append((design, places)) or (
        Picture(), dict(layout.positions(towns_, seed), dark=True)))


def settle_threads():
    for worker in [t for t in threading.enumerate() if t.name == "world_map"]:
        worker.join(20)


def press():
    del opened[:]
    row = next(e for e in hudicons.menu_entries(app) if hudicons.label_text(e) == "世界の地図")
    row["on_press"](app)
    settle_threads()
    return opened


app.player.current_area = live["0"]
ctx = Ctx()
entry.apply(ctx)
press()
check("初めて開くと作り始め、できたら開き直す", asked == [("mod_world_map", "WorldMapChoice")] and drawn == ["甲:1"]
      and [bool(m["image"]) for m, _k in opened][-1:] == [True] and not ctx.errors, (opened, ctx.errors))
model, options = opened[-1]
check("作った地図は、位置も暗さも読める", not model["own"] and not model["busy"] and not model["unplaced"] and model["data"]["dark"])
check("保存したのは作った絵と位置だけ", sorted(os.listdir(os.path.join(root, "甲"))) == ["made.json", "made.png"])
press(), press()
check("2度目からは作らない", len(asked) == len(drawn) == 1)
options["on_remake"](False)
settle_threads()
check("作り直すと、別の種で描く", len(asked) == 2 and drawn == ["甲:1", "甲:2"] and opened[-1][0]["image"].endswith("made.png"), drawn)
options = opened[-1][1]
options["on_design"]("holo")
check("描き終わるまでは、前のデザインを出しておく", opened[-1][0]["busy"] and (opened[-1][0]["shown"], opened[-1][0]["design"]) == ("picture", "holo"))
settle_threads()
model, options = opened[-1]
check("デザインを替えると、AI を呼ばずに同じ種と位置で描く", len(asked) == 2 and drawn == ["甲:1", "甲:2", "甲:2"] and model["image"].endswith("made_holo.png")
      and styles[-1] == ("holo", atlas.load("甲", root, atlas.MADE)["towns"]) and model["shown"] == "holo" and not model["busy"], (asked, drawn, styles[-1:]))
options["on_design"]("star")
check("描いている間は、絵地図でなく直前のデザインを出す", (opened[-1][0]["shown"], opened[-1][0]["design"]) == ("holo", "star"), opened[-1][0]["shown"])
settle_threads()
for name in atlas.made_names("star"):
    os.remove(os.path.join(root, "甲", name))
del drawn[3:]
options["on_design"]("picture")
settle_threads()
check("描いてあるデザインへは、描かずに戻す", len(drawn) == 3 and opened[-1][0]["image"].endswith("made.png") and not opened[-1][0]["busy"])
opened[-1][1]["on_design"]("holo")
opened[-1][1]["on_remake"](False)
settle_threads()
check("作り直すと、選んでいるデザインだけを描く", len(asked) == 3 and drawn[3:] == ["甲:3"] and styles[-1] == ("holo", None)
      and opened[-1][0]["image"].endswith("made_holo.png") and atlas.read("甲", root, atlas.MADE)["take"] == 2, (asked, drawn, styles[-1:]))
kept = atlas.read("甲", root, atlas.made_names("holo")[1])
opened[-1][1]["on_remake"](True)
settle_threads()
row = atlas.read("甲", root, atlas.made_names("holo")[1])
check("街の並びを残すと、AI を呼ばずに、同じ街の絵と位置で、別の種から描く", len(asked) == 3 and drawn[4:] == ["甲:4"] and styles[-1] == ("holo", atlas.clean(kept)["towns"])
      and row["choice"] == kept["choice"] and row["take"] == 4 and opened[-1][0]["image"].endswith("made_holo.png"), (asked, drawn, styles[-1:]))
atlas.save("甲", root, atlas.made_names("holo")[1], dict(kept, take=3))
del drawn[4:]
opened[-1][1]["on_design"]("picture")
settle_threads()
check("作り直した後は、前の絵地図を出さずに描き直す", len(asked) == 3 and drawn[4:] == ["甲:3"] and atlas.read("甲", root, atlas.MADE)["take"] == 3, drawn)
made_path = os.path.join(root, "甲", atlas.MADE)
raw_made = atlas.read("甲", root, atlas.MADE)
check("描いたときの街の名前を控える", sorted(raw_made["names"]) == ["村", "町"], raw_made.get("names"))
counts, takes = (len(asked), len(drawn)), raw_made["take"]
atlas.save("甲", root, atlas.MADE, dict(raw_made, names=["昔の街"] + raw_made["names"][:1]))
press()
check("1つでも同じ街があれば、そのまま使う", (len(asked), len(drawn)) == counts)
atlas.save("甲", root, atlas.MADE, dict(raw_made, names=["昔の街", "昔の港"]))
press()
check("同じ名前で作り直した別の世界なら、前の地図を出さずに作り直す", opened[0][0]["image"] is None and opened[0][0]["busy"]
      and len(asked) == counts[0] + 1 and drawn[-1] == "甲:{}".format(takes + 1) and opened[-1][0]["image"], (asked, drawn))
del asked[counts[0]:], drawn[counts[1]:]
with open(os.path.join(root, "甲", atlas.VIEW), "w", encoding="utf-8") as fh:
    fh.write('{"design": ["holo"]}')
check("読めないデザインの記録は、絵地図とみなす", entry.design_of("甲", root) == "picture")
with open(os.path.join(root, "甲", atlas.MADE), "w", encoding="utf-8") as fh:
    fh.write("")
if entry.state.process_store(entry.STORE_ATTR, {}).get("view") is not None:
    press()
press()
check("絵地図のデータが壊れても、ほかのデザインの答えと位置から描き直す", len(asked) == 3 and drawn[5:] == ["甲:3"] and opened[-1][0]["shown"] == "picture"
      and not opened[-1][0]["unplaced"] and not ctx.errors, (drawn, ctx.errors))
for name in atlas.made_names("holo"):
    os.remove(os.path.join(root, "甲", name))
del asked[2:], drawn[2:]
with open(os.path.join(root, "甲", "map.png"), "wb") as fh:
    fh.write(b"own")
if entry.state.process_store(entry.STORE_ATTR, {}).get("view") is not None:
    press()
press()
model, options = opened[-1]
check("自分の絵があればそれを出し、何も作らない", model["own"] and model["image"].endswith("map.png") and len(asked) == len(drawn) == 2
      and not model["busy"])
check("自分の絵の初めの位置は、作った地図と同じ", model["data"]["towns"] == atlas.load("甲", root, atlas.MADE)["towns"] and not model["data"]["dark"])
model["data"]["towns"]["0"]["x"] = 0.25
options["on_save"](model["data"])
check("位置は map.json に書き、作った地図の位置は変えない", atlas.load("甲", root, atlas.OWN)["towns"]["0"]["x"] == 0.25
      and atlas.load("甲", root, atlas.MADE)["towns"]["0"]["x"] != 0.25)
check("作っている間に自分の絵が置かれたら描かない",
      entry.make("甲", root, found, "", lambda _m: None, lambda _t: None) is False and len(drawn) == 2)
options["on_remake"](False)
settle_threads()
check("開いている間に自分の絵が置かれたら、「作り直す」でも AI を呼ばない", len(asked) == len(drawn) == 2 and opened[-1][0]["own"])
with open(os.path.join(root, "甲", "map.json"), "w", encoding="utf-8") as fh:
    fh.write("{書き間違い")
press(), press()
model = opened[-1][0] if opened else None
check("map.json が壊れていても画面は開き、そう伝える", model and model["own"] and model["broken"] and ctx.errors, model)
with open(os.path.join(root, "甲", "map.json"), encoding="utf-8") as fh:
    check("壊れた map.json を上書きしない", fh.read() == "{書き間違い")
del ctx.errors[:]
os.remove(os.path.join(root, "甲", "map.png"))
with open(os.path.join(root, "甲", "made.json"), "w", encoding="utf-8") as fh:
    fh.write("")
press(), press()
model, options = opened[-1]
check("made.json が壊れていても画面は開く", not model["own"] and len(model["unplaced"]) == len(found) and not ctx.errors, ctx.errors)
options["on_remake"](False)
settle_threads()
check("壊れた made.json は、作り直すと直る", len(drawn) == 3 and not opened[-1][0]["unplaced"] and not ctx.errors, (drawn, ctx.errors))
works, package.draw.make = package.draw.make, lambda *_a: time.sleep(.2) or 1 / 0
opened[-1][1]["on_remake"](False)
settle_threads()
model, options = opened[-1]
check("作り直しに失敗したら、前の地図を出したままそう伝える", model["image"] and model["failed"] and not model["busy"], model)
package.draw.make = works
del ctx.errors[:]
options["on_remake"](False)
with open(os.path.join(root, "甲", "map.png"), "wb") as fh:
    fh.write(b"own")
row = next(e for e in hudicons.menu_entries(app) if hudicons.label_text(e) == "世界の地図")
row["on_press"](app), row["on_press"](app)          # 作っている間に閉じて、開き直す
count = len(opened)
settle_threads()
check("作っている間に自分の絵へ替えたら、作成中と出さず、終わっても開き直さない", opened[-1][0]["own"] and not opened[-1][0]["busy"] and len(opened) == count,
      (len(opened), count))
del asked[:]
shutil.rmtree(os.path.join(root, "甲"))
os.makedirs(os.path.join(root, "甲"))
with open(os.path.join(root, "甲", "map.jpg"), "wb") as fh:
    fh.write(b"own")
check("自動の地図を作る前でも、自分の絵の位置は計算で並べる", set(entry.own_data("甲", root, found)["towns"]) == set(found))
os.remove(os.path.join(root, "甲", "map.jpg"))
package.draw.make = lambda *_a: time.sleep(.2) or 1 / 0
press(), press()
model = opened[-1][0] if opened else None
check("描けなかったら、画面でそう伝えて繰り返さない", len(asked) == 1 and ctx.errors and model and model["image"] is None and not model["busy"],
      (len(asked), model))
app.world_dict["world_data"]["name"] = "_"
check("世界が分からない間は行を出さない", not [e for e in hudicons.menu_entries(app) if hudicons.label_text(e) == "世界の地図"])

print("FAILED: {}".format(failures) if failures else "all ok")
sys.exit(bool(failures))
