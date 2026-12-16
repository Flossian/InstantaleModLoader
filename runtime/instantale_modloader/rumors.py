# -*- coding: utf-8 -*-
"""証拠の無い行いが噂になったことを、MOD どうしで分け合う窓口。TECH.md §3.3.45。

手配されずに済んだ悪事を起こす MOD（`336_` の裏の仕事の証拠隠滅）と、
噂で主人公の見られ方を変える MOD（`339_` の勢力・`317_` の評判）がある。
MOD どうしは import しない（TECH.md §3.2.3）ので、ここで仲介する。
流す側は誰が聞くかを知らず、聞く側は誰が流したかで分岐しない。

    聞く側（apply() の中）   rumors.listen(owner, ctx, heard, preview=None)
                             heard(app, rumor) -> 受け取ったら真
                             preview(app, rumor) -> 受け取るなら、起きることの行 `[(見出し, 中身, 調子)]`（空でもよい）/ None
    流す側                   rumors.spread(app, area_id, weight, what, by)    # 受け取った持ち主の並び（誰も居なければ空）
                             rumors.preview(app, area_id, weight, what, by)   # 行の並び / None（誰も受け取らない）

噂（`heard` と `preview` に渡る辞書）:

    area     噂の立つ土地の id（文字列）
    weight   行いの重さ（1 以上の整数）。手配されていれば下がったはずの手配度と同じ目盛り
    what     行いの名前（名詞。「密輸」など）。プロンプトの言語で渡す（控えと LLM のプロンプトに入る）
    by       流した持ち主（ログ用）

どれだけ効かせるかは聞く側が決める。
`preview` は何も変えずに答える（受ける前の画面に出すために何度も聞かれる）。行の文は画面の言語で、調子は `board` の `rows` と同じ。
登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。
登録した ctx が用済み（`ctx.superseded()`）になった登録は数えない。
登録の関数が送出した例外は握り、その MOD は受け取らなかったものとみなす（`errors` に残す）。

置き場は `sys` の属性（`_instantale_rumors`）。注入し直しをまたいで残る。
"""
from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_rumors"


def _store():
    return state.process_store(STORE_ATTR, {"listeners": {}, "errors": []})


def _rumor(area_id, weight, what, by):
    """噂の辞書。土地が分からない・重さが 1 以上の整数でないときは None（噂にならない）。"""
    if area_id in (None, "") or isinstance(weight, bool) or not isinstance(weight, int) or weight <= 0:
        return None
    return {"area": str(area_id), "weight": weight, "what": str(what or ""), "by": str(by or "")}


def listen(owner, ctx, heard, preview=None):
    """噂を聞く関数を登録する。同じ持ち主の登録は差し替える。"""
    window_put(_store()["listeners"], owner, (ctx, heard, preview))


def withdraw(owner):
    """登録を下げる。"""
    _store()["listeners"].pop(str(owner), None)


def spread(app, area_id, weight, what, by):
    """噂を流す。受け取った持ち主の並びを返す（誰も受け取らなければ空）。"""
    rumor = _rumor(area_id, weight, what, by)
    if rumor is None:
        return []
    store, out = _store(), []
    for owner, (_ctx, heard, _preview) in window_entries(store["listeners"]):
        ok, got = window_call(store, owner, heard, app, dict(rumor))
        if ok and got:
            out.append(owner)
    return out


def preview(app, area_id, weight, what, by):
    """その噂が流れたら起きることの行 `[(見出し, 中身, 調子)]`。誰も受け取らないなら None。"""
    rumor = _rumor(area_id, weight, what, by)
    if rumor is None:
        return None
    store, out = _store(), None
    for owner, (_ctx, _heard, ask) in window_entries(store["listeners"]):
        if not callable(ask):
            continue
        ok, got = window_call(store, owner, ask, app, dict(rumor))
        if not ok or got is None:
            continue
        out = [] if out is None else out
        out.extend(tuple(row) for row in got if isinstance(row, (tuple, list)) and len(row) == 3)
    return out


def owners():
    """いま数えている登録の持ち主。ログ用。"""
    return [owner for owner, _entry in window_entries(_store()["listeners"])]


def reset():
    """登録を全部消す（検査用）。"""
    store = _store()
    store["listeners"].clear()
    del store["errors"][:]
