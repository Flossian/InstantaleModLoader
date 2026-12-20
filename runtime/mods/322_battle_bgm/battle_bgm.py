# -*- coding: utf-8 -*-
"""戦闘 BGM を、置いてある曲から戦闘の種類ごとの重みで選んで鳴らす。

何が問題か
----------
戦闘 BGM は `Assets/sounds/musics/battle/1. Echoes of Valhalla.mp3` の1曲に固定されている
（実機ログ `out/battle_bgm.log` の `play_music_from_src` は全てこのパス）。
曲を変えるには同名のファイルで上書きするしかなく、複数曲を持てないし、
ボス戦・闘技場で曲を分けることもできない。

何をするか
----------
曲を鳴らす口はプロセス内に1つしかない（GAME.md §2.11）。

    scripts.sounds:SoundManager.play_music_from_src(self, app, music_src)

ここを包み、渡された `music_src` が戦闘曲（`/musics/battle/` 配下）なら、
**どの曲を鳴らすかだけを差し替える**。
鳴らすタイミングも止め方もゲームのまま。
「戦闘曲を鳴らせ」という判断はゲームが下し、「どの戦闘曲か」をこの MOD が決める。

曲の置き場は2つ。

    <ゲーム>/Assets/sounds/musics/battle/   素の1曲が居る場所
    <ローダ>/state/musics/battle/           足したい曲を置く場所

両方を走査してファイル名で1つのプールにする（同名なら `state/` 側が勝つ）。
重みは `state/musics/battle/playlist.json` に曲ごと・戦闘の種類ごとに持つ。

    {"tracks": {"1. Echoes of Valhalla.mp3": {"normal": 100, "boss": 0, "colosseum": 50},
                "決戦.mp3":                   {"normal": 0,   "boss": 100, "colosseum": 50}}}

重みは比率で、同じ種類の合計に対する割合がそのまま確率になる
（合計を 100 に揃えれば書いた数字がそのままパーセント）。
0 はその種類では鳴らない。
見つかった曲は重み 0 で書き出す（3種類とも）。
**置いただけでは鳴らない**。設定画面（`tool.py`）で「使う」に入れた曲だけが候補になる。
何も入れていなければ素の曲が鳴る。
新しい曲を足すと次の戦闘（または次の注入）で 0 の行が増える。
書いた数字は消さない。

ワールド別の設定
----------------
`state/musics/battle/worlds/<世界>.json` に、同じ形（`tracks`）でその世界だけの重みを持てる。
ファイル名はローダの `state.world_filename`、世界の鍵は `state.world_key`（`324_` と同じ見方）。

    その種類に候補がある（重みが正で、曲が実在する） → 世界のファイルで選ぶ
    無い                                             → playlist.json で選ぶ
    そちらにも無い                                   → 素の曲

決めるのは戦闘の種類ごと。ボス戦だけ世界のファイルに書けば、通常戦闘と闘技場は共通のまま。
世界のファイルは設定画面が書き、本体は読むだけ（見つけた曲を 0 で書き足すのは playlist.json だけ）。
読めない・形が違うときは共通の設定で選ぶ。
「前回と同じ曲」は世界のファイルで選んだ回と共通で選んだ回を別に覚える。

戦闘の種類の見分け方
--------------------
曲が鳴る時点の `app` のフラグで見る。

    in_colosseum_battle → colosseum
    in_boss_battle      → boss
    それ以外            → normal

ボス戦は曲が鳴る時点で `in_boss_battle=1`、闘技場は `in_colosseum_battle=1` が立っている
（VERIFICATION_LOG.md §2.79）。
フラグに加えて `ColosseumMatchStart.execute` / `QuestEncounterFinalBoss.execute` を通った印（`pending`）も見る。
実機では3つの合図（フラグ・印・`enemy_type`）が毎回同じ答えを出したので、
どれか1つが欠けても判定は変わらない。
`BattleStartManager.__init__` の `enemy_type` も控えて、語に `boss` / `colosseum` が
入っていればそれも合図にする（採取済みの語は衛兵の `'guard'`（GAME.md §2.20）、
依頼中の戦闘の `'in_quest'`（通常もボスも同じ語）、闘技場の `'colosseum'`。7戦ぶん）。
どの合図で決めたかは毎回ログに残すので、実機で確かめるときはそこを読む。

`in_boss_battle` はボス戦の後の戦闘で 0 に戻っていた。`in_colosseum_battle` は
勝ったときだけ 0 に戻り、撤退では立ったまま残る（GAME.md §2.10）。
立ったままなら以後の戦闘が全部その種類の扱いになるので、その症状が出たら
ログの `flags=` と `pending=` を突き合わせる。

鳴らし方
--------
選んだ曲が `Assets/` 側なら、ゲームが渡してきたパスのファイル名だけを差し替える
（ゲームが使っている相対パスの形をそのまま保つ）。
`state/` 側なら絶対パスをスラッシュ区切りで渡す。
どちらも `/musics/battle/` を含むので、`106_` の戦闘曲判定はそのまま効く。
鳴らせなかった（例外）ときはログに残して素の曲を鳴らし直すので、
曲の置き間違いでゲームが黙ることはない。
絶対パスがそのまま通ることは実機で確認済み（VERIFICATION_LOG.md §2.79）。

乱数は MOD 専用の `random.Random`（ゲームの乱数列をずらさない。GAME.md §2.11）。

`play_music_from_src` のフックは、引数を受け取った形のまま元の関数へ渡す
（名前付きで受けて位置引数に直さない。TECH.md の規則の表）。曲の差し替えは来た側に合わせる。
戦闘の組み立て（`enemy_type` を控える所）はローダの窓口 `battles` の BUILD が包む（TECH.md §3.3.21）。
"""

import os
import random
import time

from instantale_modloader import arrivals, battles, frames, sounds, ui
from instantale_modloader.state import UNKNOWN_WORLD, world_filename, world_key

# GUI から変えられる値。mod.json の "settings" と同じ名前・同じ既定値。
DEFAULT_WEIGHT = 100     # 設定画面で「使う」に入れたときの重み（本体は読まない。宣言と既定値を揃えるためにある）
AVOID_REPEAT = True      # 候補が2曲以上あれば前回と同じ曲は選ばない

LOG_BASENAME = "battle_bgm.log"     # 106_ / 207_ と同じログに時系列で並べる
LOG_TAG = "[BGMPICK]"

PLAYLIST_NAME = "playlist.json"
STATE_SUBDIR = ("musics", "battle")
WORLDS_SUBDIR = "worlds"                # ワールド別の設定の置き場（STATE_SUBDIR の下）
ASSET_SUBDIR = ("Assets", "sounds", "musics", "battle")
EXTENSIONS = sounds.EXTENSIONS          # 曲の見分け方はローダの語彙（`sounds`）

CATEGORY_NORMAL = "normal"
CATEGORY_BOSS = "boss"
CATEGORY_COLOSSEUM = "colosseum"
CATEGORIES = (CATEGORY_NORMAL, CATEGORY_BOSS, CATEGORY_COLOSSEUM)

# playlist.json に無かった曲に付ける重み。0 ＝ 載せるだけで鳴らさない。
NEW_TRACK_WEIGHT = 0

# 印（`pending`）の寿命（秒）。
# 闘技場の申し込みを取り消したまま別の戦闘に入ったとき、古い印で誤らないため。
PENDING_TTL = 180.0

PLAYLIST_HELP = [
    "戦闘 BGM の重み。曲名 → {normal: 通常戦闘, boss: ボス戦, colosseum: 闘技場}",
    "重みは比率。同じ種類の合計に対する割合が確率になる（合計 100 なら数字がそのままパーセント）",
    "0 はその種類では鳴らない。3種類とも 0 なら素の曲が鳴る",
    "曲は Assets/sounds/musics/battle と state/musics/battle の .mp3 / .ogg / .wav。同名なら state 側",
    "見つけた曲は 0 で書き足される。設定画面で使うに入れるまで鳴らない。書いた数字は消えない",
    "ワールド別の設定は worlds/<世界>.json。その種類で使う曲が無いワールドは、このファイルの重みで鳴る",
]

_rng = random.Random()


# --------------------------------------------------------------- 純関数
#: 戦闘曲の判定と重みの読み方はローダ（`sounds`）。`106_` / `324_` と同じもの。
is_battle_track = sounds.is_battle_track
coerce_weight = sounds.coerce_weight


def list_tracks(folder):
    """フォルダ直下の曲ファイル名（ソート済み）。無ければ空。"""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(n for n in names
                  if n.lower().endswith(EXTENSIONS)
                  and os.path.isfile(os.path.join(folder, n)))


def scan_tracks(asset_dir, state_dir):
    """{曲名: (絶対パス, 置き場)} を作る。同名なら `state` が勝つ。"""
    found = {}
    for folder, where in ((asset_dir, "assets"), (state_dir, "state")):
        if not folder:
            continue
        for name in list_tracks(folder):
            found[name] = (os.path.join(folder, name), where)
    return found



def weight_of(entry, category):
    """曲1つの、その種類の重み。項目が無ければ 0（省いた種類では鳴らない）。"""
    if not isinstance(entry, dict):
        return 0.0
    return coerce_weight(entry.get(category, 0))


def sync_playlist(playlist, names, default_weight):
    """見つかった曲を playlist に足す。既にある行は触らない。

    戻りは (playlist, 追加BGMのリスト)。`playlist` は壊れていれば作り直す。
    """
    if not isinstance(playlist, dict):
        playlist = {}
    tracks = playlist.get("tracks")
    if not isinstance(tracks, dict):
        tracks = {}
    added = []
    for name in sorted(names):
        if name in tracks:
            continue
        tracks[name] = dict((c, default_weight) for c in CATEGORIES)
        added.append(name)
    out = {"_help": list(PLAYLIST_HELP), "tracks": tracks}
    return out, added


def candidates(playlist, found, category):
    """[(曲名, 重み)]。プールに実在し、重みが正のものだけ。"""
    tracks = (playlist or {}).get("tracks") or {}
    out = []
    for name, entry in tracks.items():
        if name not in found:
            continue
        weight = weight_of(entry, category)
        if weight > 0:
            out.append((name, weight))
    out.sort(key=lambda item: item[0])
    return out


def pick(playlist, found, category, last=None, avoid_repeat=True, rng=None):
    """重み付きで1曲選ぶ。候補が無ければ None。"""
    rng = rng or _rng
    pool = candidates(playlist, found, category)
    if not pool:
        return None
    if avoid_repeat and last is not None and len(pool) >= 2:
        pool = [item for item in pool if item[0] != last] or pool
    total = sum(w for _n, w in pool)
    roll = rng.random() * total
    for name, weight in pool:
        roll -= weight
        if roll < 0:
            return name
    return pool[-1][0]


SCOPE_GLOBAL = "global"
SCOPE_WORLD = "world"


def choose_playlist(playlist, world_playlist, found, category):
    """その種類で使う設定を決める。戻りは (playlist, SCOPE_WORLD / SCOPE_GLOBAL)。

    世界の設定にその種類の候補が1曲でもあれば世界の設定、無ければ共通の設定。
    """
    if world_playlist and candidates(world_playlist, found, category):
        return world_playlist, SCOPE_WORLD
    return playlist, SCOPE_GLOBAL


def classify(flags, pending=None, enemy_type=None):
    """戦闘の種類。フラグ → 印 → enemy_type の語 の順で決める。

    `flags` は {名前: 真偽}。`pending` は印（None / "boss" / "colosseum"）。
    戻りは (種類, 決め手)。
    """
    flags = flags or {}
    if flags.get("in_colosseum_battle"):
        return CATEGORY_COLOSSEUM, "flag in_colosseum_battle"
    if pending == CATEGORY_COLOSSEUM:
        return CATEGORY_COLOSSEUM, "pending ColosseumMatchStart"
    if flags.get("in_boss_battle"):
        return CATEGORY_BOSS, "flag in_boss_battle"
    if pending == CATEGORY_BOSS:
        return CATEGORY_BOSS, "pending QuestEncounterFinalBoss"
    word = str(enemy_type or "").lower()
    if "colosseum" in word or "arena" in word:
        return CATEGORY_COLOSSEUM, "enemy_type {!r}".format(enemy_type)
    if "boss" in word:
        return CATEGORY_BOSS, "enemy_type {!r}".format(enemy_type)
    return CATEGORY_NORMAL, "default"


def rewrite_src(original_src, name, path, where):
    """鳴らすパスを組む。

    `assets` 側はゲームが渡してきたパスのファイル名だけを差し替える
    （相対パスの形を保つ）。`state` 側は絶対パス。区切りはスラッシュ。
    """
    if where == "assets" and isinstance(original_src, str) and "/" in original_src.replace("\\", "/"):
        head = original_src.replace("\\", "/").rsplit("/", 1)[0]
        return head + "/" + name
    return os.path.abspath(path).replace("\\", "/")


def short(value):
    if not isinstance(value, str) or not value:
        return repr(value)
    parts = value.replace("\\", "/").rstrip("/").split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 else value


# ----------------------------------------------------------------- 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME, tag=LOG_TAG)
    warn_once = ctx.warner("battle bgm")

    state = {
        "last": {},              # 前回選んだ曲名。鍵は共通（SCOPE_GLOBAL）か ("world", 世界の鍵)
        "pending": None,         # 印: "boss" / "colosseum"
        "pending_at": 0.0,
        "enemy_type": None,      # BattleStartManager.__init__ で控える
    }

    # 置き場所は apply() の中で確定させておく（`ctx` の値はここでしか当てにならない）。
    # `state_path()` は親フォルダを作るので、曲を置く場所も同時にできる。
    playlist_path = ctx.state_path(*(STATE_SUBDIR + (PLAYLIST_NAME,)))
    state_dir = os.path.dirname(playlist_path)
    worlds_dir = os.path.join(state_dir, WORLDS_SUBDIR)
    root = sounds.game_root(ASSET_SUBDIR)
    asset_dir = os.path.join(root, *ASSET_SUBDIR) if root else None
    if asset_dir is None:
        ctx.log("battle bgm: Assets/sounds/musics/battle not found; "
                "only state/musics/battle will be used", level="WARN")

    def load_pool(reason):
        """走査して playlist を同期する。戻りは (playlist, found)。"""
        found = scan_tracks(asset_dir, state_dir)
        playlist = ctx.read_json(playlist_path, None)
        # 在るのに読めない（書き損じ・一時的なロック）か形が違うときは、同期も書き戻しもしない。
        # 読めなかった控えを土台に作り直すと、手で付けた重みが全部 0 で上書きされて消える。
        # その回は候補なしとして素の曲に倒し、直れば次の戦闘から元の重みで選ぶ。
        if os.path.isfile(playlist_path) and not (
                isinstance(playlist, dict) and isinstance(playlist.get("tracks", {}), dict)):
            warn_once("unreadable playlist",
                      "playlist.json が読めないので書き戻さず素の曲を鳴らす: {}".format(playlist_path))
            return {"tracks": {}}, found
        # 見つけた曲は 0 で載せるだけ。鳴らすかどうかは設定画面で決める。
        playlist, added = sync_playlist(playlist, found.keys(), NEW_TRACK_WEIGHT)
        if added or not os.path.isfile(playlist_path):
            if ctx.write_json(playlist_path, playlist):
                write("playlist updated ({}): +{} {}".format(
                    reason, len(added), ", ".join(added) if added else "(new file)"))
        for name in ((playlist.get("tracks") or {}).keys()):
            if name not in found:
                warn_once(name, "playlist.json にある曲が見つからない: {}".format(name))
        return playlist, found

    def flags_of(app):
        # 戦闘の旗の並びと読み方はローダの `ui.BATTLE_FLAGS` / `ui.battle_flags`
        raised = ui.battle_flags(app)
        return dict((k, k in raised) for k in ui.BATTLE_FLAGS)

    def load_world_playlist(app):
        """いまの世界の設定。戻りは (playlist か None, 世界の鍵)。

        ファイルが無い・世界名が読めない・読めない・形が違うときは None（共通の設定で選ぶ）。
        """
        key = world_key(app)
        if not key or key == UNKNOWN_WORLD:
            return None, UNKNOWN_WORLD
        path = os.path.join(worlds_dir, world_filename(key))
        if not os.path.isfile(path):
            return None, key
        data = ctx.read_json(path, None)
        if not (isinstance(data, dict) and isinstance(data.get("tracks"), dict)):
            warn_once("world playlist:" + key,
                      "ワールド別の設定が読めないので共通の設定で選ぶ: {}".format(path))
            return None, key
        return data, key

    def current_pending():
        if state["pending"] and time.monotonic() - state["pending_at"] <= PENDING_TTL:
            return state["pending"]
        return None

    def choose(app, music_src):
        """戻りは (鳴らすパス, (曲名, 前回の曲を覚える鍵), ログ用の説明)。候補が無ければ (None, None, 説明)。"""
        flags = flags_of(app)
        pending = current_pending()
        category, why = classify(flags, pending, state["enemy_type"])
        playlist, found = load_pool("battle")
        try:
            world_playlist, world = load_world_playlist(app)
        except Exception:
            ctx.log_exc("battle bgm: the world playlist could not be read; using the shared one")
            world_playlist, world = None, UNKNOWN_WORLD
        used, scope = choose_playlist(playlist, world_playlist, found, category)
        last_key = (SCOPE_WORLD, world) if scope == SCOPE_WORLD else SCOPE_GLOBAL
        name = pick(used, found, category, state["last"].get(last_key), AVOID_REPEAT)
        detail = "{} by {} | flags={} pending={} enemy_type={!r} | pool={} scope={} world={!r}".format(
            category, why,
            " ".join("{}={}".format(k, 1 if v else 0) for k, v in flags.items()),
            pending, state["enemy_type"],
            len(candidates(used, found, category)), scope, world)
        if name is None:
            return None, None, detail
        path, where = found[name]
        return rewrite_src(music_src, name, path, where), (name, last_key), detail

    @ctx.wrap("scripts.sounds:SoundManager.play_music_from_src")
    def play_music_from_src(orig, self, *args, **kwargs):
        # (app, music_src)。受け取った形のまま渡し、曲だけを来た側に合わせて差し替える。
        app = frames.arg(args, kwargs, "app", 0)
        music_src = frames.arg(args, kwargs, "music_src", 1)
        chosen = name = None
        detail = ""
        try:
            if is_battle_track(music_src):
                chosen, name, detail = choose(app, music_src)
        except Exception:
            ctx.log_exc("battle bgm: choosing failed; playing the game's track")
            chosen = None
        if chosen is not None:
            try:
                chosen_args, chosen_kwargs, _ = frames.replace_arg(args, kwargs, "music_src", 1, chosen)
                result = orig(self, *chosen_args, **chosen_kwargs)
            except Exception:
                ctx.log_exc("battle bgm: {} could not be played; "
                            "falling back to the game's track".format(chosen))
                write("FAILED {} -> {}".format(short(chosen), short(music_src)))
                # この戦闘の種類は決めた後なので印は使い終わり。残すと次の戦闘を同じ種類と読む
                state["pending"] = None
                state["enemy_type"] = None
            else:
                track, last_key = name
                state["last"][last_key] = track
                state["pending"] = None
                state["enemy_type"] = None
                write("{} <- {} ({})".format(short(chosen), detail,
                                             "same as the game's" if chosen == music_src
                                             else "replaced " + short(music_src)))
                return result
        elif is_battle_track(music_src):
            state["pending"] = None
            state["enemy_type"] = None
            write("no candidate: {} -> playing {}".format(detail, short(music_src)))
        return orig(self, *args, **kwargs)

    # ------------------------------------------------------- 種類の合図
    def mark(target, category):
        @ctx.wrap(target, required=False, safe=True)
        def _mark(orig, self, *args, **kwargs):
            state["pending"] = category
            state["pending_at"] = time.monotonic()
            return orig(self, *args, **kwargs)
        return _mark

    mark("__main__:ColosseumMatchStart.execute", CATEGORY_COLOSSEUM)
    mark("__main__:QuestEncounterFinalBoss.execute", CATEGORY_BOSS)

    @ctx.wrap("__main__:CancelEntryColosseum.execute", required=False, safe=True)
    def cancel_colosseum(orig, self, *args, **kwargs):
        if state["pending"] == CATEGORY_COLOSSEUM:
            state["pending"] = None
        return orig(self, *args, **kwargs)

    owner = ctx.mod_name or "322_battle_bgm"

    def battle_built(call):
        """戦闘の組み立ての前に `enemy_type` を控える（ローダの窓口 `battles` の BUILD。引数は窓口が読む）。"""
        state["enemy_type"] = call.enemy_type

    battles.on(owner, ctx, (battles.BUILD,), before=battle_built, write=write)

    def drop_marks(call):
        """施設に着いた・街を移った。印の付いた戦闘は始まらなかったので印を捨てる。

        闘技場の申し込みもボスに挑むも、移動を挟まずにその場で戦闘へ入る（実機の流れ）。
        印は戦闘曲が鳴ったときにしか消えないので、試合の相手を作れなかった回などで残り、
        寿命（`PENDING_TTL`）の内の別の戦闘を闘技場・ボス戦と読んでしまう。
        """
        if state["pending"] is not None or state["enemy_type"] is not None:
            write("marks dropped on {} arrival: pending={} enemy_type={!r}".format(
                call.kind, state["pending"], state["enemy_type"]))
        state["pending"] = None
        state["enemy_type"] = None

    arrivals.on(owner, ctx, (arrivals.FACILITY, arrivals.AREA), after=drop_marks, write=write)

    # ------------------------------------------------------- 起動時の同期
    # playlist.json を戦闘より前に作っておく（書き換える場所を先に見せる）。
    # 副作用なのでプロセスにつき1回。
    def boot_sync():
        try:
            playlist, found = load_pool("injection")
            where = {}
            for _name, (_path, w) in found.items():
                where[w] = where.get(w, 0) + 1
            write("pool: {} track(s) (assets {}, state {}) playlist={}".format(
                len(found), where.get("assets", 0), where.get("state", 0), playlist_path))
        except Exception:
            ctx.log_exc("battle bgm: boot sync failed")

    ctx.on_ready(boot_sync, key="322_battle_bgm:boot_sync")

    ctx.log("battle bgm: state={} assets={} default_weight={} avoid_repeat={}".format(
        state_dir, asset_dir, DEFAULT_WEIGHT, AVOID_REPEAT))
