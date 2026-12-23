# -*- coding: utf-8 -*-
# 作業台（`352_craft_overhaul`）を動かす。ARGS（書いた順でなく、下の順に走る）:
#   {"drag": [[品名, 置き場], ...], "back": [品名...], "click": 品名, "hover": 品名, "hold": [品名, 置き場],
#    "text": 文, "ask": bool, "choose": 方向, "make": 方向, "again": bool}
# drag・back・click は画面の品に本物のタッチ（押す・動かす・離す）を送る。hold は離さずに止める（写真用）。
KEEP_OPEN = True


def main(say):
    import sys
    from kivy.core.window import Window
    from instantale_modloader import items
    store = getattr(sys, "_instantale_craft_overhaul", {})
    win = store.get("bench_window")
    if win is None or store.get("window") is None:
        say("no bench window")
        say("<done>")
        return

    def key_of(name):
        inv = items.inventory_of(app().player) or {}
        for k, it in inv.items():
            if getattr(it, "name", None) == name:
                return k
        return None

    def widget_of(name, placed=False):
        k = key_of(name)
        hit = [w for w, key in win.hover.targets if key == (k,) and w.get_root_window() is not None]
        if not hit:
            return None
        return hit[-1] if placed else hit[0]

    def center(widget):
        return widget.to_window(*widget.center)

    def zone_point(role):
        widget = win.mover.zones[role][0]
        x0, y0 = widget.to_window(widget.x, widget.y)
        return x0 + widget.width - 20, y0 + 20

    steps = []
    hand = {}

    def slow_touch(points_fn, label):
        """押す・動かす・離すを、画面の描き直しをはさんで別々のフレームで送る（本物のマウスと同じ間）。"""
        import time
        from kivy.base import EventLoop
        from kivy.input.providers.mouse import MouseMotionEvent
        size = Window._get_effective_size()

        def norm(pt):
            return [pt[0] / float(size[0]), pt[1] / float(size[1])]

        def begin():
            pts = points_fn()
            if pts is None:
                say("{}: no widget".format(label))
                hand.clear()
                return 0.1
            hand["pts"] = pts
            hand["touch"] = MouseMotionEvent("mouse", "drive_%f" % time.time(), norm(pts[0]) + ["left"],
                                             is_touch=True, type_id="touch")
            EventLoop.post_dispatch_input("begin", hand["touch"])
            return 0.2

        def move(index):
            def fn():
                if hand.get("touch") is not None:
                    hand["touch"].move(norm(hand["pts"][index]))
                    EventLoop.post_dispatch_input("update", hand["touch"])
                return 0.15
            return fn

        def end():
            if hand.get("touch") is not None:
                hand["touch"].update_time_end()
                EventLoop.post_dispatch_input("end", hand["touch"])
                say("{}: sent".format(label))
            hand.clear()
            return 0.5
        steps.extend([begin, move(1), move(2), end])

    for name, role in ARGS.get("drag") or []:
        def points(name=name, role=role):
            widget = widget_of(name)
            if widget is None:
                return None
            a, b = center(widget), zone_point(role)
            return [a, ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), b]
        slow_touch(points, "drag {!r} -> {}".format(name, role))
    for name in ARGS.get("back") or []:
        def points_back(name=name):
            widget = widget_of(name, placed=True)
            if widget is None:
                return None
            a = center(widget)
            return [a, (a[0], a[1] - 300), (60, 60)]
        slow_touch(points_back, "back {!r}".format(name))
    if ARGS.get("click"):
        def press():
            widget = widget_of(ARGS["click"])
            say("click {!r} -> {}".format(ARGS["click"], widget is not None))
            if widget is not None:
                click(widget)
            return 0.4
        steps.append(press)
    if ARGS.get("text") is not None:
        def text():
            win.on_text(ARGS["text"])
            return 0.1
        steps.append(text)
    if ARGS.get("ask"):
        def ask():
            win.on_ask()
            return 1.0
        steps.append(ask)
    if ARGS.get("choose"):
        def choose():
            win.on_choose(ARGS["choose"])
            return 0.4
        steps.append(choose)
    if ARGS.get("make"):
        def make():
            win.on_make(ARGS["make"])
            return 1.0
        steps.append(make)
    if ARGS.get("again"):
        def again():
            win.on_again()
            return 0.3
        steps.append(again)
    if ARGS.get("hover"):
        def hover():
            widget = widget_of(ARGS["hover"])
            say("hover {!r} -> {}".format(ARGS["hover"], widget is not None))
            if widget is not None:
                win.hover.on_mouse(None, center(widget))
                box = win.hover.box
                say("box {} parent {}".format(None if box is None else (list(box.pos), list(box.size)),
                                              None if box is None else type(box.parent).__name__))
            return 0.4
        steps.append(hover)
    if ARGS.get("hold"):
        def hold():
            name, role = ARGS["hold"]
            widget = widget_of(name)
            if widget is None:
                say("hold {!r}: no widget".format(name))
                return 0.2
            a, b = center(widget), zone_point(role)
            win.mover.press(widget, a)
            win.mover.drag(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0))
            win.mover.drag(b)
            say("hold {!r} moved {}".format(name, win.mover.moving))
            return 0.4
        steps.append(hold)
    if ARGS.get("unhold"):
        def unhold():
            win.mover.release((60, 60))
            return 0.3
        steps.append(unhold)

    def done():
        say("state: selected ghost {} zones {} window size {}".format(
            win.mover.state is not None, sorted(win.mover.zones), list(Window.size)))
        say("<done>")
        return 0.1
    steps.append(done)
    Steps(say, steps, timeout=60).start()
