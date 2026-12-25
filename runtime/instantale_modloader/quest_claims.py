# -*- coding: utf-8 -*-
"""掲示板の依頼を、主人公以外の誰が狙い・片付けたか、どれが急ぎかを MOD どうしで分け合う窓口。

依頼を片付ける人物を持つ MOD（ライバルの冒険者など）と、依頼の行方を見て世界を動かす MOD（街の出来事など）がある。
後者が前者の控えのファイルを直に読むと、控えの形を変えたとき・片付ける人物が増えたときに黙って読めなくなる。
MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。

    片付ける側（apply() の中）   quest_claims.declare(owner, ctx, fn)
                                 fn(app) -> [{"quest", "area", "title", "by", "state", "day"}, …]
                                 state は AIMING（狙っている）/ DONE（片付けた）。by は片付ける人物の名前
    急ぎを置く側（apply() の中） quest_claims.declare_urgent(owner, ctx, fn)
                                 fn(app) -> [{"quest", "area", "why"}, …]   # 放っておくと悪くなる依頼など
                                 画面に見せる文も添えられる: "kind"（何の急ぎか）と "note"（放っておくとどうなるか）。
                                 置く側が画面の言語に訳して渡す
    主人公だけの依頼を置く側     quest_claims.declare_reserved(owner, ctx, fn)
                                 fn(app) -> 依頼の id の並び   # 主人公が片付けないと意味が無い依頼（道の依頼など）
    読む側                       quest_claims.claims(app, state=None)     # 行の並び（`owner` を足して返す）
                                 quest_claims.claim_of(app, quest_id, state=None)   # その依頼の行か None
                                 quest_claims.urgent(app)                 # 急ぎの行の並び（`owner` を足して返す）
                                 quest_claims.reserved(app)               # 主人公だけの依頼の id（文字列）の集合

主人公だけの依頼は、掲示板には出したまま、ほかの人物に狙わせない・片付けさせないもの
（掲示板から隠す依頼は `board.declare_kept_off`）。

依頼の id は文字列にそろえて返す。
登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。
登録した ctx が用済み（`ctx.superseded()`）になった登録は数えない（`board` / `talk_affinity` と同じ）。
`fn` が投げた例外は握り、その MOD は何も置かなかったものとみなす（`errors` に残す）。
**`fn` は控えの錠を取らずに読むだけにする。**
読む側は自分の控えの錠を持ったまま聞きに来る（ライバルが狙いを決める最中など）。
置く側も錠を取ると、2つの MOD が互いの錠を逆の順に取り合い、別々のスレッドで固まるおそれがある。
1つの依頼に別々の持ち主の行が重なったら、`claim_of` は片付けた行を狙っている行より先に返す。

置き場は `sys` の属性（`_instantale_quest_claims`）。注入し直しをまたいで残る。
"""
import sys

from . import window_call, window_entries, window_put
from . import state as _state_mod       # `claims(app, state=)` の引数と名前を分ける

STORE_ATTR = "_instantale_quest_claims"

AIMING = "aiming"
DONE = "done"


def _store():
    return _state_mod.process_store(STORE_ATTR, {"claims": {}, "urgent": {}, "reserved": {}, "errors": []})


def declare(owner, ctx, fn):
    """`owner` が狙っている・片付けた依頼の行を返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["claims"], owner, (ctx, fn))


def declare_urgent(owner, ctx, fn):
    """`owner` が急ぎとする依頼の行を返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["urgent"], owner, (ctx, fn))


def declare_reserved(owner, ctx, fn):
    """`owner` が主人公だけのものとする依頼の id を返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["reserved"], owner, (ctx, fn))


def withdraw(owner):
    """`owner` の登録を全部下げる。"""
    store = _store()
    store["claims"].pop(str(owner), None)
    store["urgent"].pop(str(owner), None)
    store["reserved"].pop(str(owner), None)


def _rows(kind, app):
    store = _store()
    out = []
    for owner, (_ctx, fn) in window_entries(store[kind]):
        ok, got = window_call(store, "{} {}".format(kind, owner), fn, app)
        if not ok:
            continue
        for row in got or ():
            if not isinstance(row, dict) or row.get("quest") in (None, ""):
                continue
            row = dict(row)
            row["quest"] = str(row["quest"])
            if row.get("area") is not None:
                row["area"] = str(row["area"])
            row["owner"] = owner
            out.append(row)
    return out


def claims(app, state=None):
    """狙っている・片付けた依頼の行。`state` を渡せばその状態だけ。"""
    rows = _rows("claims", app)
    if state is not None:
        rows = [row for row in rows if row.get("state") == state]
    return rows


def claim_of(app, quest_id, state=None):
    """その依頼の行。片付けた行を先に返す。誰も置いていなければ None。"""
    rows = [row for row in claims(app, state) if row["quest"] == str(quest_id)]
    rows.sort(key=lambda row: 0 if row.get("state") == DONE else 1)
    return rows[0] if rows else None


def urgent(app):
    """急ぎの依頼の行。"""
    return _rows("urgent", app)


def reserved(app):
    """主人公だけの依頼の id（文字列）の集合。誰も置いていなければ空。"""
    store = _store()
    found = set()
    for owner, (_ctx, fn) in window_entries(store["reserved"]):
        ok, got = window_call(store, "reserved {}".format(owner), fn, app)
        for quest_id in (got or ()) if ok else ():
            if quest_id not in (None, "") and not isinstance(quest_id, bool):
                found.add(str(quest_id))
    return found


def owners():
    """いま数えている登録の持ち主（片付ける側・急ぎを置く側）。ログ用。"""
    store = _store()
    return ([owner for owner, _entry in window_entries(store["claims"])],
            [owner for owner, _entry in window_entries(store["urgent"])])


def reset():
    """全部忘れる（検査用）。"""
    setattr(sys, STORE_ATTR, {"claims": {}, "urgent": {}, "reserved": {}, "errors": []})
