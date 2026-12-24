# -*- coding: utf-8 -*-
"""ローダの `gctuning`（フル GC で止まる時間を縮める）をゲーム抜きで通す。

    python tools/tests/test_gctuning.py

GC の動きは Python の版で違うので、ゲームと同じ 3.10 でも通す（CI の 3.10 のジョブ）。

確認するもの:

  固定       … `settle` の後は GC の対象から外れ、`objects()` からは見える。ごみは固定の前に回収する。
                もう一度 `settle` すると、固定の後にごみになった物も回収する
  割り込み   … 数える途中・フル GC の途中に別の呼び出しが割り込んでも、数え漏らさず、外した後に固定しない。
                別のスレッドの GC の最中でフル GC が走らなかったら固定しない。複数のスレッドから同時に呼んでも同じ
  見回り     … 世界を開いているのに固定が無ければ固定する（読み込みの途中・タイトルでは待つ）。
                固定の外が増えたか、固定が古くなったら印を立て、選択肢が押せない間が続いたときだけやり直す。
                やり直しが空振りしたら元の固定に戻し、返答が届いた後は次の返答待ちまで待つ。`gc.callbacks` は使わない
  取り付け   … 読み込みの始めとタイトルで外し、読み込みの後に固定する。空振りしたらやり直す。
                当て直しは印だけ。前の世代の見回りは止まる
  切り替え   … `loader.json` の `gc_tuning` が false なら取り付けず、前の世代の固定も外す
"""
import gc
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import weakref

from modkit import BaseCtx

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import choices, config, gates, gctuning, loads, ui          # noqa: E402

failures = []
logged = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


gctuning.log = lambda text, *a, **k: logged.append(text)
gctuning.log_exc = lambda text, *a, **k: failures.append("log_exc: " + text)


class Thing(object):
    pass


def ring():
    """参照の輪を1つ作って手放す（GC でしか消えないごみ）。"""
    a = Thing()
    a.me = a


def things(rows):
    return sum(1 for obj in rows if type(obj) is Thing)


class Late(object):
    """GC で消えるときに `act` を呼ぶごみ（フル GC の途中への割り込み）。"""

    def __init__(self, act):
        self.me, self.act = self, act

    def __del__(self):
        self.act()


def in_thread(act):
    """別のスレッドで `act()` を呼び、終わりを待って戻り値を返す。"""
    got = []
    one = threading.Thread(target=lambda: got.append(act()))
    one.start()
    one.join()
    return got[0]


class App(object):
    is_adding_text = False
    is_button_enabled = True
    is_popup_window_opened = False


class Ctx(BaseCtx):
    def __init__(self, runtime_dir, generation):
        self.runtime_dir = runtime_dir
        self.generation = generation
        self.ready = []

    def superseded(self):
        return False

    def on_ready(self, fn, key=None, **_kw):
        self.ready.append((key, fn))


tmp = tempfile.mkdtemp(prefix="gctuning_")
runtime = os.path.join(tmp, "runtime")        # 設定は隣の settings/ に書く。一時フォルダの外へ出さない
gc.disable()                                  # 検査の途中で自動の GC を走らせない
soon = []                                     # `_on_main` に積まれた `(関数, 遅れ)`
real_on_main = gctuning._on_main
gctuning._on_main = lambda fn, delay=0: soon.append((fn, delay)) or True
clocked = []                                  # 代わりの Clock に積まれた `(種類, 関数, 秒)`


class FakeClock(object):
    @staticmethod
    def schedule_once(fn, delay=0):
        clocked.append(("once", fn, delay))

    @staticmethod
    def schedule_interval(fn, every):
        clocked.append(("interval", fn, every))


class FakeWindow(object):
    bound = []
    broken = False

    @classmethod
    def bind(cls, **handlers):
        if cls.broken:
            raise RuntimeError("no window")
        cls.bound.extend(handlers.items())

    @classmethod
    def unbind(cls, **handlers):
        for pair in handlers.items():
            if pair in cls.bound:             # 本物も、結んでいない物を外しても投げない
                cls.bound.remove(pair)


def with_clock(act):
    """`kivy.clock` の代わりを置いた間だけ `act()` を呼ぶ。"""
    kept = {name: sys.modules.get(name) for name in ("kivy", "kivy.clock", "kivy.core", "kivy.core.window")}
    sys.modules["kivy"] = types.ModuleType("kivy")
    sys.modules["kivy.clock"] = types.ModuleType("kivy.clock")
    sys.modules["kivy.clock"].Clock = FakeClock
    for name in ("kivy.core", "kivy.core.window"):
        sys.modules[name] = types.ModuleType(name)
    sys.modules["kivy.core.window"].Window = FakeWindow
    try:
        return act()
    finally:
        for name, module in kept.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


app = App()
hud = types.SimpleNamespace(parent=object())
world = {"loaded": False}
ui.find_app = lambda *a, **k: app
ui.find_hud = lambda *a, **k: hud
loads._world_loaded = lambda _app: world["loaded"]
made = hasattr(sys, gctuning._STATE_ATTR)          # まだ何も呼んでいない
try:
    state = gctuning._state()

    def frozen():
        """旗と本当の固定が揃っていれば、固定しているか。揃っていなければ None。"""
        real = gc.get_freeze_count() > 0
        return real if real == state["frozen"] else None

    print("固定")
    gc.collect()
    keep = Thing()
    ring()
    check("固定の前は見える", things(gc.get_objects()) == 2 and things(gctuning.objects()) == 2)
    check("objects() は固定していなければ固定せず、印も立てない", frozen() is False and state["redo"] is None)
    check("固定できたら True", gctuning.settle("test") is True and frozen() is True)
    check("ごみは固定の前に回収する", things(gctuning.objects()) == 1)
    check("固定した物は gc.get_objects() に出ない", things(gc.get_objects()) == 0)
    check("objects() の後も固定したまま", things(gc.get_objects()) == 0 and frozen() is True)
    check("固定中に数えたら、やり直しの印を立てる（一時的な物が固定に入る）", state["redo"] == gctuning.READ)
    state["redo"] = "first"
    gctuning.objects()
    check("先に立っていた印は、数えても書き換えない", state["redo"] == "first")
    state["redo"] = None
    keep.me = keep
    del keep
    gc.collect()
    check("固定した物はごみになっても残る", things(gctuning.objects()) == 1)
    gctuning.settle("again")
    check("やり直すと回収する", things(gctuning.objects()) == 0)
    check("記録する。間に走ったフル GC も数える", len(logged) == 2 and "settled in" in logged[0]
          and "again" in logged[1] and "; 1 full GC since" in logged[1], logged)
    check("固定した時刻を、数えた時刻にも入れる", state["counted_at"] == state["settled_at"] > 0)
    state["redo"] = "x"
    check("外す。やり直しの印も消す", gctuning.thaw() is True and frozen() is False and gctuning.thaw() is False
          and state["redo"] is None)
    check("Kivy が無ければ、メインスレッドへは回せない", real_on_main(lambda: None) is False)
    ran = []
    check("メインスレッドへ回す", with_clock(lambda: real_on_main(lambda: ran.append(1), 0.5)) is True
          and [(kind, delay) for kind, _fn, delay in clocked] == [("once", 0.5)])
    clocked.pop()[1](0.0)
    check("回した関数は引数なしで呼ぶ", ran == [1])

    print("割り込み")
    check("状態は読み込むときに作る（同時に作ると、スレッドごとに別の鍵を持つ）", made)
    seen = []
    mark = Thing()
    Late(lambda: seen.append((things(gctuning.objects()), in_thread(lambda: things(gctuning.objects())))))
    check("フル GC の途中で数えても漏らさない。その settle は固定しない",
          gctuning.settle("test") is False and seen == [(1, 1)] and frozen() is False, seen)
    del mark
    check("種類で絞って数えられる。投げた物は飛ばす", (lambda one: gctuning.objects(
        lambda obj: obj.me is one if type(obj) is Thing else 1 / 0) == [] and gctuning.objects(
        lambda obj: obj is one) == [one])(Thing()))
    gctuning.settle("test")
    Late(gctuning.thaw)
    check("フル GC の途中で外されたら固定しない（前の固定にも戻さない）", gctuning.settle("test") is False
          and frozen() is False and not state["settling"] and state["redo"] is None)
    # 固定が在るときの空振りは、元の固定に戻して印を残す（固定の無いまま操作中に入らない）
    gctuning.settle("test")
    mark = Thing()
    Late(lambda: gctuning.objects())
    check("固定が在るときに空振りしたら、元の固定に戻して印を残す",
          gctuning.settle("why") is False and frozen() is True and state["redo"] == "why"
          and things(gc.get_objects()) == 0)
    state["redo"] = "kept"
    Late(lambda: gctuning.objects())
    check("先に立っていた印は書き換えない", gctuning.settle("why") is False and state["redo"] == "kept")
    del mark
    gctuning.thaw()
    Late(lambda: in_thread(gctuning.remove))
    state["token"] = object()
    check("別のスレッドが切った後も固定しない", gctuning.settle("test") is False and frozen() is False
          and state["token"] is None)
    inner = []
    real_unfreeze, moved = gc.unfreeze, []
    gc.unfreeze = lambda: moved.append(1) or real_unfreeze()
    Late(lambda: inner.append(gctuning.settle("inner")))
    check("フル GC の途中の settle は何もしない", gctuning.settle("test") is True and inner == [False]
          and len(moved) == 1, (inner, moved))
    gc.unfreeze = real_unfreeze
    gctuning.thaw()
    ran = []
    size = len(logged)
    ring()
    Late(lambda: ran.append(in_thread(lambda: gctuning.settle("other"))))
    gc.collect()                              # この GC の最中に、別のスレッドが settle を呼ぶ
    check("別のスレッドの GC の最中なら固定しない", ran == [False] and frozen() is False and len(logged) == size, ran)
    # 固定を外す前に始まっていた別のスレッドのフル GC が、こちらの空振りの直後に終わり（回数は増える）、
    # 続けて若い世代の GC が走る（輪は消える）
    real_collect, inside, go, calls = gc.collect, threading.Event(), threading.Event(), []
    old = Thing()
    old.me = old
    gctuning.settle("test")
    Late(lambda: (inside.set(), go.wait()))
    other = threading.Thread(target=real_collect)
    other.start()
    inside.wait()
    del old

    def collect(*_a):
        calls.append(real_collect())
        go.set()
        other.join()
        real_collect(0)
        return calls[0]
    gc.collect = collect
    check("別のスレッドのフル GC が間で終わっても、空振りなら新しい固定にしない（印を残す）",
          gctuning.settle("test") is False and calls == [0] and frozen() is True and state["redo"] == "test", calls)
    gc.collect = real_collect
    gctuning.thaw()
    gc.collect()
    check("ごみが無くても、走ったフル GC は 1 以上を返す", gctuning.settle("test") is True)
    gctuning.thaw()
    check("その後は固定できる", gctuning.settle("test") is True and frozen() is True)
    # 数える途中に、別のスレッドが外そうとする
    real_get = gc.get_objects
    gc.get_objects = lambda *a, **k: (real_get(*a, **k), in_thread(lambda: state["lock"].acquire(blocking=False)))
    check("数える間は、ほかのスレッドが固定を動かせない", gctuning.objects()[1] is False)
    # 数える途中に自動の GC が走り、同じスレッドの後始末の関数が `objects` を呼ぶ
    one, inner = Thing(), []
    gc.collect()
    gctuning.settle("test")

    def nested(*a, **k):
        if not inner:
            inner.append(None)
            inner[0] = things(gctuning.objects())
        return real_get(*a, **k)
    gc.get_objects = nested
    check("数える途中にもう一度呼ばれても、どちらも数え漏らさない",
          things(gctuning.objects()) == inner[0] == 1 and frozen() is True, inner)
    del one
    # 数える途中に、同じスレッドの後始末の関数が外す（鍵が再入できないと、ここで止まる）
    gc.get_objects = lambda *a, **k: gctuning.thaw()
    check("数える途中に外されたら掛け直さない", gctuning.objects() is True and frozen() is False)
    gc.get_objects = real_get
    plain = state
    # 前の版の、鍵の足りない状態を引き継ぐ
    setattr(sys, gctuning._STATE_ATTR, {"frozen": False, "token": None})
    check("足りない鍵は埋める", gctuning.settle("test") is True and gctuning.thaw() is True)
    setattr(sys, gctuning._STATE_ATTR, plain)

    marks, missed, wrong = [Thing() for _ in range(4)], [], []
    stop = time.monotonic() + 1.5

    def loop(act):
        def run():
            while time.monotonic() < stop:
                act()
        return threading.Thread(target=run)

    def count():
        found = things(gctuning.objects())
        if found != len(marks):
            missed.append(found)

    def release():
        time.sleep(0.003)
        gctuning.thaw()
    step = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    threads = [loop(act) for act in (lambda: gctuning.settle("race"), count, count, release)]
    for one in threads:
        one.start()
    for one in threads:
        one.join()
    sys.setswitchinterval(step)
    check("同時に呼んでも数え漏らさない", not missed, missed[:5])
    check("旗と本当の固定が揃っている", frozen() is not None)
    marks.clear()

    print("見回り")
    gctuning.thaw()
    token = state["token"] = object()
    poll = gctuning._make_poll(token)

    def ticks(times, **flags):
        """見回りを `times` 回呼び、固定した回数を返す。"""
        app.__dict__.clear()
        app.__dict__.update(flags)
        size = len(logged)
        for _ in range(times):
            poll(0)
            while soon:                       # 見回りは次のフレームに回す
                soon.pop()[0]()
        return len(logged) - size

    check("世界を開いていなければ固定しない", ticks(5) == 0)
    world["loaded"] = True
    hud.parent = None
    check("タイトル（遊ぶ画面が付いていない）では固定しない", ticks(5) == 0)
    hud.parent = object()
    loads._settled_store()["armed"][gctuning.OWNER] = loads.LOAD
    state["thawed_at"] = time.monotonic()
    check("読み込みの途中は待つ", ticks(5) == 0)
    state["thawed_at"] -= gctuning.SETTLED_WAIT
    check("人物が揃わない世界でも、待つのは決めた長さまで", ticks(5) == 1 and frozen() is True
          and "no on_settled" in logged[-1])
    gctuning.thaw()
    loads._settled_store()["armed"].clear()
    check("1回見ただけでは動かない", ticks(1) == 0)
    check("世界を開いているのに固定が無ければ固定する", ticks(1) == 1 and frozen() is True)
    check("固定した後は何もしない", ticks(5, is_button_enabled=False) == 0)

    many, gctuning.MANY = gctuning.MANY, 1
    grown = [Thing() for _ in range(10)]
    gc.collect()
    state["counted_at"] -= gctuning.COUNT_GAP
    check("固定の直後は数えない", ticks(5) == 0 and state["redo"] is None)
    state["settled_at"] -= gctuning.REDO_GAP
    state["counted_at"] = time.monotonic()
    check("数える間隔を空ける", ticks(5) == 0 and state["redo"] is None)
    state["counted_at"] -= gctuning.COUNT_GAP
    check("増えていれば印を立て、押せる間は待つ", ticks(5) == 0 and state["redo"] == gctuning.GROWN)
    check("文が流れている間は待つ", ticks(5, is_button_enabled=False, is_adding_text=True) == 0)
    windows = ["ModalView"]
    ui.shown_windows, real_shown = (lambda _app: list(windows)), ui.shown_windows
    check("ウィンドウが見えている間は待つ（フラグが立たない MOD の画面も）", ticks(5, is_button_enabled=False) == 0)
    # 頼んでから走るまでの間にウィンドウを開いた
    del windows[:]
    size = len(logged)
    for _ in range(gctuning.STEADY):
        poll(0)
    windows.append("ModalView")
    asked = len(soon)
    while soon:
        soon.pop()[0]()
    check("走る直前にウィンドウが開いたら、やり直さない",
          asked == 1 and len(logged) == size and state["redo"] == gctuning.GROWN)
    ui.shown_windows = real_shown
    hud.visible_twin_inventory_data = {"TorF": True}
    check("ゲームのウィンドウが見えている間は待つ",
          ticks(5, is_button_enabled=False, is_popup_window_opened=True) == 0)
    hud.visible_twin_inventory_data = {"TorF": False}
    check("ウィンドウが消えたら、フラグが立ったまま残っていてもやり直す",
          ticks(5, is_button_enabled=False, is_popup_window_opened=True) == 1 and state["redo"] is None)
    state["redo"] = gctuning.GROWN
    # ゲームオーバーとその後のタイトルでは、選択肢が押せないまま残る
    hud.parent = None
    check("遊ぶ画面が出ていなければ、選択肢が押せなくてもやり直さない",
          ticks(5, is_button_enabled=False) == 0 and state["redo"] == gctuning.GROWN)
    hud.parent = object()
    state["input_at"] = time.monotonic()
    check("操作した直後は待つ", ticks(5, is_button_enabled=False) == 0 and state["redo"] == gctuning.GROWN)
    state["input_at"] -= gctuning.INPUT_QUIET
    check("押せないのが1回だけなら待つ", ticks(1, is_button_enabled=False) == 0 and ticks(1) == 0
          and ticks(1, is_button_enabled=False) == 0)
    check("押せる間の見回りは、待った回数に数えない",
          all(ticks(idle) == 0 and ticks(1, is_button_enabled=False) == 0 for idle in (1, 2, 3, 4)))
    ticks(1)
    check("続けば1回やり直す", ticks(5, is_button_enabled=False) == 1 and state["redo"] is None and frozen() is True)
    # やり直しが空振りしたら、返答待ちの間に続けてやり直す（操作できるようになってから固定しない）
    state["redo"] = gctuning.GROWN
    outcomes, real_settle = [False, True], gctuning.settle
    gctuning.settle = lambda why: outcomes.pop(0) and real_settle(why)
    check("やり直しが空振りしても、次の見回りを待たずにやり直す",
          ticks(2, is_button_enabled=False) == 1 and not outcomes and frozen() is True)
    gctuning.settle = real_settle
    # 空振りの後に返答が届いたら、やり直しは次の返答待ちまで待つ
    state["redo"] = gctuning.GROWN
    gctuning.settle = lambda why: False
    app.__dict__.update(is_button_enabled=False)
    gctuning._settle_soon("test")
    soon.pop()[0]()
    app.__dict__.clear()
    gctuning.settle = real_settle
    size = len(logged)
    soon.pop()[0]()
    check("空振りの後に返答が届いたら、操作できる間はやり直さない",
          len(logged) == size and not soon and state["redo"] == gctuning.GROWN and frozen() is True)
    check("次の返答待ちでやり直す", ticks(5, is_button_enabled=False) == 1 and state["redo"] is None)
    # 印が立っている間、見回りは決めた回数ごとに1回だけ頼む
    state["redo"] = gctuning.GROWN
    asked, real_soon = [], gctuning._settle_soon
    gctuning._settle_soon = lambda why, *a: asked.append(why)
    app.__dict__.update(is_button_enabled=False)
    for _ in range(gctuning.STEADY * 2 + 1):
        poll(0)
    gctuning._settle_soon = real_soon
    check("頼んだ後は、数え直す", asked == [gctuning.GROWN] * 2, asked)
    state["redo"] = None
    # 別のスレッドの `objects()` が固定を外している間は数えない
    held, free = threading.Event(), threading.Event()
    holder = threading.Thread(target=lambda: gctuning.objects(lambda obj: held.is_set() or held.set() or free.wait()))
    counts, real_get = [], gc.get_objects
    holder.start()
    held.wait()
    state["settled_at"] -= gctuning.REDO_GAP
    state["counted_at"] -= gctuning.COUNT_GAP
    gc.get_objects = lambda *a, **k: counts.append(free.is_set()) or real_get(*a, **k)
    threading.Timer(0.05, free.set).start()
    state["redo"] = None
    gctuning._count(state)
    holder.join()
    check("数えるのは、ほかのスレッドが数え終わってから", counts == [True], counts)
    del counts[:]
    asked = []
    gc.get_objects = lambda *a, **k: asked.append((a, k)) or real_get(*a, **k)
    state["redo"] = None
    state["settled_at"] = time.monotonic() - gctuning.REDO_GAP
    state["counted_at"] -= gctuning.COUNT_GAP
    ticks(5)
    check("数えるのは第2世代だけ。続けては数えない", asked == [((), {"generation": 2})], asked)
    gc.get_objects = real_get
    gctuning.thaw()
    state["settled_at"] = time.monotonic() - gctuning.REDO_GAP
    state["counted_at"] -= gctuning.COUNT_GAP
    gctuning._count(state)
    check("固定が無ければ、増えた印を立てない", state["redo"] is None)
    gctuning.settle("test")
    gctuning.MANY = many
    state["settled_at"] -= gctuning.REDO_GAP
    state["counted_at"] -= gctuning.COUNT_GAP
    check("少なければ印を立てない", ticks(5) == 0 and state["redo"] is None)
    # 数が少なくても、固定が古くなったらやり直す（固定の中のごみを回収する）
    counts, real_get = [], gc.get_objects
    gc.get_objects = lambda *a, **k: counts.append(1) or real_get(*a, **k)
    state["settled_at"] = time.monotonic() - gctuning.STALE + 60.0
    state["counted_at"] = time.monotonic()
    check("古くなる前は印を立てない", ticks(5) == 0 and state["redo"] is None)
    state["settled_at"] -= 60.0
    state["counted_at"] -= gctuning.COUNT_GAP
    check("古くなったら印を立て、押せる間は待つ（数えない）",
          ticks(5) == 0 and state["redo"] == gctuning.AGED and not counts)
    gc.get_objects = real_get
    loop = Thing()
    loop.me = loop
    stale = weakref.ref(loop)
    del loop
    gctuning.objects()                        # 輪を固定の中へ入れる
    gc.collect()
    check("固定の中のごみは、フル GC でも残る", stale() is not None)
    check("返答待ちにやり直し、固定の中のごみを回収する",
          ticks(5, is_button_enabled=False) == 1 and state["redo"] is None and frozen() is True
          and stale() is None and "aged" in logged[-1])
    check("やり直した後は、また古くなるまで待つ", ticks(5, is_button_enabled=False) == 0 and state["redo"] is None)
    gctuning.thaw()
    state["settled_at"] = time.monotonic() - gctuning.STALE
    gctuning._count(state)
    check("固定が無ければ、古さの印を立てない", state["redo"] is None)
    gctuning.settle("test")
    del grown
    state["token"] = object()
    check("前の世代の見回りは止まる", poll(0) is False)
    broken = gctuning._make_poll(state["token"])
    find_app, ui.find_app = ui.find_app, lambda: 1 / 0
    check("見回りの中の例外は記録して止まる", broken(0) is False and failures[-1:] == ["log_exc: gc tuning: the poll failed; stopped until the next injection"])
    failures.pop()
    ui.find_app = find_app

    print("取り付け")
    callbacks = list(gc.callbacks)
    gctuning.remove()
    check("外すと固定が残らない", frozen() is False)
    gates.reset_all()
    loads.reset()
    choices.reset()
    app.__dict__.clear()
    first = Ctx(runtime, "g1")
    check("取り付ける", gctuning.install(first) is True)
    check("GC の見張りを入れない", gc.callbacks == callbacks)
    check("取り付けた時点では固定しない", not soon and frozen() is False)
    check("見回りを1つ預ける", len(first.ready) == 1 and "g1" in first.ready[0][0], first.ready)
    with_clock(first.ready[0][1])
    check("固定が無ければ当て直しの印は立たない", state["redo"] is None)
    check("見回りを決めた間隔で始める", [(kind, every) for kind, _fn, every in clocked] == [("interval", gctuning.POLL)])
    first_poll = clocked.pop()[1]
    check("始めた見回りは、この世代の間は続く", first_poll(0) is None)
    bound = dict(FakeWindow.bound)
    check("操作の見張りを結ぶ", sorted(bound) == ["on_key_down", "on_motion", "on_textedit", "on_textinput"]
          and len(FakeWindow.bound) == 4, FakeWindow.bound)

    def noted(name, *args):
        """操作を1つ渡し、`(戻り値, 時刻を控えたか)` を返す。"""
        state["input_at"] = 0.0
        return bound[name](FakeWindow, *args), state["input_at"] > 0

    check("クリックとキー入力は時刻を控え、ゲームへそのまま渡す",
          [noted("on_motion", "begin", types.SimpleNamespace(is_touch=True)), noted("on_key_down", 13, 40, None, []),
           noted("on_textinput", "a"), noted("on_textedit", "あ")] == [(None, True)] * 4)
    check("マウスを動かしただけでは控えない",
          noted("on_motion", "update", types.SimpleNamespace(is_touch=False)) == (None, False))
    token, state["token"] = state["token"], object()
    check("世代が替わったら、見回りが見張りを外して止まる", first_poll(0) is False and not FakeWindow.bound)
    state["token"] = token
    # 見回りが例外で止まるときも外す
    with_clock(first.ready[0][1])
    find_app, ui.find_app = ui.find_app, lambda: 1 / 0
    check("例外で止まるときも見張りを外す", clocked.pop()[1](0) is False and not FakeWindow.bound)
    ui.find_app = find_app
    failures.pop()
    FakeWindow.broken = True
    with_clock(first.ready[0][1])
    FakeWindow.broken = False
    check("見張りを結べなくても、見回りは始める", clocked.pop()[1](0) is None
          and failures[-1:] == ["log_exc: gc tuning: cannot watch the input"], failures)
    failures.pop()
    # 当て直しの間にタイトルへ戻ると、固定を外す登録が無い
    gctuning.settle("test")
    parent, hud.parent = hud.parent, None
    with_clock(first.ready[0][1])
    check("遊ぶ画面が出ていない当て直しでは、残った固定を外す", frozen() is False and state["redo"] is None)
    hud.parent = parent
    clocked.pop()
    del FakeWindow.bound[:]
    state["input_at"] = 0.0
    check("続きからと新規開始の両方", tuple(loads._settled_store()["hooks"][gctuning.OWNER]["kinds"]) == loads.LOADED_KINDS)

    # 本物の窓口を通して、読み込み → 人物が揃う → 固定
    app.world = types.SimpleNamespace(characters={"1": 1, "2": 2})
    during = []
    for kind in (loads.LOAD, loads.NEW_GAME, loads.TITLE):
        gctuning.settle("before")
        state["thawed_at"] = 0.0
        hook = first.hooks[loads.TARGETS[kind]]
        check("{} の始めに外す。戻り値は変えない".format(kind),
              hook(lambda *a: during.append(frozen()) or "back", app, "w") == "back" and during.pop() is False
              and frozen() is False)
        check("{} の始めの時刻を控える".format(kind), state["thawed_at"] > 0)
    state["thawed_at"] = 1.0
    gctuning.thaw()
    check("手で外しても、読み込みの始めの時刻は動かない", state["thawed_at"] == 1.0)
    check("読み込みで印が立つ", loads.armed_owners() == [gctuning.OWNER], loads.armed_owners())
    loads._settle(gctuning.OWNER, app)
    check("次のフレームまで待つ", frozen() is False and [delay for _fn, delay in soon] == [0])
    real_settle = gctuning.settle
    gctuning.settle = lambda why: False
    soon.pop()[0]()
    check("空振りしたら少し後にやり直す", [delay for _fn, delay in soon] == [gctuning.RETRY])
    gctuning.settle = real_settle
    soon.pop()[0]()
    check("やり直しで固定する", frozen() is True and not soon)
    gctuning.thaw()
    gctuning.settle = lambda why: False
    gctuning._settle_soon("test")
    soon.pop()[0]()
    gctuning.settle = real_settle
    gctuning.settle("poll")
    size = len(logged)
    app.__dict__.update(is_button_enabled=False)
    soon.pop()[0]()
    app.__dict__.pop("is_button_enabled")
    check("やり直しを待つ間に見回りが固定していたら、もう掛けない", len(logged) == size and not soon)
    gctuning.thaw()
    gctuning.settle = lambda why: False
    gctuning._settle_soon("test", tries=3)
    turns = 0
    while soon and turns < 10:
        soon.pop()[0]()
        turns += 1
    gctuning.settle = real_settle
    check("やり直しは決めた回数まで", turns == 3, turns)
    gctuning._settle_soon("stale")
    gctuning.thaw()
    soon.pop()[0]()
    check("次の読み込みが始まっていれば、前の予定は走らない", frozen() is False)

    gctuning.settle("test")
    second = Ctx(runtime, "g2")
    gctuning.install(second)
    check("当て直しの途中は印を立てない", state["redo"] is None and frozen() is True)
    check("当て直すと、前の世代の見回りは止まる", first_poll(0) is False)
    second.ready[0][1]()
    check("当て直しの終わりに印だけ立てる", state["redo"] == gctuning.REAPPLIED and not soon and frozen() is True)
    state["redo"] = None
    loads._settled_store()["armed"][gctuning.OWNER] = loads.LOAD
    loads._settle(gctuning.OWNER, app)
    check("待ちきれずに固定した後で人物が揃ったら、次の返答待ちに回す",
          not soon and state["redo"] == gctuning.LATE and frozen() is True)
    gctuning.thaw()
    loads._settled_store()["armed"][gctuning.OWNER] = loads.LOAD
    gctuning.install(Ctx(runtime, "g3"))
    loads._settle(gctuning.OWNER, app)
    check("読み込みの途中の当て直しでも、後で固定の予定が来る", len(soon) == 1)
    soon.clear()

    print("切り替え")
    path = config.flags_path(runtime)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({gctuning.FLAG: False}, fh)
    check("切ってあれば取り付けない", gctuning.install(Ctx(runtime, "g4")) is False)
    check("前の世代の固定と登録も外す", frozen() is False and gctuning.OWNER not in loads.settled_owners()
          and not any(gctuning.OWNER in loads.owners(kind) for kind in loads.ALL_KINDS))
finally:
    gc.unfreeze()
    gc.enable()
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print("FAILED: {}".format(failures))
    sys.exit(1)
print("all ok")
