# -*- coding: utf-8 -*-
# 鍛冶場（`351_blacksmith_overhaul`）を動かす。ARGS（下の順に走る）:
#   {"list": bool, "drag": [[品名, 置き場], ...], "back": [置き場...], "click": 品名, "hold": [品名, 置き場], "unhold": bool}
# drag・back・click は画面の品に本物のタッチ（押す・動かす・離す）を送る。hold は離さずに止める（写真用）。
KEEP_OPEN = True


def main(say):
    import sys
    from kivy.core.window import Window
    from instantale_modloader import items
    store = getattr(sys, "_instantale_blacksmith_overhaul", {})
    win = store.get("forge_window")
    if win is None:
        say("no forge window")
        say("<done>")
        return

    def name_of(key):
        inv = items.inventory_of(app().player) or {}
        it = inv.get(key)
        return getattr(it, "name", None)

    def drag_items():
        out = []
        for w in win.root.walk(restrict=True):
            if hasattr(w, "info") and hasattr(w, "source") and hasattr(w, "mover") and w.get_root_window() is not None:
                out.append(w)
        return out

    def widget_of(name, source="grid"):
        for w in drag_items():
            if w.source == source and name_of(w.info.get("key")) == name:
                return w
        return None

    def center(widget):
        return widget.to_window(*widget.center)

    def zone_point(role):
        widget = win.mover.zones[role][0]
        x0, y0 = widget.to_window(widget.x, widget.y)
        return x0 + widget.width / 2.0, y0 + widget.height / 2.0

    if ARGS.get("list"):
        for w in drag_items():
            say("item {} {!r} accepts {} size {}".format(w.source, name_of(w.info.get("key")),
                                                         w.info.get("accepts"), [int(v) for v in w.size]))
        for z, (widget, _c, _l) in win.mover.zones.items():
            say("zone {} pos {} size {}".format(z, [int(v) for v in widget.to_window(widget.x, widget.y)],
                                                [int(v) for v in widget.size]))

    steps = []
    hand = {}

    def slow_touch(points_fn, label):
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
            return 0.6
        steps.extend([begin] + [move(i) for i in range(1, len_pts)] + [end])

    len_pts = 3
    for name, role in ARGS.get("drag") or []:
        def points(name=name, role=role):
            widget = widget_of(name)
            if widget is None:
                return None
            a, b = center(widget), zone_point(role)
            return [a, ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), b]
        slow_touch(points, "drag {!r} -> {}".format(name, role))
    for source in ARGS.get("back") or []:
        def points_back(source=source):
            ws = [w for w in drag_items() if w.source == source]
            if not ws:
                return None
            a = center(ws[0])
            return [a, (a[0], a[1] + 200), (Window.width - 20, Window.height - 20)]
        slow_touch(points_back, "back {}".format(source))
    if ARGS.get("click"):
        def points_click():
            widget = widget_of(ARGS["click"])
            if widget is None:
                return None
            a = center(widget)
            return [a, a, a]
        slow_touch(points_click, "click {!r}".format(ARGS["click"]))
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
            win.mover.release((Window.width - 20, Window.height - 20))
            return 0.3
        steps.append(unhold)

    def done():
        say("state: moving {} zones {} window {}".format(win.mover.moving, sorted(win.mover.zones), list(Window.size)))
        say("<done>")
        return 0.1
    steps.append(done)
    Steps(say, steps, timeout=60).start()
