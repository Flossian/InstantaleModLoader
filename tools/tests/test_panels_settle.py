# -*- coding: utf-8 -*-
"""ローダの `panels.settle`（画面の配置を外側から順に決める）をゲーム抜きで通す。

    python tools/tests/test_panels_settle.py

Kivy は読まない（配置の関数を持つだけの偽の部品を並べる。字の描画の回数は実機で見る）。次を確認する。

  順番   … 外側の入れ物を先に、その中の入れ物を後に並べる（内側が外側より先に並ぶと仮の幅のまま）
  種類   … `do_layout` を持つ入れ物と、`update_from_scroll` を持つスクロールの両方を並べる。持たない部品は飛ばす
  画面外 … ウィンドウに付いていない部品・None には何もしない
  失敗   … 並べるのに失敗した入れ物は飛ばし、残りは並べる
  予約   … `settle_soon` は1フレームに1回だけ予約し、控えた部品の親たちに共通する入れ物から下と、そこまでの親だけを並べる
  対象   … MOD の画面（ModalView）の中の部品だけ。HUD に足した部品・画面に出ていない部品は並べない
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import panels  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  {}   {}{}".format("ok" if cond else "FAIL", name, "" if cond else " -- {}".format(detail)))
    if not cond:
        failures.append(name)


ORDER = []


WINDOW = object()


class Part(object):
    def __init__(self, name, *children, **kwargs):
        self.name = name
        self.children = list(children)
        self.window = kwargs.get("window", True)
        self.parent = None
        for child in self.children:
            child.parent = self

    def get_parent_window(self):
        node = self
        while node.parent is not None and node.parent is not WINDOW:
            node = node.parent
        return WINDOW if self.window and (node.parent is WINDOW or self.parent is None) else None


class Box(Part):
    def do_layout(self, *_args):
        ORDER.append(self.name)


class Scroll(Part):
    def update_from_scroll(self, *_args):
        ORDER.append(self.name)


class Modal(Box):
    """偽の ModalView（ウィンドウのすぐ下に付く）。"""

    def __init__(self, name, *children):
        Box.__init__(self, name, *children)
        self.parent = WINDOW


class FakeClock(object):
    def __init__(self):
        self.created = 0
        self.asked = 0
        self.callback = None

    def create_trigger(self, callback, timeout=0):
        self.created += 1
        self.callback = callback

        def trigger():
            self.asked += 1
        return trigger


def install_fake_kivy():
    clock = FakeClock()
    for name in ("kivy", "kivy.clock", "kivy.uix", "kivy.uix.modalview"):
        sys.modules[name] = types.ModuleType(name)
    sys.modules["kivy.clock"].Clock = clock
    sys.modules["kivy.uix.modalview"].ModalView = Modal
    return clock


class Broken(Part):
    def do_layout(self, *_args):
        raise RuntimeError("cannot lay out")


def run():
    tree = Box("view", Box("root", Box("head", Part("title")), Scroll("scroll", Box("column", Part("text")))))
    count = panels.settle(tree)
    check("every container is laid out once", count == 5 and sorted(ORDER) == sorted(
        ["view", "root", "head", "scroll", "column"]), (count, ORDER))
    check("the outer container comes before the ones inside it",
          ORDER.index("view") < ORDER.index("root") < ORDER.index("scroll") < ORDER.index("column")
          and ORDER.index("root") < ORDER.index("head"), ORDER)

    del ORDER[:]
    check("a widget that is not on the screen is left alone",
          panels.settle(Box("detached", Box("inner"), window=False)) == 0 and not ORDER, ORDER)
    check("None is left alone", panels.settle(None) == 0)
    check("something that is not a widget is left alone", panels.settle(object()) == 0)

    del ORDER[:]
    logged = []
    import instantale_modloader
    keep = instantale_modloader.log_exc
    instantale_modloader.log_exc = logged.append
    try:
        del panels._SETTLE_WARNED[:]
        count = panels.settle(Box("view", Broken("bad", Box("inside")), Broken("worse"), Box("next")))
    finally:
        instantale_modloader.log_exc = keep
    check("a container that fails is skipped and the rest are laid out",
          count == 3 and sorted(ORDER) == ["inside", "next", "view"], (count, ORDER))
    check("the failure is logged once", len(logged) == 1 and "Broken" in logged[0], logged)

    # -- 予約 ----------------------------------------------------------------
    del ORDER[:]
    panels._SOON["trigger"], panels._SOON["made"] = None, []
    check("without Kivy nothing is kept and the widget comes back",
          panels.settle_soon("x") == "x" and panels._SOON["made"] == [] and panels._SOON["trigger"] is None)
    clock = install_fake_kivy()
    first, second, lone = Part("first"), Part("second"), Part("lone")
    rows = Box("rows", Box("row1", first), Box("row2", second))
    side = Box("side", Box("inner", lone))
    Modal("view", Box("root", Box("head"), Scroll("scroll", rows), side))
    panels.settle_soon()
    check("the widget is handed back", panels.settle_soon(first) is first and panels.settle_soon(second) is second)
    check("one trigger is made and asked each time", clock.created == 1 and clock.asked == 3, (clock.created, clock.asked))
    count = clock.callback(0)
    check("the parents up to the common container are laid out one by one, the rest below it",
          ORDER[:3] == ["view", "root", "scroll"] and sorted(ORDER[3:]) == ["row1", "row2", "rows"] and count == 6,
          (count, ORDER))
    check("containers beside the path are left alone", "head" not in ORDER and "side" not in ORDER, ORDER)
    check("the kept widgets are forgotten after the pass", panels._SOON["made"] == [])

    del ORDER[:]
    panels.settle_soon(lone)
    clock.callback(0)
    check("a single widget settles from its own parent", ORDER == ["view", "root", "side", "inner"], ORDER)

    del ORDER[:]
    on_hud = Part("on_hud")
    hud = Box("hud", Box("band", on_hud))
    hud.parent = WINDOW
    floating = Part("floating")
    Box("detached", floating, window=False)
    floating.window = False
    panels.settle_soon(on_hud)
    panels.settle_soon(floating)
    check("widgets on the HUD and widgets off the screen are not laid out",
          clock.callback(0) == 0 and not ORDER, ORDER)

    del ORDER[:]
    other = Part("other")
    second_view = Modal("view2", Box("root2", other))
    panels.settle_soon(first)
    panels.settle_soon(other)
    clock.callback(0)
    check("two windows are settled separately, each from its own parents",
          ORDER == ["view", "root", "scroll", "rows", "row1", second_view.name, "root2"], ORDER)

    # Clock から呼ばれるので、途中で投げても外へ出さない（ログは1回）。
    del ORDER[:]
    odd = Part("odd")
    strange = Box("strange", odd)
    Modal("view3", strange)
    strange.children = 5                    # たどれない子の並び
    logged = []
    import instantale_modloader
    keep = instantale_modloader.log_exc
    instantale_modloader.log_exc = logged.append
    try:
        del panels._SETTLE_WARNED[:]
        panels.settle_soon(odd)
        count = clock.callback(0)
        panels.settle_soon(odd)
        clock.callback(0)
    finally:
        instantale_modloader.log_exc = keep
    check("a failure while settling is logged once and not raised", count == 0 and len(logged) == 1, (count, logged))

    del ORDER[:]
    panels.settle_soon(Part("gone"))        # 誰も持っていないので、すぐ消える
    check("a widget that no longer exists is skipped", clock.callback(0) == 0 and not ORDER, ORDER)


if __name__ == "__main__":
    run()
    print()
    if failures:
        print("FAILED: {}".format(", ".join(failures)))
        sys.exit(1)
    print("all checks passed")
