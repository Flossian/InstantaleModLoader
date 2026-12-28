# -*- coding: utf-8 -*-
"""作業スレッドが例外で死んだとき、待機のまま黙って止めない。

ゲームは行動1つを別スレッド（`Thread-N (execute)`）で進め、LLM への送信もさらに別スレッド
（`Thread-N (send_request_on_id)`）に出す。
どちらかが例外で死ぬと、ゲームはスレッドの例外の口（`threading.excepthook` →
`__main__.report_crash`）で記録を書くだけで、画面は「…」が回ったまま操作が返らない
（GAME.md §2.4 / §2.12。記録は `001_crash_recorder` の `live_crashes.log` にしか残らない）。

ここでやること:

  * **送信スレッドが死んだら** … 失敗を本文の欄に出し、待っている `send_request` を起こす。
    待っている側が見ているのは、送信の本体（`send_request_on_id_main_body`）の閉包の
    `response_from_llm`。落ちたスレッドのトレースバックに載る `send_request_on_id` の変数から
    その関数を引き、セルに失敗の印（`FAILED_MARK` を持つ物）を書く。待っている側は印をそのまま返すので、
    `llm_manager` の別名の包みが印を `LLMRequestFailed` に変えて投げる。
    呼んだ側（`execute`）はそこで死ぬので、次の項で待機が終わる。
    `finished_event` は再実行のボタンの時計（`count_request_wait`）が見る旗で、待ちの輪は見ていない。
    立てるとボタンが出なくなるだけなので触らない
  * **待機を持つスレッドが死んだら** … 何で止まったか（例外と、経由した MOD）を本文の欄に出し、
    ゲーム自身の待機の終わり（`scripts.functions.finish_button_load`）を呼んで選択肢を返す。
    状態は途中まで書き換わったままになる。それでも理由が見えて操作が返るほうを採る
  * **世界作成の画面のスレッドが死んだら** … 画面の文の欄に理由を出し、画面自身の
    `finish_button_load` を呼んで「生成する」を押せる形に戻す。あの画面には本文の欄が無く、
    `add_text` は落ちる。死んだのが `execute` ではないので、前は待機がそのまま残っていた
  * **キャラを作る画面のスレッドが死んだら** … 画面を押せる形に戻し、絵の欄に理由を出す（`stall_charamake`）
  * **エピローグの途中で死んだら** … エピローグの画面には「終わる」しか無く、語り終えるまで押せない。
    遊ぶ画面に戻し、残っている選択肢から選び直せるようにする
  * **中断しても続けられない場面** … 失敗の例外の代わりに決まった文の答えを返す（`stall_answers`）
  * **それ以外のスレッドが死んだら**（画像の生成など）… 本文の欄に出すだけ
  * **4xx の送り直しを早めに打ち切る** … ゲームは送信を `backoff` で包み、諦める条件を
    送信モジュールの `should_give_up(e)` に聞く。4xx（408 / 409 / 429 を除く）も約30回送り直していた
    （VERIFICATION.md §3.88）。同じ送信スレッドで `CLIENT_ERROR_TRIES` 回目の 4xx で諦めさせる

生きているスレッドのフレームからは変数が読めない（Nuitka。TECH.md §6.3）が、関数の
`__closure__` のセル（`compiled_cell`）は読み書きできる（VERIFICATION.md §3.92）。
関数はトレースバックのフレームの変数から引く。

切るには `settings/loader.json` を `{"stall_guard": false}` にする（次の注入から）。
"""
from __future__ import annotations

import re
import sys
import threading
import time

from . import config, i18n, log, log_exc, stall_answers, stall_charamake, ui
from . import llm

#: 画面の文の訳（ローダの表 `lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

#: `settings/loader.json` の切り替え。無いか真偽値でなければ入（True）。
FLAG = "stall_guard"

REPORT_TARGET = "__main__:report_crash"
#: スレッドの死の記録の題（`report_crash` の第4引数）の書き出し。
THREAD_TITLE = "THREAD CRASH"

#: 送信スレッドの target の名前（スレッド名の括弧の中）。
SEND_THREADS = ("send_request_on_id", "send_request_with_no_structure_on_id")
#: 死ぬと待機が残るスレッド。行動1つ（`execute`）、会話の直前の人物の詳細生成、依頼の開始の語り
#: （`QuestStartManager`）、品を使う処理（`consume_item`）。
WAIT_THREADS = ("execute", "generate_npc_detail_and_ready", "start_narration", "consume_item")
#: 待機を終えるときに残す選択肢（スレッドの target: spec のクラス名）。
#: 依頼の開始は、語りを頼む前に主人公を依頼先へ移している。ここで「やめとく」（街の選択肢に戻す）を押すと、
#: 選択肢が1つも無い画面になって動けない。やり直し（「受ける」）だけを残す。
KEEP_CHOICES = {"start_narration": "QuestStartManager"}
#: 世界作成の画面で回るスレッド。生成（`generate_world`）と概要の審査（`check_violation_thread`）。
#: 死ぬと画面が「世界を生成しています…」のまま「生成する」が押せない。
WORLD_THREADS = ("generate_world", "check_violation_thread")
#: 世界作成の画面（`app.world_generate_screen`）。本文の欄が無く `add_text` は落ちるので、
#: 画面の文の欄（`update_world_generate_check_label_text`）に出し、画面自身の `finish_button_load` で待機を終える。
WORLD_SCREEN_ATTR = "world_generate_screen"
WORLD_TEXT_NAME = "update_world_generate_check_label_text"
#: エピローグの画面と、遊ぶ画面の名前（ゲームの ScreenManager での名前）。
EPILOGUE_SCREEN = "epilogue_screen"
PLAY_SCREEN = "hud"
#: 待機を終えてから画面の様子を記録するまでの秒数（画面の動きが後から文を書き換えないかを見る）。
WORLD_CHECK_SECONDS = 2.0

#: 待機の終わり。ゲーム自身が作業スレッドの終わりで呼ぶ（GAME.md §2.4）。
FINISH_MODULE = "scripts.functions"
FINISH_NAME = "finish_button_load"

#: 同じ送信スレッドで、この回数目の 4xx で諦める。
CLIENT_ERROR_TRIES = 3
#: 4xx でも送り直す値（時間切れ・衝突・混雑）。
RETRYABLE_CLIENT_ERRORS = (408, 409, 429)

#: 同じ文を続けて出さない間隔（秒）。同じ場所で続けて死ぬと本文が埋まる。
SAME_TEXT_SECONDS = 5.0

#: `report_crash` が現れるのを待つ間隔と上限（秒）。`001_` と同じ。
WATCH_POLL = 2.0
WATCH_SECONDS = 600.0

#: 本文の欄に出す文の書き出し。ゲームの文と見分けるため。
PREFIX = i18n.mark("［MOD ローダ］")

#: 本文の欄と世界作成の画面に出す文（`show` に渡す。行ごとに `PREFIX` が付く）。
VIA_TEXT = i18n.mark("（{mod} を経由）")
ABORTED_TEXT = i18n.mark("この行動は中断した。\n選択肢を戻した。")
WAIT_DIED_TEXT = i18n.mark("処理が途中で止まった: {summary}{via}。\n選択肢を戻したが、状態が途中のままの可能性がある。")
#: 選択肢が1つも残っていないときに、上の2つの代わりに出す文。
ABORTED_EMPTY_TEXT = i18n.mark("この行動は中断した。\n選択肢が残っていない。\n入力欄に行動を書いて送るか、セーブを読み込み直す。")
WAIT_DIED_EMPTY_TEXT = i18n.mark(
    "処理が途中で止まった: {summary}{via}。\n選択肢が残っていない。\n入力欄に行動を書いて送るか、セーブを読み込み直す。")
BACKGROUND_DIED_TEXT = i18n.mark("裏の処理が止まった: {summary}{via}。")
WORLD_ABORTED_TEXT = i18n.mark("世界の生成を中断した（{manager}）: {summary}")
WORLD_DIED_TEXT = i18n.mark("世界の生成が途中で止まった: {summary}{via}")
WORLD_RETRY_TEXT = i18n.mark("\n「生成する」を押し直せる。")
SEND_FAILED_TEXT = i18n.mark("AI の応答を受け取れなかった（{manager}）: {summary}")
#: キャラを作る画面の絵の欄に出す文。欄が狭いので書き出しの印は付けない。
CREATION_ABORTED_TEXT = i18n.mark("AI の応答を受け取れなかった。\n{summary}\nもう一度押すとやり直せる。")
CREATION_DIED_TEXT = i18n.mark("処理が途中で止まった。\n{summary}{via}\nもう一度押すとやり直せる。")

#: `LLMRequestFailed` の印。注入し直すとクラスが別物になるので、isinstance ではなくこれで見る。
FAILED_MARK = "_instantale_llm_request_failed"

_STATE_ATTR = "_instantale_stalls"
#: 送信したスレッドに付ける、世界が替わったかを返す関数（`_world_changed`）の属性。
_THREAD_ATTR = "_instantale_world_changed"
_MOD_PATH = re.compile(r"[\\/](?:mods|local)[\\/](\d{3}_[^\\/]+)[\\/]")
_THREAD_TARGET = re.compile(r"\(([^()]+)\)\s*$")
_API_MESSAGE = re.compile(r"""['"]message['"]\s*:\s*(['"])(.+?)\1""")


class LLMRequestFailed(RuntimeError):
    """送信スレッドが死んで、答えが来ないまま `send_request` が返った。

    `structure` はゲームが頼んだ返却型（構造なしの送信なら None）。`stall_answers` が代わりの答えを作るのに使う。
    """

    def __init__(self, manager_name, summary, structure=None):
        super().__init__("LLM request {} failed: {}".format(manager_name, summary))
        self.manager_name = manager_name
        self.summary = summary
        self.structure = structure
        setattr(self, FAILED_MARK, True)


class FailedResponse(object):
    """`response_from_llm` に書く印。待っている `send_request` がこれを返す。"""

    def __init__(self, manager_name, summary):
        self.manager_name = manager_name
        self.summary = summary
        setattr(self, FAILED_MARK, True)

    def __repr__(self):
        return "<FailedResponse {} {}>".format(self.manager_name, self.summary)


def is_failed_request(exc) -> bool:
    """リクエストの失敗の例外か（`LLMRequestFailed`。前の世代のクラスでも真）。"""
    return getattr(exc, FAILED_MARK, False) is True


def is_failed(value) -> bool:
    return getattr(value, FAILED_MARK, False) is True


def _state():
    """注入をまたいで共有する控え。送信中の呼び出しは前の世代の包みの中にも居る。

    `state.process_store` にしないのは、送信のスレッドが同時に作っても1つに決まるよう、
    入れ物も鍵も `setdefault` で置くため（`drift._state` と同じ）。
    """
    state = getattr(sys, _STATE_ATTR, None)
    if not isinstance(state, dict):
        state = vars(sys).setdefault(_STATE_ATTR, {})
    state.setdefault("lock", threading.Lock())
    state.setdefault("inflight", [])
    state.setdefault("shown", {})
    state.setdefault("give_up", {})
    return state


def enabled(runtime_dir) -> bool:
    """`loader.json` の `FLAG` が真偽値ならその値、無いか真偽値でなければ True。"""
    return config._flag(runtime_dir, FLAG, True, "stall guard")


# --------------------------------------------------------------------------
# 例外を読む
# --------------------------------------------------------------------------
def _chain(exc, limit=6):
    seen = []
    while exc is not None and len(seen) < limit and exc not in seen:
        seen.append(exc)
        exc = exc.__cause__ or exc.__context__
    return seen


def status_of(exc):
    """HTTP の状態番号。無ければ None。

    openai / anthropic は `status_code`、httpx は `response.status_code`、
    google.genai は `code`。連鎖も見る（SDK の例外は httpx の例外の処理中に出る）。
    """
    for item in _chain(exc):
        for code in (getattr(item, "status_code", None),
                     getattr(getattr(item, "response", None), "status_code", None),
                     getattr(item, "code", None)):
            if isinstance(code, int) and not isinstance(code, bool) and 100 <= code < 600:
                return code
    return None


def is_client_error(exc) -> bool:
    code = status_of(exc)
    return code is not None and 400 <= code < 500 and code not in RETRYABLE_CLIENT_ERRORS


def summary_of(exc, limit=160) -> str:
    """画面に出す1行。API の誤りは中の `message` を採る（外側は長い辞書の repr）。"""
    if exc is None:
        return "?"
    text = str(exc)
    found = _API_MESSAGE.search(text)
    if found:
        text = found.group(2)
    code = status_of(exc)
    name = type(exc).__name__
    head = "{} {}".format(name, code) if code is not None and str(code) not in text[:12] else name
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit - 1] + "…"
    return "{}: {}".format(head, text) if text else head


def _frames(tb):
    while tb is not None:
        yield tb.tb_frame
        tb = tb.tb_next


def mod_of(tb):
    """トレースバックが通った MOD のうち、いちばん内側のもの。無ければ None。"""
    found = None
    for frame in _frames(tb):
        hit = _MOD_PATH.search(getattr(frame.f_code, "co_filename", "") or "")
        if hit:
            found = hit.group(1)
    return found


def send_frame_locals(tb):
    """送信スレッドのトレースバックから `send_request_on_id` の変数を写す。無ければ None。

    生きたフレームは空だが、トレースバックに載ったフレームは中身がある（`001_` が読んでいる）。
    """
    found = None
    current = None
    for frame in _frames(tb):
        name = frame.f_code.co_name
        if name not in SEND_THREADS and not name.endswith("_on_id_main_body"):
            continue
        try:
            values = dict(frame.f_locals)
        except Exception:
            continue
        if name in SEND_THREADS:
            found = values
        elif "current_request_id" in values:
            current = values.get("current_request_id")
    if found is not None and current is not None:
        found = dict(found, current_request_id=current)
    return found


#: 待っている側が見ているセルの名前（送信の本体の閉包）。
RESPONSE_CELL = "response_from_llm"


def _closure_cells(fn):
    try:
        names = fn.__code__.co_freevars
        cells = fn.__closure__ or ()
    except Exception:
        return {}
    return dict(zip(names, cells))


def response_cell(values):
    """`send_request_on_id` の変数から `response_from_llm` のセルを引く。無ければ None。

    変数の `send_request_on_id_main_body` は `backoff` の包み（閉包に `target`）で、
    素の本体はその `target` のセルの中にある（実機の閉包の並び。VERIFICATION.md §3.92）。
    """
    pending = [value for key, value in values.items()
               if isinstance(key, str) and key.endswith("_on_id_main_body")]
    seen = []
    while pending and len(seen) < 8:
        fn = pending.pop(0)
        if not callable(fn) or any(fn is s for s in seen):
            continue
        seen.append(fn)
        cells = _closure_cells(fn)
        if RESPONSE_CELL in cells:
            return cells[RESPONSE_CELL]
        target = cells.get("target")
        if target is not None:
            try:
                pending.append(target.cell_contents)
            except Exception:
                pass
    return None


def thread_target(name) -> str:
    hit = _THREAD_TARGET.search(name or "")
    return hit.group(1) if hit else ""


# --------------------------------------------------------------------------
# 送信中の呼び出しの控え
# --------------------------------------------------------------------------
def _world_changed():
    """いまの世界の実体（`app.world`。読み込みのたびに作り直される）を控え、替わっていれば真を返す関数を返す。

    `state.other_save` を使わないのは、待機を終えない側に倒すと画面が押せないままになるため。
    周回の鍵が後から決まる場面で「別のセーブ」と読まないよう、実体だけを比べる。
    """
    world = getattr(ui.find_app(), "world", None)
    return lambda: world is not None and getattr(ui.find_app(), "world", None) is not world


def begin_call(manager_name):
    state, thread = _state(), threading.current_thread()
    changed = _world_changed()
    if not callable(getattr(thread, _THREAD_ATTR, None)):
        setattr(thread, _THREAD_ATTR, changed)      # このスレッドの最初の送信の時点を残す
    token = {"manager": manager_name, "thread": thread.name,
             "started": time.monotonic(), "failure": None, "changed": changed}
    with state["lock"]:
        state["inflight"].append(token)
    return token


def end_call(token):
    state = _state()
    with state["lock"]:
        try:
            state["inflight"].remove(token)
        except ValueError:
            pass
    return token.get("failure")


def _left(manager_name):
    """この頼みを待っている呼び出しが在り、どれも別のセーブが開かれる前の物なら真。"""
    state = _state()
    with state["lock"]:
        waiting = [t.get("changed") for t in state["inflight"] if t["manager"] == manager_name]
    return bool(waiting) and all(callable(changed) and changed() for changed in waiting)


def claim_call(manager_name, summary):
    """送信が死んだ頼みを待っている呼び出しに失敗を渡す。渡せたら真。

    送信スレッドから呼んだ側のスレッドは引けないので、頼みの名前で突き合わせる。
    同じ名前が2本以上待っていたら、どれの送信が死んだかは分からない。まだ失敗を受けていない全部に渡す
    （印は、呼び出しが例外で抜けたときにだけ読まれる。答えを受けて抜けた呼び出しには効かない）。
    前は新しい1本にだけ渡していたので、死んだのが古い方だと別の呼び出しに印が付き、その呼び出しの送信が
    後で死んでも「待っている呼び出しが無い」となって待ちが残った。
    印を受けた後にもう一度死んだ送信も、待っている呼び出しがあれば起こす。
    """
    state = _state()
    with state["lock"]:
        waiting = [t for t in state["inflight"] if t["manager"] == manager_name]
        if not waiting:
            return False
        for token in waiting:
            if token["failure"] is None:
                token["failure"] = summary
    return True


# --------------------------------------------------------------------------
# 画面
# --------------------------------------------------------------------------
def _on_main(fn, delay=0):
    try:
        from kivy.clock import Clock
        Clock.schedule_once(lambda _dt: fn(), delay)
        return True
    except Exception:
        log_exc("stall guard: cannot schedule on the main thread")
        return False


def world_screen(app):
    """世界作成の画面。無ければ None。"""
    return getattr(app, WORLD_SCREEN_ATTR, None) if app is not None else None


def on_world_screen(app) -> bool:
    """いま出ているのが世界作成の画面なら真（画面の切り替えの `current` と画面の名前で見る）。"""
    screen = world_screen(app)
    name = getattr(screen, "name", None)
    if not name:
        return False
    current = getattr(getattr(app, "root", None), "current", None)
    if current is None:
        current = getattr(getattr(screen, "manager", None), "current", None)
    return current == name


def _world_state(screen):
    button = getattr(screen, "world_generate_button", None)
    label = getattr(screen, "world_generate_check_label", None)
    return "generate button disabled={!r}, loading={!r}, label={!r}".format(
        getattr(button, "disabled", None), getattr(screen, "loading_narration_label", None),
        (getattr(label, "text", "") or "")[:80])


def _show_on_world_screen(screen, text, fresh, end_wait):
    """世界作成の画面に出す。`end_wait` なら先に画面自身の待機の終わりを呼ぶ（文を消されないよう、文は後）。"""
    if end_wait:
        finish = getattr(screen, FINISH_NAME, None)
        if callable(finish):
            try:
                finish()
            except Exception:
                log_exc("stall guard: the world screen's {} failed".format(FINISH_NAME))
        else:
            log("stall guard: the world screen has no {}; the wait stays".format(FINISH_NAME),
                level="WARN")
    if fresh:
        put = getattr(screen, WORLD_TEXT_NAME, None)
        try:
            put(text)
        except Exception:
            log_exc("stall guard: {} failed".format(WORLD_TEXT_NAME))
    if not end_wait:
        return
    log("stall guard: ended the wait on the world screen ({})".format(_world_state(screen)))
    _on_main(lambda: log("stall guard: the world screen {:.0f}s later ({})".format(
        WORLD_CHECK_SECONDS, _world_state(screen))), WORLD_CHECK_SECONDS)


def _fresh(text) -> bool:
    """同じ文を `SAME_TEXT_SECONDS` 以内に出していなければ真（出した時刻を控える）。"""
    state = _state()
    now = time.monotonic()
    with state["lock"]:
        shown = state["shown"]
        for key in [k for k, at in shown.items() if now - at > SAME_TEXT_SECONDS]:
            del shown[key]
        if text in shown:
            return False
        shown[text] = now
    return True


def _keep_choices(app, cls_name):
    """選択肢を `cls_name` を呼ぶ物だけにする。1つも無ければ触らない。"""
    buttons = getattr(app, "buttons", None)
    if not isinstance(buttons, list):
        return
    kept = [entry for entry in buttons if ui.spec_cls_name(entry) == cls_name]
    if kept and len(kept) < len(buttons):
        log("stall guard: kept {} of {} choice(s) ({})".format(len(kept), len(buttons), cls_name))
        buttons[:] = kept


def _prefixed(text):
    """どの行もゲームの文と見分けられるよう、行ごとに印を付ける（一文一行で出す）。"""
    prefix = t(PREFIX)
    return "\n".join(prefix + line for line in text.split("\n"))


def _leave_epilogue(app):
    """エピローグの画面なら遊ぶ画面に戻す。選択肢はエピローグの前の物が残っている。"""
    if ui.screen_name(app) != EPILOGUE_SCREEN:
        return
    try:
        app.root.current = PLAY_SCREEN
        log("stall guard: left the epilogue screen")
    except Exception:
        log_exc("stall guard: cannot leave the epilogue screen")


def show(text, *, end_wait=False, world=False, keep=None, empty=None):
    """本文の欄に出す。`end_wait` なら、待機中のときだけゲームの待機の終わりも呼ぶ。

    `keep` は、待機を終える前に選択肢をこのクラスを呼ぶ物だけにする（`KEEP_CHOICES`）。
    `empty` は、選択肢が1つも残っていないときに `text` の代わりに出す文。
    `world` か、いま世界作成の画面が出ていれば、そちらの文の欄に出して画面の待機を終える。
    キャラを作る画面には本文の欄が無いので、出さない（理由は `on_creation_crash` が絵の欄に出す）。
    """
    text = _prefixed(text)
    fresh = _fresh(text)

    def run(text=text):
        app = ui.find_app()
        if app is None:
            log("stall guard: no app; not shown: {}".format(text), level="WARN")
            return
        screen = world_screen(app)
        if screen is not None and (world or on_world_screen(app)):
            _show_on_world_screen(screen, text, fresh, end_wait)
            return
        if ui.on_character_create(app):
            log("stall guard: on the character creation screen; not shown: {}".format(text))
            return
        if end_wait:
            _leave_epilogue(app)
            if empty and not getattr(app, "buttons", None):
                text = _prefixed(empty)
        if fresh:
            try:
                app.add_text(text)
            except Exception:
                log_exc("stall guard: add_text failed")
        if not end_wait:
            return
        if getattr(app, "is_button_enabled", True):
            log("stall guard: the buttons are already enabled; nothing to end")
            return
        finish = getattr(sys.modules.get(FINISH_MODULE), FINISH_NAME, None)
        if not callable(finish):
            log("stall guard: {}.{} not found; the wait stays".format(
                FINISH_MODULE, FINISH_NAME), level="WARN")
            return
        try:
            if keep:
                _keep_choices(app, keep)
        except Exception:
            log_exc("stall guard: cannot narrow the choices")
        try:
            finish(app)
        except Exception:
            log_exc("stall guard: {} failed".format(FINISH_NAME))
            return
        log("stall guard: ended the wait ({} button(s), enabled={})".format(
            len(getattr(app, "buttons", None) or ()), getattr(app, "is_button_enabled", None)))

    _on_main(run)


# --------------------------------------------------------------------------
# スレッドの死
# --------------------------------------------------------------------------
def on_thread_crash(exc_type, exc_value, exc_traceback):
    """`report_crash` の後で呼ばれる（死んだスレッドの中）。"""
    thread = threading.current_thread().name
    target = thread_target(thread)
    changed = getattr(threading.current_thread(), _THREAD_ATTR, None)
    tb = getattr(exc_value, "__traceback__", None) or exc_traceback
    if target in SEND_THREADS:
        on_send_crash(thread, exc_value, tb)
        return
    via = mod_of(tb)
    via_text = t(VIA_TEXT, mod=via) if via else ""
    if target in WORLD_THREADS:
        on_world_crash(thread, exc_value, via, via_text)
        return
    if target in stall_charamake.THREADS:
        on_creation_crash(thread, target, exc_value, via, via_text, stall_charamake.story_of(tb))
        return
    if callable(changed) and changed():
        # 応答を待つ間に別のセーブが開かれた。開いた先の本文にも待機にも触らない
        log("stall guard: {} died after another save was loaded: {}".format(thread, summary_of(exc_value)))
        return
    if is_failed_request(exc_value):
        log("stall guard: {} stopped after the failed llm request {}".format(
            thread, getattr(exc_value, "manager_name", "?")))
        # 失敗の理由は `on_send_crash` が出している。待機を終えないスレッドで「選択肢を戻した」とは書かない
        if target in WAIT_THREADS:
            show(t(ABORTED_TEXT), end_wait=True, keep=KEEP_CHOICES.get(target), empty=t(ABORTED_EMPTY_TEXT))
        return
    summary = summary_of(exc_value)
    log("stall guard: {} died: {}{}".format(thread, summary, " via " + via if via else ""),
        level="WARN")
    if target in WAIT_THREADS:
        show(t(WAIT_DIED_TEXT, summary=summary, via=via_text), end_wait=True, keep=KEEP_CHOICES.get(target),
             empty=t(WAIT_DIED_EMPTY_TEXT, summary=summary, via=via_text))
    else:
        show(t(BACKGROUND_DIED_TEXT, summary=summary, via=via_text))


def on_world_crash(thread, exc, via, via_text):
    """世界作成の画面のスレッドが死んだ。理由をその画面に出し、「生成する」を押せる形に戻す。

    画面の文の欄は1行ずつ上書きなので、送信の失敗の理由もここで一緒に出す。
    """
    if getattr(exc, FAILED_MARK, False):
        summary = getattr(exc, "summary", None) or "?"
        log("stall guard: {} stopped after the failed llm request {}".format(
            thread, getattr(exc, "manager_name", "?")))
        text = t(WORLD_ABORTED_TEXT, manager=getattr(exc, "manager_name", "?"), summary=summary)
    else:
        summary = summary_of(exc)
        log("stall guard: {} died: {}{}".format(thread, summary, " via " + via if via else ""),
            level="WARN")
        text = t(WORLD_DIED_TEXT, summary=summary, via=via_text)
    show(text + t(WORLD_RETRY_TEXT), end_wait=True, world=True)


def on_creation_crash(thread, target, exc, via, via_text, story=None):
    """キャラを作る画面のスレッドが死んだ。欄を戻し、理由を絵の欄に出す（`stall_charamake`）。"""
    if is_failed_request(exc):
        log("stall guard: {} stopped after the failed llm request {}".format(
            thread, getattr(exc, "manager_name", "?")))
        reason = t(CREATION_ABORTED_TEXT, summary=getattr(exc, "summary", None) or "?")
    else:
        summary = summary_of(exc)
        log("stall guard: {} died: {}{}".format(thread, summary, " via " + via if via else ""),
            level="WARN")
        reason = t(CREATION_DIED_TEXT, summary=summary, via=via_text)

    def run():
        try:
            stall_charamake.recover(ui.find_app(), target, reason, story)
        except Exception:
            log_exc("stall guard: cannot recover the character creation screen")

    _on_main(run)


def on_send_crash(thread, exc, tb):
    values = send_frame_locals(tb) or {}
    manager_name = values.get("manager_name") or "?"
    summary = summary_of(exc)
    log("stall guard: {} for {} died: {}".format(thread, manager_name, summary), level="WARN")
    if _left(manager_name):
        log("stall guard: another save was loaded while waiting for {}; not shown".format(manager_name))
    else:
        show(t(SEND_FAILED_TEXT, manager=manager_name, summary=summary))
    request_id = values.get("request_id")
    current = values.get("current_request_id")
    if values.get("abandoned") or (current is not None and request_id is not None
                                   and current != request_id):
        log("stall guard: request {} of {} was already abandoned; not waking".format(
            request_id, manager_name))
        return
    cell = response_cell(values)
    if cell is None:
        log("stall guard: {} not found in the traceback; the wait stays".format(RESPONSE_CELL),
            level="WARN")
        return
    try:
        answered = cell.cell_contents is not None
    except ValueError:
        answered = False                    # まだ一度も書かれていないセル
    except Exception:
        log_exc("stall guard: cannot read {}".format(RESPONSE_CELL))
        return
    if answered:
        log("stall guard: {} already has an answer; not waking".format(manager_name))
        return
    if not claim_call(manager_name, summary):
        # 包みの外の呼び出し（別名がまだ生えていない間など）。起こすと印がそのまま
        # 呼んだ側へ渡る。待たせておく（ゲームの再実行のボタンが残る）。
        log("stall guard: no wrapped call is waiting for {}; not waking".format(manager_name),
            level="WARN")
        return
    try:
        cell.cell_contents = FailedResponse(manager_name, summary)
    except Exception:
        log_exc("stall guard: cannot write {}".format(RESPONSE_CELL))
        return
    log("stall guard: woke the call waiting for {}".format(manager_name))


# --------------------------------------------------------------------------
# 取り付け
# --------------------------------------------------------------------------
def install(ctx):
    """1つの世代に1回。boot が MOD の適用の後に呼ぶ。"""
    if not enabled(ctx.runtime_dir):
        log("stall guard: {} is off; dead worker threads leave the wait as it is".format(FLAG),
            level="WARN")
        return False
    _install_report(ctx)
    _install_send(ctx)
    stall_charamake.install(ctx)
    stall_answers.install(ctx, is_failed_request)
    return True


def _install_report(ctx):
    def arm():
        @ctx.wrap(REPORT_TARGET, safe=True)
        def report_crash(orig, *args, **kwargs):
            try:
                return orig(*args, **kwargs)
            finally:
                try:
                    title = str(_arg(args, kwargs, "title", 3, ""))
                    if title.startswith(THREAD_TITLE):
                        on_thread_crash(_arg(args, kwargs, "exc_type", 0),
                                        _arg(args, kwargs, "exc_value", 1),
                                        _arg(args, kwargs, "exc_traceback", 2))
                except Exception:
                    log_exc("stall guard: failed while handling a thread crash")

    main = sys.modules.get("__main__")
    if main is not None and getattr(main, "report_crash", None) is not None:
        arm()
        return

    # 起動の早い時点で注入すると、まだ無い（`001_` と同じ待ち方）。
    def watch():
        from . import _boot_lock
        from . import patch_registry as _registry
        deadline = time.monotonic() + WATCH_SECONDS
        while not ctx.superseded():
            module = sys.modules.get("__main__")
            if module is not None and getattr(module, "report_crash", None) is not None:
                with _boot_lock():
                    if ctx.superseded():
                        return
                    _registry.begin_mod("(loader)")
                    try:
                        arm()
                    finally:
                        _registry.end_mod()
                log("stall guard: late-armed on {}".format(REPORT_TARGET))
                return
            if time.monotonic() > deadline:
                log("stall guard: gave up waiting for {}".format(REPORT_TARGET), level="WARN")
                return
            time.sleep(WATCH_POLL)

    def guarded():
        try:
            watch()
        except Exception:
            log_exc("stall guard: the watch for {} stopped".format(REPORT_TARGET))

    threading.Thread(target=guarded, name="instantale_stall_guard.watch", daemon=True).start()


def _arg(args, kwargs, name, index, default=None):
    if name in kwargs:
        return kwargs[name]
    return args[index] if len(args) > index else default


def _install_send(ctx):
    def hook(target):
        @ctx.wrap(target, required=False)
        def manager_send(orig, *args, **kwargs):
            manager_name = _arg(args, kwargs, "manager_name", 0, "?")
            structure = _arg(args, kwargs, "structure", 2)
            _arm_give_up(ctx)
            token = begin_call(manager_name)
            main = threading.current_thread() is threading.main_thread()
            try:
                result = orig(*args, **kwargs)
            except Exception as exc:
                failure = end_call(token)
                # 待っている側は答えを添字で引いてから返すので、印を受けるとその場で
                # `TypeError` になる（実機。VERIFICATION.md §3.92）。失敗を受けた呼び出しなら置き換える。
                if failure is None or main:
                    raise
                raise LLMRequestFailed(manager_name, failure, structure) from exc
            end_call(token)
            if not is_failed(result):
                return result
            # 印は呼んだ側へ渡さない（どこで死ぬか分からなくなる）。
            # メインスレッドで投げるとゲームごと落ちるので、そこでは答えの無い形（None）で返す。
            if main:
                return None
            raise LLMRequestFailed(manager_name, getattr(result, "summary", "?"), structure)

    # 言語別のモジュールの送信関数も見る（英語表示では日本語用が使われない。GAME.md §2.12.3）
    llm.watch_aliases(ctx, [target for target, _ns in llm.all_send_targets()], hook,
                      label="stall guard")


def _arm_give_up(ctx):
    """読み込まれた送信モジュールの `should_give_up` を包む（世代ごとに1回）。

    送信モジュールは最初の頼みまで読み込まれず、どれが読まれるかはプロバイダで決まるので、
    頼みの入口（別名の包み）から当てる。
    """
    state = _state()
    done = state["give_up"]
    pending = [name for name in llm.request_modules()
               if done.get(name) != ctx.generation
               and callable(getattr(sys.modules.get(name), "should_give_up", None))]
    if not pending:
        return
    from . import _boot_lock
    from . import patch_registry as _registry
    with _boot_lock():
        if ctx.superseded():
            return
        for name in pending:
            if done.get(name) == ctx.generation:
                continue
            done[name] = ctx.generation
            _registry.begin_mod("(loader)")
            try:
                _wrap_give_up(ctx, name)
            except Exception:
                log_exc("stall guard: cannot wrap {}:should_give_up".format(name))
            finally:
                _registry.end_mod()


def _wrap_give_up(ctx, module_name):
    counts = threading.local()

    @ctx.wrap("{}:should_give_up".format(module_name), required=False, alias_scan=False,
              safe=True)
    def should_give_up(orig, exc, *args, **kwargs):
        if orig(exc, *args, **kwargs):
            return True
        if not is_client_error(exc):
            return False
        # 送信スレッドは頼みごとに新しく立つので、数はスレッドごと。
        counts.n = getattr(counts, "n", 0) + 1
        if counts.n < CLIENT_ERROR_TRIES:
            return False
        log("stall guard: giving up after {} client error(s): {}".format(
            counts.n, summary_of(exc)))
        return True

    log("stall guard: wrapped {}:should_give_up".format(module_name))
