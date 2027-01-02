# -*- coding: utf-8 -*-
"""装備と所持品の画面を描く。中身（辞書）は入口（`inventory_overhaul.py`）が組む。

    win = window.PackWindow(app, model, handlers, title=…, on_dismiss=fn, write=write)
    win.render(model)          # 描き直す

見た目はローダの `panels`（ゲームの画面と同じ黒地と白の枠）。品の絵はゲームの所持品と同じ1マス 64px
（4:3 と低いウィンドウでは小さくする。`measures`）。強調は金、良くなる値は緑、悪くなる値は赤。

- 上: 主人公の枠と仲間の枠。仲間の枠は左右を返し、2人の所持品が真ん中で隣り合う。中身の `panels` が1人なら主人公だけ。
  装備欄の MOD が無ければ、主人公はゲームの2枠、仲間は所持品だけになり、その分だけ画面の幅を縮める
- 仲間の切り替え: 名前のプルダウン（2人以上のとき）。下の右の行を押しても替わる
- 下の左: 選んだ品の詳細とボタン。ボタンの中身に `mates` があれば、押すと仲間の一覧が上に開く
- 下の右: 全員の行（長ければ送る）。装備なら入れ替わる品と値の変化、回復アイテムなら使った後の HP、ほかは今の HP

`handlers` は押したときの関数の辞書: `select(品の番号)`・`drop(品の番号, 置き場, マス)`・`hover(品の番号)`・`mate(人物)`・`give(人物)`・
`tidy(人物)`・`row(人物)`・`action(名前)`。
置き場の名前は `(人物, 部位)`。所持品のマス目は部位が None。

中身の文は入口で訳してある。ここで訳すのは、この画面が自分で書く見出しだけ（TECH.md §5.17）。
Kivy は関数の中でだけ読む。
"""
import os

from instantale_modloader import i18n, panels, ui

from . import rules

t = i18n.translator(__file__)

GOLD = panels.GOLD
GREEN = (0.45, 0.78, 0.47, 1)
RED = (0.86, 0.45, 0.40, 1)
SLOT_LINE = (0.55, 0.55, 0.55, 1)
FREE_LINE = (0.33, 0.33, 0.33, 1)
CLEAR = (0, 0, 0, 0)
#: 運んでいる間、置けない所の不透明度。
DIMMED = 0.35
SIZE_HINT = (0.94, 0.88)
#: 枠の中の余白、2つの枠の間、装備欄の部位の間、装備欄と所持品の間、立ち絵の幅（狭い画面での下限）。1920 幅の画面での px。
PAD, GAP, SPLIT, BETWEEN, FIGURE, FIGURE_MIN = 14, 20, 8, 20, 146, 104
#: 装備欄の無い仲間の、名前の行と所持品の幅の下限。
BARE_SIDE = 400
#: 仲間を選ぶプルダウンの幅と、高さの上限（画面の高さの割合）。
PICKER, PICKER_TALL = 420, 0.55
#: 渡す相手の一覧に、送らずに出す人数。
GIVE_ROWS = 8
#: 全員の行の右に空ける、スクロールの帯の分。
GUTTER = 14
#: 下の段の左の幅の割合。
DETAIL_SHARE = 0.4
#: 名前の行と、数字の行の高さ（字の大きさの倍数）。
NAME_ROW, HEAD_ROW = 1.9, 1.8
#: 全員の行を1段で書ける幅。これより狭ければ、名前と品を2段にする。
WIDE_ROW = 760
#: 絵の無い品のマスに書く名前の字の大きさ。
TAG = 0.5
ARROW = " → "

HEAD_BAG = i18n.mark("空き {count}")
HEAD_ATTACK = i18n.mark("攻撃力")
HEAD_DEFENSE = i18n.mark("防御力")
TIDY = i18n.mark("整頓")
EMPTY = i18n.mark("空き")
STAT_LABELS = {"attack": HEAD_ATTACK, "defense": HEAD_DEFENSE}

_CLASSES = {}
#: 立ち絵の中の人物の範囲 {(パス, 更新時刻): 割合} と、読み直した絵の更新時刻 {パス: 更新時刻}。
_FIGURES = {}
_STAMPS = {}


def _classes():
    """Kivy の部品の派生（読むのは1回）。"""
    if not _CLASSES:
        from kivy.core.window import Window
        from kivy.uix.dropdown import DropDown
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.stencilview import StencilView

        class PackFigure(StencilView, FloatLayout):
            pass

        class PackDrop(DropDown):
            """`above` を真にすると、下に収まる人数でもボタンの上に、右端を `edge`（ウィンドウの座標）に揃えて開く。"""
            above, edge = False, None

            def _reposition(self, *args):
                super(PackDrop, self)._reposition(*args)
                button = self.attach_to
                if not self.above or button is None or button.parent is None:
                    return
                top = button.to_window(button.x, button.top)[1]
                self.height = min(self.container.minimum_height, self.max_height, Window.height - top)
                self.y = top
                self.x = max(0, min(self.edge, Window.width) - self.width)

        _CLASSES["figure"] = PackFigure
        _CLASSES["drop"] = PackDrop
    return _CLASSES


class Mover(panels.DragDrop):
    """運んでいる間、置けない置き場を暗くする。"""

    def light(self):
        super(Mover, self).light()
        accepts = tuple((self.state["info"] or {}).get("accepts") or ()) if self.moving else None
        for name, (widget, _color, _lit) in self.zones.items():
            widget.opacity = 1 if accepts is None or name in accepts else DIMMED


def _row(height, spacing=0):
    from kivy.uix.boxlayout import BoxLayout
    return BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=spacing)


def _picture(path, **options):
    """ゲームの絵の部品。同じファイル名へ描き直された絵は、Kivy のキャッシュに残る古い絵を捨てて読み直す。"""
    from kivy.uix.image import Image
    image = Image(source=path, size_hint=(None, None), **options)
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return image
    if _STAMPS.get(path) != stamp:
        ui.reload_image(image)
        _STAMPS[path] = stamp
    return image


def _bounds(path):
    """立ち絵の中で人物が見えている範囲 `(左, 上, 右, 下)`（絵の大きさに対する割合）。読めなければ絵の全体。"""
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


def _shrink(label, size, smallest):
    """1行の字が幅に入らなければ、`smallest` まで字を縮める（それでも入らなければ末尾を切る）。"""
    need = panels.measure_text(label.text, use_markup=label.markup, font_size=size, font_name=label.font_name)[0]
    label.font_size = max(smallest, size * label.width / float(need)) if need > label.width > 0 else size


def measures(kit, dolls):
    """ウィンドウの大きさから決まる寸法。`dolls` は枠ごとの装備欄の幅 `(マス, 間の数)`（`rules.doll_width`）。

    装備欄と所持品で横に 10 マス、縦に 6 マス要る。立ち絵を置くとマスが1割を超えて小さくなる画面では、立ち絵を省く。
    2人とも全部の部位があれば画面の幅いっぱいを半分ずつ、そうでなければ中身に合わせた幅にする。
    """
    pair = len(dolls) > 1
    width, height = ui.window_size()
    px = kit.px
    cap = panels.cell_px()
    chrome = px(20) * 2
    body = (width * SIZE_HINT[0] - chrome, height * SIZE_HINT[1] - chrome - kit.base * panels.TITLE * 1.5 - px(10))
    fixed = [px(PAD) * 2 + px(SPLIT) * splits + (px(BETWEEN) if cells else 0) for cells, splits in dolls]
    across = [cells + rules.COLS for cells, _splits in dolls]
    heads = kit.base * (NAME_ROW + HEAD_ROW) + px(4) * 2
    tall = (body[1] * (0.64 if pair else 0.6) - heads - px(PAD) * 2 - px(SPLIT)) / 6.0
    most = min(cap, tall)
    room = body[0] - px(GAP) * (len(dolls) - 1)
    bare, cell = (int(max(16, min(most, (room - sum(fixed) - taken * len(dolls)) / float(sum(across)))))
                  for taken in (0, px(FIGURE_MIN) + px(10)))
    figure = cell >= bare * 0.9
    if not figure:
        cell = bare
    if pair and all(doll == rules.DOLL_WIDTH for doll in dolls):
        panels_wide = [room / 2.0] * 2
    else:
        beside = px(FIGURE) + px(10) if figure else 0
        panels_wide = [max(cell * cells + taken, 0 if doll[0] else px(BARE_SIDE) + px(PAD) * 2) + beside
                       for cells, taken, doll in zip(across, fixed, dolls)]
        panels_wide = [wide * min(1.0, room / sum(panels_wide)) for wide in panels_wide]
    total = sum(panels_wide) + px(GAP) * (len(dolls) - 1)
    top = heads + px(PAD) * 2 + cell * 6 + px(SPLIT)
    return {"cell": cell, "figure": figure, "panels": panels_wide, "total": total, "top": top,
            "low": body[1] - top - px(GAP),
            "hint": (min(SIZE_HINT[0], (total + chrome) / width) if width else SIZE_HINT[0], SIZE_HINT[1])}


class PackWindow(object):
    """装備と所持品の画面を1枚持つ。`render` で中身を描き直す。"""

    def __init__(self, app, model, handlers, *, title, on_dismiss, write=None):
        self.on = handlers
        self.write = write
        self.body = self.kit = self.mover = self.size = None
        #: 開いているプルダウンと、全員の行のスクロール。
        self.picker = self.roll = None
        self.pair = len(model["panels"]) > 1
        self.hover = panels.HoverBox(lambda ref: self.on["hover"](ref) if self.picker is None else None,
                                     on_error=self.hover_failed)
        kit = panels.Kit(app)
        self.size = measures(kit, [self.doll_of(person) for person in model["panels"]])

        def closed(*_args):
            self.drop_picker()
            self.hover.close()
            if self.mover is not None:
                self.mover.close()
            on_dismiss()
        self.view = panels.open_window(app, title, self.build_root, subtitle=model.get("gold") or " ",
                                       on_dismiss=closed, size_hint=self.size["hint"], subtitle_inline=True)
        self.hover.watch()
        self.render(model)

    def hover_failed(self, exc):
        if self.write is not None:
            self.write("WARN hover: {}".format(exc))

    def build_root(self, kit):
        from kivy.uix.boxlayout import BoxLayout
        self.kit = kit
        self.mover = Mover(kit, ghost=self.ghost, on_press=self.pressed, on_drop_at=self.dropped, lit=GOLD)
        self.hover.mover = self.mover
        self.body = BoxLayout(orientation="vertical", spacing=kit.px(GAP))
        return self.body

    @staticmethod
    def doll_of(person):
        return rules.doll_width([slot["name"] for slot in person["slots"]])

    @property
    def held(self):
        """品を押している間と、プルダウンを開いている間は真（描き直しを待たせる）。"""
        return self.picker is not None or self.mover is not None and self.mover.state is not None

    def ghost(self, info):
        return panels.item_box(info.get("image"), info.get("rarity"), self.item_px(info))

    def item_px(self, info):
        return info["w"] * self.size["cell"], info["h"] * self.size["cell"]

    def pressed(self, info, _source):
        self.hover.hide()
        self.on["select"](info["ref"])

    def dropped(self, info, source, zone, cell):
        self.on["drop"](info["ref"], zone, cell)

    def render(self, model):
        if self.body is None:
            return
        if (len(model["panels"]) > 1) != self.pair:
            # 開いている間に仲間が居なくなったか加わった。片側だけが残らないよう、枠の数に合わせた大きさにする
            self.pair = not self.pair
            self.size = measures(self.kit, [self.doll_of(person) for person in model["panels"]])
            self.view.size_hint = self.size["hint"]
        self.drop_picker()
        self.hover.clear()
        self.mover.clear()
        # 一覧を送った位置は、行が変わらなければ保つ
        order = [info["id"] for info in model["rows"]]
        kept = self.roll[1].scroll_y if self.roll is not None and self.roll[0] == order else 1
        # 所持品から運んで枠の外で離したときは何もしない（装備欄から運んだときは外す）
        self.mover.home = tuple((one["id"], None) for one in model["panels"])
        self.body.clear_widgets()
        kit, size = self.kit, self.size
        top = _row(size["top"], kit.px(GAP))
        for index, person in enumerate(model["panels"]):
            top.add_widget(self.person(person, size["panels"][index], mirror=index > 0))
        self.body.add_widget(top)
        if self.pair:
            low = _row(0, kit.px(GAP))
            low.size_hint_y = 1
            detail = self.detail(model.get("detail"), size["low"])
            detail.size_hint_x = DETAIL_SHARE
            rows = self.rows(model["rows"], order, kept)
            rows.size_hint_x = 1 - DETAIL_SHARE
            low.add_widget(detail)
            low.add_widget(rows)
            self.body.add_widget(low)
            return
        rows = self.rows(model["rows"], order, kept)
        rows.size_hint_y, rows.height = None, self.row_height() * len(model["rows"]) + kit.px(PAD) * 2
        self.body.add_widget(self.detail(model.get("detail"), size["low"] - rows.height - kit.px(GAP)))
        self.body.add_widget(rows)
        # 品を選ぶ前も、装備欄と所持品の位置は変えない（下の段の高さは固定）

    # ------------------------------------------------------------ 部品
    def button(self, text, on_press, color=panels.LINE, enabled=True, scale=panels.BODY, width=None):
        """枠つきのボタン。`width` を省くと親の幅に合わせる。"""
        kit = self.kit
        box = panels.press_box(orientation="horizontal", padding=(kit.px(6), 0))
        kit.framed(box, color=color if enabled else panels.FAINT, fill=(0.16, 0.16, 0.18, 1) if enabled else None)
        label = kit.line(text, scale, panels.TEXT if enabled else panels.DIM, halign="center")
        label.size_hint_y = 1
        box.add_widget(label)
        if width is not None:
            box.size_hint_x, box.width = None, width
            label.bind(width=lambda w, _v: _shrink(w, kit.base * scale, kit.base * 0.55))
        if enabled:
            box.bind(on_release=lambda *_a: on_press())
        return box

    def button_width(self, text, scale=panels.BODY):
        return self.kit.text_width(text, scale) + self.kit.px(36)

    def change(self, label, now, after, scale=panels.NAME):
        """「攻撃力 875 → 834」の字（markup）。後の値が無いか同じなら今の値だけ。"""
        size = int(self.kit.base * scale)
        pieces = "{} [size={}]{}[/size]".format(panels.markup([(label, panels.DIM)]), size,
                                                panels.markup([(str(now), None)]))
        if after is not None and after != now:
            pieces += "[size={}]{}[/size]".format(size, panels.markup([
                (ARROW, panels.DIM), (str(after), GREEN if after > now else RED)]))
        return pieces

    def item(self, info, source, size):
        """押せて運べる品。"""
        widget = self.mover.item(info, source, size=size)
        ui.paint_rarity(widget, info.get("rarity"), GOLD if info.get("selected") else None)
        image = panels.image(info.get("image"), widget.size)
        if image is None:
            image = self.name_tag(info["name"], widget.size)
        image.pos = widget.pos
        widget.bind(pos=lambda w, v: setattr(image, "pos", v))
        widget.add_widget(image)
        self.hover.add(widget, info["ref"])
        return widget

    def name_tag(self, name, size):
        """絵の無い品（絵を足す MOD を外した後など）のマスに書く名前。入らない行は切る。"""
        label = self.kit.line(name, TAG, panels.TEXT, halign="center")
        label.shorten = False
        label.padding = self.kit.px(3)
        label.size_hint = (None, None)
        label.size = size
        return label

    def zone_mark(self, name, widget, cells=None):
        """置き場の登録と、置けるときに光らせる枠。"""
        from kivy.graphics import Color, Line
        from kivy.uix.widget import Widget
        frame = Widget(size_hint=(None, None), size=widget.size, pos=(0, 0))
        with frame.canvas:
            color = Color(*CLEAR)
            Line(rectangle=(1, 1, widget.width - 2, widget.height - 2), width=self.kit.px(1.2))
        widget.add_widget(frame)
        self.mover.zone(name, widget, color, cells=cells)

    # ------------------------------------------------------------ 人物の枠
    def person(self, person, width, mirror):
        """立ち絵・装備欄・所持品。`mirror` で左右を返す。装備欄の無い人は、立ち絵と所持品だけ。"""
        from kivy.uix.boxlayout import BoxLayout
        kit, size = self.kit, self.size
        cell, split = size["cell"], kit.px(SPLIT)
        box = kit.framed(BoxLayout(orientation="horizontal", padding=kit.px(PAD),
                                   spacing=kit.px(10) if size["figure"] else 0, size_hint_x=None, width=width))
        cells, splits = self.doll_of(person)
        doll_width = cell * cells + split * splits
        # 列を足した所持品は、ゲームと同じ4列の幅に入るまでマスを縮める
        bag_cell = int(cell * rules.COLS / float(person["bag"]["cols"]))
        wide = doll_width + kit.px(BETWEEN) + cell * rules.COLS
        if not cells:
            wide = max(cell * rules.COLS, min(kit.px(BARE_SIDE), width - kit.px(PAD) * 2))
        side = BoxLayout(orientation="vertical", spacing=kit.px(4), size_hint_x=None, width=wide)
        side.add_widget(self.names(person, wide))
        heads = _row(kit.base * HEAD_ROW, kit.px(BETWEEN))
        bag_head = self.bag_head(person)
        bag_head.size_hint_x, bag_head.width = None, cell * rules.COLS
        grids = _row(cell * 6 + split, kit.px(BETWEEN))
        bag = self.bag(person, bag_cell)
        pairs = ((heads, (bag_head,)), (grids, (bag,)))
        if cells:
            power = self.power(person)
            power.size_hint_x, power.width = None, doll_width
            pairs = ((heads, (power, bag_head)), (grids, (self.doll(person, cell, split, doll_width), bag)))
        for row, pair in pairs:
            for widget in (reversed(pair) if mirror else pair):
                widget.pos_hint = {"top": 1}
                row.add_widget(widget)
            side.add_widget(row)
        parts = [side]
        if size["figure"]:
            parts.insert(1 if mirror else 0, self.figure(person.get("portrait")))
        else:
            from kivy.uix.widget import Widget
            parts = [Widget(), side, Widget()]
        for widget in parts:
            box.add_widget(widget)
        return box

    def figure(self, path):
        """立ち絵。人物の頭から足までを枠の高さに合わせ、幅は体の真ん中から切る。"""
        box = _classes()["figure"]()
        if not panels.has_image(path):
            return box
        face = _picture(path, fit_mode="contain")
        left, top, right, bottom = _bounds(path)

        def stand(*_args):
            tall = box.height / max(0.2, bottom - top)
            wide = tall * (face.texture.width / float(face.texture.height) if face.texture else 0.5)
            face.size = (wide, tall)
            face.pos = (box.x + box.width / 2.0 - wide * (left + right) / 2.0, box.y - tall * (1 - bottom))
        box.bind(pos=stand, size=stand)
        box.add_widget(face)
        return box

    def names(self, person, width):
        """名前（仲間が2人以上なら、切り替えのプルダウン）と、レベル・HP。"""
        from kivy.uix.widget import Widget
        kit = self.kit
        row = _row(kit.base * NAME_ROW, kit.px(18))
        mates = person.get("mates") or ()
        status = kit.line(person["status"], panels.META, panels.DIM, height=row.height, halign="right", fit=True)
        room = width - status.width - kit.px(36)
        if len(mates) > 1:
            row.add_widget(self.picker_button(mates, room, row.height))
        else:
            label = kit.line(person["name"], panels.NAME, height=row.height)
            label.size_hint_x, label.width = None, min(room, kit.text_width(person["name"], panels.NAME) + kit.px(4))
            _shrink(label, kit.base * panels.NAME, kit.base * panels.TICK)
            row.add_widget(label)
        row.add_widget(Widget())
        row.add_widget(status)
        return row

    def picker_button(self, mates, room, height):
        """今の仲間の名前と下向きの三角。押すと、全員を並べたプルダウンが開く。"""
        kit = self.kit
        name = next((mate["name"] for mate in mates if mate["on"]), "")
        mark, pad = kit.px(14), kit.px(10)
        longest = max(kit.text_width(mate["name"], panels.NAME) for mate in mates)
        # 字の幅ちょうどだと、端数で末尾が「…」になる
        width = min(room, max(longest + mark + pad * 3 + kit.px(6), kit.px(PICKER) * 0.55))
        box = panels.press_box(orientation="horizontal", size_hint=(None, None), size=(width, height),
                               pos_hint={"center_y": 0.5}, padding=(pad, 0), spacing=pad)
        kit.framed(box, fill=(0.16, 0.16, 0.18, 1))
        # 枠と字は行の高さいっぱいに取る。低くすると、小さい画面で字の下が枠の線に重なる
        label = kit.line(name, panels.NAME, height=height)
        label.pos_hint = {"center_y": 0.5}
        label.bind(width=lambda w, _v: _shrink(w, kit.base * panels.NAME, kit.base * panels.TICK))
        box.add_widget(label)
        box.add_widget(self.arrow(mark))
        box.bind(on_release=lambda w: self.open_picker(w, mates))
        return box

    @staticmethod
    def arrow(mark):
        """プルダウンの印（下向きの三角）。"""
        from kivy.graphics import Color, Triangle
        from kivy.uix.widget import Widget
        arrow = Widget(size_hint_x=None, width=mark)
        with arrow.canvas:
            Color(*panels.TEXT)
            shape = Triangle()

        def place(*_args):
            x, y = arrow.x, arrow.y + arrow.height / 2.0      # 置いている途中の `center_y` は古い値を返す
            shape.points = (x, y + mark * 0.3, x + mark, y + mark * 0.3, x + mark / 2.0, y - mark * 0.4)
        arrow.bind(pos=place, size=place)
        return arrow

    def give_button(self, action, width):
        """「仲間に渡す」と三角。押すと、渡す相手の一覧が上に開く。"""
        mark = self.kit.px(14)
        box = self.button(action["text"], lambda: self.open_picker(box, action["mates"], "give"),
                          enabled=action["enabled"], width=width + mark)
        box.padding = (box.padding[0], 0, self.kit.px(12), 0)
        box.add_widget(self.arrow(mark))
        return box

    def open_picker(self, anchor, mates, handler="mate"):
        """仲間の一覧を開く。長ければ送る。選ぶと `handlers[handler]` を呼ぶ。

        切り替えの一覧（顔・名前・HP）はボタンの下、渡す相手の一覧（顔・名前・空きマス）は余白の広い上に開く。
        """
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        self.drop_picker()
        self.hover.hide()
        tall = kit.base * 2.3
        most = ui.window_size()[1] * PICKER_TALL if handler == "mate" else tall * GIVE_ROWS
        drop = _classes()["drop"](auto_width=False, width=kit.px(PICKER), bar_width=kit.px(6), max_height=most)
        if handler == "give":
            row = anchor.parent
            drop.above, drop.edge = True, row.to_window(row.right, row.y)[0]
        panels.fill(drop, panels.BG)
        kit.framed(drop)
        for mate in mates:
            row = panels.press_box(orientation="horizontal", size_hint_y=None, height=tall,
                                   padding=(kit.px(8), kit.px(3), kit.px(8 + GUTTER), kit.px(3)), spacing=kit.px(12))
            if mate["on"]:
                panels.fill(row, (0.2, 0.18, 0.1, 1))
            row.add_widget(self.face(mate.get("face"), tall - kit.px(6), BoxLayout))
            full = mate.get("free") == 0
            name = kit.line(mate["name"], panels.BODY, GOLD if mate["on"] else panels.FAINT if full else panels.TEXT)
            name.size_hint_y = 1
            row.add_widget(name)
            text = t(HEAD_BAG, count=mate["free"]) if "free" in mate else \
                "HP {}/{}".format(*mate["hp"]) if mate.get("hp") else ""
            side = kit.line(text, panels.META, RED if full else panels.DIM, fit=True)
            side.size_hint_y = 1
            row.add_widget(side)
            if not full:
                row.bind(on_release=lambda _w, one=mate["id"]: self.pick(one, handler))
            drop.add_widget(row)
        drop.bind(on_dismiss=lambda *_a: setattr(self, "picker", None))
        self.picker = drop
        drop.open(anchor)

    def pick(self, pid, handler="mate"):
        self.drop_picker()
        self.on[handler](pid)

    def drop_picker(self):
        drop, self.picker = self.picker, None
        if drop is not None:
            drop.dismiss()

    def face(self, path, side, layout):
        """顔の枠。"""
        box = layout(size_hint=(None, None), size=(side, side), pos_hint={"center_y": 0.5})
        if panels.has_image(path):
            box.add_widget(_picture(path, fit_mode="cover"))
            box.children[0].size_hint = (1, 1)
        return self.kit.framed(box, color=panels.FAINT)

    def power(self, person):
        """攻撃力と防御力。選んだ品を着けると変わる分は、後の値も並べる。"""
        kit = self.kit
        text = "   ".join(self.change(t(STAT_LABELS[name]), *person["power"][name]) for name in ("attack", "defense"))
        return self.numbers(text, kit.base * HEAD_ROW)

    def numbers(self, text, height):
        """大きい数字を混ぜた1行（markup）。幅に入らなければ、切らずに字を縮める。"""
        kit = self.kit
        small, large = kit.base * panels.META, int(kit.base * panels.NAME)
        label = kit.line(text, panels.META, panels.TEXT, height=height, use_markup=True)

        def fit(w, _value):
            # 大きさを文の中に書いた字は `font_size` では縮まないので、入らないときは数字も小さくする。
            # 幅は何度か変わるので、毎回もとの大きさから決め直す。字の幅は大きさに比例しきらず、入るまで詰める
            if w.width <= 0:
                return
            ratio = 1.0
            while True:
                fitted = text.replace("[size={}]".format(large), "[size={}]".format(int(large * ratio)))
                need = panels.measure_text(fitted, use_markup=True, font_size=small * ratio, font_name=w.font_name)[0]
                if need <= w.width or ratio <= 0.5:
                    break
                ratio = max(0.5, min(ratio - 0.02, ratio * w.width / float(need)))
            w.text, w.font_size = fitted, small * ratio
        label.bind(width=fit)
        return label

    def bag_head(self, person):
        from kivy.uix.widget import Widget
        kit = self.kit
        row = _row(kit.base * HEAD_ROW, kit.px(8))
        row.add_widget(kit.line(i18n.game("所持品"), panels.META, panels.TEXT, height=row.height, fit=True))
        row.add_widget(kit.line(t(HEAD_BAG, count=person["bag"]["free"]), panels.TICK, panels.DIM,
                                height=row.height, fit=True))
        row.add_widget(Widget())
        text = t(TIDY)
        button = self.button(text, lambda: self.on["tidy"](person["id"]), enabled=person["open"], scale=panels.TICK,
                             width=kit.text_width(text, panels.TICK) + kit.px(24))
        button.size_hint_y, button.height, button.pos_hint = None, kit.base * 1.5, {"center_y": 0.5}
        row.add_widget(button)
        return row

    def doll(self, person, cell, split, width):
        """装備欄。1つの部位を1つの枠で描き、空の部位にだけ部位の名前を出す。"""
        from kivy.uix.relativelayout import RelativeLayout
        kit = self.kit
        height = cell * rules.DOLL_HEIGHT[0] + split * rules.DOLL_HEIGHT[1]
        box = RelativeLayout(size_hint=(None, None), size=(width, height))
        for slot in person["slots"]:
            x, gaps_x, y, gaps_y, w, h = rules.DOLL[slot["name"]]
            frame = RelativeLayout(size_hint=(None, None), size=(w * cell, h * cell),
                                   pos=(x * cell + gaps_x * split, height - (y + h) * cell - gaps_y * split))
            self.cell_under(frame, FREE_LINE if slot["name"].startswith("free") else SLOT_LINE)
            name = (person["id"], slot["name"])
            info = slot["item"]
            if info is None:
                label = kit.line(slot["label"], panels.META, panels.DIM, halign="center")
                label.size_hint = (1, 1)
                frame.add_widget(label)
                label.bind(width=lambda one, _v: _shrink(one, kit.base * panels.META, kit.base * 0.5))
            else:
                size = self.item_px(info)
                ratio = min(1.0, frame.width / float(size[0]), frame.height / float(size[1]))
                size = (size[0] * ratio, size[1] * ratio)
                widget = self.item(info, name, size)
                widget.pos = ((frame.width - size[0]) / 2.0, (frame.height - size[1]) / 2.0)
                frame.add_widget(widget)
            self.zone_mark(name, frame)
            box.add_widget(frame)
        return box

    def cell_under(self, widget, line):
        """部位の枠の塗り。`RelativeLayout` の中は左下が原点。"""
        from kivy.graphics import Color, Rectangle
        edge = max(1, int(round(self.kit.px(2))))
        w, h = widget.size
        with widget.canvas.before:
            Color(*line)
            Rectangle(pos=(0, 0), size=(w, h))
            Color(*panels.CELL_FILL)
            Rectangle(pos=(edge, edge), size=(w - edge * 2, h - edge * 2))

    def bag(self, person, cell):
        """所持品のマス目（位置は下から数える）。"""
        bag = person["bag"]
        layout = panels.cell_grid(bag["cols"], rules.ROWS, cell, rules.COLS)
        name = (person["id"], None)
        for info in bag["items"]:
            size = info["w"] * cell, info["h"] * cell
            if info.get("worn"):
                # ゲームの2枠では、装備中の品もマスを占める。運ぶのは装備欄の側から
                widget = panels.item_box(info.get("image"), info.get("rarity"), size)
                widget.opacity = DIMMED
            else:
                widget = self.item(info, name, size)
            widget.pos = (info["x"] * cell, info["y"] * cell)
            layout.add_widget(widget)
        self.zone_mark(name, layout, cells=(bag["cols"], rules.ROWS, cell))
        return layout

    # ------------------------------------------------------------ 選んだ品
    def detail(self, info, low):
        """選んだ品の絵・名前・種類と値段・能力・説明と、ボタン。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit, cell = self.kit, self.size["cell"]
        box = kit.framed(BoxLayout(orientation="horizontal", padding=kit.px(PAD), spacing=kit.px(18)))
        if info is None:
            return box
        tall = min(cell, max(8.0, low - kit.px(PAD) * 2) / info["h"])
        picture = panels.item_box(info.get("image"), info.get("rarity"), (info["w"] * tall, info["h"] * tall))
        picture.pos_hint = {"top": 1}
        box.add_widget(picture)
        side = BoxLayout(orientation="vertical", spacing=kit.px(4))
        name = kit.line(info["name"], panels.NAME, ui.rarity_text_color(info.get("rarity")))
        name.bind(width=lambda w, _v: _shrink(w, kit.base * panels.NAME, kit.base * panels.META))
        acts = _row(kit.base * 2.1, kit.px(10))
        if info.get("ask"):
            acts.add_widget(kit.line(info["ask"], panels.BODY, panels.TEXT, height=acts.height, fit=True))
        for action in info["actions"]:
            if action.get("mates"):
                acts.add_widget(self.give_button(action, self.button_width(action["text"])))
                continue
            acts.add_widget(self.button(action["text"], lambda one=action["name"]: self.on["action"](one),
                                        color=RED if action.get("danger") else panels.LINE, enabled=action["enabled"],
                                        width=self.button_width(action["text"])))
        if self.pair:
            side.add_widget(name)
            acts.add_widget(Widget())
        else:
            # 主人公だけの画面は下の段が低いので、ボタンを名前の行の右端に置く
            name.size_hint_y = 1
            acts.add_widget(name, index=len(acts.children))
            side.add_widget(acts)
        side.add_widget(kit.line(info["kind"], panels.META, panels.DIM))
        if info["stats"]:
            stats = kit.label("    ".join(panels.markup([(key + " ", panels.DIM), (value, None)])
                                          for key, value in info["stats"]), panels.BODY, use_markup=True)
            side.add_widget(stats)
        side.add_widget(kit.scroller(panels.kinsoku(kit.label(info["description"], panels.META, (0.78, 0.78, 0.78, 1)))))
        if info.get("note"):
            side.add_widget(kit.line(info["note"], panels.META, RED))
        if self.pair:
            side.add_widget(acts)
        box.add_widget(side)
        return box

    # ------------------------------------------------------------ 全員の行
    def row_height(self):
        return max(self.kit.px(58), self.kit.base * 2.7)

    def rows(self, rows, order, kept):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(PAD)))
        stack = kit.stack(spacing=0)
        stack.padding = (0, 0, kit.px(GUTTER), 0)
        room = self.size["total"] * (1 - DETAIL_SHARE if self.pair else 1)
        wide = room >= kit.px(WIDE_ROW)
        # 列の幅を全員で揃える。名前の列は、長い名前が1人居ても2割5分まで
        names = min(room * 0.25, max([kit.text_width(info["name"], panels.BODY) for info in rows] or [0]) + kit.px(4))
        values = [self.values(info, wide) for info in rows]
        most = max([kit.text_width(text, panels.META, use_markup=True) for text in values if text] or [0]) + kit.px(4)
        gaps = max([kit.text_width(self.gap(info)[0], panels.BODY) for info in rows] or [0]) + kit.px(4)
        gaps = max(kit.base * 3, gaps)
        acts = any(info.get("button") for info in rows)
        for info, text in zip(rows, values):
            stack.add_widget(self.row(info, text, wide, names, most, gaps, acts))
        view = kit.scroller(stack)
        view.scroll_y = kept
        self.roll = (order, view)
        box.add_widget(view)
        return box

    def values(self, info, wide):
        """行の右の攻撃力・防御力（markup）。狭い行では差だけを出す。"""
        if not info.get("power") or not wide:
            return ""
        stat, now, after = info["power"]
        return self.change(t(STAT_LABELS[stat]), now, after)

    @staticmethod
    def gap(info):
        """装備か回復アイテムで変わる量の字と色。比べるものが無い行と、見込みの分からない品は空文字。"""
        if info.get("power"):
            gap = info["power"][2] - info["power"][1]
        elif info.get("vital") and info.get("button") and info["vital"]["known"]:
            gap = info["vital"]["after"] - info["vital"]["now"]
        else:
            return "", panels.DIM
        return "{:+d}".format(gap) if gap else "±0", GREEN if gap > 0 else RED if gap < 0 else panels.DIM

    def row(self, info, text, wide, names, most, gaps, acts):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit, height = self.kit, self.row_height()
        if "shown" in info:
            # 仲間の行は、押すと右の枠がその人に替わる
            row = panels.press_box(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(14))
            row.bind(on_release=lambda _w: self.on["mate"](info["id"]))
            if info["shown"]:
                panels.fill(row, (0.2, 0.18, 0.1, 1))
        else:
            row = _row(height, kit.px(14))
        row.add_widget(self.face(info.get("face"), height - kit.px(8), BoxLayout))
        name = kit.line(info["name"], panels.BODY, panels.TEXT, height=height if wide else height * 0.48)
        name.bind(width=lambda w, _v: _shrink(w, kit.base * panels.BODY, kit.base * 0.6))
        middle = self.vital(info["vital"]) if info.get("vital") else self.swap(info)
        if wide:
            name.size_hint_x, name.width = None, names
            _shrink(name, kit.base * panels.BODY, kit.base * 0.6)
            row.add_widget(name)
            row.add_widget(middle)
        else:
            both = BoxLayout(orientation="vertical")
            middle.size_hint_y, middle.height = None, height * 0.48
            both.add_widget(name)
            both.add_widget(middle)
            row.add_widget(both)
        if text:
            value = kit.line(text, panels.META, panels.TEXT, height=height, use_markup=True, halign="right")
            value.size_hint_x, value.width = None, most
            row.add_widget(value)
        gap, color = self.gap(info)
        if gap:
            diff = kit.line(gap, panels.BODY, color, height=height, halign="right")
            diff.size_hint_x, diff.width = None, gaps
            row.add_widget(diff)
        if info.get("button"):
            button = self.button(info["button"]["text"], lambda: self.on["row"](info["id"]),
                                 enabled=info["button"]["enabled"], width=kit.base * 6)
            button.size_hint_y, button.height, button.pos_hint = None, kit.base * 2.0, {"center_y": 0.5}
            row.add_widget(button)
        elif acts:                                      # ボタンの無い行も、数字の位置を揃える
            row.add_widget(Widget(size_hint_x=None, width=kit.base * 6))
        return row

    def swap(self, info):
        """入れ替わる部位と、いま着けている品。"""
        kit = self.kit
        pieces = [(info.get("part") or "", panels.DIM)]
        if info.get("part"):
            held = info.get("held")
            pieces.append(("  " + (held["name"] if held else t(EMPTY)),
                           ui.rarity_text_color(held["rarity"]) if held else panels.FAINT))
        label = kit.line(panels.markup(pieces), panels.META, panels.DIM, use_markup=True)
        label.size_hint_y = 1
        return label

    def vital(self, info):
        """今の HP（回復アイテムを選んでいれば使った後の値も）。割合の棒は出さない。最大値の違いが読めなくなる。"""
        kit = self.kit
        text = self.change(info["label"], info["now"], None)
        text += panels.markup([("/{}".format(info["top"]), panels.DIM)])
        if info["after"] != info["now"]:
            text += "[size={}]{}[/size]".format(int(kit.base * panels.NAME), panels.markup([
                (ARROW, panels.DIM), (str(info["after"]), GREEN if info["after"] > info["now"] else RED)]))
        label = self.numbers(text, None)
        label.size_hint_y = 1
        return label
