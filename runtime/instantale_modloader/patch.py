# -*- coding: utf-8 -*-
"""Nuitka でビルドされたゲームに monkey patch を当てるための API。

Nuitka は Python コードをネイティブコードに変換するが、
モジュール・クラス・関数はどれも通常の Python オブジェクトのまま残る。
コンパイル済みのコードも、モジュールレベルの名前はモジュールの辞書を経由して引く。
そのため次の書き換えはそのまま効く。

    mod.func = 新しい関数        # func(...) と呼んでいる箇所に反映される
    Cls.method = 新しい関数      # クラスも普通の type なので差し替えられる

引っかかるのが `from x import y` の形。
この場合、y という名前は import した側のモジュールに「コピー」されている。
だから x.y だけを書き換えても、import した側は元の関数を持ったままになる。
「直したはずなのに呼ばれ続ける」の典型がこれ。

対策として alias_scan（既定で有効）を用意してある。
sys.modules を全部なめて、まだ古いオブジェクトを指している変数を残らず張り替える。

それでも届かないものが1つある。
Nuitka が1つの関数の中で解決してしまった呼び出しは、外から差し替える方法が無い。
この場合は、その呼び出しを含む関数ごと差し替えるしかない。

対象の書き方:

    "pkg.mod:func"          モジュールと名前を明示する。基本はこの形を使う
    "pkg.mod:Cls.method"    クラスのメソッド
    "pkg.mod.func"          ":" を省いた形。ロード済みのモジュール名として
                            成立する最長の部分を自動で切り分ける

共通のキーワード引数:

    required=True   対象が見つからないとき例外にする（既定）。False なら警告だけ
    safe=False      True にすると、フックの例外をゲームへ流さず元の動作に落とす
    alias_scan=True 張り替える範囲。True＝関係するモジュールだけ / "all"＝全部 /
                    False＝張り替えない（下の _alias_scope を参照）
"""

from __future__ import annotations

import functools
import inspect
import os
import sys
from typing import Any, Callable

from . import GAME_TOPLEVEL, log, log_exc, log_unrepeated
from . import patch_registry as _registry
from . import state as _state

# 元に戻すための記録。
# (ラベル, 持ち主, 属性名, 元の値, 元々存在したか) sys に置いているのは
# on_ready の印と同じ理由で、**注入し直すとこのモジュール自体が読み込み直される**ため。
# モジュール変数に持つと、再注入した瞬間に「元の値」の記録だけが消えて
# revert_all() が何も戻せなくなる（＝前回の注入で当てたパッチが永久に残る）。
# sys はプロセスに1つしか無く、誰かが読み直すこともない。
_UNDO_ATTR = "__instantale_undo__"


def _undo_log() -> list[tuple[str, Any, str, Any, bool]]:
    return _state._process_value(_UNDO_ATTR, list)

# こちらが仕掛けたものに付ける目印。
# 再注入したときに「自分が前回付けたもの」を見分けるために使う。
PATCH_MARK = "__instantale_patch__"
GENERATION_MARK = "__instantale_gen__"
_LEGACY_MARKS = (PATCH_MARK, "__wrapper_of__")

# 包みが自分自身を指す印。
# ゲームがこちらの包みを `functools.wraps` で包み直すと、`__dict__` ごと上の印が写る
# （main_026 の言語の包み `localized_request`。llm.py の `REBUILD_TARGET`）。
# 写しではこの印が自分を指さないので、こちらの層と見分けられる（`is_ours`）。
SELF_MARK = "__instantale_self__"
_NO_SELF = object()


def is_ours(value: Any) -> bool:
    """こちらが被せた層か。こちらの印を写し取っただけのゲームの関数は偽。

    自分を指す印が無い層は、印を足す前の版のローダが被せたものとして真にする。
    """
    try:
        if not any(hasattr(value, mark) for mark in _LEGACY_MARKS):
            return False
        owner = getattr(value, SELF_MARK, _NO_SELF)
    except Exception:
        return False
    return owner is _NO_SELF or owner is value

# フックを書いたモジュールの名前（`func.__module__`）。
# `drop_stale_layers` が、前の世代の層を剥がしてよいかを決めるのに見る。
HOOK_MODULE_MARK = "__instantale_hook_module__"

# 前の世代の層でも剥がさない、フレームワークの関所を書いたモジュール。
# どれも登録簿が `sys` に在って世代より長生きし、世界に置いた持ち物
# （MOD の NPC・施設・一時の値段）を保存の間だけ外すのが仕事。
# 使う MOD を全部切った世代でも持ち物は世界に残るので、関所だけ剥がすと
# 次の保存でセーブに焼き付く（`unload` が剥がす前に `modnpc.purge` を呼ぶのと同じ理由）。
_KEEP_ACROSS_GENERATIONS = frozenset(
    "{}.{}".format(__package__, name) for name in ("modnpc", "modfacility", "prices"))

# 今回の注入を表す ID（boot() が設定する）。
# 前回以前の注入で付いたラッパは剥がし、今回の注入で付けたものは残す。
# こうしないと、ファイル名順にわざと重ねた mod（例: 101_ で修正を入れ、
# その上に別の mod で計測を重ねる）が壊れる。
_generation: str | None = None

# まだ import されていなかったモジュールの名前。
# ゲームは LLM 系（llama_cpp_runtime_completion /
# scripts.llm.llm_manager）を最初のリクエストまで import しないので、
# 起動直後に注入するとこれらが空になる。
# 「対象が無い」のではなく「まだ来ていない」だけなので、
# ローダ側（__init__.py）がここを見て、モジュールが現れたときに mod を当て直す。
_pending_modules: set[str] = set()

# 持ち主のクラスがまだ生えていなかった対象（`__main__:World.generate_character` の
# `World` が無い、など）。
#
# `__main__` は**実行中でも `sys.modules` に居る**唯一のモジュールで、
# ゲーム（約1万行の `instantale.py`）はそれを上から順に組み立てていく。
# インタプリタ初期化の時点で注入すると、モジュールは在るのにクラスはまだ無い。
# これは「対象が無い」ではなく「まだ来ていない」なので、上の
# `_pending_modules` と同じ扱いにする。違うのは**来たかどうかの見方**だけで、
# あちらは `sys.modules` を、こちらは `resolve()` が通るかを見る。
_pending_owners: set[str] = set()


# 被せた包みの控え。鍵 -> 当て方（`drift` の見回りが、外れたかを見て付け直すのに使う）。
# 鍵は (対象, MOD, フックを書いたモジュール, フックの名前)。同じ鍵で当て直すと置き換わる
# （`watch_aliases` の包み直しは同じ install で作り直すので、鍵が同じになる）。
# 世代と同じ寿命。
KEY_MARK = "__instantale_key__"
_placements: dict = {}


def _place(target: str, installed: Any, func: Callable, kind: str, *, safe: bool,
           alias_scan: Any, original: Any, hook_module: str | None, create: bool = False) -> None:
    key = (target, _registry.current_mod() or "<loader>", hook_module or "?",
           getattr(func, "__qualname__", None) or "?")
    try:
        setattr(installed, KEY_MARK, key)
    except Exception:
        return
    _placements.pop(key, None)       # 当て直しは並びの末尾へ（付け直す順を当てた順に揃える）
    _placements[key] = {"key": key, "target": target, "kind": kind, "func": func,
                        "safe": safe, "alias_scan": alias_scan, "original": original,
                        "mod": key[1], "create": create}


def placements() -> list[dict]:
    """この世代で被せた包みの控え（当てた順）。"""
    return list(_placements.values())


_UNSET = object()


def chain(value: Any, limit: int = 256):
    """`value` から下の層を順に返す（こちらの層は `__original__`、ゲームの包みは `__wrapped__` と閉包のセル）。"""
    stack, seen = [value], set()
    while stack and len(seen) < limit:
        value = stack.pop()
        if value is None or id(value) in seen:
            continue
        seen.add(id(value))
        yield value
        if is_ours(value):
            stack.append(getattr(value, "__original__", None))
            continue
        try:
            stack.append(getattr(value, "__wrapped__", None))
            for cell in getattr(value, "__closure__", None) or ():
                try:
                    inner = cell.cell_contents
                except Exception:
                    continue
                if callable(inner) and not isinstance(inner, type):
                    stack.append(inner)
        except Exception:
            continue


def layer_present(target: str, key: Any, value: Any = _UNSET) -> bool | None:
    """`target` の今の値の鎖に、鍵 `key` の今の世代の包みが残っているか。対象が引けなければ None。

    ゲームがこちらの包みを包み直しても、中に残っていれば効いているので真。
    `value` を渡せば、対象を引かずにその値から見る。
    """
    if value is _UNSET:
        try:
            owner, name, _value = resolve(target)
            value = _current(owner, name)[0]
        except Exception:
            return None
    for node in chain(value):
        if is_ours(node) and getattr(node, KEY_MARK, None) == key and                 getattr(node, GENERATION_MARK, None) == _generation:
            return True
    return False


def reapply(placement: dict) -> bool:
    """控えた当て方でもう一度当てる。当たったら真。呼ぶ側が boot の錠を持つこと。"""
    _registry.begin_mod(placement["mod"])
    try:
        if placement["kind"] == "wrap":
            wrap(placement["target"], alias_scan=placement["alias_scan"], required=False,
                 safe=placement["safe"])(placement["func"])
        else:
            patch(placement["target"], alias_scan=placement["alias_scan"], required=False,
                  safe=placement["safe"], create=placement.get("create", False))(placement["func"])
    finally:
        _registry.end_mod()
    return layer_present(placement["target"], placement["key"]) is True


def set_generation(generation: str) -> None:
    global _generation
    _generation = generation
    _placements.clear()
    # 保留は boot ごとに数え直す。
    # 前回の注入で保留だったものが今回は載っている、
    # という場合に古い名前が残っていると見張りが終わらない。
    _pending_modules.clear()
    _pending_owners.clear()
    # 台帳も同じ寿命。
    # 世代が変われば前回の帰属は無効になる。
    _registry.reset()


def pending_modules() -> list[str]:
    """この boot で「まだ import されていない」として見送った対象のモジュール名。"""
    return sorted(_pending_modules)


def pending_owners() -> list[str]:
    """この boot で「持ち主のクラスがまだ無い」として見送った対象。"""
    return sorted(_pending_owners)


def owners_ready() -> list[str]:
    """`pending_owners()` のうち、いま解決できるようになったもの。

    見張り（`__init__._deferred_loop`）から呼ぶ。
    `sys.modules` を見るだけでは分からないので、実際に引いて確かめる。

    import の実行途中のモジュールは、引けても ready にしない。
    `mod:func` の形は持ち主がモジュール自身なので、葉が無くても `resolve()` が通る。
    それを ready と読むと、見張りが5秒ごとに当て直しを走らせて上限（`MAX_DEFERRED_BOOTS`）を
    使い切り、まだ来ていない他の保留までまとめて降ろしてしまう。
    走り終わった後は、葉が無くても ready にする。当て直しの boot が
    `required` に従って UNRESOLVED として報告する（待っても来ないものを1時間待たない）。
    """
    ready = []
    for target in sorted(_pending_owners):
        try:
            mod_name = split_target(target)[0]
            if _still_loading(mod_name):
                continue
            owner, name, _value = resolve(target)
            # `__main__:X` の形（持ち主がモジュール自身）で葉がまだ無いときは、組み上がるまで待つ。
            # `__main__` は `__spec__._initializing` を持たないので上では分からず、葉が無くても resolve が通る
            # （クラスが持ち主なら、クラスが生えた時点で ready にしてよい）
            if (mod_name == "__main__" and owner is sys.modules.get("__main__")
                    and not hasattr(owner, name) and not _main_is_built()):
                continue
        except Exception:
            continue
        ready.append(target)
    return ready


def _defer_if_not_imported(target: str, kind: str) -> bool:
    """対象のモジュールが未 import なら保留に積んで True を返す。

    `required=True` でもここでは例外にしない。
    呼び出し側が悪いのではなく、単に順番の問題だからで、
    モジュールが現れた時点で当て直せば済む。
    「モジュールは在るが属性が無い」は本物の問題なので、
    こちらは `required` の指定に従う。
    """
    try:
        mod_name, _qual = split_target(target)
    except LookupError:
        # ":" を省いた書き方で、どこまでがモジュール名か特定できなかった場合。
        # 推測で保留にはしない（通常のエラー経路に流す）。
        return False
    if sys.modules.get(mod_name) is not None:
        return False
    _pending_modules.add(mod_name)
    _registry.record(_registry.DEFERRED, target, detail=mod_name)
    log("defer {} {} ({} is not imported yet)".format(kind, target, mod_name))
    return True


def await_module(mod_name: str, *needs: str):
    """`apply()` の中でモジュールの中身を使う MOD のための入口。揃っていればモジュール、まだなら None。

        functions = patch.await_module("scripts.functions", "get_npc_employ_price")
        if functions is None:
            return          # 来たらローダが当て直す

    まだ import されていない・読み込みの途中で `needs` の属性が揃っていないときは、
    `wrap` がモジュールの不在で積むのと同じ保留に積む（TECH.md §3.4）。モジュールが現れたら
    ローダが当て直すので、MOD は None なら降りるだけでよい。
    `sys.modules` を見て自分で降りると保留に載らず、ほかに保留が無い構成では
    その起動で一度も当たらなかった（`100_` / `101_` / `103_` / `108_` / `123_` / `128_`）。
    読み込みを終えていて属性が無いのは本物の欠け（打ち間違い・ゲームの更新）なので、積まずに返す。
    """
    module = sys.modules.get(mod_name)
    if module is None:
        _pending_modules.add(mod_name)
        _registry.record(_registry.DEFERRED, mod_name + ":", detail=mod_name)
        log("defer {} (not imported yet)".format(mod_name))
        return None
    # `__main__` は読み込み中の印（`__spec__._initializing`）を持たないので、組み上がったかで見る
    # （`_defer_if_owner_not_ready` と同じ）。見ないと、起動直後に `__main__` のクラスを待つ MOD が
    # 「本物の欠け」として降り、保留に載らなかった（`201_` の `FreeInputStart`）。
    if _still_loading(mod_name) or (mod_name == "__main__" and not _main_is_built()):
        missing = [name for name in needs if getattr(module, name, None) is None]
        if missing:
            for name in missing:
                _pending_owners.add("{}:{}".format(mod_name, name))
            _registry.record(_registry.DEFERRED, "{}:{}".format(mod_name, missing[0]),
                             detail=mod_name)
            log("defer {} ({} still being imported; waiting for {})".format(
                mod_name, mod_name, ", ".join(missing)))
            return None
    return module


def _still_loading(mod_name: str) -> bool:
    """そのモジュールは `sys.modules` に居ながら、まだ本体を実行中か。

    import は「先に `sys.modules` へ登録してから本体を走らせる」ので、
    **載っていることと、中身が揃っていることは別**。
    走っている間 importlib は `__spec__._initializing` を True にしているので、
    それを見れば「打ち間違い」と「まだ来ていない」を推測なしに分けられる。

    実測（`Embedding.get_similar_id:get_similar_embedding_id`）:
    初回ブートでは `attribute not found`、5秒後の2回目では普通に包めた。
    """
    module = sys.modules.get(mod_name)
    if module is None:
        return False
    spec = getattr(module, "__spec__", None)
    return bool(getattr(spec, "_initializing", False))


def still_loading(mod_name: str) -> bool:
    """そのモジュールが読み込みの途中か（`__main__` は組み上がる前か）。

    MOD が「名前が無い」を本物の欠け（方式の違い・ゲームの更新）と決める前に聞く口。
    途中なら、名前が無いのはまだ来ていないだけ。
    """
    if mod_name == "__main__":
        return not _main_is_built()
    return _still_loading(mod_name)


def _defer_if_still_loading(target: str, kind: str, why: str) -> bool:
    """モジュールが実行途中なら保留に積んで True を返す。

    `_defer_if_owner_not_ready` の姉妹。あちらは `__main__` を名前で特別扱いするが
    （`__main__` は `__spec__` を持たないので実行中かを聞けない）、
    こちらは**聞いて答えが返る**ぶん確かで、どのモジュールにも効く。
    葉が無い場合も対象にしてよいのは、実行途中だと分かっているため。
    「まだ定義されていない」以外の説明が要らない。
    """
    try:
        mod_name, _qual = split_target(target)
    except LookupError:
        return False
    if not _still_loading(mod_name):
        return False
    _pending_owners.add(target)
    _registry.record(_registry.DEFERRED, target, detail=mod_name)
    log("defer {} {} ({}; {} is still being imported)".format(
        kind, target, why, mod_name))
    return True


def _defer_if_owner_not_ready(target: str, kind: str, exc: BaseException) -> bool:
    """持ち主のクラスがまだ生えていないだけなら保留に積んで True を返す。

    `_defer_if_not_imported` の docstring は「モジュールは在るが属性が無い」を
    本物の問題として `required` に従わせると書いていた。
    普通のモジュールならそのとおりで、import は最後まで走り切ってから
    `sys.modules` に載るので、途中の状態は見えない。

    **`__main__` だけは違う。**
    最初の1行から `sys.modules` に居て、そこから約1万行かけて
    クラスを組み立てていく。
    インタプリタ初期化の時点で注入すると、`__main__` は在るのに
    `World` も `InstantaleApp` もまだ無い。これは打ち間違いではなく順番の問題で、
    待てば必ず来る（実測: 初回ブートで
    `120_` / `128_` / `129_` / `212_` / `312_` の5本が
    `AttributeError: module '__main__' has no attribute 'World'` で
    `apply()` ごと落ち、6秒後の2回目のブートで全部載っていた）。

    見るのは**持ち主**が欠けている場合だけ。
    葉（`World.generate_character` の `generate_character`）が無いのは、
    打ち間違いかゲーム更新で消えたかの本物の問題なので `required` に従う。

    `__main__` が組み上がった後（`_main_is_built`）は保留にしない。
    持ち主の打ち間違い（`__main__:Wrld.x`）が1時間待った末に skipped に落ちると、
    ゲーム更新を疑う UNRESOLVED に出てこない。
    """
    if not isinstance(exc, AttributeError):
        return False
    try:
        mod_name, qual = split_target(target)
    except LookupError:
        return False
    if mod_name != "__main__" or "." not in qual:
        return False        # 実行中に見えるのは `__main__` だけ／葉は対象外
    if _main_is_built():
        return False        # もう来ない。`required` に従う
    _pending_owners.add(target)
    _registry.record(_registry.DEFERRED, target, detail=mod_name)
    log("defer {} {} ({}; the game is still building __main__)".format(
        kind, target, exc))
    return True


def _main_is_built() -> bool:
    """`__main__` が最後まで組み上がったか。

    ゲームはクラスを全部定義した後で、モジュールの最後に `InstantaleApp` の
    実体を作って走らせる（リコンの `modules.json` の並びでも、実体の
    `instantale_app` は最後のクラス `Quest` より後に在る）。
    実体が在れば、それより前に定義されるクラスは全部揃っている。
    クラスの名前だけで見ないのは、`InstantaleApp` の定義はモジュールの途中に在り、
    その後に定義されるクラスがまだ多く残っているため。
    """
    main = sys.modules.get("__main__")
    app_class = getattr(main, "InstantaleApp", None)
    if not isinstance(app_class, type):
        return False
    try:
        values = list(vars(main).values())
    except Exception:
        return False
    return any(isinstance(value, app_class) for value in values)


def unwrap_ours(value: Any) -> Any:
    """前回以前の注入で付けたラッパを剥がして、元の関数を取り出す。

    boot() はローダ自身を sys.modules から消して読み直すので、
    上の _undo は毎回空になる。
    しかしゲーム側に差し込んだ関数はプロセスに残る。
    この処理が無いと、再注入のたびに前回のラッパをさらに包むことになり、
    層が黙って積み重なって、中身が何度も実行されてしまう。

    ポイントは「他の世代のものだけ」を剥がすこと。
    何も剥がさなければ層が積み上がるし、
    全部剥がすと同じ注入の中で直前に当てた修正まで自分で外してしまう。
    """
    # 32 回で打ち切っているのは、
    # __original__ の連鎖が壊れていた場合に無限ループしないようにするため。
    for _ in range(32):
        if not is_ours(value):
            return value      # こちらが付けたものではない＝素の関数（印を写しただけのゲームの包みも）
        if getattr(value, GENERATION_MARK, None) == _generation:
            return value      # 今回の注入で付けたもの＝残す
        original = getattr(value, "__original__", None)
        if original is None:
            return value
        value = original
    return value


def unwrap(func, *, limit: int = 32):
    """包む前の**素の関数**まで `__original__` をたどる。

        raw, depth, still_ours = unwrap(functions.get_npc_employ_price)

    | 戻り値 | |
    |---|---|
    | `raw` | 最下層の関数 |
    | `depth` | 剥がした段数（0 なら最初から素） |
    | `still_ours` | **まだローダの印が残っているか。** 真なら底に着いていない |

    MOD が「本体がまだ壊れているか」を測るときに要る。
    包まれた関数を総当たりしても確かめられるのは「自分の修正が効いていること」だけで、**修正がもう要らないかは分からない**（`101_`
    / `123_` / `214_` が同じ理由で剥がす）。

    **1段だけ剥がして済ませないこと。**
    同じ対象を2つ以上の MOD が包むのはこのローダでは正常な使い方（TECH.md
    §3.7）なので、層は1枚とは限らない。
    `still_ours` を見るのは、底に着いたかを推論で決めないため。
    ローダは自分が被せたものに必ず印を付ける。

    `limit` は連鎖が壊れていたときに止まるための上限で、
    剥がし切れなければ `still_ours` が真のまま返る（黙って底だと言わない）。
    """
    depth = 0
    for _ in range(limit):
        deeper = getattr(func, "__original__", None)
        if deeper is None:
            break
        func, depth = deeper, depth + 1
    still_ours = is_ours(func)
    return func, depth, still_ours


def original_of(func, *, limit: int = 32):
    """`unwrap()` の関数だけを返す短い形。"""
    return unwrap(func, limit=limit)[0]


# --------------------------------------------------------------------------
# 対象の解決
# --------------------------------------------------------------------------
def split_target(target: str) -> tuple[str, str]:
    """"pkg.mod:Cls.method" を ("pkg.mod", "Cls.method") に分ける。"""
    if ":" in target:
        mod_name, _, qual = target.partition(":")
        if not mod_name or not qual:
            raise ValueError(f"malformed target: {target!r}")
        return mod_name, qual

    # ":" が無い場合は、ロード済みのモジュール名として成立する最長の部分を探す。"
    # a.b.c" なら a.b.c → a.b → a の順に試す。
    parts = target.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        candidate = ".".join(parts[:cut])
        if candidate in sys.modules:
            return candidate, ".".join(parts[cut:])
    raise LookupError(
        f"no loaded module prefix in {target!r}; use explicit 'module:attr' syntax")


def resolve(target: str) -> tuple[Any, str, Any]:
    """対象を (持ち主, 属性名, 現在の値) として返す。"""
    mod_name, qual = split_target(target)
    module = sys.modules.get(mod_name)
    if module is None:
        raise LookupError(f"module not loaded: {mod_name}")

    # 最後の名前だけ残して手前を順にたどる。
    # 持ち主はモジュールのこともクラスのこともある。
    parts = qual.split(".")
    owner: Any = module
    for part in parts[:-1]:
        owner = getattr(owner, part)
    name = parts[-1]
    return owner, name, getattr(owner, name, None)


def _current(owner: Any, name: str) -> tuple[Any, Any]:
    """包む相手の関数と、書き戻すときの包み（`staticmethod` / `classmethod` / None）。

    `resolve()` の値は `getattr` で引くので、クラスの staticmethod / classmethod は
    デスクリプタが外れて返る（素の関数・持ち主に束縛済みのメソッド）。
    それを素の関数として書き戻すと、staticmethod はインスタンス経由の呼び出しで
    self が混ざり、classmethod はサブクラスから呼んでも `cls` が持ち主に固定される。
    生の値（継承しただけなら基底の生の値）を見て、中身の関数と包みを返す。
    classmethod のフックは、メソッドの self と同じ位置に `cls` を受け取る。
    """
    if isinstance(owner, type):
        try:
            raw = inspect.getattr_static(owner, name)
        except AttributeError:
            raw = None
        if isinstance(raw, staticmethod):
            return raw.__func__, staticmethod
        if isinstance(raw, classmethod):
            return raw.__func__, classmethod
    return getattr(owner, name, None), None


def _had_own(owner: Any, name: str) -> bool:
    """戻すときに書き戻すか消すか。

    クラスは自分の `__dict__` に在ったかで決める。継承しただけの属性を
    「在った」と記録すると、戻すときにサブクラスへ基底の関数の写しを書いて影ができる。
    """
    if isinstance(owner, type):
        try:
            return name in vars(owner)
        except Exception:
            pass
    return hasattr(owner, name)


def _plain(value: Any) -> Any:
    """staticmethod / classmethod なら中身の関数。複製束縛の張り替えはこちらで比べる。"""
    if isinstance(value, (staticmethod, classmethod)):
        return value.__func__
    return value


# --------------------------------------------------------------------------
# エイリアスの張り替え
# --------------------------------------------------------------------------
def _alias_scope(target: str, mode: Any) -> set[str] | None:
    """張り替えを探しに行くトップレベルパッケージ。None なら全モジュール。

    既定（`alias_scan=True`）は**ゲーム自身のモジュール＋対象と同じトップレベルパッケージ**に絞る。
    配布物には約 4200 のモジュールが入っているので、全件なめると次の2つが起きる。

      * コスト: パッチ1本ごとに全モジュールの全グローバルを見る。当て直しは
        最大 8 回あるので、これが積み上がる
      * 巻き添え: 同じオブジェクトを指しているだけの無関係な名前まで張り替わる。
        `tools/` の検証スクリプトが握っている変数が書き換わるのがその実例で、
        「テストで identity 比較が使えない」制約はここから来ていた

    対象のトップレベルを足しているのは、ゲーム以外を狙うパッチのため。
    `kivy.input.providers.wm_common:SetWindowLong_WndProc_wrapper` の複製束縛は
    kivy の中にあるので、ゲームのモジュールだけに絞ると届かない。

    全部なめてほしい場合は `alias_scan="all"` を明示する。
    """
    if mode == "all":
        return None
    top = target.split(":")[0].split(".")[0]
    return set(GAME_TOPLEVEL) | {top}


def loaded_modules(match: Any = None) -> list[tuple[str, Any]]:
    """今読み込まれているモジュールの (名前, モジュール) の並び。`match(名前)` が真のものだけ（省けば全部）。

    `sys.modules` を回すときは必ずこれを使う（`tools/check_mods.py` が見る）。
    ほかのスレッドの import で増えるので、先に名前だけを写す。
    `list(sys.modules.items())` は写しにならない。1件ごとに組を作るので途中で GC が走ることがあり、
    その後始末が GIL を手放した隙に増えると `RuntimeError` になる（VERIFICATION.md §3.160）。
    """
    found = []
    for name in list(sys.modules):
        if match is not None and not match(name):
            continue
        module = sys.modules.get(name)
        if module is not None:
            found.append((name, module))
    return found


def rebind_aliases(old: Any, new: Any, *, skip: Any = None,
                   scope: set[str] | None = None) -> list[str]:
    """まだ old を指しているモジュール変数を全て new に張り替える。

    `from x import y` でコピーされた名前を拾うための処理。
    属性を1つ書き換えるだけでは、これらは取りこぼす。

    `scope` にトップレベルパッケージ名の集合を渡すと、
    その配下だけを見る（`_alias_scope` が組み立てる）。
    None なら全モジュール。
    """
    if old is None or old is new:
        return []

    rebound: list[str] = []
    in_scope = None if scope is None else (lambda name: name.split(".")[0] in scope)
    for mod_name, module in loaded_modules(in_scope):
        if module is skip:
            continue
        try:
            # モジュールの変数もほかのスレッドが足す。`copy()` は途中で割り込まれない（`loaded_modules` と同じ理由）。
            namespace = vars(module).copy()
        except Exception:
            continue      # vars() が使えないモジュール（拡張など）は飛ばす
        # `is` で比べている。
        # 同じ値を持つ別の関数まで巻き込まないため。
        hits = [k for k, v in namespace.items() if v is old]
        for key in hits:
            try:
                setattr(module, key, new)
                rebound.append(f"{mod_name}.{key}")
            except Exception:
                pass      # 書き換えを拒む名前空間は諦める
    return rebound


# --------------------------------------------------------------------------
# 公開している API
# --------------------------------------------------------------------------
def set_attr(target: str, value: Any, *, alias_scan: Any = True,
             label: str | None = None) -> Any:
    """対象に値を設定し、元に戻すための記録を残す。低レベルの処理。

    戻り値は「素の元の関数」。
    前回以前の注入で付いた層は先に剥がしてから返すので、
    パッチは積み重なるのではなく置き換わる。

    対象がクラスの staticmethod / classmethod なら、`value` を同じデスクリプタで
    包んでから書く（`_current`）。
    """
    owner, name, _value = resolve(target)
    current, descriptor = _current(owner, name)
    original = unwrap_ours(current)
    if original is not current:
        # 同じ注入の前の boot の層なら数えるだけ。前の注入の層なら対象ごとに書く（`note_replaced`）。
        from . import note_replaced
        if not note_replaced(getattr(current, GENERATION_MARK, None)):
            log_unrepeated("  replacing a previous patch layer on {}".format(target))

    # 元々その属性が存在したかどうかも記録しておく。
    # 存在しなかったものは、戻すときに
    # delattr する必要があるため（None を入れて残すのとは意味が違う）。
    existed = _had_own(owner, name)
    restore = original
    if descriptor is not None:
        # 戻すのはデスクリプタごと。層が無ければ生の値をそのまま控える。
        raw = vars(owner).get(name) if existed else None
        restore = raw if _plain(raw) is original else descriptor(original)
    _undo_log().append((label or target, owner, name, restore, existed))
    setattr(owner, name, value if descriptor is None else descriptor(value))

    if alias_scan:
        # 持ち主がモジュール自身なら、今 setattr したばかりなので走査から除く。
        skip = owner if isinstance(owner, type(sys)) else None
        scope = _alias_scope(target, alias_scan)
        rebound: list[str] = []
        # 他のモジュールが持っているのは、素の関数のことも、
        # 前回の注入で残ったラッパのこともある。
        # 取りこぼさないよう両方を張り替える。
        for stale in (current, original):
            if stale is not None and stale is not value:
                rebound += rebind_aliases(stale, value, skip=skip, scope=scope)
        if rebound:
            unique = list(dict.fromkeys(rebound))
            # 対象の名前を行に入れる。前は直後の `wrapped <対象>` の行で読んでいたが、
            # 遅れて当て直す boot ではその行を省く（`log_unrepeated`）ので、
            # 張り替えが次の別の対象の行に付いて見えていた。
            log_unrepeated("  rebound {} alias(es) of {}: {}".format(
                len(unique), target,
                ", ".join(unique[:8]) + (" ..." if len(unique) > 8 else "")))
    return original


def _stale_caller(target: str, kind: str, generation: str | None) -> bool:
    """呼んだ側の世代（`generation`）が今の世代でなければ真。包まずに降りる。

    `ctx.wrap` / `ctx.patch` は ctx が作られた boot の世代を渡す。
    MOD が import の見張りや別スレッドから遅れて包むと、その間に次の boot が世代を切り替えていることがある。
    そのまま包むと、古い世代の MOD の層に**今の世代の印**が付き、次の boot の `unwrap_ours` も
    `drop_stale_layers` も剥がさないので、同じ MOD の層が2段に重なる（TECH.md §3.5）。
    次の boot がその MOD を当て直すので、ここで包まなくても欠けない。
    """
    if generation is None or generation == _generation:
        return False
    log_unrepeated("skip {} {} from a superseded boot (gen={}, now {})".format(
        kind, target, generation, _generation))
    return True


def patch(target: str, *, alias_scan: Any = True, required: bool = True,
          safe: bool = False, generation: str | None = None, create: bool = False) -> Callable:
    """対象を丸ごと差し替える。

    差し替えた関数には __original__ が付くので、中から元の実装を呼べる。

        @patch("scripts.llm.foo:parse_timings")
        def parse_timings(resp):
            return resp.get("timings", {})

    required=False にすると、対象が見つからなくても警告だけ出して先へ進む。
    ビルドによって存在しない関数を狙うときに使う。

    safe=True にすると、差し替えた関数が例外を投げてもゲームへ流さず、
    元の実装を呼んだ結果を返す（`_guard` を参照）。

    create=True にすると、**名前が無いときだけ**その名前を新設する（ゲームの版によって欠けている関数を補う形）。
    ゲームがその名前を持っていれば差し替えずに降り、ゲームの関数が使われる。
    新設は台帳に `patch create` として載り、`UNRESOLVED` にも `WARN` にもしない。
    前の世代がこの形で新設した層だけが載っているときは、名前が無いものとして新設し直す。
    別名の張り替えはしない（無かった名前を写し持つモジュールは無い）。持ち主のモジュールが
    未 import か import の途中なら、`required` に関わらず保留する。モジュールがあって持ち主のクラスが
    無いときは `required` に従う。

    `generation` は呼んだ側の boot の世代（`ctx.patch` が渡す）。今の世代と違えば差し替えない（`_stale_caller`）。
    """
    def decorator(func: Callable) -> Callable:
        if _stale_caller(target, "patch", generation):
            return func
        if _defer_if_not_imported(target, "patch"):
            return func
        if create:
            return _create(target, func, safe=safe, required=required, generation=generation)
        try:
            owner, name, old = resolve(target)
        except (LookupError, AttributeError) as exc:
            if (_defer_if_owner_not_ready(target, "patch", exc)
                    or _defer_if_still_loading(target, "patch", str(exc))):
                return func
            # required=True でも記録してから投げる。
            # ここで投げると boot() がこの mod を apply-error にして次へ進むので、
            # 記録を先にしておかないと「何が見つからなかったのか」が最後の報告に出ない。
            _registry.record(_registry.UNRESOLVED, target, detail=str(exc))
            if required:
                raise
            log("skip patch {} ({})".format(target, exc), level="WARN")
            return func

        # 属性が無い場合、setattr は黙って**新しい名前を作る**。
        # 対象名を打ち間違えた patch が「当たった」ものとして台帳に載ってしまい、
        # 未解決の報告があてにならなくなるので、ここで撥ねる。
        # 名前を新設したいときは required=False を明示する。
        if not hasattr(owner, name):
            _registry.record(_registry.UNRESOLVED, target, detail="attribute not found")
            if required:
                raise LookupError(f"{target}: no attribute {name!r} to replace")
            log("patch {} creates a new attribute (was not there)".format(target),
                level="WARN")

        # `update_wrapper` が `__module__` を元の関数のもので上書きするので、先に控える。
        hook_module = getattr(func, "__module__", None)
        old = unwrap_ours(_current(owner, name)[0])
        try:
            # __name__ や __doc__ を引き継いで、トレースバックの見た目を保つ。
            functools.update_wrapper(func, old)
        except Exception:
            pass
        installed = _guard(func, old, target) if safe else func
        # 次の3行は update_wrapper の後で設定すること。
        # update_wrapper は元の関数の __dict__ をコピーするので、
        # 先に設定すると上書きされて消える。
        installed.__original__ = old
        if installed is not func:
            # `safe=True` では差し込むのは `_guard` のラッパで、MOD の関数本体には印が付かない。
            # しかも `update_wrapper` が下の層の `__original__` を写しているので、置換関数の中の
            # `__original__`（TECH.md §3.1.3）が1段飛ばすか、層が無ければ AttributeError になっていた。
            try:
                func.__original__ = old
            except Exception:
                pass
        setattr(installed, PATCH_MARK, target)
        # 印は呼んだ側の世代。上で降りなかった後に世代が替わっても、古い層として次の boot が剥がす。
        setattr(installed, GENERATION_MARK, generation or _generation)
        setattr(installed, HOOK_MODULE_MARK, hook_module)
        setattr(installed, SELF_MARK, installed)
        _place(target, installed, func, "patch", safe=safe, alias_scan=alias_scan,
               original=old, hook_module=hook_module)
        set_attr(target, installed, alias_scan=alias_scan)
        _registry.record(_registry.APPLIED, target,
                         detail="patch safe" if safe else "patch")
        log("patched {} ({!r} -> {!r}){}".format(
            target, _short(old), _short(func), " [safe]" if safe else ""))
        # ゲームに差し込むのは installed だが、返すのは func 自身。
        # こうしておくと、デコレートした名前で mod の中から直接呼べる。
        return func
    return decorator


def _created_layer(value: Any) -> bool:
    """こちらの層だけが重なり、底が None か（`create=True` で新設した名前）。"""
    depth = 0
    while value is not None and is_ours(value) and depth < 32:
        value = getattr(value, "__original__", None)
        depth += 1
    return depth > 0 and value is None


def _create(target: str, func: Callable, *, safe: bool, required: bool,
            generation: str | None) -> Callable:
    """`patch(create=True)` の中身。名前が無いときだけ新設する。返すのは func 自身。"""
    try:
        owner, name, _value = resolve(target)
    except (LookupError, AttributeError) as exc:
        if (_defer_if_owner_not_ready(target, "patch", exc)
                or _defer_if_still_loading(target, "patch", str(exc))):
            return func
        _registry.record(_registry.UNRESOLVED, target, detail=str(exc))
        if required:
            raise
        log("skip patch {} ({})".format(target, exc), level="WARN")
        return func
    current = _current(owner, name)[0]
    if current is not None and not _created_layer(current):
        # ゲームが持っている（ゲームの更新で足された）。ゲームの関数を使う。
        log("patch {} not created: the game has it".format(target))
        return func
    if current is None and _defer_if_still_loading(target, "patch", "attribute not found"):
        return func
    hook_module = getattr(func, "__module__", None)
    installed = _guard(func, None, target) if safe else func
    installed.__original__ = None
    if installed is not func:
        try:
            func.__original__ = None
        except Exception:
            pass
    setattr(installed, PATCH_MARK, target)
    setattr(installed, GENERATION_MARK, generation or _generation)
    setattr(installed, HOOK_MODULE_MARK, hook_module)
    setattr(installed, SELF_MARK, installed)
    _place(target, installed, func, "patch", safe=safe, alias_scan=False,
           original=None, hook_module=hook_module, create=True)
    set_attr(target, installed, alias_scan=False)
    _registry.record(_registry.APPLIED, target,
                     detail="patch create safe" if safe else "patch create")
    log("created {} ({!r}){}".format(target, _short(func), " [safe]" if safe else ""))
    return func


def _guard(func: Callable, old: Callable, target: str) -> Callable:
    """`safe=True` の中身。フックの例外をゲームへ流さず、素の動作に落とす。

    「落とす」の意味が3つに分かれるので、元の関数が**どこまで走ったか**で決める。

        まだ走っていない      → 元の関数を呼んでその結果を返す（素のゲームと同じ挙動）
        走って答えを返した    → その答えをそのまま返す（後処理だけが失敗した）
        走って自分から投げた  → その例外をそのまま通す（フックの失敗ではない）

    2つ目と3つ目が要点で、単純に「失敗したら元を呼び直す」と書くと、
    元の関数が持つ副作用（テキストの追加・セーブ・状態の更新）が2回起きる。
    フックが `orig` を呼んだ後に壊れるのはよくある形（返り値を加工していて型を間違えた等）なので、ここを間違えると
    `safe=True` が事故の原因になる。

    3つ目を呼び直すと、同じ対象に `safe=True` の層が重なったとき N 層で 2^N 回走る
    （各層が素の例外を「フックの失敗」と読む。VERIFICATION.md §3.46）。
    `safe=True` が守るのはフックの失敗であって、ゲーム自身の失敗ではない。
    フックが `orig` の例外を握って別の例外を投げた場合も呼び直さず、
    素の例外のほうを投げ直す（フック側の失敗はログに残す）。
    投げ直しは except 節の**外**で行う。中で投げると素の例外の `__context__` に
    フックの例外が上書きされ、連鎖がフックの例外を引き金として読める。

    通過の `WARN` は例外1つにつき1行。層ごとに出すと層の数だけ同じ行が並ぶので、
    最初に見た層が例外に印を付けて、外側の層は黙って通す。
    行には投げた場所（ファイル・行・関数）を添える。`old` は「1つ内側」であって
    ゲーム本体とは限らず、内側に載った別 MOD の素の（safe でない）フックのこともある。
    その場合ここにはトレースバックが残らないので、場所で見分ける。

    `wrap` では第1引数として渡す `orig` がこの記録を兼ねる。
    `patch` では元の関数を呼ぶかどうかが差し替え側の自由なので、
    記録は取らず「まだ走っていない」扱いにする。

    **記録は `orig` を呼ぶたび上書きされる（答えも例外も1つの記録）。**
    覚えているのは「最後に呼んだ結果」であって「本番の結果」ではない。
    答えと例外を別々に持つと、答えの後に投げた回で答えのほうが勝ち、
    素の例外を成功として返してしまう。
    普通のフックは `orig` を1回しか呼ばないので差は出ないが、
    本番の呼び出しの後に**捨て玉の呼び出し**（合成引数でゲーム側の振る舞いを
    探る等）を挟むフックでは、記録がその探りの答えに化ける。
    そこで投げると、`safe=True` は探りの答えをゲームへ返す。
    素の動作に落ちたつもりで、**素でもフックでもない値**が流れる。

    こういうフックは `safe=True` を当てにせず、自分で全体を `try` で囲んで
    本番の答えを返すこと（`125_balance_charisma_impression` が実際に踏んだ。
    段の総当たりで `orig` を約 460 回呼んでいた）。
    ゲーム側の素の関数を探るだけなら、`orig` ではなく `unwrap()` で
    剥がした素の関数を呼ぶ手もある（そちらは記録に触らない）。
    """
    is_wrap = getattr(func, "__instantale_wrap__", False)

    @functools.wraps(old)
    def guarded(*args, **kwargs):
        # 最後に呼んだ `orig` の結果。("result", 答え) か ("raised", 例外) の1つだけ。
        box: dict = {}

        def orig(*a, **kw):
            try:
                result = old(*a, **kw)
            except BaseException as exc:
                # 素の関数が投げた。フックの失敗ではないので、外側で呼び直さない。
                box["last"] = ("raised", exc)
                raise
            box["last"] = ("result", result)
            return result

        try:
            return func(orig, *args, **kwargs) if is_wrap else func(*args, **kwargs)
        except BaseException as exc:
            kind, value = box.get("last") or (None, None)
            if kind == "result":
                log_exc("safe hook failed on {} after the original returned; "
                        "returning the original's result".format(target))
                return value
            if kind == "raised" and exc is value:
                # 素の関数の例外がそのまま上がってきた。
                # 呼び直すと素の関数の副作用が重なるので、そのまま通す。
                # 落ちた記録は crash_recorder が取る。ここは1行だけ残す。
                _note_pass_through(target, value)
                raise
            if kind == "raised":
                # フックが素の例外を握って別の例外を投げた（`raise ... from e` も含む）。
                # 素の関数の副作用はもう起きているかもしれないので呼び直さず、
                # ゲームが素で受け取るはずだった例外のほうを投げ直す。
                # フック側の失敗はここでトレースバック付きで残す。
                log_exc("safe hook failed on {} after the original raised; "
                        "re-raising the original's exception".format(target))
                game_exc = value
            else:
                log_exc("safe hook failed on {}; falling back to the original".format(target))
                if old is None:
                    # `required=False` で**属性を新設**した patch。
                    # 元の実装が無いので落とす先も無い。ここで `None(...)` を呼ぶと
                    # TypeError がゲームへ抜けて、
                    # safe の約束（例外を流さない）が破れる。
                    return None
                return old(*args, **kwargs)
        # except 節の外で投げる。中で投げると `__context__` にフックの例外が入る。
        _note_pass_through(target, game_exc)
        raise game_exc

    return guarded


_PASSED_MARK = "__instantale_passed_through__"


def _note_pass_through(target: str, exc: BaseException) -> None:
    """素の例外を通した印を1行残す。同じ例外は層が重なっても1行。"""
    if getattr(exc, _PASSED_MARK, False):
        return
    try:
        setattr(exc, _PASSED_MARK, True)
    except Exception:
        pass  # 属性を持てない例外。層の数だけ行が並ぶだけなので続ける。
    log("safe hook on {}: the original raised {} at {}; passing it through"
        .format(target, _short_exc(exc), _raise_site(exc)), level="WARN")


def _raise_site(exc: BaseException) -> str:
    """例外を投げた一番内側の場所。`old` はゲーム本体とは限らないので、ファイルで見分ける。"""
    tb = exc.__traceback__
    if tb is None:
        return "?"
    while tb.tb_next is not None:
        tb = tb.tb_next
    code = tb.tb_frame.f_code
    return "{}:{} in {}".format(os.path.basename(code.co_filename), tb.tb_lineno, code.co_name)


def _short_exc(exc: BaseException, limit: int = 160) -> str:
    # 改行を潰さないと、1行1エントリのログが崩れる（recon.safe_repr と同じ扱い）。
    text = "{}: {}".format(type(exc).__name__, exc).replace("\n", "\\n")
    return text if len(text) <= limit else text[:limit] + "..."


def wrap(target: str, *, alias_scan: Any = True, required: bool = True,
         safe: bool = False, generation: str | None = None) -> Callable:
    """対象を包む。元の関数が第1引数として渡ってくる。

        @wrap("llama_cpp_runtime_completion:start")
        def start(orig, self, *a, **kw):
            for attempt in range(3):
                try:
                    return orig(self, *a, **kw)
                except RuntimeError:
                    ...

    メソッドを対象にする場合、self は元の関数の第1引数として自分で受け取る（上の例のとおり orig, self,
    ... の順になる）。

    safe=True にすると、この関数が投げた例外をゲームへ流さず、
    元の動作に落とす（`_guard` を参照）。
    ゲームを落としたくないだけの `try`/`except` を毎回書く代わりに使える。

    `generation` は呼んだ側の boot の世代（`ctx.wrap` が渡す）。今の世代と違えば包まない（`_stale_caller`）。
    """
    def decorator(func: Callable) -> Callable:
        if _stale_caller(target, "wrap", generation):
            return func
        if _defer_if_not_imported(target, "wrap"):
            return func
        try:
            owner, name, old = resolve(target)
        except (LookupError, AttributeError) as exc:
            if (_defer_if_owner_not_ready(target, "wrap", exc)
                    or _defer_if_still_loading(target, "wrap", str(exc))):
                return func
            _registry.record(_registry.UNRESOLVED, target, detail=str(exc))
            if required:
                raise
            log("skip wrap {} ({})".format(target, exc), level="WARN")
            return func

        if old is None:
            # 包む相手が無い。
            # 理由は2つあり、報告では区別する。
            # 「名前ごと無い」＝ゲーム更新で関数が消えた可能性が高い。
            # 「名前はあるが None」＝そういう値が入っている（別の話）。
            missing = not hasattr(owner, name)
            if missing and _defer_if_still_loading(
                    target, "wrap", "attribute not found"):
                return func
            _registry.record(_registry.UNRESOLVED, target,
                             detail="attribute not found" if missing
                             else "resolved to None")
            if required:
                raise LookupError(f"{target} resolved to None")
            log("skip wrap {} (resolved to None)".format(target), level="WARN")
            return func

        # 委譲先は素の関数にする。
        # 前回の注入で残ったラッパを呼ぶと二重実行になる。
        # classmethod は束縛済みのメソッドではなく中身の関数（`_current`）。
        old = unwrap_ours(_current(owner, name)[0])

        if safe:
            # _guard が「orig を呼んだか」を見分けられるように印を付ける。
            try:
                func.__instantale_wrap__ = True
            except Exception:
                pass
            wrapper = _guard(func, old, target)
        else:
            @functools.wraps(old)
            def wrapper(*args, **kwargs):
                # 元の関数を第1引数に差し込む。
                # これがこの API の中心。
                return func(old, *args, **kwargs)

        wrapper.__original__ = old
        wrapper.__wrapper_of__ = target
        setattr(wrapper, PATCH_MARK, target)
        # 印は呼んだ側の世代（`patch` と同じ理由）。
        setattr(wrapper, GENERATION_MARK, generation or _generation)
        setattr(wrapper, HOOK_MODULE_MARK, getattr(func, "__module__", None))
        setattr(wrapper, SELF_MARK, wrapper)
        _place(target, wrapper, func, "wrap", safe=safe, alias_scan=alias_scan,
               original=old, hook_module=getattr(func, "__module__", None))
        set_attr(target, wrapper, alias_scan=alias_scan)
        _registry.record(_registry.APPLIED, target,
                         detail="wrap safe" if safe else "wrap")
        log_unrepeated("wrapped {} ({!r}){}".format(target, _short(old), " [safe]" if safe else ""))
        # ゲームに差し込むのは wrapper だが、返すのは func 自身。
        # こうしておくと、デコレートした名前で mod の中から直接呼べる。
        return func
    return decorator


def revert_all() -> int:
    """当てたパッチを全て元に戻す。新しいものから順に。

    記録は sys に置いてあるので（`_undo_log`）、**前回の注入で当てた分も戻せる**。
    ローダを読み込み直しても記録は残るため、
    `unload()` は「注入 → 遊ぶ
    → 外す」の間にローダが何度読み直されていても成立する。

    同じ対象に複数の世代が層を重ねている場合、
    各世代が記録しているのはどれも「素の元の関数」なので、
    後入れ先出しで戻せば最後に書き戻されるのは一番古い記録＝素の関数になる。
    """
    count = 0
    entries = _undo_log()
    # 必ず後入れ先出しで戻すこと。
    # 同じ対象に複数の層が乗っている場合、
    # 順番を逆にすると古い層が最後に書き戻されて残ってしまう。
    while entries:
        label, owner, name, old, existed = entries.pop()
        try:
            # 属性を戻すだけでは足りない。
            # 当てるときに張り替えた複製束縛（`from x import y` でコピーされた名前）はこちらのラッパを指したままで、
            # そこから呼ばれる経路が生き残ってしまう。
            # 当てたときと同じ範囲を逆向きに張り替える。
            current = _current(owner, name)[0]
            if existed:
                setattr(owner, name, old)
            elif _had_own(owner, name):
                # 無ければ消さない（`drop_stale_layers` が先に消していることがある）。
                delattr(owner, name)
            if current is not None and current is not _plain(old):
                rebind_aliases(current, _plain(old),
                               skip=owner if isinstance(owner, type(sys)) else None,
                               scope=_alias_scope(label, True))
            count += 1
        except Exception:
            log_exc("revert failed: {}".format(label))
    log("reverted {} patch(es)".format(count))
    return count


_NO_MARK = object()


def drop_stale_layers() -> list[str]:
    """前の世代が当てたまま、今の世代が当て直さなかった層を剥がす。剥がした対象を返す。

    `boot()` が全 MOD の適用を終えた後に呼ぶ。
    今の世代が当てた対象は `set_attr` が前の層を剥がし済みなので、
    一番上に他の世代の印が残っているのは、今回当て直されなかった対象だけ:
    切った MOD、デバッグモードを切って伏せた計測 MOD、今回 apply に失敗した MOD、
    対象名を変えた MOD の旧い対象。
    残すと「切ったのに効いている」のに、台帳は世代ごとに作り直されるので
    status.json にも GUI にも出ない。

    上から順に、他の世代の層を剥がす。次のどれかに当たったらそこで止め、その層から下は残す:

        今の世代の層
        `_KEEP_ACROSS_GENERATIONS` のフックの層（残す理由はそちら）
        `HOOK_MODULE_MARK` を持たない層（印を付ける前の版が当てたもの。持ち主が分からない）

    記録（`_undo_log`）は消さない。`revert_all` は最後に素の値を書き戻すので、
    ここで剥がした後に呼んでも結果は同じ。
    """
    entries = list(_undo_log())
    first: dict = {}
    for entry in entries:
        first.setdefault((id(entry[1]), entry[2]), entry)
    dropped: list[str] = []
    for label, owner, name, restore, existed in first.values():
        try:
            current, descriptor = _current(owner, name)
            value = current
            for _ in range(32):
                if value is None or not is_ours(value):
                    break       # 素の関数（または属性が無い）
                if getattr(value, GENERATION_MARK, None) == _generation:
                    break
                module = getattr(value, HOOK_MODULE_MARK, _NO_MARK)
                if module is _NO_MARK or module in _KEEP_ACROSS_GENERATIONS:
                    break
                value = getattr(value, "__original__", None)
            if value is current:
                continue
            bottom = value is None or not is_ours(value)
            if bottom and not existed:
                # 前の世代が新設した名前か、継承しただけの属性に置いた層。持ち主の辞書から消す
                # （基底の写しを置くと、基底に今の世代が当てた層をサブクラスだけ素通りする）
                if _had_own(owner, name):
                    delattr(owner, name)
                value = _current(owner, name)[0]
            elif descriptor is None:
                setattr(owner, name, value)
            else:
                # 素まで戻ったなら、最初に控えた生の値（デスクリプタごと）を戻す。
                setattr(owner, name, restore if _plain(restore) is value
                        else descriptor(value))
            if value is not None:
                rebind_aliases(current, value,
                               skip=owner if isinstance(owner, type(sys)) else None,
                               scope=_alias_scope(label, True))
            dropped.append(label)
        except Exception:
            log_exc("cannot drop the stale layer on {}".format(label))
    if dropped:
        log("dropped {} layer(s) left by earlier injections: {}".format(
            len(dropped), ", ".join(dropped[:8]) + (" ..." if len(dropped) > 8 else "")))
    return dropped


# 保存の関所（`modnpc` / `modfacility` / `prices`）の書き手。部品の名前 → MOD が渡した `write`。
# 関所の包みは立てたときの `write` を閉じ込める。ローダが前の世代の関所を MOD より先に立て直すと
# （`__init__._keep_save_gates`）、関所の行が MOD のログからローダのログへ移ってしまうので、
# ローダは `gate_writer` の中継を渡し、部品の `install` は呼ばれるたびに `note_gate_writer` で書き手を置く。
_GATE_WRITERS_ATTR = "__instantale_gate_writers__"


def _gate_writers() -> dict:
    return _state.process_store(_GATE_WRITERS_ATTR, {})


def note_gate_writer(name: str, write) -> None:
    """関所の部品 `name` の行を、これからは `write` へ書く（`install` が呼ぶ）。中継そのものは置かない。"""
    if write is not None and not getattr(write, "_iml_gate_forward", False):
        _gate_writers()[name] = write


def gate_writer(name: str, fallback):
    """関所の部品 `name` の行を、その時に置かれている書き手へ渡す関数。無ければ `fallback`。"""
    def forward(msg):
        target = _gate_writers().get(name) or fallback
        if target is not None and target is not forward:
            target(msg)
    forward._iml_gate_forward = True
    return forward


def active() -> list[str]:
    """今当たっているパッチの一覧。調査用。"""
    return [entry[0] for entry in _undo_log()]


def _short(obj: Any) -> str:
    """ログに出す用の短い名前。Nuitka の関数は repr が長くなるので使わない。"""
    try:
        return getattr(obj, "__qualname__", None) or getattr(obj, "__name__", None) or type(obj).__name__
    except Exception:
        return "<?>"
