# -*- coding: utf-8 -*-
"""作業台の画面を描く。中身（辞書）は入口（`craft_overhaul.py`）が組む。

    win = window.BenchWindow(app, model, on_select=fn, on_drop=fn, on_text=fn, on_ask=fn, on_make=fn,
                             on_again=fn, on_choose=fn, on_hover=fn, on_dismiss=fn)
    win.render(model)                  # 置き直したときに描き直す
    win.choose(cards)                  # 別の案を選んだとき、変わる所だけ替える（替えられなければ偽を返す）

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）。品の絵はゲームの所持品と同じ1マス 64px
（横縦の比が 1.6 未満のウィンドウでは 48px）、地はローダの `ui.paint_rarity`（ゲームの所持品と同じレア度の見せ方）。
強調の色は金（押した品・選んだ案・置ける置き場・次へ進める矢印・到達点・熟練）と、見込みの幅の緑だけ。
見込みの帯は価値の目盛りで、白い線が素材のレベル、金の線が到達点、赤は素材のレベルを割る部分。
作った後は、選んだ案の帯を中の列に残し、できた価値に白い太い線と三角と数を重ねる。
相性の印（◎○△）は、案の行の方向の名前の右と、選んだ案について置き場の品の右上に出す。
品は持ち物と同じ大きさで置く（置き場は 土台 2×4・素材 4×4・道具 1×2 マス、案とできた品の絵は 2×4 マス）。

案の行は押した瞬間に `on_choose(鍵)` を呼ぶ。案ごとの下の欄は、案が出た後に残りの分も作っておいて差し替える
（案を選ぶたびに3列を作り直すと遅く、捨てる部品が増えて GC の停止も増える）。

品の扱い:

- 押す … `on_select(鍵)`。左の下の「品の詳細」に出る
- 引きずって置き場で離す … `on_drop(鍵, 置き場の名前, マス)`。マスは離した位置の (列, 上からの段)。
  置いた品を置き場の外で離すと `on_drop(鍵, None, None)`
  （押す・引きずる・置き場を光らせる・離したマスを出すのはローダの `panels.DragDrop`）
- マウスを乗せる … `on_hover(鍵)` が返す箱（ゲームの詳細の箱）を品の右に出す

マウスの見張りと、ウィンドウに直に載せた箱・引きずっている絵は、画面を閉じるときに外す。
Kivy は関数の中でだけ読む。
入口が組む中身の文は入口で訳してある。ここで訳すのは、この画面が自分で書く見出しと札だけ（TECH.md §5.17）。
"""
import os

from instantale_modloader import i18n, items, panels, ui

t = i18n.translator(__file__)

GOLD = (0.87, 0.75, 0.35, 1)
GREEN = (0.40, 0.73, 0.42, 1)
DOWN = (0.78, 0.38, 0.33, 1)
TRACK = (0.22, 0.22, 0.22, 1)
CELL_FILL = (0.015, 0.012, 0.012, 1)
CELL_LINE = (0.18, 0.18, 0.17, 1)
INPUT_FILL = (0.03, 0.03, 0.04, 1)
CLEAR = (0, 0, 0, 0)
DIMMED = 0.35
#: 3列の幅の比（1920 幅の画面で 450・544・450。鍛冶場と同じ）。
COLUMNS = (450, 544, 450)
#: 列の間（矢印を置く。upx）。
GAP = 22
#: 絵の置き場の大きさ（マス）。
WELL = (2, 4)
#: 置き場の並び。
ROLES = ("base", "material", "tool")
ROLE_TITLES = {"base": i18n.mark("土台"), "material": i18n.mark("素材"), "tool": i18n.mark("道具")}
#: この画面が自分で書く見出しと札。
TITLE = i18n.mark("作業台")
MAKE_LABEL = i18n.mark("これを作る")
AGAIN_LABEL = i18n.mark("続けて作る")
#: 到達点が動いたときの、前と後の数（見出し「到達点」の後ろに金の字で続ける）。
TOP_CHANGE = i18n.mark("　{before} → {after}")
MAT_TICK = i18n.mark("素材 {mat}")
TOP_TICK = i18n.mark("到達点 {top}")
#: 相性の印の色（◎ 金・○ 緑・△ 薄い字）。
MARK_COLORS = {"◎": GOLD, "○": GREEN}
BADGE_FILL = (0.04, 0.04, 0.06, 0.92)

_CLASSES = {}


def _classes():
    found = _CLASSES.get("press")
    if found is None:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout

        class BenchPressBox(ButtonBehavior, BoxLayout):
            pass

        found = _CLASSES["press"] = {"box": BenchPressBox}
    return found


def cell_px():
    """所持品の1マス（px）。ゲームの所持品のマスは拡縮されない（1920×1080 でも 64px）。4:3 のウィンドウでは 48px。"""
    try:
        from kivy.core.window import Window
        ratio = float(Window.width) / max(1.0, float(Window.height))
    except Exception:
        ratio = 16 / 9.0
    return 64 if ratio >= 1.6 else 48


def zone_cell(kit):
    """置き場の1マス（px）。所持品と同じ大きさ。真ん中の列に3つの置き場が並ばない狭いウィンドウでは縮める。"""
    cell = cell_px()
    try:
        from kivy.core.window import Window
        room = (Window.width * panels.SIZE_HINT[0] - kit.px(40) - kit.px(GAP) * 2) * COLUMNS[1] / float(sum(COLUMNS))
    except Exception:
        return cell
    room -= kit.px(32) + kit.px(10) * 2
    cols = sum(WIDTHS.values())
    return int(max(16, min(cell, room // cols)))


#: 置き場の幅（マス）。入口の `rules.ZONES` と同じ。`render` で入口の値に差し替える。
WIDTHS = {"base": 2, "material": 4, "tool": 1}


def _image(source, size=None):
    """絵（ドット絵が滲まないよう拡大は最近傍）。`size` を渡すとその大きさの箱。
    品の絵は所持品と同じ見せる絵に直してから読む（ローダの `items.shown_image`。品の絵でなければそのまま）。"""
    from kivy.uix.image import Image
    source = items.shown_image(source)
    kwargs = {"size_hint": (None, None), "size": size} if size else {}
    try:
        image = Image(source=source, fit_mode="contain", **kwargs)
    except TypeError:
        image = Image(source=source, allow_stretch=True, keep_ratio=True, **kwargs)

    def nearest(_w, texture):
        if texture is not None:
            try:
                texture.mag_filter = "nearest"
            except Exception:
                pass
    image.bind(texture=nearest)
    nearest(image, image.texture)
    return image


def _exists(path):
    """絵が引けるか。ゲームの外の絵は Kivy の探し先（`resource_add_path`）で見る。
    品の絵は `_image` と同じく見せる絵（ローダの `items.shown_image`）に直してから見る。
    外した絵の鍵のままの品も、直した先が在れば描ける。"""
    if not isinstance(path, str) or not path:
        return False
    path = items.shown_image(path)
    if not isinstance(path, str) or not path:
        return False
    if os.path.isfile(path):
        return True
    try:
        from kivy.resources import resource_find
        return resource_find(path) is not None
    except Exception:
        return False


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
    label = kit._font(Label(text=text, color=color, font_size=kit.base * scale, halign=halign, valign="middle",
                            size_hint_y=None, height=height or kit.base * scale * 1.5, shorten=True,
                            shorten_from="right", markup=True))
    label.bind(size=lambda w, value: setattr(w, "text_size", value))
    return label


def _name_width(kit, names, scale, least):
    """名前の欄の幅。いちばん長い名前が切れずに入る幅で、`least` より狭くはしない。

    英語の名前（Standard など）は日本語の2字より長い。
    """
    from kivy.uix.label import Label
    widest = 0
    for text in names:
        probe = kit._font(Label(text=text or "", font_size=kit.base * scale, markup=True))
        probe.texture_update()
        widest = max(widest, probe.texture_size[0])
    return max(least, widest + kit.px(2))


def clip_lines(label, text, width, max_lines):
    """`text` を幅 `width` で折り返して `max_lines` 行に収まらなければ、収まる所まで詰めて末尾を「…」にした文。

    行はローダの `ui.text_lines`（ラベルの書式を写した別の組版。テクスチャは作らない）で数える。
    `max_lines` だけだと、超えた行が印なしで消える。測れないときは `text` をそのまま返す（幅の変化の中で落とさない）。
    マークアップは数えないので、マークアップを切ったラベルに使う。
    """
    if not text or not width or width <= 1 or max_lines <= 0:
        return text

    def fits(candidate):
        measured = ui.text_lines(label, candidate, width)
        if measured is None:
            raise LookupError("cannot measure")
        return measured[0] <= max_lines

    try:
        if fits(text):
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(text[:mid].rstrip() + "…"):
                lo = mid
            else:
                hi = mid - 1
        return text[:lo].rstrip() + "…"
    except Exception:
        return text


def _clipped(kit, text, scale, color, max_lines):
    """折り返す字で、`max_lines` 行を超える分は「…」で切る（`clip_lines`）。"""
    label = kit.label(text, scale, color)
    label.max_lines = max_lines
    label.bind(width=lambda w, value: setattr(w, "text", clip_lines(w, text, value, max_lines)))
    return label


def _divider(kit):
    from kivy.uix.widget import Widget
    return _fill(Widget(size_hint_y=None, height=max(1, int(round(kit.px(1))))), panels.FAINT)


def _chip(kit, rarity, size=10):
    """レア度の色の小さい四角（縦は親の中央）。"""
    from kivy.graphics import Color, Rectangle
    from kivy.uix.widget import Widget
    side = kit.px(size)
    widget = Widget(size_hint_x=None, width=side)
    with widget.canvas:
        Color(*ui.rarity_text_color(rarity))
        rect = Rectangle(size=(side, side))
    widget.bind(pos=lambda w, _v: setattr(rect, "pos", (w.x, w.y + (w.height - side) / 2.0)),
                size=lambda w, _v: setattr(rect, "pos", (w.x, w.y + (w.height - side) / 2.0)))
    return widget


def _pips(kit, filled, total):
    """置いた数の四角（埋まった分を塗る）。"""
    from kivy.graphics import Color, Line, Rectangle
    from kivy.uix.widget import Widget
    side, gap = kit.px(7), kit.px(4)
    widget = Widget(size_hint_x=None, width=total * (side + gap))

    def draw(*_args):
        widget.canvas.clear()
        y = widget.y + (widget.height - side) / 2.0
        with widget.canvas:
            for index in range(total):
                x = widget.x + index * (side + gap)
                if index < filled:
                    Color(*panels.TEXT)
                    Rectangle(pos=(x, y), size=(side, side))
                else:
                    Color(*panels.DIM)
                    Line(rectangle=(x + 0.5, y + 0.5, side - 1, side - 1), width=1)
    widget.bind(pos=draw, size=draw)
    return widget


def _num(value):
    """数の字。端数が無ければ整数、あれば小数1桁。"""
    value = float(value or 0)
    return str(int(round(value))) if abs(value - round(value)) < 0.05 else "{:.1f}".format(value)


def _mark_color(mark):
    return MARK_COLORS.get(mark, panels.DIM)


def _marks_markup(marks):
    return " ".join("[color={}]{}[/color]".format(panels.hex_of(_mark_color(mark)), mark) for mark in marks or ())


def _swap(old, new):
    """`old` を、親の同じ位置で `new` に差し替える。"""
    parent = old.parent
    at = parent.children.index(old)
    parent.remove_widget(old)
    parent.add_widget(new, index=at)


def _same_cards(before, after):
    """2つの案の並びが、選んだ印（`chosen`）を除いて同じか。"""
    def plain(cards):
        return [{name: value for name, value in card.items() if name != "chosen"} for card in cards or ()]
    return plain(before) == plain(after)


def _walk(widget):
    yield widget
    for child in list(getattr(widget, "children", ())):
        for found in _walk(child):
            yield found


def _to_window(widget):
    """ウィジェットの左下と右上（ウィンドウの座標）。"""
    x0, y0 = widget.to_window(widget.x, widget.y)
    x1, y1 = widget.to_window(widget.right, widget.top)
    return x0, y0, x1, y1


class BenchWindow(object):
    """作業台の画面を1枚持つ。`render` で中身を描き直す。"""

    def __init__(self, app, model, *, on_select, on_drop, on_text, on_ask, on_make, on_again, on_choose,
                 on_hover, on_dismiss, title=None, write=None):
        self.app = app
        self.on_select = on_select
        self.on_drop = on_drop
        self.on_text = on_text
        self.on_ask = on_ask
        self.on_make = on_make
        self.on_again = on_again
        self.on_choose = on_choose
        self.on_hover = on_hover
        self.write = write
        self.body = None
        self.kit = None
        #: マウスを乗せた品。`targets` は (ウィジェット, 持ち物の鍵)、`at` は今乗っているウィジェット、`box` は出している箱。
        self.hover = {"targets": [], "at": None, "box": None}
        #: 品の引きずり（置き場の登録も持つ）。`build_root` で作る。
        self.mover = None
        #: 今出している案。`cards` は案の並び、`rows` は {案の鍵: 行}、`shown` は下の欄に出している案の鍵、
        #: `make` は「これを作る」の箱。案を出していなければ `rows` は空。
        self.ideas = {"cards": [], "rows": {}, "shown": None, "make": None}
        #: 案ごとの下の欄 {案の鍵: 箱}。案の中身（`cards`）とマスの大きさ（`cell`）が同じ間は、描き直しても使い回す。
        self.details = {"cards": [], "cell": None, "blocks": {}}
        #: 置き場の品の相性の印 {持ち物の鍵: ラベル}。
        self.badges = {}

        def closed(*args):
            self.unwatch()
            if callable(on_dismiss):
                on_dismiss(*args)
        if title is None:
            title = t(TITLE)
        self.view = panels.open_window(app, title, self.build_root, subtitle=model.get("subtitle") or "",
                                       on_dismiss=closed, subtitle_inline=True)
        self.sub_label = self.find_subtitle(model.get("subtitle"))
        self.watch()
        self.render(model)

    def dismiss(self):
        self.unwatch()
        try:
            self.view.dismiss()
        except Exception:
            pass

    @staticmethod
    def subtitle_text(subtitle):
        if isinstance(subtitle, (list, tuple)):
            return panels.markup([(text, color if color is not None else panels.DIM) for text, color in subtitle])
        return subtitle or ""

    def find_subtitle(self, subtitle):
        """見出しの右の行の字。`panels.open_window` が作った字を、中身で探す。見つからなければ None。"""
        text = self.subtitle_text(subtitle)
        if not text:
            return None
        for widget in _walk(self.view):
            if getattr(widget, "text", None) == text:
                return widget
        return None

    def warn(self, text):
        if callable(self.write):
            self.write("WARN " + text)

    # ------------------------------------------------------------ マウスを乗せた品
    def watch(self):
        try:
            from kivy.core.window import Window
            Window.bind(mouse_pos=self.on_mouse)
        except Exception:
            pass

    def unwatch(self):
        try:
            from kivy.core.window import Window
            Window.unbind(mouse_pos=self.on_mouse)
        except Exception:
            pass
        self.hide_box()
        if self.mover is not None:
            self.mover.close()

    def on_mouse(self, _window, pos):
        """マウスが品の上に来たら、品の右に詳細の箱を出す。品の外へ出たら消す。引きずっている間は出さない。"""
        try:
            if self.mover is not None and self.mover.moving:
                self.hide_box()
                return
            for widget, key in self.hover["targets"]:
                if panels.hit(widget, pos):
                    if widget is not self.hover["at"]:
                        self.show_box(widget, key)
                    return
            self.hide_box()
        except Exception:
            self.hide_box()
            self.warn("hover failed")

    def hover_target(self, widget, key):
        if key is not None:
            self.hover["targets"].append((widget, key))

    def show_box(self, widget, key):
        from kivy.core.window import Window
        self.hide_box()
        self.hover["at"] = widget
        box = self.on_hover(key) if callable(self.on_hover) else None
        if box is None:
            return
        x0, _y0, x1, y1 = _to_window(widget)

        def place(*_args):
            # 品の右に、上端をそろえて置く。右にはみ出すなら品の左へ、下にはみ出すなら上へずらす
            x = x1 if x1 + box.width <= Window.width else x0 - box.width
            x = max(0, min(x, Window.width - box.width))
            y = max(0, min(y1 - box.height, Window.height - box.height))
            if (box.x, box.y) != (x, y):
                box.pos = (x, y)
        box.bind(size=place)
        place()
        Window.add_widget(box)
        self.hover["box"] = box

    def hide_box(self):
        box = self.hover["box"]
        self.hover["box"] = None
        self.hover["at"] = None
        if box is not None and box.parent is not None:
            box.parent.remove_widget(box)

    # ------------------------------------------------------------ 押す・引きずる（ローダの `panels.DragDrop`）
    def pressed(self, info, _source):
        """品を押した。詳細に出す（画面を描き直す）。置ける品なら、そのまま引きずれる。"""
        self.hide_box()
        self.on_select(info["key"])

    def dropped(self, info, _source, role, cell):
        self.on_drop(info["key"], role, cell)

    def ghost(self, info):
        """引きずっている間に指の下に出す品の絵。"""
        cell = cell_px()
        return self.picture(info.get("image"), info.get("rarity"), info["w"] * cell, info["h"] * cell)

    # ------------------------------------------------------------ 組み立て
    def build_root(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        self.mover = panels.DragDrop(kit, ghost=self.ghost, on_press=self.pressed, on_drop_at=self.dropped,
                                     home=("grid",), lit=GOLD)
        self.body = BoxLayout(orientation="horizontal")
        return self.body

    def render(self, model):
        if self.body is None:
            return
        self.hide_box()
        if self.sub_label is not None:
            text = self.subtitle_text(model.get("subtitle"))
            if text and self.sub_label.text != text:
                self.sub_label.text = text
        self.body.clear_widgets()
        self.hover["targets"] = []
        self.ideas = {"cards": [], "rows": {}, "shown": None, "make": None}
        self.badges = {}
        self.mover.clear()
        for role, zone in (model.get("zones") or {}).items():
            WIDTHS[role] = int((zone.get("cells") or (WIDTHS.get(role, 1), 1))[0])
        flow = model.get("flow") or (False, False)
        total = float(sum(COLUMNS))
        columns = ((self.left, COLUMNS[0]), (self.middle, COLUMNS[1]), (self.right, COLUMNS[2]))
        for index, (builder, share) in enumerate(columns):
            column = builder(model)
            column.size_hint_x = share / total
            self.body.add_widget(column)
            if index < len(columns) - 1:
                self.body.add_widget(self.arrow(bool(flow[index]), top=index == 0))
        try:
            from kivy.clock import Clock
            from kivy.core.window import Window
            # 並べ直しが済んでから、マウスの下の品の箱を出し直す
            Clock.schedule_once(lambda _dt: self.on_mouse(None, Window.mouse_pos), 0.05)
        except Exception:
            pass

    def arrow(self, on, top):
        """列の間の矢印。次の列へ進めるときは金。1つ目は置き場の高さ、2つ目は「案を出す」の高さに置く。"""
        from kivy.graphics import Color, Line
        from kivy.uix.widget import Widget
        kit = self.kit
        widget = Widget(size_hint_x=None, width=kit.px(GAP))
        with widget.canvas:
            Color(*(GOLD if on else panels.FAINT))
            line = Line(width=kit.px(1.6))

        def place(*_args):
            half = kit.px(5)
            # `top`・`center_x` は pos・size の通知より後に更新されることがあるので、x・y・幅・高さから出す
            x = widget.x + widget.width / 2.0
            y = widget.y + widget.height - kit.px(210) if top else widget.y + kit.base * panels.BODY * 1.1 + kit.px(16)
            line.points = [x - half * 0.6, y + half * 1.6, x + half, y, x - half * 0.6, y - half * 1.6]
        widget.bind(pos=place, size=place)
        return widget

    def column_box(self, spacing=10):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        return kit.framed(BoxLayout(orientation="vertical", padding=kit.px(16), spacing=kit.px(spacing)))

    def head_row(self, left, right="", right_color=panels.FAINT, right_scale=panels.TICK):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.META * 1.6)
        head.add_widget(_line(kit, left, panels.META, panels.DIM, height=head.height))
        if right:
            head.add_widget(_line(kit, right, right_scale, right_color, halign="right", height=head.height))
        return head

    def picture(self, source, rarity, width, height, mark=None):
        """レア度の地に品の絵を置いた箱。"""
        from kivy.uix.floatlayout import FloatLayout
        holder = FloatLayout(size_hint=(None, None), size=(width, height))
        ui.paint_rarity(holder, rarity, mark)
        if _exists(source):
            image = _image(source, holder.size)
            image.pos = holder.pos
            holder.bind(pos=lambda wid, v, p=image: setattr(p, "pos", v))
            holder.add_widget(image)
        return holder

    def item(self, info, source, cell, mark=None):
        """押せて引きずれる品。`info` は {key, image, rarity, w, h, accepts}。"""
        widget = self.mover.item(info, source, size=(info["w"] * cell, info["h"] * cell))
        ui.paint_rarity(widget, info.get("rarity"), mark)
        if _exists(info.get("image")):
            image = _image(info["image"], widget.size)
            image.pos = widget.pos
            widget.bind(pos=lambda wid, v, p=image: setattr(p, "pos", v))
            widget.add_widget(image)
        if info.get("badge"):
            self.badges[info["key"]] = self.badge(widget, info["badge"])
        self.hover_target(widget, info["key"])
        return widget

    def badge(self, widget, mark):
        """品の右上の相性の印。暗い地に色つきの字。印のラベルを返す。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.label import Label
        kit = self.kit
        side = kit.px(22)
        label = kit._font(Label(text=mark, color=_mark_color(mark), font_size=kit.base * panels.TICK,
                                size_hint=(None, None), size=(side, side)))
        with label.canvas.before:
            Color(*BADGE_FILL)
            rect = Rectangle(size=label.size)

        def place(*_args):
            label.pos = (widget.x + widget.width - side - 2, widget.y + widget.height - side - 2)
            rect.pos = label.pos
        widget.bind(pos=place, size=place)
        place()
        widget.add_widget(label)
        return label

    def cells(self, cols, rows, cell):
        """マス目の入れ物。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.relativelayout import RelativeLayout
        layout = RelativeLayout(size_hint=(None, None), size=(cols * cell, rows * cell))
        with layout.canvas.before:
            for gx in range(cols):
                for gy in range(rows):
                    Color(*CELL_LINE)
                    Rectangle(pos=(gx * cell, gy * cell), size=(cell, cell))
                    Color(*CELL_FILL)
                    Rectangle(pos=(gx * cell + 1, gy * cell + 1), size=(cell - 2, cell - 2))
        return layout

    # ------------------------------------------------------------ 左: 所持品
    def left(self, model):
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        # 6段のグリッドの下に2つの欄を置くので、間を詰める
        box = self.column_box(spacing=4)
        box.add_widget(self.head_row(i18n.game("所持品")))          # ゲームの所持品の見出しと同じ訳
        grid = self.grid(model.get("grid") or {})
        holder = AnchorLayout(size_hint_y=None, height=grid.height)
        holder.add_widget(grid)
        box.add_widget(holder)
        box.add_widget(_divider(kit))
        box.add_widget(self.head_row(t("品の詳細")))
        box.add_widget(self.detail_lines(model.get("detail")))
        box.add_widget(Widget())
        box.add_widget(_divider(kit))
        shares = model.get("shares") or {}
        ghost = shares.get("ghost")
        total = ""
        if shares.get("rows") or ghost:
            total = _num(shares.get("total"))
            if ghost:
                total = "[size={}][color={}]+{} →[/color][/size]  {}".format(
                    int(kit.base * panels.TICK), panels.hex_of(GOLD), _num(ghost.get("add")), total)
        box.add_widget(self.head_row(t("素材のレベル"), total, panels.TEXT, panels.BODY))
        box.add_widget(self.share_block(shares))
        return box

    def detail_lines(self, info):
        """押した品。レア度の四角と名前、種類と数、説明（2行まで）。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = kit.stack(spacing=3)
        if not info:
            return box
        height = kit.base * panels.BODY * 1.5
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(8))
        row.add_widget(_chip(kit, info.get("rarity"), 11))
        row.add_widget(_line(kit, info.get("name") or "", panels.BODY, panels.TEXT, height=height))
        box.add_widget(row)
        box.add_widget(_line(kit, info.get("kind") or "", panels.TICK, panels.DIM))
        description = info.get("description") or ""
        text = _line(kit, description, panels.TICK, panels.DIM, height=kit.base * panels.TICK * 1.5 * 2)
        text.shorten = False
        text.markup = False
        text.valign = "top"
        text.max_lines = 2
        text.bind(width=lambda w, value: setattr(w, "text", clip_lines(w, description, value, 2)))
        box.add_widget(text)
        return box

    def share_block(self, shares):
        """置いた品ごとに、価値（暗い帯）のうち素材のレベルへ効く分（緑の帯）と数。押した品を置いたときの分は金の枠の行。"""
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        block = kit.stack(spacing=2)
        rows = [dict(row, ghost=False) for row in shares.get("rows") or []]
        ghost = shares.get("ghost")
        if ghost:
            rows.append(dict(ghost, ghost=True, top=False))
        most = max([1.0] + [float(row.get("price") or 0) for row in rows])
        height = kit.base * panels.TICK * 1.35
        for entry in rows:
            faint = entry["ghost"]
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(8))
            color = GOLD if faint else (panels.TEXT if entry.get("top") else panels.DIM)
            name = _line(kit, entry.get("name") or "", panels.TICK, color, height=height)
            name.size_hint_x = 1.3
            row.add_widget(name)
            bar = Widget()

            def place(widget, _value, entry=entry, faint=faint):
                thick = kit.px(6)
                y = widget.y + (widget.height - thick) / 2.0
                full = widget.width * float(entry.get("price") or 0) / most
                part = widget.width * float(entry.get("used") or 0) / most
                widget.canvas.clear()
                with widget.canvas:
                    if faint:
                        Color(*panels.FAINT)
                        Line(rectangle=(widget.x, y, max(1, full), thick), width=1)
                        Color(*GOLD)
                        Line(rectangle=(widget.x, y, max(1, part), thick), width=1)
                    else:
                        Color(*TRACK)
                        Rectangle(pos=(widget.x, y), size=(full, thick))
                        Color(*GREEN)
                        Rectangle(pos=(widget.x, y), size=(part, thick))
            bar.bind(pos=place, size=place)
            row.add_widget(bar)
            amount = _num(entry.get("add" if faint else "used"))
            side = _line(kit, ("+{}" if faint else "{}").format(amount), panels.TICK, GOLD if faint else panels.TEXT,
                         halign="right", height=height)
            side.size_hint_x = 0.35
            row.add_widget(side)
            block.add_widget(row)
        return block

    def grid(self, grid):
        cell = grid.get("cell") or cell_px()
        cols, rows = int(grid.get("cols") or 4), int(grid.get("rows") or 6)
        layout = self.cells(cols, rows, cell)
        for info in grid.get("items") or []:
            # 置いた道具はなくならないので、白い枠だけ付けて明るいまま
            mark = GOLD if info.get("selected") else (panels.LINE if info.get("role") == "tool" else None)
            widget = self.item(info, "grid", cell, mark)
            widget.pos = (info["x"] * cell, info["y"] * cell)
            if info.get("dim"):
                widget.opacity = DIMMED
            layout.add_widget(widget)
        return layout

    # ------------------------------------------------------------ 中: 置き場と見込み
    def middle(self, model):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        box = self.column_box()
        zones = model.get("zones") or {}
        cell = zone_cell(kit)
        tall = max([1] + [int((zones.get(role) or {}).get("cells", (1, 1))[1]) for role in ROLES])
        head_h = kit.base * panels.META * 1.6
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=head_h + kit.px(4) + tall * cell)
        for index, role in enumerate(ROLES):
            if index:
                row.add_widget(Widget())
            row.add_widget(self.zone(role, zones.get(role) or {}, cell, head_h))
        box.add_widget(row)
        box.add_widget(self.text_input(model.get("text") or "", model.get("text_hint") or "",
                                       bool(model.get("editable", True))))
        forecast = model.get("forecast") or model.get("outcome")
        if forecast:
            box.add_widget(_divider(kit))
            box.add_widget(self.forecast_block(forecast))
        box.add_widget(Widget())
        box.add_widget(self.wide_button(model.get("ask") or {}, self.on_ask))
        return box

    def zone(self, role, zone, cell, head_h):
        """置き場1つ。名前（素材は置いた数の四角）と、マス目。品は持ち物と同じ大きさで、入口が決めたマス（離した場所）に並ぶ。"""
        from kivy.graphics import Color, Line
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        cols, rows = [int(n) for n in zone.get("cells") or (1, 1)]
        block = BoxLayout(orientation="vertical", size_hint=(None, None), width=cols * cell, spacing=kit.px(4))
        block.pos_hint = {"top": 1}
        block.height = head_h + kit.px(4) + rows * cell
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=head_h, spacing=kit.px(8))
        title = kit.label(t(ROLE_TITLES[role]) if role in ROLE_TITLES else role, panels.META, panels.DIM, wrap=False)
        title.pos_hint = {"center_y": 0.5}
        head.add_widget(title)
        if zone.get("slots"):
            head.add_widget(_pips(kit, len(zone.get("items") or []), int(zone["slots"])))
        head.add_widget(Widget())
        block.add_widget(head)
        layout = self.cells(cols, rows, cell)
        for info in zone.get("items") or []:
            widget = self.item(info, role, cell, GOLD if info.get("selected") else None)
            widget.pos = (info["x"] * cell, (rows - info["y"] - info["h"]) * cell)
            layout.add_widget(widget)
        # 枠は品の上に描く（マス目の入れ物の `canvas.after` は入れ物の座標に直らないので、上に重ねた子に描く）
        frame = Widget(size_hint=(None, None), size=layout.size, pos=(0, 0))
        with frame.canvas:
            color = Color(*CLEAR)
            Line(rectangle=(1, 1, cols * cell - 2, rows * cell - 2), width=kit.px(1.2))
        layout.add_widget(frame)
        self.mover.zone(role, layout, color, cells=(cols, rows, cell))
        block.add_widget(layout)
        return block

    def text_input(self, text, hint, editable):
        from kivy.uix.textinput import TextInput
        kit = self.kit
        height = kit.base * panels.BODY * 2.2
        pad_y = max(0, (height - kit.base * panels.BODY * 1.35) / 2.0)
        box = kit._font(TextInput(text=text, multiline=False, size_hint_y=None, height=height,
                                  font_size=kit.base * panels.BODY, foreground_color=panels.TEXT,
                                  background_normal="", background_active="", background_disabled_normal="",
                                  background_color=INPUT_FILL, cursor_color=panels.TEXT,
                                  disabled_foreground_color=panels.DIM, hint_text=hint,
                                  hint_text_color=panels.FAINT,
                                  padding=(kit.px(12), pad_y, kit.px(12), pad_y), write_tab=False))
        box.disabled = not editable
        box.bind(text=lambda _w, value: self.on_text(value))
        return kit.framed(box, color=panels.LINE if editable else panels.FAINT)

    def forecast_block(self, info):
        """数の名前と、方向ごとの帯（名前・幅・レア度の四角）。いちばん上の帯に、素材のレベルと到達点の数を書く。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        block = kit.stack(spacing=2)
        block.add_widget(self.head_row(info.get("label") or ""))
        name_width = _name_width(kit, [entry.get("name") for entry in info.get("rows") or []], panels.META,
                                 kit.base * panels.META * 2.6)
        for index, entry in enumerate(info.get("rows") or []):
            data = dict(entry, scale_lo=info["scale_lo"], scale_hi=info["scale_hi"], head=index == 0)
            bar = RangeBar(kit, data)
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=bar.height, spacing=kit.px(8))
            name = _line(kit, entry.get("name") or "", panels.META, panels.TEXT, height=kit.base * panels.META * 1.5)
            name.size_hint = (None, None)
            name.width = name_width
            # 帯は下に寄っているので、名前とレア度の四角も帯の高さに合わせて下へ置く
            # （作った後の帯は、下にできた価値の数があるぶん上がる）
            lift = {"y": getattr(bar, "bar_lift", 0) / float(max(1.0, bar.height))}
            name.pos_hint = dict(lift)
            row.add_widget(name)
            row.add_widget(bar)
            chip = _chip(kit, entry.get("rarity"), 11)
            chip.size_hint_y = None
            chip.height = name.height
            chip.pos_hint = dict(lift)
            row.add_widget(chip)
            block.add_widget(row)
        return block

    def wide_button(self, info, on_press, key=None):
        """幅いっぱいのボタン。`info` は {text, enabled, note}。押せないときは `note`（無ければ `text` を薄く）。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        enabled = bool(info.get("enabled"))
        button = _classes()["box"](orientation="horizontal", size_hint_y=None, height=kit.base * panels.BODY * 2.2,
                                   padding=(kit.px(14), 0))
        kit.framed(button, color=panels.LINE if enabled else panels.FAINT)
        text = info.get("text") or ""
        if not enabled and info.get("note"):
            text = info["note"]
        button.add_widget(_line(kit, text, panels.BODY, panels.TEXT if enabled else panels.DIM, halign="center",
                                height=button.height))
        if enabled:
            button.bind(on_release=(lambda *_a: on_press(key)) if key is not None else (lambda *_a: on_press()))
        holder = BoxLayout(size_hint_y=None, height=button.height)
        holder.add_widget(button)
        return holder

    # ------------------------------------------------------------ 右: 案とできた品
    def right(self, model):
        from kivy.uix.widget import Widget
        kit = self.kit
        # 案の行3つの下に絵の置き場（4マスぶんの高さ）を置くので、間を詰める
        box = self.column_box(spacing=6)
        result = model.get("result")
        if result or not model.get("cards"):
            self.details = {"cards": [], "cell": None, "blocks": {}}
        if result:
            box.add_widget(self.head_row(t("できた品")))
            box.add_widget(self.detail_block(result, made=True))
            box.add_widget(Widget())
            box.add_widget(self.wide_button({"text": result.get("again") or t(AGAIN_LABEL), "enabled": True},
                                            self.on_again))
            return box
        box.add_widget(self.head_row(t("案")))
        cards = model.get("cards") or []
        if not cards:
            if model.get("cards_note"):
                box.add_widget(kit.label(model["cards_note"], panels.META, panels.DIM))
            box.add_widget(Widget())
            return box
        if self.details["cell"] != cell_px() or not _same_cards(self.details["cards"], cards):
            self.details = {"cards": cards, "cell": cell_px(), "blocks": {}}
        rows = {}
        for card in cards:
            rows[card["key"]] = self.idea_row(card)
            box.add_widget(rows[card["key"]])
        box.add_widget(_divider(kit))
        chosen = next((card for card in cards if card.get("chosen")), cards[0])
        box.add_widget(self.idea_detail(chosen))
        box.add_widget(Widget())
        make = self.make_button(chosen)
        box.add_widget(make)
        self.ideas = {"cards": cards, "rows": rows, "shown": chosen["key"], "make": make}
        if len(self.details["blocks"]) < len(cards):
            from kivy.clock import Clock
            # 並べ直しが済んで下の欄の幅が決まってから、残りの案の分を作る
            Clock.schedule_once(self.prepare_details, 0.05)
        return box

    def make_button(self, card):
        """選んだ案の「これを作る」。"""
        return self.wide_button({"text": card.get("button") or t(MAKE_LABEL), "enabled": card.get("enabled"),
                                 "note": card.get("reason")}, self.on_make, key=card["key"])

    def idea_detail(self, card):
        """案の下の欄。作ってあればそれを返す（前の列に載ったままなら外す）。"""
        block = self.details["blocks"].get(card["key"])
        if block is None:
            block = self.details["blocks"][card["key"]] = self.detail_block(card)
        if block.parent is not None:
            block.parent.remove_widget(block)
        block.size_hint_x = 1
        return block

    def prepare_details(self, *_args):
        """まだ作っていない案の下の欄を、出している欄と同じ幅で作っておく。"""
        shown = self.details["blocks"].get(self.ideas["shown"])
        if shown is None or shown.parent is None:
            return
        for card in self.ideas["cards"]:
            if card["key"] not in self.details["blocks"]:
                block = self.details["blocks"][card["key"]] = self.detail_block(card)
                block.size_hint_x = None
                block.width = shown.width

    def choose(self, cards):
        """別の案を選んだ。案の行・下の欄・「これを作る」・置き場の品の相性の印だけを替える。

        `cards` は選び直した後の案の並び。出している案と中身が違う、または印を付ける品が違うなら、
        何もせずに偽を返す（呼んだ側が `render` で全部を描き直す）。
        """
        ideas = self.ideas
        chosen = next((card for card in cards if card.get("chosen")), None)
        if chosen is None or not ideas["rows"] or not _same_cards(ideas["cards"], cards):
            return False
        marks = chosen.get("marks_by_key") or {}
        if set(marks) != set(self.badges):
            return False
        before = {card["key"]: bool(card.get("chosen")) for card in ideas["cards"]}
        for card in cards:
            if bool(card.get("chosen")) != before[card["key"]]:
                row = self.idea_row(card)
                _swap(ideas["rows"][card["key"]], row)
                ideas["rows"][card["key"]] = row
        if chosen["key"] != ideas["shown"]:
            _swap(self.details["blocks"][ideas["shown"]], self.idea_detail(chosen))
            make = self.make_button(chosen)
            _swap(ideas["make"], make)
            ideas["make"], ideas["shown"] = make, chosen["key"]
        ideas["cards"] = cards
        for key, mark in marks.items():
            label = self.badges[key]
            if label.text != mark:
                label.text, label.color = mark, _mark_color(mark)
        return True

    def idea_row(self, card):
        """案の1行。方向と種類（変わるなら金）、レア度の四角と名前と見込みの幅の数、細い帯。押した瞬間に下の欄に出る。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        on = bool(card.get("chosen"))
        line_h = kit.base * panels.TICK * 1.5
        name_h = kit.base * panels.BODY * 1.5
        bar_h = kit.px(10)
        row = _classes()["box"](orientation="vertical", size_hint_y=None, padding=(kit.px(12), kit.px(6)),
                                spacing=kit.px(2), height=line_h + name_h + bar_h + kit.px(6) * 2 + kit.px(2) * 2)
        kit.framed(row, color=GOLD if on else panels.FAINT)
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=line_h)
        slant = "[color={}]{}[/color]".format(panels.hex_of(GOLD if on else panels.DIM), card.get("slant") or "")
        if card.get("marks"):
            slant += "  " + _marks_markup(card["marks"])
        head.add_widget(_line(kit, slant, panels.TICK, panels.DIM, height=line_h))
        head.add_widget(_line(kit, card.get("type") or "", panels.TICK, GOLD if card.get("changed") else panels.DIM,
                              halign="right", height=line_h))
        row.add_widget(head)
        middle = BoxLayout(orientation="horizontal", size_hint_y=None, height=name_h, spacing=kit.px(8))
        middle.add_widget(_chip(kit, card.get("rarity"), 10))
        middle.add_widget(_line(kit, card.get("name") or "", panels.BODY, panels.TEXT if on else panels.DIM,
                                height=name_h))
        # 見込みの数は案どうしを比べる数なので切らない（狭いウィンドウでは名前の側が縮む）
        span = _line(kit, card.get("range_text") or "", panels.TICK, panels.TEXT, halign="right", height=name_h)
        span.shorten = False
        span.texture_update()
        span.size_hint_x = None
        span.width = span.texture_size[0] + kit.px(2)
        middle.add_widget(span)
        row.add_widget(middle)
        row.add_widget(self.thin_bar(card, bar_h))
        row.bind(on_press=lambda *_a, key=card.get("key"): self.on_choose(key))
        return row

    def thin_bar(self, info, height):
        """数を書かない細い帯（案の行）。目盛りは下の欄の帯と同じ。白い線が素材のレベル、金の線が到達点。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget
        kit = self.kit
        bar = Widget(size_hint_y=None, height=height)
        if info.get("lo") is None:
            return bar
        lo, hi = float(info["lo"]), float(info["hi"])
        mat, top = float(info["mat"]), float(info["top"])
        scale_lo, scale_hi = float(info["scale_lo"]), float(info["scale_hi"])
        with bar.canvas:
            Color(*TRACK)
            track = Rectangle()
            Color(*DOWN)
            down = Rectangle()
            Color(*GREEN)
            fill = Rectangle()
            Color(*panels.TEXT)
            mat_tick = Rectangle()
            Color(*GOLD)
            top_tick = Rectangle()

        def place(*_args):
            thick = kit.px(4)
            span = max(1e-6, scale_hi - scale_lo)

            def px(v):
                return bar.x + (max(scale_lo, min(scale_hi, v)) - scale_lo) / span * bar.width
            y = bar.y + (bar.height - thick) / 2.0
            track.pos, track.size = (bar.x, y), (bar.width, thick)
            if lo < mat:
                down.pos, down.size = (px(lo), y), (max(0, px(min(mat, hi)) - px(lo)), thick)
                fill.pos, fill.size = (px(mat), y), (max(0, px(hi) - px(mat)), thick)
            else:
                down.size = (0, 0)
                fill.pos, fill.size = (px(lo), y), (max(kit.px(3), px(hi) - px(lo)), thick)
            mat_tick.pos, mat_tick.size = (px(mat) - kit.px(1), bar.y), (kit.px(2), bar.height)
            top_tick.pos, top_tick.size = (px(top) - kit.px(1), bar.y), (kit.px(2), bar.height)
        bar.bind(pos=place, size=place)
        return bar

    def left_row(self, name, image):
        """残る物。小さい絵と名前。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        side = kit.px(28)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=side, spacing=kit.px(8))
        if _exists(image):
            row.add_widget(self.picture(image, None, side, side))
        row.add_widget(_line(kit, name, panels.TICK, panels.DIM, height=side))
        return row

    def skill_rows(self, skill):
        """作った後の熟練。次の★までの進みの帯（★が上がった回は金で満ちる）と、★の数と次の★までの回数。
        到達点が動いたら、その下に前と後の数。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        height = kit.base * panels.TICK * 1.6
        rose = bool(skill.get("rose"))
        need = max(1, int(skill.get("need") or 1))
        done = max(0, min(need, int(skill.get("done") or 0)))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(10))
        name = _line(kit, t("熟練"), panels.TICK, panels.DIM, height=height)
        name.size_hint_x = None
        name.width = _name_width(kit, [name.text], panels.TICK, kit.base * panels.TICK * 2.6)
        row.add_widget(name)
        thick = kit.px(10)
        bar = Widget()

        def draw(*_args):
            bar.canvas.clear()
            y = bar.y + (bar.height - thick) / 2.0
            with bar.canvas:
                Color(*TRACK)
                Rectangle(pos=(bar.x, y), size=(bar.width, thick))
                Color(*(GOLD if rose else GREEN))
                Rectangle(pos=(bar.x, y), size=(bar.width * done / float(need), thick))
        bar.bind(pos=draw, size=draw)
        row.add_widget(bar)
        text = "[color={}]{}[/color]".format(panels.hex_of(GOLD), skill.get("stars") or "")
        if skill.get("note"):
            text += " " + skill["note"]
        # 字は切らずに全部出し、帯が残りの幅を取る
        note = _line(kit, text, panels.TICK, panels.DIM, height=height)
        note.shorten = False
        note.texture_update()
        note.size_hint_x = None
        note.width = note.texture_size[0] + kit.px(2)
        row.add_widget(note)
        rows = [row]
        if skill.get("top"):
            before, after = skill["top"]
            rows.append(kit.label(panels.markup([(t("到達点"), panels.DIM),
                                                 (t(TOP_CHANGE, before=before, after=after), GOLD)]),
                                  panels.TICK, use_markup=True))
        return rows

    def detail_block(self, info, made=False):
        """選んだ案か、できた品。左に絵の置き場（2×4 マスぶん。絵は等倍で上に寄せる）、右に字、下に説明。"""
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        cell = cell_px()
        block = kit.stack(spacing=6)
        w = max(1, min(WELL[0], int(info.get("w") or 1)))
        h = max(1, min(WELL[1], int(info.get("h") or 1)))
        well_h = WELL[1] * cell
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=well_h, spacing=kit.px(16))
        well = AnchorLayout(anchor_x="center", anchor_y="top", size_hint=(None, None), size=(WELL[0] * cell, well_h))
        well.pos_hint = {"top": 1}
        picture = self.picture(info.get("image"), info.get("rarity"), w * cell, h * cell, GOLD if made else None)
        if made:
            self.hover_target(picture, info.get("key"))
        well.add_widget(picture)
        top.add_widget(well)
        side = kit.stack(spacing=4)
        side.pos_hint = {"top": 1}
        if not made:
            side.add_widget(_line(kit, info.get("slant") or "", panels.TICK, GOLD))
        side.add_widget(kit.label(info.get("name") or "", panels.NAME, wrap=True))
        side.add_widget(kit.label(info.get("kind") or "", panels.TICK, panels.DIM))
        if made:
            for label, value in info.get("rows") or []:
                side.add_widget(kit.labeled(label, value))
        else:
            if info.get("lo") is not None:
                side.add_widget(_line(kit, info.get("label") or "", panels.TICK, panels.DIM))
                side.add_widget(RangeBar(kit, info))
                if info.get("stat_text"):
                    side.add_widget(_line(kit, info["stat_text"], panels.TICK, panels.TEXT))
            side.add_widget(_clipped(kit, info.get("method") or "", panels.META, panels.TEXT, 2))
        if info.get("left"):
            side.add_widget(self.left_row(info["left"], info.get("left_image")))
        if made and info.get("skill"):
            for row in self.skill_rows(info["skill"]):
                side.add_widget(row)
        # 字が絵の置き場より長くなったら、下の説明を押し下げる
        side.bind(height=lambda _w, value: setattr(top, "height", max(well_h, value)))
        top.add_widget(side)
        block.add_widget(top)
        if info.get("description"):
            block.add_widget(_clipped(kit, info["description"], panels.TICK, panels.DIM, 3))
        return block


class RangeBar(object):
    """価値の見込みの幅の帯。幅を緑、素材のレベルを割る部分を暗い赤、素材のレベルに白い線、到達点に金の線。

    `head` が真なら、帯の上に「素材 n」「到達点 n」の字を書く（見込みのいちばん上の帯だけ）。
    `made` があれば（作った後）、できた価値に白い太い線を重ね、帯の下に三角とその数を書く。
    """

    def __new__(cls, kit, info):
        from kivy.graphics import Color, Rectangle, Triangle
        from kivy.uix.label import Label
        from kivy.uix.relativelayout import RelativeLayout
        lo, hi = float(info["lo"]), float(info["hi"])
        mat, top = float(info["mat"]), float(info["top"])
        head = bool(info.get("head"))
        made = float(info["made"]) if info.get("made") is not None else None
        line_h = kit.base * panels.TICK * 1.5
        bar_h = kit.px(12)
        tri = kit.px(7)
        made_h = kit.base * panels.BODY * 1.4
        below = tri * 1.6 + made_h if made is not None else 0
        height = (line_h if head else 0) + line_h + bar_h + kit.px(5) + kit.px(6) + below
        layout = RelativeLayout(size_hint_y=None, height=height)
        scale_lo, scale_hi = float(info["scale_lo"]), float(info["scale_hi"])
        with layout.canvas:
            Color(*TRACK)
            track = Rectangle()
            Color(*DOWN)
            down = Rectangle()
            Color(*GREEN)
            fill = Rectangle()
            Color(*panels.TEXT)
            mat_tick = Rectangle()
            Color(*GOLD)
            top_tick = Rectangle()
            if made is not None:
                Color(*panels.TEXT)
                made_tick = Rectangle()
                made_mark = Triangle()

        def label(text, color, scale=panels.TICK):
            widget = kit._font(Label(text=text, color=color, font_size=kit.base * scale, size_hint=(None, None)))
            widget.texture_update()
            widget.size = widget.texture_size
            layout.add_widget(widget)
            return widget
        lo_label = label(str(int(lo)), panels.TEXT)
        hi_label = label(str(int(hi)) if int(hi) != int(lo) else "", panels.TEXT)
        mat_label = label(t(MAT_TICK, mat=_num(mat)), panels.TEXT) if head else None
        top_label = label(t(TOP_TICK, top=int(top)), GOLD) if head else None
        made_label = label(_num(made), panels.TEXT, panels.BODY) if made is not None else None

        def place(*_args):
            w = layout.width
            pad = kit.px(10)
            span = max(1e-6, scale_hi - scale_lo)

            def px(v):
                return pad + (max(scale_lo, min(scale_hi, v)) - scale_lo) / span * (w - pad * 2)
            y = kit.px(5) + below
            if made is not None:
                x = px(made)
                made_tick.pos, made_tick.size = (x - kit.px(2), y - kit.px(3)), (kit.px(4), bar_h + kit.px(6))
                tip = y - kit.px(4)
                made_mark.points = [x, tip, x - tri, tip - tri * 1.2, x + tri, tip - tri * 1.2]
                made_label.pos = (min(max(0, x - made_label.width / 2.0), w - made_label.width),
                                  tip - tri * 1.2 - made_label.height)
            track.pos, track.size = (pad, y), (w - pad * 2, bar_h)
            if lo < mat:
                down.pos, down.size = (px(lo), y), (max(0, px(min(mat, hi)) - px(lo)), bar_h)
                fill.pos, fill.size = (px(mat), y), (max(0, px(hi) - px(mat)), bar_h)
            else:
                down.size = (0, 0)
                fill.pos, fill.size = (px(lo), y), (max(kit.px(3), px(hi) - px(lo)), bar_h)
            reach_up = bar_h + kit.px(10) + (line_h if head else 0)
            mat_tick.pos, mat_tick.size = (px(mat) - kit.px(1), y - kit.px(5)), (kit.px(2), reach_up)
            top_tick.pos, top_tick.size = (px(top) - kit.px(1), y - kit.px(5)), (kit.px(2), reach_up)
            lo_label.pos = (px(lo) - lo_label.width / 2.0, y + bar_h + kit.px(2))
            hi_label.pos = (px(hi) - hi_label.width / 2.0, y + bar_h + kit.px(2))
            if hi_label.x - lo_label.right < kit.px(4):            # 幅が狭くて重なるときは、下の値を左へ、上の値を右へ寄せる
                lo_label.x = max(0, px(lo) - lo_label.width - kit.px(2))
                hi_label.x = min(max(px(hi) + kit.px(2), lo_label.right + kit.px(4)), w - hi_label.width)
                if hi_label.x - lo_label.right < kit.px(4):        # 右の端でも重なるなら、下の値を左へ送る
                    lo_label.x = max(0, hi_label.x - lo_label.width - kit.px(4))
            if head:
                top_y = y + bar_h + kit.px(2) + line_h
                mat_label.pos = (min(max(0, px(mat) - mat_label.width / 2.0), w - mat_label.width), top_y)
                top_label.pos = (min(max(0, px(top) - top_label.width / 2.0), w - top_label.width), top_y)
                # 素材のレベルが到達点に近くて字が重なるときは、左の線の字を左へ、足りなければ右の線の字を右へ寄せる
                first, second = (mat_label, top_label) if mat < top else (top_label, mat_label)
                if second.x - first.right < kit.px(6):
                    first.x = max(0, second.x - first.width - kit.px(6))
                    second.x = min(max(second.x, first.right + kit.px(6)), max(0, w - second.width))
        layout.bind(size=place, pos=place)
        place()
        #: 帯の下端の高さ（行の名前とレア度の四角を帯にそろえる）
        layout.bar_lift = below
        return layout
