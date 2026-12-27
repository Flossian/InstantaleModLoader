# -*- coding: utf-8 -*-
"""MOD を探して適用順に並べる処理と、`mod.json` の読み取り。入口は `discover`。

パッケージ（`__init__.py`）の一部で、外からは `instantale_modloader.discover` のように引く。
パッケージの名前は、差し替えた値が効くように `loader.<名前>` で引く。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

import instantale_modloader as loader


# --------------------------------------------------------------------------
# mod の探索と読み込み
# --------------------------------------------------------------------------
def _mods_dir() -> str:
    # このファイルは runtime/instantale_modloader/_discovery.py にあるので、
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
    mods_dir = mods_dir or loader._mods_dir()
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
    data = loader.read_json(path)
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
    data = loader.read_json(os.path.join(mods_dir, name, MANIFEST_NAME))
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
            loader.log("{}: \"api\" is not an integer ({!r}); treating it as {}".format(
                name, api, loader.DEFAULT_API), level="WARN")
        api = loader.DEFAULT_API

    kind = text(data.get("kind")).lower()
    if kind and kind not in KINDS:
        loader.log("{}: \"kind\" is not a known value ({!r}); treating it as unset".format(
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
        # この MOD を有効にするだけで増える LLM の使用量（回数とトークンの目安）。
        # GUI の説明の欄が警告の色で出す。設定ごとの分は `"settings"` の `"cost"`。
        "cost": localized("cost"),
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
        loader.log("{}: \"state_lifetime\" is not an object; ignored".format(name), level="WARN")
        return {}
    found = {}
    for rel, value in raw.items():
        paths = _state_decl(name, [rel]) if isinstance(rel, str) else []
        if not paths:
            continue
        if value not in STATE_LIFETIMES:
            loader.log("{}: \"state_lifetime\" value {!r} for {!r} is not one of ({}); ignored".format(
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
            loader.log("{}: \"state\" is not a list; ignored".format(name), level="WARN")
        return []
    found = []
    for item in raw:
        parts = [p for p in str(item).replace("\\", "/").split("/") if p] if isinstance(item, str) else []
        # 先頭の区切りは直に見る（Windows の 3.13 から `os.path.isabs("/x")` は False）。
        if (not parts or str(item)[:1] in ("/", "\\") or ":" in str(item)
                or any(p in (".", "..") for p in parts)):
            loader.log("{}: \"state\" entry {!r} is not a relative path inside state/; ignored".format(name, item),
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
            loader.log("{}: \"tool\" is not an object; ignored".format(name), level="WARN")
        return None
    entry = raw.get("entry")
    if not isinstance(entry, str) or not entry.strip():
        loader.log("{}: \"tool\" has no \"entry\"; ignored".format(name), level="WARN")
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
    api = manifest.get("api", loader.DEFAULT_API)
    if api > loader.API:
        return ("api-too-new",
                "needs loader API {} but this loader provides {}; "
                "update InstantaleModLoader".format(api, loader.API))
    if api < loader.MIN_API:
        return ("api-too-old",
                "written for loader API {}, no longer supported (minimum is {})"
                .format(api, loader.MIN_API))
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
