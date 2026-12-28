# -*- coding: utf-8 -*-
"""フル GC（第2世代の GC）でゲームが止まる時間を縮める。TECH.md §5.19。

ゲームのプロセスには GC の対象が約 90 万〜150 万個あり、フル GC は1回 0.2〜0.9 秒、全スレッドを止める。
調べる対象のほとんどは、ゲームを閉じるまで使い続ける物（ライブラリの関数・組んだ画面・世界の辞書）で、
回収できる物はほとんど無い（VERIFICATION.md §3.156・§3.180）。
世界を読み込んだ後に1回フル GC を掛け、残った物を `gc.freeze()` で以後の GC の対象から外す（ここでは「固定」）。

| 場面 | すること |
|---|---|
| 読み込み・新規開始・タイトルへ戻る の始め | 固定を外す（前の世界を、ふつうの GC が回収できるように） |
| 読み込み・新規開始の後（`loads.on_settled`） | フル GC → 固定（`settle`） |
| 世界を開いているのに固定が無い（途中で注入した・上で固定できなかった） | `settle` |
| 固定の外の物が `MANY` 個以上になった・固定から `STALE` 秒が過ぎた・世界を開いたまま当て直した | 次に選択肢が押せない間（LLM の返答待ち）に `settle` |
| ローダを外した・設定で切った | 固定を外す |

`gc.callbacks` は使わない。関数を1つでも入れると、全部の GC（世代 0・1 も）の始まりと終わりで Python の関数が呼ばれ、
そこで GIL が別のスレッドへ渡る。GC の最中の `gc.collect()` は何もせずに 0 を返すので、`settle` が空振りする。

固定した物は `gc.get_objects()` に出ない。プロセスの中の物を探すときは `gctuning.objects()` を使う。

切り替えは GUI の「実行」メニューから。値は `settings/loader.json` の `gc_tuning`（次の注入から）。
"""
import gc
import threading
import time

from . import config, log, log_exc
from .state import process_store

FLAG = "gc_tuning"
OWNER = "loader:gc_tuning"

#: 固定の外の物がこれより多くなったら、固定をやり直す。フル GC 1回が約 80 ミリ秒になる数（VERIFICATION.md §3.156）。
MANY = 300000
#: 多くなったことによるやり直しの間隔の下限と、数える間隔（秒）。
REDO_GAP = 300.0
COUNT_GAP = 60.0
#: 固定からこの秒数が過ぎたら、数によらず固定をやり直す。固定の中でごみになった循環参照は、やり直すまで回収されない。
STALE = 1800.0
#: 見回りの間隔（秒）と、何回続けて同じ様子なら動くか。
POLL = 1.0
STEADY = 2
#: クリックやキー入力からこの秒数は、返答待ちでもやり直さない（本文を送っている・欄を広げている間に止めない）。
INPUT_QUIET = 1.0
#: 読み込みの後の固定が空振りしたときに、やり直す間隔（秒）と回数の上限。その後は見回りが拾う。
RETRY = 0.1
RETRIES = 20
#: 読み込みの始めからこの秒数が過ぎても `on_settled` が来なければ、待たずに固定する（人物が揃わない世界では来ない）。
SETTLED_WAIT = 60.0

#: やり直しの理由（ログに出す）。
GROWN = "grown"
AGED = "aged"
LATE = "late on_settled"
READ = "objects() called"
REAPPLIED = "re-applied"

_STATE_ATTR = "_instantale_gc_tuning"


def _state():
    """1プロセスに1つの状態。固定はプロセスに残るので、注入し直しをまたいで `sys` に置く。"""
    # `lock` は、固定のつなぎ替えと `frozen` の書き換えを1つにまとめる。フル GC の間は持たない（後始末の関数が
    # 別のスレッドを待つと止まる）。後始末の関数から `objects()` が呼ばれうるので、再入できる鍵にする
    return process_store(_STATE_ATTR, {
        "lock": threading.RLock(), "frozen": False, "settling": False, "thaws": 0, "reads": 0, "depth": 0,
        "redo": None, "token": None, "settled_at": 0.0, "counted_at": 0.0, "thawed_at": 0.0, "runs": 0,
        "input_at": 0.0})


_state()    # 読み込むとき（1つのスレッドだけ）に作る。同時に作ると、スレッドごとに別の鍵を持つ


def enabled(runtime_dir) -> bool:
    """`loader.json` の `FLAG` が真偽値ならその値、無いか真偽値でなければ True。"""
    return config._flag(runtime_dir, FLAG, True, "gc tuning")


def objects(match=None) -> list:
    """GC の対象の全部（固定した物も含む）。`gc.get_objects()` の代わりに使う。

    `match` を渡すと、`match(物)` が真の物だけを返す（投げた物は飛ばす）。メインスレッドの外から呼ぶときは必ず渡す。
    全部の並びを持っている間は何も回収できないので、その間に `settle` が走ると、ごみごと固定する。
    `match` は鍵の中で全部の物に対して呼ぶ。型を見る程度の軽い判定だけにする（ほかのスレッドを待つと止まる）。

    固定を外して数え、掛け直す。どちらも世代の並びをつなぎ替えるだけで、フル GC は走らない。
    その時点で在る一時的な物も固定に入るので、やり直しの印を立てる（次の返答待ちに `settle` が回収する）。
    続けて何度も呼ばない。
    """
    state = _state()
    with state["lock"]:
        state["reads"] += 1                    # フル GC の途中なら、その `settle` は固定しない
        state["depth"] += 1
        gc.unfreeze()                          # 固定が無ければ何も起きない
        try:
            found = gc.get_objects()
        finally:
            state["depth"] -= 1
            # 数える途中に自動の GC が走ると、後始末の関数からここや `thaw` が呼ばれうる。内側が掛け直すと
            # 外側が数え漏らすので、一番外側だけが、固定がまだ要るときに掛け直す
            if state["frozen"] and not state["depth"]:
                gc.freeze()
                if state["redo"] is None:
                    state["redo"] = READ
        if match is not None:
            found = _matching(found, match)    # 全部の並びは、鍵を放す前に手放す
        return found


def _matching(found, match):
    kept = []
    for obj in found:
        try:
            if match(obj):
                kept.append(obj)
        except Exception:
            continue                           # 消えかけの弱参照の代理など
    return kept


def thaw() -> bool:
    """固定を外す。外したら True。以後のフル GC は全部を調べる（素のゲームと同じ）。

    `settle` の途中なら、その `settle` は固定せずに終わる。
    """
    state = _state()
    with state["lock"]:
        was = state["frozen"]
        state["thaws"] += 1
        state["frozen"], state["redo"] = False, None
        gc.unfreeze()                          # 旗によらず外す（固定が無ければ何も起きない）
        return was


def _loading():
    """読み込み・新規開始・タイトルへ戻る処理の始め。固定を外し、`on_settled` を待ち始めた時刻を控える。"""
    state = _state()
    with state["lock"]:
        thaw()
        state["thawed_at"] = time.monotonic()


def _full_runs() -> int:
    """プロセスが始まってから走ったフル GC の回数。"""
    return gc.get_stats()[2]["collections"]


class _Ring(object):
    """自分を指す輪。手放しても、GC が走るまで消えない。"""

    def __init__(self):
        self.me = self


def settle(why) -> bool:
    """固定を外してフル GC を掛け、残った物を固定する。固定したら True。その間ゲームは止まる（0.2〜0.5 秒）。

    次のどれかなら空振りで、False を返す。そのまま新しい固定として扱うと、前の世界やごみが固定に入る。

    - 途中で `thaw` か `objects` が呼ばれた
    - 別のスレッドの GC の最中で、フル GC が走らなかった（`gc.collect()` が 0 を返す）。走ったなら、
      直前に手放した輪（`_Ring`）を必ず回収するので、1 以上を返す。フル GC の回数では見分けられない
      （固定を外す前に始まっていた別のスレッドの GC が、ちょうど終わったときも増える）

    空振りしたとき、呼ぶ前に固定が在って途中で `thaw` が呼ばれていなければ、固定を掛け直して、やり直しの印を残す
    （固定が無いままだと、返答が届いた後の操作中に見回りが固定することになる）。
    """
    state = _state()
    started = time.perf_counter()
    with state["lock"]:
        if state["settling"]:
            return False
        was = state["frozen"]
        state["settling"], state["frozen"] = True, False
        thaws, reads, since = state["thaws"], state["reads"], state["runs"]
        gc.unfreeze()
    try:
        before = _full_runs()
        _Ring()
        collected = gc.collect()
        after, now = _full_runs(), time.monotonic()
        with state["lock"]:
            kept = state["thaws"] == thaws
            done = collected > 0 and kept and state["reads"] == reads
            if done:
                # ここから固定まで、GC の対象になる物を作らない（作ると GC が走り、後始末から `thaw` が割り込みうる）
                state["frozen"] = True
                state["redo"] = None
                state["runs"] = after
                state["settled_at"] = now
                state["counted_at"] = now
                gc.freeze()
            elif was and kept:
                # 空振り。元の固定に戻す（ごみが混じっても、印が次の返答待ちにやり直させる）
                state["frozen"] = True
                if state["redo"] is None:
                    state["redo"] = why
                gc.freeze()
    finally:
        state["settling"] = False
    if done:
        kept = gc.get_freeze_count()
        log("gc tuning: settled in {:.0f} ms ({}; collected {}, {} object(s) set aside; {} full GC since the last one)".format(
            (time.perf_counter() - started) * 1000.0, why, collected, kept, before - since))
    return done


# --------------------------------------------------------------------------
# 時機
# --------------------------------------------------------------------------
def _in_world(app) -> bool:
    """世界を開いて遊ぶ画面に居るか。タイトルへ戻った後も主人公と世界は `app` に残りうるので、画面まで見る。"""
    from . import loads, ui
    if not loads._world_loaded(app):
        return False
    hud = ui.find_hud(app)
    return hud is not None and getattr(hud, "parent", None) is not None


def _is_waiting(app) -> bool:
    """やり直しで止めてよい、LLM の返答待ちの間か。

    遊ぶ画面が出ていて、選択肢が押せず、文も流れておらず、ウィンドウも見えておらず、`INPUT_QUIET` 秒の間に操作が無い。
    遊ぶ画面かどうかも見るのは、ゲームオーバーとその後のタイトルでも選択肢が押せないままになるから。
    ウィンドウは `is_popup_window_opened` でなく、実際に見えているかで判定する。フラグは MOD の画面では立たず、
    立ったまま残ることもある（残ると、世界を読み直すまでやり直しが1度も走らない）。
    """
    from . import ui
    if app is None or not _in_world(app) or time.monotonic() - _state()["input_at"] < INPUT_QUIET:
        return False
    busy = ui.busy_signals(app)
    return "is_button_enabled=False" in busy and "is_adding_text" not in busy and not ui.shown_windows(app)


def _count(state):
    """固定の外の物が増えすぎたか、固定が古くなっていれば、やり直しの印を立てる。"""
    now = time.monotonic()
    if state["redo"] is not None or now - state["settled_at"] < REDO_GAP:
        return
    if now - state["settled_at"] >= STALE:
        with state["lock"]:                    # `thaw` が印を消した後に立てない
            if state["frozen"]:
                state["redo"] = AGED
        return
    if now - state["counted_at"] < COUNT_GAP:
        return
    state["counted_at"] = now
    with state["lock"]:                        # `objects()` が固定を外している間に数えない
        if state["frozen"] and len(gc.get_objects(generation=2)) >= MANY:
            state["redo"] = GROWN


def _wants(state, app):
    """いま `settle` してよいなら、その理由。よくなければ None。"""
    from . import loads
    if not state["frozen"]:
        if not _in_world(app):
            return None
        if OWNER not in loads.armed_owners():
            return "world open"
        # 読み込みの途中（印が立っている）は `on_settled` を待つ
        return "no on_settled" if time.monotonic() - state["thawed_at"] >= SETTLED_WAIT else None
    _count(state)
    return state["redo"] if state["redo"] is not None and _is_waiting(app) else None


def _watch_input():
    """操作した時刻を控える関数を `Window` に結び、外す関数を返す。メインスレッドから呼ぶ。

    マウスを動かしただけでは控えない（`is_touch` が偽）。値を返さないので、操作はゲームへそのまま渡る。
    """
    from kivy.core.window import Window

    def touched(*_args):
        _state()["input_at"] = time.monotonic()

    def moved(_window, _etype, event):
        if getattr(event, "is_touch", False):
            touched()

    bound = {"on_motion": moved, "on_key_down": touched, "on_textinput": touched, "on_textedit": touched}
    Window.bind(**bound)
    return lambda: Window.unbind(**bound)


def _make_poll(token, unwatch=lambda: None):
    steady = [0]

    def poll(_dt):
        state = _state()
        if state["token"] is not token:
            unwatch()                          # `remove` は別のスレッドからも呼ばれるので、ここで外す
            return False                       # 注入し直した・外した。この見回りは終わり
        try:
            from . import ui
            why = _wants(state, ui.find_app())
            steady[0] = steady[0] + 1 if why else 0
            if steady[0] >= STEADY:
                steady[0] = 0
                _settle_soon(why)
        except Exception:
            log_exc("gc tuning: the poll failed; stopped until the next injection")
            unwatch()
            return False
        return None

    return poll


def _on_main(fn, delay=0):
    """メインスレッドで呼ぶ（回収される画面の部品の後始末を、描くスレッドで済ませる）。"""
    try:
        from kivy.clock import Clock
    except Exception:
        return False                           # ゲームの外（検査）には Kivy が無い
    Clock.schedule_once(lambda _dt: fn(), delay)
    return True


def _settle_soon(why, tries=RETRIES):
    """次のフレームで `settle` する。空振りしたら少し後にやり直す。やり直しの印が無く固定済みなら、何もしない。"""
    thaws = _state()["thaws"]

    def run(left):
        state = _state()
        if state["token"] is None or state["thaws"] != thaws:
            return                             # ローダを外した・次の読み込みが始まった
        try:
            if state["frozen"]:
                if state["redo"] is None:
                    return                     # 待つ間に、ほかの予定が固定した
                from . import ui
                if not _is_waiting(ui.find_app()):
                    return                     # 待つ間に返答が届いた。次の返答待ちに、見回りが拾う
            if not settle(why) and left > 1:
                _on_main(lambda: run(left - 1), RETRY)
        except Exception:
            log_exc("gc tuning: cannot settle ({})".format(why))
    _on_main(lambda: run(tries))


# --------------------------------------------------------------------------
# 取り付け
# --------------------------------------------------------------------------
def install(ctx) -> bool:
    """1つの世代に1回。boot が MOD の適用の後に呼ぶ。固定はここではしない（前の世代の層がまだ残っている）。"""
    from . import loads
    if not enabled(ctx.runtime_dir):
        remove()
        log("gc tuning: {} is off; the full GC goes through every object".format(FLAG), level="WARN")
        return False
    state = _state()
    token = state["token"] = object()
    loads.on(OWNER, ctx, (loads.LOAD, loads.NEW_GAME, loads.TITLE), before=lambda call: _loading())

    def loaded(call):
        with state["lock"]:
            late = state["frozen"]             # 待ちきれずに見回りが固定した後（`SETTLED_WAIT`）。次の返答待ちに回す
            if late:
                state["redo"] = LATE
        if not late:
            _settle_soon(call.kind)

    loads.on_settled(OWNER, ctx, loaded, kinds=loads.LOADED_KINDS)

    def start():
        # boot の終わりにメインスレッドで走る。前の世代のフックとモジュールは、固定の中でごみになっている
        from . import ui
        inside = _in_world(ui.find_app())
        with state["lock"]:
            if state["frozen"] and inside:
                state["redo"] = REAPPLIED
            elif state["frozen"]:
                thaw()                         # 当て直しの間（前の世代の登録が無い間）にタイトルへ戻った
        try:
            from kivy.clock import Clock
        except Exception:
            return                             # ゲームの外（検査）には Kivy が無い
        try:
            unwatch = _watch_input()
        except Exception:
            log_exc("gc tuning: cannot watch the input")
            Clock.schedule_interval(_make_poll(token), POLL)
            return
        Clock.schedule_interval(_make_poll(token, unwatch), POLL)

    ctx.on_ready(start, key="{}:poll:{}".format(OWNER, ctx.generation))
    return True


def remove():
    """固定と登録を全部外す（ローダを外すとき・設定で切ったとき）。"""
    from . import loads
    _state()["token"] = None
    loads.off_settled(OWNER)
    loads.off(OWNER, (loads.LOAD, loads.NEW_GAME, loads.TITLE))
    thaw()
