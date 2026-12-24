# -*- coding: utf-8 -*-
"""世界を読み直した後に、前の画面（`InstanTaleHUD`）を持ち続けている所を探す。

    ARGS: {"do": "open"}   ゲームのウィンドウと MOD の一覧の画面を1つずつ開いて閉じる
    ARGS: {"do": "check"}  メモリに在る画面の数と、余分な画面の持ち主までの参照の道

`open` → `reload.sh` → `check` の順に使う。会話・売買・戦闘など、`open` で開かない画面は、読み直す前に手で通す。
`InstanTaleHUD` が 1 なら残っていない。2 以上なら `PATH` の左端が持ち主（モジュールか `sys`・`Window` の属性）。
道は最も短い1本だけを出す。直したら、ほかの持ち主が残っていないかをもう一度見る。
`check` は GC の固定を外してフル GC を3回掛けるので、1〜3 秒止まる（固定は `gctuning` が掛け直す）。
"""
import gc

KEEP_OPEN = True
NAME = "InstanTaleHUD"
WINDOWS = ("toggle_center_inventory_window", "toggle_character_sheet_window", "toggle_setting_window",
           "toggle_craft_inventory_window")
MAX_DEPTH = 14
MAX_WIDTH = 1500


def open_all(say):
    from kivy.uix.modalview import ModalView
    from instantale_modloader import ui
    game, screen = app(), hud()
    icons = (getattr(sys, "_instantale_hud_icons", None) or {}).get("icons") or {}
    jobs = [(name, getattr(game, name)) for name in WINDOWS]
    jobs += [(key, lambda entry=entry: entry["on_press"](game)) for key, entry in icons.items()]

    def close():
        for view in list(Window.children):
            if isinstance(view, ModalView):
                view.dismiss()
        for name in ui.WINDOW_DATA:
            data = getattr(screen, name, None)
            if isinstance(data, dict) and data.get("TorF"):
                screen.turnoff_window_visibility(screen, data)
        if game.is_popup_window_opened:
            game.on_close_window()

    def step(_dt):
        if not jobs:
            say("left open: {}".format(ui.shown_windows(game)))
            say("<done>")
            return
        name, start = jobs.pop(0)
        try:
            start()
        except Exception as exc:
            say("cannot open {}: {!r}".format(name, exc))
        Clock.schedule_once(lambda _dt: finish(name), 0.6)

    def finish(name):
        say("opened {}: {}".format(name, ui.shown_windows(game)))
        close()
        Clock.schedule_once(step, 0.4)

    step(0)


def is_root(obj):
    return obj is vars(sys) or (isinstance(obj, dict) and "__name__" in obj and "__spec__" in obj)


def path_to(target, skip):
    """`target` から参照元を幅優先で遡り、モジュールか `sys` に当たるまでの道。無ければ None。"""
    came, layer = {id(target): None}, [target]
    for _ in range(MAX_DEPTH):
        following = []
        for obj in layer[:MAX_WIDTH]:
            for ref in gc.get_referrers(obj):
                if id(ref) in came or ref is layer or ref is following or any(ref is one for one in skip) \
                        or type(ref).__name__ in ("frame", "list_iterator", "generator"):
                    continue
                came[id(ref)] = (ref, obj)
                if is_root(ref):
                    return describe(ref, came)
                following.append(ref)
        layer = following
    return None


def describe(node, came):
    parts = []
    while came.get(id(node)) is not None:
        held = came[id(node)][1]
        if isinstance(node, dict):
            key = next((repr(k)[:60] for k, v in node.items() if v is held), "?")
            parts.append("{}[{}]".format(node["__name__"] if is_root(node) and "__name__" in node else "dict", key))
        else:
            parts.append(getattr(node, "__qualname__", None) or type(node).__name__)
        node = held
    return " > ".join(parts + [NAME])


def check(say):
    from instantale_modloader import gctuning, ui
    gctuning.thaw()
    for _ in range(3):
        gc.collect()
    live = ui.find_hud(app())
    found = [obj for obj in gc.get_objects() if type(obj).__name__ == NAME]
    say("{} {}".format(NAME, len(found)))
    for old in [obj for obj in found if obj is not live]:
        say("PATH {}".format(path_to(old, (found,)) or "not found"))
    say("<done>")


def main(say):
    (open_all if ARGS.get("do") == "open" else check)(say)
