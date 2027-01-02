# -*- coding: utf-8 -*-
"""ローダの起動（`_boot`）・保留した対象の当て直し（`_deferred_loop`）・取り外し（`_unload`）の中身。

パッケージ（`__init__.py`）の一部。入口の `boot()` と `unload()`、状態（`_state`）は `__init__.py` に在る。
パッケージの名前は、差し替えた値が効くように `loader.<名前>` で引く。
"""
from __future__ import annotations

import os
import sys
import threading
import time
import uuid

import instantale_modloader as loader


# --------------------------------------------------------------------------
# 1回きりの処理の実行
# --------------------------------------------------------------------------
def _dispatch_ready() -> None:
    """この boot で積まれた on_ready を流す。

    Clock に載せるのは、`boot()` が注入したリモートスレッドの上で走っていて、
    ゲームの状態（Kivy のウィジェット、pygame の音）をそこから触れないため。
    `schedule_once` は次のフレーム＝メインスレッドで呼ばれる。
    """
    entries = loader._state["ready"]
    loader._state["ready"] = []
    loader._state["ready_dispatched"] = loader._state.get("generation")
    if not entries:
        return

    try:
        from kivy.clock import Clock
    except Exception:
        Clock = None      # ゲームの外（オフライン検証など）

    loader.log("on_ready: {} task(s){}".format(
        len(entries), "" if Clock else " (no kivy Clock; running inline)"))

    generation = loader._state.get("generation")
    for name, fn, delay in entries:
        # 既定引数で束縛する。
        # ループ変数のまま閉じ込めると、
        # Clock が呼ぶ頃には最後の1件を全員が指している。
        def call(_dt=None, name=name, fn=fn):
            pending = loader._pending_store()
            if loader._superseded(generation):
                # 待っている間に別の boot（注入し直し・遅れた当て直し）が走った。
                # 古い世代のコードは走らせない。新しい世代が積み直していなければ（MOD を切った・
                # 条件が外れた・外した）、印も外して次の boot で積めるようにする。
                if pending.get(name) == generation:
                    pending.pop(name, None)
                    loader._once_store().discard(name)
                loader.log("on_ready: {} from an earlier boot skipped (gen {})".format(name, generation))
                return
            if pending.get(name) == generation:
                pending.pop(name, None)
            try:
                fn()
                loader.log("on_ready: {} done".format(name))
            except BaseException:
                # ここは Clock（メインスレッド）の中なので、投げるとゲームが落ちる。
                loader.log_exc("on_ready failed: {}".format(name))

        if Clock is None:
            call()
            continue
        try:
            Clock.schedule_once(call, delay)
        except BaseException:
            # 載せられなかった＝一度も走っていない。
            # 印を外して、次の boot（再注入や遅延当て直し）で積み直せるようにする。
            # 印は「実行した」ではなく「実行したか、Clock に渡ってもう走る」の意。
            # ここで残すと、走らないまま二度と積まれない一件が生まれる。
            loader._once_store().discard(name)
            loader._pending_store().pop(name, None)
            loader.log_exc("on_ready: could not schedule {} (will retry next boot)".format(name))

def _settle_unused_local(out_dir: str, pending: list) -> list:
    """ローカル（llama.cpp）専用の保留を、クラウドと分かった時点で降ろす。

    ゲームは選ばれたプロバイダの送信モジュールを**1つだけ** import する（GAME.md
    §2.12）。
    クラウドなら `llama_cpp_runtime_completion` は一生 import されないので、
    待ち続けても当たらない。
    それでも `deferred` に居座ると GUI は「段階適用の途中」と言い続け、
    注入のたびに無駄な見張りが立つ。

    戻り値は**待ち続けるべきモジュール**の並び。
    降ろすのは「クラウドと分かった」ときだけで、
    起動直後（プロバイダ未確定）は何もしない。`is_cloud_runtime()` は
    `is_local_runtime()` の否定ではなく、どちらも False の時間帯がある。
    そこで決めつけると、ローカル実行の保留まで降ろしてしまう。
    """
    from . import llm as _llm
    from . import patch_registry as _registry

    local = [name for name in pending if name in _llm.LOCAL_ONLY_MODULES]
    if not local or not _llm.is_cloud_runtime():
        return pending
    providers = [name[len(_llm.REQUEST_MODULE_PREFIX):]
                 for name in _llm.request_modules()
                 if name != _llm.LOCAL_REQUEST_MODULE] or ["cloud"]
    moved = _registry.settle_deferred(local, "not used with " + "/".join(providers))
    loader.log("deferred: {} in use; {} hook(s) for {} will not be waited for "
        "(that path is not taken in this run)".format(
            "/".join(providers), moved, ", ".join(local)))
    # 台帳が変わったので書き直す。
    # GUI は status.json しか見ていないので、
    # ここで書かないと「途中」のまま残る（それがこの関数を足した動機）。
    loader.write_status(out_dir)
    return [name for name in pending if name not in local]


def _owner_modules(owners) -> list[str]:
    """持ち主待ちの対象が属するモジュール名。台帳の `detail` と同じ形。

    `patch._pending_owners` が持っているのは**対象**（`pkg.mod:Cls.method`）だが、
    台帳へ積むときの `detail` は**モジュール名**で、
    `patch_registry.settle_deferred()` もモジュール名で引く。
    ここを `"__main__"` 決め打ちにすると、`_defer_if_still_loading` が
    実行途中と見て降ろした `scripts.llm.embedding` のような保留が
    見張りの終了後も `deferred` のまま status.json に残る。
    """
    from . import patch as _patch
    names = []
    for target in owners:
        try:
            mod_name, _qual = _patch.split_target(target)
        except Exception:
            continue        # 積むときに通っている以上ここへは来ないが、念のため
        if mod_name not in names:
            names.append(mod_name)
    return sorted(names)


def _deferred_loop(out_dir: str, generation: str, pending: list,
                   owners: list = ()) -> None:
    from . import patch as _patch
    from . import patch_registry as _registry
    owners = list(owners)
    deadline = time.monotonic() + loader.DEFERRED_TIMEOUT
    while True:
        if deadline is not None and time.monotonic() >= deadline:
            # 起動の段階適用の分は諦める。画面を開くまで来ない分（`ON_DEMAND_MODULES`）だけで見張り続ける。
            late = [n for n in pending
                    if sys.modules.get(n) is None and n not in loader.ON_DEMAND_MODULES]
            if owners:
                # 持ち主待ちも同じ理由で降ろす。台帳を引く鍵はモジュール名（`_owner_modules`）。
                late = late + [n for n in _owner_modules(owners) if n not in late]
            if late:
                loader.log("deferred: gave up after {:.0f}s; still not resolvable: {}".format(
                    loader.DEFERRED_TIMEOUT, ", ".join(late)), level="WARN")
                # 見張りが降りた以上、もう当たらない。
                # `deferred` のまま残すと「まだ待っている」と読めてしまうので、
                # 諦めたことを台帳に書いて status.json へ流す。
                if _registry.settle_deferred(late, "gave up after {:.0f}s".format(loader.DEFERRED_TIMEOUT)):
                    loader.write_status(out_dir)
            pending = [n for n in pending if n in loader.ON_DEMAND_MODULES]
            owners = []
            deadline = None
            if not pending:
                return
        time.sleep(loader.DEFERRED_POLL)
        if loader._superseded(generation):
            return
        # プロバイダが決まるのは最初の
        # LLM リクエスト＝この見張りが立った後のことがある。
        # だから arm のときだけでなく、毎回見る。
        pending = _settle_unused_local(out_dir, pending)
        if not pending and not owners:
            return
        arrived = [name for name in pending if sys.modules.get(name) is not None]
        # 持ち主待ちは `sys.modules` では分からない。
        # `__main__` は最初から居るので、実際に引けるかで見る。
        ready = _patch.owners_ready() if owners else []
        if not arrived and not ready:
            continue
        # 1つでも来たら当て直す。
        # 全部揃うのを待つと、片方が永久に来ない場合（エリアを生成しなければ
        # save_area_json は載らない）に全部が道連れになる。
        # 当て直した後は残りの保留に対して新しい見張りが立つ。
        #
        # **対象は数だけ書く。**
        # 名前を並べると1行が 4,874 文字になる（実測。
        # `__main__` のクラスが揃った瞬間に 115 件が同時に来る）。
        # 読むのは「何を待っていたか」ではなく「当て直しが走ったか」なので、
        # ここは件数で足りる。対象ごとの1行は `defer wrap ...` として
        # 保留にした時点で既に出ている。
        note = list(arrived)
        if ready:
            note.append("{} target(s) whose owner appeared".format(len(ready)))
        # 錠を取ってから、用済みかをもう一度確かめる。
        # 待っている間に手で注入し直されていたら、その boot が当て直しを済ませている。
        with loader._boot_lock():
            if loader._superseded(generation):
                return
            loader.log("deferred: {} arrived; re-applying mods".format(", ".join(note)))
            loader._state["deferred_boots"] += 1
            try:
                loader.boot(out_dir)
            except BaseException:
                # ここで投げるとゲーム側のスレッドを道連れにするので、
                # 記録だけして降りる。
                loader.log_exc("deferred re-apply failed")
        return


def _arm_deferred(out_dir: str, generation: str) -> None:
    """未 import のモジュール宛てのフックがあれば、現れるまで見張る。

    ゲームは `llama_cpp_runtime_completion` と `scripts.llm.llm_manager` を最初の
    LLM リクエストまで import しない。
    `watcher.py` は「インタプリタ初期化」と「ウィンドウ表示」で注入するが、
    その時点ではまだどちらも載っていないので、
    プロンプト関係の mod（DEDUP / COMPACT
    / 計測）が1つも設置されないままプレイが進むことになる。

    そこで、モジュールが現れた時点で mod を当て直す。
    当て直しは手作業での再注入と同じ経路で、
    世代管理（patch.py）が前の層を置き換えるので重ならない。
    """
    from . import patch as _patch
    from . import patch_registry as _registry
    # 見張りを立てる前に、待っても無駄と分かっているものを降ろす。
    # 当て直しの boot はプロバイダが決まった後に走るので、
    # この時点で片付くことが多い。
    pending = _settle_unused_local(out_dir, _patch.pending_modules())
    # 「持ち主のクラスがまだ生えていない」も同じ見張りで待つ（`patch._pending_owners`）。
    # ゲームは `__main__` を上から組み立てていくので、
    # インタプリタ初期化の時点では `World` も `InstantaleApp` もまだ無い。
    owners = _patch.pending_owners()
    if not pending and not owners:
        return
    waiting = pending + (["__main__ の組み立て"] if owners else [])
    if loader._state["deferred_boots"] >= loader.MAX_DEFERRED_BOOTS:
        loader.log("deferred: already re-applied {} time(s); not watching again for {}".format(
            loader._state["deferred_boots"], ", ".join(waiting)), level="WARN")
        settle = pending + [n for n in _owner_modules(owners) if n not in pending]
        if _registry.settle_deferred(settle, "re-apply limit reached"):
            loader.write_status(out_dir)
        return
    loader.log("deferred: waiting for {} (checking every {:.0f}s)".format(
        ", ".join(waiting), loader.DEFERRED_POLL))
    threading.Thread(target=loader._deferred_loop,
                     args=(out_dir, generation, pending, owners),
                     name="instantale_modloader.deferred", daemon=True).start()

def _window_owners() -> set:
    """期間・値段・戦闘・装備・能力値・戦闘効果・品の見せる絵の窓口に登録している持ち主の和。

    `_forget_unapplied` と `_unload` が同じ集め方をするので1か所にまとめた（窓口を足したらここだけ直す）。
    import は呼んだ時の世代のモジュールを読む（`on_forget` の片付けをこの世代の durations に繋ぐため）。
    """
    from . import durations as _durations
    from . import prices as _prices
    from . import combat as _combat
    from . import equipment as _equipment
    from . import abilities as _abilities
    from . import battle_effects as _battle_effects
    from . import items as _items
    from . import item_use as _item_use
    base, layers = _prices.item_price_sources()
    _inn_answer, inn_layers = _prices.inn_price_sources()
    return (set(_durations.owners()) | {base} | set(layers) | set(inn_layers)
            | set(_combat.owners()) | set(_equipment.owners()) | set(_abilities.owners())
            | set(_battle_effects.owners()) | set(_items.shown_image_owners()) | set(_item_use.owners()))


def _forget_unapplied(results: dict, manifests: dict) -> list[str]:
    """今回 "ok" にならなかった MOD が置いた期間・日数の望み・値段・装備の窓口を外す。外した持ち主を返す。

    登録簿（`durations` / `prices` / `combat` / `equipment`）は sys に在って注入をまたぐ。
    切った MOD や今回 apply に失敗した MOD の旧い関数が残ると、
    関所がそれに聞き続ける（古いモジュールの設定値を握ったまま）。
    持ち主はフォルダ名（MOD が `ctx.mod_dir` から名乗る）。
    登録簿に居るが今は無い名前（消した・改名した MOD）も外す。
    """
    from . import durations as _durations
    # `on_forget` の片付けを、この世代の durations に登録させる（`_window_owners` が各窓口を import する）。
    # durations は注入のたびに読み直されるので、prices がまだ読まれていない世代では
    # 値段の片付けが繋がっていない。combat と equipment も同じ。
    ok = {name for name, verdict in results.items() if verdict == "ok"}
    # ローダの部品が置いた登録（`loader:` で始まる名前）は MOD ではないので外さない。
    owners = {owner for owner in set(manifests) | _window_owners() if not str(owner).startswith("loader:")}
    gone = []
    for owner in sorted(owners - ok - {""}):
        if _durations.forget(owner, write=loader.log):
            gone.append(owner)
    return gone


def _forget_stale_showdown(generation) -> bool:
    """対決の部品（`showdown`）を今の世代で使う MOD が無ければ、敵の率の登録を外す。外したら True。

    持ち主の名前が `loader:` で始まるので `_forget_unapplied` は外さない。残すと、前の世代の処理が答え続ける。
    部品は `sys` の入れ物から見る（使う MOD が無い世代で import しないため）。
    """
    window = getattr(sys, "_instantale_showdown", None)
    tools = window.get("tools") if isinstance(window, dict) else None
    if tools is None or getattr(tools, "generation", None) == generation:
        return False
    from . import combat as _combat
    window["tools"] = None
    return bool(_combat.forget("loader:showdown", write=loader.log))


def _rebind_cloud_resources() -> None:
    """クラウドの SDK の資源に、クライアントの今の送りの手を掴み直させる（`llm.rebind_cloud_resources`）。

    注入の終わり（前の世代の層を剥がした後）とローダを外した後に呼ぶ。
    呼ばないと、資源が作られた時の世代の包みが、ゲームを閉じるまで使われ続ける。
    """
    try:
        from . import llm as _llm
        count = _llm.rebind_cloud_resources()
        if count:
            loader.log("rebound {} cloud SDK call(s) to the current hooks".format(count))
    except BaseException:
        loader.log_exc("cannot rebind the cloud SDK resources")


def _install_outer_windows(ctx) -> list[str]:
    """外側に立てる窓口（`quest_generation` / `quest_ends`（終わりと放棄） / `text_filters` / `saving` / `shopping` /
    `items` / `arrivals` の第一声 / `llm.on_request` / `choices` の一覧の種類）の包みを立てる。立てた窓口を返す。

    `boot()` が全 MOD の適用と保存の関所の立て直しの後に呼ぶ。MOD の適用の間は包まない（`gates.defer_outermost`）。
    最初に登録した MOD の位置に立てると、その後に適用した MOD の直の包み（`306_` の本文・`125_` の依頼の終わり・probe）と、
    MOD が立てるローダの関所（最初の注入の `modnpc` の保存の関所は 336 の適用の時）より内側になり、
    保存の間だけ素の値へ戻す処理が `modnpc` の写しの後に走る。外側に立てれば、注入の何回目でも並びが同じになる。
    登録する MOD が無くても立てる（素通しする）。
    """
    from . import arrivals as _arrivals
    from . import choices as _choices
    from . import gates as _gates_mod
    from . import items as _items
    from . import llm as _llm
    from . import patch_registry as _registry
    from . import quest_ends as _quest_ends
    from . import quest_generation as _quest_generation
    from . import saving as _saving
    from . import shopping as _shopping
    from . import text_filters as _text_filters
    _gates_mod.defer_outermost(False)
    done = []
    # 送り口の窓口（`llm.on_request`）は全 MOD の層より外側。`watch_aliases` の包み直しは登録の順なので、
    # ここで立てれば作り直しの後も外側に残る。一覧の種類の印（`choices.install_listing`）は前後の処理が無いので
    # 層の位置は答えに効かないが、boot の1か所にまとめるためここで立てる。
    for name, install in (("quest_generation", _quest_generation.install), ("quest_ends", _quest_ends.install),
                          ("quest_ends.retire", _quest_ends.install_retire),
                          ("text_filters", _text_filters.install), ("saving", _saving.install),
                          ("shopping", _shopping.install), ("items", _items.install),
                          ("arrivals.opening", _arrivals.install_opening),
                          ("llm.on_request", _llm.install_requests),
                          ("choices.listing", _choices.install_listing)):
        _registry.begin_mod("(loader)")
        try:
            install(ctx, loader.log)
            done.append(name)
        except BaseException:
            loader.log_exc("cannot install the {} window".format(name))
        finally:
            _registry.end_mod()
    return done


def _keep_save_gates(ctx) -> list[str]:
    """前の世代で立っていて、今の世代でどの MOD も立てなかった保存の関所を立て直す。立て直した部品を返す。

    `modnpc` / `modfacility` / `prices` の関所は、使う MOD を全部切った世代でも残す
    （世界に置いた持ち物は残るので。`patch._KEEP_ACROSS_GENERATIONS`）。
    `drop_stale_layers` はその層を剥がさないが、今の世代の別の MOD が同じ関数
    （`save_game` など）を包むと、`wrap` が前の世代の層をまとめて剥がすので関所も消える。
    ローダが今の世代の層として立て直せば、誰に包まれても剥がれない。
    中身は前の世代で残していた層と同じ（同じ部品の `install`）。

    `boot()` は MOD の適用の**前**に呼ぶ。適用の後だと、最初に `save_game` を包む MOD（`129_`）から
    関所を立てる MOD（`336_` / `330_`）までの約1秒、関所の無い時間ができ、その間の保存に
    MOD の人物・施設が混ざりえた（遅れて当て直す boot はメインスレッドの外で走る）。
    立て直した後に MOD が呼ぶ `install` は、同じ世代なので何もしない（関所は1つのまま）。
    適用の後にもう一度呼ぶのは念のため（その時点では何もしない）。
    """
    from . import modfacility as _modfacility
    from . import modnpc as _modnpc
    from . import patch as _patch
    from . import patch_registry as _registry
    from . import prices as _prices
    generation = loader._state.get("generation")
    rebuilt = []
    # 並びは同梱の適用順で関所を立てる順（129 の prices → 336 の modnpc → 330 の modfacility）。
    for name, done, install in (("prices", _prices.item_gate, _prices.install),
                                ("modnpc", _modnpc.installed, _modnpc.install),
                                ("modfacility", _modfacility.installed, _modfacility.install)):
        try:
            record = done()
            if record is None or record.get("generation") == generation:
                continue
            _registry.begin_mod("(loader)")
            try:
                # 書き手は中継にする（関所の行は、その世代で `install` を呼んだ MOD のログへ）。
                install(ctx, write=_patch.gate_writer(name, loader.log))
            finally:
                _registry.end_mod()
            rebuilt.append(name)
        except BaseException:
            loader.log_exc("cannot keep the save gate of {}".format(name))
    if rebuilt:
        loader.log_unrepeated("raised the save gate(s) of the earlier boot again: {}".format(", ".join(rebuilt)))
    return rebuilt


def _boot(out_dir: str) -> dict:
    loader._state["out_dir"] = out_dir
    loader._state["log_path"] = os.path.join(out_dir, "modloader.log")
    loader._state["boot_count"] += 1
    loader._roll_logged_lines()

    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception:
        pass

    # 今回の注入に固有の ID を振る。
    # 同じプロセスに2回目以降の注入をしたとき、
    # patch.py がこの
    # ID を見て「前回の注入が残したラッパ」と「今回自分が付けたラッパ」を区別する。
    # これが無いと、注入のたびにラッパが入れ子で積み上がってしまう。
    generation = uuid.uuid4().hex[:12]
    # MOD が登録し直すまで、1つ前の世代の登録を引き継ぐ（`graced`）。世代を切り替える前に決める。
    loader._begin_grace(loader._state.get("generation"))
    loader._state["generation"] = generation
    loader._state.setdefault("generations", []).append(generation)
    from . import patch as _patch
    _patch.set_generation(generation)

    loader.log("=" * 70)
    loader.log("instantale_modloader {} (API {}) boot #{} gen={} (pid {})".format(
        loader.__version__, loader.API, loader._state["boot_count"], generation, os.getpid()))
    loader.log("python {} | {} modules loaded".format(sys.version.split()[0], len(sys.modules)))

    runtime_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ctx = loader.ModContext(out_dir, runtime_dir)
    # 場所は毎回ログに出す。
    # out/ を消してくださいと頼めるのは、永続データがそこに無いと言い切れるときだけなので、
    # どこを使っているかを残す。
    loader._state["state_dir"] = ctx.state_dir
    loader.log("out {} | state {}".format(out_dir, ctx.state_dir))

    from . import config as _config
    from . import patch_registry as _registry

    # ゲームが送り口を作り直したら、MOD とローダの包みを当て直す（llm.py の `REBUILD_TARGET`）。
    # MOD の適用より前に据える。MOD が `set_ai_models` を包むと前の世代の層が剥がれるので、後に据えると
    # そこから据わるまでの間の作り直しを見逃した（遅れて当て直す boot の最中に「開始する」を押した実機）。
    try:
        from . import llm as _llm
        _registry.begin_mod("(loader)")
        try:
            _llm.install_rebuild_hook(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the sender rebuild hook")

    results: dict[str, str] = {}
    settings: dict[str, dict] = {}
    loader._state["ready"] = []      # 前回の boot で流し残した分は持ち越さない
    loader._state.pop("ready_dispatched", None)     # この boot の分はまだ流していない（`on_ready`）
    # `ctx.config` はここを読む。
    # apply() が始まる前に**この boot のもの**に差し替えておくこと（同じ辞書を持たせるので、以降は
    # settings に足すだけで見える）。
    # 前回の boot の値を残すと、設定を宣言しなくなった mod に古い値が見え続ける。
    loader._state["settings"] = settings

    try:
        found = loader.discover()
    except BaseException:
        # ここで投げるとブートストラップまで抜けて、ローダごと動かない。
        # 空の構成で続ける（status.json と見張りは立つ）。
        loader.log_exc("discover failed; no mod is applied in this boot")
        found = {"mods_dir": loader._mods_dir(), "dirs": {}, "local": set(), "order": [],
                 "manifests": {}, "notes": [],
                 "problems": ["MOD の一覧を作れませんでした（modloader.log を参照）"]}
    mods_dir = found["mods_dir"]
    dirs = found.get("dirs") or {}
    manifests = found["manifests"]
    names = found["order"]
    from . import gates as _gates
    loader._state["manifests"] = manifests
    loader._state["problems"] = found["problems"]

    # 宣言と実体のずれは先に出す。
    # この後に mod ごとのログが数十行流れるので、後ろに回すと埋もれる。
    for line in found["problems"]:
        loader.log(line, level="WARN")
    # 知らせ（手元用の順序ファイルを使っている、など）は WARN にしない。
    # 直すべきずれではないが、**何で動いているかは必ず残す**。
    for line in found.get("notes", []):
        loader.log(line)

    if not os.path.isdir(mods_dir):
        loader.log("no mods dir at {}".format(mods_dir), level="WARN")
    else:
        # 選んだ設定値。
        # 全 mod ぶんまとめて1回読む。
        chosen = _config.load_store(runtime_dir)
        loader.log("{} mod(s) in {}".format(len(names), mods_dir))
        # `local/` から読んだものは在り処ごと残す。
        # 配布物には無いフォルダなので、ログだけ見て構成を追えるようにしておく。
        from_local = [n for n in names if n in (found.get("local") or set())]
        if from_local:
            loader.log("{} of them from {}: {}".format(
                len(from_local), loader._local_mods_dir(mods_dir), ", ".join(from_local)))
        # 前の世代の保存の関所を、MOD が `save_game` を包み始める前に今の世代で立て直す。
        try:
            _keep_save_gates(ctx)
        except BaseException:
            loader.log_exc("cannot keep the save gates")
        # 新しい主人公を始めたときに前の周回の控えを退避する関所（loads.NEW_GAME）。登録する MOD が無くても立てる。
        try:
            loader._declare_save_dirs(manifests)
            from . import loads as _loads
            _registry.begin_mod("(loader)")
            try:
                _loads.install(ctx, _loads.NEW_GAME, loader.log)
                _loads.install_new_player(ctx, loader.log)
                # 新しい主人公の世界に、主人公と関わった記録が初めから入っていたらログに出す（書き換えない）。
                from . import npcs as _npcs
                _npcs.install_trace_notice(ctx, loader.log)
            finally:
                _registry.end_mod()
        except BaseException:
            loader.log_exc("cannot install the new game gate")
        # 外側に立てる窓口（並びは _install_outer_windows）は、適用の間は包まない。
        # 全 MOD の適用の後に、下の `_install_outer_windows` がローダの ctx で外側に立てる（gates.defer_outermost）。
        _gates.defer_outermost(True)
        for fname in names:
            manifest = manifests[fname]

            # ローダ API の可否を**コードを読み込む前に**判定する。
            # 名乗りが JSON にあるからここで撥ねられる。
            # 扱えない mod を import してから AttributeError で落ちるのに比べ、
            # 画面に読める形で止まる。
            verdict, reason = loader.api_status(manifest)
            if verdict:
                loader.log("{}: {}".format(fname, reason), level="WARN")
                results[fname] = verdict
                continue

            # 在り処は `dirs` が持つ（`runtime/mods` か `local/`）。
            # ここで `mods_dir` を決め打つと、`local/` の mod だけ入口が見つからない。
            path = os.path.join(dirs.get(fname, mods_dir), fname,
                                manifest["entry"])

            # 読み込みでも apply() でも、失敗したらログに残して次の mod へ進む。
            # 1つの mod が壊れているせいで残り全部が動かないのを防ぐため。
            if not os.path.isfile(path):
                loader.log("{}: entry {!r} not found".format(fname, manifest["entry"]),
                    level="WARN")
                results[fname] = "no-entry"
                continue
            try:
                module = loader._load_mod_file(path, fname)
            except BaseException:
                loader.log_exc("load failed: {}".format(fname))
                results[fname] = "load-error"
                continue

            apply_fn = getattr(module, "apply", None)
            if apply_fn is None:
                loader.log("{} has no apply(), skipped".format(fname), level="WARN")
                results[fname] = "no-apply"
                continue

            # この mod の区切りで何か書いたか（`applied:` を省けるかの判定）。
            written_at_start = loader._state.get("lines_written", 0)

            # 設定は**読み込んだ後・apply() の前**に書き込む。
            # apply() の中で作られる入れ子の関数は定数をモジュールのグローバルとして読むので、
            # この順なら mod のコードに手を入れずに値が効く（config.py）。
            if manifest["settings"]:
                try:
                    settings[fname] = _config.apply_to_module(
                        module, manifest["settings"], chosen.get(fname))
                except BaseException:
                    # 設定の適用で落ちても mod は動かす。
                    # 既定値のままになるだけ。
                    loader.log_exc("settings failed: {}".format(fname))

            # 台帳とコンテキストに「今どの mod を実行中か」を教える。
            # patch.py はこれを見てパッチの帰属を決め、
            # ctx.on_ready は既定のキーに使う。
            # apply が例外で抜けても必ず戻すこと（finally）。
            # 戻し忘れると、次に記録されたパッチが前の mod のものとして残る。
            _registry.begin_mod(fname)
            ctx._mod = fname
            ctx._mod_root = dirs.get(fname, mods_dir)
            try:
                apply_fn(ctx)
            except BaseException:
                loader.log_exc("apply failed: {}".format(fname))
                results[fname] = "apply-error"
                continue
            finally:
                _registry.end_mod()
                ctx._mod = None
                ctx._mod_root = None
            # 前の boot と同じで、この mod が今回1行も書いていなければ省く。
            # 何か書いたなら、その行がどの mod のものかを読めるよう必ず書く。
            if loader._state.get("lines_written", 0) != written_at_start:
                loader._state.setdefault("logged_now", set()).add("applied: {}".format(fname))
                loader.log("applied: {}".format(fname))
            else:
                loader.log_unrepeated("applied: {}".format(fname))
            results[fname] = "ok"

    _gates.defer_outermost(False)
    loader._state["mods"] = results
    loader._state["settings"] = settings
    loader._state["booted"] = True

    # 今回当て直されなかった前の世代のフックと、登録簿に残った前の世代の関数を片付ける。
    # 「切ったのに効いている」を残さない（`config.debug_mode` の「切り替えが効くのは
    # 次の注入から」もこれで成り立つ）。
    # 剥がす前に、残すはずの保存の関所を今の世代で立て直す（別の MOD の包みが剥がしていることがある）。
    try:
        _keep_save_gates(ctx)
    except BaseException:
        loader.log_exc("cannot keep the save gates")
    # 窓口の4つを、全 MOD の層とローダの保存の関所より外側に1枚ずつ立てる（TECH.md §3.3.21）。
    _install_outer_windows(ctx)
    # タイトル画面の右上の版の1行（title_version.py。v1.21.0 までは `126_ui_title_version`）。
    # 飾りは `on_ready` で流れるので、MOD の前後どちらで積んでも並びは `order` で決まる。
    try:
        from . import title_version as _title_version
        _registry.begin_mod("(loader)")
        try:
            _title_version.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the title version")
    # 作業スレッドが死んだときに待機のまま止めない（stalls.py）。MOD の層より後に当てる。
    try:
        from . import stalls as _stalls
        _registry.begin_mod("(loader)")
        try:
            _stalls.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the stall guard")
    # フル GC でゲームが止まる時間を縮める（gctuning.py）。
    try:
        from . import gctuning as _gctuning
        _registry.begin_mod("(loader)")
        try:
            _gctuning.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the gc tuning")
    # 戦闘の効果（battle_effects.py）。MOD の層より後、能力値の窓口より前に当てる（`319_` が差し替えた後の
    # ダメージに足し、能力値の補正はその内側で見える）。答える MOD が居なくても包む（効果が空なら何もしない）。
    try:
        from . import battle_effects as _battle_effects
        _registry.begin_mod("(loader)")
        try:
            _battle_effects.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the battle effects")
    # 能力値の補正を、ゲームが読む場面の間だけ足して見せる（abilities.py）。MOD の層より後に当てる
    # （MOD が自分の包みの中で読む攻撃力・能力値にも補正が乗る）。
    try:
        from . import abilities as _abilities
        _registry.begin_mod("(loader)")
        try:
            _abilities.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        loader.log_exc("cannot install the ability bonuses")
    # 全部の MOD とローダの部品が登録し直した。前の世代の登録の引き継ぎをここで終える
    # （登録し直さなかった持ち主は、ここから呼ばれない）。
    loader._end_grace(generation)
    try:
        _patch.drop_stale_layers()
    except BaseException:
        loader.log_exc("cannot drop the stale patch layers")
    _rebind_cloud_resources()
    # ゲームの更新で MOD が効かなくなったのを、遊んでいる間に見つける（drift.py）。
    # 包みの控え（`patch.placements()`）が揃った後に立てる。
    try:
        from . import drift as _drift
        _drift.start(ctx, out_dir)
    except BaseException:
        loader.log_exc("cannot start the drift watch")
    try:
        _forget_unapplied(results, manifests)
    except BaseException:
        loader.log_exc("cannot forget the durations of the mods not applied")
    try:
        _forget_stale_showdown(generation)
    except BaseException:
        loader.log_exc("cannot forget the showdown of the earlier injection")
    try:
        # 左下の MOD 用のボタンの一覧から、今回適用されなかった MOD の行を外す（1つも無ければボタンごと外す）
        from . import hudicons as _hudicons
        _hudicons.settle()
    except BaseException:
        loader.log_exc("cannot settle the hud icons")
    try:
        # 当て直しの途中に来た選択肢の組み直しには、まだ登録し直していない MOD のボタンが無い。揃ったので組み直させる
        from . import choices as _choices
        _choices.settle(ctx)
    except BaseException:
        loader.log_exc("cannot settle the choices")

    ok = sum(1 for v in results.values() if v == "ok")
    loader.log("-" * 70)
    loader.log("boot complete: {}/{} mod(s) applied".format(ok, len(results)))

    # 適用に失敗した mod を先に名指しする。
    # トレースバックは上に出ているが、
    # 何本読み込んだか分からないログの中では埋もれるため。
    broken = {f: v for f, v in results.items() if v != "ok"}
    if broken:
        loader.log("{} mod(s) not applied:".format(len(broken)), level="WARN")
        for fname in sorted(broken):
            loader.log("  {} [{}]".format(fname, broken[fname]), level="WARN")

    # どの mod がどこへ当てたか、重なりはどこか、解決できなかった対象は何か。
    # ゲーム更新で関数が消えた場合はここの UNRESOLVED に出る。
    # 重なりの節の各行（`対象 <- MOD, ...`）は前の boot と同じなら書かない（`log_unrepeated`）。
    # 遅れて当て直す boot では大半が同じ行だった（実測。180行ほどのうち9割以上）。
    # 今の全体は `status.json` の `patches.conflicts` にある。
    # 見出しと、保留・見送り・UNRESOLVED の節は毎回書く。
    # 画面を開くまで来ないモジュール宛ての保留は、報告と status.json の前に分けておく（`ON_DEMAND_MODULES`）。
    _registry.mark_on_demand(loader.ON_DEMAND_MODULES)
    section = None
    for line in _registry.format_report():
        if not line.startswith("  "):
            section = line.split(" ", 1)[0]
            loader.log(line)
        elif section == "overlapping":
            loader.log_unrepeated(line)
        else:
            loader.log(line)
    if loader._state.get("replaced_own"):
        loader.log("replaced {} patch layer(s) left by the earlier boot(s) of this injection".format(
            loader._state["replaced_own"]))
    if loader._state.get("repeats"):
        loader.log("{} line(s) same as an earlier boot of this injection were not repeated "
            "(wrapped / replacing / rebound / setting / applied / overlapping / mod info)"
            .format(loader._state["repeats"]))
    loader.log("-" * 70)

    # ここまでの結果をファイルへ落とす。
    # GUI はこれを読んで「何本入ったか・何が失敗したか」を出す（動いているプロセスへ問い合わせる経路が無いため）。
    loader.write_status(out_dir)

    # 1回きりの処理を流す。
    # mod の適用が全部済んでから（適用中に Clock が回り始めると、
    # まだ当たっていないパッチを前提にした処理が走りうる）。
    _dispatch_ready()

    # まだ import されていないモジュール宛てのフックがあれば、現れるまで見張る。
    # mod の適用が全部終わってから立てること（適用中に当て直しが走らないように）。
    _arm_deferred(out_dir, generation)
    return dict(results)

#: `unload` が、NPC を降ろしてパッチを剥がすのをメインスレッドで待つ上限（秒）。
UNLOAD_WAIT = 10.0

#: `unload` がメインスレッドの手が空くのを待つ上限（秒）。超えたら何も剥がさずに諦める。
UNLOAD_GIVE_UP = 300.0


def _main_loop_state():
    """メインループの様子。`(回っているか, 人が読む説明)`。

    Kivy の `EventLoop.mainloop` は `not quit and status == 'started'` の間だけ回る（Kivy 2.3.0 の
    `kivy/base.py`）。回っていて手が空かないなら、メインスレッドは Clock の1つの呼び出しの中で
    処理を続けている（止まってはいない）。そのときはメインスレッドが今いる関数を添える。
    """
    main = threading.main_thread()
    if not main.is_alive():
        return False, "the main thread has ended"
    try:
        from kivy.base import EventLoop
        status = getattr(EventLoop, "status", None)
        if getattr(EventLoop, "quit", False) or status != "started":
            return False, "the kivy event loop is not running (status {!r})".format(status)
    except BaseException:
        pass
    frame = sys._current_frames().get(main.ident)
    if frame is None:
        return True, "the main thread is busy"
    return True, "the main thread is busy in {} ({}:{})".format(
        frame.f_code.co_name, os.path.basename(frame.f_code.co_filename), frame.f_lineno)


def _run_on_main_thread(fn, timeout: float, give_up: float | None = None):
    """`fn()` をメインスレッド（Kivy の Clock）で走らせ、終わるまで待つ。`(走ったか, 戻り値)` を返す。

    注入のリモートスレッドからゲームの状態を書き換えると、メインスレッドが
    同じ辞書を反復している最中に "dictionary changed size" が起こりうる（TECH.md §6.2）。
    Clock が無い（ゲームの外）・既にメインスレッドに居るときは、この場で走らせる。

    待ちが長いときは、`timeout` 秒ごとにメインループの様子を見る（`_main_loop_state`）。
    回っていれば、メインスレッドは別の処理の中に居て、終われば Clock がこの仕事を取る。
    そのときはこの場で走らせない（メインスレッドと同時に世界を書き換えることになる）。
    前は `timeout` 秒で「止まっている」とみなしてこの場で走らせていたが、手が空かないだけなのか、
    本当に止まっているのかを見分けていなかった。
    メインループが止まっていたら（ゲームが終わる途中）、Clock はもう回らないので走らせずに諦める。
    `give_up` 秒（既定 `timeout` の 30 倍）待っても取られなければ諦める。諦めたら、後から Clock が呼んでも走らない。
    """
    claim = threading.Lock()
    done = threading.Event()
    box: dict = {}

    def run(_dt=None):
        if not claim.acquire(False):
            return
        try:
            box["ran"] = True
            box["result"] = fn()
        except BaseException:
            # Clock の中で投げるとゲームが落ちる。
            loader.log_exc("the job on the main thread failed")
        finally:
            done.set()

    clock = None
    if threading.current_thread() is not threading.main_thread():
        try:
            from kivy.clock import Clock as clock
            clock.schedule_once(run, 0)
        except BaseException:
            clock = None
    if clock is None:
        run()
        return bool(box.get("ran")), box.get("result")
    limit = give_up if give_up is not None else timeout * 30
    waited = 0.0
    while not done.wait(timeout):
        waited += timeout
        running, why = loader._main_loop_state()
        if running and waited < limit:
            loader.log("the main thread has not taken the job in {:.0f}s; waiting ({})".format(
                waited, why), level="WARN")
            continue
        if claim.acquire(False):
            # まだ誰も取っていない。後から Clock が呼んでも走らないよう、ここで取って捨てる。
            loader.log("gave up the job after {:.0f}s without running it ({})".format(waited, why),
                level="ERROR")
            return False, None
        done.wait()   # ちょうど Clock の側が取って走っている。終わるのを待つ
        break
    return bool(box.get("ran")), box.get("result")


def _unload(out_dir: str | None) -> dict:
    # 注入し直して呼ばれるので、
    # このモジュールは読み込み直された直後＝out_dir を知らない状態で入ってくる。
    # ログの行き先を先に決める（記録が残らないと、
    # 剥がしたのか失敗したのかが後から分からない）。
    if out_dir:
        loader._state["out_dir"] = out_dir
        loader._state["log_path"] = os.path.join(out_dir, "modloader.log")

    from . import patch as _patch
    loader.log("=" * 70)
    loader.log("unload: reverting patches (gen={})".format(loader._state.get("generation")))

    def take_down():
        # パッチを剥がす前に MOD の NPC と施設を世界から降ろす。
        # 剥がした後だと保存の関所が無くなり、名簿や街に残った `mod:` の id が
        # 次の保存でセーブ（施設は世界の骨格にも）に焼かれる（`modnpc` / `modfacility` の約束はそこが守っている）。
        # どちらもゲームの状態を書き換えるので、メインスレッドで続けて行う
        # （間に保存が挟まらない）。
        try:
            from . import modnpc as _modnpc
            if _modnpc.registry():
                from . import ui as _ui
                _modnpc.purge(_ui.find_app())
        except Exception:
            loader.log_exc("unload: cannot take the mod npcs off the world")
        try:
            from . import modfacility as _modfacility
            if _modfacility.registry():
                from . import ui as _ui
                _modfacility.purge(_ui.find_app())
        except Exception:
            loader.log_exc("unload: cannot take the mod facilities off the towns")
        try:
            # 左下の MOD 用のボタンを外し、ゲームの4つのアイコンを元の位置へ戻す
            from . import hudicons as _hudicons
            _hudicons.remove_all()
        except Exception:
            loader.log_exc("unload: cannot remove the hud icons")
        try:
            # 「家と施設」の窓を閉じ、330/331 が置いた側を外す
            from . import holdings as _holdings
            _holdings.remove_all()
        except Exception:
            loader.log_exc("unload: cannot remove the holdings window")
        try:
            # 剥がした包みを見回りが付け直さないよう、先に止める
            from . import drift as _drift
            _drift.stop()
        except Exception:
            loader.log_exc("unload: cannot stop the drift watch")
        try:
            # 固定した GC の対象を戻す。包みを剥がす前に（剥がす途中で失敗しても、固定を残さない）
            from . import gctuning as _gctuning
            _gctuning.remove()
        except Exception:
            loader.log_exc("unload: cannot undo the gc tuning")
        reverted = _patch.revert_all()
        _rebind_cloud_resources()
        return reverted

    ran, count = _run_on_main_thread(take_down, loader.UNLOAD_WAIT, loader.UNLOAD_GIVE_UP)
    if not ran:
        # 何も剥がしていない（メインループが止まっている・手が空かないまま上限を過ぎた）。
        # 窓口の登録簿や台帳も今のまま残す。投げて `bootstrap.log` に失敗を残す（GUI はそれを読む）。
        loader.log("unload: nothing was reverted; try again when the game is idle", level="ERROR")
        raise RuntimeError("unload gave up: the main thread did not take the job")
    count = count or 0
    # 積んだまま走っていない on_ready は、古い世代として走らずに捨てられる（`_dispatch_ready`）。
    # 印も外して、次の注入で積めるようにする。
    pending = loader._pending_store()
    if pending:
        loader._once_store().difference_update(pending)
        loader.log("unload: {} on_ready task(s) still waiting were dropped".format(len(pending)))
        pending.clear()
    # 期間・日数の望み・値段・装備の窓口の登録簿も空にする（関所が剥がれた後も sys に残るため）。
    try:
        from . import durations as _durations
        from . import abilities as _abilities
        for owner in sorted(_window_owners() - {""}):
            _durations.forget(owner, write=loader.log)
        # 読み口はクラスに残る（剥がさない）。場面の包みが剥がれたので補正は足されないが、念のため素通しにする
        _abilities.detach()
    except Exception:
        loader.log_exc("unload: cannot forget the durations")
    loader._state["mods"] = {}
    loader._state["settings"] = {}
    loader._state["booted"] = False
    loader._state["unloaded"] = count
    from . import patch_registry as _registry
    _registry.reset()
    loader.write_status()
    loader.log("unload: done; {} patch(es) reverted".format(count))
    loader.log("note: on_ready side effects and game-state writes are not undone")
    return {"reverted": count}
