# -*- coding: utf-8 -*-
"""LLM の送り口の差し替え。後から作られる別名の見張り、送り口の貸し出し、本文の書き換え（`wrap_outgoing`）。

`llm.py` の一部で、MOD は `llm.wrap_outgoing` のように引く（このモジュールを直に読まない）。
どの場所を通るかの説明は `llm.py` の冒頭に在る。
`llm` の名前は、差し替えた値が効くように `llm.<名前>` で引く。
"""
from __future__ import annotations

import sys
import threading
import time

from . import llm

#: `watch_aliases` の登録（ctx, label, rearm）。作り直しの後に、並んだ順に包み直す。
#: ローダが読み直されるのは注入し直すたびで、boot ごとではない（遅れて当て直す boot は同じモジュールの
#: `boot` を呼ぶ。`__init__._state` の説明と `tools/injector.py` の `BOOTSTRAP_TEMPLATE`）。
#: それでも sys に置くのは、注入し直した後も、前の注入の `set_ai_models` の包み（読み直す前のモジュールの
#: コード）が走りきるまで、その包みが `rearm_watches` を呼ぶため。モジュール変数にすると、その包みは
#: 前の注入の登録しか見えない。sys に置けば、前の世代の包みからも今の世代の登録を包み直せる
#: （用済みの ctx の登録は `_superseded` で外す）。錠も同じ理由で sys に置き、新旧のコードが同じ並びを取り合わないようにする。
_WATCHES = vars(sys).setdefault("__instantale_llm_watches__", [])
_WATCHES_LOCK = vars(sys).setdefault("__instantale_llm_watches_lock__", threading.Lock())

#: `set_ai_models` が走っている間の旗。注入し直した後は、前の注入の包みが立てた旗を
#: 読み直した後のモジュールのコードが読むので、sys に置く（`_WATCHES` と同じ理由）。
_REBUILDING_ATTR = "__instantale_llm_rebuilding__"

#: `watch_aliases` の当て方が「作り直しの最中なので後で当てる」と返すときの値。
LATER = "later"


def _rebuilding_state():
    return vars(sys).setdefault(_REBUILDING_ATTR, {"depth": 0})


def rebuilding():
    """ゲームが送り口を作り直している最中か（`set_ai_models` の中）。"""
    try:
        return _rebuilding_state()["depth"] > 0
    except Exception:
        return False


#: `lend_senders` が送信関数を貸している間の旗と、貸し借りを1つずつにする錠。sys に置くのは `_REBUILDING_ATTR` と同じ理由。
_LENDING_ATTR = "__instantale_llm_lending__"
_LEND_LOCK = vars(sys).setdefault("__instantale_llm_lend_lock__", threading.RLock())
_ABSENT = object()


def _lending_state():
    return vars(sys).setdefault(_LENDING_ATTR, {"depth": 0})


def lending():
    """`lend_senders` が日本語用の部品に送信関数を貸している最中か。"""
    try:
        return _lending_state()["depth"] > 0
    except Exception:
        return False


#: このスレッドで `lend_senders` の囲みの中にいる深さ。日本語用の関数がこのスレッドで送った頼みを見分ける（`Request.borrowed`）。
_LENDING_HERE = threading.local()


def lending_here():
    """このスレッドが `lend_senders` の囲みの中か（1.24.0）。"""
    return getattr(_LENDING_HERE, "depth", 0) > 0


class lend_senders(object):
    """日本語用の部品の送信関数に、言語 `lang` の同じ部品の送信関数を貸す間の囲み（GAME.md §2.12.3）。

        with llm.lend_senders("llm_manager", "en"):
            result = llm.manager().colosseum_enemy_generator(*args)

    言語別のモジュールに無い関数を、日本語用の同じ関数で代わりに走らせるための口（`151_`）。
    日本語用の関数はモジュールの送信関数（`MANAGER_SEND_TARGETS` の名前）を引いて送るが、英語表示ではそれが None のまま。
    囲みの間だけ言語別のモジュールの今の送信関数を入れ、抜けるときに元の値（None）へ戻す。
    リクエストは言語別の送信関数を通るが、本文は日本語用の関数が組む。囲みの中のスレッドが送った頼みは、窓口
    （`on_request` など）に `req.borrowed` が真、`req.lang` が `ja`（本文の言語）、`req.send_lang` が送り口の言語で届く。

    | 決まり | 理由 |
    |---|---|
    | 貸している間、`watch_aliases` の見張りは包まない（`set_ai_models` の間と同じ `LATER`） | 日本語用の名前に値が現れたと見て MOD の包みを当てると、別名の張り替えで言語別の送信関数まで二重に包まれ、頼みが日本語用の名前で振り分けられた（2026-12-08 の実機。VERIFICATION.md §3.151） |
    | 抜けるときは、間に何が入っていても元の値へ戻す | 英語表示のゲームは日本語用の送信関数を置かない。残すと次の借りで元の値を取り違える |
    | 貸し借りは錠で1つずつ。同じスレッドの入れ子は通す | 2本が重なると、先に抜けた側が後の側の貸した値を戻してしまう |
    | 日本語の言語・部品が読み込まれていない・言語別のモジュールが無い・言語別の送信関数が None のときは何も貸さない | 貸す値が無い（日本語表示では日本語用の送信関数がそのまま使われる） |

    `lang` を省けば `prompt_language()`。知らない部品の名前は `ValueError`。`with` の値は日本語用の部品のモジュール（無ければ None）。
    """

    def __init__(self, part="llm_manager", lang=None):
        if part not in llm.LANGUAGE_PARTS:
            raise ValueError("llm.lend_senders: unknown part {!r} (known: {})".format(part, ", ".join(llm.LANGUAGE_PARTS)))
        self.part = part
        self.lang = lang
        self.base = None
        self.saved = {}
        self.held = False

    def _names(self, module_name):
        return [target.partition(":")[2] for target, _ns in llm.MANAGER_SEND_TARGETS
                if target.partition(":")[0] == module_name]

    def __enter__(self):
        module_name = "{}.{}".format(llm.BASE_PROMPT_PACKAGE, self.part)
        self.base = sys.modules.get(module_name)
        code = self.lang or llm.prompt_language()
        source = llm.prompt_module(self.part, code) if code != llm.BASE_PROMPT_LANGUAGE else None
        if self.base is None or source is None or source is self.base:
            return self.base
        _LEND_LOCK.acquire()
        self.held = True
        state = _lending_state()
        state["depth"] += 1
        _LENDING_HERE.depth = getattr(_LENDING_HERE, "depth", 0) + 1
        try:
            for name in self._names(module_name):
                sender = getattr(source, name, None)
                if sender is None:
                    continue
                self.saved[name] = vars(self.base).get(name, _ABSENT)
                setattr(self.base, name, sender)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self.base

    def __exit__(self, *_exc):
        if not self.held:
            return False
        try:
            for name, before in self.saved.items():
                if before is _ABSENT:
                    if name in vars(self.base):
                        delattr(self.base, name)
                else:
                    setattr(self.base, name, before)
        finally:
            self.saved = {}
            self.held = False
            _lending_state()["depth"] -= 1
            _LENDING_HERE.depth = max(0, getattr(_LENDING_HERE, "depth", 0) - 1)
            _LEND_LOCK.release()
        return False


def _clean_provider_senders(ctx):
    """プロバイダの送り口に残ったこちらの包みを外し、素の関数に戻す。外した数。

    作り直しの途中を包むと、同じ関数を持つプロバイダの属性までこちらの包みに張り替わり、
    以後の作り直しで言語の包みがそれを包み続けた（VERIFICATION.md §3.100）。
    ローカルは起動直後に4つの部品がプロバイダの関数そのもので、別名の張り替えで同じ形になる。
    包みは1回ずつ通るので働きは変わらないが、ここで戻して部品ごとの形に揃える。
    main_026 は部品ごとに包むので、プロバイダの属性にこちらの包みは要らない。
    部品の送り口と同じ関数なら、別名の張り替えでそうなった正規の形なので触らない
    （ローカルの `send_request_with_no_structure` は言語の包みが掛からず、プロバイダの関数そのもの）。
    """
    from . import patch as _patch
    # 言語別のモジュールの送信関数も部品の送り口として数える（GAME.md §2.12.3）
    senders = llm.all_send_targets()
    sender_targets = {target for target, _ns in senders}
    parts = set()
    for target, _ns in senders:
        module_name, _, attr = target.partition(":")
        part = sys.modules.get(module_name)
        if part is not None and getattr(part, attr, None) is not None:
            parts.add(id(getattr(part, attr)))
    count = 0
    for name, module in _patch.loaded_modules(lambda name: name.startswith(llm.REQUEST_MODULE_PREFIX)):
        for attr in ("send_request", "send_request_with_no_structure"):
            value = getattr(module, attr, None)
            if value is None or id(value) in parts:
                continue
            # 剥がすのは、送り口を包んだ層が別名の張り替えで載ったものだけ。
            # プロバイダの関数を直に包んだ層（計測の `205_` など）は残す。
            below = value
            while below is not None and _patch.is_ours(below) and                     getattr(below, _patch.PATCH_MARK, None) in sender_targets:
                below = getattr(below, "__original__", None)
            if below is value or below is None:
                continue
            setattr(module, attr, below)
            count += 1
            ctx.log("llm: put the plain {}.{} back before the game rebuilds the senders".format(name, attr))
    return count


def _register_watch(ctx, label, rearm):
    with _WATCHES_LOCK:
        _WATCHES[:] = [w for w in _WATCHES if not _superseded(w[0])]
        _WATCHES.append((ctx, label, rearm))


def _superseded(ctx):
    # 判定はローダ本体に1つにまとめた（窓口と同じく、例外なら今の世代とみなす）。
    # 見張りは包みを立て直す側なので、当て直しの間の引き継ぎ（`graced`）は見ない。
    from . import current
    return not current(ctx)


def rearm_watches(ctx):
    """ゲームが送り口を作り直した後に、今の世代の `watch_aliases` の登録を順に包み直す。包み直した数。"""
    with _WATCHES_LOCK:
        watches = [w for w in _WATCHES if not _superseded(w[0])]
    count, labels = 0, []
    for _wctx, label, rearm in watches:
        try:
            done = rearm()
        except Exception:
            ctx.log_exc("{}: cannot wrap the rebuilt senders again".format(label))
            continue
        if done:
            count += len(done)
            labels.append(label)
    if count:
        ctx.log("llm: the game rebuilt the senders; wrapped {} again for {} watch(es): {}".format(
            count, len(labels), ", ".join(labels)))
    return count


def install_rebuild_hook(ctx):
    """`set_ai_models` の直後に `rearm_watches` を呼ぶ。boot が MOD の適用の前に1回呼ぶ。

    `set_ai_models` が走っている間は旗（`rebuilding`）を立て、boot の錠も取れれば持つ。旗の間は、
    遅れて当て直す boot の適用も見張りも送り口を包まない（`watch_aliases` の `LATER`）。
    途中では送り口にまだプロバイダの素の関数が入っていて、それを包むと、同じ関数を持つ
    プロバイダの属性までこちらの包みに張り替わった。続く言語の包みがそれを包み、こちらの印を写し取った
    （2026-10-15 の実機。起動の約6秒後に走る boot #2 と「開始する」が重なった。VERIFICATION.md §3.100）。
    作り直しの直後から頼みが出ていくことがあるので、見張りの間隔（`ALIAS_POLL_SECONDS`）を待たず同じスレッドで当てる。
    別の boot が錠を持っているときは、画面を止めないよう待たずに走らせ、別スレッドで当てる。
    """
    from . import _boot_lock

    def run():
        try:
            rearm_watches(ctx)
        except Exception:
            ctx.log_exc("llm: cannot wrap the rebuilt senders again")

    @ctx.wrap(llm.REBUILD_TARGET, required=False)
    def set_ai_models(orig, *args, **kwargs):
        try:
            _clean_provider_senders(ctx)
        except Exception:
            ctx.log_exc("llm: cannot check the provider senders")
        lock = _boot_lock()
        held = lock.acquire(blocking=False)
        state = _rebuilding_state()
        state["depth"] += 1
        try:
            return orig(*args, **kwargs)
        finally:
            state["depth"] -= 1
            # この包みが前の世代のものでも走らせる（包み直すのは今の世代の登録だけ）
            try:
                if held:
                    run()
                else:
                    threading.Thread(target=run, name="llm_rearm", daemon=True).start()
            finally:
                if held:
                    lock.release()


def watch_aliases(ctx, targets, install, *, label="llm", on_arm=None):
    """**後から生える別名**を見張って、現れた時点で `install(target)` を呼ぶ。

        watch_aliases(ctx, targets, hook_it, label="my probe")

    `llm_manager` の `send_request*` は初期化時に後から生える。
    ローダの保留はモジュール単位なので**属性の後生えは拾わない**（TECH.md §3.4）。
    今在るぶんはその場で当て、無いぶんだけ見張りに回す。

    `install(target)` は当て方そのもの ― 何を仕掛けるかは呼ぶ側が決める。
    `wrap_outgoing` は書き換えを、
    `213_` は観測を仕掛けるので、**当て方までは共有しない**（あちらはローカル実行でも生の引数を見たいが、
    `wrap_outgoing` はローカルでは `llm_manager` 境界を意図的に素通しする）。

    見張りは `ALIAS_POLL_SECONDS` ごと・`ALIAS_WATCH_SECONDS` で諦め・注入し直されたら
    `ctx.superseded()` で降りる。
    **降りるときは必ず何か残す**（黙って死ぬと、
    残りが一生当たらないのに追う手がかりが1つも無い）。

    ゲームは `set_ai_models` のたびに送り口を新しい関数で置き直す（main_026 から。GAME.md §2.12）。
    置き直された対象は、ローダが `set_ai_models` の直後に、登録した順に包み直す（`rearm_watches`）。

    `ALIAS_WATCH_SECONDS` で諦めるとき、使われていない言語の送信関数（言語別のモジュールの対象と、
    言語別の対象に当てた後の日本語用の対象）は WARN にせず1行だけ残す（`unused_language`。GAME.md §2.12.3）。

    戻り値は「見張りに回した対象」の並び（すぐ当たったものは入らない）。
    """
    def can_resolve(target):
        try:
            return ctx.resolve(target)[2] is not None
        except Exception:
            return False

    def alias_of_armed(target):
        """`target` の今の関数が、同じ並びの**別の**対象に当てた包みの別名か。

        包むと同じ関数を指す別名もローダが張り替えるので、別名をもう一度包むと二重になる
        （main_025 までは `llm_manager_battle.send_request` などが `llm_manager.send_request` と同じ関数だった）。
        """
        from . import patch as _patch
        try:
            current = ctx.resolve(target)[2]
        except Exception:
            return False
        if not _patch.is_ours(current):
            return False      # ゲームの関数（こちらの印を写し取っただけの言語の包みも）
        mark = getattr(current, _patch.PATCH_MARK, None)
        return bool(mark) and mark != target and mark in targets

    # 対象 → この見張りが当てた包みの鍵（`patch.KEY_MARK`）。今の値の鎖に残っていなければ、ゲームが作り直した。
    # 鍵で見るので、`drift` の見回りが同じ包みを付け直した後も二重にしない。
    placed = {}

    def top_of(target):
        try:
            return ctx.resolve(target)[2]
        except Exception:
            return None

    def holds(target):
        """`target` の今の値の鎖に、この見張りが当てた包みが残っているか。"""
        from . import patch as _patch
        mine = placed.get(target)
        if mine is None:
            return False
        kind, mark = mine
        value = top_of(target)
        if kind == "key":
            return _patch.layer_present(target, mark, value) is True
        return any(node is mark for node in _patch.chain(value))

    def install_once(target):
        """当てたら真。もう当たっている・別名だったら偽。作り直しの最中なら `LATER`（後で当てる）。"""
        from . import patch as _patch
        if rebuilding() or lending():
            return LATER
        if not can_resolve(target):
            return LATER      # 見た後に消えた（`lend_senders` が貸した値を戻した）
        if holds(target) or alias_of_armed(target):
            return False
        before = top_of(target)
        install(target)
        after = top_of(target)
        if after is None or after is before:
            placed.pop(target, None)
        elif getattr(after, _patch.KEY_MARK, None) is not None:
            placed[target] = ("key", getattr(after, _patch.KEY_MARK))
        else:
            placed[target] = ("obj", after)      # 鍵の無い包み（検査の偽物など）はそのもので見る
        return True

    # 遅れて当てる包みの帰属（呼んだ MOD）。見張りのスレッドでは `ctx._mod` はもう空なので、呼ばれた時点で控える。
    # ローダ自身の見張り（`stalls`）は boot が `(loader)` で当てている。当て直しでも同じ名前にしないと、
    # 包みの鍵（`patch.KEY_MARK`）が変わり、`drift` の見回りが別の包みと見て二重に付け直した。
    from . import patch_registry as _registry_now
    owner = getattr(ctx, "_mod", None) or _registry_now.current_mod()

    unarmed = []
    for target in targets:
        if not can_resolve(target) or install_once(target) is LATER:
            unarmed.append(target)

    def arm(target):
        """boot の錠の中で、まだ今の世代かを確かめてから当てる。

        当てたら真、当てるまでもなかったら偽、作り直しの最中なら `LATER`、用済みの世代なら None。
        錠の外で当てると、確かめた直後に次の boot が始まったとき、古い世代の閉包が
        新しい世代の印で当たり（`ctx.wrap` は今の `patch` を引く）、新しい世代の包みと二重に掛かった。
        帰属もその瞬間に適用中の別の MOD になっていた。
        """
        from . import _boot_lock
        from . import patch_registry as _registry
        with _boot_lock():
            if ctx.superseded():
                return None
            _registry.begin_mod(owner or "<loader>")
            try:
                return install_once(target)
            finally:
                _registry.end_mod()

    def unused_language(target):
        """諦めても WARN にしない対象か。使われていない言語の送信関数がそう（GAME.md §2.12.3）。

        言語別のモジュールの対象はいつもそう。日本語用の対象は、同じ並びの言語別の対象のどれかに
        この見張りが当てていればそう（英語表示では日本語用の送信関数が None のまま）。
        """
        lang = llm.target_language(target)
        if lang is None:
            return False
        if lang != llm.BASE_PROMPT_LANGUAGE:
            return True
        for other in llm.PROMPT_PACKAGES:
            variant = llm.language_target(target, other)
            if variant in targets and holds(variant):
                return True
        return False

    def notify(target):
        if on_arm is not None:
            try:
                on_arm(target)
            except Exception:
                ctx.log_exc("{}: on_arm failed".format(label))

    def rearm():
        """ゲームが送り口を作り直した後に呼ばれる（`rearm_watches`）。包み直した対象の並び。"""
        done = []
        for target in targets:
            if not can_resolve(target):
                continue
            armed = arm(target)
            if armed is None:
                break
            if armed is True:
                done.append(target)
                notify(target)
        return done

    _register_watch(ctx, label, rearm)
    if not unarmed:
        return []

    def loop():
        deadline = time.monotonic() + llm.ALIAS_WATCH_SECONDS
        remaining = list(unarmed)
        while remaining and not ctx.superseded():
            for target in list(remaining):
                if not can_resolve(target):
                    continue
                armed = arm(target)
                if armed is None:
                    break
                if armed is LATER:
                    continue
                remaining.remove(target)
                if not armed:
                    # 作り直しの後に `rearm` が先に当てたか、別名だった
                    continue
                ctx.log("{}: late-armed on {} (the alias appeared)".format(
                    label, target))
                notify(target)
            if not remaining:
                return
            if time.monotonic() > deadline:
                idle = [target for target in remaining if unused_language(target)]
                missing = [target for target in remaining if target not in idle]
                if missing:
                    ctx.log("{}: gave up waiting for {} ({}s)".format(
                        label, ", ".join(missing), int(llm.ALIAS_WATCH_SECONDS)),
                        level="WARN")
                if idle:
                    ctx.log("{}: stopped watching {} (not used in this display language)".format(
                        label, ", ".join(idle)))
                return
            time.sleep(llm.ALIAS_POLL_SECONDS)
        if remaining:
            # 注入し直されて降りた。見張りは新しい世代が立て直す。
            ctx.log("{}: stopped watching {} (superseded by a newer "
                    "injection)".format(label, ", ".join(remaining)))

    def guarded():
        try:
            loop()
        except Exception:
            ctx.log_exc("{}: the alias watch stopped; {} target(s) will not be "
                        "wrapped in this run".format(label, len(unarmed)))

    threading.Thread(target=guarded,
                     name="llm_alias_watch:{}".format(label), daemon=True).start()
    return unarmed


class Hooks(object):
    """`wrap_outgoing` が仕掛けた口。ログに出す用の見張り結果を持つ。"""

    def __init__(self, ctx, label):
        self._ctx = ctx
        self.label = label
        #: 仕掛けようとした対象（順序を保つ）。
        self.targets = []

    def armed(self):
        """今その名前が存在する対象の短い名前。起動直後は別名がまだ無い。"""
        names = []
        for target in self.targets:
            try:
                _owner, _name, value = self._ctx.resolve(target)
            except Exception:
                value = None
            if value is not None:
                names.append(target.rpartition(".")[2])
        return names


def wrap_outgoing(ctx, rewrite, *, label="llm", local=True, cloud=True,
                  on_arm=None) -> Hooks:
    """LLM へ出ていく本文が通る全経路を包み、`rewrite` に通す。

        rewrite(texts, site) -> 同じ長さの並び / None（変えない）

    `texts` は**空でない str だけ**。
    `site` はログ用の短い名前（`chat` / `template` / `payload` / プロバイダ名
    / プロバイダ名 + `_ns`）。

    `rewrite` が投げた例外は握り、**本文をそのまま送る**。
    ここで止める方が損害が大きい（`ctx.log_exc` に残す）。

    `local` / `cloud` で経路を絞れる。
    `on_arm(target)` は別名を遅れて当てたときに呼ばれる（ログ用）。
    """
    hooks = Hooks(ctx, label)
    # 印は**この登録ごと**。
    # 共有すると、先に通った MOD が後の MOD を塞ぐ。
    pass_local = threading.local()

    def begin_pass():
        already = getattr(pass_local, "active", False)
        pass_local.active = True
        return already

    def end_pass(previous):
        pass_local.active = previous

    def safely(site, fn, fallback):
        try:
            return fn()
        except Exception:
            ctx.log_exc("{}: {} pass failed; sending the text untouched".format(
                label, site))
            return fallback

    def rewrite_texts(texts, site):
        """`rewrite` を呼んで、長さが合う並びだけを受け取る。"""
        result = rewrite(texts, site)
        if result is not None:
            result = list(result)
            if len(result) != len(texts):
                ctx.log("{}: {} returned {} text(s) for {} (ignored)".format(
                    label, site, len(result), len(texts)), level="WARN")
                result = None
            elif result == texts:
                result = None
        # 当たった数を版ごとに控える（ゲームの文面が変わって当たらなくなったのを見つける。drift.py）
        try:
            from . import drift
            drift.note_rewrite(label, getattr(pass_local, "manager", None), result is not None)
        except Exception:
            pass
        return result

    def rewrite_messages(messages, site):
        """messages の本文を書き換える。**元のリストは書き換えない**。

        会話履歴としてゲーム側が同じ dict を持ち続けている可能性があるため、
        浅い写しを作って差し替える（`105_` と同じ理由）。
        """
        if not isinstance(messages, list) or not messages:
            return messages
        spots = []
        for index, message in enumerate(messages):
            content = llm.content_of(message)
            if content:
                spots.append((index, content))
        if not spots:
            return messages

        result = rewrite_texts([content for _index, content in spots], site)
        if result is None:
            return messages

        new_messages = list(messages)
        for (index, before), after in zip(spots, result):
            if after == before:
                continue
            replacement = dict(new_messages[index])
            replacement["content"] = after
            new_messages[index] = replacement
        return new_messages

    # ------------------------------------------- ローカル（llama.cpp）の3点
    if local:
        hooks.targets.extend((llm.CHAT_TARGET, llm.TEMPLATE_TARGET, llm.POST_TARGET))

        @ctx.wrap(llm.CHAT_TARGET, required=False)
        def chat(orig, self, model, messages, format=None, *args, **kwargs):
            previous = begin_pass()
            try:
                if not previous:
                    messages = safely(
                        "chat", lambda: rewrite_messages(messages, "chat"), messages)
                return orig(self, model, messages, format, *args, **kwargs)
            finally:
                end_pass(previous)

        @ctx.wrap(llm.TEMPLATE_TARGET, required=False)
        def apply_chat_template(orig, self, model, messages, timeout=None,
                                *args, **kwargs):
            previous = begin_pass()
            try:
                if not previous:
                    messages = safely(
                        "template", lambda: rewrite_messages(messages, "template"),
                        messages)
                return orig(self, model, messages, timeout, *args, **kwargs)
            finally:
                end_pass(previous)

        @ctx.wrap(llm.POST_TARGET, required=False)
        def post_with_retry(orig, self, url, payload, timeout=None, *args, **kwargs):
            # ここだけ messages ではなく templating 済みの prompt 1本。
            previous = begin_pass()
            try:
                if not previous and isinstance(payload, dict):
                    prompt = payload.get("prompt")
                    if isinstance(prompt, str) and prompt:
                        result = safely(
                            "payload", lambda: rewrite_texts([prompt], "payload"), None)
                        if result and result[0] != prompt:
                            # 呼び出し元の dict は変えず、浅い写しを渡す。
                            payload = dict(payload)
                            payload["prompt"] = result[0]
                return orig(self, url, payload, timeout, *args, **kwargs)
            finally:
                end_pass(previous)

    # ------------------------------------------ クラウド（APIキー）の別名包み
    if not cloud:
        return hooks

    # 言語別のモジュールの送信関数も包む（英語表示では日本語用の送信関数が None のまま。GAME.md §2.12.3）。
    # ローカルの3点には言語によらず届いているので、クラウドの別名もそろえる。
    senders = llm.all_send_targets()
    hooks.targets.extend(target for target, _ns in senders)

    def rewrite_message_arg(site, args, kwargs):
        """呼び出しの (args, kwargs) の中の message を書き換える。

        並びが `send_request(manager_name, message, structure, ...)` でないプロバイダもありうるので、
        位置に決め打ちせず両方を見る。
        """
        if len(args) >= 2 and isinstance(args[1], list):
            replaced = rewrite_messages(args[1], site)
            if replaced is not args[1]:
                args = args[:1] + (replaced,) + args[2:]
        elif isinstance(kwargs.get("message"), list):
            replaced = rewrite_messages(kwargs["message"], site)
            if replaced is not kwargs["message"]:
                kwargs = dict(kwargs, message=replaced)
        return args, kwargs

    def hook_manager_send(target, ns):
        @ctx.wrap(target, required=False)
        def manager_send(orig, *args, **kwargs):
            # ローカル実行ではここでは触らない。
            # send_request は内部で別スレッドに降りるため印が届かず、
            # LlamaCppClient 側の3点と二重に当たる。
            if llm.is_local_runtime():
                return orig(*args, **kwargs)
            previous = begin_pass()
            try:
                if not previous:
                    site = llm.provider_of(orig) + ("_ns" if ns else "")
                    manager = args[0] if args and isinstance(args[0], str) else kwargs.get("manager_name")
                    manager = manager if isinstance(manager, str) else None
                    # 書き換えの集計（drift）は言語ごとに分ける。日本語の文を探す書き換えが英語の頼みで
                    # 当たらないのを、ゲームの更新での空振りと読まないため（日本語用の鍵は今までのまま）
                    lang = llm.target_language(target)
                    if manager is not None and lang not in (None, llm.BASE_PROMPT_LANGUAGE):
                        manager = "{}@{}".format(manager, lang)
                    pass_local.manager = manager
                    try:
                        args, kwargs = safely(
                            site, lambda: rewrite_message_arg(site, args, kwargs),
                            (args, kwargs))
                    finally:
                        pass_local.manager = None
                return orig(*args, **kwargs)
            finally:
                end_pass(previous)

    # 居る別名は今すぐ、まだ生えていない別名は見張って当てる。
    # 仕組みは `watch_aliases` に切り出してある（`213_` も同じ見張りを要る）。
    ns_of = dict(senders)
    llm.watch_aliases(ctx, [target for target, _ns in senders],
                  lambda target: hook_manager_send(target, ns_of[target]),
                  label=label, on_arm=on_arm)
    return hooks
