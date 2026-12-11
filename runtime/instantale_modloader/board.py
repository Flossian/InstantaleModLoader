# -*- coding: utf-8 -*-
"""依頼の掲示板のことを MOD どうしで分け合う窓口。掲示板に出さない依頼と、依頼に添える事情。

ゲーム自身の依頼の生成で依頼を作り、ギルドの掲示板からは隠して自分の入口から受けさせる MOD がある
（`336_` の裏の仕事・処刑場からの脱出）。
掲示板の依頼を拾う MOD（`911_` のライバルの狙い）は、世界の依頼の一覧から「その土地の未完了の依頼」を選ぶので、
窓口が無いと掲示板に出ない依頼まで拾う（2026-10-05 の実機。ライバルが裏の仕事を片付けたことになり、
裏の依頼掲示板からも消えた）。
MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。

    隠す側（apply() の中）   board.declare_kept_off(owner, ctx, fn)
                             fn(app) -> 依頼の id の並び（掲示板に出さない依頼）
    読む側                   ids = board.kept_off(app)        # 文字列の id の集合。誰も置いていなければ空

登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。
登録した ctx が用済み（`ctx.superseded()`）になった登録は数えない（`wanted` と同じ）。
`fn` が投げた例外は握り、その MOD は何も置かなかったものとみなす（`errors` に残す）。

掲示板を自分の画面で見せる MOD（`931_`）へは、依頼ごとの事情と、自分の入口の一覧が掲示板だということを渡す。

    事情を置く側（apply() の中）   board.declare_notes(owner, ctx, fn)
                                   fn(app, quest_id) -> 事情の辞書 / None（その依頼に言うことが無い）
                                   board.declare_notes(owner, ctx, fn, story=True)   # 物語の依頼の事情
    一覧を出す側（apply() の中）   board.declare_listing(owner, ctx, fn)
                                   fn(app) -> {"title": 題, "search": 依頼を探すボタンの文言} / None（いまは出していない）
    読む側                         board.notes(app, quest_id)     # まとめた事情（下の表の鍵がすべて在る）
                                   board.notes(app, quest_id, story=True)            # 物語の依頼
                                   board.listing(app)             # 出している一覧（`owner` を足す）か None

物語の依頼は街の依頼と別の表にあり、id が重なる（`ui.story_quest_of`）。
同じ関数に両方を聞くと、街の依頼しか知らない MOD が id の同じ別の依頼の事情を答えるので、登録も聞き方も分ける。

事情の鍵（どれも省ける）:

| 鍵 | 中身 | 重なったら |
|---|---|---|
| `mult` | 報酬の倍率 | 掛け合わせる |
| `stamina` | 片付けたときに主人公から減るスタミナ（少なくとも減る量） | 後の登録 |
| `kind` | 依頼の種類の名前 | 後の登録 |
| `summary` | 依頼の概要の差し替え（MOD が概要に足した1行を除いた文など）。空文字なら、見せる概要が無い | 後の登録 |
| `days` | 取り下げられるまでの日数 | 少ないほう |
| `rows` | `[(見出し, 中身, 調子)]`。調子は `"gain"` / `"loss"` / None | 並べる |

文は置く側が画面の言語に訳して渡す。

置き場は `sys` の属性（`_instantale_board`）。注入し直しをまたいで残る。
"""
import sys

from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_board"


def _empty():
    return {"kept_off": {}, "notes": {}, "story_notes": {}, "listings": {}, "errors": []}


def _store():
    return state.process_store(STORE_ATTR, _empty())


def declare_kept_off(owner, ctx, fn):
    """`owner` が掲示板に出さない依頼の id を返す関数を登録する。同じ持ち主の登録は差し替える（新しい登録として後ろへ）。"""
    window_put(_store()["kept_off"], owner, (ctx, fn))


def withdraw(owner):
    """登録を下げる（掲示板に出さない依頼・事情・一覧のどれも）。"""
    store = _store()
    for kind in ("kept_off", "notes", "story_notes", "listings"):
        store[kind].pop(str(owner), None)


def kept_off(app):
    """掲示板に出さない依頼の id（文字列）の集合。誰も置いていなければ空。"""
    store = _store()
    found = set()
    for owner, (_ctx, fn) in window_entries(store["kept_off"]):
        ok, got = window_call(store, owner, fn, app)
        if not ok:
            continue
        for quest_id in got or ():
            if quest_id is not None and not isinstance(quest_id, bool):
                found.add(str(quest_id))
    return found


def declare_notes(owner, ctx, fn, story=False):
    """依頼ごとの事情を返す関数を登録する。同じ持ち主の登録は差し替える（新しい登録として後ろへ）。

    `story=True` なら物語の依頼の事情。街の依頼の登録とは別に数えるので、両方に答える MOD は2回登録する。
    """
    window_put(_store()["story_notes" if story else "notes"], owner, (ctx, fn))


def declare_listing(owner, ctx, fn):
    """`owner` が自分の入口で出している依頼の一覧を返す関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["listings"], owner, (ctx, fn))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def notes(app, quest_id, story=False):
    """その依頼（`story=True` なら物語の依頼）の事情をまとめた辞書。誰も置いていなければ、倍率 1.0 と空の `rows`（ほかは None）。"""
    store = _store()
    out = {"mult": 1.0, "stamina": None, "kind": None, "summary": None, "days": None, "rows": []}
    for owner, (_ctx, fn) in window_entries(store["story_notes" if story else "notes"]):
        ok, got = window_call(store, owner, fn, app, str(quest_id))
        if not ok or not isinstance(got, dict):
            continue
        if _number(got.get("mult")) and got["mult"] > 0:
            out["mult"] *= got["mult"]
        if _number(got.get("stamina")) and got["stamina"] >= 0:
            out["stamina"] = got["stamina"]
        if _number(got.get("days")):
            out["days"] = got["days"] if out["days"] is None else min(out["days"], got["days"])
        if isinstance(got.get("kind"), str) and got["kind"].strip():
            out["kind"] = got["kind"]
        if isinstance(got.get("summary"), str):
            out["summary"] = got["summary"].strip()
        for row in got.get("rows") or ():
            if isinstance(row, (list, tuple)) and len(row) == 3:
                out["rows"].append(tuple(row))
    return out


def listing(app):
    """いま出ている、MOD の入口の依頼の一覧（`owner` を足した辞書）。出していなければ None。"""
    store = _store()
    for owner, (_ctx, fn) in window_entries(store["listings"], newest_first=True):
        ok, got = window_call(store, owner, fn, app)
        if ok and isinstance(got, dict):
            return dict(got, owner=owner)
    return None


def owners():
    """いま数えている登録の持ち主。ログ用。"""
    return [owner for owner, _entry in window_entries(_store()["kept_off"])]


def reset():
    """全部忘れる（検査用）。"""
    setattr(sys, STORE_ATTR, _empty())
