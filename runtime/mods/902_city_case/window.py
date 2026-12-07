# -*- coding: utf-8 -*-
"""手帳・問い詰め・事件簿の画面を描く（Kivy）。中身は `view.build` が組んだものをそのまま描く。

部品はローダの `panels`（`339_` の勢力と情勢、`349_` の募集と同じ作り）。
画面は4つの形を持つ。

- 手帳: 左に容疑者の札（聞いた供述と崩れた供述）、右に手に入れた話と行き先
- あの晩: 左に容疑者の言い分（どの刻にどの施設に居たか）と施設の主の言う刻ごとの人数の表、右に食い違いと行き先
- 問い詰め: 左に相手の供述、右に手持ちの話。話を選んでから供述を押すと突きつける
- 事件簿: ギルドの信用の段と、決着した事件の札

突きつけた結果は入口（`on_present`）が返す新しい中身で描き直す。None が返れば閉じる（決着した）。
"""
import os

from instantale_modloader import panels, ui

from . import view as view_mod

TITLE = "捜査手帳"
TAB_NAMES = ((view_mod.NOTEBOOK, "手帳"), (view_mod.NIGHT, "あの晩"), (view_mod.CASEBOOK, "事件簿"))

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
#: 「あの晩」の表で、施設ごとに塗り分ける色（挙がった順）。
VENUE_FILLS = ((0.227, 0.376, 0.541, 1), (0.502, 0.384, 0.204, 1), (0.286, 0.447, 0.329, 1),
               (0.447, 0.286, 0.447, 1))
#: 「あの晩」の表の、名前の列の幅（残りを刻の数で等分する）。
NIGHT_NAME_WIDTH = 0.28

EMPTY_CARDS = "まだ何も聞けていない。"
EMPTY_LEADS = "いま話を聞ける相手は居ない。"
EMPTY_RECORDS = "まだ決着した事件は無い。"
NOT_HEARD = "まだ話を聞いていない"
NO_CASE = "いまは調べている事件は無い。"
HIDDEN_TRUTH = "真相はまだ聞こえてこない"
NIGHT_HEAD = "容疑者の言い分"
NIGHT_CRIME = "事件のあった刻"
NIGHT_UNSAID = "言っていない"
NIGHT_OWNERS = "施設の主の話　その刻に居た客の数"
NIGHT_NOT_ASKED = "まだ聞いていない"
NIGHT_NOBODY = "誰も居なかった"
CLASH_BODY = "居たと言う者は {claimed}人。主は {said}人だったと言う。"
CLASH_HINTS = ("誰かが、居なかった場所に居たと言っている。",
               "互いに相手を見たと言う者どうしは、話が合っている。",
               "嘘だと思う者に、主の話を突きつける。")
EMPTY_CLASHES = "いまのところ、食い違いは無い。"
TICK_NOTE = "話を聞く・問い詰めるたびに 1刻。{per_day}刻で日が替わる。"
DAY_PASSED_NOTE = "日が替わった"
PRESENT_NOTE = "突きつけると 1刻 過ぎる。的外れでも過ぎる。"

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
        if model.get("strikes"):
            pieces.append(("　｜　重ねられた事件 ", None))
            pieces.append(("{}件".format(model["strikes"]), BAD))
        pieces.append(("　｜　", None))
    pieces.append(("ギルドの信用 ", None))
    pieces.append((model["rank"]["name"], panels.TEXT))
    return pieces


def clock_pieces(model):
    """期限と今日の残りの刻。突きつけるたびに変わるので、見出しではなく中身の側に出す。"""
    pieces = []
    left = model.get("days_left")
    if left is not None:
        pieces.append(("次に犯人が動くまで ", panels.DIM))
        pieces.append(("あと{}日".format(max(0, left)), BAD if left <= 0 else CAUTION if left <= 1 else panels.TEXT))
        pieces.append(("　｜　", panels.DIM))
    ticks, per_day = model.get("ticks_left", 0), model.get("ticks_per_day", 0)
    pieces.append(("今日の残り ", panels.DIM))
    pieces.append(("□" * (per_day - ticks), panels.FAINT))
    pieces.append(("■" * ticks, CAUTION))
    pieces.append((" {}刻".format(ticks), panels.TEXT))
    return pieces


def open_window(app, model, *, on_present=None, on_dismiss=None, write=None):
    """画面を開いて返す。`on_present(card_id, npc_id, slot)` は突きつけた後の中身を返す。"""
    box = {"model": model, "tab": model.get("tab"), "picked": None, "host": None, "view": None}

    def suspect_head(kit, data):
        count = min(3, int(data.get("broken", 0)))
        # 名前の行には名前と枠だけを置き、特徴は下の行で折り返す
        # （同じ行に並べると、特徴が長いときに枠が札の右へはみ出す）
        head = kit.stack(spacing=2)
        head.add_widget(kit.head(data["name"], badge=("{} / 3".format(count), BROKEN_COLORS[count]),
                                 caption="崩した供述"))
        if data.get("tell"):
            head.add_widget(kit.label(data["tell"], panels.META, panels.DIM))
        face = _face(kit, data.get("face"))
        if face is None:
            return head
        from kivy.uix.boxlayout import BoxLayout
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(FACE), spacing=kit.px(12))
        head.bind(height=lambda _w, value: setattr(row, "height", max(kit.px(FACE), value)))
        face.pos_hint = {"top": 1}
        head.pos_hint = {"top": 1}
        row.add_widget(face)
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

    def where_section(kit, data):
        """話を聞ける先（手帳と「あの晩」の両方に出す）。"""
        leads = [kit.label(name) for name in data["leads"]]
        if data.get("accuse_at"):
            leads.append(kit.labeled("告発", "{}　崩した供述 {} 本から".format(data["accuse_at"], data["accuse_need"])))
        if data.get("pending"):
            leads.append(kit.label("書き取りの途中　残り {}".format(data["pending"]), panels.TICK, panels.FAINT))
        leads.append(kit.label(TICK_NOTE.format(per_day=data.get("ticks_per_day", 0)), panels.TICK, panels.DIM))
        return kit.section("話を聞ける先", leads, EMPTY_LEADS)

    def night_line(kit, head, cells, height):
        """「あの晩」の表の1行。左に名前の列、右に刻の列（`cells` は刻の数ぶんの部品か、全部をまたぐ1つ）。"""
        from kivy.uix.boxlayout import BoxLayout
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(8))
        head.size_hint_x = NIGHT_NAME_WIDTH
        row.add_widget(head)
        right = BoxLayout(orientation="horizontal", size_hint_x=1 - NIGHT_NAME_WIDTH)
        for cell in cells:
            right.add_widget(cell)
        row.add_widget(right)
        return row

    def night_fit(kit, line, names):
        """名前の列が折り返して伸びたら、行の高さも伸ばす（次の行に重ならないように）。"""
        least = line.height
        names.bind(height=lambda _w, value: setattr(line, "height", max(least, value + kit.px(4))))
        return line

    def night_person(kit, row, bands):
        """容疑者1人の言い分。挙げた施設を、言った刻の列にまたがる帯で出す。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        head = BoxLayout(orientation="horizontal", spacing=kit.px(10))
        face = _face(kit, row.get("face"))
        if face is not None:
            face.pos_hint = {"top": 1}
            head.add_widget(face)
        who = kit.stack(spacing=2)
        who.pos_hint = {"top": 1}
        who.add_widget(kit.label(row["name"], panels.BODY))
        who.add_widget(kit.label(row["tell"], panels.TICK, panels.DIM))
        head.add_widget(who)
        said = BoxLayout(orientation="vertical", spacing=kit.px(4))
        if row["span"] is None:
            said.add_widget(kit.label(NOT_HEARD, panels.META, panels.FAINT))
            said.add_widget(Widget())
            return night_line(kit, head, [said], kit.px(84))
        first, last = row["span"]
        fill = panels.FAINT if row["broken"] else VENUE_FILLS[(row.get("color") or 0) % len(VENUE_FILLS)]
        bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(36))
        for band in range(len(bands)):
            if not first <= band <= last:
                bar.add_widget(kit.label(NIGHT_UNSAID, panels.TICK, panels.FAINT, halign="center"))
                continue
            cell = BoxLayout(orientation="vertical", padding=(kit.px(10), kit.px(6)))
            if band == first:
                name = "[s]{}[/s]".format(panels.markup([(row["place"], None)])) if row["broken"] else row["place"]
                cell.add_widget(kit.label(name, panels.BODY, wrap=False, use_markup=row["broken"]))
            bar.add_widget(kit.framed(cell, color=fill, fill=fill))
        said.add_widget(bar)
        if row["saw"]:
            said.add_widget(kit.label("「{}」".format(row["saw"]), panels.META, panels.FAINT if row["broken"] else panels.DIM))
        said.add_widget(Widget())
        return night_line(kit, head, [said], kit.px(84))

    def night_venue(kit, row, bands):
        """施設1つの、主の言う刻ごとの人数。言い分の人数のほうが多い枠は赤い枠で出す。"""
        from kivy.uix.boxlayout import BoxLayout
        names = kit.stack(spacing=2)
        names.add_widget(kit.label(row["name"], panels.BODY))
        names.add_widget(kit.label(row["source"], panels.TICK, panels.DIM))
        head = kit.barred(names, VENUE_FILLS[row["color"] % len(VENUE_FILLS)], width=6)
        if not row["have"]:
            return night_fit(kit, night_line(kit, head, [kit.label(NIGHT_NOT_ASKED, panels.META, panels.FAINT)],
                                             kit.px(52)), names)
        cells = []
        for band in range(len(bands)):
            said, mine = row["counts"][band], row["claimed"][band]
            pieces = [("{}人".format(said), panels.TEXT)]
            if mine > said:
                pieces.append(("　言い分は {}人".format(mine), BAD))
            elif not said:
                pieces.append(("　{}".format(NIGHT_NOBODY), panels.FAINT))
            cell = BoxLayout(orientation="vertical", padding=(kit.px(10), kit.px(8)))
            cell.add_widget(kit.label(panels.markup(pieces), panels.BODY, wrap=False, use_markup=True))
            cells.append(kit.framed(cell, color=BAD if mine > said else panels.FAINT))
        return night_fit(kit, night_line(kit, head, cells, kit.px(52)), names)

    def night(kit, data):
        """「あの晩」の表。左に言い分と主の話、右に食い違いと話を聞ける先。"""
        from kivy.uix.boxlayout import BoxLayout
        table = data["night"]
        bands = table["bands"]
        body = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        rows = kit.column(spacing=8)
        heads = []
        for index, band in enumerate(bands):
            pieces = [(band, CAUTION if index == table.get("crime") else panels.TEXT)]
            if index == table.get("crime"):
                pieces.append(("　{}".format(NIGHT_CRIME), CAUTION))
            # 折り返さない字は中身の幅になるので、刻の列の幅を取る入れ物に入れる
            cell = BoxLayout(orientation="vertical", padding=(kit.px(10), 0))
            cell.add_widget(kit.label(panels.markup(pieces), panels.BODY, wrap=False, use_markup=True))
            heads.append(cell)
        rows.add_widget(night_line(kit, kit.label(NIGHT_HEAD, panels.TICK, panels.DIM), heads, kit.base * 1.6))
        for row in table["people"]:
            rows.add_widget(night_person(kit, row, bands))
        if table["venues"]:
            rows.add_widget(kit.label(NIGHT_OWNERS, panels.TICK, panels.DIM))
        for row in table["venues"]:
            rows.add_widget(night_venue(kit, row, bands))
        left = kit.scroller(rows)
        left.size_hint_x = 0.68
        right = BoxLayout(orientation="vertical", spacing=kit.px(14), size_hint_x=0.32)
        items = []
        for clash in table["clashes"]:
            words = kit.stack(spacing=2)
            words.add_widget(kit.label("{}の{}".format(clash["band"], clash["place"]), panels.BODY, BAD))
            words.add_widget(kit.label(CLASH_BODY.format(claimed=clash["claimed"], said=clash["said"]), panels.META))
            items.append(kit.barred(words, BAD, width=4))
        if items:
            items += [kit.label(line, panels.TICK, panels.DIM) for line in CLASH_HINTS]
        clashes = kit.section("食い違い　{}".format(len(table["clashes"])) if items else "食い違い", items,
                              EMPTY_CLASHES)
        clashes.size_hint_y = 0.55
        where = where_section(kit, data)
        where.size_hint_y = 0.45
        right.add_widget(clashes)
        right.add_widget(where)
        body.add_widget(left)
        body.add_widget(right)
        return body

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
        where = where_section(kit, data)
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
        body.add_widget(kit.label(panels.markup(clock_pieces(data)), panels.META, use_markup=True))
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
            if flash.get("day_passed"):
                words.add_widget(kit.label(DAY_PASSED_NOTE, panels.META, CAUTION))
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
        person.add_widget(kit.label(PRESENT_NOTE, panels.TICK, panels.DIM))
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
            if key == view_mod.NIGHT and not (box["model"].get("active") and box["model"].get("night")):
                continue
            on = box["tab"] == key
            tab = _pressable(kit, lambda key=key: pick_tab(key), color=panels.LINE if on else panels.FAINT,
                             padding=6)
            tab.size_hint = (None, 1)
            tab.width = kit.base * 6
            tab.add_widget(kit.label(name, panels.BODY, panels.TEXT if on else panels.DIM, halign="center"))
            row.add_widget(tab)
        row.add_widget(Widget())
        if box["model"].get("active"):
            clock = kit.label(panels.markup(clock_pieces(box["model"])), panels.META, wrap=False, use_markup=True)
            clock.pos_hint = {"center_y": 0.5}
            row.add_widget(clock)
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
        elif box["tab"] == view_mod.NIGHT and data.get("active") and data.get("night"):
            host.add_widget(night(kit, data))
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
