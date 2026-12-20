# -*- coding: utf-8 -*-
"""セーブのファイルに書かないものを、書き出す写しから外して控え、読み込みで戻す段の並び（ローダの内部用。MOD は使わない）。

`modnpc` は MOD の人物を指す会話の続きを、`modfacility` は MOD の建物の中の立ち位置を、
セーブのファイルに書かずに `state\\` へ控える（TECH.md §5.7・§5.8）。
ローダなしで起動したゲームにはフックが無いので、読み込みの側では避けられないため。

どちらもセーブの `game_variables` の同じ項目（選択肢・会話の旗）を書き換える。
外す順と戻す順が決まっていないと、控えの印が合わなくなる。
2つの関所は同じ関数（保存の書き手と `World.__init__`）を別々に包んでいて、
どちらが外側になるかは関所を立てた MOD の順で変わるので、包みの入れ子には頼らない。

##### 順

    書き出し  `order` の小さい段から外す（会話の続き → 立ち位置）。外側の包みが1回だけ通す
    読み込み  `order` の大きい段から戻す（立ち位置 → 会話の続き）。外側の包みが `orig` の後で1回だけ通す

##### 使い方（関所の包みの中）

    cleaned, token = _savecopy.outgoing(data)      # 書き手の包みの頭
    try:
        result = orig(file_path, cleaned, ...)
    except Exception:
        _savecopy.written(token, done=False); raise
    _savecopy.written(token)

    _savecopy.entering_load()                      # `World.__init__` の包みの頭
    try:
        result = orig(...); done = True
    finally:
        _savecopy.loaded(save_data_dict, world, app, done)   # 自分の建て直しの後で呼ぶ

段は `stage(...)` で名前ごとに1つ持ち、関所を立てるたびに置き直す（注入し直しで関数が新しくなる）。
"""
import sys
import threading

from . import log_exc

#: 段と入れ子の深さを置く `sys` の属性。注入し直しをまたぐ（包みの途中でモジュールが読み直されても深さが合う）。
BOX_ATTR = "_instantale_savecopy"


def _box():
    found = getattr(sys, BOX_ATTR, None)
    if not isinstance(found, dict) or "stages" not in found or "local" not in found:
        found = {"stages": {}, "local": threading.local()}
        setattr(sys, BOX_ATTR, found)
    return found


def _depths():
    local = _box()["local"]
    found = getattr(local, "depths", None)
    if found is None:
        found = local.depths = {"write": 0, "load": 0}
    return found


def stage(name, order, *, strip=None, keep=None, back=None, live=None):
    """段を置く（同じ名前は置き換える）。

    | 引数 | |
    |---|---|
    | `strip` | `fn(data) -> (写し, 外した分)`。外すものが無ければ `(data, 空)`。元の辞書は触らない |
    | `keep` | `fn(その段が返した写し, 外した分)`。書き出しが済んだ後に呼ぶ。外した分が空でも呼ぶ（前の控えを空にする） |
    | `back` | `fn(save_data_dict, world, app)`。読み込んだ辞書へ戻す |
    | `live` | `fn() -> bool`。偽の間はこの段を通さない（関所が今の世代で立っていない） |
    """
    _box()["stages"][str(name)] = {"name": str(name), "order": order, "strip": strip,
                                   "keep": keep, "back": back, "live": live}


def _stages(reverse=False):
    out = []
    for found in _box()["stages"].values():
        live = found.get("live")
        try:
            if callable(live) and not live():
                continue
        except Exception:
            log_exc("savecopy: cannot tell whether the stage {} is live".format(found.get("name")))
            continue
        out.append(found)
    out.sort(key=lambda found: (found.get("order") or 0, found.get("name")), reverse=reverse)
    return out


def outgoing(data):
    """書き出す辞書を段の順に通す。`(書き出す写し, 控え札)`。

    入れ子の内側の包みから呼ばれたときは何もしない（外側が通し終えている）。控え札は `written` に渡す。
    """
    depths = _depths()
    depths["write"] += 1
    if depths["write"] > 1:
        return data, None
    token = []
    cleaned = data
    for found in _stages():
        strip = found.get("strip")
        if not callable(strip):
            continue
        try:
            cleaned, kept = strip(cleaned)
        except Exception:
            log_exc("savecopy: the stage {} could not take its part out of the data".format(found["name"]))
            continue
        token.append((found, cleaned, kept))
    return cleaned, token


def written(token, done=True):
    """書き出しの後。`done` が真なら、外した分を段ごとに控える。`outgoing` と必ず対で呼ぶ。"""
    depths = _depths()
    depths["write"] = max(0, depths["write"] - 1)
    if token is None or not done:
        return
    for found, cleaned, kept in token:
        keep = found.get("keep")
        if not callable(keep):
            continue
        try:
            keep(cleaned, kept)
        except Exception:
            log_exc("savecopy: the stage {} could not keep what it took out".format(found["name"]))


def entering_load():
    """`World.__init__` の包みの頭。`loaded` と必ず対で呼ぶ。"""
    _depths()["load"] += 1


def loaded(save_data_dict, world, app, done=True):
    """`World.__init__` の包みの、自分の建て直しの後。いちばん外側の包みで、段を逆の順に通して戻す。"""
    depths = _depths()
    depths["load"] = max(0, depths["load"] - 1)
    if depths["load"] or not done:
        return
    for found in _stages(reverse=True):
        back = found.get("back")
        if not callable(back):
            continue
        try:
            back(save_data_dict, world, app)
        except Exception:
            log_exc("savecopy: the stage {} could not put its part back".format(found["name"]))
