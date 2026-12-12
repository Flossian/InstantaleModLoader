# -*- coding: utf-8 -*-
"""商談台の画面を描く。中身（辞書）は入口（`trade_overhaul.py`）が組む。

    win = window.DeskWindow(app, model, handlers, title=…, on_dismiss=fn, write=write)
    win.render(model)          # 描き直す

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）。品の絵はゲームの所持品と同じ1マス 64px
（4:3 と低いウィンドウでは小さくする。`cell_px`）。強調は金、主人公に得な額は緑、損な額は赤。

- 左: 店の品のグリッド。品を選んでいれば詳細と値段の内訳、選んでいなければ探している品とお得意さま
- 中: 店の背景と店主。下に買う台・売る台と差し引き。値切る間は、下が値切りの欄に替わる
- 右: 所持品のグリッドと、選んだ品の詳細と内訳

`handlers` は押したときの関数の辞書: `select(鍵, 側)`・`drop(鍵, 側, 置き場, マス)`・`quick(鍵, 側)`・`hover(鍵, 側)`・
`haggle()`・`back()`・`ask(つまみの位置)`・`slide(つまみの位置)`・`words(文)`・`deal()`・`action(番号)`・`confirm(はいか)`。

中身の文は入口で訳してある。ここで訳すのは、この画面が自分で書く見出しだけ（TECH.md §5.17）。
Kivy は関数の中でだけ読む。
"""
import os
import time

from instantale_modloader import i18n, items, panels, ui

t = i18n.translator(__file__)

GOLD = (0.87, 0.75, 0.35, 1)
GREEN = (0.45, 0.78, 0.47, 1)
RED = (0.86, 0.45, 0.40, 1)
TONES = {"gain": GREEN, "loss": RED, "even": panels.TEXT, "gold": GOLD, "dim": panels.DIM}
CELL_FILL = (0.015, 0.012, 0.012, 1)
CELL_LINE = (0.18, 0.18, 0.17, 1)
#: ゲームのマスに入らない品のために、画面の上だけで右に足した列のマスの枠（ゲームのマスより暗い）。
SPILL_LINE = (0.11, 0.11, 0.10, 1)
INPUT_FILL = (0.03, 0.03, 0.04, 1)
TAG_FILL = (0.15, 0.15, 0.17, 1)
SHADE = (0.03, 0.03, 0.05, 0.82)
CLEAR = (0, 0, 0, 0)
DIMMED = 0.3
SIZE_HINT = (0.94, 0.88)
#: 3列の幅の比（1920 幅の画面での px）と、列の間。
COLUMNS = (430, 854, 430)
GAP = 20
#: 同じ品を続けて2回押したとみなす間（秒）。
DOUBLE_PRESS = 0.35
#: 店主の絵。人物の背の高さ（場面の高さの倍数。上半身が見える）と、頭の上の空き（場面の高さの割合）。
FIGURE_TALL = 1.84
FIGURE_GAP = 0.03
#: 店主の台詞の欄の最小の行数（台詞の長さで名前の行が上下に動かないように）。
LINE_ROWS = 3
#: 目玉の札の字の大きさ（1マスの幅の割合）。品の絵を隠しすぎないように値札より小さい。
SPECIAL_SCALE = 0.19
#: 立ち絵の中の人物の範囲 {(パス, 更新時刻): 割合}。
_FIGURES = {}
#: 読み直した絵の更新時刻（`{パス: 更新時刻}`）。
_STAMPS = {}

HEAD_SHOP = i18n.mark("店の品")
HEAD_BUY = i18n.mark("買う")
HEAD_SELL = i18n.mark("売る")
HEAD_SEEK = i18n.mark("探している品")
HEAD_REGULAR = i18n.mark("お得意さま")
HEAD_HAGGLE = i18n.mark("値切り")
HEAD_NET = i18n.mark("差し引き")
HEAD_AFTER = i18n.mark("取引の後")
HEAD_CHANCE = i18n.mark("この額に応じる見込み")
#: 値切りの欄の見出しの右。その日に断られてよい残りの回数（`rules.PATIENCE`）。
LEFT_TEXT = i18n.mark("あと{count}回断られると、今日はもう値切れない")
LEFT_NONE = i18n.mark("今日はもう値切れない")
#: つまみの帯の両端。
END_EASY = i18n.mark("応じやすい")
END_HARD = i18n.mark("断られやすい")
HEAD_GOLD = i18n.mark("所持金")
SPECIAL_TAG = i18n.mark("目玉")
WORDS_HINT = i18n.mark("言い分")

_CLASSES = {}


def _blend(tone, light=1):
    """見込み（0〜1）の色。高いほど緑、低いほど赤。`light` で暗くする。"""
    return [(GREEN[i] * tone + RED[i] * (1 - tone)) * light for i in range(3)] + [1]


def _classes():
    """Kivy の部品の派生（読むのは1回）。"""
    if not _CLASSES:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.stencilview import StencilView
        from kivy.uix.widget import Widget

        class DeskPressBox(ButtonBehavior, BoxLayout):
            pass

        class DeskScene(StencilView, FloatLayout):
            pass

        class DeskSlider(Widget):
            """横に動かすつまみの受け口。動いた位置は `on_move(x)` へ渡す。"""
            on_move = None

            def on_touch_down(self, touch):
                if self.on_move is None or not self.collide_point(*touch.pos):
                    return False
                touch.grab(self)
                self.on_move(touch.x)
                return True

            def on_touch_move(self, touch):
                if touch.grab_current is not self:
                    return False
                self.on_move(touch.x)
                return True

            def on_touch_up(self, touch):
                if touch.grab_current is not self:
                    return False
                touch.ungrab(self)
                return True

        _CLASSES.update(press=DeskPressBox, scene=DeskScene, slider=DeskSlider)
    return _CLASSES


def cell_px():
    """所持品の1マス（px）。ゲームの所持品と同じ 64px。4:3 のウィンドウでは 48px。

    低いウィンドウでは、グリッドの下に詳細が入るように縮める（6段で高さの 4 割まで）。
    """
    try:
        from kivy.core.window import Window
        width, height = float(Window.width), max(1.0, float(Window.height))
    except Exception:
        return 64
    return int(min(64 if width / height >= 1.6 else 48, height * 0.4 / 6))


def side_room(kit):
    """左右の欄の中の幅（px）。"""
    try:
        from kivy.core.window import Window
        width = (Window.width * SIZE_HINT[0] - kit.px(40) - kit.px(GAP) * 2) * COLUMNS[0] / float(sum(COLUMNS))
    except Exception:
        return 1 << 16
    return width - kit.px(14) * 2 - kit.px(4)


def tray_cell(kit, cols):
    """買う台・売る台の1マス（px）。2つの台が真ん中の列に並ばない狭いウィンドウでは縮める。"""
    cell = cell_px()
    try:
        from kivy.core.window import Window
        room = (Window.width * SIZE_HINT[0] - kit.px(40) - kit.px(GAP) * 2) * COLUMNS[1] / float(sum(COLUMNS))
    except Exception:
        return cell
    return int(max(16, min(cell, (room - kit.px(12) * 2 - kit.px(GAP)) // (cols * 2))))


def _exists(path):
    """絵が引けるか。ゲームの外の絵は Kivy の探し先で見る。"""
    if not isinstance(path, str) or not path:
        return False
    if os.path.isfile(path):
        return True
    try:
        from kivy.resources import resource_find
        return resource_find(path) is not None
    except Exception:
        return False


def _picture(path, **options):
    """ゲームの絵の部品。同じファイル名へ描き直された絵は、Kivy のキャッシュに残る古い絵を捨てて読み直す。"""
    from kivy.uix.image import Image
    image = Image(source=path, size_hint=(None, None), **options)
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return image
    if _STAMPS.get(path) != stamp:          # 初めて見る絵も、会話などが読んだ古い版が残っていることがある
        ui.reload_image(image)
        _STAMPS[path] = stamp
    return image


def _figure(path):
    """立ち絵の中で人物が見えている範囲 `(左, 上, 右, 下)`（絵の大きさに対する割合）。読めなければ絵の全体。

    背景を抜いた絵は、人物の大きさも余白も1枚ごとに違う。縮めてから見るので、離れた小さな塗り残しは数えない。
    """
    try:
        key = (path, os.path.getmtime(path))
        if key not in _FIGURES:
            from PIL import Image
            with Image.open(path) as picture:
                alpha = picture.convert("RGBA").getchannel("A").resize((64, 128), Image.BOX)
            x0, y0, x1, y1 = alpha.point(lambda value: 255 if value > 60 else 0).getbbox() or (0, 0, 64, 128)
            _FIGURES[key] = (x0 / 64.0, y0 / 128.0, x1 / 64.0, y1 / 128.0)
        return _FIGURES[key]
    except Exception:
        return (0.0, 0.0, 1.0, 1.0)


def _item_image(source, size):
    """品の絵（ドット絵が滲まないよう拡大は最近傍）。引けなければ None。"""
    from kivy.uix.image import Image
    source = items.shown_image(source)
    if not _exists(source):
        return None
    image = Image(source=source, fit_mode="contain", size_hint=(None, None), size=size)

    def nearest(_w, texture):
        if texture is not None:
            texture.mag_filter = "nearest"
    image.bind(texture=nearest)
    nearest(image, image.texture)
    return image


def _shrink(label, size, smallest):
    """1行の字が幅に入らなければ、`smallest` まで字を縮める（それでも入らなければ末尾を切る）。

    字の幅は折り返さずに測る（部品の `text_size` は幅に縛られていて、折り返した幅しか出ない）。
    """
    from kivy.core.text import Label as CoreLabel
    measure = CoreLabel(text=label.text, font_size=size, font_name=label.font_name)
    measure.refresh()
    need = measure.texture.size[0] if measure.texture is not None else 0
    room = label.width - _side_pad(label)
    label.font_size = max(smallest, size * room / float(need)) if need > room > 0 else size


def _side_pad(label):
    """字の部品の左右の余白の合計。"""
    pad = list(label.padding) if isinstance(label.padding, (list, tuple)) else [label.padding]
    return (pad[0] + pad[2]) if len(pad) == 4 else (pad[0] * 2 if pad else 0)


def _fill(widget, color):
    from kivy.graphics import Color, Rectangle
    with widget.canvas.before:
        Color(*color)
        rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(rect, "pos", v), size=lambda w, v: setattr(rect, "size", v))
    return widget


def _line(kit, text, scale, color, halign="left", height=None, markup=False):
    """1行の字（幅は親に合わせ、はみ出したら切る）。"""
    from kivy.uix.label import Label
    label = kit._font(Label(text=text or "", color=color, font_size=kit.base * scale, halign=halign, valign="middle",
                            size_hint_y=None, height=height or kit.base * scale * 1.5, shorten=True,
                            shorten_from="right", markup=markup))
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


def _divider(kit, color=panels.FAINT):
    from kivy.uix.widget import Widget
    return _fill(Widget(size_hint_y=None, height=max(1, int(round(kit.px(1))))), color)


class DeskWindow(object):
    """商談台の画面を1枚持つ。`render` で中身を描き直す。"""

    def __init__(self, app, model, handlers, *, title, on_dismiss, write=None):
        self.app = app
        self.on = handlers
        self.write = write
        self.body = None
        self.kit = None
        self.mover = None
        self.gold_label = None
        #: マウスを乗せた品。`targets` は (部品, 鍵, 側)、`at` は今乗っている部品、`widget` は出している箱。
        self.box = {"targets": [], "at": None, "widget": None}
        self.cell_of = {}                           # (鍵, 側) -> その品を出しているマスの大きさ（運ぶ間の絵に使う）
        self.last_press = None
        #: 値切りの欄を描いている間だけ。つまみの位置と、動かしたとき書き換える字。
        self.slider = None

        def closed(*_args):
            self.unwatch()
            on_dismiss()
        self.view = panels.open_window(app, title, self.build_root, subtitle=model.get("subtitle") or "",
                                       on_dismiss=closed, size_hint=SIZE_HINT, subtitle_inline=True)
        self.add_gold()
        self.watch()
        self.render(model)

    def add_gold(self):
        """見出しの右、閉じるボタンの左に所持金を置く。"""
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        head = self.view.children[0].children[-1]
        holder = AnchorLayout(anchor_x="right", anchor_y="center", padding=(0, 0, kit.px(18), 0))
        self.gold_label = kit.label("", panels.NAME, wrap=False, use_markup=True)
        holder.add_widget(self.gold_label)
        head.add_widget(holder, index=1)

    # ------------------------------------------------------------ マウスを乗せた品
    def watch(self):
        from kivy.core.window import Window
        Window.bind(mouse_pos=self.on_mouse)

    def unwatch(self):
        from kivy.core.window import Window
        Window.unbind(mouse_pos=self.on_mouse)
        self.hide_box()
        if self.mover is not None:
            self.mover.close()

    def on_mouse(self, _window, pos):
        """マウスが品の上に来たら、品の右にゲームの詳細の箱を出す。運んでいる間は出さない。"""
        try:
            if self.mover is not None and self.mover.moving:
                self.hide_box()
                return
            for widget, key, side in self.box["targets"]:
                if panels.hit(widget, pos):
                    if widget is not self.box["at"]:
                        self.show_box(widget, key, side)
                    return
            self.hide_box()
        except Exception as exc:
            self.hide_box()
            if self.write is not None:
                self.write("WARN hover: {}".format(exc))

    def show_box(self, widget, key, side):
        from kivy.core.window import Window
        self.hide_box()
        self.box["at"] = widget
        box = self.on["hover"](key, side)
        if box is None:
            return
        x0, _y0 = widget.to_window(widget.x, widget.y)
        x1, y1 = widget.to_window(widget.right, widget.top)

        def place(*_args):
            x = x1 if x1 + box.width <= Window.width else x0 - box.width
            pos = (max(0, min(x, Window.width - box.width)),
                   max(0, min(y1 - box.height, Window.height - box.height)))
            if tuple(box.pos) != pos:
                box.pos = pos
        box.bind(size=place)
        place()
        Window.add_widget(box)
        self.box["widget"] = box

    def hide_box(self):
        box, self.box["widget"], self.box["at"] = self.box["widget"], None, None
        if box is not None and box.parent is not None:
            box.parent.remove_widget(box)

    # ------------------------------------------------------------ 組み立て
    def build_root(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        self.mover = panels.DragDrop(kit, ghost=self.ghost, on_press=self.pressed, on_drop_at=self.dropped,
                                     home=("shop", "mine"), lit=GOLD)
        self.body = BoxLayout(orientation="horizontal", spacing=kit.px(GAP))
        return self.body

    def ghost(self, info):
        """運んでいる間に指の下に出す品の絵。大きさは、品を出しているマスの大きさに合わせる。"""
        from kivy.uix.floatlayout import FloatLayout
        cell = self.cell_of.get((info.get("key"), info.get("side")), cell_px())
        holder = FloatLayout(size_hint=(None, None), size=(info["w"] * cell, info["h"] * cell))
        ui.paint_rarity(holder, info.get("rarity"))
        image = _item_image(info.get("image"), holder.size)
        if image is not None:
            holder.bind(pos=lambda w, v: setattr(image, "pos", v))
            holder.add_widget(image)
        return holder

    def pressed(self, info, _source):
        """押した。同じ品を続けて2回押したら、台へ載せる（台の上なら戻す）。"""
        self.hide_box()
        now = time.monotonic()
        before, self.last_press = self.last_press, None
        if before is not None and before[:2] == (info["key"], info["side"]) and now - before[2] < DOUBLE_PRESS \
                and info.get("accepts"):
            self.mover.close()
            self.on["quick"](info["key"], info["side"])
            return
        self.on["select"](info["key"], info["side"])
        # 描き直しにかかった時間は、2回押しの間に数えない
        self.last_press = (info["key"], info["side"], time.monotonic())

    def dropped(self, info, _source, zone, cell):
        self.on["drop"](info["key"], info["side"], zone, cell)

    def render(self, model):
        if self.body is None:
            return
        self.hide_box()
        self.box["targets"] = []
        self.cell_of = {}
        self.mover.clear()
        self.slider = None
        self.gold_label.text = panels.markup([(t(HEAD_GOLD) + "  ", panels.DIM), (model.get("gold") or "", None)])
        self.body.clear_widgets()
        for builder, share in zip((self.left, self.middle, self.right), COLUMNS):
            column = builder(model)
            column.size_hint_x = share / float(sum(COLUMNS))
            self.body.add_widget(column)

    def column_box(self):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        return kit.framed(BoxLayout(orientation="vertical", padding=kit.px(14), spacing=kit.px(6)))

    def head(self, text, right="", color=panels.DIM):
        kit = self.kit
        row = _row(kit.base * 1.7)
        row.add_widget(_line(kit, text, panels.BODY, panels.TEXT, height=row.height))
        if right:
            row.add_widget(_fit(kit, right, panels.META, color, height=row.height))
        return row

    # ------------------------------------------------------------ 品のマス
    def cells(self, cols, rows, cell, game_cols=None):
        """マス目。`game_cols` より右の列（ゲームのマスに無い、画面の上だけの列）は枠を暗くする。"""
        from kivy.graphics import Color, Rectangle
        from kivy.uix.relativelayout import RelativeLayout
        layout = RelativeLayout(size_hint=(None, None), size=(cols * cell, rows * cell))
        with layout.canvas.before:
            for gx in range(cols):
                for gy in range(rows):
                    Color(*(SPILL_LINE if game_cols is not None and gx >= game_cols else CELL_LINE))
                    Rectangle(pos=(gx * cell, gy * cell), size=(cell, cell))
                    Color(*CELL_FILL)
                    Rectangle(pos=(gx * cell + 1, gy * cell + 1), size=(cell - 2, cell - 2))
        return layout

    def item(self, info, source, cell, tag_cell=None):
        """押せて運べる品。下端に値札、左上に目玉の札。`tag_cell` は札の字の大きさの基にするマスの幅（既定は `cell_px()`）。"""
        widget = self.mover.item(info, source, size=(info["w"] * cell, info["h"] * cell))
        self.cell_of[(info.get("key"), info.get("side"))] = cell
        mark = GOLD if info.get("wanted") else (panels.TEXT if info.get("selected") else None)
        ui.paint_rarity(widget, info.get("rarity"), mark)
        image = _item_image(info.get("image"), widget.size)
        if image is not None:
            widget.bind(pos=lambda w, v: setattr(image, "pos", v))
            widget.add_widget(image)
        if info.get("price"):
            self.tag(widget, info["price"], TONES.get(info.get("tone"), panels.TEXT), cell=tag_cell)
        if info.get("special"):
            self.tag(widget, t(SPECIAL_TAG), (0.05, 0.05, 0.05, 1), fill=GOLD, bottom=False, scale=SPECIAL_SCALE,
                     cell=tag_cell)
        if info.get("dim"):
            widget.opacity = DIMMED
        self.box["targets"].append((widget, info["key"], info["side"]))
        return widget

    def tag(self, widget, text, color, fill=(0.02, 0.02, 0.03, 0.78), bottom=True, scale=0.24, cell=None):
        """品の札。`bottom` なら右下（値札）、そうでなければ左上の角（目玉）。`scale` は字の大きさ（1マスの幅の割合）。

        `cell` は字の大きさの基にするマスの幅（px。既定は `cell_px()`）。右に列を足して縮めたグリッドが渡す。
        """
        from kivy.graphics import Color, Rectangle
        from kivy.uix.label import Label
        kit = self.kit
        label = kit._font(Label(text=text, color=color, font_size=min(kit.base * panels.TICK, (cell or cell_px()) * scale),
                                size_hint=(None, None)))
        label.texture_update()
        label.size = (label.texture_size[0] + 4, label.texture_size[1] * 0.9)
        with label.canvas.before:
            Color(*fill)
            rect = Rectangle(size=label.size)

        def place(*_args):
            if bottom:
                label.pos = (widget.x + widget.width - label.width - 2, widget.y + 2)
            else:
                label.pos = (widget.x + 1, widget.y + widget.height - label.height - 1)
            rect.pos = label.pos
        widget.bind(pos=place)
        place()
        widget.add_widget(label)

    def grid(self, grid, name):
        """持ち物のグリッド（位置は下から数える）。"""
        from kivy.uix.anchorlayout import AnchorLayout
        cell = cell_px()
        tag_cell = None
        if grid["cols"] > grid.get("game_cols", grid["cols"]):
            # 右に列を足したグリッドは、横の欄の幅に入るまでマスを縮める。札の字もマスに合わせて縮める
            cell = tag_cell = int(max(16, min(cell, side_room(self.kit) // grid["cols"])))
        layout = self.cells(grid["cols"], grid["rows"], cell, grid.get("game_cols"))
        for info in grid["items"]:
            widget = self.item(info, name, cell, tag_cell)
            widget.pos = (info["x"] * cell, info["y"] * cell)
            layout.add_widget(widget)
        holder = AnchorLayout(size_hint_y=None, height=layout.height)
        holder.add_widget(layout)
        return holder

    def tray(self, tray, name, title, cell):
        """買う台・売る台。見出しの右に合計。"""
        from kivy.graphics import Color, Line
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        cols, rows = tray["cells"]
        box = BoxLayout(orientation="vertical", size_hint=(None, None), width=cols * cell, spacing=kit.px(2))
        head = self.head(title, tray.get("total") or "", panels.TEXT)
        layout = self.cells(cols, rows, cell)
        for info in tray["items"]:
            widget = self.item(info, name, cell)
            widget.pos = (info["x"] * cell, (rows - info["y"] - info["h"]) * cell)
            layout.add_widget(widget)
        # 枠は品の上に描く（マス目の入れ物に重ねた子に描く）
        frame = Widget(size_hint=(None, None), size=layout.size, pos=(0, 0))
        with frame.canvas:
            color = Color(*CLEAR)
            Line(rectangle=(1, 1, cols * cell - 2, rows * cell - 2), width=kit.px(1.2))
        layout.add_widget(frame)
        self.mover.zone(name, layout, color, cells=(cols, rows, cell))
        box.add_widget(head)
        box.add_widget(layout)
        box.height = head.height + kit.px(2) + layout.height
        return box

    # ------------------------------------------------------------ 左と右
    def left(self, model):
        from kivy.uix.widget import Widget
        box = self.column_box()
        box.add_widget(self.head(t(HEAD_SHOP), model.get("restock") or ""))
        box.add_widget(self.grid(model["shop"], "shop"))
        box.add_widget(_divider(self.kit))
        if model.get("shop_detail"):
            self.detail(box, model["shop_detail"])
        else:
            self.seek(box, model.get("seek") or {})
            # 残りの高さは、探している品の一覧が要る分まで先に取る（`seek`）
            box.add_widget(Widget(size_hint_y=0.001))
        return box

    def right(self, model):
        from kivy.uix.widget import Widget
        box = self.column_box()
        box.add_widget(self.head(i18n.game("所持品")))          # ゲームの所持品の見出しと同じ訳
        box.add_widget(self.grid(model["mine"], "mine"))
        box.add_widget(_divider(self.kit))
        if model.get("mine_detail"):
            self.detail(box, model["mine_detail"])
        else:
            box.add_widget(Widget())
        return box

    def detail(self, box, info):
        """選んだ品。名前・種類・説明・値段の内訳・今の額。

        内訳と額は欄の下端に置き、説明は残りの高さに入る行まで出す（全文はマウスを乗せた詳細の箱で読める）。
        """
        from kivy.uix.widget import Widget
        kit = self.kit
        name = _line(kit, info["name"], panels.NAME, ui.rarity_text_color(info.get("rarity")))
        # 長い名前は字を縮めて全部見せる（4:3 では切れていた）
        name.bind(width=lambda w, _v: _shrink(w, kit.base * panels.NAME, kit.base * panels.META))
        box.add_widget(name)
        box.add_widget(_line(kit, info["kind"], panels.TICK, panels.DIM))
        if info.get("ask"):
            box.add_widget(_divider(kit))
            box.add_widget(kit.label(info["ask"]["text"], panels.META))
            buttons = _row(kit.base * 2.0, kit.px(8))
            buttons.add_widget(self.button(info["ask"]["yes"], lambda: self.on["confirm"](True), color=GOLD))
            buttons.add_widget(self.button(info["ask"]["no"], lambda: self.on["confirm"](False)))
            box.add_widget(buttons)
            box.add_widget(Widget())
            return
        text = _line(kit, info["description"], panels.TICK, panels.DIM)
        text.shorten, text.valign, text.size_hint_y = False, "top", 1
        box.add_widget(panels.kinsoku(text))
        if info.get("actions"):
            # 盗むなどの行動は値段の行と分ける（値段を操作するボタンに見えていた）
            acts = _row(kit.base * 2.0, kit.px(8))
            for index, label in enumerate(info["actions"]):
                action = self.button(label, lambda index=index: self.on["action"](index))
                action.label.texture_update()
                action.size_hint_x, action.width = None, max(kit.base * 5, action.label.texture_size[0] + kit.px(28))
                acts.add_widget(action)
            acts.add_widget(Widget())
            box.add_widget(acts)
        for row in info.get("rows") or []:
            box.add_widget(self.price_row(row))
        if info.get("note"):
            box.add_widget(kit.label(info["note"], panels.TICK, RED))
        if info.get("total"):
            box.add_widget(_divider(kit))
            total = _row(kit.base * 2.0, kit.px(8))
            total.add_widget(_fit(kit, info["total_label"], panels.META, panels.DIM, height=total.height))
            total.add_widget(_line(kit, info["total"], panels.NAME, panels.TEXT, halign="right", height=total.height))
            box.add_widget(total)

    def price_row(self, row):
        """内訳の1行。見出しの札・理由（長ければ折り返して行を伸ばす）・動いた割合。"""
        kit = self.kit
        line = _row(kit.base * 1.5, kit.px(8))
        name = _fill(_line(kit, row["label"], panels.TICK, panels.DIM, halign="center", height=line.height), TAG_FILL)
        name.size_hint_x, name.width = None, kit.base * 4.8
        line.add_widget(name)
        value = _fit(kit, row["value"], panels.META, TONES.get(row.get("tone"), panels.TEXT), height=line.height)
        detail = panels.kinsoku(kit.label(row.get("detail") or "", panels.TICK))
        name.pos_hint = value.pos_hint = detail.pos_hint = {"center_y": 0.5}
        least = line.height
        detail.bind(height=lambda _w, tall: setattr(line, "height", max(least, tall)))
        line.add_widget(detail)
        line.add_widget(value)
        return line

    def seek(self, box, info):
        """探している品（種類・理由・倍率）と、お得意さまの ★ と次までの帯。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        rows = info.get("rows") or []
        if rows:
            box.add_widget(self.head(t(HEAD_SEEK), info.get("until") or ""))
            # 理由が長くて下に収まらない分はスクロールで読む。収まるなら中身の高さのまま
            cards = kit.stack(spacing=6)
            view = kit.scroller(cards)
            bar = view.bar_width

            def fit(*_args):
                view.size_hint_max_y = cards.height
                view.bar_width = bar if cards.height > view.height + 1 else 0
            cards.bind(height=fit)
            view.bind(height=fit)
            fit()
            box.add_widget(view)
        for row in rows:
            card = BoxLayout(orientation="horizontal", size_hint_y=None, padding=(kit.px(12), kit.px(6)),
                             spacing=kit.px(8))
            kit.framed(card, color=GOLD if row.get("held") else panels.FAINT)
            side = kit.stack(spacing=1)
            side.pos_hint = {"center_y": 0.5}
            side.add_widget(_line(kit, row["name"], panels.BODY, panels.TEXT))
            if row.get("reason"):
                side.add_widget(panels.kinsoku(kit.label(row["reason"], panels.TICK, panels.DIM)))
            card.add_widget(side)
            rate = _fit(kit, row["rate"], panels.NAME, GREEN if row.get("held") else panels.DIM)
            rate.pos_hint = {"center_y": 0.5}
            card.add_widget(rate)
            side.bind(height=lambda _w, value, card=card: setattr(card, "height", value + kit.px(12)))
            card.height = side.height + kit.px(12)
            cards.add_widget(card)
        if info.get("stars"):
            box.add_widget(self.head(t(HEAD_REGULAR), info["stars"], GOLD))
            box.add_widget(kit.meter(info.get("ratio") or 0, GOLD))
            if info.get("next"):
                box.add_widget(kit.label(info["next"], panels.TICK, panels.DIM))

    # ------------------------------------------------------------ 中
    def middle(self, model):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = kit.framed(BoxLayout(orientation="vertical"))
        box.add_widget(self.scene(model["keeper"]))
        box.add_widget(_divider(kit, panels.LINE))
        cols, rows = model["buy"]["cells"]
        cell = tray_cell(kit, cols)
        # 値切りの欄と台を同じ高さにし、切り替えても上の絵が動かないようにする
        height = kit.px(12) * 2 + kit.base * 1.7 + kit.px(2) + cell * rows + kit.px(8) + kit.base * 3.6
        lower = BoxLayout(orientation="vertical", size_hint_y=None, height=height, padding=kit.px(12),
                          spacing=kit.px(8))
        if model.get("haggle"):
            self.haggle(lower, model["haggle"])
        else:
            self.trays(lower, model, cell)
        box.add_widget(lower)
        return box

    def scene(self, keeper):
        """店の背景（ゲームが描いた絵）に店主の上半身を重ね、下に名前・好感度・応じ方・台詞。"""
        kit = self.kit
        scene = _classes()["scene"]()
        if _exists(keeper.get("background")):
            back = _picture(keeper["background"], fit_mode="cover", color=(0.6, 0.6, 0.6, 1))
            scene.bind(pos=lambda w, v: setattr(back, "pos", v), size=lambda w, v: setattr(back, "size", v))
            scene.add_widget(back)
        if _exists(keeper.get("portrait")):
            face = _picture(keeper["portrait"], fit_mode="contain")
            left, top, right, bottom = _figure(keeper["portrait"])

            def stand(*_args):
                # 人物の頭を場面の上端に、体の真ん中を場面の真ん中に合わせ、上半身が見える大きさにする
                tall = scene.height * FIGURE_TALL / max(0.2, bottom - top)
                wide = tall * (face.texture.width / float(face.texture.height) if face.texture else 0.5)
                face.size = (wide, tall)
                face.pos = (scene.x + scene.width / 2.0 - wide * (left + right) / 2.0,
                            scene.y + scene.height * (1 - FIGURE_GAP) - tall * (1 - top))
            scene.bind(pos=stand, size=stand)
            scene.add_widget(face)
        band = _fill(kit.stack(spacing=2, padding=12), SHADE)
        band.size_hint_x = None
        row = _row(kit.base * 1.6, kit.px(12))
        row.add_widget(_fit(kit, keeper.get("name") or "", panels.BODY, panels.TEXT, height=row.height))
        if keeper.get("affinity"):
            row.add_widget(_fit(kit, keeper["affinity"], panels.TICK, panels.DIM, height=row.height))
        row.add_widget(_line(kit, keeper.get("mood") or "", panels.META, TONES.get(keeper.get("mood_tone"), panels.DIM),
                             halign="right", height=row.height))
        band.add_widget(row)
        line = panels.kinsoku(kit.label(keeper.get("line") or "", panels.BODY))
        # 台詞が短くても3行分の高さを取り、名前の行の位置を変えない（長ければ伸びる）
        rows = kit.base * panels.BODY * 1.2 * LINE_ROWS
        # 高さの側で下限を掛ける（`kit.label` の texture_size の bind が高さを字の高さに戻すので、
        # texture_size の bind で max を取っても、後から呼ばれる側に上書きされる）
        line.bind(height=lambda w, tall: setattr(w, "height", rows) if tall < rows else None)
        line.height = rows
        band.add_widget(line)

        def seat(*_args):
            band.width = scene.width
            band.pos = scene.pos
        scene.bind(pos=seat, size=seat)
        scene.add_widget(band)
        return scene

    def trays(self, box, model, cell):
        """買う台・売る台と、差し引き・値切る・取引する。"""
        from kivy.uix.widget import Widget
        kit = self.kit
        buy = self.tray(model["buy"], "buy", t(HEAD_BUY), cell)
        sell = self.tray(model["sell"], "sell", t(HEAD_SELL), cell)
        row = _row(buy.height)
        for widget in (buy, Widget(), sell):
            row.add_widget(widget)
        box.add_widget(row)
        net = model["net"]
        foot = _row(kit.base * 3.6, kit.px(14))
        side = kit.stack(spacing=0)
        side.pos_hint = {"center_y": 0.5}
        top = _row(kit.base * 2.2, kit.px(10))
        top.add_widget(_fit(kit, net.get("head") or t(HEAD_NET), panels.META, panels.DIM, height=top.height))
        top.add_widget(_line(kit, net["text"], 1.6, TONES.get(net.get("tone"), panels.TEXT), height=top.height))
        side.add_widget(top)
        after = _row(kit.base * 1.4, kit.px(10))
        if net.get("note"):
            after.add_widget(_line(kit, net["note"], panels.TICK, RED, height=after.height))
        else:
            after.add_widget(_fit(kit, t(HEAD_AFTER), panels.TICK, panels.DIM, height=after.height))
            after.add_widget(_line(kit, net["after"], panels.META, panels.TEXT, height=after.height))
        side.add_widget(after)
        foot.add_widget(side)
        for info, name, color in ((model["haggle_button"], "haggle", panels.LINE), (model["deal_button"], "deal", GOLD)):
            button = self.button(info["text"], self.on[name], color=color, enabled=info["enabled"],
                                 sub=info.get("sub") or None)
            button.size_hint = (0.42, None)
            button.height = kit.base * 2.8
            button.pos_hint = {"center_y": 0.5}
            foot.add_widget(button)
        box.add_widget(foot)

    def button(self, text, on_press, color=panels.LINE, enabled=True, sub=None, sub_color=panels.DIM):
        """枠つきのボタン。字は `button.label`。

        `sub` を渡すと2行になり、下の行（`button.sub`）に小さく出す（押せない理由）。下の行は幅に入らなければ字を縮める。
        1行に詰めると、狭い画面や長い言語で途中から切れていた。
        """
        kit = self.kit
        box = _classes()["press"](orientation="vertical" if sub is not None else "horizontal",
                                  padding=(kit.px(6), kit.px(3) if sub is not None else 0))
        kit.framed(box, color=color if enabled else panels.FAINT)
        box.label = _line(kit, text, panels.BODY, panels.TEXT if enabled else panels.DIM, halign="center")
        box.label.size_hint_y = 1
        box.add_widget(box.label)
        box.sub = None
        if sub is not None:
            box.label.valign = "bottom"
            # 下の行は字の高さだけ取り、残りを上の行に回す（割合で分けると、低いボタンで下の字が欠けた）
            box.sub = _line(kit, sub, panels.TICK, sub_color if enabled else panels.DIM, halign="center",
                            height=kit.base * panels.TICK * 1.3)
            box.sub.bind(width=lambda w, _v: _shrink(w, kit.base * panels.TICK, kit.base * 0.55))
            box.add_widget(box.sub)
        if enabled:
            box.bind(on_release=lambda *_a: on_press())
        return box

    # ------------------------------------------------------------ 値切り
    def haggle(self, box, info):
        """額のつまみ、応じる見込みと内訳、言い分、ボタン。"""
        from kivy.uix.textinput import TextInput
        from kivy.uix.widget import Widget
        kit = self.kit
        open_now = bool(info["can_ask"])
        head = _row(kit.base * 1.7, kit.px(10))
        head.add_widget(_line(kit, t(HEAD_HAGGLE), panels.BODY, panels.TEXT, height=head.height))
        left = info["patience"]
        head.add_widget(_fit(kit, t(LEFT_TEXT, count=left) if left > 0 else t(LEFT_NONE), panels.META,
                             panels.DIM if left > 1 else RED, height=head.height))
        box.add_widget(head)
        chance = _row(kit.base * 2.2, kit.px(16))
        chance.add_widget(_fit(kit, t(HEAD_CHANCE), panels.META, panels.DIM, height=chance.height))
        odds = _line(kit, "", 1.6, panels.TEXT, height=chance.height)
        odds.size_hint_x, odds.width = None, kit.base * 4
        chance.add_widget(odds)
        if info["patience"] <= 0:
            chance.opacity = 0          # もう持ちかけられないので、見込みは出さない（高さは空けておく）
        pieces = []
        for label, amount, tone in info["parts"]:
            pieces += [(label + " ", panels.DIM), (amount + "  ", TONES.get(tone, panels.DIM))]
        # 内訳は2行まで折り返す（1行に詰めると、狭い画面や長い言語で途中から切れていた。
        # この欄の高さは台に揃えてあり、段は足せない）
        parts = _line(kit, panels.markup(pieces), panels.TICK, panels.DIM, height=chance.height, markup=True)
        parts.shorten, parts.max_lines = False, 2
        chance.add_widget(parts)
        ask = self.button("", lambda: self.on["ask"](self.slider["ratio"]), enabled=open_now)
        self.slider = {"ratio": info["ratio"], "odds": odds, "ask": ask.label, "waiting": info.get("waiting")}
        amount = self.slide(info["ratio"])
        box.add_widget(self.haggle_bar(info, amount))
        box.add_widget(chance)
        box.add_widget(Widget())
        height = kit.base * 2.2
        pad = max(0, (height - kit.base * 1.35) / 2.0)
        words = kit._font(TextInput(text=info["words"], multiline=False, size_hint_y=None, height=height,
                                    font_size=kit.base * panels.BODY, foreground_color=panels.TEXT,
                                    background_normal="", background_active="", background_disabled_normal="",
                                    background_color=INPUT_FILL, cursor_color=panels.TEXT,
                                    disabled_foreground_color=panels.DIM, hint_text=t(WORDS_HINT),
                                    hint_text_color=panels.FAINT, padding=(kit.px(12), pad, kit.px(12), pad),
                                    write_tab=False))
        words.disabled = not open_now
        words.bind(text=lambda _w, value: self.on["words"](value))
        box.add_widget(kit.framed(words, color=panels.LINE if open_now else panels.FAINT))
        row = _row(kit.base * 2.4, kit.px(12))
        back = self.button(info["back"], self.on["back"], enabled=not info["busy"])
        back.size_hint_x = 0.4
        row.add_widget(back)
        row.add_widget(self.button(info["take"], self.on["deal"], color=GOLD, enabled=info["can_take"]))
        row.add_widget(ask)
        box.add_widget(row)

    def slide(self, ratio):
        """つまみが動いた。見込みと、持ちかけるボタンの額を書き換える（画面は描き直さない）。額の字を返す。"""
        found = self.on["slide"](ratio)
        self.slider["ratio"] = ratio
        self.slider["odds"].text = found["odds"]
        # 数字の色は、つまみの位置の帯の色
        self.slider["odds"].color = _blend(found["chance"])
        self.slider["ask"].text = self.slider["waiting"] or found["ask"]
        return found["amount"]

    def haggle_bar(self, info, amount_text):
        """持ちかける額のつまみ。左の端が元の額、右へ行くほど主人公に得で、色は見込みに合わせて緑から赤へ移る。
        帯の両端に「応じやすい」「断られやすい」を置く。

        `info["marks"]` は帯に立てる線 `[{"ratio", "text", "tone"}, …]`（今の額・前の持ちかけ）。
        """
        from kivy.graphics import Color, Rectangle
        from kivy.uix.label import Label
        kit = self.kit
        open_now = bool(info["can_ask"])
        bar = _classes()["slider"](size_hint_y=None, height=kit.base * 4.6)
        marks = sorted(info["marks"], key=lambda mark: mark["ratio"])
        state = {"ratio": info["ratio"]}
        tones = info["tones"]
        pieces, lines = [], []
        with bar.canvas:
            for tone in tones:
                # 使えないときは暗くする（透かすと、重なった継ぎ目が縞になる）
                Color(*_blend(tone, 1 if open_now else 0.4))
                pieces.append(Rectangle())
            for mark in marks:
                Color(*TONES.get(mark["tone"], panels.DIM))
                lines.append(Rectangle())
            Color(*(panels.TEXT if open_now else CLEAR))
            knob = Rectangle()

        def label(text, color, scale):
            widget = kit._font(Label(text=text, color=color, font_size=kit.base * scale, size_hint=(None, None)))
            widget.texture_update()
            widget.size = widget.texture_size
            bar.add_widget(widget)
            return widget
        names = [label(mark["text"], TONES.get(mark["tone"], panels.DIM), panels.TICK) for mark in marks]
        amount = label(amount_text if open_now else "", panels.TEXT, panels.NAME)
        easy = label(t(END_EASY), GREEN if open_now else panels.FAINT, panels.TICK)
        hard = label(t(END_HARD), RED if open_now else panels.FAINT, panels.TICK)
        pad, thick = max(easy.width, hard.width) + kit.px(16), kit.px(16)

        def place(*_args):
            width = max(1.0, bar.width - pad * 2)
            right = bar.x + bar.width          # `bar.right` は、大きさが変わった知らせの中ではまだ前の値
            y = bar.y + kit.base * 1.5
            for index, piece in enumerate(pieces):
                piece.pos = (bar.x + pad + width * index / len(pieces), y)
                piece.size = (width / len(pieces) + 1, thick)
            easy.pos = (bar.x, y + (thick - easy.height) / 2.0)
            hard.pos = (right - hard.width, y + (thick - hard.height) / 2.0)
            edge = bar.x
            for mark, line, name in zip(marks, lines, names):
                x = bar.x + pad + width * mark["ratio"]
                line.pos, line.size = (x - kit.px(1.5), y - kit.px(6)), (kit.px(3), thick + kit.px(12))
                # 近い印の字は右へずらす
                name.pos = (min(max(edge, x - name.width / 2.0), right - name.width), bar.y)
                edge = name.x + name.width + kit.px(12)
            x = bar.x + pad + width * state["ratio"]
            knob.pos, knob.size = (x - kit.px(8), y - kit.px(8)), (kit.px(16), thick + kit.px(16))
            amount.pos = (min(max(bar.x, x - amount.width / 2.0), right - amount.width), y + thick + kit.px(10))

        def move(x):
            state["ratio"] = max(0.0, min(1.0, (x - bar.x - pad) / max(1.0, bar.width - pad * 2)))
            amount.text = self.slide(state["ratio"])
            amount.texture_update()
            amount.size = amount.texture_size
            place()
        if open_now:
            bar.on_move = move
        bar.bind(pos=place, size=place)
        place()
        return bar
