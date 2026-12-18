# -*- coding: utf-8 -*-
"""mod ローダ本体。ゲームの Python インタプリタ（CPython 3.10）の中で動く。

tools/injector.py がこのディレクトリを sys.path に追加して
boot() を呼ぶことで読み込まれる。
ここから先はゲームと同じプロセス・同じインタプリタなので、
ここで例外を投げるとゲームを巻き込む。
そのため mod が失敗した場合はログに残して次へ進むだけにしてあり、外へは投げない。

ディレクトリ構成:

    instantale_modloader/   このパッケージ（ローダ + パッチ API + リコン）
    mods/                   1つの修正につき1フォルダ
    mods/load_order.json    適用順（"order"）と無効一覧（"disabled"）

mod は1フォルダで、名乗りは `mod.json`、中身は入口の `.py`:

    mods/mini_quest/mod.json      {"entry": "quest.py", "name": ..., ...}
    mods/mini_quest/quest.py      入口。apply(ctx) を定義する

    def apply(ctx):
        @ctx.wrap("モジュール名:関数名")
        def 好きな名前(orig, *args, **kwargs):
            ...
            return orig(*args, **kwargs)

`mod.json` は `entry` 以外すべて任意。
名乗り（name / description / version / author / kind）は書いてあればログや
GUI に出るだけだが、次の5つは動作に関わる:

    "api": 1                        前提にしているローダ API（下の API を参照）
    "after": ["101_fix_..."]         適用順の制約（_sort_dependencies）
    "settings": {...}               GUI から変えられる設定の宣言（config.py）
    "debug": true                   開発者向け。デバッグモードのときだけ動く（discover）
    "superseded": "main_024"        本体がその版で同じ修正を取り込んだので降ろした
                                    （別の MOD が取り込んだときはその MOD の名前。"127_llm_response_speed"）

`"state": ["npc_profiles"]` はその MOD の記録の置き場所（`state/` からの相対）。
GUI の行の右クリック「state/ を開く」が開く先で、読み込みには関わらない。

`kind` は mod 自身が名乗る種別（`KINDS` の1つ。GUI の「種別」列に出る。表示だけで
読み込みの扱いは変えない）。

`debug` と`superseded` は**読み込みの扱いが同じ**（どちらもデバッグモードのときだけ動く）。
分けてあるのは伏せた理由が違うからで、GUI が表示で見分ける。
計測のために作ったものと、要らなくなった修正とが同じ見た目で並んでいると、
次にゲームが更新されたときに「どれを試しに戻すか」が分からなくなる。

名乗りをコード側の変数ではなく JSON に置いているのは、**一覧を作るために mod を
import しない**ため（GUI は無効な mod も壊れた mod も、走らせずに一覧へ出せる）。
上の5つも同じ理由でここに置いてある。
適用順も API の可否も伏せるかどうかも、
コードを1行も走らせる前に決まっていなければならない。

ctx に何があるかは下の ModContext を参照。
パッチの当て方は patch.py に詳しく書いてある。

インジェクタを実行し直すとこのパッケージも mod も全て読み込み直されるので、
「mod を編集する → もう一度注入する」が開発時のループになる。
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
import uuid

__version__ = "1.24.2"

# mod との契約。`mod.json` の "api" がこれと突き合わされる。
#
# `__version__` とは別に持っている。前者はこの配布物の版で、上がっても mod が
# 壊れるとは限らない。こちらは**壊れる変更のときだけ**動かす番号で、だからこそ
# 判定へ使える情報になる。上げるのは次のような場合:
#
#   ctx のメンバを削除・改名 / 引数の順序や意味の変更 / 既定値の変更
#   （alias_scan, required）/ on_ready のキー導出の変更 / ui.Screen の signature 変更
#
# 上げないのは: ctx へのメンバ追加 / 省略可能な引数の追加 / ログ書式 / 内部の整理。
#
# ゲーム側のバージョンを mod に宣言させないのとは事情が違う（TECH.md §3.7）。
# ゲームの版は信頼できる形で取れず、依存先が在るかは実行時に確かめられる
# （台帳の UNRESOLVED）。ローダ API はその逆で、版は自分のコードにあるので確実に
# 取れる一方、**意味の変化は hasattr では捕まえられない**。
API = 1

# まだ受け入れる最古の API。
# ここを上げると、それより古い mod は読み込まずに撥ねる。
MIN_API = 1

# "api" を書いていない mod をどう扱うか。
# この番号が導入された時点では外部の mod が存在しなかったので、
# 「無い＝1」と定義できる。
# 後から入れると「API
# 1 向けに書かれた」と「作者がこの項目を知らなかった」が区別できなくなる。
DEFAULT_API = 1

# ゲーム自身のトップレベルモジュール。
# 最初のリコンで確認した。
# 「ゲーム以外を除外する」ではなく「ゲームのものを列挙する」形にしている。
# 配布物には約 4200 のモジュールが入っており、
# 除外方式では click / joblib / keyring / dill /
# pygments といった同梱ライブラリが紛れ込む。
# さらに悪いことに "__main__" は sys.stdlib_module_names に含まれるため、
# 標準ライブラリを除外すると
# instantale.py 本体（＝最も重要な対象）まで落ちてしまった。
# ここに置いているのは、patch.py（エイリアス張り替えの範囲）と
# recon.py（ダンプ対象の選別）の両方が同じ表を見るため。
GAME_TOPLEVEL = {
    "__main__",                      # instantale.py。約1万行のメインモジュール
    "scripts",                       # scripts.hud.*, scripts.llm.*, scripts.items ...
    "Embedding",
    "image_generation",
    "llama_cpp_runtime_completion",
    "sidecar_process",
    "save_area_json",
    "save_world_json",
    "api_key_manager",
    "build_type",
    "sdcpp_cuda",                    # 同梱の stable-diffusion.cpp バインディング
}


def is_game_module(name: str) -> bool:
    return name.split(".")[0] in GAME_TOPLEVEL


# 配布フォルダ直下の書き込み先は3つある。**役割で分けてあり、混ぜない。**
#
#     settings/   設定したこと（mod の設定・GUI の覚え書き・デバッグモード）
#     out/        mod が吐いたもの（ログ・リコン成果物・status.json）
#     state/      mod が持つ永続データ（進行中の道中、依頼の出所、NPC の控え）
#
# 元は out/ が後ろ2つを兼ねていたが、性質が正反対だった。out/ は「消してよい・
# 消せば静かになる」ものの置き場で、GUI は「ログを開く」の案内先として指し、
# logrotate は注入のたびに中身を送る。永続データを同じ場所に置くと:
#
#   * 不具合報告で「out/ を消してから再現してください」と言えない
#     （消すと進行中の依頼や NPC の記憶まで飛ぶ）
#   * 世代管理の対象が「*.log だけ」という但し書きでしか守られない
#   * 掃除のつもりで消したものが、遊びの続きだった
#
# 置き場所を分ければ、どちらも説明が1行で済む。out/ は捨ててよい。state/ は
# セーブと同じ重みで残す。
STATE_DIR_NAME = "state"


def state_dir(runtime_dir: str) -> str:
    """`state/` の場所。`runtime/` の1つ上＝配布フォルダ直下（`settings/` と同じ並び）。"""
    return os.path.join(os.path.dirname(runtime_dir), STATE_DIR_NAME)


#: 書きかけの一時ファイルに付ける拡張子。
#: `write_json()` が使う。
TEMP_SUFFIX = ".tmp"


def write_text(path: str, text: str, *, report=None) -> bool:
    """テキストを**壊れないように**書く。書けたら True、書けなければ False。

    **残すデータを書くときは必ずここを通すこと。**
    `open(path, "w")` は開いた時点でファイルを切り詰めるので、
    素朴に書くと書いている途中で落ちた瞬間に中身が壊れる。
    読む側は壊れた JSON を黙って `{}` に倒すのが常なので、**消えたことに気付けないまま次の更新で上書きされる**（NPC の記憶なら
    1人ぶんだけが書かれ、他の全員が消える）。
    ゲームは落ちるものだという前提で作っている（`001_crash_recorder` がある）以上、
    ここは落ちても壊れない形にしておく必要がある。

    やっていることは3つ:

      1. 隣に `名前.<一意な印>.tmp` として書く（本体は最後まで無傷）。
         一時ファイルの名前を書くたびに変えるのは、同じ path へ2本が同時に書くと、
         固定の名前では片方が切り詰めている最中の中身をもう片方が差し替えで正本に入れるため
         （`write_status` は boot と見張りと MOD の `ctx.refresh_status` から呼ばれる）
      2. `flush` + `fsync` で中身をディスクまで落とす。ここを省くと、電源断で
         「差し替えは済んだが中身は空」になりうる
      3. `os.replace` で差し替える。同じフォルダなので不可分に入れ替わる。
         Windows では読み手が正本を開いている間 PermissionError になるので、
         短く数回やり直す（`_replace`）

    **例外を投げない。**
    呼ぶのはゲームのスレッドの中で、書けないことよりゲームを巻き込むことの方が困る。
    成否は戻り値で返す（`311_` の `save_bucket` が採っていた作法をここに寄せた）。

    JSON なら `write_json()` を使う。
    こちらを直に使うのは、1行1レコードの記録（`122_` の会話ログ）のように
    JSON 文書1つではないものを書くとき。
    """
    tmp = None
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        handle, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".",
                                       suffix=TEMP_SUFFIX, dir=parent or None)
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        _replace(tmp, path)
        return True
    except Exception:
        (report or log_exc)("cannot write {}".format(path))
        if tmp is not None:
            try:
                os.remove(tmp)      # 書きかけを残さない（残しても実害は無い）
            except Exception:
                pass
        return False


#: 差し替えを PermissionError でやり直す回数と間隔（秒）。
REPLACE_RETRIES = 5
REPLACE_RETRY_WAIT = 0.05


def _replace(src: str, dst: str) -> None:
    """`os.replace` を、Windows の一時的な PermissionError だけ短くやり直す。

    Python の `open` は FILE_SHARE_DELETE を付けずに開くので、読み手（GUI・別の MOD）が
    正本を開いている間は差し替えが拒まれる。1回で諦めると、控えの更新が黙って1回落ちる。
    """
    for _ in range(REPLACE_RETRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(REPLACE_RETRY_WAIT)
    os.replace(src, dst)


def write_json(path: str, data, *, indent: int = 1, sort_keys: bool = False,
               report=None) -> bool:
    """JSON を壊れないように書く。書けたら True、書けなければ False。

    差し替えの作法は `write_text()` にある。
    分けてあるのは、**JSON にできない記録**（1行1レコードの会話ログなど）にも同じ安全さが要るため。規則を 2箇所に書かないよう、
    土台はテキスト側に置いて JSON はその上に載せている。

    `default=str` を付けてあるのは、記録に日時や
    `Path` が紛れても書けなくならないようにするため。
    **書けないより、文字列になってでも残る方がよい。**
    """
    try:
        text = json.dumps(data, ensure_ascii=False, indent=indent,
                          sort_keys=sort_keys, default=str) + "\n"
    except Exception:
        (report or log_exc)("cannot serialise {}".format(path))
        return False
    return write_text(path, text, report=report)


def read_json(path: str, default=None, *, report=None):
    """JSON を読む。無ければ `default`。**在るのに読めなければ、記録してから** `default`。

    読めない理由は2つに割れていて、**同じ扱いにしてはいけない**:

        無い（`FileNotFoundError`）   初回・正常。黙って `default` でよい
        在るのに読めない              一時的なロック（ウイルス対策・インデクサ）
                                      か破損。黙って倒すと「無かったこと」になる

    後者が危ないのは、読んだ側が**その結果を次の書き込みの土台にする**から。
    `write_json()` でいくら壊れない書き方をしても、
    読み側が壊れた控えを黙って `{}` に倒せば、
    次の書き込みは空に近い正本を**無傷で**作ってしまう。壊れずに、静かに失われる。
    だからここは必ず記録を残す。

    倒した先が `default` なのは変わらない（読めない控えのために
    mod を止めるほうが損害が大きい。
    `load_order.json` が壊れていても必ず動かすのと同じ判断）。
    変わるのは**消えたことが後から分かる**ことだけ。

    BOM 付きの UTF-8 も読む（`utf-8-sig`）。控えと設定は手で直せるので、
    エディタが BOM を付けて保存すると読めず、`default` から作り直されて上書きされていた。
    書くほうは BOM を付けない（`write_json`）。
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except Exception:
        (report or log_exc)("cannot read {}".format(path))
        return default


# 「まだ import されていないモジュール」を待つ見張りの設定。
# ゲームは LLM 系モジュールを最初のリクエストまで import しないので、
# 起動直後に注入すると llama 系のフックが1つも載らない。
# 詳しくは _arm_deferred。
DEFERRED_POLL = 5.0          # sys.modules を見に行く間隔（秒）
DEFERRED_TIMEOUT = 3600.0    # ここまで来なければ諦める（1時間）
MAX_DEFERRED_BOOTS = 8       # 当て直しの上限。暴走よけ

# 画面を開いたときに初めて import されるモジュール（TECH.md §3.4）。
# ここ宛ての保留は段階適用の待ちに数えず（台帳の `on_demand`）、`DEFERRED_TIMEOUT` で諦めずに見張り続ける。
ON_DEMAND_MODULES = (
    "scripts.hud.hud_world_bulk",       # 世界の一括生成の「開始／再開」
    "scripts.world_bulk_backend",       # 同上
)

# ローダの状態。
# 再注入のたびに作り直される。
# ゲーム側に残っているパッチとの対応付けは generation（下の boot を参照）で行う。
_state: dict = {
    "booted": False,
    "boot_count": 0,
    "api": API,
    "version": __version__,
    "out_dir": None,
    "state_dir": None,
    "log_path": None,
    "mods": {},
    # mod フォルダ名 -> マニフェスト（名乗り / api / settings / 適用順の制約）。
    "manifests": {},
    # mod フォルダ名 -> その mod に実際に効いている設定値（config.py）。
    "settings": {},
    # discover() が見つけた宣言と実体のずれ。
    # status() から GUI に出す。
    "problems": [],
    # この boot で ctx.on_ready() に積まれた処理。
    # mod の適用が全部済んでから流す。
    "ready": [],
    # 見張りが mod を当て直した回数。
    # boot() では数え直さない（上限の判定に使う）。
    # 手で注入し直すとローダごと読み直されるので、そこで 0 に戻る。
    "deferred_boots": 0,
    # 前の boot までに書いた定型の行（`log_unrepeated`）。この注入の中だけで持つ。
    # 手で注入し直すとローダごと読み直され、ログも世代送りされるので、そこで空に戻る。
    "logged_before": set(),
    # この boot で書いた定型の行。boot の頭で `logged_before` へ移す。
    "logged_now": set(),
    # この boot で書かずに済ませた定型の行の数。
    "repeats": 0,
    # `log()` が書いた行の数。MOD の適用中に何か書いたかを見るのに使う。
    "lines_written": 0,
    # この注入で振った世代（boot ごとに1つ。遅れて当て直す boot の分も並ぶ）。
    # 手で注入し直すとローダごと読み直されるので、そこで空に戻る。
    "generations": [],
    # この boot で置き換えた「同じ注入の前の boot の層」の数（`note_replaced`）。
    "replaced_own": 0,
    # MOD の適用まで済んだ最後の世代（`_end_grace`）。次の boot が引き継ぎの元にする。
    "settled_generation": None,
    # 当て直しの間だけ、登録を引き継ぐ前の世代（`graced`）。それ以外は None。
    "grace": None,
}

# `ctx.logger(span="injection")` の覚え（(MOD, ファイル名, span_key) -> 打ち切りの数・書いた本文）。
# `_state` と同じくモジュール変数にしてある。遅れて当て直す boot は同じモジュールの `boot()` を
# 呼ぶので残り（`_deferred_loop`）、手で注入し直すとブートストラップがローダを sys.modules から
# 落として読み直すので空に戻る（tools/injector.py の BOOTSTRAP_TEMPLATE）。
# `_state` に入れないのは、`status()` の写しに MOD の本文の集合が混ざらないようにするため。
_LOGGER_SPANS: dict = {}
_LOGGER_SPANS_LOCK = threading.Lock()


def _logger_span() -> dict:
    """`ctx.logger` の1つの span の覚え。used は cap に数えた行、seen は unrepeated、last は dedup。"""
    return {"lock": threading.Lock(), "used": 0, "noticed": False, "seen": set(), "last": None}

# on_ready の「もう実行した」印を置く場所。
# sys に生やしているのは、**注入し直すとこのモジュール自体が読み込み直される**ため。
# ここをモジュール変数にすると印ごと消えて、
# 再注入や遅延再適用のたびに
# 1回きりのはずの処理（溜まった状態の掃除など）が走り直してしまう。
# sys はプロセスに1つしか無く、誰かが読み直すこともない。
_ONCE_ATTR = "__instantale_ready_once__"


def _once_store() -> set:
    from . import state as _state_mod
    return _state_mod._process_value(_ONCE_ATTR, set)


# 積んだがまだ走っていない on_ready（キー → 積んだ世代）。印と同じ理由で sys に置く。
# 印は積んだ時点で立つので、`delay` の間に注入し直すと、新しい世代は「済み」として積まず、
# 古い世代の関数（読み直す前のコード）だけが後から走っていた。キーに世代を混ぜる MOD では両方が走った。
# 走る時点で世代が替わっていたら捨て、新しい世代はここを見て積み直す（`on_ready` / `_dispatch_ready`）。
_PENDING_ATTR = "__instantale_ready_pending__"


def _pending_store() -> dict:
    from . import state as _state_mod
    return _state_mod.process_store(_PENDING_ATTR, {})


def reset_once(prefix: str | None = None) -> int:
    """`on_ready` の「もう実行した」印を捨てる。**開発中の逃げ道**。

    印はプロセスに残るので、注入し直しても1回きりの初期化は二度と走らない。
    それが本来の意図だが、その初期化そのものを直しているときは邪魔になる。
    `prefix` を渡すとその mod のぶんだけ落とす。

    捨てるのは印だけで、**既に起きた副作用は戻らない**。
    もう一度走らせても問題ない処理かどうかは呼ぶ側が判断すること。
    """
    store = _once_store()
    victims = {k for k in store if prefix is None or k.startswith(prefix)}
    store -= victims
    if victims:
        log("on_ready: dropped {} once-mark(s){}".format(
            len(victims), "" if prefix is None else " for " + prefix))
    return len(victims)


# --------------------------------------------------------------------------
# ログ出力
# --------------------------------------------------------------------------
def log(msg: str, *, level: str = "INFO") -> None:
    line = "[{}] {:<5} {}".format(datetime.datetime.now().isoformat(timespec="milliseconds"),
                                  level, msg)
    # ファイルと stderr の両方に出す。
    # どちらも失敗する可能性があるので（出力先が未設定、stderr が閉じている等）、
    # 別々に握り潰す。
    # ログのせいでゲームを落とすのは本末転倒なので。
    path = _state.get("log_path")
    _state["lines_written"] = _state.get("lines_written", 0) + 1
    if path:
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:
            pass
    try:
        sys.stderr.write("[modloader] " + line + "\n")
    except Exception:
        pass


def _log_line(text) -> None:
    """窓口の既定の書き先（ローダの内部用）。`modloader.log` へ、頭が `WARN` なら WARN の段で書く。投げない。

    窓口の記録は、どの MOD が先に包んだかで行き先を変えないため `modloader.log` に書く。
    `defeat` / `equipment` / `guards` に同じ本体が写されていた。
    """
    try:
        log(text, level="WARN" if text.startswith("WARN") else "INFO")
    except Exception:
        pass


def log_unrepeated(msg: str, *, level: str = "INFO") -> bool:
    """定型の行（包んだ・層を置き換えた・別名を張り替えた・設定・適用した・重なり・MOD の INFO 行）を書く。書いたかを返す。

    **前の boot で同じ行を書いていれば書かない。**
    1回の注入で、遅れて当て直す boot が何度か走る（モジュールや `__main__` のクラスが
    後から揃うたび）。そのたびに全 MOD が当て直され、`wrapped` / `replacing` などが
    同じ文面で並び直していた（実測。1回の起動で boot 4回・約7,600行・約940KB、
    2回目以降の boot の行の多くが前の boot と同じ文面）。

    同じ boot の中の重複は書く。`wrapped` の行には MOD の名前が無く、どの MOD の包みかは
    後ろに続く `applied: <MOD>` の並びで読むので、2本の MOD が同じ対象を包んだ行を
    1つに潰すと読めなくなる。
    ERROR と WARN はここを通さない（`log` で毎回書く）。
    先送り（`defer ...`）も通さない。どの boot でも、その boot で待っているフックを1件ずつ書く。
    """
    before = _state.setdefault("logged_before", set())
    now = _state.setdefault("logged_now", set())
    if msg in before:
        _state["repeats"] = _state.get("repeats", 0) + 1
        return False
    now.add(msg)
    log(msg, level=level)
    return True


def mod_log(msg, *, level: str = "INFO") -> None:
    """MOD の `ctx.log`。INFO の行は `log_unrepeated` を通す（WARN と ERROR は毎回書く）。

    MOD の多くは apply のたびに設定の要約を1行書く（`… installed; …` / `… state=…`）。
    遅れて当て直す boot でも同じ文面が並び直していた（実測。2回目の boot で168行中136行、
    3回目で171行中155行が前の boot と同じ文面。modloader.log の MOD の行は9日で約5.7MB）。
    """
    if level == "INFO":
        log_unrepeated(str(msg))
    else:
        log(msg, level=level)


def _roll_logged_lines() -> None:
    """boot の頭で呼ぶ。前の boot で書いた定型の行を控えへ移し、数えを0に戻す。"""
    _state.setdefault("logged_before", set()).update(_state.get("logged_now") or ())
    _state["logged_now"] = set()
    _state["repeats"] = 0
    _state["replaced_own"] = 0


def note_replaced(generation) -> bool:
    """置き換えた層が**この注入の前の boot** のものなら数えて True。

    遅れて当て直す boot は、前の boot で自分が当てた層を全部置き換える。
    これは当て直しの定義どおりで、対象ごとに書いても読むことが無い
    （実測。1回の起動で `replacing` が約400行、全部この形だった）。
    boot の終わりに件数だけ書く。
    前の注入（手で注入し直す前）の層なら False を返し、呼び側が対象ごとに書く。
    """
    earlier = (_state.get("generations") or [])[:-1]
    if generation is not None and generation in earlier:
        _state["replaced_own"] = _state.get("replaced_own", 0) + 1
        return True
    return False


def log_exc(msg: str) -> None:
    """今処理している例外を、トレースバック付きで ERROR として記録する。

    except 節の中から呼ぶこと。
    """
    log(msg + "\n" + traceback.format_exc(), level="ERROR")


def current(ctx) -> bool:
    """登録した ctx が今の世代のものか（`ModContext.superseded` の裏返し）。当て直しの間の引き継ぎは見ない。

    `superseded` を持たない ctx（検査の偽物）と、`superseded` が例外を出した ctx は今の世代とみなす。
    """
    superseded = getattr(ctx, "superseded", None)
    if not callable(superseded):
        return True
    try:
        return not superseded()
    except Exception:
        return True


def graced(ctx) -> bool:
    """当て直しの間だけ引き継いでいる、1つ前の世代の ctx か。

    当て直しは全部の MOD の `apply()` を順に走らせ直すので、数秒かかる。その間、まだ登録し直していない MOD の
    登録は前の世代のものしか無い。それを用済みとして呼ばないと、当て直しの最中に来た読み込みや組み直しが
    その MOD を素通りする（TECH.md §3.6.1）。そこで MOD の適用が済むまでは、1つ前の世代の登録を呼び続ける。
    同じ持ち主が登録し直せばその場で差し替わり、登録し直さなかった持ち主（切った MOD）は適用の終わりに外れる。

    引き継ぐのは、MOD の適用まで済んだ1つ前の世代だけ（途中で止まった世代と、その前の世代は引き継がない）。
    手で注入し直してローダごと読み直したときは、世代の控えが別なので引き継がない。
    """
    grace = _state.get("grace")
    return grace is not None and getattr(ctx, "generation", None) == grace


def alive(ctx) -> bool:
    """登録した ctx をまだ呼んでよいか。今の世代のもの（`current`）か、当て直しの間に引き継いでいるもの（`graced`）。

    窓口は MOD の登録を `ctx` と組で持ち、呼ぶ前にこれで確かめる。
    注入し直した後、前の世代の登録が効き続けないようにするため。
    並びで答えが決まる窓口は、引き継いでいる登録を、適用順でまだ番の来ていない側に並べる
    （`window_entries`・`graced_last`・`gates.Gate.entries`）。
    見張りや包みを立てるかの判断には使わない（`current` か `ctx.superseded()` で見る）。
    """
    return current(ctx) or graced(ctx)


def graced_last(rows: list) -> list:
    """`(持ち主, 登録)` の並び（登録の古い順。登録は `"ctx"` を持つ辞書）で、引き継いでいる登録を後ろへ回す。

    引き継いでいる前の世代の登録は、適用順でまだ番の来ていない MOD のもの。登録し直せば一番新しくなるので、
    先に後ろへ置いておけば、当て直しの途中でも並びが適用順のままになる。当て直しの間でなければそのまま返す。
    """
    if _state.get("grace") is None:
        return rows
    return sorted(rows, key=lambda row: graced(row[1].get("ctx")))


def _begin_grace(previous) -> None:
    """当て直しの始まり。1つ前の世代が MOD の適用まで済んでいれば、その登録を引き継ぐ。"""
    _state["grace"] = previous if previous is not None and _state.get("settled_generation") == previous else None


def _end_grace(generation=None) -> None:
    """引き継ぎを終える。`generation` を渡すのは MOD の適用が済んだとき（次の boot が引き継ぎの元にする）。"""
    _state["grace"] = None
    if generation is not None:
        _state["settled_generation"] = generation


# 小さな窓口（quest_bands / quest_claims / quest_clients / rumors / sheet_text / shop_lineup / talk_affinity / town_events /
# value_limits / wanted）は「sys の属性に {持ち主: (ctx, fn, ...)} → alive で絞る → fn →
# 例外は errors の末尾 20 件」を同じ形で持つ。写すと刈り方や差し替えの並びがずれていったので、
# その3つの手だけをここに置く。何を返すか・どう束ねるかは各窓口が決める。

#: 窓口の `errors` に残す件数（古いものから捨てる）。
WINDOW_ERRORS_KEEP = 20


def window_put(table: dict, owner, entry) -> None:
    """窓口の登録簿 `table` に `owner` の登録を置く。同じ持ち主の登録は差し替えて後ろへ回す。

    後ろへ回すのは、注入し直した後の並びを今の世代の登録の順にするため
    （前の世代の位置に居座ると、並びで決まる窓口の答えが世代をまたいで変わらない）。
    """
    owner = str(owner)
    table.pop(owner, None)
    table[owner] = entry


def window_entries(table: dict, *, newest_first: bool = False) -> list:
    """登録簿 `table` のうち ctx（登録の先頭）がまだ生きているものを `(持ち主, 登録)` の並びで返す。

    写しを返すので、呼んだ関数が登録し直しても回している途中で壊れない。
    """
    items = list(table.items())
    if newest_first:
        items.reverse()
    rows = [(owner, entry) for owner, entry in items if alive(entry[0])]
    if _state.get("grace") is not None:
        # 引き継いでいる前の世代の登録は、適用順でまだ番の来ていない MOD のもの。登録し直せば末尾へ回るので、
        # 今の世代の登録より新しい側に並べておく（当て直しの途中でも、並びが適用順のままになる）。
        rows.sort(key=lambda row: graced(row[1][0]) != newest_first)
    return rows


def window_call(store: dict, label, fn, *args):
    """登録の関数を1つ呼ぶ。`(True, 戻り値)`。投げたら `store["errors"]` に残して `(False, None)`。

    `label` は記録の頭（ふつうは持ち主）。登録した MOD の失敗で窓口を呼んだ側を止めない。
    """
    try:
        return True, fn(*args)
    except Exception as exc:
        errors = store.setdefault("errors", [])
        errors.append("{}: {}: {}".format(label, type(exc).__name__, exc))
        del errors[:-WINDOW_ERRORS_KEEP]
        return False, None


# --------------------------------------------------------------------------
# 各 mod に渡されるコンテキスト
# --------------------------------------------------------------------------
class ModContext:
    """mod が使える機能をまとめたもの。apply(ctx) の ctx がこれ。

    よく使うのは次の5つ:

        ctx.wrap(対象)      元の関数を第1引数で受け取るラッパを付ける
        ctx.patch(対象)     関数を丸ごと差し替える
        ctx.log(文字列)     modloader.log に出す
        ctx.log_exc(文字列) 例外をトレースバック付きで出す
        ctx.out_path(名前)  out/ 以下のパスを作る（親ディレクトリも作成）

    書き込み先は2つあり、**役割で使い分ける**（STATE_DIR_NAME の説明を参照）:

        ctx.out_path(名前)    ログ・調査の出力。消してよいもの
        ctx.state_path(名前)  遊びの続きに要る永続データ。消すと巻き戻るもの

    それに加えて、1回だけ実行したい処理を預けられる:

        ctx.on_ready(関数)  プロセスにつき1回だけ、メインスレッドで実行する

    設定とローダの版:

        ctx.config          この mod に効いている設定値（mod.json の宣言 + 選んだ値）
        ctx.setting(名前)   その1件だけ引く
        ctx.api             ローダ API の番号（下位互換の分岐が要るとき用）
    """

    def __init__(self, out_dir: str, runtime_dir: str, state_root: str | None = None):
        self.out_dir = out_dir
        self.runtime_dir = runtime_dir
        # 既定は配布フォルダ直下の state/。
        # オフライン検証が別の場所を指せるよう引数でも受ける（out_dir と同じ扱い）。
        # 引数名を `state_dir` にしないのは、
        # 場所を決める関数 `state_dir()` を中で呼べなくなるため。
        self.state_dir = state_root or state_dir(runtime_dir)
        self.log = mod_log
        self.log_exc = log_exc
        self.api = API
        self.version = __version__
        # この boot の世代。
        # `superseded()` がこれと今の世代を突き合わせる。
        # boot() が `_state["generation"]` を決めた後にこの ctx を作っている。
        self.generation = _state.get("generation")
        # 今 apply() を実行中の mod ファイル名。
        # boot() が出し入れする。
        # on_ready の既定のキーに使う。
        self._mod: str | None = None
        # その mod の在り処（`runtime/mods` か `local/`）。boot() が `_mod` と一緒に出し入れする。
        # 無ければ `runtime/mods` とみなす。
        self._mod_root: str | None = None

    # -- patch モジュールへの入口 -------------------------------------------
    # ここで遅延 import しているのは循環 import を避けるため。
    # patch.py はこのモジュールから log / log_exc を import している。
    # どちらも、この ctx を作った boot の世代を渡す。用済みの apply() が import の見張りや
    # 別スレッドから遅れて包んでも、今の世代の層として重ならない（`patch._stale_caller`）。
    def patch(self, target: str, **kw):
        from . import patch as _patch
        kw.setdefault("generation", self.generation)
        return _patch.patch(target, **kw)

    def wrap(self, target: str, **kw):
        from . import patch as _patch
        kw.setdefault("generation", self.generation)
        return _patch.wrap(target, **kw)

    def resolve(self, target: str):
        """対象を (持ち主, 属性名, 現在の値) として取り出す。調査用。"""
        from . import patch as _patch
        return _patch.resolve(target)

    def patches(self) -> dict:
        """対象 -> その対象に当てた mod の一覧。

        自分より前に読み込まれた mod が同じ関数を触っているかを、
        apply() の中から確かめられる。
        ファイル名順の適用なので、見えるのは自分より前の分だけ。
        """
        from . import patch_registry as _registry
        return _registry.by_target()

    # -- 設定 ---------------------------------------------------------------
    @property
    def config(self) -> dict:
        """この mod に効いている設定値。`mod.json` の "settings" が宣言したものだけ。

        値はローダが**apply() を呼ぶ前にモジュールの定数へ書き込んである**ので（config.py）、
        普通は `EVENT_MODE` のように定数をそのまま読めばよい。
        こちらを使うのは、宣言した覚えのある名前を一覧で確かめたいときと、
        `apply()` の外（`on_ready` の中など）で値を控えておきたいとき。

        apply() の外では `{}` になる（どの mod の話か決まらないため）。
        """
        if self._mod is None:
            return {}
        return dict(_state["settings"].get(self._mod) or {})

    def setting(self, name: str, default=None):
        """設定を1件引く。宣言されていなければ `default`。"""
        return self.config.get(name, default)

    # -- 1回きりの処理 -------------------------------------------------------
    def on_ready(self, fn, *, key: str | None = None, delay: float = 0.0,
                 force: bool = False) -> bool:
        """`fn` を「このプロセスで1回だけ」「メインスレッドで」実行する。

        apply() は1プロセスの中で**何度も呼ばれる**。
        手で注入し直したときと、未 import のモジュールが現れて当て直したとき（`_arm_deferred`）で、後者は最大
        MAX_DEFERRED_BOOTS 回まで起こりうる。

        パッチを当てる分にはこれで問題ない。
        patch.py の世代管理が前の層を置き換えるので、何度当てても結果は1回分になる。
        困るのは**副作用のある初期化**で、
        apply() の中で直接やると回数ぶん繰り返される:

            溜まった「迷子の曲」の掃除、状態ファイルの初期化、スレッドの起動

        そういう処理をここへ預ける。
        同じキーで2回目以降に積まれたものは黙って捨てられる（戻り値 False）。

        実行は Kivy の Clock 経由にしてある。
        ゲームの状態を触ってよいのはメインスレッドだけで、
        `boot()` 自体は注入したリモートスレッドの上で走っているため。
        Clock が無い環境（オフライン検証など）ではその場で呼ぶ。

        キーの既定は「mod ファイル名 + 関数名」。
        同じ mod の中で複数の on_ready を使い分けたい場合や、
        mod をまたいで1回にしたい場合は `key` を明示する。

        `force=True` は印を無視して積み直す。
        **開発中の逃げ道**で、
        注入し直しても初期化がもう走らない（印はプロセスに残る）のを抜けるためにある。
        配布する mod に書いてはいけない。
        遅延当て直しのたびに副作用が起きる。
        """
        name = key or "{}:{}".format(
            self._mod or "<loader>",
            getattr(fn, "__qualname__", None) or getattr(fn, "__name__", repr(fn)))
        store = _once_store()
        pending = _pending_store()
        generation = _state.get("generation")
        # 印を「積んだ時点」で付ける。
        # 実行時に付けると、実行前にもう一度
        # boot() が走ったときに二重に積まれる（Clock はまだ流していない）。
        # ただし前の世代が積んでまだ走っていないものは、その世代が捨てるので積み直す。
        waiting = pending.get(name)
        if name in store and not force:
            if waiting is None or waiting == generation:
                log("on_ready: {} already done in this process; skipped".format(name))
                return False
            log("on_ready: {} was still waiting from an earlier boot; queued again".format(name))
        elif force and name in store:
            log("on_ready: {} forced (the once-mark was set)".format(name), level="WARN")
        store.add(name)
        pending[name] = generation
        _state["ready"].append((name, fn, delay))
        if "ready_dispatched" in _state and _state["ready_dispatched"] == generation:
            # この世代の分はもう流し終えた（apply の外・流した後の on_ready の中・フックから呼ばれた）。
            # 積むだけだと、この世代では二度と流れないまま印だけが立つので、その場で流す
            _dispatch_ready()
        return True

    # -- 自分より新しい注入が来たか ------------------------------------------
    def superseded(self) -> bool:
        """この apply() が仕掛けたものが**用済みか**。降りるべきなら True。

        `apply()` は1プロセスの中で何度も走る（手での再注入と、遅延当て直し）。
        パッチは
        patch.py の世代管理が前の層を置き換えるので重ならないが、**自分で回し続けるもの**は誰も止めてくれない:

            自前のスレッド（`while True:` の見張り）
            `Clock.schedule_interval` の繰り返し

        `revert_all()` は Clock の予約もスレッドも取り消せないので、
        放っておくと注入のたびに1本ずつ積み上がり、全員が同じログへ書き、
        全員が同じ状態を触る。
        そこで**自分で降りる**:

            def watch():
                while not ctx.superseded():     # スレッド
                    ...
                    time.sleep(POLL)

            def poll(_dt):
                if ctx.superseded():
                    return False                # Clock から外れる
                ...
                return True

        判定は2つ。
        同じローダで別の boot が走った（`generation` が変わった）か、
        注入し直されて**ローダ自体が読み込み直された**か。
        後者では自分が握っている `_state` はもう誰も更新しないので、
        世代の比較だけでは気付けない（`sys.modules` の中身が別の
        `_state` を持っているかで見分ける）。

        ローダの遅延設置（`_superseded`）と同じ判定をそのまま出したもの。
        MOD 側で `sys` に合言葉を置いて代用すると、
        置き場所も判定も MOD ごとにばらつく上、**2つ目の判定が抜けたものが混ざる**。

        `apply()` の外でも呼べる（世代は ctx が作られた時点で控えてある）。
        """
        return _superseded(self.generation)

    def wait_booted(self, timeout: float = 60.0) -> bool:
        """当て直し（boot）が走っていれば、終わるまで待つ。走っていない・待てたら True、時間切れなら False。

        ゲームの裏のスレッドで、ほかの MOD の宣言や登録を数える前に呼ぶ（TECH.md §3.1.3）。
        当て直しの最中は、適用順で後ろの MOD がまだ apply し直しておらず、宣言が一時的に無く見える。
        boot の錠を取ってすぐ放すだけで、錠を持ったまま戻らない。
        メインスレッドからは待たない（画面が止まる）。そのときは走っていなければ True、走っていれば False。
        boot の中（apply の中）から呼べば、同じスレッドが錠を持っているので待たずに True。
        """
        lock = _boot_lock()
        if threading.current_thread() is threading.main_thread():
            got = lock.acquire(blocking=False)
        else:
            got = lock.acquire(timeout=max(0.0, float(timeout)))
        if got:
            lock.release()
        return bool(got)

    def refresh_status(self) -> str | None:
        """`out/status.json` を今の台帳で書き直す。書けたらそのパス。

        `boot()` は最後に一度だけ書き出して降りるので、
        **その後に設置したフック**（`apply()` を抜けた後の見張りスレッドが
        `ctx.wrap` するもの）は報告に出ない。
        台帳には載っているのにファイルが古い、という食い違いになる。
        遅れて設置した側からこれを呼べば揃う。

        `apply()` の中では呼ばない。
        まだ他の mod が控えている段階で書いても、次の boot の締めで
        上書きされるだけで意味が無い。
        """
        return write_status(self.out_dir)

    def out_path(self, *parts: str) -> str:
        """out/ 以下のパスを返す。親ディレクトリは先に作っておく。

        **消してよいもの**の置き場。
        ログ・調査の出力・status.json。
        注入のたびに `tools/logrotate.py` が直下の `*.log` と `*.jsonl` を1世代送る。
        遊びの続きに要るものは `state_path()` へ。
        """
        path = os.path.join(self.out_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def logger(self, name: str, *, tag: str = None, stamp: bool = True,
               label: str = None, cap: int = None, dedup: bool = False,
               span: str = "apply", unrepeated: bool = False, cap_notice: str = None,
               span_key=None):
        """この MOD 専用のログ関数を作る。`out/<name>` に1行ずつ追記する。

            write = ctx.logger("quest_offer.log")
            write("offered 3 quest(s)")     # -> [YYYY-MM-DDThh:mm:ss.mmm] offered ...

        **MOD のログはローダのログ（`ctx.log`）と分ける。**
        何が起きたかはその MOD の記録に残したいが、
        `modloader.log` は全 MOD の共用なので、
        混ぜると1本を追うのに他の全部を読むことになる。

        | 引数 | |
        |---|---|
        | `tag` | 時刻と本文の間に**そのまま**挟む印（区切りの記号も込みで渡す）。`"[FLAGFIX]"` なら `[時刻] [FLAGFIX] 本文`、`"quest-end:"` なら `[時刻] quest-end: 本文` |
        | `stamp` | 時刻を付けるか。既定 True。自分で時刻を組み立てて渡す記録では False |
        | `label` | 書けなかったときに `modloader.log` へ出す名前。既定は MOD のフォルダ名 |
        | `cap` | この関数からの書き込みをこの行数で打ち切る。毎フレーム呼ばれる場所からの記録用（`note = ctx.logger(名前, cap=N)` の形で、無制限の `write` と併用する）。既定は無制限 |
        | `dedup` | **直前と同じ本文なら書かない。** 結末が変わったときだけ1行出る。会話の LLM は1ターンに何度も回るので、注入の結末をそのまま書くとログが会話で埋まる。`cap` が「N 行で打ち切る」なのに対し、こちらは「変わるまで黙る」 |
        | `span` | 下の3つ（`cap` の数・`unrepeated` の覚え・`dedup` の直前の本文）を持つ期間。既定 `"apply"` はこの関数ごと（apply のたびに作り直す）。`"injection"` は注入の間ずっと |
        | `unrepeated` | **この span の中で既に書いた本文と同じ行は書かない。** `dedup` と違い、直前だけでなく前に書いたどの行とも比べる。設定の要約のような定型の行用 |
        | `cap_notice` | `cap` を超えた最初の1行の代わりに1回だけ書く行（`tag` と時刻は付く）。既定は何も書かない |
        | `span_key` | `span="injection"` で、同じ MOD・同じ `name` の記録を別々に数えたいときの呼び分けの鍵。既定 None |

        `span="injection"` は、遅れて当て直す boot（1回の注入で何度か走る）をまたいで覚えを残す。
        apply のたびに作り直す既定の span だと、当て直しのたびに `cap` が満タンに戻り、
        設定の要約が同じ文面で並び直す。覚えはローダのモジュール変数 `_LOGGER_SPANS` に
        (MOD, `name`, `span_key`) の鍵で置く。手で注入し直すとローダごと読み直されるので空に戻る。
        注入はふつうログの世代送りの境目なので（tools/injector.py の `rotate_logs`）、
        新しいログの頭にもう一度書かれる。世代送りを切っているときと、`--unload` と、
        watcher が起動時に既に動いていたゲームへ注入し直すときはログが続くので、
        同じ行が同じファイルにもう一度出る（`log_unrepeated` と同じ寿命）。

        そろえた写しは2通り。`cap` と `cap_notice` は 129・134・409・410・411 の note
        （LOG_LIMIT 行の後に「以降は件数だけ数える」を1回）。写しは数を sys に置いていたので、
        手で注入し直した後の新しいログには1行も出なかった。こちらは注入ごとに数え直す。
        `unrepeated` は 104・111・129・142・405 の「前に書いた設定の行と同じなら書かない」。
        写しは sys に置いてログの身元（st_dev, st_ino）で入れ替わりを見ていた（142 は見ない）。
        こちらは身元を見ずに注入で区切る。ローダは注入ごとに読み直され、boot ごとには読み直されない。

        判定の順は `dedup` → `unrepeated` → `cap`。書かなかった行は枠を食わない。
        `unrepeated` と `dedup` が比べるのは時刻と印を付ける前の本文。
        `unrepeated` の覚えは件数で打ち切らないので、毎回違う本文が来る記録には使わない
        （鍵ごとに1回だけ書くなら `ctx.once`。覚えの件数に上限を置ける）。

        `tag` を逐語にしてあるのは、**既にあるログの見た目を変えないため**。
        角括弧の形（`[BGMFIX]`）と区切りの形（`quest-end:`）が両方使われていて、
        どちらも実機の記録として GAME.md / VERIFICATION_LOG.md に引用されている。
        ここで体裁を揃えると、その引用が次のプレイのログと一致しなくなる。

        書けなくても**例外にしない**（`ctx.log_exc` に残して素通り）。
        呼ぶのはゲームのスレッドの中で、
        記録が取れないことよりゲームを巻き込むことの方が困る。
        ログの追記なので `write_text()` の
        tmp→replace は通さない（1行ずつ足すだけで、壊れても捨てられる。
        TECH.md §3.11.1 の表）。

        **`out/` へ書くこと自体に意味がある。**
        注入のたびに `tools/logrotate.py` が1世代送るので、
        1回のプレイぶんだけが残る。

        以前はこの7行が**42本の
        MOD に写されていた**（時刻付き・印付き・時刻なし・錠付きの4通りに枝分かれした状態で）。
        写して回るものはローダの語彙（TECH.md §3.2.3）。
        """
        path = self.out_path(name)
        whose = label or (self._mod or "mod")
        if span not in ("apply", "injection"):
            log("{}: unknown logger span {!r}; using 'apply'".format(whose, span), level="WARN")
            span = "apply"
        if span == "injection":
            with _LOGGER_SPANS_LOCK:
                memo = _LOGGER_SPANS.setdefault(
                    (self._mod or label or "<loader>", name, span_key), _logger_span())
        else:
            memo = _logger_span()
        lock = memo["lock"]

        def write(text):
            try:
                line = str(text).rstrip("\n")
                with lock:
                    # dedup と unrepeated は cap より**先**に見る。
                    # 逆にすると、書かなかった行が枠を食って
                    # `cap=10, dedup=True` が「1行書いて終わり」になる。
                    if dedup:
                        # 時刻と印を付ける**前**の本文で見る。
                        # 付けた後だと時刻が毎回違うので、同じ結末でも別物になる。
                        if line == memo["last"]:
                            return
                        memo["last"] = line
                    if unrepeated and line in memo["seen"]:
                        return
                    if cap is not None and memo["used"] >= cap:
                        # 打ち切りの知らせは本文の代わりに1回だけ。覚え（seen）には足さない。
                        if cap_notice is None or memo["noticed"]:
                            return
                        memo["noticed"] = True
                        line = str(cap_notice).rstrip("\n")
                    else:
                        if cap is not None:
                            memo["used"] += 1
                        if unrepeated:
                            memo["seen"].add(line)
                    if tag:
                        line = "{} {}".format(tag, line)
                    if stamp:
                        line = "[{}] {}".format(
                            datetime.datetime.now().isoformat(timespec="milliseconds"),
                            line)
                    with open(path, "a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
            except Exception:
                self.log_exc("{}: write failed".format(whose))

        return write

    def once(self, write, prefix: str = "", limit: int = None, *, store=None):
        """同じ鍵の行を1回だけ書く関数を作る。`fn(key, text=None) -> bool`（書いたか）。

            warn_once = ctx.once(write, prefix="WARN ")
            warn_once(("area", key, area_id), "cannot place the house in {}".format(area_id))
            note_once = ctx.once(write, limit=200)
            note_once(line)                     # 鍵を省くと本文そのものが鍵

        毎フレーム・1手ごとに来る所からの「見つからない」「当てられない」の記録用。
        `ctx.warner` と違い、行き先は渡した `write`（ふつうは `ctx.logger` の戻り値）で、
        `ctx.logger(dedup=True)` と違い、直前だけでなく前に書いたどの鍵とも比べる
        （2種類の行が交互に来ても溢れない）。

        | 引数 | |
        |---|---|
        | `write` | 書く関数。1引数で呼ぶ |
        | `prefix` | 本文の前に**そのまま**付ける文字列（区切りの空白も込みで渡す。`"WARN "` など） |
        | `limit` | 覚える鍵の数の上限。超えたら覚えを全部捨ててから覚え直す。既定は無制限 |
        | `store` | 覚えを置く集合。既定は新しい集合（この関数が生きている間だけ覚える）。注入をまたいで覚えたいときは、MOD が sys に置いた集合を渡す |

        戻り値の関数の `forget(*keys)` は鍵の覚えを落とす（直ったら次にまた出す）。
        鍵を渡さなければ全部落とす（ロードで周回が替わったときなど）。`seen` は覚えの集合。

        鍵は本文と別に渡せる（理由ごとに1回。本文に毎回変わる数を含めても溢れない）。
        覚えは書く前に付ける。`write` が投げたら記録して False を返し、覚えは残す
        （書けない行を毎回書きに行かない）。

        7本の MOD に写されていた note_once / warn_once を寄せた先（TECH.md §3.2.3）。
        写しの違いはこうそろえた。鍵は 130・153・317・321・330・331 の「本文と別」を既定にし、
        346 の「本文そのもの」は `text` を省く形で受ける。`prefix` は 153 の `"WARN "`、`limit` は 346 の
        上限（超えたら全部捨てる）、`forget` は 330・331 の鍵の discard と 330 のロード時の作り直し、
        戻り値は 330・331。覚えの置き場は既定で関数ごと（130・153 の apply ごと）、
        317・321・330・346 の sys の器は `store` で渡す。
        """
        seen = store if store is not None else set()
        lock = threading.Lock()

        def note(key, text=None):
            if text is None:
                text = key
            with lock:
                if key in seen:
                    return False
                if limit is not None and len(seen) >= limit:
                    seen.clear()
                seen.add(key)
            try:
                write("{}{}".format(prefix or "", text))
            except Exception:
                self.log_exc("{}: once write failed".format(getattr(self, "_mod", None) or "mod"))
                return False
            return True

        def forget(*keys):
            with lock:
                if not keys:
                    seen.clear()
                for key in keys:
                    seen.discard(key)

        note.forget = forget
        note.seen = seen
        return note

    def jsonl(self, name: str, *, label: str = None):
        """1行1件の JSON（JSONL）を書き足す関数を作る。`out/<name>` へ追記する。

            record = ctx.jsonl("event_roll.jsonl")
            record({"at": "...", "roll": 12, "target": 15})

        `logger()` が**読む文**なのに対して、こちらは**後で数える表**。
        200 番台の probe が実機のログを集計するのに使う（計測は probe で行う）。
        測った結果を機械で読み直すので、体裁（時刻・印）は付けない
        ― 何を残すかは行の中身で決める。

        `default=str` を渡しているので、JSON にできない値（オブジェクト・
        `datetime`）も `str()` に落ちて**行ごと失われない**。
        probe が拾うのはゲームの生の値で、何が来るか決まらない。

        `logger()` と同じく、書けなくても**例外にしない**し、
        tmp→replace も通さない（1行ずつ足すだけで、壊れても捨てられる）。
        注入のたびに `tools/logrotate.py` が1世代送るのも `logger()` と同じ。
        注入をまたいで数えたいときは世代送りを切る。

        以前はこの5行が**8本の probe に写されていた**（差はログ文だけ）。
        probe を1本書くたびに写しが1つ増える形になっていたので、ここへ集めた
        （写して回るものはローダの語彙。TECH.md §3.2.3）。
        """
        path = self.out_path(name)
        whose = label or (self._mod or "mod")
        lock = threading.Lock()

        def record(row):
            try:
                line = json.dumps(row, ensure_ascii=False, default=str)
                with lock:
                    with open(path, "a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
            except Exception:
                self.log_exc("{}: record failed".format(whose))

        return record

    def warner(self, tag: str):
        """同じ警告を一度しか出さない関数を作る。

            warn_once = ctx.warner("party expand")
            warn_once("no_hud", "HUD が見つからない")   # -> WARN party expand: ...

        毎フレーム呼ばれる場所からの「見つからない」系の警告用。
        同じ `key` の2回目からは何もしない。
        警告の行き先は `modloader.log`（起きているのは MOD の異常ではなく
        ゲーム側の形が想定と違うことなので、共用のログでよい）。
        """
        warned = set()

        def warn_once(key, message):
            if key in warned:
                return
            warned.add(key)
            self.log("{}: {}".format(tag, message), level="WARN")

        return warn_once

    def state_path(self, *parts: str) -> str:
        """state/ 以下のパスを返す。親ディレクトリは先に作っておく。

        **消すと巻き戻るもの**の置き場。
        進行中の道中、依頼の出所、NPC の控え。
        セーブに書けない（または書きたくない）が、次に遊ぶときに要るデータ。

        同じ名前が `out/` に在って `state/` に無ければ、**1度だけ移してくる**。
        置き場所を分ける前に遊んでいた人の続きを、こちらで拾うため。
        移設は `state/` 側が空のときだけなので、2回目以降は何もしない。
        """
        path = os.path.join(self.state_dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            self._adopt_from_out(parts, path)
        return path

    def read_json(self, path: str, default=None):
        """JSON を読む。無ければ `default`。**在るのに読めなければ**記録してから `default`。

        `state_path()` で取った場所を読むときは必ずこれを使う。
        理由はモジュール側の `read_json()` にある。素朴な `open` + 広い
        `except` で `{}` に倒すと、一時的に読めなかっただけの控え（ロック・破損）が「無かったこと」になり、**次の
        `write_json()` が空に近い正本を無傷で作る**。
        読めなかった記録にはこの MOD の名前が入るので、
        どの控えが飛んだのかログから追える。
        """
        return read_json(path, default, report=self.log_exc)

    def write_json(self, path: str, data, *, indent: int = 1) -> bool:
        """JSON を壊れないように書く。書けたら True、書けなければ False。

        **`state_path()` で取った場所へ書くときは必ずこれを使う。**
        素朴に `open(path, "w")` で書くと、
        途中で落ちた瞬間に控えが壊れる。読む側は壊れた JSON を `{}` に倒すので、
        消えたことに気付けないまま次の更新で上書きされる。
        詳しくはモジュール側の `write_text()` を参照。

        失敗は例外ではなく戻り値で返る。
        記録にはこの MOD の名前が入るので、
        どの MOD が書けなかったかがログから分かる。
        """
        return write_json(path, data, indent=indent, report=self.log_exc)

    def write_text(self, path: str, text: str) -> bool:
        """テキストを壊れないように書く。JSON なら `write_json()` を使う。

        こちらを使うのは1行1レコードの記録のように、JSON 文書1つではないもの。
        """
        return write_text(path, text, report=self.log_exc)

    def run_on_main_thread(self, fn, *, timeout: float = 5.0, give_up: float | None = None):
        """`fn()` をメインスレッド（Kivy の Clock）で走らせ、終わるまで待つ。`(走ったか, 戻り値)` を返す。

        自前のスレッドから、ゲームがメインスレッドで呼ぶ関数（部品を組む・送信関数を作り直すなど）を
        呼ぶときに使う。既にメインスレッドに居るとき・ゲームの外では、この場で走らせる。
        メインループが回っている間は取られるまで待つ。止まっていたか、`give_up` 秒（既定 `timeout` の 30 倍）
        待っても取られなければ、走らせずに諦めて `(False, None)`。
        `fn` の例外はローダのログに残して `(True, None)`（理由を返したいなら `fn` の中で受ける）。
        """
        return _run_on_main_thread(fn, timeout, give_up)

    def _adopt_from_out(self, parts: tuple, path: str) -> None:
        """`out/<同じ名前>` が在れば `state/` へ移す（移設の跡はログに残す）。

        コピーではなく移動にしてある。
        両方に残すと、次に読むのがどちらなのか分からないファイルが
        `out/` に居座る（`out/` を消してよいという説明も崩れる）。
        移せなかった場合は何もしない。state/ 側が空のまま始まるだけで、
        壊れるより巻き戻るほうがましなため。
        """
        legacy = os.path.join(self.out_dir, *parts)
        if not os.path.exists(legacy) or os.path.abspath(legacy) == os.path.abspath(path):
            return
        try:
            os.replace(legacy, path)
        except OSError:
            # ディレクトリの移設と、ドライブを跨ぐ場合。
            try:
                import shutil
                shutil.move(legacy, path)
            except Exception:
                log_exc("state: cannot move {} to {}".format(legacy, path))
                return
        except Exception:
            log_exc("state: cannot move {} to {}".format(legacy, path))
            return
        log("state: moved {} from out/ (kept as {})".format(
            os.path.join(*parts), path))

    @property
    def mod_dir(self) -> str | None:
        """いま apply() が走っている mod のフォルダ。同梱データを読むとき用。

            table = json.load(open(os.path.join(ctx.mod_dir, "data", "x.json")))

        **読む専用**。
        書き込みは `ctx.out_path()`（ログ）か `ctx.state_path()`（永続データ）へ。
        mods/ は配布物そのもので、遊ぶ側が書き換わることを想定していない。

        apply() の外（`on_ready` の中など）では None になるので、
        フォルダを後で使うなら apply() の中で控えておく。
        """
        if self._mod is None:
            return None
        # `runtime/mods` を決め打つと、`local/` の mod だけ同梱データが見つからない。
        root = self._mod_root or os.path.join(self.runtime_dir, "mods")
        return os.path.join(root, self._mod)

    @property
    def mod_name(self) -> str | None:
        """いま apply() が走っている mod のフォルダ名（`307_area_move_dungeon` の形）。

        窓口（`loads.on` / `durations.declare` / `choices.provide` など）に名乗る持ち主の名前に使う。
        以前は `os.path.basename(getattr(ctx, "mod_dir", "") or "") or "<名前>"` が30本余りに写されていた。
        `mod_dir` と同じく apply() の外では None なので、フックから使うなら apply() の中で控える。
        """
        return self._mod

    # -- 実行環境の情報 -----------------------------------------------------
    @property
    def game_dir(self) -> str:
        return os.path.dirname(os.path.abspath(sys.executable))

    def describe(self) -> str:
        return (
            "python      : {}\n"
            "executable  : {}\n"
            "compiled    : {}\n"
            "modules     : {}\n"
            "out_dir     : {}\n"
            "state_dir   : {}\n"
        ).format(sys.version.replace("\n", " "),
                 sys.executable,
                 # __compiled__ があれば Nuitka でビルドされたモジュール。
                 # 素の Python で動かしているのか、ゲームの中なのかの区別に使える。
                 "__compiled__" in dir(sys.modules.get("__main__", object())),
                 len(sys.modules),
                 self.out_dir,
                 self.state_dir)


# --------------------------------------------------------------------------
# mod の探索と読み込み
# --------------------------------------------------------------------------
def _mods_dir() -> str:
    # このファイルは runtime/instantale_modloader/__init__.py にあるので、
    # 2階層上がって runtime/ に出て、その下の mods/ を指す。
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mods")


#: 配る予定の無い mod の置き場。`runtime/` の**外**（配布フォルダの根の直下）。
#: 場所そのものが印で、番号帯も旗も要らない（TECH.md §2.6）。
LOCAL_DIRNAME = "local"


def _local_mods_dir(mods_dir: str) -> str:
    """配る予定の無い mod の置き場（`<根>/local/`）。

    **`runtime/` の外に置くことに意味がある。**
    mod を探す4者のうち3者 ― `make_dist.bat` の robocopy・CI の
    `compileall -q runtime tools`・`tools/check_mods.py` ― は `runtime/` の下しか
    見ないので、置き場所を変えるだけで配布物・CI・静的検査の全部から外れる。
    除外の記述も `.gitignore` の個別管理も要らない
    （`discontinued/` が「外すための旗を増やさずに済む」のと同じ形。§2.6.1）。

    配布物にはこのフォルダが無いので、`os.path.isdir` が偽になって黙って飛ぶ。
    """
    return os.path.join(os.path.dirname(os.path.dirname(mods_dir)), LOCAL_DIRNAME)


MANIFEST_NAME = "mod.json"
ORDER_NAME = "load_order.json"

#: mod.json の "kind" に書ける語彙。mod 自身が名乗る種別で、GUI の「種別」列が
#: 表示に使う（読み込みの扱いは変えない）。表示名: core=基盤 / fix=修正 /
#: probe=計測 / feature=追加。番号帯（TECH.md §3.2.2）は置き場の整理であって
#: 分類の軸ではないので、種別は帯から導かずこの宣言で持つ。
KINDS = ("core", "fix", "probe", "feature")

#: 手元だけの順序ファイル。
#: **在ればこちらが `load_order.json` に優先する。**
#: `.gitignore` に入れてあるので配布物にもコミットにも入らない。
#: 用途は「まだ公開しない MOD を手元で動かす」こと。
#: `load_order.json` は配布する構成そのものなので、
#: 開発中の MOD を書くと配った先で「実体の無い記述」になり、
#: GUI で保存するたびに書き戻されて毎回コミットに紛れ込む。
#: 手元のファイルが同梱ぶんに優先する形は `111_` の置換ルールと同じ（TECH.md
#: §3.1.1）。
ORDER_LOCAL_NAME = "load_order.local.json"


def order_path(mods_dir: str) -> str:
    """いま効いている順序ファイルの場所。**書き戻すのもここ。**

    手元用（`load_order.local.json`）が在ればそれ、
    無ければ配布用（`load_order.json`）。
    GUI の保存先をこれで決めるので、
    手元用を置いている間は配布用のファイルが書き換わらない。
    """
    local = os.path.join(mods_dir, ORDER_LOCAL_NAME)
    return local if os.path.isfile(local) else os.path.join(mods_dir, ORDER_NAME)


#: 改名した MOD（古いフォルダ名 → 新しいフォルダ名）。
#: 更新の zip も手で展開した zip も古いフォルダを消さないので、残ると「順序ファイルに無い MOD」として
#: 新しい名前と一緒に読み込まれ、一覧に2つ並ぶ。前に切っていた入切も古い名前にしか残らない。
RENAMED_MODS = {
    "406_gemini_user_role_fix": "406_user_role_fix",        # v1.16.0（Claude でも効くようにした）
}

#: ローダに取り込んだ MOD（フォルダ名 → 取り込んだローダのモジュール）。
#: 残る理由は `RENAMED_MODS` と同じで、残ると取り込んだ機能と二重に当たる。
#: 取り込んだ機能は設定を持たないので、`settings/mod_settings.json` の値も外す。
ABSORBED_MODS = {
    "126_ui_title_version": "title_version",                # v1.21.1（切ると注入の確かめ方が成り立たない）
}


#: 別の MOD に取り込んだ MOD（古いフォルダ名 → (取り込んだ MOD, 入切の設定名, {古い設定名: 新しい設定名})）。
#: 新しい設定名が None の項目は、取り込むときに外した設定で、値は移さずに捨てる。
#: 古いフォルダは `"superseded"` で伏せて残す（`RENAMED_MODS` と違って消さない。105 と同じ扱い）。
#: 選んだ設定の値は取り込んだ MOD の新しい名前へ移し、順序ファイルで切っていたら取り込んだ機能の入切を切る。
#: 入切の設定名が None の行は、取り込んだ機能に入切が無い（古い MOD を切っていても何も切らない）。
#: 移すのは1回だけ（`settings/loader.json` の `MERGED_FLAG` に済んだ名前を残す）。
#: 何度も移すと、デバッグモードで古い MOD を切ったときに、取り込んだ機能まで切ってしまう。
MERGED_MODS = {
    "309_office_pardon": ("336_crime_overhaul", "PARDON_ENABLED", {
        "PRICE_PER_POINT": "PARDON_PRICE_PER_POINT",
        "WANTED_THRESHOLD": None,                           # 外した（境目は窓口 `wanted` の値）。値は移さない
        "RESTORE_TO": "PARDON_RESTORE_TO",
        "ANNOUNCE_ON_ARRIVAL": "PARDON_ANNOUNCE_ON_ARRIVAL",
    }),                                                     # v1.22.0
    "316_bounty_hunter": ("336_crime_overhaul", "HUNTER_ENABLED", {
        "START_WANTED": "HUNTER_START_WANTED",
        "START_TOTAL": "HUNTER_START_TOTAL",
        "CHANCE_PERCENT": "HUNTER_CHANCE_PCT",
        "COOLDOWN_DAYS": "HUNTER_COOLDOWN_DAYS",
        "DIFFICULTY_BASE": "HUNTER_DIFFICULTY_BASE",
        "DIFFICULTY_PER_WANTED": "HUNTER_DIFFICULTY_PER_WANTED",
        "DIFFICULTY_MAX": "HUNTER_DIFFICULTY_MAX",
        "ON_AREA_ARRIVAL": "HUNTER_ON_AREA_ARRIVAL",
        "ON_FACILITY_ARRIVAL": "HUNTER_ON_FACILITY_ARRIVAL",
        "ON_DAYS": "HUNTER_ON_DAYS",
        "ON_FREE_ACTION": "HUNTER_ON_FREE_ACTION",
        "HUNTER_NAME": "HUNTER_NAME",
        "KEEP_WANTED": "HUNTER_KEEP_WANTED",
        "BOUNTY_ENABLED": "BOUNTY_ENABLED",
        "BOUNTY_PURSE_PCT": "BOUNTY_PURSE_PCT",
        "YIELD_TO_GUARDS": "HUNTER_YIELD_TO_GUARDS",
        "ANNOUNCE": "HUNTER_ANNOUNCE",
    }),                                                     # v1.22.0
    # 3本を1本へ。同じ新しい名前へ2本が移すものは先に移した値が残るので、並びは 304 → 303 → 302。
    # 「近くに残す」は 303 を切っていれば切、そうでなければ 302 の「雇った場所に戻す」の値になる。
    "304_quest_end_keep_party": ("348_party_departure", "KEEP_PARTY", {
        "KEEP_TEXT": "KEEP_TEXT",
        "ALSO_ON_QUEST_RETIRE": "ALSO_ON_QUEST_RETIRE",
    }),                                                     # v1.22.0
    "303_quest_end_party_to_guild": ("348_party_departure", "STAY_NEARBY", {
        "ANNOUNCE_DESTINATION": "ANNOUNCE_DESTINATION",
        "ALSO_ON_QUEST_RETIRE": "ALSO_ON_QUEST_RETIRE",
    }),                                                     # v1.22.0
    "302_leave_party_in_conversation": ("348_party_departure", "FAREWELL_ENABLED", {
        "RETURN_TO_INITIAL_LOCATION": "STAY_NEARBY",
    }),                                                     # v1.22.0
    # v1.23.0（406 は設定を持たない）。v1.24.0 で 136 の `USER_ROLE_FIX` を外し、補いはいつも効く
    "406_user_role_fix": ("136_cloud_model_override", None, {}),
    # v1.24.1（3本とも設定を持たず、遊び方を変えない修正なので、切っていても引き継がない）
    "140_fix_busy_dots_speed": ("152_fix_small_bugs", None, {}),
    "148_fix_enemy_panel_crash": ("152_fix_small_bugs", None, {}),
    "149_fix_injury_after_load": ("152_fix_small_bugs", None, {}),
}

#: `settings/loader.json` の、設定を移し終えた古いフォルダ名の一覧のキー。
MERGED_FLAG = "merged_mods"

#: MOD から外した設定（フォルダ名 → 外した設定名のタプル）。
#: `settings/mod_settings.json` に値が残ると、起動のたびに「宣言されていない」の WARN が出るので、`drop_renamed` が値を外す。
#: その MOD の `mod.json` がまだ宣言していれば外さない（古い版の zip で戻したとき）。
DROPPED_SETTINGS = {
    "136_cloud_model_override": ("USER_ROLE_FIX",),         # v1.24.0（補いはいつも効く。406 の引き継ぎで切れていた）
}

#: 選択肢から外した値と、代わりに選ぶ値（フォルダ名 → {設定名: {外した値: 代わりの値}}）。
#: `settings/mod_settings.json` に外した値が残ると既定に戻るので、`drop_renamed` が代わりの値へ書き換える。
#: その MOD の `mod.json` が外した値をまだ並べているとき・代わりの値を並べていないときは書き換えない。
REPLACED_VALUES = {
    "136_cloud_model_override": {
        "GEMINI_MODEL": {"gemini-4-argon": "gemini-4-carbon"},   # v1.24.2（Google が提供を終えた。後継は Carbon）
    },
}


def merge_settings(mods_dir: str) -> list[str]:
    """別の MOD に取り込んだ MOD の設定の値と入切を、取り込んだ MOD へ移す。移した古いフォルダ名を返す。

    取り込んだ MOD（`mod.json`）が無いときと、古いフォルダが取り込む前の版（`"superseded"` が違う）のときは何もしない
    （古い版の zip で戻したときは、古い MOD がまだ単独で動く）。
    取り込んだ MOD の側で既に選んでいる値は上書きしない。移した古い名前の値は `mod_settings.json` から外す。
    `drop_renamed` と同じ所（GUI の起動・更新の展開・watcher の起動）で呼ぶ。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    moved = []
    for old, (into, switch, renames) in MERGED_MODS.items():
        if not os.path.isfile(os.path.join(mods_dir, into, MANIFEST_NAME)):
            continue
        old_manifest = read_json(os.path.join(mods_dir, old, MANIFEST_NAME))
        if isinstance(old_manifest, dict) and old_manifest.get("superseded") != into:
            continue
        try:
            # 読めない loader.json を `{}` として書き戻すと、デバッグモードなど他の項と移した記録が消える。
            flags = _config.load_flags_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot read the record of merged mods before moving {}".format(old))
            continue
        done = flags.get(MERGED_FLAG)
        done = [name for name in done if isinstance(name, str)] if isinstance(done, list) else []
        if old in done:
            continue
        try:
            store = _config.load_store_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot move the settings of the merged mod {}".format(old))
            continue
        before = store.get(into) if isinstance(store.get(into), dict) else {}
        target = dict(before)
        values = store.get(old) if isinstance(store.get(old), dict) else {}
        carried = []
        for name, value in values.items():
            new = renames.get(name)
            if new and new not in target:
                target[new] = value
                carried.append(new)
        order = read_json(order_path(mods_dir))
        disabled = order.get("disabled") if isinstance(order, dict) else None
        if switch and isinstance(disabled, list) and old in disabled and switch not in target:
            target[switch] = False
            carried.append(switch)
        if target != before or old in store:
            store.pop(old, None)
            if target:
                store[into] = target
            try:
                _config.save_store(runtime_dir, store)
            except Exception:
                log_exc("cannot move the settings of the merged mod {}".format(old))
                continue
        try:
            _config.save_flags(runtime_dir, dict(flags, **{MERGED_FLAG: done + [old]}))
        except Exception:
            log_exc("cannot record that the settings of {} were moved".format(old))
        log("merged mod {}: settings moved into {} ({})".format(
            old, into, ", ".join(carried) if carried else "nothing to move"))
        moved.append(old)
    return moved


def _drop_retired_settings(mods_dir: str) -> list[str]:
    """MOD から外した設定（`DROPPED_SETTINGS`）の値を `settings/mod_settings.json` から外す。外した `MOD.設定名` を返す。

    その MOD の `mod.json` が無いとき・まだその設定を宣言しているときは外さない。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    try:
        store = _config.load_store_for_write(runtime_dir)
    except ValueError:
        log_exc("cannot drop the retired settings")
        return []
    dropped = []
    for mod_name, names in DROPPED_SETTINGS.items():
        values = store.get(mod_name)
        if not isinstance(values, dict):
            continue
        manifest = read_json(os.path.join(mods_dir, mod_name, MANIFEST_NAME))
        if not isinstance(manifest, dict):
            continue
        declared = manifest.get("settings") if isinstance(manifest.get("settings"), dict) else {}
        gone = [name for name in names if name in values and name not in declared]
        if not gone:
            continue
        kept = {name: value for name, value in values.items() if name not in gone}
        if kept:
            store[mod_name] = kept
        else:
            store.pop(mod_name)
        dropped.extend("{}.{}".format(mod_name, name) for name in gone)
    if dropped:
        try:
            _config.save_store(runtime_dir, store)
        except Exception:
            log_exc("cannot drop the retired settings")
            return []
        log("retired settings dropped: {}".format(", ".join(dropped)))
    return dropped


def _replace_retired_values(mods_dir: str) -> list[str]:
    """選択肢から外した値（`REPLACED_VALUES`）を、代わりの値へ書き換える。書き換えた `MOD.設定名` を返す。

    その MOD の `mod.json` の選択肢に、外した値がまだ在るとき・代わりの値が無いときは書き換えない。
    """
    from . import config as _config
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    try:
        store = _config.load_store_for_write(runtime_dir)
    except ValueError:
        log_exc("cannot replace the retired values")
        return []
    replaced, notes = [], []
    for mod_name, table in REPLACED_VALUES.items():
        values = store.get(mod_name)
        if not isinstance(values, dict):
            continue
        manifest = read_json(os.path.join(mods_dir, mod_name, MANIFEST_NAME))
        declared = manifest.get("settings") if isinstance(manifest, dict) else None
        if not isinstance(declared, dict):
            continue
        for name, pairs in table.items():
            old = values.get(name)
            new = pairs.get(old) if isinstance(old, str) else None
            spec = declared.get(name)
            choices = spec.get("values") if isinstance(spec, dict) else None
            if new is None or not isinstance(choices, list) or old in choices or new not in choices:
                continue
            values[name] = new
            replaced.append("{}.{}".format(mod_name, name))
            notes.append("{}.{} {} -> {}".format(mod_name, name, old, new))
    if replaced:
        try:
            _config.save_store(runtime_dir, store)
        except Exception:
            log_exc("cannot replace the retired values")
            return []
        log("retired values replaced: {}".format(", ".join(notes)))
    return replaced


def _drop_absorbed(mods_dir: str) -> list[str]:
    """ローダに取り込んだ MOD の古いフォルダ・順序ファイルの行・設定値を外す。消したフォルダ名を返す。

    取り込んだモジュールがこのローダに無ければ何もしない（`RENAMED_MODS` の「新しいフォルダが在るか」と同じ守り）。
    """
    from . import config as _config
    dropped = []
    here = os.path.dirname(os.path.abspath(__file__))
    runtime_dir = os.path.dirname(os.path.abspath(mods_dir))
    for old, module in ABSORBED_MODS.items():
        if not os.path.isfile(os.path.join(here, module + ".py")):
            continue
        source = os.path.join(mods_dir, old)
        if os.path.isdir(source):
            try:
                shutil.rmtree(source)
            except OSError:
                log_exc("cannot remove the absorbed mod {}".format(source))
                continue
            dropped.append(old)
        path = order_path(mods_dir)
        data = read_json(path)
        if isinstance(data, dict):
            order = [name for name in data.get("order") or [] if name != old]
            disabled = [name for name in data.get("disabled") or [] if name != old]
            if order != (data.get("order") or []) or disabled != (data.get("disabled") or []):
                write_json(path, dict(data, order=order, disabled=disabled), indent=2)
        try:
            store = _config.load_store_for_write(runtime_dir)
        except ValueError:
            log_exc("cannot drop the settings of the absorbed mod {}".format(old))
            continue
        if old in store:
            store.pop(old)
            try:
                _config.save_store(runtime_dir, store)
            except Exception:
                log_exc("cannot drop the settings of the absorbed mod {}".format(old))
    return dropped


def drop_renamed(mods_dir: str) -> list[str]:
    """改名した MOD の古いフォルダを消し、順序ファイルの入切を新しい名前へ移す。消した古い名前を返す。

    新しい名前のフォルダ（`mod.json`）が無ければ何もしない（古い版の zip で戻したときなど）。
    古い名前を切っていたら新しい名前も切り、順序ファイルから古い名前を外す。
    ローダに取り込んだ MOD（`ABSORBED_MODS`）の古いフォルダも同じ所で消し、名前を戻りに含める。
    別の MOD に取り込んだ MOD（`MERGED_MODS`）の設定もここで移す（フォルダは消さないので、戻りには含めない）。
    MOD から外した設定（`DROPPED_SETTINGS`）の値もここで外す（戻りには含めない）。
    選択肢から外した値（`REPLACED_VALUES`）もここで代わりの値へ書き換える（戻りには含めない）。
    GUI の起動・更新の展開・watcher の起動で呼ぶ。v1.15.0 の GUI の更新はこれを持たないので、
    更新の後に開き直した GUI が片付ける。
    """
    try:
        merge_settings(mods_dir)
    except Exception:
        log_exc("cannot move the settings of the merged mods")
    try:
        _drop_retired_settings(mods_dir)
    except Exception:
        log_exc("cannot drop the retired settings")
    try:
        _replace_retired_values(mods_dir)
    except Exception:
        log_exc("cannot replace the retired values")
    dropped = _drop_absorbed(mods_dir)
    for old, new in RENAMED_MODS.items():
        if not os.path.isfile(os.path.join(mods_dir, new, MANIFEST_NAME)):
            continue
        source = os.path.join(mods_dir, old)
        if os.path.isdir(source):
            try:
                shutil.rmtree(source)
            except OSError:
                log_exc("cannot remove the renamed mod {}".format(source))
                continue
            dropped.append(old)
        path = order_path(mods_dir)
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        order = [name for name in data.get("order") or [] if name != old]
        disabled = list(data.get("disabled") or [])
        if old in disabled:
            disabled = [new if name == old else name for name in disabled]
            disabled = [name for i, name in enumerate(disabled) if name not in disabled[:i]]
        if order != (data.get("order") or []) or disabled != (data.get("disabled") or []):
            write_json(path, dict(data, order=order, disabled=disabled), indent=2)
    return dropped




def _installed(mods_dir: str) -> list[str]:
    """mods/ に入っている mod のフォルダ名。並びは名前順。

    **1つの mod は1つのフォルダ**で、`mod.json` を持つものだけを mod とみなす:

        mods/mini_quest/mod.json      名乗りと入口ファイルの宣言
        mods/mini_quest/quest.py      入口（mod.json の "entry"）
        mods/mini_quest/prompts.py    分割した中身（from . import prompts）
        mods/mini_quest/data/...      同梱データ（ctx.mod_dir から読む）

    フォルダ名にもファイル名にも決まりは無い。
    入口は `mod.json` が名指しする。

    探索は**この1階層だけ**で、再帰しない。
    深く潜ると mod の中の補助モジュール（上の `prompts.py`）まで
    mod として拾ってしまい、「何が mod なのか」の規則が増える。

    先頭が "_" のフォルダは読み込まない（手で切るときの逃げ道。
    GUI から切ったものは `load_order.json` の "disabled" に載る。
    `_discover` を参照）。
    """
    found = []
    for name in sorted(os.listdir(mods_dir)):
        if name.startswith("_") or name.startswith("."):
            continue
        if os.path.isfile(os.path.join(mods_dir, name, MANIFEST_NAME)):
            found.append(name)
    return found


def is_wip(name: str) -> bool:
    """開発中の mod か（フォルダ名が `900`〜`999` で始まる）。

    番号帯そのものが印。
    `debug` / `superseded` のようにマニフェストの旗で持たないのは、**まだ配る形が決まっていないもの**だからで、
    フォルダ名を見ただけで「これは配布物に入らない」と分かるほうが事故が少ない（TECH.md
    §2.6）。
    リリースするときに正式な番号へ振り直す。

    読み込むのは「順序ファイルに名前があり（手元の
    `load_order.local.json`）、**かつデバッグモードのとき**」だけ（`debug` /
    `superseded` と同じ伏せ方）。
    順序ファイルに名前が無ければ黙って外す。配布物に入らないものなので、
    「記載の無い MOD」として報告しても直しようが無い。

    **配らない mod がこの帯だけとは限らない。**
    配る予定が最初から無いものは `local/`（`_local_mods_dir`）に置く。
    9xx は「いずれ配るが、まだ配れない」ものの帯。
    """
    return len(name) >= 3 and name[:3].isdigit() and name[0] == "9"


def discover(mods_dir: str | None = None, *, debug: bool | None = None) -> dict:
    """インストールされている mod を調べて、適用順まで決めて返す。

    **ローダ・GUI・静的検査の3者が共通で使う唯一の入口**。
    以前はこの規則（`_` と `.` で始まるフォルダを除く / `mod.json` を持つものだけ /
    `order` と `disabled` の意味 / 載っていない
    mod は末尾）が3箇所に別々に書かれていて、
    片方だけ直すと GUI の一覧と実際の適用順がずれる状態だった。

        {"mods_dir":  "...\\runtime\\mods",
         "dirs":      {"000_recon": "...\\runtime\\mods"},  その mod が在るフォルダ
         "local":     {"902_..."},              `local/` に在るもの（配る予定が無い）
         "order":     ["000_recon", ...],       有効な mod。**適用順**
         "listed":    ["000_recon", ...],       一覧に出す順（無効なものも宣言位置に）
         "installed": ["000_recon", ...],       在るもの全部（フォルダ名順）
         "disabled":  ["..."],                  切られているもの
         "debug":     {"200_probe_..."},        開発者向け。今は伏せられている
         "debug_mode": False,                   デバッグモードが入っているか
         "superseded": {"101_...": "main_024"}, 本体か別の MOD が取り込んだので降ろしたもの
         "wip":       {"901_..."},              開発中（9xx）。順序ファイルに載り、かつデバッグモードのときだけ読む
         "manifests": {名前: マニフェスト},      無効なものも壊れたものも含む
         "problems":  ["..."],                  宣言と実体のずれ。人が読む行
         "notes":     ["..."]}                  直すべきずれではない知らせ

    `manifests` に無効な mod も入れているのは、GUI が「消えたように見せない」ため。

    `order` と `listed` を分けているのは、無効な mod には適用順が無い一方で、
    一覧では**宣言された位置に置いたままにしたい**から。
    表示順を「有効なものの後」にすると、
    GUI で切って保存するたびにその mod が末尾へ移動してしまう（順序は触っていないのに
    `load_order.json` が書き換わる）。

    ゲームの中でも外でも同じ結果になる（ファイルを読むだけで、
    mod のコードは一切 import しない）。

    `debug` を渡すとデバッグモードの設定（`settings/loader.json`）を無視してそちらに従う。
    `tools/check_mods.py` が `True` で呼ぶためにある。静的検査は **入っている
    mod を全部見る**のが仕事で、デバッグモードを今どちらに倒しているかで検査の範囲が変わってはいけない（切っている間だけ計測 mod の
    `after` が誰にも確かめられない、という穴を作らない）。
    """
    mods_dir = mods_dir or _mods_dir()
    if not os.path.isdir(mods_dir):
        return {"mods_dir": mods_dir, "dirs": {}, "local": set(),
                "order": [], "listed": [], "installed": [],
                "disabled": [], "debug": set(), "debug_mode": False,
                "superseded": {}, "wip": set(), "manifests": {}, "notes": [],
                "problems": ["mods ディレクトリが無い: {}".format(mods_dir)]}

    problems: list[str] = []
    dirs = {name: mods_dir for name in _installed(mods_dir)}
    # 配る予定の無い mod（`local/`。無ければ何も起きない）。
    # 同じ規則（`mod.json` を持つフォルダだけ・`_` と `.` で始まるものを除く）で
    # 拾い、以降は在り処の違いを `dirs` だけが持つ。
    local_dir = _local_mods_dir(mods_dir)
    local = set()
    if os.path.isdir(local_dir):
        for name in _installed(local_dir):
            if name in dirs:
                # 同じ名前が両方に在る。**配る側を勝ちにする** ―
                # 配布物に入るのはそちらで、手元だけ別物が動くと再現しなくなる。
                problems.append(
                    "{} と {} に同じ名前の MOD が在ります（前者を読み込みます）: {}"
                    .format(mods_dir, local_dir, name))
                continue
            dirs[name] = local_dir
            local.add(name)
    installed = sorted(dirs)
    manifests = {name: _manifest(dirs[name], name) for name in installed}

    # 開発者向けの mod（計測系）は、デバッグモードを入れている間だけ動く。
    # 伏せるのは `order` からだけで、`listed`（GUI の一覧）には残す。一覧の並びは保存時にそのまま
    # `order` へ書き戻されるので（gui.py の `save`）、
    # ここで落とすと GUI で保存した瞬間に順序ファイルから記述ごと消える。
    debug_mode = (_config_module().debug_mode(os.path.dirname(mods_dir))
                  if debug is None else bool(debug))
    marked = {name for name in installed if (manifests[name] or {}).get("debug")}
    # 本体が取り込んだので降ろした mod。
    # 伏せ方は計測系と同じだが、
    # 名前と一緒に「どの版で取り込まれたか」を持ち回る（GUI がそこを表示で分ける）。
    superseded = {name: (manifests[name] or {}).get("superseded")
                  for name in installed
                  if (manifests[name] or {}).get("superseded")}
    # 開発中の mod（9xx）。読み込みの条件は2つで、両方を満たしたときだけ動く:
    #   1. 順序ファイルに名前がある（無いものは `_order()` が伏せる。開発者が
    #      置いただけのものを勝手に動かさない）
    #   2. デバッグモードが入っている（`debug` / `superseded` と同じ扱い。
    #      作りかけの mod が普段の遊びに紛れ込まない）
    # `local/` に居るものは数に入れない。
    # **9xx は `runtime/mods` の中でだけ「開発中」を意味する。**
    # `local/` へ移したものは番号をそのまま残してあるので（`DOC.md`・過去のログ・
    # git の履歴がその番号で互いを指している。TECH.md §2.6.1 と同じ理屈）、
    # 番号で判定すると場所を移した意味が消える。印は在り処の方。
    wip = {name for name in installed if is_wip(name) and name not in local}
    hide = (frozenset() if debug_mode
            else frozenset(marked) | frozenset(superseded) | frozenset(wip))
    # `local/` の mod にデバッグモードを要求しないのは、**作りかけではない**から。
    # 配る予定が無いだけで、普段の遊びで動かすために置いてある。
    # 条件は順序ファイルの記載だけ（`_order` の `undeclared`）。

    order, listed, disabled, order_problems, notes = _order(
        mods_dir, installed, hide, local=frozenset(local))
    problems += order_problems

    order, dep_notes = _sort_dependencies(order, manifests, silent=hide)
    problems += dep_notes
    problems += _check_conflicts(order, manifests)

    # 並べ替えが起きたぶんを一覧の順にも反映する。
    # **無効な mod は動かさない**ので、有効な mod が入っていた位置を新しい並びで順に埋め直す形にする（末尾に寄せると、
    # 切ってあるだけの mod が一覧の下に集まってしまう）。
    enabled = set(order)
    if order != [n for n in listed if n in enabled]:
        fresh = iter(order)
        listed = [next(fresh) if n in enabled else n for n in listed]

    return {"mods_dir": mods_dir, "dirs": dirs, "local": local,
            "order": order, "listed": listed,
            "installed": installed, "disabled": disabled,
            "debug": marked, "debug_mode": debug_mode,
            "superseded": superseded, "wip": wip,
            "manifests": manifests, "problems": problems, "notes": notes}


def _order(mods_dir: str, found: list[str],
           hide: frozenset = frozenset(),
           local: frozenset = frozenset()) -> tuple[list[str], list[str],
                                                    list[str], list[str], list[str]]:
    """mod を**適用順に**並べて返す。

    このローダでは適用順が動作の前提になっている（TECH.md
    §3.2: 計測は修正より外側に置く、など）。
    順序はフォルダ名からは決めず、`load_order.json` が明示的に持つ:

        {"order": ["recon", "crash_recorder", "fix_kivy_shutdown", ...],
         "disabled": ["recon"]}

    `disabled` に載っている mod は**読み込まない**。
    GUI のチェックボックスの実体で、フォルダ名を変えずに切れるようにしてある（`_` を付ける方式だと、無効にした瞬間に
    `order` の中の名前と食い違う）。

    こうするのは、フォルダ名を自由に付けられるようにするため。
    名前で順序を表すと「名前は自由」と「順序は名前で決まる」が両立しない。

    **順序ファイルに無い mod は捨てずに末尾へ回す**（フォルダ名順）。
    新しい mod をフォルダごと置いただけで動くようにするため。
    逆に、順序ファイルに載っているが実体が無いものは黙って飛ばす（消した
    mod の記述が残っていても壊れない）。

    順序ファイルが読めなければフォルダ名順。
    **必ず何らかの決まった順で動く**ようにしておく。
    ここで例外にすると、順序ファイルが壊れた瞬間に mod が全滅する。

    手元用の
    `load_order.local.json` が在ればそちらを**丸ごと**使う（`ORDER_LOCAL_NAME`）。
    混ぜないのは、2つのファイルの差分から順序を組み立てる規則を増やしたくないため。
    効いている順序は常に1ファイルで読める。

    `hide` に挙げた mod は適用順から外す（デバッグモードが切のときの計測 mod。
    `discover()` が渡す）。
    切ったのは設定ではなくローダなので、「記載の無い MOD」にも数えない。
    数えると、伏せたはずのものが警告として画面に出てくる。

    戻り値は `(有効な mod の適用順, 一覧に出す順, 切られている mod, 報告)`。
    2つ目は無効な mod も**宣言された位置に**含む（GUI の一覧用）。
    """
    problems: list[str] = []
    notes: list[str] = []
    path = order_path(mods_dir)
    order_file = os.path.basename(path)
    data = read_json(path)
    if order_file == ORDER_LOCAL_NAME:
        # 「配った構成と違うもので動いている」ことは必ず見えるようにする。
        # ただし**直すべきずれではない**ので `problems` ではなく `notes`。
        notes.append("{} を使っています（{} より優先。手元だけの構成です）"
                     .format(ORDER_LOCAL_NAME, ORDER_NAME))

    order = []
    if isinstance(data, dict):
        order = data.get("order") or []
    elif isinstance(data, list):        # 素の配列で書かれていても読む
        order = data
    if not isinstance(order, list):
        problems.append("{}: \"order\" が配列ではありません。"
                        "フォルダ名順で読み込みます".format(order_file))
        order = []
    # 文字列でない要素は先に落とす。
    # 下で set と突き合わせるので、dict や list が1つ混ざると TypeError になり、
    # boot も GUI も静的検査も全 MOD ごと止まる。
    strange = [name for name in order if not isinstance(name, str)]
    if strange:
        problems.append("{}: \"order\" に文字列でない記述があります（飛ばします）: {}"
                        .format(order_file, ", ".join(json.dumps(name, ensure_ascii=False,
                                                                 default=str)
                                                      for name in strange)))
        order = [name for name in order if isinstance(name, str)]

    # 配布物に入らない mod ― 開発中（9xx）と `local/` の中身 ― は、
    # この順序ファイルが名指ししているものだけ読み込む。
    # 名前が無いものは `hide` と同じ扱いにする。適用もしないし報告もしない。
    # 配布物には入らないので、配った先の画面に「記載の無い
    # MOD」として出しても直しようが無い（`is_wip` の説明を参照）。
    named = {name for name in order if isinstance(name, str)}
    undeclared = {name for name in found
                  if (is_wip(name) or name in local) and name not in named}
    hide = frozenset(hide) | undeclared

    disabled = data.get("disabled") if isinstance(data, dict) else None
    if not isinstance(disabled, list):
        disabled = []
    off = {name for name in disabled if isinstance(name, str)}
    skipped = sorted(off & set(found))
    # 切ったものは報告しない（TECH.md §3.2.1）。
    # MOD が増えて切るのが普通の使い方になり、毎回の警告は見落としを増やすだけになった。
    # 切られていることは `skipped` に残り、GUI のチェックが外れて見える。

    # 一覧に出す順。
    # 無効なものも宣言された位置に残す。
    listed: list[str] = []
    for name in order:
        if isinstance(name, str) and name in found and name not in listed:
            listed.append(name)
    listed += [name for name in found if name not in listed]
    # 伏せた計測 mod（`hide`）は一覧に残すが、**宣言に無い配布外の mod は外す**。
    # GUI の保存は `listed` をそのまま `order` へ書き戻すので（gui.py の `save`）、
    # 残しておくと、順序ファイルを開いて保存しただけで
    # `load_order.json` に開発中の名前が入ってしまう。
    # 残す理由（保存で記述ごと消えるのを防ぐ）もこちらには無い。
    # まだどこにも書かれていない mod なので、消える記述が無い。
    listed = [name for name in listed if name not in undeclared]

    known = set(found) - off - hide
    ordered = []
    for name in order:
        if name in known and name not in ordered:
            ordered.append(name)

    extra = [name for name in found if name in known and name not in ordered]
    if extra and order:
        # 順序ファイルに無い mod。
        # 落とさずに末尾へ回したことを残す（「入れたのに効かない」を黙って起こさないため）。
        problems.append("{} に記載の無い MOD（末尾に配置されます）: {}".format(
            order_file, ", ".join(extra)))

    stale = [name for name in order if isinstance(name, str) and name not in found]
    if stale:
        problems.append("{} に実体の無い記述があります: {}".format(
            order_file, ", ".join(stale)))
    dupes = sorted({n for n in order if isinstance(n, str) and order.count(n) > 1})
    if dupes:
        problems.append("{} に重複があります: {}".format(order_file, ", ".join(dupes)))

    return ordered + extra, listed, skipped, problems, notes


def _load_mod_file(path: str, folder: str | None = None):
    """mod をパス指定で読み込む。ゲームのモジュール名とは隔離する。

    `path` は `mod.json` の "entry" が指すファイル、`folder` は MOD のフォルダ名。
    **パッケージとして**読み込むので、入口の名前が何であれ、
    mod の中から `from . import prompts` で隣を引ける。
    """
    # 専用の接頭辞を付けた名前で sys.modules に登録する。
    # ゲーム側のモジュール名とぶつかると、どちらかが壊れるため。
    mod_dir = os.path.dirname(path)
    # 名前は MOD のフォルダ名から作る（`instantale_mod_<フォルダ名>`。`state.py` と各 MOD が前提にしている形）。
    # 入口のあるフォルダから作ると、"entry" が `src/main.py` の MOD が2本あったとき同じ名前を奪い合った。
    name = "instantale_mod_" + (folder or os.path.basename(mod_dir))
    # submodule_search_locations を渡すとパッケージ扱いになる。
    # これが無いと mod の中の相対 import が「親パッケージが無い」で落ちる。
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=[mod_dir])
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load spec for {path}")
    module = importlib.util.module_from_spec(spec)
    # 前の注入で読み込んだ**中の部品**を捨ててから入れ直す。
    # 入口は毎回読み直しているのに、`from . import panel` の相手は sys.modules に残るので、放っておくと **新しい入口
    # × 古い部品** で動く。
    # 分割した mod を直して注入し直したのに、
    # 入口が呼ぶ関数だけ古いままで AttributeError になる（分割した mod ＝ `116_` /
    # `307_` / `309_` が該当する）。
    for cached in [key for key in list(sys.modules) if key.startswith(name + ".")]:
        sys.modules.pop(cached, None)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        # 読み込みに失敗したモジュールを sys.modules に残さない。
        # 残すと次の注入で「もう読み込み済み」と誤認される可能性がある。
        sys.modules.pop(name, None)
        raise
    return module


def _manifest(mods_dir: str, name: str) -> dict:
    """mod.json を読んで、扱いやすい形に均して返す。GUI の一覧に出す用。

        {"entry": "quest.py",
         "name":        {"en": "Non-combat mini quests", "ja": "戦闘なしミニクエスト"},
         "description": {"en": "...", "ja": "..."},
         "version": "1", "author": "R01/Flossian"}

    **mod のコードを import せずに読める**ことがこの形の要点。
    GUI は無効化中の mod も、壊れている mod も、
    一覧に出すだけならコードを一切走らせずに済む。
    名乗りを Python のモジュール変数に置いていると、
    一覧を作るだけのために他人の mod を
    import することになる（import した時点でトップレベルは走る）。

    `entry` 以外は全て任意。
    `name` は文字列でも `{"en":..., "ja":...}` でも書ける。
    **片方の言語しか無ければもう片方で埋める**ので、
    `name["ja"]` は必ず何かを返す（GUI の行が空にならない）。
    """
    data = read_json(os.path.join(mods_dir, name, MANIFEST_NAME))
    if not isinstance(data, dict):
        data = {}

    def text(value) -> str:
        if value is None:
            return ""
        try:
            return str(value).strip()
        except Exception:
            return ""

    def localized(key: str, default: str = "") -> dict:
        value = data.get(key)
        if isinstance(value, dict):
            en, ja = text(value.get("en")), text(value.get("ja"))
        else:
            en, ja = text(value), ""     # 文字列1つなら英語として扱う
        en = en or ja or default
        return {"en": en, "ja": ja or en}

    def names(key: str) -> list[str]:
        """フォルダ名の並びを読む。文字列1つでも受ける。"""
        value = data.get(key)
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        return [text(v) for v in value if text(v)]

    api = data.get("api")
    try:
        api = int(api)
    except (TypeError, ValueError):
        if api is not None:
            log("{}: \"api\" is not an integer ({!r}); treating it as {}".format(
                name, api, DEFAULT_API), level="WARN")
        api = DEFAULT_API

    kind = text(data.get("kind")).lower()
    if kind and kind not in KINDS:
        log("{}: \"kind\" is not a known value ({!r}); treating it as unset".format(
            name, data.get("kind")), level="WARN")
        kind = ""

    return {
        "dir": name,
        # 入口の既定。
        # mod.json が無い/壊れている場合の受け皿で、
        # 実際に読めるかどうかは boot() が確かめる。
        "entry": text(data.get("entry")) or "mod.py",
        # 前提にしているローダ API。
        # boot() がこれを見て、扱えない mod は **コードを読み込む前に**撥ねる。
        "api": api,
        # 名前が無ければフォルダ名。
        # GUI の行が名無しにならないように。
        "name": localized("name", name),
        "description": localized("description"),
        "version": text(data.get("version")),
        "author": text(data.get("author")),
        # 適用順の制約と、既知の非互換。
        # _sort_dependencies が使う。
        "after": names("after"),
        "before": names("before"),
        "conflicts": names("conflicts"),
        # 開発者向けの mod（計測系）。
        # デバッグモードを入れている間だけ動く。
        # 判定はここ＝**コードを読み込む前**に済む。
        # 名乗りと同じ理由で、外すために他人の mod を import することにならない。
        "debug": bool(data.get("debug")),
        # mod 自身が名乗る種別（`KINDS` の1つ）。GUI の「種別」列がこれを読む。
        # フォルダ名の番号帯から**導かない**。帯は帯であって分類の軸ではない
        # （TECH.md §3.2.2。挙動を変えるなら機能追加でも 1xx に置いてよい）ので、
        # どれに属するかは mod 自身に言わせる。無指定・語彙の外は ""。
        "kind": kind,
        # ゲーム本体か別の mod が同じ修正を取り込んだので降ろした mod。
        # 値は取り込んだ版（例 "main_024"）か、取り込んだ mod の名前（例 "127_llm_response_speed"）。
        # **読み込みの扱いは "debug" と同じ**で、
        # 違うのは「なぜ伏せられているか」だけ。計測用に作ったものと、
        # 要らなくなった修正とを一覧で見分けられないと、
        # 次にゲームが更新されたとき「どれを試しに戻すか」が分からなくなる。
        "superseded": text(data.get("superseded")),
        # GUI から変えられる設定の宣言（config.py）。
        "settings": _config_module().normalize_decls(data.get("settings")),
        # MOD 同梱の道具（設定画面から別プロセスで開く。`323_` §4 の契約）。
        # {"entry": "tool.py", "label": {...}, "note": {...}}。無ければ None。
        # GUI が起動するだけで、ローダ本体は読まない。
        "tool": _tool_decl(name, data.get("tool")),
        # この MOD の記録の置き場所（`state/` からの相対。"npc_profiles"・"musics/battle"・
        # "road_travel.json"）。GUI の行の右クリック「state/ を開く」が開くだけで、ローダ本体は読まない。
        # 置き場所はコードの定数で決まり、フォルダ名とも一致しない（"adventurer_recruit"）ので、
        # GUI が推し量らずに済むよう MOD に言わせる。
        "state": _state_decl(name, data.get("state")),
        # 記録の寿命（{"npc_profiles": "save"}）。"save" はセーブと同じ寿命で、新しい主人公を始めたときに
        # その世界の世界名だけの控えも退避する（`state.retire_world`。TECH.md §3.11）。書かなければ "world"。
        "state_lifetime": _state_lifetime_decl(name, data.get("state_lifetime")),
    }


#: `"state_lifetime"` の値の語彙。
STATE_LIFETIMES = ("save", "world")


def _state_lifetime_decl(name: str, raw) -> dict:
    """`"state_lifetime"` の宣言を均す。`{相対パス: "save" | "world"}`。読めない項目は捨てる。"""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        log("{}: \"state_lifetime\" is not an object; ignored".format(name), level="WARN")
        return {}
    found = {}
    for rel, value in raw.items():
        paths = _state_decl(name, [rel]) if isinstance(rel, str) else []
        if not paths:
            continue
        if value not in STATE_LIFETIMES:
            log("{}: \"state_lifetime\" value {!r} for {!r} is not one of ({}); ignored".format(
                name, value, rel, " / ".join(STATE_LIFETIMES)), level="WARN")
            continue
        found[paths[0]] = value
    return found


def _declare_save_dirs(manifests: dict) -> list:
    """全 MOD の `"state_lifetime"` で "save" のフォルダを `state` の台帳へ据える。切った MOD の分も入れる。

    切った MOD の控えも、前の周回のセーブを失った点は同じなので、新しい主人公を始めたときに退避する。
    """
    from . import state as _state_mod
    dirs = [rel for manifest in manifests.values()
            for rel, value in ((manifest or {}).get("state_lifetime") or {}).items() if value == "save"]
    return _state_mod.declare_save_dirs(dirs)


def _state_decl(name: str, raw) -> list[str]:
    """`"state"` の宣言を均す。`/` 区切りの相対パスの並び。外へ出るものは捨てる。"""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        if raw is not None:
            log("{}: \"state\" is not a list; ignored".format(name), level="WARN")
        return []
    found = []
    for item in raw:
        parts = [p for p in str(item).replace("\\", "/").split("/") if p] if isinstance(item, str) else []
        # 先頭の区切りは直に見る（Windows の 3.13 から `os.path.isabs("/x")` は False）。
        if (not parts or str(item)[:1] in ("/", "\\") or ":" in str(item)
                or any(p in (".", "..") for p in parts)):
            log("{}: \"state\" entry {!r} is not a relative path inside state/; ignored".format(name, item),
                level="WARN")
            continue
        joined = "/".join(parts)
        if joined not in found:
            found.append(joined)
    return found


def _tool_decl(name: str, raw) -> dict | None:
    """`"tool"` の宣言を均す。壊れていれば None（GUI にボタンを出さない）。"""
    if not isinstance(raw, dict):
        if raw is not None:
            log("{}: \"tool\" is not an object; ignored".format(name), level="WARN")
        return None
    entry = raw.get("entry")
    if not isinstance(entry, str) or not entry.strip():
        log("{}: \"tool\" has no \"entry\"; ignored".format(name), level="WARN")
        return None

    def localized(key, fallback):
        value = raw.get(key)
        if isinstance(value, str):
            return {"ja": value, "en": value}
        if isinstance(value, dict):
            ja = value.get("ja") or value.get("en") or fallback
            en = value.get("en") or value.get("ja") or fallback
            return {"ja": str(ja), "en": str(en)}
        return {"ja": fallback, "en": fallback}

    return {"entry": entry.strip(),
            "label": localized("label", "道具を開く"),
            "note": localized("note", "")}


def api_status(manifest: dict) -> tuple[str | None, str]:
    """この mod を扱えるか。扱えるなら `(None, "")`、駄目なら `(結果, 理由)`。

    判定を boot() から分けてあるのは、**コードを読み込む前に決まる**ことを形として残すためと、`tools/check_mods.py` と
    GUI が同じ判定を使えるようにするため。
    """
    api = manifest.get("api", DEFAULT_API)
    if api > API:
        return ("api-too-new",
                "needs loader API {} but this loader provides {}; "
                "update InstantaleModLoader".format(api, API))
    if api < MIN_API:
        return ("api-too-old",
                "written for loader API {}, no longer supported (minimum is {})"
                .format(api, MIN_API))
    return (None, "")


def _config_module():
    # 遅延 import。
    # config.py はこのモジュールから log を import している。
    from . import config as _config
    return _config


# --------------------------------------------------------------------------
# 適用順の制約
# --------------------------------------------------------------------------
def _sort_dependencies(order: list[str], manifests: dict,
                       silent: frozenset = frozenset()) -> tuple[list[str], list[str]]:
    """`after` / `before` を満たす並びに直す。`(並び, 報告)` を返す。

    `load_order.json` の並びは手で触るもので、**動作の前提を知らない**。
    「計測は修正より外側」「305_ は 105_ より先」といった関係は、
    これまでドキュメントにしか無く、GUI で行を動かせば無警告で壊せた。
    それを mod 自身に宣言させて、ここで満たす。

        "after":  ["101_fix_npc_employ_price"]   自分はこれより後（＝外側）
        "before": ["105_fix_schema_compact"]     自分はこれより先（＝内側）

    やっているのは安定なトポロジカルソート。
    **基準の並びは `load_order.json`** で、制約に触れない mod の相対順は動かさない。
    並べ替えた意図を、制約を満たす範囲でそのまま残すため。

    存在しない mod や無効な mod を指した制約は黙って捨てる（消した
    mod の記述が残っていても壊れないように。順序ファイルの扱いと同じ）。
    報告するのは存在しない mod を指したときだけ（名前の書き間違いを見つけるため）。
    切った相手と、`silent` に挙げた伏せている mod（デバッグモードが切のときの計測 mod）が
    相手のときは報告しない。
    相手が動いていなければ順序の制約は意味を持たず、切るのは普通の使い方なので。

    循環していたら**基準の並びをそのまま返す**。
    ここで例外にすると mod が全滅する。
    """
    notes: list[str] = []
    index = {name: i for i, name in enumerate(order)}
    known = set(order)

    # 辺は「先に来る側 -> 後に来る側」。
    edges: dict[str, set[str]] = {name: set() for name in order}
    for name in order:
        manifest = manifests.get(name) or {}
        for other in manifest.get("after") or []:
            if other in known:
                edges[other].add(name)
            elif other in silent or other in manifests:
                pass
            else:
                notes.append("{}: \"after\" の {} が見つかりません".format(name, other))
        for other in manifest.get("before") or []:
            if other in known:
                edges[name].add(other)
            elif other in silent or other in manifests:
                pass
            else:
                notes.append("{}: \"before\" の {} が見つかりません".format(name, other))

    incoming = {name: 0 for name in order}
    for src, targets in edges.items():
        for dst in targets:
            incoming[dst] += 1

    # 出せるものが複数あるときは、
    # 基準の並びで一番前のものから出す（安定にするため）。
    ready = sorted((n for n in order if incoming[n] == 0), key=index.get)
    result: list[str] = []
    while ready:
        name = ready.pop(0)
        result.append(name)
        for dst in sorted(edges[name], key=index.get):
            incoming[dst] -= 1
            if incoming[dst] == 0:
                ready.append(dst)
        ready.sort(key=index.get)

    if len(result) != len(order):
        stuck = [n for n in order if n not in result]
        notes.append("適用順の制約が循環しています（{}）。load_order.json の並びで動かします"
                     .format(", ".join(stuck)))
        return list(order), notes

    if result != order:
        # 名指しするのは**制約を持っている mod だけ**。
        # 位置が変わった mod を全部並べると、1つ動かした煽りで後ろが全部ずれるので、
        # 20行の羅列になって読めなくなる。
        constrained = [n for n in result
                       if ((manifests.get(n) or {}).get("after")
                           or (manifests.get(n) or {}).get("before"))
                       and result.index(n) != index[n]]
        notes.append("\"after\"/\"before\" に従って並べ替えました: {}".format(
            ", ".join(constrained) or "（順序は同じ）"))
    return result, notes


def _check_conflicts(order: list[str], manifests: dict) -> list[str]:
    """`conflicts` に挙がっている相手が同時に有効なら報告する。

    **落とさずに報告するだけ**にしてある。
    このローダは同じ対象に複数の mod を重ねるのが正常な使い方で（patch_registry.py）、
    どちらを外すべきかはローダには決められない。
    片方を黙って落とすより、両方動かして名指しする方が筋が通る。
    外すのは `load_order.json` の "disabled"。
    """
    notes: list[str] = []
    active = set(order)
    for name in order:
        for other in (manifests.get(name) or {}).get("conflicts") or []:
            if other in active and other != name:
                pair = " と ".join(sorted((name, other)))
                note = "非互換が宣言されている mod が両方とも有効になっています: {}".format(pair)
                if note not in notes:
                    notes.append(note)
    return notes


# --------------------------------------------------------------------------
# 1回きりの処理の実行
# --------------------------------------------------------------------------
def _dispatch_ready() -> None:
    """この boot で積まれた on_ready を流す。

    Clock に載せるのは、`boot()` が注入したリモートスレッドの上で走っていて、
    ゲームの状態（Kivy のウィジェット、pygame の音）をそこから触れないため。
    `schedule_once` は次のフレーム＝メインスレッドで呼ばれる。
    """
    entries = _state["ready"]
    _state["ready"] = []
    _state["ready_dispatched"] = _state.get("generation")
    if not entries:
        return

    try:
        from kivy.clock import Clock
    except Exception:
        Clock = None      # ゲームの外（オフライン検証など）

    log("on_ready: {} task(s){}".format(
        len(entries), "" if Clock else " (no kivy Clock; running inline)"))

    generation = _state.get("generation")
    for name, fn, delay in entries:
        # 既定引数で束縛する。
        # ループ変数のまま閉じ込めると、
        # Clock が呼ぶ頃には最後の1件を全員が指している。
        def call(_dt=None, name=name, fn=fn):
            pending = _pending_store()
            if _superseded(generation):
                # 待っている間に別の boot（注入し直し・遅れた当て直し）が走った。
                # 古い世代のコードは走らせない。新しい世代が積み直していなければ（MOD を切った・
                # 条件が外れた・外した）、印も外して次の boot で積めるようにする。
                if pending.get(name) == generation:
                    pending.pop(name, None)
                    _once_store().discard(name)
                log("on_ready: {} from an earlier boot skipped (gen {})".format(name, generation))
                return
            if pending.get(name) == generation:
                pending.pop(name, None)
            try:
                fn()
                log("on_ready: {} done".format(name))
            except BaseException:
                # ここは Clock（メインスレッド）の中なので、投げるとゲームが落ちる。
                log_exc("on_ready failed: {}".format(name))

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
            _once_store().discard(name)
            _pending_store().pop(name, None)
            log_exc("on_ready: could not schedule {} (will retry next boot)".format(name))


# --------------------------------------------------------------------------
# 後から import されるモジュールを待つ
# --------------------------------------------------------------------------
def _superseded(generation: str) -> bool:
    """この見張りが用済みかどうか。

    降りるべき場合が2つある。
    1つは同じローダで別の boot が走ったとき。
    もう1つは注入し直されてローダ自体が読み込み直されたときで、
    このスレッドが握っているのは古いモジュールなので、
    そのまま当て直すと二重に適用してしまう。
    後者は sys.modules の中身が別の _state を持っているかどうかで見分ける。
    """
    if _state.get("generation") != generation:
        return True
    current = sys.modules.get(__name__)
    return current is not None and getattr(current, "_state", None) is not _state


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
    log("deferred: {} in use; {} hook(s) for {} will not be waited for "
        "(that path is not taken in this run)".format(
            "/".join(providers), moved, ", ".join(local)))
    # 台帳が変わったので書き直す。
    # GUI は status.json しか見ていないので、
    # ここで書かないと「途中」のまま残る（それがこの関数を足した動機）。
    write_status(out_dir)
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
    deadline = time.monotonic() + DEFERRED_TIMEOUT
    while True:
        if deadline is not None and time.monotonic() >= deadline:
            # 起動の段階適用の分は諦める。画面を開くまで来ない分（`ON_DEMAND_MODULES`）だけで見張り続ける。
            late = [n for n in pending
                    if sys.modules.get(n) is None and n not in ON_DEMAND_MODULES]
            if owners:
                # 持ち主待ちも同じ理由で降ろす。台帳を引く鍵はモジュール名（`_owner_modules`）。
                late = late + [n for n in _owner_modules(owners) if n not in late]
            if late:
                log("deferred: gave up after {:.0f}s; still not resolvable: {}".format(
                    DEFERRED_TIMEOUT, ", ".join(late)), level="WARN")
                # 見張りが降りた以上、もう当たらない。
                # `deferred` のまま残すと「まだ待っている」と読めてしまうので、
                # 諦めたことを台帳に書いて status.json へ流す。
                if _registry.settle_deferred(late, "gave up after {:.0f}s".format(DEFERRED_TIMEOUT)):
                    write_status(out_dir)
            pending = [n for n in pending if n in ON_DEMAND_MODULES]
            owners = []
            deadline = None
            if not pending:
                return
        time.sleep(DEFERRED_POLL)
        if _superseded(generation):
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
        with _boot_lock():
            if _superseded(generation):
                return
            log("deferred: {} arrived; re-applying mods".format(", ".join(note)))
            _state["deferred_boots"] += 1
            try:
                boot(out_dir)
            except BaseException:
                # ここで投げるとゲーム側のスレッドを道連れにするので、
                # 記録だけして降りる。
                log_exc("deferred re-apply failed")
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
    if _state["deferred_boots"] >= MAX_DEFERRED_BOOTS:
        log("deferred: already re-applied {} time(s); not watching again for {}".format(
            _state["deferred_boots"], ", ".join(waiting)), level="WARN")
        settle = pending + [n for n in _owner_modules(owners) if n not in pending]
        if _registry.settle_deferred(settle, "re-apply limit reached"):
            write_status(out_dir)
        return
    log("deferred: waiting for {} (checking every {:.0f}s)".format(
        ", ".join(waiting), DEFERRED_POLL))
    threading.Thread(target=_deferred_loop,
                     args=(out_dir, generation, pending, owners),
                     name="instantale_modloader.deferred", daemon=True).start()


# boot() と unload() を1本ずつにする錠。
# 遅延当て直しの boot（見張りのスレッド）の最中に手で注入し直すと、2本の boot が並ぶ。
# ブートストラップはローダを sys.modules から落としてから読み直すので、古い boot の
# `from . import patch` も新しい patch モジュールを引き、世代と保留と台帳を上書きし合う。
# 片方の層に相手の世代の印が付くと `unwrap_ours` が剥がさず、フックが2段に重なる。
# 新旧のローダが同じ錠を持つよう、sys に置く（`_ONCE_ATTR` と同じ理由）。
# 見張りは錠を取った後で用済みかを確かめ直し、錠を持ったまま boot() に入るので、
# 再入できる RLock にしてある。
_BOOT_LOCK_ATTR = "__instantale_boot_lock__"


def _boot_lock():
    lock = getattr(sys, _BOOT_LOCK_ATTR, None)
    if lock is None:
        # 2本が同時に作っても1つに決まるよう、辞書の setdefault で置く。
        lock = vars(sys).setdefault(_BOOT_LOCK_ATTR, threading.RLock())
    return lock


def boot(out_dir: str) -> dict:
    """注入されたブートストラップから呼ばれる入口。"""
    with _boot_lock():
        try:
            return _boot(out_dir)
        finally:
            # 途中で抜けても、前の世代の登録を引き継いだままにしない
            _end_grace()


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
    base, layers = _prices.item_price_sources()
    _inn_answer, inn_layers = _prices.inn_price_sources()
    return (set(_durations.owners()) | {base} | set(layers) | set(inn_layers)
            | set(_combat.owners()) | set(_equipment.owners()) | set(_abilities.owners())
            | set(_battle_effects.owners()) | set(_items.shown_image_owners()))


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
    owners = set(manifests) | _window_owners()
    gone = []
    for owner in sorted(owners - ok - {""}):
        if _durations.forget(owner, write=log):
            gone.append(owner)
    return gone


def _rebind_cloud_resources() -> None:
    """クラウドの SDK の資源に、クライアントの今の送りの手を掴み直させる（`llm.rebind_cloud_resources`）。

    注入の終わり（前の世代の層を剥がした後）とローダを外した後に呼ぶ。
    呼ばないと、資源が作られた時の世代の包みが、ゲームを閉じるまで使われ続ける。
    """
    try:
        from . import llm as _llm
        count = _llm.rebind_cloud_resources()
        if count:
            log("rebound {} cloud SDK call(s) to the current hooks".format(count))
    except BaseException:
        log_exc("cannot rebind the cloud SDK resources")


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
            install(ctx, log)
            done.append(name)
        except BaseException:
            log_exc("cannot install the {} window".format(name))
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
    generation = _state.get("generation")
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
                install(ctx, write=_patch.gate_writer(name, log))
            finally:
                _registry.end_mod()
            rebuilt.append(name)
        except BaseException:
            log_exc("cannot keep the save gate of {}".format(name))
    if rebuilt:
        log_unrepeated("raised the save gate(s) of the earlier boot again: {}".format(", ".join(rebuilt)))
    return rebuilt


def _boot(out_dir: str) -> dict:
    _state["out_dir"] = out_dir
    _state["log_path"] = os.path.join(out_dir, "modloader.log")
    _state["boot_count"] += 1
    _roll_logged_lines()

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
    _begin_grace(_state.get("generation"))
    _state["generation"] = generation
    _state.setdefault("generations", []).append(generation)
    from . import patch as _patch
    _patch.set_generation(generation)

    log("=" * 70)
    log("instantale_modloader {} (API {}) boot #{} gen={} (pid {})".format(
        __version__, API, _state["boot_count"], generation, os.getpid()))
    log("python {} | {} modules loaded".format(sys.version.split()[0], len(sys.modules)))

    runtime_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ctx = ModContext(out_dir, runtime_dir)
    # 場所は毎回ログに出す。
    # out/ を消してくださいと頼めるのは、永続データがそこに無いと言い切れるときだけなので、
    # どこを使っているかを残す。
    _state["state_dir"] = ctx.state_dir
    log("out {} | state {}".format(out_dir, ctx.state_dir))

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
        log_exc("cannot install the sender rebuild hook")

    results: dict[str, str] = {}
    settings: dict[str, dict] = {}
    _state["ready"] = []      # 前回の boot で流し残した分は持ち越さない
    _state.pop("ready_dispatched", None)     # この boot の分はまだ流していない（`on_ready`）
    # `ctx.config` はここを読む。
    # apply() が始まる前に**この boot のもの**に差し替えておくこと（同じ辞書を持たせるので、以降は
    # settings に足すだけで見える）。
    # 前回の boot の値を残すと、設定を宣言しなくなった mod に古い値が見え続ける。
    _state["settings"] = settings

    try:
        found = discover()
    except BaseException:
        # ここで投げるとブートストラップまで抜けて、ローダごと動かない。
        # 空の構成で続ける（status.json と見張りは立つ）。
        log_exc("discover failed; no mod is applied in this boot")
        found = {"mods_dir": _mods_dir(), "dirs": {}, "local": set(), "order": [],
                 "manifests": {}, "notes": [],
                 "problems": ["MOD の一覧を作れませんでした（modloader.log を参照）"]}
    mods_dir = found["mods_dir"]
    dirs = found.get("dirs") or {}
    manifests = found["manifests"]
    names = found["order"]
    from . import gates as _gates
    _state["manifests"] = manifests
    _state["problems"] = found["problems"]

    # 宣言と実体のずれは先に出す。
    # この後に mod ごとのログが数十行流れるので、後ろに回すと埋もれる。
    for line in found["problems"]:
        log(line, level="WARN")
    # 知らせ（手元用の順序ファイルを使っている、など）は WARN にしない。
    # 直すべきずれではないが、**何で動いているかは必ず残す**。
    for line in found.get("notes", []):
        log(line)

    if not os.path.isdir(mods_dir):
        log("no mods dir at {}".format(mods_dir), level="WARN")
    else:
        # 選んだ設定値。
        # 全 mod ぶんまとめて1回読む。
        chosen = _config.load_store(runtime_dir)
        log("{} mod(s) in {}".format(len(names), mods_dir))
        # `local/` から読んだものは在り処ごと残す。
        # 配布物には無いフォルダなので、ログだけ見て構成を追えるようにしておく。
        from_local = [n for n in names if n in (found.get("local") or set())]
        if from_local:
            log("{} of them from {}: {}".format(
                len(from_local), _local_mods_dir(mods_dir), ", ".join(from_local)))
        # 前の世代の保存の関所を、MOD が `save_game` を包み始める前に今の世代で立て直す。
        try:
            _keep_save_gates(ctx)
        except BaseException:
            log_exc("cannot keep the save gates")
        # 新しい主人公を始めたときに前の周回の控えを退避する関所（loads.NEW_GAME）。登録する MOD が無くても立てる。
        try:
            _declare_save_dirs(manifests)
            from . import loads as _loads
            _registry.begin_mod("(loader)")
            try:
                _loads.install(ctx, _loads.NEW_GAME, log)
                _loads.install_new_player(ctx, log)
                # 新しい主人公の世界に、主人公と関わった記録が初めから入っていたらログに出す（書き換えない）。
                from . import npcs as _npcs
                _npcs.install_trace_notice(ctx, log)
            finally:
                _registry.end_mod()
        except BaseException:
            log_exc("cannot install the new game gate")
        # 外側に立てる窓口（並びは _install_outer_windows）は、適用の間は包まない。
        # 全 MOD の適用の後に、下の `_install_outer_windows` がローダの ctx で外側に立てる（gates.defer_outermost）。
        _gates.defer_outermost(True)
        for fname in names:
            manifest = manifests[fname]

            # ローダ API の可否を**コードを読み込む前に**判定する。
            # 名乗りが JSON にあるからここで撥ねられる。
            # 扱えない mod を import してから AttributeError で落ちるのに比べ、
            # 画面に読める形で止まる。
            verdict, reason = api_status(manifest)
            if verdict:
                log("{}: {}".format(fname, reason), level="WARN")
                results[fname] = verdict
                continue

            # 在り処は `dirs` が持つ（`runtime/mods` か `local/`）。
            # ここで `mods_dir` を決め打つと、`local/` の mod だけ入口が見つからない。
            path = os.path.join(dirs.get(fname, mods_dir), fname,
                                manifest["entry"])

            # 読み込みでも apply() でも、失敗したらログに残して次の mod へ進む。
            # 1つの mod が壊れているせいで残り全部が動かないのを防ぐため。
            if not os.path.isfile(path):
                log("{}: entry {!r} not found".format(fname, manifest["entry"]),
                    level="WARN")
                results[fname] = "no-entry"
                continue
            try:
                module = _load_mod_file(path, fname)
            except BaseException:
                log_exc("load failed: {}".format(fname))
                results[fname] = "load-error"
                continue

            apply_fn = getattr(module, "apply", None)
            if apply_fn is None:
                log("{} has no apply(), skipped".format(fname), level="WARN")
                results[fname] = "no-apply"
                continue

            # この mod の区切りで何か書いたか（`applied:` を省けるかの判定）。
            written_at_start = _state.get("lines_written", 0)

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
                    log_exc("settings failed: {}".format(fname))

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
                log_exc("apply failed: {}".format(fname))
                results[fname] = "apply-error"
                continue
            finally:
                _registry.end_mod()
                ctx._mod = None
                ctx._mod_root = None
            # 前の boot と同じで、この mod が今回1行も書いていなければ省く。
            # 何か書いたなら、その行がどの mod のものかを読めるよう必ず書く。
            if _state.get("lines_written", 0) != written_at_start:
                _state.setdefault("logged_now", set()).add("applied: {}".format(fname))
                log("applied: {}".format(fname))
            else:
                log_unrepeated("applied: {}".format(fname))
            results[fname] = "ok"

    _gates.defer_outermost(False)
    _state["mods"] = results
    _state["settings"] = settings
    _state["booted"] = True

    # 今回当て直されなかった前の世代のフックと、登録簿に残った前の世代の関数を片付ける。
    # 「切ったのに効いている」を残さない（`config.debug_mode` の「切り替えが効くのは
    # 次の注入から」もこれで成り立つ）。
    # 剥がす前に、残すはずの保存の関所を今の世代で立て直す（別の MOD の包みが剥がしていることがある）。
    try:
        _keep_save_gates(ctx)
    except BaseException:
        log_exc("cannot keep the save gates")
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
        log_exc("cannot install the title version")
    # 作業スレッドが死んだときに待機のまま止めない（stalls.py）。MOD の層より後に当てる。
    try:
        from . import stalls as _stalls
        _registry.begin_mod("(loader)")
        try:
            _stalls.install(ctx)
        finally:
            _registry.end_mod()
    except BaseException:
        log_exc("cannot install the stall guard")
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
        log_exc("cannot install the battle effects")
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
        log_exc("cannot install the ability bonuses")
    # 全部の MOD とローダの部品が登録し直した。前の世代の登録の引き継ぎをここで終える
    # （登録し直さなかった持ち主は、ここから呼ばれない）。
    _end_grace(generation)
    try:
        _patch.drop_stale_layers()
    except BaseException:
        log_exc("cannot drop the stale patch layers")
    _rebind_cloud_resources()
    # ゲームの更新で MOD が効かなくなったのを、遊んでいる間に見つける（drift.py）。
    # 包みの控え（`patch.placements()`）が揃った後に立てる。
    try:
        from . import drift as _drift
        _drift.start(ctx, out_dir)
    except BaseException:
        log_exc("cannot start the drift watch")
    try:
        _forget_unapplied(results, manifests)
    except BaseException:
        log_exc("cannot forget the durations of the mods not applied")
    try:
        # 左下の MOD 用のボタンの一覧から、今回適用されなかった MOD の行を外す（1つも無ければボタンごと外す）
        from . import hudicons as _hudicons
        _hudicons.settle()
    except BaseException:
        log_exc("cannot settle the hud icons")
    try:
        # 当て直しの途中に来た選択肢の組み直しには、まだ登録し直していない MOD のボタンが無い。揃ったので組み直させる
        from . import choices as _choices
        _choices.settle(ctx)
    except BaseException:
        log_exc("cannot settle the choices")

    ok = sum(1 for v in results.values() if v == "ok")
    log("-" * 70)
    log("boot complete: {}/{} mod(s) applied".format(ok, len(results)))

    # 適用に失敗した mod を先に名指しする。
    # トレースバックは上に出ているが、
    # 何本読み込んだか分からないログの中では埋もれるため。
    broken = {f: v for f, v in results.items() if v != "ok"}
    if broken:
        log("{} mod(s) not applied:".format(len(broken)), level="WARN")
        for fname in sorted(broken):
            log("  {} [{}]".format(fname, broken[fname]), level="WARN")

    # どの mod がどこへ当てたか、重なりはどこか、解決できなかった対象は何か。
    # ゲーム更新で関数が消えた場合はここの UNRESOLVED に出る。
    # 重なりの節の各行（`対象 <- MOD, ...`）は前の boot と同じなら書かない（`log_unrepeated`）。
    # 遅れて当て直す boot では大半が同じ行だった（実測。180行ほどのうち9割以上）。
    # 今の全体は `status.json` の `patches.conflicts` にある。
    # 見出しと、保留・見送り・UNRESOLVED の節は毎回書く。
    # 画面を開くまで来ないモジュール宛ての保留は、報告と status.json の前に分けておく（`ON_DEMAND_MODULES`）。
    _registry.mark_on_demand(ON_DEMAND_MODULES)
    section = None
    for line in _registry.format_report():
        if not line.startswith("  "):
            section = line.split(" ", 1)[0]
            log(line)
        elif section == "overlapping":
            log_unrepeated(line)
        else:
            log(line)
    if _state.get("replaced_own"):
        log("replaced {} patch layer(s) left by the earlier boot(s) of this injection".format(
            _state["replaced_own"]))
    if _state.get("repeats"):
        log("{} line(s) same as an earlier boot of this injection were not repeated "
            "(wrapped / replacing / rebound / setting / applied / overlapping / mod info)"
            .format(_state["repeats"]))
    log("-" * 70)

    # ここまでの結果をファイルへ落とす。
    # GUI はこれを読んで「何本入ったか・何が失敗したか」を出す（動いているプロセスへ問い合わせる経路が無いため）。
    write_status(out_dir)

    # 1回きりの処理を流す。
    # mod の適用が全部済んでから（適用中に Clock が回り始めると、
    # まだ当たっていないパッチを前提にした処理が走りうる）。
    _dispatch_ready()

    # まだ import されていないモジュール宛てのフックがあれば、現れるまで見張る。
    # mod の適用が全部終わってから立てること（適用中に当て直しが走らないように）。
    _arm_deferred(out_dir, generation)
    return dict(results)


STATUS_NAME = "status.json"


def write_status(out_dir: str | None = None) -> str | None:
    """`status()` の中身を `out/status.json` に書く。

    台帳も適用結果も、これまでプロセスの中にしか無かった。
    `status()` は用意されていたが**呼ぶ側が存在せず**、
    GUI は注入が成功したかどうかしか出せていなかった（「28個中3個が
    apply-error」はログを自力で開かないと分からない）。

    ゲームの中から問い合わせる経路を作るには注入をもう1本増やすことになるので、
    boot の最後に**こちらから書き出す**。
    1方向で済み、ゲームが終了した後でも読める。

    遅延当て直し（`_arm_deferred`）のたびに上書きされるので、中身は常に最新の boot。
    ログ（`*.log` / `*.jsonl`）とは別扱いなので世代管理の対象にしない。
    常に「今の状態」を表すファイルで、履歴に意味が無い。
    """
    out_dir = out_dir or _state.get("out_dir")
    if not out_dir:
        return None
    path = os.path.join(out_dir, STATUS_NAME)
    # 失っても次の注入で作り直される軽いファイルだが、
    # 書き方は他と揃える（「なぜここだけ素朴な open なのか」を残さない）。
    # 書けなくても boot は続ける。報告のためのファイルなので、無くても遊べる。
    return path if write_json(path, status(), indent=2) else None


def unload(out_dir: str | None = None) -> dict:
    """当てたパッチを全て剥がして、素のゲームに戻す。

    ゲームを終了せずに mod を外すための入口。
    `tools/injector.py --unload` がこれを呼ぶ。
    記録は `sys` に置いてあるので（patch.py の `_undo_log`）、
    注入から今までの間にローダが何度読み直されていても剥がせる。

    **完全に元通りにはならない**ことは断っておく。
    戻せるのは属性の差し替えと複製束縛の張り替えだけで、次のものは戻らない:

        `on_ready` で既に起きた副作用（掃除・状態ファイルの初期化）
        mod がゲームの状態そのものに書いた値（パーティの名簿・依頼）
        mod が立てたスレッドや Clock の予約

    例外が1つある。`modnpc` の NPC と `modfacility` の施設は**剥がす前に世界から降ろす**
    （`modnpc.purge` / `modfacility.purge`）。
    あれは「セーブに残さない」ことを保存の関所1箇所で守っているので、
    関所だけ消して世界に残すと、次の保存でセーブに焼かれてしまう。

    そのため「入れ忘れた状態に戻す」用途ではなく、**mod を疑うときの切り分け**に使うもの。
    素のゲームで確かめたいなら、注入せずに起動し直すのが確実。
    """
    with _boot_lock():
        return _unload(out_dir)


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
            log_exc("the job on the main thread failed")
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
        running, why = _main_loop_state()
        if running and waited < limit:
            log("the main thread has not taken the job in {:.0f}s; waiting ({})".format(
                waited, why), level="WARN")
            continue
        if claim.acquire(False):
            # まだ誰も取っていない。後から Clock が呼んでも走らないよう、ここで取って捨てる。
            log("gave up the job after {:.0f}s without running it ({})".format(waited, why),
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
        _state["out_dir"] = out_dir
        _state["log_path"] = os.path.join(out_dir, "modloader.log")

    from . import patch as _patch
    log("=" * 70)
    log("unload: reverting patches (gen={})".format(_state.get("generation")))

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
            log_exc("unload: cannot take the mod npcs off the world")
        try:
            from . import modfacility as _modfacility
            if _modfacility.registry():
                from . import ui as _ui
                _modfacility.purge(_ui.find_app())
        except Exception:
            log_exc("unload: cannot take the mod facilities off the towns")
        try:
            # 左下の MOD 用のボタンを外し、ゲームの4つのアイコンを元の位置へ戻す
            from . import hudicons as _hudicons
            _hudicons.remove_all()
        except Exception:
            log_exc("unload: cannot remove the hud icons")
        try:
            # 「家と施設」の窓を閉じ、330/331 が置いた側を外す
            from . import holdings as _holdings
            _holdings.remove_all()
        except Exception:
            log_exc("unload: cannot remove the holdings window")
        try:
            # 剥がした包みを見回りが付け直さないよう、先に止める
            from . import drift as _drift
            _drift.stop()
        except Exception:
            log_exc("unload: cannot stop the drift watch")
        reverted = _patch.revert_all()
        _rebind_cloud_resources()
        return reverted

    ran, count = _run_on_main_thread(take_down, UNLOAD_WAIT, UNLOAD_GIVE_UP)
    if not ran:
        # 何も剥がしていない（メインループが止まっている・手が空かないまま上限を過ぎた）。
        # 窓口の登録簿や台帳も今のまま残す。投げて `bootstrap.log` に失敗を残す（GUI はそれを読む）。
        log("unload: nothing was reverted; try again when the game is idle", level="ERROR")
        raise RuntimeError("unload gave up: the main thread did not take the job")
    count = count or 0
    # 積んだまま走っていない on_ready は、古い世代として走らずに捨てられる（`_dispatch_ready`）。
    # 印も外して、次の注入で積めるようにする。
    pending = _pending_store()
    if pending:
        _once_store().difference_update(pending)
        log("unload: {} on_ready task(s) still waiting were dropped".format(len(pending)))
        pending.clear()
    # 期間・日数の望み・値段・装備の窓口の登録簿も空にする（関所が剥がれた後も sys に残るため）。
    try:
        from . import durations as _durations
        from . import abilities as _abilities
        for owner in sorted(_window_owners() - {""}):
            _durations.forget(owner, write=log)
        # 読み口はクラスに残る（剥がさない）。場面の包みが剥がれたので補正は足されないが、念のため素通しにする
        _abilities.detach()
    except Exception:
        log_exc("unload: cannot forget the durations")
    _state["mods"] = {}
    _state["settings"] = {}
    _state["booted"] = False
    _state["unloaded"] = count
    from . import patch_registry as _registry
    _registry.reset()
    write_status()
    log("unload: done; {} patch(es) reverted".format(count))
    log("note: on_ready side effects and game-state writes are not undone")
    return {"reverted": count}


def status() -> dict:
    """今のローダの状態を返す。動いているプロセスに問い合わせて調べるとき用。

    これ1回で GUI が要るものが揃うようにしてある:

        ["mods"]       フォルダ名 -> "ok" / "load-error" / "apply-error" / "no-apply"
                       / "no-entry" / "api-too-new" / "api-too-old"
        ["manifests"]  フォルダ名 -> 名乗り（name/description は {"en","ja"}）
        ["settings"]   フォルダ名 -> その mod に実際に効いている設定値
        ["problems"]   宣言と実体のずれ（順序・依存・非互換）。人が読む行
        ["patches"]    台帳（by_target / by_mod / conflicts / unresolved / counts）と、
                       関所に前後の処理を預けた MOD（gates。対象 -> {関所: [MOD, ...]}）
        ["api"]        このローダの API 番号

    `_state` を浅く写してから台帳を足している。
    `_state` をそのまま返すと呼び出し側の書き換えがローダに届いてしまうため。

    `ready`（実行待ちの関数）は落とす。
    関数は JSON にできないので、そのまま残すと
    `write_status()` がこれ1つのために失敗する。
    """
    from . import patch_registry as _registry
    snapshot = dict(_state)
    # 内部の控え（定型の行の集合）は読む側が無く、文字列にすると数百 KB になる
    for key in ("ready", "logged_before", "logged_now"):
        snapshot.pop(key, None)
    snapshot["ready_pending"] = len(_state.get("ready") or [])
    snapshot["patches"] = _registry.summary()
    # 関所に前後の処理を預けた MOD は台帳に載らないので、対象ごとに足す（TECH.md §3.7.2）
    try:
        from . import gates as _gates
        snapshot["patches"]["gates"] = _gates.subscribers()
    except Exception:
        snapshot["patches"]["gates"] = {}
    try:
        from . import drift as _drift
        snapshot["drift"] = _drift.report()
    except Exception:
        snapshot["drift"] = {}
    snapshot["written_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    return snapshot


def patches() -> dict:
    """対象 -> その対象に当てた mod の一覧。動いているプロセスへの問い合わせ用。"""
    from . import patch_registry as _registry
    return _registry.by_target()


def mod_patches() -> dict:
    """mod -> その mod が当てた対象の一覧（`patches()` の逆引き）。"""
    from . import patch_registry as _registry
    return _registry.by_mod()


def conflicts() -> dict:
    """2つ以上の mod が触っている対象だけ。"""
    from . import patch_registry as _registry
    return _registry.conflicts()
