# -*- coding: utf-8 -*-
"""ライバルとの勝負の画面を描く（Kivy）。中身は `view.build` が組んだものをそのまま描く。

部品はローダの `panels`。左に相手の立ち絵と態度、中に両者の進み具合・
ライバルの次の動き・一言、右に賭けたもの・これまでの勝負・押せる項目を並べる。
ライバルが2人以上なら、立ち絵の上に顔を並べ、押した人の中身に切り替える。
"""
import os

from instantale_modloader import i18n, panels, ui

from . import contest as contests
from . import faces
from . import view as view_mod

t = i18n.translator(__file__)

TITLE = i18n.mark("ライバルとの勝負")
RULE = i18n.mark("依頼を先に{goal}件片付けた方の勝ち")
GOOD = (0.44, 0.75, 0.44, 1)
BAD = (0.86, 0.36, 0.30, 1)
GOLD = panels.GOLD
GOOD_FILL = (0.11, 0.16, 0.12, 1)
BAD_FILL = (0.18, 0.09, 0.085, 1)
#: 立ち絵を枠に敷くとき、縦に余る分のうち上を切る割合（顔が上に在る）。
PORTRAIT_TOP = 0.03

STANCES = (i18n.mark("見下す"), i18n.mark("一目置く"), i18n.mark("認める"), i18n.mark("慕う"))
STANCE_HEAD = i18n.mark("態度")
NO_PORTRAIT = i18n.mark("立ち絵はまだ無い。")
STANCE_NEXT = i18n.mark("勝負に勝つと「{stance}」に変わる")
LEVELS = i18n.mark("レベル {level}　あなたは {player_level}")
HOME = i18n.mark("いま居る街　{area}")
FIGHTING = i18n.mark("勝負中")

NOW_HEAD = i18n.mark("いまの勝負")
OFFER_HEAD = i18n.mark("持ちかけられた勝負")
PAST_HEAD = i18n.mark("前回の勝負")
SINCE = i18n.mark("始めて {days}日")
DONE = i18n.mark("片付けた")
TRYING = i18n.mark("挑んでいる")
LEFT = i18n.mark("あと{count}件")
NEVER = i18n.mark("まだ勝負をしたことが無い。")

MOVE_HEAD = i18n.mark("ライバルの次の動き")
MOVE_QUEST = i18n.mark("挑んでいる依頼　")
MOVE_DIFFICULTY = i18n.mark("難易度 {difficulty}")
MOVE_AREA = i18n.mark("　{area}の掲示板")
MOVE_UNLISTED = i18n.mark("掲示板に無い依頼")
MOVE_CHANCE = i18n.mark("　片付ける見込み　")
PERCENT = i18n.mark("{percent}%")
MOVE_WHEN = i18n.mark("あなたが依頼を1件片付けるか、日を過ごすたびに、1回挑む。")
MOVE_BLOCK = i18n.mark("先にあなたが片付ければ、その1回は空振りになる。")
MOVE_FAIL = i18n.mark("しくじれば進まない。")
MOVE_FAST = i18n.mark("日を過ごさずに{goal}件続けて片付ければ、先に着くのはあなた。")
MOVE_TARGET = i18n.mark("狙っている依頼　")
MOVE_TARGET_DAYS = i18n.mark("　あと{days}日")
MOVE_AWAY = i18n.mark("しくじって怪我を負い、あと{days}日ほど休んでいる。")
MOVE_BEATEN = i18n.mark("怪我を負い、あと{days}日ほど休んでいる。")
MOVE_NONE = i18n.mark("いまは狙っている依頼は無い。")
MOVE_WAIT = i18n.mark("次の勝負を持ちかけてくるのは、早くても{days}日後。")
MOVE_SOON = i18n.mark("次の勝負の話は、{area}のギルドで。")
MOVE_PENDING = i18n.mark("あなたに勝負を持ちかけるつもりで、{area}のギルドで待っている。")
MOVE_OTHER = i18n.mark("{name}との勝負が終わるまで、次の話は持ちかけてこない。")
HOME_FALLBACK = i18n.mark("ライバルの居る街")

STAKE_HEAD = i18n.mark("賭けたもの")
STAKE_WIN = i18n.mark("勝てば")
STAKE_LOSE = i18n.mark("負ければ")
STAKE_ITEM = i18n.mark("{name}の「{item}」")
STAKE_GOLD = i18n.mark("{gold}ゴールド")
STAKE_SOFTER = i18n.mark("態度が1段和らぐ")
STAKE_RUMOR = i18n.mark("街で「{name}に負けた」と噂される")
STAKE_NOTHING = i18n.mark("いまは何も賭けていない。")

RECORD_HEAD = i18n.mark("これまで")
RECORD_WIN = i18n.mark("{count}勝")
RECORD_LOSS = i18n.mark("　{count}敗")
PAST_EMPTY = i18n.mark("勝負の記録はまだ無い。")
PAST_WIN = i18n.mark("勝ち　{me}対{him}")
PAST_LOSS = i18n.mark("負け　{me}対{him}")
PAST_QUIT = i18n.mark("途中で降りた　{me}対{him}")
PAST_DECLINED = i18n.mark("断った")
PAST_VOID = i18n.mark("流れた　{me}対{him}")
PAST_AGO = i18n.mark("{days}日前")
PAST_TODAY = i18n.mark("今日")
PAST_TITLES = i18n.mark("「{title}」ほか{more}件")
PAST_TITLE = i18n.mark("「{title}」")
PAST_ITEM = i18n.mark("受け取った物「{item}」")
PAST_GAIN = i18n.mark("受け取った額 {gold}ゴールド")
PAST_PAID = i18n.mark("払った額 {gold}ゴールド")

ACCEPT = i18n.mark("勝負を受ける")
DECLINE = i18n.mark("断る")
DECLINE_SURE = i18n.mark("もう一度押すと断る")
ASK = i18n.mark("勝負を持ちかける")
BOARD = i18n.mark("掲示板を見る")
PICK = i18n.mark("ライバルを選ぶ")
QUIT = i18n.mark("勝負を降りる（負けになる）")
QUIT_SURE = i18n.mark("もう一度押すと負けになる")

_CLASSES = {}


def _tile_class():
    """押せる枠。Kivy はゲームの中でだけ読む。"""
    if "tile" not in _CLASSES:
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.behaviors import ButtonBehavior

        class PressTile(ButtonBehavior, AnchorLayout):
            pass

        _CLASSES["tile"] = PressTile
    return _CLASSES["tile"]


def shrunk(kit, words, scale, color=panels.TEXT, least=panels.TICK * 0.8, **options):
    """1行の字。幅に入らなければ `least` まで縮め、それでも入らない分は末尾を「…」にする。"""
    line, full = kit.line(words, scale, color, **options), kit.text_width(words, scale)

    def fit(_widget, width):
        if width > 0 and full > 0:
            line.font_size = kit.base * max(least, min(scale, scale * (width * 0.97 - kit.px(2)) / full))
    line.bind(width=fit)
    return line


def button(kit, text, on_press, color=panels.LINE):
    tile = _tile_class()(size_hint_y=None, height=kit.base * 2.4, padding=kit.px(6))
    tile.bind(on_release=lambda *_args: on_press())
    tile.add_widget(kit.line(text, panels.BODY, color, halign="center"))
    return kit.framed(tile, color=color)


def portrait(path):
    """枠いっぱいに敷く立ち絵。はみ出す分は切る。まだ描かれていない人物では None。"""
    from kivy.graphics import Color, Rectangle
    from kivy.uix.image import Image
    from kivy.uix.widget import Widget
    texture = getattr(Image(source=path), "texture", None) \
        if isinstance(path, str) and path and os.path.isfile(path) else None
    if texture is None or not texture.width or not texture.height:
        return None
    widget = Widget()
    with widget.canvas:
        Color(1, 1, 1, 1)
        rect = Rectangle(texture=texture)

    def place(*_args):
        rect.pos, rect.size = widget.pos, widget.size
        if widget.width <= 0 or widget.height <= 0:
            return
        scale = max(widget.width / float(texture.width), widget.height / float(texture.height))
        w, h = widget.width / scale, widget.height / scale
        rect.texture = texture.get_region((texture.width - w) / 2.0, (texture.height - h) * (1 - PORTRAIT_TOP), w, h)
    widget.bind(pos=place, size=place)
    place()
    return widget


def _steps(kit, count, current):
    """段を横に並べた棒。今の段は明るく、過ぎた段は暗く塗る。"""
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.widget import Widget
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(10), spacing=kit.px(6))
    passed = tuple(part * 0.45 for part in GOLD[:3]) + (1,)
    for index in range(count):
        color = GOLD if index == current else passed if index < current else panels.FAINT
        row.add_widget(kit.framed(Widget(), color=color, fill=color if index <= current else None))
    return row


def prose(kit, text, *rest, **style):
    """折り返す文。句読点や閉じ括弧が行の頭に来ないように組む（`panels.kinsoku`）。"""
    return panels.kinsoku(kit.label(text, *rest, **style))


def _money(gold):
    return ui.rewrite_coins(t(STAKE_GOLD, gold=ui.money(gold)))


def past_lines(row):
    """これまでの勝負1件の `(色, 見出し, 中身の行)`。"""
    result, counts = row["result"], {"me": row["me"], "him": row["him"]}
    lines = []
    if result == contests.WIN:
        color, head = GOOD, t(PAST_WIN, **counts)
        if row["item"]:
            lines.append(t(PAST_ITEM, item=row["item"]))
        elif row["gold"]:
            lines.append(ui.rewrite_coins(t(PAST_GAIN, gold=ui.money(row["gold"]))))
    elif result in (contests.LOSS, contests.QUIT):
        color, head = BAD, t(PAST_LOSS if result == contests.LOSS else PAST_QUIT, **counts)
        if row["gold"]:
            lines.append(ui.rewrite_coins(t(PAST_PAID, gold=ui.money(row["gold"]))))
    else:
        color, head = panels.DIM, t(PAST_DECLINED) if result == contests.DECLINED else t(PAST_VOID, **counts)
    if row["title"] and result != contests.DECLINED:
        lines.insert(0, t(PAST_TITLES, title=row["title"], more=row["more"]) if row["more"]
                     else t(PAST_TITLE, title=row["title"]))
    if row["line"] and result == contests.DECLINED:
        lines.append(row["line"])
    return color, head, lines


def open_window(app, model, *, on_accept, on_decline, on_quit, on_ask, on_board, on_pick, on_turn,
                on_dismiss=None, write=None):
    """画面を開いて `(画面, 描き直す関数)` を返す。押した処理は新しい中身を返し、None なら画面を閉じる。

    `on_turn(id)` は顔を押したときに、その人の中身を返す。
    """
    box = {"model": model, "host": None, "kit": None, "sure": None, "view": None}

    def act(fn):
        def press():
            box["sure"] = None
            model = fn()
            if model is None:
                box["view"].dismiss()
            else:
                update(model)
        return press

    def twice(name, fn):
        """もう一度押すと決まる項目（断る・降りる）。"""
        def press():
            if box["sure"] == name:
                act(fn)()
                return
            box["sure"] = name
            render()
        return press

    def strip(kit, data):
        """ライバル全員の顔。押すとその人に切り替わる。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        height = kit.base * panels.TICK * 1.6
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(76) + height, spacing=kit.px(7))
        found = []
        for entry in data["people"]:
            on = entry["id"] == data["id"]
            cell = panels.press_box(orientation="vertical", padding=kit.px(3))
            cell.bind(on_release=lambda *_args, npc_id=entry["id"]: act(lambda: on_turn(npc_id))())
            picture = faces.face(entry["portrait"], dim=not on)
            found.append(picture)
            if picture is None:
                picture = kit.line(entry["name"], panels.TICK * 0.85, panels.TEXT if on else panels.DIM, halign="center")
                picture.size_hint_y, picture.shorten = 1, False      # 立ち絵が無ければ名前を折り返して出す
            cell.add_widget(picture)
            cell.add_widget(shrunk(kit, t(FIGHTING) if entry["running"] else entry["home"], panels.TICK,
                                   GOLD if entry["running"] else panels.TEXT if on else panels.DIM,
                                   halign="center", height=height))
            row.add_widget(kit.framed(cell, color=GOLD if on else panels.FAINT, width=3 if on else panels.BORDER))
        for _index in range(3 - len(data["people"])):
            row.add_widget(Widget())
        faces.fill_in(found)
        return row

    def person(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        side = BoxLayout(orientation="vertical", size_hint_x=0.23, spacing=kit.px(8))
        if len(data["people"]) > 1:
            side.add_widget(strip(kit, data))
        frame = kit.framed(BoxLayout(padding=kit.px(2)))
        picture = portrait(data["portrait"])
        if picture is None:
            picture = kit.line(t(NO_PORTRAIT), panels.META, panels.FAINT, halign="center")
            picture.pos_hint = {"center_y": 0.5}
        frame.add_widget(picture)
        side.add_widget(frame)
        side.add_widget(kit.label(data["name"], panels.NAME))
        side.add_widget(kit.label(t(LEVELS, level=data["level"], player_level=data["player_level"]),
                                  panels.META, panels.DIM))
        if data["home"]:
            side.add_widget(kit.label(t(HOME, area=data["home"]), panels.META, panels.DIM))
        # 段の名前は今の段だけを見出しの横に出す（段ごとに並べると、狭い画面と英語で折り返して棒がずれる）
        side.add_widget(kit.label(panels.markup([(t(STANCE_HEAD) + "　", panels.DIM),
                                                 (t(STANCES[min(data["stance"], len(STANCES) - 1)]), GOLD)]),
                                  panels.META, use_markup=True))
        side.add_widget(_steps(kit, len(STANCES), data["stance"]))
        after = data["stance"] + 1
        if after < len(STANCES):
            side.add_widget(prose(kit, t(STANCE_NEXT, stance=t(STANCES[after])), panels.TICK, panels.DIM))
        return side

    def boxed(kit, head, side=None, **options):
        """見出しつきの枠。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        frame = kit.framed(BoxLayout(orientation="vertical", padding=kit.px(14), spacing=kit.px(6), **options))
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.base * panels.NAME * 1.5,
                        spacing=kit.px(16))
        row.add_widget(kit.label(head, panels.NAME, wrap=False))
        if side is not None:
            side.pos_hint = {"center_y": 0.5}
            row.add_widget(side)
        row.add_widget(Widget())
        frame.add_widget(row)
        return frame

    def lane(kit, name, cells, color, fill):
        """1人ぶんの進み具合。名前と、件数ぶんの枠。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        block = BoxLayout(orientation="vertical", spacing=kit.px(4))
        block.add_widget(kit.line(name, panels.BODY, color))
        row = BoxLayout(orientation="horizontal", spacing=kit.px(8))
        left = sum(1 for _title, mark in cells if mark != "done")
        said = False
        for title, mark in cells:
            line = color if mark == "done" else GOLD if mark == "now" else panels.FAINT
            cell = kit.framed(BoxLayout(orientation="vertical", padding=(kit.px(9), kit.px(7))),
                              color=line, fill=fill if mark == "done" else None)
            if title:
                words = prose(kit, title, panels.META)
                words.max_lines = 2
                cell.add_widget(words)
                cell.add_widget(Widget())
                cell.add_widget(kit.line(t(DONE if mark == "done" else TRYING), panels.TICK, line))
            else:
                if not said:
                    cell.add_widget(kit.line(t(LEFT, count=left), panels.META, panels.FAINT))
                    said = True
                cell.add_widget(Widget())
            row.add_widget(cell)
        block.add_widget(row)
        return block

    def progress(kit, data):
        from kivy.uix.widget import Widget
        since = kit.label(t(SINCE, days=data["days"]), panels.META, panels.DIM, wrap=False) \
            if data["days"] is not None else None
        head = {view_mod.ON: NOW_HEAD, view_mod.OFFER: OFFER_HEAD}.get(data["state"], PAST_HEAD)
        frame = boxed(kit, t(head), since, size_hint_y=0.46)
        if data["lanes"] is None:
            frame.add_widget(kit.label(t(NEVER), panels.BODY, panels.DIM))
            frame.add_widget(Widget())
            return frame
        frame.add_widget(lane(kit, data["player"], data["lanes"]["player"], GOOD, GOOD_FILL))
        frame.add_widget(lane(kit, data["name"], data["lanes"]["rival"], BAD, BAD_FILL))
        return frame

    def pieces(kit, *parts):
        return kit.label(panels.markup([part for part in parts if part]), panels.BODY, use_markup=True)

    def moves(kit, data):
        """ライバルの次の動き。勝負の間は挑んでいる依頼、そうでなければ狙っている依頼。"""
        frame = boxed(kit, t(MOVE_HEAD), size_hint_y=0.31)
        body = kit.column(spacing=6)
        current, target = data["current"], data["target"]
        if data["state"] == view_mod.ON:
            if current:
                tail = (t(MOVE_DIFFICULTY, difficulty=current["difficulty"]) if current["listed"]
                        else t(MOVE_UNLISTED))
                if current["area"]:
                    tail += t(MOVE_AREA, area=current["area"])
                body.add_widget(pieces(kit, (t(MOVE_QUEST), panels.DIM), (current["title"], panels.TEXT)))
                body.add_widget(pieces(kit, (tail + t(MOVE_CHANCE), panels.DIM),
                                       (t(PERCENT, percent=current["percent"]), GOLD)))
            body.add_widget(prose(kit, t(MOVE_WHEN), panels.META))
            note = t(MOVE_FAIL) + (t(MOVE_BLOCK) if current and current["listed"] else "")
            body.add_widget(prose(kit, note, panels.META, panels.DIM))
        elif data["state"] == view_mod.OFFER:
            body.add_widget(prose(kit, t(MOVE_WHEN), panels.META))
            body.add_widget(prose(kit, t(MOVE_FAST, goal=data["goal"]), panels.META))
        else:
            if target:
                body.add_widget(pieces(kit, (t(MOVE_TARGET), panels.DIM), (target["title"], panels.TEXT),
                                       (t(MOVE_TARGET_DAYS, days=target["days"]), panels.DIM)))
            elif data["away"]:
                body.add_widget(prose(kit, t(MOVE_AWAY if data["away_failed"] else MOVE_BEATEN, days=data["away"]), panels.BODY))
            else:
                body.add_widget(kit.label(t(MOVE_NONE), panels.BODY))
            area = data["home"] or t(HOME_FALLBACK)
            if data["other"]:
                body.add_widget(prose(kit, t(MOVE_OTHER, name=data["other"]), panels.META, panels.DIM))
            elif data["pending"]:
                body.add_widget(prose(kit, t(MOVE_PENDING, area=area), panels.META, GOLD))
            else:
                body.add_widget(prose(kit, t(MOVE_WAIT, days=data["wait"]) if data["wait"]
                                      else t(MOVE_SOON, area=area), panels.META, panels.DIM))
        frame.add_widget(kit.scroller(body))
        return frame

    def voice(kit, data):
        """ライバルの一言。"""
        from kivy.uix.boxlayout import BoxLayout
        host = BoxLayout(orientation="vertical", size_hint_y=0.23)
        block = kit.stack(spacing=4)
        if data["line"]:
            block.add_widget(kit.label(data["name"], panels.META, panels.DIM))
            block.add_widget(prose(kit, data["line"], panels.BODY))
            host.add_widget(kit.scroller(_top(kit, kit.barred(block, GOLD))))
        return host

    def stakes(kit, data):
        stake = data["stake"]
        # 賭けている間は、負けたときに払う額まで送らずに見えるように広く取る
        frame = boxed(kit, t(STAKE_HEAD), size_hint_y=1.15 if stake else 0.36)
        body = kit.column(spacing=4)
        if not stake:
            body.add_widget(kit.label(t(STAKE_NOTHING), panels.META, panels.DIM))
        else:
            item = stake.get("item")
            body.add_widget(kit.label(t(STAKE_WIN), panels.META, panels.DIM))
            body.add_widget(prose(kit, t(STAKE_ITEM, name=data["name"], item=item["name"]) if item
                                  else _money(stake["gold"]), panels.BODY,
                                  ui.rarity_text_color(item["rarity"]) or GOOD if item else GOOD))
            if data["stance"] + 1 < len(STANCES):
                body.add_widget(kit.label(t(STAKE_SOFTER), panels.META, GOOD))
            body.add_widget(kit.label(t(STAKE_LOSE), panels.META, panels.DIM))
            body.add_widget(kit.label(_money(stake["gold"]), panels.BODY, BAD))
            body.add_widget(prose(kit, t(STAKE_RUMOR, name=data["name"]), panels.META, BAD))
            # 品の説明は長いことがあるので最後に置く（負けたときの行を隠さない）
            if item and item.get("description"):
                body.add_widget(prose(kit, item["description"], panels.TICK, panels.DIM))
        frame.add_widget(kit.scroller(body))
        return frame

    def history(kit, data):
        record = data["record"]
        tally = kit.label(panels.markup([(t(RECORD_WIN, count=record["win"]), GOOD),
                                         (t(RECORD_LOSS, count=record["loss"]), BAD)]),
                          panels.BODY, wrap=False, use_markup=True) if record["win"] or record["loss"] else None
        frame = boxed(kit, t(RECORD_HEAD), tally)
        body = kit.column(spacing=12)
        for row in data["past"]:
            color, head, lines = past_lines(row)
            block = kit.stack(spacing=2)
            parts = [(head, color)]
            if row["ago"] is not None:
                parts.append(("　" + (t(PAST_AGO, days=row["ago"]) if row["ago"] else t(PAST_TODAY)), panels.DIM))
            block.add_widget(kit.label(panels.markup(parts), panels.BODY, use_markup=True))
            for words in lines:
                block.add_widget(prose(kit, words, panels.META))
            body.add_widget(kit.barred(block, color))
        if not data["past"]:
            body.add_widget(kit.label(t(PAST_EMPTY), panels.META, panels.DIM))
        frame.add_widget(kit.scroller(body))
        return frame

    def buttons(kit, data):
        found = []
        if data["state"] == view_mod.OFFER:
            found.append(button(kit, t(ACCEPT), act(on_accept), GOLD))
            sure = box["sure"] == "decline"
            found.append(button(kit, t(DECLINE_SURE if sure else DECLINE), twice("decline", on_decline),
                                 BAD if sure else panels.DIM))
        elif data["can_ask"]:
            found.append(button(kit, t(ASK), act(on_ask), GOLD))
        if data["can_board"] and data["state"] != view_mod.OFFER:
            found.append(button(kit, t(BOARD), act(on_board), GOLD if data["state"] == view_mod.ON else panels.LINE))
        found.append(button(kit, t(PICK), on_pick))
        if data["state"] == view_mod.ON:
            sure = box["sure"] == "quit"
            found.append(button(kit, t(QUIT_SURE if sure else QUIT), twice("quit", on_quit),
                                 BAD if sure else panels.DIM))
        return found

    def render():
        from kivy.uix.boxlayout import BoxLayout
        host, kit, data = box["host"], box["kit"], box["model"]
        host.clear_widgets()
        host.add_widget(person(kit, data))
        middle = BoxLayout(orientation="vertical", size_hint_x=0.46, spacing=kit.px(14))
        middle.add_widget(progress(kit, data))
        middle.add_widget(moves(kit, data))
        middle.add_widget(voice(kit, data))
        host.add_widget(middle)
        right = BoxLayout(orientation="vertical", size_hint_x=0.31, spacing=kit.px(14))
        right.add_widget(stakes(kit, data))
        right.add_widget(history(kit, data))
        for widget in buttons(kit, data):
            right.add_widget(widget)
        host.add_widget(right)

    def update(model):
        """開いたままの画面を新しい中身で描き直す（一言が書き上がったとき）。"""
        box["model"] = model
        if box["host"] is not None:
            render()

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        box["kit"] = kit
        box["host"] = BoxLayout(orientation="horizontal", spacing=kit.px(18))
        render()
        return box["host"]

    goal = model["rule"]
    box["view"] = panels.open_window(
        app, t(TITLE), build, subtitle=t(RULE, goal=goal) if goal else "", subtitle_inline=True,
        on_dismiss=on_dismiss, log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
    return box["view"], update


def _top(kit, content):
    column = kit.column(spacing=0)
    column.add_widget(content)
    return column
