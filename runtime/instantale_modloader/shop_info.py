# -*- coding: utf-8 -*-
"""店の事情を、売買の画面を作る MOD へ渡す窓口。

店主の応じ方（`341_`）・入荷までの日数（`312_`）・品を盗めるか・この店に売れない品（`336_`）は、
それぞれの MOD だけが知っていて、ゲームの売買画面には出す場所が無い。
売買の画面を作る MOD がまとめて見せられるように、ここで仲介する。
MOD どうしは import しない（TECH.md §3.2.3）。

    知らせる側（apply() の中）   shop_info.provide(topic, owner, ctx, fn)
    読む側（画面を組むとき）     shop_info.ask(topic, app, …)        最初に答えた登録の答え / None
                                 shop_info.ask_all(topic, app, …)    全部の答えを繋いだ並び

| 話題 | `fn` の引数 | 答え（口を出さないなら None） |
|---|---|---|
| `STANCE` | `app` | `{"tone": 1 主人公に得 / 0 普段どおり / -1 損, "label": 画面の呼び名, "line": 店主の反応の1文（無ければ空）}` |
| `RESTOCK` | `app` | 次の入荷までの日数（整数。過ぎていれば 0） |
| `ACTIONS` | `app, widget` | 店の品にできる、買う以外のこと `[{"key", "label", "confirm": 確かめの文, "run": 呼ぶ関数}, …]` |
| `REFUSAL` | `app, item` | 主人公の品をこの店に売れない理由の文 |

- `widget` はゲームの売買画面の品の部品（`InventoryItem`）。`run()` はメインスレッドで呼ぶ
- `run()` が True を返したら「知らせた側がゲームの売買画面を閉じる」という約束（盗みが見つかって衛兵が来る、など）。
  読む側は自分の画面だけを閉じ、ゲームの売買画面には触らない。それ以外なら画面は開いたままで、読む側が並びを描き直す
- `run()` が文を返したら、それが結果の知らせ（盗めた、手を引いた、など）。ゲームの本文は売買の画面の裏に隠れるので、
  読む側が自分の画面に出す
- 文は画面の言語で返す（訳すのは知らせる側）
- `ask` は登録の新しいものから聞く。`ask_all` は古いものから繋ぐ
- 登録は話題と持ち主ごとに1つ（同じ持ち主の登録は差し替える）。登録した ctx が用済みになった登録は聞かない
- `fn` が投げた例外は握り、その MOD は口を出さなかったものとみなす（`errors` に残す）

置き場は `sys` の属性（`_instantale_shop_info`）。注入し直しをまたいで残る。
"""
from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_shop_info"

STANCE = "stance"
RESTOCK = "restock"
ACTIONS = "actions"
REFUSAL = "refusal"
TOPICS = (STANCE, RESTOCK, ACTIONS, REFUSAL)


def _store():
    return state.process_store(STORE_ATTR, {"topics": {}, "errors": []})


def _table(topic):
    if topic not in TOPICS:
        raise ValueError("shop_info: topic must be among {}, got {!r}".format(TOPICS, topic))
    return _store()["topics"].setdefault(topic, {})


def provide(topic, owner, ctx, fn):
    """`owner` が `topic` に答える関数を登録する。同じ持ち主の登録は差し替える。"""
    if not callable(fn):
        raise TypeError("shop_info.provide() needs a callable, got {!r}".format(type(fn)))
    window_put(_table(topic), owner, (ctx, fn))


def withdraw(topic, owner):
    """登録を下げる。"""
    _table(topic).pop(str(owner), None)


def ask(topic, app, *args):
    """登録の新しいものから聞き、最初の None でない答えを返す。誰も答えなければ None。"""
    store = _store()
    for owner, (_ctx, fn) in window_entries(_table(topic), newest_first=True):
        ok, got = window_call(store, "{}/{}".format(topic, owner), fn, app, *args)
        if ok and got is not None:
            return got
    return None


def ask_all(topic, app, *args):
    """全部の登録に古いものから聞き、答えの並びを1つに繋いで返す。"""
    store = _store()
    out = []
    for owner, (_ctx, fn) in window_entries(_table(topic)):
        ok, got = window_call(store, "{}/{}".format(topic, owner), fn, app, *args)
        if ok and got is not None:
            out.extend(got if isinstance(got, (list, tuple)) else [got])
    return out


def reset():
    """全部忘れる（検査用）。"""
    store = _store()
    store["topics"] = {}
    store["errors"] = []
