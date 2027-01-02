# -*- coding: utf-8 -*-
"""ステータスの画面を描く。左に仲間の一覧、中央に立ち絵、右に項目の札（スクロールする）。

Kivy は関数の中で import する（TECH.md §3.3.17）。
"""
from instantale_modloader import i18n, panels, ui
from instantale_modloader.panels import BODY, DIM, FAINT, GOLD, META, NAME, TEXT, TICK

from . import sheet

t = i18n.translator(__file__)

TITLE = i18n.mark("仲間のステータス")
HP, STATUS = i18n.mark("体力"), i18n.mark("状態")
LEVEL, EXP = i18n.mark("レベル"), i18n.mark("経験値")
JOB, AGE = i18n.mark("職業"), i18n.mark("年齢")
RELATION, FEELINGS = i18n.mark("関係"), i18n.mark("気持ち")
ABILITIES, SKILLS, GEAR = i18n.mark("能力値"), i18n.mark("スキル"), i18n.mark("装備")
PROFILE, PERSONALITY, HISTORY = i18n.mark("紹介"), i18n.mark("性格"), i18n.mark("経歴")
LOOK, SPEECH = i18n.mark("外見"), i18n.mark("口調")
TRADE = i18n.mark("インベントリ")
OUTFIT, USUAL = i18n.mark("衣装"), i18n.mark("いつもの服")
COVERED = i18n.mark("戦闘服を着ている間は選べない")
MORE, FOLD = i18n.mark("続きを読む"), i18n.mark("折りたたむ")
NO_SKILL, NO_GEAR = i18n.mark("覚えているスキルは無い"), i18n.mark("何も身に着けていない")

SIZE_HINT = (0.92, 0.92)
#: 字の大きさ。左下の欄の字（`Kit.base`）に掛けて、ゲームの本文と同じ大きさ（1080p で 27 px）にする。長い文を読む画面なので。
TEXT_SCALE = 27 / 21
#: 経歴など、長い文の行の高さ（字の高さの何倍か）。
PROSE = 1.25
#: 見出しとボタンの行の高さ（字の大きさの何倍か）。
ROW = 1.55
#: 衣装を選ぶ段の高さ（字の大きさの何倍か）。
PICKER = 1.7
#: 1行に並べる項目の間。
INLINE_GAP = "　　"
#: 経験値の棒の最も短い長さ（字の大きさの何倍か）。
BAR_MIN = 3
#: 左の一覧と中央の立ち絵の、画面の中身の幅に対する割合。一覧は字の大きさの何倍かを下回らせない。
MEMBERS, MEMBERS_MIN, PORTRAIT = 0.155, 8, 0.27
GREEN, YELLOW, RED = (0.42, 0.82, 0.54, 1), (0.90, 0.74, 0.34, 1), (0.88, 0.38, 0.34, 1)
SOFT, FRAME = (0.75, 0.75, 0.75, 1), (0.04, 0.04, 0.06, 1)
CHOSEN_FILL, PLAIN_FILL, BUTTON_FILL = (0.13, 0.12, 0.09, 1), (0.03, 0.03, 0.05, 1), (0.18, 0.26, 0.36, 1)


def _hp_color(points, plain):
    """体力の数の色。減っていれば黄・赤、そうでなければ `plain`。"""
    ratio = points[0] / points[1]
    return RED if ratio <= 0.3 else YELLOW if ratio <= 0.6 else plain


def _member(kit, info, chosen, press):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.widget import Widget
    height = kit.base * 4.9
    row = panels.press_box(orientation="horizontal", size_hint_y=None, height=height, padding=kit.px(8), spacing=kit.px(10))
    kit.framed(row, color=GOLD if chosen else FAINT, fill=CHOSEN_FILL if chosen else PLAIN_FILL)
    picture = panels.image(info["face"], nearest=False) if info["face"] else None
    if picture is not None:
        picture.size_hint_x = 0.42
        row.add_widget(picture)
    side = BoxLayout(orientation="vertical", spacing=kit.px(2))
    side.add_widget(Widget())
    side.add_widget(kit.line(info["name"], BODY, TEXT if chosen else SOFT))
    if info["level"] is not None:
        side.add_widget(kit.line("Lv.{}".format(info["level"]), TICK, DIM))
    if info["hp"] is not None:
        side.add_widget(kit.line("{}/{}".format(*info["hp"]), TICK, _hp_color(info["hp"], DIM)))
    side.add_widget(Widget())
    row.add_widget(side)
    row.bind(on_release=lambda *_a: press())
    return row


def _prose(kit, text, color=TEXT):
    """折り返して読ませる文。句読点や閉じ括弧が行の頭に来ないように組む。"""
    label = kit.label(text, color=color)
    label.line_height = PROSE
    return panels.kinsoku(label)


def _button(kit, text, press):
    """札の中のボタン。幅は字に合わせる。"""
    button = panels.press_box(size_hint=(None, None), height=kit.base * ROW, width=kit.text_width(text, META) + kit.px(36))
    kit.framed(button, fill=BUTTON_FILL)
    button.add_widget(kit.line(text, META, halign="center", height=button.height))
    button.bind(on_release=lambda *_a: press())
    return button


def _titled(kit, title, right=None):
    """見出しつきの札。"""
    from kivy.uix.boxlayout import BoxLayout
    card = kit.card(spacing=8)
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * ROW)
    row.add_widget(kit.line(title, BODY, GOLD, height=row.height))
    if right is not None:
        row.add_widget(right)
    card.add_widget(row)
    return card


def _figures(kit, hp, level, exp):
    """体力・レベル・経験値の1行。経験値は、見出し・棒・数。幅に入らなければ、体力を上の行に分ける。"""
    from kivy.uix.boxlayout import BoxLayout
    height = kit.base * ROW
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(14))

    def item(head, text, color=TEXT):
        return kit.line(kit.labeled(t(head), text, color).text + INLINE_GAP, height=height, use_markup=True, fit=True)

    if level is not None:
        row.add_widget(item(LEVEL, str(level)))
    if exp is not None:
        row.add_widget(kit.line(t(EXP), color=DIM, height=height, fit=True))
        bar = kit.meter(exp[0] / exp[1], GOLD)
        bar.pos_hint = {"center_y": 0.5}
        row.add_widget(bar)
        row.add_widget(kit.line("{}/{}".format(*exp), height=height, fit=True))
    if hp is None:
        return row
    points = item(HP, "{}/{}".format(*hp), _hp_color(hp, TEXT))
    if not row.children:
        return points
    box = kit.stack(spacing=8)
    box.add_widget(row)
    need = points.width + sum(one.width if one.size_hint_x is None else kit.base * BAR_MIN for one in row.children) \
        + row.spacing * len(row.children)

    def place(_box, width):
        into = row if width >= need else box
        if points.parent is not into:
            if points.parent is not None:
                points.parent.remove_widget(points)
            into.add_widget(points, index=len(into.children))

    box.bind(width=place)
    place(box, box.width)
    return box


def _inline(kit, rows):
    """`[(見出し, 中身, 色)]` を1行に並べる。幅に入らなければ、先頭の項目の後で改行する（長くなるのは先頭の状態だけ）。"""
    parts = [kit.labeled(head, text, color).text for head, text, color in rows if text]
    joined, split = INLINE_GAP.join(parts), "\n".join([parts[0], INLINE_GAP.join(parts[1:])])
    label, need = kit.label(joined, use_markup=True), kit.text_width(joined, use_markup=True)
    if len(parts) > 1:
        label.bind(width=lambda w, width: setattr(w, "text", joined if need <= width else split))
    return label


def summary(kit, data):
    """体力・レベル・状態・関係などの札。カードのメニュー（`menu.py`）も使う。無い項目は出さない。"""
    card = kit.card(spacing=8)
    if any(data[key] is not None for key in ("hp", "level", "exp")):
        card.add_widget(_figures(kit, data["hp"], data["level"], data["exp"]))
    card.add_widget(_inline(kit, ((t(STATUS), data["status"], YELLOW if data["ill"] else GREEN),
                                  (t(JOB), data["job"], TEXT), (t(AGE), data["age"], TEXT))))
    for head, text in ((RELATION, data["relation"]), (FEELINGS, data["feelings"])):
        if text:
            card.add_widget(kit.labeled(t(head), text))
    return card


def _chips(kit, rows, cols):
    """`[(名前, 値, 補正, 説明)]` を横に並べたマス。説明があれば、マウスを乗せている間だけ出す。"""
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.gridlayout import GridLayout
    grid = GridLayout(cols=cols, size_hint_y=None, height=kit.base * 3.5, spacing=kit.px(8))
    for name, value, bonus, note in rows:
        cell = panels.fill(BoxLayout(orientation="vertical", padding=(0, kit.px(6))), panels.CHIP_FILL)
        cell.add_widget(kit.line(name, TICK, DIM, halign="center"))
        shown = [(str(value), TEXT)] + ([("({:+})".format(bonus), GREEN if bonus > 0 else RED)] if bonus else [])
        cell.add_widget(kit.line(panels.markup(shown), META if bonus else NAME, halign="center", use_markup=True))
        if note:
            panels.hover_tip(kit, cell, lambda note=note: panels.markup([(note, None)]))
        grid.add_widget(cell)
    return grid


def _abilities(kit, rows, powers):
    card = _titled(kit, t(ABILITIES))
    abilities = [(name, value, bonus, "") for name, value, bonus in rows]
    for cells, cols in ((abilities, 6), ([(name, value, 0, note) for name, value, note in powers], 3)):
        if cells:
            card.add_widget(_chips(kit, cells, cols))
    return card


def _skills(kit, rows):
    from kivy.uix.boxlayout import BoxLayout
    card = _titled(kit, t(SKILLS))
    for name, note, text in rows:
        one = kit.stack(spacing=2)
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * ROW, spacing=kit.px(8))
        row.add_widget(kit.line(name, height=row.height))
        if note:
            row.add_widget(kit.line(note, META, YELLOW, height=row.height, fit=True))
        one.add_widget(row)
        if text:
            one.add_widget(_prose(kit, text, SOFT))
        card.add_widget(one)
    if not rows:
        card.add_widget(kit.label(t(NO_SKILL), META, DIM))
    return card


def _gear(kit, rows, trade):
    from kivy.uix.boxlayout import BoxLayout
    card = _titled(kit, t(GEAR), None if trade is None else _button(kit, t(TRADE), trade))
    # 品の絵は 32 ドットなので、ドットの幅が揃うように 32 の倍数で出す
    height, chip = 32 * max(1, round(kit.base * 2.8 / 32)), max([kit.text_width(row["slot"], META) for row in rows] or [0]) + kit.px(24)
    for info in rows:
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(14))
        tag = kit.chip(info["slot"], chip, kit.base * 1.45)
        tag.pos_hint = {"center_y": 0.5}
        row.add_widget(tag)
        row.add_widget(panels.item_box(info["image"], info["rarity"], (height, height)))
        row.add_widget(kit.line(info["name"], height=height))
        if info["power"]:
            row.add_widget(kit.line(info["power"], META, DIM, height=height, fit=True))
        card.add_widget(row)
    if not rows:
        card.add_widget(kit.label(t(NO_GEAR), META, DIM))
    return card


def _record(kit, when, text, hold):
    """経歴の1件。内容が長ければ書き出しだけを出し、押すと開け閉めする。"""
    from kivy.uix.boxlayout import BoxLayout
    short = sheet.opening(text)
    if short == text:
        one = kit.stack(spacing=2)
        if when:
            one.add_widget(kit.line(when, META, DIM))
        one.add_widget(_prose(kit, text))
        return one
    one = panels.press_box(orientation="vertical", size_hint_y=None, spacing=kit.px(2))
    one.bind(minimum_height=one.setter("height"))
    state = {"open": False}

    def show():
        one.clear_widgets()
        head = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * META * 1.5)
        head.add_widget(kit.line(when, META, DIM))
        head.add_widget(kit.line(t(FOLD) if state["open"] else t(MORE), META, YELLOW, fit=True))
        one.add_widget(head)
        one.add_widget(_prose(kit, text if state["open"] else short))

    def press(*_a):
        hold()
        state["open"] = not state["open"]
        show()

    one.bind(on_release=press)
    show()
    return one


def _history(kit, rows, hold):
    """経歴の札。`hold()` は、開け閉めで高さが変わる間、見ている位置を保つ。"""
    card = _titled(kit, t(HISTORY))
    for when, text in rows:
        card.add_widget(_record(kit, when, text, hold))
    return card


def _hold(view):
    """`view`（スクロール）の中身の高さが変わっても、上端からの位置を保つ。配置が落ち着くまでの間だけ。"""
    from kivy.clock import Clock
    content = view.children[0]
    above = (1 - view.scroll_y) * max(0, content.height - view.height)

    def keep(*_a):
        room = content.height - view.height
        view.scroll_y = 1 - min(above / room, 1) if room > 0 else 1

    content.bind(height=keep)
    Clock.schedule_once(lambda _dt: content.unbind(height=keep), 0.5)


def picker(kit, look, wear, frame=False):
    """衣装を選ぶ段。左右の矢印で前後の衣装に替える。並びは、いつもの服、置いてある衣装の順。

    衣装の名前にマウスを乗せると、その説明が出る。`frame` を真にすると、絵の上に直に置くときの枠を付ける。
    """
    from kivy.uix.boxlayout import BoxLayout
    height = kit.base * PICKER
    shape = (lambda widget: panels.border(widget)) if frame else (lambda widget: widget)
    if look["covered"]:
        if not frame:
            return kit.label(t(COVERED), META, DIM)
        closed = shape(panels.fill(BoxLayout(size_hint_y=None, height=height), panels.CHIP_FILL))
        closed.add_widget(kit.line(t(COVERED), TICK, DIM, height=height, halign="center"))
        return closed
    names = [None] + look["names"]
    at, shown = names.index(look["worn"]), look["worn"] or t(USUAL)

    def arrow(mark, step):
        button = shape(panels.fill(panels.press_box(size_hint=(None, None), size=(height, height)), panels.CHIP_FILL))
        button.add_widget(kit.line(mark, height=height, halign="center"))
        button.bind(on_release=lambda *_a: wear(names[(at + step) % len(names)]))
        return button

    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(6))
    name = shape(panels.fill(BoxLayout(size_hint_y=None, height=height, padding=(kit.px(6), 0)), panels.CHIP_FILL))
    name.add_widget(kit.line(shown, height=height, halign="center"))

    def tip():
        if look["description"]:
            return panels.markup([(shown + "\n", GOLD), (look["description"], None)])
        # 長い名前は欄の中で省かれるので、説明が無くても名前の全部を出す
        return panels.markup([(shown, None)]) if kit.text_width(shown) > name.width - kit.px(12) else ""

    panels.hover_tip(kit, name, tip)
    for one in (arrow("<", -1), name, arrow(">", 1)):
        row.add_widget(one)
    return row


def _outfit(kit, look, wear):
    """立ち絵の下の、見出しつきの衣装の段。"""
    box = kit.stack(spacing=4)
    box.add_widget(kit.line(t(OUTFIT), META, DIM))
    box.add_widget(picker(kit, look, wear))
    return box


def _cards(kit, data, trade, hold):
    yield summary(kit, data)
    if data["abilities"] or data["powers"]:
        yield _abilities(kit, data["abilities"], data["powers"])
    yield _skills(kit, data["skills"])
    yield _gear(kit, data["gear"], trade)
    for head, text in ((PROFILE, data["profile"]), (LOOK, data["look"]),
                       (PERSONALITY, data["personality"]), (SPEECH, data["speech"])):
        if text:
            card = _titled(kit, t(head))
            card.add_widget(_prose(kit, text))
            yield card
    if data["history"]:
        yield _history(kit, data["history"], hold)


def open_window(app, ids, chosen, read, *, on_dismiss, can_trade, on_trade, on_wear, log_exc=None):
    """画面を開いて返す。`read(id)` が中身を返す。`can_trade(id)` が真の仲間には「インベントリ」を出し、押すと `on_trade(id)`。

    衣装を選ぶと `on_wear(id, 衣装の名前か None)` を呼び、右の項目の札はそのままに、左の顔と中央の立ち絵を描き直す。
    """
    from kivy.uix.boxlayout import BoxLayout
    state = {"id": None, "left": None, "cards": None}

    def fill(kit, body, npc_id):
        """選んだ仲間の中身で `body` を作り直す。同じ仲間なら、右の項目の札は作り直さない。"""
        data = read(npc_id)
        again, state["id"] = npc_id == state["id"], npc_id
        panels.hide_tip()
        body.clear_widgets()
        full = (ui.window_size() or (0, 0))[0] * SIZE_HINT[0]
        members = kit.column(10)
        for one in ids:
            members.add_widget(_member(kit, sheet.card(app, one), one == npc_id, lambda one=one: choose(kit, body, one)))
        left = kit.scroller(members)
        left.size_hint_x, left.width = None, max(full * MEMBERS, kit.base * MEMBERS_MIN)
        if again:
            left.scroll_y = state["left"].scroll_y
        state["left"] = left
        body.add_widget(left)
        picture = panels.image(data["portrait"], nearest=False) if data["portrait"] else None
        if picture is not None:
            frame = kit.framed(BoxLayout(orientation="vertical", size_hint_x=None, width=full * PORTRAIT,
                                         padding=kit.px(8), spacing=kit.px(8)), fill=FRAME)
            frame.add_widget(picture)
            if data["outfit"] is not None:
                frame.add_widget(_outfit(kit, data["outfit"], lambda name: wear(kit, body, npc_id, name)))
            body.add_widget(frame)
        if again:
            body.add_widget(state["cards"])
            return
        column = kit.column(12)
        column.padding = (0, 0, kit.px(16), 0)      # 右はスクロールの棒のぶん
        view = kit.scroller(column)
        view.bind(scroll_y=lambda *_a: panels.hide_tip())
        for card in _cards(kit, data, (lambda: on_trade(npc_id)) if can_trade(npc_id) else None, lambda: _hold(view)):
            column.add_widget(card)
        state["cards"] = view
        body.add_widget(view)

    def choose(kit, body, npc_id):
        if npc_id != state["id"]:
            show(kit, body, npc_id)

    def wear(kit, body, npc_id, name):
        on_wear(npc_id, name)
        show(kit, body, npc_id)

    def show(kit, body, npc_id):
        try:
            fill(kit, body, npc_id)
            panels.settle(body)
        except Exception:
            if log_exc is not None:
                log_exc("cannot show {!r}".format(npc_id))

    def build(kit):
        kit.base *= TEXT_SCALE
        body = BoxLayout(orientation="horizontal", spacing=kit.px(18))
        fill(kit, body, chosen)
        return body

    def closed():
        panels.hide_tip()
        on_dismiss()

    return panels.open_window(app, t(TITLE), build, size_hint=SIZE_HINT, on_dismiss=closed, log_exc=log_exc)
