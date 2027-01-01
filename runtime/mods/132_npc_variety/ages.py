# -*- coding: utf-8 -*-
"""NPC の年齢（`age`）を、人物に合った値にする。

ゲームは、生成した NPC の `age` を全員 20 にする（GAME.md §2.23）。返答の型に年齢の欄が無く、定数を入れている。

生成の時（町と単体）:
    送る前     返答の型の人物に `age` の欄を足す（`with_age`）。年齢は、紹介や外見を書いた AI が決める
    返答の後   年齢を控える（`Born.remember`）。欄が空・範囲の外・外見の年頃と食い違う時は、`category` などの語から決める
    世界へ     ゲームは足した欄を読まない。人物が世界の辞書に入ったのを見て書く（`Born.settle`）。
               世界の辞書を保存する直前と、`Character` を組む直前。人物とは `look_description` の一致で結び付ける

既に居る人物（この版より前に生成された人物など）:
    立ち絵のプロンプトになる `look` の先頭には、ほぼ必ず `young woman`・`middle-aged man`・`old man` のような語がある。
    その語から年齢の幅を決め、幅の中から1つ選ぶ。`17 years old` と書いてあればその年齢にする。
    決める順   look_description の「四十路」のような、幅の狭い語 → look の語 → look_description の「老人」のような語
               → look の `man`・`woman`（大人としか分からない）
    書く先     セーブの `npcs/<id>/age` と、画面の人物（`Character.age`）
    書く時     初めて話して詳細が作られた直後と、ロードの後
    選ぶ値は id と名前で決まる。世界定義データから始め直しても、同じ人物は同じ年齢になる

- 20 は「まだ決まっていない」の値として扱い、20 の人物だけを変える。ほかの値は、人が決めた年齢とみなす。
  この MOD が決める年齢に 20 は使わない（ロードのたびに決め直さないように）
- 既に居る人物でも、詳細がまだ無ければ（`level_of_detail` が 1）、生成が終わってから書く
- 年齢の分かる語が無い人物（人形・全身を覆う鎧など）は 20 のまま

強さは年齢で変えない。ゲームは詳細の生成とレベルアップのたびに、最大 HP と攻撃力へ
`Character.check_age_status_decrease` の倍率を掛ける（65歳で 0.5、72歳から負。GAME.md §2.23）。
全員 20 歳の素のゲームでは NPC の倍率は必ず 1 なので、NPC には 1 を返す。主人公の倍率はゲームのまま。
設定で年齢を合わせない時も、年齢の決まった人物が残っているので外さない。
このフックが当たっていない間は、年齢を書かない（老人の最大 HP が負になる）。
"""

import random
import re
import sys
import threading
import typing

from instantale_modloader import frames, i18n, llm, loads

from . import twists

t = i18n.translator(__file__)

#: 返答の型に足す欄と、その説明。
FIELD = "age"
RULE = i18n.mark("見た目の年齢（歳）。category・description・look_description に書いた年頃に合う整数")
#: 欄を足す人物の型の見分け。ゲームの町と単体の型は、どちらもこの欄を持つ。
PERSON_FIELDS = {"category", "personality", "look_description"}
#: AI の書いた年齢として受け取る範囲と、外見の年頃からのずれの許容。
AGES, SLACK = (5, 99), 5
#: 町と単体の生成で決まった年齢を、世界に入るまで持つ人数。
BORN_LIMIT = 400
GENERATE_TARGET = "__main__:World.generate_character"
#: ゲームが生成した NPC に入れる年齢。
GAME_AGE = 20
#: 年齢から、最大 HP と攻撃力に掛ける倍率を返すゲームの関数。
DECREASE_TARGET = "scripts.characters:Character.check_age_status_decrease"

CHILD, TEEN, YOUNG, MIDDLE, OLD = (10, 14), (15, 19), (20, 34), (36, 58), (60, 76)
#: 大人としか分からない人物（`muscular man` など）。
ADULT = (25, 45)

_WHO = r"(?:\s+[a-z']+){0,3}?\s+(?:man|woman|men|women|male|female|lady|gentleman|person|adult)\b"
#: `look` の語 → 年齢の幅。同じ要素に2つあれば、先に書かれている方を採る。
LOOK_WORDS = tuple((re.compile(pattern, re.I), span) for pattern, span in (
    (r"\bteen(?:age[dr]?|s)?\b", TEEN),
    (r"\b(?:middle\s+aged?|mature)\b", MIDDLE),
    (r"\b(?:young|little)(?:\s+[a-z']+){0,2}?\s+(?:boy|girl)s?\b|\b(?:child|kid|toddler)\b", CHILD),
    (r"\byoung" + _WHO + r"|\byouth\b", YOUNG),
    (r"\b(?:old|aged|aging)" + _WHO + r"|\b(?:elderly|crone|grandmother|grandfather)\b", OLD),
))
#: 見た目の文にある、`look` の語より幅の狭い書き方（同梱の「年齢の見え方」の句と、年代の言い方）。
EXACT_WORDS = tuple((re.compile(pattern, re.I), span) for pattern, span in (
    (r"十代半ば|\bmid-teens\b", (14, 16)),
    (r"二十歳そこそこ|\bbarely twenty\b", (19, 22)),
    (r"二十代|\bin (?:his|her|their) twenties\b", (20, 29)),
    (r"三十路|三十代|\baround thirty\b|\bin (?:his|her|their) thirties\b", (30, 39)),
    (r"四十路|四十代|\b(?:his|her|their) forties\b", (40, 49)),
    (r"五十路|五十代|\bpast fifty\b|\b(?:his|her|their) fifties\b", (50, 59)),
    (r"六十路|六十代|\b(?:his|her|their) sixties\b", (60, 69)),
))
#: `look` に年齢の語が無い人物だけに使う、見た目の文の語。
TEXT_WORDS = tuple((re.compile(pattern), span) for pattern, span in (
    (r"老人|老婆|老女|老爺|初老|老いて", OLD),
    (r"中年", MIDDLE),
    (r"少年|少女", TEEN),
    (r"青年|若い(?:男|女)|若者", YOUNG),
))


#: 年齢の語がどこにも無い人物だけに使う、大人の語。
ADULT_WORDS = ((re.compile(r"\b(?:man|woman|male|female)\b", re.I), ADULT),)
#: `17 years old`・`17-year-old`（`_plain` を通した形）。
YEARS = re.compile(r"\b(\d{1,3}) years? old\b", re.I)


def _plain(text):
    """`middle-aged`・`young_girl`・`1old woman` を、空白で区切った語に揃える。"""
    return re.sub(r"\b\d+(?=[A-Za-z])", "", re.sub(r"[\s_-]+", " ", text))


def _first(words, text):
    """`text` の中で一番前にある語の幅。無ければ None。"""
    found = [(match.start(), index, span) for index, (pattern, span) in enumerate(words)
             for match in (pattern.search(text),) if match]
    return min(found)[2] if found else None


def span_of(look, look_description=""):
    """見た目から年齢の幅 `(下, 上)`。分からなければ None。"""
    text = look_description if isinstance(look_description, str) else ""
    exact = _first(EXACT_WORDS, text)
    if exact:
        return exact
    parts = [_plain(part) for part in (look if isinstance(look, (list, tuple)) else (look,)) if isinstance(part, str)]
    for part in parts:
        years = YEARS.search(part)
        if years:
            return (int(years.group(1)),) * 2
        span = _first(LOOK_WORDS, part)
        if span:
            return span
    return (_first(TEXT_WORDS, text) or _first(LOOK_WORDS, _plain(text))
            or next((span for span in (_first(ADULT_WORDS, part) for part in parts) if span), None))


def pick(rng, span):
    """幅の中の年齢。`GAME_AGE` は「まだ決まっていない」の値なので選ばない。選べなければ None。"""
    ages = [age for age in range(span[0], span[1] + 1) if age != GAME_AGE]
    return rng.choice(ages) if ages else None


def age_for(npc_id, npc, detailed=False):
    """セーブの人物1人の年齢。変えない人物なら None。

    `detailed` は、詳細が作られたと分かっている時に渡す。ゲームが `level_of_detail` を 2 にするのは、
    `generate_npc_detail` から戻った後になる（実機。VERIFICATION.md §3.178）。
    """
    if not isinstance(npc, dict) or npc.get("age") != GAME_AGE:
        return None
    config = npc.get("config")
    if not detailed and (not isinstance(config, dict) or config.get("level_of_detail") != 2):
        return None
    span = span_of(npc.get("look"), npc.get("look_description"))
    if span is None:
        return None
    return pick(random.Random("{}|{}".format(npc_id, npc.get("name"))), span)


def _npcs(app):
    save = getattr(app, "save_data_dict", None)
    npcs = save.get("npcs") if isinstance(save, dict) else None
    return npcs if isinstance(npcs, dict) else {}


def _characters(app):
    """`{id: Character}`。保存中の差し替えの型でも読めるように、`values` だけを使う。"""
    held = getattr(getattr(app, "world", None), "characters", None)
    try:
        people = list(held.values()) if hasattr(held, "values") else list(held or ())
    except (RuntimeError, TypeError):           # 別のスレッドが人物を足している最中
        return {}
    return {str(frames.field(one, "id")): one for one in people}


def settle(app, only=None, characters=None):
    """年齢を決めて書く。変えた人物の `[(名前, 年齢)]`。`only` は、詳細が作られたばかりの1人の id。"""
    npcs, changed = _npcs(app), []
    characters = _characters(app) if characters is None else characters
    for npc_id in [only] if only is not None else list(npcs):
        npc = npcs.get(npc_id)
        age = age_for(npc_id, npc, only is not None)
        if age is None:
            continue
        npc["age"] = age
        character = characters.get(str(npc_id))
        if character is not None:
            character.age = age
        changed.append((npc.get("name"), age))
    return changed


# ------------------------------------------------------------ 生成の時に決める
_MODELS = {}                 # (返答の型, 言語) → 年齢の欄を足した型。型は辞書が持つので、id が使い回されない


def _swap(kind, extend, made):
    """型の注釈 `kind` の中の人物の型を差し替えた注釈。変わらなければ `kind` そのもの。"""
    if llm.structure_fields(kind) is not None and isinstance(kind, type):
        return _widen(kind, extend, made)
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin in (list, tuple, dict) or origin is typing.Union or type(kind).__name__ == "UnionType":
        new = tuple(_swap(arg, extend, made) for arg in args)
        if any(one is not other for one, other in zip(new, args)):
            if origin is list:
                return typing.List[new[0]]
            if origin is tuple:
                return typing.Tuple[new]
            return typing.Dict[new] if origin is dict else typing.Union[new]
    return kind


def _widen(model, extend, made):
    """`model` の人物の型に欄を足した子の型。人物の型が中に無ければ `model` のまま。"""
    if model in made:
        return made[model]
    made[model] = model                     # 自分を含む型で止まるように
    fields = llm.structure_fields(model)
    if PERSON_FIELDS <= set(fields):
        made[model] = extend(model) or model
        return made[model]
    changed = {}
    for name, field in fields.items():
        kind = getattr(field, "annotation", None)
        new = _swap(kind, extend, made)
        if new is not kind:
            changed[name] = (new, field)
    if changed:
        made[model] = llm.model_factory()(model.__name__, __base__=model, **changed)
    return made[model]


def with_age(structure, lang):
    """返答の型の人物（入れ子の中も）に年齢の欄を足した型。足す所が無いか、足せなければ None。

    `llm.extend_structure` は1つの型の欄だけを足すので、町の返答のように人物が入れ子になった型は、外側の型も作り直す。
    足した型はどれも元の型の子で、欄を書かなかった返答も通る（`missing`）。
    """
    make = getattr(sys.modules.get("pydantic"), "Field", None)
    if not isinstance(structure, type) or llm.structure_fields(structure) is None or not callable(make):
        return None
    key = (structure, lang)
    if key not in _MODELS:
        rule = t(RULE, _lang=lang)
        got = _widen(structure, lambda model: llm.extend_structure(
            model, {FIELD: (int, make(..., description=rule))}, missing={FIELD: 0}), {})
        while len(_MODELS) >= 16:
            _MODELS.pop(next(iter(_MODELS)))
        _MODELS[key] = None if got is structure else got
    return _MODELS[key]


def born_age(person, rng, adult=False):
    """返答の人物1人の `(年齢, AI の書いた値か)`。決められなければ `(None, False)`。

    `adult` は、成人だけの種類の人物。
    """
    said = twists.field(person, FIELD)
    span = span_of([twists.field(person, "category")], twists.field(person, "look_description"))
    if span and adult:
        span = max(span[0], GAME_AGE + 1), max(span[1], YOUNG[1])
    if isinstance(said, int) and not isinstance(said, bool) and said != GAME_AGE and AGES[0] <= said <= AGES[1]:
        low, high = span or AGES
        if low - (0 if adult else SLACK) <= said <= (AGES[1] if low >= OLD[0] else high + SLACK):
            return said, True
    return (pick(rng, span) if span else None), False


class Born(object):
    """生成の時に決まった年齢。`store` はプロセスに1つの入れ物（注入し直しをまたぐ）。

    町の返答が届いた時点では人物の番号も、どのワールドの町かも分からない。同じ人物は世界とセーブの両方に
    入るので、1度書いても消さず、古いものから捨てる。
    """

    def __init__(self, store, ready):
        self.ages, self.lock, self.ready = store.setdefault("born", {}), threading.Lock(), ready

    def remember(self, look, age):
        with self.lock:
            self.ages.pop(look, None)
            self.ages[look] = age
            while len(self.ages) > BORN_LIMIT:
                self.ages.pop(next(iter(self.ages)))

    def put(self, npc):
        """人物の辞書1つ。書いた年齢か None。"""
        if not self.ages or not isinstance(npc, dict) or npc.get("age") != GAME_AGE:
            return None
        look = npc.get("look_description")
        age = self.ages.get(look) if isinstance(look, str) else None
        if age is None or not self.ready():
            return None
        npc["age"] = age
        return age

    def settle(self, world):
        """世界かセーブの辞書の人物に書く。書いた `[(名前, 年齢)]`。"""
        npcs = world.get("npcs") if self.ages and isinstance(world, dict) else None
        rows = list(npcs.values()) if isinstance(npcs, dict) else []
        return [(npc.get("name"), npc["age"]) for npc in rows if self.put(npc) is not None]


class Ages(object):
    """`install` の戻り値。ほかの部品のフックから呼ぶ口をまとめた物。"""

    def __init__(self, after_detail, born, settle, remember):
        self.after_detail, self.born, self.settle, self.remember = after_detail, born, settle, remember


def install(ctx, owner, enabled, write, store=None):
    """強さの倍率のフック・`Character` を組む直前のフック・ロードの後の処理を登録する。戻り値は `Ages`。

    `after_detail(app, character)` は詳細が作られた直後、`settle(world)` は世界の辞書を保存する直前、
    `remember([(人物, 成人だけの種類か), ...])` は返答の後に呼ぶ。
    """
    def ready():
        return owner in ((ctx.patches() or {}).get(DECREASE_TARGET) or [])

    born = Born({} if store is None else store, ready)

    def settle_world(world):
        log("世界に入った時", born.settle(world))

    def remember(people):
        rows, written = [], 0
        for person, adult in people:
            look = twists.field(person, "look_description")
            age, said = born_age(person, random, adult)
            if age is None or not isinstance(look, str) or not look:
                continue
            born.remember(look, age)
            written += said
            rows.append((twists.field(person, "name") or twists.field(person, "category"), age))
        log("生成（AI の書いた年齢 {}人）".format(written), rows)

    @ctx.wrap(GENERATE_TARGET, required=False, safe=True)
    def generate_character(orig, self, *args, **kwargs):
        try:
            value = frames.arg(args, kwargs, "character_value", 1)
            if born.put(value) is not None:
                log("世界に入った時", [(value.get("name"), value["age"])])
        except Exception:
            ctx.log_exc("npc variety: could not set the age of a new character")
        return orig(self, *args, **kwargs)

    def log(where, changed):
        if changed:
            write("[AGE] {} | {}人: {}".format(where, len(changed), "、".join(
                "{} {}".format(name, age) for name, age in changed[:40])))

    def loaded(call):
        if enabled() and ready():
            log("ロードの後", settle(call.app))

    def after_detail(app, character):
        npc_id = frames.field(character, "id")
        if enabled() and ready() and npc_id is not None:
            log("詳細の生成の後", settle(app, str(npc_id), {str(npc_id): character}))

    @ctx.wrap(DECREASE_TARGET, required=False, safe=True)
    def check_age_status_decrease(orig, self, *args, **kwargs):
        # 主人公だけは id を持たない
        if frames.field(self, "id") is not None:
            return 1
        return orig(self, *args, **kwargs)

    loads.on_settled(owner + ":ages", ctx, loaded, kinds=(loads.LOAD, loads.NEW_GAME), write=write, catch_up=True)
    return Ages(after_detail, born, settle_world, remember)
