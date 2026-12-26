# -*- coding: utf-8 -*-
"""依頼の地点を順路の順に進め、最終ボスを最後の地点で出す。

何が問題か
----------
依頼のエリアは地点の並び（`Quest.area.locations`）を持つが、審判へのプロンプトには現在地が在るだけで、
並びの順に進める決まりは無い。移動先（`move_to`）は返答の型の候補として渡るだけなので、
審判は地点を飛ばす・戻る・進まない・最後の地点より前で最終ボスを出す（GAME.md §2.9、VERIFICATION.md §3.168）。

何をするか
----------
入口を除く地点が2つ以上の依頼で、最後の地点に着くまでの間だけ働く。

    進むボタン   … 順路に次の地点が残っている間、選択肢のいちばん上に進む選択肢を1つ足す。
                    文は AI が場面に合わせて書いたもの（下の「進む選択肢の文」）。無ければ「次の地点へ進む」。
                    設定 SHOW_PLACE を入れると、文の後ろに「（地点の名前）」を付ける（既定は付けない）。
                    どのボタンを押したかは目印（`MARK`）で見分け、文は見ない。
                    押した回は、審判の返答によらず移動先を順路の次の地点にする。
                    ゲームの選択肢のうち、進むボタンと同じ文と、ただ進むだけの文（「先へ進む」「奥へ進む」など。
                    `PLAIN_ADVANCE`）は進むボタンに置き換える（同じ意味の選択肢を2つ並べない）。
                    審判が「次の地点へ進む」を真似て出した選択肢（その文か、それに地点の名前の括弧が付いた文）は外し、
                    それが入力の回も押した回と数える
    進む選択肢の文 … 選択肢を書かせるプロンプトの返答の型に欄（`LABEL_FIELD`）を1つ足し、進む選択肢の文をそこに書かせる。
                    ほかの選択肢と欄が分かれているので、文から進む選択肢を探さない
    選択肢の指示 … 順路に次の地点が残っている間、依頼中の選択肢を書かせるプロンプト（依頼の開始・審判・戦闘の後・出来事の結末）の
                    指示を「その場でできる行動だけを書く。移動や前進は書かない」に替え、審判には順路と次の地点を伝える。
                    進む選択肢は上の欄にだけ書かせる。進むボタンを押した回は、次の地点への移動であることも審判に伝える
    移動の行き先 … 審判が移動を返した回（`move_to` が現在地と違う）は、行き先を順路の次の地点に直す
    早すぎる結末 … 最後の地点より前で最終ボスへ進む返答（邂逅・最終ボスを含む戦闘・最終ボスを残した帰還）は、
                    何も起きない回に替えて保留する。最後の地点へ移る回の邂逅と最終ボス戦は通す
    最後の地点   … 最終ボスが残っている間、審判が最後の地点から前の地点へ移動を返した回は、移動を無しにする。
                    ほかの戦闘が残っていなければ、審判に、ここが順路の最後で、最終ボスはここに居ることを伝える
                    （進むボタンで最後の地点へ移る回も）
    頼んでいない撤退 … 最終ボスが残っている間、選択肢を押しただけの回に撤退か帰還が返ったら、何も起きない回に替えて
                    保留する（最後の地点でも）。自由入力の回の撤退は通し、帰還は撤退に替えて通す
                    （降りるときは自由入力で書く）
    最終ボス     … 最後の地点の最終ボス戦で、同じ最終ボスが複数体なら1体にして中央に置く

審判が移動を返さず、進むボタンも押していない回は、移動先に触らない（同じ地点で調べる・漁るを続けられる）。
進むボタンはゲームの選択肢（`QuestPhaseManager`）の写しで、文言だけが違う。
押した文がそのまま審判への入力になる（GAME.md §2.9）ので、自前の spec は作らない。
進む選択肢の文はメモリにだけ持つ。セーブを読み直した直後は、次に AI が書くまで「次の地点へ進む」を出す。

触らない場合
------------
- 現在地が順路にも入口にも当たらない・順路を読めない・依頼のエリアの外
- 順路の次の地点が、その回の `move_to` の候補（返答の型）に無い（保留もしない。進む手段の無い保留を作らない）
- 入力が GM コール
- 最後の地点（最終ボスはそのまま通る。中ボスが残っていれば `412_` が先に出す）。
  審判が進むボタンを真似て出した選択肢だけは、最後の地点でも外す

保留は進むボタンと必ず組で出す（保留の回の選択肢にもボタンが並ぶ）ので、同じ地点から出られない回は作らない。

`412_` より先（内側）に適用する。最後の地点より前では保留が先に効き、`412_` には何も起きない回が渡る。
英語の表示でも当たるよう、包みは `llm.wrap_prompt` で言語別のモジュールにも立てる（TECH.md §5.3）。
"""

import dataclasses
import re
import sys
import typing
import unicodedata

from instantale_modloader import battles, choices, frames, i18n, llm, prompts, ui

t = i18n.translator(__file__)

OWNER = "414_quest_dungeon_route"
LOG_BASENAME = "quest_dungeon_route.log"
TARGET = "scripts.llm.llm_manager:quest_referee_with_free_action"
ENEMY_DISPLAY_TARGET = "scripts.hud.new_hud:InstanTaleHUD.update_enemy_display"
#: 審判の関数の引数の並び（リコンの signatures）。
REFEREE_ARGS = ("quest_data", "quest_log", "enemies_info", "party",
                "accompany_backgrounds", "skill_dict", "item_dict", "player_action")
#: 依頼中の選択肢の spec（GAME.md §2.9）。
QUEST_SPEC = "QuestPhaseManager"

KIND_BATTLE = "battle"
KIND_FINAL = "encounter_final_boss"
KIND_RETURN = "return_after_completion"
KIND_RETIRE = "retire_from_the_quest"
KIND_FREE = "call_free_action"
KIND_NOTHING = "nothing_happens"

#: 進むボタンに行き先の地点の名前を出すか（設定。既定は出さない）。
SHOW_PLACE = False

#: 進むボタンの目印。押されたボタンが進むボタンかを、文でなくこれで見分ける。
MARK = "mod_quest_route_advance"
#: 選択肢を書かせる返答の型に足す欄。進む選択肢の文を AI に書かせる。
LABEL_FIELD = "next_location_choice"
#: 地点の名前を出す形（設定 SHOW_PLACE）。押すとこの文が審判への入力になる。
LABEL_WITH_PLACE = i18n.mark("{label}（{place}）")
#: AI が進む選択肢の文を書いていないときの文言。
#: 審判がボタンの文言を真似て、この文だけか、地点の名前の括弧を付けた選択肢を出すことがある（VERIFICATION.md §3.168）。
#: その形の入力（`like_advance`）の回は進むボタンを押した回として扱い、審判が出した選択肢からは外す（最後の地点でも）。
ADVANCE_PLAIN = i18n.mark("次の地点へ進む")
#: 保留した回の地の文と、ゲームの選択肢の代わりに出す選択肢。舞台の物を書かない。
HOLD_NARRATION = i18n.mark("周囲を警戒し、道の先を見据えた。")
MOVE_NARRATION = i18n.mark("周囲を警戒しながら、先へ進んだ。")
LOOK_AROUND = i18n.mark("周囲を調べる")

#: ただ進むだけの選択肢の文。進むボタンと同じ意味なので、ボタンにまとめる（最後の地点より前だけ）。
#: 行き先・進み方を書いた文（「塔の奥へ進む」「慎重に進む」）は当てない。その場面の選択肢として残す。
PLAIN_ADVANCE = (
    re.compile(r"^(?:さらに|更に|もっと|そのまま)?(?:(?:先|奥|前|次|次の(?:地点|場所|エリア))(?:へ|に)と?)?"
               r"(?:進む|進もう|前進する|足を進める|向かう|行く|移動する)[。.!！]?$"),
    re.compile(r"^(?:先を急ぐ|前進)[。.!！]?$"),
    re.compile(r"^(?:go|move|press|push|proceed|continue|head|advance)"
               r"(?:\s+(?:on|onward|onwards|forward|ahead|deeper|further|farther|in))*[.!]?$", re.IGNORECASE),
    re.compile(r"^(?:go|move|head|proceed|advance|continue)(?:\s+on)?\s+to\s+the\s+next\s+"
               r"(?:location|area|place|point)[.!]?$", re.IGNORECASE),
)

#: 依頼中の選択肢を書かせる頼み（GAME.md §2.9）。順路に次の地点が残っている間、選択肢の指示を替える。
REFEREE_MANAGER = "quest_referee_with_free_action"
BATTLE_SUMMARY_MANAGER = "quest_battle_log_summarizer"
EVENT_EVALUATE_MANAGER = "field_event_evaluator"
EVENT_RESOLVE_MANAGER = "quest_referee_event_resolve"
START_MANAGER = "quest_starter"
CHOICE_MANAGERS = (REFEREE_MANAGER, BATTLE_SUMMARY_MANAGER, EVENT_EVALUATE_MANAGER, EVENT_RESOLVE_MANAGER,
                   START_MANAGER)

#: ゲームのプロンプトの目印（日本語の形。ほかの言語の形はローダの窓口 prompts が引き直す）。行ごと替える。
BATTLE_CHOICES_LINE = "これからプレイヤーがクエストの続行としてとりうる1-2つの行動の選択肢"
EVENT_CHOICES_LINE = "本イベントの終了後、現在のクエスト下でプレイヤーがとりうる1-2つの行動の選択肢"
HERE_LINE = "- 現在地:"
START_CHOICES_LINE = "また、それに対してプレイヤーがとりうる1-2つの行動の選択肢をそれぞれ数文字で設定しろ。"
#: 行の途中だけを替える目印（出来事の判定の `event_end` の行は効果の説明まで1行に続く）。言語ごとの形は訳の表に置く。
EVENT_END_CHOICES = i18n.mark("次の行動として1から2個、数文字の選択肢(先へ進むなど)を生成する。", _ctx="prompt")

#: 替えた後の指示。舞台の物を書かない。
#: 書かせたくない文の例（「先へ進む」など）は載せない。量子化の強いモデルは、禁止の例をそのまま選択肢に書いた
#: （VERIFICATION.md §3.168）。
BATTLE_CHOICES_RULE = i18n.mark(
    "3. これからプレイヤーがその場でとりうる1-2つの行動の選択肢をそれぞれ数文字で設定する(例: 周囲を調べる)。"
    "移動や前進を表す選択肢は書かない(移動の選択肢は別の項目で扱う)。",
    _ctx="prompt")
START_CHOICES_RULE = i18n.mark(
    "また、それに対してプレイヤーがその場でとりうる1-2つの行動の選択肢をそれぞれ数文字で設定しろ(例: 周囲を調べる)。"
    "移動や前進を表す選択肢は書かない(移動の選択肢は別の項目で扱う)。",
    _ctx="prompt")
EVENT_END_CHOICES_RULE = i18n.mark(
    "次の行動として1から2個、その場でできる行動の数文字の選択肢(周囲を調べるなど)を生成する。"
    "移動や前進を表す選択肢は書かない(移動の選択肢は別の項目で扱う)。",
    _ctx="prompt")
EVENT_CHOICES_RULE = i18n.mark(
    "  - choices: 本イベントの終了後、プレイヤーがその場でとりうる1-2つの行動の選択肢をそれぞれ数文字で設定。"
    "移動や前進を表す選択肢は書かない(移動の選択肢は別の項目で扱う)。",
    _ctx="prompt")
#: 審判の現在地の行の後に足す2行。
ROUTE_NOTE = i18n.mark(
    "- 地点の順路: {route}。地点はこの順に1つずつ進む。ここから移動する場合の移動先は'{next}'。",
    _ctx="prompt")
REFEREE_CHOICES_RULE = i18n.mark(
    "- 選択肢(next_choices など)にはその場でできる行動だけを書く。"
    "移動や前進を表す選択肢は書かない(移動の選択肢は別の項目で扱う)。"
    "field_eventの選択肢はこの限りでない。",
    _ctx="prompt")
#: 進む選択肢の文を書く欄の説明。返答の型の欄と、プロンプトの選択肢の指示の後ろの両方に置く
#: （OpenAI 互換サーバーの経路では、型の説明がモデルに届かない）。
LABEL_RULE = i18n.mark(
    "next_location_choiceには、この後に次の地点へ進む行動を表す選択肢の文を、場面の続きとして自然な数文字で1つ書く。"
    "地点の名前は書かない。",
    _ctx="prompt")
#: 進むボタンを押した回に、審判へ伝える行。文は場面に合わせたもの（「穴の奥へ進む」など）なので、移動の意味を添える。
PRESSED_NOTE = i18n.mark("- 今回のプレイヤーの行動は、次の地点'{next}'への移動である。", _ctx="prompt")
#: 最後の地点に居る回と、進むボタンで最後の地点へ移る回に、審判へ伝える行。
#: 依頼の概要が最終ボスの居場所を別の地点に書いていると、審判は最後の地点で最終ボスを出さず、
#: 雑魚や出来事を続ける（VERIFICATION.md §3.168）。
#: ほかの戦闘が残っている間に伝えると、それを飛ばして最終ボスを出すので、`only_boss_left` の回だけ足す。
LAST_NOTE = i18n.mark("- '{place}'は順路の最後の地点で、その先の地点は無い。ラスボス{bosses}が居るのは'{place}'である。",
                      _ctx="prompt")
#: 順路の地点の区切り。
ROUTE_ARROW = " → "

#: 進むボタンの文の後ろに続いてよいもの（NFKC の後の形）。地点の名前の括弧と、文末の記号だけ。
#: 「次の地点へ進む前に周囲を調べる」のように文が続くものは、別の行動として扱う。
ADVANCE_TAIL = re.compile(r"\s*(?:\((?:[^()]|\([^()]*\))*\))?\s*[。.!！]?")

#: 入力がこの語を含む回は触らない（GM コール）。
GM_CALL_WORDS = ("gmコール", "gm call", "gm-call")

_MISSING = object()


# --------------------------------------------------------------- 読む
def field(obj, name, default=None):
    """辞書でも属性でも読む。無ければ `default`。"""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return frames.attr(obj, name, default)


def names_of(value):
    """名前の並び。文字列の並び・名前を鍵にした辞書・`name` を持つ物の並びを受ける。"""
    if isinstance(value, dict):
        return [key for key in value if isinstance(key, str) and key]
    if not isinstance(value, (list, tuple)):
        return []
    found = []
    for item in value:
        if isinstance(item, (list, tuple)):
            found.extend(names_of(item))
            continue
        name = item if isinstance(item, str) else field(item, "name")
        if isinstance(name, str) and name:
            found.append(name)
    return found


def route_of(quest):
    """順路（地点の名前の並び）。2つ以上の、重なりの無い名前でなければ None。"""
    raw = field(field(quest, "area"), "locations")
    if not isinstance(raw, (list, tuple)) or len(raw) < 2:
        return None
    if any(not isinstance(name, str) or not name for name in raw) or len(set(raw)) != len(raw):
        return None
    return list(raw)


def position(route, here, facility_type=None, area_name=None):
    """順路の何番目に居るか。入口は -1。どちらでもなければ None。

    入口は順路に入らない施設で、名前は「<エリアの名前> - 入口」（英語の表示では「 - Entrance」）。
    """
    if not isinstance(here, str) or not here:
        return None
    if here in route:
        return route.index(here)
    if facility_type == "entrance":
        return -1
    if isinstance(area_name, str) and area_name and here.startswith(area_name + " - "):
        return -1
    return None


def remaining_bosses(quest):
    return names_of(field(quest, "remaining_boss_list"))


def only_boss_left(quest):
    """最終ボスのほかに戦闘が残っていないか。残りを読めなければ False。

    ゲームの審判への決まり「ラスボス以外に残り戦闘が無い場合には強制的にラスボス戦を開始する」と同じ条件。
    """
    normal = field(quest, "remaining_normal_battle_count")
    return (bool(remaining_bosses(quest)) and not names_of(field(quest, "remaining_miniboss_list"))
            and isinstance(normal, int) and normal <= 0)


def boss_names(quest):
    """依頼の最終ボスの名前の並び（重なりなし）。読めなければ、残っている最終ボスの並び。

    `Quest.boss` は `{"type": "boss", "data": {"name": …}}` の辞書1つ（GAME.md §2.9）。その並びでも読む。
    """
    value = field(quest, "boss")
    found = []
    for entry in value if isinstance(value, (list, tuple)) else [value]:
        name = field(field(entry, "data"), "name") or field(entry, "name")
        if isinstance(name, str) and name:
            found.append(name)
    return list(dict.fromkeys(found or remaining_bosses(quest)))


def parts_of(result):
    """(statement, resolution)。"""
    statement = field(result, "game_master_statement")
    return statement, field(statement, "turn_resolution")


def is_gm_call(action):
    if not isinstance(action, str):
        return False
    text = unicodedata.normalize("NFKC", action).casefold()
    return any(word in text for word in GM_CALL_WORDS)


def is_early_final(resolution, bosses):
    """最後の地点より前で出たら保留する返答か。邂逅・残りの最終ボスを含む戦闘・最終ボスを残した帰還。"""
    kind = field(resolution, "type")
    if kind == KIND_FINAL:
        return True
    if kind == KIND_RETURN:
        return bool(bosses)
    if kind == KIND_BATTLE:
        return bool(set(names_of(field(resolution, "enemies"))) & set(bosses))
    return False


# --------------------------------------------------------------- 返答の型
def replaced(obj, **changes):
    """1つ以上の項目を替えた写し。作れなければ None。元の物は書き換えない。"""
    if isinstance(obj, dict):
        return dict(obj, **changes)
    if obj is None:
        return None
    for method in ("model_copy", "copy"):          # pydantic v2 / v1
        copier = frames.attr(obj, method, None)
        if callable(copier):
            try:
                return copier(update=changes)
            except Exception:
                pass
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        try:
            return dataclasses.replace(obj, **changes)
        except Exception:
            return None
    replace = frames.attr(obj, "_replace", None)   # namedtuple
    if callable(replace):
        try:
            return replace(**changes)
        except Exception:
            return None
    return None


def _fields(model):
    for name in ("model_fields", "__fields__"):
        fields = frames.attr(model, name, None)
        if isinstance(fields, dict) and fields:
            return fields
    return {}


def _annotations(field_info):
    for name in ("annotation", "outer_type_", "type_"):
        value = frames.attr(field_info, name, None)
        if value is not None:
            yield value


def _walk(annotation):
    """注釈の中の型と Literal の値を辿る。戻りは (型の並び, Literal の値の並び)。"""
    classes, literals, pending, seen = [], [], [annotation], set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, type):
            classes.append(node)
            continue
        args = typing.get_args(node)
        if typing.get_origin(node) is typing.Literal:
            literals.extend(args)
        else:
            pending.extend(args)
    return classes, literals


def destinations(statement):
    """その回の `move_to` の候補。型から読めなければ None（辞書の返答など。候補を確かめられない）。"""
    info = _fields(type(statement)).get("move_to")
    if info is None:
        return None
    found = []
    for annotation in _annotations(info):
        found.extend(value for value in _walk(annotation)[1] if isinstance(value, str))
    return found or None


def turn_model(statement, kind, *needs):
    """その回の返答の型のうち、`type` が `kind` で、項目 `needs` を持つ型。無ければ None。"""
    info = _fields(type(statement)).get("turn_resolution")
    if info is None:
        return None
    for annotation in _annotations(info):
        for model in _walk(annotation)[0]:
            fields = _fields(model)
            if "type" not in fields or any(name not in fields for name in needs):
                continue
            kinds = []
            for inner in _annotations(fields["type"]):
                kinds.extend(_walk(inner)[1])
            if kind in kinds:
                return model
    return None


def turn_kind(result):
    """審判の返答の種類（`battle` など）。読めなければ None。"""
    return field(parts_of(result)[1], "type")


def build_turn(statement, resolution, kind, **values):
    """種類が `kind` の回。戻りは (回, 理由)。その回の型で組めなければ (None, 理由)。"""
    if isinstance(resolution, dict):
        return dict(values, type=kind), None
    model = turn_model(statement, kind, *values)
    if model is None:
        return None, "no {} model in this turn's schema".format(kind)
    try:
        return model(type=kind, **values), None
    except Exception as exc:
        return None, "the schema refused the replacement ({})".format(type(exc).__name__)


def build_nothing(statement, resolution, next_choices):
    """何も起きない回。戻りは (回, 理由)。組めなければ (None, 理由)。"""
    return build_turn(statement, resolution, KIND_NOTHING, next_choices=list(next_choices))


def like_advance(text, stem):
    """進むボタンの文か、それを真似た文か（`stem` だけか、`stem` に地点の名前の括弧が付いた文）。"""
    if not isinstance(text, str) or not stem:
        return False
    text, stem = (unicodedata.normalize("NFKC", value).strip() for value in (text, stem))
    return text.startswith(stem) and ADVANCE_TAIL.fullmatch(text[len(stem):]) is not None


def same_as_advance(text, stem):
    """進むボタンと同じ意味の文か。ボタンの文・それを真似た文・ただ進むだけの文（`PLAIN_ADVANCE`）。"""
    if like_advance(text, stem):
        return True
    if not isinstance(text, str):
        return False
    text = unicodedata.normalize("NFKC", text).strip()
    return any(pattern.match(text) for pattern in PLAIN_ADVANCE)


def label_text(value, route):
    """AI が書いた進む選択肢の文を、ボタンに出せる形にする。使えなければ None。

    順路の地点の名前を含む文は使わない。行き先は順路の次に決まっているので、別の地点の名前だと行き先と合わず、
    次の地点の名前でも、名前を出すかは設定（SHOW_PLACE）が決める。
    """
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or any(place in text for place in route):
        return None
    return text


def same_text(left, right):
    """見た目の同じ文か（全角と半角、前後の空白の違いだけを無視する）。"""
    if not isinstance(left, str) or not isinstance(right, str):
        return False
    left, right = (unicodedata.normalize("NFKC", value).strip() for value in (left, right))
    return bool(left) and left == right


def without_places(resolution, route, fallback, stem=None, plain=False):
    """選択肢から地点の名前そのものと、進むボタンを真似た文を外した写し。外す物が無ければ None。

    `plain` が真なら、ただ進むだけの文（`PLAIN_ADVANCE`）も外す（最後の地点より前。進むボタンが在る）。

    地点の名前の選択肢は、押しても行き先が順路の次に直る（名前と行き先が合わない）。進むボタンが代わりになる。
    全部を外すことになるなら `fallback` を1つ残す（進むボタンはゲームの選択肢の写しなので、元が1つ要る）。
    """
    current = field(resolution, "next_choices")
    if not isinstance(current, (list, tuple)):
        return None
    same = same_as_advance if plain else like_advance
    kept = [choice for choice in current
            if not (isinstance(choice, str) and (choice.strip() in route or same(choice, stem)))]
    if len(kept) == len(current):
        return None
    return replaced(resolution, next_choices=kept or [fallback])


# --------------------------------------------------------------- 書き換える
def rewrite(result, quest, index, route, pressed, texts, chosen=False):
    """審判の返答を順路に合わせる。戻りは (返答, ログ用の説明)。替えないときは受け取った `result` のまま。

    `index` は順路の中の現在地（入口は -1）。`pressed` は進むボタンを押した回か。
    `chosen` は入力が選択肢の押下だった回か（自由入力なら偽）。
    `texts` は `{"hold": 地の文, "move": 地の文, "look": 選択肢, "advance": 進むボタンの文の書き出し}`。
    """
    statement, resolution = parts_of(result)
    if statement is None or resolution is None:
        return result, None
    kind = field(resolution, "type")
    bosses = remaining_bosses(quest)
    # 選択肢を押しただけなのに撤退か帰還が返った回。最終ボスが残っている間は保留する（降りるときは自由入力で書く）
    unasked = bool(chosen) and kind in (KIND_RETIRE, KIND_RETURN) and bool(bosses)
    # 自由入力で降りると書いた回に、審判が撤退でなく帰還を返した。最終ボスが残っているので、撤退として通す
    stay = False
    if kind == KIND_RETURN and bosses and not chosen and not pressed:
        retire, why = build_turn(statement, resolution, KIND_RETIRE)
        new_statement = replaced(statement, turn_resolution=retire) if retire is not None else None
        new_result = (replaced(result, game_master_statement=new_statement)
                      if new_statement is not None else None)
        if new_result is not None:
            return new_result, "{} -> {} (typed)".format(kind, KIND_RETIRE)
        stay = True             # 撤退に替えられない。下で保留するが、降りたい回なので先へは進めない
    if index >= len(route) - 1:
        # 最後の地点。返答はそのまま通し、頼んでいない撤退の保留と、進むボタンを真似た選択肢を外すことだけする
        if unasked:
            nothing, why = build_nothing(statement, resolution, [texts["look"]])
            if nothing is None:
                return result, "{} passed: {}".format(kind, why)
            changes = {"turn_resolution": nothing}
            if isinstance(field(statement, "narration"), str):
                changes["narration"] = texts["hold"]
            new_statement = replaced(statement, **changes)
            outer = {"game_master_statement": new_statement}
            if field(result, "party_member_statements", _MISSING) is not _MISSING:
                outer["party_member_statements"] = []
            new_result = replaced(result, **outer) if new_statement is not None else None
            if new_result is None:
                return result, "{} passed: the result could not be copied".format(kind)
            return new_result, "{} held (chosen, not typed) | at {!r}".format(kind, route[-1])
        changes, notes = {}, []
        trimmed = without_places(resolution, (), texts["look"], texts.get("advance"))
        if trimmed is not None:
            changes["turn_resolution"] = trimmed
            notes.append("advance look-alikes dropped from the choices")
        # 最終ボスが残っている間は、最後の地点から前の地点へ戻さない（依頼を出る回・上位の GM に渡す回は触らない）
        wanted = field(statement, "move_to")
        if (bosses and kind not in (KIND_RETIRE, KIND_FREE, KIND_RETURN)
                and isinstance(wanted, str) and wanted and wanted != route[-1]):
            changes["move_to"] = None
            notes.append("move_to {!r} -> None (stays at the last location)".format(wanted))
        new_statement = replaced(statement, **changes) if changes else None
        new_result = (replaced(result, game_master_statement=new_statement)
                      if new_statement is not None else None)
        if new_result is None:
            return result, None
        return new_result, "{} | at {!r}".format("; ".join(notes), route[-1])
    here = route[index] if index >= 0 else None
    target = route[index + 1]
    allowed = destinations(statement)
    if allowed is not None and target not in allowed:
        return result, "{} passed: {!r} is not a destination this turn".format(kind, target)

    wanted = field(statement, "move_to")
    moving = not stay and (pressed or (isinstance(wanted, str) and bool(wanted) and wanted != here))
    to_last = moving and index + 1 == len(route) - 1
    early = is_early_final(resolution, bosses)
    if early and to_last and kind != KIND_RETURN:
        early = False       # 移る先が最後の地点。着いた先で最終ボスが出るのは順路どおり
    # 進むボタンを押したのに、依頼を降りる・上位の GM を呼ぶ返答が来た回も、何も起きない回に替えて進める
    swap = early or (pressed and kind in (KIND_RETIRE, KIND_FREE)) or unasked
    if not swap and kind in (KIND_RETIRE, KIND_FREE, KIND_RETURN):
        return result, None         # 依頼を出る・上位の GM に渡す回。移動先を直す意味が無い

    changes, notes = {}, []
    if swap:
        nothing, why = build_nothing(statement, resolution, [texts["look"]])
        if nothing is None:
            return result, "{} passed: {}".format(kind, why)
        changes["turn_resolution"] = nothing
        if isinstance(field(statement, "narration"), str):
            changes["narration"] = texts["move"] if moving else texts["hold"]
        notes.append("{} held".format(kind))
    else:
        # 選択肢は移った先で並ぶ。最後の地点へ移る回は、最後の地点と同じく真似た文だけを外す（進むボタンはもう出ない）
        trimmed = without_places(resolution, () if to_last else route, texts["look"], texts.get("advance"),
                                 plain=not to_last)
        if trimmed is not None:
            changes["turn_resolution"] = trimmed
            notes.append("advance look-alikes dropped from the choices" if to_last
                         else "place names and plain advances dropped from the choices")
    if stay and isinstance(wanted, str) and wanted != here:
        changes["move_to"] = None
        notes.append("move_to {!r} -> None".format(wanted))
    if moving and wanted != target:
        changes["move_to"] = target
        notes.append("move_to {!r} -> {!r}".format(wanted, target))
    if not changes:
        return result, None

    new_statement = replaced(statement, **changes)
    if new_statement is None:
        return result, "{} passed: the statement could not be copied".format(kind)
    outer = {"game_master_statement": new_statement}
    if swap and field(result, "party_member_statements", _MISSING) is not _MISSING:
        outer["party_member_statements"] = []
    new_result = replaced(result, **outer)
    if new_result is None:
        return result, "{} passed: the result could not be copied".format(kind)
    return new_result, "{} | at {!r}{}".format("; ".join(notes), here, " (advance pressed)" if pressed else "")


# --------------------------------------------------------------- 最終ボスを1体に
def is_instance_of(key, boss):
    """敵の鍵が、その最終ボスの個体か。同じ名前か、名前の後ろに番号だけが付いた鍵。"""
    if key == boss:
        return True
    if not isinstance(key, str) or not key.startswith(boss):
        return False
    return key[len(boss):].isdigit()


def singularize(enemies, bosses):
    """最終ボス1種類だけの戦闘を、最初の1体だけにする。戻りは (替えたか, 説明)。`enemies` を書き換える。

    残すのは最初の個体（作られた能力値のまま）。鍵は番号の無い名前にする。
    ほかの敵が混ざる・最終ボスが1種類でない・もう1体で番号も無いなら触らない。
    """
    if len(bosses) != 1 or not isinstance(enemies, dict) or not enemies:
        return False, None
    boss = bosses[0]
    keys = list(enemies)
    if not all(is_instance_of(key, boss) for key in keys):
        return False, None
    if keys == [boss]:
        return False, None
    kept = enemies[keys[0]]
    before = dict(enemies)
    try:
        enemies.clear()
        enemies[boss] = kept
    except Exception:
        enemies.clear()
        enemies.update(before)
        raise
    if isinstance(kept, dict):
        if "name" in kept:
            kept["name"] = boss
    elif frames.attr(kept, "name", None) is not None:
        try:
            setattr(kept, "name", boss)
        except Exception:
            pass
    return True, "{!r} -> [{!r}]".format(keys, boss)


def center(widget):
    """敵の絵を横の中央に置く。置けたら True。"""
    hints = frames.attr(widget, "pos_hint", None)
    if isinstance(hints, dict):
        centered = {key: value for key, value in hints.items()
                    if key not in ("x", "right", "center_x", "center")}
        centered["center_x"] = 0.5
        widget.pos_hint = centered
        return True
    parent = frames.attr(widget, "parent", None)
    if parent is None:
        return False
    widget.center_x = parent.x + parent.width / 2.0
    return True


# ----------------------------------------------------------------- 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    noted = set()

    #: 直前に押された選択肢の文と、それが進むボタンだったか。文が審判の入力と同じなら、その回は選択肢の押下（自由入力ではない）
    last_press = {"text": None, "advance": False}
    #: AI が最後に書いた進む選択肢の文と、その依頼。依頼が替わったら使わない
    label = {"quest": None, "text": None}
    #: 審判を呼んでいる間だけ真。進むボタンを押した回か（プロンプトの書き換えが読む）
    turn = {"advance": False}

    def note_once(key, line):
        if key not in noted:
            noted.add(key)
            write(line)

    def world_text(text, **values):
        return t(text, _lang=i18n.context().world, **values)

    def ai_label(quest):
        """AI が書いた進む選択肢の文。この依頼の物が無ければ None。"""
        return label["text"] if quest is not None and label["quest"] is quest else None

    def advance_label(text, place):
        return world_text(LABEL_WITH_PLACE, label=text, place=place) if SHOW_PLACE else text

    def where(app, quest):
        """(順路, 順路の中の現在地)。働かない場面なら (None, None)。"""
        route = route_of(quest)
        if route is None:
            return None, None
        area = ui.current_area(app)
        quest_area = field(quest, "quest_area_id")
        if quest_area is None or str(field(area, "id")) != str(quest_area):
            return None, None
        facility = ui.current_facility(app)
        index = position(route, field(facility, "name"), field(facility, "facility_type"),
                         field(field(quest, "area"), "name"))
        return (route, index) if index is not None else (None, None)

    def live_quest(app):
        return frames.attr(app, "current_quest_data", None) if app is not None else None

    # ---- 審判の返答
    @llm.wrap_prompt(ctx, TARGET, required=False, safe=True)
    def referee(orig, *args, **kwargs):
        # 押下の覚えは、この回が通す回でも失敗する回でも、ここで使い切る（次の自由入力の回へ持ち越さない）
        chosen_text, advance = last_press["text"], last_press["advance"]
        last_press["text"], last_press["advance"] = None, False
        action = frames.arg(args, kwargs, "player_action", REFEREE_ARGS)
        stem = world_text(ADVANCE_PLAIN)
        chosen = isinstance(action, str) and chosen_text == action.strip()
        # 進むボタンは目印で見分ける。ただ進むだけの文（自由入力で書いた「先へ進む」など）も、押した回として扱う
        pressed = (chosen and advance) or same_as_advance(action, stem)
        turn["advance"] = pressed and not is_gm_call(action)
        try:
            result = orig(*args, **kwargs)
        finally:
            turn["advance"] = False
        quest = frames.arg(args, kwargs, "quest_data", REFEREE_ARGS)
        if result is None or quest is None:
            return result
        if is_gm_call(action):
            write("GM call; passed")
            return result
        app = ui.find_app()
        if live_quest(app) is not quest:
            return result
        route, index = where(app, quest)
        if route is None:
            note_once(("no route", id(quest)), "no route to follow here; passed (locations={!r})".format(
                field(field(quest, "area"), "locations")))
            return result
        texts = {"hold": world_text(HOLD_NARRATION), "move": world_text(MOVE_NARRATION),
                 "look": world_text(LOOK_AROUND), "advance": stem}
        new_result, detail = rewrite(result, quest, index, route, pressed, texts, chosen)
        if turn_kind(new_result) != turn_kind(result):
            label["text"] = None        # 保留した回。AI の文は、替える前の展開の続きとして書かれている
        if detail:
            write("{} | step {}/{}".format(detail, index + 1, len(route)))
        return new_result

    # ---- 進むボタン
    def pressed_button(app, entry, _index):
        """審判へ渡る選択肢（依頼中の `QuestPhaseManager`）の文を覚える（自由入力はここを通らない）。押下は止めない。

        戦闘・出来事・戦利品などのボタンは審判を通らない。覚えると次の自由入力の回まで残るので、前の覚えごと消す。
        """
        text = field(entry, "text")
        if live_quest(app) is None or ui.spec_cls_name(entry) != QUEST_SPEC or not isinstance(text, str):
            last_press["text"], last_press["advance"] = None, False
        else:
            last_press["text"], last_press["advance"] = text.strip(), bool(field(entry, MARK))
        return None

    def ahead(app):
        """(順路, 現在地)。進むボタンを出す場面（依頼中で、順路に次の地点が残っている）でなければ (None, None)。"""
        quest = live_quest(app)
        if quest is None:
            return None, None
        route, index = where(app, quest)
        if route is None or index >= len(route) - 1:
            return None, None
        return route, index

    def is_plain(entry, stem, written=None):
        """進むボタンに置き換えるゲームの選択肢か。ただ進むだけの文か、進むボタンに出す文 `written` と同じ文。"""
        text = field(entry, "text")
        return ui.spec_cls_name(entry) == QUEST_SPEC and (same_as_advance(text, stem) or same_text(text, written))

    def tidy(app, buttons):
        """ゲームの選択肢のうち、ただ進むだけの文を1つにして先頭へ寄せる（`offer` が進むボタンに置き換える）。

        1つは必ず残す。全部を消すと、セーブの選択肢が空になり、進むボタンの写しの元も無くなる。
        """
        if not isinstance(buttons, list):
            return
        stem = world_text(ADVANCE_PLAIN)
        if ahead(app)[0] is None:
            # 最後の地点: 審判のほかの生成（戦闘の後など）が進むボタンを真似た選択肢だけ外す。次の地点はもう無い
            quest = live_quest(app)
            route, index = where(app, quest) if quest is not None else (None, None)
            if route is None:
                return
            fake = [entry for entry in buttons
                    if ui.spec_cls_name(entry) == QUEST_SPEC and like_advance(field(entry, "text"), stem)]
            rest = [entry for entry in buttons if not any(entry is one for one in fake)]
            if fake and any(ui.spec_cls_name(entry) == QUEST_SPEC for entry in rest):
                buttons[:] = rest
            return
        written = ai_label(live_quest(app))
        same = [entry for entry in buttons if is_plain(entry, stem, written)]
        if not same or (len(same) == 1 and buttons[0] is same[0]):
            return
        buttons[:] = [same[0]] + [entry for entry in buttons if not any(entry is one for one in same)]

    def offer(app, view):
        route, index = ahead(app)
        if route is None:
            return None
        place, stem, written = route[index + 1], world_text(ADVANCE_PLAIN), ai_label(live_quest(app))
        first = view.buttons[0] if view.buttons else None
        if first is not None and is_plain(first, stem, written):
            # ただ進むだけの選択肢が在る。並べずに、その場所（先頭）で進むボタンに置き換える。
            # 欄に書かれた文が無ければ、その選択肢の文のまま出す（審判が真似た「次の地点へ進む（地点の名前）」は固定の文に）
            text = written or (stem if like_advance(field(first, "text"), stem) else field(first, "text"))
            return [choices.Choice(advance_label(text, place), base=first, replace=True, marks={MARK: True})]
        base = view.find(QUEST_SPEC)
        if base is None:
            return None
        return [choices.Choice(advance_label(written or stem, place), base=base, place=choices.FIRST,
                               marks={MARK: True})]

    choices.provide(ctx, None, offer=offer, refresh=tidy, intercept=pressed_button, owner=OWNER)

    # ---- 選択肢の指示
    window = prompts.window(OWNER, ctx, CHOICE_MANAGERS, write=write)

    def ask_label(p, rule):
        """返答の型に、進む選択肢の文の欄を足す。足せたら真。足せない回は、進むボタンが固定の文になるだけ。

        欄を書かない LLM（スキーマを守らない互換サーバー）でも、審判の返答は通す（`missing`。固定の文になる）。
        """
        pydantic_module = sys.modules.get("pydantic")
        make = getattr(pydantic_module, "Field", None)
        if p.req.structure is None or not callable(make):
            return False
        child = llm.extend_structure(p.req.structure, {LABEL_FIELD: (str, make(..., description=rule))},
                                     missing={LABEL_FIELD: ""})
        if child is None:
            return False
        p.req.structure = child
        p.req.memo[OWNER] = live_quest(ui.find_app())
        return True

    @window.edit
    def choice_rules(p):
        """順路に次の地点が残っている間、進む選択肢を書かせない（VERIFICATION.md §3.168）。

        替える文を持つ言語（日本語と `lang/` の表の言語）のプロンプトだけを触る。
        目印が無いプロンプトは触らない（窓口が `modloader.log` に1回書く）。
        ここを通るのは選択肢を書かせる生成だけなので、控えた進む選択肢の文は先に捨てる。欄を足せなかった回と
        生成が失敗した回に、前の場面の文を出さない（書けた回は `read_label` が控え直す）。
        """
        label["text"] = None
        if p.lang != "ja" and p.lang not in t.languages():
            return
        def text(source, **values):
            return t(source, _ctx="prompt", _lang=p.lang, **values)

        app = ui.find_app()
        quest = live_quest(app)
        route, index = where(app, quest) if quest is not None else (None, None)
        if route is None:
            return
        last_note = text(LAST_NOTE, place=route[-1], bosses=", ".join(
            "'{}'".format(name) for name in remaining_bosses(quest))) if only_boss_left(quest) else ""
        if index >= len(route) - 1:
            if last_note and p.manager == REFEREE_MANAGER and p.line(HERE_LINE, role="user").after(last_note):
                note_once(("last note", id(quest)), "last location note added: {}".format(route[-1]))
            return

        done = False
        rule = text(LABEL_RULE)
        if p.manager == REFEREE_MANAGER:
            lines = [text(ROUTE_NOTE, route=ROUTE_ARROW.join("'{}'".format(place) for place in route),
                          next=route[index + 1])]
            if turn["advance"]:
                lines.append(text(PRESSED_NOTE, next=route[index + 1]))
                if last_note and index + 1 == len(route) - 1:
                    lines.append(last_note)
            lines += [text(REFEREE_CHOICES_RULE), "- " + rule]
            done = bool(p.line(HERE_LINE, role="user").after("\n".join(lines)))
        elif p.manager == BATTLE_SUMMARY_MANAGER:
            done = bool(p.line(BATTLE_CHOICES_LINE, role="user").replace(text(BATTLE_CHOICES_RULE) + " " + rule))
        elif p.manager == START_MANAGER:
            done = bool(p.line(START_CHOICES_LINE, role="user").replace(text(START_CHOICES_RULE) + "\n" + rule))
        elif p.manager == EVENT_RESOLVE_MANAGER:
            # ほかの言語では、地図が別の行（要約の行）を候補に挙げることがある。選択肢の行だけを替える
            # 出来事が続く回のプロンプトにはこの行が無い（見落としに数えない）
            spot = p.line(EVENT_CHOICES_LINE, role="user") if p.find(EVENT_CHOICES_LINE, role="user") else None
            done = bool(spot and "choices" in spot.text and spot.replace(text(EVENT_CHOICES_RULE) + "\n  - " + rule))
        elif p.manager == EVENT_EVALUATE_MANAGER:
            done = bool(p.sub(re.escape(text(EVENT_END_CHOICES)),
                              lambda _m: text(EVENT_END_CHOICES_RULE) + " " + rule, role="user", count=1))
            if not done:
                note_once(("no mark", p.manager, p.lang),
                          "WARN the choices instruction of {} ({}) was not found (game text changed?)".format(
                              p.manager, p.lang))
        if done:
            asked = ask_label(p, rule)
            write("choices instruction replaced: {} ({}) | step {}/{}{}".format(
                p.manager, p.lang, index + 1, len(route), "" if asked else " | no label field"))

    @window.answer
    def read_label(req):
        """AI が書いた進む選択肢の文を控える。使えない回は控えを消す（前の場面の文を出さない）。"""
        quest = req.memo.get(OWNER)
        if quest is None:
            return
        raw = (llm.as_dict(req.result) or {}).get(LABEL_FIELD)
        text = label_text(raw, route_of(quest) or ())
        label["quest"], label["text"] = quest, text
        write("advance label: {!r}{} | {}".format(
            text, "" if text else " (answered {!r})".format(raw), req.manager_name))

    # ---- 最後の地点の最終ボス戦
    def at_last_boss_battle(app):
        """最後の地点の最終ボス戦なら、依頼の最終ボスの名前の並び。違えば None。"""
        quest = live_quest(app)
        if quest is None or not frames.attr(app, "in_boss_battle", False):
            return None
        route, index = where(app, quest)
        if route is None or index != len(route) - 1:
            return None
        return boss_names(quest)

    def battle_started(call):
        app = call.app
        bosses = at_last_boss_battle(app)
        if not bosses:
            return
        if len(bosses) != 1:
            note_once(("bosses", tuple(bosses)), "final boss not made single: {} bosses in the quest {!r}".format(
                len(bosses), bosses))
        changed, detail = singularize(frames.attr(app, "current_enemy_dict", None), bosses)
        if changed:
            write("final boss made single: {}".format(detail))

    battles.on(OWNER, ctx, (battles.START,), after=battle_started, write=write)

    @ctx.wrap(ENEMY_DISPLAY_TARGET, required=False, safe=True)
    def enemy_display(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        app = ui.find_app()
        bosses = at_last_boss_battle(app)
        enemies = frames.attr(app, "current_enemy_dict", None)
        if not bosses or len(bosses) != 1 or not isinstance(enemies, dict) or list(enemies) != bosses:
            return result
        images = frames.attr(self, "enemy_images", None)
        widget = images.get(bosses[0]) if isinstance(images, dict) else None
        if widget is not None:
            center(widget)
        return result

    ctx.log("quest dungeon route: installed")
