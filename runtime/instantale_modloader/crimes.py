# -*- coding: utf-8 -*-
"""主人公が犯した罪の記録を、MOD どうしで分け合う窓口。TECH.md §3.3.47。

ゲームに残るのは土地ごとの手配度だけで、手配されなかった悪事は数値のどこにも残らない。
罪を起こす MOD（`336_` の盗み・裏の仕事・自由行動）がここに書き、
罪を見て動く MOD（仲間が考えを話す場面・ライバル・刺客・再加入の返事）がここから読む。
MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。

    使う前（apply() の中）   crimes.install(ctx, write)
    罪を書く側               crimes.record(app, what, stage, spread=crimes.SECRET, area=…, target=…, seen=…, by=OWNER)
    償わせる側               crimes.settle(app, area=…, how="fine")         # 罰金・服役・無罪・約束
    噂にする側               crimes.leak(app, npc_id)                       # その人物が知っている秘密の罪を噂にする
                             crimes.rumor_weight(row)                       # 窓口 rumors に流すときの重さ
    読む側                   crimes.rows(app) / known_to(app, npc_id) / public(app, area=…) / weight(app)
    プロンプトに入れる       crimes.story(app, rows, lang)                  # 「・3ヵ月前、〈土地〉で〈行い〉（手配された）」の並び

罪の1行（`rows` などが返す写し）:

| 鍵 | |
|---|---|
| `id` | 通し番号（周回の中で重ならない整数） |
| `day` / `area` / `place` | 起きた日・土地の id・その時の土地の名前 |
| `what` / `target` | 何をしたか（名詞）・相手や標的。書く側がプロンプトの言語で渡す |
| `stage` | 罪の段階（下の表） |
| `spread` | 知れ渡り方。`FOUND`（発覚した）・`RUMOR`（噂になっている）・`SECRET`（誰にも知られていない） |
| `seen` | その場に居た仲間の id の並び |
| `settled` | 償った日。日の分からない償いは `UNKNOWN_DAY`、まだなら None |
| `leaked` | 秘密の罪が噂になった日（なっていなければ無い） |

| 段階 | 罪 | 重さ |
|---|---|---|
| `PETTY`（0） | 無銭飲食・小さな乱暴など | 1 |
| `THEFT`（1） | 盗み・密輸・盗掘 | 3 |
| `SABOTAGE`（2） | 破壊工作・脱獄の手引き | 5 |
| `ROBBERY`（3） | 強盗 | 8 |
| `KILLING`（4） | 殺し | 12 |

誰が何を知っているか:

- その場に居た仲間（`seen`）は、秘密の罪も知っている
- ほかの人物が知っているのは、発覚した罪と噂になった罪だけ
- 償った罪も記録には残る（`weight` は数えない）
- 前のセーブに戻したら、そのセーブより後の罪・償い・噂は無かったことになる（`_rewind`）。番号（`last_id`）は戻さない

記録は `state/crimes/<世界>×<主人公>.json`。セーブの人物の記憶（`memory` / `knowledge`）には書かない。
登録ではなく記録なので、書いた MOD を切っても残る。
"""
from . import _rewind, i18n, log_exc, state, ui

t = i18n.translator(__file__)

STATE_DIRNAME = "crimes"
STORE_ATTR = "_instantale_crimes_store"
_KEY_OVERRIDE_ATTR = "_instantale_crimes_key_override"

FOUND = "found"
RUMOR = "rumor"
SECRET = "secret"
SPREADS = (FOUND, RUMOR, SECRET)
PUBLIC = (FOUND, RUMOR)

PETTY, THEFT, SABOTAGE, ROBBERY, KILLING = range(5)
STAGES = (PETTY, THEFT, SABOTAGE, ROBBERY, KILLING)
WEIGHTS = {PETTY: 1, THEFT: 3, SABOTAGE: 5, ROBBERY: 8, KILLING: 12}
#: 噂にするときの重さ（窓口 `rumors` の目盛り＝手配されていれば下がったはずの手配度）。`336_` の裏の仕事の下がり幅に合わせる。
RUMOR_WEIGHTS = {PETTY: 5, THEFT: 10, SABOTAGE: 20, ROBBERY: 20, KILLING: 30}
#: 残す行の上限。古い、償い終えた行から落とす（全部が償っていない行なら古い順）。
ROWS_MAX = 300
#: いつ起きたか分からない罪の `day` と、いつ償ったか分からない `settled`。
#: 日付ではないので、前のセーブに戻しても取り消されない（`_rewind.later`）。
UNKNOWN_DAY = ""
#: プロンプトに並べる行の上限の既定。
STORY_LIMIT = 6

#: プロンプトに入れる1行の形。言語は足す先のプロンプトの言語。
LINE_FULL = i18n.mark("・{when}、{place}で{what}（相手: {target}。{spread}）")
LINE = i18n.mark("・{when}、{place}で{what}（{spread}）")
SPREAD_WORDS = {
    FOUND: i18n.mark("発覚している"),
    RUMOR: i18n.mark("証拠は無いが噂になっている"),
    SECRET: i18n.mark("世間には知られていない"),
}
SETTLED_WORD = i18n.mark("{spread}、償いは済んでいる")
WHEN_TODAY = i18n.mark("今日")
WHEN_DAYS = i18n.mark("{count}日前")
WHEN_MONTHS = i18n.mark("{count}ヵ月前")
WHEN_YEARS = i18n.mark("{count}年前")
WHEN_UNKNOWN = i18n.mark("以前")
PLACE_UNKNOWN = i18n.mark("どこかの土地")

_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)


def install(ctx, write=None):
    """控えを今の世代の `ctx` に繋ぐ。罪を書く・読む MOD は `apply()` の中で必ず呼ぶ。"""
    _stores.bind(ctx, write)
    _rewind.watch(ctx, _stores, _undo, write)


def _undo(bucket, day):
    """`day` より後の罪を外し、`day` より後の償いと噂を取り消す。変えたら真。

    `last_id` は下げない。下げると、前に控えた目印（`last_id` / `since_id`）より小さい番号を新しい罪に付け直すことがある。
    """
    found = bucket.get("rows") if isinstance(bucket.get("rows"), list) else []
    kept = [row for row in found if not (isinstance(row, dict) and _rewind.later(row.get("day"), day))]
    changed = len(kept) != len(found)
    if changed:
        bucket["rows"] = kept
    for row in kept:
        if not isinstance(row, dict):
            continue
        if _rewind.later(row.get("settled"), day):
            row["settled"], changed = None, True
            row.pop("how", None)
        if _rewind.later(row.get("leaked"), day):
            row["spread"], changed = SECRET, True
            del row["leaked"]
    return changed


def _bucket(app):
    """`(鍵, 控え, 錠を持つ控えの入れ物)`。周回が分からなければ `(None, None, None)`。"""
    key, bucket = _stores.bucket(app)
    if key is None:
        return None, None, None
    if not isinstance(bucket.get("rows"), list):
        bucket["rows"] = []
    return key, bucket, _stores.store()


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _valid(row):
    return isinstance(row, dict) and _is_int(row.get("id")) and row.get("stage") in STAGES \
        and row.get("spread") in SPREADS


def weight_of(row):
    """罪1つの重さ。"""
    return WEIGHTS.get(row.get("stage"), 0)


def rumor_weight(row):
    """罪1つを噂にするときの重さ（`rumors.spread` に渡す）。`weight_of` とは目盛りが違う。"""
    return RUMOR_WEIGHTS.get(row.get("stage"), 0)


def _trim(rows):
    """上限を超えた分を落とす。償った行を古い順に、足りなければ残りも古い順に。"""
    over = len(rows) - ROWS_MAX
    if over <= 0:
        return
    order = sorted(range(len(rows)), key=lambda i: (rows[i].get("settled") is None, i))
    for index in sorted(order[:over], reverse=True):
        del rows[index]


def record(app, what, stage, *, spread=SECRET, area=None, target="", seen=None, by="", day=None,
           settled=None):
    """罪を1つ書く。書いた行の写しを返す（書けなければ None）。

    `area` を省けば今いる土地、`seen` を省けば今の同行者、`day` を省けば今日。
    `settled` は、もう償いの済んだ罪を引き継ぐときの、償った日（分からなければ `UNKNOWN_DAY`）。
    """
    if stage not in STAGES or spread not in SPREADS or not str(what or "").strip():
        return None
    key, bucket, store = _bucket(app)
    if key is None:
        return None
    if area is None:
        area = ui.area_id_of(ui.current_area(app))
    if seen is None:
        seen = ui.party_member_ids(app)
    with store.lock:
        rows = bucket["rows"]
        row = {"id": max([r["id"] for r in rows if _valid(r)] + [_last(bucket)]) + 1,
               "day": ui.game_day(app) if day is None else day,
               "area": str(area) if area not in (None, "") else "",
               "place": ui.area_name(app, area) if area not in (None, "") else "",
               "what": str(what).strip(), "target": str(target or "").strip(), "stage": stage, "spread": spread,
               "seen": [str(npc_id) for npc_id in seen or () if str(npc_id) != "player"],
               "settled": settled, "by": str(by or "")}
        bucket["last_id"] = row["id"]
        rows.append(row)
        _trim(rows)
        _rewind.save(_stores, key)
    return dict(row)


def _last(bucket):
    return bucket["last_id"] if _is_int(bucket.get("last_id")) else 0


def rows(app, *, unsettled=False):
    """記録の全部（古い順の写し）。`unsettled` なら償っていない罪だけ。"""
    _key, bucket, store = _bucket(app)
    if bucket is None:
        return []
    with store.lock:
        return [dict(row) for row in bucket["rows"]
                if _valid(row) and (not unsettled or row.get("settled") is None)]


def public(app, *, area=None, unsettled=False):
    """世間に知られている罪（発覚と噂）。`area` を渡せばその土地で起きた分だけ。"""
    return [row for row in rows(app, unsettled=unsettled)
            if row["spread"] in PUBLIC and (area is None or row.get("area") == str(area))]


def witnessed(app, npc_id, *, unsettled=False):
    """その人物が居合わせた罪。"""
    return [row for row in rows(app, unsettled=unsettled) if str(npc_id) in (row.get("seen") or ())]


def known_to(app, npc_id, *, unsettled=False):
    """その人物が知っている罪（居合わせた罪と、世間に知られている罪）。"""
    return [row for row in rows(app, unsettled=unsettled)
            if row["spread"] in PUBLIC or str(npc_id) in (row.get("seen") or ())]


def weight(app, *, since_id=0):
    """世間に知られていて、まだ償っていない罪の重さの合計。`since_id` より後の罪だけを数えることもできる。"""
    return sum(weight_of(row) for row in public(app, unsettled=True) if row["id"] > since_id)


def last_id(app):
    """いちばん新しい罪の番号（無ければ 0）。「ここから後に罪を重ねたか」を見るための目印に控える。"""
    _key, bucket, _store = _bucket(app)
    return _last(bucket) if bucket is not None else 0


def settle(app, *, area=None, how="", only_public=True):
    """罪を償ったことにする。変えた件数を返す。

    `area` を渡せばその土地の罪だけ。
    誰にも知られていない罪は、罰金や服役では償われない（`only_public`）。
    """
    key, bucket, store = _bucket(app)
    if key is None:
        return 0
    count = 0
    with store.lock:
        for row in bucket["rows"]:
            if not _valid(row) or row.get("settled") is not None:
                continue
            if area is not None and row.get("area") != str(area):
                continue
            if only_public and row["spread"] not in PUBLIC:
                continue
            row["settled"], row["how"] = ui.game_day(app), str(how or "")
            count += 1
        if count:
            _rewind.save(_stores, key)
    return count


def leak(app, npc_id):
    """その人物が居合わせた秘密の罪を噂にする。噂になった行の写しを返す。"""
    key, bucket, store = _bucket(app)
    if key is None:
        return []
    out = []
    with store.lock:
        for row in bucket["rows"]:
            if _valid(row) and row["spread"] == SECRET and row.get("settled") is None \
                    and str(npc_id) in (row.get("seen") or ()):
                row["spread"], row["leaked"] = RUMOR, ui.game_day(app)
                out.append(dict(row))
        if out:
            _rewind.save(_stores, key)
    return out


def import_once(app, owner, build):
    """この記録が始まる前の罪を、周回と持ち主につき1度だけ引き継ぐ。`build(app)` は `record` に渡す辞書の並び。

    いつ起きたか分からない罪は `day=UNKNOWN_DAY` で渡す。

    書いた件数を返す（前に引き継いであれば 0）。
    """
    key, bucket, store = _bucket(app)
    if key is None or str(owner) in (bucket.get("imported") or ()):
        return 0
    try:
        found = list(build(app) or ())
    except Exception:
        log_exc("crimes: cannot import what happened before the record began")
        return 0
    with store.lock:
        done = bucket.setdefault("imported", [])
        if str(owner) in done:
            return 0
        done.append(str(owner))
        count = 0
        for fields in found:
            count += record(app, **dict({"by": owner}, seen=(), **fields)) is not None
        _rewind.save(_stores, key)
    return count


# ============================================================ プロンプトの文
def when_text(app, day, lang=None):
    """「3ヵ月前」の形。日が分からなければ「以前」。"""
    today = ui.game_day(app)
    if not _is_int(day) or not _is_int(today) or day > today:
        return t(WHEN_UNKNOWN, _lang=lang)
    passed = today - day
    if passed < 1:
        return t(WHEN_TODAY, _lang=lang)
    if passed < 30:
        return t(WHEN_DAYS, count=passed, _lang=lang)
    if passed < 360:
        return t(WHEN_MONTHS, count=passed // 30, _lang=lang)
    return t(WHEN_YEARS, count=passed // 360, _lang=lang)


def line(app, row, lang=None):
    """罪1つの1行。"""
    spread = t(SPREAD_WORDS[row["spread"]], _lang=lang)
    if row.get("settled") is not None:
        spread = t(SETTLED_WORD, spread=spread, _lang=lang)
    fields = {"when": when_text(app, row.get("day"), lang), "what": row.get("what") or "",
              "place": row.get("place") or t(PLACE_UNKNOWN, _lang=lang), "spread": spread}
    if row.get("target"):
        return t(LINE_FULL, target=row["target"], _lang=lang, **fields)
    return t(LINE, _lang=lang, **fields)


def story(app, found, lang=None, limit=STORY_LIMIT):
    """罪の並びをプロンプトに入れる文にする。重い順に `limit` 件を選び、起きた順に並べる。空なら ""。"""
    picked = sorted(found or (), key=lambda row: (-weight_of(row), -row["id"]))[:limit]
    return "\n".join(line(app, row, lang) for row in sorted(picked, key=lambda row: row["id"]))
