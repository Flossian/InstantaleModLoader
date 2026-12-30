# -*- coding: utf-8 -*-
"""依頼の依頼人（実在の人物）を MOD どうしで分け合う窓口。

依頼のデータには依頼人の id が無く、`client_name` は名前の文字列だけ（GAME.md §2.9）。
ゲームが作る依頼の依頼人は実在の人物と結びついておらず、名前の一部で照らすと同名の別人を拾う
（同じ世界で「エドワード」が3つの拠点の依頼人に現れ、実在のエドワードは1人だった）。
依頼人が実在の人物だと分かっているのは、その依頼を作った MOD だけ
（`301_` の会話から作った依頼、`336_` の裏の仕事と処刑場からの脱出）。
MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。

    置く側（apply() の中）   quest_clients.declare(owner, ctx, fn)
                             fn(app) -> [{"quest", "npc_id", "npc_name"}, …]
    読む側                   quest_clients.client_of(app, quest_id)   # その依頼の行か None
                             quest_clients.clients(app)               # 行の並び（`owner` を足して返す）

依頼人にならない人物（事件のあいだだけ居る人物など、依頼を出しても後で居なくなる相手）も、ここで分け合う。
分かっているのはその人物を出した MOD だけで、会話から依頼を作る MOD（`301_`）はそれを聞いて選択肢を出さない。

    置く側（apply() の中）   quest_clients.decline(owner, ctx, fn)
                             fn(app, npc_id) -> 理由の文字列（依頼人にならない）/ None
    読む側                   why, by = quest_clients.declined(app, npc_id)   # 誰も断っていなければ (None, None)

いま別の用件で頼みごとをしている人物（街の出来事の解決を頼んでいる人など）も、ここで分け合う。
その会話から別の依頼を作ると同じ話の依頼が2つできるので、会話から依頼を作る MOD（`301_`）は「依頼を作る」だけを出さない。
その人物の依頼を受ける選択肢は出してよい（`decline` との違い）。

    置く側（apply() の中）   quest_clients.hold(owner, ctx, fn)
                             fn(app, npc_id) -> 理由の文字列（別の依頼を作らせない）/ None
    読む側                   why, by = quest_clients.held(app, npc_id)   # 誰も置いていなければ (None, None)
                             quest_clients.held(app, npc_id, ignore=OWNER)   # 自分の登録を除いて聞く

依頼の id と人物の id は文字列にそろえて返す。
登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。
登録した ctx が用済み（`ctx.superseded()`）になった登録は数えない（`board` / `quest_claims` と同じ）。
`fn` が投げた例外は握り、その MOD は何も置かなかったものとみなす（`errors` に残す）。
`fn` は控えの錠を待たずに読むだけにする（`quest_claims` と同じ理由。読む側は会話の組み立ての最中に聞きに来る）。

置き場は `sys` の属性（`_instantale_quest_clients`）。注入し直しをまたいで残る。
"""
import sys

from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_quest_clients"


def _store():
    return state.process_store(STORE_ATTR, {"clients": {}, "decliners": {}, "holders": {}, "errors": []})


def declare(owner, ctx, fn):
    """`owner` が依頼人を知っている依頼の行を返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["clients"], owner, (ctx, fn))


def withdraw(owner):
    """登録を下げる。"""
    _store()["clients"].pop(str(owner), None)


def clients(app):
    """依頼人の分かっている依頼の行。"""
    store = _store()
    out = []
    for owner, (_ctx, fn) in window_entries(store["clients"]):
        ok, got = window_call(store, owner, fn, app)
        if not ok:
            continue
        for row in got or ():
            if not isinstance(row, dict) or row.get("quest") in (None, ""):
                continue
            if row.get("npc_id") in (None, "") and not row.get("npc_name"):
                continue
            row = dict(row)
            row["quest"] = str(row["quest"])
            row["npc_id"] = "" if row.get("npc_id") in (None, "") else str(row["npc_id"])
            row["npc_name"] = row.get("npc_name") or ""
            row["owner"] = owner
            out.append(row)
    return out


def client_of(app, quest_id):
    """その依頼の行。誰も置いていなければ None。"""
    quest_id = str(quest_id)
    for row in clients(app):
        if row["quest"] == quest_id:
            return row
    return None


def decline(owner, ctx, fn):
    """`owner` が、その人物は依頼人にならないかを返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["decliners"], owner, (ctx, fn))


def withdraw_decline(owner):
    """`decline` の登録を下げる。"""
    _store()["decliners"].pop(str(owner), None)


def declined(app, npc_id):
    """`(理由, 断っている持ち主)`。誰も断っていなければ `(None, None)`。人物の id は文字列で渡す。"""
    return _reason("decliners", app, npc_id)


def hold(owner, ctx, fn):
    """`owner` が、その人物との会話から別の依頼を作らせないかを返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["holders"], owner, (ctx, fn))


def withdraw_hold(owner):
    """`hold` の登録を下げる。"""
    _store()["holders"].pop(str(owner), None)


def held(app, npc_id, ignore=None):
    """`(理由, 止めている持ち主)`。誰も止めていなければ `(None, None)`。人物の id は文字列で渡す。

    `ignore` の持ち主の登録は数えない（頼みごとをする MOD が、ほかの MOD の頼みごとと重ならないかを聞くとき）。
    """
    return _reason("holders", app, npc_id, ignore)


def _reason(kind, app, npc_id, ignore=None):
    if npc_id in (None, ""):
        return None, None
    store = _store()
    for owner, (_ctx, fn) in window_entries(store[kind]):
        if ignore is not None and owner == str(ignore):
            continue
        ok, got = window_call(store, owner, fn, app, str(npc_id))
        if ok and isinstance(got, str) and got:
            return got, owner
    return None, None


def owners():
    """いま数えている登録の持ち主。ログ用。"""
    return [owner for owner, _entry in window_entries(_store()["clients"])]


def reset():
    """全部忘れる（検査用）。"""
    setattr(sys, STORE_ATTR, {"clients": {}, "decliners": {}, "holders": {}, "errors": []})
