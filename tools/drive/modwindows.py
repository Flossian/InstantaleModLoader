# -*- coding: utf-8 -*-
# MOD の一覧の画面を順に開いて写真を撮る（ARGS["keys"] の順。ARGS["prefix"] が写真の名前の頭）。
KEEP_OPEN = True


def main(say):
    import sys
    from kivy.clock import Clock
    from kivy.core.window import Window
    store = getattr(sys, "_instantale_hud_icons", None) or {}
    entries = store.get("icons") or {}
    keys = list(ARGS.get("keys") or [])
    prefix = ARGS.get("prefix", "modwin")
    root = ARGS.get("out", "out/drive")

    def views():
        from kivy.uix.modalview import ModalView
        return [w for w in Window.children if isinstance(w, ModalView)]

    def close_all():
        for view in views():
            view.dismiss()

    def step(_dt):
        if not keys:
            say("<done>")
            return
        key = keys.pop(0)
        close_all()
        entries[key]["on_press"](app())
        Clock.schedule_once(lambda _dt: shoot(key), 1.2)

    def shoot(key):
        shown = views()
        size = tuple(round(v) for v in shown[0].size) if shown else None
        path = "{}/{}_{}.png".format(root, prefix, key)
        Window.screenshot(name=path)
        say("SHOT {} view={}".format(key, size))
        Clock.schedule_once(step, 0.5)

    Clock.schedule_once(step, 0.2)
