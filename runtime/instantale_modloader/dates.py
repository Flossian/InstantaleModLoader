# -*- coding: utf-8 -*-
"""経過日数を、画面に出す日付の文にする窓口。TECH.md §3.3.53。

ゲームが持つのは経過日数だけで、暦（年の始まり・月の日数・書き方）は暦の MOD（`345_date_display`）の設定にある。
記録の日付などを出す MOD は、ここで聞く。MOD どうしは import しない（TECH.md §3.2.3）。

    暦の側（apply() の中）   dates.provide(owner, ctx, fn)     fn(app, 経過日数) -> 日付の文 / None
    出す側                   dates.text(app, 経過日数)         日付の文 / None（暦の MOD が無い）

- 文は「Date:」のような見出しを含まない。呼んだ側が None のときの出し方（日数のままなど）を決める
- 新しい登録から聞き、最初の空でない答えを返す。同じ持ち主の登録は差し替える
- 登録した ctx が用済みになった登録には聞かない。投げた例外は握って `errors` に残す

置き場は `sys` の属性（`_instantale_dates`）。注入し直しをまたいで残る。
"""
from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_dates"


def _store():
    return state.process_store(STORE_ATTR, {"table": {}, "errors": []})


def provide(owner, ctx, fn):
    """経過日数を日付の文にする関数を登録する。同じ持ち主の登録は差し替える。"""
    if not callable(fn):
        raise TypeError("dates.provide() needs a callable, got {!r}".format(type(fn)))
    window_put(_store()["table"], owner, (ctx, fn))


def withdraw(owner):
    """登録を下げる。"""
    _store()["table"].pop(str(owner), None)


def text(app, day):
    """経過日数 `day` の日付の文。暦の MOD が無い・数でないなら None。"""
    if isinstance(day, bool) or not isinstance(day, int):
        return None
    store = _store()
    for owner, (_ctx, fn) in window_entries(store["table"], newest_first=True):
        ok, got = window_call(store, owner, fn, app, day)
        if ok and isinstance(got, str) and got:
            return got
    return None


def reset():
    """全部忘れる（検査用）。"""
    _store().update(table={}, errors=[])
