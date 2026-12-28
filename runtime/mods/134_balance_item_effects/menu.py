# -*- coding: utf-8 -*-
"""品の右クリックの popup に「仲間」を挟み、押したら横に「〇〇に使う」を並べる。

ゲームの popup（`ItemPopupMenu`）は、`use_button`（消費）と `discard_button`（捨てる）を縦に並べた部品。
「消費」のすぐ下に「仲間」を入れ、「捨てる」を1段下げる。
「仲間」は popup の子にするので、popup が閉じれば一緒に消える。
横の並びは、品の説明の箱より上に描くため `Window` に直接置き、popup が閉じたら片付ける。
タイトルへ戻るなど、HUD ごと画面から外れたときは popup の親が変わらないので、開いている間だけ画面に在るかを見る（`WATCH` 秒ごと）。
注入し直されたときも、同じ見張りが閉じる。

ゲームは `Window` の `on_touch_down`（`on_global_touch`）で、popup の矩形の外を押されると、ボタンへ届く前に popup を消す。
そのため popup の矩形を3段分に広げて「捨てる」を中に収め、横の並びの押下は、先に呼ばれる自分のハンドラで受けて止める。
"""
from instantale_modloader import panels, ui

#: popup に付ける印。同じ popup に2度足さない。
MARK_ATTR = "_instantale_134_ally_button"
#: 名前のボタンの左右の余白（両側の合計）。
PADDING = 28
#: 横の並びを開いている間の「仲間」の地の色。
OPEN_COLOR = (0.23, 0.21, 0.19, 0.95)
WATCH = 0.1


def rows_below(top, height, count, floor=0.0):
    """`top` を上端に `count` 段並べたときの各段の下端。`floor` より下へ出る分は全体を上げる。"""
    lift = max(0.0, floor - (top - height * count))
    return [top - height * (index + 1) + lift for index in range(count)]


def side_x(left, right, width, window_width):
    """横の並びの左端。右に入らなければ popup の左側へ出す。"""
    if right + width <= window_width or left - width < 0:
        return right
    return left - width


class Menu(object):
    """`choices(widget)` は `[(文字, 押したときの関数)]`。空なら何も足さない。"""

    def __init__(self, screen, label, choices):
        self.screen = screen
        self.label, self.choices = label, choices
        self.side = {"buttons": [], "opener": None, "color": None, "unbind": None}

    def decorate(self, widget):
        """出ている popup に「仲間」を足す。足したら True。「消費」の無い品・画面に出ていない popup では何もしない。"""
        popup = getattr(widget, "popup_menu", None)
        use, discard = getattr(popup, "use_button", None), getattr(popup, "discard_button", None)
        if popup is None or popup.parent is None or getattr(popup, MARK_ATTR, None) is not None:
            return False
        if use is None or use.parent is not popup or discard is None or discard.parent is not popup:
            return False
        if not self.choices(widget):
            return False
        ally = ui.popup_button(self.label(), use)
        floor = use.y - use.to_window(use.x, use.y)[1]          # 画面の下端（popup の座標）
        rows = rows_below(use.top, use.height, 3, floor)
        x, size = use.x, tuple(use.size)
        for button, y in zip((use, ally, discard), rows):
            button.size_hint, button.pos_hint = (None, None), {}
            button.size, button.pos = size, (x, y)
        popup.size_hint, popup.pos_hint = (None, None), {}
        popup.pos, popup.size = (popup.x, rows[-1]), (popup.width, rows[0] + size[1] - rows[-1])
        popup.add_widget(ally)
        setattr(popup, MARK_ATTR, ally)
        ally.bind(on_press=lambda _button: self.toggle(widget, ally))
        popup.bind(parent=lambda _popup, parent: self.close() if parent is None else None)
        return True

    def toggle(self, widget, ally):
        if self.side["opener"] is ally:
            self.close()
            return
        self.close()
        self.open(widget, ally)

    def open(self, widget, ally):
        from kivy.clock import Clock
        from kivy.core.window import Window
        entries = self.choices(widget)
        if not entries:
            return
        buttons = [ui.popup_button(text, ally) for text, _press in entries]
        width = max([float(ally.width)] + [panels.measure(button)[0] + PADDING for button in buttons])
        left, bottom = ally.to_window(ally.x, ally.y)
        x = side_x(left, left + ally.width, width, Window.width)
        for button, (_text, press), y in zip(buttons, entries,
                                             rows_below(bottom + ally.height, ally.height, len(buttons))):
            button.size, button.pos = (width, ally.height), (x, y)
            button.bind(on_press=lambda _button, press=press: self.pick(press))
            Window.add_widget(button)

        def touched(_window, touch):
            """後から付けたハンドラが先に呼ばれる。True を返すと、ゲームの `on_global_touch` には届かない。"""
            for button in buttons:
                if button.collide_point(*touch.pos):
                    button.dispatch("on_touch_down", touch)
                    return True
            if not ally.collide_point(*ally.to_widget(*touch.pos)):
                self.screen.schedule(self.close)
            return False

        Window.bind(on_touch_down=touched)
        self.side.update(buttons=buttons, opener=ally, color=tuple(ally.background_color),
                         unbind=lambda: Window.unbind(on_touch_down=touched))
        ally.background_color = OPEN_COLOR

        def watch(_dt):
            if self.side["opener"] is not ally:
                return False
            if ally.get_root_window() is None or self.screen.ctx.superseded():
                self.close()
                return False
            return True

        Clock.schedule_interval(watch, WATCH)

    def pick(self, press):
        self.close()
        self.screen.guarded(press)

    def close(self):
        """横の並びを片付ける。開いていなければ何もしない。"""
        side, self.side = self.side, {"buttons": [], "opener": None, "color": None, "unbind": None}
        if side["unbind"] is not None:
            side["unbind"]()
        for button in side["buttons"]:
            if button.parent is not None:
                button.parent.remove_widget(button)
        if side["opener"] is not None:
            side["opener"].background_color = side["color"]
