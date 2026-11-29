# -*- coding: utf-8 -*-
"""鍛冶場の画面と、打ち込み・仕上がりの帯を描く。中身（辞書）は入口（`blacksmith_overhaul.py`）が組む。

    win = window.ForgeWindow(app, model, on_item=fn, on_forge=fn, on_clear=fn, on_dismiss=fn)
    win.render(model)                  # 選び直したときに描き直す
    band = window.Band(store); band.show(app, model); band.fraction(); band.hide()

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）。品の絵はゲームの所持品と同じ1マス 64px
（横縦の比が 1.6 未満の窓では 48px）、地はローダの `ui.paint_rarity`（ゲームの所持品と同じレア度の見せ方）。
強調の色は金（選んだ品・鍛えた段・+n）と、仕上がりの幅の緑だけ。
Kivy は関数の中でだけ読む。
"""
import os
import time

from instantale_modloader import panels, ui

GOLD = (0.87, 0.75, 0.35, 1)
GREEN = (0.40, 0.73, 0.42, 1)
#: 今より下がる部分。0.47,0.25,0.23 では黒地で茶色に沈んだ（本人「もう少し明るく」）
DOWN = (0.78, 0.38, 0.33, 1)
TRACK = (0.22, 0.22, 0.22, 1)
CELL_FILL = (0.015, 0.012, 0.012, 1)
CELL_LINE = (0.18, 0.18, 0.17, 1)
DIMMED = 0.35
#: 3列の幅の比（1920 幅の画面で 450・544・450。本人の指定）。
COLUMNS = (450, 544, 450)
FACE = 148
GAUGE_ZONES = (("鈍", 0.18, (0.27, 0.20, 0.20, 1)), ("並", 0.36, (0.35, 0.35, 0.35, 1)),
               ("良", 0.45, GREEN), ("会心", 0.55, GOLD), ("良", 0.64, GREEN), ("並", 0.82, (0.35, 0.35, 0.35, 1)),
               ("鈍", 1.0, (0.27, 0.20, 0.20, 1)))
TONES = {"up": GREEN, "same": panels.DIM, "down": (0.80, 0.45, 0.40, 1), "gold": GOLD,
         "text": panels.TEXT, "dim": panels.DIM, "faint": panels.FAINT}

_CLASSES = {}


def _classes():
    found = _CLASSES.get("press")
    if found is None:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout

        class ForgePress(ButtonBehavior, FloatLayout):
            pass

        class ForgePressBox(ButtonBehavior, BoxLayout):
            pass

        class ForgeBand(FloatLayout):
            """押下を受け取らない（下の選択肢のボタンへ素通しする）。"""

            def on_touch_down(self, touch):
                return False

            def on_touch_move(self, touch):
                return False

            def on_touch_up(self, touch):
                return False

        class ForgeStrike(FloatLayout):
            """打ち込みの間、画面のどこを押しても打つ（左の選択肢のボタンの上だけはボタンへ通す）。"""
            on_strike = None
            passes = ()

            def on_touch_down(self, touch):
                for widget in self.passes or ():
                    try:
                        if widget.get_root_window() is not None and widget.opacity > 0 and \
                                widget.collide_point(*widget.to_widget(*touch.pos)):
                            return False
                    except Exception:
                        continue
                if callable(self.on_strike):
                    try:
                        self.on_strike()
                    except Exception:
                        pass
                return True

            def on_touch_move(self, touch):
                return False

            def on_touch_up(self, touch):
                return False

        found = _CLASSES["press"] = {"press": ForgePress, "box": ForgePressBox, "band": ForgeBand,
                                     "strike": ForgeStrike}
    return found


def cell_px():
    """所持品の1マス（px）。ゲームの所持品のマスは拡縮されない（1920×1080 でも 64px）。4:3 の窓では 48px。"""
    try:
        from kivy.core.window import Window
        ratio = float(Window.width) / max(1.0, float(Window.height))
    except Exception:
        ratio = 16 / 9.0
    return 64 if ratio >= 1.6 else 48


def _image(source, size=None):
    """絵（ドット絵が滲まないよう拡大は最近傍）。`size` を渡すとその大きさの箱。"""
    from kivy.uix.image import Image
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
    """絵が引けるか。ゲームの外の絵（`128_` の同梱の絵など）は Kivy の探し先（`resource_add_path`）で見る。"""
    if not isinstance(path, str) or not path:
        return False
    if os.path.isfile(path):
        return True
    try:
        from kivy.resources import resource_find
        return resource_find(path) is not None
    except Exception:
        return False


#: 立ち絵から顔を切り出す範囲（絵の幅・高さに対する割合。左, 上, 一辺）。ゲームの立ち絵は縦長の全身で、
#: 頭は上から 1 割ほど下の中央にある。ゲームの顔の絵（`face`）は人物によって腕などの切り抜きになる。
HEAD_CROP = (0.30, 0.06, 0.40)


def _head_image(path):
    """立ち絵の上の方を切り出した顔。読めなければ None。"""
    try:
        from kivy.core.image import Image as CoreImage
        from kivy.uix.image import Image
        texture = CoreImage(path).texture
        w, h = texture.size
        side = int(w * HEAD_CROP[2])
        x = int(w * HEAD_CROP[0])
        top = int(h * HEAD_CROP[1])
        region = texture.get_region(x, max(0, h - top - side), side, side)
        try:
            image = Image(texture=region, fit_mode="contain")
        except TypeError:
            image = Image(texture=region, allow_stretch=True, keep_ratio=True)
        return image
    except Exception:
        return None


def _text_width(kit, text, scale):
    """字の幅（px）。"""
    from kivy.uix.label import Label
    label = kit._font(Label(text=text, font_size=kit.base * scale))
    label.texture_update()
    return float(label.texture_size[0])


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


def _divider(kit):
    from kivy.uix.widget import Widget
    return _fill(Widget(size_hint_y=None, height=max(1, int(round(kit.px(1))))), panels.FAINT)


class ForgeWindow(object):
    """鍛冶場の画面を1枚持つ。`render` で中身を描き直す。"""

    def __init__(self, app, model, *, on_item, on_forge, on_clear, on_dismiss, on_auto=None, write=None):
        self.app = app
        self.on_item = on_item
        self.on_forge = on_forge
        self.on_clear = on_clear
        self.on_auto = on_auto or (lambda: None)
        self.write = write
        self.body = None
        self.kit = None
        self.view = panels.open_window(app, "鍛冶場", self.build_root, subtitle=model.get("subtitle") or "",
                                       on_dismiss=on_dismiss)
        self.render(model)

    def dismiss(self):
        try:
            self.view.dismiss()
        except Exception:
            pass

    def build_root(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        self.body = BoxLayout(orientation="horizontal", spacing=kit.px(20))
        return self.body

    def render(self, model):
        if self.body is None:
            return
        self.body.clear_widgets()
        total = float(sum(COLUMNS))
        for builder, share in ((self.left, COLUMNS[0]), (self.middle, COLUMNS[1]), (self.right, COLUMNS[2])):
            column = builder(model)
            column.size_hint_x = share / total
            self.body.add_widget(column)

    # ------------------------------------------------------------ 左: 所持品と選んだ品
    def column_box(self):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        return kit.framed(BoxLayout(orientation="vertical", padding=kit.px(16), spacing=kit.px(10)))

    def left(self, model):
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        box = self.column_box()
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.META * 1.6)
        head.add_widget(_line(kit, "所持品", panels.META, panels.DIM))
        head.add_widget(_line(kit, model.get("grid_hint") or "", panels.TICK, panels.FAINT, halign="right"))
        box.add_widget(head)
        grid = self.grid(model.get("grid") or {})
        holder = AnchorLayout(size_hint_y=None, height=grid.height)
        holder.add_widget(grid)
        box.add_widget(holder)
        box.add_widget(_divider(kit))
        box.add_widget(self.selected(model.get("selected"), model.get("empty_note") or ""))
        furnace = model.get("furnace")
        if furnace is not None:
            box.add_widget(_divider(kit))
            box.add_widget(self.furnace(furnace))
        box.add_widget(Widget())
        return box

    def grid(self, grid):
        from kivy.graphics import Color, Rectangle
        from kivy.uix.relativelayout import RelativeLayout
        cell = grid.get("cell") or cell_px()
        cols, rows = int(grid.get("cols") or 4), int(grid.get("rows") or 6)
        layout = RelativeLayout(size_hint=(None, None), size=(cols * cell, rows * cell))
        with layout.canvas.before:
            for gx in range(cols):
                for gy in range(rows):
                    Color(*CELL_LINE)
                    Rectangle(pos=(gx * cell, gy * cell), size=(cell, cell))
                    Color(*CELL_FILL)
                    Rectangle(pos=(gx * cell + 1, gy * cell + 1), size=(cell - 2, cell - 2))
        for item in grid.get("items") or []:
            layout.add_widget(self.grid_item(item, cell))
        return layout

    def grid_item(self, item, cell):
        from kivy.uix.label import Label
        kit = self.kit
        cls = _classes()["press"]
        widget = cls(size_hint=(None, None), size=(item["w"] * cell, item["h"] * cell),
                     pos=(item["x"] * cell, item["y"] * cell))
        ui.paint_rarity(widget, item.get("rarity"), GOLD if item.get("selected") else None)
        if _exists(item.get("image")):
            picture = _image(item["image"], widget.size)
            picture.pos = widget.pos
            widget.bind(pos=lambda w, v, p=picture: setattr(p, "pos", v))
            widget.add_widget(picture)
        if item.get("plus"):
            mark = kit._font(Label(text="+{}".format(item["plus"]), color=GOLD, font_size=kit.base * panels.TICK,
                                   size_hint=(None, None), bold=True))
            mark.texture_update()
            mark.size = (mark.texture_size[0] + 6, mark.texture_size[1])

            def corner(w, _v, m=mark):
                m.pos = (w.right - m.width - 2, w.y + 1)
            widget.bind(pos=corner, size=corner)
            corner(widget, None)
            widget.add_widget(_fill(mark, (0.04, 0.04, 0.04, 0.85)))
        if item.get("material"):
            # 炉に足せる素材の印（左上）。金は選んだ品と +n に使うので、暗い地に白い字
            tag = kit._font(Label(text="炉", color=panels.TEXT, font_size=kit.base * panels.TICK,
                                  size_hint=(None, None), bold=True))
            tag.texture_update()
            tag.size = (tag.texture_size[0] + 8, tag.texture_size[1] + 2)

            def top_left(w, _v, t=tag):
                t.pos = (w.x + 2, w.top - t.height - 2)
            widget.bind(pos=top_left, size=top_left)
            top_left(widget, None)
            widget.add_widget(kit.framed(_fill(tag, (0.04, 0.04, 0.04, 0.85)), color=panels.DIM, width=1))
        if item.get("furnace") or not item.get("pressable"):
            # 炉に入れた素材と、鍛えられず素材にもならない品（回復薬など）は暗くする
            widget.opacity = DIMMED
        if item.get("pressable"):
            widget.bind(on_release=lambda *_a, key=item["key"]: self.on_item(key))
        return widget

    def selected(self, info, empty_note):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = kit.stack(spacing=6)
        if not info:
            box.add_widget(kit.label(empty_note, panels.META, panels.DIM))
            return box
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.NAME * 1.5,
                         spacing=kit.px(10))
        name = kit.label(info.get("name") or "", panels.NAME, wrap=False)
        name.pos_hint = {"center_y": 0.5}
        head.add_widget(name)
        sub = _line(kit, info.get("sub") or "", panels.TICK, panels.DIM)
        head.add_widget(sub)
        box.add_widget(head)
        box.add_widget(self.marks_row(info.get("level") or 0, info.get("cap") or 5, info.get("limit") or 7))
        for label, value in info.get("rows") or []:
            box.add_widget(kit.labeled(label, value))
        return box

    def marks_row(self, level, cap, limit):
        """鍛えの段。済んだ段は金、打てる段は枠、主の腕では届かない段は暗い枠。"""
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        size, gap = kit.px(20), kit.px(6)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=size + kit.px(4), spacing=kit.px(10))
        row.add_widget(_line(kit, "鍛え", panels.META, panels.DIM, height=size + kit.px(4)))
        row.children[0].size_hint_x, row.children[0].width = None, kit.base * panels.META * 2.4
        squares = Widget(size_hint_x=None, width=limit * (size + gap))
        with squares.canvas:
            shapes = []
            for index in range(limit):
                if index < level:
                    Color(*GOLD)
                    shapes.append(("fill", Rectangle()))
                else:
                    Color(*(panels.LINE if index < cap else panels.FAINT))
                    shapes.append(("line", Line(width=1.2)))

        def place(w, _v):
            for index, (kind, shape) in enumerate(shapes):
                x = w.x + index * (size + gap)
                y = w.y + (w.height - size) / 2.0
                if kind == "fill":
                    shape.pos, shape.size = (x, y), (size, size)
                else:
                    shape.rectangle = (x, y, size, size)
        squares.bind(pos=place, size=place)
        row.add_widget(squares)
        row.add_widget(_line(kit, "{} / {}".format(level, cap), panels.META, panels.TEXT, halign="right",
                             height=size + kit.px(4)))
        return row

    def furnace(self, info):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        cell = cell_px()
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=cell, spacing=kit.px(14))
        cls = _classes()["press"]
        slot = cls(size_hint=(None, None), size=(cell, cell))
        if info.get("image") or info.get("name"):
            ui.paint_rarity(slot, info.get("rarity"), GOLD)
            if _exists(info.get("image")):
                picture = _image(info["image"], slot.size)
                slot.bind(pos=lambda w, v, p=picture: setattr(p, "pos", v))
                slot.add_widget(picture)
            slot.bind(on_release=lambda *_a: self.on_clear())
        else:
            kit.framed(slot, color=panels.FAINT, fill=CELL_FILL)
        row.add_widget(slot)
        text = kit.stack(spacing=2)
        text.pos_hint = {"center_y": 0.5}
        text.add_widget(kit.label(info.get("line1") or "", panels.META, panels.TEXT, use_markup=True))
        text.add_widget(kit.label(info.get("line2") or "", panels.TICK, panels.DIM))
        row.add_widget(text)
        return row

    # ------------------------------------------------------------ 中: 鍛え方
    def middle(self, model):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = self.column_box()
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.META * 2.2)
        head.add_widget(_line(kit, "鍛え方", panels.META, panels.DIM, height=head.height))
        if model.get("auto") is not None:
            head.add_widget(self.auto_button(model["auto"], head.height))
        box.add_widget(head)
        cards = BoxLayout(orientation="vertical", spacing=kit.px(12))
        for way in model.get("ways") or []:
            cards.add_widget(self.way_card(way, model.get("stat_label") or ""))
        box.add_widget(cards)
        return box

    def auto_button(self, auto, height):
        """右上の「お任せで打つ」（押すと打ち込みを飛ばして、そのまま鍛える）。`auto` は {text, enabled}。"""
        kit = self.kit
        text = auto.get("text") or "お任せで打つ"
        enabled = bool(auto.get("enabled"))
        cls = _classes()["box"]
        width = _text_width(kit, text, panels.META) + kit.px(14) * 2 + kit.px(4)
        button = cls(orientation="horizontal", size_hint=(None, None), size=(width, height), padding=(kit.px(14), 0))
        kit.framed(button, color=panels.LINE if enabled else panels.FAINT)
        button.add_widget(_line(kit, text, panels.META, panels.TEXT if enabled else panels.FAINT, halign="center",
                                height=height))
        if enabled:
            button.bind(on_release=lambda *_a: self.on_auto())
        return button

    def way_card(self, way, stat_label):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        card = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(14), spacing=kit.px(6)),
                          color=panels.FAINT)
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.NAME * 1.5,
                         spacing=kit.px(10))
        title = kit.label(way["name"], panels.NAME, panels.TEXT if way.get("enabled") else panels.DIM, wrap=False)
        title.pos_hint = {"center_y": 0.5}
        head.add_widget(title)
        head.add_widget(_line(kit, way.get("note") or "", panels.TICK, panels.DIM))
        card.add_widget(head)
        if way.get("lo") is not None:
            card.add_widget(_line(kit, stat_label, panels.TICK, panels.DIM))
            card.add_widget(RangeBar(kit, way))
        else:
            card.add_widget(Widget())
        card.add_widget(Widget())
        card.add_widget(self.forge_button(way))
        return card

    def forge_button(self, way):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        enabled = bool(way.get("enabled"))
        cls = _classes()["box"]
        button = cls(orientation="horizontal", size_hint_y=None, height=kit.base * panels.BODY * 2.4,
                     padding=(kit.px(14), 0))
        kit.framed(button, color=panels.LINE if enabled else panels.FAINT)
        left = way.get("button") or "槌を打つ"
        right = way.get("price_text") or ""
        if not enabled and way.get("reason"):
            left, right = way["reason"], ""
        button.add_widget(_line(kit, left, panels.BODY, panels.TEXT if enabled else panels.FAINT,
                                height=button.height))
        button.add_widget(_line(kit, right, panels.BODY, panels.TEXT if enabled else panels.FAINT, halign="right",
                                height=button.height))
        if enabled:
            button.bind(on_release=lambda *_a, key=way["way"]: self.on_forge(key))
        holder = BoxLayout(size_hint_y=None, height=button.height)
        holder.add_widget(button)
        return holder

    # ------------------------------------------------------------ 右: 主
    def right(self, model):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        smith = model.get("smith") or {}
        box = self.column_box()
        box.add_widget(_line(kit, "鍛冶屋の主", panels.META, panels.DIM))
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(FACE), spacing=kit.px(16))
        face = kit.framed(BoxLayout(size_hint=(None, None), size=(kit.px(FACE), kit.px(FACE))))
        head = _head_image(smith.get("fullbody")) if _exists(smith.get("fullbody")) else None
        if head is not None:
            face.add_widget(head)
        elif _exists(smith.get("face")):
            face.add_widget(_image(smith["face"]))
        top.add_widget(face)
        side = kit.stack(spacing=4)
        side.pos_hint = {"top": 1}
        side.add_widget(kit.label(smith.get("name") or "", panels.NAME, wrap=True))
        side.add_widget(kit.label(panels.markup([("腕前　", panels.DIM), (smith.get("stars_text") or "", GOLD)]),
                                  panels.BODY, use_markup=True))
        if smith.get("level_text"):
            side.add_widget(kit.label(smith["level_text"], panels.META, panels.FAINT))
        top.add_widget(side)
        box.add_widget(top)
        rows = kit.stack(spacing=6)
        for label, value in smith.get("rows") or []:
            rows.add_widget(kit.labeled(label, value))
        box.add_widget(rows)
        box.add_widget(_divider(kit))
        box.add_widget(_line(kit, "この店で鍛えた品", panels.META, panels.DIM))
        history = kit.column(spacing=8)
        for name, plus, note in smith.get("history") or []:
            line = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.BODY * 1.5)
            line.add_widget(_line(kit, name, panels.BODY, panels.TEXT))
            plus_label = _line(kit, plus, panels.BODY, GOLD, halign="right")
            plus_label.size_hint_x, plus_label.width = None, kit.base * 3
            line.add_widget(plus_label)
            history.add_widget(line)
            history.add_widget(_line(kit, note, panels.TICK, panels.DIM))
        if not smith.get("history"):
            history.add_widget(kit.label("まだ無い", panels.META, panels.FAINT))
        box.add_widget(kit.scroller(history))
        box.add_widget(Widget(size_hint_y=None, height=0))
        return box


class RangeBar(object):
    """仕上がりの幅の帯。今の値に白い線、幅を緑、今より下がる部分を暗い赤。"""

    def __new__(cls, kit, way):
        from kivy.graphics import Color, Rectangle
        from kivy.uix.label import Label
        from kivy.uix.relativelayout import RelativeLayout
        height = kit.base * (panels.TICK * 1.5 * 2) + kit.px(12)
        layout = RelativeLayout(size_hint_y=None, height=height)
        lo, hi, now = float(way["lo"]), float(way["hi"]), float(way["now"])
        scale_lo, scale_hi = float(way["scale_lo"]), float(way["scale_hi"])
        bar_h = kit.px(12)
        with layout.canvas:
            Color(*TRACK)
            track = Rectangle()
            Color(*DOWN)
            down = Rectangle()
            Color(*GREEN)
            fill = Rectangle()
            Color(*panels.TEXT)
            tick = Rectangle()

        def label(text, color):
            widget = kit._font(Label(text=text, color=color, font_size=kit.base * panels.TICK, size_hint=(None, None)))
            widget.texture_update()
            widget.size = widget.texture_size
            layout.add_widget(widget)
            return widget
        lo_label = label(str(int(lo)), panels.TEXT)
        # 下と上が同じ幅（伸びしろの無い品）は値を1つだけ出す
        hi_label = label(str(int(hi)) if int(hi) != int(lo) else "", panels.TEXT)
        now_label = label("今 {}".format(int(now)), panels.DIM)

        def place(*_args):
            w = layout.width
            pad = kit.px(10)
            span = max(1e-6, scale_hi - scale_lo)

            def px(v):
                return pad + (max(scale_lo, min(scale_hi, v)) - scale_lo) / span * (w - pad * 2)
            y = now_label.height + kit.px(4)
            track.pos, track.size = (pad, y), (w - pad * 2, bar_h)
            if lo < now:
                down.pos, down.size = (px(lo), y), (px(min(now, hi)) - px(lo), bar_h)
                fill.pos, fill.size = (px(now), y), (max(0, px(hi) - px(now)), bar_h)
            else:
                down.size = (0, 0)
                fill.pos, fill.size = (px(lo), y), (max(kit.px(3), px(hi) - px(lo)), bar_h)
            tick.pos, tick.size = (px(now) - kit.px(1.5), y - kit.px(5)), (kit.px(3), bar_h + kit.px(10))
            lo_label.pos = (px(lo) - lo_label.width / 2.0, y + bar_h + kit.px(2))
            hi_label.pos = (px(hi) - hi_label.width / 2.0, y + bar_h + kit.px(2))
            if hi_label.x - lo_label.right < kit.px(4):            # 幅が狭くて重なるときは上の値を右へ寄せる
                hi_label.x = lo_label.right + kit.px(4)
            now_label.pos = (px(now) - now_label.width / 2.0, 0)
        layout.bind(size=place, pos=place)
        place()
        return layout


# ---------------------------------------------------------------- 打ち込み・仕上がりの帯
def layer_of(app):
    """帯を置く層（選択肢のボタンの親）と、置く範囲 `(左, 右, 上端)`（`349_` の契約の帯と同じ取り方）。"""
    hud = ui.find_hud(app)
    buttons = getattr(hud, "buttons", None) if hud is not None else None
    first = buttons[0] if isinstance(buttons, (list, tuple)) and buttons else None
    layer = getattr(first, "parent", None)
    if first is None or layer is None:
        return None
    left = float(first.right)
    right_layout = getattr(hud, "right_button_layout", None)
    right = float(right_layout.x) if right_layout is not None else float(layer.width) - left
    if right - left < ui.upx(200):
        right = float(layer.width) - left
    return layer, left, right, float(first.top)


def _top_layer(app, layer):
    """帯を描く層（`Window`。主の立ち絵より上）と、選択肢の層の座標を画面の座標へ直す差。

    選択肢の層に置くと、ゲームが後から描く立ち絵が帯の上に重なった（2026-11-29 の実機）。
    """
    try:
        from kivy.core.window import Window
        ox, oy = layer.to_window(0, 0)
        return Window, float(ox), float(oy)
    except Exception:
        return layer, 0.0, 0.0


class Band(object):
    """打ち込みと仕上がりの帯を1枚だけ持つ。出す・片付けるはメインスレッドから。

    打ち込みの帯は1段（左に題と添え書き、右に打ち込みの数と印の帯）。帯を押しても「打つ」と同じに打てる。
    打った後は印をその位置で `PAUSE` 秒止めて出来を見せ、そこから動き直す。
    """

    SIDE_GAP = 14
    PAD = 18
    PAUSE = 0.8

    def __init__(self, store, key="band", write=None):
        self.store = store
        self.key = key
        self.write = write

    def current(self):
        return (self.store.get(self.key) or {}).get("widget")

    def hide(self):
        entry = self.store.get(self.key) or {}
        self.store[self.key] = None
        for name in ("event", "resume"):
            event = entry.get(name)
            if event is not None:
                try:
                    event.cancel()
                except Exception:
                    pass
        widget = entry.get("widget")
        if widget is not None and widget.parent is not None:
            widget.parent.remove_widget(widget)
        return widget is not None

    def fraction(self):
        """いまの印の位置（0〜1）。帯が無い・止めている間は None。"""
        entry = self.store.get(self.key) or {}
        if not entry.get("moving") or entry.get("at") is None:
            return None
        return entry["at"](time.monotonic())

    def show(self, app, model, marker_at=None, on_strike=None):
        found = layer_of(app)
        if found is None:
            if self.write:
                self.write("WARN band: the choice layer was not found")
            return False
        layer, left, right, top = found
        target, ox, oy = _top_layer(app, layer)
        self.hide()
        entry = {"widget": None, "event": None, "resume": None, "moving": False, "at": None}
        widget = self.build(app, model, left + ox, right + ox, top + oy, entry, marker_at, on_strike)
        target.add_widget(widget)
        entry["widget"] = widget
        self.store[self.key] = entry
        return True

    def head_column(self, kit, model):
        from kivy.uix.boxlayout import BoxLayout
        middle = BoxLayout(orientation="vertical")
        middle.add_widget(_line(kit, model.get("title") or "", panels.NAME, panels.TEXT))
        if model.get("marks") is not None:
            level, limit = model["marks"]
            middle.add_widget(_marks_line(kit, level, limit, model.get("sub") or ""))
        else:
            middle.add_widget(_line(kit, model.get("sub") or "", panels.TICK, panels.DIM))
        return middle

    def build(self, app, model, left, right, top, entry, marker_at, on_strike):
        from kivy.uix.boxlayout import BoxLayout

        kit = panels.Kit(app)
        px = kit.px
        gap, pad = px(self.SIDE_GAP), px(self.PAD)
        width = max(px(300), right - left - gap * 2)
        head_h = kit.base * (panels.NAME + panels.TICK) * 1.5
        gauge = bool(model.get("gauge"))
        label_h = kit.base * panels.TICK * 1.5
        bar_h = px(22)
        gauge_h = label_h + px(4) + px(16) + bar_h + label_h if gauge else 0
        height = max(head_h, gauge_h) + pad * 2
        place_at = (left + gap, top - height)
        if gauge:
            # 打ち込みの間は画面全体で押下を受ける（帯でも背景でも、押せば打つ）
            from kivy.core.window import Window
            holder = _classes()["strike"](size_hint=(None, None), size=Window.size, pos=(0, 0))
            holder.on_strike = on_strike
            hud = ui.find_hud(app)
            holder.passes = tuple(w for w in (getattr(hud, "buttons", None) or []) if hasattr(w, "collide_point"))
        else:
            holder = _classes()["band"](size_hint=(None, None), size=(width, height), pos=place_at)
        box = kit.framed(BoxLayout(orientation="horizontal", size_hint=(None, None), size=(width, height),
                                   pos=place_at, padding=pad, spacing=px(18)), fill=panels.BG)
        holder.add_widget(box)
        box.add_widget(self.head_column(kit, model))
        if not gauge:
            side = BoxLayout(orientation="vertical", size_hint_x=None, width=width * 0.42)
            side.add_widget(_line(kit, model.get("right") or "", panels.NAME,
                                  TONES.get(model.get("right_tone"), panels.TEXT), halign="right"))
            side.add_widget(_line(kit, model.get("right2") or "", panels.TICK,
                                  TONES.get(model.get("right2_tone"), panels.DIM), halign="right"))
            box.add_widget(side)
            return holder
        right_col = BoxLayout(orientation="vertical", size_hint_x=None, width=width * 0.6, spacing=px(4))
        count = BoxLayout(orientation="horizontal", size_hint_y=None, height=label_h)
        count.add_widget(_line(kit, model.get("right") or "", panels.TICK, panels.TEXT, height=label_h))
        count.add_widget(_line(kit, model.get("right2") or "", panels.TICK,
                               TONES.get(model.get("right2_tone"), panels.DIM), halign="right", height=label_h))
        right_col.add_widget(count)
        right_col.add_widget(self.gauge(kit, model, entry, marker_at, bar_h, label_h))
        box.add_widget(right_col)
        return holder

    def gauge(self, kit, model, entry, marker_at, bar_h, label_h):
        from kivy.clock import Clock
        from kivy.graphics import Color, Rectangle, Triangle
        from kivy.uix.relativelayout import RelativeLayout
        px = kit.px
        bar = RelativeLayout(size_hint_y=None, height=px(16) + bar_h + label_h)
        with bar.canvas:
            zones = []
            for _name, _end, color in GAUGE_ZONES:
                Color(*color)
                zones.append(Rectangle())
            Color(*panels.TEXT)
            needle = Rectangle()
            pointer = Triangle()
        names = []
        for name, _end, _color in GAUGE_ZONES:
            label = _line(kit, name, panels.TICK, panels.DIM, halign="center", height=label_h)
            label.size_hint_x = None
            bar.add_widget(label)
            names.append(label)
        state = {"pos": 0.5}

        def place(*_args):
            w = bar.width
            start = 0.0
            for (name, end, _color), rect, label in zip(GAUGE_ZONES, zones, names):
                rect.pos, rect.size = (start * w, label_h), ((end - start) * w, bar_h)
                label.pos, label.width = (start * w, 0), (end - start) * w
                start = end
            x = state["pos"] * w
            needle.pos, needle.size = (x - px(1.5), label_h - px(2)), (px(3), bar_h + px(4))
            top_y = label_h + bar_h
            pointer.points = (x - px(10), top_y + px(15), x + px(10), top_y + px(15), x, top_y + px(1))
        bar.bind(size=place, pos=place)
        seconds = float(model.get("sweep") or 1.6)
        paused = model.get("paused")
        if marker_at is not None and model.get("moving"):
            def begin(from_pos):
                # 止めた位置から右へ動き出す（往復の式で、その位置に当たる時刻から始める）
                started = time.monotonic() - float(from_pos) * seconds

                def at(now):
                    return marker_at(now - started, seconds)

                def tick(_dt):
                    state["pos"] = at(time.monotonic())
                    place()
                entry["at"] = at
                entry["moving"] = True
                entry["event"] = Clock.schedule_interval(tick, 1 / 60.0)
            if paused is not None:
                state["pos"] = float(paused)
                entry["resume"] = Clock.schedule_once(lambda _dt: begin(paused), self.PAUSE)
            else:
                begin(0.0)
        else:
            state["pos"] = float(model.get("marker") if model.get("marker") is not None else 0.5)
        place()
        return bar


def _marks_line(kit, level, limit, sub):
    """帯の2行目: 鍛えの段の四角と添え書き。"""
    from kivy.graphics import Color, Line, Rectangle
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.widget import Widget
    height = kit.base * panels.TICK * 1.6
    size, gap = kit.px(16), kit.px(5)
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(10))
    squares = Widget(size_hint_x=None, width=limit * (size + gap))
    with squares.canvas:
        shapes = []
        for index in range(limit):
            if index < level:
                Color(*GOLD)
                shapes.append(("fill", Rectangle()))
            else:
                Color(*panels.LINE)
                shapes.append(("line", Line(width=1.1)))

    def place(w, _v):
        for index, (kind, shape) in enumerate(shapes):
            x = w.x + index * (size + gap)
            y = w.y + (w.height - size) / 2.0
            if kind == "fill":
                shape.pos, shape.size = (x, y), (size, size)
            else:
                shape.rectangle = (x, y, size, size)
    squares.bind(pos=place, size=place)
    row.add_widget(squares)
    row.add_widget(_line(kit, sub, panels.TICK, panels.DIM, height=height))
    row.add_widget(Widget(size_hint_x=0.01))
    return row


class Standing(object):
    """仕上がりの場面で、品の絵を背景の上（主の左）に 64px のまま縦に立てる。"""

    def __init__(self, store, key="standing"):
        self.store = store
        self.key = key

    def hide(self):
        widget = self.store.get(self.key)
        self.store[self.key] = None
        if widget is not None and widget.parent is not None:
            widget.parent.remove_widget(widget)

    def show(self, app, item):
        found = layer_of(app)
        if found is None or not _exists(item.get("image")):
            return False
        layer, left, right, top = found
        target, ox, oy = _top_layer(app, layer)          # 帯と同じく、主の立ち絵より上に描く
        left, right, top = left + ox, right + ox, top + oy
        self.hide()
        kit = panels.Kit(app)
        cell = cell_px()
        w, h = int(item.get("w") or 1) * cell, int(item.get("h") or 1) * cell
        frame_pad = kit.px(10)
        holder = _classes()["band"](size_hint=(None, None), size=(w + frame_pad * 2, h + frame_pad * 2))
        # 仕上がりの帯（見出しだけの低い帯）のすぐ下、主の左に置く
        center = left + (right - left) * 0.24
        band_h = kit.base * (panels.NAME + panels.TICK) * 1.5 + kit.px(Band.PAD) * 2
        holder.pos = (center - holder.width / 2.0, top - band_h - kit.px(24) - holder.height)
        frame = kit.framed(_classes()["band"](size_hint=(None, None), size=holder.size, pos=holder.pos),
                           fill=panels.BG)
        inner = _classes()["band"](size_hint=(None, None), size=(w, h),
                                   pos=(holder.x + frame_pad, holder.y + frame_pad))
        ui.paint_rarity(inner, item.get("rarity"))
        picture = _image(item["image"], (w, h))
        picture.pos = inner.pos
        inner.add_widget(picture)
        holder.add_widget(frame)
        holder.add_widget(inner)
        target.add_widget(holder)
        self.store[self.key] = holder
        return True
