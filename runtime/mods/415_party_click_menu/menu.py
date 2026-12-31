# -*- coding: utf-8 -*-
"""仲間のカードを押したときのメニュー。左に立ち絵、右に体力・状態・関係と、押せるボタン。

Kivy は関数の中で import する（TECH.md §3.3.17）。
"""
from instantale_modloader import frames, i18n, npcs, panels, ui

t = i18n.translator(__file__)

TALK = i18n.mark("話しかける")
WATCH = i18n.mark("様子を見る")
STATUS_SHEET = i18n.mark("ステータスを見る")
CLOSE = i18n.mark("閉じる")
WATCH_NOTE = i18n.mark("気づかれないように、離れた所から眺める")
HP = i18n.mark("体力")
STATUS = i18n.mark("状態")
HEALTHY = i18n.mark("良好")
RELATION = i18n.mark("関係")
AFFINITY = i18n.mark("好感度 {value}")
JOIN = i18n.mark("・")

GREEN, YELLOW, RED = (0.42, 0.82, 0.54, 1), (0.90, 0.74, 0.34, 1), (0.88, 0.38, 0.34, 1)
TALK_FILL, WATCH_FILL = (0.20, 0.34, 0.24, 1), (0.18, 0.26, 0.36, 1)
SHEET_FILL, CLOSE_FILL = (0.32, 0.27, 0.14, 1), (0.15, 0.15, 0.18, 1)
#: 画面に対する大きさと、中身が収まる大きさ（字の大きさの何倍か）。大きい方にする。立ち絵が無いときは幅を詰める。
WIDTH, WIDTH_PLAIN, HEIGHT = (0.50, 42), (0.32, 26), (0.50, 28)
#: 並べる状態の数。
STATUS_MAX = 4


def _share(app, need, full):
    share, letters = need
    return min(0.95, max(share, letters * panels.Kit(app).base / float(full or 1)))


def text_top(app):
    """本文の枠の上端の高さ（画面の下から）。引けなければ 0。"""
    widget = frames.attr(ui.find_hud(app), "text_display", None)
    while widget is not None and not ui.is_scroller(widget):
        above = frames.attr(widget, "parent", None)
        widget = None if above is widget or above is frames.MISSING else above
    return widget.to_window(widget.x, widget.top)[1] if widget is not None else 0


def center_above(bottom, full, height):
    """高さ `height` の画面を `bottom` から上の真ん中に置くときの中心。収まらなければ上端に寄せる。"""
    return full - height / 2.0 if full - bottom < height else (bottom + full) / 2.0


def _raise(app, view, log_exc):
    """本文にかからない高さに置く。Kivy は開いた画面を中央に戻し続けるので、その結び付けを外す。"""
    def place(*_a):
        try:
            window = view.get_parent_window()
            if window is not None:
                view.center = window.width / 2.0, center_above(text_top(app), window.height, view.height)
        except Exception:
            if log_exc is not None:
                log_exc("party click menu: cannot move the menu above the text")

    for name in ("center", "size"):
        view.funbind(name, view._align_center)
    view.bind(size=place)
    place()


def _button(kit, text, fill, press):
    box = panels.press_box(orientation="horizontal", size_hint_y=None, height=kit.base * panels.NAME * 2.2)
    kit.framed(box, fill=fill)
    label = kit.line(text, panels.NAME, halign="center")
    label.size_hint_y = 1
    box.add_widget(label)
    box.bind(on_release=lambda *_a: press())
    return box


def _condition(kit, character):
    """体力・状態・関係の札。"""
    card = kit.card()
    points = npcs.hit_points(character)
    if points is not None:
        ratio = points[0] / points[1]
        color = RED if ratio <= 0.3 else YELLOW if ratio <= 0.6 else GREEN
        card.add_widget(kit.meter(ratio, color, left=t(HP), right="{}/{}".format(*points)))
    names = npcs.status_names(character)[:STATUS_MAX]
    card.add_widget(kit.labeled(t(STATUS), t(JOIN).join(names) or t(HEALTHY), YELLOW if names else GREEN))
    affinity = npcs.affinity_value(character)
    words = ([] if affinity is None else [t(AFFINITY, value=affinity)]) + npcs.relationship_marks(character)
    if words:
        card.add_widget(kit.labeled(t(RELATION), t(JOIN).join(words)))
    return card


def open_menu(app, character, portrait, choose, on_dismiss, *, sheet=False, log_exc=None):
    """メニューを開いて返す。選んだら `choose(ボタンの文)` を1回だけ呼ぶ。`sheet` が真なら「ステータスを見る」も出す。"""
    image = panels.image(portrait, nearest=False) if portrait and panels.has_image(portrait) else None
    chosen = []

    def once(what):
        if not chosen:                      # 閉じる動きの間に、もう一度押せてしまう
            chosen.append(what)
            choose(what)

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        row = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        if image is not None:
            frame = kit.framed(BoxLayout(size_hint_x=0.6, padding=kit.px(6)), fill=(0.04, 0.04, 0.06, 1))
            frame.add_widget(image)
            row.add_widget(frame)
        side = BoxLayout(orientation="vertical", spacing=kit.px(8))
        side.add_widget(_condition(kit, character))
        side.add_widget(Widget())
        side.add_widget(_button(kit, t(TALK), TALK_FILL, lambda: once(TALK)))
        side.add_widget(_button(kit, t(WATCH), WATCH_FILL, lambda: once(WATCH)))
        side.add_widget(kit.label(t(WATCH_NOTE), panels.TICK, panels.DIM, halign="center"))
        if sheet:
            side.add_widget(_button(kit, t(STATUS_SHEET), SHEET_FILL, lambda: once(STATUS_SHEET)))
        side.add_widget(_button(kit, t(CLOSE), CLOSE_FILL, lambda: view.dismiss()))
        row.add_widget(side)
        return row

    level, (width, height) = getattr(character, "experience_level", None), ui.window_size() or (0, 0)
    view = panels.open_window(app, getattr(character, "name", None) or "", build,
                              subtitle="Lv.{}".format(level) if level is not None else "",
                              subtitle_inline=True, on_dismiss=on_dismiss, log_exc=log_exc,
                              size_hint=(_share(app, WIDTH if image is not None else WIDTH_PLAIN, width),
                                         _share(app, HEIGHT, height)))
    _raise(app, view, log_exc)
    return view
