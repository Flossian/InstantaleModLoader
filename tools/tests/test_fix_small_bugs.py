# -*- coding: utf-8 -*-
"""細かい修正のまとめ（`152_fix_small_bugs`）をゲーム抜きで通す。

    python tools/tests/test_fix_small_bugs.py

確認するもの:

  まとめ … 1件ずつ当てる・1つが失敗しても残りは当たる・取り込み済みの修正は当てない
  採番   … 遊んでいる最中のダンジョンで `index['facility']` が進み、次のダンジョンと id が重ならない
           （ゲームは `World.generate_quest_area` でカウンタを進め忘れる。GAME.md §2.28）
  棚     … 売買の画面を開く手前で、前に開いてから生まれた品が棚の 4×6 に入らなければ外す
           （売買の処理の中で組まれた品と、生成の入口の品）。置く順はセーブに残ったゲームの位置と合う
           （ゲームは品を作るとき棚の空きを見ない。GAME.md §2.13.1.6）

移してきた3本の中身は `test_fix_busy_dots_speed.py`・`test_fix_enemy_panel_crash.py`・
`test_fix_injury_after_load.py` が見る。
"""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "152_fix_small_bugs")
PACKAGE = "_small_bugs_under_test"

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  {!r}".format(detail)))
    if not cond:
        failures.append(name)


def load():
    """ローダと同じに、フォルダをパッケージとして読む（入口が `from . import …` で隣を読む）。"""
    spec = importlib.util.spec_from_file_location(
        PACKAGE, os.path.join(MOD_DIR, "fix_small_bugs.py"), submodule_search_locations=[MOD_DIR])
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)
    return module


class FakeCtx(object):
    def __init__(self):
        self.hooks = {}
        self.lines = []
        self.errors = []
        self.logs = []

    def logger(self, _name, **_options):
        return self.lines.append

    def log(self, text, level="INFO"):
        self.logs.append((level, text))

    mod_name = "152_fix_small_bugs"

    def log_exc(self, text):
        self.errors.append(text)

    def superseded(self):
        return False

    def wrap(self, target, **_options):
        def decorate(fn):
            self.hooks[target] = fn
            return fn
        return decorate


def area_of(first, count):
    """ゲームが返すエリアの辞書の形。施設の id は `first` からの連番。"""
    return {"size": "dungeon", "nodes": {"9": {"facilities": {
        str(number): {} for number in range(first, first + count)}}}}


class FakeWorld(object):
    """カウンタを読むだけで進めない `World.generate_quest_area`（ゲームの不具合の形）。"""

    def __init__(self, app, sizes):
        self.app = app
        self.sizes = list(sizes)

    def generate_quest_area(self, _quest_value, next_area_id):
        area = area_of(self.app.save_data_dict["index"]["facility"], self.sizes.pop(0))
        self.app.save_data_dict["areas"][next_area_id] = area
        return area


def make_app(counter, areas):
    save = {"areas": dict(areas), "index": {"facility": counter}, "npcs": {}}
    world_dict = {"areas": {}, "index": {"facility": counter}, "npcs": {}}
    return types.SimpleNamespace(save_data_dict=save, world_dict=world_dict, world=None)


def ids_of(area):
    return sorted(int(key) for node in area["nodes"].values() for key in node["facilities"])


#: 実セーブの鍛冶屋の14品（持ち物の順の 幅・高さ と、ゲームが画面を開いたときに置いた位置）。GAME.md §2.13.1.6。
SHELF = [((1, 1), (0, 5)), ((1, 1), (1, 5)), ((2, 2), (2, 4)), ((1, 3), (0, 2)), ((2, 2), (1, 2)),
         ((1, 1), (1, 4)), ((1, 1), (3, 3)), ((1, 1), (3, 2)), ((1, 1), (0, 1)), ((2, 2), (1, 0)),
         ((1, 1), (3, 1)), ((1, 1), (0, 0)), ((1, 4), None), ((1, 1), (3, 0))]


def ware(name, size, pos=None):
    return types.SimpleNamespace(name=name, width_slots=size[0], height_slots=size[1],
                                 grid_pos=list(pos) if pos else None)


def shelf_checks():
    shelf = sys.modules[PACKAGE + ".shop_shelf"]
    print("[棚]")
    stock = {"k{}".format(n): ware(n, size) for n, (size, _pos) in enumerate(SHELF)}
    got = shelf.misfits(stock, set(stock))
    check("位置の無い14品を置くと、ゲームが置けなかった1品だけが入らない", got == ["k12"], got)
    taken, placed = set(), []
    for size, _pos in SHELF:
        spot = shelf.find_spot(taken, *size)
        placed.append(spot)
        if spot:
            taken |= shelf._cells(spot[0], spot[1], *size)
    check("置く位置がゲームの置いた位置と全部合う", placed == [pos for _size, pos in SHELF],
          [(n, p, pos) for n, (p, (_s, pos)) in enumerate(zip(placed, SHELF)) if p != pos])

    from instantale_modloader import gates, items, shopping, twin_windows
    gates.reset_all()
    items.reset()
    shopping.reset()
    twin_windows.reset()
    ctx = FakeCtx()
    shelf.apply(ctx)
    enter = ctx.hooks.get(shopping.TARGETS[shopping.ENTER])
    build = ctx.hooks.get(items.TARGETS[items.BUILD])
    open_window = ctx.hooks.get(twin_windows.TARGETS[twin_windows.OPEN])
    maker = ctx.hooks.get(items.TARGETS[items.FROM_ITEM_DATA])
    check("売買の処理・品の組み立て・生成の入口・売買の画面を包む", None not in (enter, build, open_window, maker),
          sorted(ctx.hooks))
    player = types.SimpleNamespace(name="主人公", inventory=types.SimpleNamespace(inventory={}))
    app = types.SimpleNamespace(player=player)
    manager = types.SimpleNamespace(app=app)

    def keeper(stock=None):
        return types.SimpleNamespace(name="店主", inventory=types.SimpleNamespace(inventory=stock or {}))

    def init(item, name, size, obtainer=None):
        item.name, item.width_slots, item.height_slots, item.grid_pos = name, size[0], size[1], None
        item.attributes, item.obtainer = {}, obtainer

    def lay(owner, rows, prefix="w"):
        """ゲームが品を直に組んで店主の持ち物へ入れる（`Item.__init__` を通る）。"""
        for n, size in enumerate(rows):
            item = types.SimpleNamespace()
            build(init, item, "{}{}".format(prefix, n), size, obtainer=owner)
            owner.inventory.inventory["{}{}".format(prefix, n)] = item

    def shop(owner, rows, prefix="w"):
        enter(lambda _self: lay(owner, rows, prefix), manager)

    def show(owner, situation="shop"):
        open_window(lambda *_a, **_k: None, app, owner, player, "店", situation)
        return [item.name for item in owner.inventory.inventory.values()]

    sizes = [size for size, _pos in SHELF]
    owner = keeper()
    shop(owner, sizes)
    check("組んだ直後は外さない（画面を開く前に外す）", len(owner.inventory.inventory) == 14)
    names = show(owner)
    check("売買の処理で組まれた品のうち、入らない品だけを外す", names == ["w{}".format(n) for n in range(14) if n != 12],
          names)
    removed = [line for line in ctx.lines if line.startswith("removed")]
    check("外した品は記録に残る", len(removed) == 1 and "'w12'" in removed[0] and "1x4" in removed[0], ctx.lines)

    owner = keeper()
    lay(owner, sizes)
    names = show(owner)
    check("売買の処理の外で組まれた品（セーブの読み込みなど）は外さない", len(names) == 14, names)

    full = {"k{}".format(n): ware(n, (1, 1), (n % 4, n // 4)) for n in range(24)}
    full["old"] = ware("old", (1, 1))
    owner = keeper(full)
    shop(owner, [(1, 1)], prefix="new")
    show(owner)
    check("満杯の棚に作った品は外し、前からあふれていた品は残す",
          "old" in full and "new0" not in full, sorted(full))

    def make(_app, name, _description, _type, _sub, _value, _appearance, _rarity, obtainer):
        key = "m_" + name
        obtainer.inventory.inventory[key] = item = ware(name, (1, 4))
        item.attributes = {}
        return item, key
    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    maker(make, app, "槍", "", "weapon", "long_weapon", 10, "", "common", owner)
    names = show(owner)
    check("売買の処理の前に生成の入口で足した品（MOD の品）も、入らなければ外す", "槍" not in names and len(names) == 6, names)

    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    shop(owner, [(1, 1)], prefix="預け")
    names = show(owner, situation="storage")
    check("売買でない2列の画面では外さない", "預け0" in names, names)
    names = show(owner)
    check("印は画面を開くたびに消える（次の売買でも外さない）", "預け0" in names, names)

    owner = keeper({"k{}".format(n): ware(n, (2, 2), (n % 2 * 2, n // 2 * 2)) for n in range(6)})
    try:
        enter(lambda _self: (lay(owner, [(1, 1)], prefix="落"), 1 / 0), manager)
    except ZeroDivisionError:
        pass
    lay(owner, [(1, 1)], prefix="後")
    names = show(owner)
    check("売買の処理が投げても、その後に組まれた品には印を付けない", "後0" in names and "落0" not in names, names)

    gates.reset_all()
    items.reset()
    shopping.reset()
    twin_windows.reset()


def main():
    mod = load()
    numbering = sys.modules[PACKAGE + ".facility_numbering"]

    print("[まとめ]")
    ran = []

    def fix(name, broken=False):
        def apply(_ctx):
            if broken:
                raise RuntimeError("broken")
            ran.append(name)
        return types.SimpleNamespace(apply=apply)

    ctx = FakeCtx()
    result = mod.apply_all(ctx, (("a", fix("a"), None), ("b", fix("b", broken=True), None),
                                 ("c", fix("c"), "main_099"), ("d", fix("d"), None)))
    check("失敗した修正の後ろも当たり、取り込み済みは当てない", ran == ["a", "d"], ran)
    check("当てた・取り込み済み・失敗を分けて返す", result == (["a", "d"], ["c (main_099)"], ["b"]), result)
    check("失敗は記録に残る", len(ctx.errors) == 1 and "b" in ctx.errors[0], ctx.errors)
    check("並びの全部が apply を持つ", all(callable(getattr(module, "apply", None)) for _n, module, _v in mod.FIXES))
    names = [name for name, _module, _version in mod.FIXES]
    logs = [module.LOG_BASENAME for _name, module, _version in mod.FIXES]
    check("名前とログのファイル名が重ならない", len(set(names)) == len(names) and len(set(logs)) == len(logs),
          (names, logs))

    print("[採番]")
    ctx = FakeCtx()
    numbering.apply(ctx)
    hook = ctx.hooks.get("__main__:World.generate_quest_area")
    check("World.generate_quest_area を包む", hook is not None, list(ctx.hooks))
    original_find = numbering.ui.find_app

    def play(app, sizes, use_hook=True):
        world = FakeWorld(app, sizes)
        numbering.ui.find_app = lambda: app
        made = []
        try:
            for number in range(len(sizes)):
                args = ({}, str(100 + number))
                made.append(hook(FakeWorld.generate_quest_area, world, *args) if use_hook
                            else world.generate_quest_area(*args))
        finally:
            numbering.ui.find_app = original_find
        return made

    app = make_app(10, {"0": area_of(0, 10)})
    first, second = play(app, [5, 4], use_hook=False)
    check("修正なしでは2つのダンジョンの id が重なる（不具合の再現）",
          set(ids_of(first)) & set(ids_of(second)) and app.save_data_dict["index"]["facility"] == 10,
          (ids_of(first), ids_of(second)))

    app = make_app(10, {"0": area_of(0, 10)})
    first, second = play(app, [5, 4])
    check("修正ありでは続きの番号になる",
          ids_of(first) == [10, 11, 12, 13, 14] and ids_of(second) == [15, 16, 17, 18],
          (ids_of(first), ids_of(second)))
    check("カウンタは最大の次（世界の側も同じ）",
          app.save_data_dict["index"]["facility"] == 19 and app.world_dict["index"]["facility"] == 19,
          (app.save_data_dict["index"], app.world_dict["index"]))

    app = make_app(422, {"0": area_of(0, 10), "66": area_of(422, 8), "67": area_of(422, 10)})
    made, = play(app, [3])
    check("前から遅れていたカウンタは、作る前に追いつく", ids_of(made) == [432, 433, 434], ids_of(made))
    check("前から重なっている id は振り直さない",
          ids_of(app.save_data_dict["areas"]["66"])[0] == 422
          and ids_of(app.save_data_dict["areas"]["67"])[0] == 422)

    app = make_app(50, {"0": area_of(0, 10)})
    app.save_data_dict["areas"]["0"]["nodes"]["9"]["facilities"]["mod:330_real_estate:estate"] = {}
    check("カウンタが先に進んでいれば戻さない・MOD の施設の id は数えない",
          numbering.catch_up(app, numbering.facility_numbers(app.save_data_dict["areas"]["0"])) == []
          and app.save_data_dict["index"]["facility"] == 50, app.save_data_dict["index"])

    print("[読めないとき]")
    ctx.errors[:] = []
    numbering.ui.find_app = lambda: None
    try:
        for value in (None, {}, {"nodes": None}, {"nodes": {"1": None}}):
            got = hook(lambda _self, *_args: value, object(), {}, "1")
            check("返り値 {!r} をそのまま返す".format(value), got is value, got)
    finally:
        numbering.ui.find_app = original_find
    check("例外は出ていない", not ctx.errors, ctx.errors)

    def boom():
        raise RuntimeError("no app")
    numbering.ui.find_app = boom
    try:
        area = area_of(1, 1)
        check("app を引けなくてもゲームの処理は通す", hook(lambda _self, *_args: area, object(), {}, "1") is area)
    finally:
        numbering.ui.find_app = original_find
    check("そのときは記録に残る", len(ctx.errors) == 2, ctx.errors)

    shelf_checks()

    for name in [name for name in sys.modules if name == PACKAGE or name.startswith(PACKAGE + ".")]:
        sys.modules.pop(name)
    print()
    if failures:
        print("失敗 {} 件: {}".format(len(failures), ", ".join(failures)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
