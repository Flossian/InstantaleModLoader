# -*- coding: utf-8 -*-
"""前のセーブに戻したとき、控えに残った後の日付の記録を外す（ローダの内部用）。docs/tech/people.md。

`crimes` / `absences` / `bonds` / `showdown` は出来事のたびに控えを書くが、控えの寿命はセーブと同じ。
読んだセーブより後の日付の記録が残っていると、まだ起きていない罪や決別が効き、日付が追いつくと再び現れる。

    _rewind.watch(ctx, _stores, trim, write)     # 各窓口の install の中
    trim(bucket, day)                            # `day` より後の記録を外し、変えたかを返す

- 外すのは世界を組み立てる前（`loads.WORLD`）。その時点の `app` は前の周回を指しているので、鍵と日付はセーブの辞書から読む
- ファイルへ書くのは、次にゲームの保存が通ったとき。読み込んだだけで元のセーブに戻れば、外した記録も元に戻る。
  各窓口の書き込みも `save` を通し、それまではメモリに留める
- 同じ日の中で戻した分は見分けない

値を書き換える記録（受け止め方・決別など）は、書き換える前に `remember` で写しを残し、`rewind` で戻す。
"""
import copy

from . import loads, saving, state, ui

_PENDING_ATTR = "_instantale_rewind_pending"
PAST = "past"
#: 1件につき残す写しの数（1日に1つ）。
PAST_MAX = 10


def is_day(value):
    return isinstance(value, int) and not isinstance(value, bool)


def later(value, day):
    """`value` が `day` より後の日付か。日付でなければ偽。"""
    return is_day(value) and value > day


def remember(row, day):
    """`row` を書き換える前に、今の中身の写しを残す（その日の最初の1回だけ）。"""
    if not is_day(day):
        return
    past = row.get(PAST) if isinstance(row.get(PAST), list) else []
    if any(not later(day, one["day"]) for one in past):
        return
    was = copy.deepcopy({name: value for name, value in row.items() if name != PAST})
    row[PAST] = (past + [{"day": day, "row": was}])[-PAST_MAX:]


def rewind(row, day):
    """`row` を `day` の終わりの中身に戻す。戻したら真。"""
    past = row.get(PAST) if isinstance(row.get(PAST), list) else []
    undone = [one for one in past if later(one["day"], day)]
    if not undone:
        return False
    row.clear()
    row.update(undone[0]["row"])
    if len(undone) < len(past):
        row[PAST] = past[:len(past) - len(undone)]
    return True


def _pending(stores):
    """外した中身をまだファイルへ書いていない周回の鍵。"""
    return state.process_store(_PENDING_ATTR, {}).setdefault(stores.dirname, set())


def save(stores, key):
    """控えをファイルへ書く。外した記録がまだファイルに残っている間は書かない（次のゲームの保存で一緒に書く）。"""
    store = stores.store()
    with store.lock:
        if key not in _pending(stores):
            store.save(key)


def _apply(stores, trim, key, day, write):
    store, pending = stores.store(), _pending(stores)
    if store is None or not key or key == state.UNKNOWN_WORLD or not is_day(day):
        return
    with store.lock:
        if key in pending:
            store.forget(key)           # 書かないまま別のセーブを読んだ。外す前の中身から見直す
            pending.discard(key)
        if not trim(store.load(key), day):
            return
        pending.add(key)
    if write is not None:
        write("{}: dropped the records after day {}".format(stores.dirname, day))


def watch(ctx, stores, trim, write=None):
    """`stores`（`state.SysWorldStore`）の控えから、読んだセーブより後の記録を外す処理を登録する。"""
    owner = "loader:rewind:" + stores.dirname

    def before(call):
        if call.save_data:
            _apply(stores, trim, state.playthrough_key_of_dict(call.save_data, None), ui.save_day(call.save_data), write)

    def catch_up(call):
        if call.label == "inject":      # 登録より先に済んでいた読み込み
            _apply(stores, trim, stores.current_key(call.app), ui.game_day(call.app), write)

    def saved(call):
        store, pending = stores.store(), _pending(stores)
        key = stores.current_key(call.app)
        if store is None or key not in pending:
            return
        with store.lock:
            pending.discard(key)
            if store.cached(key) is not None:
                store.save(key)

    loads.on(owner, ctx, (loads.WORLD,), before=before, write=write)
    loads.on(owner, ctx, (loads.LOAD,), after=catch_up, catch_up=True, write=write)
    saving.on(owner, ctx, after=saved, write=write)
