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
import json
import os
import sys
import tempfile
import threading
import time
import traceback

__version__ = "1.26.0"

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


# 小さな窓口（factions / quest_bands / quest_claims / quest_clients / rumors / sheet_text / shop_lineup / talk_affinity / town_events /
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


# MOD の探索・適用順・`mod.json` の読み取りは `_discovery.py` に在る。名前はここから引く。
from . import _discovery  # noqa: E402

_mods_dir = _discovery._mods_dir
LOCAL_DIRNAME = _discovery.LOCAL_DIRNAME
_local_mods_dir = _discovery._local_mods_dir
MANIFEST_NAME = _discovery.MANIFEST_NAME
ORDER_NAME = _discovery.ORDER_NAME
KINDS = _discovery.KINDS
ORDER_LOCAL_NAME = _discovery.ORDER_LOCAL_NAME
order_path = _discovery.order_path
_installed = _discovery._installed
is_wip = _discovery.is_wip
discover = _discovery.discover
_order = _discovery._order
_load_mod_file = _discovery._load_mod_file
_manifest = _discovery._manifest
STATE_LIFETIMES = _discovery.STATE_LIFETIMES
_state_lifetime_decl = _discovery._state_lifetime_decl
_declare_save_dirs = _discovery._declare_save_dirs
_state_decl = _discovery._state_decl
_tool_decl = _discovery._tool_decl
api_status = _discovery.api_status
_config_module = _discovery._config_module
_sort_dependencies = _discovery._sort_dependencies
_check_conflicts = _discovery._check_conflicts


# 更新の後の片付け（改名・取り込み・外した設定・外した選択肢の値）は `migrations.py` に在る。
# 表も関数もここから同じ名前で引けるように並べる（GUI・watcher・検査が `ml.drop_renamed` などで呼ぶ）。
# `migrations` はこの上までの定義（`log`・`read_json`・`order_path` など）を使うので、読み込むのはここ。
from . import migrations as _migrations                     # noqa: E402

ABSORBED_MODS = _migrations.ABSORBED_MODS
DROPPED_SETTINGS = _migrations.DROPPED_SETTINGS
MERGED_FLAG = _migrations.MERGED_FLAG
MERGED_MODS = _migrations.MERGED_MODS
RENAMED_MODS = _migrations.RENAMED_MODS
REPLACED_VALUES = _migrations.REPLACED_VALUES
_drop_absorbed = _migrations._drop_absorbed
_drop_retired_settings = _migrations._drop_retired_settings
_replace_retired_values = _migrations._replace_retired_values
drop_renamed = _migrations.drop_renamed
merge_settings = _migrations.merge_settings


# 起動（`_boot`）・保留した対象の当て直し・取り外し（`_unload`）の中身は `_lifecycle.py` に在る。
from . import _lifecycle  # noqa: E402

_dispatch_ready = _lifecycle._dispatch_ready
_settle_unused_local = _lifecycle._settle_unused_local
_owner_modules = _lifecycle._owner_modules
_deferred_loop = _lifecycle._deferred_loop
_arm_deferred = _lifecycle._arm_deferred
_window_owners = _lifecycle._window_owners
_forget_unapplied = _lifecycle._forget_unapplied
_rebind_cloud_resources = _lifecycle._rebind_cloud_resources
_install_outer_windows = _lifecycle._install_outer_windows
_keep_save_gates = _lifecycle._keep_save_gates
_boot = _lifecycle._boot
UNLOAD_WAIT = _lifecycle.UNLOAD_WAIT
UNLOAD_GIVE_UP = _lifecycle.UNLOAD_GIVE_UP
_main_loop_state = _lifecycle._main_loop_state
_run_on_main_thread = _lifecycle._run_on_main_thread
_unload = _lifecycle._unload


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
