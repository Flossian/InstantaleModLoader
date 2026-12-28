# -*- coding: utf-8 -*-
"""仲間が主人公の罪をどう受け止めたかと、決別・見逃しの記録を MOD どうしで分け合う窓口。TECH.md §3.3.49。

仲間が考えを話す場面（`336_`）・対決での仲間の反応（`showdown`）・かつての仲間が刺客になる処理（`339_`）と、
「もう一度雇いたい」への返事は、同じ人物の同じ記録を見る。MOD どうしは import しない（TECH.md §3.2.3）ので、ここに置く。

    使う前（apply() の中）   bonds.install(ctx, write)
    不満を持たない人物       bonds.exempt(owner, ctx, fn)            # fn(app, npc_id) -> 真なら不満も離脱も無い
    話していない罪           bonds.unspoken(app, npc_id, min_days)   # {"stage", "rows"} / None
    受け止め方               bonds.set_view(app, npc_id, stage, bonds.ACCEPT / bonds.RESENT, words)
    不服のままの段階         bonds.resented(app, npc_id)             # 罪の段階 / None
    決別                     bonds.leave(app, npc_id, why, words, attacked=False) / bonds.parting(app, npc_id)
    罪のほかの話題           bonds.declare_topic(owner, ctx, fn)      # fn(app, npc_id) -> {"key", "scene"} / None
                             bonds.topics(app, npc_id) / bonds.set_topic_view(…) / bonds.topic_view(app, npc_id, key)
    見逃し（1人に1度）       bonds.spare(app, npc_id) / bonds.spared(app, npc_id)
    かつての仲間             bonds.former(app)                       # いま同行していない、前に同行した人物の id

受け止め方の決まり:

- 段階は `crimes` の罪の段階。軽微な罪（`crimes.PETTY`）は数えない
- ある段階で納得していれば、それより軽い段階も納得済みとして扱う
- 話していない罪は、納得と同じ扱い（`resented` に出ない）

決別した人物の再加入は、仕組みで禁止しない。会話の返事と「パーティに入れる」のプロンプトに決別の記録を渡し、
応じるかどうかをその人物として LLM に決めさせる。
断られれば、ゲームは雇う選択肢を出さない。前の返事から何も変わっていない間は、聞き直さずに同じ返事を返す。
「変わった」と数えるのは、新しい罪・償い・好感度の段・90 日の経過のどれか（`_mark`）。

前のセーブに戻したら、そのセーブより後の受け止め方・決別・見逃し・返事は無かったことになる（`_rewind`）。

控えは `state/bonds/<世界>×<主人公>.json`。
"""
from . import _rewind, arrivals, choices, crimes, durations, frames, i18n, llm, log_exc, modnpc, npcs, prompts, rumors, state, ui
from . import window_call, window_entries, window_put

t = i18n.translator(__file__)

STATE_DIRNAME = "bonds"
STORE_ATTR = "_instantale_bonds_store"
_KEY_OVERRIDE_ATTR = "_instantale_bonds_key_override"
_WINDOW_ATTR = "_instantale_bonds"
OWNER = choices.LOADER_OWNER_PREFIX + "bonds"

ACCEPT = "accept"
RESENT = "resent"
VIEWS = (ACCEPT, RESENT)

#: 返事を聞き直す区切り（日）と、好感度の段の幅。
REPLY_STALE_DAYS = 90
REPLY_AFFINITY_STEP = 10
#: 会話の返事のリクエスト。冒険者には、誘いに応じるかの判断（type と accepted）もここで答えさせている。
REPLY_MANAGERS = ("conversation_facilitator", "conversation_facilitator_after_retrieval")
INVITE_LINE = "パーティ加入の誘いの場合"
INVITE_TYPE = "recruitment_response"
ACCEPTS_FIELD = "accepts"
#: 家族の「パーティに入れる」はゲームが LLM を呼ばないので、ここで聞く。
FAMILY_MANAGER = "mod_bonds_rejoin"
FAMILY_SPEC = "FamilyPartyJoinManager"
FAMILY_TIMEOUT = 60.0
HIRE_TEXT = "雇いたい"
#: 物語欄に出す台詞の形。
SPOKEN = i18n.mark("{name}「{words}」")
#: 同行したことのある人物に残る、関係の印。
PARTNER_MARKS = ("同行中", "仲間")

NOTE_LEFT = i18n.mark(
    "【{player}との決別】あなたはかつて{player}と共に旅をしていたが、{when}に自分の意志で離れた。\n"
    "離れた理由: {why}\n"
    "その時のあなたの言葉: 「{words}」{attacked}{crimes}")
NOTE_ATTACKED = i18n.mark("\nあなたはその時、{player}の命を狙う側に回った。")
NOTE_REFUSED = i18n.mark("\n{when}にもう一度共に旅をしようと誘われたが、断った。その時の返事: 「{words}」")
NOTE_CRIMES = i18n.mark("\nあなたが知っている{player}の行い:\n{crimes}")
RULE_REPLY = i18n.mark(
    "ただしあなたは一度{player}と決別していて、決別の元になった行いはまだ償われていない。"
    "もう一度共に旅をするかは、雇い賃の額ではなく、あなた自身の性格と感情で決めること。"
    "わだかまりが残っているなら、はっきり断ること。")
RULE_PAST = i18n.mark(
    "ただしあなたは一度{player}と決別している。{fact}"
    "過ぎたこととして水に流し、もう一度共に旅をするか、まだ許せずに断るかを、あなた自身の性格と感情で決めること。")
RULE_EASED = i18n.mark(
    "ただしあなたは一度{player}と決別している。{fact}あなたのわだかまりはもう薄れている。"
    "もう一度共に旅をするかは、雇い賃の額ではなく、あなた自身の性格と感情で決めること。"
    "あなたの性格に照らしてどうしても許せない理由が無ければ、過ぎたことには一言触れるだけにして、応じること。")
FACT_ATONED = i18n.mark("{player}はその後、決別の元になった行いを償い終えた。")
#: わだかまりが薄れたとみなす好感度（離れただけの人物・命を狙う側に回った人物）。
EASED_AFFINITY, EASED_AFFINITY_ATTACKED = 30, 60
RULE_INVITE = i18n.mark("応じるなら accepted を true、断るなら false とし、statement の返事と食い違わせないこと。")
RULE_FAMILY_ANSWER = i18n.mark("text には決めたとおりの返事を書き、accepts には共に旅をするなら true、断るなら false を入れること。"
                               "両方の答えを食い違わせないこと。")
RULE_FAMILY = i18n.mark(
    "あなたはRPGの登場人物「{name}」です。{player}から、もう一度パーティに加わってほしいと言われました。\n"
    "【あなたの人物像】\n{profile}\n性格: {personality}\n口調: {speech}\n{player}への好感度: {affinity}（0 が何とも思っていない、マイナスは嫌い）\n\n"
    "{note}\n\n{rule}\n返事は100文字以内で、口調に合わせ、「」や発言者名は付けないこと。")
UNKNOWN_WHEN = i18n.mark("以前")

_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)


def _window():
    return state.process_store(_WINDOW_ATTR, {"exempt": {}, "topics": {}, "errors": [], "asking": {}})


def _bucket(app):
    key, bucket = _stores.bucket(app)
    if key is None:
        return None, None, None
    if not isinstance(bucket.get("people"), dict):
        bucket["people"] = {}
    return key, bucket, _stores.store()


def _changing(app, bucket, npc_id):
    """これから書き換える控え。前のセーブに戻したときのために、いまの中身の写しを残す。"""
    row = _person(bucket, npc_id, create=True)
    _rewind.remember(row, ui.game_day(app))
    return row


def _person(bucket, npc_id, create=False):
    row = bucket["people"].get(str(npc_id))
    if not isinstance(row, dict):
        row = {}
        if create:
            bucket["people"][str(npc_id)] = row
    return row


def _undo(bucket, day):
    """人物ごとの控えを `day` の終わりに戻す。変えたら真。

    写しの足りない控えは、`day` より後の日付が付いた項目を外す。
    """
    people = bucket.get("people") if isinstance(bucket.get("people"), dict) else {}
    changed = False
    for npc_id, row in list(people.items()):
        if not isinstance(row, dict):
            continue
        undone = _rewind.rewind(row, day)
        for name in ("first", "last"):
            if _rewind.later(row.get(name), day):
                del row[name]
                undone = True
        for name in ("left", "spared", "reply"):
            if isinstance(row.get(name), dict) and _rewind.later(row[name].get("day"), day):
                del row[name]
                undone = True
        for known in (row.get("views"), row.get("topics")):
            for key in [key for key, view in (known or {}).items()
                        if isinstance(view, dict) and _rewind.later(view.get("day"), day)]:
                del known[key]
                undone = True
        if undone and not set(row) - {"name", "views", "topics"} and not row.get("views") and not row.get("topics"):
            del people[npc_id]
        changed = changed or undone
    if _rewind.later(bucket.get("party_day"), day):
        # 誰が居たかは残していない。無くせば、次の `note_party` がいまの同行者で控え直す
        bucket.pop("party", None)
        del bucket["party_day"]
        changed = True
    return changed


def _write_person(app, npc_id, fields):
    key, bucket, store = _bucket(app)
    if key is None:
        return False
    with store.lock:
        _changing(app, bucket, npc_id).update(fields)
        _rewind.save(_stores, key)
    return True


def person(app, npc_id):
    """その人物の控えの写し（無ければ空の辞書）。"""
    _key, bucket, _store = _bucket(app)
    if bucket is None:
        return {}
    return {name: value for name, value in _person(bucket, npc_id).items() if name != _rewind.PAST}


def spoken(app, npc_id, words):
    """物語欄に出す台詞の1行（`名前「台詞」`）。

    LLM が括弧を付けて返した台詞は、括弧を外してから入れる。
    物語欄は「。」の後で改行するので、台詞の末尾の「。」は落とす（残すと閉じ括弧だけが次の行に落ちる）。
    """
    said = str(words or "").strip().strip("「」").rstrip().rstrip("。")
    return t(SPOKEN, name=ui.character_name(app, npc_id), words=said)


# ============================================================ 同行の記録
def party(app):
    return [str(npc_id) for npc_id in ui.party_member_ids(app) if str(npc_id) != "player"]


def note_party(app):
    """いまの同行者を控える。

    決別した人物が戻ってきたら、決別の記録を消し、不服だった罪とほかの話題も納得したことにする（考えた上で戻ってきた）。
    """
    key, bucket, store = _bucket(app)
    if key is None:
        return
    here, day = party(app), ui.game_day(app)
    if bucket.get("party") == here:
        return
    with store.lock:
        before = bucket.get("party") if isinstance(bucket.get("party"), list) else []
        for npc_id in here:
            row = _changing(app, bucket, npc_id)
            row.setdefault("first", day)
            row["name"] = ui.character_name(app, npc_id)
            if npc_id not in before:
                if row.pop("left", None) is not None:
                    for known in (row.get("views"), row.get("topics")):
                        for view in (known or {}).values():
                            if isinstance(view, dict):
                                view["view"] = ACCEPT
                row.pop("reply", None)
        for npc_id in before:
            if npc_id not in here:
                _changing(app, bucket, npc_id)["last"] = day
        bucket["party"], bucket["party_day"] = here, day
        _rewind.save(_stores, key)


def _seek_former(app):
    """この記録が始まる前に同行していた人物を、セーブに残る跡から1度だけ拾う。

    ゲームは離れた仲間の関係の印（`同行中` / `仲間`）を消し残すことがある。印の残っていない人物は拾えない。
    """
    key, bucket, store = _bucket(app)
    characters = getattr(getattr(app, "world", None), "characters", None)
    if key is None or bucket.get("sought") or not isinstance(characters, dict) or len(characters) < 2:
        return
    found = []
    for npc_id, character in list(characters.items()):
        if str(npc_id) != "player" and npcs.has_mark(character, *PARTNER_MARKS):
            found.append(str(npc_id))
    with store.lock:
        bucket["sought"] = True
        for npc_id in found:
            row = _person(bucket, npc_id, create=True)
            row.setdefault("first", None)
            row.setdefault("name", ui.character_name(app, npc_id))
        _rewind.save(_stores, key)


def former(app):
    """かつて同行し、いまは同行していない生きている人物の id。"""
    _key, bucket, _store = _bucket(app)
    if bucket is None:
        return []
    _seek_former(app)
    here = party(app)
    return [npc_id for npc_id, row in list(bucket["people"].items())
            if isinstance(row, dict) and "first" in row and npc_id not in here
            and ui.character_of(app, npc_id) is not None and not npcs.is_dead(ui.character_of(app, npc_id))]


def was_companion(app, npc_id):
    return str(npc_id) in former(app) or str(npc_id) in party(app)


# ============================================================ 受け止め方
def exempt(owner, ctx, fn):
    """不満も離脱も無い人物を答える関数を登録する（裏稼業の冒険者など）。"""
    window_put(_window()["exempt"], owner, (ctx, fn))


def is_exempt(app, npc_id):
    store = _window()
    for owner, (_ctx, fn) in window_entries(store["exempt"]):
        ok, got = window_call(store, owner, fn, app, str(npc_id))
        if ok and got:
            return True
    return False


def views(app, npc_id):
    """段階（整数）→ `{"view", "day", "words"}`。"""
    raw = person(app, npc_id).get("views")
    return {int(stage): row for stage, row in (raw or {}).items()
            if str(stage).isdigit() and isinstance(row, dict) and row.get("view") in VIEWS}


def _settled_view(known, stage):
    """その段階の受け止め方。より重い段階で納得していれば納得。話していなければ None。"""
    if any(row["view"] == ACCEPT and other >= stage for other, row in known.items()):
        return ACCEPT
    return known[stage]["view"] if stage in known else None


def unspoken(app, npc_id, min_days=0):
    """その人物が居合わせ、まだ考えを話していない罪のうち、いちばん重い段階。無ければ None。"""
    known, today = views(app, npc_id), ui.game_day(app)
    found = {}
    for row in crimes.witnessed(app, npc_id):
        stage = row["stage"]
        if stage <= crimes.PETTY or _settled_view(known, stage) is not None:
            continue
        if not frames.is_number(today) or not frames.is_number(row.get("day")) or today - row["day"] < min_days:
            continue
        found.setdefault(stage, []).append(row)
    if not found:
        return None
    stage = max(found)
    return {"stage": stage, "rows": found[stage]}


def set_view(app, npc_id, stage, view, words=""):
    if view not in VIEWS:
        raise ValueError("bonds: view must be among {}".format(VIEWS))
    key, bucket, store = _bucket(app)
    if key is None:
        return False
    with store.lock:
        row = _changing(app, bucket, npc_id)
        row.setdefault("views", {})[str(int(stage))] = {
            "view": view, "day": ui.game_day(app), "words": str(words or "")}
        _rewind.save(_stores, key)
    return True


def resented(app, npc_id):
    """不服のままの罪の段階のうち、いちばん重いもの。無ければ None（不満を持たない人物も None）。"""
    if is_exempt(app, npc_id):
        return None
    known = views(app, npc_id)
    found = [stage for stage, row in known.items() if _settled_view(known, stage) == RESENT]
    return max(found) if found else None


def declare_topic(owner, ctx, fn):
    """仲間が打ち明ける、罪のほかの話題を答える関数を登録する（自分の勢力が主人公を狙っている、など）。

    `fn(app, npc_id)` は `{"key": 話題の名前, "scene": 打ち明ける場面の文を返す fn(lang)}` か None。
    """
    window_put(_window()["topics"], owner, (ctx, fn))


def topics(app, npc_id):
    """まだ話していない話題の並び。"""
    store, out = _window(), []
    known = person(app, npc_id).get("topics") or {}
    for owner, (_ctx, fn) in window_entries(store["topics"]):
        ok, got = window_call(store, owner, fn, app, str(npc_id))
        if ok and isinstance(got, dict) and got.get("key") and got["key"] not in known:
            out.append(got)
    return out


def set_topic_view(app, npc_id, key, view, words=""):
    if view not in VIEWS:
        raise ValueError("bonds: view must be among {}".format(VIEWS))
    bucket_key, bucket, store = _bucket(app)
    if bucket_key is None:
        return False
    with store.lock:
        _changing(app, bucket, npc_id).setdefault("topics", {})[str(key)] = {
            "view": view, "day": ui.game_day(app), "words": str(words or "")}
        _rewind.save(_stores, bucket_key)
    return True


def topic_view(app, npc_id, key):
    row = (person(app, npc_id).get("topics") or {}).get(str(key))
    return row.get("view") if isinstance(row, dict) else None


# ============================================================ 決別と見逃し
def leave(app, npc_id, why, words="", *, attacked=False):
    """決別を控える。その人物が知っている秘密の罪は噂になる。噂になった罪の行を返す。

    パーティから外すのは呼ぶ側（`part_company`）。
    """
    _write_person(app, npc_id, {"left": {
        "day": ui.game_day(app), "why": str(why or ""), "words": str(words or ""), "attacked": bool(attacked)},
        "reply": None, "name": ui.character_name(app, npc_id)})
    leaked = crimes.leak(app, npc_id)
    for row in leaked:
        rumors.spread(app, row.get("area"), crimes.rumor_weight(row), row.get("what"), OWNER)
    return leaked


def part_company(app, npc_id):
    """パーティから外し、帰る先の施設に置く。外せたら真。

    ゲームの `remove_party_member` は外すだけで施設に置かないので、呼ぶ側が置く（docs/game/party.md）。
    会話の最中に呼ばない（立ち絵が残る）。
    """
    npc_id = str(npc_id)
    character = ui.character_of(app, npc_id)
    if npc_id not in party(app) or character is None:
        note_party(app)     # ゲームが先に外した。控えも合わせないと、戻ってきたことに気づけない
        return False
    try:
        place = app.get_party_leave_facility(character)
    except Exception:
        log_exc("bonds: cannot tell where {} goes back to".format(npc_id))
        place = None
    facility, node = (tuple(place) + (None, None))[:2] if isinstance(place, (tuple, list)) else (place, None)
    app.remove_party_member(npc_id)
    if facility is not None:
        try:
            app.move_npc_to_facility(npc_id, character, facility, node)
        except Exception:
            log_exc("bonds: cannot place {} after leaving the party".format(npc_id))
    note_party(app)
    return True


def parting(app, npc_id):
    """決別の記録（`{"day", "why", "words", "attacked"}`）。決別していなければ None。"""
    row = person(app, npc_id).get("left")
    return dict(row) if isinstance(row, dict) else None


def spare(app, npc_id):
    """とどめを刺さずに去ったことを控える（1人につき1度だけ）。"""
    return _write_person(app, npc_id, {"spared": {"day": ui.game_day(app)}})


def spared(app, npc_id):
    return isinstance(person(app, npc_id).get("spared"), dict)


def parting_note(app, npc_id, lang=None):
    """決別の記録をプロンプトに入れる文。決別していなければ ""。"""
    row = parting(app, npc_id)
    if row is None:
        return ""
    lang = lang or llm.prompt_language()
    player = ui.player_name(app, t(i18n.mark("旅人"), _lang=lang))
    told = crimes.story(app, crimes.known_to(app, npc_id), lang)
    reply = person(app, npc_id).get("reply")
    refused = t(NOTE_REFUSED, _lang=lang, when=crimes.when_text(app, reply.get("day"), lang), words=reply.get("text")) \
        if isinstance(reply, dict) and reply.get("accepts") is False and reply.get("text") else ""
    return t(NOTE_LEFT, _lang=lang, player=player, when=crimes.when_text(app, row.get("day"), lang),
             why=row.get("why") or "", words=row.get("words") or "……",
             attacked=t(NOTE_ATTACKED, _lang=lang, player=player) if row.get("attacked") else "",
             crimes=t(NOTE_CRIMES, _lang=lang, player=player, crimes=told) if told else "") + refused


# ============================================================ 再加入の返事
def rule_text(app, npc_id, lang):
    """もう一度共に旅をするかの決め方の文。知っている罪が償われたかと、好感度で変わる。"""
    player = ui.player_name(app, t(i18n.mark("旅人"), _lang=lang))
    if crimes.known_to(app, npc_id, unsettled=True):
        return t(RULE_REPLY, _lang=lang, player=player)
    fact = t(FACT_ATONED, _lang=lang, player=player) if crimes.known_to(app, npc_id) else ""
    need = EASED_AFFINITY_ATTACKED if (parting(app, npc_id) or {}).get("attacked") else EASED_AFFINITY
    affinity = npcs.affinity_of(app, npc_id)
    eased = frames.is_number(affinity) and affinity >= need
    return t(RULE_EASED if eased else RULE_PAST, _lang=lang, player=player, fact=fact)


def _mark(app, npc_id):
    """返事を聞き直すかどうかの目印。この並びが前と同じなら何も変わっていない。"""
    affinity, today = npcs.affinity_of(app, npc_id), ui.game_day(app)
    left = parting(app, npc_id) or {}
    passed = today - left["day"] if frames.is_number(today) and frames.is_number(left.get("day")) else 0
    known = crimes.rows(app)
    return [max([row["id"] for row in known] or [0]), sum(row.get("settled") is not None for row in known),
            int(affinity // REPLY_AFFINITY_STEP) if frames.is_number(affinity) else 0,
            int(passed // REPLY_STALE_DAYS)]


def refusal(app, npc_id):
    """いまも変わらない断りの返事。聞き直すべきなら None。"""
    row = person(app, npc_id).get("reply")
    if parting(app, npc_id) is None or not isinstance(row, dict) or row.get("accepts") is not False:
        return None
    return row.get("text") if row.get("mark") == _mark(app, npc_id) else None


def answered(app, npc_id, accepts, text):
    """再加入の返事を控える。"""
    _write_person(app, npc_id, {"reply": {"accepts": bool(accepts), "text": str(text or ""),
                                          "mark": _mark(app, npc_id), "day": ui.game_day(app)}})


def decision_of(result):
    """会話の返事から、誘いに応じるか `(accepts, 返事)`。誘いへの答えでなければ None。"""
    answer = llm.as_dict(result)
    if isinstance(answer, dict) and answer.get("type") is None and answer.get("action") is not None:
        answer = llm.as_dict(answer.get("action"))      # 知識の検索を選べる会話では、返事が1段内側に入る
    if not isinstance(answer, dict) or answer.get("type") != INVITE_TYPE \
            or not isinstance(answer.get("accepted"), bool):
        return None
    return answer["accepted"], str(answer.get("statement") or "").strip()


def _partner(app):
    value = getattr(app, "in_conversation", None)
    return str(value) if value not in (None, False, True, "") else None


def install(ctx, write=None):
    """控えを繋ぎ、同行の記録・決別した人物の会話の文・再加入の返事を登録する。何本の MOD が呼んでもよい。"""
    if callable(getattr(ctx, "logger", None)):
        write = ctx.logger("bonds.log")
    _stores.bind(ctx, write)
    crimes.install(ctx, write)
    _rewind.watch(ctx, _stores, _undo, write)
    say = write or (lambda text: None)
    screen = ui.Screen(ctx, say, tag="bonds")

    def after(call):
        try:
            note_party(call.app)
        except Exception:
            ctx.log_exc("bonds: cannot note the party")

    arrivals.install(ctx, write)
    arrivals.on(OWNER, ctx, (arrivals.FACILITY,), after=after, write=write)
    durations.on_days(OWNER, ctx, before=after, after=after, write=write)

    def notes(info):
        """決別した人物との会話の文。"""
        app = info.get("app") or ui.find_app()
        if app is None:
            return None
        return parting_note(app, info.get("npc_id"), info.get("lang")) or None

    modnpc.install(ctx, write=write)
    modnpc.register(OWNER, modnpc.ANY, notes=notes, write=write)

    # -------------------------------------------------- 「雇いたい」の返事
    # 雇用の可否は会話の返事（`conversation_facilitator`）の type と accepted で決まる。別のリクエストは無い
    def rule_of(prompt):
        """誘いへの答え方の行に、決別した相手への決め方を続ける。"""
        app = prompt.req.app
        npc_id = _partner(app) if app is not None else None
        if npc_id is None or parting(app, npc_id) is None or not prompt.has(INVITE_LINE):
            return
        prompt.line(INVITE_LINE).append(rule_text(app, npc_id, prompt.lang) + t(RULE_INVITE, _lang=prompt.lang))
        prompt.req.memo[OWNER] = npc_id

    def read_decision(req):
        npc_id = req.memo.get(OWNER)
        if npc_id is None:
            return
        found = decision_of(req.result)
        if found is None:
            return                  # 誘いの話ではなかった
        answered(req.app, npc_id, *found)
        say("rejoin: {} accepts={} {!r}".format(npc_id, *found))

    replies = prompts.window(OWNER, ctx, REPLY_MANAGERS, write=write)
    replies.edit(rule_of)
    replies.answer(read_decision)

    def offer(app, view):
        """前の返事から何も変わっていない間の「雇いたい」と、家族の「パーティに入れる」。"""
        npc_id = view.partner
        if npc_id is None or parting(app, npc_id) is None:
            return None
        entry = view.find(FAMILY_SPEC)
        if entry is not None:
            return [choices.Choice(entry.get("text"), on_press=lambda app: ask_family(app, npc_id, entry),
                                   base=entry, replace=True)]
        words = refusal(app, npc_id)
        hire = i18n.game(HIRE_TEXT)
        entry = next((e for e in view.buttons if isinstance(e, dict) and e.get("text") == hire), None)
        if words is None or entry is None:
            return None
        return [choices.Choice(hire, on_press=lambda app: speak(app, npc_id, words), base=entry, replace=True)]

    def speak(app, npc_id, words):
        screen.say(app, "{}: {}".format(ui.character_name(app, npc_id), words))     # ゲームの会話の行と同じ形

    def ask_family(app, npc_id, entry):
        words = refusal(app, npc_id)
        if words is not None:
            speak(app, npc_id, words)
            return None

        changed = state.other_save(app)

        def run(app):
            accepts, text = _ask_family(ctx, app, npc_id, write)
            if changed():
                say("rejoin: the reply of {} is dropped ({})".format(npc_id, changed()))
                screen.busy_off(app, restore=False)
                choices.repaint(app)
                return
            if text:
                speak(app, npc_id, text)
            if accepts is False:
                answered(app, npc_id, False, text)
                screen.busy_off(app)
                choices.repaint(app)
                return
            screen.busy_off(app, restore=False)
            cls = ui.cls_of(FAMILY_SPEC)
            if cls is not None:
                screen.start_phase(app, cls(app), entry.get("text"))

        screen.busy_on(app)
        screen.run_phase(app, entry.get("text"), run, label="rejoin", busy_off_on_error=True)
        return None

    choices.provide(ctx, screen, offer=offer, owner=OWNER)


def _ask_family(ctx, app, npc_id, write=None):
    """家族に再加入を頼む。`(応じるか, 返事)`。答えが無ければ `(None, "")`。"""
    lang = llm.prompt_language()
    character = ui.character_of(app, npc_id)
    player = ui.player_name(app, t(i18n.mark("旅人"), _lang=lang))
    structure = llm.create_structure(ctx, "ModRejoinReply", {"text": (str, ...), ACCEPTS_FIELD: (bool, ...)},
                                     label="rejoin")
    prompt = t(RULE_FAMILY, _lang=lang, name=ui.character_name(app, npc_id), player=player,
               profile=getattr(character, "profile", "") or "", personality=getattr(character, "personality", "") or "",
               speech=getattr(character, "speech_style", "") or "", affinity=npcs.affinity_of(app, npc_id) or 0,
               note=parting_note(app, npc_id, lang), rule=rule_text(app, npc_id, lang) + t(RULE_FAMILY_ANSWER, _lang=lang))
    try:
        data = llm.ask(ctx, FAMILY_MANAGER, llm.add_language_rule([{"role": "user", "content": prompt}]),
                       timeout=FAMILY_TIMEOUT, structure=structure, label="rejoin", write=write)
    except Exception:
        log_exc("bonds: cannot ask {} to rejoin".format(npc_id))
        data = None
    if not isinstance(data, dict) or not isinstance(data.get(ACCEPTS_FIELD), bool):
        return None, ""
    return data[ACCEPTS_FIELD], str(data.get("text") or "").strip()
