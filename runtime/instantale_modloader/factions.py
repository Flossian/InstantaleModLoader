# -*- coding: utf-8 -*-
"""世界の勢力と、それぞれの主人公への態度を、ほかの MOD へ渡す窓口。

どの街がどの勢力に属し、主人公がどう見られているかは、勢力を持つ MOD（`339_town_factions`）だけが知っている。
地図のように街を並べて見せる MOD が読めるように、ここで仲介する。
MOD どうしは import しない（TECH.md §3.2.3）。

    持つ側（apply() の中）   factions.provide(owner, ctx, fn)     fn(app) -> 勢力の辞書 / None（その世界に勢力が無い）
    読む側                   found = factions.current(app)         # 誰も答えなければ None

勢力の辞書:

    factions    勢力の並び `[{"id", "name", "stage", "label", "color"}, …]`
    towns       `{土地の id: 勢力の id}`。どこにも属さない街は入れない
    by          答えた持ち主（窓口が入れる）

`stage` は主人公への態度の段階（-2 敵対 〜 0 中立 〜 +2 盟友）、`label` はその段階の名前（画面の言語）、
`color` はその段階の色（0〜1 の4つ組）。どれも分からなければ None か空。

読むたびに `fn` を呼ぶので、答えはいつも今の状態。`fn` は問い合わせや保存をせず、すぐに返す。
登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。登録した ctx が用済みになった登録は聞かない。
`fn` が投げた例外は握り、その MOD は答えなかったものとみなす（`errors` に残す）。
複数の MOD が答えたら、新しい登録の答えを使う。

置き場は `sys` の属性（`_instantale_factions`）。注入し直しをまたいで残る。
"""
from . import frames, state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_factions"

STAGES = (-2, -1, 0, 1, 2)


def _store():
    return state.process_store(STORE_ATTR, {"providers": {}, "errors": []})


def provide(owner, ctx, fn):
    """`owner` の、勢力を答える関数を登録する。同じ持ち主の登録は差し替える。"""
    if not callable(fn):
        raise TypeError("factions.provide() needs a callable, got {!r}".format(type(fn)))
    window_put(_store()["providers"], owner, (ctx, fn))


def withdraw(owner):
    """登録を下げる。"""
    _store()["providers"].pop(str(owner), None)


def _faction(row):
    """勢力1つを、決めた形に揃える。id か名前が無ければ None。"""
    if not isinstance(row, dict) or row.get("id") is None:
        return None
    name, stage, label, color = (row.get(key) for key in ("name", "stage", "label", "color"))
    if not isinstance(name, str) or not name:
        return None
    known = isinstance(color, (list, tuple)) and len(color) == 4 and all(frames.is_number(v) for v in color)
    return {"id": str(row["id"]), "name": name,
            "stage": stage if not isinstance(stage, bool) and stage in STAGES else None,
            "label": label if isinstance(label, str) else "", "color": tuple(color) if known else None}


def current(app):
    """今の世界の勢力。誰も答えなければ None。

    形を揃えて返す（名前の無い勢力と、一覧に無い勢力を指す街は除く）。
    """
    store = _store()
    for owner, (_ctx, fn) in window_entries(store["providers"], newest_first=True):
        ok, got = window_call(store, owner, fn, app)
        if not ok or not isinstance(got, dict):
            continue
        rows, towns = got.get("factions"), got.get("towns")
        found = [row for row in map(_faction, rows if isinstance(rows, (list, tuple)) else ()) if row]
        ids = {row["id"] for row in found}
        return {"factions": found, "by": owner,
                "towns": {str(k): str(v) for k, v in (towns.items() if isinstance(towns, dict) else ()) if str(v) in ids}}
    return None


def reset():
    """登録を全部消す（検査用）。"""
    store = _store()
    store["providers"].clear()
    del store["errors"][:]
