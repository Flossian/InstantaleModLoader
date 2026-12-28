# -*- coding: utf-8 -*-
"""ローダの設定画面（`tools/gui.py`）の、閉じるときの窓の記憶とデバッグモードの切り替えを窓を開かずに通す。

    python tools/tests/test_gui_close_and_debug.py

  閉じる     … 最大化のまま開いて閉じても、gui.json に残る寸法は普通の大きさ（描く前の 1x1 ではない）
  デバッグ   … 未保存の編集があるとき、キャンセルと保存の失敗では切り替えず、一覧も作り直さない
               （作り直すと編集が消える）。保存できれば切り替える
  GC         … 入切を `gc_tuning` に書き、ほかの項目を消さない。書けなければチェックを今の値へ戻す

`App` の関数を偽の self に当てて呼ぶ。ダイアログ・設定ファイル・窓は差し替える。
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.normpath(os.path.join(HERE, os.pardir))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import gui  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---------------------------------------------------------------- 閉じる
print("[閉じる] 最大化のまま閉じても普通の大きさを覚える")


class FakeMaster(object):
    """最大化中は画面いっぱい、普通に戻すと元の寸法を返す窓。"""

    def __init__(self, zoomed):
        self._state = "zoomed" if zoomed else "normal"
        self.destroyed = False

    def state(self, value=None):
        if value is None:
            return self._state
        self._state = value
        return None

    def update_idletasks(self):
        return None

    def geometry(self):
        return "2576x1426+0+0" if self._state == "zoomed" else "1180x760+40+30"

    def destroy(self):
        self.destroyed = True


saved_update = gui.update_config
for zoomed in (True, False):
    written = {}
    gui.update_config = lambda **values: written.update(values)
    try:
        master = FakeMaster(zoomed)
        # 描く前に取った寸法のまま（最大化のまま開くと `_on_configure` が一度も拾わない）
        fake = types.SimpleNamespace(geom="1x1+0+0" if zoomed else "1180x760+40+30",
                                     _tick=None, winfo_toplevel=lambda m=master: m,
                                     _info_width=lambda: 300)
        gui.App._close(fake)
    finally:
        gui.update_config = saved_update
    label = "最大化" if zoomed else "普通"
    check("{}のまま閉じると普通の寸法を残す".format(label),
          written.get("window") == "1180x760+40+30", written)
    check("{}: 最大化かどうかを残す".format(label),
          written.get("window_maximized") is zoomed, written)
    check("{}: 窓を閉じる".format(label), master.destroyed)


# ---------------------------------------------------------------- デバッグ
print("[デバッグ] キャンセルと保存の失敗では切り替えない")


class FakeVar(object):
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


def toggle(answer, save_works):
    """未保存の編集がある状態でデバッグモードを入れる。`answer` はダイアログの答え（None はキャンセル）。"""
    calls = {"reload": 0, "flags": []}
    fake = types.SimpleNamespace(debug_var=FakeVar(True), debug_mode=False, dirty=True)

    def save():
        if save_works:
            fake.dirty = False

    fake.save = save
    fake.reload = lambda: calls.__setitem__("reload", calls["reload"] + 1)
    fake._set_status = lambda msg: None
    fake._settle_unsaved = types.MethodType(gui.App._settle_unsaved, fake)
    saved = (gui.messagebox.askyesno, gui.messagebox.askyesnocancel, gui.C)
    gui.messagebox.askyesno = lambda *a, **k: bool(answer)
    gui.messagebox.askyesnocancel = lambda *a, **k: answer
    # 本物の settings/loader.json は書かない
    gui.C = types.SimpleNamespace(load_flags_for_write=lambda _d: {},
                                  save_flags=lambda _d, flags: calls["flags"].append(dict(flags)))
    try:
        gui.App._toggle_debug_mode(fake)
    finally:
        gui.messagebox.askyesno, gui.messagebox.askyesnocancel, gui.C = saved
    return calls, fake


calls, fake = toggle(None, True)
check("**キャンセルなら切り替えず、一覧も作り直さない**",
      calls["reload"] == 0 and not calls["flags"], calls)
check("キャンセルしたらチェックを元に戻す", fake.debug_var.get() is False)
calls, fake = toggle(True, False)
check("**保存に失敗したら切り替えず、一覧も作り直さない**",
      calls["reload"] == 0 and not calls["flags"], calls)
calls, fake = toggle(True, True)
check("保存できれば切り替えて作り直す",
      calls["reload"] == 1 and calls["flags"] == [{"debug": True}], calls)
calls, fake = toggle(False, True)
check("「いいえ」は編集を捨てて切り替える",
      calls["reload"] == 1 and calls["flags"] == [{"debug": True}], calls)


# ---------------------------------------------------------------- GC
print("[GC] 入切を loader.json に書く")


def toggle_gc(want, stored, broken=False):
    """`_toggle_gc_tuning` を呼ぶ。`stored` は書く前の loader.json、`broken` は読めない場合。"""
    written, shown, errors = [], [], []
    fake = types.SimpleNamespace(gc_tuning_var=FakeVar(want), _set_status=shown.append)

    def load(_dir):
        if broken:
            raise ValueError("broken")
        return dict(stored)

    saved = (gui.C, gui.gctuning.enabled, gui.messagebox.showerror)
    # 本物の settings/loader.json は書かない
    gui.C = types.SimpleNamespace(load_flags_for_write=load, save_flags=lambda _d, flags: written.append(dict(flags)))
    gui.gctuning.enabled = lambda _d: stored.get("gc_tuning", True)
    gui.messagebox.showerror = lambda *a, **k: errors.append(a)
    try:
        gui.App._toggle_gc_tuning(fake)
    finally:
        gui.C, gui.gctuning.enabled, gui.messagebox.showerror = saved
    return written, shown, errors, fake


written, shown, errors, fake = toggle_gc(False, {"debug": True, "log_rotate": False})
check("切ると false を書き、ほかの項目は残す",
      written == [{"debug": True, "log_rotate": False, "gc_tuning": False}] and not errors, written)
check("切ったことを状態表示に出す", len(shown) == 1, shown)
written, on_text, errors, fake = toggle_gc(True, {"gc_tuning": False})
check("入れると true を書く", written == [{"gc_tuning": True}] and not errors, written)
check("入と切で状態表示の文が違う", on_text != shown, on_text)
written, shown, errors, fake = toggle_gc(False, {"gc_tuning": True}, broken=True)
check("**loader.json が読めなければ書かず、チェックを今の値へ戻して知らせる**",
      not written and len(errors) == 1 and fake.gc_tuning_var.get() is True and not shown, (written, errors, shown))


# ---------------------------------------------------------------- 専用の設定画面
print("[専用の画面] 閉じたら設定を読み直す")
alive, waits, refreshed = [True, True], [], []
process = types.SimpleNamespace(poll=lambda: None if alive and alive.pop() else 0)
fake = types.SimpleNamespace(settings={"old": {}}, after=lambda ms, fn: waits.append((ms, fn)),
                             tree=types.SimpleNamespace(selection=lambda: ("336",)),
                             _refresh=lambda keep=None: refreshed.append(keep))
fake._follow_tool = lambda p: gui.App._follow_tool(fake, p)
saved_store = gui.C.load_store
gui.C.load_store = lambda _dir: {"336": {"X": 1}}
try:
    fake._follow_tool(process)
    check("開いている間は読み直さずに待つ", len(waits) == 1 and not refreshed, (waits, refreshed))
    waits.pop()[1]()
    waits.pop()[1]()
    check("閉じたら設定を読み直して一覧を描き直す（選択はそのまま）",
          fake.settings == {"336": {"X": 1}} and refreshed == ["336"] and not waits, (fake.settings, refreshed))
finally:
    gui.C.load_store = saved_store


print("\n失敗 {} 件".format(len(failures)))
for name in failures:
    print("  - " + name)
if failures:
    sys.exit(1)
print("すべて通った")
