# -*- coding: utf-8 -*-
"""mod ごとの設定値。宣言は `mod.json`、選んだ値は `mod_settings.json`。

この仕組みが入る前、設定は「mod の .py を開いて先頭の定数を書き換える」だった。
動きはするが、フレームワークとしては2つ困ることがある。

  * **GUI から見えない。** 一覧に出るのは名乗りだけで、何が変えられるか分からない
  * **mod を更新すると設定が消える。** 値がコードの中にあるので、新しい版で
    ファイルを差し替えた瞬間に選んだ値が上書きされる

そこで、値の置き場所をコードの外へ出す。

    mods/300_event/mod.json         "settings" に**何が変えられるか**を宣言する
    mods/300_event/event.py         `EVENT_MODE = "conversation"` ← 既定値。そのまま残す
    settings/mod_settings.json      選んだ値だけ

ローダは mod を読み込んだ**後・apply() を呼ぶ前**に、
選ばれた値をモジュールのグローバルへ書き込む（`apply_to_module`）。
mod のコードは何も変えなくてよく、
入れ子の関数がグローバルとして定数を読んでいてもそのまま新しい値を見る。

`mod_settings.json` を `mods/` の中に置かないのは、
そこが配布物そのものだから（TECH.md: mods/ は読む専用、書くのは out/）。
mod のフォルダを丸ごと差し替えても設定は残る。
置き場所は配布フォルダ直下の
`settings/` で、**選んだ値は全部ここに集める**（GUI のウィンドウ位置なども同じ場所）。

**既定値が2箇所に書かれる**ことは認めている。
コードの定数（実際に使われる値）と `mod.json` の
`"default"`（GUI が表示に使う値）で、GUI は mod のコードを
import しない決まりなので前者を読めない。
ずれは `tools/check_mods.py` が AST で静的に突き合わせて報告する。

宣言の形:

    "settings": {
      "EVENT_MODE": {
        "type": "choice", "values": ["conversation", "narration"],
        "default": "conversation",
        "label": {"ja": "イベントの出方", "en": "Event style"}
      },
      "COOLDOWN_VISITS": {"type": "int", "default": 2, "min": 0, "max": 20},
      "CHANCE_OVERRIDE": {"type": "float", "default": null, "allow_null": true}
    }

扱う型は `bool` / `int` / `float` / `str` / `choice` だけ。
辞書やタプルの設定（`KINDS` など）は宣言しない。
GUI の1行で編集できる形に収まらず、無理に載せると「JSON を手で書く欄」になって、
コードを直接編むより分かりにくい。
そういう設定はコード側へ置いたままにする。

ただし**プレイヤーの体験に関わる設定なら、宣言できる形に割るほうを選ぶ**。
施設別の発生率は元々 `CHANCE_BY_TYPE` という辞書1つだったが、
`CHANCE_INN` / `CHANCE_GUILD` … と種別ごとの
`float` に割ってある（施設種別はゲーム側で閉じた集合なので、
1つずつ並べても項目が際限なく増えない）。
"""

from __future__ import annotations

import json
import math
import os

from . import i18n, log, log_exc, log_unrepeated, read_json, write_json

# 画面に出す文（`coerce(shown=True)` の理由）の訳。表は `runtime/instantale_modloader/lang/`（TECH.md §5.17）
t = i18n.translator(__file__)

# 選んだ値の置き場所。
# 配布フォルダ直下の settings/（runtime/ の1つ上）。
STORE_NAME = "mod_settings.json"
SETTINGS_DIR_NAME = "settings"

#: ローダ自身の切り替え。
#: **mod ごとの設定とは別ファイル**にしてある。
#: `mod_settings.json` の中身は「mod フォルダ名 -> 値」で、
#: ここに mod ではないキーを混ぜると `load_store()` の形が崩れる。
#: GUI の `gui.json` にも置けない。
#: あれは GUI しか読まない覚え書き（窓の位置など）だが、
#: こちらは**ゲームの中で `discover()` が読む**。
#: 両者が同じファイルを指せる場所は `settings/` だけで、
#: GUI もローダもここの `settings_dir()` を通っている。
FLAGS_NAME = "loader.json"

TYPES = ("bool", "int", "float", "str", "choice")


def settings_dir(runtime_dir: str) -> str:
    return os.path.join(os.path.dirname(runtime_dir), SETTINGS_DIR_NAME)


def store_path(runtime_dir: str) -> str:
    return os.path.join(settings_dir(runtime_dir), STORE_NAME)


def flags_path(runtime_dir: str) -> str:
    return os.path.join(settings_dir(runtime_dir), FLAGS_NAME)


# --------------------------------------------------------------------------
# 宣言の読み取り
# --------------------------------------------------------------------------
def _label(value, fallback: str) -> dict:
    """`{"en":..., "ja":...}` でも素の文字列でも読む。名乗りと同じ規則。"""
    if isinstance(value, dict):
        en = str(value.get("en") or "").strip()
        ja = str(value.get("ja") or "").strip()
    else:
        en, ja = (str(value).strip() if value is not None else ""), ""
    en = en or ja or fallback
    return {"en": en, "ja": ja or en}


def full_label(decl: dict, lang: str = "ja") -> str:
    """見出しを添えた設定の名前（`Claude / 推論量`）。エラー文など、見出しから離れて出す所で使う。

    見出しの下では項目名を短くできる（`推論量`）ので、名前だけだと同じ名前が2つ並びうる。
    """
    group = (decl.get("group") or {}).get(lang) or ""
    label = decl["label"][lang]
    return "{} / {}".format(group, label) if group else label


def _value_labels(raw, values, name, field="value_labels") -> dict:
    """choice の `"value_labels"`（値 -> 表示名）を `{str(値): {"en", "ja"}}` に均す。`"value_images"`（値 -> 画像）も同じ形。

    選択肢に無い値への表示名は落とす（綴りの誤りは `tools/check_mods.py` が報告する）。
    """
    if not isinstance(raw, dict) or not values:
        return {}
    known = set(str(v) for v in values)
    out = {}
    for key, label in raw.items():
        if str(key) not in known:
            log("settings: {} of {!r} has a value that is not a choice: {!r}".format(field, name, key),
                level="WARN")
            continue
        out[str(key)] = _label(label, str(key))
    return out


def choice_text(decl: dict, value, lang: str = "ja") -> str:
    """choice の値を画面に出す文字にする。表示名が無ければ値そのもの。"""
    key = "" if value is None else str(value)
    label = (decl.get("value_labels") or {}).get(key)
    return label[lang] if label else key


def choice_value(decl: dict, text, lang: str = "ja"):
    """画面の文字を choice の値（の文字列）に戻す。表示名でなければそのまま返す。

    戻りは文字列で、型は `coerce` が選択肢と突き合わせて戻す。
    """
    for key, label in (decl.get("value_labels") or {}).items():
        if label[lang] == text:
            return key
    return text


def choice_images(decl: dict, value, lang: str = "ja"):
    """choice の値の例の画像 `(小さい画像, 大きい画像)`。MOD のフォルダからの相対パス。画像が無ければ None。

    宣言（`"value_images"`）に書くのは大きい画像だけで、小さい画像は同じ場所の `<名前>_small.png`。
    設定画面（tkinter）は画像をなめらかに縮められないので、縮めたものを別に置く。
    """
    entry = (decl.get("value_images") or {}).get("" if value is None else str(value))
    if not entry:
        return None
    head, dot, suffix = entry[lang].rpartition(".")
    return "{}_small{}{}".format(head, dot, suffix), entry[lang]


def normalize_decls(raw) -> dict:
    """`mod.json` の "settings" を扱いやすい形に均す。壊れた宣言は落とす。

    ここで例外にしないのは名乗りと同じ理由で、**設定の書き方を間違えた
    mod が読み込まれなくなるのは行き過ぎ**だから。
    落とした宣言はログに残り、`tools/check_mods.py` が注入前に報告する。
    """
    if not isinstance(raw, dict):
        return {}

    decls: dict[str, dict] = {}
    for name, spec in raw.items():
        if not isinstance(name, str) or not name:
            continue
        if not isinstance(spec, dict):
            log("settings: the declaration of {!r} is not an object".format(name), level="WARN")
            continue
        kind = str(spec.get("type") or "").strip()
        if kind not in TYPES:
            log("settings: unknown type for {!r} ({!r})".format(name, kind), level="WARN")
            continue
        values = spec.get("values")
        if kind == "choice":
            if not isinstance(values, list) or not values:
                log("settings: {!r} is a choice and needs \"values\"".format(name),
                    level="WARN")
                continue
            values = list(values)
        else:
            values = None
        decls[name] = {
            "name": name,
            "type": kind,
            "default": spec.get("default"),
            "values": values,
            "allow_null": bool(spec.get("allow_null")),
            "min": spec.get("min"),
            "max": spec.get("max"),
            "label": _label(spec.get("label"), name),
            "note": _label(spec.get("note"), ""),
            # オンにすると増える LLM の使用量（回数とトークンの目安）。設定画面が警告の色で説明の下に出す。
            "cost": _label(spec.get("cost"), ""),
            # 設定画面の見出し。続けて並んだ同じ見出しの項目を1つの区切りにまとめる。
            "group": _label(spec.get("group"), ""),
            # choice の選択肢の表示名。保存するのは値のまま（画面だけ読みやすくする）。
            "value_labels": _value_labels(spec.get("value_labels"), values, name),
            # choice の選択肢の例の画像（`choice_images`）。設定画面が欄の下に並べる。
            "value_images": _value_labels(spec.get("value_images"), values, name, "value_images"),
        }
    return decls


# --------------------------------------------------------------------------
# 値の検査
# --------------------------------------------------------------------------
def _reason(shown: bool, text: str, **values) -> str:
    """`coerce` の理由の文。`shown` なら画面の言語で引いてから埋め、そうでなければ原文に埋める（ログ用）。"""
    return t(text, **values) if shown else text.format(**values)


def coerce(decl: dict, value, shown: bool = False):
    """宣言に照らして値を整える。`(ok, 整えた値, 理由)` を返す。

    文字列から拾えるようにしてあるのは、`mod_settings.json` を手で書いた場合と、
    GUI の入力欄（tkinter は常に文字列を返す）の両方を同じ経路で通すため。
    `shown=True` なら理由の文を画面の言語で返す（設定画面がダイアログに出す口）。
    既定の `False` は原文のまま（`resolve` がログに書く）。
    """
    kind = decl["type"]
    if value is None:
        if decl["allow_null"]:
            return True, None, ""
        return False, None, _reason(shown, i18n.mark("null は許されていません"))

    try:
        if kind == "bool":
            if isinstance(value, bool):
                out = value
            else:
                text = str(value).strip().lower()
                if text in ("true", "1", "yes", "on"):
                    out = True
                elif text in ("false", "0", "no", "off"):
                    out = False
                else:
                    return False, None, _reason(shown, i18n.mark("真偽値として読めません: {value}"),
                                                value=repr(value))
        elif kind == "int":
            out = int(str(value).strip()) if not isinstance(value, bool) else int(value)
        elif kind == "float":
            out = float(str(value).strip()) if not isinstance(value, bool) else float(value)
            # `nan` は大小の比較を全部すり抜けるので、下の上限・下限では弾けない（GUI の入力欄に打てば届く）。
            if not math.isfinite(out):
                return False, None, _reason(shown, i18n.mark("有限の数ではありません: {value}"),
                                            value=repr(value))
        elif kind == "str":
            out = str(value)
        elif kind == "choice":
            # 選択肢の型へ戻す（数の選択肢 `[1, 2, 3]` に GUI の欄の "2" が来ても 2 にする）
            if value in decl["values"]:
                out = value
            else:
                out = next((v for v in decl["values"] if str(v) == str(value)), str(value))
            if out not in decl["values"]:
                return False, None, _reason(shown, i18n.mark("選択肢にありません: {value}（{values}）"),
                                            value=repr(value),
                                            values=" / ".join(repr(v) for v in decl["values"]))
        else:
            return False, None, _reason(shown, i18n.mark("type が不明です: {kind}"), kind=repr(kind))
    except (TypeError, ValueError):
        return False, None, _reason(shown, i18n.mark("{kind} として読めません: {value}"),
                                    kind=kind, value=repr(value))

    for bound, cmp, template in (("min", lambda a, b: a < b, i18n.mark("下限を外れています（{bound} {limit}）")),
                                 ("max", lambda a, b: a > b, i18n.mark("上限を外れています（{bound} {limit}）"))):
        limit = decl.get(bound)
        if limit is not None and isinstance(out, (int, float)) and cmp(out, limit):
            return False, None, _reason(shown, template, bound=bound, limit=limit)
    return True, out, ""


def resolve(decls: dict, chosen) -> dict:
    """宣言の既定値に、選ばれた有効な値を重ねた結果を返す。

    読めない値は**黙って捨てて既定に倒す**。
    設定ファイルが壊れているせいで mod が
    1つも動かないのは割に合わない（`load_order.json` が壊れていても必ず何らかの順で動かす、
    という判断と同じ）。
    捨てたことはログに残す。
    """
    values = {name: decl["default"] for name, decl in decls.items()}
    if not isinstance(chosen, dict):
        return values

    for name, raw in chosen.items():
        decl = decls.get(name)
        if decl is None:
            log("settings: {!r} is not declared; ignored".format(name), level="WARN")
            continue
        ok, value, why = coerce(decl, raw)
        if not ok:
            log("settings: cannot use {!r} = {!r} ({}); falling back to default {!r}".format(
                name, raw, why, decl["default"]), level="WARN")
            continue
        values[name] = value
    return values


# --------------------------------------------------------------------------
# 置き場所の読み書き
# --------------------------------------------------------------------------
def _read_dict(path: str, name: str) -> dict:
    """`settings/` の JSON を辞書として読む（内部用）。無い・読めない・辞書でなければ `{}`。

    読み方は `read_json`（BOM 付きも読む。在るのに読めなければ記録してから `{}`）。
    辞書でなければ `name` を頭に WARN を1行書く。`load_store` と `load_flags` に同じ本体が写されていた。
    """
    data = read_json(path, {})
    if not isinstance(data, dict):
        log("{}: not an object; ignored".format(name), level="WARN")
        return {}
    return data


def load_store(runtime_dir: str) -> dict:
    """`mod_settings.json` を `{mod フォルダ名: {設定名: 値}}` として返す。"""
    data = _read_dict(store_path(runtime_dir), STORE_NAME)
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)}


def load_store_for_write(runtime_dir: str) -> dict:
    """書き戻す前に `mod_settings.json` を読む。在るのに読めなければ例外を投げる。

    `load_store` は読めないファイルを `{}` として返す（遊ぶ側は既定で動けばよい）。
    書く側がその `{}` に1件足して丸ごと書くと、他の MOD の設定が全部消える。
    手で編集してカンマを1つ間違えただけでも起きるので、「無い」と「在るのに読めない」を分け、
    後者は書かずに断る。中身は選り分けずにそのまま返す（書き戻しで項を落とさない）。
    """
    return _read_dict_for_write(store_path(runtime_dir))


def _read_dict_for_write(path: str) -> dict:
    """書き戻す前に `settings/` の JSON を読む（内部用）。無ければ `{}`、在るのに読めなければ例外。

    `load_store_for_write` と `load_flags_for_write` の本体。
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:     # 手で直して BOM が付いても読む
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    except Exception as exc:
        raise ValueError("{} を読めないため、上書きせずに止めました。"
                         "ファイルを直すか消してから保存し直してください（{}: {}）".format(
                             path, type(exc).__name__, exc))
    if not isinstance(data, dict):
        raise ValueError("{} の中身がオブジェクトではないため、上書きせずに止めました。"
                         "ファイルを直すか消してから保存し直してください".format(path))
    return data


def load_flags(runtime_dir: str) -> dict:
    """`loader.json` を読む。無ければ `{}`（＝全て既定＝切）。

    このファイルは**配布物に入っていない**。
    GUI で何か切り替えて初めてできるので、
    「無い＝デバッグモードは切」が自然に成り立つ。
    """
    return _read_dict(flags_path(runtime_dir), FLAGS_NAME)


def load_flags_for_write(runtime_dir: str) -> dict:
    """書き戻す前に `loader.json` を読む。在るのに読めなければ例外を投げる。

    `load_flags` は読めないファイル（ロック中・壊れている）を `{}` として返す。
    それに1件足して丸ごと書くと、デバッグモードなど他の項が消える。
    読み分けは `load_store_for_write` と同じ。
    """
    return _read_dict_for_write(flags_path(runtime_dir))


def _flag(runtime_dir, name, default=True, label="") -> bool:
    """`loader.json` の真偽のフラグ `name`（内部用）。無いか真偽値でなければ `default`。

    読むときに投げたら `label: cannot read <name>` を記録して `default`。
    `drift.enabled` / `stalls.enabled` / `modnpc._read_lift_roster` に同じ本体が写されていた。
    """
    try:
        value = load_flags(runtime_dir).get(name)
    except Exception:
        log_exc("{}: cannot read {}".format(label or "config", name))
        value = None
    return value if isinstance(value, bool) else default


def debug_mode(runtime_dir: str) -> bool:
    """デバッグモードが入っているか。

    入れると `"debug": true` の mod（計測系）が読み込まれ、GUI の一覧にも出る。
    切っている間は**一覧にも出ないし読み込まれもしない**（`discover()`）。

    切り替えが効くのは `discover()` を通る時＝次の注入から。
    動いているゲームには届かない（既に当たっているパッチをファイル1つで剥がす経路は無い）。
    """
    return bool(load_flags(runtime_dir).get("debug"))


def _save_settings_json(runtime_dir: str, path: str, data: dict) -> None:
    """`settings/` の JSON を書く。**書けなければ例外を投げる。**

    書き方（隣に書いてから差し替える）は `write_json()` に一本化してある。
    ここだけ戻り値ではなく例外にしているのは、**呼び出し元が GUI だから**。
    MOD の書き込みはゲームのスレッドで走るので黙って False を返すのが正しいが、
    こちらは GUI で「保存」を押した結果で、
    失敗したら画面に出す必要がある（`gui.py` が捕まえてダイアログにする）。
    黙って False を返すと、設定が保存されていないのに保存されたように見える。
    """
    # settings/ は配布物に入っていない（何か変えて初めてできる）。
    os.makedirs(settings_dir(runtime_dir), exist_ok=True)
    if not write_json(path, data, indent=2, sort_keys=True):
        raise OSError("cannot write {}".format(path))


def save_flags(runtime_dir: str, data: dict) -> None:
    """`loader.json` を書く。GUI の切り替えから呼ばれる。"""
    _save_settings_json(runtime_dir, flags_path(runtime_dir), dict(data))


def save_store(runtime_dir: str, data: dict) -> None:
    """`mod_settings.json` を書く。**既定と同じ値は書かない**のは呼び出し側の責任。

    空の mod は落としてから書く。
    設定を既定に戻したときに `{"300_x": {}}` が溜まっていくと、
    差分を見たときに何を変えたのか分からなくなる。
    """
    trimmed = {mod: dict(values) for mod, values in sorted(data.items()) if values}
    _save_settings_json(runtime_dir, store_path(runtime_dir), trimmed)


# --------------------------------------------------------------------------
# モジュールへの適用
# --------------------------------------------------------------------------
def apply_to_module(module, decls: dict, chosen) -> dict:
    """解決した値をモジュールのグローバルへ書き込み、実際に効いた値を返す。

    **apply() を呼ぶ前に**通すこと。
    apply() の中で作られる入れ子の関数は、
    定数を自分のクロージャではなくモジュールのグローバルとして読むので、
    ここで書き換えておけば mod のコードに手を入れずに設定が効く。

    宣言されているのにモジュールに無い名前は書き込まずに警告する。
    `@patch` が「属性が無ければ撥ねる」のと同じ理由で、
    設定名の打ち間違いが「効いているように見える」のを防ぐため（`setattr` は黙って新しい名前を作ってしまう）。
    """
    values = resolve(decls, chosen)
    effective: dict = {}
    for name, value in values.items():
        if not hasattr(module, name):
            log("settings: {} has no constant {!r} (declared only)".format(
                getattr(module, "__name__", "?"), name), level="WARN")
            continue
        current = getattr(module, name)
        effective[name] = value
        if current == value:
            continue
        try:
            setattr(module, name, value)
        except Exception:
            log_exc("settings: {!r} を書き込めなかった".format(name))
            effective[name] = current
            continue
        log_unrepeated("  setting {} = {!r} (default {!r})".format(name, value, current))
    return effective
