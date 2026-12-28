# -*- coding: utf-8 -*-
"""しばらく姿を見せない人物（休養）を、MOD どうしで分け合う窓口。TECH.md §3.3.48。

戦って負かした冒険者は死なせず、しばらく休ませてから元の暮らしに戻す。
`config['is_dead']` で隠すと、その人物を持つ MOD（ライバルなど）が死んだとみなして別の人物を選び直す。
名簿から外すと、ゲームが世界とセーブで共有する辞書を通して、次の主人公の世界まで変わりうる。
そこで人物のデータには何も書かず、休んでいることだけをここに控え、一覧と抽選の側で外す。

    使う前（apply() の中）   absences.install(ctx, write)
    休ませる側               absences.rest(app, npc_id, days, why="injury", by=OWNER)
    人物を選ぶ MOD           if absences.is_away(app, npc_id): 選ばない
    読む側                   absences.days_left(app, npc_id) / absences.away_ids(app)

- 日が来れば、何もしなくても戻る（`is_away` が偽になる）
- 「会話する」の相手の一覧とギルドの冒険者の一覧からは、窓口が組み直しのたびに外す
- 休みに入るとき、減った体力を最大まで戻す（戦いで 0 になったまま戻ってこないように）
- 今の休みより短い休みを重ねても縮めない
- 同行者は休ませない（先にパーティから外すのは呼ぶ側）
- 前のセーブに戻したら、そのセーブより後に始まった休みは無かったことになる（`_rewind`）

控えは `state/absences/<世界>×<主人公>.json`。
"""
from . import _rewind, choices, frames, state, ui

STATE_DIRNAME = "absences"
STORE_ATTR = "_instantale_absences_store"
_KEY_OVERRIDE_ATTR = "_instantale_absences_key_override"
OWNER = choices.LOADER_OWNER_PREFIX + "absences"
TALK_SPEC = "ConversationStartManager"
#: 終わった休みを残しておく日数（前のセーブに戻したときに使う）。
KEEP_DAYS = 90

_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)


def install(ctx, write=None):
    """控えを繋ぎ、人物の一覧から休んでいる人物を外す処理を登録する。何本の MOD が呼んでもよい。"""
    _stores.bind(ctx, write)
    _rewind.watch(ctx, _stores, _trim, write)

    def refresh(app, buttons):
        if not isinstance(buttons, list) or choices.listing() is None:
            return
        away = away_ids(app)
        if not away:
            return
        buttons[:] = [entry for entry in buttons
                      if not (ui.spec_cls_name(entry) == TALK_SPEC
                              and str((ui.spec_args(entry) or [""])[0]) in away)]

    choices.provide(ctx, refresh=refresh, owner=OWNER)


_is_day = _rewind.is_day


def _trim(bucket, day):
    """`day` より後に始まった休みと、切り上げを取り消す。変えたら真。"""
    changed = False
    for npc_id, row in list(bucket.items()):
        while isinstance(row, dict) and _rewind.later(row.get("since"), day):
            row, changed = row.get("before"), True
        if not isinstance(row, dict):
            del bucket[npc_id]
            continue
        if _rewind.later(row.get("ended"), day):
            del row["ended"]
            changed = True
        bucket[npc_id] = row
    return changed


def _expired(row, today):
    """もう残しておかなくてよい休みか。"""
    return isinstance(row, dict) and _is_day(row.get("until")) and row["until"] + KEEP_DAYS <= today


def rest(app, npc_id, days, *, why="", by=""):
    """`npc_id` を `days` 日のあいだ休ませる。戻る日を返す（控えられなければ None）。"""
    key, bucket = _stores.bucket(app)
    today = ui.game_day(app)
    npc_id = str(npc_id)
    if key is None or not _is_day(today) or days <= 0 or npc_id in [str(x) for x in ui.party_member_ids(app)]:
        return None
    store = _stores.store()
    with store.lock:
        until = today + int(days)
        known = bucket.get(npc_id)
        if _left(known, today):
            until = max(until, known["until"])
        for other in [k for k, row in bucket.items() if _expired(row, today)]:
            del bucket[other]
        known = bucket.get(npc_id)
        if isinstance(known, dict) and known.get("since") == today:
            known = known.get("before")
        bucket[npc_id] = {"until": until, "since": today, "why": str(why or ""), "by": str(by or "")}
        if isinstance(known, dict):
            bucket[npc_id]["before"] = known
        _rewind.save(_stores, key)
    heal(ui.character_of(app, npc_id))
    return until


def heal(character):
    """減った体力を最大まで戻す。"""
    top = getattr(character, "max_hp", None)
    if frames.is_number(top) and top > 0:
        character.current_hp = top


def _left(row, today):
    if not isinstance(row, dict) or not _is_day(row.get("until")) or not _is_day(today) or "ended" in row \
            or _rewind.later(row.get("since"), today):
        return 0
    return max(0, row["until"] - today)


def days_left(app, npc_id):
    """戻るまでの日数。休んでいなければ 0。"""
    _key, bucket = _stores.bucket(app)
    return _left((bucket or {}).get(str(npc_id)), ui.game_day(app))


def is_away(app, npc_id):
    """休んでいて、いまは姿を見せない人物か。"""
    return days_left(app, npc_id) > 0


def away_ids(app):
    """いま休んでいる人物の id（文字列）の集合。"""
    _key, bucket = _stores.bucket(app)
    return {npc_id for npc_id in list(bucket or {}) if days_left(app, npc_id) > 0}


def end(app, npc_id):
    """休みを切り上げる。休んでいたら真。"""
    key, bucket = _stores.bucket(app)
    if key is None or days_left(app, npc_id) <= 0:
        return False
    store = _stores.store()
    with store.lock:
        bucket[str(npc_id)]["ended"] = ui.game_day(app)
        _rewind.save(_stores, key)
    return True
