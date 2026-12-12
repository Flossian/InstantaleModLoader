# -*- coding: utf-8 -*-
"""修正: 読み込めない世界が1つあると、世界の一覧を開いたところでゲームが落ちる。

## 原因（GAME.md §2.31）

世界の一覧の画面（`WorldChoiceScreen.__init__`）は、開くたびに `worlds` の下の全部の世界の
`world_data.json` を読む。表示言語の違う世界（一覧に出ない世界）も読む。
言語の合う世界は、続けて `saves` の下の `savedata.json` も同じ関数で読む。
どれか1つが JSON として読めない（中身が空・途中で切れている）と、例外がそのまま上がってゲームが終わる。
ほかの世界も選べなくなる。

## 直し方

一覧の画面を組んでいる間だけ、画面のモジュールが持つ読み込みの関数を包む。
世界のデータが読めなかったら、どの表示言語とも合わない `language` だけの辞書を返す。
ゲームは言語の違う世界として、その世界を自分で飛ばす（セーブも読まない）。

セーブが読めない世界も同じ形で飛ばす。
ゲームがセーブを読むのは世界を一覧に出すと決めた後なので、世界のデータを返す前にセーブを先に読んで確かめる。
読めたセーブは控えておき、ゲームが読みに来たときにそれを返す（2度は読まない）。

飛ばした世界があるときは、一覧の画面の右下に読めなかったファイルを出す。
ファイルは書き換えない・消さない・移さない。

包むのは一覧の画面のモジュールの名前だけで、セーブの読み込みそのもの（`scripts.save_codec`）は包まない。
"""
import os

from instantale_modloader import i18n, ui

t = i18n.translator(__file__)

LOG_BASENAME = "world_list.log"

#: 一覧の画面のモジュールが取り込んでいる読み込みの関数（`scripts.save_codec` のものの別名）。
READ_TARGET = "scripts.hud.hud_world_choice:read_json_with_obfuscation_fallback"
#: 一覧の画面を組む所。
SCREEN_TARGET = "scripts.hud.hud_world_choice:WorldChoiceScreen.__init__"

WORLDS_DIRNAME = "worlds"
SAVES_DIRNAME = "saves"
WORLD_FILE = "world_data.json"
SAVE_FILE = "savedata.json"

#: 読めない世界の代わりに返す辞書の `language`。ゲームの表示言語のどれとも合わない。
SKIP_LANGUAGE = "unreadable"

#: 一覧の画面に出す知らせの1行目。2行目からは読めなかったファイル。
NOTICE_HEAD = i18n.mark("読み込めないデータがある世界は、一覧に出していない")
#: 知らせのラベルの印。
NOTICE_ATTR = ui.MOD_WIDGET_PREFIX + "unreadable_worlds"
NOTICE_CORNER = "右下"
NOTICE_FONT_SIZE = 16
NOTICE_ALPHA = 0.9


def _key(path):
    return os.path.normcase(os.path.abspath(str(path)))


def world_of(file_path):
    """`<場所>\\worlds\\<世界>\\world_data.json` の形なら `(場所, 世界)`。違えば None。"""
    folder, name = os.path.split(os.path.abspath(str(file_path)))
    worlds, world = os.path.split(folder)
    base, dirname = os.path.split(worlds)
    if name != WORLD_FILE or dirname != WORLDS_DIRNAME or not world:
        return None
    return base, world


def skip_stub():
    """ゲームが「表示言語の違う世界」として飛ばす辞書。"""
    return {"language": SKIP_LANGUAGE}


def _read_dict(read, path):
    data = read(path)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object: {}".format(type(data).__name__))
    return data


def read_for_list(read, file_path, cache, hidden, exists=os.path.isfile):
    """一覧の画面からの読み込み1回ぶん。

    `read` はゲームの読み込みの関数、`cache` は先に読んだセーブ（`{場所の鍵: 辞書}`）、
    `hidden` は飛ばした世界の `(世界, 読めなかったファイルの場所, 例外)` の並び。
    世界のデータでもセーブの控えでもない読み込みは、そのままゲームの関数に任せる（投げるなら投げる）。
    """
    key = _key(file_path)
    if key in cache:
        return cache.pop(key)
    found = world_of(file_path)
    if found is None:
        return read(file_path)
    base, world = found
    try:
        data = _read_dict(read, file_path)
    except Exception as exc:
        hidden.append((world, os.path.join(WORLDS_DIRNAME, world, WORLD_FILE), exc))
        return skip_stub()
    save = os.path.join(base, SAVES_DIRNAME, world, SAVE_FILE)
    if exists(save):
        # ゲームと同じ型（`pathlib.Path`）で渡す。文字列で来たときは文字列のまま。
        save_arg = type(file_path)(save) if not isinstance(file_path, str) else save
        try:
            cache[_key(save)] = _read_dict(read, save_arg)
        except Exception as exc:
            hidden.append((world, os.path.join(SAVES_DIRNAME, world, SAVE_FILE), exc))
            return skip_stub()
    return data


def notice_text(hidden):
    """一覧の画面に出す知らせ。飛ばした世界が無ければ空文字。"""
    paths = []
    for _world, path, _exc in hidden:
        if path not in paths:
            paths.append(path)
    if not paths:
        return ""
    return "\n".join([t(NOTICE_HEAD)] + paths)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, unrepeated=True)
    #: 一覧の画面を組んでいる深さ・先に読んだセーブ・飛ばした世界。
    state = {"depth": 0, "cache": {}, "hidden": []}

    @ctx.wrap(READ_TARGET, required=False, alias_scan=False)
    def read_json_with_obfuscation_fallback(orig, file_path, *args, **kwargs):
        if state["depth"] <= 0 or args or kwargs:
            return orig(file_path, *args, **kwargs)
        before = len(state["hidden"])
        data = read_for_list(orig, file_path, state["cache"], state["hidden"])
        for world, path, exc in state["hidden"][before:]:
            write("left {!r} out of the list: cannot read {} ({!r})".format(world, path, exc))
        return data

    @ctx.wrap(SCREEN_TARGET, required=False)
    def world_choice_screen(orig, self, *args, **kwargs):
        if state["depth"] == 0:
            state["hidden"] = []
            state["cache"].clear()
        state["depth"] += 1
        try:
            result = orig(self, *args, **kwargs)
        finally:
            state["depth"] -= 1
            if state["depth"] == 0:
                state["cache"].clear()
        try:
            text = notice_text(state["hidden"])
            if text:
                ui.corner_label(self, NOTICE_ATTR, text, corner=NOTICE_CORNER,
                                font_size=NOTICE_FONT_SIZE, alpha=NOTICE_ALPHA)
        except Exception:
            ctx.log_exc("world list: cannot show the notice")
        return result
