# -*- coding: utf-8 -*-
"""地図のウィンドウを描く（Kivy）。内容は `atlas.build` が組んだものだけを使い、ゲームのデータは読まない。

左が地図、右が選んだ街の詳細。道・名前・現在地はこの画面で絵の上に重ねる。
自分で用意した絵では「位置を直す」を押している間、街をドラッグして動かせる。動かすたびに `on_save(data)` を呼ぶ。
自動で作った絵では、街の位置は絵と一緒に決まっているので動かさず、代わりに「デザイン」と「作り直す」を出す。
"""
import os

from instantale_modloader import i18n, panels

from . import atlas, layout

t = i18n.translator(__file__)

# 文（原文に印を付け、画面に出す所で `t()` で引く。TECH.md §5.17）
TITLE = i18n.mark("{world}の地図")
HERE = i18n.mark("現在地　{place}")
HINT = i18n.mark("街を押すと詳細を表示")
HINT_EDIT = i18n.mark("街をドラッグして位置を合わせる。離すと保存")
HINT_UNPLACED = i18n.mark("位置を決めていない街が {count} ある。「位置を直す」で地図に置く")
HINT_MISSING = i18n.mark("地図に無い街が {count} ある。「作り直す」で描き直す")
EDIT, DONE = i18n.mark("位置を直す"), i18n.mark("終わる")
DESIGN, DESIGN_NOTE = i18n.mark("デザイン"), i18n.mark("街の並びはそのままで、描き方だけを替える")
REMAKE, FOLDER = i18n.mark("作り直す"), i18n.mark("画像フォルダを開く")
#: 作り直し方 `(名前, 説明, 街の並びを残すか)`。
REMAKES = ((i18n.mark("街の並びを残す"), i18n.mark("街の絵と位置はそのままで、周りの地形と道を描き直す"), True),
           (i18n.mark("すべて作り直す"), i18n.mark("街の絵を AI が選び直し、街の並びも変わる"), False))
ATTITUDE = i18n.mark("主人公への態度　")
BUSY = i18n.mark("地図を作成中…")
DRAWING = i18n.mark("「{design}」で描画中…")
FAILED = i18n.mark("地図を作れなかった。「作り直す」でもう一度試せる")
UNREADABLE = i18n.mark("{name} を読めなかった。\n\n「画像フォルダを開く」で絵を差し替えるか消して、地図を開き直す")
BROKEN = i18n.mark("map.json を読めなかった。書き間違いを直して、地図を開き直す")

#: 道の点線と、その縁。明るい絵の上と、暗い絵の上。
ROADS = {False: ((0.24, 0.14, 0.08, 0.95), (0.96, 0.9, 0.76, 0.55)), True: ((0.96, 0.88, 0.7, 0.95), (0.08, 0.06, 0.05, 0.75))}
LINE_ALPHA = (0.95, 0.75)       # 絵のデータに道の色（`line`）があるときの、線と縁の濃さ
ROUTE_EDGE = (0.24, 0.14, 0.08, 0.95)
ROUTE = (0.98, 0.82, 0.32, 1)
TAG_FILL = (0.06, 0.055, 0.07, 0.9)
PIN = (0.84, 0.22, 0.17, 1)
#: 名前の字の大きさ（本文に対する割合）。
TAG_SCALE = 0.82

_CLASSES = {}


def _board_class():
    """地図の部品のクラス。Kivy はゲームの中でだけ import するので、最初に使うときに作る。"""
    found = _CLASSES.get("board")
    if found is not None:
        return found
    from kivy.uix.floatlayout import FloatLayout

    class Board(FloatLayout):
        """地図。`picked(id)` は街を押したとき、`dropped(id, x, y)` は動かし終えたときに呼ばれる。"""

        def __init__(self, kit, model, texture, picked, dropped, **options):
            super().__init__(**options)
            self.kit, self.model, self.picked, self.dropped = kit, model, picked, dropped
            self.selected, self.path, self.editing = None, [], False
            self.tags, self.drag, self.frame = {}, None, (0, 0, 1, 1)
            self.texture = texture
            self.bind(pos=lambda *_a: self.redraw(), size=lambda *_a: self.redraw())

        # -------------------------------------------------- 座標
        def fit(self):
            """縦横比を保って収めた絵の `(x, y, 幅, 高さ)`。"""
            tw, th = self.texture.size
            scale = min(self.width / float(tw), self.height / float(th))
            w, h = tw * scale, th * scale
            return self.x + (self.width - w) / 2.0, self.y + (self.height - h) / 2.0, w, h

        def spot(self, x, y):
            fx, fy, fw, fh = self.frame
            return fx + x * fw, fy + (1 - y) * fh

        def places(self):
            """画面に出す街の位置。直している間は、位置の無い街も左の端に並べる。"""
            out = {k: v for k, v in self.model["data"]["towns"].items() if k in self.model["towns"]}
            if self.editing:
                for index, key in enumerate(self.model["unplaced"]):
                    out.setdefault(key, {"x": 0.08 + 0.16 * (index // 12), "y": 0.06 + 0.075 * (index % 12)})
            if self.drag and self.drag["moved"]:
                out[self.drag["key"]] = atlas.moved(out[self.drag["key"]], *self.drag["at"])
            return out

        # -------------------------------------------------- 描画
        def redraw(self):
            if self.width < 10 or self.height < 10:
                return
            from kivy.graphics import Color, Ellipse, Line, Rectangle, Triangle
            px = self.kit.px
            self.frame = fx, fy, fw, fh = self.fit()
            places = self.places()
            towns = self.model["towns"]
            boxes = {key: atlas.town_box(place, towns[key].get("size")) for key, place in places.items()}
            self.clear_widgets()
            self.canvas.before.clear()
            self.canvas.after.clear()
            self.tags = {}
            bends = self.model["data"]["roads"]
            bends = dict(bends, **layout.late_bends(towns, places, bends, self.model["seed"], self.model["own"]))
            lines = {key: self.road(key, places, boxes, bends.get(key, [])) for key in atlas.edges(towns)}
            tags, pin = self.arrange(places, boxes, lines)
            with self.canvas.before:
                Color(1, 1, 1, 1)
                Rectangle(texture=self.texture, pos=(fx, fy), size=(fw, fh))
                on_path = {atlas.road_key(a, b) for a, b in zip(self.path, self.path[1:])}
                for lit in (False, True):               # 道のりは普通の道の上に重ねる
                    for key, dots in lines.items():
                        if (key in on_path) == lit and len(dots) > 1:
                            self.stroke(dots, lit)
            for key in sorted(places, key=lambda k: (k == self.selected, places[k]["y"])):
                self.tag(key, fx + tags[key][0], fy + fh - tags[key][1])
            if pin is not None:
                r = px(11)
                x, y = fx + pin[0], min(fy + fh - pin[1], fy + fh - r * 3.2)
                with self.canvas.after:
                    for color, grow in (((1, 1, 1, 1), px(2)), (PIN, 0)):
                        Color(*color)
                        Triangle(points=(x - r * 0.8 - grow, y + r, x + r * 0.8 + grow, y + r, x, y - r * 0.5 - grow))
                        Ellipse(pos=(x - r - grow, y + r * 0.5 - grow), size=(2 * (r + grow), 2 * (r + grow)))
                    Color(1, 1, 1, 1)
                    Ellipse(pos=(x - r * 0.4, y + r * 1.1), size=(r * 0.8, r * 0.8))
            if self.editing:
                with self.canvas.after:
                    Color(*panels.GOLD)
                    Line(rectangle=(fx + 1, fy + 1, fw - 2, fh - 2), width=1.5)

        def arrange(self, places, boxes, lines):
            """名札と現在地の印の置き場所（`layout.tag_spots`。絵の左上からの画素）。"""
            fx, fy, fw, fh = self.frame
            r = self.kit.px(11)
            return layout.tag_spots(
                {k: (p["x"] * fw, p["y"] * fh, boxes[k][0] * fw / 2, boxes[k][1] * fh / 2, self.tag_size(k)[0]) for k, p in places.items()},
                [(x - fx, fy + fh - y) for dots in lines.values() for x, y in dots], self.model["here"], (fw, fh),
                self.kit.base * TAG_SCALE * 1.45, (r, r * 3))

        def road(self, key, places, boxes, bend):
            """街の絵の外に見える、道の点。"""
            a, b = key.split("-")
            if a not in places or b not in places:
                return []
            ends = [(places[k]["x"], places[k]["y"]) for k in (a, b)]
            points = [self.spot(*p) for p in atlas.curve([ends[0]] + bend + [ends[1]])]
            _fx, _fy, fw, fh = self.frame
            rings = [self.spot(places[k]["x"], places[k]["y"]) + (boxes[k][0] * fw * 0.5, boxes[k][1] * fh * 0.55)
                     for k in (a, b)]
            return atlas.outside(atlas.resample(points, self.kit.px(3)), rings)

        def stroke(self, dots, lit):
            from kivy.graphics import Color, Line
            px = self.kit.px
            if lit:
                flat = [v for p in dots for v in p]
                Color(*ROUTE_EDGE)
                Line(points=flat, width=px(3.6), cap="round", joint="round")
                Color(*ROUTE)
                Line(points=flat, width=px(2.1), cap="round", joint="round")
                return
            # 点線（4点つないで2点空ける）。縁を下に敷き、地形の色に埋もれないようにする
            dashes = [dots[i:i + 4] for i in range(0, len(dots), 6)]
            thick = max(1.3, px(1.6))       # 小さいウィンドウで、縁の色だけが残らない太さ
            line = self.model["data"].get("line")
            ink, edge = [atlas.rgba(color)[:3] + (alpha,) for color, alpha in zip(line, LINE_ALPHA)] if line \
                else ROADS[bool(self.model["data"].get("dark"))]
            for color, width in ((edge, thick + max(0.6, px(1.1))), (ink, thick)):
                Color(*color)
                for dash in dashes:
                    if len(dash) > 1:
                        Line(points=[v for p in dash for v in p], width=width, cap="round", joint="round")

        def tag_size(self, key):
            return self.kit.text_width(self.model["towns"][key]["name"], TAG_SCALE) + self.kit.px(20), self.kit.base * TAG_SCALE * 1.45

        def tag(self, key, x, y):
            """名札。`x` は中心、`y` は上端。"""
            from kivy.graphics import Color, Rectangle
            from kivy.uix.label import Label
            kit, town = self.kit, self.model["towns"][key]
            chosen = key == self.selected
            w, h = self.tag_size(key)
            fx, fy, fw, fh = self.frame
            x = min(max(x - w / 2.0, fx + 2), fx + fw - w - 2)
            y = min(max(y - h, fy + 2), fy + fh - h - 2)
            label = Label(text=town["name"], font_size=kit.base * TAG_SCALE, size_hint=(None, None), size=(w, h),
                          pos=(x, y), color=panels.GOLD if chosen else panels.TEXT, halign="center", valign="middle",
                          text_size=(w, h), padding=(kit.px(6), 0))
            if kit.font_name:
                label.font_name = kit.font_name
            with label.canvas.before:
                Color(*TAG_FILL)
                Rectangle(pos=(x, y), size=(w, h))
                Color(*town["color"])
                Rectangle(pos=(x, y), size=(kit.px(5), h))
            panels.border(label, panels.GOLD if chosen else panels.FAINT, 2 if chosen else 1)
            self.add_widget(label)
            self.tags[key] = (x, y, w, h)

        # -------------------------------------------------- 操作
        def town_at(self, x, y):
            """その位置の街。名前の札を先に見て、無ければ街の絵を見る。"""
            for key, (tx, ty, w, h) in reversed(list(self.tags.items())):
                if tx <= x <= tx + w and ty <= y <= ty + h:
                    return key
            _fx, _fy, fw, fh = self.frame
            best = None
            for key, place in self.places().items():
                cx, cy = self.spot(place["x"], place["y"])
                w, h = atlas.town_box(place, self.model["towns"][key].get("size"))
                far = ((x - cx) / (w * fw / 2)) ** 2 + ((y - cy) / (h * fh / 2)) ** 2
                if far <= 1 and (best is None or far < best[0]):
                    best = (far, key)
            return best[1] if best else None

        def on_touch_down(self, touch):
            if not self.collide_point(*touch.pos) or getattr(touch, "is_mouse_scrolling", False):
                return super().on_touch_down(touch)
            key = self.town_at(*touch.pos)
            if key is None:
                return super().on_touch_down(touch)
            self.picked(key)
            if self.editing:
                place = self.places()[key]
                self.drag = {"key": key, "from": touch.pos, "start": (place["x"], place["y"]),
                             "at": (place["x"], place["y"]), "moved": False}
                touch.grab(self)
            return True

        def on_touch_move(self, touch):
            if touch.grab_current is not self or not self.drag:
                return super().on_touch_move(touch)
            dx, dy = touch.x - self.drag["from"][0], touch.y - self.drag["from"][1]
            if self.drag["moved"] or panels.drag_started(self.drag["from"], touch.pos, self.kit.px(panels.DRAG_START)):
                self.drag["moved"] = True
                sx, sy = self.drag["start"]
                self.drag["at"] = (sx + dx / self.frame[2], sy - dy / self.frame[3])
                self.redraw()
            return True

        def on_touch_up(self, touch):
            if touch.grab_current is not self:
                return super().on_touch_up(touch)
            touch.ungrab(self)
            drag, place = self.drag, None
            if drag and drag["moved"]:
                place = self.places()[drag["key"]]
            self.drag = None
            if place is not None:
                self.dropped(drag["key"], place)
            return True

    _CLASSES["board"] = Board
    return Board


def _texture(path):
    """地図の絵。縮めて表示しても荒れないように mipmap を作る。

    Pillow で読むので、拡張子と中身が違う絵（中身が webp の map.png など）も出せる。
    """
    from kivy.graphics.texture import Texture
    from PIL import Image
    with Image.open(path) as image:
        image.thumbnail((4096, 4096))
        image = image.convert("RGBA")
    texture = Texture.create(size=image.size, colorfmt="rgba", mipmap=True)
    texture.blit_buffer(image.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
    texture.flip_vertical()
    return texture


def open_window(app, model, *, on_save=None, on_remake=None, on_design=None, on_folder=None, on_dismiss=None, log_exc=None):
    """ウィンドウを開いて返す。

    `on_save(data)` は位置を直すたび、`on_remake(街の並びを残すか)` は右の欄で作り直し方を選んだとき、`on_design(名前)` は右の欄でデザインを選んだとき、`on_folder()` は「画像フォルダを開く」で呼ばれる。
    `model["image"]` が None の間は、地図の代わりに `BUSY` か `FAILED` を出す。絵を読めなければ `UNREADABLE` を出す。
    `model["broken"]` が真（`map.json` を読めない）の間は、上書きで消さないように位置を直させない。
    """
    towns = model["towns"]

    def details(kit, key, choose):
        """右の欄。選んだ街の詳細。"""
        box = kit.column(spacing=8)
        if key is None:
            box.add_widget(kit.label(t(HINT), panels.META, panels.DIM))
            return box
        town = towns[key]
        box.add_widget(kit.label(town["name"], panels.NAME))
        kind = "　".join(part for part in (town["kind"], town["group"]) if part)
        if kind:
            box.add_widget(kit.label(kind, panels.META, panels.DIM))
        attitude = town.get("attitude")
        if attitude and attitude["label"]:
            pieces = [(t(ATTITUDE), panels.DIM), (attitude["label"], attitude["color"] or panels.TEXT)]
            box.add_widget(kit.label(panels.markup(pieces), panels.META, use_markup=True))
        if town.get("band"):
            box.add_widget(kit.label(t("適正Lv {band}", band=town["band"]), panels.BODY, panels.GOLD))
        if town.get("overview"):
            box.add_widget(kit.rule())
            words = kit.label(town["overview"], panels.META)
            panels.kinsoku(words)
            box.add_widget(words)
        path = atlas.route(towns, model["here"], key) if model["here"] else []
        if len(path) > 1:
            box.add_widget(kit.rule())
            box.add_widget(kit.label(t("現在地からの道のり（{count}区間）", count=len(path) - 1), panels.META, panels.DIM))
            for step in path:
                box.add_widget(row(kit, step, choose, dot=panels.GOLD))
        elif key == model["here"]:
            box.add_widget(kit.rule())
            box.add_widget(kit.label(t("現在地"), panels.META, panels.GOLD))
        near = [k for road in atlas.edges(towns) for k in road.split("-") if key in road.split("-") and k != key]
        if near:
            box.add_widget(kit.rule())
            box.add_widget(kit.label(t("隣の街"), panels.META, panels.DIM))
            for other in near:
                band = towns[other].get("band")
                box.add_widget(row(kit, other, choose, dot=towns[other]["color"], note="Lv " + band if band else ""))
        return box

    def row(kit, key, choose, *, dot, note=""):
        """街の名前の1行。押すとその街を選ぶ。"""
        return line(kit, towns[key]["name"], dot, lambda: choose(key), note=note)

    def line(kit, text, dot, action, *, size=panels.META, note=""):
        """左に色の印を付けた、押せる1行。"""
        from kivy.uix.widget import Widget
        made = panels.press_box(orientation="horizontal", size_hint_y=None, height=kit.base * size * 1.6, spacing=kit.px(8))
        mark = Widget(size_hint_x=None, width=kit.px(5))
        made.add_widget(panels.fill(mark, dot))
        made.add_widget(kit.line(text, size, height=made.height))
        if note:
            made.add_widget(kit.line(note, panels.TICK, panels.DIM, height=made.height, fit=True))
        made.bind(on_release=lambda *_a: action())
        return made

    def designs(kit):
        """右の欄。デザインの一覧。"""
        box = kit.column(spacing=8)
        box.add_widget(kit.label(t(DESIGN), panels.NAME))
        words = kit.label(t(DESIGN_NOTE), panels.META, panels.DIM)
        panels.kinsoku(words)
        box.add_widget(words)
        box.add_widget(kit.rule())
        for name, title in atlas.DESIGNS.items():
            now = name == model["shown"]
            box.add_widget(line(kit, t(title), panels.GOLD if now else panels.FAINT, lambda pick=name: on_design(pick), size=panels.BODY,
                                note=t("表示中") if now else ""))
        return box

    def remakes(kit):
        """右の欄。作り直し方の一覧。"""
        box = kit.column(spacing=8)
        box.add_widget(kit.label(t(REMAKE), panels.NAME))
        for name, note, keep in REMAKES:
            box.add_widget(kit.rule())
            box.add_widget(line(kit, t(name), panels.FAINT, lambda pick=keep: on_remake(pick), size=panels.BODY))
            words = kit.label(t(note), panels.META, panels.DIM)
            panels.kinsoku(words)
            box.add_widget(words)
        return box

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.label import Label

        side = BoxLayout(orientation="vertical", size_hint_x=None, width=kit.base * 14.5, padding=kit.px(14))

        def choose(key):
            board.selected = key
            board.path = atlas.route(towns, model["here"], key) if model["here"] else []
            board.redraw()
            show_side(details(kit, key, choose))

        def show_side(content):
            side.clear_widgets()
            side.add_widget(kit.scroller(content))
            panels.settle_soon(side)

        def dropped(key, place):
            data = model["data"]
            before = data["towns"].get(key)
            data["towns"][key] = place
            try:
                if on_save is not None:
                    on_save(data)
            except Exception:
                # 書けなかった位置を画面にだけ残さない
                data["towns"].pop(key)
                if before is not None:
                    data["towns"][key] = before
                if log_exc is not None:
                    log_exc("cannot save the positions")
            model["unplaced"] = [k for k in model["unplaced"] if k not in data["towns"]]
            board.redraw()

        foot = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * 1.5, spacing=kit.px(10))
        hint = kit.line("", panels.META, panels.DIM, height=foot.height)
        foot.add_widget(hint)

        def button(text, action):
            made = kit._font(Button(text=text, size_hint=(None, None), background_color=(0, 0, 0, 0), color=panels.DIM,
                                    font_size=kit.base * panels.META,
                                    size=(kit.text_width(text, panels.META) + kit.px(24), foot.height)))
            made.bind(on_release=lambda *_a: action())
            foot.add_widget(made)
            return made

        def resize(target, text, color):
            target.text, target.color = text, color
            target.width = kit.text_width(text, panels.META) + kit.px(24)

        texture = None
        if model["image"] is not None:
            try:
                texture = _texture(model["image"])
            except Exception:
                if log_exc is not None:
                    log_exc("cannot read the picture {!r}".format(model["image"]))
        if on_folder is not None:
            button(t(FOLDER), on_folder)
        if on_design is not None and texture is not None and not model["own"] and not model["busy"]:
            button(t(DESIGN), lambda: show_side(designs(kit)))
        if on_remake is not None and not model["own"] and not model["busy"]:
            # 地図がまだ無ければ、残す並びも無い
            button(t(REMAKE), lambda: show_side(remakes(kit)) if texture is not None else on_remake(False))

        left = BoxLayout(orientation="vertical", spacing=kit.px(6))
        if texture is None:
            text = t(BUSY) if model["busy"] else t(UNREADABLE, name=os.path.basename(model["image"])) if model["image"] else t(FAILED)
            note = kit._font(Label(text=text, color=panels.TEXT, halign="center", valign="middle",
                                   font_size=kit.base * panels.BODY, line_height=1.3))
            note.bind(size=lambda widget, size: setattr(widget, "text_size", size))
            left.add_widget(note)
            left.add_widget(foot)
            return left

        board = _board_class()(kit, model, texture, choose, dropped)

        def show_hint():
            busy = t(BUSY) if model["design"] == model["shown"] else t(DRAWING, design=t(atlas.DESIGNS[model["design"]]))
            count = len(model["unplaced"])
            hint.text = t(HINT_EDIT) if board.editing else busy if model["busy"] else t(BROKEN) if model["broken"] else t(FAILED) if model["failed"] else \
                t(HINT_UNPLACED if model["own"] else HINT_MISSING, count=count) if count else t(HINT)

        def toggle():
            board.editing = not board.editing
            resize(switch, *((t(DONE), panels.GOLD) if board.editing else (t(EDIT), panels.DIM)))
            show_hint()
            board.redraw()

        if model["own"] and not model["broken"]:
            switch = button(t(EDIT), toggle)
        show_hint()
        left.add_widget(board)
        left.add_widget(foot)
        body = BoxLayout(orientation="horizontal", spacing=kit.px(14))
        body.add_widget(left)
        body.add_widget(kit.framed(side, panels.FAINT))
        choose(model["here"])
        return body

    subtitle = [(t(HERE, place=model["place"]) + "　　", None)] if model["place"] else []
    for name, color in model["groups"]:
        subtitle += [("■\u00a0" + name, color), ("　", None)]          # 1つの片にして、行の終わりに四角だけが残らないようにする
    return panels.open_window(app, t(TITLE, world=model["world"]), build, subtitle=subtitle,
                              on_dismiss=on_dismiss, log_exc=log_exc)
