# -*- coding: utf-8 -*-
"""「サイドストーリー」の画面を描く。中身（辞書）は入口（`side_stories.py` の `model_of`）が組む。

    win = window.StoryWindow(app, model_of, handlers, on_dismiss=fn)
    win.refresh()       # 控えが変わったときに描き直す

- 上: 札（本編・サイドストーリー・新しい物語）
- 中: 街の絵を大きく敷き、左に文、右に討った相手の絵。結末では旅の証の3品
- 下: 始まり・1〜5章・結末の絵を線でつないだ列。押すとその場面に替わる

絵の無い街は暗い背景のまま、敵の絵が無ければ街の絵だけを見せる。
Kivy は関数の中でだけ読む。
"""
from instantale_modloader import i18n, panels

from . import rules

t = i18n.translator(__file__)

GOLD = (0.886, 0.745, 0.431, 1)
CARD = (0.075, 0.075, 0.095, 1)
CARD_ON = (0.17, 0.155, 0.115, 1)
DARK = (0.085, 0.085, 0.11, 1)
LINE_OFF = (0.235, 0.235, 0.26, 1)
SOFT = (0.80, 0.80, 0.82, 1)
COLORS = {"text": panels.TEXT, "dim": SOFT, "gold": GOLD}
SIZE_HINT = (0.84, 0.84)
#: 余白・下の列の絵の高さ・札の高さ（px。`ui.upx` を掛ける）。
PAD, THUMB, TAB = 22, 112, 40
#: 下の列の幅の比（両端・章・間の線）。
ENDS, CHAPTER, GAP = 128, 232, 29
#: 左の文の欄の幅（画面の幅に対する割合）。
TEXT_WIDTH = 0.57

ASK_KIND = i18n.mark("誰の物語にするか")
KIND_WORDS = {rules.SELF: (i18n.mark("自分の物語"), i18n.mark("自分の過去や願いから始まる物語")),
              rules.WORLD: (i18n.mark("世界の物語"), i18n.mark("革命や世界の謎のような、大きな出来事の物語"))}
ASK_WISH = i18n.mark("どんな物語にするか（空欄ならおまかせ）")
CREATE = i18n.mark("物語を作る")
NOTE = i18n.mark("5つの章をめぐり、最後に決着がつく。終えると、旅の証の品が手に入る。")
MAKING = i18n.mark("物語を作っている…　閉じて待ってもよい。できたら、画面左下のMODのボタンに赤い点が付く。")
FAILED = i18n.mark("物語を作れなかった。もう一度押すと、作り直す。")
FIRST_TOWN = i18n.mark("最初の街　{town}")
BEGIN = i18n.mark("この物語を始める")
AGAIN = i18n.mark("作り直す")
CANCEL = i18n.mark("やめる")
QUIT = i18n.mark("この物語をやめる")
QUIT_SURE = i18n.mark("本当にやめる")
QUIT_NOT = i18n.mark("やめずに続ける")
QUIT_NOTE = i18n.mark("やめた物語は、もう続けられない。")
NOW = i18n.mark("いまの章")
BEATEN = i18n.mark("討った相手")
CHOOSE = i18n.mark("旅の証に、1つを選ぶ")
TAKE = i18n.mark("この品を受け取る")
TAKEN = i18n.mark("受け取った")
GIFT_MAKING = i18n.mark("旅の証を用意している…")
GIFT_FAILED = i18n.mark("旅の証を用意できなかった。")
GIFT_AGAIN = i18n.mark("もう一度用意する")
KINDS = {"small_weapon": i18n.mark("片手の武器"), "medium_weapon": i18n.mark("片手の武器"), "large_weapon": i18n.mark("両手の武器"),
         "long_weapon": i18n.mark("長い武器"), "throwable_weapon": i18n.mark("投げる武器"), "headgear": i18n.mark("頭の防具"),
         "body_armor": i18n.mark("胴の防具"), "legwear": i18n.mark("脚の防具"), "gauntlets": i18n.mark("籠手"),
         "shield": i18n.mark("盾"), "accessory": i18n.mark("装身具")}


def _spread(layout, *widgets):
    """重ねる入れ物（`FloatLayout`）いっぱいに部品を敷く。位置の指定が無いと画面の左下に置かれる。"""
    for widget in widgets:
        widget.pos_hint = {"x": 0, "y": 0}
        layout.add_widget(widget)


class Pictures(object):
    """画面を開いている間に読んだ絵と、絵に重ねる影。"""

    def __init__(self):
        self.textures, self.shades = {}, {}

    def texture(self, path):
        if path and path not in self.textures:
            from kivy.uix.image import Image
            found = Image(source=path).texture
            self.textures[path] = found if found is not None and found.width and found.height else None
        return self.textures.get(path)

    def shade(self, left, base, foot):
        """背景の色を重ねる濃さの絵。左・下・上の端ほど濃く、残りは `base`。"""
        key = (left, base, foot)
        if key not in self.shades:
            from kivy.graphics.texture import Texture
            cols, rows, back = 64, 36, [int(v * 255) for v in panels.BG[:3]]
            data = bytearray()
            for j in range(rows):                       # テクスチャの行は下から
                y = 1 - j / (rows - 1.0)
                for i in range(cols):
                    x = i / (cols - 1.0)
                    dark = max(base, left * max(0.0, 1 - x / 0.62) ** 0.75, min(1.0, max(0.0, (y - (1 - foot)) / foot)),
                               max(0.0, (0.13 - y) / 0.13) * 0.75)
                    data += bytes(back + [int(dark * 255)])
            found = Texture.create(size=(cols, rows), colorfmt="rgba")
            found.blit_buffer(bytes(data), colorfmt="rgba", bufferfmt="ubyte")
            found.mag_filter = "linear"
            self.shades[key] = found
        return self.shades[key]

    def cover(self, path, *, dim=1.0, shade=None):
        """枠いっぱいに敷く絵の部品（はみ出す分は切る）。絵が無ければ None。"""
        texture = self.texture(path)
        if texture is None:
            return None
        from kivy.graphics import Color, Rectangle
        from kivy.uix.widget import Widget
        widget = Widget()
        with widget.canvas:
            Color(dim, dim, dim, 1)
            rect = Rectangle()
            Color(1, 1, 1, 1)
            veil = Rectangle(texture=self.shade(*shade)) if shade else None

        def place(*_args):
            for one in (rect, veil):
                if one is not None:
                    one.pos, one.size = widget.pos, widget.size
            if widget.width <= 0 or widget.height <= 0:
                return
            scale = max(widget.width / float(texture.width), widget.height / float(texture.height))
            w, h = widget.width / scale, widget.height / scale
            rect.texture = texture.get_region((texture.width - w) / 2.0, (texture.height - h) / 2.0, w, h)
        widget.bind(pos=place, size=place)
        place()
        return widget


class StoryWindow(object):
    """「サイドストーリー」の画面1枚。`model_of(札)` を呼ぶたびに中身を組み直す。"""

    def __init__(self, app, model_of, handlers, *, on_dismiss):
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.modalview import ModalView
        self.app, self.model_of, self.on = app, model_of, handlers
        self.kit, self.pictures = panels.Kit(app), Pictures()
        self.tab, self.at = None, {}
        self.kind, self.wish = rules.SELF, ""
        self.sure = self.gift = self.note = self.box = None
        self.closed = False

        def dismissed(*_args):
            self.closed = True
            if self.box is not None:
                self.box.focus = False                  # 見えない欄に字を溜めない
            on_dismiss()
        self.view = ModalView(size_hint=SIZE_HINT, auto_dismiss=True)
        for name in ("background_color", "overlay_color"):
            setattr(self.view, name, (0, 0, 0, 0.5))
        self.root = self.kit.framed(FloatLayout(), fill=panels.BG)
        self.view.add_widget(self.root)
        self.view.bind(on_dismiss=dismissed)
        self.refresh()
        self.view.open()
        panels.settle(self.view)
        self.sound()

    def dismiss(self):
        self.view.dismiss()

    def sound(self):
        play = getattr(getattr(self.app, "sound_manager", None), "play_sound_from_src", None)
        if callable(play):
            play(self.app, panels.OPEN_SOUND)

    # ------------------------------------------------------------ 組み立て
    def refresh(self):
        if self.closed:
            return
        if self.box is not None:
            self.wish, self.box = self.box.text, None
        model = self.model_of(self.tab)
        self.tab = model["tab"]
        self.root.clear_widgets()
        page = model["page"]
        build = {"story": self.story, "new": self.fresh, "cover": self.cover}[page["kind"]]
        build(page, self.tabs(model))

    def show(self, **values):
        for name, value in values.items():
            setattr(self, name, value)
        self.refresh()

    def frame(self, picture, tabs, body, foot=None, *, shade=(0.95, 0.12, 0.30)):
        """背景の絵の上に、札・本文・下の列を縦に積む。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout
        kit = self.kit
        foot_height = foot.height + kit.px(PAD) if foot is not None else 0
        under = FloatLayout()
        art = self.pictures.cover(picture, shade=shade)
        if art is not None:
            box = BoxLayout(padding=(panels.BORDER, panels.BORDER, panels.BORDER, foot_height or panels.BORDER))
            box.add_widget(art)
            _spread(under, box)
        _spread(self.root, under)
        stack = BoxLayout(orientation="vertical", padding=kit.px(PAD), spacing=kit.px(16))
        stack.add_widget(tabs)
        stack.add_widget(body)
        if foot is not None:
            stack.add_widget(foot)
        _spread(self.root, stack)

    def tabs(self, model):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.scrollview import ScrollView
        kit, height = self.kit, self.kit.px(TAB)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(12))
        line = BoxLayout(orientation="horizontal", size_hint_x=None, spacing=kit.px(12))
        line.bind(minimum_width=line.setter("width"))
        for key, name in model["tabs"]:
            on = key == model["tab"]
            line.add_widget(self.button(name, lambda key=key: self.show(tab=key, sure=None, note=None, gift=None),
                                        on=on, fit=True, height=height, scale=panels.BODY))
        scroll = ScrollView(do_scroll_y=False, bar_width=0, scroll_type=["content"])
        scroll.add_widget(line)
        row.add_widget(scroll)
        close = kit._font(Button(text="×", size_hint=(None, None), size=(height, height), background_color=(0, 0, 0, 0),
                                 font_size=kit.base * panels.TITLE))
        close.bind(on_release=lambda *_a: self.dismiss())
        row.add_widget(close)
        return row

    def words(self, text, scale=panels.BODY, color=panels.TEXT, **options):
        """絵の上に乗せる字。読めるように縁を付ける。"""
        label = panels.kinsoku(self.kit.label(text, scale, color, **options))
        label.outline_width, label.outline_color = max(1, int(round(self.kit.px(2)))), (0.03, 0.03, 0.045)
        return label

    def button(self, text, press, *, on=False, fit=False, height=None, scale=panels.NAME, width=None):
        """枠のボタン。`on` は選んでいる札・主なボタンの色。`press` が None なら押せない。"""
        kit = self.kit
        box = panels.press_box(orientation="horizontal", size_hint_y=None, height=height or kit.base * scale * 2.4)
        kit.framed(box, color=GOLD if on else (panels.LINE if press else panels.FAINT), fill=CARD_ON if on else CARD)
        label = kit.line(text, scale, panels.TEXT if press else panels.DIM, halign="center")
        label.size_hint_y = 1
        box.add_widget(label)
        if fit or width:
            box.size_hint_x = None
            box.width = width or kit.text_width(text, scale) + kit.px(40)
        if press:
            box.bind(on_release=lambda *_a: press())
        return box

    def row_of(self, *widgets, center=False):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=max(one.height for one in widgets),
                        spacing=self.kit.px(20))
        for widget in ((Widget(),) if center else ()) + widgets + (Widget(),):
            row.add_widget(widget)
        return row

    def gap(self, height):
        from kivy.uix.widget import Widget
        return Widget(size_hint_y=None, height=self.kit.px(height))

    # ------------------------------------------------------------ 物語
    def story(self, page, tabs):
        scenes = page["scenes"]
        at = self.at.get(page["id"], page["at"])
        if not 0 <= at < len(scenes) or scenes[at]["state"] == "dark":
            at = page["at"]
        scene = scenes[at]
        with_gifts = "gifts" in scene
        body = self.ending(page, scene) if with_gifts else self.scene(page, scene)
        self.frame(scene.get("picture"), tabs, body, self.strip(page, at),
                   shade=(0.95, 0.5, 0.30) if with_gifts else (0.95, 0.12, 0.30))

    def text_of(self, scene):
        """場面の題と文を縦に積む。"""
        column = self.kit.column(6)
        column.padding = (0, 0, self.kit.px(10), 0)
        column.add_widget(self.words(scene["tag"], panels.BODY, GOLD))
        column.add_widget(self.words(scene["title"], 1.9))
        for head, text, color in scene["rows"]:
            column.add_widget(self.gap(6))
            if head:
                column.add_widget(self.words(head, panels.META, GOLD))
            column.add_widget(self.words(text, panels.BODY, COLORS[color]))
        return column

    def scene(self, page, scene):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        row = BoxLayout(orientation="horizontal", spacing=kit.px(20))
        column = self.text_of(scene)
        if scene.get("quit"):
            column.add_widget(self.gap(24))
            if self.sure == page["id"]:
                column.add_widget(self.words(t(QUIT_NOTE), panels.BODY, GOLD))
                column.add_widget(self.row_of(
                    self.button(t(QUIT_SURE), lambda: self.leave(page["id"]), fit=True, scale=panels.BODY),
                    self.button(t(QUIT_NOT), lambda: self.show(sure=None), fit=True, scale=panels.BODY)))
            else:
                column.add_widget(self.row_of(self.button(t(QUIT), lambda: self.show(sure=page["id"]), fit=True,
                                                          scale=panels.BODY)))
        left = kit.scroller(column)
        left.size_hint_x = TEXT_WIDTH
        row.add_widget(left)
        side = BoxLayout(orientation="vertical", size_hint_x=1 - TEXT_WIDTH, spacing=kit.px(4))
        image = panels.image(scene.get("foe_picture"), nearest=False) if scene.get("foe_picture") else None
        side.add_widget(image if image is not None else self.blank())
        if scene.get("foe"):
            side.add_widget(self.words(t(BEATEN), panels.META, SOFT, halign="right"))
            side.add_widget(self.words(scene["foe"], panels.BODY, halign="right"))
        row.add_widget(side)
        return row

    def blank(self):
        from kivy.uix.widget import Widget
        return Widget()

    def leave(self, story_id):
        self.on["leave"](story_id)
        self.show(tab=None, sure=None)

    def strip(self, page, at):
        """下の列。始まり・5つの章・結末（本編には無い）の絵を線でつなぐ。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit, scenes = self.kit, page["scenes"]
        height = kit.px(THUMB) + kit.base * panels.META * 1.6 + kit.px(20)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height)
        for index, scene in enumerate(scenes):
            wide = CHAPTER if scene.get("chapter") else ENDS
            if index:
                holder = BoxLayout(orientation="vertical", size_hint_x=GAP)
                line = panels.fill(Widget(size_hint_y=None, height=max(2, kit.px(4))),
                                   GOLD if scene["state"] != "dark" else LINE_OFF)
                top = kit.px(20) + kit.px(THUMB) / 2.0
                holder.add_widget(Widget(size_hint_y=None, height=top - line.height / 2.0))
                holder.add_widget(line)
                holder.add_widget(Widget())
                row.add_widget(holder)
            row.add_widget(self.thumb(page, index, scene, index == at, wide))
        return row

    def thumb(self, page, index, scene, on, wide):
        from kivy.graphics import Color, Triangle
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.widget import Widget
        kit, dark = self.kit, scene["state"] == "dark"
        cell = panels.press_box(orientation="vertical", size_hint_x=wide)
        mark = Widget(size_hint_y=None, height=kit.px(20))
        if on:
            with mark.canvas:
                Color(*GOLD)
                shape = Triangle()

            def point(*_args):
                x, half = mark.center_x, kit.px(12)
                shape.points = [x - half, mark.y + kit.px(3), x + half, mark.y + kit.px(3), x, mark.y + kit.px(18)]
            mark.bind(pos=point, size=point)
            point()
        cell.add_widget(mark)
        frame = panels.fill(FloatLayout(size_hint_y=None, height=kit.px(THUMB)), DARK)
        art = None if dark else self.pictures.cover(scene.get("picture"),
                                                    dim=1.0 if on or scene["state"] == "now" else 0.62)
        if art is not None:
            _spread(frame, art)
        elif dark:
            _spread(frame, kit.line("？", panels.TITLE, LINE_OFF, halign="center", height=kit.px(THUMB)))
        if scene["state"] == "now":
            badge = BoxLayout(size_hint=(None, None), pos_hint={"x": 0.03, "top": 0.94},
                              size=(kit.text_width(t(NOW), panels.TICK) + kit.px(16), kit.base * panels.TICK * 1.6))
            label = kit.line(t(NOW), panels.TICK, (0.08, 0.07, 0.05, 1), halign="center")
            label.size_hint_y = 1
            badge.add_widget(label)
            frame.add_widget(panels.fill(badge, GOLD))
        color = GOLD if on or scene["state"] == "now" else (panels.LINE if not dark else LINE_OFF)
        # 枠は絵の上に引く（絵を敷く部品の後に描く）
        _spread(frame, kit.framed(Widget(), color=color, width=4 if on else panels.BORDER))
        cell.add_widget(frame)
        words = scene["tag"] if scene.get("chapter") and not dark else scene["short"]
        cell.add_widget(kit.line(words, panels.META, panels.TEXT if on else (SOFT if not dark else panels.FAINT),
                                 halign="center", height=kit.base * panels.META * 1.6))
        if not dark:
            cell.bind(on_release=lambda *_a: self.select(page["id"], index))
        return cell

    def select(self, story_id, index):
        self.at[story_id] = index
        self.show(sure=None, note=None)

    # ------------------------------------------------------------ 結末と旅の証
    def ending(self, page, scene):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = BoxLayout(orientation="vertical", spacing=kit.px(12))
        for text, scale, color in ((scene["tag"], panels.BODY, GOLD), (scene["rows"][0][1], panels.BODY, panels.TEXT)):
            box.add_widget(self.words(text, scale, color))
        gifts, taken = scene["gifts"], scene.get("taken")
        if not gifts:
            box.add_widget(self.gap(20))
            box.add_widget(self.words(t(GIFT_MAKING if scene["making"] else GIFT_FAILED), panels.BODY, GOLD))
            if not scene["making"]:
                box.add_widget(self.row_of(self.button(t(GIFT_AGAIN), lambda: self.retry(page["id"]), fit=True,
                                                       scale=panels.BODY)))
            box.add_widget(self.blank())
            return box
        if taken is None:
            box.add_widget(self.words(self.note or t(CHOOSE), panels.NAME, GOLD, halign="center"))
        row = BoxLayout(orientation="horizontal", spacing=kit.px(18))
        for index, gift in enumerate(gifts):
            row.add_widget(self.gift_card(page["id"], index, gift, taken))
        box.add_widget(row)
        return box

    def gift_card(self, story_id, index, gift, taken):
        from kivy.uix.anchorlayout import AnchorLayout
        kit = self.kit
        on = index == (taken if taken is not None else (self.gift or 0))
        card = panels.press_box(orientation="vertical", padding=kit.px(16), spacing=kit.px(6))
        kit.framed(card, color=GOLD if on else panels.FAINT, width=4 if on else panels.BORDER, fill=CARD_ON if on else CARD)
        # 絵は字とボタンの残りの高さに収める
        image = panels.image(gift.get("image"))
        card.add_widget(image if image is not None else self.blank())
        card.add_widget(kit.label(gift.get("name") or "", panels.NAME, gift["color"], halign="center"))
        kind = t(KINDS[gift["detail"]]) if gift.get("detail") in KINDS else ""
        card.add_widget(kit.label("　".join(one for one in (kind, gift.get("power")) if one), panels.META, halign="center"))
        card.add_widget(panels.kinsoku(kit.label(gift.get("description") or "", panels.META, SOFT)))
        holder = AnchorLayout(size_hint_y=None, height=kit.base * panels.BODY * 2.4)
        if on:
            press = (lambda: self.take(story_id, index)) if taken is None else None
            holder.add_widget(self.button(t(TAKE if taken is None else TAKEN), press, on=taken is None, fit=True,
                                          scale=panels.BODY))
        card.add_widget(holder)
        if taken is None and not on:
            card.bind(on_release=lambda *_a: self.show(gift=index, note=None))
        return card

    def take(self, story_id, index):
        self.show(note=self.on["take"](story_id, index))

    def retry(self, story_id):
        self.on["again"](story_id)
        self.refresh()

    # ------------------------------------------------------------ 新しい物語
    def fresh(self, page, tabs):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        body = BoxLayout(orientation="vertical", spacing=kit.px(14))
        blocked = page["why"] is not None or page["making"]
        body.add_widget(kit.line(t(ASK_KIND), panels.BODY))
        cards = BoxLayout(orientation="horizontal", spacing=kit.px(18))
        for kind in (rules.SELF, rules.WORLD):
            cards.add_widget(self.kind_card(kind, page["pictures"].get(kind), blocked))
        body.add_widget(cards)
        body.add_widget(kit.line(t(ASK_WISH), panels.BODY))
        body.add_widget(self.entry(blocked))
        note = page["why"] or (t(MAKING) if page["making"] else t(FAILED) if page["failed"] else t(NOTE))
        words = kit.label(note, panels.BODY, GOLD if blocked or page["failed"] else SOFT)
        words.pos_hint = {"center_y": 0.5}
        foot = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.NAME * 2.6, spacing=kit.px(24))
        foot.add_widget(self.button(t(CREATE), None if blocked else self.create, on=not blocked, height=foot.height,
                                    width=kit.base * 15))
        foot.add_widget(words)
        body.add_widget(foot)
        self.frame(None, tabs, body)

    def kind_card(self, kind, picture, blocked):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.floatlayout import FloatLayout
        from kivy.uix.widget import Widget
        kit, on = self.kit, kind == self.kind
        card = panels.fill(panels.press_box(), CARD)
        layers = FloatLayout()
        art = self.pictures.cover(picture, dim=1.0 if on else 0.55, shade=(0.0, 0.0, 0.5))
        if art is not None:
            _spread(layers, art)
        words = BoxLayout(orientation="vertical", padding=kit.px(24), spacing=kit.px(4))
        words.add_widget(Widget())
        for text, scale, color in zip(map(t, KIND_WORDS[kind]), (1.6, panels.BODY), (panels.TEXT, SOFT)):
            words.add_widget(self.words(text, scale, color))
        _spread(layers, words, kit.framed(Widget(), color=GOLD if on else panels.FAINT, width=4 if on else panels.BORDER))
        card.add_widget(layers)
        if not blocked:
            card.bind(on_release=lambda *_a: self.show(kind=kind))
        return card

    def entry(self, blocked):
        from kivy.uix.textinput import TextInput
        kit = self.kit
        self.box = kit._font(TextInput(
            text=self.wish, multiline=False, font_size=kit.base * panels.NAME, disabled=blocked,
            foreground_color=panels.TEXT, disabled_foreground_color=panels.DIM, background_normal="", background_active="",
            background_disabled_normal="", background_color=(0.04, 0.04, 0.05, 1), cursor_color=panels.TEXT,
            padding=(kit.px(18), kit.px(12)), write_tab=False, size_hint_y=None, height=kit.base * panels.NAME * 2.4))
        return kit.framed(self.box)

    def create(self):
        self.on["create"](self.kind, self.box.text)
        self.refresh()

    def cover(self, page, tabs):
        """できた物語の表紙。題と始まりと最初の街だけを見せる。"""
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit, story = self.kit, page["story"]
        column = kit.stack(spacing=14)
        column.size_hint_x = 0.62
        column.add_widget(self.words(t(KIND_WORDS[story["kind"]][0]), panels.BODY, GOLD, halign="center"))
        column.add_widget(self.words(story["title"], 3.0, halign="center"))
        rule = AnchorLayout(size_hint_y=None, height=kit.px(10))
        rule.add_widget(panels.fill(Widget(size_hint=(0.5, None), height=kit.px(2)), GOLD))
        column.add_widget(rule)
        column.add_widget(self.words(story["opening"], panels.NAME, halign="center"))
        column.add_widget(self.words(t(FIRST_TOWN, town=page["town"]), panels.BODY, GOLD, halign="center"))
        # 入りきる間は中央に置き、題や始まりが長くて入りきらなければスクロールさせる
        middle = AnchorLayout(size_hint_y=None)
        middle.add_widget(column)
        scroll = kit.scroller(middle)

        def fit(*_args):
            middle.height = max(column.height, scroll.height)
        column.bind(height=fit)
        scroll.bind(height=fit)
        body = BoxLayout(orientation="vertical", spacing=kit.px(14))
        body.add_widget(scroll)
        body.add_widget(self.row_of(
            self.button(t(BEGIN), self.begin, on=True, width=kit.base * 16),
            self.button(t(AGAIN), lambda: self.remake(story), width=kit.base * 12),
            self.button(t(CANCEL), self.discard, width=kit.base * 12), center=True))
        body.add_widget(self.gap(10))
        self.frame(page["picture"], tabs, body, shade=(0.0, 0.52, 0.35))

    def begin(self):
        started = self.on["begin"]()
        self.wish = ""
        self.show(tab=started or self.tab)

    def remake(self, story):
        self.on["create"](story["kind"], story["wish"])
        self.refresh()

    def discard(self):
        self.on["discard"]()
        self.refresh()
