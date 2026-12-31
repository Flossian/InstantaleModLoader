# -*- coding: utf-8 -*-
"""仲間を扱う画面を、別の MOD から開く窓口。TECH.md §3.3.52。

仲間の画面は MOD ごとに分かれている（カードのメニュー `415_`、ステータス `416_`、アイテムの受け渡し `402_`）。
ある画面から別の画面へ進めるように、ここで仲介する。MOD どうしは import しない（TECH.md §3.2.3）。

    開かれる側（apply() の中）   companions.provide(topic, owner, ctx, open_fn, ready=None)
    開く側                       companions.available(topic, app, npc_id)   いま開けるか（ボタンを出すか）
                                 companions.show(topic, app, npc_id)        開く。開けたら True

| 話題 | 開く画面 |
|---|---|
| `STATUS` | その仲間のステータス |
| `TRANSFER` | 主人公とその仲間の持ち物を並べた、アイテムの受け渡し |

- `open_fn(app, npc_id)` はメインスレッドで呼ばれ、開けたら真を返す
- `ready(app, npc_id)` はいま開けるかを返す。省くといつでも開けるものとみなす
- 開く側は、自分の画面を閉じてから `show` を呼ぶ
- 同じ話題に2つ登録があれば、新しいものから聞く。同じ持ち主の登録は差し替える
- 登録した ctx が用済みになった登録は使わない。投げた例外は握って `errors` に残し、開けなかったものとみなす

置き場は `sys` の属性（`_instantale_companions`）。注入し直しをまたいで残る。
"""
from . import state, window_call, window_entries, window_put

STORE_ATTR = "_instantale_companions"

STATUS = "status"
TRANSFER = "transfer"
TOPICS = (STATUS, TRANSFER)


def _store():
    return state.process_store(STORE_ATTR, {"topics": {}, "errors": []})


def _table(topic):
    if topic not in TOPICS:
        raise ValueError("companions: topic must be among {}, got {!r}".format(TOPICS, topic))
    return _store()["topics"].setdefault(topic, {})


def provide(topic, owner, ctx, open_fn, ready=None):
    """`owner` の画面を開く関数を登録する。同じ持ち主の登録は差し替える。"""
    if not callable(open_fn) or not (ready is None or callable(ready)):
        raise TypeError("companions.provide() needs callables")
    window_put(_table(topic), owner, (ctx, open_fn, ready))


def withdraw(topic, owner):
    """登録を下げる。"""
    _table(topic).pop(str(owner), None)


def _ready(topic, app, npc_id):
    """いま開ける登録の `(持ち主, 開く関数)`。新しいものから。"""
    store = _store()
    for owner, (_ctx, open_fn, ready) in window_entries(_table(topic), newest_first=True):
        if ready is None or all(window_call(store, "{}/{}".format(topic, owner), ready, app, npc_id)):
            yield owner, open_fn


def available(topic, app, npc_id):
    """その仲間の画面をいま開けるか。"""
    return next(_ready(topic, app, npc_id), None) is not None


def show(topic, app, npc_id):
    """その仲間の画面を開く。開けたら True。"""
    return any(all(window_call(_store(), "{}/{}".format(topic, owner), open_fn, app, npc_id))
               for owner, open_fn in _ready(topic, app, npc_id))


def reset():
    """全部忘れる（検査用）。"""
    _store().update(topics={}, errors=[])
