# -*- coding: utf-8 -*-
"""MOD の窓（画面左下の一覧から開く状況の窓など）を、ゲームの画面と同じ作りで描く部品。TECH.md §3.3.17。

    window = panels.open_window(app, "勢力と情勢", build, subtitle="現在地　…", on_dismiss=…)
    #   build(kit) が本文のウィジェットを返す。kit が下の部品を持つ

見た目はゲームの画面に揃える: 黒地を細い白の枠で区切り、字はゲームの本文の字（HUD の `status_label` の
字体と大きさ）。字の大きさは4段（見出し・名前・本文・添え書き）、段階の色と目盛りで分ける。
`338_` の各地の出来事・`339_` の勢力と情勢・ローダの家と施設（`holdings`）の窓が同じ部品を使うので、1つを直せばほかも揃う。

Kivy はゲームの中でだけ読む（関数の中で import する）。
"""
import math
import os
import sys
import weakref

from . import frames, i18n, ui

#: 画面の文の訳（ローダの表 `lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

#: 見出しと中身の1行（`Kit.labeled`）の間の空き。
HEAD_GAP = i18n.mark("　")

BG =(0.06, 0.06, 0.08, 1)                # 不透明（0.96 では下の白い字が 4% 透けて読めた。2026-10-13 の実機）
#: 枠の色と太さ。ゲームの画面の枠（能力値の欄・本文の欄）は 2px の灰白（測ると 199,199,199）。
#: Kivy の `Line` は太さの指定と画面の px がずれた（1.2 で 1px、1.5 で 3px。2026-10-13 の実機）ので、
#: 枠は4辺を塗りの四角で引く。
LINE = (0.78, 0.78, 0.78, 1)
BORDER = 2
TEXT = (0.92, 0.92, 0.92, 1)
DIM = (0.55, 0.55, 0.55, 1)
FAINT = (0.37, 0.37, 0.37, 1)
QUOTE = (0.43, 0.43, 0.43, 1)
#: 強調の金（選んだもの・段階・報酬など）。
GOLD = (0.87, 0.75, 0.35, 1)
#: 項目名の枠（`Kit.chip`）の塗り。
CHIP_FILL = (0.16, 0.16, 0.18, 1)
#: 品のマス目（`cell_grid`）の塗りと枠。ゲームの所持品のマスに揃える。`CELL_SPILL` は、ゲームのマスに無い列の枠。
CELL_FILL = (0.015, 0.012, 0.012, 1)
CELL_LINE = (0.18, 0.18, 0.17, 1)
CELL_SPILL = (0.11, 0.11, 0.10, 1)
#: 所持品の1マス（画面の px）。ゲームのマスは拡縮を受けない。横縦の比が `NARROW_ASPECT` 未満（4:3 など）では小さいほう。
CELL_PX, CELL_PX_NARROW, NARROW_ASPECT = 64, 48, 1.6
#: 字の大きさ（ゲームの本文の大きさに掛ける）。
TITLE, NAME, BODY, META, TICK = 1.5, 1.25, 1.0, 0.85, 0.75
SIZE_HINT = (0.8, 0.86)
OPEN_SOUND = "Assets/sounds/sounds/ui/常時/アイコン_キャラシート.wav"


def hex_of(color):
    return "".join("{:02x}".format(int(round(v * 255))) for v in color[:3])


def markup(pieces, colors=None):
    """`[(文, 色の鍵 or 色 or None)]` を色つきの markup にする。鍵は `colors` で引く。"""
    from kivy.utils import escape_markup
    out = []
    for text, key in pieces:
        text = escape_markup(text)
        color = (colors or {}).get(key, key) if key is not None else None
        out.append(text if color is None else "[color={}]{}[/color]".format(hex_of(color), text))
    return "".join(out)


def border(widget, color=LINE, width=BORDER):
    """`widget` の内側の縁に、太さ `width` px の枠を4辺の塗りの四角で引く（中身の上に描く）。"""
    from kivy.graphics import Color, Rectangle
    with widget.canvas.after:
        Color(*color)
        sides = [Rectangle() for _ in range(4)]

    def redraw(*_args):
        t = max(1, int(round(ui.upx(width))))
        x, y, w, h = widget.x, widget.y, widget.width, widget.height
        for side, (pos, size) in zip(sides, (((x, y), (w, t)), ((x, y + h - t), (w, t)),
                                              ((x, y), (t, h)), ((x + w - t, y), (t, h)))):
            side.pos, side.size = pos, size

    widget.bind(pos=redraw, size=redraw)
    redraw()
    return widget


def fill(widget, color):
    """`widget` の下に塗りだけを敷く（枠は付けない）。`widget` を返す。"""
    from kivy.graphics import Color, Rectangle
    with widget.canvas.before:
        Color(*color)
        rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(rect, "pos", v), size=lambda w, v: setattr(rect, "size", v))
    return widget


#: `Kit.framed` の中では、引数の `fill`（塗りの色）と名前が重なる。
_paint_under = fill


class Kit:
    """窓の部品。字体と字の大きさは、作ったときの HUD から読む。"""

    def __init__(self, app):
        hud = ui.find_hud(app)
        status = frames.attr(hud, "status_label", None) if hud is not None else None
        name = frames.text_of(status, "font_name") if status is not None else None
        size = frames.attr(status, "font_size", None) if status is not None else None
        self.font_name = name if isinstance(name, str) and name else None
        self.base = float(size) if isinstance(size, (int, float)) else ui.upx(16)
        self.px = ui.upx

    def _font(self, widget):
        if self.font_name:
            widget.font_name = self.font_name
        return settle_soon(widget)

    def label(self, text, scale=BODY, color=TEXT, *, wrap=True, use_markup=False, halign="left"):
        """字。`wrap` なら幅に合わせて折り返し、高さは中身に合わせる。そうでなければ中身の大きさ。"""
        from kivy.uix.label import Label
        settle_soon()       # 字の描画の予約より先に並べる（字は作った時に描画を予約する）
        widget = self._font(Label(text=text, color=color, halign=halign, valign="top", markup=use_markup,
                                  font_size=self.base * scale))
        if wrap:
            widget.size_hint_y = None
            widget.bind(width=lambda w, value: setattr(w, "text_size", (value, None)),
                        texture_size=lambda w, value: setattr(w, "height", value[1]))
        else:
            widget.size_hint = (None, None)
            widget.bind(texture_size=lambda w, value: setattr(w, "size", value))
            if text:
                widget.size = measure(widget)       # 描かれるまで既定の 100 px のままだと、隣の字が仮の幅で描かれる
        return widget

    def line(self, text, scale=BODY, color=TEXT, *, halign="left", height=None, use_markup=False, fit=False):
        """1行の字。幅は親に合わせ、はみ出す分は末尾を「…」にして切る。高さは字の 1.5 倍（`height` で変えられる）。

        `fit` を真にすると幅を字に合わせ、切らない。`use_markup` は色分けする行だけで真にする
        （品や人物の名前に `[b]` などがあると、書式として消える）。
        """
        from kivy.uix.label import Label
        settle_soon()       # `label` と同じく、字の描画の予約より先に並べる
        widget = self._font(Label(text=text or "", color=color, font_size=self.base * scale, halign=halign,
                                  valign="middle", size_hint_y=None, height=height or self.base * scale * 1.5,
                                  shorten=not fit, shorten_from="right", markup=use_markup))
        widget.bind(size=lambda w, value: setattr(w, "text_size", value))
        if fit:
            widget.size_hint_x = None
            widget.width = measure(widget)[0] + self.px(2)
        return widget

    def rule(self, color=FAINT, *, upright=False):
        """区切りの細い線。横に引く。`upright` を真にすると縦に引く。"""
        from kivy.uix.widget import Widget
        thick = max(1, int(round(self.px(1))))
        widget = Widget(size_hint_x=None, width=thick) if upright else Widget(size_hint_y=None, height=thick)
        return settle_soon(fill(widget, color))

    def chip(self, text, width, height, color=DIM):
        """項目名の枠（薄い地に、字を真ん中に置く）。"""
        from kivy.uix.label import Label
        widget = self._font(Label(text=text or "", color=color, font_size=self.base * META, halign="center",
                                  valign="middle", size_hint=(None, None), size=(width, height)))
        widget.bind(size=lambda w, value: setattr(w, "text_size", value))
        return fill(widget, CHIP_FILL)

    def _extents(self, text, scale):
        """字の大きさ `scale` で1行に書いたときの `(幅, 高さ)`。テクスチャは作らない。"""
        from kivy.core.text import Label as CoreLabel
        options = {"font_size": self.base * scale}
        if self.font_name:
            options["font_name"] = self.font_name
        return CoreLabel(**options).get_extents(text)

    def text_width(self, text, scale=BODY, *, use_markup=False):
        """字の大きさ `scale` で1行に書いたときの幅（px）。"""
        if not text:
            return 0.0
        if not use_markup:
            return float(self._extents(text, scale)[0])
        options = {"font_name": self.font_name} if self.font_name else {}
        return measure_text(text, use_markup=True, font_size=self.base * scale, **options)[0]

    def line_height(self, scale=BODY):
        """字の大きさ `scale` の1行の高さ（px）。"""
        return float(self._extents("あ", scale)[1])

    def framed(self, widget, color=LINE, width=BORDER, fill=None):
        """枠（と塗り）を付ける。枠の太さは px（`border` と同じ）。"""
        if fill is not None:
            _paint_under(widget, fill)
        return settle_soon(border(widget, color, width))

    def column(self, spacing=10):
        """縦に積む入れ物（高さは中身に合わせる。スクロールの中に入れる）。"""
        from kivy.uix.gridlayout import GridLayout
        grid = GridLayout(cols=1, size_hint_y=None, spacing=self.px(spacing))
        grid.bind(minimum_height=grid.setter("height"))
        return settle_soon(grid)

    def stack(self, spacing=4, padding=0):
        from kivy.uix.boxlayout import BoxLayout
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=self.px(spacing),
                        padding=self.px(padding))
        box.bind(minimum_height=box.setter("height"))
        return settle_soon(box)

    def scroller(self, content):
        from kivy.uix.scrollview import ScrollView
        view = ScrollView(do_scroll_x=False, bar_width=self.px(6), scroll_type=["bars", "content"])
        view.add_widget(content)
        return settle_soon(view)

    def card(self, spacing=6, padding=14):
        """枠で囲んだ札（中身を縦に積む）。"""
        return self.framed(self.stack(spacing=spacing, padding=padding))

    def gauge(self, names, current, color, *, lit, colors=None):
        """目盛り。`names` は段の名前の並び、`current` は今の段の位置、`lit(i)` は薄く塗る段か。

        `colors` を渡すと段ごとにその色で塗る（途中で良い段から悪い段へ転じる出来事など）。
        """
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=self.px(30), spacing=self.px(6))
        base_color = color
        for index, name in enumerate(names):
            # 段ごとの色が足りない段は基本の色（前の段の色を引き継がない）
            color = colors[index] if colors is not None and index < len(colors) else base_color
            cell = BoxLayout(orientation="vertical", spacing=self.px(3))
            bar = Widget(size_hint_y=None, height=self.px(9))
            on = index == current
            dim = not on and lit(index)
            with bar.canvas:
                if on:
                    Color(*color)
                elif dim:
                    Color(color[0] * 0.45, color[1] * 0.45, color[2] * 0.45, 1)
                else:
                    Color(0.27, 0.27, 0.27, 1)
                shape = Rectangle(pos=bar.pos, size=bar.size) if (on or dim) else \
                    Line(rectangle=(bar.x, bar.y, bar.width, bar.height), width=1)

            def follow(w, _value, shape=shape):
                if isinstance(shape, Rectangle):
                    shape.pos, shape.size = w.pos, w.size
                else:
                    shape.rectangle = (w.x, w.y, w.width, w.height)

            bar.bind(pos=follow, size=follow)
            cell.add_widget(bar)
            tick = self.label(name, TICK, color if on else FAINT, halign="center")
            cell.add_widget(tick)
            row.add_widget(cell)
        return row

    def head(self, title, *, sub="", sub_scale=BODY, badge=None, caption="", wrap_sub=False):
        """札の上段。名前・添え（小さく）・右に見出しつきの段階の札。`badge` は (文字, 色)。

        `wrap_sub` が真なら、添えは名前と右の札の間の幅で折り返し、上段の高さは中身に合わせて伸びる
        （1行に収まる間は偽のときと同じ見た目。右の札の高さは1行のときのまま、上下の中ほどに置く）。
        偽（既定）なら添えは1行のまま伸び、長いと右の札に重なる。
        """
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label
        from kivy.uix.widget import Widget
        height = self.base * NAME * 1.6
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=self.px(12))
        parts = [self.label(title, NAME, wrap=False)]
        wrapped = None
        if sub:
            wrapped = self.label(sub, sub_scale, TEXT if sub_scale >= BODY else DIM, wrap=wrap_sub)
            parts.append(wrapped)
        for widget in parts:
            widget.pos_hint = {"center_y": 0.5}
            row.add_widget(widget)
        if wrap_sub and wrapped is not None:
            # 添えが残りの幅を取る（空きの Widget を置くと幅を半分ずつ分け合う）。行の高さは添えの高さに合わせる
            wrapped.bind(height=lambda _w, value: setattr(row, "height", max(height, value)))
        else:
            row.add_widget(Widget())
        if badge is not None:
            if caption:
                note = self.label(caption, TICK, DIM, wrap=False)
                note.pos_hint = {"center_y": 0.5}
                row.add_widget(note)
            text, color = badge
            if wrap_sub:
                mark = self._font(Label(text=text, color=color, font_size=self.base, size_hint=(None, None),
                                        width=self.px(92), height=height, pos_hint={"center_y": 0.5}))
            else:
                mark = self._font(Label(text=text, color=color, font_size=self.base, size_hint=(None, 1),
                                        width=self.px(92)))
            row.add_widget(self.framed(mark, color=color))
        return row

    def barred(self, content, color, width=3):
        """左に縦の帯を引いた行（噂の引用・注意の行）。`content` は高さが中身に合う字。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        line = BoxLayout(orientation="horizontal", size_hint_y=None, spacing=self.px(10))
        bar = Widget(size_hint_x=None, width=self.px(width))
        with bar.canvas:
            Color(*color)
            mark = Rectangle(pos=bar.pos, size=bar.size)
        bar.bind(pos=lambda w, v: setattr(mark, "pos", v), size=lambda w, v: setattr(mark, "size", v))
        content.bind(height=lambda w, value: setattr(line, "height", value))
        line.add_widget(bar)
        line.add_widget(content)
        return line

    def dated(self, when, content):
        """左に日付（一定の幅）、右に中身の行。日付は中身の1行目に揃える。"""
        from kivy.uix.boxlayout import BoxLayout
        row = BoxLayout(orientation="horizontal", size_hint_y=None, spacing=self.px(12))
        stamp = self.label(when, META, DIM)
        stamp.size_hint_x, stamp.width = None, self.base * META * 4.3    # 「999日前」が収まる幅
        stamp.pos_hint = {"top": 1}
        content.bind(height=lambda w, value: setattr(row, "height", value))
        row.add_widget(stamp)
        row.add_widget(content)
        return row

    def labeled(self, head, text, color=TEXT):
        """見出し（薄い字）と中身の1行。中身が長ければ折り返す。"""
        return self.label(markup([(head, DIM), (t(HEAD_GAP) + text, color)]), use_markup=True)

    def meter(self, ratio, color, left="", right=""):
        """割合の棒（0〜1）と、その下の左右の添え書き。期限や保管している売上のように段の無い量を出す。"""
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        ratio = max(0.0, min(1.0, float(ratio or 0)))
        box = self.stack(spacing=3)
        bar = Widget(size_hint_y=None, height=self.px(9))
        with bar.canvas:
            Color(0.27, 0.27, 0.27, 1)
            outline = Line(rectangle=(bar.x, bar.y, bar.width, bar.height), width=1)
            Color(*color)
            fill = Rectangle(pos=bar.pos, size=(0, 0))

        def follow(w, _value):
            outline.rectangle = (w.x, w.y, w.width, w.height)
            fill.pos, fill.size = w.pos, (w.width * ratio, w.height)

        bar.bind(pos=follow, size=follow)
        box.add_widget(bar)
        if left or right:
            ticks = BoxLayout(orientation="horizontal", size_hint_y=None, height=self.base * TICK * 1.5)
            for text in (left, None, right):
                if text is None:
                    ticks.add_widget(Widget())
                    continue
                tick = self.label(text, TICK, FAINT, wrap=False)
                tick.pos_hint = {"center_y": 0.5}
                ticks.add_widget(tick)
            box.add_widget(ticks)
        return box

    def flowing(self, widgets, spacing=10, gap=16):
        """左の列を上から埋め、入らない札から右の列へ。右の列にも入らなければ右の列だけスクロールする。

        札の高さは列の幅で決まり、2つの列は同じ幅なので、どちらの列に置いても高さは変わらない。
        高さが出そろってから（と、窓の大きさが変わるたびに）分け目を決め直す。
        1枚目は入らなくても左に置く（左の列もスクロールできる）。
        """
        from kivy.clock import Clock
        from kivy.uix.boxlayout import BoxLayout
        widgets = list(widgets)
        row = BoxLayout(orientation="horizontal", spacing=self.px(gap))
        columns = [self.column(spacing), self.column(spacing)]
        views = [self.scroller(column) for column in columns]
        for view in views:
            row.add_widget(view)
        for widget in widgets:
            columns[0].add_widget(widget)
        placed = {"split": len(widgets)}

        def place(*_args):
            room = views[0].height
            if room <= 0:
                return
            split = flow_split([w.height for w in widgets], room, self.px(spacing))
            if split == placed["split"]:
                return
            placed["split"] = split
            for column in columns:
                column.clear_widgets()
            for widget in widgets[:split]:
                columns[0].add_widget(widget)
            for widget in widgets[split:]:
                columns[1].add_widget(widget)

        trigger = Clock.create_trigger(place, 0)
        views[0].bind(height=trigger)
        for widget in widgets:
            widget.bind(height=trigger)
        trigger()
        return row

    def section(self, title, items, empty):
        """見出しつきの枠。中身はスクロールする。"""
        from kivy.uix.boxlayout import BoxLayout
        box = self.framed(BoxLayout(orientation="vertical", padding=self.px(14), spacing=self.px(8)))
        box.add_widget(self.label(title, NAME))
        content = self.column()
        for widget in items or [self.label(empty, META, DIM)]:
            content.add_widget(widget)
        box.add_widget(self.scroller(content))
        return box


def flow_split(heights, room, spacing):
    """左の列に入る札の数。左から順に積み、`room` を超える札から右へ回す（1枚目は必ず左）。"""
    used = 0
    for index, height in enumerate(heights):
        need = height + (spacing if index else 0)
        if index and used + need > room:
            return index
        used += need
    return len(heights)


#: 行の頭に置かない字（禁則処理）。句読点・閉じ括弧・小書きの仮名・長音など。
NO_LINE_START = "、。，．,.・：；:;？！?!ー～…‥」』）］｝〉》】〕)]}々ゝゞぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ％%"
#: 行の末に置かない字（開き括弧）。
NO_LINE_END = "「『（［｛〈《【〔([{"


def _head(tokens):
    """空白を飛ばした最初の字。無ければ空文字。"""
    for token in tokens:
        if not token.isspace():
            return token[0]
    return ""


def _tail(tokens):
    """空白を飛ばした最後の字。無ければ空文字。"""
    for token in reversed(tokens):
        if not token.isspace():
            return token[-1]
    return ""


def _breaks_badly(line, rest):
    """`line` で行を切ると、次の行の頭か `line` の末が禁則に触れるか。"""
    head, tail = _head(rest), _tail(line)
    return bool(head and head in NO_LINE_START) or bool(tail and tail in NO_LINE_END)


def _break_tokens(text):
    """改行してよい所で区切った字の並び。英数字の語はひと続き、空白は1つずつ、ほかの字は1字ずつ。"""
    out, word = [], ""
    for ch in text:
        if ch.isascii() and not ch.isspace():
            word += ch
            continue
        if word:
            out.append(word)
            word = ""
        out.append(ch)
    if word:
        out.append(word)
    return out


def break_lines(text, room, measure):
    """`text` を幅 `room` に収まる行に分ける（禁則処理つき）。`measure(文)` は字の幅。

    行の頭に句読点・閉じ括弧を、行の末に開き括弧を置かない。そうなる所では、前の行の末の字を次の行へ送る（追い出し）。
    「……！？」」のように続く句読点はまとめて、その前の字と一緒に送る。空白は飛ばして見る。
    送ると前の行が空になる・次の行が幅を超えるときは送らない（その所だけ禁則を諦める）。
    1語が幅より長ければ字の単位で切る。元の改行は残す。Kivy 抜きで検査できる。
    """
    lines = []
    for para in text.split("\n"):
        queue, line = _break_tokens(para), []
        while queue:
            token = queue.pop(0)
            if not line and token.isspace():
                continue                            # 行の頭の空白は捨てる
            if measure("".join(line + [token])) <= room:
                line.append(token)
                continue
            if len(token) > 1 and measure(token) > room:
                queue[:0] = list(token)             # 幅より長い語は字に分けて流し込む
                continue
            if not line:
                line.append(token)                  # 1字でも入らない幅。そのまま置く
                continue
            carry = []
            while len(line) > 1 and _breaks_badly(line, carry + [token]):
                carry.insert(0, line.pop())
            if carry and (_breaks_badly(line, carry + [token])
                          or measure("".join(carry + [token]).lstrip()) > room):
                line += carry                       # 送っても直らない・次の行が幅を超えるときは送らない
                carry = []
            lines.append("".join(line).rstrip())
            line = carry + [token]
            while line and line[0].isspace():
                line.pop(0)
        lines.append("".join(line).rstrip())
    return lines


def kinsoku(label):
    """折り返す字の部品（`Kit.label` など、`text_size` の幅で折り返す Label）の行を禁則処理をして組む。

    Kivy は空白の無い文を字の単位で折り返し、「。」や「」」が行の頭に来る。行を自前で組み、改行を入れて渡す。
    幅・字の大きさ・縁・文が変わるたびに組み直す（後から `text` を替えてもよい）。markup の部品には使わない（印まで幅に数える）。
    Kivy は字の縁（`outline_width`）の左右の分も行の幅に数えるので、同じ設定で測る。
    """
    from kivy.core.text import Label as CoreLabel
    state = {"plain": label.text, "made": None}

    def redo(*_args):
        if label.text != state["made"]:
            state["plain"] = label.text
        width = label.text_size[0] if label.text_size and label.text_size[0] else label.width
        pad = list(label.padding) if isinstance(label.padding, (list, tuple)) else [label.padding]
        room = width - ((pad[0] + pad[2]) if len(pad) == 4 else (pad[0] * 2 if pad else 0)) - 2
        if room <= 0 or not state["plain"]:
            return
        core = CoreLabel(font_name=label.font_name, font_size=label.font_size, outline_width=label.outline_width)
        state["made"] = "\n".join(break_lines(state["plain"], room, lambda text: core.get_extents(text)[0]))
        label.text = state["made"]
    label.bind(text_size=redo, width=redo, font_size=redo, outline_width=redo, text=redo)
    redo()
    return label


def measure_text(text, *, use_markup=False, **options):
    """文を描いたときの `(幅, 高さ)`（px）。部品もテクスチャも作らない。

    `options` は Kivy の字の設定（`font_name`・`font_size`・`bold`・`text_size`・`padding`・`line_height` など）。
    """
    if not text:
        return 0.0, 0.0
    if use_markup:
        from kivy.core.text.markup import MarkupLabel as Core
    else:
        from kivy.core.text import Label as Core
    width, height = Core(text=text, **options).render()
    return float(width), float(height)


def measure(label):
    """字の部品 `label` を今の設定で描いたときの `(幅, 高さ)`（px）。描かずに測る。

    Kivy の字は作ったときと設定を変えたときに描画を予約し、`texture_update()` を直接呼んでも予約は残る。
    大きさを知るためだけに `texture_update()` を呼ぶと、同じ字を2回描くことになる。
    測った後に枠（`text_size`）や字の大きさを変える部品に使う。変えない部品は `draw_now` のほうが速い。
    測れなければ、描いて `texture_size` を返す。
    """
    if not label.text:
        return 0.0, 0.0
    try:
        core = label._label
        core.resolve_font_name()
        width, height = core.render()
        return float(width), float(height)
    except Exception:
        label.texture_update()
        return tuple(label.texture_size)


def draw_now(label):
    """字の部品 `label` を今描き、残っている描画の予約を取り消す。描いた `(幅, 高さ)`（px）を返す。

    描いた大きさに部品を合わせ、その後は設定を変えない字（値札・目盛りなど）に使う。
    後から文や枠を変えれば、Kivy が描画を予約し直す。
    """
    label.texture_update()
    try:
        label._trigger_texture.cancel()
    except Exception:
        pass            # 予約が残っても、同じ字をもう一度描くだけ
    return tuple(label.texture_size)


_SETTLE_WARNED = []
#: `settle_soon` の控え。`trigger` は描画の前に1回だけ走る予約、`made` はそのフレームに作った部品（弱参照）。
_SOON = {"trigger": None, "made": []}
#: 親をたどる段数の上限（輪になった親子で止まらないことが無いように）。
_CHAIN_LIMIT = 200


def _place(node):
    """入れ物1つの中身を並べる。並べたら True。配置の関数を持たない部品と、失敗した入れ物は False。"""
    place = getattr(node, "do_layout", None)
    if not callable(place):
        place = getattr(node, "update_from_scroll", None)       # ScrollView は中身の幅をここで決める
    if not callable(place):
        return False
    try:
        place()
        return True
    except Exception:
        if not _SETTLE_WARNED:
            _SETTLE_WARNED.append(True)
            from . import log_exc
            log_exc("panels: could not settle a {} (left to the scheduled layout)".format(type(node).__name__))
        return False


def settle(widget):
    """画面に出ている `widget` から下の入れ物の配置を、次のフレームを待たずに外側から順に決める。並べた入れ物の数を返す。

    Kivy は入れ物の配置を予約して後から行うので、作ったばかりの入れ物は幅が既定の 100 のまま先に中身を並べ、
    折り返す字はその狭い幅で一度描かれてから、本当の幅で描き直される（長い文ほど縦に長い絵になって遅い）。
    外側から順に配置を済ませておくと、字の描画の予約は1つにまとまり、どの字も本当の幅で1回だけ描かれる。

    `Kit` で部品を作る画面は呼ばなくてよい（`settle_soon` が描画の前に呼ぶ）。`Kit` を使わずに字を作る画面が、
    開いた直後（`view.open()` の後）に画面を、開いたまま中身を組み直したら組み直した入れ物を渡す。
    画面に出ていない（ウィンドウに付いていない）部品には何もしない（外側の大きさが決まっていないので、
    並べても仮の幅のまま）。
    予約された配置はそのまま後で走る（同じ値なので何も動かない）。高さは字が描かれた後に従来どおり決まる。
    メインスレッドから呼ぶ。
    """
    try:
        if widget is None or widget.get_parent_window() is None:
            return 0
    except Exception:
        return 0
    count = 0
    todo = [widget]
    while todo:
        node = todo.pop()
        if _place(node):
            count += 1
        todo.extend(getattr(node, "children", None) or ())
    return count


def settle_soon(widget=None):
    """このフレームの描画の前に、作った部品のまわりの配置を1回だけ決める予約をする。`widget` をそのまま返す。

    `Kit` の部品を作る関数が呼ぶので、`Kit` で組む画面は、開いたときも開いたまま組み直したときも何も呼ばなくてよい。
    予約は、その後に作られる字の描画の予約より先に並ぶ。字を作る前に引数なしで呼び、作った部品を渡してもう一度呼ぶ
    （同じフレームの2回目からは部品を控えるだけ）。
    並べるのは、控えた部品の親たちに共通する入れ物から下と、そこまでの親（`_settle_made`）。
    小さな差し替えで画面全体を並べ直さないため。そのときウィンドウに付いていない部品は飛ばす。
    MOD の画面（`ModalView`）の中の部品だけが対象で、HUD に足した部品は飛ばす（親をたどるとゲームの入れ物に
    行き着くので、並べ直さない）。
    Kivy が無ければ何もしない。メインスレッドから呼ぶ。
    """
    made = _SOON["made"]
    if widget is not None:
        try:
            made.append(weakref.ref(widget))
        except TypeError:
            pass
    trigger = _SOON["trigger"]
    if trigger is None:
        try:
            from kivy.clock import Clock
            trigger = _SOON["trigger"] = Clock.create_trigger(_settle_made, -1)
        except Exception:
            del made[:]
            return widget
    try:
        trigger()
    except Exception:
        del made[:]
    return widget


def _chain(widget):
    """`widget` の親から、ウィンドウのすぐ下の部品までの並び（近い順）。画面に出ていなければ None。"""
    try:
        window = widget.get_parent_window()
    except Exception:
        return None
    if window is None:
        return None
    chain, node = [], getattr(widget, "parent", None)
    while node is not None and node is not window and len(chain) < _CHAIN_LIMIT:
        chain.append(node)
        node = getattr(node, "parent", None)
    return chain if node is window and chain else None


def _settle_made(*_args):
    """`settle_soon` が控えた部品のまわりを並べる。並べた入れ物の数を返す。

    部品ごとに親をウィンドウのすぐ下までたどり、同じ画面の部品の親たちに共通するいちばん内側の入れ物を探す。
    その入れ物までの親を外側から1つずつ並べ（大きさを確定させる）、その入れ物から下は全部並べる。
    """
    refs, _SOON["made"] = _SOON["made"], []
    try:
        from kivy.uix.modalview import ModalView
    except Exception:
        return 0
    try:
        return _settle_refs(refs, ModalView)
    except Exception:
        # Clock から呼ばれる。ここで投げるとゲームごと落ちる（TECH.md §5.1.2）。
        if not _SETTLE_WARNED:
            _SETTLE_WARNED.append(True)
            from . import log_exc
            log_exc("panels: could not settle the new widgets (left to the scheduled layout)")
        return 0


def _settle_refs(refs, ModalView):
    """`_settle_made` の本体。`refs` は控えた部品の弱参照。"""
    groups = {}
    for ref in refs:
        widget = ref()
        chain = _chain(widget) if widget is not None else None
        if chain and isinstance(chain[-1], ModalView):
            chain.reverse()                                     # 外側から
            groups.setdefault(id(chain[0]), []).append(chain)
    count = 0
    for chains in groups.values():
        common = chains[0]
        for other in chains[1:]:
            same = 0
            while same < len(common) and same < len(other) and common[same] is other[same]:
                same += 1
            common = common[:same]
        for node in common[:-1]:
            if _place(node):
                count += 1
        count += settle(common[-1])
    return count


def open_window(app, title, build, *, subtitle="", on_dismiss=None, size_hint=SIZE_HINT, sound=True,
                log_exc=None, subtitle_inline=False):
    """見出し・閉じるボタン・本文の窓を開いて返す。本文は `build(kit)` が返すウィジェット。

    `subtitle` は文字列か、`[(文, 色 or None)]` の並び（色の無い片は薄い字）。
    `subtitle_inline` を真にすると、`subtitle` を見出しの下の行ではなく、見出しの右に続けて同じ行に出す
    （下の行が無くなる分、本文が縦に広がる）。
    """
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.modalview import ModalView
    from kivy.uix.widget import Widget

    kit = Kit(app)
    view = ModalView(size_hint=size_hint, auto_dismiss=True)
    for name in ("background_color", "overlay_color"):
        try:
            setattr(view, name, (0, 0, 0, 0.5))
        except Exception:
            pass
    root = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(20), spacing=kit.px(10)), fill=BG)
    head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * TITLE * 1.5)
    head.add_widget(kit.label(title, TITLE, wrap=False))
    if isinstance(subtitle, (list, tuple)):
        pieces = [(text, color if color is not None else DIM) for text, color in subtitle]
        sub_text, sub_markup = (markup(pieces) if pieces else ""), True
    else:
        sub_text, sub_markup = subtitle or "", False
    if subtitle_inline and sub_text:
        # 見出しと下端をそろえる（字の大きさが違うので、下に寄せて置く）
        from kivy.uix.anchorlayout import AnchorLayout
        side = AnchorLayout(anchor_x="left", anchor_y="bottom", padding=(kit.px(16), 0, 0, kit.base * TITLE * 0.22))
        side.add_widget(kit.label(sub_text, META, DIM, wrap=False, use_markup=sub_markup))
        head.add_widget(side)
    else:
        head.add_widget(Widget())
    close = kit._font(Button(text="×", size_hint=(None, None), size=(kit.px(36), kit.px(36)),
                             background_color=(0, 0, 0, 0), font_size=kit.base * TITLE))
    close.bind(on_release=lambda *_a: view.dismiss())
    head.add_widget(close)
    root.add_widget(head)
    if sub_text and not subtitle_inline:
        root.add_widget(kit.label(sub_text, META, DIM, use_markup=sub_markup))
    root.add_widget(build(kit))
    view.add_widget(root)
    if on_dismiss is not None:
        view.bind(on_dismiss=lambda *_a: on_dismiss())
    view.open()
    settle(view)
    if sound:
        manager = getattr(app, "sound_manager", None)
        play = getattr(manager, "play_sound_from_src", None)
        if callable(play):
            try:
                play(app, OPEN_SOUND)
            except Exception:
                if log_exc is not None:
                    log_exc("panels: cannot play the open sound")
    return view


# ------------------------------------------------------------ 押すたびに開け閉めする画面
class Toggle(object):
    """HUD のボタン（`hudicons.add`）から開く MOD の画面を1枚だけ持ち、もう一度押したら閉じる持ち手。

        view = panels.Toggle(store, log_exc=lambda text: ctx.log_exc("town factions: " + text))

        def opener(app, on_dismiss):
            return window.open_window(app, view_model(app), write=write, on_dismiss=on_dismiss)

        hudicons.add(ctx, ICON_KEY, view.on_press(opener), ...)
        view.close()                    # ロードのときなど、開いていれば閉じる

    `store` は画面を置く辞書で、`store[key]` に開いている画面（無ければ None）を持つ。
    当て直しをまたいで同じ画面を指すように、MOD は `sys` に置いた入れ物を渡す（写しの5本と同じ）。
    `opener(app, on_dismiss)` は画面を開いて返す。`on_dismiss` を画面が閉じたときに呼ばせると
    （`open_window(on_dismiss=)` へそのまま渡す）、`store[key]` が空になる。

    `122_` / `317_` / `338_` / `339_` / `350_` の `close_view` / `toggle_view` の写しにそろえた形:

    - 押したとき、開いていれば閉じるだけ。開いていなくて `app` が None なら開かない（317・338・339）
    - 開くときは、残っている画面を先に閉じる（350 の `open_view`。317 の開き直しもこれで書ける）
    - 開くのに失敗したら `store[key]` を None に戻し、`log_exc` に1行渡す（317・338・339）
    - 閉じるのに失敗しても `store[key]` は None にして、`log_exc` に1行渡す（350 は黙って握っていた）

    `log_exc` に渡す文は `"could not open the window"` / `"could not close the window"` で、MOD の名前は
    付けない（呼び側が頭に付ける）。None ならローダの `log_exc` へ `"panels: "` を付けて渡す。
    `122_` のように画面を辞書に包んで置いていた写しは、画面そのものを置く形に直して使う。
    メインスレッドから呼ぶ（画面の開け閉めなので）。
    """

    def __init__(self, store, key="view", log_exc=None):
        self.store = store
        self.key = key
        self.log_exc = log_exc

    def _log(self, text):
        if self.log_exc is not None:
            self.log_exc(text)
            return
        from . import log_exc
        log_exc("panels: " + text)

    def current(self):
        """開いている画面。無ければ None。"""
        return self.store.get(self.key)

    def close(self):
        """開いている画面を閉じる。閉じる画面があったら True。"""
        view = self.store.get(self.key)
        self.store[self.key] = None
        if view is None:
            return False
        try:
            view.dismiss()
        except Exception:
            self._log("could not close the window")
        return True

    def open(self, app, opener):
        """残っている画面を閉じてから `opener(app, on_dismiss)` で開き、開いた画面を返す。開けなければ None。

        `on_dismiss` は、閉じた画面が今持っている画面のときだけ `store[key]` を空にする
        （開き直しの後で前の画面の通知が遅れて来ても、新しい画面を手放さないため）。
        """
        self.close()
        box = {"view": None, "gone": False}

        def dismissed(*_args):
            box["gone"] = True
            if box["view"] is None or self.store.get(self.key) is box["view"]:
                self.store[self.key] = None

        try:
            view = opener(app, dismissed)
        except Exception:
            self.store[self.key] = None
            self._log("could not open the window")
            return None
        box["view"] = view
        if not box["gone"]:
            self.store[self.key] = view
        return view if not box["gone"] else None

    def toggle(self, app, opener):
        """開いていれば閉じて None、開いていなければ開いて、開いた画面を返す。`app` が None なら開かない。"""
        if self.store.get(self.key) is not None:
            self.close()
            return None
        if app is None:
            return None
        return self.open(app, opener)

    def on_press(self, opener):
        """`hudicons.add` の `on_press` に渡す関数 `fn(app)`。押すたびに `toggle(app, opener)` を呼ぶ。"""
        def press(app):
            self.toggle(app, opener)
        return press


# ------------------------------------------------------------ 押せる箱・絵・品のマス
_BOX_CLASSES = {}


def press_box(**options):
    """押せる箱（`ButtonBehavior` と `BoxLayout`）。`options` は `BoxLayout` と同じ。押したら `on_press` / `on_release`。"""
    found = _BOX_CLASSES.get("press")
    if found is None:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout

        class PressBox(ButtonBehavior, BoxLayout):
            pass

        found = _BOX_CLASSES["press"] = PressBox
    return found(**options)


def _shown_path(path):
    """画面に出す絵のパス（`items.shown_image` を通した後）。ファイルにも Kivy の探し先にも無ければ None。"""
    from . import items
    if not isinstance(path, str) or not path:
        return None
    path = items.shown_image(path)
    if not isinstance(path, str) or not path:
        return None
    if os.path.isfile(path):
        return path
    try:
        from kivy.resources import resource_find
        return path if resource_find(path) is not None else None
    except Exception:
        return None


def has_image(path):
    """絵が引けるか。ゲームの外の絵は Kivy の探し先（`resource_add_path`）で見る。

    品の絵は、所持品と同じ見せる絵（`items.shown_image`）に直してから見る。
    """
    return _shown_path(path) is not None


def image(path, size=None, *, nearest=True, tint=None):
    """絵の部品。縦横比を保って収める。引けなければ None。

    品の絵は、所持品と同じ見せる絵（`items.shown_image`）に直してから読む。
    `size` は `(幅, 高さ)`（px）。渡さなければ親の大きさに従う。
    `nearest` が真なら、ドット絵が滲まないように最近傍で拡大する。`tint` は掛ける色。
    """
    from kivy.uix.image import Image
    path = _shown_path(path)
    if path is None:
        return None
    options = {"size_hint": (None, None), "size": size} if size is not None else {}
    if tint is not None:
        options["color"] = tint
    widget = Image(source=path, fit_mode="contain", **options)
    if nearest:
        def sharpen(_w, texture):
            if texture is not None:
                texture.mag_filter = "nearest"
        widget.bind(texture=sharpen)
        sharpen(widget, widget.texture)
    return widget


def item_box(path, rarity, size, mark=None):
    """レア度の地（`ui.paint_rarity`）に品の絵を置いた箱。絵が引けなければ地だけになる。`mark` は重ねる枠の色。"""
    from kivy.uix.floatlayout import FloatLayout
    box = FloatLayout(size_hint=(None, None), size=size)
    ui.paint_rarity(box, rarity, mark)
    picture = image(path, box.size)
    if picture is not None:
        picture.pos = box.pos
        box.bind(pos=lambda _w, value: setattr(picture, "pos", value))
        box.add_widget(picture)
    return box


def cell_px():
    """所持品の1マス（画面の px）。ふだんは 64、横縦の比が 1.6 未満のウィンドウ（4:3 など）では 48。"""
    width, height = ui.window_size()
    if width and height and width / height < NARROW_ASPECT:
        return CELL_PX_NARROW
    return CELL_PX


def cell_grid(cols, rows, cell, spill_from=None):
    """品のマス目の入れ物（`RelativeLayout`）。`spill_from` 列目（0から）より右は、ゲームのマスに無い列として枠を暗くする。"""
    from kivy.graphics import Color, Rectangle
    from kivy.uix.relativelayout import RelativeLayout
    layout = RelativeLayout(size_hint=(None, None), size=(cols * cell, rows * cell))
    with layout.canvas.before:
        for x in range(cols):
            for y in range(rows):
                Color(*(CELL_SPILL if spill_from is not None and x >= spill_from else CELL_LINE))
                Rectangle(pos=(x * cell, y * cell), size=(cell, cell))
                Color(*CELL_FILL)
                Rectangle(pos=(x * cell + 1, y * cell + 1), size=(cell - 2, cell - 2))
    return layout


# ------------------------------------------------------------ 品を掴んで置き場へ運ぶ（ドラッグ&ドロップ）
#: 掴んでから運びはじめと見なす動き（upx。縦横の動きの和）。これより小さい動きは押しただけ。
DRAG_START = 6.0
#: 運んでいる品の絵の不透明度。
GHOST_OPACITY = 0.8
#: 運んでいる間に置ける置き場の枠を塗る既定の色（金）。
DRAG_LIT = GOLD

_DRAG_CLASSES = {}


def drag_started(start, pos, threshold):
    """押した位置 `start` から `pos` までの縦横の動きの和が `threshold` 以上か（運びはじめたか）。"""
    return abs(pos[0] - start[0]) + abs(pos[1] - start[1]) >= threshold


def drop_choice(hits, accepts, source, home=()):
    """離した位置で、運んだ品をどうするか。置く置き場の名前、外すなら None、何もしないなら False。

    `hits` は離した位置の下にある置き場の名前、`accepts` は品を置ける置き場の名前。
    置けない置き場の上で離したときと、`home`（所持品のグリッドなど品の元の場所）から運んで置き場の外で
    離したときは何もしない。置き場から運んで置き場の外で離したら外す。
    """
    accepts = tuple(accepts or ())
    hits = tuple(hits or ())
    for name in hits:
        if name in accepts:
            return name
    if hits or source in tuple(home or ()):
        return False
    return None


def drop_cell(zone_top_left, grid, cell, pos, size):
    """置き場のマス目の上で離したとき、品を置くマス (列, 上からの段)。

    `zone_top_left` は置き場の左上（ウィンドウの座標）、`grid` は (列の数, 段の数)、`cell` は1マスの px、
    `pos` は離した位置（ウィンドウの座標）、`size` は品の (幅, 高さ)（マス）。品の真ん中が `pos` に来る置き方で
    いちばん近いマスに合わせ、置き場からはみ出さないように寄せる。マスの境目ちょうどは、どの列・段でも
    右・下のマスへ寄せる（`round` は偶数へ丸めるので、0.5 は 0・1.5 は 2 と向きが列ごとに変わる）。
    """
    cols, rows = int(grid[0]), int(grid[1])
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    cell = float(cell) if cell else 1.0
    col = int(math.floor((pos[0] - w * cell / 2.0 - zone_top_left[0]) / cell + 0.5))
    row = int(math.floor((zone_top_left[1] - (pos[1] + h * cell / 2.0)) / cell + 0.5))
    return max(0, min(col, cols - w)), max(0, min(row, rows - h))


def touch_pos(touch):
    """タッチの位置（ウィンドウの座標）。掴んだタッチの x・y は親の座標に直されているので、割合から出す。"""
    from kivy.core.window import Window
    try:
        w, h = Window._get_effective_size()
    except Exception:
        w, h = Window.size
    return touch.sx * w, touch.sy * h


def hit(widget, pos):
    """ウィンドウの座標 `pos` がウィジェットの上か。画面に付いていなければ偽。

    `collide_point` は親の座標で見るので、親で直す（マス目の入れ物は、自分の `to_widget` だと中の座標に直る）。
    """
    if widget is None or widget.get_root_window() is None:
        return False
    parent = widget.parent
    return widget.collide_point(*(parent.to_widget(*pos) if parent is not None else pos))


def _drag_item_class():
    found = _DRAG_CLASSES.get("item")
    if found is None:
        from kivy.uix.floatlayout import FloatLayout

        class DragItem(FloatLayout):
            """押せて運べる品1つ。押す・動かす・離すを持ち主（`DragDrop`）へ伝える。"""
            mover = None
            info = None
            source = None

            def on_touch_down(self, touch):
                if self.mover is None or not self.collide_point(*touch.pos):
                    return False
                if getattr(touch, "is_mouse_scrolling", False) or getattr(touch, "button", "left") != "left":
                    return False
                touch.grab(self)
                self.mover.press(self, touch_pos(touch))
                return True

            def on_touch_move(self, touch):
                if touch.grab_current is not self:
                    return False
                self.mover.drag(touch_pos(touch))
                return True

            def on_touch_up(self, touch):
                if touch.grab_current is not self:
                    return False
                touch.ungrab(self)
                self.mover.release(touch_pos(touch))
                return True

        found = _DRAG_CLASSES["item"] = DragItem
    return found


class DragDrop(object):
    """品を掴んで置き場へ運ぶ（ドラッグ&ドロップ）。画面1枚に1つ持つ。

        mover = panels.DragDrop(kit, ghost=make_ghost, on_press=press, on_drop=drop, home=("grid",))
        widget = mover.item(info, "grid", size=(w, h))    # 押せて運べる品（FloatLayout。絵は呼び側が載せる）
        mover.zone("base", widget, color=枠の Color)        # 置き場。運んでいる間、置ける置き場の枠を光らせる
        mover.clear()                                     # 描き直す前に置き場の登録を消す
        mover.close()                                     # 画面を閉じるとき（運んでいる絵を外す）

    `info` は呼び側の辞書で、ここが読むのは `accepts`（品を置ける置き場の名前の並び）だけ。空なら押せるが運べない。
    `on_press(info, source)` は押した瞬間に呼ぶ。`on_drop(info, source, 置き場の名前 or None)` は離したときに
    呼ぶ（置き場から運んで外で離したら None。置き方は `drop_choice`）。押しただけで動かさなければ `on_drop` は呼ばない。
    `ghost(info)` は運んでいる間に指の下に出す絵（ウィジェット）を返す。
    置き場の `color` は Kivy の `Color` の命令で、運んでいる間だけ置ける置き場を `lit`（既定は金）で、ほかは透明に塗る。

    押した瞬間に画面を描き直してよい。Kivy は掴んだタッチの宛先を弱い参照で持つので、離すまで押した品を
    ここで持っておく（持たないと、動かす・離すが届かない）。

    置き場をマス目で登録すると（`zone(..., cells=(列の数, 段の数, 1マスの px))`）、離した位置のマスも分かる。
    受け取るには `on_drop` の代わりに `on_drop_at(info, source, 置き場の名前 or None, マス or None)` を渡す。
    マスは (列, 上からの段) で、品の真ん中が離した位置に来る置き方でいちばん近いマス（`drop_cell`。品の大きさは
    `info` の `w`・`h`、無ければ 1）。マス目で登録していない置き場と、外したとき（None）はマスも None。
    `on_drop_at` を渡したときは `on_drop` を呼ばない。
    """

    def __init__(self, kit, *, ghost, on_press=None, on_drop=None, home=(), lit=DRAG_LIT, start=DRAG_START,
                 on_drop_at=None):
        self.kit = kit
        self.ghost = ghost
        self.on_press = on_press
        self.on_drop = on_drop
        self.on_drop_at = on_drop_at
        self.home = tuple(home or ())
        self.lit = lit
        self.start = start
        #: 置き場 {名前: (ウィジェット, 枠の Color の命令 or None, 光らせる色)}。
        self.zones = {}
        #: マス目で登録した置き場 {名前: (列の数, 段の数, 1マスの px)}。
        self.grids = {}
        #: 運んでいる品 {info, source, start, moved, ghost, widget}。押していなければ None。
        self.state = None

    @property
    def moving(self):
        """品を運んでいる最中か（押しただけで動かしていない間は偽）。"""
        return self.state is not None and self.state["moved"]

    def item(self, info, source, **kwargs):
        """押せて運べる品の入れ物（`FloatLayout`）。大きさなどは `kwargs` で渡す。"""
        kwargs.setdefault("size_hint", (None, None))
        widget = _drag_item_class()(**kwargs)
        widget.mover, widget.info, widget.source = self, info, source
        return widget

    def zone(self, name, widget, color=None, lit=None, cells=None):
        """置き場を登録する。描き直すたびに登録し直す（前の登録は `clear` で消す）。

        `cells` は (列の数, 段の数, 1マスの px)。渡すと、離した位置のマスを `on_drop_at` に渡す。
        マス目は `widget` の左上から並んでいるものとして数える。
        """
        self.zones[name] = (widget, color, lit or self.lit)
        if cells:
            self.grids[name] = tuple(cells)
        else:
            self.grids.pop(name, None)
        self.light()

    def clear(self):
        self.zones = {}
        self.grids = {}

    def close(self):
        self.drop_ghost()
        self.state = None

    def press(self, widget, pos):
        """品を押した。`pos` はウィンドウの座標。"""
        self.drop_ghost()
        self.state = {"info": widget.info, "source": widget.source, "start": tuple(pos), "moved": False,
                      "ghost": None, "widget": widget}
        if callable(self.on_press):
            self.on_press(widget.info, widget.source)

    def drag(self, pos):
        from kivy.core.window import Window
        state = self.state
        if state is None or not (state["info"] or {}).get("accepts"):
            return
        if not state["moved"]:
            if not drag_started(state["start"], pos, self.kit.px(self.start)):
                return
            state["moved"] = True
            ghost = self.ghost(state["info"]) if callable(self.ghost) else None
            if ghost is not None:
                ghost.opacity = GHOST_OPACITY
                Window.add_widget(ghost)
            state["ghost"] = ghost
            self.light()
        if state["ghost"] is not None:
            state["ghost"].center = pos

    def release(self, pos):
        state = self.state
        self.state = None
        self.drop_ghost(state)
        self.light()
        if state is None or not state["moved"]:
            return
        hits = [name for name, (widget, _color, _lit) in self.zones.items() if hit(widget, pos)]
        choice = drop_choice(hits, (state["info"] or {}).get("accepts"), state["source"], self.home)
        if choice is False:
            return
        if callable(self.on_drop_at):
            self.on_drop_at(state["info"], state["source"], choice, self.cell_at(choice, state["info"], pos))
        elif callable(self.on_drop):
            self.on_drop(state["info"], state["source"], choice)

    def cell_at(self, name, info, pos):
        """マス目で登録した置き場 `name` の上で離したときのマス (列, 上からの段)。マス目でなければ None。"""
        grid = self.grids.get(name) if name is not None else None
        entry = self.zones.get(name) if name is not None else None
        if not grid or entry is None:
            return None
        widget = entry[0]
        cols, rows, cell = grid
        parent = widget.parent
        x0, y0 = parent.to_window(*widget.pos) if parent is not None else tuple(widget.pos)
        info = info or {}
        size = (int(info.get("w") or 1), int(info.get("h") or 1))
        return drop_cell((x0, y0 + rows * cell), (cols, rows), cell, pos, size)

    def drop_ghost(self, state=None):
        state = state or self.state
        ghost = state.get("ghost") if state else None
        if ghost is not None and ghost.parent is not None:
            ghost.parent.remove_widget(ghost)

    def light(self):
        """運んでいる品を置ける置き場の枠を光らせ、ほかの置き場の枠は消す。"""
        accepts = tuple((self.state["info"] or {}).get("accepts") or ()) if self.moving else ()
        for name, (_widget, color, lit) in self.zones.items():
            if color is not None:
                color.rgba = lit if name in accepts else (0, 0, 0, 0)


# ------------------------------------------------------------ マウスを乗せた品の詳細の箱
#: ゲームの所持品の画面の、品の詳細の箱（モジュール, クラス）。
ITEM_DETAIL = ("scripts.hud.new_hud", "ItemDetailBox")


class _DetailItem(object):
    """ゲームの詳細の箱に渡す、所持品の品のウィジェットの代わり。箱は `item_instance` と品の属性を読む。"""

    def __init__(self, item):
        self.item_instance = item

    def __getattr__(self, name):
        return getattr(self.item_instance, name)


def item_detail(item):
    """品 `item` の詳細の箱。ゲームの所持品の画面と同じ部品を作る。ゲームにそのクラスが無ければ None。

    箱を作る途中の例外は呼ぶ側へ出す。
    """
    cls = getattr(sys.modules.get(ITEM_DETAIL[0]), ITEM_DETAIL[1], None)
    if cls is None:
        return None
    box = cls()
    box.update_content(_DetailItem(item))
    return box


def beside(at, size, window):
    """品の横に置く箱の左下の位置。`at` は品の (左, 下, 右, 上)。

    品の右に上端をそろえて置き、右にはみ出すなら品の左へ、下にはみ出すなら上へずらす。
    """
    x = at[2] if at[2] + size[0] <= window[0] else at[0] - size[0]
    return max(0, min(x, window[0] - size[0])), max(0, min(at[3] - size[1], window[1] - size[1]))


class HoverBox(object):
    """マウスを乗せた品の横に箱を出す。画面1枚に1つ持つ。

        hover = panels.HoverBox(make, mover=mover, on_error=fn)
        hover.watch()                   # 画面を開いたとき。マウスの見張りを始める
        hover.add(widget, 鍵, …)        # 品を描くたびに登録する。乗ったら make(鍵, …) の返す箱を出す
        hover.clear()                   # 描き直す前に、箱を消して登録も消す
        hover.close()                   # 画面を閉じるとき。見張りを外し、箱と登録を消す

    `make` は箱のウィジェットか None（出さない）を返す。ゲームの詳細の箱なら `item_detail` で作る。
    `mover` に `DragDrop` を渡すと、運んでいる間は出さない。
    例外は握って箱を消し、`on_error(例外)` に渡す。
    """

    def __init__(self, make, *, mover=None, on_error=None):
        self.make = make
        self.mover = mover
        self.on_error = on_error
        #: 登録した品 [(ウィジェット, make に渡す値)]。
        self.targets = []
        #: 今乗っているウィジェットと、出している箱。
        self.at = None
        self.box = None

    def watch(self):
        from kivy.core.window import Window
        Window.bind(mouse_pos=self.on_mouse)

    def close(self):
        from kivy.core.window import Window
        Window.unbind(mouse_pos=self.on_mouse)
        self.clear()        # 登録を残すと、閉じた画面の部品がここから参照され続ける

    def add(self, widget, *key):
        self.targets.append((widget, key))

    def clear(self):
        self.hide()
        self.targets = []

    def on_mouse(self, _window, pos):
        try:
            if self.mover is not None and self.mover.moving:
                self.hide()
                return
            for widget, key in self.targets:
                if hit(widget, pos):
                    if widget is not self.at:
                        self.show(widget, key)
                    return
            self.hide()
        except Exception as exc:
            self.hide()
            if callable(self.on_error):
                self.on_error(exc)

    def show(self, widget, key):
        from kivy.core.window import Window
        self.hide()
        self.at = widget
        box = self.make(*key)
        if box is None:
            return
        at = widget.to_window(widget.x, widget.y) + widget.to_window(widget.right, widget.top)

        def place(*_args):
            pos = beside(at, (box.width, box.height), (Window.width, Window.height))
            if tuple(box.pos) != pos:
                box.pos = pos
        box.bind(size=place)
        place()
        Window.add_widget(box)
        self.box = box

    def hide(self):
        box, self.box, self.at = self.box, None, None
        if box is not None and box.parent is not None:
            box.parent.remove_widget(box)


# ------------------------------------------------------------ マウスを乗せたときの説明の窓
#: 説明の窓の幅の上限（画面の幅の割合）と、マウスからの間（upx）。`121_` の人物欄の説明の窓と同じ値。
TIP_WIDTH = 0.32
TIP_GAP = 16.0
TIP_PAD = 12.0
#: 見張りと説明の窓の置き場（`Window` の属性）。注入し直しても1つだけ残るように、前の世代の見張りを外して結び直す。
TIP_ATTR = "_instantale_panels_tip"
#: 部品の側に置く、説明の文を返す関数と字体と字の大きさ。
#: 関数は画面を指すことが多いので、`Window` の側に置くと閉じた画面がゲームの終了まで残る。
TIP_TEXT_ATTR = "_instantale_panels_tip_text"


def tip_pos(mouse, size, window, gap):
    """説明の窓の左下の位置。マウスの右下に出し、はみ出すなら左・上へ回す（画面からははみ出さない）。"""
    x = mouse[0] + gap
    if x + size[0] > window[0]:
        x = mouse[0] - gap - size[0]
    y = mouse[1] - gap - size[1]
    if y < 0:
        y = mouse[1] + gap
    return max(0.0, min(x, window[0] - size[0])), max(0.0, min(y, window[1] - size[1]))


def _tip_state():
    import weakref
    from kivy.core.window import Window
    state = getattr(Window, TIP_ATTR, None)
    if not isinstance(state, dict):
        state = {"targets": [], "tip": None, "watch": None, "current": None}
        setattr(Window, TIP_ATTR, state)
    if state.get("watch") is not _on_mouse:
        if state.get("watch") is not None:
            try:
                Window.unbind(mouse_pos=state["watch"])
            except Exception:
                pass
        Window.bind(mouse_pos=_on_mouse)
        state["watch"] = _on_mouse
        # 前の世代のローダは関数との組で登録していて、閉じた画面を持ち続ける。引き継ぐのは弱い参照の登録だけ
        state["targets"] = [ref for ref in state["targets"] if isinstance(ref, weakref.ref)]
    return state


def hover_tip(kit, widget, text_fn):
    """`widget` にマウスが乗っている間、`text_fn()` の返す markup の文を説明の窓に出す。

    説明の窓はゲームの画面と同じ黒地と枠で、`kit` の字（ゲームの本文の字）で書く。
    画面に付いていない間（組んでいる途中・窓を閉じた後）は出さない。`widget` が無くなれば登録も消える。
    `text_fn` が空を返したら出さない。例外は握って出さない。同じ `widget` にもう一度呼ぶと、文を差し替える。
    `text_fn` は `widget` に持たせるので、画面を指していても、閉じた画面は残らない。
    """
    import weakref
    state = _tip_state()
    ref = weakref.ref(widget)
    setattr(widget, TIP_TEXT_ATTR, (text_fn, kit.font_name, kit.base))
    if state.get("current") is ref:
        state["current"] = None
    # 登録した時点ではまだ画面に付いていないことが多いので、消すのはウィジェットが無くなったものだけ
    state["targets"] = [kept for kept in state["targets"] if kept() is not None and kept is not ref]
    state["targets"].append(ref)


def hide_tip():
    """説明の窓を消す（窓を閉じるときに呼ぶ。マウスが動かなくても消えるように）。"""
    try:
        from kivy.core.window import Window
    except Exception:
        return
    state = getattr(Window, TIP_ATTR, None)
    if not isinstance(state, dict):
        return
    state["current"] = None
    tip = state.get("tip")
    if tip is not None and tip.parent is not None:
        tip.parent.remove_widget(tip)


def _alive(widget):
    return widget is not None and widget.get_root_window() is not None


def _scrolled_away(widget, pos):
    """`pos` が、`widget` の入っているスクロールの枠の外か（枠の外にある部分は画面に見えていない）。"""
    node = getattr(widget, "parent", None)
    while node is not None and getattr(node, "parent", None) is not node:       # Window の親は Window 自身
        if hasattr(node, "scroll_y") and not hit(node, pos):
            return True
        node = getattr(node, "parent", None)
    return False


def _behind_window(widget):
    """開いている画面（ModalView）の下に隠れているか。一番上の画面の中に無ければ、隠れているとみなす。"""
    from kivy.core.window import Window
    from kivy.uix.modalview import ModalView
    top = next((child for child in Window.children if isinstance(child, ModalView)), None)
    node = widget
    while top is not None and node is not top:
        above = getattr(node, "parent", None)
        if above is None or above is node:      # Window の親は Window 自身
            return True
        node = above
    return False


def _on_mouse(_window, pos):
    try:
        from kivy.core.window import Window
        state = getattr(Window, TIP_ATTR, None)
        if not isinstance(state, dict):
            return
        alive = []
        found = None
        for ref in state["targets"]:
            widget = ref()
            if widget is None:
                continue
            alive.append(ref)
            if found is None and _alive(widget) and widget.collide_point(*widget.to_widget(*pos)) \
                    and not _scrolled_away(widget, pos) and not _behind_window(widget):
                found = ref
        state["targets"] = alive
        if found is None:
            if state.get("current") is not None:
                hide_tip()
            return
        _show_tip(state, found, pos)
    except Exception:
        hide_tip()


def _show_tip(state, ref, pos):
    from kivy.core.window import Window
    from kivy.graphics import Color, Rectangle
    from kivy.uix.floatlayout import FloatLayout
    from kivy.uix.label import Label
    tip = state.get("tip")
    if tip is None:
        tip = FloatLayout(size_hint=(None, None))
        with tip.canvas.before:
            Color(*BG)
            shade = Rectangle()
        tip.bind(pos=lambda w, v: setattr(shade, "pos", v), size=lambda w, v: setattr(shade, "size", v))
        border(tip)
        tip.label = Label(markup=True, halign="left", valign="top", size_hint=(None, None), color=TEXT)
        tip.add_widget(tip.label)
        state["tip"] = tip
    label = tip.label
    pad = ui.upx(TIP_PAD)
    if state.get("current") is not ref:
        text_fn, font_name, base = getattr(ref(), TIP_TEXT_ATTR)
        text = text_fn()
        if not text:
            hide_tip()
            return
        if font_name:
            label.font_name = font_name
        label.font_size = base * META
        width = float(Window.width) * TIP_WIDTH
        label.text = text
        label.text_size = (None, None)
        width = min(width, measure(label)[0] + 2 * pad)       # 短い文は幅を詰める
        label.text_size = (width - 2 * pad, None)
        height = draw_now(label)[1] + 2 * pad
        tip.size = (width, height)
        label.size = (width - 2 * pad, height - 2 * pad)
        state["current"] = ref
    if tip.parent is None:
        Window.add_widget(tip)          # 開いている窓（ModalView）より上に描く
    tip.pos = tip_pos(pos, tip.size, (Window.width, Window.height), ui.upx(TIP_GAP))
    label.pos = (tip.x + pad, tip.y + pad)
