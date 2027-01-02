# -*- coding: utf-8 -*-
"""仲間のカードを押したときのメニュー。左に立ち絵、右に体力・レベル・状態・関係と、押せるボタン。

字の大きさと項目の札は、ステータスの画面（`window.py`）と同じ物を使う。

Kivy は関数の中で import する（TECH.md §3.3.17）。
"""
from instantale_modloader import frames, i18n, panels, ui

from . import sheet as contents, window

t = i18n.translator(__file__)

TALK = i18n.mark("話しかける")
WATCH = i18n.mark("様子を見る")
STATUS_SHEET = i18n.mark("ステータスを見る")
WATCH_NOTE = i18n.mark("気づかれないように、離れた所から眺める")

TALK_FILL, WATCH_FILL = (0.20, 0.34, 0.24, 1), (0.18, 0.26, 0.36, 1)
SHEET_FILL = (0.32, 0.27, 0.14, 1)
#: 画面に対する大きさと、中身が収まる大きさ（左下の欄の字の何倍か）。大きい方にする。立ち絵が無いときは幅を詰める。
WIDTH, WIDTH_PLAIN, HEIGHT = (0.54, 46), (0.36, 30), (0.50, 28)
#: ボタンの高さ（字の大きさの何倍か）。
BUTTON = 1.9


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
            screen = view.get_parent_window()
            if screen is not None:
                view.center = screen.width / 2.0, center_above(text_top(app), screen.height, view.height)
        except Exception:
            if log_exc is not None:
                log_exc("companion menu: cannot move the menu above the text")

    for name in ("center", "size"):
        view.funbind(name, view._align_center)
    view.bind(size=place)
    place()


def _button(kit, text, fill, press):
    box = panels.press_box(orientation="horizontal", size_hint_y=None, height=kit.base * BUTTON)
    kit.framed(box, fill=fill)
    box.add_widget(kit.line(text, height=box.height, halign="center"))
    box.bind(on_release=lambda *_a: press())
    return box


def open_menu(app, character, portrait, choose, on_dismiss, *, sheet=False, log_exc=None):
    """メニューを開いて返す。選んだら `choose(ボタンの文)` を1回だけ呼ぶ。`sheet` が真なら「ステータスを見る」も出す。"""
    image = panels.image(portrait, nearest=False) if portrait and panels.has_image(portrait) else None
    chosen = []

    def once(what):
        panels.hide_tip()
        if not chosen:                      # 閉じる動きの間に、もう一度押せてしまう
            chosen.append(what)
            choose(what)

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        kit.base *= window.TEXT_SCALE
        row = BoxLayout(orientation="horizontal", spacing=kit.px(18))
        if image is not None:
            frame = kit.framed(BoxLayout(size_hint_x=0.56, padding=kit.px(8)), fill=window.FRAME)
            frame.add_widget(image)
            row.add_widget(frame)
        side = BoxLayout(orientation="vertical", spacing=kit.px(10))
        card = kit.column()
        card.add_widget(window.summary(kit, contents.brief(app, character)))
        side.add_widget(kit.scroller(card))         # 状態が多くて入りきらなければスクロールする
        side.add_widget(_button(kit, t(TALK), TALK_FILL, lambda: once(TALK)))
        watch = _button(kit, t(WATCH), WATCH_FILL, lambda: once(WATCH))
        panels.hover_tip(kit, watch, lambda: panels.markup([(t(WATCH_NOTE), None)]))
        side.add_widget(watch)
        if sheet:
            side.add_widget(_button(kit, t(STATUS_SHEET), SHEET_FILL, lambda: once(STATUS_SHEET)))
        row.add_widget(side)
        return row

    def closed():
        panels.hide_tip()
        on_dismiss()

    width, height = ui.window_size() or (0, 0)
    view = panels.open_window(app, getattr(character, "name", None) or "", build,
                              on_dismiss=closed, log_exc=log_exc,
                              size_hint=(_share(app, WIDTH if image is not None else WIDTH_PLAIN, width),
                                         _share(app, HEIGHT, height)))
    _raise(app, view, log_exc)
    return view
