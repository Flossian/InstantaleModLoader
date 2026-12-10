# -*- coding: utf-8 -*-
"""持ち物の品にマウスを載せ、詳細の箱の位置と大きさを書く。ARGS: {"name": 品名の一部}"""
KEEP_OPEN = True


def main(say):
    from kivy.clock import Clock
    target = None
    for n in ui.walk_widgets(Window):
        if type(n).__name__ == "InventoryItem" and getattr(n, "item_instance", None) is not None:
            if ARGS.get("name", "") in str(getattr(n.item_instance, "name", "")):
                target = n
                break
    if target is None:
        say("no item"); say("<done>"); return
    x, y = target.to_window(*target.center)
    say("hover {} at {}".format(target.item_instance.name, (int(x), int(y))))
    Window.mouse_pos = (x, y)
    def later(_dt):
        box = getattr(target, "detail_box", None)
        say("detail_box {} parent={} opacity={} size={}".format(type(box).__name__, box is not None and box.parent is not None, getattr(box, "opacity", None), [int(v) for v in getattr(box, "size", (0, 0))]))
        say("<done>")
    Clock.schedule_once(later, 1.0)
