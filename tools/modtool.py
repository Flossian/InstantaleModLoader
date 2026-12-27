# -*- coding: utf-8 -*-
r"""MOD 同梱の設定画面（`mod.json` の `"tool"`）が共有する土台。TECH.md §3.12。

`tool.py` は**ゲームの外**で走る tkinter スクリプト。
どの道具も同じことを最初にする ― 場所を決め、設定を読み、窓の大きさを思い出し、
配色を借り、保存のときに壊れない書き込みをする。
これを6本に写していたら実際にずれた（`save_window` が4変種になり、
そのうち1本は最大化した窓の寸法を壊していた）。

##### なぜ `instantale_modloader` ではなく `tools\` なのか

| | 置き場 | 理由 |
|---|---|---|
| ゲームの中でも要るもの | `instantale_modloader.*` | 注入したモジュールから引ける唯一の場所 |
| ゲームの外だけのもの | `tools\modtool.py`（ここ） | ローダ package はゲームが boot で読む。tkinter 依存を足さない |

裏返しの決まり: **ゲームの中のコードは `tools\` を import しない**
（配布物ではローダ側にしか無く、注入時の `sys.path` にも無い）。
セーブの読み方のように両側で要るものは `instantale_modloader.saves` に在る。

##### 道具側に書く仕掛け（これだけ）

    MOD_DIR = os.path.dirname(os.path.abspath(__file__))
    _ROOT = os.environ.get("IML_ROOT") or ""
    for _tools in ([os.path.join(_ROOT, "tools")] if _ROOT else []) + [
            os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
        if os.path.isfile(os.path.join(_tools, "modtool.py")):     # 見つかった最初の候補で止める
            if _tools not in sys.path:
                sys.path.insert(0, _tools)
            break

    import modtool

3つ上のフォールバックは**省略できない**。
`IML_ROOT` が指す先に `tools\` が無い場合（オフラインの検査は `runtime\` だけの
仮フォルダを渡す）と、環境変数が無い直接起動（§3.12 の約束）の両方がここを通る。
`_ROOT` が空のとき `os.path.join("", "tools")` は相対 `"tools"` になり、
`cwd` は MOD フォルダなので MOD 自身が `tools\` を持つと誤爆する ― だから空なら候補に入れない。

##### ここは状態を持たない

`MOD_DIR` をモジュール変数に持たず、全部の関数が引数で受ける。
オフラインの検査は1プロセスで複数の `tool.py` を読み込むので、
状態を持つと2本目が1本目の場所を掴む。
例外は画面の言語（下）で、決めた言語はプロセスの環境変数 `IML_LANG` に置く。

##### 画面の言語（TECH.md §5.17）

道具の画面はゲームの表示言語（`%LOCALAPPDATA%` 側の `config.json` の `ui_setting.language`）に合わせる。
決めるのは `use_game_language()` の1か所で、決めた言語を環境変数 `IML_LANG` に入れる。
ゲームの外ではローダの `i18n.locale()` がこの変数を読むので、`i18n.translator` がそのまま画面の言語で引く。
`IML_LANG` が既に在ればそれを使う（試しで言語を替えるとき。`gui.py` から開いた道具は `gui.py` が決めた値を継ぐ）。

`tool.py` が自分の文を訳すときは、`import modtool` の後にこう書く。

    import modtool

    modtool.use_game_language(MOD_DIR)            # 言語を決め、ローダを sys.path に載せる
    from instantale_modloader import i18n         # noqa: E402
    t = i18n.translator(__file__)                 # 表は MOD のフォルダの lang/en.json

    t("世界")                                     # 画面の文は日本語の原文をキーに引く
    modtool.text_of(info.get("name"))             # mod.json の {"ja": …, "en": …} は画面の言語で選ぶ

表を作る・揃えるのは `python tools/i18n_extract.py --init <MOD>`（MOD のフォルダの .py を全部見る）。
`use_game_language` を呼ばずに直接起動した道具は、`IML_LANG` が無ければ日本語のまま出る。
この土台が組む部分（題・共通のボタン・宣言の設定の欄・確認の文）は `t()` で引いてある。
土台の文の表は `tools/lang/en.json`。
"""

import io
import json
import os
import re
import sys

#: 窓の大きさと位置を残す先（設定画面が自分の窓を覚えるのと同じファイル）。
GUI_CONFIG = ("settings", "gui.json")

#: `gui.json` の中で道具の窓を集めている項。鍵は MOD のフォルダ名。
WINDOW_KEY = "tool_window"

#: 道具の画面の言語を渡す環境変数（ローダの `i18n.LANG_ENV` と同じ名前）。
LANG_ENV = "IML_LANG"

#: ゲームの設定ファイル（`saves.data_dir()` の直下）。API 鍵も入っているので、読むのは画面の言語の項だけ。
GAME_CONFIG = "config.json"

#: 原文の言語。言語が決まらないときもこれ。
SOURCE_LANG = "ja"

#: `mod.json` の表示名の辞書が持つもう1つの言語。原文の言語でない画面はこちらを引く。
OTHER_LANG = "en"


def mark(text):
    """何もせずに `text` を返す。定数に置いた原文を `tools/i18n_extract.py` に拾わせる印（TECH.md §5.17）。"""
    return text


# ----------------------------------------------------------------- 名前と場所
def mod_name(mod_dir):
    """`mod_settings.json` と `gui.json` で使う MOD の名前（フォルダ名）。

    番号込み（`322_battle_bgm`）。設定の置き場の鍵はローダ側もこの形なので、
    番号を振り直すと**その MOD の設定は既定に戻る**。
    戻ってよいことにしてある（番号の振り直しは配る前の作業で、遊んでいる人には起きない）。

    `normpath` を通すのは、末尾に区切りが付いた `mod_dir` を渡されても
    `basename` が空文字にならないようにするため。
    """
    return os.path.basename(os.path.normpath(mod_dir))


def state_dirname(mod_dir):
    r"""`state\` の下のフォルダ名。番号を落とした形（各 MOD の本体の定数と同じ）。

    `mod_settings.json` の鍵（`mod_name`）と違って**番号を落とす**。
    こちらは遊びの続きが入っているので、番号を振り直しても
    控えが行方不明になってはいけない（§3.11）。

    落とし方は最初の `_` まで。`split("_", 1)[-1]` にしてあるので、
    `_` を含まない名前（`local/` に置いた手元の MOD など）でも
    添字の外に出ずに元の名前がそのまま返る。
    """
    return mod_name(mod_dir).split("_", 1)[-1]


def locate(mod_dir):
    r"""`(root, state_dir, game_dir)`。環境変数が無ければ自分の位置から組む。

    `root` は配布フォルダの根（`runtime\` と `settings\` の親）。
    `game_dir` は `instantale.exe` の在る所で、**セーブはそこには無い**
    （セーブの置き場は `instantale_modloader.saves.data_dir()`）。
    渡されていなければ設定画面が覚えている `game_path` から組む。
    """
    # 3つ上は `runtime/mods/<MOD>/` の親の親の親（＝配布フォルダの根）。
    # 環境変数を先に見るのは、`IML_ROOT` が別の場所を指す使い方があるため
    # （検証用の仮フォルダ、`local/` に置いた MOD）。
    root = os.environ.get("IML_ROOT") or os.path.normpath(
        os.path.join(mod_dir, os.pardir, os.pardir, os.pardir))
    state_dir = os.environ.get("IML_STATE_DIR") or os.path.join(root, "state")
    game_dir = os.environ.get("IML_GAME_DIR") or ""
    if not game_dir:
        # 直接起動（`python runtime/mods/322_battle_bgm/tool.py`）では環境変数が無い。
        # 設定画面が覚えているゲームの場所を借りると、そのときも曲や絵が見える。
        # `gui.json` が配列でも `read_json` が空の辞書にするので、壊れた設定で道具が開かないことはない。
        game_path = read_json(gui_config_path(root)).get("game_path") or ""
        game_dir = os.path.dirname(game_path) if isinstance(game_path, str) and game_path else ""
    return root, state_dir, game_dir


def gui_config_path(root):
    r"""`settings\gui.json`。設定画面と道具が同じファイルを分けて使う（§3.12）。"""
    return os.path.join(root, *GUI_CONFIG)


# ----------------------------------------------------------------- ローダを引く
def add_loader_path(root="", mod_dir=""):
    r"""`instantale_modloader` を import できるようにする。足した `runtime\` を返す。

    `root\runtime` を先に見て、無ければ `mod_dir` の2つ上（`runtime\mods\<MOD>\` の親の親）。
    どちらも無ければ空文字（呼び側の `except` に任せる）。

    **2つ目の候補は省略できない。**
    `IML_ROOT` が指す先に `runtime\` が無いことがあり（検証用の仮フォルダ）、
    そのとき「同梱のローダを使う」に倒れてほしい。
    `322_` の写しが最初からこの2段だったのを、そのまま持ってきている。

    `instantale_modloader` フォルダの実在を見てから `sys.path` に足すのは、
    在りもしない場所を先頭に積むと後続の import が遅くなるため。
    """
    for runtime in (os.path.join(root, "runtime") if root else "",
                    os.path.normpath(os.path.join(mod_dir, os.pardir, os.pardir))
                    if mod_dir else ""):
        if runtime and os.path.isdir(os.path.join(runtime, "instantale_modloader")):
            if runtime not in sys.path:
                sys.path.insert(0, runtime)
            return runtime
    return ""


# 下の3つは「`sys.path` を整えてから import する」を1行にするための口。
# import を関数の中に置いているのは、`modtool` を import しただけでは
# ローダを掴まないようにするため（`check_mods.py` のような、ローダを別に
# 用意している側から読まれても邪魔をしない）。
def loader(root="", mod_dir=""):
    """`instantale_modloader` そのもの（`write_json` を引くのに使う）。"""
    add_loader_path(root, mod_dir)
    import instantale_modloader
    return instantale_modloader


def config_module(root="", mod_dir=""):
    """`instantale_modloader.config`（宣言の読み方と設定の置き場）。"""
    add_loader_path(root, mod_dir)
    from instantale_modloader import config
    return config


def saves_module(root="", mod_dir=""):
    """`instantale_modloader.saves`（ディスクのセーブの読み方）。

    道具は別プロセスで `app` が無いので、世界の一覧はセーブを読んで作る。
    その知識はゲームの中でも要るのでローダ側に在る（§3.2.3）。
    """
    add_loader_path(root, mod_dir)
    from instantale_modloader import saves
    return saves


def world_filename(root, key, mod_dir=""):
    """世界の鍵からファイル名。本体と同じ規則（`state.world_filename`）。"""
    try:
        add_loader_path(root, mod_dir)
        from instantale_modloader import state
        return state.world_filename(key)
    except Exception:
        return key + ".json"


def world_name(save, fallback="", root="", mod_dir=""):
    """セーブの辞書から世界名。本体と同じ見方（`state.world_key_of_dict`）。

    鍵を探す順（`world_name` → `name` → `title`）を道具側に写さないための口。
    写した版が `name` の1鍵しか見ておらず、他の鍵で名前を持つ世界を取りこぼした
    実例がある（`state.py` の `world_key_of_dict` の docstring）。
    """
    try:
        add_loader_path(root, mod_dir)
        from instantale_modloader import state
        return state.world_key_of_dict(save, fallback)
    except Exception:
        return fallback


# ----------------------------------------------------------------- 画面の言語
def game_language(data_dir):
    """ゲームの表示言語（`data_dir` の `config.json` の `ui_setting.language`）。読めなければ空文字。

    `config.json` は API 鍵も持つので、この項のほかは取り出さず、中身を出力にも記録にも書かない。
    """
    if not data_dir:
        return ""
    setting = read_json(os.path.join(data_dir, GAME_CONFIG)).get("ui_setting")
    lang = setting.get("language") if isinstance(setting, dict) else None
    return lang.strip() if isinstance(lang, str) else ""


def use_game_language(mod_dir="", root=""):
    """道具の画面の言語を決めて環境変数 `IML_LANG` に入れ、その言語コードを返す。

    決める順は「`IML_LANG` → ゲームの `config.json` の `ui_setting.language` → `ja`」。
    `IML_LANG` を先に見るのは、試しで言語を替えるためと、`gui.py` が決めた値を開いた道具に継がせるため。
    `config.json` の置き場はローダの `saves.data_dir()`（導入先の `config.json` は使われていない）。
    ローダは `mod_dir` か `root` から探して `sys.path` に載せる（`add_loader_path`）。
    `mod_dir` だけ渡せば `root` は `locate()` と同じく `IML_ROOT` か MOD の3つ上。
    表の無い言語は、ローダの決まりのまま英語の表へ落ちる（TECH.md §5.17）。
    """
    if mod_dir and not root:
        root = locate(mod_dir)[0]
    # `IML_LANG` が在るときもローダは載せた。先に return していた版では、`gui.py` から開いた道具
    # （`IML_LANG` を継ぐ）で、手本どおりの `from instantale_modloader import i18n` が落ちた。
    add_loader_path(root, mod_dir)
    current = (os.environ.get(LANG_ENV) or "").strip()
    if current:
        return current
    try:
        lang = game_language(saves_module(root, mod_dir).data_dir())
    except Exception:
        lang = ""
    lang = lang or SOURCE_LANG
    os.environ[LANG_ENV] = lang
    return lang


def screen_language():
    """いまの画面の言語コード（ローダの `i18n.locale()`）。ローダが引けなければ `IML_LANG` か `ja`。"""
    try:
        from instantale_modloader import i18n
    except ImportError:
        return (os.environ.get(LANG_ENV) or "").strip() or SOURCE_LANG
    return i18n.locale()


def label_lang():
    """宣言の表示名（`config.normalize_decls` が `ja` と `en` に均した辞書）を引く言語。

    原文の言語の画面なら `ja`、ほかは `en`（表の無い言語は英語へ落ちる決まりと揃える）。
    `config.full_label` / `config.choice_text` / `config.choice_value` の `lang` に渡す。
    """
    return SOURCE_LANG if screen_language() == SOURCE_LANG else OTHER_LANG


def text_of(table, fallback=""):
    """`mod.json` の `{"ja": …, "en": …}` から画面の言語の文。素の文字列はそのまま。

    引く順は「画面の言語 → `en` → `ja`」（ローダの `Translator.pick` と同じ）。空なら `fallback`。
    """
    if isinstance(table, str):
        return table or fallback
    if not isinstance(table, dict):
        return fallback
    for code in (screen_language(), OTHER_LANG, SOURCE_LANG):
        value = table.get(code)
        if isinstance(value, str) and value.strip():
            return value
    return fallback


def t(text, /, **values):
    """土台と `gui.py` の画面の文を画面の言語で引く（表は `tools/lang/<言語>.json`。TECH.md §5.17）。

    ローダの `i18n.translator` を呼ぶたびに引く。`modtool` を import しただけではローダを掴まない
    決まり（「ローダを引く」）なので、モジュールの先頭では作らない。ローダが引けなければ原文を埋めて返す。
    中で作る翻訳関数を `t` と名付けているのは、`tools/i18n_extract.py` が
    `i18n.translator(...)` を代入した名前への呼び出しを原文として拾うため。
    """
    try:
        from instantale_modloader import i18n
    except ImportError:
        try:
            return text.format(**values) if values and isinstance(text, str) else text
        except (KeyError, IndexError, ValueError):
            return text
    t = i18n.translator(__file__)
    return t(text, **values)


def shown_default(decl, value, mod_dir):
    """文字列の設定が既定値と同じなら、既定値を MOD の表で画面の言語に引いて返す。他は `value` のまま。

    MOD は既定値と同じ文字列をゲームの言語で出す（`DEFAULT_… = i18n.mark(…)` と比べて `t()` で引く）ので、
    英語の画面で日本語の既定値を見せると、ゲームに出る文と食い違う。
    欄から読み戻すときは `stored_default` で原文へ戻す（保存する値は原文のまま）。
    """
    if not mod_dir or decl.get("type") != "str" or not isinstance(value, str) or value != decl.get("default"):
        return value
    try:
        from instantale_modloader import i18n
    except ImportError:
        return value
    return i18n.translator(mod_dir).lookup(value)


def stored_default(decl, text, mod_dir):
    """`shown_default` の逆。欄の字が既定値の訳と同じなら既定値（原文）を返す。他は `text` のまま。"""
    default = decl.get("default")
    if decl.get("type") == "str" and isinstance(default, str) and text == shown_default(decl, default, mod_dir):
        return default
    return text


# ----------------------------------------------------------------- 宣言と設定
def manifest(mod_dir):
    """`mod.json`。読めなければ `{}`。"""
    return read_json(os.path.join(mod_dir, "mod.json"))


def decls(mod_dir, root=""):
    """`mod.json` の `"settings"` を宣言の形（`config.normalize_decls`）で。

    **写しを持たない。** 項目の名前・型・既定値・上下限・選択肢は宣言が唯一の出所で、
    本体の定数とのずれは `tools/check_mods.py` が見ている。

    以前は各 `tool.py` が `SETTING_DEFAULTS = {...}` を手で書いていた。
    それは本体の定数と `mod.json` に続く**3つ目の写し**で、しかも
    `check_mods.py` の突き合わせ（宣言と本体の2者）の外に居た。
    宣言から引くようにしたので、写しが消えたうえに既存の検査が効くようになった。

    読めなければ `{}`。呼び側は空を「宣言が無い MOD」と同じに扱えばよい。
    """
    try:
        return config_module(root, mod_dir).normalize_decls(manifest(mod_dir).get("settings"))
    except Exception:
        return {}


def defaults(mod_dir, root=""):
    """宣言の既定値だけ（各 `tool.py` の `SETTING_DEFAULTS` の代わり）。

    道具側は `SETTING_DEFAULTS = modtool.defaults(MOD_DIR)` と書けば
    呼び出し側を1行も変えずに済む。
    ただし**添字ではなく `.get()` で引くこと** ―
    `mod.json` が読めないと空になるので、`SETTING_DEFAULTS[key]` は
    窓を組む途中で `KeyError` になる（リテラルだった頃は絶対に在った）。
    """
    return dict((name, decl["default"]) for name, decl in decls(mod_dir, root).items())


def load_settings(root, mod_dir):
    """この MOD に効いている設定。読めない値は宣言の既定に倒れる（`config.resolve`）。

    ゲームの中でローダが行うのと**同じ関数**を通す。
    以前は道具ごとに `isinstance` を並べて型を見ていて、
    見方が4通りに枝分かれしていた（`bool` を弾く/弾かない、負値を 0 に切る/既定へ倒す）。
    `resolve` に寄せたので、画面に出る値とゲームに効く値が食い違わない。

    読めないときは既定に倒す。**画面が開かないより出したほうがよい** ―
    設定が壊れているせいで直す画面すら開かない、が一番困る。
    """
    found = decls(mod_dir, root)
    if not found:
        return {}
    try:
        config = config_module(root, mod_dir)
        store = config.load_store(os.path.join(root, "runtime"))
        return config.resolve(found, store.get(mod_name(mod_dir)))
    except Exception:
        return dict((name, decl["default"]) for name, decl in found.items())


def save_settings(root, mod_dir, values, strict=False):
    """既定と違う値だけ `mod_settings.json` に書く。他の MOD の項は触らない。

    `strict=True` のときは例外をそのまま通す。
    書けなかった理由（権限・ディスク）を画面に出す道具のため
    ― 「保存できませんでした」だけでは何を直せばよいか分からない。
    """
    try:
        config = config_module(root, mod_dir)
        runtime = os.path.join(root, "runtime")
        found = decls(mod_dir, root)
        name = mod_name(mod_dir)
        # 読んでから書く。他の MOD の項が同じファイルに同居しているので、
        # 丸ごと置き換えると隣を消す。
        # 同じ理由で、在るのに読めないファイルは書かずに断る（`load_store` だと `{}` になる）。
        store = config.load_store_for_write(runtime)
        # 既定と同じ値は書かない（§3.8）。
        # 書いてしまうと、後で本体の既定を変えたときに
        # 「触っていない項目が古い値に固定される」が起きる。
        # `key in found` を見るのは、宣言から消えた項目を拾わないため。
        changed = dict((key, value) for key, value in values.items()
                       if key in found and value != found[key]["default"])
        if changed:
            store[name] = changed
        else:
            # 全部既定なら項ごと消す。空の辞書を残すと
            # 「この MOD は設定を持っている」と読めてしまう。
            store.pop(name, None)
        config.save_store(runtime, store)
        return True
    except Exception:
        if strict:
            raise
        return False


def coerce_all(mod_dir, raw, root=""):
    """入力欄の値を宣言に照らして整える。`(値, 最初の不備)`。不備が無ければ第2要素は空。

    `load_settings` の `resolve` と違って、**駄目な値を既定へ倒さず不備として返す。**
    向きが逆なのは出所が違うため:

        ファイルから読む   壊れていても遊べたほうがよい → 既定へ倒す（`resolve`）
        画面に打たれた値   打ち直してもらう             → 断る（ここ）

    最初の不備で打ち切って、項目名を添えて返す。
    全部の不備を集めないのは、1つ直すと次が見えれば足りるため。
    """
    try:
        config = config_module(root, mod_dir)
    except Exception:
        return None, t("設定の読み方が引けません")
    values = {}
    for key, decl in decls(mod_dir, root).items():
        value = raw.get(key)
        if decl.get("allow_null") and decl["type"] != "str" \
                and isinstance(value, str) and not value.strip():
            # 空欄は未指定（`None`）。入力欄は未指定を空欄で表す（`Form.set`）。
            # str は空文字そのものが値なので除く（`gui.SettingsDialog._ok` と同じ分け方）。
            value = None
        # 理由の文は画面に出すので画面の言語で受ける（`shown=True`。ログに書く経路は原文のまま）
        ok, value, why = config.coerce(decl, value, shown=True)
        if not ok:
            return None, "{}: {}".format(config.full_label(decl, label_lang()), why)
        values[key] = value
    return values, ""


# ----------------------------------------------------------------- 書き込み
def read_json(path):
    """ファイル全体（辞書）。無い・読めない・辞書でないときは空の辞書。

    `write_json` の対。設定画面が控えや `gui.json` を読む形はどれもこれだった
    （`322_` の `load_playlist` と `324_` の `load_json` は同じ本体の写し）。
    壊れたファイルで道具が開かないより、空から始めるほうがよい。
    """
    try:
        with io.open(path, encoding="utf-8-sig") as fh:      # 手で直して BOM が付いても読む
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def json_unreadable(path):
    """そのファイルが在るのに辞書として読めないか（一時的なロック・破損）。無ければ False。

    `read_json` は読めないファイルを空の辞書として返す。開いて見せるにはそれでよいが、
    読んだ中身を土台にして書き戻すと、ファイルに在った分を空で上書きしてしまう。
    書く前にこれで確かめ、真なら書かない。
    """
    if not os.path.exists(path):
        return False
    try:
        with io.open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return True
    return not isinstance(data, dict)


def write_json(root, path, data, indent=1):
    """ローダの `write_json`（tmp → fsync → replace）で書く。

    引けなければ同じ手順を自前で踏む。
    道具はローダより古い配布物の上でも開くので、書けない理由を作らない。

    隣に書いてから差し替えるのは、途中で電源が落ちても
    **半分書けたファイルを残さない**ため（§3.11.1）。
    `playlist.json` や `gui.json` が半分になると、次の起動で設定ごと消える。
    """
    try:
        return bool(loader(root).write_json(path, data, indent=indent))
    except Exception:
        pass
    # ここから下はローダを引けなかったときの写しではなく、**同じ手順の再実装**。
    # 写しに見えるが、消すと「古いローダの上では道具が保存できない」になる。
    tmp = path + ".tmp"
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        # `newline="\n"` は Windows で CRLF に化けるのを止める（差分が全行になる）。
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=indent)
            fh.flush()
            os.fsync(fh.fileno())      # replace の前に本当にディスクへ落とす
        os.replace(tmp, path)          # 同一ボリューム内なら原子的に入れ替わる
        return True
    except OSError:
        return False


# ----------------------------------------------------------------- 窓の記憶
def virtual_screen():
    """仮想デスクトップ（モニタ全体）の `(x, y, 幅, 高さ)`。取れなければ None。左と上は負にもなる。"""
    try:
        import ctypes
        metric = ctypes.windll.user32.GetSystemMetrics
        x, y, w, h = metric(76), metric(77), metric(78), metric(79)    # SM_X/YVIRTUALSCREEN, SM_CX/CYVIRTUALSCREEN
    except Exception:
        return None
    return (x, y, w, h) if w > 0 and h > 0 else None


def visible_geometry(geom, screen=None):
    """`WxH+X+Y` が画面の外なら位置を捨てて `WxH` にする。画面が分からないとき・壊れた値はそのまま。

    モニタを外した後は、覚えた位置のままだと**画面の外へ出て見えない窓**になる
    （2枚目のモニタの負の座標が残っていた。実機）。GUI 本体の窓（`gui._on_screen`）と同じ判定で、
    タイトルバーを掴める程度に見えていれば良しとする。
    """
    screen = screen or virtual_screen()
    if not screen or not isinstance(geom, str):
        return geom
    try:
        size, x, y = geom.replace("+-", "+~").split("+")
        x, y = int(x.replace("~", "-")), int(y.replace("~", "-"))
        w = int(size.split("x")[0])
    except Exception:
        return geom
    vx, vy, vw, vh = screen
    if vx - w + 120 <= x <= vx + vw - 120 and vy <= y <= vy + vh - 60:
        return geom
    return size


def load_window(root, mod_dir):
    """前回の窓の大きさと位置。`{"geometry": "WxH+X+Y", "maximized": bool}`。無ければ空。

    位置が今の画面の外なら、位置を捨てて大きさだけ返す（`visible_geometry`）。
    """
    windows = read_json(gui_config_path(root)).get(WINDOW_KEY)
    entry = windows.get(mod_name(mod_dir)) if isinstance(windows, dict) else None
    if not isinstance(entry, dict):
        return {}
    if entry.get("geometry"):
        entry = dict(entry, geometry=visible_geometry(entry["geometry"]))
    return entry


def save_window(root, mod_dir, window):
    """窓の大きさと位置を `gui.json` の `tool_window[<MOD 名>]` に残す。

    **最大化されていたら先に `normal` へ戻してから `geometry()` を取る。**
    最大化中の `geometry()` は画面いっぱいの寸法なので、そのまま残すと
    次に開いて「元に戻す」を押したときの大きさが壊れる
    （写しの1本が実際にこうなっていた）。

    他の覚えごと（ゲームの場所・ローダの窓）を落とさないよう、読んでから書く。
    残せなくても止めない ― 窓が使えないことと設定が残らないことは別。

    実測（VERIFICATION.md §3.58）: 最大化中の `geometry()` は `2576x1426` を返し、
    `normal` に戻してから取ると `1180x760`。前者を残すと、次に開いて
    「元に戻す」を押した窓が画面いっぱいのまま動かなくなる。
    """
    try:
        maximized = window.state() == "zoomed"
        if maximized:
            # **これが要る。** 最大化中の `geometry()` は画面いっぱいの寸法で、
            # 「元に戻したときの大きさ」ではない。
            # 写しの1本がこの2行を持っていなくて、実際に寸法が壊れていた。
            # `update_idletasks` は、戻した結果が `geometry()` に反映されるまで待つため
            # （待たないと戻す前の値を読む）。
            window.state("normal")
            window.update_idletasks()
        geometry = window.geometry()
        if maximized:
            # 寸法を取ったら最大化へ戻す。
            # 呼ぶ側は閉じる前にここを通してから未保存の確認を出すので、
            # 確認で「キャンセル」を選ぶと、戻さない限り最大化の解けた窓が残る。
            window.state("zoomed")
        path = gui_config_path(root)
        # `gui.json` はローダの設定画面と共有している。
        # 丸ごと書くと `game_path` やローダ自身の窓の記憶を消すので、読んでから足す。
        # 辞書でなければ捨てて作り直す（`read_json` が空にする）。壊れた `gui.json` のせいで
        # 以降ずっと窓を覚えられないより、1回分の覚えを失うほうがよい。
        cfg = read_json(path)
        windows = cfg.get(WINDOW_KEY)
        if not isinstance(windows, dict):
            windows = {}
        windows[mod_name(mod_dir)] = {"geometry": geometry, "maximized": maximized}
        cfg[WINDOW_KEY] = windows
        write_json(root, path, cfg, indent=2)     # gui.json は設定画面と同じ体裁
    except Exception:
        # `window` が既に壊されている（閉じる順が違う）道もある。
        # 覚えられなかっただけなので、閉じる邪魔はしない。
        pass


def restore_window(root, mod_dir, window, fallback="900x640"):
    """`load_window` の内容を窓に当てる。覚えが無ければ `fallback`。

    `geometry` を当ててから `zoomed` にする順。逆にすると、
    最大化を解いたときの大きさが `fallback` のままになる。

    `zoomed` は Windows と一部の X11 でしか通らないので、
    通らない環境では大きさだけ当たって最大化されない（落とさない）。
    """
    remembered = load_window(root, mod_dir)
    window.geometry(remembered.get("geometry") or fallback)
    if remembered.get("maximized"):
        try:
            window.state("zoomed")
        except Exception:
            pass
    return remembered


# ----------------------------------------------------------------- 試聴
#: 試聴できない環境の一言（`Preview.play` の理由と、試聴の一行の案内に同じ文を出す）。
NO_PREVIEW = mark("この環境では試聴できません（Windows の MCI が無い）")


class Preview(object):
    r"""選曲画面の試聴。曲を1つだけ鳴らす。

    Windows の MCI（`winmm.mciSendStringW`）で鳴らす。
    道具は配布物に無い pip の部品を使えない（§3.12）ので、OS に在る口を使う。
    `winsound` は wav しか鳴らせず、ゲームの曲は mp3 が大半なので使わない。
    `type mpegvideo` は DirectShow を通るので mp3 と wav の両方が鳴る。
    ogg は Windows の素の構成では開けないことがあり、そのときは `play` が理由を返す。

    MCI は呼んだスレッドに紐づくので、tkinter の主スレッドからだけ呼ぶ。
    鳴っている曲は1つ。次の曲を鳴らすと前の曲は閉じる。
    """

    ALIAS = "iml_preview"

    def __init__(self):
        self.path = ""
        try:
            import ctypes
            self._winmm = ctypes.windll.winmm
            self._buffer = ctypes.create_unicode_buffer
        except Exception:
            self._winmm = None

    @property
    def available(self):
        return self._winmm is not None

    def _send(self, command):
        """(エラー番号, 返り文字列)。"""
        buf = self._buffer(256)
        code = self._winmm.mciSendStringW(command, buf, len(buf), 0)
        return code, buf.value

    def _error(self, code):
        buf = self._buffer(256)
        self._winmm.mciGetErrorStringW(code, buf, len(buf))
        return buf.value or t("MCI エラー {code}", code=code)

    def play(self, path):
        """鳴らす。鳴らせたら空文字、鳴らせなければ理由。"""
        self.stop()
        if not self.available:
            return t(NO_PREVIEW)
        if not path or not os.path.isfile(path):
            return t("曲のファイルがありません: {path}", path=path)
        code, _ = self._send('open "{}" type mpegvideo alias {}'.format(path, self.ALIAS))
        if code:
            return self._error(code)
        code, _ = self._send("play {}".format(self.ALIAS))
        if code:
            reason = self._error(code)
            self.stop()
            return reason
        self.path = path
        return ""

    def stop(self):
        if self.available and self.path:
            self._send("close {}".format(self.ALIAS))
        self.path = ""

    def playing(self):
        """鳴っている途中か。最後まで鳴り終えたら閉じて False。"""
        if not self.path:
            return False
        code, mode = self._send("status {} mode".format(self.ALIAS))
        if code or mode != "playing":
            self.stop()
            return False
        return True


def preview_bar(parent, pick):
    """試聴の一行（▶ 試聴 / ■ 停止 / 鳴っている曲名）。戻りは (枠, 鳴らす関数)。

    `pick()` は鳴らす曲の (絶対パス, 見せる名前) か None を返す。
    どの一覧で選んだ曲を鳴らすかは道具が決める（`322_` と `324_` で一覧の形が違う）。
    鳴らす関数は引数なしで呼ぶと `pick()` の曲を鳴らし、同じ曲が鳴っていれば止める
    （一覧の Space に結ぶ）。窓を閉じれば止まる。
    """
    from tkinter import ttk

    preview = Preview()
    bar = ttk.Frame(parent)
    play_button = ttk.Button(bar, text=t("▶ 試聴"), width=8)
    play_button.pack(side="left")
    stop_button = ttk.Button(bar, text=t("■ 停止"), width=8)
    stop_button.pack(side="left", padx=(6, 10))
    label = ttk.Label(bar, style="Faint.TLabel",
                      text=t("曲を選んで「▶ 試聴」か Space") if preview.available
                      else t(NO_PREVIEW))
    label.pack(side="left", fill="x", expand=True)
    poll = {"id": None, "name": ""}

    def watch():
        poll["id"] = None
        if preview.playing():
            poll["id"] = bar.after(500, watch)
        elif poll["name"]:
            label.configure(text=t("鳴り終えました: {name}", name=poll["name"]))
            poll["name"] = ""

    def stop():
        if poll["id"]:
            bar.after_cancel(poll["id"])
            poll["id"] = None
        if preview.path:
            label.configure(text=t("止めました: {name}", name=poll["name"]))
        preview.stop()
        poll["name"] = ""

    def play(toggle=False):
        chosen = pick()
        if not chosen:
            label.configure(text=t("一覧で曲を選んでください"))
            return
        path, name = chosen
        if toggle and preview.path and os.path.normcase(preview.path) == os.path.normcase(path):
            stop()
            return
        stop()
        reason = preview.play(path)
        if reason:
            label.configure(text=t("鳴らせません: {name}（{reason}）", name=name, reason=reason.strip()))
            return
        poll["name"] = name
        label.configure(text=t("試聴中: {name}", name=name))
        poll["id"] = bar.after(500, watch)

    play_button.configure(command=play, state="normal" if preview.available else "disabled")
    stop_button.configure(command=stop, state="normal" if preview.available else "disabled")
    def closed(_event=None):
        # 見張りを残すと、窓が消えた後に `after` が消えた関数を呼んで Tcl のエラーを出す。
        if poll["id"]:
            try:
                bar.after_cancel(poll["id"])
            except Exception:
                pass
            poll["id"] = None
        preview.stop()

    bar.bind("<Destroy>", closed, add="+")
    return bar, lambda: play(toggle=True)


# ----------------------------------------------------------------- 配色と書体
def setup_theme(window, root=""):
    r"""配色と書体は設定画面（`tools/gui.py`）のものを借りる。無ければ素の Tk。

    **戻り値は `gui` モジュールそのもの**（借り損なったときは `None`）。
    設定画面から借りたいものは配色だけではないので（`323_` は `check_images` も使う）、
    import に成功した口をそのまま渡す。

    **先にローダを import しておく。**
    `gui` は import しただけで自分の隣の `runtime\` を `sys.path` の先頭に入れるので、
    `IML_ROOT` が別の場所を指しているときに順序が逆だと違うローダを掴む。
    """
    try:
        if root:
            add_loader_path(root)
        import gui
        gui.setup_theme(window)
        return gui
    except Exception:
        return None


# ==========================================================================
#  宣言駆動のワールド別設定画面（TECH.md §3.12.1）
#
#  `mod.json` の "settings" を読んで2段の設定画面を組む。MOD 固有のコードは無い。
#
#      一括設定          全ワールド共通。`settings/mod_settings.json`
#      ワールド個別設定  `state/<MOD の控え>/<世界>.json`。
#                        一括設定と違う項目だけ書く。全部同じならファイルを消す
#
#  `130_currency_unit` と `314_area_move_custom` が同じ 501 行の写しを持っていた。
#  中身が完全に汎用（`mod.json` の name / description / settings しか読まない）
#  だったので、写しを増やす前にここへ移した（§3.12.1 が「3本目が要るときは
#  写しを増やさず、ローダの語彙へ移すこと」と書いていた宿題）。
#  道具側は `world_settings_main(MOD_DIR)` を呼ぶだけ。
# ==========================================================================

#: 句点の後ろで行を分ける場所。閉じ括弧の前（「…。」の中）と行末では分けない。
_SENTENCE_END = re.compile("。[ 　]*(?![」』）)\n]|$)")


def by_sentence(text):
    """説明の文を一文一行にする（句点の後ろで行を分ける）。

    `mod.json` の説明は1段落に続けて書いてある。そのまま折り返すと文の途中で行が変わり、
    Tk は行頭の句読点も避けないので「。」から始まる行が出る。
    文ごとに行を分けておくと、ほとんどの文が1行に収まる。
    """
    return _SENTENCE_END.sub("。\n", (text or "").strip())


def cost_line(decl, lang):
    """LLM の使用量が増える設定か MOD に添える警告の1行。宣言（`"cost"`）が無ければ空。

    `decl` は設定の宣言か、`mod.json` を均したもの（最上位の `"cost"` は MOD を有効にするだけで増える分）。
    頭の言葉はここで付け、宣言には回数とトークンの目安だけを書く（どの MOD でも同じ形で出す）。
    """
    cost = (decl.get("cost") or {}).get(lang, "")
    return t("⚠ LLM の使用量が増える: {cost}", cost=cost) if cost else ""


def shown(value, decl=None):
    """説明に添える値の見せ方。空は（空）、真偽は ON / OFF、表示名のある選択肢は表示名、他はそのまま。

    空文字をそのまま出すと説明が「既定: 」で終わって、
    値が無いのか説明が切れているのか分からない。
    未指定（`allow_null` の `None`）も同じく（空）。入力欄では空欄で表すため。
    """
    if isinstance(value, bool):
        return "ON" if value else "OFF"
    if value is None or value == "":
        return t("（空）")
    if decl is not None and decl["type"] == "choice":
        return choice_text(decl, value)
    return str(value)


def choice_text(decl, value):
    """choice の値 -> 画面の文字（`config.choice_text`）。表示名は画面の言語（`label_lang`）。

    宣言（`decls`）を読んだ時点でローダは `sys.path` に載っているので、ここでは引くだけ。
    """
    from instantale_modloader import config
    return config.choice_text(decl, value, label_lang())


def choice_value(decl, text):
    """画面の文字 -> choice の値の文字列（`config.choice_value`）。`choice_text` と同じ言語で戻す。"""
    from instantale_modloader import config
    return config.choice_value(decl, text, label_lang())


def world_store_path(root, state_dir, mod_dir, world):
    r"""その世界の控えの置き場。`state\<MOD の控え>\<世界名>.json`。

    ファイル名は `state.world_filename` が決める（§3.11）。
    使えない字を含む世界名を素で開くと、`open()` が失敗して広い `except` に吸われ、
    **控えが黙って空に倒れる**（遊びの続きが消えたことに気付けない）。
    ゲームの中の本体も同じ関数でファイル名を作るので、書いた先と読む先が一致する。
    """
    return os.path.join(state_dir, state_dirname(mod_dir),
                        world_filename(root, world, mod_dir))


def load_world_settings(found, path, base):
    """その世界の控えを一括設定に重ねた値。無ければ一括設定のまま。

    `base` は一括設定。控えは**差分だけ**入っているので、重ねて初めて全項目が揃う
    （§3.12.1 の「個別の控えには一括設定と違う項目だけ書く」の読み側）。
    """
    values = dict(base)
    try:
        with io.open(path, encoding="utf-8-sig") as fh:      # 手で直して BOM が付いても読む
            record = json.load(fh)
    except (OSError, ValueError):
        # 控えが無いのが普通の状態（その世界を一度も触っていない）。
        # 壊れている場合も同じく一括設定に倒す。
        return values
    if isinstance(record, dict):
        # 本体（`refresh_world`）と同じく型で見る。`coerce` は入力欄の文字列用で、
        # ここで使うと手で書いた `[1, 2]` が文字列として通ってしまう。
        for key, decl in found.items():
            value = record.get(key)
            # `is not None` を先に見るのは、`False` や `0` や `""` を
            # 「無い」と取り違えないため（真偽値や空文字も正しい設定値）。
            # `type(...) is type(...)` にしてあるのは `isinstance` だと
            # `bool` が `int` として通るため（`True` が 1 の項目に入る）。
            if value is not None and type(value) is type(decl["default"]):
                values[key] = value
            elif decl.get("allow_null") and _null_world_value(decl, record, key):
                values[key] = value
    return values


def _null_world_value(decl, record, key):
    """`allow_null` の項目で、型の一致だけでは拾えない控えの値を受けるか。

    既定が `None` だと上の型の比べ方では何も通らず、`0.5` を書いても捨てていた。
    そのときは宣言の型で見る（`bool` は `int` として通さない）。
    控えに明示した `null`（この世界だけ未指定）も受ける。
    """
    if key not in record:
        return False
    value = record[key]
    if value is None:
        return True
    if decl["default"] is not None:
        return False
    kind = decl["type"]
    if kind == "choice":
        return value in (decl.get("values") or ())
    want = {"int": int, "float": float, "str": str, "bool": bool}.get(kind)
    return want is not None and type(value) is want


def world_record(found, base, values):
    """その世界の控えに**実際に書かれる中身**（一括設定と違う項目だけ）。

    空なら控えは持たない（ファイルは消える）。
    保存の後に「何を書いたか」を出す側（`saved_paths`）も同じ式を見るので、
    ここ1か所に置いてある。
    """
    return dict((k, v) for k, v in values.items() if k in found and v != base.get(k))


def shown_values(values):
    """型のある値を、入力欄が返す形（`bool` 以外は文字列）に揃える。入力欄の値と比べる前に通す。

    未指定（`allow_null` の `None`）は空欄（`Form.set` と同じ）。
    """
    return dict((k, v if isinstance(v, bool) else _field_text(v)) for k, v in values.items())


def _field_text(value):
    """入力欄に入れる文字。`None` は空欄（`str(None)` の "None" を欄に出さない）。"""
    return "" if value is None else str(value)


def carry_shared(was, form_world, new_shared, new_world):
    """保存する個別設定の値。一括設定を継いでいた項目は、新しい一括設定の値を継ぐ。

        was         … {"shared": 一括設定, "world": その世界の値}（保存済み・押す前）
        form_world  … 個別設定の入力欄の値（入力欄が返す形）
        new_shared / new_world … 入力欄から型どおりに戻した値

    継いでいた項目は、保存済みの個別の値が保存済みの一括の値と同じで、個別の欄に触っていない項目。
    個別の欄は開いたときの一括設定の値を表示したまま残るので、そのまま差分を取ると、
    一括設定だけ変えた保存で古い値がその世界の上書きとして書かれる（§3.12.1）。
    """
    shown_world = shown_values(was["world"])
    out = dict(new_world)
    for k in out:
        if (k in new_shared and k in was["shared"] and k in was["world"]
                and was["world"][k] == was["shared"][k] and form_world.get(k) == shown_world[k]):
            out[k] = new_shared[k]
    return out


def saved_paths(found, was, now, shared_path, world_path):
    """保存で**実際に書いた先**の並び。何も動いていなければ空。

        was / now   … {"shared": 一括設定, "world": その世界の値}（押す前 / 押した後）
        world_path  … 空なら世界が無い（一括設定だけを見る）

    入力欄が同じままでも、**一括設定を動かすと個別の控えの中身は変わる**
    （控えは差分なので、消えることもある）。
    だから「入力欄が変わったか」ではなく、書かれる中身が変わったかで見る。
    """
    written = []
    if now["shared"] != was["shared"]:
        written.append(shared_path)
    if world_path:
        before = world_record(found, was["shared"], was["world"])
        after = world_record(found, now["shared"], now["world"])
        if before != after:
            # 全部一括設定と同じになった回は、控えを書くのではなく消している。
            written.append(world_path if after
                           else world_path + t("（一括設定と同じになったので削除）"))
    return written


def save_world_settings(root, path, found, base, values):
    """一括設定と違う項目だけを書く。全部同じならファイルを消す。書けなければ False。

    差分だけにする理由は §3.12.1 と同じ。
    全項目を書くと、後で一括設定を変えたときに
    **触っていない項目までその世界だけ古い値に固定される。**

    全部同じならファイルを消すのは、空の控えを残すと
    「この世界は個別設定を持っている」と読めてしまうため。
    """
    record = world_record(found, base, values)
    if not record:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass                       # 元から無い。消せた扱いでよい
        except OSError:
            return False               # 在るのに消せない（読み取り専用・掴まれている）
        return True
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return write_json(root, path, record, indent=2)


def scrollable(parent):
    """縦にスクロールする枠。項目が窓に収まらない MOD（`314_` は 16 項目）のため。

    Canvas の中に Frame を置き、幅は Canvas に合わせ、高さは中身に任せる。
    返すのは中身を置く Frame。

    **中身が収まっているときは動かさない。**
    scrollregion を中身の高さのまま渡すと、車輪で枠の外まで動いてしまい、
    上に空きが出たまま戻らない（`130_` は4項目しかないので必ずこうなる）。
    領域の下端を「中身と枠の高いほう」にすると、収まっている間は
    つまみが溝を埋めて動く先が無くなる。
    """
    import tkinter as tk
    from tkinter import ttk

    canvas = tk.Canvas(parent, highlightthickness=0, borderwidth=0,
                       background=ttk.Style().lookup("TFrame", "background") or None)
    bar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    window = canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=bar.set)

    def overflow():
        """はみ出している高さ（収まっていれば 0）。"""
        return max(0, inner.winfo_reqheight() - canvas.winfo_height())

    def fit(event=None):
        if event is not None and event.widget is canvas:
            canvas.itemconfigure(window, width=event.width)
        canvas.configure(scrollregion=(
            0, 0, canvas.winfo_width(),
            max(inner.winfo_reqheight(), canvas.winfo_height())))
        if not overflow():
            canvas.yview_moveto(0)      # 窓を広げて収まったときに空きを残さない

    inner.bind("<Configure>", fit)
    canvas.bind("<Configure>", fit)

    # 車輪は枠の上に居るときだけ受ける（タブが2つあるので、全体に束ねると裏の枠まで動く）。
    def wheel(event):
        if overflow():
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", wheel))
    canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))
    bar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    return inner


#: 例の画像の欄の一言。
IMAGES_NOTE = mark("画像を押すと、大きい画像が開きます")


class ChoiceImages(object):
    """選択式の設定の、選択肢ごとの例の画像の列（`mod.json` の `"value_images"`。TECH.md §3.8）。

        images = ChoiceImages(parent, decl, var, mod_dir)     # `var` は欄の StringVar（表示名）
        if images.box: images.box.grid(..., sticky="ew")

    選んでいる値の画像を色の枠で囲み、欄を選び直すと追う。画像を押すと大きい画像を別のウィンドウで開く。
    画像が1枚も読めなければ `box` は None。`fit=True` は、横に並べた幅を親に要求する（中身から幅を決めるウィンドウ用）。
    """

    GAP = 10

    def __init__(self, parent, decl, var, mod_dir, fit=False):
        import tkinter as tk
        from tkinter import ttk
        from instantale_modloader import config

        self.decl, self.var = decl, var
        self.box = None
        self.cells = []
        self.opened = {}
        self.columns = 0
        lang = label_lang()
        found = []
        for value in (decl["values"] or ()) if mod_dir else ():
            pair = config.choice_images(decl, value, lang)
            if pair is None:
                continue
            try:
                small = tk.PhotoImage(master=parent, file=os.path.join(mod_dir, *pair[0].split("/")))
            except tk.TclError:
                continue            # 無い・読めない画像は出さない（`tools/check_mods.py` が報告する）
            found.append((value, small, os.path.join(mod_dir, *pair[1].split("/"))))
        if not found:
            return
        look = ttk.Style(parent)
        self.colors = {True: look.lookup("Accent.TButton", "background") or "#2f6feb",
                       False: look.lookup("TEntry", "bordercolor") or "#b0b8c4"}
        ground = look.lookup("TFrame", "background") or None
        self.box = ttk.Frame(parent)
        # 中身の幅を親に伝えない。伝えると、狭めた親より広いままになり、縦に並べ直せない。
        self.box.grid_propagate(False)
        for value, small, path in found:
            cell = ttk.Frame(self.box)
            edge = tk.Frame(cell, borderwidth=0)
            edge.pack(anchor="w")
            picture = tk.Label(edge, image=small, borderwidth=0, cursor="hand2")
            picture.image = small           # 参照が切れると画像が消える
            picture.pack(padx=2, pady=2)
            picture.bind("<Button-1>", lambda _e, v=value, p=path: self.open(v, p))
            name = tk.Label(cell, text=choice_text(decl, value), background=ground)
            name.pack(anchor="w")
            self.cells.append((value, cell, edge, name))
        self.note = ttk.Label(self.box, text=t(IMAGES_NOTE), style="Faint.TLabel")
        self.plain = look.lookup("Sub.TLabel", "foreground") or "#57606a"
        self.box.update_idletasks()
        self.step = max(cell.winfo_reqwidth() for _v, cell, _e, _n in self.cells) + self.GAP
        self._arrange(len(self.cells))
        self.box.configure(width=self.step * len(self.cells) if fit else 1)
        self.box.bind("<Configure>", lambda e: self._arrange((e.width + self.GAP) // self.step))
        var.trace_add("write", self._mark)
        self._mark()

    def _arrange(self, columns):
        """`columns` 枚ずつ並べる。枠の高さは並べた段の数で決める。"""
        columns = max(1, min(len(self.cells), columns))
        if columns == self.columns:
            return
        self.columns = columns
        for index, (_value, cell, _edge, _name) in enumerate(self.cells):
            cell.grid(row=index // columns, column=index % columns, sticky="nw", padx=(0, self.GAP), pady=(0, 6))
        rows = -(-len(self.cells) // columns)
        self.note.grid(row=rows, column=0, columnspan=columns, sticky="w")
        tallest = max(cell.winfo_reqheight() for _v, cell, _e, _n in self.cells) + 6
        self.box.configure(height=rows * tallest + self.note.winfo_reqheight())

    def _mark(self, *_args):
        chosen = str(choice_value(self.decl, self.var.get()))
        for value, _cell, edge, name in self.cells:
            on = str(value) == chosen
            edge.configure(background=self.colors[on])
            name.configure(foreground=self.colors[True] if on else self.plain)

    def open(self, value, path):
        """大きい画像を別のウィンドウで開く。同じ画像が開いていれば手前に出す。画像を押すか Esc で閉じる。"""
        import tkinter as tk

        window = self.opened.get(value)
        if window is not None and window.winfo_exists():
            window.lift()
            window.focus_set()
            return window
        master = self.box.winfo_toplevel()
        try:
            image = tk.PhotoImage(master=master, file=path)
        except tk.TclError:
            return None
        window = self.opened[value] = tk.Toplevel(master)
        window.title("{}: {}".format(self.decl["label"][label_lang()], choice_text(self.decl, value)))
        window.transient(master)
        window.resizable(False, False)
        picture = tk.Label(window, image=image, borderwidth=0, cursor="hand2")
        picture.image = image
        picture.pack()
        # 親がほかのウィンドウの操作を止めている（`gui.SettingsDialog` の `grab_set`）と、この画像も押せない。
        # 開いている間だけ受け取り、閉じたら返す。
        holder = master.grab_current()

        def close(_event=None):
            window.destroy()
            if holder is not None and holder.winfo_exists():
                holder.grab_set()

        picture.bind("<Button-1>", close)
        window.bind("<Escape>", close)
        window.protocol("WM_DELETE_WINDOW", close)
        # 設定画面の中央に重ね、画面の外には出さない。
        width, height = image.width(), image.height()
        x = master.winfo_rootx() + (master.winfo_width() - width) // 2
        y = master.winfo_rooty() + (master.winfo_height() - height) // 2
        window.geometry("+{}+{}".format(max(0, min(x, master.winfo_screenwidth() - width)),
                                        max(0, min(y, master.winfo_screenheight() - height - 80))))
        if holder is not None:
            window.grab_set()
        window.focus_set()
        return window


class Form(object):
    """宣言から作る入力欄の一組。bool は Checkbutton、choice は Combobox、他は Entry。

    `note_of(key)` は項目の説明の後ろに足す一言（既定や一括設定の値）。
    同じ画面に2組（一括設定とワールド個別設定）出るので、
    どちらの組かはこの一言だけで見分ける形にしてある
    （「既定: ゴールド」と「一括設定: ゴールド」）。

    **値は全部文字列で持つ**（`bool` だけ `BooleanVar`）。
    型に戻すのは保存の直前に `coerce_all` が1箇所で行う。
    入力欄ごとに型を持たせると、打ちかけの「1」を数として読もうとして
    途中の状態を弾いてしまう。

    `editors` は `{設定名: 関数(親, StringVar) → 部品}`。1行の値を表で編集する項目に、
    Entry の代わりに置く（`345_` の暦）。値は `StringVar` の文字列のままなので、保存も比較も他の項目と同じ。

    `mod_dir` を渡すと、文字列の設定の既定値を MOD の表で画面の言語に引いて欄に出す（`shown_default`）。
    `get` は訳を原文に戻すので、保存と未保存の比較は原文のまま。
    """

    def __init__(self, parent, found, note_of, editors=None, mod_dir=None):
        import tkinter as tk
        from tkinter import ttk

        self.decls = found
        self.mod_dir = mod_dir
        self.vars = {}
        self.images = {}
        editors = editors or {}
        # 説明の折り返しは枠の幅に合わせる（入力欄の列の幅）。
        # 幅を決め打つと、ウィンドウを広げても細く折れ、狭い枠では右端で切れる。
        notes = []
        parent.bind("<Configure>", lambda e: [
            label.configure(wraplength=max(240, e.width - parent.grid_bbox(0, 0)[2] - 24))
            for label in notes], add="+")
        # 1列目（入力欄）だけ伸ばす。0列目のラベルは字の幅のまま。
        parent.columnconfigure(1, weight=1)
        # 1項目で2行使う（入力欄の行と、その下の説明の行）。
        # LLM の使用量の警告（`"cost"`）のある項目は、説明を色ごとに分けるので最大4行。
        # 例の画像のある選択肢（`"value_images"`）は、その下にもう1行。
        # 見出し（`"group"`）が変わる所では、その前に見出しの1行を挟む。
        row = 0
        group = ""
        lang = label_lang()
        for key, decl in found.items():
            heading = decl.get("group", {}).get(lang, "")
            if heading and heading != group:
                # 2つ目からは線も引く（`gui.SettingsDialog` と同じ見え方）。
                if row:
                    ttk.Separator(parent).grid(row=row, column=0, columnspan=2,
                                               sticky="ew", pady=(14, 6))
                    row += 1
                ttk.Label(parent, text=heading, style="Group.TLabel").grid(
                    row=row, column=0, columnspan=2, sticky="w")
                row += 1
            group = heading
            ttk.Label(parent, text=decl["label"][lang]).grid(
                row=row, column=0, sticky="nw", padx=(0, 12), pady=(6, 0))
            if decl["type"] == "bool":
                var = tk.BooleanVar()
                ttk.Checkbutton(parent, variable=var).grid(row=row, column=1, sticky="w", pady=(6, 0))
            elif decl["type"] == "choice":
                # 欄には表示名（`value_labels`）を出す。値との行き来は `get` / `set`。
                var = tk.StringVar()
                ttk.Combobox(parent, textvariable=var,
                             values=[choice_text(decl, v) for v in decl["values"]],
                             state="readonly").grid(row=row, column=1, sticky="ew", pady=(6, 0))
            elif key in editors:
                var = tk.StringVar()
                editors[key](parent, var).grid(row=row, column=1, sticky="ew", pady=(6, 0))
            elif decl["type"] in ("int", "float"):
                # 数の欄は伸ばさない（数桁の値に横幅いっぱいの欄は、文字列の欄と見分けがつかない）。
                var = tk.StringVar()
                ttk.Entry(parent, textvariable=var, width=14).grid(row=row, column=1, sticky="w", pady=(6, 0))
            else:
                var = tk.StringVar()
                ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", pady=(6, 0))
            self.vars[key] = var
            # 宣言の説明は一文一行にし、呼び側が足す一言（既定や一括設定の値）はその下の行に置く。
            # 説明の末尾に続けると、値を探して文を読むことになる。
            # LLM の使用量の警告は色を変えるので、説明との間に別の行で置く。
            cost = cost_line(decl, lang)
            parts = [(by_sentence(decl["note"][lang]), "Faint.TLabel"), (cost, "Warn.TLabel"),
                     (note_of(key), "Faint.TLabel")] if cost else [
                ("\n".join(part for part in (by_sentence(decl["note"][lang]), note_of(key)) if part), "Faint.TLabel")]
            parts = [(text, style) for text, style in parts if text]
            row += 1
            for index, (text, style) in enumerate(parts):
                # `wraplength` は px（初めの値。枠の幅が決まれば上の `<Configure>` が合わせ直す）。
                label = ttk.Label(parent, text=text, style=style, wraplength=640, justify="left")
                label.grid(row=row, column=1, sticky="w", padx=(0, 8), pady=(0, 6 if index == len(parts) - 1 else 0))
                notes.append(label)
                row += 1
            if decl.get("value_images"):
                images = self.images[key] = ChoiceImages(parent, decl, var, mod_dir)
                if images.box is not None:
                    images.box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(2, 8))
                    row += 1
        # 使った行の数。同じ格子の続きに部品を置く画面（`354_`）は、ここから先を使う。
        self.rows = row

    def get(self):
        """入力欄のいまの値。`bool` 以外は文字列（`coerce_all` に渡す形）。choice は表示名を値に戻す。

        文字列の欄に出した既定値の訳は既定値（原文）に戻す（`stored_default`）。
        """
        return dict((key, choice_value(self.decls[key], var.get())
                     if self.decls[key]["type"] == "choice"
                     else stored_default(self.decls[key], var.get(), self.mod_dir))
                    for key, var in self.vars.items())

    def set(self, values):
        """値を入力欄に流し込む。`bool` はそのまま、他は文字列にして入れる。

        `str()` を通すのは、`int` を `StringVar` に入れると
        Tk 側で文字列化されて `get()` の戻りと食い違うため。
        未指定（`allow_null` の `None`）は空欄にする（`coerce_all` が空欄を `None` に戻す）。
        """
        import tkinter as tk
        for key, var in self.vars.items():
            if isinstance(var, tk.BooleanVar):
                var.set(values[key])
            elif values[key] is None:
                var.set("")
            elif self.decls[key]["type"] == "choice":
                var.set(choice_text(self.decls[key], values[key]))
            else:
                var.set(_field_text(shown_default(self.decls[key], values[key], self.mod_dir)))


# ----------------------------------------------------------------- 設定画面の土台
#: 下の欄に最初に出す一言。
RESTART_NOTE = mark("ゲームを起動し直すと効きます")

#: 下の欄の「既定に戻す」の字（`SettingsFooter` の `reset_label` の既定）。
RESET_LABEL = mark("既定に戻す")

#: 閉じる前に聞く文（`confirm_unsaved` の `question` の既定）。
UNSAVED_QUESTION = mark("変更を保存してから閉じますか？")


def default_text(text, default):
    """引数の文が既定の原文と同じときだけ画面の言語で引く。道具が渡した文は渡したまま出す。

    `RESTART_NOTE` などの既定を引数に持つ口で使う（道具が自分で訳した文を、土台の表で引き直さない）。
    """
    return t(default) if text == default else text


def as_shown(values):
    """比べるための形。`bool` 以外は文字列にする（入力欄は文字列を返すので、読んだ値と揃える）。

    未指定（`None`）は空欄の "" に揃える（`Form.set` が空欄で出すので、"None" と比べると開いただけで未保存になる）。
    """
    return dict((key, value if isinstance(value, bool) else _field_text(value))
                for key, value in values.items())


def text_style(theme, padx=8, pady=6):
    """`tk.Text` に渡す色と枠。`setup_theme` の戻り（`gui`）の配色を借りる。借りられなければ空。

    文の欄は ttk ではないので、設定画面の配色が自動では乗らない。
    """
    palette = getattr(theme, "PALETTE", None) if theme is not None else None
    if not isinstance(palette, dict):
        return {}
    style = {"background": palette.get("surface"), "foreground": palette.get("text"),
             "insertbackground": palette.get("text"), "relief": "flat", "bd": 0,
             "highlightthickness": 1, "highlightbackground": palette.get("control_edge"),
             "highlightcolor": palette.get("control_edge"), "padx": padx, "pady": pady}
    return dict((key, value) for key, value in style.items() if value is not None)


class SettingsFooter(object):
    """宣言の設定の出し入れと、下の欄（一言・既定に戻す・保存・閉じる）。

    画面に置く欄は道具ごとに違うので、値の出し入れは2つの関数で受ける:

        get_values()        画面のいまの値 `{設定名: 値}`（文字列のままでよい）
        set_values(values)  宣言の全項目を持つ `values` を画面に入れる

    宣言はあるのに画面に置いていない項目は、ファイルに在る値のまま保存する
    （置いていない項目を `None` にすると `coerce_all` が保存を断る）。
    比べるのは宣言の在る項目だけ。

    `saved_values` は**ファイルに在る値**（`load_settings`）。これを画面に入れた直後の画面の値を
    「未保存の変更が無い」状態として覚える（読んだ値と画面の文字の見せ方が違っても、開いた途端に未保存にならない）。
    保存した後は、その時点の画面の値を覚え直す。
    画面に最初に出す値が違うとき（取り込んだ直後など）は `shown_values` に渡す。そのときは開いた時点で未保存の変更になる。
    画面を道具の側で組み終えていて値を入れ直したくないときは `fill=False`（そのときの画面の値を覚える）。

    道具に独自の保存物があるときは `before_save(values)`（False を返すと保存をやめる）と
    `extra_dirty()`（独自の保存物に未保存の変更があれば True）で足す。
    `after_save(values)` は保存が済んだ後に呼ぶ。
    """

    def __init__(self, window, frame, mod_dir, root_dir, found, saved_values, get_values, set_values, *,
                 shown_values=None, fill=True, note=RESTART_NOTE, missing=(), reset_label=RESET_LABEL,
                 before_save=None, after_save=None, extra_dirty=None):
        from tkinter import ttk

        self.window = window
        self.mod_dir = mod_dir
        self.root_dir = root_dir
        self.found = found
        self.get_values = get_values
        self.set_values = set_values
        self.before_save = before_save
        self.after_save = after_save
        self.extra_dirty = extra_dirty
        self.last = self._complete(saved_values)    # ファイルに在る値。保存のたびに差し替える
        if fill:
            self.set_values(self.last)
        self.saved = as_shown(self.everything())    # 未保存の変更が無いときの画面の値
        if fill and shown_values is not None:
            self.set_values(self._complete(shown_values))
        note = default_text(note, RESTART_NOTE)
        if missing:
            note = t("{note}  ※ 宣言が無い項目: {names}", note=note, names=", ".join(missing))
        self.status = ttk.Label(frame, style="Faint.TLabel", text=note)
        self.status.pack(side="left")
        ttk.Button(frame, text=t("閉じる"), command=self.close).pack(side="right")
        ttk.Button(frame, text=t("保存"), style="Accent.TButton", command=self.save).pack(side="right", padx=(0, 6))
        ttk.Button(frame, text=default_text(reset_label, RESET_LABEL), command=self.reset).pack(
            side="right", padx=(0, 12))
        window.protocol("WM_DELETE_WINDOW", self.close)
        window._iml_settings_footer = self      # 検査が保存・既定に戻す・閉じるを押す

    def _complete(self, values):
        """宣言の全項目を持つ形にする。無い項目は宣言の既定。"""
        values = values or {}
        return dict((key, values.get(key, decl["default"])) for key, decl in self.found.items())

    def store_path(self):
        return config_module(self.root_dir, self.mod_dir).store_path(os.path.join(self.root_dir, "runtime"))

    def everything(self):
        """保存する値。画面の値に、画面に置いていない項目のファイルの値を足す。宣言の在る項目だけ。"""
        values = dict(self.last)
        values.update((key, value) for key, value in self.get_values().items() if key in self.found)
        return values

    def dirty(self):
        if as_shown(self.everything()) != self.saved:
            return True
        return bool(self.extra_dirty and self.extra_dirty())

    def save(self):
        from tkinter import messagebox
        import time

        values, bad = coerce_all(self.mod_dir, self.everything(), self.root_dir)
        if bad:
            messagebox.showerror(t("設定を確かめてください"), bad, parent=self.window)
            return False
        if self.before_save is not None and self.before_save(values) is False:
            return False
        try:
            save_settings(self.root_dir, self.mod_dir, values, strict=True)
        except Exception as exc:
            messagebox.showerror(t("保存に失敗しました"), "{}\n{}: {}".format(
                self.store_path(), type(exc).__name__, exc), parent=self.window)
            return False
        self.last = self._complete(values)
        self.saved = as_shown(self.everything())
        self.status.configure(text=t("保存しました {time}  {path}", time=time.strftime("%H:%M:%S"),
                                     path=self.store_path()))
        if self.after_save is not None:
            self.after_save(values)
        return True

    def reset(self):
        """画面を宣言の既定に戻す。ファイルの値と違えば、保存するまでは未保存の変更のまま。"""
        self.set_values(self._complete({}))

    def close(self):
        close_window(self.window, self.root_dir, self.mod_dir, self.dirty, self.save)


def confirm_unsaved(window, dirty, save, question=UNSAVED_QUESTION):
    """未保存の変更があれば、保存するかを聞く。続けてよければ True。

    変更が無い・「いいえ」（保存せずに続ける）・「はい」で保存できた、のときに True。
    「キャンセル」と、保存できなかったときは False。`save()` は保存できたら真を返すこと。
    `question` は既定の文のときだけ画面の言語で引く（道具が渡した文は渡したまま）。
    """
    from tkinter import messagebox

    if not dirty():
        return True
    answer = messagebox.askyesnocancel(t("未保存の変更"), default_text(question, UNSAVED_QUESTION),
                                       parent=window)
    if answer is None:
        return False
    return bool(save()) if answer else True


def close_window(window, root_dir, mod_dir, dirty, save):
    """道具の窓を閉じる。窓の大きさを覚え、未保存の変更があれば保存するかを聞いてから。"""
    save_window(root_dir, mod_dir, window)
    if confirm_unsaved(window, dirty, save):
        window.destroy()


class SettingsWindow(object):
    """宣言から組む設定画面の窓。場所・設定・窓の記憶・配色・題・下の欄の枠まで。

        win = modtool.SettingsWindow(MOD_DIR, geometry="980x680", minsize=(820, 560), subtitle="…")
        … win.outer に画面の中身を置く …
        win.finish(get_values, set_values)     # 下の欄を付けて、ファイルの値を画面に入れる
        return win.root

    `finish` は中身を置いた後に呼ぶ（下の欄は `set_values` で画面に値を入れるため）。
    """

    def __init__(self, mod_dir, geometry="900x640", minsize=(820, 560), subtitle="", subtitle_wrap=920):
        import tkinter as tk
        from tkinter import ttk

        self.mod_dir = mod_dir
        info = manifest(mod_dir)
        self.title = text_of(info.get("name")) or mod_name(mod_dir)
        self.root_dir, self.state_dir, self.game_dir = locate(mod_dir)
        self.found = decls(mod_dir, self.root_dir)
        self.current = load_settings(self.root_dir, mod_dir)
        self.root = tk.Tk()
        self.root.title(self.title)
        self.root.minsize(*minsize)
        restore_window(self.root_dir, mod_dir, self.root, geometry)
        self.theme = setup_theme(self.root, self.root_dir)
        self.outer = ttk.Frame(self.root, padding=12)
        self.outer.pack(fill="both", expand=True)
        ttk.Label(self.outer, text=self.title, style="Title.TLabel").pack(anchor="w")
        if subtitle:
            ttk.Label(self.outer, style="Sub.TLabel", wraplength=subtitle_wrap, justify="left",
                      text=subtitle).pack(anchor="w", pady=(0, 8))
        else:
            ttk.Frame(self.outer, height=8).pack()
        self.footer_frame = ttk.Frame(self.outer)
        self.footer_frame.pack(side="bottom", fill="x")
        ttk.Separator(self.outer).pack(side="bottom", fill="x", pady=8)
        self.footer = None

    def note_of(self, key):
        """`Form` に渡す一言（宣言の既定）。"""
        decl = self.found[key]
        return t("既定: {value}", value=shown(shown_default(decl, decl["default"], self.mod_dir), decl))

    def form(self, parent, keys):
        """宣言の在る `keys` だけで `Form` を組む。"""
        return Form(parent, dict((key, self.found[key]) for key in keys if key in self.found), self.note_of,
                    mod_dir=self.mod_dir)

    def text_style(self, padx=8, pady=6):
        return text_style(self.theme, padx, pady)

    def finish(self, get_values, set_values, **options):
        """下の欄を付けて、ファイルの値を画面に入れる。`options` は `SettingsFooter` へ。"""
        self.footer = SettingsFooter(self.root, self.footer_frame, self.mod_dir, self.root_dir, self.found,
                                     self.current, get_values, set_values, **options)
        return self.footer


def state_files(state_dir, dirname):
    """`state\\<dirname>\\` の控え `[(表示名, パス)]`。新しく書かれた順。表示名は拡張子を除いたファイル名。"""
    folder = os.path.join(state_dir, dirname)
    try:
        names = [name for name in os.listdir(folder) if name.endswith(".json")]
    except OSError:
        return []
    stamped = []
    for name in names:
        path = os.path.join(folder, name)
        try:
            stamped.append((os.path.getmtime(path), path))
        except OSError:
            continue                    # 一覧を取った後に消えた（ゲームや別の窓が消した）
    stamped.sort(reverse=True)
    return [(os.path.basename(path)[:-5], path) for _mtime, path in stamped]


class RecordsPage(object):
    """`state\\<dirname>\\` の控えを1つずつ読む頁。選ぶ欄・中身の欄・読み直す・記録を消す。

    `describe(path)` は控え1つを読む用の文にする。`erase_question` は消す前の確認の文（`{name}` が表示名）。
    `extra_buttons` は `[(文字, 関数(page))]`。「記録を消す」の左に並ぶ。
    `title` / `empty` / `erase_question` は既定の文のときだけ画面の言語で引く（道具が渡した文は渡したまま）。
    """

    TITLE = mark("記録")
    EMPTY = mark("記録はまだありません。")
    ERASE_QUESTION = mark("「{name}」の記録を消しますか？")

    def __init__(self, notebook, window, state_dir, dirname, describe, *, title=TITLE, note="",
                 empty=EMPTY, erase_question=ERASE_QUESTION,
                 extra_buttons=(), style=None):
        import tkinter as tk
        from tkinter import ttk

        self.window = window
        self.state_dir = state_dir
        self.dirname = dirname
        self.describe = describe
        self.empty = default_text(empty, self.EMPTY)
        self.erase_question = default_text(erase_question, self.ERASE_QUESTION)
        self.rows = []
        page = ttk.Frame(notebook, padding=(4, 8, 4, 4))
        notebook.add(page, text=default_text(title, self.TITLE))
        if note:
            ttk.Label(page, style="Sub.TLabel", wraplength=920, justify="left", text=note).pack(
                anchor="w", pady=(0, 6))
        picker_row = ttk.Frame(page)
        picker_row.pack(fill="x")
        ttk.Label(picker_row, text=t("記録")).pack(side="left", padx=(0, 8))
        self.picked = tk.StringVar()
        self.picker = ttk.Combobox(picker_row, textvariable=self.picked, state="readonly", width=60)
        self.picker.pack(side="left", fill="x", expand=True)
        self.view = tk.Text(page, wrap="char", height=20, **(style or {}))
        self.view.pack(fill="both", expand=True, pady=(8, 0))
        self.picker.bind("<<ComboboxSelected>>", self.show)
        buttons = ttk.Frame(page)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text=t("読み直す"), command=self.reload).pack(side="left")
        ttk.Button(buttons, text=t("記録を消す"), command=self.erase).pack(side="right")
        for text, command in extra_buttons:
            ttk.Button(buttons, text=text, command=lambda fn=command: fn(self)).pack(side="right", padx=(0, 8))

    def selected(self):
        """選んでいる控え `(表示名, パス)`。無ければ `(表示名, None)`。"""
        name = self.picked.get()
        return name, dict(self.rows).get(name)

    def show(self, *_args):
        _name, path = self.selected()
        self.view.configure(state="normal")
        self.view.delete("1.0", "end")
        self.view.insert("1.0", self.empty if path is None else self.describe(path) + "\n\n" + path)
        self.view.configure(state="disabled")

    def reload(self):
        self.rows = state_files(self.state_dir, self.dirname)
        names = [name for name, _path in self.rows]
        self.picker.configure(values=names)
        if self.picked.get() not in names:
            self.picked.set(names[0] if names else "")
        self.show()

    def erase(self):
        from tkinter import messagebox

        name, path = self.selected()
        if path is None:
            return
        if not messagebox.askyesno(t("記録を消す"), self.erase_question.format(name=name), parent=self.window):
            return
        try:
            os.remove(path)
        except OSError as exc:
            messagebox.showerror(t("消せませんでした"), "{}\n{}".format(path, exc), parent=self.window)
        self.reload()


def build_world_settings_window(mod_dir, title="", blurb="", extra_tabs=None, editors=None):
    """ワールド別設定の窓を組んで返す（`mainloop()` は呼ばない）。

    `title` と `blurb` を省くと `mod.json` の `name` / `description` から取る
    ― **MOD ごとに違うのはこの2つだけ**なので、道具側に書くことは何も残らない。

    `extra_tabs(tabs, root_dir)` を渡すと、2つのタブの後ろに MOD が自分のタブを足せる
    （`128_` の画像一覧。設定の保存とは関わらない見るだけのタブに使う）。

    `editors` は項目ごとの入力部品（`Form`）。2段のどちらの組にも同じものを置く。
    """
    # tkinter は関数の中で import する。
    # `modtool` を import しただけで tkinter を要求しないため（`--dump` の道など）。
    import time
    import tkinter as tk
    from tkinter import messagebox, ttk

    info = manifest(mod_dir)
    # 題も一言も `mod.json` から（画面の言語の文）。読めなければフォルダ名まで落として、それでもウィンドウは開く。
    title = title or text_of(info.get("name")) or mod_name(mod_dir)
    blurb = blurb or text_of(info.get("description"))

    root_dir, state_dir, _game_dir = locate(mod_dir)
    runtime = os.path.join(root_dir, "runtime")
    config = config_module(root_dir, mod_dir)
    saves = saves_module(root_dir, mod_dir)
    found = decls(mod_dir, root_dir)
    shared = load_settings(root_dir, mod_dir)
    # 世界の一覧はセーブを復号して `world_data` の名前を取る（フォルダ名ではない）。
    # ゲームの中で控えの鍵になるのがこの名前なので、ここで別のものを見せると
    # 「画面で選んだ世界」と「効く世界」がずれる。
    worlds = saves.world_names()
    store = saves.saves_dir()          # 画面の下に出す「どこを見たか」

    root = tk.Tk()
    root.title(title)
    # 下限を決めておく。これより狭いと入力欄と説明が重なる。
    root.minsize(760, 520)
    restore_window(root_dir, mod_dir, root, "900x640")
    # 配色はローダの設定画面から借りる。`Title.TLabel` などの style 名も向こうの定義。
    # **`restore_window` の後**に呼ぶ（先に呼ぶと `zoomed` が効かない環境がある）。
    setup_theme(root, root_dir)

    outer = ttk.Frame(root, padding=12)
    outer.pack(fill="both", expand=True)

    # --- 見出し
    ttk.Label(outer, text=title, style="Title.TLabel").pack(anchor="w")
    head = ttk.Label(outer, style="Sub.TLabel", wraplength=860, justify="left",
                     text=by_sentence(blurb))
    head.pack(anchor="w", pady=(0, 6))
    outer.bind("<Configure>", lambda e: head.configure(wraplength=max(300, e.width - 28))
               if e.widget is outer else None, add="+")

    # --- 下段のボタン。一覧より先に詰める（窓が低いときに押し出されないように）。
    footer = ttk.Frame(outer)
    footer.pack(side="bottom", fill="x")
    ttk.Separator(outer).pack(side="bottom", fill="x", pady=8)

    # タブは最後に詰める。`expand=True` なので、上の見出しと下のボタンを
    # 差し引いた残り全部を取る。
    tabs = ttk.Notebook(outer)
    tabs.pack(fill="both", expand=True)

    # ---- 一括設定
    # 見出しの前後に空白を入れているのはタブの幅を稼ぐため（ttk はタブに padding を持てない）。
    bulk = ttk.Frame(tabs, padding=(6, 8, 6, 6))
    tabs.add(bulk, text="  " + t("一括設定") + "  ")
    bulk_bottom = ttk.Frame(bulk)
    bulk_bottom.pack(side="bottom", fill="x", pady=(6, 0))
    body = ttk.Frame(bulk, padding=(0, 0, 6, 0))    # 入力欄は grid、外は pack。混ぜないための子枠
    body.pack(fill="both", expand=True)
    shared_form = Form(scrollable(body), found,
                       lambda k: t("既定: {value}",
                                   value=shown(shown_default(found[k], found[k]["default"], mod_dir), found[k])),
                       editors=editors, mod_dir=mod_dir)
    shared_form.set(shared)
    ttk.Button(bulk_bottom, text=t("既定に戻す"), command=lambda: shared_form.set(
        dict((k, d["default"]) for k, d in found.items()))).pack(side="right")

    # ---- ワールド個別設定
    per_world = ttk.Frame(tabs, padding=(6, 8, 6, 6))
    tabs.add(per_world, text="  " + t("ワールド個別設定") + "  ")
    # 書き先のファイル名は保存の後に下の行へ出る（`saved_paths`）ので、ここには書かない。
    ttk.Label(per_world, text=t("選んだ世界でだけ、一括設定より優先される"),
              style="Sub.TLabel").pack(anchor="w", pady=(0, 4))
    picker = ttk.Frame(per_world)
    picker.pack(fill="x", pady=(0, 4))
    ttk.Label(picker, text=t("世界"), style="Group.TLabel").pack(side="left", padx=(0, 8))
    names = [name for name, _folder in worlds]
    world_var = tk.StringVar(value=names[0] if names else "")
    world_box = ttk.Combobox(picker, textvariable=world_var, values=names, state="readonly")
    world_box.pack(side="left", fill="x", expand=True)
    world_bottom = ttk.Frame(per_world)
    world_bottom.pack(side="bottom", fill="x", pady=(6, 0))
    world_status = ttk.Label(world_bottom, style="Faint.TLabel")
    world_status.pack(side="left", fill="x", expand=True)
    world_status.configure(text=t("{count} 世界（{store}）", count=len(worlds), store=store)
                           if worlds else t("世界が見つかりません: {store}", store=store))
    body = ttk.Frame(per_world, padding=(0, 0, 6, 0))
    body.pack(fill="both", expand=True)
    world_form = Form(scrollable(body), found,
                      lambda k: t("一括設定: {value}", value=shown(shown_default(found[k], shared[k], mod_dir), found[k])),
                      editors=editors, mod_dir=mod_dir)
    ttk.Button(world_bottom, text=t("一括設定に戻す"),
               command=lambda: world_form.set(shared)).pack(side="right")

    #: いま「保存済み」として画面が信じている値。未保存の変更の有無をこれと比べて出す。
    #: 辞書1つに束ねているのは、入れ子の関数から `nonlocal` を並べずに書き換えるため。
    #: `name` も入れているのは、世界を切り替えたときに「どの世界の控えを持っているか」
    #: が分からないと、切替の確認を出す相手を間違えるため。
    saved = {"shared": dict(shared), "world": dict(shared), "name": world_var.get()}

    def path_of(name):
        """選んでいる世界の控えのパス。世界が無い（セーブが1つも無い）ときは空。"""
        return world_store_path(root_dir, state_dir, mod_dir, name) if name else ""

    def load_into_form(name):
        """その世界の控えを入力欄に入れ、`saved` も揃える。

        世界が無いときは一括設定をそのまま見せる（空欄より分かる）。
        """
        values = load_world_settings(found, path_of(name), shared) if name else dict(shared)
        world_form.set(values)
        saved["world"] = dict(values)
        saved["name"] = name

    def as_shown(values):
        """型のある値を、入力欄が返す形（`bool` 以外は文字列）に揃える。

        比較の前に必ず通す。`Form.get()` は `"7"` を返すのに `saved` は `7` を
        持っているので、素で比べると**開いた直後から「未保存の変更あり」になる。**
        """
        return shown_values(values)

    def dirty():
        """未保存の変更があるか。2段のどちらかが動いていれば真。"""
        return (shared_form.get() != as_shown(saved["shared"])
                or world_form.get() != as_shown(saved["world"]))

    def on_world(_event=None):
        """世界を切り替えた。未保存の変更があれば捨てるか聞く。

        聞くのは**個別設定の側だけ**。一括設定はどの世界でも同じものなので、
        世界を切り替えても打ちかけの値が失われない。
        """
        name = world_var.get()
        if name == saved["name"]:
            return                     # 同じ世界を選び直した（何もしない）
        if world_form.get() != as_shown(saved["world"]) \
                and not messagebox.askyesno(t("世界の切替"), t("この世界の未保存の変更を破棄しますか？"),
                                            parent=root):
            # 断られたので選択を戻す。`set` は `<<ComboboxSelected>>` を呼ばないので、
            # ここで再入にはならない。
            world_var.set(saved["name"])
            return
        load_into_form(name)

    world_box.bind("<<ComboboxSelected>>", on_world)
    load_into_form(world_var.get())

    if extra_tabs is not None:
        extra_tabs(tabs, root_dir)

    status = ttk.Label(footer, style="Faint.TLabel",
                       text=t("一括設定は次にゲームを起動したときから、"
                              "ワールド個別設定は次にその世界を開いたときから効く"))
    status.pack(side="left")

    def save():
        """一括設定と、選んでいる世界の個別設定を両方書く。どちらかが不備なら何も書かない。

        **検査を両方先に通してから書き始める。**
        片方書いてから2つ目で断ると、画面と保存済みの中身が食い違った状態で残る
        （個別設定は一括設定との差分なので、一括だけ書き換わると差分の意味が変わる）。

        順は一括設定 → 個別設定。個別は一括との差分なので、
        新しい一括設定を `shared` に入れてから差分を取る必要がある。
        """
        nonlocal shared
        # **押す前の保存済み**を控えてから書く。何が動いたかは後で出す。
        was = {"shared": dict(saved["shared"]), "world": dict(saved["world"])}
        new_shared, bad = coerce_all(mod_dir, shared_form.get(), root_dir)
        if bad:
            messagebox.showerror(t("一括設定を確かめてください"), bad, parent=root)
            return False
        form_world = world_form.get()
        new_world, bad = coerce_all(mod_dir, form_world, root_dir)
        if bad:
            messagebox.showerror(t("ワールド個別設定を確かめてください"), bad, parent=root)
            return False
        if world_var.get():
            # 一括設定を継いでいた項目は新しい一括設定を継ぐ（継がないと古い値がその世界に固定される。§3.12.1）
            new_world = carry_shared(was, form_world, new_shared, new_world)
        try:
            # `strict=True` で例外を通してもらう。書けなかった理由（権限・掴まれている）
            # を出さないと、どこを直せばよいか分からない。
            save_settings(root_dir, mod_dir, new_shared, strict=True)
        except Exception as exc:
            messagebox.showerror(t("保存に失敗しました"), "{}\n{}: {}".format(
                config.store_path(runtime), type(exc).__name__, exc), parent=root)
            return False
        shared = new_shared                # 差分の基準を更新（この後の `path_of` より前）
        saved["shared"] = dict(new_shared)
        name = world_var.get()
        if name and not save_world_settings(root_dir, path_of(name), found, shared, new_world):
            messagebox.showerror(t("保存に失敗しました"), path_of(name), parent=root)
            return False
        # 世界が無いときは個別設定を持たないので、基準を一括設定に揃える。
        saved["world"] = dict(new_world) if name else dict(shared)
        # 継いだ値を個別の欄にも出す（出さないと欄は古い値のままで、次の保存の比べ先と食い違う）
        world_form.set(saved["world"])
        # 書いた先を出す。**実際に動いたものだけ**を並べる。
        # 一括設定だけ直したのに世界の控えのパスが出ると、
        # その世界を保存したように読める（実機で踏んだ）。判断は `saved_paths`。
        written = saved_paths(found, was,
                              {"shared": new_shared, "world": new_world},
                              config.store_path(runtime), path_of(name))
        status.configure(text=t("保存しました {time}  {path}", time=time.strftime("%H:%M:%S"),
                                path=" / ".join(written) if written else t("（変更はありません）")))
        return True

    def close():
        """閉じる。窓の大きさを残してから、未保存の変更を聞く。

        順が逆でないのは意図してこうしている。
        「保存してから閉じますか？」を取り消しても**窓の大きさは残る** ―
        ずらした位置を覚えるのは閉じるかどうかと関係がない。
        """
        close_window(root, root_dir, mod_dir, dirty, save)

    ttk.Button(footer, text=t("閉じる"), command=close).pack(side="right")
    ttk.Button(footer, text=t("保存"), style="Accent.TButton", command=save).pack(side="right", padx=(0, 6))
    # 窓の × も同じ道を通す。通さないと窓の大きさが残らず、未保存の変更も黙って消える。
    root.protocol("WM_DELETE_WINDOW", close)
    return root


def world_settings_main(mod_dir, extra_tabs=None):
    """道具の入口。窓を組んで回す。

    各 `tool.py` はこれを呼ぶだけの数行で済む（§3.12.1）。
    `build_world_settings_window` と分けてあるのは、`mainloop()` に入らずに
    窓を組んで中を数えたいことがあるため（`tools/tests/` と
    `tools/check_tool_screens.py`）。
    画面の言語はここで決める（`use_game_language`）。組むだけの口で決めないのは、
    検査がゲームの設定に左右されず、`IML_LANG` だけで言語を選べるようにするため。
    """
    use_game_language(mod_dir)
    build_world_settings_window(mod_dir, extra_tabs=extra_tabs).mainloop()
