# -*- coding: utf-8 -*-
"""引退の画面を描く。中身（辞書）は入口（`retirement_ending.py`）が組む。

    win = window.RetireWindow(app, model, handlers, title=…, on_dismiss=fn)

- 左: 主人公（顔・名前・年齢・これまで）と、共に生きる人の札（押すと入れ切り）
- 右: 生き方の候補（押すと文が入力欄に入る）と、自由に書ける入力欄
- 下: 引退すると戻れないことの断りと、「まだ続ける」「引退する」

`handlers` は `change(文, 選んだ人の id の集まり)`（書きかけを控える）と `retire(文, 選んだ人の id の集まり)`。
引退するのボタンは、入力欄が空の間は押せない。
開いている間は、クリックしなくても入力欄に打てる（`focus`）。
Kivy は関数の中でだけ読む。
"""
from instantale_modloader import i18n, panels, ui

from . import rules

t = i18n.translator(__file__)

GOLD = (0.87, 0.75, 0.35, 1)
RED = (0.88, 0.43, 0.39, 1)
CARD = (0.03, 0.027, 0.02, 1)
SIZE_HINT = (0.8, 0.86)
#: 左と右の幅の比。
COLUMNS = (470, 957)
#: 主人公の顔と、共に生きる人の札の顔の大きさ（字の大きさの倍数。幅・高さ）。
HERO_FACE, CARD_FACE = (8.6, 7.0), (5.0, 4.0)
#: 顔の絵を枠に合わせて切るとき、余る高さのうち上から捨てる割合（顔は絵の上の方にある）。
FACE_TOP = 0.25

ASK_TEXT = i18n.mark("残された人生を、どう生きる？")
HINT_TEXT = i18n.mark("望む生き方を自由に書く")
ODDS_TEXT = i18n.mark("望みどおりになるかは、これまでの人生しだい。")
WITH_TEXT = i18n.mark("共に生きる人")
ALONE_TEXT = i18n.mark("同行している人はいない。")
CHOSEN_TEXT = i18n.mark("一緒に")
WARNING_TEXT = i18n.mark("引退すると物語は終わり、この主人公のセーブは消える。")
STAY_TEXT = i18n.mark("まだ続ける")
RETIRE_TEXT = i18n.mark("引退する")
SENTENCE = i18n.mark("{text}。")
PRESETS = (i18n.mark("自由に生きる"), i18n.mark("平凡に暮らす"), i18n.mark("故郷へ帰る"),
           i18n.mark("店を開く"), i18n.mark("弟子を育てる"), i18n.mark("旅を続ける"))

_CLASSES = {}


def _press_box():
    """押せる箱（作るのは1回）。"""
    if not _CLASSES:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout

        class RetirePressBox(ButtonBehavior, BoxLayout):
            pass

        _CLASSES["press"] = RetirePressBox
    return _CLASSES["press"]


def _line(kit, text, scale, color, halign="left", height=None):
    """1行の字（幅は親に合わせ、はみ出したら切る）。"""
    from kivy.uix.label import Label
    label = kit._font(Label(text=text or "", color=color, font_size=kit.base * scale, halign=halign, valign="middle",
                            size_hint_y=None, height=height or kit.base * scale * 1.5, shorten=True,
                            shorten_from="right"))
    label.bind(size=lambda w, value: setattr(w, "text_size", value))
    return label


def _rule(kit, upright=False):
    """区切りの細い線。"""
    from kivy.graphics import Color, Rectangle
    from kivy.uix.widget import Widget
    thick = max(1, int(round(kit.px(1))))
    line = Widget(size_hint_x=None, width=thick) if upright else Widget(size_hint_y=None, height=thick)
    with line.canvas:
        Color(*panels.FAINT)
        rect = Rectangle(pos=line.pos, size=line.size)
    line.bind(pos=lambda _w, v: setattr(rect, "pos", v), size=lambda _w, v: setattr(rect, "size", v))
    return line


def _face(path):
    """枠いっぱいに敷く顔の絵。はみ出す分は切る。読めなければ None。"""
    if not path:
        return None
    from kivy.graphics import Color, Rectangle
    from kivy.uix.image import Image
    from kivy.uix.widget import Widget
    texture = Image(source=path).texture
    if texture is None or not texture.width or not texture.height:
        return None
    widget = Widget()
    with widget.canvas:
        Color(1, 1, 1, 1)
        rect = Rectangle()

    def place(*_args):
        rect.pos, rect.size = widget.pos, widget.size
        if widget.width <= 0 or widget.height <= 0:
            return
        scale = max(widget.width / float(texture.width), widget.height / float(texture.height))
        w, h = widget.width / scale, widget.height / scale
        rect.texture = texture.get_region((texture.width - w) / 2.0, (texture.height - h) * (1 - FACE_TOP), w, h)
    widget.bind(pos=place, size=place)
    place()
    return widget


def _typing():
    """いま文字を打ち込んでいる入力欄（裏のゲームの自由入力など）。無ければ None。"""
    from kivy.core.window import Window
    return next((node for node in ui.walk_widgets(Window)
                 if getattr(node, "focus", False) is True and hasattr(node, "insert_text")), None)


class RetireWindow(object):
    """引退の画面1枚。"""

    def __init__(self, app, model, handlers, *, title, on_dismiss):
        self.model, self.on = model, handlers
        self.kit = self.box = self.retire_holder = self.ready = None
        self.chosen = set(model.get("chosen") or ())
        self.cards = {}
        self.closed = False
        self.before = _typing()             # 閉じたら打つ先を返す入力欄

        def dismissed():
            self.closed = True
            self.box.focus = False          # 見えない欄に字を溜めない
            if self.before is not None and self.before.get_root_window() is not None:
                self.before.focus = True
            on_dismiss()
        self.view = panels.open_window(app, title, self.build, on_dismiss=dismissed, size_hint=SIZE_HINT)
        self.focus(end=True)

    def dismiss(self):
        self.view.dismiss()

    # ------------------------------------------------------------ 組み立て
    def build(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        root = BoxLayout(orientation="vertical", spacing=kit.px(14))
        body = BoxLayout(orientation="horizontal", spacing=kit.px(24))
        left, right = self.left(), self.right()
        left.size_hint_x, right.size_hint_x = (share / float(sum(COLUMNS)) for share in COLUMNS)
        for widget in (left, _rule(kit, upright=True), right):
            body.add_widget(widget)
        for widget in (_rule(kit), body, _rule(kit), self.foot()):
            root.add_widget(widget)
        self.changed()
        return root

    def left(self):
        from kivy.uix.boxlayout import BoxLayout
        kit, model = self.kit, self.model
        box = BoxLayout(orientation="vertical", spacing=kit.px(12))
        width, height = (kit.base * share for share in HERO_FACE)
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(18))
        face = _face(model.get("face"))
        if face is not None:
            face.size_hint_x, face.width = None, width
            head.add_widget(kit.framed(face))
        words = kit.stack(spacing=6)
        words.pos_hint = {"top": 1}
        words.add_widget(kit.label(model.get("name") or "", panels.NAME))
        for text in model.get("about") or ():
            words.add_widget(kit.label(text, panels.BODY))
        head.add_widget(words)
        box.add_widget(head)
        for name, value in model.get("facts") or ():
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.BODY * 1.6)
            label = _line(kit, name, panels.BODY, panels.DIM, height=row.height)
            label.size_hint_x = 0.36
            row.add_widget(label)
            data = _line(kit, value, panels.BODY, panels.TEXT, height=row.height)
            data.size_hint_x = 0.64
            row.add_widget(data)
            box.add_widget(row)
        box.add_widget(_line(kit, t(WITH_TEXT), panels.NAME, panels.TEXT, height=kit.base * panels.NAME * 1.8))
        column = kit.column(10)
        column.padding = (0, 0, kit.px(10), 0)
        for info in model.get("people") or ():
            column.add_widget(self.person(info))
        if not model.get("people"):
            column.add_widget(kit.label(t(ALONE_TEXT), panels.META, panels.DIM))
        box.add_widget(kit.scroller(column))
        return box

    def person(self, info):
        """共に生きる人の札の入れ物。押すたびに中身を描き直す。"""
        from kivy.uix.boxlayout import BoxLayout
        holder = BoxLayout(size_hint_y=None, height=self.kit.base * CARD_FACE[1])
        self.cards[info["id"]] = (holder, info, _face(info.get("face")))
        self.draw_person(info["id"])
        return holder

    def draw_person(self, key):
        from kivy.uix.boxlayout import BoxLayout
        kit, (holder, info, face) = self.kit, self.cards[key]
        on = key in self.chosen
        holder.clear_widgets()
        box = _press_box()(orientation="horizontal", spacing=kit.px(16), padding=(kit.px(3), kit.px(3), kit.px(16), kit.px(3)))
        if face is not None:
            if face.parent is not None:
                face.parent.remove_widget(face)
            face.size_hint_x, face.width = None, kit.base * CARD_FACE[0]
            box.add_widget(face)
        words = BoxLayout(orientation="vertical", padding=(0 if face is not None else kit.px(13), kit.px(6), 0, kit.px(6)))
        for text, scale, color in ((info["name"], panels.NAME, panels.TEXT), (info.get("feeling"), panels.META, panels.DIM)):
            if text:
                line = _line(kit, text, scale, color)
                line.size_hint_y = 1
                words.add_widget(line)
        box.add_widget(words)
        if on:
            mark = kit.label(t(CHOSEN_TEXT), panels.BODY, GOLD, wrap=False)
            mark.pos_hint = {"center_y": 0.5}
            box.add_widget(mark)
        kit.framed(box, color=GOLD if on else panels.FAINT, width=3 if on else panels.BORDER)
        box.bind(on_release=lambda *_a: self.choose(key))
        holder.add_widget(box)

    def right(self):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.stacklayout import StackLayout
        kit = self.kit
        box = BoxLayout(orientation="vertical", spacing=kit.px(14))
        box.add_widget(_line(kit, t(ASK_TEXT), panels.NAME, panels.TEXT))
        chips = StackLayout(orientation="lr-tb", size_hint_y=None, spacing=kit.px(12))
        chips.bind(minimum_height=chips.setter("height"))
        for text in PRESETS:
            chips.add_widget(self.chip(t(text)))
        box.add_widget(chips)
        box.add_widget(self.entry())
        box.add_widget(kit.label(t(ODDS_TEXT), panels.META, panels.DIM))
        return box

    def chip(self, text):
        """生き方の候補。押すと文が入力欄に入る。"""
        kit = self.kit
        box = self.button(text, lambda: self.preset(t(SENTENCE, text=text)), scale=panels.BODY)
        label = box.children[0]
        label.shorten = False
        label.texture_update()
        box.size_hint_x, box.width = None, label.texture_size[0] + kit.px(44)
        return box

    def entry(self):
        from kivy.uix.textinput import TextInput
        kit = self.kit
        self.box = kit._font(TextInput(
            text=self.model.get("text") or "", multiline=True, font_size=kit.base * panels.BODY,
            foreground_color=panels.TEXT, background_normal="", background_active="", background_color=CARD,
            cursor_color=panels.TEXT, hint_text=t(HINT_TEXT), hint_text_color=panels.FAINT,
            padding=(kit.px(18), kit.px(16)), line_spacing=kit.px(8), write_tab=False))
        self.box.bind(text=lambda *_a: self.changed())
        return kit.framed(self.box)

    def foot(self):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        height = kit.base * panels.NAME * 2.4
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(18))
        row.add_widget(_line(kit, t(WARNING_TEXT), panels.BODY, RED, height=height))
        stay = self.button(t(STAY_TEXT), self.dismiss, height=height)
        self.retire_holder = BoxLayout()
        for widget in (stay, self.retire_holder):
            widget.size_hint_x, widget.width = None, kit.base * 9.5
            row.add_widget(widget)
        return row

    def button(self, text, on_press, *, scale=panels.NAME, color=panels.LINE, word=panels.TEXT, height=None):
        """枠のボタン。`on_press` が None なら押せない（薄い字）。"""
        kit = self.kit
        box = _press_box()(orientation="horizontal", size_hint_y=None, height=height or kit.base * scale * 2.2)
        kit.framed(box, color=color if on_press else panels.FAINT, fill=CARD)
        label = _line(kit, text, scale, word if on_press else panels.DIM, halign="center")
        label.size_hint_y = 1
        box.add_widget(label)
        if on_press:
            box.bind(on_release=lambda *_a: on_press())
        return box

    # ------------------------------------------------------------ 押した・書いた
    def focus(self, end=False):
        """入力欄に打てるようにする。`end` なら文の終わりから。

        押した指を離すと、Kivy は押した処理の後で入力欄のフォーカスを外す。次のフレームで入れる。
        `114_ui_input_focus` は少し待ってからゲームの入力欄へ戻すが、ほかの欄に打っている間は戻さない。
        """
        from kivy.clock import Clock

        def take(_dt):
            if self.closed:
                return
            if end:
                self.box.cursor = self.box.get_cursor_from_index(len(self.box.text))
            self.box.focus = True
        Clock.schedule_once(take, 0)

    def changed(self):
        """書きかけを控え、「引退する」を押せるかを合わせる。"""
        ready = bool(rules.plain(self.box.text))
        if ready != self.ready:
            self.ready = ready
            self.retire_holder.clear_widgets()
            button = self.button(t(RETIRE_TEXT), self.retire if ready else None, color=GOLD, word=GOLD)
            button.size_hint_y = 1
            self.retire_holder.add_widget(button)
        self.on["change"](self.box.text, set(self.chosen))

    def preset(self, phrase):
        self.box.text = rules.with_preset(self.box.text, phrase)
        self.focus(end=True)

    def choose(self, key):
        self.chosen ^= {key}
        self.draw_person(key)
        self.changed()
        self.focus()

    def retire(self):
        self.before = None                  # この後は待機表示で塞がるので、打つ先を返さない
        self.on["retire"](self.box.text, set(self.chosen))
