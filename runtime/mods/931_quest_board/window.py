# -*- coding: utf-8 -*-
"""依頼掲示板の画面を描く。中身（辞書）は入口（`quest_board.py`）が組む。

    win = window.BoardWindow(app, model, handlers, title=…, on_dismiss=fn)
    win.render(model)          # 描き直す

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）。

- 左: 依頼の貼り紙（横長で縦に並ぶ。行き先の絵、題、行き先、札、難易度、報酬）。最後に、依頼を探す点線の枠
  （探している間は、貼り紙と同じ大きさの「依頼を生成中…」になる）
- 右: 選んだ依頼の中身（行き先の絵、依頼文、依頼人の言葉、難易度、報酬）と、「受ける」のボタン

左右の絵は縦横比をそろえ、同じ範囲を見せる（`BoardWindow.fit`）。

`handlers` は押したときの関数の辞書: `select(依頼の鍵)`・`accept(依頼の鍵)`・`press(ボタンの番号)`。

中身の文は入口で訳してある。ここで訳すのは、この画面が自分で書く見出しだけ（TECH.md §5.17）。
Kivy は関数の中でだけ読む。
"""
from instantale_modloader import i18n, panels

from . import pictures, rules

t = i18n.translator(__file__)

GOLD = (0.87, 0.75, 0.35, 1)
GREEN = (0.45, 0.78, 0.47, 1)
RED = (0.86, 0.45, 0.40, 1)
NOTE = (0.78, 0.59, 0.56, 1)
TONES = {"gain": GREEN, "loss": RED, "gold": GOLD}
CARD = (0.095, 0.095, 0.12, 1)
PAPER = (0.08, 0.087, 0.095, 1)
TAG_FILL = (0.05, 0.05, 0.065, 1)
DANGER_TONES = {rules.EASY: GREEN, rules.EVEN: GOLD, rules.HARD: (0.90, 0.60, 0.38, 1), rules.DEADLY: RED}
SIZE_HINT = (0.84, 0.84)
#: 左と右の幅の比と、貼り紙の間。
COLUMNS = (870, 669)
GAP = 14
#: 貼り紙の右に空ける、スクロールの棒の幅。
BAR_ROOM = 12
#: 一度に見せる貼り紙の枚数（足りなければスクロール）、貼り紙の高さの下限（字の大きさの倍数）、題の行数。
ROWS, CARD_MIN, TITLE_LINES = 4, 8.5, 2
#: 絵の縦横比（幅 ÷ 高さ）と、右の絵の高さの上限（欄の高さに対する割合）。
PICTURE_RATIO, HERO_MAX = 2.7, 0.42
#: 貼り紙の字の欄の左右の余白と、幅の下限（字の大きさの倍数）。狭い画面では、絵の左右を切って字の欄を空ける。
WORDS_PAD, WORDS_MIN = 18, 15
PICTURE_SHADE = 0.9

HEAD_CLIENT = i18n.mark("依頼人")
HEAD_PLACE = i18n.mark("行き先")
HEAD_DIFFICULTY = i18n.mark("難易度")
HEAD_REWARD = i18n.mark("報酬")
HEAD_STAMINA = i18n.mark("スタミナ")
DIFFICULTY_TEXT = i18n.mark("難易度 {value}")
SAME_LEVEL = i18n.mark("主人公のレベルと同じ")
ABOVE_LEVEL = i18n.mark("主人公のレベル {level} より {gap} 高い")
BELOW_LEVEL = i18n.mark("主人公のレベル {level} より {gap} 低い")
QUOTE = i18n.mark("「{text}」")
DRAWING_TEXT = i18n.mark("画像生成中…")
MAKING_TEXT = i18n.mark("依頼を生成中…")
#: 生成中の枠の点を動かす間隔（秒）。
MAKING_STEP = 0.5
NO_PICTURE_TEXT = i18n.mark("画像なし")
EMPTY_TEXT = i18n.mark("いまは依頼が貼られていない。")
DANGER_NAMES = {rules.EASY: i18n.mark("易しい"), rules.EVEN: i18n.mark("互角"),
                rules.HARD: i18n.mark("手ごわい"), rules.DEADLY: i18n.mark("危険")}

_CLASSES = {}


def _classes():
    """Kivy の部品の派生（読むのは1回）。"""
    if not _CLASSES:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout

        class BoardPressBox(ButtonBehavior, BoxLayout):
            pass

        _CLASSES["press"] = BoardPressBox
    return _CLASSES


def _fill(widget, color):
    from kivy.graphics import Color, Rectangle
    with widget.canvas.before:
        Color(*color)
        rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(rect, "pos", v), size=lambda w, v: setattr(rect, "size", v))
    return widget


def _line(kit, text, scale, color, halign="left", height=None):
    """1行の字（幅は親に合わせ、はみ出したら切る）。"""
    from kivy.uix.label import Label
    label = kit._font(Label(text=text or "", color=color, font_size=kit.base * scale, halign=halign, valign="middle",
                            size_hint_y=None, height=height or kit.base * scale * 1.5, shorten=True,
                            shorten_from="right"))
    label.bind(size=lambda w, value: setattr(w, "text_size", value))
    return label


def _fit(kit, text, scale, color, height=None):
    """幅が字に合う1行の字（切らない）。"""
    label = _line(kit, text, scale, color, height=height)
    label.shorten = False
    label.texture_update()
    label.size_hint_x = None
    label.width = label.texture_size[0] + kit.px(2)
    return label


def _row(height, spacing=0):
    from kivy.uix.boxlayout import BoxLayout
    return BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=spacing)


def _middle(widget):
    """部品の真ん中。`center_x` / `center_y` は、大きさが変わった合図の中ではまだ前の値のことがある（実機で印が上へずれた）。"""
    return widget.x + widget.width / 2.0, widget.y + widget.height / 2.0


def _divider(kit):
    from kivy.uix.widget import Widget
    return _fill(Widget(size_hint_y=None, height=max(1, int(round(kit.px(1))))), panels.FAINT)


def _space(kit, height):
    from kivy.uix.widget import Widget
    return Widget(size_hint_y=None, height=kit.px(height))


class BoardWindow(object):
    """依頼掲示板の画面を1枚持つ。`render` で中身を描き直す。"""

    def __init__(self, app, model, handlers, *, title, on_dismiss):
        self.on = handlers
        self.kit = None
        self.body = None
        self.notice_box = None
        self.state_label = None
        self.scroll = self.words = None
        self.key = None                     # 右に出している依頼
        self.making = False                 # 依頼を生成中か
        self.shelf = pictures.Shelf()
        self.framed = {"cards": [], "left": [], "tags": [], "hero": None}   # 大きさを `fit` が決める部品
        ready = []
        self.view = panels.open_window(app, title, self.build_root, subtitle=model.get("subtitle") or "",
                                       on_dismiss=lambda: on_dismiss() if ready else None,
                                       size_hint=SIZE_HINT, subtitle_inline=True)
        try:
            self.add_state()
            self.render(model)
        except Exception:
            self.view.dismiss()         # 空の画面を残さない。閉じた知らせは出さず、ゲームの選択肢に任せる
            raise
        ready.append(True)

    def dismiss(self):
        self.view.dismiss()

    def add_state(self):
        """見出しの右、閉じるボタンの左に、レベルとスタミナを置く。"""
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        head = self.view.children[0].children[-1]
        holder = AnchorLayout(anchor_x="right", anchor_y="center", padding=(0, 0, kit.px(18), 0))
        self.state_label = kit.label("", panels.NAME, wrap=False, use_markup=True)
        holder.add_widget(self.state_label)
        head.add_widget(holder, index=1)

    def build_root(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        root = BoxLayout(orientation="vertical", spacing=kit.px(10))
        self.notice_box = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
        self.body = BoxLayout(orientation="horizontal", spacing=kit.px(GAP + 8))
        self.body.bind(size=lambda *_a: self.fit())
        root.add_widget(self.notice_box)
        root.add_widget(self.body)
        return root

    def render(self, model):
        left_at = self.scroll.scroll_y if self.scroll is not None else 1
        key = next((quest["key"] for quest in model["quests"] if quest.get("selected")), None)
        right_at = self.words.scroll_y if self.words is not None and key == self.key else 1
        self.key, self.words = key, None
        self.framed = {"cards": [], "left": [], "tags": [], "hero": None}
        pieces = []
        for name, value, tone in model.get("state") or ():
            pieces += [("    " + name + " ", panels.DIM), (value, TONES.get(tone))]
        self.state_label.text = panels.markup(pieces)
        self.notices(model.get("notices") or ())
        self.body.clear_widgets()
        left, right = self.left(model), self.right(model)
        left.size_hint_x, right.size_hint_x = (share / float(sum(COLUMNS)) for share in COLUMNS)
        self.body.add_widget(left)
        self.body.add_widget(right)
        self.scroll = left
        self.fit()
        making = any(info.get("making") for info in model["others"])
        left.scroll_y = left_at
        if making and not self.making:
            self.to_last(left)
        self.making = making
        if self.words is not None:
            self.words.scroll_y = right_at

    def to_last(self, scroll):
        """左の欄を最後（生成中の枠）まで送る。欄に収まっているときは動かさない（送ると下へ寄る）。"""
        from kivy.clock import Clock

        def move(_dt):                      # 貼り紙の並びの高さは次のフレームで決まる
            if scroll.children and scroll.children[0].height > scroll.height:
                scroll.scroll_y = 0
        Clock.schedule_once(move, 0)

    def fit(self):
        """貼り紙の高さと、左右の絵の大きさを決める。左右の絵は同じ縦横比にする。"""
        kit, (width, height) = self.kit, self.body.size
        if width <= 0 or height <= 0:
            return
        left, right = ((width - self.body.spacing) * share / float(sum(COLUMNS)) for share in COLUMNS)
        card = max(kit.base * CARD_MIN, (height - kit.px(GAP) * (ROWS - 1)) / float(ROWS))
        room = left - kit.px(BAR_ROOM + WORDS_PAD * 2)
        picture = min(card * PICTURE_RATIO, room - kit.base * WORDS_MIN)
        for widget in self.framed["cards"]:
            widget.height = card
        for widget in self.framed["left"]:
            widget.width = picture
        for box, label, natural, inside in self.framed["tags"]:     # 札は欄の幅で切る
            label.width = min(natural, (right - kit.px(22 * 2) if inside else room - picture) - kit.px(16))
            box.width = label.width + kit.px(16)
        if self.framed["hero"] is not None:
            self.framed["hero"].height = min(right * card / picture, height * HERO_MAX)

    def notices(self, lines):
        """掲示板を開いたときに本文へ出た知らせ（画面の下に隠れるので、ここにも出す）。"""
        kit, box = self.kit, self.notice_box
        box.clear_widgets()
        for text in lines:
            box.add_widget(_line(kit, text, panels.BODY, panels.TEXT))
        box.height = sum(child.height for child in box.children)

    # ------------------------------------------------------------ 左: 貼り紙
    def left(self, model):
        kit = self.kit
        column = kit.column(GAP)
        column.padding = (0, 0, kit.px(BAR_ROOM), 0)
        for info in model["quests"]:
            card = self.notice(info)
            self.framed["cards"].append(card)
            column.add_widget(card)
        for info in model["others"]:
            column.add_widget(self.waiting() if info.get("making") else self.other(info))
        return kit.scroller(column)

    def picture(self, info, scale):
        """行き先の絵。無ければ、描いている途中か無いかを字で出す。"""
        from kivy.uix.boxlayout import BoxLayout
        got = self.shelf.cover(info["picture"], PICTURE_SHADE) if info.get("picture") else None
        if got is None:
            got = _fill(BoxLayout(), PAPER)
            note = _line(self.kit, t(DRAWING_TEXT if info.get("drawing") else NO_PICTURE_TEXT), scale, panels.DIM,
                         halign="center")
            note.size_hint_y = 1
            got.add_widget(note)
        return got

    def notice(self, info):
        """依頼の貼り紙1枚。左に絵、右に題と条件。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        box = _fill(_classes()["press"](orientation="horizontal", size_hint_y=None), CARD)
        picture = self.picture(info, panels.META)
        picture.size_hint_x = None
        self.framed["left"].append(picture)
        words = BoxLayout(orientation="vertical", padding=(kit.px(WORDS_PAD), kit.px(12), kit.px(WORDS_PAD), kit.px(8)))
        title = kit.label(info["title"], panels.BODY, panels.TEXT)
        title.max_lines = TITLE_LINES
        words.add_widget(title)
        words.add_widget(_line(kit, info.get("place") or "", panels.META, panels.DIM))
        words.add_widget(Widget())
        if info.get("tags"):
            tags = _row(kit.base * 1.5, kit.px(8))
            for text, tone in info["tags"]:
                tags.add_widget(self.tag(text, TONES.get(tone, panels.LINE)))
            tags.add_widget(Widget())
            words.add_widget(tags)
        low = _row(kit.base * 1.7, kit.px(10))
        if info.get("difficulty") is not None:
            low.add_widget(_fit(kit, t(DIFFICULTY_TEXT, value=info["difficulty"]), panels.META, panels.DIM,
                                height=low.height))
        if info.get("danger"):
            low.add_widget(_fit(kit, t(DANGER_NAMES[info["danger"]]), panels.META, DANGER_TONES[info["danger"]],
                                height=low.height))
        low.add_widget(Widget())
        if info.get("reward"):
            low.add_widget(_fit(kit, info["reward"], panels.NAME, GOLD, height=low.height))
        words.add_widget(low)
        box.add_widget(picture)
        box.add_widget(words)
        if info.get("selected"):
            panels.border(box, GOLD, 4)
        else:
            panels.border(box, panels.FAINT)
        box.bind(on_release=lambda *_a: self.on["select"](info["key"]))
        return box

    def tag(self, text, color, inside=False):
        """枠で囲んだ札。`inside` は右の詳細の中の札。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        label = _fit(kit, text, panels.TICK, color, height=kit.base * 1.5)
        label.shorten = True
        box = kit.framed(BoxLayout(size_hint=(None, None), padding=(kit.px(8), 0)), color=color, fill=TAG_FILL)
        box.add_widget(label)
        box.size = (label.width + kit.px(16), label.height)
        self.framed["tags"].append((box, label, label.width, inside))
        return box

    def other(self, info):
        """依頼ではないボタン（探すなど）。低い点線の枠の中に「＋」と文言。"""
        from kivy.uix.widget import Widget
        kit = self.kit
        box = _classes()["press"](orientation="horizontal", size_hint_y=None, height=kit.base * 3.6,
                                  spacing=kit.px(14))
        box.add_widget(Widget())
        if info.get("plus"):
            box.add_widget(self.plus())
        label = _fit(kit, info["text"], panels.BODY, panels.TEXT)
        label.size_hint_y = 1
        box.add_widget(label)
        box.add_widget(Widget())
        self.dashed(box, panels.FAINT)
        box.bind(on_release=lambda *_a: self.on["press"](info["index"]))
        return box

    def dashed(self, box, color):
        """点線の枠を引く。"""
        from kivy.graphics import Color, Line
        kit = self.kit
        with box.canvas.before:
            Color(*color)
            dashes = Line(width=1, dash_length=kit.px(10), dash_offset=kit.px(8))

        def place(*_args):
            x, y, w, h = (int(round(value)) for value in (box.x + 1, box.y + 1, box.width - 2, box.height - 2))
            dashes.points = [x, y, x + w, y, x + w, y + h, x, y + h, x, y]
        box.bind(pos=place, size=place)
        place()

    def waiting(self):
        """依頼を生成している間の枠。貼り紙1枚と同じ大きさで、新しい依頼はここに入る。止まって見えないよう、末尾の点を動かす。"""
        from kivy.clock import Clock
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        box = _fill(BoxLayout(orientation="horizontal", size_hint_y=None), PAPER)
        self.dashed(box, GOLD)
        self.framed["cards"].append(box)
        full = t(MAKING_TEXT)
        words = full.rstrip("….")
        label = _fit(kit, words + "...", panels.BODY, panels.TEXT)      # 幅は点3つで決め、動いても字がずれないようにする
        label.size_hint_y = 1
        label.text = words + "."
        for widget in (Widget(), label, Widget()):
            box.add_widget(widget)
        state = {"dots": 1}

        def step(_dt):
            if label.get_root_window() is None:
                return False                # 描き直したか閉じた
            state["dots"] = state["dots"] % 3 + 1
            label.text = words + "." * state["dots"]
            return True
        Clock.schedule_interval(step, MAKING_STEP)
        return box

    def plus(self):
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget
        arm, half = self.kit.px(13), self.kit.px(2)
        widget = Widget(size_hint_x=None, width=arm * 2)
        with widget.canvas:
            Color(*panels.LINE)
            bars = [Rectangle(size=(arm * 2, half * 2)), Rectangle(size=(half * 2, arm * 2))]

        def place(*_args):
            x, y = _middle(widget)
            bars[0].pos, bars[1].pos = (x - arm, y - half), (x - half, y - arm)
        widget.bind(pos=place, size=place)
        place()
        return widget

    # ------------------------------------------------------------ 右: 選んだ依頼
    def right(self, model):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        frame = kit.framed(BoxLayout(orientation="vertical"))
        info = next((quest for quest in model["quests"] if quest.get("selected")), None)
        if info is None:
            note = _line(kit, t(EMPTY_TEXT), panels.BODY, panels.DIM, halign="center")
            note.size_hint_y = 1
            frame.add_widget(note)
            return frame
        hero = self.picture(info, panels.BODY)
        hero.size_hint_y = None
        self.framed["hero"] = hero
        frame.add_widget(hero)
        frame.add_widget(_fill(_space(kit, panels.BORDER), panels.LINE))
        box = BoxLayout(orientation="vertical", padding=(kit.px(22), kit.px(14), kit.px(22 - BAR_ROOM), kit.px(20)),
                        spacing=kit.px(6))
        frame.add_widget(box)
        words = kit.column(8)
        words.padding = (0, 0, kit.px(BAR_ROOM), kit.px(6))
        words.add_widget(kit.label(info["title"], panels.NAME, panels.TEXT))
        if info.get("place"):
            words.add_widget(self.named(t(HEAD_PLACE), info["place"], panels.TEXT))
        if info.get("urgent"):
            words.add_widget(self.urgent(info["urgent"]))
        if info.get("summary"):
            words.add_widget(kit.label(info["summary"], panels.META, panels.TEXT))
        if info.get("client") or info.get("statements"):
            words.add_widget(_space(kit, 4))
            words.add_widget(_divider(kit))
            words.add_widget(_space(kit, 2))
        if info.get("client"):
            words.add_widget(self.named(t(HEAD_CLIENT), info["client"], GOLD))
        for text in info.get("statements") or ():
            words.add_widget(self.speech(rules.quoted(text, t(QUOTE))))
        self.words = kit.scroller(words)
        box.add_widget(self.words)
        low = kit.stack(6)
        low.padding = (0, 0, kit.px(BAR_ROOM), 0)
        low.add_widget(_divider(kit))
        if info.get("difficulty") is not None:
            low.add_widget(self.difficulty(info))
        low.add_widget(self.terms(info))
        for row in (info.get("rows") or ())[1:]:
            low.add_widget(self.more(row))
        for option in info.get("options") or ():
            low.add_widget(self.option(option))
        low.add_widget(_space(kit, 4))
        low.add_widget(self.button(model["accept"], lambda: self.on["accept"](info["key"]), off=model.get("busy")))
        box.add_widget(low)
        return frame

    def urgent(self, info):
        """街の出来事の札と、放っておくとどうなるか（同じ行に入らなければ次の行）。"""
        from kivy.uix.stacklayout import StackLayout
        kit = self.kit
        box = StackLayout(size_hint_y=None, spacing=(kit.px(14), kit.px(4)))
        box.bind(minimum_height=box.setter("height"))
        box.add_widget(self.tag(info["tag"], RED, inside=True))
        if info["note"]:
            box.add_widget(_fit(kit, info["note"], panels.META, NOTE, height=kit.base * 1.5))
        return box

    def named(self, head, value, color):
        """見出しと値の1行。"""
        kit = self.kit
        row = _row(kit.base * 1.4, kit.px(12))
        row.add_widget(_fit(kit, head, panels.META, panels.DIM, height=row.height))
        row.add_widget(_line(kit, value, panels.META, color, height=row.height))
        return row

    def speech(self, text):
        """依頼人の言葉。折り返した行は、始めの括弧の内側にそろえる。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        row = BoxLayout(orientation="horizontal", size_hint_y=None)
        mark = kit.label(text[:1], panels.META, panels.TEXT, wrap=False)
        mark.pos_hint = {"top": 1}
        label = kit.label(text[1:], panels.META, panels.TEXT)
        label.bind(height=lambda _w, value: setattr(row, "height", value))
        row.add_widget(mark)
        row.add_widget(label)
        return row

    def difficulty(self, info):
        """難易度と手ごわさ、主人公のレベルとの差。"""
        kit = self.kit
        row = _row(kit.base * 1.7, kit.px(12))
        row.add_widget(_fit(kit, t(HEAD_DIFFICULTY), panels.META, panels.DIM, height=row.height))
        row.add_widget(_fit(kit, "{}".format(info["difficulty"]), panels.NAME, panels.TEXT, height=row.height))
        if info.get("danger"):
            gap = info["difficulty"] - info["level"]
            why = SAME_LEVEL if not gap else ABOVE_LEVEL if gap > 0 else BELOW_LEVEL
            row.add_widget(_fit(kit, t(DANGER_NAMES[info["danger"]]), panels.BODY, DANGER_TONES[info["danger"]],
                                height=row.height))
            row.add_widget(_line(kit, t(why, level=info["level"], gap=abs(gap)), panels.META, panels.DIM,
                                 height=row.height))
        return row

    def terms(self, info):
        """報酬・減るスタミナと、MOD が足した最初の条件を1行に並べる。2つ目からの条件は下の行に出す（`more`）。"""
        from kivy.uix.widget import Widget
        kit = self.kit
        row = _row(kit.base * 1.7, kit.px(10))
        cells = []
        if info.get("reward"):
            cells.append((t(HEAD_REWARD), info["reward"], "gold"))
        if info.get("cost"):
            cells.append((t(HEAD_STAMINA), "-{}".format(info["cost"]), "loss"))
        for index, (head, value, tone) in enumerate(cells):
            if index:
                row.add_widget(Widget(size_hint_x=None, width=kit.px(22)))
            row.add_widget(_fit(kit, head, panels.META, panels.DIM, height=row.height))
            row.add_widget(_fit(kit, value, panels.NAME, TONES[tone], height=row.height))
        for head, value, tone in (info.get("rows") or ())[:1]:
            row.add_widget(_line(kit, head, panels.META, panels.DIM, halign="right", height=row.height))
            row.add_widget(_fit(kit, value, panels.NAME, TONES.get(tone, panels.TEXT), height=row.height))
        if not info.get("rows"):
            row.add_widget(Widget())
        return row

    def more(self, line):
        """MOD が足した2つ目からの条件の1行。値は上の行の最後の条件の下にそろう。"""
        kit, (head, value, tone) = self.kit, line
        row = _row(kit.base * 1.5, kit.px(10))
        row.add_widget(_line(kit, head, panels.META, panels.DIM, halign="right", height=row.height))
        row.add_widget(_fit(kit, value, panels.NAME, TONES.get(tone, panels.TEXT), height=row.height))
        return row

    def option(self, info):
        """受ける前に選べること。四角の印・文言・添え文・報酬から引く額の1行で、行のどこを押しても入れ切りできる。"""
        kit, on = self.kit, info["on"]
        box = _classes()["press"](orientation="horizontal", size_hint_y=None, height=kit.base * 2.3,
                                  padding=(kit.px(12), 0), spacing=kit.px(12))
        kit.framed(box, color=GOLD if on else panels.FAINT, fill=CARD)
        box.add_widget(self.mark(on))
        box.add_widget(_fit(kit, info["text"], panels.BODY, panels.TEXT, height=box.height))
        box.add_widget(_line(kit, info.get("note") or "", panels.META, panels.DIM, height=box.height))
        if info.get("fee"):
            box.add_widget(_fit(kit, info["fee"], panels.BODY, RED if on else panels.DIM, height=box.height))
        box.bind(on_release=lambda *_a: self.on["option"](info["press"]))
        return box

    def mark(self, on):
        """四角の印。入っていれば中にチェックを描く（字体に印の字が無くても出るように線で引く）。"""
        from kivy.graphics import Color, Line
        from kivy.uix.widget import Widget
        side, thick = self.kit.base * 0.95, max(1.0, self.kit.px(1))
        widget = Widget(size_hint_x=None, width=side)
        with widget.canvas:
            Color(*(GOLD if on else panels.DIM))
            frame, tick = Line(width=thick), Line(width=thick * 1.5)

        def place(*_args):
            x, y = int(widget.x), int(_middle(widget)[1] - side / 2.0)
            frame.rectangle = (x, y, side, side)
            if on:
                tick.points = [x + side * 0.22, y + side * 0.52, x + side * 0.43, y + side * 0.28,
                               x + side * 0.80, y + side * 0.76]
        widget.bind(pos=place, size=place)
        place()
        return widget

    def button(self, text, on_press, off=False):
        """枠のボタン。`off` なら押せない（依頼を生成している間）。"""
        kit = self.kit
        box = _classes()["press"](orientation="horizontal", size_hint_y=None, height=kit.base * 2.5,
                                  padding=(kit.px(6), 0))
        kit.framed(box, color=panels.FAINT if off else GOLD, fill=CARD)
        label = _line(kit, text, panels.NAME, panels.DIM if off else panels.TEXT, halign="center")
        label.size_hint_y = 1
        box.add_widget(label)
        if not off:
            box.bind(on_release=lambda *_a: on_press())
        return box
