# -*- coding: utf-8 -*-
"""`state/` に置くデータの**保存先の決め方**。世界を見分けて、ファイル名にする。

MOD は世界ごとにデータを分けて持つ（依頼の出所・NPC の人物像・店の入れ替え日・道中の控え）。
そのために要るのは2つだけ:

    world_key(app)                  この世界を見分ける鍵（＝世界名）
    world_filename(key, suffix)     鍵から `state/<MOD>/` 配下のファイル名
    playthrough_key(app)            世界×主人公（セーブと同じ寿命のものはこちら）

**この2つは MOD 固有ではなくローダの語彙**なので、ここに1つだけ置く。

## なぜ MOD 側に書かないのか

以前は各 MOD が写していた。
`world_key` は5本（`301_` / `305_` / `307_` / `311_` /
`312_`）にコメントごと同じものがあり、`world_filename` に当たるものは 4本にあった。
`301_` の docstring は「`311_` と1文字も違ってはいけない」と書いていた
― **同じファイルを指すため**。

そして**実際にずれた**。
`312_` は `strip` と `sub` の順が逆で、
120文字での切り詰めも `"."` / `".."` の除外も無かった。
末尾に空白の残る名前を作るので、Windows が黙って切る先とこちらの持つ文字列がずれる。
写した時点で予告されていたドリフトが、1つの版で現実になった。

「MOD どうしはコードを共有しない」は**別の話**（TECH.md §3.2.3）。
あれは `instantale_mod_<フォルダ名>` を名指しで
import すると番号を振り直した瞬間に壊れる、という理由で、
共有してよい相手は最初からローダ（`instantale_modloader.*`）だった。
**ここはその共有してよい側**にある。

## 予約デバイス名

`CON` / `NUL` / `COM1` のような名前は、
不正な文字が1つも無いのに **パス構成要素にできない**。
世界名がこれだと `open()` が失敗し、広い `except` に吸われて控えが黙って空に倒れる
― 遊びの続きが消えたことに気付けない。

この知識は `110_fix_character_name_path` が既に持っていた。
あちらが**直さずに記録するだけ**にしているのは、
対象が画面に出るキャラクタ名だから（名前を発明することになる）。
**こちらはファイル名なので直してよい**
― 中身の鍵には元の世界名がそのまま入っているので、表示に影響しない。
"""

from __future__ import annotations

import collections
import copy
import hashlib
import os
import re
import sys
import threading
import time
import weakref

#: ファイル名に使えない文字（Windows の禁則＋制御文字）。
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

#: Windows が末尾で黙って切るもの。
#: 切られると書いた先と読む先がずれる。
_TRAILING = ". "

#: パス構成要素にできない予約デバイス名（`110_` の表に `CONIN$` / `CONOUT$` を足したもの）。
#: 大文字小文字を問わない。拡張子が付いても予約名のまま（`CON.foo` も作れない）。
RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + ["COM{}".format(n) for n in range(1, 10)]
    + ["LPT{}".format(n) for n in range(1, 10)]
)

#: ファイル名の長さの上限（拡張子を除く）。
#: パス全体の上限ではなく、「1要素が長すぎて作れない」を避けるための目安。
MAX_STEM = 120

#: 世界名が読めなかったときの鍵。
#: **1世界しか使わない前提に落ちる。**
UNKNOWN_WORLD = "_"

#: 世界名を探す場所（`world_dict["world_data"]` の中）。
#: **この順で見る。**
_WORLD_NAME_KEYS = ("world_name", "name", "title")


def world_key(app):
    """この世界を見分ける鍵を返す。読めなければ `"_"`。

    セーブの `world_data` に入っている世界名を使う。
    実行時のオブジェクト（`app.world.name`）より先にセーブ側を見るのは、
    ロード直後に `app.world` がまだ組み上がっていない場合があるため。

    **名前で見分けている。**
    外部のデータ改変ツールで世界名を書き換えられると控えが行方不明になるが、
    名前に代わる安定した id が無い（GAME.md §2.7 の「決めつけない」に従い、
    読めた方を使う）。
    行方不明になったことが分かるよう、
    `311_` は既知の世界ファイルを一覧して1度だけ知らせる形にしている。
    """
    found = world_key_of_dict(getattr(app, "world_dict", None))
    if found is not None:
        return found
    name = getattr(getattr(app, "world", None), "name", None)
    return name if isinstance(name, str) and name else UNKNOWN_WORLD


def world_key_of_dict(world_dict, fallback=None):
    """**セーブの辞書から**世界を見分ける鍵。読めなければ `fallback`。

    `world_key(app)` は `app` を受けるが、
    `104_balance_area_bgm` のようにゲームから **`world_dict` を直に渡されるフック**もある（そちらには
    app が無い）。
    同じ鍵の見方を MOD 側に写すとずれるので、入口だけ分けて中身は共有する ― 実際、
    写した版は `world_data["name"]` の1鍵しか見ておらず、
    `world_name` / `title` で名前を持つ世界では毎回 `fallback` に落ちていた。

    `fallback` を呼び側に決めさせるのは、用途が違うため。
    控えのファイル名にするなら `UNKNOWN_WORLD`、
    集計の見出しなら「その辞書に固有の何か」（`104_` は `id()`）が要る。
    """
    if isinstance(world_dict, dict):
        data = world_dict.get("world_data")
        if isinstance(data, dict):
            for key in _WORLD_NAME_KEYS:
                value = data.get(key)
                if isinstance(value, str) and value:
                    return value
    return fallback


# ---------------------------------------------------------------------------
# 周回の鍵（世界 × 主人公）
# ---------------------------------------------------------------------------
#: 世界名と主人公の名の区切り。ファイル名にそのまま出る。
PLAYTHROUGH_SEP = "×"


def player_name_of_dict(save_data_dict):
    """セーブの辞書から主人公の名。読めなければ None。"""
    if isinstance(save_data_dict, dict):
        data = save_data_dict.get("player_data")
        if isinstance(data, dict):
            name = data.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
    return None


def playthrough_key_of_dict(save_data_dict, fallback=None):
    """**セーブの辞書から**周回を見分ける鍵（`<世界>×<主人公>`）。世界名が読めなければ `fallback`。

    主人公が死ぬと、同じ世界でもう一度主人公を作って遊べる。
    ゲームはそのとき `savedata.json` を `world_data.json` から組み直す
    （NPC の記憶も進みも無い、初期化された同じ世界。GAME.md §2.32）。
    世界名だけの鍵だと、前の主人公が建てた建物や結んだ契約が新しい主人公に引き継がれる
    （実機。新しい主人公が前の主人公の施設の出資者として迎えられた）。
    **セーブの中身と同じ寿命のもの**はこの鍵で持つ。
    世界ごとの設定（BGM・通貨の単位）は `world_key` のまま。

    セーブに周回の id は無く、`original_ability_scores` も `age` も遊んでいる間に変わる
    （実セーブ12本で確かめた）ので、名前で見分ける。
    同じ名前で作り直すと鍵も同じになるので、前の周回の控えは新しい主人公を始めるときに
    ローダが退避する（`retire_world`。TECH.md §5.4）。
    主人公の名が読めないときは世界名だけ（前と同じファイル）。
    ただし新しい主人公を始めている最中（`start_game` の中）は、セーブにまだ名前が無いので、
    作成画面から控えた名前を使う（`new_game_player`。GAME.md §2.32）。
    """
    world = world_key_of_dict(save_data_dict, None)
    if world is None:
        return fallback
    name = player_name_of_dict(save_data_dict) or new_game_player(world)
    return world + PLAYTHROUGH_SEP + name if name else world


# ---------------------------------------------------------------------------
# 新しい主人公を始めている最中（`start_game` の中）
# ---------------------------------------------------------------------------
#: `{"world": 世界名, "player": 作成画面の名前か None}` を置く `sys` の属性。`start_game` の間だけ立つ。
_NEW_GAME_ATTR = "_instantale_state_new_game"


def begin_new_game(world) -> None:
    """新しい主人公を始める（`loads` の `start_game` の関所が入口で呼ぶ）。"""
    setattr(sys, _NEW_GAME_ATTR, {"world": world if isinstance(world, str) else None, "player": None})


def note_new_player(name) -> bool:
    """作成画面の名前を控える（ローダが `CharacterVM.to_dict` の戻り値から呼ぶ）。新しい主人公を始めている最中だけ控えて True。"""
    found = getattr(sys, _NEW_GAME_ATTR, None)
    if not isinstance(found, dict) or not isinstance(name, str) or not name.strip():
        return False
    found["player"] = name.strip()
    return True


def end_new_game() -> None:
    """新しい主人公を始め終えた（`start_game` が戻った・投げた）。"""
    setattr(sys, _NEW_GAME_ATTR, None)


def new_game_player(world=None):
    """新しい主人公を始めている最中なら、作成画面の名前。`world` を渡せば、その世界を始めているときだけ。

    `start_game` の中では、骨格から組んだセーブにまだ主人公の名前が無く（`World.__init__` の時点）、
    ゲームを閉じずに作り直すと `app.player` はまだ前の主人公を指している（GAME.md §2.32）。
    どちらから引いても周回の鍵を取り違えるので、ここを先に見る。
    """
    found = getattr(sys, _NEW_GAME_ATTR, None)
    if not isinstance(found, dict) or not found.get("player"):
        return None
    if world is not None and found.get("world") not in (None, world):
        return None
    return found["player"]


def new_game_world():
    """新しい主人公を始めている最中なら、その世界名。"""
    found = getattr(sys, _NEW_GAME_ATTR, None)
    return found.get("world") if isinstance(found, dict) else None


def playthrough_key(app):
    """この周回を見分ける鍵。世界名が読めなければ `"_"`。

    世界は `world_key(app)` と同じ見方。
    主人公の名は `app.save_data_dict` の `player_data` → 実行時の `app.player.name` の順。
    **`World.__init__` の中では使わない**
    （`app` の辞書と `player` はまだ前の周回を指していることがある）。
    そこでは引数の `save_data_dict` を `playthrough_key_of_dict` に渡す。
    新しい主人公を始めている最中で作成画面の名前が控えてあれば、`app` を見ずにその世界とその名前で返す
    （`app` の辞書も `player` も前の周回のままのことがある。`new_game_player`）。
    """
    pending = new_game_player()
    if pending and new_game_world():
        return new_game_world() + PLAYTHROUGH_SEP + pending
    world = world_key(app)
    if world == UNKNOWN_WORLD:
        return UNKNOWN_WORLD
    name = player_name_of_dict(getattr(app, "save_data_dict", None))
    if not name:
        live = getattr(getattr(app, "player", None), "name", None)
        name = live.strip() if isinstance(live, str) and live.strip() else None
    return world + PLAYTHROUGH_SEP + name if name else world


def other_save(app):
    """いまの周回を控え、別のセーブか同じセーブが読み込まれたら理由（文字列）、そのままなら None を返す関数を返す。

    LLM や手が空くのを待つ処理が、待つ前に作り、待った後に確かめる（待つ間に別のセーブを読み込めるため）。
    同じ世界を開き直しても周回の鍵は変わらないので、読み込みのたびに作り直される世界の実体（`app.world`）も比べる。
    `Screen.when_idle` の `cancel_if` にそのまま渡せる。
    """
    key, world = playthrough_key(app), getattr(app, "world", None)

    def changed():
        if playthrough_key(app) != key:
            return "another save was loaded"
        return None if getattr(app, "world", None) is world else "the save was loaded again"
    return changed


def _playthrough_prefix(world) -> str:
    """その世界の周回の鍵（`<世界>×<主人公>`）から `world_filename` が作るファイル名の頭。

    ファイル名は鍵全体を均す（`_clean`）ので、頭も同じ作りで求める。
    世界名だけを `strip` すると、末尾に空白のある世界名（鍵の中では内側なので残る）や、
    長くて切り詰められた鍵のファイルと食い違い、前の周回の控えを退避し損なう。
    切り詰めは印（"-" ＋ 8桁）の分を空けた長さまでなので、頭も同じ長さで切る。
    先頭の空白と使えない文字は均すので、`" W"` と `"W"` の周回は頭が同じになる（世界名としてはまず無い）。
    """
    prefix = _UNSAFE.sub("_", str(world).lstrip()) + PLAYTHROUGH_SEP
    return prefix[:MAX_STEM - 9]


#: 周回の鍵の後ろに付く、拡張子の前に語を挟む名前（`<鍵>.cast.json`）と拡張子の無い名前（`<鍵>.place`）。
#: `WorldStore` が使う分は作られたときに足す（`_side_suffixes`）。ここに書くのは、その MOD を切っている間も
#: ファイルが残りうる分。
SIDE_SUFFIXES = (".cast.json", ".reroll.json", ".record.json", ".history.json", ".place", ".talk")
_SIDE_SUFFIXES_ATTR = "_instantale_state_side_suffixes"


def _side_suffixes() -> set:
    """このプロセスの `WorldStore` が使っている名前の後ろ。当て直しをまたぐので `sys` に置く。"""
    found = getattr(sys, _SIDE_SUFFIXES_ATTR, None)
    if not isinstance(found, set):
        found = set()
        setattr(sys, _SIDE_SUFFIXES_ATTR, found)
    return found


def _is_own_file(name, own) -> bool:
    """ファイル名 `name` が、周回 `own`（鍵から作った名前。拡張子なし）の控えか。

    主人公の名前には `.` が入りうるので、`own` で始まるだけでは決めない
    （`Al` から見た `Al.Bob.json` は別の主人公）。後ろが知っている名前のときだけ自分のものとする。
    書きかけの一時ファイルと手で取った写し（`<鍵>.json.bak`）も、後ろに `.` で続くので自分のもの。
    """
    if not name.startswith(own):
        return False
    tail = name[len(own):]
    known = {".json", ".jsonl"} | set(SIDE_SUFFIXES) | _side_suffixes()
    return any(tail == suffix or tail.startswith(suffix + ".") for suffix in known)


def other_playthroughs(state_dir, key) -> list:
    """同じ世界の、別の主人公の周回の控え（`state/` のどの MOD のものでも）。ファイル名の語幹を返す。

    世界名だけの控えが誰のものかは、中身からは分からない。
    その世界に別の主人公の周回の控えが在れば、世界名だけの控えはその主人公の遊びの
    続きだったかもしれない（実機。死んだ主人公の控えが、同じ世界で作り直した主人公へ移った）。
    見るのはファイル名だけ。`key` が周回の鍵でなければ（世界名だけ）空を返す。
    `WorldStore` のメソッドにしないのは、`333_` のように控えを `sys` に置いて注入をまたぐ
    MOD があり、前の版のローダが作った控えにはメソッドが増えないため。
    """
    world, sep, _name = str(key).partition(PLAYTHROUGH_SEP)
    if not sep or not state_dir:
        return []
    own = world_filename(key, "")
    prefix = _playthrough_prefix(world)
    found = set()
    # 新しい主人公を始めたときに退避した前の周回（`retire_world`）も別の周回と数える。
    # 数えないと、退避の後に残った世界名だけの控えが新しい主人公へ移る。
    found.update(retired_playthroughs(state_dir, world))
    try:
        folders = os.listdir(state_dir)
    except OSError:
        return sorted(found)
    for folder in folders:
        if folder == RETIRED_DIRNAME:
            continue
        path = os.path.join(state_dir, folder)
        if not os.path.isdir(path):
            continue
        try:
            names = os.listdir(path)
        except OSError:
            continue
        for name in names:
            stem = os.path.splitext(name)[0]
            # 同じ周回の副ファイル（`<鍵>.cast.json` / `<鍵>.reroll.json`）は語幹が `<鍵>.cast` になる。
            # 別の主人公と読むと、その周回の世界名だけの控えがどの MOD でも移らなくなる。
            if name.startswith(prefix) and not _is_own_file(name, own) \
                    and os.path.isfile(os.path.join(path, name)):
                found.add(stem)
    return sorted(found)


# ---------------------------------------------------------------------------
# 新しい主人公を始めたときの退避
# ---------------------------------------------------------------------------
#: 退避した控えを置く `state/` 直下のフォルダ。`<世界>/<日時>/<元の相対パス>` の形で置く。
RETIRED_DIRNAME = "_retired"

#: 世界名だけの控えの拡張子（`<世界>` の後ろ）。`retire_world` はこの形のファイルだけを世界のものと読む。
#: `"<世界>." で始まる名前` と広く取ると、`A` の世界を始めたときに `A.b` の世界のファイルまで退避する。
WORLD_SUFFIXES = (".json", ".jsonl", ".cast.json", ".reroll.json")

#: ローダのモジュールが持つ、セーブと同じ寿命の控えのフォルダ。
LOADER_SAVE_DIRS = ("abilities", "absences", "bonds", "choices", "crimes", "modfacility", "modnpc", "prices", "showdowns")

#: `mod.json` の `"state_lifetime"` で `"save"` と宣言されたフォルダの台帳を置く `sys` の属性。
_SAVE_DIRS_ATTR = "_instantale_state_save_dirs"


def declare_save_dirs(dirs) -> list:
    """セーブと同じ寿命の控えのフォルダ（`state/` からの相対。`/` 区切り）を据える。据えた並びを返す。

    ローダが注入のたびに全 MOD の `mod.json` から集めて呼ぶ（`"state_lifetime"`。TECH.md §3.11）。
    ローダのモジュールの分（`LOADER_SAVE_DIRS`）は常に足す。
    """
    found = set(LOADER_SAVE_DIRS)
    for rel in dirs or ():
        if isinstance(rel, str) and rel.strip("/"):
            found.add(rel.strip("/"))
    rows = sorted(found)
    setattr(sys, _SAVE_DIRS_ATTR, rows)
    return rows


def save_dirs() -> list:
    """セーブと同じ寿命の控えのフォルダ。`declare_save_dirs` がまだならローダの分だけ。"""
    found = getattr(sys, _SAVE_DIRS_ATTR, None)
    return list(found) if isinstance(found, list) else sorted(LOADER_SAVE_DIRS)


def world_of_key(key):
    """鍵（世界名か周回の鍵）の世界名。"""
    return str(key).partition(PLAYTHROUGH_SEP)[0]


def key_in_world(key, world) -> bool:
    """鍵がその世界のものか（世界名だけの鍵と、その世界の周回の鍵）。

    1つのファイルの中に鍵ごとの控えを持つ MOD（`301_` / `307_`）が、新しい主人公を始めたときに
    その世界の分を捨てるのに使う。
    """
    return isinstance(key, str) and isinstance(world, str) and bool(world) \
        and world_of_key(key) == world


def retired_playthroughs(state_dir, world) -> list:
    """その世界で退避した前の周回（`_retired/<世界>/<日時>`）。無ければ空。"""
    if not state_dir or not isinstance(world, str) or not world:
        return []
    root = os.path.join(state_dir, RETIRED_DIRNAME, world_filename(world, ""))
    try:
        stamps = os.listdir(root)
    except OSError:
        return []
    return sorted("{}/{}/{}".format(RETIRED_DIRNAME, world_filename(world, ""), stamp)
                  for stamp in stamps if os.path.isdir(os.path.join(root, stamp)))


def _world_files(folder, world, with_world_only):
    """フォルダの中の、その世界の控えのファイル名。

    周回の鍵のファイル（`<世界>×…`。副ファイルも含む）は常に、世界名だけのファイル
    （`<世界>` ＋ `WORLD_SUFFIXES`）は `with_world_only` のときだけ。
    """
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    prefix = _playthrough_prefix(world)
    stem = world_filename(world, "")
    plain = {stem + suffix for suffix in WORLD_SUFFIXES} if with_world_only else set()
    return sorted(name for name in names
                  if (name.startswith(prefix) or name in plain)
                  and os.path.isfile(os.path.join(folder, name)))


def playthrough_files(folder, world) -> list:
    """フォルダの中の、その世界の控えのファイル名（周回の鍵の分と、世界名だけの分）。無ければ空。

    ほかの周回の控えを読む MOD（`326_`）が使う。退避した周回のフォルダは `retired_playthroughs` が返す。
    """
    return _world_files(folder, world, True)


def retire_world(state_dir, world, *, dirs=None, write=None, now=None) -> list:
    """その世界の前の周回の控えを `state/_retired/<世界>/<日時>/` へ移す。移した相対パスを返す。

    ゲームのセーブは世界に1つで、新しい主人公を始めるとゲームはセーブを骨格から組み直す
    （GAME.md §2.32）。この時点で、その世界の周回の控えはどれも中身のセーブを失っている。
    主人公の名前を問わず移すので、同じ名前で作り直した主人公にも前の周回は渡らない。

    移すもの:
      - どのフォルダでも、周回の鍵のファイル（`<世界>×<主人公>…`）
      - セーブと同じ寿命と宣言されたフォルダ（`dirs`。省けば `save_dirs()`）の、世界名だけのファイル

    消さずに移す（ゲームの `backups\\` から前の主人公を戻したときに、手で戻せるように）。
    移した後は、このプロセスの控え（`WorldStore`）のキャッシュを全部捨てる。
    捨てないと、前の周回の中身を覚えた控えが次の `save` でファイルを作り直す。
    1つのファイルの中に世界ごとの控えを持つ MOD と、控えをメモリに別に持つ MOD は、
    ローダの窓口 `loads.NEW_GAME` の `before` で自分の分を捨てる（TECH.md §5.4）。
    """
    if not state_dir or not isinstance(world, str) or not world.strip() or world == UNKNOWN_WORLD:
        return []
    declared = set(save_dirs() if dirs is None else dirs)
    targets = []
    try:
        folders = sorted(os.listdir(state_dir))
    except OSError:
        folders = []
    for folder in folders:
        if folder == RETIRED_DIRNAME or not os.path.isdir(os.path.join(state_dir, folder)):
            continue
        for name in _world_files(os.path.join(state_dir, folder), world, folder in declared):
            targets.append(folder + "/" + name)
    # 入れ子のフォルダ（`musics/place` の形）の宣言は、上の1段目の走査に入らない。
    for rel in sorted(declared):
        if "/" not in rel:
            continue
        folder = os.path.join(state_dir, *rel.split("/"))
        for name in _world_files(folder, world, True):
            if rel + "/" + name not in targets:
                targets.append(rel + "/" + name)
    if not targets:
        return []
    stamp = now or time.strftime("%Y%m%d-%H%M%S")
    root = os.path.join(state_dir, RETIRED_DIRNAME, world_filename(world, ""), stamp)
    serial = 1
    while os.path.exists(root):
        serial += 1
        root = os.path.join(state_dir, RETIRED_DIRNAME, world_filename(world, ""),
                            "{}-{}".format(stamp, serial))
    moved = []
    for rel in targets:
        source = os.path.join(state_dir, *rel.split("/"))
        dest = os.path.join(root, *rel.split("/"))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(source, dest)
            moved.append(rel)
        except OSError as exc:
            if write is not None:
                write("WARN state: 前の周回の控えを退避できなかった: {} ({})".format(rel, exc))
    # 同じフォルダに拡張子の違う控えを持つ MOD もあるので、フォルダごとの台帳だけでは足りない。
    for store in {id(one): one for one in list(_owners().values()) + list(_stores().values())}.values():
        if _is_store(store):
            try:
                store.forget()
                # 世界名だけの控えを移したかの印も捨てる（退避の後にもう一度確かめる）。
                adopted = store.__dict__.get("_adopted")
                if isinstance(adopted, set):
                    adopted.clear()
            except Exception:
                pass
    if moved and write is not None:
        write("state: 新しい主人公を始めたので、世界 {!r} の前の周回の控え {} 件を {} へ退避した".format(
            world, len(moved), os.path.relpath(root, state_dir).replace(os.sep, "/")))
    return moved


def retire_entries(state_dir, world, name, payload, *, write=None, now=None):
    """1つのファイルの中から捨てる、その世界の前の周回の分を `_retired/<世界>/<日時>/<name>` に書き残す。

    `retire_world` はファイルごと移すので、全周回ぶんを1つのファイルに持つ MOD（`301_` / `307_`）の
    中の鍵には届かない。その MOD が `loads.NEW_GAME` の `before` で自分の分を捨てるとき、消す代わりにここへ残す。
    同じ秒の退避は同じフォルダに入れる（`retire_world` が先に作っていればそこへ）。書いた場所を返す。書けなければ None。
    """
    if not state_dir or not isinstance(world, str) or not world or not name:
        return None
    stamp = now or time.strftime("%Y%m%d-%H%M%S")
    root = os.path.join(state_dir, RETIRED_DIRNAME, world_filename(world, ""), stamp)
    path = os.path.join(root, *str(name).replace("\\", "/").split("/"))
    serial = 1
    base, ext = os.path.splitext(path)
    while os.path.exists(path):
        serial += 1
        path = "{}-{}{}".format(base, serial, ext)
    # 書き方は `write_json` の1か所（隣に書いて差し替える）。このモジュールは他のローダのモジュールを
    # import しないので、関数の中で引く（`drift` と同じ）。`report` は書けなかったときの例外の中で呼ばれる。
    from . import write_json
    failed = []
    if not write_json(path, payload, indent=1, report=lambda _text: failed.append(sys.exc_info()[1])):
        if write is not None:
            write("WARN state: 前の周回の分を退避できなかった: {} ({})".format(
                name, failed[-1] if failed else "unknown"))
        return None
    return path


def _clean(key: str) -> str:
    """使える文字だけにした語幹。**この時点ではまだ一意ではない。**

      1. 前後の空白を落とす
      2. 使えない文字を `_` に置き換える
      3. 末尾の `.` と空白を落とす ― **Windows が黙って切る**ので、
         残すと書いた先と読む先がずれる
      4. 空・`"."`・`".."` は `"_"` に倒す（どれもファイル名にできない）
      5. 長すぎれば切り、切った結果また末尾が `.` になったら落とす
      6. 予約デバイス名なら `_` を前に付ける（`CON` → `_CON`）。
         見るのは最初の `.` より前（後ろの空白を落とす）。Windows は拡張子が付いても
         予約名として扱うので、`CON.foo` から `CON.foo.json` は作れない
    """
    name = _UNSAFE.sub("_", key.strip()).rstrip(_TRAILING)
    if not name or name in (".", ".."):
        name = UNKNOWN_WORLD
    if len(name) > MAX_STEM:
        name = name[:MAX_STEM].rstrip(_TRAILING) or UNKNOWN_WORLD
    if name.split(".", 1)[0].rstrip(" ").upper() in RESERVED:
        name = "_" + name
    return name


def _digest(key: str) -> str:
    """鍵そのものから作る短い印。**同じ鍵からは必ず同じ値**（`hash()` は使わない
    ― プロセスごとに変わるので、次に起動したとき同じファイルを指せない）。"""
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def world_filename(key, suffix: str = ".json") -> str:
    """世界の鍵から `state/<MOD>/` 配下のファイル名を作る。

    **同じ鍵からは必ず同じ名前が出る。**
    複数の MOD が同じファイルを指すため（`301_` が `311_` の
    `npc_profiles/<世界>.json` を読む）。
    ここが揺れると「読めない」＝相手のデータが無いことになる。

    **違う鍵からは必ず違う名前が出る。**
    使える文字に均すだけだと単射でなく、
    別の世界の控えを自分のものとして読む事故が起きる:

        "a/b" と "a\\b"          どちらも "a_b"
        "CON" と "_CON"          予約名を避けるために付けた印が実在の名前と衝突
        120文字を超える2つの世界  先頭が同じなら切り詰め後は同じ

    そこで**均した結果が元の鍵と違うときだけ**、
    鍵そのものから作った短い印を後ろに付ける（`灰の街_東.json` はそのまま、
    `a/b` は `a_b-3f2a91c4.json`）。
    普通の世界名（使えない文字が無く、短く、予約名でない）は**印が付かない**ので、
    置き場所を分ける前から遊んでいる人のファイルもそのまま引ける。

    印が付く側は**一度だけ空から始まる**。
    別の世界の記憶を自分のものとして読むより、
    巻き戻るほうがよい（`ctx._adopt_from_out` と同じ判断）。

    **印の形をした鍵は分けていない。**
    均す必要が無い鍵には印を付けないので、最初から印の形をした世界名は、
    印を付けた別の鍵と重なりうる:

        world_filename("a/b")            -> a_b-3ec69c85.json
        world_filename("a_b-3ec69c85")   -> a_b-3ec69c85.json   同じ

    直すなら「印の形に見える鍵にも印を付ける」ことになるが、
    そうすると **普通の名前にも印が付く場合が増え**（`-` と16進8桁で終わる世界名はありえる）、
    置き場所を分ける前のファイルを引けなくなる側の損が大きい。
    上の衝突は**この関数の出力をそのまま世界名にする**という、
    故意でしか起こせない操作でしか作れない。
    割に合わないので直さず、ここに書いておく。

    > `301_` の `quest_clients.json` はこの心配が無い。
    > あちらは単一ファイルで、**周回の鍵が中身のキー**になっている
    > （`data[playthrough_key(app)]`）。
    > 世界ごとにファイルを分ける形（`311_` / `312_` / `122_`）だけが、
    > 名前の一意性に頼っている。
    """
    key = key if isinstance(key, str) else ""
    stem = _clean(key)
    if stem != key:
        # 均した時点で別の鍵と重なりうる。
        # 元に戻せる印を足して分ける。
        room = MAX_STEM - 9         # "-" + 8桁ぶんを空ける
        stem = "{}-{}".format(stem[:room].rstrip(_TRAILING) or UNKNOWN_WORLD,
                              _digest(key))
    return stem + suffix


# ---------------------------------------------------------------------------
# 世界ごとに1つの JSON を持つ控え
# ---------------------------------------------------------------------------

class WorldStore(object):
    """`state/<フォルダ>/<世界>.json` を世界ごとに1つ持つ控え。

    上の `world_key` / `world_filename` が「どのファイルか」だけを決めるのに対し、
    こちらは**その出し入れ**を持つ。
    `path_for` → `ctx.read_json` → キャッシュ → `ctx.write_json` の4行は、
    9本の MOD（`300_` / `311_` / `312_` / `316_` / `317_` / `318_` / `321_` /
    `403_` / `404_`）に写されていた。

    写した先で既にずれていた。
    フォルダを作るものと作らないもの、錠を持つものと持たないもの、
    読めなかったときに `{}` へ倒すものと `None` を返すもの。
    どれも「そう書いてあるから」以上の理由が無い枝分かれで、
    **他の MOD の控えを読む側**（`404_` が `311_` を読む）が
    相手の切られている `state/` に空のフォルダを作る、という実害も出ていた。

    ```python
    from instantale_modloader import state

    def apply(ctx):
        store = state.WorldStore(ctx, "npc_profiles", write=write)

        key, bucket = store.of(app)         # いま居る世界の控え
        bucket[npc_id] = record
        store.save(key)                     # 書く（並びは order= が決める）
    ```

    | 引数 | |
    |---|---|
    | `dirname` | `state/` 直下のフォルダ名。**MOD 専用の名前にする** |
    | `suffix` | ファイルの拡張子（既定 `".json"`）。`121_` の引き直しの頼みのような別系統に使う |
    | `own` | 自分の控えか。`False` は**他の MOD の控えを読むだけ**の意味で、フォルダを作らず、`save()` は拒む |
    | `default` | 読めなかった／初回のときに返す形を作るもの（既定 `dict`）。**毎回呼ぶ**ので、`{}` ではなく `dict` を渡す |
    | `normalize` | 読んだ直後に1度だけ通す。`(控え, 直したか)` を返し、直っていれば書き戻す（古い形の移行用） |
    | `order` | 書く直前に1度だけ通す。並びを固定した控えを返す（`state/` の差分を読めるようにするため） |
    | `write` | MOD 自身のログ関数。書けなかったときに1行出す。無くてよい |

    錠（`self.lock`）は `RLock` で、**呼び側が跨いで持てる**ように公開してある。
    「読んで、書き換えて、書く」を1つの錠の中で行いたい MOD（`311_` / `317_` /
    `318_` / `321_` / `403_`）がそうしている。
    `load` / `save` は自分でも同じ錠を取るので、外から掛けても二重にならない。

    **このクラスは `apply()` の外に置くこと。**
    `apply()` は1プロセスで何度も呼ばれる（TECH.md §3.6）ので、
    中で作ると注入し直すたびにキャッシュと錠が別物になり、
    前の世代のスレッドが書いた内容が見えなくなる。
    """

    def __init__(self, ctx, dirname, *, suffix=".json", own=True,
                 default=dict, normalize=None, order=None, write=None):
        self.ctx = ctx
        self.dirname = dirname
        self.suffix = suffix
        if suffix:
            _side_suffixes().add(suffix)
        self.own = own
        self.default = default
        self.normalize = normalize
        self.order = order
        self.write = write
        self.lock = threading.RLock()
        #: 世界の鍵 -> 控え。読んだものをそのまま持つ（呼び側が書き換えてよい）。
        self._buckets = {}
        #: 世界の鍵 -> 最後に読んだときの (mtime_ns, size)。`load(fresh=True)` 用。
        self._stamps = {}
        #: 書き込みを保留している鍵 -> `save` が書くはずだった中身の写し。まだ `save` が無ければ None（`hold`）。
        self._held = {}
        if own:
            _owners()[dirname] = self
            _stores()[(dirname, suffix)] = self

    # -- 場所 ---------------------------------------------------------------

    def path(self, key) -> str:
        """世界の鍵からファイルの場所。

        自分の控え（`own=True`）は `ctx.state_path()` を通すのでフォルダが出来る。
        他の MOD の控え（`own=False`）は組み立てるだけで、**フォルダを作らない**
        （相手を切っている人の `state/` に、使われない空のフォルダを置かないため。
        TECH.md §3.11）。
        """
        name = world_filename(key, self.suffix)
        if self.own:
            return self.ctx.state_path(self.dirname, name)
        return os.path.join(self.ctx.state_dir, self.dirname, name)

    def dir_path(self) -> str:
        """フォルダそのもの。**作らない**（数えるだけの用）。"""
        return os.path.join(self.ctx.state_dir, self.dirname)

    def worlds(self) -> list:
        """フォルダに在る世界の名前（＝ファイル名から拡張子を落としたもの）。

        診断用。控えが空だったときに「他の世界のファイルは在るのか」を見る
        （`311_` が世界名の書き換えに気付くのに使っている）。
        """
        try:
            names = os.listdir(self.dir_path())
        except OSError:
            return []
        cut = len(self.suffix)
        return sorted(name[:-cut] for name in names
                      if name.endswith(self.suffix)
                      and os.path.isfile(os.path.join(self.dir_path(), name)))

    # -- 世代 ---------------------------------------------------------------

    def rebind(self, ctx, write=None) -> "WorldStore":
        """注入し直した世代の `ctx` へ繋ぎ替える。自分自身を返す。

        キャッシュを世代をまたいで持ちたい MOD は、この控えを `sys` の属性など
        プロセス側に置き、`apply()` のたびにこれを呼ぶ（TECH.md §3.5）:

        ```python
        store = getattr(sys, STORE_ATTR, None)
        if not isinstance(store, dict):
            store = {"worlds": state.WorldStore(ctx, STATE_DIRNAME)}
            setattr(sys, STORE_ATTR, store)
        worlds = store["worlds"].rebind(ctx, write)
        ```

        使っているのは場所（`state_path` / `state_dir`）と JSON の出し入れだけで、
        どれも世代で変わらない。それでも繋ぎ替えるのは、
        **前の世代の `ctx` を掴んだままにしない**ため
        （`write` は `ctx.logger()` が作る閉包で、打ち切りの数はその中にある）。

        差し替えは錠の中で行う。
        `load` / `save` は1回の呼び出しの中で `self.ctx` を2度読む
        （`path()` と `read_json` / `write_json`）ので、錠の外で差し替えると
        **1回の読み書きが旧世代と新世代の `ctx` に跨がりうる**。
        今はどちらも同じ場所を返すので結果は変わらないが、
        `ctx` に世代で変わるものが増えた日に、それを見つける手立てが無い。
        待たされる心配は要らない。錠を跨いで持つ MOD はどれも
        「読んで、書き換えて、書く」の数行しか抱えていない。
        """
        with self.lock:
            self.ctx = ctx
            if write is not None:
                self.write = write
        return self

    # -- 読み ---------------------------------------------------------------

    def load(self, key, *, fresh=False):
        """1世界ぶんの控え。一度読んだら覚えておく。

        返すのはキャッシュそのものなので、**書き換えたら `save()` を呼ぶこと**。

        読み直さないのは、注入のフックが会話1手のうちに何度も走るため
        （そのたびに読むと1ターンでディスクを何度も叩く）。
        自分しか書かない控えでは、書いた内容をそのまま持てば足りる。

        `fresh=True` は**他の MOD が書く控え**を読むとき用。
        更新時刻とサイズが変わっていれば読み直す（`403_` が `311_` の控えを
        こうして見ている）。動いていない間まで読み直すことはない。
        """
        if not self.own:
            held = _held_by_owner(self.dirname, self.suffix, key)
            if held is not None:
                return held             # 持ち主が書き込みを保留している。ファイルは戻す前の中身のまま
        with self.lock:
            if fresh:
                try:
                    got = os.stat(self.path(key))
                    stamp = (got.st_mtime_ns, got.st_size)
                except OSError:
                    # まだ相手が書いていない。控えると、後から出来たときに読めない。
                    stamp = None
                if stamp is None or self._stamps.get(key) != stamp:
                    self._buckets.pop(key, None)
                    self._stamps[key] = stamp
            bucket = self._buckets.get(key)
            if bucket is not None:
                return bucket
            # 「無い（初回）」と「在るのに読めない（ロック・破損）」を同じ形へ
            # 倒さない。後者を黙って倒すと、次の `save` が空に近い正本を無傷で
            # 作る。記録だけは必ず残す（`ctx.read_json`）。
            data = self.ctx.read_json(self.path(key), None)
            # `default` は**毎回呼ぶ**約束なので、型を見るためにもう1度呼ばない
            # （呼ぶ側は `dict` のような作り直すものを渡してくる）。
            blank = self.default()
            bucket = data if isinstance(data, type(blank)) else blank
            if self.normalize is not None:
                bucket, changed = self.normalize(bucket)
                if changed and self.own:
                    # 直した形は1度だけ書き戻す。**自分の控えだけ**。
                    self.ctx.write_json(self.path(key), bucket)
            self._buckets[key] = bucket
            return bucket

    def of(self, app, *, fresh=False):
        """いま居る世界の `(鍵, 控え)`。鍵は保存のときに要るので一緒に返す。"""
        key = world_key(app)
        return key, self.load(key, fresh=fresh)

    def cached(self, key):
        """読み込みを起こさずにキャッシュだけ見る。無ければ `None`。"""
        with self.lock:
            return self._buckets.get(key)

    # -- 周回 ---------------------------------------------------------------

    def playthrough(self, app=None, save_data_dict=None) -> str:
        """いまの周回の鍵（世界×主人公）を返す。世界名だけの控えが残っていれば先に移す。

        控えを世界名から周回の鍵へ切り替えた MOD が、鍵を引くたびに呼ぶ:

        ```python
        key = worlds.playthrough(app)                   # ふだん
        key = worlds.playthrough(app, save_data_dict)   # World.__init__ の中
        bucket = worlds.load(key)
        ```

        `World.__init__` の中では `app` の辞書も `player` もまだ前の周回を指していることが
        あるので、引数のセーブを渡す（`playthrough_key` と同じ注意）。
        移し方は `adopt` を見ること。
        """
        key = world = None
        if save_data_dict is not None:
            key = playthrough_key_of_dict(save_data_dict, None)
            world = world_key_of_dict(save_data_dict, None)
        if key is None:
            key = playthrough_key(app)
            world = world_key(app)
        self.adopt(key, world)
        return key

    def adopt(self, key, old_key) -> bool:
        """`old_key`（世界名だけ）の控えを、周回の鍵 `key` へ丸ごと移す。移したかを返す。

        周回の鍵へ切り替える前のファイルは、見つかった時点で遊んでいる主人公のものとみなす
        。ただし、その世界に別の主人公の周回の控えが在れば移さない
        （モジュールの `other_playthroughs`）。持ち主が移し損ねても空から始まるだけで、
        他の主人公の遊びの続きを渡すより損が小さい（`world_filename` と同じ判断）。
        移すのは `key` のファイルがまだ無く、`old_key` のファイルに中身があるときだけ。
        移したら `old_key` のファイルは消す。残すと、同じ世界で作り直した次の主人公にもう一度渡る。
        主人公の名が読めず `key` が世界名のままのときと、世界名が読めないときは何もしない。
        1つの鍵につき確かめるのはプロセスで1度だけ（鍵を引くたびにディスクを叩かない）。
        ただし「確かめた」とするのは、`key` の控えが在る（もう移す機会が無い）か、`old_key` の控えを
        見つけて移しにかかったときだけ。どちらも無い間は次の呼び出しでまた見る
        （前は最初の1回で印を付け、後から現れた世界名だけの控えを二度と移さなかった）。
        """
        if not self.own or not key or not old_key or key == old_key \
                or UNKNOWN_WORLD in (key, old_key):
            return False
        # 別の世界の世界名だけの控えは移さない（新しい主人公を始めている最中は、鍵が新しい世界、
        # `world_key(app)` がまだ前の世界を指すことがある。`playthrough_key` の説明）。
        if world_of_key(key) != old_key:
            return False
        with self.lock:
            # 前の版のローダが作った控えは `sys` に残っていて、この欄を持たない。
            checked = self.__dict__.setdefault("_adopted", set())
            if key in checked:
                return False
            if self._buckets.get(key) or os.path.exists(self.path(key)):
                checked.add(key)
                return False
            old_path = self.path(old_key)
            if not os.path.isfile(old_path):
                return False
            checked.add(key)
            bucket = self.load(old_key)
            if not bucket:
                return False
            others = other_playthroughs(self.ctx.state_dir, key)
            if others:
                if self.write is not None:
                    self.write("世界名だけの控え {!r} は、別の主人公の周回（{}）が在る世界のものなので {!r} へ移さなかった".format(
                        old_key, ", ".join(others), key))
                return False
            if not self.save(key, bucket):
                self._buckets.pop(key, None)
                return False
            try:
                os.remove(old_path)
            except OSError:
                # 消せなかったら移した側を取り下げる。両方に残すと次の主人公にも渡る。
                self._buckets.pop(key, None)
                try:
                    os.remove(self.path(key))
                except OSError:
                    pass
                if self.write is not None:
                    self.write("世界名だけの控えを消せないので移さなかった: {}".format(old_path))
                return False
            self.forget(old_key)
            if self.write is not None:
                self.write("世界名だけの控え {!r} を周回 {!r} へ移した".format(old_key, key))
            return True

    # -- 書き ---------------------------------------------------------------

    def save(self, key, bucket=None) -> bool:
        """1世界ぶんを書き出す。書けたかを返す（**例外にしない**）。

        `bucket` を省くとキャッシュにあるものを書く。
        渡した場合はそれをキャッシュにも据える。

        落ちても壊れない書き方（隣に書いてから差し替える）は `ctx.write_json()`
        に寄せてある。ここが素の `open(path, "w")` だと、書いている途中で落ちた
        瞬間に控えが壊れ、次の `load` がそれを黙って空に倒し、
        **消えたことに気付けないまま**次の更新で1件だけが書かれる。
        """
        if not self.own:
            raise ValueError(
                "WorldStore(own=False) is for reading another mod's data; "
                "{} must not be written from here".format(self.dirname))
        with self.lock:
            if bucket is None:
                bucket = self._buckets.get(key)
                if bucket is None:
                    bucket = self.default()
            self._buckets[key] = bucket
            data = self.order(bucket) if self.order is not None else bucket
            if key in self._held:
                self._held[key] = copy.deepcopy(data)
                return True
            return self._write_file(key, data)

    def _write_file(self, key, data) -> bool:
        if self.ctx.write_json(self.path(key), data):
            return True
        if self.write is not None:
            self.write("控えを書けなかった: {}".format(self.path(key)))
        return False

    def hold(self, key) -> None:
        """次にゲームの保存が通るまで、`save` をファイルへ書かずにメモリに留める。

        前のセーブを読んで後の日付の記録を外す MOD が、外した中身を `save` する前に呼ぶ。
        すぐ書くと、保存しないまま元のセーブに戻したときに、外した記録が戻らない。
        書くのは `write_held`（ローダの窓口 `saving` が呼ぶ）。`forget` で保留ごと捨てるので、
        呼ぶ MOD はロードのたびに `forget` する。
        保留の間も、ほかの MOD の `own=False` の控えからは外した後の中身が読める。
        """
        with self.lock:
            self._held.setdefault(key, None)

    def write_held(self, key) -> bool:
        """保留していた中身をファイルへ書き、保留を解く。書いたかを返す。書けなければ保留のまま残す。"""
        with self.lock:
            if key not in self._held:
                return False
            data = self._held[key]
            if data is not None and not self._write_file(key, data):
                return False
            del self._held[key]
            return data is not None

    def forget(self, key=None) -> None:
        """キャッシュと、保留している書き込み（`hold`）を捨てる。次の `load` で読み直す。

        世界を跨いだとき（ロード）と、検査でファイルを直接置き換えたときに使う。
        **ファイルは消さない。**
        """
        with self.lock:
            if key is None:
                self._buckets.clear()
                self._stamps.clear()
                self._held.clear()
            else:
                self._buckets.pop(key, None)
                self._stamps.pop(key, None)
                self._held.pop(key, None)


#: 自分の控え（`own=True`）の `WorldStore` をフォルダ名で引く台帳を置く `sys` の属性。
#: ローダは注入のたびに読み直される（TECH.md §3.5）ので、モジュール変数では世代をまたげない。
_OWNERS_ATTR = "_instantale_state_owners"


def _owners() -> dict:
    found = getattr(sys, _OWNERS_ATTR, None)
    if not isinstance(found, dict):
        found = {}
        setattr(sys, _OWNERS_ATTR, found)
    return found


#: 自分の控えの全部を `(フォルダ名, 拡張子)` で引く台帳を置く `sys` の属性。退避のときに記憶を捨てる相手を数える。
_STORES_ATTR = "_instantale_state_stores"


def _stores() -> dict:
    found = getattr(sys, _STORES_ATTR, None)
    if not isinstance(found, dict):
        found = {}
        setattr(sys, _STORES_ATTR, found)
    return found


def owner_of(dirname):
    """そのフォルダを持つ MOD が、このプロセスで作った `WorldStore`。無ければ None。

    他の MOD の控えへ**書き足す**側が使う（`323_` が `311_` / `403_` の控えへ記憶を写す）。
    ファイルを直に書くと相手の覚えている控え（`load` のキャッシュ）には載らず、
    相手が次に `save` したときに消える。相手の `WorldStore` を通せば錠もキャッシュも同じになる:

        owner = state.owner_of("npc_profiles")
        if owner is not None:
            with owner.lock:
                owner.load(key)[npc_id] = record
                owner.save(key)

    None のときは相手がこのプロセスで控えを持っていないので、ファイルを直に書いてよい。
    型は `isinstance` で見ない（`_is_store`。相手は前の世代に作った控えを `sys` に置いて使い続ける）。
    """
    found = _owners().get(dirname)
    return found if _is_store(found) else None


def _held_by_owner(dirname, suffix, key):
    """持ち主が書き込みを保留している中身の写し（`WorldStore.hold`）。無ければ None。

    持ち主の錠は取らない（読む側が自分の錠を持ったまま来る）。写しは差し替えるだけで書き換えない。
    """
    return getattr(_stores().get((dirname, suffix)), "_held", {}).get(key)


def write_held(app) -> list:
    """いまの周回の、保留している書き込みを全部ファイルへ書く。書いたフォルダ名を返す（窓口 `saving` が呼ぶ）。"""
    waiting = [store for store in list(_stores().values()) if getattr(store, "_held", None)]
    if not waiting:
        return []
    key = playthrough_key(app)
    return [store.dirname for store in waiting if store.write_held(key)]


def jsonable(value) -> bool:
    """控えに入れてよい値か。JSON に落ちるものだけ（実行時のオブジェクトは控えない）。

    `items` / `modnpc` / `modfacility` に同じ本体が写されていた。
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return True
    if isinstance(value, (list, tuple)):
        return all(jsonable(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and jsonable(v) for k, v in value.items())
    return False


def ordered(record, keys) -> dict:
    """控えの1件を決まった鍵の順に並べた写し。辞書でなければ `{}`。

    `keys` の順に、`record` に在る鍵だけを並べる（無い鍵は足さない）。
    `keys` に無い鍵は捨てずに、元の順のまま後ろへ回す（後の版で足した欄を古い版の並びで消さない）。
    書く前に並びを固定するのは、`state/` の差分を読めるようにするため（`WorldStore` の `order=`）。

    `311_` / `317_` / `321_` / `324_` / `325_` / `330_` / `331_` に写されていた。揃えたのは `311_` の
    `ordered_record`。`354_` の `rival`（無い鍵を None で足す）や、知らない鍵を捨てる写し
    （`338_` の `order_event`・`349_` の雇い主）とは答えが違う。
    中の値は写さない（同じ物を指す）。
    """
    if not isinstance(record, dict):
        return {}
    out = {key: record[key] for key in keys if key in record}
    for key, value in record.items():
        if key not in out:
            out[key] = value
    return out


#: `process_store` が写してから置く入れ物の型（`copy.copy` で別物にする）。
#: これ以外（錠・`threading.local`・乱数・自作の物・数・文字列）はそのまま置く。
_CONTAINERS = (dict, list, set, bytearray, collections.deque,
               weakref.WeakSet, weakref.WeakKeyDictionary, weakref.WeakValueDictionary)


def _fresh(value):
    """既定値を入れ物に置くときの値。入れ物なら浅い写し、それ以外はそのもの。"""
    if isinstance(value, _CONTAINERS):
        return copy.copy(value)
    return value


def _same_kind(found, blank) -> bool:
    """`found` を `blank` と同じ種類の値として持ち続けてよいか（`process_store` の型の確かめ）。

    `isinstance` で見て、通らなくてもクラスのモジュール名と名前が同じなら同じ種類とみなす。
    手で注入し直すとローダのモジュールも MOD のモジュールも読み直され、前の世代が置いた
    `WorldStore` などは別のクラスの実体になる（`SysWorldStore.bind` の説明）。
    `isinstance` だけで見ると、注入のたびに作り直して前の世代のキャッシュと錠から分かれてしまう。
    """
    kind = type(blank)
    if isinstance(found, kind):
        return True
    other = type(found)
    return (getattr(other, "__module__", None) == getattr(kind, "__module__", None)
            and getattr(other, "__qualname__", None) == getattr(kind, "__qualname__", None))


def process_store(attr, defaults) -> dict:
    """`sys` の属性 `attr` に置いた、プロセスに1つの入れ物（辞書）を返す。無ければ作って置く。

    注入し直しをまたいで数や控えを持ちたい MOD が使う（TECH.md §3.5）:

        store = state.process_store(STORE_ATTR, {"logged": 0, "seen": set(), "lock": threading.Lock()})

    * 無いか辞書でなければ、`defaults` の写しで作って置く
    * 在れば、足りない鍵と型の変わった鍵だけを `defaults` の値で埋める。ほかの鍵（数・控え）は残す

    前の版の MOD が置いた入れ物を、型を見ずに握ると壊れる（旗から集合に変えた鍵に
    `label not in False` で TypeError。`129_` が実際に踏んだ）ので、`129_` の手順をそのまま共通にした。
    `isinstance(store, dict)` だけを見て `setdefault` する写し（`338_` / `410_` / `411_` など）より厳しい。

    型の確かめの決まり:

    * 既定値が None の鍵は、無いときだけ埋める（型を見ると毎回 None に戻ってしまう）
    * `bool` は `int` の子なので、既定値が `0` の鍵に `True` が入っていても残る（`isinstance` の答えのまま）
    * クラスのモジュール名と名前が同じなら、注入し直しで別物になったクラスの実体も残す（`_same_kind`）

    入れ物の既定値（dict・list・set・deque・弱参照の入れ物）は `copy.copy` で写してから置くので、
    `defaults` をモジュールの定数にしても共有されない（写しは浅いので、入れ子の中身は共有される）。
    錠・`threading.local`・`random.Random` などはそのまま置く。
    呼ぶたびに `defaults` を書く形（上の例）なら、そのたびに新しい物が作られる。
    """
    store = getattr(sys, attr, None)
    if not isinstance(store, dict):
        store = {name: _fresh(blank) for name, blank in defaults.items()}
        setattr(sys, attr, store)
        return store
    for name, blank in defaults.items():
        if name not in store:
            store[name] = _fresh(blank)
        elif blank is not None and not _same_kind(store[name], blank):
            store[name] = _fresh(blank)
    return store


def _process_value(attr, kind=list):
    """`sys` の属性 `attr` に置いた、プロセスに1つの入れ物（`kind` の実体）を返す。無いか型が違えば `kind()` で作って置く。

    ローダの内部用。辞書でない入れ物（`patch` の剥がしの記録の list・`on_ready` の印の set・
    `equipment` の貸しの list）のためのもので、辞書は `process_store` を使う。
    このモジュールは他のローダのモジュールを import しない（どこからでも呼べるように）。
    """
    found = getattr(sys, attr, None)
    if not isinstance(found, kind):
        found = kind()
        setattr(sys, attr, found)
    return found


def _is_store(found) -> bool:
    """`WorldStore` の実体か。読み直す前のモジュールの実体も含める（`SysWorldStore.bind`）。"""
    return (found is not None and callable(getattr(found, "rebind", None))
            and callable(getattr(found, "load", None)))


class SysWorldStore(object):
    """ローダのモジュールが持つ、周回（世界×主人公）ごとの控えの繋ぎ方。

    控え（`WorldStore`）は `sys` の属性に置く。注入し直しをまたいで残り、
    ローダのモジュールが作り直されても消えない。
    `modnpc` と `modfacility` に同じ本体が写されていて、違うのは下の3つの名前だけだった:

        store_attr     控えを置く `sys` の属性名
        dirname        `state/` 配下のフォルダ名
        override_attr  建て直しの間だけ立つ「いまの周回の鍵」の `sys` の属性名
                       （`World.__init__` の中では `app.world_dict` も `app.player` も
                       まだ前の周回を指していることがあるので、呼ぶ側が引数から決めて立てる）
    """

    def __init__(self, store_attr, dirname, override_attr, suffix=".json"):
        self.store_attr = store_attr
        self.dirname = dirname
        self.override_attr = override_attr
        #: ファイルの拡張子。同じフォルダに別系統の控えを置くときに替える（`WorldStore` の `suffix`）。
        self.suffix = suffix

    def bind(self, ctx, write=None) -> WorldStore:
        """控えを今の世代の `ctx` に繋ぐ（`install` が毎回呼ぶ）。

        控えの型は `isinstance` で見ない。手で注入し直すとこのモジュールが読み直され、
        前の世代が置いた控えは**古い** `WorldStore` の実体なので、必ず偽になる
        （キャッシュと錠が作り直され、古い世代のコードの `store()` は None を返す）。
        """
        found = getattr(sys, self.store_attr, None)
        if _is_store(found):
            return found.rebind(ctx, write)
        found = WorldStore(ctx, self.dirname, suffix=self.suffix, write=write)
        setattr(sys, self.store_attr, found)
        return found

    def store(self):
        """控え。`bind` がまだなら None（控えずに動く）。"""
        found = getattr(sys, self.store_attr, None)
        return found if _is_store(found) else None

    def current_key(self, app):
        """いまの周回の鍵。建て直しの間は立っている鍵を優先する。"""
        override = getattr(sys, self.override_attr, None)
        if isinstance(override, str) and override:
            return override
        return playthrough_key(app) if app is not None else UNKNOWN_WORLD

    def bucket(self, app):
        """`(周回の鍵, 控え)`。控えが無いか周回が分からなければ `(None, None)`。"""
        found = self.store()
        if found is None or app is None:
            return None, None
        key = self.current_key(app)
        if not key or key == UNKNOWN_WORLD:
            return None, None
        return key, found.load(key)


# ---------------------------------------------------------------------------
# ワールド個別の設定（ゲームの中の読み手）
# ---------------------------------------------------------------------------

class WorldSettings(object):
    r"""ワールド個別の設定を、いまの世界のときだけ一括設定に重ねる（ゲームの中の読み手）。

    書く側は設定画面のワールド別の画面（`tools/modtool.py` の `world_settings_main`）で、
    `state\<dirname>\<世界>.json` に一括設定と違う項目だけを書く（TECH.md §3.12.1）。
    これはその控えをゲームの中で読み、一括設定に重ねた値を返す:

        def apply(ctx):
            settings = state.WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=write)

            def enabled(app):
                settings.refresh(app, globals())      # いまの世界の値をモジュールの定数へ。変わったかを返す
                return bool(ENABLED)

    | 引数 | |
    |---|---|
    | `dirname` | `state\` の下のフォルダ名（設定画面の `state_dirname(mod_dir)`。番号を落とした MOD の名前） |
    | `names` | 世界ごとに変えられる設定の名前 |
    | `base` | 一括設定の値の入った辞書（ふつうは `globals()`）。作ったときに `names` の分を写して持つ |
    | `write` | MOD 自身のログ関数。型の合わない値を捨てたときに1度だけ書く。無くてよい |
    | `aliases` | `{旧い名前: 新しい名前}`。旧い名前で書かれた値を新しい名前の値として読む（新しい名前が先） |
    | `check` | `check(name, value, base) -> bool`。既定の型の照合の代わりに使う。真なら値をそのまま使う |
    | `follow_file` | 真（既定）は呼ぶたびにファイルの更新時刻と大きさを見て、変わっていれば読み直す。偽は世界が変わったときだけ読む |

    `base` を作ったときに写すのは、`refresh(app, globals())` が同じ辞書を上書きするため
    （後から読むと、前の世界の個別の値を一括設定と取り違える）。
    ローダは一括設定をモジュールの定数に書いてから `apply()` を呼ぶ（TECH.md §3.8）ので、
    `apply()` の中で作れば写した値が一括設定になる。`apply()` の外（モジュールの直下）では作らない。

    型の照合（既定）:

    * 控えに無い項目と、`null` の項目は一括設定のまま
    * `type(値) is type(一括設定)` なら使う（`bool` は `int` として通さない。設定画面の読み方と同じ）
    * `int` と `float` は入れ替えて受け、一括設定の型に直す。`int` の設定に整数でない `float` は受けない
      （切り捨てると書いた値と違う数で動くため）
    * ほかは一括設定に戻し、`write` があれば1度だけ記録する

    写し（`128_` / `130_` / `314_` / `332_` / `339_` / `345_` / `350_`）との違い:

    * 型: `128_` / `314_` / `332_` / `339_` は `int` と `float` の入れ替えを受けなかった。
      `350_` は受けて型を直さなかった。`130_` / `345_` は項目ごとに `isinstance` を書いていた（`check` で書ける）。
      一括設定が None の項目は、既定の照合ではどの値も通らない（写しと同じ。宣言の型で見る設定画面とは違う）
    * 置き場: `refresh` の `target` に辞書（`globals()`）か関数（`fn(values)`。`130_` の `ui.set_currency`、
      `345_` の暦の辞書）を渡す。その都度引く形（`350_`）は `value(app, name)`
    * 読み直し: `follow_file=True` は `128_` / `314_` / `332_` の形（`(世界, 値)` が変わったときだけ反映）。
      毎回反映していた `339_` も同じ値になる。世界が変わったときだけ読む `130_` / `345_` は `follow_file=False`
    * 控えの器は `sys` に置かず、他の MOD の控えを読むとき（`own=False`）と同じく読むだけにする。
      フォルダを作らず、`owner_of` の台帳にも載らない。
      写しは `isinstance(store, WorldStore)` で `sys` の器を見分けていて、注入し直すと必ず偽になっていた
      （`SysWorldStore.bind` の説明）。読むたびに更新時刻を見るので、器を世代をまたいで持つ利点が無い
    * `app` が None なら一括設定を返す（`ui.find_app()` で探しはしない。要るなら呼ぶ側が渡す）
    """

    def __init__(self, ctx, dirname, names, base, *, write=None, aliases=None, check=None,
                 follow_file=True):
        self.ctx = ctx
        self.dirname = dirname
        self.write = write
        self.aliases = dict(aliases or {})
        self.check = check
        self.follow_file = bool(follow_file)
        names = tuple(names)
        #: 名前 -> 一括設定の値（作ったときの写し）。
        self.base = {name: base[name] for name in names if name in base}
        self.names = tuple(name for name in names if name in self.base)
        missing = [name for name in names if name not in self.base]
        if missing:
            self._note("WARN world settings {}: 一括設定に無い名前は使わない: {}".format(
                dirname, ", ".join(str(name) for name in missing)))
        self.store = WorldStore(ctx, dirname, own=False, default=dict, write=write)
        self.lock = threading.RLock()
        #: `follow_file=False` のときに覚える `(世界, 値)`。
        self._last = None
        #: `refresh` が最後に反映した `(世界, ((名前, 値), ...))`。
        self._signature = None
        #: 型が合わずに捨てた `(世界, 名前, repr(値))`。同じものを何度も書かない。
        self._rejected = set()

    # -- 記録 ---------------------------------------------------------------

    def _note(self, text):
        if self.write is None:
            return
        try:
            self.write(text)
        except Exception:
            pass

    def _log_exc(self, text):
        report = getattr(self.ctx, "log_exc", None)
        if callable(report):
            try:
                report(text)
                return
            except Exception:
                pass
        self._note("WARN " + text)

    # -- 読み ---------------------------------------------------------------

    def world(self, app):
        """いまの世界の鍵（`world_key`）。`app` が None か読めなければ `UNKNOWN_WORLD`。"""
        if app is None:
            return UNKNOWN_WORLD
        try:
            return world_key(app)
        except Exception:
            return UNKNOWN_WORLD

    def record(self, world) -> dict:
        """その世界の控え（一括設定と違う項目だけ）。無い・読めない・世界が分からなければ `{}`。

        返すのは写し（`aliases` を当てたもの）なので、書き換えてもよい。
        """
        if not isinstance(world, str) or not world or world == UNKNOWN_WORLD:
            return {}
        try:
            loaded = self.store.load(world, fresh=True)
        except Exception:
            self._log_exc("world settings {}: cannot read {!r}".format(self.dirname, world))
            return {}
        if not isinstance(loaded, dict):
            return {}
        found = dict(loaded)
        for old, new in self.aliases.items():
            if old in found and new not in found:
                found[new] = found[old]
        return found

    @staticmethod
    def accept(value, base):
        """既定の型の照合。`(使うか, 使う値)`。決まりはクラスの説明の「型の照合」。"""
        if value is None:
            return False, value
        if type(value) is type(base):
            return True, value
        numbers = (int, float)
        if (isinstance(value, numbers) and not isinstance(value, bool)
                and isinstance(base, numbers) and not isinstance(base, bool)):
            if isinstance(base, float):
                return True, float(value)
            # ここに来る値は float（int どうしなら上の型の一致で通っている）。nan と inf は is_integer が偽。
            if value.is_integer():
                return True, int(value)
        return False, value

    def _value(self, world, name, record):
        base = self.base[name]
        if name not in record or record[name] is None:
            return base
        value = record[name]
        if self.check is not None:
            try:
                ok = bool(self.check(name, value, base))
            except Exception:
                self._log_exc("world settings {}: check failed for {}".format(self.dirname, name))
                ok = False
        else:
            ok, value = self.accept(value, base)
        if ok:
            return value
        try:
            seen = (world, name, repr(value))
        except Exception:
            seen = (world, name, type(value).__name__)
        if seen not in self._rejected:
            self._rejected.add(seen)
            self._note("WARN world settings {} {!r}: {} の値 {!r} は使えないので一括設定 {!r} を使う（一括設定の型 {}）".format(
                self.dirname, world, name, value, base, type(base).__name__))
        return base

    def _values_of(self, world) -> dict:
        """その世界の値（全項目）。`follow_file=False` なら同じ世界の2回目からは覚えた値。"""
        with self.lock:
            if not self.follow_file and self._last is not None and self._last[0] == world:
                return dict(self._last[1])
            record = self.record(world)
            values = {name: self._value(world, name, record) for name in self.names}
            self._last = (world, values)
            return dict(values)

    def values(self, app) -> dict:
        """いまの世界の値。`{名前: 値}` で全項目そろう（控えの無い項目は一括設定）。"""
        return self._values_of(self.world(app))

    def value(self, app, name, default=None):
        """いまの世界の1項目。`names` に無い名前なら `default`。"""
        if name not in self.base:
            return default
        return self._values_of(self.world(app))[name]

    def overrides(self, app) -> dict:
        """いまの世界で一括設定と違う項目だけ（記録に出す用）。"""
        return {name: value for name, value in self.values(app).items()
                if value != self.base[name]}

    # -- 反映 ---------------------------------------------------------------

    def refresh(self, app, target=None) -> bool:
        """いまの世界の値を `target` に反映する。前に反映したときから変わっていれば True。

        `target` が辞書なら `update`（`globals()` を渡すとモジュールの定数が変わる）、
        呼べる物なら `target(values)`。None なら反映せず、変わったかだけを返す。
        比べるのは `(世界, 値の組)` で、世界が替われば値が同じでも True（`314_` / `332_` の署名と同じ）。
        初回は必ず True（一括設定でも反映する）。
        反映が投げたら記録して False を返し、次の呼び出しでもう一度反映する。
        """
        world = self.world(app)
        with self.lock:
            if (not self.follow_file and self._signature is not None
                    and self._signature[0] == world):
                return False
            values = self._values_of(world)
            signature = (world, tuple((name, values[name]) for name in self.names))
            if signature == self._signature:
                return False
            self._signature = signature
            if target is None:
                return True
            try:
                if isinstance(target, dict):
                    target.update(values)
                else:
                    target(values)
            except Exception:
                self._signature = None
                self._log_exc("world settings {}: cannot apply the values".format(self.dirname))
                return False
            return True

    def forget(self) -> None:
        """覚えた値と反映の印を捨てる。次の `refresh` は必ず反映し直す。"""
        with self.lock:
            self._last = None
            self._signature = None
            self.store.forget()
