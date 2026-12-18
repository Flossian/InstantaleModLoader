# -*- coding: utf-8 -*-
"""修正: 遊んでいる途中に生成したものへの書き込みが、世界のデータにも入る。

## 原因（GAME.md §2.32、VERIFICATION.md §3.161）

ゲームは世界のデータ（`app.world_dict`。`world_data.json`）とセーブ（`app.save_data_dict`。`savedata.json`）を
別々の辞書で持つが、遊んでいる途中に生成したものは、両方に同じ実体（同じ辞書・リスト）を入れる。

- 未生成の街に着いたとき: 人物の辞書まるごと、街の `nodes`・`adventurer_npcs`・`quests`、依頼とそのダンジョン
- 初めて話す人物の詳細の生成: その人物の `skills`・`image_src`
- 店の品揃えの生成: その施設の `config` の `goods`
- 闘技場の相手の生成: その施設の `config` の `enemy_data` の中
- 上のどれでも: 各街の空のリストと、人物の `equipments`・`memory` の空のリスト

同じ実体なので、セーブへの書き込み（会話の記録・関係・持ち物）が世界のデータにも入り、次の保存でファイルに書かれる。
読み直すと別々の実体に戻るが、書かれた分は残り、同じ世界で作った次の主人公に出る。

## 直し方

保存の直前に両方を同じ鍵でたどり、同じ実体のリスト・辞書を見つけたら、世界のデータの側を写しに替える。
世界のデータには、生成した後の最初の保存の時点の内容が残る。

替えないもの:

- 採番カウンタ（`index`）。世界のデータの側のカウンタが止まると、次の主人公で id が重なる
- MOD の人物・施設（id が `mod:` で始まる）。ローダが保存の間だけ出し入れする

すでに世界のデータに入った分は直さない（遊ぶ人が意図して書いた値と見分けられない）。
"""
import copy
import time

from instantale_modloader import saving

LOG_BASENAME = "world_alias.log"
OWNER = "152_fix_small_bugs:world_alias"

#: 替えない最上位の鍵。
KEEP_SHARED = ("index",)
#: MOD の人物・施設の id の頭。
MOD_PREFIX = "mod:"
#: 走査がこれより長くかかったら記録する（ミリ秒）。
SLOW_MS = 30.0
#: 1行に並べる階層の数。
SHOWN = 12


def _skipped(key, skip):
    return key in skip or (isinstance(key, str) and key.startswith(MOD_PREFIX))


def unshare(world, save, path="", done=None, skip=()):
    """`world` の中で `save` と同じ実体の子を写しに替える。替えた階層の並びを返す。

    鍵が同じ所だけを見る。`skip` は最上位で飛ばす鍵。
    """
    done = [] if done is None else done
    if isinstance(world, dict) and isinstance(save, dict):
        for key in list(world.keys()):
            if _skipped(key, skip) or key not in save:
                continue
            mine, theirs = world[key], save[key]
            if not isinstance(mine, (dict, list)):
                continue
            where = "{}/{}".format(path, key)
            if mine is theirs:
                world[key] = copy.deepcopy(mine)
                done.append(where)
            else:
                unshare(mine, theirs, where, done)
    elif isinstance(world, list) and isinstance(save, list):
        for index in range(min(len(world), len(save))):
            mine, theirs = world[index], save[index]
            if not isinstance(mine, (dict, list)):
                continue
            where = "{}[{}]".format(path, index)
            if mine is theirs:
                world[index] = copy.deepcopy(mine)
                done.append(where)
            else:
                unshare(mine, theirs, where, done)
    return done


def separate(app, write=None):
    """`app` の世界のデータをセーブから切り離す。替えた階層の並びを返す。"""
    world = getattr(app, "world_dict", None)
    save = getattr(app, "save_data_dict", None)
    if not isinstance(world, dict) or not isinstance(save, dict) or world is save:
        return []
    started = time.perf_counter()
    done = unshare(world, save, skip=KEEP_SHARED)
    spent = (time.perf_counter() - started) * 1000.0
    if write is not None and (done or spent >= SLOW_MS):
        write("separated {} container(s) in {:.1f} ms{}".format(
            len(done), spent,
            ": " + " ".join(done[:SHOWN]) + (" …" if len(done) > SHOWN else "") if done else ""))
    return done


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    def before_save(call):
        try:
            separate(call.app, write)
        except Exception:
            ctx.log_exc("world alias: cannot separate the world data from the save")

    saving.on(OWNER, ctx, before=before_save, write=write)
