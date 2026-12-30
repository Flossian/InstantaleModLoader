# -*- coding: utf-8 -*-
"""街の出来事の規則。ゲームには触らない（ゲーム抜きの検査で全部通せる）。

表・起こり方・段の進み方・値段の率・控えの形を持つ。
遊び方は DOC.md、決めた仕様と控えの形（他の MOD との取り決め）は VERIFICATION.md §3.97。
"""

BUY = "買価"
SELL = "売価"
#: 値段の効き目の品の区分。ゲームの `item_type` と `item_detail` から決める（`category_of`）。
#: 食べ物（food・drink）はゲームでは大半が healing_item に入っているので、`item_type` だけでは分けない
#: （GAME.md の品の分類の節）。
CATEGORIES = ("weapon", "wearable", "medicine", "food", "utility", "material")
FOOD_DETAILS = ("food", "drink")
STAGES = (1, 2, 3)
STAGE_NAMES = {1: "兆し", 2: "悪化", 3: "深刻"}
END_PLAYER = "player"
END_RIVAL = "rival"
END_NATURAL = "natural"
PENDING = "pending"
ACTIVE = "active"
ENDED = "ended"
HISTORY_LIMIT = 20
BUCKET_KEYS = ("events", "seq", "next_roll_day", "cooldown", "cleanup")
EVENT_KEYS = ("id", "area", "area_name", "kind", "stage", "status", "started", "stage_day",
              "ended", "end_by", "end_by_name", "quest", "goods", "tries", "text", "told", "good", "stage_name",
              "pleas", "taken")
#: `summary` は版1 の1文（段に依らない）。版2 からは段ごとの `summary_<段>` を書かせる
TEXT_KEYS = ("name", "summary", "summary_1", "summary_2", "summary_3", "summary_4",
             "arrive_1", "arrive_2", "arrive_3", "arrive_4", "shop", "shop_turn", "settled", "quest", "rumor")

ALL = None      # 効き目の品の種類で「全品」
GOODS = "goods"  # 効き目の品の種類で「発生のときに選んだ1種」

#: 出来事の表の置き場所。同梱は `incidents.default.json`（同じフォルダに `incidents.json` があればそちらを読む。
#: `120_` の名簿・`132_` の種と同じ）、足す出来事は `kinds\` に1ファイル1出来事。
#: 書き方は DOC.md「出来事を足す」、読み方の決まりは VERIFICATION.md §3.97「出来事の表」。
DEFAULT_FILE = "incidents.default.json"
#: 同梱の表の、日本語でない世界で使う文（`incidents.default.<言語>.json`）。数・段の数・調子は日本語の表のまま、
#: 文の欄（name / what / examples / quest / stages の name と arrive / shop / shop_turn / settled / rumor）だけを持つ。
#: 日本語の世界は読まない。足した出来事（`kinds\`）と手元の表（`incidents.json`）の文はどの言語でも書いたまま使う。
TEXTS_FILE = "incidents.default.{lang}.json"
#: 言語ごとの文の表の手元版（`TEXTS_FILE` から `.default` を抜いた名前。あればこちらを読む。`120_` の `npc.en.json` と同じ分け方）。
#: 書き換えた同梱の表は、GUI の更新が上書きの前にこの名前へ改名して残す（TECH.md §3.1.1.1）。
USER_TEXTS_FILE = "incidents.{lang}.json"
TEXT_LANGUAGES = ("en",)
TEXT_FIELDS = ("name", "what", "examples", "quest", "shop", "shop_turn", "settled", "rumor")
USER_FILE = "incidents.json"
EXTRA_DIRNAME = "kinds"
SIZES = ("village", "town", "city")
TONES = ("good", "bad", "calm")
GOODS_KEYS = ("all", "random")

#: 頼み手になる施設の種類（主の居る種類のうち、街の誰もが入れるもの。GAME.md §2.15「`facility_type`」）。
ASKER_TYPES = ("inn", "guild", "administrative_office", "medical_facility", "general_store", "specialty_shop",
               "blacksmith")
#: 頼み手の立場。当事者（自分の困りごととして頼む）と、最後の段で加わる宿屋・ギルド・役所。
PARTY, INN, GUILD, OFFICE = "party", "inn", "guild", "office"
TOWN_ROLES = {"inn": INN, "guild": GUILD, "administrative_office": OFFICE}
#: 当事者の施設が街に1つも無いとき（と、表に書いていない出来事）の当事者。
DEFAULT_ASKER = "inn"
OFFICE_TYPE = "administrative_office"
PLEA_STAGE = 2      # この段から頼みに来る（1段目は知らせだけ）

# 1つの出来事（ファイルを読んだ後の形。窓・段・値段の処理はこれだけを見る）:
#   key       控えに書く英名（世界観に依らない。取り決め）
#   name      抽象の呼び名（LLM が書けなかったとき・窓の既定）
#   what      LLM に渡す説明（何が起きたか）
#   examples  世界ごとの例（LLM に渡す）
#   size      起こりやすさが 3 になる規模（village/town/city の並び）。"any" はどの規模でも 2
#   weight    起こりやすさの倍率
#   quest     解決の依頼の中身（LLM が書けなかったとき）。None なら依頼を作らない（良い出来事）
#   stages    段の名前の並び。into はその段へ移るときの言い方、tones は窓の色の調子
#   effects   値段の効き目 [(品の種類の並び or ALL or GOODS, "buy"/"sell", (段ごとの %))]
#   inn       宿代の効き目（段ごとの %）か None
#   arrive    街に着いたときの1行（段ごと。LLM が書けなかったときの文）
#   askers    当事者の施設の種類の並び（`ASKER_TYPES`。左から順に、主の居る最初の種類が当事者）
#   office    最後の段で役所も頼むか（役所の側が原因の出来事は False）
#   end / ended / shop / shop_turn / settled / rumor   収まるまでの言い方・終わった欄の言い方・LLM が書けなかったときの文
#             （`shop_turn` は値段の向きが途中で変わる出来事の、変わった後の店の1行。無ければ `shop`）


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(round(value))


def parse_kind(data, where=""):
    """ファイルの1件を読む。`(出来事 or None, 読めなかった理由の並び)`。

    `{"key": …, "enabled": false}` だけのものは「止める」印として `(None, [])` ではなく
    `({"key": …, "enabled": False}, [])` を返す（同梱の出来事を止めるのに使う）。
    """
    problems = []
    if not isinstance(data, dict):
        return None, ["{}: 出来事は {{…}} で書く".format(where)]
    key = _text(data.get("key"))
    if not key or not all(ch.isascii() and (ch.isalnum() or ch == "_") for ch in key):
        return None, ["{}: key は英数字と _ で書く（{!r}）".format(where, data.get("key"))]
    where = "{} {}".format(where, key).strip()
    enabled = data.get("enabled", True) is not False
    if not enabled and set(data) <= {"key", "enabled"}:
        return {"key": key, "enabled": False}, []
    for field in ("name", "what"):
        if not _text(data.get(field)):
            problems.append("{}: {} が無い".format(where, field))
    size = data.get("size", "any")
    if size != "any":
        size = [s for s in (size if isinstance(size, list) else [size]) if s in SIZES]
        if not size:
            problems.append("{}: size は any か village / town / city の並び".format(where))
    weight = data.get("weight", 1)
    if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight < 0:
        problems.append("{}: weight は 0 以上の数".format(where))
        weight = 1
    stages = data.get("stages")
    if not isinstance(stages, list) or not stages:
        problems.append("{}: stages に段を1つ以上書く".format(where))
        stages = []
    count = len(stages)
    names, into, tones, arrive, inn = [], [], [], [], []
    effects = {}
    for index, stage in enumerate(stages):
        at = "{} の {}段目".format(where, index + 1)
        if not isinstance(stage, dict):
            problems.append("{}: 段は {{…}} で書く".format(at))
            continue
        names.append(_text(stage.get("name")))
        if not names[-1]:
            problems.append("{}: name が無い".format(at))
        tone = stage.get("tone")
        if tone not in TONES:
            problems.append("{}: tone は good / bad / calm".format(at))
        tones.append(tone if tone in TONES else "bad")
        verb = _text(stage.get("into"))
        if index and not verb:
            problems.append("{}: into（この段へ移るときの言い方）が無い".format(at))
        into.append(verb or None)
        arrive.append(_text(stage.get("arrive")))
        if not arrive[-1]:
            problems.append("{}: arrive が無い".format(at))
        rate = _number(stage.get("inn", 0))
        inn.append(rate if rate is not None else 0)
        for entry in stage.get("prices") or []:
            goods = entry.get("goods") if isinstance(entry, dict) else None
            if goods == "all":
                target = ALL
            elif goods == "random":
                target = GOODS
            elif isinstance(goods, list) and goods and all(g in CATEGORIES for g in goods):
                target = tuple(goods)
            else:
                problems.append("{}: prices の goods は all / random / 品の種類の並び（{}）".format(
                    at, "・".join(CATEGORIES)))
                continue
            for side in ("buy", "sell"):
                if side not in entry:
                    continue
                rate = _number(entry.get(side))
                if rate is None:
                    problems.append("{}: prices の {} は数".format(at, side))
                    continue
                rates = effects.setdefault((target, side), [0] * count)
                rates[index] += rate
    askers = data.get("askers", [])
    askers = askers if isinstance(askers, list) else [askers]
    if not all(name in ASKER_TYPES for name in askers):
        problems.append("{}: askers は施設の種類（{}）の並び".format(where, "・".join(ASKER_TYPES)))
    office = data.get("office_asks", True)
    if not isinstance(office, bool):
        problems.append("{}: office_asks は true か false".format(where))
    if problems:
        return None, problems
    quest = data.get("quest")
    kind = {"key": key, "enabled": enabled, "name": _text(data.get("name")), "what": _text(data.get("what")),
            "examples": _text(data.get("examples")), "size": size if size == "any" else tuple(size),
            "weight": float(weight), "quest": _text(quest) or None,
            "stages": tuple(names), "into": tuple(into), "tones": tuple(tones),
            "effects": [(target, side, tuple(rates)) for (target, side), rates in effects.items()],
            "inn": tuple(inn) if any(inn) else None, "arrive": tuple(arrive),
            "end": _text(data.get("end")) or "収まる", "ended": _text(data.get("ended")) or "自然に収まった",
            "shop": _text(data.get("shop")), "shop_turn": _text(data.get("shop_turn")),
            "settled": _text(data.get("settled")), "rumor": _text(data.get("rumor")),
            "askers": tuple(askers), "office": office}
    return kind, []


def _read_json(path):
    import json
    with open(path, encoding="utf-8-sig") as fh:          # 手で直して BOM が付いても読む
        return json.load(fh)


def load_kinds(default_path, extra_dir=None, unreadable=None, broken=None):
    """同梱の表と、足した出来事のフォルダを読む。`(出来事の並び, 読めなかった理由の並び)`。

    足した出来事は同じ key の同梱の出来事を差し替え、`enabled: false` だけのものは止める。
    止めた出来事も `enabled: False` で並びに残す（新しくは起こさないが、進行中の分は最後まで進む。
    設定画面で切ったときと同じ。`use_kinds` が起こす候補から外す）。
    読めなかった出来事だけを飛ばし、ほかはふだんどおり使う。
    `unreadable` に list を渡すと、開けなかった・JSON として読めなかった・表の形でなかったファイルのパスを積む。
    `broken` に list を渡すと、読めたが書き損じで飛ばした出来事のあるファイルのパスを積む。
    """
    import os
    problems = []
    kinds = {}
    try:
        rows = _read_json(default_path)
    except (OSError, ValueError) as exc:
        rows = []
        problems.append("{}: 読めない（{}）".format(os.path.basename(default_path), exc))
        if unreadable is not None:
            unreadable.append(default_path)
    if not isinstance(rows, list):
        problems.append("{}: 表は [ … ] で書く".format(os.path.basename(default_path)))
        rows = []
        if unreadable is not None:
            unreadable.append(default_path)
    for index, row in enumerate(rows):
        kind, found = parse_kind(row, "{} の{}件目".format(os.path.basename(default_path), index + 1))
        problems += found
        if kind is not None:
            kinds[kind["key"]] = kind
        elif broken is not None:
            broken.append(default_path)
    names = []
    if extra_dir and os.path.isdir(extra_dir):
        names = sorted(name for name in os.listdir(extra_dir) if name.lower().endswith(".json"))
    for name in names:
        try:
            data = _read_json(os.path.join(extra_dir, name))
        except (OSError, ValueError) as exc:
            problems.append("kinds\\{}: 読めない（{}）".format(name, exc))
            if unreadable is not None:
                unreadable.append(os.path.join(extra_dir, name))
            continue
        kind, found = parse_kind(data, "kinds\\{}".format(name))
        problems += found
        if kind is None:
            if broken is not None:
                broken.append(os.path.join(extra_dir, name))
            continue
        if "stages" not in kind:                    # 止める印だけ
            if kind["key"] in kinds:
                kinds[kind["key"]] = dict(kinds[kind["key"]], enabled=False)
            continue
        kinds[kind["key"]] = kind
    return list(kinds.values()), problems


#: 起こす候補（止めた出来事を除く）。
KINDS = []
#: 英名 → 出来事。止めた出来事も入る（進行中の分の段・値段・文を引くため）。
KIND_BY_KEY = {}
PROBLEMS = []
#: 最後に読み直したとき、開けなかった・読めなかった表のファイルと、書き損じで出来事を飛ばしたファイル。
#: 在れば「表に無い種類」を片付けない
#: （読めないだけで進行中の出来事と依頼を終わらせると、控えに書かれて表を直しても戻らない）。
UNREADABLE = []


def use_kinds(kinds, problems=()):
    """読んだ表を使う（同じリスト・辞書を書き換えるので、先に import した側にも効く）。"""
    kinds = list(kinds)
    KINDS[:] = [kind for kind in kinds if kind.get("enabled", True)]
    KIND_BY_KEY.clear()
    KIND_BY_KEY.update((kind["key"], kind) for kind in kinds)
    PROBLEMS[:] = list(problems)


def known(event):
    """控えの出来事の種類が表にあるか（`kinds\\` から消した出来事は無い）。"""
    return isinstance(event, dict) and event.get("kind") in KIND_BY_KEY


#: 言語 → {英名: 文の欄}（`TEXTS_FILE` を読んだもの。`localized` が出来事に重ねる）。
KIND_TEXTS = {}


def load_kind_texts(path):
    """言語ごとの文の表を読む。`({英名: 文の欄}, 読めなかった理由の並び)`。文字列でない欄・段の並びでない欄は飛ばす。"""
    import os
    try:
        rows = _read_json(path)
    except (OSError, ValueError) as exc:
        return {}, ["{}: 読めない（{}）".format(os.path.basename(path), exc)]
    if not isinstance(rows, list):
        return {}, ["{}: 表は [ … ] で書く".format(os.path.basename(path))]
    found = {}
    for row in rows:
        if not isinstance(row, dict) or not _text(row.get("key")):
            continue
        texts = {field: _text(row.get(field)) for field in TEXT_FIELDS if isinstance(row.get(field), str)}
        stages = row.get("stages")
        if isinstance(stages, list) and all(isinstance(stage, dict) for stage in stages):
            texts["stages"] = tuple(_text(stage.get("name")) for stage in stages)
            texts["arrive"] = tuple(_text(stage.get("arrive")) for stage in stages)
        found[_text(row["key"])] = texts
    return found, []


def localized(kind, lang=None):
    """出来事 `kind` に、言語 `lang` の文の表（`KIND_TEXTS`）を重ねた写し。表に無ければ `kind` のまま。

    重ねるのは空でない欄だけ。段の名前と着いたときの文は段の数が同じときだけ（足した出来事で段の数が違えば原文）。
    解決の依頼の中身は日本語の表に依頼がある出来事だけ（良い出来事に依頼を作らせない）。
    """
    texts = (KIND_TEXTS.get(lang) or {}).get(kind.get("key")) if isinstance(kind, dict) and lang else None
    if not texts:
        return kind
    out = dict(kind)
    for field in TEXT_FIELDS:
        value = texts.get(field)
        if not value or (field == "quest" and kind.get("quest") is None):
            continue
        out[field] = value
    for field in ("stages", "arrive"):
        value = texts.get(field)
        if value and len(value) == len(kind.get(field) or ()) and all(value):
            out[field] = value
    return out


def load_texts_of(mod_dir, lang):
    """言語 `lang` の文の表を読む。手元版（`USER_TEXTS_FILE`）があればそれ、読めなければ同梱（`TEXTS_FILE`）。

    `({英名: 文の欄} / どちらのファイルも無ければ None, 読めなかった理由の並び)`。
    """
    import os
    user = os.path.join(mod_dir, USER_TEXTS_FILE.format(lang=lang))
    shipped = os.path.join(mod_dir, TEXTS_FILE.format(lang=lang))
    problems = []
    if os.path.isfile(user):
        texts, problems = load_kind_texts(user)
        if not problems:
            return texts, []
        problems = problems + ["{} の代わりに {} を使う".format(os.path.basename(user), os.path.basename(shipped))]
    if not os.path.isfile(shipped):
        return None, problems
    texts, more = load_kind_texts(shipped)
    return texts, problems + more


def reload_kinds(mod_dir):
    """MOD のフォルダの表（手元の `incidents.json` か同梱の既定）と `kinds\\` を読み直して使う。
    読めなかった理由の並びを返す。同梱の表を使うときは、言語ごとの文の表（手元版 `USER_TEXTS_FILE` か同梱の `TEXTS_FILE`）も読む。"""
    import os
    table = os.path.join(mod_dir, USER_FILE)
    if not os.path.isfile(table):
        table = os.path.join(mod_dir, DEFAULT_FILE)
    unreadable, broken = [], []
    kinds, problems = load_kinds(table, os.path.join(mod_dir, EXTRA_DIRNAME), unreadable, broken)
    if table in unreadable and os.path.basename(table) != DEFAULT_FILE:
        # 手元の表が読めなければ同梱の表で動かす（読めないファイルは UNREADABLE に残す）
        fallback = os.path.join(mod_dir, DEFAULT_FILE)
        broken = []                                                 # 手元の表の分は使わないので数え直す
        kinds, more = load_kinds(fallback, os.path.join(mod_dir, EXTRA_DIRNAME), unreadable, broken)
        head = [p for p in problems if p.startswith(USER_FILE)]      # kinds\ の分は more に同じものがある
        problems = head + ["{} の代わりに {} を使う".format(USER_FILE, DEFAULT_FILE)] + more
    # 言語ごとの文は同梱の表の文の言い換えなので、同梱の表で動くときだけ重ねる（手元の表の文を同梱の訳で上書きしない）。
    # `kinds\` で同じ英名を別の呼び名に差し替えた出来事にも重ねない
    KIND_TEXTS.clear()
    if os.path.basename(table) == DEFAULT_FILE or table in unreadable:
        try:
            base = {_text(row.get("key")): _text(row.get("name"))
                    for row in _read_json(os.path.join(mod_dir, DEFAULT_FILE)) if isinstance(row, dict)}
        except (OSError, ValueError, TypeError, AttributeError):
            base = {}
        names = {kind["key"]: kind.get("name") for kind in kinds}
        for lang in TEXT_LANGUAGES:
            texts, more = load_texts_of(mod_dir, lang)
            if texts is not None:
                KIND_TEXTS[lang] = {key: value for key, value in texts.items()
                                    if key in names and base.get(key) and names[key] == base[key]}
                problems = problems + more
    use_kinds(kinds, problems)
    UNREADABLE[:] = list(dict.fromkeys(unreadable + broken))
    return problems


def kind_of(event_or_kind):
    if isinstance(event_or_kind, dict) and "stages" in event_or_kind:
        return event_or_kind
    if isinstance(event_or_kind, dict):
        return KIND_BY_KEY.get(event_or_kind.get("kind"))
    return None


def last_stage(event_or_kind):
    kind = kind_of(event_or_kind)
    return len(kind["stages"]) if kind else STAGES[-1]


def stage_name(event):
    """いまの段の名前（「兆し」「盛況」など）。表に無い出来事は控えに書いた名前。"""
    kind = kind_of(event)
    if kind is None:
        return event.get("stage_name") or STAGE_NAMES.get(_int(event.get("stage"), 1), "")
    stage = min(max(_int(event.get("stage"), 1), 1), len(kind["stages"]))
    return kind["stages"][stage - 1]


def is_good(event_or_kind):
    """良い出来事か（解決の依頼を作らない）。"""
    kind = kind_of(event_or_kind)
    if kind is None:
        return bool(event_or_kind.get("good")) if isinstance(event_or_kind, dict) else False
    return kind.get("quest") is None


def stage_tones(event_or_kind):
    """段ごとの窓の色の調子（`good1`・`bad3`・`calm` など）。同じ調子が続く段は、後ろほど濃い番号。

    困り事の3段は bad1・bad2・bad3（黄・橙・赤）、良い出来事は good1・good2 の後に calm。
    1つだけの bad は一番重い色（バブルの崩壊）。
    `kinds\\` で bad を4段以上書いたときは、余った前の段を bad1 に揃える（窓の色の表は3色まで）。
    """
    kind = kind_of(event_or_kind)
    tones = kind["tones"] if kind else ("bad",) * STAGES[-1]
    out = []
    for tone in tones:
        if tone == "calm":
            out.append("calm")
            continue
        total = tones.count(tone)
        rank = sum(1 for prev in out if prev.startswith(tone)) + 1
        out.append("{}{}".format(tone, max(1, 3 - total + rank) if tone == "bad" else min(rank, 2)))
    return tuple(out)


def mark_stage(event):
    """控えに、良い出来事かといまの段の名前を書く（`339_` が段の名前を決め打ちせずに読むため）。"""
    event["good"] = is_good(event)
    event["stage_name"] = stage_name(event)


reload_kinds(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))


GOODS_NAMES = {"weapon": "武器", "wearable": "防具", "medicine": "薬の類",
               "food": "食べ物の類", "utility": "道具", "material": "素材"}


def category_of(item_type, item_detail=None):
    """値段の効き目の区分。ゲームの分類から決める。読めなければ None。"""
    if item_type in ("weapon", "wearable", "utility", "material"):
        return item_type
    if item_type in ("healing_item", "consumable"):
        if item_detail in FOOD_DETAILS:
            return "food"
        return "medicine" if item_type == "healing_item" else "utility"
    return None


# ------------------------------------------------------------ 控え
def new_bucket():
    return {"events": [], "seq": 0, "next_roll_day": None, "cooldown": {}, "cleanup": []}


def _int(value, default=None):
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def order_bucket(bucket):
    """書く直前に並びを固定する（セーブの項目の並びと同じく、読み手の表示を崩さないため）。"""
    fresh = new_bucket()
    out = {}
    for key in BUCKET_KEYS:
        value = bucket.get(key, fresh[key]) if isinstance(bucket, dict) else fresh[key]
        if key == "events":
            value = [order_event(event) for event in value if isinstance(event, dict)] \
                if isinstance(value, list) else []
        elif key == "cooldown":
            value = {str(area): _int(day, 0) for area, day in sorted(
                (value if isinstance(value, dict) else {}).items(), key=lambda item: _id_key(item[0]))}
        elif key == "cleanup":
            value = [str(quest) for quest in value] if isinstance(value, list) else []
        out[key] = value
    return out


def order_event(event):
    out = {key: event.get(key) for key in EVENT_KEYS}
    text = event.get("text") if isinstance(event.get("text"), dict) else {}
    out["text"] = {key: text.get(key) for key in TEXT_KEYS if text.get(key)}
    out["told"] = dict(event.get("told") or {}) if isinstance(event.get("told"), dict) else {}
    out["pleas"] = [{key: row.get(key) for key in PLEA_KEYS} for row in pleas_of(event)]
    taken = taken_of(event)
    out["taken"] = {key: taken.get(key) for key in TAKEN_KEYS} if taken else None
    return out


def _id_key(value):
    text = str(value)
    return (0, int(text)) if text.isdigit() else (1, text)


def events_of(bucket, status=None):
    events = bucket.get("events") if isinstance(bucket, dict) else None
    events = events if isinstance(events, list) else []
    return [event for event in events if isinstance(event, dict)
            and (status is None or event.get("status") == status)]


def live_in(bucket, area_id):
    """その街で効き目を出している出来事（1つまで）。無ければ None。"""
    for event in events_of(bucket, ACTIVE):
        if str(event.get("area")) == str(area_id):
            return event
    return None


def open_in(bucket, area_id):
    """その街でまだ終わっていない出来事（答え待ちも入る）。"""
    for event in events_of(bucket):
        if event.get("status") in (PENDING, ACTIVE) and str(event.get("area")) == str(area_id):
            return event
    return None


def event_by_id(bucket, event_id):
    for event in events_of(bucket):
        if event.get("id") == event_id:
            return event
    return None


# ------------------------------------------------------------ 起こり方
def weights(kinds, size, by_size=True):
    """`[(kind, 重み)]`。規模で起こりやすさを変えないなら全部 1。"""
    out = []
    for kind in kinds:
        if not by_size:
            weight = 1
        elif kind["size"] == "any":
            weight = 2
        elif size in kind["size"]:
            weight = 3
        else:
            weight = 1
        out.append((kind, weight * kind.get("weight", 1)))
    return out


def pick_kind(rng, kinds, size, by_size=True, exclude=()):
    rows = [(kind, weight) for kind, weight in weights(kinds, size, by_size)
            if kind["key"] not in exclude]
    total = sum(weight for _kind, weight in rows)
    if total <= 0:
        return None
    roll = rng.random() * total
    for kind, weight in rows:
        roll -= weight
        if roll < 0:
            return kind
    return rows[-1][0]


def may_roll(bucket, day):
    """抽選の日に届いているか。初回は届いた日から数え始める（その回は引かない）。"""
    if day is None:
        return False
    next_day = _int(bucket.get("next_roll_day"))
    return next_day is not None and day >= next_day


def next_roll_in(interval_days, spread_days, rng):
    """次の抽選までの日数。間隔を前後に `spread_days` までランダムにずらし、1日より短くしない。

    幅が 0 なら乱数を引かない（抽選の乱数の並びは前の版と同じ）。
    """
    spread = max(0, int(spread_days))
    shift = 0
    if spread:
        shift = min(spread, int(rng.random() * (2 * spread + 1)) - spread)
    return max(1, int(interval_days) + shift)


def roll(bucket, day, towns, rng, kinds, *, chance_percent, interval_days, max_active,
         by_size=True, spread_days=0):
    """抽選を1回する。起きたら新しい出来事（答え待ち）を台帳に入れて返す。起きなければ None。

    `towns` は候補の街 `[(土地 id, 名前, 規模)]`（訪れたことがあり、ギルドのある街）。
    抽選の日を数えるのはここ。1回の日数送りで何日経っても、引くのは1回だけ。
    次の抽選の日は `interval_days` を前後に `spread_days` までずらす（`next_roll_in`）。
    """
    if day is None:
        return None
    if _int(bucket.get("next_roll_day")) is None:
        bucket["next_roll_day"] = day + next_roll_in(interval_days, spread_days, rng)
        return None
    if not may_roll(bucket, day):
        return None
    bucket["next_roll_day"] = day + next_roll_in(interval_days, spread_days, rng)
    if not kinds:
        return None
    if len([event for event in events_of(bucket) if event.get("status") in (PENDING, ACTIVE)]) \
            >= max(0, int(max_active)):
        return None
    if rng.random() >= max(0, int(chance_percent)) / 100.0:
        return None
    cooldown = bucket.get("cooldown") if isinstance(bucket.get("cooldown"), dict) else {}
    free = [(area, name, size) for area, name, size in towns
            if open_in(bucket, area) is None and day >= _int(cooldown.get(str(area)), -1)]
    if not free:
        return None
    area, name, size = free[int(rng.random() * len(free)) % len(free)]
    kind = pick_kind(rng, kinds, size, by_size)
    if kind is None:
        return None
    return start(bucket, day, area, name, kind, rng)


def start(bucket, day, area, name, kind, rng):
    bucket["seq"] = _int(bucket.get("seq"), 0) + 1
    event = {"id": bucket["seq"], "area": str(area), "area_name": name or "", "kind": kind["key"],
             "stage": 1, "status": PENDING, "started": day, "stage_day": day, "ended": None,
             "end_by": None, "quest": None, "goods": None, "tries": [kind["key"]], "text": {},
             "told": {}}
    if any(target == GOODS for target, _side, _rates in kind["effects"]):
        event["goods"] = CATEGORIES[int(rng.random() * len(CATEGORIES)) % len(CATEGORIES)]
    mark_stage(event)
    bucket.setdefault("events", []).append(event)
    return event


def change_kind(event, kind, rng):
    """世界に合わないと言われた出来事を、別の種類にする。"""
    event["kind"] = kind["key"]
    event["tries"] = list(event.get("tries") or []) + [kind["key"]]
    event["goods"] = None
    if any(target == GOODS for target, _side, _rates in kind["effects"]):
        event["goods"] = CATEGORIES[int(rng.random() * len(CATEGORIES)) % len(CATEGORIES)]
    mark_stage(event)


def drop(bucket, event):
    bucket["events"] = [other for other in events_of(bucket) if other is not event]


# ------------------------------------------------------------ 段の進み方
def advance(bucket, day, *, stage_days, settle_days, steps_per_elapse, rest_days=0):
    """日数が進んだ後に段を進める。`[(出来事, "stage"|"settled", その時の段)]` を返す。

    1回の日数送りで1つの出来事が進むのは `steps_per_elapse` 段まで（自然に収まるのも1段に数える）。
    段の起点（`stage_day`）は、1回の中で続けて上がる間は日数を積み上げ、上限で打ち切られたら
    その日に置き直す（打ち切った後の段は、また丸ごと間隔ぶん続く）。
    """
    changes = []
    if day is None:
        return changes
    cap = max(1, int(steps_per_elapse))
    for event in events_of(bucket, ACTIVE):
        steps = 0
        while True:
            since = day - _int(event.get("stage_day"), day)
            stage = _int(event.get("stage"), 1)
            last = last_stage(event)
            due_stage = stage < last and since >= max(1, int(stage_days))
            due_end = stage >= last and since >= max(1, int(settle_days))
            if not (due_stage or due_end):
                break
            if steps >= cap:
                event["stage_day"] = day
                break
            steps += 1
            if due_end:
                end(bucket, event, day, END_NATURAL, rest_days)
                changes.append((event, "settled", stage))
                break
            event["stage"] = stage + 1
            event["stage_day"] = _int(event.get("stage_day"), day) + max(1, int(stage_days))
            mark_stage(event)
            changes.append((event, "stage", stage + 1))
    return changes


def end(bucket, event, day, by, rest_days=None, by_name=None):
    """出来事を終える。`by_name` は片付けた冒険者の名前（`END_RIVAL` のとき。終わった欄に出す）。"""
    event["status"] = ENDED
    event["ended"] = day
    event["end_by"] = by
    if by_name:
        event["end_by_name"] = by_name
    if rest_days is not None and day is not None:
        bucket.setdefault("cooldown", {})[str(event.get("area"))] = day + max(0, int(rest_days))
    trim(bucket)


def stage_tone(event):
    """いまの段の調子（`good` / `bad` / `calm`）。表に無い出来事は、良い出来事なら good、ほかは bad。"""
    kind = kind_of(event)
    if kind is None:
        return "good" if is_good(event) else "bad"
    stage = min(max(_int(event.get("stage"), 1), 1), len(kind["tones"]))
    return kind["tones"][stage - 1]


def nudge(bucket, event, day, steps, rest_days=None):
    """街での行動で段を動かす。`"ended"`（収まって終わった）/ `"stage"`（段が動いた）/ `"held"`（動かなかった）を返す。

    `steps` が負なら収まる側へ。1段目からさらに戻すと、主人公が収めたものとして終わる。
    正なら悪くなる側へ。最後の段より先へは進めず、その段の起点を今日に置き直す（自然に収まるのが延びる）。
    段が動いたときも起点は今日に置く（動かした段は、また丸ごと間隔ぶん続く）。
    """
    steps = _int(steps, 0)
    if steps == 0 or event.get("status") != ACTIVE:
        return "held"
    stage = _int(event.get("stage"), 1)
    target = stage + steps
    if target < 1:
        end(bucket, event, day, END_PLAYER, rest_days)
        return "ended"
    target = min(target, last_stage(event))
    if day is not None:
        event["stage_day"] = day
    if target == stage:
        return "held"
    event["stage"] = target
    mark_stage(event)
    return "stage"


# ------------------------------------------------------------ 街の人の頼み
#: 声をかけた記録の1件（段・日・人物・立場・断った日）と、引き受けた頼み（頼んだ人物・引き受けた日）。
PLEA_KEYS = ("stage", "day", "npc", "role", "declined")
TAKEN_KEYS = ("npc", "day")


def pleas_of(event):
    """声をかけた記録の並び（古い順）。"""
    rows = event.get("pleas") if isinstance(event, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def taken_of(event):
    """引き受けた頼み `{"npc", "day"}`（`npc` は頼んだ人物。話をつないだだけで、依頼人ではない）。引き受けていなければ None。"""
    taken = event.get("taken") if isinstance(event, dict) else None
    return taken if isinstance(taken, dict) and taken.get("npc") else None


def may_plead(event):
    """いまの段で、まだ誰も頼みに来ていないか（頼みに来てよいか）。"""
    if event is None or event.get("status") != ACTIVE or is_good(event) or kind_of(event) is None:
        return False
    stage = _int(event.get("stage"), 1)
    return stage >= PLEA_STAGE and stage_tone(event) == "bad" and taken_of(event) is None \
        and all(row.get("stage") != stage for row in pleas_of(event))


def party_type(kind, present):
    """当事者の施設の種類。`present` は、話せる主の居る施設の種類の集まり。どれも無ければ None。"""
    for name in tuple(kind.get("askers") or ()) + (DEFAULT_ASKER,):
        if name in present:
            return name
    return None


def plea_role(event, facility_type, present, *, party=True, town=True):
    """その種類の施設の主が、いまの段で頼みに来るときの立場。来なければ None。

    `party` / `town` は、当事者と、最後の段の宿屋・ギルド・役所を出すかどうか（設定）。
    """
    if not may_plead(event):
        return None
    kind = kind_of(event)
    if facility_type and facility_type == party_type(kind, present):
        if party:
            return PARTY
    if not town or _int(event.get("stage"), 1) < last_stage(event):
        return None
    role = TOWN_ROLES.get(facility_type)
    return None if role == OFFICE and not kind.get("office", True) else role


def refused(event, npc):
    """その人物の頼みを、この出来事で断ったことがあるか。"""
    return any(row.get("npc") == str(npc) and row.get("declined") is not None for row in pleas_of(event))


def open_plea(event, npc):
    """その人物の、答えを待っている頼みの記録（いまの段のものだけ）。無ければ None。"""
    if event is None or event.get("status") != ACTIVE or taken_of(event) is not None or kind_of(event) is None:
        return None
    for row in pleas_of(event):
        if row.get("npc") == str(npc) and row.get("stage") == _int(event.get("stage"), 1) \
                and row.get("declined") is None:
            return row
    return None


def add_plea(event, npc, role, day):
    """声をかけた。いまの段の記録を1件足す。"""
    row = {"stage": _int(event.get("stage"), 1), "day": day, "npc": str(npc), "role": role, "declined": None}
    event["pleas"] = pleas_of(event) + [row]
    return row


def take_plea(event, npc, day):
    """その人物の頼みを引き受けた。"""
    event["taken"] = {"npc": str(npc), "day": day}
    return event["taken"]


def forget_taken(event):
    """引き受けた記録を消す（引き受けた依頼が、もう世界に無い）。その人物の頼みの記録も消すので、また頼みに来る。"""
    taken = taken_of(event)
    if taken is None:
        return False
    event["taken"] = None
    event["pleas"] = [row for row in pleas_of(event) if row.get("npc") != taken["npc"]]
    return True


def rewind_pleas(event, day):
    """読んだ日より後の、声をかけた・断った・引き受けた記録を消す。直したら True。"""
    before = [dict(row) for row in pleas_of(event)]
    kept = [row for row in pleas_of(event) if _int(row.get("day"), 0) <= day]
    for row in kept:
        if _int(row.get("declined"), 0) > day:
            row["declined"] = None
    changed = kept != before
    if changed:
        event["pleas"] = kept
    taken = taken_of(event)
    if taken is not None and _int(taken.get("day"), 0) > day:
        event["taken"] = None
        changed = True
    return changed


def trim(bucket, limit=HISTORY_LIMIT):
    """終わった出来事は直近の `limit` 件だけ残す（`339_` が「前回から」を読むため。VERIFICATION.md §3.97「保存データの形」）。"""
    events = events_of(bucket)
    ended = [event for event in events if event.get("status") == ENDED]
    if len(ended) <= limit:
        return
    keep = set(id(event) for event in sorted(
        ended, key=lambda event: _int(event.get("ended"), 0))[-limit:])
    bucket["events"] = [event for event in events
                        if event.get("status") != ENDED or id(event) in keep]


def days_to_next(event, day, stage_days, settle_days):
    """次に段が変わるまでの日数（最後の段なら収まるまで）。読めなければ None。"""
    if day is None or event.get("status") != ACTIVE:
        return None
    since = day - _int(event.get("stage_day"), day)
    limit = settle_days if _int(event.get("stage"), 1) >= last_stage(event) else stage_days
    return max(0, int(limit) - since)


def rewind(bucket, day, rest_days=None, roll_gap=None):
    """古いセーブを読んだ（暦が控えより前）。その日より後に起きたことを控えから外す。直したら True。

    その日より後に始まった出来事は消す。その日より後に終わった出来事は進行中へ戻す（段はそのまま）。
    それらの街の休み（`cooldown`）は、残った終わった出来事から `rest_days` で組み直す（無ければ消す）。
    次の抽選の日は、ふつうは今日から `roll_gap`（間隔＋ずらしの幅）より先にならないので、
    それより先なら後の日に引いた分として消す（次の日送りで今日から数え直す）。
    """
    if day is None:
        return False
    changed = False
    keep = []
    touched = set()
    for event in events_of(bucket):
        started = _int(event.get("started"), 0)
        if started > day:
            touched.add(str(event.get("area")))
            changed = True
            continue
        ended = _int(event.get("ended"))
        if ended is not None and ended > day:
            touched.add(str(event.get("area")))
            event["status"], event["ended"], event["end_by"] = ACTIVE, None, None
            event.pop("end_by_name", None)
            # 終わったときの知らせの印も戻す（もう一度収まったら、着いたときにまた知らせる）
            told = event.get("told")
            if isinstance(told, dict):
                told.pop("settled", None)
            changed = True
        if _int(event.get("stage_day"), 0) > day:
            event["stage_day"] = day
            changed = True
        changed = rewind_pleas(event, day) or changed
        keep.append(event)
    bucket["events"] = keep
    cooldown = bucket.get("cooldown")
    if touched and isinstance(cooldown, dict):
        for area in touched:
            if area not in cooldown:
                continue
            ends = [_int(event.get("ended")) for event in keep
                    if event.get("status") == ENDED and str(event.get("area")) == area]
            ends = [end for end in ends if end is not None]
            if ends and rest_days is not None:
                cooldown[area] = max(ends) + max(0, int(rest_days))
            else:
                cooldown.pop(area)
            changed = True
    next_day = _int(bucket.get("next_roll_day"))
    gap = 3650 if roll_gap is None else max(1, int(roll_gap))
    if next_day is not None and next_day > day + gap:
        bucket["next_roll_day"] = None
        changed = True
    return changed


# ------------------------------------------------------------ 効き目
def _targets(target, event):
    if target is ALL:
        return None
    if target == GOODS:
        return (event.get("goods"),) if event.get("goods") else ()
    return tuple(target)


def price_rate(event, category, key, strength_percent=100):
    """その区分（`category_of`）の品・その向き（`BUY`/`SELL`）に掛ける率（%。0 で触らない）。"""
    kind = KIND_BY_KEY.get(event.get("kind")) if isinstance(event, dict) else None
    if kind is None or event.get("status") != ACTIVE:
        return 0
    stage = min(max(_int(event.get("stage"), 1), 1), last_stage(event))
    total = 0
    for target, side, rates in kind["effects"]:
        types = _targets(target, event)
        if types is not None and category not in types:
            continue
        if side == "both" or (side == "buy" and key == BUY) or (side == "sell" and key == SELL):
            total += rates[min(stage, len(rates)) - 1]
    return total * max(0, int(strength_percent)) / 100.0


def inn_rate(event, strength_percent=100):
    kind = KIND_BY_KEY.get(event.get("kind")) if isinstance(event, dict) else None
    if kind is None or event.get("status") != ACTIVE or not kind.get("inn"):
        return 0
    stage = min(max(_int(event.get("stage"), 1), 1), last_stage(event))
    inn = kind["inn"]
    return inn[min(stage, len(inn)) - 1] * max(0, int(strength_percent)) / 100.0


def scaled(price, rate_percent):
    """率を掛けた額。0 を下回らない。率が 0 なら None（触らない）。"""
    if not rate_percent:
        return None
    return max(0.0, float(price) * (1.0 + rate_percent / 100.0))


# ------------------------------------------------------------ 文
#: 日本語でない世界で表の文に埋める既定の語と、要約の文の終わり（`text_of`）。表に無い言語は原文。
FILL_WORDS = {"en": {"town": "that town", "goods": "some goods", "period": ".",
                     "goods_names": {"weapon": "weapons", "wearable": "armor", "medicine": "medicine",
                                     "food": "food", "utility": "tools", "material": "materials"}}}


def text_of(event, name, lang=None, **fields):
    """LLM が書いた文、無ければ表の文。`{town}` と `{goods}` を埋める。

    `lang` は表の文の言語（`localized`。省けば日本語の表）。LLM が書いた文はそのまま使う。
    """
    kind = localized(KIND_BY_KEY.get(event.get("kind"), {}), lang)
    words = FILL_WORDS.get(lang) if lang else None
    text = event.get("text") or {}
    if name == "summary":
        # 概要は段ごと（`summary_<段>`）。書かれていない段は版1 の1文（`summary`）か最初の段の文
        written = (text.get("summary_{}".format(_int(event.get("stage"), 1)))
                   or text.get("summary") or text.get("summary_1"))
    else:
        written = text.get(name)
    if not written:
        if name == "name":
            written = kind.get("name", "")
        elif name == "summary":
            what = kind.get("what", "")
            if words and what:
                written = what[:1].upper() + what[1:] + words["period"]
            else:
                written = what + "。" if what else ""
        elif name.startswith("arrive_"):
            digits = name[len("arrive_"):]
            stage = max(1, int(digits)) if digits.isdigit() else 1
            arrive = kind.get("arrive") or ("",)
            written = arrive[min(stage, len(arrive)) - 1]
        elif name == "shop_turn":
            written = kind.get("shop_turn") or kind.get("shop", "")
        else:
            written = kind.get(name, "")
    if words:
        fields.setdefault("town", event.get("area_name") or words["town"])
        fields.setdefault("goods", words["goods_names"].get(event.get("goods"), words["goods"]))
    else:
        fields.setdefault("town", event.get("area_name") or "その街")
        fields.setdefault("goods", GOODS_NAMES.get(event.get("goods"), "ある品"))
    try:
        return str(written).format(**fields)
    except (KeyError, IndexError, ValueError):
        return str(written)


def arrive_text(event, lang=None):
    return text_of(event, "arrive_{}".format(_int(event.get("stage"), 1)), lang)


def stage_label(event, lang=None):
    """いまの段の名前の、言語 `lang` の形（`localized`）。表に無ければ `stage_name`（控えに書く名前は原文のまま）。"""
    kind = kind_of(event)
    if kind is None or not lang:
        return stage_name(event)
    names = localized(kind, lang)["stages"]
    stage = min(max(_int(event.get("stage"), 1), 1), len(names))
    return names[stage - 1]


#: 窓の日付の出し方（設定 `WINDOW_DAYS` の値）。
DAYS_NUMBER = "日数"
DAYS_VAGUE = "あいまい"
#: 窓の影響の出し方（設定 `WINDOW_EFFECTS` の値）。
EFFECTS_NUMBER = "数字"
EFFECTS_WORDS = "言葉"
EFFECTS_HIDDEN = "出さない"

#: 一覧のウィンドウの文の原文（鍵 → 原文）。このファイルは設定画面（tool.py）がローダ抜きで読むので、訳はここで引かない。
#: 画面に出す側（`window.py` の `VIEW_WORDS`）が同じ鍵・同じ原文で訳を引き、`words` で渡す
#: （省けばこの原文。TECH.md §5.17）。原文が揃っていることは tools/tests/test_town_incidents.py が見る。
#: LLM へ渡す文（`text_of`・`stage_name` など）はここを通らない。
VIEW_WORDS = {
    "since_unknown": "いつからかは分からない",
    "since_new": "起きたばかり",
    "since_while": "少し前から続いている",
    "since_long": "長く続いている",
    "next_unknown": "先は分からないが、",
    "next_soon": "じきに",
    "next_later": "しばらく先に",
    "next_far": "まだ先に",
    "ago_unknown": "いつか",
    "ago_recent": "最近",
    "ago_while": "少し前",
    "ago_long": "だいぶ前",
    "days_vague": "{since}。{when}{verb}かもしれない。",
    "days_number": "発生から{since}日。{verb}まで約{left}日。",
    "all_goods": "全品",
    "some_goods": "ある品",
    "goods_sep": "・",
    "buy_up": "{what}が値上がり",
    "buy_down": "{what}が値下がり",
    "sell_up": "{what}が高く売れる",
    "sell_down": "{what}が安くしか売れない",
    "both_up": "{what}が値上がり（売っても高い）",
    "both_down": "{what}が値下がり（売っても安い）",
    "buy_rate": "{what}の買値",
    "sell_rate": "{what}の売値",
    "both_rate": "{what}の売り買い",
    "inn_up": "宿代が値上がり",
    "inn_down": "宿代が値下がり",
    "inn_rate": "宿代",
    "effect_sep": "、",
    "quest_pending": "まだ出ていない（{guild}で掲示板を開くと出る）。",
    "town_guild": "その街のギルド",
    "quest_rival": "冒険者の{name}が解決に向けて動き始めた。",
    "someone": "誰か",
    "quest_gone": "掲示板から消えている。",
    "posted_titled": "掲示板に出ている（「{title}」）。",
    "posted": "掲示板に出ている。",
    "ended_player": "解決した",
    "ended_rival": "冒険者の{name}が解決した",
    "ended_other": "ほかの冒険者が解決した",
    "ended_unknown": "終わった",
    "today": "今日",
    "days_ago": "{days}日前",
    "here_some": "（この街で{names}が進行中）",
    "here_none": "（この街で進行中の出来事はない）",
    "names_sep": "・",
    "period": "。",
}
#: 品の種類の呼び名（`GOODS_NAMES` と同じ原文。鍵は `goods_<種類>`）。
VIEW_WORDS.update(("goods_" + name, text) for name, text in GOODS_NAMES.items())


def _say(words, key, **fields):
    """一覧のウィンドウの文。`words` に訳した形があればそれ、無ければ原文で組む。訳の埋め所が合わなければ原文で組む。"""
    default = VIEW_WORDS[key]
    template = (words or {}).get(key) or default
    if not fields:
        return template
    try:
        return template.format(**fields)
    except (KeyError, IndexError, ValueError):
        return default.format(**fields)


def _term(term, text):
    """表（`incidents.default.json`）から来る語（段の名前・移るときの言い方）を、画面に出す形にする。"""
    return term(text) if callable(term) else text


def _goods_word(words, name, fallback_key=None):
    """品の種類の呼び名。表に無い種類は `fallback_key` の文か、種類の名前のまま。"""
    key = "goods_{}".format(name)
    if key in VIEW_WORDS:
        return _say(words, key)
    return _say(words, fallback_key) if fallback_key else name


def days_in_words(days, words=None):
    """次に段が変わるまでの日数を、あいまいな言葉にする。"""
    if days is None:
        return _say(words, "next_unknown")
    if days <= 15:
        return _say(words, "next_soon")
    if days <= 45:
        return _say(words, "next_later")
    return _say(words, "next_far")


def since_in_words(days, words=None):
    """起きてからの日数を、あいまいな言葉にする。"""
    if days is None:
        return _say(words, "since_unknown")
    if days <= 15:
        return _say(words, "since_new")
    if days <= 60:
        return _say(words, "since_while")
    return _say(words, "since_long")


def ago_in_words(days, words=None):
    """終わってからの日数を、あいまいな言葉にする。"""
    if days is None:
        return _say(words, "ago_unknown")
    if days <= 30:
        return _say(words, "ago_recent")
    if days <= 120:
        return _say(words, "ago_while")
    return _say(words, "ago_long")


#: 影響の数字が主人公にとって得か損か（窓で数字に色を付ける）。
GOOD, BAD, MIXED = "good", "bad", "mixed"


def effect_items(event, strength_percent=100, mode=EFFECTS_NUMBER, words=None):
    """その出来事のいまの段の値段の効き目を `[(句, 数字, 得か損か)]` で返す。出さないなら空。

    数字は「数字」の出し方のときだけ（「言葉」なら空）。得か損かは主人公から見て:
    買値が上がる・売値が下がる・宿代が上がるは損、その逆は得。売り買いが同じ向きに動くのは半々。
    `words` は一覧のウィンドウの文の訳（`VIEW_WORDS` と同じ鍵）。省けば原文。
    """
    if mode == EFFECTS_HIDDEN:
        return []
    kind = KIND_BY_KEY.get(event.get("kind")) if isinstance(event, dict) else None
    if kind is None:
        return []
    stage = min(max(_int(event.get("stage"), 1), 1), last_stage(event))
    scale = max(0, int(strength_percent)) / 100.0
    items = []
    for target, side, rates in kind["effects"]:
        rate = int(round(rates[min(stage, len(rates)) - 1] * scale))
        if not rate:
            continue
        if target is ALL:
            what = _say(words, "all_goods")
        elif target == GOODS:
            what = _goods_word(words, event.get("goods"), "some_goods")
        else:
            what = _say(words, "goods_sep").join(_goods_word(words, name) for name in target)
        up = rate > 0
        tone = {"buy": BAD if up else GOOD, "sell": GOOD if up else BAD, "both": MIXED}[side]
        if mode == EFFECTS_WORDS:
            items.append((_say(words, "{}_{}".format(side, "up" if up else "down"), what=what), "", tone))
        else:
            items.append((_say(words, side + "_rate", what=what), "{:+d}%".format(rate), tone))
    inn = kind.get("inn")
    if inn:
        rate = int(round(inn[min(stage, len(inn)) - 1] * scale))
        if rate:
            tone = BAD if rate > 0 else GOOD
            items.append((_say(words, "inn_up" if rate > 0 else "inn_down"), "", tone) if mode == EFFECTS_WORDS
                         else (_say(words, "inn_rate"), "{:+d}%".format(rate), tone))
    return items


def stage_signs(kind, stage):
    """その段の値段の向き。効き目ごとの符号（+1 / -1 / 0）と、最後に宿代の符号。"""
    signs = []
    for _target, _side, rates in kind["effects"]:
        rate = rates[min(stage, len(rates)) - 1]
        signs.append((rate > 0) - (rate < 0))
    inn = kind.get("inn")
    rate = inn[min(stage, len(inn)) - 1] if inn else 0
    signs.append((rate > 0) - (rate < 0))
    return tuple(signs)


def _fits(signs, pattern):
    """向きが食い違わないか（どちらかが 0 の位置は問わない）。"""
    return all(not s or not p or s == p for s, p in zip(signs, pattern))


def shop_patterns(kind):
    """店の1行を書き分ける値段の向きの組（2つまで）。

    1つ目は値段が最初に動く段の向き、2つ目はそれと逆に動く最初の段の向き（にわか景気の崩れなど）。
    どの位置も、その組に入る段のうち最初に動いた向きで埋める（1段目が 0 の出来事は2段目から読む）。
    """
    patterns = []
    for stage in range(1, len(kind["stages"]) + 1):
        signs = stage_signs(kind, stage)
        if not any(signs):
            continue
        for index, pattern in enumerate(patterns):
            if _fits(signs, pattern):
                patterns[index] = tuple(p or s for p, s in zip(pattern, signs))
                break
        else:
            patterns.append(signs)
    return patterns[:2]


def shop_field(event, strength_percent=100):
    """いまの段で店に入ったときの1行の欄（`shop` / `shop_turn`）。値段が動いていない段は None。"""
    kind = kind_of(event)
    if kind is None or event.get("status") != ACTIVE or max(0, int(strength_percent)) <= 0:
        return None
    stage = min(max(_int(event.get("stage"), 1), 1), last_stage(event))
    signs = stage_signs(kind, stage)
    if not any(signs):
        return None
    for index, pattern in enumerate(shop_patterns(kind)):
        if _fits(signs, pattern):
            return ("shop", "shop_turn")[index]
    return None


def shop_text(event, strength_percent=100, lang=None):
    """店に入ったときの1行。いまの段で値段が動いていなければ空。`lang` は表の文の言語（`text_of`）。"""
    field = shop_field(event, strength_percent)
    return text_of(event, field, lang) if field else ""


def effect_parts(event, strength_percent=100, mode=EFFECTS_NUMBER):
    """その出来事のいまの段の値段の効き目を、窓に出す短い句の並びにする。出さないなら空。"""
    return [text + (" " + number if number else "")
            for text, number, _tone in effect_items(event, strength_percent, mode)]


def next_verb(event):
    """次に起きることの言い方。最後の段なら収まるときの言い方（「悪化する」「盛り上がる」「収まる」）。"""
    kind = kind_of(event)
    stage = _int(event.get("stage"), 1)
    if kind is None:
        return "収まる" if stage >= STAGES[-1] else "悪化する"
    if stage >= len(kind["stages"]):
        return kind.get("end") or "収まる"
    return kind["into"][stage] or "移る"


def ended_words(event, words=None, term=None):
    """終わった欄の言い方。片付けた冒険者の名前は、終えたときに出来事へ残した `end_by_name`。

    `words` は一覧のウィンドウの文の訳、`term` は表の語を画面に出す形にする関数（`view_model` を参照）。省けば原文。
    """
    by = event.get("end_by")
    if by == END_PLAYER:
        return _say(words, "ended_player")
    if by == END_RIVAL:
        name = event.get("end_by_name")
        # 名前を残す前に終えた出来事は、名前が無い
        return _say(words, "ended_rival", name=name) if name else _say(words, "ended_other")
    if by == END_NATURAL:
        kind = kind_of(event)
        return _term(term, (kind or {}).get("ended") or "自然に収まった")
    return _say(words, "ended_unknown")


def aiming_of(claims, quest):
    """その依頼を狙っている冒険者の名前。狙っていなければ None。

    `claims` は `{依頼 id: {"state", "by"}}`（ローダの窓口 `quest_claims` から組む。`state` は "aiming" / "done"）。
    """
    row = (claims or {}).get(str(quest)) if quest else None
    if isinstance(row, dict) and row.get("state") == "aiming":
        return row.get("by") or ""
    return None


def mark(text, _ctx=None):
    """何もせずに `text` を返す。`LINE_WORDS` の原文を `tools/i18n_extract.py` に拾わせる印（このファイルはローダを読まない）。"""
    return text


#: 設定画面の見本と記録の行（`view_lines`）の見出しと行の形（鍵 → 原文）。このファイルは設定画面（tool.py）が
#: ローダ抜きで読むので、訳はここで引かない。画面に出す tool.py が訳して `line_words` で渡す（省けばこの原文。TECH.md §5.17）。
LINE_WORDS = {
    "active": mark("進行中"),
    "active_row": mark("{town}　{name}（{stage}）"),
    "summary": mark("概要: {summary}{period}"),
    "effects": mark("影響: {effects}。"),
    "quest": mark("依頼: {text}"),
    "quest_rival": mark("依頼: 掲示板に出ている。冒険者の{name}が解決に向けて動き始めた。"),
    "ended": mark("この1年に終わったもの"),
    "ended_row": mark("{town}　{name}　{how}（{when}）"),
    "day": mark("{day}日目"),
}


def _line(line_words, key, **fields):
    """`view_lines` の1行。`line_words` に訳した形があればそれ、無ければ原文で組む。訳の埋め所が合わなければ原文で組む。"""
    default = LINE_WORDS[key]
    template = (line_words or {}).get(key) or default
    try:
        return template.format(**fields)
    except (KeyError, IndexError, ValueError):
        return default.format(**fields)


def view_lines(events, day, claims, *, stage_days, settle_days, ended_days, in_words=False,
               quest_status=None, effects=EFFECTS_NUMBER, strength_percent=100, guild_names=None,
               quest_title=None, words=None, term=None, lang=None, line_words=None):
    """状況を見る窓の行。進行中（答え待ちは出さない）と、`ended_days` 日以内に終わったもの。

    `claims` は依頼を狙っている・片付けた冒険者（`aiming_of` を参照）。

    `in_words` が真なら日付をあいまいな言葉にする（設定 `WINDOW_DAYS`）。
    `effects` は値段の効き目の出し方（`EFFECTS_NUMBER` / `EFFECTS_WORDS` / `EFFECTS_HIDDEN`）。
    `guild_names` は `{土地 id: ギルドの名前}`。無い街は「その街のギルド」と書く。
    `words` / `term` / `lang` は `view_model` と同じ（訳した文・表の語を出す形にする関数・表の文の言語）。
    `line_words` は行の見出しと形の訳（`LINE_WORDS` と同じ鍵）。どれも省けば原文のまま（設定画面の日本語と検査）。
    """
    guild_names = guild_names if isinstance(guild_names, dict) else {}
    active = sorted(events_of({"events": events}, ACTIVE),
                    key=lambda event: (-(_int(event.get("stage"), 1)), _int(event.get("started"), 0)))
    period = _say(words, "period")
    lines = []
    if active:
        lines.append(_line(line_words, "active"))
    for event in active:
        lines.append(_line(line_words, "active_row", town=event.get("area_name") or "?",
                           name=text_of(event, "name", lang), stage=_term(term, stage_name(event))))
        summary = text_of(event, "summary", lang)
        if summary:
            lines.append(_line(line_words, "summary", summary=summary,
                               period="" if summary.endswith(("。", period)) else period))
        since = (day - _int(event.get("started"), day)) if day is not None else None
        left = days_to_next(event, day, stage_days, settle_days)
        what = _term(term, next_verb(event))
        if in_words:
            lines.append(_say(words, "days_vague", since=since_in_words(since, words),
                              when=days_in_words(left, words), verb=what))
        else:
            lines.append(_say(words, "days_number", since=since if since is not None else "?", verb=what,
                              left=left if left is not None else "?"))
        parts = [text + (" " + number if number else "")
                 for text, number, _tone in effect_items(event, strength_percent, effects, words)]
        if parts:
            lines.append(_line(line_words, "effects", effects=_say(words, "effect_sep").join(parts)))
        quest = event.get("quest")
        if is_good(event):
            pass                                    # 良い出来事は依頼を作らない
        elif not quest:
            guild = guild_names.get(str(event.get("area"))) or _say(words, "town_guild")
            lines.append(_line(line_words, "quest", text=_say(words, "quest_pending", guild=guild)))
        elif aiming_of(claims, quest) is not None:
            lines.append(_line(line_words, "quest_rival", name=aiming_of(claims, quest) or _say(words, "someone")))
        elif quest_status is not None and quest_status(quest) is None:
            lines.append(_line(line_words, "quest", text=_say(words, "quest_gone")))
        else:
            lines.append(_line(line_words, "quest", text=posted_text(quest, quest_title, words)))
        lines.append("")
    ended = [event for event in events_of({"events": events}, ENDED)
             if day is None or day - _int(event.get("ended"), day) <= ended_days]
    ended.sort(key=lambda event: -_int(event.get("ended"), 0))
    if ended:
        lines.append(_line(line_words, "ended"))
    for event in ended:
        how = ended_words(event, words, term)
        ended_day = _int(event.get("ended"))
        if in_words:
            when = ago_in_words(day - ended_day if day is not None and ended_day is not None else None, words)
        else:
            when = _line(line_words, "day", day=ended_day if ended_day is not None else "?")
        lines.append(_line(line_words, "ended_row", town=event.get("area_name") or "?",
                           name=text_of(event, "name", lang), how=how, when=when))
    while lines and not lines[-1]:
        lines.pop()
    return lines


#: 窓の依頼の行の調子（描く側が色を決める）。
QUEST_PLAIN, QUEST_PENDING, QUEST_RIVAL, QUEST_GONE = "plain", "pending", "rival", "gone"


def posted_text(quest, quest_title=None, words=None):
    """掲示板に出ている依頼の行。題が引ければ添える（掲示板のボタンには `QUEST_MARK` が付く）。"""
    title = quest_title(quest) if callable(quest_title) else None
    if isinstance(title, str) and title.strip():
        return _say(words, "posted_titled", title=title.strip())
    return _say(words, "posted")


def view_model(events, day, claims, *, stage_days, settle_days, ended_days, in_words=False,
               quest_status=None, effects=EFFECTS_NUMBER, strength_percent=100, guild_names=None,
               here=None, quest_title=None, words=None, term=None, lang=None):
    """各地の出来事の窓の中身。`view_lines` と同じ材料・同じ設定から、札の形に組む（ゲームにも Kivy にも触らない）。

    `words` は一覧のウィンドウの文の訳（`VIEW_WORDS` と同じ鍵の辞書）、`term` は表から来る語（段の名前・移るときの
    言い方・終わった欄の言い方）を画面に出す形にする関数。どちらも省けば原文のまま（設定画面の見本と検査）。
    `lang` は LLM が書けなかった出来事の呼び名と概要に使う表の文の言語（`text_of`。省けば日本語の表）。

    返す形:

        {"here": いまいる街の名前と、その街の出来事（無ければ空）,
         "cards": [{"town", "name", "stage", "stage_name", "stages": [段の名前], "tones": [段の調子],
                    "days", "summary", "quest": (文, 調子) or None（良い出来事）,
                    "effects": [(文, 得か損か or None)]}],   # 数字だけ GOOD / BAD / MIXED
         "ended": [{"when", "town", "name", "how", "by"}]}   # by は END_PLAYER / END_RIVAL / END_NATURAL
    """
    guild_names = guild_names if isinstance(guild_names, dict) else {}
    active = sorted(events_of({"events": events}, ACTIVE),
                    key=lambda event: (-(_int(event.get("stage"), 1)), _int(event.get("started"), 0)))
    period = _say(words, "period")
    cards = []
    for event in active:
        stage = _int(event.get("stage"), 1)
        since = (day - _int(event.get("started"), day)) if day is not None else None
        left = days_to_next(event, day, stage_days, settle_days)
        what = _term(term, next_verb(event))
        if in_words:
            days = _say(words, "days_vague", since=since_in_words(since, words),
                        when=days_in_words(left, words), verb=what)
        else:
            days = _say(words, "days_number", since=since if since is not None else "?", verb=what,
                        left=left if left is not None else "?")
        effect = []
        for text, number, tone in effect_items(event, strength_percent, effects, words):
            effect += ([(_say(words, "effect_sep"), None)] if effect else []) + (
                [(text + " ", None), (number, tone)] if number else [(text, None)])
        quest = event.get("quest")
        if is_good(event):
            line = None                             # 良い出来事は依頼を作らない（窓に依頼の行を出さない）
        elif not quest:
            guild = guild_names.get(str(event.get("area"))) or _say(words, "town_guild")
            line = (_say(words, "quest_pending", guild=guild), QUEST_PENDING)
        elif aiming_of(claims, quest) is not None:
            line = (_say(words, "quest_rival", name=aiming_of(claims, quest) or _say(words, "someone")),
                    QUEST_RIVAL)
        elif quest_status is not None and quest_status(quest) is None:
            line = (_say(words, "quest_gone"), QUEST_GONE)
        else:
            line = (posted_text(quest, quest_title, words), QUEST_PLAIN)
        summary = text_of(event, "summary", lang)
        kind = kind_of(event)
        names = list(kind["stages"]) if kind else [STAGE_NAMES[s] for s in STAGES]
        # 概要の句点は、原文の「。」と今の言語の句点のどちらで終わっていても足さない（日本語では「。」だけ）
        cards.append({"town": event.get("area_name") or "?", "name": text_of(event, "name", lang), "stage": stage,
                      "stage_name": _term(term, stage_name(event)), "stages": [_term(term, n) for n in names],
                      "tones": list(stage_tones(event)), "days": days,
                      "summary": summary if not summary or summary.endswith(("。", period)) else summary + period,
                      "effects": effect, "quest": line, "area": str(event.get("area"))})
    ended = [event for event in events_of({"events": events}, ENDED)
             if day is None or day - _int(event.get("ended"), day) <= ended_days]
    ended.sort(key=lambda event: -_int(event.get("ended"), 0))
    rows = []
    for event in ended:
        by = event.get("end_by")
        how = ended_words(event, words, term)
        ended_day = _int(event.get("ended"))
        ago = day - ended_day if day is not None and ended_day is not None else None
        if in_words:
            when = ago_in_words(ago, words)
        else:
            when = _say(words, "today") if ago is not None and ago <= 0 else (
                _say(words, "days_ago", days=ago) if ago is not None else "?")
        rows.append({"when": when, "town": event.get("area_name") or "?", "name": text_of(event, "name", lang),
                     "how": how, "by": by})
    here_text = ""
    if here is not None:
        here_cards = [card for card in cards if card["area"] == str(here)]
        here_text = _say(words, "here_some", names=_say(words, "names_sep").join(c["name"] for c in here_cards)) \
            if here_cards else _say(words, "here_none")
    return {"here": here_text, "cards": cards, "ended": rows}
