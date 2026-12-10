# -*- coding: utf-8 -*-
"""鍛冶場の画面と、打ち込み・仕上がりの帯を描く。中身（辞書）は入口（`blacksmith_overhaul.py`）が組む。

    win = window.ForgeWindow(app, model, on_press=fn, on_drop=fn, on_forge=fn, on_dismiss=fn)
    win.render(model)                  # 選び直したときに描き直す
    band = window.Band(store); band.show(app, model); band.fraction(); band.hide()

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）に、`350_` の画面の作り（見出しの右の2段・
欄の見出しの濃い帯・項目名の枠・中央の図と凡例・大きい字の合計）を重ねる。品の絵はゲームの所持品と同じ
1マス 64px（横縦の比が 1.6 未満の窓では 48px）で拡縮しない。地はローダの `ui.paint_rarity`。
強調の色は金（台に載せた品・強化した段・+n）と、仕上がりの幅の緑、入れた素材の水色。字の色は増える数を緑、下がる数を赤にする。

品の扱い（押す・運ぶ・置き場を光らせるのはローダの `panels.DragDrop`）:

- 押す … `on_press(鍵)`。左の下に品の詳細が出る
- 所持品から台・素材の受け皿へ運んで離す … `on_drop(鍵, 元の場所, "stage" or "furnace")`。
  台・受け皿の品を外へ運んで離すと `on_drop(鍵, 元の場所, None)`

Kivy は関数の中でだけ読む。

画面の字は、入口が引いて辞書に入れた文と、この中の原文（`i18n.mark` の定数と `t("…")`）を画面の言語で出す
（`lang/<言語>.json`。TECH.md §5.17）。項目名の枠の幅を測る字（`_text_width` に渡す原文）は訳さない。
"""
import os
import time

from instantale_modloader import i18n, items, panels, ui

t = i18n.translator(__file__)

GOLD = (0.87, 0.75, 0.35, 1)
GREEN = (0.40, 0.73, 0.42, 1)
#: 今より下がる部分。0.47,0.25,0.23 では黒地で茶色に沈んだ（本人「もう少し明るく」）
DOWN = (0.78, 0.38, 0.33, 1)
TRACK = (0.22, 0.22, 0.22, 1)
CELL_FILL = (0.015, 0.012, 0.012, 1)
CELL_LINE = (0.18, 0.18, 0.17, 1)
DIMMED = 0.35
#: 入れた素材の枠（所持品の側と受け皿）と、素材を運んでいる間の受け皿の枠。金（台の品）・緑（幅）と分ける。
MATERIAL_FRAME = (0.45, 0.74, 0.93, 1)
CLEAR = (0, 0, 0, 0)
#: 画面の大きさ（ゲームの窓に対する割合）。`350_` と同じ幅で、ほかの MOD の画面（0.8×0.86）より横に広い。
WINDOW_SIZE_HINT = (0.94, 0.86)
#: 3列の幅の比（中の列に台と鍛え方の札を置くので広く取る）。
COLUMNS = (513, 754, 444)
#: 主の顔の一辺（upx）。
FACE = 176
#: 増える数・下がる数の字の色（`350_` の効果の字と同じ）。
PLUS = (0.59, 0.84, 0.59, 1)
MINUS = (0.90, 0.49, 0.45, 1)
#: 欄の見出しの帯・項目名の枠・欄の中の区切りの線（`350_` と同じ）。
BAND_FILL = (0.12, 0.12, 0.14, 1)
CHIP_FILL = (0.16, 0.16, 0.18, 1)
BLOCK_LINE = (0.24, 0.24, 0.26, 1)
#: 見出しの帯の左右の余白・項目名の枠の字の両脇の余白の合計・枠と値の間（upx）。
BAND_PAD, CHIP_PAD, CHIP_GAP = 8, 24, 12
#: 見出しの項目の区切り。
HEAD_SEP = i18n.mark("　｜　")
#: 字の部品の間の空き。
GAP = i18n.mark("　")
#: 品を載せる台。4マス四方（1x4・2x2 も収まる）で、品がそれより大きければ品に合わせる。
STAGE_CELLS = 4
STAGE_FILL = (0.043, 0.043, 0.051, 1)
STAGE_LINE = (0.13, 0.13, 0.14, 1)
#: 台の四隅の鉤の色と、台からの離れ・腕の長さ（upx）。
CORNER = (0.59, 0.51, 0.27, 1)
CORNER_OUT, CORNER_ARM = 10, 24
#: 強化段階の四角の一辺・間・台の右端からの離れ（upx）と、腕前が足りない段の塗り。
LADDER_STEP, LADDER_GAP, LADDER_LEFT = 24, 8, 40
LOCKED_FILL = (0.12, 0.12, 0.13, 1)
#: 鍛え方の札の「強化する」のボタンの幅（upx）。
FORGE_BUTTON_W = 214
#: 仕上がりの見込みの大きい字（`panels.NAME` に対する倍率）。
OUTLOOK_SCALE = 1.25
LEVEL_WORD = i18n.mark("強化段階")
LEGEND = (i18n.mark("強化した段"), i18n.mark("強化できる段"), i18n.mark("腕前が足りない"))
FURNACE_TITLE = i18n.mark("素材")
#: 所持品の素材の左上の札（受け皿の見出し・強化段階の添え字と同じ原文なので、訳も同じになる）。
MATERIAL_TAG = i18n.mark("素材")
FORGE_LABEL = i18n.mark("強化する")
OUTLOOK_TITLE = i18n.mark("仕上がりの見込み")
OUTLOOK_EMPTY = i18n.mark("品を選ぶと出る")
#: 帯の区切りの名前は `rules.ZONES` の名前と同じ原文。
GAUGE_ZONES = ((i18n.mark("鈍"), 0.18, (0.27, 0.20, 0.20, 1)), (i18n.mark("並"), 0.36, (0.35, 0.35, 0.35, 1)),
               (i18n.mark("良"), 0.45, GREEN), (i18n.mark("会心"), 0.55, GOLD), (i18n.mark("良"), 0.64, GREEN),
               (i18n.mark("並"), 0.82, (0.35, 0.35, 0.35, 1)), (i18n.mark("鈍"), 1.0, (0.27, 0.20, 0.20, 1)))
#: 幅の両端の間の記号。
RANGE_SIGN = i18n.mark("〜")
TONES = {"up": GREEN, "same": panels.DIM, "down": (0.80, 0.45, 0.40, 1), "gold": GOLD,
         "text": panels.TEXT, "dim": panels.DIM, "faint": panels.FAINT, "plus": PLUS, "minus": MINUS}

_CLASSES = {}


def _classes():
    found = _CLASSES.get("press")
    if found is None:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout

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

        found = _CLASSES["press"] = {"box": ForgePressBox, "band": ForgeBand,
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
    """絵が引けるか。ゲームの外の絵（`128_` の同梱の絵など）は Kivy の探し先（`resource_add_path`）で見る。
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


def _filled(widget, color):
    """`widget` の下に塗りだけを敷く（`kit.framed` は枠の線を字の上に描く。`350_` と同じ）。"""
    return _fill(widget, color)


def _band(kit, text, right=None, height=None):
    """欄の見出しの帯（濃い地に名前。`350_` の部位の札の見出しと同じ形）。右に薄い添え書きを置ける。"""
    from kivy.uix.boxlayout import BoxLayout
    height = height or kit.base * panels.NAME * 1.4
    band = BoxLayout(orientation="horizontal", size_hint_y=None, height=height,
                     padding=(kit.px(BAND_PAD), 0, kit.px(BAND_PAD), 0), spacing=kit.px(10))
    _filled(band, BAND_FILL)
    band.add_widget(_line(kit, text, panels.NAME, panels.TEXT, height=height))
    if right is not None:
        band.add_widget(right)
    return band


def _chip(kit, text, width, height):
    """項目名の枠（薄い地に字を真ん中。`350_` と同じ）。"""
    from kivy.uix.label import Label
    label = kit._font(Label(text=text, color=panels.DIM, font_size=kit.base * panels.META, halign="center",
                            valign="middle", size_hint=(None, None), size=(width, height)))
    label.bind(size=lambda w, value: setattr(w, "text_size", value))
    return _filled(label, CHIP_FILL)


def _chip_row(kit, label, pieces, chip_width):
    """項目名の枠と値の行。`pieces` は `[(字, 色)]`。値が欄に収まらなければ折り返し、行が高くなる。"""
    from kivy.uix.anchorlayout import AnchorLayout
    from kivy.uix.boxlayout import BoxLayout
    height = kit.base * panels.BODY * 1.6
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(CHIP_GAP))
    holder = AnchorLayout(anchor_y="top", size_hint_x=None, width=chip_width)
    holder.add_widget(_chip(kit, label, chip_width, height))
    row.add_widget(holder)
    value = kit.label(panels.markup(pieces), panels.BODY, use_markup=True)
    value.valign = "middle"
    row.add_widget(value)
    value.bind(height=lambda w, h: setattr(row, "height", max(height, h)))
    value.bind(texture_size=lambda w, size: setattr(w, "height", max(height, size[1])))
    return row


def _tone(delta):
    """今の値との差の色。増える数は緑、減る数は赤、変わらなければ薄い字。"""
    if delta > 0:
        return PLUS
    if delta < 0:
        return MINUS
    return panels.DIM


def _signed(delta):
    return "{:+d}".format(int(delta)) if delta else "±0"


def _pieces(parts):
    """`[(字, 色の名前 or 色)]` の色の名前を色に直す。"""
    return [(text, TONES.get(tone, tone) if isinstance(tone, str) else (tone or panels.TEXT))
            for text, tone in parts]


class ForgeWindow(object):
    """鍛冶場の画面を1枚持つ。`render` で中身を描き直す。

    見出しは `350_` と同じく左に題、右に2段の情報。本文は3列で、中の列の上に品を載せる台
    （左に素材の受け皿、右に強化段階）、下に鍛え方の札3枚。右の列の「仕上がりの見込み」は、
    マウスを乗せた札の鍛え方の数に変わる（乗せていなければふつうに打つ）。
    """

    def __init__(self, app, model, *, on_press, on_drop, on_forge, on_dismiss, on_auto=None, write=None):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.modalview import ModalView
        self.app = app
        self.on_press = on_press
        self.on_drop = on_drop
        self.on_forge = on_forge
        self.on_auto = on_auto or (lambda: None)
        self.write = write
        self.kit = panels.Kit(app)
        self.mover = panels.DragDrop(self.kit, ghost=self.ghost, on_press=lambda info, _src: self.on_press(info["key"]),
                                     on_drop=lambda info, src, zone: self.on_drop(info["key"], src, zone),
                                     home=("grid",), lit=GOLD)
        self.model = {}
        self.cards = []
        self.outlook = None
        self.outlook_way = None
        self.view = ModalView(size_hint=WINDOW_SIZE_HINT, auto_dismiss=True)
        for name in ("background_color", "overlay_color"):
            try:
                setattr(self.view, name, (0, 0, 0, 0.5))
            except Exception:
                pass
        kit = self.kit
        self.root = kit.framed(BoxLayout(orientation="vertical", padding=(kit.px(20), kit.px(12), kit.px(20),
                                                                        kit.px(20)), spacing=kit.px(10)),
                               fill=panels.BG)
        self.view.add_widget(self.root)
        self.view.bind(on_dismiss=lambda *_a: self.unwatch())
        if on_dismiss is not None:
            self.view.bind(on_dismiss=lambda *_a: on_dismiss())
        self.render(model)
        self.view.open()
        self.watch()
        manager = getattr(app, "sound_manager", None)
        play = getattr(manager, "play_sound_from_src", None)
        if callable(play):
            try:
                play(app, panels.OPEN_SOUND)
            except Exception:
                pass

    def dismiss(self):
        try:
            self.view.dismiss()
        except Exception:
            pass

    # ------------------------------------------------------------ マウスを乗せた札
    def watch(self):
        try:
            from kivy.core.window import Window
            Window.bind(mouse_pos=self.hover)
        except Exception:
            pass

    def unwatch(self):
        try:
            from kivy.core.window import Window
            Window.unbind(mouse_pos=self.hover)
        except Exception:
            pass
        self.mover.close()

    def hover(self, _window, pos):
        target = None
        for card, way in self.cards:
            try:
                if card.get_root_window() is not None and card.collide_point(*card.to_widget(*pos)):
                    target = way
                    break
            except Exception:
                continue
        if target is None or target.get("lo") is None:
            target = self.default_way()
        if target is not self.outlook_way:
            self.fill_outlook(target)

    def default_way(self):
        ways = self.model.get("ways") or []
        key = self.model.get("outlook_way")
        return next((w for w in ways if w.get("way") == key), ways[0] if ways else None)

    # ------------------------------------------------------------ 全体
    def render(self, model):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        self.model = model
        self.cards = []
        self.mover.clear()
        self.root.clear_widgets()
        self.root.add_widget(self.header(model))
        body = BoxLayout(orientation="horizontal", spacing=kit.px(20))
        total = float(sum(COLUMNS))
        for builder, share in ((self.left, COLUMNS[0]), (self.middle, COLUMNS[1]), (self.right, COLUMNS[2])):
            column = builder(model)
            column.size_hint_x = share / total
            body.add_widget(column)
        self.root.add_widget(body)
        self.fill_outlook(self.default_way())

    def line_height(self, scale):
        from kivy.core.text import Label as CoreLabel
        options = {"font_size": self.kit.base * scale}
        if self.kit.font_name:
            options["font_name"] = self.kit.font_name
        return float(CoreLabel(**options).get_extents("あ")[1])

    def header(self, model):
        """左に題、右（閉じるの左）に2段の情報を右揃えで重ねる（`350_` と同じ形）。下に細い線。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        kit = self.kit
        line = self.line_height(panels.META)
        height = max(kit.base * panels.TITLE * 1.5, line * 2 + kit.px(2))
        head = BoxLayout(orientation="horizontal", spacing=kit.px(16), size_hint_y=None, height=height)
        title = kit.label(model.get("title") or t("鍛冶場"), panels.TITLE, wrap=False)
        title.pos_hint = {"center_y": 0.5}
        head.add_widget(title)
        info = BoxLayout(orientation="vertical", spacing=kit.px(2), size_hint_y=None, height=line * 2 + kit.px(2),
                         pos_hint={"center_y": 0.5})
        for row in model.get("head") or []:
            parts = []
            for index, piece in enumerate(_pieces(row)):
                if index:
                    parts.append((t(HEAD_SEP), panels.FAINT))
                parts.append(piece)
            label = kit.label(panels.markup(parts), panels.META, use_markup=True, wrap=False)
            label.pos_hint = {"right": 1}
            info.add_widget(label)
        head.add_widget(info)
        close = kit._font(Button(text="×", size_hint=(None, None), size=(kit.px(36), kit.px(36)),
                                 background_color=(0, 0, 0, 0), font_size=kit.base * panels.TITLE))
        close.bind(on_release=lambda *_a: self.view.dismiss())
        close.pos_hint = {"center_y": 0.5}
        head.add_widget(close)
        with head.canvas.after:
            Color(*panels.FAINT)
            rule = Rectangle()

        def place_rule(w, _value):
            rule.pos = (w.x, w.y - kit.px(5))
            rule.size = (w.width, max(1, int(round(kit.px(1)))))
        head.bind(pos=place_rule, size=place_rule)
        return head

    def column_box(self):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        return kit.framed(BoxLayout(orientation="vertical", padding=kit.px(10), spacing=kit.px(10)))

    def divider(self):
        from kivy.uix.widget import Widget
        return _fill(Widget(size_hint_y=None, height=max(1, int(round(self.kit.px(1))))), BLOCK_LINE)

    # ------------------------------------------------------------ 左: 所持品と選んだ品
    def left(self, model):
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        box = self.column_box()
        hint = _line(kit, model.get("grid_hint") or "", panels.TICK, panels.DIM, halign="right",
                     height=kit.base * panels.NAME * 1.4)
        box.add_widget(_band(kit, t("所持品"), right=hint))
        grid = self.grid(model.get("grid") or {})
        holder = AnchorLayout(size_hint_y=None, height=grid.height)
        holder.add_widget(grid)
        box.add_widget(holder)
        box.add_widget(self.divider())
        # 選んだ品の欄は残りの高さに収め、長い説明はスクロールで読む（前の版は下に積むだけで、
        # 説明が長いと列の上へはみ出し、所持品の見出しがずれた）
        box.add_widget(kit.scroller(self.selected(model.get("selected"), model.get("empty_note") or "")))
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

    @staticmethod
    def drag_info(item):
        """`panels.DragDrop` に渡す品の辞書（鍵・置ける場所・運んでいる間の絵）。"""
        return {"key": item.get("key"), "accepts": list(item.get("accepts") or ()), "image": item.get("image"),
                "rarity": item.get("rarity"), "w": int(item.get("w") or 1), "h": int(item.get("h") or 1)}

    def picture(self, source, rarity, width, height, mark=None):
        """レア度の地に品の絵を置いた箱（運んでいる間の絵）。"""
        from kivy.uix.floatlayout import FloatLayout
        holder = FloatLayout(size_hint=(None, None), size=(width, height))
        ui.paint_rarity(holder, rarity, mark)
        if _exists(source):
            picture = _image(source, holder.size)
            picture.pos = holder.pos
            holder.bind(pos=lambda w, v, p=picture: setattr(p, "pos", v))
            holder.add_widget(picture)
        return holder

    def ghost(self, info):
        cell = cell_px()
        return self.picture(info.get("image"), info.get("rarity"), info["w"] * cell, info["h"] * cell)

    def grid_item(self, item, cell):
        from kivy.uix.label import Label
        kit = self.kit
        widget = self.mover.item(self.drag_info(item), "grid", size=(item["w"] * cell, item["h"] * cell),
                                 pos=(item["x"] * cell, item["y"] * cell))
        frame = {"gold": GOLD, "material": MATERIAL_FRAME}.get(item.get("frame"))
        ui.paint_rarity(widget, item.get("rarity"), frame)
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
            # 素材の札（左上）。金は台の品と +n、水色は入れた素材の枠に使うので、暗い地に白い字
            tag = kit._font(Label(text=t(MATERIAL_TAG), color=panels.TEXT, font_size=kit.base * panels.TICK,
                                  size_hint=(None, None), bold=True))
            tag.texture_update()
            tag.size = (tag.texture_size[0] + 8, tag.texture_size[1] + 2)

            def top_left(w, _v, t=tag):
                t.pos = (w.x + 2, w.top - t.height - 2)
            widget.bind(pos=top_left, size=top_left)
            top_left(widget, None)
            widget.add_widget(kit.framed(_fill(tag, (0.04, 0.04, 0.04, 0.85)), color=panels.DIM, width=1))
        if item.get("dim"):
            # 鍛えられず素材にもならない品（回復薬など）は暗くする。押すと詳細は出る
            widget.opacity = DIMMED
        return widget

    def selected(self, info, empty_note):
        kit = self.kit
        box = kit.stack(spacing=6)
        if not info:
            box.add_widget(kit.label(empty_note, panels.META, panels.DIM))
            return box
        box.add_widget(_line(kit, info.get("name") or "", panels.NAME * 1.1, panels.TEXT))
        box.add_widget(_line(kit, panels.markup(_pieces(info.get("sub") or [])), panels.TICK, panels.DIM))
        chip_w = _text_width(kit, "攻撃力", panels.META) + kit.px(CHIP_PAD)
        for label, pieces in info.get("rows") or []:
            box.add_widget(_chip_row(kit, label, _pieces(pieces), chip_w))
        if info.get("desc"):
            box.add_widget(self.divider())
            box.add_widget(kit.label(info["desc"], panels.META, panels.DIM))
        return box

    # ------------------------------------------------------------ 中: 台と鍛え方
    def middle(self, model):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        from kivy.uix.anchorlayout import AnchorLayout
        box = self.column_box()
        gap = kit.px(10)
        # 高さの余り（4:3 の窓など）は台の段の上下に回し、鍛え方の帯と札は詰めて下に置く。
        # 足りないとき（16:9 より横長の窓。1080p の画面で最大化した窓など）はスクロールにする。
        # 前の版は余りの欄に台を置くだけで、台が上下にはみ出し、強化段階の見出しが枠に重なり、凡例が鍛え方の帯に隠れた
        inner = BoxLayout(orientation="vertical", spacing=gap, size_hint_y=None)
        bench = self.bench(model.get("stage") or {}, model.get("furnace") or {})
        holder = AnchorLayout(anchor_y="center", size_hint_y=None, height=bench.height)
        holder.add_widget(bench)
        inner.add_widget(holder)
        auto = self.auto_button(model["auto"], kit.base * panels.NAME * 1.4 - kit.px(6)) \
            if model.get("auto") is not None else None
        band = _band(kit, t("鍛え方"), right=auto)
        inner.add_widget(band)
        cards = BoxLayout(orientation="vertical", spacing=gap, size_hint_y=None)
        cards.bind(minimum_height=cards.setter("height"))
        for way in model.get("ways") or []:
            card = self.way_card(way)
            self.cards.append((card, way))
            cards.add_widget(card)
        inner.add_widget(cards)
        # 中身を掴んで送るスクロールにはしない（台・受け皿の品を運び出すドラッグと取り合う）。バーとホイールで送る
        from kivy.uix.scrollview import ScrollView
        view = ScrollView(do_scroll_x=False, bar_width=kit.px(6), scroll_type=["bars"])
        view.add_widget(inner)

        # 台は上下の余白（列の内側の余白と帯との間）へ `slack` まではみ出してよい（1920×1080 で約 10px はみ出していて、
        # 見た目はそれで収まっていた）。それより足りなければスクロールにする
        slack = gap * 1.2

        def fit(*_args):
            rest = band.height + cards.height + gap * 2
            holder.height = max(bench.height - slack, view.height - rest)
            inner.height = holder.height + rest
        view.bind(height=fit)
        cards.bind(height=fit)
        fit()
        box.add_widget(view)
        return box

    def bench(self, stage, furnace):
        """台の段: 左に素材の受け皿、中に品を載せた台、右に強化段階。下に段の数と凡例。"""
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        cell = cell_px()
        side = self.stage_side(stage, cell)
        corner = kit.px(CORNER_OUT)
        # 段の高さは台と強化段階の高いほう（4:3 の窓では台が低く、強化段階の四角が潰れた）
        limit = int(stage.get("limit") or 7)
        ladder_h = limit * kit.px(LADDER_STEP) + (limit - 1) * kit.px(LADDER_GAP) +             kit.base * panels.META * 1.5 + kit.px(6)
        row_h = max(side + corner * 2, ladder_h)
        count_h = kit.base * panels.NAME * 1.5
        legend_h = kit.base * panels.TICK * 1.8
        box = BoxLayout(orientation="vertical", size_hint_y=None, height=row_h + count_h + legend_h + kit.px(8),
                        spacing=0, padding=(0, kit.px(8), 0, 0))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=row_h)
        row.add_widget(self.furnace(furnace, row_h))
        holder = AnchorLayout(size_hint_x=None, width=side + corner * 2)
        holder.add_widget(self.stage(stage, side, cell))
        row.add_widget(holder)
        row.add_widget(self.ladder(stage, row_h))
        box.add_widget(row)
        level, cap = int(stage.get("level") or 0), int(stage.get("cap") or 5)
        box.add_widget(_line(kit, t("強化段階　{level} / {cap}", level=level, cap=cap), panels.NAME, panels.TEXT,
                             halign="center", height=count_h))
        box.add_widget(self.legend(legend_h))
        return box

    @staticmethod
    def stage_side(stage, cell):
        """台の一辺（px）。4マス。品がそれより大きければ品に合わせる。"""
        cells = max(STAGE_CELLS, int(stage.get("w") or 1), int(stage.get("h") or 1))
        return cells * cell + (cells - 1)

    def stage(self, stage, side, cell):
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.floatlayout import FloatLayout
        kit = self.kit
        plate = FloatLayout(size_hint=(None, None), size=(side, side))
        out, arm = kit.px(CORNER_OUT), kit.px(CORNER_ARM)
        with plate.canvas.before:
            Color(*STAGE_LINE)
            frame = Rectangle()
            Color(*STAGE_FILL)
            fill = Rectangle()
            Color(*CORNER)
            hooks = [Line(width=1.2) for _ in range(4)]

        def place(w, _v):
            frame.pos, frame.size = (w.x, w.y), (w.width, w.height)
            fill.pos, fill.size = (w.x + 1, w.y + 1), (w.width - 2, w.height - 2)
            x0, y0, x1, y1 = w.x - out, w.y - out, w.right + out, w.top + out
            for hook, (x, y, dx, dy) in zip(hooks, ((x0, y1, 1, -1), (x1, y1, -1, -1), (x0, y0, 1, 1),
                                                   (x1, y0, -1, 1))):
                hook.points = (x + dx * arm, y, x, y, x, y + dy * arm)
        plate.bind(pos=place, size=place)
        self.zone_frame("stage", plate, GOLD)
        if stage.get("image") is not None or stage.get("rarity"):
            w, h = int(stage.get("w") or 1) * cell, int(stage.get("h") or 1) * cell
            item = self.mover.item(self.drag_info(dict(stage, accepts=["stage"])), "stage", size=(w, h))
            ui.paint_rarity(item, stage.get("rarity"), GOLD)
            if _exists(stage.get("image")):
                picture = _image(stage["image"], (w, h))
                item.bind(pos=lambda wd, v, p=picture: setattr(p, "pos", v))
                item.add_widget(picture)

            def center(w, _v, it=item):
                it.pos = (w.center_x - it.width / 2.0, w.center_y - it.height / 2.0)
            plate.bind(pos=center, size=center)
            plate.add_widget(item)
        return plate

    def zone_frame(self, name, widget, lit, hit=None):
        """置き場の枠（運んでいる間だけ光る）を `widget` の上に引き、`panels.DragDrop` に登録する。

        当たりは `hit`（無ければ `widget`）で見る。受け皿は1マスと小さいので、見出しと添え書きまで含めて当てる。
        """
        from kivy.graphics import Color, Line
        with widget.canvas.after:
            color = Color(*CLEAR)
            line = Line(width=self.kit.px(1.6))

        def place(w, _v):
            line.rectangle = (w.x - 2, w.y - 2, w.width + 4, w.height + 4)
        widget.bind(pos=place, size=place)
        place(widget, None)
        self.mover.zone(name, hit or widget, color, lit=lit)

    def furnace(self, info, height):
        """素材の受け皿（台の左）。所持品の素材を運んで入れ、入れた素材は外へ運ぶと外れる。"""
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        cell = cell_px()
        box = BoxLayout(orientation="vertical", spacing=kit.px(6), padding=(kit.px(6), 0))
        box.add_widget(_line(kit, t(FURNACE_TITLE), panels.META, panels.TEXT, halign="center"))
        holder = AnchorLayout(size_hint_y=None, height=cell)
        if info.get("image") or info.get("name"):
            slot = self.mover.item(self.drag_info({"key": info.get("key"), "accepts": ["furnace"],
                                                   "image": info.get("image"), "rarity": info.get("rarity")}),
                                   "furnace", size=(cell, cell))
            ui.paint_rarity(slot, info.get("rarity"), MATERIAL_FRAME)
            if _exists(info.get("image")):
                picture = _image(info["image"], slot.size)
                slot.bind(pos=lambda w, v, p=picture: setattr(p, "pos", v))
                slot.add_widget(picture)
        else:
            slot = kit.framed(Widget(size_hint=(None, None), size=(cell, cell)), color=panels.FAINT, fill=CELL_FILL)
        holder.add_widget(slot)
        box.add_widget(holder)
        for text, tone in info.get("notes") or []:
            label = kit.label(panels.markup(_pieces([(text, tone)])), panels.TICK, use_markup=True, halign="center")
            box.add_widget(label)
        outer = AnchorLayout(anchor_y="center", size_hint_y=None, height=height)
        box.size_hint_y = None
        box.bind(minimum_height=box.setter("height"))
        outer.add_widget(box)
        self.zone_frame("furnace", slot, MATERIAL_FRAME, hit=box)
        return outer

    def ladder(self, stage, height):
        """強化段階（下が +1、上が上限）。済んだ段は金で塗り、打てる段は金の枠、腕前が足りない段は暗い。"""
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.label import Label
        from kivy.uix.floatlayout import FloatLayout
        kit = self.kit
        level, cap = int(stage.get("level") or 0), int(stage.get("cap") or 5)
        limit = int(stage.get("limit") or 7)
        need = int(stage.get("material_from") or 0)
        size, gap = kit.px(LADDER_STEP), kit.px(LADDER_GAP)
        layout = FloatLayout()
        shapes = []
        with layout.canvas:
            for index in range(limit):
                if index < level:
                    Color(*GOLD)
                    shapes.append(("fill", Rectangle(), None))
                elif index < cap:
                    Color(*panels.BG)
                    back = Rectangle()
                    Color(*GOLD)
                    shapes.append(("line", Line(width=1.2), back))
                else:
                    Color(*LOCKED_FILL)
                    back = Rectangle()
                    Color(*panels.FAINT)
                    shapes.append(("line", Line(width=1.2), back))
        labels = []
        for index in range(limit):
            color = GOLD if index < cap else panels.FAINT
            text = "+{}".format(index + 1)
            if need and index + 1 >= need:
                text += "  [size={}][color={}]{}[/color][/size]".format(int(kit.base * panels.TICK * 0.85),
                                                                      panels.hex_of(panels.FAINT), t(MATERIAL_TAG))
            label = kit._font(Label(text=text, color=color, font_size=kit.base * panels.TICK, markup=True,
                                    size_hint=(None, None)))
            label.texture_update()
            label.size = label.texture_size
            layout.add_widget(label)
            labels.append(label)
        title = kit._font(Label(text=t(LEVEL_WORD), color=panels.TEXT, font_size=kit.base * panels.META, bold=True,
                                size_hint=(None, None)))
        title.texture_update()
        title.size = title.texture_size
        layout.add_widget(title)
        def place(w, _v):
            # 四角の大きさは台の段の高さに収める（4:3 の窓では台が 48px のマスで低くなり、決めた大きさでは
            # 上の見出しと下の凡例にはみ出した。2026-12-01 の実機）
            room = w.height - title.height - kit.px(6)
            step = max(kit.px(8), min(size, (room - (limit - 1) * gap) / float(limit)))
            space = min(gap, step / 3.0)
            total = limit * step + (limit - 1) * space
            x = w.x + kit.px(LADDER_LEFT)
            bottom = w.y + (w.height - total - title.height - kit.px(6)) / 2.0
            for index, (kind, shape, back) in enumerate(shapes):
                y = bottom + index * (step + space)
                if kind == "fill":
                    shape.pos, shape.size = (x, y), (step, step)
                else:
                    back.pos, back.size = (x, y), (step, step)
                    shape.rectangle = (x, y, step, step)
                labels[index].pos = (x + step + kit.px(8), y + (step - labels[index].height) / 2.0)
            title.pos = (x, bottom + total + kit.px(6))
        layout.bind(pos=place, size=place)
        return layout

    def legend(self, height):
        from kivy.graphics import Color, Line, Rectangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(6))
        row.add_widget(Widget())
        for fill, edge, text in ((GOLD, GOLD, LEGEND[0]), (panels.BG, GOLD, LEGEND[1]),
                                 (LOCKED_FILL, panels.FAINT, LEGEND[2])):
            chip = Widget(size_hint=(None, None), size=(kit.px(14), kit.px(14)), pos_hint={"center_y": 0.5})
            with chip.canvas:
                Color(*fill)
                rect = Rectangle(pos=chip.pos, size=chip.size)
                Color(*edge)
                line = Line(rectangle=(chip.x, chip.y, chip.width, chip.height), width=1.1)

            def place(w, _v, r=rect, ln=line):
                r.pos = w.pos
                ln.rectangle = (w.x, w.y, w.width, w.height)
            chip.bind(pos=place)
            row.add_widget(chip)
            label = kit.label(t(text), panels.TICK, panels.DIM, wrap=False)
            label.pos_hint = {"center_y": 0.5}
            row.add_widget(label)
            row.add_widget(Widget(size_hint_x=None, width=kit.px(14)))
        row.add_widget(Widget())
        return row

    def auto_button(self, auto, height):
        """帯の右の「お任せで打つ」（押すと打ち込みを飛ばして、そのまま強化する）。`auto` は {text, enabled}。"""
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        text = auto.get("text") or t("お任せで打つ")
        enabled = bool(auto.get("enabled"))
        cls = _classes()["box"]
        width = _text_width(kit, text, panels.META) + kit.px(14) * 2 + kit.px(4)
        button = cls(orientation="horizontal", size_hint=(None, None), size=(width, height), padding=(kit.px(14), 0))
        kit.framed(button, color=panels.LINE if enabled else panels.FAINT)
        button.add_widget(_line(kit, text, panels.META, panels.TEXT if enabled else panels.FAINT, halign="center",
                                height=height))
        if enabled:
            button.bind(on_release=lambda *_a: self.on_auto())
        holder = AnchorLayout(anchor_x="right", anchor_y="center", size_hint_x=None, width=width)
        holder.add_widget(button)
        return holder

    def way_card(self, way):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        pad = kit.px(12)
        head_h = kit.base * panels.NAME * 1.4
        bar_h = kit.base * (panels.TICK * 1.5 * 2) + kit.px(12)
        button_h = kit.base * panels.BODY * 2.2
        lower_h = max(bar_h, button_h)
        card = kit.framed(BoxLayout(orientation="vertical", padding=(pad, kit.px(6), pad, kit.px(8)),
                                    spacing=kit.px(2), size_hint_y=None, height=head_h + lower_h + kit.px(18)),
                          color=BLOCK_LINE)
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=head_h, spacing=kit.px(12))
        title = kit.label(way["name"], panels.NAME, panels.TEXT if way.get("enabled") else panels.DIM, wrap=False)
        title.pos_hint = {"center_y": 0.5}
        head.add_widget(title)
        head.add_widget(_line(kit, way.get("note") or "", panels.TICK, panels.DIM, height=head_h))
        card.add_widget(head)
        lower = BoxLayout(orientation="horizontal", size_hint_y=None, height=lower_h, spacing=kit.px(16))
        if way.get("lo") is not None:
            bar = RangeBar(kit, way)
            bar.pos_hint = {"center_y": 0.5}
            lower.add_widget(bar)
        else:
            lower.add_widget(Widget())
        lower.add_widget(self.forge_button(way, button_h))
        card.add_widget(lower)
        return card

    def forge_button(self, way, height):
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        enabled = bool(way.get("enabled"))
        cls = _classes()["box"]
        width = kit.px(FORGE_BUTTON_W)
        button = cls(orientation="horizontal", size_hint=(None, None), size=(width, height), padding=(kit.px(14), 0))
        kit.framed(button, color=panels.LINE if enabled else panels.FAINT)
        left = way.get("button") or t(FORGE_LABEL)
        right = way.get("price_text") or ""
        if not enabled and way.get("reason"):
            left, right = way["reason"], ""
        button.add_widget(_line(kit, left, panels.BODY, panels.TEXT if enabled else panels.FAINT, height=height))
        if right:
            price = _line(kit, right, panels.BODY, panels.TEXT if enabled else panels.FAINT, halign="right",
                          height=height)
            button.add_widget(price)
        if enabled:
            button.bind(on_release=lambda *_a, key=way["way"]: self.on_forge(key))
        holder = AnchorLayout(anchor_x="right", anchor_y="center", size_hint_x=None, width=width)
        holder.add_widget(button)
        return holder

    # ------------------------------------------------------------ 右: 主と仕上がりの見込み
    def right(self, model):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        smith = model.get("smith") or {}
        box = self.column_box()
        box.add_widget(_band(kit, t("鍛冶屋の主")))
        side_px = kit.px(FACE) * cell_px() / 64.0       # 4:3 の窓では所持品のマスと同じく 3/4
        top = BoxLayout(orientation="horizontal", size_hint_y=None, height=side_px, spacing=kit.px(16))
        face = kit.framed(BoxLayout(size_hint=(None, None), size=(side_px, side_px)))
        head = _head_image(smith.get("fullbody")) if _exists(smith.get("fullbody")) else None
        if head is not None:
            face.add_widget(head)
        elif _exists(smith.get("face")):
            face.add_widget(_image(smith["face"]))
        top.add_widget(face)
        side = kit.stack(spacing=4)
        side.pos_hint = {"top": 1}
        # 4:3 の窓では欄が狭く、名前の字を一回り小さくする（最後の1字だけが次の行へ落ちた）
        side.add_widget(kit.label(smith.get("name") or "", panels.NAME if cell_px() >= 64 else panels.BODY,
                                  wrap=True))
        side.add_widget(kit.label(panels.markup([(t("腕前") + t(GAP), panels.DIM), (smith.get("stars_text") or "", GOLD)]),
                                  panels.BODY, use_markup=True))
        if smith.get("level_text"):
            side.add_widget(kit.label(smith["level_text"], panels.META, panels.FAINT))
        top.add_widget(side)
        box.add_widget(top)
        chip_w = _text_width(kit, "打てる段", panels.META) + kit.px(CHIP_PAD)
        rows = kit.stack(spacing=6)
        for label, pieces in smith.get("rows") or []:
            rows.add_widget(_chip_row(kit, label, _pieces(pieces), chip_w))
        box.add_widget(rows)
        box.add_widget(self.divider())
        self.outlook = kit.stack(spacing=4)
        self.outlook_way = False
        box.add_widget(self.outlook)
        box.add_widget(self.divider())
        box.add_widget(_line(kit, t("この店で鍛えた品"), panels.BODY, panels.TEXT))
        history = kit.column(spacing=6)
        for name, plus, note in smith.get("history") or []:
            line = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.BODY * 1.5)
            line.add_widget(_line(kit, name, panels.BODY, panels.TEXT))
            plus_label = _line(kit, plus, panels.BODY, GOLD, halign="right")
            plus_label.size_hint_x, plus_label.width = None, kit.base * 3
            line.add_widget(plus_label)
            history.add_widget(line)
            history.add_widget(_line(kit, note, panels.TICK, panels.DIM))
        if not smith.get("history"):
            history.add_widget(kit.label(t("まだ無い"), panels.META, panels.FAINT))
        box.add_widget(kit.scroller(history))
        box.add_widget(Widget(size_hint_y=None, height=0))
        return box

    def fill_outlook(self, way):
        """仕上がりの見込み（`350_` の合計の効果の位置）。増える数は緑、下がる数は赤。"""
        box = self.outlook
        self.outlook_way = way
        if box is None:
            return
        kit = self.kit
        box.clear_widgets()
        stat = self.model.get("stat_label") or ""
        title = [(t(OUTLOOK_TITLE), panels.TEXT)]
        if way is not None and way.get("lo") is not None:
            title.append((t(GAP) + way.get("name", ""), panels.DIM))
        box.add_widget(kit.label(panels.markup(title), panels.BODY, use_markup=True))
        if way is None or way.get("lo") is None:
            box.add_widget(kit.label(t(OUTLOOK_EMPTY), panels.META, panels.FAINT))
            return
        lo, hi, now = int(way["lo"]), int(way["hi"]), int(way["now"])
        big = panels.NAME * OUTLOOK_SCALE
        # 色の違う部品を並べる行なので、語順は部品の並びのまま（訳はこの並びで読める形にしてある）
        since = t("今の {now} から ", now=now)
        if lo == hi:
            main = [(stat + " ", panels.TEXT), (str(lo), _tone(lo - now))]
            sub = [(since, panels.DIM), (_signed(lo - now), _tone(lo - now))]
        else:
            main = [(stat + " ", panels.TEXT), (str(lo), _tone(lo - now)), (t(RANGE_SIGN), panels.DIM),
                    (str(hi), _tone(hi - now))]
            sub = [(since, panels.DIM), (_signed(lo - now), _tone(lo - now)), (t(RANGE_SIGN), panels.DIM),
                   (_signed(hi - now), _tone(hi - now))]
        box.add_widget(_line(kit, panels.markup(main), big, panels.TEXT, height=kit.base * big * 1.4))
        box.add_widget(_line(kit, panels.markup(sub), panels.META, panels.DIM))
        foot = []
        value = way.get("value")
        if value:
            foot += [(t("価値") + " ", panels.TEXT), (str(value[1]), _tone(value[1] - value[0]))]
        if way.get("price_text"):
            foot += [((t(GAP) if foot else "") + t("代金") + " ", panels.TEXT), (way["price_text"], panels.TEXT)]
        if foot:
            box.add_widget(_line(kit, panels.markup(foot), panels.BODY, panels.TEXT))
        if not way.get("enabled") and way.get("reason"):
            box.add_widget(_line(kit, way["reason"], panels.META, panels.FAINT))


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
        now_label = label(t("今 {now}", now=int(now)), panels.DIM)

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
            label = _line(kit, t(name), panels.TICK, panels.DIM, halign="center", height=label_h)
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
