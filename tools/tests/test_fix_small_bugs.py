# -*- coding: utf-8 -*-
"""細かい修正のまとめ（`152_fix_small_bugs`）をゲーム抜きで通す。

    python tools/tests/test_fix_small_bugs.py

確認するもの:

  まとめ … 1件ずつ当てる・1つが失敗しても残りは当たる・取り込み済みの修正は当てない
  採番   … 遊んでいる最中のダンジョンで `index['facility']` が進み、次のダンジョンと id が重ならない
           （ゲームは `World.generate_quest_area` でカウンタを進め忘れる。GAME.md §2.28）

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

    def log_exc(self, text):
        self.errors.append(text)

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
