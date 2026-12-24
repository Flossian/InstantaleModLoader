# -*- coding: utf-8 -*-
"""手帳・問い詰め・事件簿の画面を描く（Kivy）。中身は `view.build` が組んだものをそのまま描く。

部品はローダの `panels`（`339_` の勢力と情勢、`349_` の募集と同じ作り）。
画面は6つの形を持つ。

- 手帳: 左に容疑者の札（聞いた供述と崩れた供述）、右に手に入れた話と行き先
- あの晩: 左に容疑者の言い分（どの刻にどの施設に居たか）・覚え書き・施設の主の言う刻ごとの人数の表、右に食い違いと読み方
- 問い詰め: 左に相手の立ち絵、中に供述、右に手持ちの話。話を選んでから供述を押すと突きつける
- 名指し: 上に集めた容疑者、下に機会・動機・品の3つの枠、右に手持ちの話と、当てたとき・外したときの表
- 事件簿: ギルドの信用の段と、決着した事件の札
- あの晩の真相: 決着した事件の、全員の本当の居場所と決め手

突きつけた結果は入口（`on_present`）が返す新しい中身で描き直す。None が返れば閉じる（名指しで決着した）。
名指しの枠に何を置いたかはここが持つ（押すたびに控えへ書かない）。合っているかどうかは画面のどこにも出さない。
"""
import os

from instantale_modloader import i18n, panels, ui

from . import case as case_mod
from . import view as view_mod

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
#: 中身（`view.build`）の呼び方は原文のまま来るので、描く所で引く。
#: 名前・施設の呼び方・供述・話・刻の呼び方などの事件の文は引かない。
t = i18n.translator(__file__)

TITLE = i18n.mark("捜査手帳")
CONFRONT_TITLE = i18n.mark("問い詰める")
NAMING_TITLE = i18n.mark("名指し")
TRUTH_TITLE = i18n.mark("あの晩の真相")
TAB_NAMES = ((view_mod.NOTEBOOK, i18n.mark("手帳")), (view_mod.NIGHT, i18n.mark("あの晩")),
             (view_mod.CASEBOOK, i18n.mark("事件簿")))

#: 崩した供述の本数（0〜3）の色。
BROKEN_COLORS = ((0.55, 0.55, 0.55, 1), (0.91, 0.659, 0.282, 1), (0.93, 0.47, 0.25, 1),
                 (0.886, 0.329, 0.282, 1))
GOOD = (0.588, 0.804, 0.471, 1)
CAUTION = (0.91, 0.659, 0.282, 1)
BAD = (0.886, 0.329, 0.282, 1)
PICKED = (0.99, 0.86, 0.45, 1)
PICKED_FILL = (0.16, 0.14, 0.08, 1)
FLASH_COLORS = {"broken": GOOD, "miss": CAUTION, "void": panels.DIM}
EXTRA = (0.42, 0.65, 0.93, 1)
#: 覚え書きの印。中身の値から、字と色。
MARK_FACES = {None: ("", panels.FAINT), "?": ("？", CAUTION), "o": ("○", GOOD), "x": ("×", BAD)}
#: 真相の画面の、犯行の刻の塗り。
CRIME_FILL = (0.55, 0.16, 0.15, 1)
FACE = 56
#: 立ち絵を枠に敷くとき、縦に余る分のうち上を切る割合（顔が上に在るので、上はほとんど切らない）。
PORTRAIT_TOP = 0.05
#: 「あの晩」の表で、施設ごとに塗り分ける色（挙がった順）。
VENUE_FILLS = ((0.227, 0.376, 0.541, 1), (0.502, 0.384, 0.204, 1), (0.286, 0.447, 0.329, 1),
               (0.447, 0.286, 0.447, 1))
#: 「あの晩」の表の、名前の列の幅（残りを刻の数で等分する）。
NIGHT_NAME_WIDTH = 0.28
#: 帯に書く施設名を縮める下限（字の大きさの倍率）。1刻ぶんの帯に長い名前が入らないときに縮める。
BAR_LEAST = panels.TICK

EMPTY_CARDS = i18n.mark("まだ何も聞けていない。")
EMPTY_LEADS = i18n.mark("いま話を聞ける相手は居ない。")
EMPTY_RECORDS = i18n.mark("まだ決着した事件は無い。")
NOT_HEARD = i18n.mark("まだ話を聞いていない")
NO_CASE = i18n.mark("いまは調べている事件は無い。")
HIDDEN_TRUTH = i18n.mark("真相はまだ聞こえてこない")
NIGHT_HEAD = i18n.mark("容疑者の言い分")
NIGHT_CRIME = i18n.mark("事件の刻")
NIGHT_UNSAID = i18n.mark("言っていない")
NIGHT_OWNERS = i18n.mark("施設の主の話　その刻に居た客の数")
NIGHT_NOT_ASKED = i18n.mark("まだ聞いていない")
NIGHT_NOBODY = i18n.mark("誰も居なかった")
NIGHT_MARK = i18n.mark("覚え書き")
NIGHT_NOWHERE = i18n.mark("どの施設にも居なかった")
NIGHT_DROPPED = i18n.mark("「{place}に居た」は取り下げた")
CLASH_BODY = i18n.mark("居たと言う者は {claimed}人。主は {said}人だったと言う。")
NIGHT_WAIT = i18n.mark("全員の話を聞くと、黙っている者の居る枠も出る。")
READING = ((i18n.mark("赤は、居なかった者が居たと言っている枠。"), BAD),
           (i18n.mark("青は、居たのに黙っている者の居る枠。"), EXTRA),
           (i18n.mark("居場所を偽る者も、刻は偽らない。"), None),
           (i18n.mark("やましい事が別にあって、居場所を偽る者も居る。"), None),
           (i18n.mark("嘘だと思う者に、主の話を突きつける。"), None))
MARK_NOTE = i18n.mark("覚え書きは自分で付ける。事件の刻に居場所が在ったと思えば○、無かったと思えば×。当たっているかは出ない。")
EMPTY_CLASHES = i18n.mark("いまのところ、食い違いは無い。")
TICK_NOTE = i18n.mark("施設の主に話を聞く・問い詰めるたびに 1刻。{per_day}刻で日が替わる。")
DAY_PASSED_NOTE = i18n.mark("日が替わった")
PRESENT_NOTE = i18n.mark("話を選んでから供述を押すと、突きつける。1刻 過ぎる。的外れでも過ぎる。")
ALARM_NOTE = i18n.mark("{limit}つ溜まると、その日は口を閉ざす")
NOT_BROKEN = i18n.mark("まだ崩れていない")
LEADS_TO = i18n.mark("→ {proof}")
RETORT_HEAD = i18n.mark("言い直し")

NAMING_NOTE = i18n.mark("名の挙がった者がギルドに集められた。名指しは一度きり。")
NAMING_WAITING = i18n.mark("まだ話を聞いていない者は選べない: {names}")
NAMING_PICK = i18n.mark("名指しする者を選ぶ")
NAMING_NEED = i18n.mark("話を {need}つ以上置く")
NAMING_GO = i18n.mark("{name}を名指しする（置いた話 {count}つ）")
NAMING_SURE = i18n.mark("もう一度押すと決まる。やり直せない")
NAMING_BACK = i18n.mark("もう少し調べる")
NAMING_AFTER = i18n.mark("合っていたかは、名指しした後に分かる")
SLOT_EMPTY = i18n.mark("ここに話を置く")
SLOT_ASKS = {"place": i18n.mark("事件の刻に、どこに居たか"), "tie": i18n.mark("被害に遭った者との間に何があったか"),
             "means": i18n.mark("手口の品をどうしたか")}
OWN_WORDS = i18n.mark("{name}の言い分")
OWN_CLOSED = i18n.mark("事件の刻の居場所を言っている。崩してからでないと置けない")
STAKE_ALL = i18n.mark("3つとも合っている")
STAKE_SOME = i18n.mark("2つ合っている")
STAKE_NONE = i18n.mark("相手が違う、または合う話が1つ以下")
NO_REWARD = i18n.mark("報酬なし")
TRUST_CHANGE = i18n.mark("信用 {trust}")

TRUTH_BUTTON = i18n.mark("あの晩の真相を見る")
TRUTH_BACK = i18n.mark("事件簿へ戻る")
TRUTH_OUT = i18n.mark("出歩いていた")
TRUTH_CRIME = i18n.mark("犯行")
TRUTH_SAME = i18n.mark("言い分のとおり")
TRUTH_SAID = i18n.mark("「{place}に居た」")
TRUTH_CULPRIT = i18n.mark("犯人")
TRUTH_MOTIVE = i18n.mark("動機　{reason}")
TRUTH_PROOFS = i18n.mark("決め手")
TRUTH_TRAIL = i18n.mark("調べの跡")
TRUTH_PLACED = i18n.mark("名指しで置いた")
TRUTH_WRONG = i18n.mark("置いた話は合わなかった")
TRUTH_STORY = i18n.mark("{place}に居たと言っていた{name}は、{band}、{item}を持って事件の場に立っていた。")
TRUTH_STORY_OTHER = i18n.mark("{name}が居たのは{place}。偽ったのは、事件とは別の事情だった。")
TRUTH_STORY_ALONE = i18n.mark("{name}はどこにも居なかった。偽ったのは、事件とは別の事情だった。")

# 色の違う部品をつなぐ記号と、部品の文（並びは変えない。TECH.md §5.17）。
GAP = i18n.mark("　")
BAR = i18n.mark("　｜　")
GOLD_TEXT = i18n.mark("{gold}ゴールド")
CASE_HEAD = i18n.mark("{noun}の件")
STRIKES_HEAD = i18n.mark("　｜　重ねられた事件 ")
STRIKES_COUNT = i18n.mark("{count}件")
TRUST_HEAD = i18n.mark("ギルドの信用 ")
UNTIL_STRIKE = i18n.mark("次に犯人が動くまで ")
DAYS_LEFT = i18n.mark("あと{days}日")
TODAY_LEFT = i18n.mark("今日の残り ")
TICKS_LEFT = i18n.mark(" {ticks}刻")
#: 埋め所に `text` の名前は使わない（`t()` の第1引数の名前とぶつかる）。
QUOTED = i18n.mark("「{words}」")
SAID_LINE = i18n.mark("{name}「{line}」")
SILENT_DAYS = i18n.mark("口を閉ざしている　あと{days}日")
ALARM = i18n.mark("警戒")
PEOPLE_COUNT = i18n.mark("{count}人")
CLAIMED_COUNT = i18n.mark("　言い分は {count}人")
CLASH_HEAD = i18n.mark("{band}の{place}")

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


def _tile(kit, on_press, color=panels.LINE, fill=None, padding=8, spacing=6, **options):
    """押せる枠。大きさは親に従う（`_pressable` は中身の高さに合わせる）。"""
    row = _row_class()(orientation="vertical", padding=kit.px(padding), spacing=kit.px(spacing), **options)
    if on_press is not None:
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


def _portrait(path, dim=False):
    """枠いっぱいに敷く立ち絵。はみ出す分は切る。まだ描かれていない人物では空の部品。"""
    from kivy.graphics import Color, Rectangle
    from kivy.uix.image import Image
    from kivy.uix.widget import Widget
    widget = Widget()
    texture = None
    if isinstance(path, str) and path and os.path.isfile(path):
        texture = getattr(Image(source=path), "texture", None)
    if texture is None or not texture.width or not texture.height:
        return widget
    shade = 0.45 if dim else 1
    with widget.canvas:
        Color(shade, shade, shade, 1)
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


def struck(words):
    """取り消し線を引いた字（`use_markup` で描く）。"""
    return "[s]{}[/s]".format(panels.markup([(words, None)]))


def prose(kit, text, *rest, **style):
    """折り返す文。句読点や閉じ括弧が行の頭に来ないように組む（`panels.kinsoku`）。"""
    return panels.kinsoku(kit.label(text, *rest, **style))


def shrunk(kit, words, color):
    """1行の字。幅に入らなければ `BAR_LEAST` まで縮め、それでも入らない分は末尾を「…」にする。"""
    line = kit.line(words, panels.BODY, color)
    full = kit.label(words, panels.BODY, wrap=False).width

    def fit(_widget, width):
        if width > 0 and full > 0:
            line.font_size = kit.base * max(BAR_LEAST, min(panels.BODY, panels.BODY * (width - kit.px(2)) / full))
    line.bind(width=fit)
    return line


def one_size(kit, words, among, color):
    """並べて出す名前。`among`（並ぶ名前の全部）に1行で入らないものがあれば、そろって一段小さくする。"""
    label = kit.label(words, panels.BODY, color)
    full = max(kit.label(name, panels.BODY, wrap=False).width for name in among)

    def fit(_widget, width):
        if width > 0:
            label.font_size = kit.base * (panels.BODY if full <= width else panels.META)
    label.bind(width=fit)
    return label


def signed(number):
    return "{:+d}".format(int(number or 0)) if number else "±0"


def _money(amount):
    # 訳してから埋め、通貨の書き換えはその後
    return ui.rewrite_coins(t(GOLD_TEXT, gold=ui.money(amount)))


def subtitle_of(model):
    pieces = []
    if model.get("active"):
        pieces.append((t(CASE_HEAD, noun=model.get("noun", "")), panels.TEXT))
        if model.get("strikes"):
            pieces.append((t(STRIKES_HEAD), None))
            pieces.append((t(STRIKES_COUNT, count=model["strikes"]), BAD))
        pieces.append((t(BAR), None))
    pieces.append((t(TRUST_HEAD), None))
    pieces.append((t(model["rank"]["name"]), panels.TEXT))
    return pieces


def clock_pieces(model):
    """期限と今日の残りの刻。突きつけるたびに変わるので、見出しではなく中身の側に出す。"""
    pieces = []
    left = model.get("days_left")
    if left is not None:
        pieces.append((t(UNTIL_STRIKE), panels.DIM))
        pieces.append((t(DAYS_LEFT, days=max(0, left)),
                       BAD if left <= 0 else CAUTION if left <= 1 else panels.TEXT))
        pieces.append((t(BAR), panels.DIM))
    ticks, per_day = model.get("ticks_left", 0), model.get("ticks_per_day", 0)
    pieces.append((t(TODAY_LEFT), panels.DIM))
    pieces.append(("□" * (per_day - ticks), panels.FAINT))
    pieces.append(("■" * ticks, CAUTION))
    pieces.append((t(TICKS_LEFT, ticks=ticks), panels.TEXT))
    return pieces


def open_window(app, model, *, on_present=None, on_mark=None, on_name=None, on_dismiss=None, write=None):
    """画面を開いて返す。

    `on_present(card_id, npc_id, slot)` は突きつけた後の中身を返す。
    `on_mark(npc_id)` は覚え書きの印を1つ進めた後の中身を返す。
    `on_name(npc_id, placed)` は名指しする。決着すれば None を返し、画面を閉じる。
    """
    box = {"model": model, "tab": model.get("tab"), "picked": None, "host": None, "view": None,
           "accused": None, "placed": {}, "sure": False, "replay": model.get("replay")}

    def suspect_head(kit, data):
        count = min(3, int(data.get("broken", 0)))
        # 名前の行には名前と枠だけを置き、特徴は下の行で折り返す
        # （同じ行に並べると、特徴が長いときに枠が札の右へはみ出す）
        head = kit.stack(spacing=2)
        head.add_widget(kit.head(data["name"], badge=("{} / 3".format(count), BROKEN_COLORS[count]),
                                 caption=t("崩した供述")))
        if data.get("tell"):
            head.add_widget(prose(kit, data["tell"], panels.META, panels.DIM))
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
        # どの証しにつながる供述かを添える（名指しの3つの枠と1対1）
        block.add_widget(kit.label(panels.markup([
            (t(entry["label"]), panels.DIM),
            (t(GAP) + t(LEADS_TO, proof=t(view_mod.PROOF_LABELS.get(entry["slot"], ""))), CAUTION)]),
            panels.TICK, use_markup=True))
        if entry["broken"]:
            block.add_widget(kit.label(struck(entry["text"]), panels.BODY, panels.FAINT, use_markup=True))
            words = kit.stack(spacing=1)
            words.add_widget(kit.label(t(RETORT_HEAD), panels.TICK, panels.DIM))
            words.add_widget(prose(kit, entry["retort"], panels.META, GOOD))
            block.add_widget(kit.barred(words, GOOD))
        else:
            block.add_widget(prose(kit, t(QUOTED, words=entry["text"])))
        return block

    def suspect_card(kit, data):
        card = kit.card()
        card.add_widget(suspect_head(kit, data))
        if data.get("place"):
            card.add_widget(kit.labeled(t("居場所"), data["place"]))
        if not data["heard"]:
            card.add_widget(kit.label(t(NOT_HEARD), panels.META, panels.FAINT))
        for entry in data["statements"]:
            card.add_widget(statement_block(kit, entry))
        if data["silent"]:
            card.add_widget(kit.barred(kit.label(t(SILENT_DAYS, days=data["silent_days"]),
                                                 panels.META, BAD), BAD, width=4))
        elif data["alarm"]:
            card.add_widget(kit.meter(data["alarm"] / float(data["alarm_limit"]), CAUTION,
                                      left=t(ALARM), right="{} / {}".format(data["alarm"], data["alarm_limit"])))
        return card

    def card_block(kit, data, into):
        into.add_widget(kit.label(data["source"], panels.TICK, GOOD if data["used"] else panels.DIM))
        into.add_widget(prose(kit, data["text"], panels.BODY, panels.DIM if data["used"] else panels.TEXT))
        return into

    def where_section(kit, data):
        """話を聞ける先（手帳と「あの晩」の両方に出す）。"""
        leads = [kit.label(name) for name in data["leads"]]
        if data.get("accuse_at"):
            leads.append(kit.labeled(t("名指し"), t("{place}　話を {need}つ以上置く",
                                                 place=data["accuse_at"], need=data["accuse_need"])))
        if data.get("pending"):
            leads.append(kit.label(t("書き取りの途中　残り {count}", count=data["pending"]), panels.TICK, panels.FAINT))
        leads.append(prose(kit, t(TICK_NOTE, per_day=data.get("ticks_per_day", 0)), panels.TICK, panels.DIM))
        return kit.section(t("話を聞ける先"), leads, t(EMPTY_LEADS))

    def mark_box(kit, row):
        """覚え書きの印。押すたびに、無し・？・○・× と変わる。"""
        face, color = MARK_FACES.get(row.get("mark"), MARK_FACES[None])
        side = kit.px(40)
        spot = _tile(kit, (lambda: press_mark(row["id"])) if on_mark is not None else None, color=color,
                     padding=4, size_hint=(None, None), size=(side, side))
        sign = kit.label(face, panels.NAME, color, halign="center")
        spot.add_widget(sign)
        return spot

    def night_line(kit, head, cells, height, tail=None):
        """表の1行。左に名前の列、中に刻の列（`cells` は刻の数ぶんの部品か、全部をまたぐ1つ）、右に覚え書きの列。

        `tail` が None なら覚え書きの列を空けておく（刻の列の幅を、どの行でもそろえるため）。
        """
        from kivy.uix.anchorlayout import AnchorLayout
        from kivy.uix.boxlayout import BoxLayout
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height=height, spacing=kit.px(8))
        head.size_hint_x = NIGHT_NAME_WIDTH
        row.add_widget(head)
        right = BoxLayout(orientation="horizontal", size_hint_x=1 - NIGHT_NAME_WIDTH)
        for cell in cells:
            right.add_widget(cell)
        row.add_widget(right)
        side = AnchorLayout(anchor_x="left", anchor_y="top", size_hint_x=None, width=kit.base * 4.2)
        if tail is not None:
            side.add_widget(tail)
        row.add_widget(side)
        return row

    def night_fit(kit, line, *columns):
        """名前か言い分の列が折り返して伸びたら、行の高さも伸ばす（次の行に重ならないように）。"""
        least = line.height

        def fit(*_args):
            line.height = max([least] + [column.height + kit.px(4) for column in columns])
        for column in columns:
            column.bind(height=fit)
        return line

    def night_said(kit):
        """言い分の列。帯と、その下の一言を上から積む。"""
        said = kit.stack(spacing=4)
        said.pos_hint = {"top": 1}
        return said

    def night_person(kit, row, bands):
        """容疑者1人の言い分。挙げた施設を、言った刻の列にまたがる帯で出す。"""
        from kivy.uix.boxlayout import BoxLayout
        head = BoxLayout(orientation="horizontal", spacing=kit.px(10))
        face = _face(kit, row.get("face"))
        if face is not None:
            face.pos_hint = {"top": 1}
            head.add_widget(face)
        who = kit.stack(spacing=2)
        who.pos_hint = {"top": 1}
        who.add_widget(kit.label(row["name"], panels.BODY))
        who.add_widget(prose(kit, row["tell"], panels.TICK, panels.DIM))
        head.add_widget(who)
        said = night_said(kit)
        if row["span"] is None:
            said.add_widget(kit.label(t(NOT_HEARD), panels.META, panels.FAINT))
            return night_fit(kit, night_line(kit, head, [said], kit.px(84), tail=mark_box(kit, row)), who, said)
        said.add_widget(span_bar(kit, row, bands, t(NIGHT_NOWHERE)))
        if row["broken"]:
            said.add_widget(kit.label(t(NIGHT_DROPPED, place=row["dropped"]), panels.META, panels.DIM))
        elif row["saw"]:
            said.add_widget(prose(kit, t(QUOTED, words=row["saw"]), panels.META, panels.DIM))
        return night_fit(kit, night_line(kit, head, [said], kit.px(84), tail=mark_box(kit, row)), who, said)

    def span_bar(kit, row, bands, nowhere, blank=None):
        """言い分の刻の範囲の帯。施設の色で塗る。どこの施設でもなければ枠だけにして `nowhere` と書く。"""
        from kivy.uix.boxlayout import BoxLayout
        first, last = row["span"]
        fill = None if row.get("color") is None else VENUE_FILLS[row["color"] % len(VENUE_FILLS)]
        bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(36))
        for band in range(len(bands)):
            if band < first:
                bar.add_widget(kit.label(t(NIGHT_UNSAID) if blank is None else blank, panels.TICK, panels.FAINT,
                                         halign="center"))
        # 範囲は1つの枠にする（刻ごとの枠に分けると、施設の長い名前が最初の枠に収まらない）
        cell = BoxLayout(orientation="vertical", padding=(kit.px(10), kit.px(6)), size_hint_x=last - first + 1)
        cell.add_widget(shrunk(kit, row["place"] or nowhere, panels.TEXT if fill else panels.DIM))
        bar.add_widget(kit.framed(cell, color=fill or panels.DIM, fill=fill))
        for band in range(len(bands)):
            if band > last:
                bar.add_widget(kit.label(t(NIGHT_UNSAID) if blank is None else blank, panels.TICK, panels.FAINT,
                                         halign="center"))
        return bar

    def night_venue(kit, row, bands, everyone):
        """施設1つの、主の言う刻ごとの人数。言い分のほうが多い枠は赤、少ない枠は青で出す。

        まだ全員の話を聞いていなければ、青は出さない（聞いていない者がそこに居ただけかもしれない）。
        """
        from kivy.uix.anchorlayout import AnchorLayout
        names = kit.stack(spacing=2)
        names.add_widget(kit.label(row["name"], panels.BODY))
        names.add_widget(kit.label(row["source"], panels.TICK, panels.DIM))
        head = kit.barred(names, VENUE_FILLS[row["color"] % len(VENUE_FILLS)], width=6)
        if not row["have"]:
            return night_fit(kit, night_line(kit, head, [kit.label(t(NIGHT_NOT_ASKED), panels.META, panels.FAINT)],
                                             kit.px(52)), names)
        cells = []
        for band in range(len(bands)):
            said, mine = row["counts"][band], row["claimed"][band]
            pieces = [(t(PEOPLE_COUNT, count=said), panels.TEXT)]
            color = BAD if mine > said else EXTRA if mine < said and everyone else None
            if color is not None:
                pieces.append((t(CLAIMED_COUNT, count=mine), color))
            elif not said:
                pieces.append((t(GAP) + t(NIGHT_NOBODY), panels.FAINT))
            cell = AnchorLayout(anchor_x="left", anchor_y="center", padding=(kit.px(10), kit.px(8)))
            cell.add_widget(kit.label(panels.markup(pieces), panels.BODY, wrap=False, use_markup=True))
            cells.append(kit.framed(cell, color=color or panels.FAINT))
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
                pieces.append((t(GAP) + t(NIGHT_CRIME), CAUTION))
            # 折り返さない字は中身の幅になるので、刻の列の幅を取る入れ物に入れる
            cell = BoxLayout(orientation="vertical", padding=(kit.px(10), 0))
            cell.add_widget(kit.label(panels.markup(pieces), panels.BODY, wrap=False, use_markup=True))
            heads.append(cell)
        rows.add_widget(night_line(kit, kit.label(t(NIGHT_HEAD), panels.TICK, panels.DIM), heads, kit.base * 1.6,
                                   tail=kit.label(t(NIGHT_MARK), panels.TICK, panels.DIM)))
        for row in table["people"]:
            rows.add_widget(night_person(kit, row, bands))
        if table["venues"]:
            rows.add_widget(kit.label(t(NIGHT_OWNERS), panels.TICK, panels.DIM))
        for row in table["venues"]:
            rows.add_widget(night_venue(kit, row, bands, table["everyone"]))
        left = kit.scroller(rows)
        left.size_hint_x = 0.68
        right = BoxLayout(orientation="vertical", spacing=kit.px(14), size_hint_x=0.32)
        items = []
        for clash in table["clashes"]:
            color = BAD if clash["kind"] == "short" else EXTRA
            words = kit.stack(spacing=2)
            words.add_widget(kit.label(t(CLASH_HEAD, band=clash["band"], place=clash["place"]), panels.BODY, color))
            words.add_widget(prose(kit, t(CLASH_BODY, claimed=clash["claimed"], said=clash["said"]), panels.META))
            items.append(kit.barred(words, color, width=4))
        if table["venues"] and not table["everyone"]:
            items.append(prose(kit, t(NIGHT_WAIT), panels.TICK, panels.DIM))
        clashes = kit.section(t("食い違い　{count}", count=len(table["clashes"])) if table["clashes"]
                              else t("食い違い"), items, t(EMPTY_CLASHES))
        clashes.size_hint_y = 0.5
        where = kit.section(t("読み方"), [prose(kit, t(line), panels.META, color or panels.DIM) for line, color in READING]
                            + [prose(kit, t(MARK_NOTE), panels.META, CAUTION)], "")
        where.size_hint_y = 0.5
        right.add_widget(clashes)
        right.add_widget(where)
        body.add_widget(left)
        body.add_widget(right)
        return body

    def notebook(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(10))
        if data.get("premise"):
            body.add_widget(kit.barred(prose(kit, data["premise"]), panels.QUOTE))
        columns = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        people = kit.column()
        for row in data["suspects"]:
            people.add_widget(suspect_card(kit, row))
        left = kit.scroller(people)
        left.size_hint_x = 0.6
        right = BoxLayout(orientation="vertical", spacing=kit.px(14), size_hint_x=0.4)
        cards = [kit.barred(card_block(kit, row, kit.stack(spacing=2)), GOOD if row["used"] else panels.QUOTE)
                 for row in data["cards"]]
        held = kit.section(t("手に入れた話　{count}", count=len(cards)) if cards else t("手に入れた話"), cards,
                           t(EMPTY_CARDS))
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

    def press_mark(npc_id):
        fresh = on_mark(npc_id)
        if fresh is not None:
            box["model"] = fresh
            render()

    def flash_strip(kit, flash):
        """突きつけた結果の帯。"""
        color = FLASH_COLORS.get(flash["result"], panels.DIM)
        words = kit.stack(spacing=3)
        words.add_widget(kit.label(t(flash["head"]), panels.NAME, color))
        if flash.get("retort"):
            words.add_widget(prose(kit, t(SAID_LINE, name=flash.get("name", ""), line=flash["retort"])))
        if flash.get("gained"):
            words.add_widget(kit.labeled(t("新しい話"), flash["gained"], GOOD))
        if flash.get("silenced"):
            words.add_widget(kit.label(t("警戒して口を閉ざした"), panels.META, BAD))
        if flash.get("day_passed"):
            words.add_widget(kit.label(t(DAY_PASSED_NOTE), panels.META, CAUTION))
        return kit.barred(words, color, width=4)

    def confront(kit, data, target):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(10))
        body.add_widget(kit.label(panels.markup(clock_pieces(data)), panels.META, use_markup=True))
        if data.get("flash"):
            body.add_widget(flash_strip(kit, data["flash"]))
        columns = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        ready = box["picked"] is not None

        # 左: 立ち絵・名前・特徴・警戒
        person = BoxLayout(orientation="vertical", spacing=kit.px(8), size_hint_x=0.24)
        frame = kit.framed(BoxLayout(orientation="vertical", padding=panels.BORDER))
        frame.add_widget(_portrait(data.get("shaken") or target.get("portrait")))
        person.add_widget(frame)
        words = kit.stack(spacing=3)
        words.add_widget(kit.label(target["name"], panels.NAME))
        if target.get("tell"):
            words.add_widget(prose(kit, target["tell"], panels.META, panels.DIM))
        if target["silent"]:
            words.add_widget(kit.label(t(SILENT_DAYS, days=target["silent_days"]), panels.META, BAD))
        else:
            limit, alarm = target["alarm_limit"], target["alarm"]
            words.add_widget(kit.label(panels.markup([
                (t(ALARM) + t(GAP), panels.DIM), ("■" * alarm, CAUTION), ("□" * (limit - alarm), panels.FAINT)]),
                panels.META, use_markup=True))
            words.add_widget(kit.label(t(ALARM_NOTE, limit=limit), panels.TICK, panels.DIM))
        person.add_widget(words)

        # 中: 供述3本
        said = kit.column()
        for entry in target["statements"]:
            if entry["broken"]:
                said.add_widget(kit.framed(_padded(kit, statement_block(kit, entry)), color=panels.FAINT))
                continue
            row = _pressable(kit, lambda slot=entry["slot"]: press_statement(target["id"], slot),
                             color=PICKED if ready else panels.FAINT)
            row.add_widget(statement_block(kit, entry))
            row.add_widget(kit.label(t(NOT_BROKEN), panels.TICK, panels.FAINT))
            said.add_widget(row)
        said.add_widget(prose(kit, t(PRESENT_NOTE), panels.TICK, panels.DIM))
        middle = kit.scroller(said)
        middle.size_hint_x = 0.4

        # 右: 突きつける話
        rows = []
        for card in data["cards"]:
            on = box["picked"] == card["id"]
            row = _pressable(kit, lambda card_id=card["id"]: press_card(card_id),
                             color=PICKED if on else panels.LINE, fill=PICKED_FILL if on else None,
                             padding=10, spacing=2)
            rows.append(card_block(kit, card, row))
        right = kit.section(t("突きつける話"), rows, t(EMPTY_CARDS))
        right.size_hint_x = 0.36
        for part in (person, middle, right):
            columns.add_widget(part)
        body.add_widget(columns)
        return body

    # ------------------------------------------------------------ 名指し
    def pick_accused(npc_id):
        if box["accused"] != npc_id:
            # 「機会」の枠は相手自身の言い分なので、相手を替えたら空に戻す
            box["accused"], box["sure"] = npc_id, False
            box["placed"].pop("place", None)
            render()

    def put(slot, value):
        """枠に話を置く。同じ物をもう一度押すと外す。"""
        box["sure"] = False
        if box["placed"].get(slot) == value:
            del box["placed"][slot]
        else:
            box["placed"][slot] = value
        render()

    def clear_slot(slot):
        if box["placed"].pop(slot, None) is not None:
            box["sure"] = False
            render()

    def press_name():
        if not box["sure"]:
            box["sure"] = True              # 一度きりなので、1回目の押下では決めない
            render()
            return
        fresh = on_name(box["accused"], dict(box["placed"])) if on_name is not None else None
        if fresh is None:
            if box["view"] is not None:
                box["view"].dismiss()
            return
        box["model"], box["sure"] = fresh, False
        render()

    def naming_person(kit, row, names):
        """並んだ容疑者1人。`names` は並ぶ全員の名前（字の大きさをそろえるのに使う）。"""
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        on = box["accused"] == row["id"]
        holder = BoxLayout(orientation="vertical", spacing=kit.px(6))
        tile = _tile(kit, (lambda: pick_accused(row["id"])) if row["heard"] else None,
                     color=PICKED if on else panels.FAINT, padding=2)
        tile.add_widget(_portrait(row.get("portrait"), dim=not on and box["accused"] is not None))
        if not row["heard"]:
            tile.add_widget(prose(kit, t(NIGHT_NOT_ASKED), panels.TICK, panels.FAINT, halign="center"))
        holder.add_widget(tile)
        foot = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(40), spacing=kit.px(8))
        name = one_size(kit, row["name"], names, panels.TEXT if on else panels.DIM)
        words = _row_class()(orientation="vertical")        # 名前を押しても選べる
        if row["heard"]:
            words.bind(on_release=lambda *_args: pick_accused(row["id"]))
        words.add_widget(name)
        foot.add_widget(words)
        foot.add_widget(mark_box(kit, row) if on_mark is not None else Widget(size_hint_x=None, width=0))
        holder.add_widget(foot)
        return holder

    def naming_slot(kit, data, target, slot):
        """枠1つ。何を示す枠か、相手の供述、置いた話。押すと外す。"""
        from kivy.uix.widget import Widget
        placed = box["placed"].get(slot)
        tile = _tile(kit, lambda: clear_slot(slot), color=PICKED if placed else panels.FAINT,
                     fill=PICKED_FILL if placed else None, padding=12, spacing=4)
        tile.add_widget(kit.label(t(view_mod.PROOF_LABELS[slot]), panels.NAME, CAUTION if placed else panels.DIM))
        if not placed:                      # 置いた後は、答えが入っている分の高さを空ける
            tile.add_widget(kit.label(t(SLOT_ASKS[slot]), panels.TICK, panels.DIM))
        entry = next((e for e in (target or {}).get("statements", []) if e["slot"] == slot), None)
        if entry is not None:
            tile.add_widget(kit.label(struck(entry["text"]), panels.TICK if placed else panels.META, panels.FAINT,
                                      use_markup=True)
                            if entry["broken"] else prose(kit, t(QUOTED, words=entry["text"]), panels.META, panels.DIM))
        if placed == case_mod.OWN:
            own = data["naming"]["own"].get(target["id"], {})
            tile.add_widget(prose(kit, own.get("text", ""), panels.META))
        elif placed:
            card = next((c for c in data["cards"] if c["id"] == placed), {})
            tile.add_widget(kit.label(card.get("source", ""), panels.TICK, panels.DIM))
            tile.add_widget(prose(kit, card.get("text", ""), panels.META))
        else:
            tile.add_widget(kit.label(t(SLOT_EMPTY), panels.META, panels.FAINT))
        tile.add_widget(Widget())
        return tile

    def naming_cards(kit, data, target):
        """置ける話。相手自身の言い分（機会）と、動機か品を示す話。"""
        rows = []
        if target is not None:
            own = data["naming"]["own"].get(target["id"], {})
            on, ready = box["placed"].get("place") == case_mod.OWN, own.get("open")
            row = _pressable(kit, (lambda: put("place", case_mod.OWN)) if ready else (lambda: None),
                             color=PICKED if on else panels.LINE if ready else panels.FAINT,
                             fill=PICKED_FILL if on else None, padding=10, spacing=2)
            row.add_widget(kit.label(panels.markup([
                (t(view_mod.PROOF_LABELS["place"]), CAUTION), (t(GAP) + t(OWN_WORDS, name=target["name"]), panels.DIM)]),
                panels.TICK, use_markup=True))
            row.add_widget(prose(kit, own.get("text", ""), panels.BODY, panels.TEXT if ready else panels.FAINT))
            if not ready:
                row.add_widget(kit.label(t(OWN_CLOSED), panels.TICK, panels.DIM))
            rows.append(row)
        proofs = [card for card in data["cards"] if card.get("proof") is not None]
        for card in sorted(proofs, key=lambda card: case_mod.SLOTS.index(card["proof"])):    # 枠の並びに合わせる
            slot = card["proof"]
            on = box["placed"].get(slot) == card["id"]
            row = _pressable(kit, lambda slot=slot, card_id=card["id"]: put(slot, card_id),
                             color=PICKED if on else panels.LINE, fill=PICKED_FILL if on else None,
                             padding=10, spacing=2)
            row.add_widget(kit.label(panels.markup([
                (t(view_mod.PROOF_LABELS[slot]), CAUTION), (t(GAP) + card["source"], panels.DIM)]),
                panels.TICK, use_markup=True))
            row.add_widget(prose(kit, card["text"]))
            rows.append(row)
        return rows

    def naming(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        info = data["naming"]
        target = next((row for row in data["suspects"] if row["id"] == box["accused"]), None)
        body = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        left = BoxLayout(orientation="vertical", spacing=kit.px(10), size_hint_x=0.66)
        left.add_widget(prose(kit, t(NAMING_NOTE), panels.META, panels.DIM))
        if info["waiting"]:
            left.add_widget(prose(kit, t(NAMING_WAITING, names=t("、").join(info["waiting"])), panels.TICK, CAUTION))
        people = BoxLayout(orientation="horizontal", spacing=kit.px(12), size_hint_y=0.52)
        names = [row["name"] for row in data["suspects"]]
        for row in data["suspects"]:
            people.add_widget(naming_person(kit, row, names))
        left.add_widget(people)
        slots = BoxLayout(orientation="horizontal", spacing=kit.px(12), size_hint_y=0.48)
        for slot in case_mod.SLOTS:
            slots.add_widget(naming_slot(kit, data, target, slot))
        left.add_widget(slots)

        right = BoxLayout(orientation="vertical", spacing=kit.px(12), size_hint_x=0.34)
        right.add_widget(kit.section(t("手持ちの話"), naming_cards(kit, data, target), t(EMPTY_CARDS)))
        table = kit.card(spacing=4)
        for row in data["stakes"]:
            head = STAKE_ALL if row["right"] >= case_mod.CONFESS_AT else STAKE_SOME if row["right"] else STAKE_NONE
            color = GOOD if row["right"] else BAD
            reward = t("報酬 {reward}", reward=_money(row["reward"])) if row["reward"] else t(NO_REWARD)
            table.add_widget(kit.label(panels.markup([
                (t(head), panels.TEXT), (t(GAP) + reward + t(GAP) + t(TRUST_CHANGE, trust=signed(row["trust"])), color)]),
                panels.META, use_markup=True))
        table.add_widget(prose(kit, t(NAMING_AFTER), panels.TICK, panels.DIM))
        right.add_widget(table)
        count = len(box["placed"])
        ready = target is not None and count >= info["need"]
        words = t(NAMING_PICK) if target is None else t(NAMING_NEED, need=info["need"]) if not ready \
            else t(NAMING_SURE) if box["sure"] else t(NAMING_GO, name=target["name"], count=count)
        go = _pressable(kit, press_name if ready else (lambda: None),
                        color=(BAD if box["sure"] else PICKED) if ready else panels.FAINT)
        go.add_widget(kit.label(words, panels.BODY, (BAD if box["sure"] else PICKED) if ready else panels.DIM,
                                halign="center"))
        right.add_widget(go)
        back = _pressable(kit, lambda: box["view"].dismiss() if box["view"] is not None else None, color=panels.FAINT)
        back.add_widget(kit.label(t(NAMING_BACK), panels.BODY, panels.DIM, halign="center"))
        right.add_widget(back)
        body.add_widget(left)
        body.add_widget(right)
        return body

    # ------------------------------------------------------------ あの晩の真相
    def open_truth(index):
        box["replay"] = index
        render()

    def truth_person(kit, person, truth):
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.widget import Widget
        bands = truth["bands"]
        head = BoxLayout(orientation="horizontal", spacing=kit.px(10))
        face = _face(kit, person.get("face"))
        if face is not None:
            face.pos_hint = {"top": 1}
            head.add_widget(face)
        who = kit.stack(spacing=2)
        who.pos_hint = {"top": 1}
        who.add_widget(kit.label(person["name"], panels.BODY))
        who.add_widget(prose(kit, t(TRUTH_CULPRIT) if person["culprit"] else person["tell"], panels.TICK,
                             BAD if person["culprit"] else panels.DIM))
        head.add_widget(who)
        said = night_said(kit)
        if person["culprit"]:
            first, last = person["span"]
            bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=kit.px(36))
            for band in range(len(bands)):
                if not first <= band <= last:
                    bar.add_widget(Widget())
                    continue
                here = band == truth["crime"]
                cell = BoxLayout(orientation="vertical", padding=(kit.px(10), kit.px(6)))
                cell.add_widget(kit.label(t(TRUTH_CRIME) if here else t(TRUTH_OUT), panels.BODY,
                                          panels.TEXT if here else panels.DIM, wrap=False))
                bar.add_widget(kit.framed(cell, color=CRIME_FILL if here else panels.FAINT,
                                          fill=CRIME_FILL if here else None))
            said.add_widget(bar)
        else:
            said.add_widget(span_bar(kit, dict(person, place=person["at"]), bands, t(NIGHT_NOWHERE), blank=""))
        if person["lie"]:
            said.add_widget(kit.label(struck(t(TRUTH_SAID, place=person["said"])), panels.META, panels.DIM,
                                      use_markup=True))
            why = t(TRUTH_MOTIVE, reason=person["why"]) if person["culprit"] else t(QUOTED, words=person["why"])
            said.add_widget(prose(kit, why, panels.META))
        else:
            said.add_widget(kit.label(t(TRUTH_SAME), panels.META, panels.DIM))
        return night_fit(kit, night_line(kit, head, [said], kit.px(84)), who, said)

    def truth_story(truth):
        """真相の短い文章。犯人の1文と、居場所を偽った無実の者の1文ずつ。"""
        out = []
        for person in truth["people"]:
            if person["culprit"]:
                out.insert(0, t(TRUTH_STORY, place=person["said"], name=person["name"],
                                band=truth["bands"][truth["crime"]], item=truth["item"]))
            elif person["lie"]:
                out.append(t(TRUTH_STORY_OTHER, name=person["name"], place=person["at"]) if person["at"]
                           else t(TRUTH_STORY_ALONE, name=person["name"]))
        return out

    def truth_view(kit, truth):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(10))
        pieces = [(t(TRUTH_TITLE), panels.TEXT), (t(GAP) + t(CASE_HEAD, noun=truth["noun"]), panels.TEXT),
                  (t(GAP) + t(truth["word"]), GOOD if truth["solved"] else BAD)]
        if truth["reward"]:
            pieces.append((t(GAP) + t("報酬 {reward}", reward=_money(truth["reward"])), panels.DIM))
        pieces.append((t(GAP) + t(TRUST_CHANGE, trust=signed(truth["trust"])), panels.DIM))
        body.add_widget(kit.label(panels.markup(pieces), panels.NAME, use_markup=True))
        columns = BoxLayout(orientation="horizontal", spacing=kit.px(16))
        rows = kit.column(spacing=8)
        heads = []
        for index, band in enumerate(truth["bands"]):
            here = index == truth["crime"]
            cell = BoxLayout(orientation="vertical", padding=(kit.px(10), 0))
            cell.add_widget(kit.label(band + (t(GAP) + t(NIGHT_CRIME) if here else ""), panels.BODY,
                                      CAUTION if here else panels.TEXT, wrap=False))
            heads.append(cell)
        rows.add_widget(night_line(kit, kit.label("", panels.TICK), heads, kit.base * 1.6))
        for person in truth["people"]:
            rows.add_widget(truth_person(kit, person, truth))
        story = kit.stack(spacing=6)
        for line in truth_story(truth):
            story.add_widget(prose(kit, line))
        rows.add_widget(kit.barred(story, CAUTION, width=4))
        left = kit.scroller(rows)
        left.size_hint_x = 0.66
        right = BoxLayout(orientation="vertical", spacing=kit.px(12), size_hint_x=0.34)
        proofs = []
        for proof in truth["proofs"]:
            card = kit.framed(kit.stack(spacing=3, padding=10), color=GOOD if proof["right"] else panels.FAINT)
            card.add_widget(kit.label(panels.markup([
                (t(proof["label"]), GOOD if proof["right"] else panels.TEXT), (t(GAP) + proof["source"], panels.DIM)]),
                panels.META, use_markup=True))
            card.add_widget(prose(kit, proof["text"]))
            if proof["placed"]:
                card.add_widget(kit.label(t(TRUTH_PLACED) if proof["right"] else t(TRUTH_WRONG), panels.TICK,
                                          GOOD if proof["right"] else BAD))
            proofs.append(card)
        right.add_widget(kit.section(t(TRUTH_PROOFS), proofs, ""))
        trail = kit.card(spacing=4)
        trail.add_widget(kit.label(t(TRUTH_TRAIL), panels.NAME))
        if truth.get("days") is not None:
            trail.add_widget(kit.labeled(t("かかった日数"), t("{days}日", days=truth["days"])))
        trail.add_widget(kit.labeled(t("的外れ"), t("{count}回", count=truth["misses"])))
        if truth.get("strikes"):
            trail.add_widget(kit.labeled(t("重ねられた事件"), t(STRIKES_COUNT, count=truth["strikes"]), BAD))
        if len(truth.get("ranks") or []) == 2:
            before, after = truth["ranks"]
            trail.add_widget(kit.labeled(t("ギルドの信用"), t(before) if before == after
                                         else "{} → {}".format(t(before), t(after))))
        right.add_widget(trail)
        back = _pressable(kit, lambda: open_truth(None), color=PICKED)
        back.add_widget(kit.label(t(TRUTH_BACK), panels.BODY, PICKED, halign="center"))
        right.add_widget(back)
        columns.add_widget(left)
        columns.add_widget(right)
        body.add_widget(columns)
        return body

    def record_card(kit, data, index):
        card = kit.card()
        # 決着の語は原文のまま来る（色の判断は原文で見る）。出すときだけ引く
        color = GOOD if data["solved"] else BAD if data["word"] == view_mod.VERDICT_WORDS[case_mod.MISTAKEN] \
            else panels.DIM
        card.add_widget(kit.head(t(CASE_HEAD, noun=data["noun"]), sub=data.get("town", ""), sub_scale=panels.META,
                                 badge=(t(data["word"]), color)))
        if data.get("premise"):
            card.add_widget(kit.barred(prose(kit, data["premise"], panels.META, panels.DIM), panels.QUOTE))
        pieces = []
        if data.get("ago") is not None:
            pieces.append((t("{days}日前", days=data["ago"]) if data["ago"] else t("今日"), panels.DIM))
        if data.get("how"):
            pieces.append((t(GAP) + t(data["how"]), panels.DIM))
        if data.get("reward"):
            pieces.append((t("　報酬 {reward}", reward=_money(data["reward"])), None))
        if data.get("trust"):
            pieces.append((t("　信用 {trust}", trust="{:+d}".format(data["trust"])),
                           GOOD if data["trust"] > 0 else BAD))
        if data.get("strikes"):
            pieces.append((t("　重ねられた事件 {count}件", count=data["strikes"]), BAD))
        if pieces:
            card.add_widget(kit.label(panels.markup(pieces), panels.META, use_markup=True))
        for suspect in data["suspects"]:
            parts = [(suspect["name"], BAD if suspect["culprit"] else None)]
            if suspect["culprit"]:
                parts.append((t("　犯人"), BAD))
            if suspect["accused"]:
                parts.append((t("　名指しした"), panels.TEXT))
            parts += [(t("　崩した供述 {count}", count=suspect["broken"]), BROKEN_COLORS[min(3, suspect["broken"])]),
                      (t(GAP) + suspect["tell"], panels.DIM)]
            card.add_widget(kit.label(panels.markup(parts), panels.META, use_markup=True))
        if not data["revealed"]:
            card.add_widget(kit.label(t(HIDDEN_TRUTH), panels.TICK, panels.FAINT))
        elif data.get("truth"):
            look = _pressable(kit, lambda: open_truth(index), color=CAUTION, padding=8)
            look.add_widget(kit.label(t(TRUTH_BUTTON), panels.META, CAUTION, halign="center"))
            card.add_widget(look)
        return card

    def casebook(kit, data):
        from kivy.uix.boxlayout import BoxLayout
        body = BoxLayout(orientation="vertical", spacing=kit.px(12))
        rank = data["rank"]
        top = kit.card()
        tally = data["tally"]
        note = t("次の段まで {points}", points=rank["next"]) if rank.get("next") is not None else ""
        top.add_widget(kit.head(t("ギルドの信用"), sub=note, sub_scale=panels.META,
                                badge=(t(rank["name"]), GOOD),
                                caption=t("報酬 ×{rate}", rate="{:g}".format(rank["rate"]))))
        top.add_widget(kit.gauge([t(name) for name in data["ranks"]], rank["index"], GOOD,
                                 lit=lambda i: i <= rank["index"]))
        top.add_widget(kit.label(panels.markup([(t("解決 {count}", count=tally["solved"]), GOOD),
                                                (t("　誤認 {count}", count=tally["mistaken"]), BAD),
                                                (t("　打ち切り {count}", count=tally["abandoned"]), panels.DIM)]),
                                 panels.META, use_markup=True))
        body.add_widget(top)
        if data["records"]:
            body.add_widget(kit.flowing([record_card(kit, row, index) for index, row in enumerate(data["records"])]))
        else:
            from kivy.uix.widget import Widget
            body.add_widget(kit.label(t(EMPTY_RECORDS), panels.META, panels.DIM))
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
            tab.add_widget(kit.label(t(name), panels.BODY, panels.TEXT if on else panels.DIM, halign="center"))
            row.add_widget(tab)
        row.add_widget(Widget())
        if box["model"].get("active"):
            clock = kit.label(panels.markup(clock_pieces(box["model"])), panels.META, wrap=False, use_markup=True)
            clock.pos_hint = {"center_y": 0.5}
            row.add_widget(clock)
        return row

    def pick_tab(key):
        if box["tab"] != key or box["replay"] is not None:
            box["tab"], box["replay"] = key, None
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
        if data.get("active") and data.get("naming"):
            host.add_widget(naming(kit, data))
            return
        host.add_widget(tabs(kit))
        truth = data["records"][box["replay"]]["truth"] if box["replay"] is not None \
            and box["replay"] < len(data["records"]) else None
        if box["tab"] == view_mod.CASEBOOK and truth:
            host.add_widget(truth_view(kit, truth))
        elif box["tab"] == view_mod.CASEBOOK:
            host.add_widget(casebook(kit, data))
        elif box["tab"] == view_mod.NIGHT and data.get("active") and data.get("night"):
            host.add_widget(night(kit, data))
        elif data.get("active"):
            host.add_widget(notebook(kit, data))
        else:
            host.add_widget(kit.label(t(NO_CASE), panels.BODY, panels.DIM))
            host.add_widget(Widget())

    def build(kit):
        from kivy.uix.boxlayout import BoxLayout
        box["kit"] = kit
        box["host"] = BoxLayout(orientation="vertical", spacing=kit.px(10))
        render()
        return box["host"]

    title = CONFRONT_TITLE if model.get("confront") else NAMING_TITLE if model.get("naming") else TITLE
    box["view"] = panels.open_window(
        app, t(title), build, subtitle=subtitle_of(model), subtitle_inline=True, on_dismiss=on_dismiss,
        log_exc=(lambda msg: write("WARN " + msg)) if write is not None else None)
    return box["view"]


def _padded(kit, content, padding=12):
    from kivy.uix.boxlayout import BoxLayout
    wrap = BoxLayout(orientation="vertical", size_hint_y=None, padding=kit.px(padding))
    wrap.bind(minimum_height=wrap.setter("height"))
    wrap.add_widget(content)
    return wrap
