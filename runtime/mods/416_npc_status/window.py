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
RELATION, FEELINGS = i18n.mark("関係"), i18n.mark("気持ち")
ABILITIES, SKILLS, GEAR = i18n.mark("能力値"), i18n.mark("スキル"), i18n.mark("装備")
PROFILE, PERSONALITY, HISTORY = i18n.mark("紹介"), i18n.mark("性格"), i18n.mark("経歴")
TRADE = i18n.mark("インベントリ")
MORE, FOLD = i18n.mark("続きを読む"), i18n.mark("折りたたむ")
NO_SKILL, NO_GEAR = i18n.mark("覚えているスキルは無い"), i18n.mark("何も身に着けていない")

SIZE_HINT = (0.92, 0.92)
#: 字の大きさ。左下の欄の字（`Kit.base`）に掛けて、ゲームの本文と同じ大きさ（1080p で 27 px）にする。長い文を読む画面なので。
TEXT_SCALE = 27 / 21
#: 経歴など、長い文の行の高さ（字の高さの何倍か）。
PROSE = 1.25
#: 見出しとボタンの行の高さ（字の大きさの何倍か）。
ROW = 1.55
#: 左の一覧と中央の立ち絵の、画面の中身の幅に対する割合。一覧は字の大きさの何倍かを下回らせない。
MEMBERS, MEMBERS_MIN, PORTRAIT = 0.155, 8, 0.27
GREEN, YELLOW, RED = (0.42, 0.82, 0.54, 1), (0.90, 0.74, 0.34, 1), (0.88, 0.38, 0.34, 1)
SOFT, FRAME = (0.75, 0.75, 0.75, 1), (0.04, 0.04, 0.06, 1)
CHOSEN_FILL, PLAIN_FILL, BUTTON_FILL = (0.13, 0.12, 0.09, 1), (0.03, 0.03, 0.05, 1), (0.18, 0.26, 0.36, 1)


def _hp_color(points):
    ratio = points[0] / points[1]
    return RED if ratio <= 0.3 else YELLOW if ratio <= 0.6 else GREEN


def _member(kit, info, chosen, press):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.widget import Widget
    height = kit.base * 4.4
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
        side.add_widget(kit.meter(info["hp"][0] / info["hp"][1], _hp_color(info["hp"])))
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


def _summary(kit, data):
    card = kit.card(spacing=8)
    if data["hp"] is not None:
        card.add_widget(kit.meter(data["hp"][0] / data["hp"][1], _hp_color(data["hp"]), left=t(HP),
                                  right="{}/{}".format(*data["hp"])))
    card.add_widget(kit.labeled(t(STATUS), data["status"], YELLOW if data["ill"] else GREEN))
    for head, text in ((RELATION, data["relation"]), (FEELINGS, data["feelings"])):
        if text:
            card.add_widget(kit.labeled(t(head), text))
    return card


def _abilities(kit, rows):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.gridlayout import GridLayout
    card = _titled(kit, t(ABILITIES))
    grid = GridLayout(cols=6, size_hint_y=None, height=kit.base * 3.5, spacing=kit.px(8))
    for name, value, bonus in rows:
        cell = panels.fill(BoxLayout(orientation="vertical", padding=(0, kit.px(6))), panels.CHIP_FILL)
        cell.add_widget(kit.line(name, TICK, DIM, halign="center"))
        shown = [(str(value), TEXT)] + ([("({:+})".format(bonus), GREEN if bonus > 0 else RED)] if bonus else [])
        cell.add_widget(kit.line(panels.markup(shown), META if bonus else NAME, halign="center", use_markup=True))
        grid.add_widget(cell)
    card.add_widget(grid)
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


def _cards(kit, data, trade, hold):
    yield _summary(kit, data)
    if data["abilities"]:
        yield _abilities(kit, data["abilities"])
    yield _skills(kit, data["skills"])
    yield _gear(kit, data["gear"], trade)
    for head, text in ((PROFILE, data["profile"]), (PERSONALITY, data["personality"])):
        if text:
            card = _titled(kit, t(head))
            card.add_widget(_prose(kit, text))
            yield card
    if data["history"]:
        yield _history(kit, data["history"], hold)


def open_window(app, ids, chosen, read, *, on_dismiss, can_trade, on_trade, log_exc=None):
    """画面を開いて返す。`read(id)` が中身を返す。`can_trade(id)` が真の仲間には「インベントリ」を出し、押すと `on_trade(id)`。"""
    from kivy.uix.boxlayout import BoxLayout
    state = {"id": None}

    def fill(kit, body, npc_id):
        """選んだ仲間の中身で `body` を作り直す。"""
        data = read(npc_id)
        state["id"] = npc_id
        body.clear_widgets()
        full = (ui.window_size() or (0, 0))[0] * SIZE_HINT[0]
        members = kit.column(10)
        for one in ids:
            members.add_widget(_member(kit, sheet.card(app, one), one == npc_id, lambda one=one: choose(kit, body, one)))
        left = kit.scroller(members)
        left.size_hint_x, left.width = None, max(full * MEMBERS, kit.base * MEMBERS_MIN)
        body.add_widget(left)
        picture = panels.image(data["portrait"], nearest=False) if data["portrait"] else None
        if picture is not None:
            frame = kit.framed(BoxLayout(size_hint_x=None, width=full * PORTRAIT, padding=kit.px(8)), fill=FRAME)
            frame.add_widget(picture)
            body.add_widget(frame)
        column = kit.column(12)
        column.padding = (0, 0, kit.px(16), 0)      # 右はスクロールの棒のぶん
        view = kit.scroller(column)
        for card in _cards(kit, data, (lambda: on_trade(npc_id)) if can_trade(npc_id) else None, lambda: _hold(view)):
            column.add_widget(card)
        body.add_widget(view)

    def choose(kit, body, npc_id):
        if npc_id == state["id"]:
            return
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

    return panels.open_window(app, t(TITLE), build, size_hint=SIZE_HINT, on_dismiss=on_dismiss, log_exc=log_exc)
