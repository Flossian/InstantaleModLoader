# -*- coding: utf-8 -*-
"""手帳・問い詰め・事件簿の画面を描く（Kivy）。中身は `view.build` が組んだものをそのまま描く。

部品はローダの `panels`（`339_` の勢力と情勢、`349_` の募集と同じ作り）。
画面は3つの形を持つ。

- 手帳: 左に容疑者の札（聞いた供述と崩れた供述）、右に手に入れた話と行き先
- 問い詰め: 左に相手の供述、右に手持ちの話。話を選んでから供述を押すと突きつける
- 事件簿: ギルドの信用の段と、決着した事件の札

突きつけた結果は入口（`on_present`）が返す新しい中身で描き直す。None が返れば閉じる（決着した）。
"""
import os

from instantale_modloader import panels, ui

from . import view as view_mod

TITLE = "捜査手帳"
TAB_NAMES = ((view_mod.NOTEBOOK, "手帳"), (view_mod.CASEBOOK, "事件簿"))

#: 崩した供述の本数（0〜3）の色。2本で告発でき、3本で自白する。
BROKEN_COLORS = ((0.55, 0.55, 0.55, 1), (0.91, 0.659, 0.282, 1), (0.93, 0.47, 0.25, 1),
                 (0.886, 0.329, 0.282, 1))
GOOD = (0.588, 0.804, 0.471, 1)
CAUTION = (0.91, 0.659, 0.282, 1)
BAD = (0.886, 0.329, 0.282, 1)
PICKED = (0.99, 0.86, 0.45, 1)
PICKED_FILL = (0.16, 0.14, 0.08, 1)
FLASH_COLORS = {"broken": GOOD, "miss": CAUTION, "void": panels.DIM}
FACE = 56

EMPTY_CARDS = "まだ何も聞けていない。"
EMPTY_LEADS = "いま話を聞ける相手は居ない。"
EMPTY_RECORDS = "まだ決着した事件は無い。"
NOT_HEARD = "まだ話を聞いていない"
NO_CASE = "いまは調べている事件は無い。"
HIDDEN_TRUTH = "真相はまだ聞こえてこない"

_CLASSES = {}


def _row_class():
    """押せる行（`ButtonBehavior` を足した縦の入れ物）。Kivy はゲームの中でだけ読む。"""
    if "row" not in _CLASSES:
        from kivy.uix.behaviors import ButtonBehavior
        from kivy.uix.boxlayout import BoxLayout

        class PressRow(ButtonBehavior, BoxLayout):
            pass

        _CLASSES["row"] = PressRow
    return _CLASSES["row"]


def _pressable(kit, on_press, color=panels.LINE, fill=None, padding=12, spacing=4):
    row = _row_class()(orientation="vertical", size_hint_y=None, padding=kit.px(padding),
                       spacing=kit.px(spacing))
    row.bind(minimum_height=row.setter("height"))
    row.bind(on_release=lambda *_args: on_press())
    return kit.framed(row, color=color, fill=fill)


def _face(kit, path):
    from kivy.uix.image import Image
    if not (isinstance(path, str) and path and os.path.isfile(path)):
        return None
    try:
        picture = Image(source=path, fit_mode="contain")
    except Exception:
        picture = Image(source=path, allow_stretch=True, keep_ratio=True)
    picture.size_hint = (None, None)
    picture.size = (kit.px(FACE), kit.px(FACE))
    return picture


def _money(amount):
    return ui.rewrite_coins("{}ゴールド".format(ui.money(amount)))


def subtitle_of(model):
    pieces = []
    if model.get("active"):
        pieces.append(("{}の件".format(model.get("noun", "")), panels.TEXT))
        left = model.get("days_left")
        if left is not None:
            pieces.append(("　｜　次に犯人が動くまで ", None))
            pieces.append(("あと{}日".format(max(0, left)), BAD if left <= 2 else CAUTION if left <= 5 else panels.TEXT))
        if model.get("strikes"):
            pieces.append(("　｜　重ねられた事件 ", None))
            pieces.append(("{}件".format(model["strikes"]), BAD))
        pieces.append(("　｜　", None))
    pieces.append(("ギルドの信用 ", None))
    pieces.append((model["rank"]["name"], panels.TEXT))
    return pieces


def open_window(app, model, *, on_present=None, on_dismiss=None, write=None):
    """画面を開いて返す。`on_present(card_id, npc_id, slot)` は突きつけた後の中身を返す。"""
    box = {"model": model, "tab": model.get("tab"), "picked": None, "host": None, "view": None}

    def suspect_head(kit, data):
        count = min(3, int(data.get("broken", 0)))
        head = kit.head(data["name"], sub=data.get("tell", ""), sub_scale=panels.META,
                        badge=("{} / 3".format(count), BROKEN_COLORS[count]), caption="崩した供述")
        face = _face(kit, data.get("face"))
        if face is None:
            return head
        from kivy.uix.boxlayout import BoxLayout
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(FACE), spacing=kit.px(12))
        row.add_widget(face)
        head.pos_hint = {"center_y": 0.5}
        row.add_widget(head)
        return row

    def statement_block(kit, entry):
        """供述1本。崩れた供述は薄くして、言い直しを色の帯で添える。"""
        block = kit.stack(spacing=2)
        block.add_widget(kit.label(entry["label"], panels.TICK, panels.DIM))
        if entry["broken"]:
            block.add_widget(kit.label("[s]{}[/s]".format(panels.markup([(entry["text"], None)])),
                                       panels.BODY, panels.FAINT, use_markup=True))
            block.add_widget(kit.barred(kit.label(entry["retort"], panels.META, GOOD), GOOD))
        else:
            block.add_widget(kit.label("「{}」".format(entry["text"])))
        return block

    def suspect_card(kit, data):
        card = kit.card()
        card.add_widget(suspect_head(kit, data))
        if data.get("place"):
            card.add_widget(kit.labeled("居場所", data["place"]))
        if not data["heard"]:
            card.add_widget(kit.label(NOT_HEARD, panels.META, panels.FAINT))
        for entry in data["statements"]:
            card.add_widget(statement_block(kit, entry))
        if data["silent"]:
            card.add_widget(kit.barred(kit.label("口を閉ざしている　あと{}日".format(data["silent_days"]),
                                                 panels.META, BAD), BAD, width=4))
        elif data["alarm"]:
            card.add_widget(kit.meter(data["alarm"] / float(data["alarm_limit"]), CAUTION,
                                      left="警戒", right="{} / {}".format(data["alarm"], data["alarm_limit"])))
        return card

    def card_block(kit, data, into):
        into.add_widget(kit.label(data["source"], panels.TICK, GOOD if data["used"] else panels.DIM))
        into.add_widget(kit.label(data["text"], panels.BODY, panels.DIM if data["used"] else panels.TEXT))
        return into

    def notebook(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(10))
        if data.get("premise"):
            body.add_widget(kit.barred(kit.label(data["premise"]), panels.QUOTE))
        columns = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        people = kit.column()
        for row in data["suspects"]:
            people.add_widget(suspect_card(kit, row))
        left = kit.scroller(people)
        left.size_hint_x = 0.6
        right = BoxLayout(orientation="vertical", spacing=kit.px(14), size_hint_x=0.4)
        cards = [kit.barred(card_block(kit, row, kit.stack(spacing=2)), GOOD if row["used"] else panels.QUOTE)
                 for row in data["cards"]]
        held = kit.section("手に入れた話　{}".format(len(cards)) if cards else "手に入れた話", cards, EMPTY_CARDS)
        held.size_hint_y = 0.62
        leads = [kit.label(name) for name in data["leads"]]
        if data.get("accuse_at"):
            leads.append(kit.labeled("告発", "{}　崩した供述 {} 本から".format(data["accuse_at"], data["accuse_need"])))
        if data.get("pending"):
            leads.append(kit.label("書き取りの途中　残り {}".format(data["pending"]), panels.TICK, panels.FAINT))
        where = kit.section("話を聞ける先", leads, EMPTY_LEADS)
        where.size_hint_y = 0.38
        right.add_widget(held)
        right.add_widget(where)
        columns.add_widget(left)
        columns.add_widget(right)
        body.add_widget(columns)
        return body

    def press_card(card_id):
        box["picked"] = None if box["picked"] == card_id else card_id
        render()

    def press_statement(npc_id, slot):
        if box["picked"] is None or on_present is None:
            return
        card_id, box["picked"] = box["picked"], None
        fresh = on_present(card_id, npc_id, slot)
        if fresh is None:
            if box["view"] is not None:
                box["view"].dismiss()
            return
        box["model"] = fresh
        render()

    def confront(kit, data, target):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(10))
        flash = data.get("flash")
        if flash:
            color = FLASH_COLORS.get(flash["result"], panels.DIM)
            words = kit.stack(spacing=3)
            words.add_widget(kit.label(flash["head"], panels.NAME, color))
            if flash.get("retort"):
                words.add_widget(kit.label("{}「{}」".format(flash.get("name", ""), flash["retort"])))
            if flash.get("gained"):
                words.add_widget(kit.labeled("新しい話", flash["gained"], GOOD))
            if flash.get("silenced"):
                words.add_widget(kit.label("警戒して口を閉ざした", panels.META, BAD))
            body.add_widget(kit.barred(words, color, width=4))
        columns = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        ready = box["picked"] is not None
        person = kit.column()
        person.add_widget(suspect_head(kit, target))
        for entry in target["statements"]:
            if entry["broken"]:
                person.add_widget(kit.framed(_padded(kit, statement_block(kit, entry)), color=panels.FAINT))
                continue
            row = _pressable(kit, lambda slot=entry["slot"]: press_statement(target["id"], slot),
                             color=PICKED if ready else panels.FAINT)
            row.add_widget(statement_block(kit, entry))
            person.add_widget(row)
        if target["silent"]:
            person.add_widget(kit.barred(kit.label("口を閉ざしている　あと{}日".format(target["silent_days"]),
                                                   panels.META, BAD), BAD, width=4))
        elif target["alarm"]:
            person.add_widget(kit.meter(target["alarm"] / float(target["alarm_limit"]), CAUTION, left="警戒",
                                        right="{} / {}".format(target["alarm"], target["alarm_limit"])))
        left = kit.scroller(person)
        left.size_hint_x = 0.55
        rows = []
        for card in data["cards"]:
            on = box["picked"] == card["id"]
            row = _pressable(kit, lambda card_id=card["id"]: press_card(card_id),
                             color=PICKED if on else panels.LINE, fill=PICKED_FILL if on else None,
                             padding=10, spacing=2)
            rows.append(card_block(kit, card, row))
        right = kit.section("突きつける話", rows, EMPTY_CARDS)
        right.size_hint_x = 0.45
        columns.add_widget(left)
        columns.add_widget(right)
        body.add_widget(columns)
        return body

    def record_card(kit, data):
        card = kit.card()
        color = GOOD if data["solved"] else BAD if data["word"] == "誤認" else panels.DIM
        card.add_widget(kit.head("{}の件".format(data["noun"]), sub=data.get("town", ""), sub_scale=panels.META,
                                 badge=(data["word"], color)))
        if data.get("premise"):
            card.add_widget(kit.barred(kit.label(data["premise"], panels.META, panels.DIM), panels.QUOTE))
        pieces = []
        if data.get("ago") is not None:
            pieces.append(("{}日前".format(data["ago"]), panels.DIM))
        if data.get("how"):
            pieces.append(("　{}".format(data["how"]), panels.DIM))
        if data.get("reward"):
            pieces.append(("　報酬 {}".format(_money(data["reward"])), None))
        if data.get("trust"):
            pieces.append(("　信用 {:+d}".format(data["trust"]), GOOD if data["trust"] > 0 else BAD))
        if data.get("strikes"):
            pieces.append(("　重ねられた事件 {}件".format(data["strikes"]), BAD))
        if pieces:
            card.add_widget(kit.label(panels.markup(pieces), panels.META, use_markup=True))
        for suspect in data["suspects"]:
            parts = [(suspect["name"], BAD if suspect["culprit"] else None),
                     ("　{}".format(suspect["tell"]), panels.DIM),
                     ("　崩した供述 {}".format(suspect["broken"]), BROKEN_COLORS[min(3, suspect["broken"])])]
            if suspect["accused"]:
                parts.append(("　告発した", panels.TEXT))
            if suspect["culprit"]:
                parts.append(("　下手人", BAD))
            card.add_widget(kit.label(panels.markup(parts), panels.META, use_markup=True))
        if not data["revealed"]:
            card.add_widget(kit.label(HIDDEN_TRUTH, panels.TICK, panels.FAINT))
        return card

    def casebook(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(12))
        rank = data["rank"]
        top = kit.card()
        tally = data["tally"]
        note = "次の段まで {}".format(rank["next"]) if rank.get("next") is not None else ""
        top.add_widget(kit.head("ギルドの信用", sub=note, sub_scale=panels.META,
                                badge=(rank["name"], GOOD), caption="報酬 ×{:g}".format(rank["rate"])))
        top.add_widget(kit.gauge(data["ranks"], rank["index"], GOOD, lit=lambda i: i <= rank["index"]))
        top.add_widget(kit.label(panels.markup([("解決 {}".format(tally["solved"]), GOOD),
                                                ("　誤認 {}".format(tally["mistaken"]), BAD),
                                                ("　打ち切り {}".format(tally["abandoned"]), panels.DIM)]),
                                 panels.META, use_markup=True))
        body.add_widget(top)
        if data["records"]:
            body.add_widget(kit.flowing([record_card(kit, row) for row in data["records"]]))
        else:
            from kivy.uix.widget import Widget
            body.add_widget(kit.label(EMPTY_RECORDS, panels.META, panels.DIM))
            body.add_widget(Widget())
        return body

    def tabs(kit):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * 2.1, spacing=kit.px(8))
        for key, name in TAB_NAMES:
            on = box["tab"] == key
            tab = _pressable(kit, lambda key=key: pick_tab(key), color=panels.LINE if on else panels.FAINT,
                             padding=6)
            tab.size_hint = (None, 1)
            tab.width = kit.base * 6
            tab.add_widget(kit.label(name, panels.BODY, panels.TEXT if on else panels.DIM, halign="center"))
            row.add_widget(tab)
        row.add_widget(Widget())
        return row

    def pick_tab(key):
        if box["tab"] != key:
            box["tab"] = key
            render()

    def render():
        from kivy.uix.widget import Widget
        host, kit, data = box["host"], box["kit"], box["model"]
        host.clear_widgets()
        target = None
        if data.get("active") and data.get("confront"):
            target = next((row for row in data["suspects"] if row["id"] == data["confront"]), None)
        if target is not None:
            host.add_widget(confront(kit, data, target))
            return
        host.add_widget(tabs(kit))
        if box["tab"] == view_mod.CASEBOOK:
            host.add_widget(casebook(kit, data))
        elif data.get("active"):
            host.add_widget(notebook(kit, data))
        else:
            host.add_widget(kit.label(NO_CASE, panels.BODY, panels.DIM))
            host.add_widget(Widget())

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        box["kit"] = kit
        box["host"] = BoxLayout(orientation="vertical", spacing=kit.px(10))
        render()
        return box["host"]

    box["view"] = panels.open_window(
        app, TITLE, build, subtitle=subtitle_of(model), subtitle_inline=True, on_dismiss=on_dismiss,
        log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
    return box["view"]


def _padded(kit, content, padding=12):
    from kivy.uix.boxlayout import BoxLayout
    wrap = BoxLayout(orientation="vertical", size_hint_y=None, padding=kit.px(padding))
    wrap.bind(minimum_height=wrap.setter("height"))
    wrap.add_widget(content)
    return wrap
