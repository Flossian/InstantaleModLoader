# -*- coding: utf-8 -*-
"""裏稼業の冒険者の詳細の画面を描く（設定 `OUTLAW_VIEW` が window のとき）。

中身（札の辞書）は `outlaws.window_model` が組む。ここは並べて描くだけ（Kivy は関数の中で import する）。
3人までを横に3列で並べ、空いた列には「口利きを頼む」を出す。札の真ん中（人柄・得意・流儀・経歴）は、長ければその欄だけ動く。
「帰ってもらう」は二度押しで決まる（取り消せないため）。
"""
from instantale_modloader import i18n, panels, ui

from . import outlaws

t = i18n.translator(__file__)

GOOD = (0.40, 0.73, 0.42, 1)
BAD = (0.90, 0.49, 0.45, 1)
BAND_FILL = (0.12, 0.12, 0.14, 1)
#: ボタンの塗り（普段・マウスを乗せたとき・押している間）。
IDLE, HOVER, DOWN = (0, 0, 0, 0), (1, 1, 1, 0.15), (1, 1, 1, 0.22)
#: 顔の絵の一辺（upx）。横縦の比が `panels.NARROW_ASPECT` 未満（4:3 など）では小さいほう。
FACE, FACE_NARROW = 150, 96

BROKER_LABEL = i18n.mark("口利き")
COUNT_LABEL = i18n.mark("顔ぶれ")
COUNT_TEXT = i18n.mark("{count} / {max}人")
PRICE_LABEL = i18n.mark("雇い賃の目安")
MANNER_LABEL = i18n.mark("人柄")
JOB_LABEL = i18n.mark("得意")
CREED_LABEL = i18n.mark("流儀")
PROFILE_LABEL = i18n.mark("経歴")
QUOTE = i18n.mark("「{text}」")
TALK_LABEL = i18n.mark("話をする")
SURE_LABEL = i18n.mark("もう一度押すと帰る")
HIRED_TEXT = i18n.mark("同行中")
DRAWING_TEXT = i18n.mark("立ち絵を\n作成中")
EMPTY_TEXT = i18n.mark("空きがある。\n主に頼めば、一人呼んでもらえる。")


def open_window(app, model, *, on_talk, on_dismiss_person, on_search, on_close=None, log_exc=None):
    """詳細の画面を開き、`Opened` を返す。押したら画面を閉じてから、渡された関数を呼ぶ。"""
    from kivy.core.window import Window

    buttons, box = [], {}

    def leave(then, *args):
        """画面を閉じてから `then` を呼ぶ（続けて押しても1回だけ）。"""
        if box.get("left"):
            return
        box["left"] = True
        box["view"].dismiss()
        then(*args)

    def build(kit):
        box["board"] = _Board(kit, model, buttons, leave, on_talk, on_dismiss_person, on_search)
        return box["board"].build()

    def hover(_window, mouse):
        for button in buttons:
            _paint(button, mouse)

    def closed():
        Window.unbind(mouse_pos=hover)
        if on_close is not None:
            on_close()

    box["view"] = panels.open_window(app, model["title"], build, subtitle=model.get("place") or "",
                                     subtitle_inline=True, on_dismiss=closed, log_exc=log_exc)
    Window.bind(mouse_pos=hover)
    return Opened(box["view"], box["board"])


class Opened(object):
    """開いている詳細の画面。"""

    def __init__(self, view, board):
        self._view, self._board = view, board

    def dismiss(self):
        self._view.dismiss()

    def set_face(self, npc_id, path):
        """描けた顔を札に入れる。描けなかった（`path` が無い）ときは空の枠にする。"""
        self._board.set_face(npc_id, path)


def _paint(button, mouse=None):
    if button.state == "down":
        color = DOWN
    else:
        over = mouse is not None and button.get_root_window() is not None \
            and button.collide_point(*button.to_widget(*mouse))
        color = HOVER if over else IDLE
    if tuple(button.background_color) != color:
        button.background_color = color


class _Board(object):
    def __init__(self, kit, model, buttons, leave, on_talk, on_dismiss_person, on_search):
        self.kit, self.model, self.buttons, self.leave = kit, model, buttons, leave
        self.on_talk, self.on_dismiss_person, self.on_search = on_talk, on_dismiss_person, on_search
        width, height = ui.window_size()
        self.faces = {}             # id → 顔の絵を入れる箱
        self.narrow = bool(width and height and width / height < panels.NARROW_ASPECT)
        names = [t(MANNER_LABEL), t(JOB_LABEL), t(CREED_LABEL), t(PROFILE_LABEL)]
        self.chip_width = max(kit.text_width(name, panels.META) for name in names) + kit.px(20)
        self.side = kit.px(FACE_NARROW if self.narrow else FACE)
        # 名前が顔の横に収まらない人が1人でも居れば、全員の名前を札の上端に横いっぱいで置く（英語の通り名）
        column = ((width or 0) * panels.SIZE_HINT[0] - kit.px(24) * 2 - kit.px(16) * 2) / 3.0
        beside = column - kit.px(16) * 2 - self.side - kit.px(12) - kit.px(20)
        self.name_on_top = any(kit.text_width(card["name"], panels.NAME) > beside for card in model["cards"])

    def build(self):
        from kivy.uix.boxlayout import BoxLayout
        kit, model = self.kit, self.model
        root = BoxLayout(orientation="vertical", spacing=kit.px(12))
        root.add_widget(kit.label(panels.markup([
            (t(BROKER_LABEL) + "  ", panels.DIM), (model["broker"], panels.TEXT), ("      ", None),
            (t(COUNT_LABEL) + "  ", panels.DIM),
            (t(COUNT_TEXT, count=model["count"], max=model["max"]), panels.TEXT)]), panels.META, use_markup=True))
        row = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        cards = model["cards"]
        for index in range(max(model["max"], len(cards))):
            row.add_widget(self.card(cards[index]) if index < len(cards) else self.empty())
        root.add_widget(row)
        return root

    # ------------------------------------------------ 札
    def button(self, text, color, line, action):
        from kivy.uix.button import Button
        kit = self.kit
        widget = kit._font(Button(text=text, color=color, background_normal="", background_down="",
                                  background_color=IDLE, font_size=kit.base * panels.BODY, halign="center",
                                  valign="middle"))
        widget.bind(size=lambda w, value: setattr(w, "text_size", value), state=lambda w, _v: _paint(w),
                    on_release=lambda w: action(w))
        self.buttons.append(widget)
        return kit.framed(widget, color=line)

    def empty(self):
        """空いた列。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        box = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(28), spacing=kit.px(18)),
                         color=panels.FAINT)
        box.add_widget(Widget())
        box.add_widget(kit.label(t(EMPTY_TEXT), panels.META, panels.DIM, halign="center"))
        press = self.button(t(outlaws.SEARCH_LABEL), panels.TEXT, panels.LINE, lambda _w: self.leave(self.on_search))
        press.size_hint_y, press.height = None, kit.base * 2.8
        box.add_widget(press)
        box.add_widget(Widget())
        return box

    def card(self, card):
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        box = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(16), spacing=kit.px(10)))
        if self.name_on_top:
            box.add_widget(self.name_band(card["name"]))
        box.add_widget(self.head(card))
        if card["pitch"]:
            box.add_widget(panels.kinsoku(kit.label(t(QUOTE, text=card["pitch"]), panels.META)))
        rows = kit.column(spacing=8)
        rows.padding = (0, 0, kit.px(12), 0)        # はみ出した時に出るスクロールバーの分。空けないと行の終わりに重なる
        if card["manner"]:
            rows.add_widget(self.row(t(MANNER_LABEL), card["manner"]))
        rows.add_widget(self.row(t(JOB_LABEL), card["job"], card["job_note"]))
        for label, text in ((t(CREED_LABEL), card["creed"]), (t(PROFILE_LABEL), card["profile"])):
            if text:
                rows.add_widget(self.row(label, text))
        box.add_widget(kit.scroller(rows))
        if card["effects"]:
            box.add_widget(kit.rule())
        for text, tone in card["effects"]:
            box.add_widget(kit.label(("＋ " if tone == "gain" else "－ ") + text, panels.META,
                                     GOOD if tone == "gain" else BAD))
        box.add_widget(self.foot(card))
        return box

    def name_band(self, name):
        """名前の帯。顔の横なら1行、札の上端なら長い名前は折り返す。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        band = BoxLayout(size_hint_y=None, height=kit.base * panels.NAME * 1.6, padding=(kit.px(10), 0))
        panels.fill(band, BAND_FILL)
        if self.name_on_top:
            text = kit.label(name, panels.NAME)
            band.padding = (kit.px(10), kit.px(4))
            band.bind(minimum_height=band.setter("height"))
        else:
            text = kit.line(name, panels.NAME, height=kit.base * panels.NAME * 1.6)
        band.add_widget(text)
        return band

    def head(self, card):
        """顔・名前（長ければ札の上端。`name_band`）・素性の札・Lv・雇い賃の目安。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        kit = self.kit
        side = self.side
        lines = panels.META * 1.7 + panels.META * 1.4 + panels.NAME * 1.4 + (0 if self.name_on_top else panels.NAME * 1.6)
        height = max(side, kit.base * lines + kit.px(6) * 3)
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(12))
        self.faces[card["id"]] = holder = BoxLayout(size_hint=(None, None), size=(side, side), pos_hint={"top": 1})
        self.set_face(card["id"], card["face"], waiting=card["drawing"])
        head.add_widget(holder)
        right = BoxLayout(orientation="vertical", spacing=kit.px(6))
        if not self.name_on_top:
            right.add_widget(self.name_band(card["name"]))
        tags = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.META * 1.7,
                         spacing=kit.px(12))
        tag = kit.line(card["kind"], panels.META, panels.GOLD, halign="center", height=kit.base * panels.META * 1.7)
        tag.size_hint_x = None
        tag.width = kit.text_width(card["kind"], panels.META) + kit.px(20)
        tags.add_widget(kit.framed(tag, color=panels.GOLD))
        tags.add_widget(kit.line("" if card["level"] is None else "Lv {}".format(card["level"]), panels.META, panels.DIM,
                                 height=kit.base * panels.META * 1.7))
        right.add_widget(tags)
        if card["price"]:
            right.add_widget(kit.line(t(PRICE_LABEL), panels.TICK, panels.DIM, height=kit.base * panels.META * 1.4))
            right.add_widget(kit.line(card["price"], panels.BODY, height=kit.base * panels.NAME * 1.4))
        right.add_widget(Widget())
        head.add_widget(right)
        return head

    def set_face(self, npc_id, path, waiting=False):
        holder, kit = self.faces.get(npc_id), self.kit
        if holder is None:
            return              # 描いている間に画面が開き直され、その人のカードが無い
        from kivy.uix.widget import Widget
        face = panels.image(path, holder.size, nearest=False) if path and panels.has_image(path) else None
        if face is None:
            inner = Widget()
            if waiting:                 # 描いている間だけ文を出す（2行なので、1行に切る `line` の設定を外す）
                inner = kit.line(t(DRAWING_TEXT), panels.TICK, panels.DIM, halign="center", height=holder.height)
                inner.shorten = False
            face = kit.framed(inner, color=panels.FAINT)
        holder.clear_widgets()
        holder.add_widget(face)

    def row(self, label, text, note=""):
        """項目名の枠と、折り返す値。`note` は緑で添える。"""
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.gridlayout import GridLayout
        kit = self.kit
        height = kit.base * panels.META * 1.6
        # 項目名の枠は上に寄せる（値が何行になっても1行目に並ぶ）
        row = GridLayout(cols=2, size_hint_y=None, spacing=(kit.px(12), 0))
        row.bind(minimum_height=row.setter("height"))
        holder = AnchorLayout(anchor_y="top", size_hint_x=None, width=self.chip_width)
        holder.add_widget(kit.chip(label, self.chip_width, height))
        row.add_widget(holder)
        if note:
            value = kit.label(panels.markup([(text + "  ", panels.TEXT), (note, GOOD)]), panels.META, use_markup=True)
        else:
            value = panels.kinsoku(kit.label(text, panels.META))
        row.add_widget(value)
        return row

    def foot(self, card):
        """「話をする」「帰ってもらう」。雇っている人には押せるものを出さない。"""
        from kivy.uix.boxlayout import BoxLayout
        kit = self.kit
        foot = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * 2.8, spacing=kit.px(12))
        if card["hired"]:
            foot.add_widget(kit.line(t(HIRED_TEXT), panels.BODY, panels.GOLD, halign="center", height=kit.base * 2.8))
            return foot
        npc_id, sure = card["id"], {"asked": False}

        def dismiss(widget):
            if sure["asked"]:
                self.leave(self.on_dismiss_person, npc_id)
                return
            sure["asked"] = True
            widget.text, widget.color = t(SURE_LABEL), BAD
            widget.font_size = kit.base * panels.META
        talk = self.button(t(TALK_LABEL), panels.TEXT, panels.LINE, lambda _w: self.leave(self.on_talk, npc_id))
        away = self.button(t(outlaws.DISMISS_LABEL), panels.DIM, panels.FAINT, dismiss)
        talk.size_hint_x, away.size_hint_x = 0.55, 0.45
        foot.add_widget(talk)
        foot.add_widget(away)
        return foot
