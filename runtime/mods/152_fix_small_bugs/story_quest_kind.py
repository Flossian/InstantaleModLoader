# -*- coding: utf-8 -*-
"""修正: ストーリークエストの途中でセーブを読み込んでも、達成すれば物語が進む。

## 原因（GAME.md §2.9.1、VERIFICATION.md §3.153）

ゲームは受けている依頼をセーブに書くとき、依頼の種類（`quest_type`）を書かない。
読み込むと種類は既定の `normal_quest` になり、ストーリークエストが街の依頼として扱われる。
依頼の終わりの処理は種類で置き場所を選ぶので、達成してもストーリークエストは `incomplete` のまま残る。

## 直し方

読み込みの後に、受けている依頼のダンジョン（`quest_area_id`）をストーリークエストと突き合わせ、
同じものがあれば種類を `story_quest` に戻す。
ダンジョンのエリアは依頼1件ごとに1つなので、id（ストーリークエストと街の依頼で重なる）では比べない。
"""
from instantale_modloader import frames, loads, ui

OWNER = "152_fix_small_bugs:story_quest_kind"
LOG_BASENAME = "story_quest_kind.log"

FIELD = "quest_type"
STORY, NORMAL = "story_quest", "normal_quest"


def _area(quest):
    """依頼のダンジョンのエリアの id。無ければ None。"""
    value = ui.quest_value(quest, "quest_area_id", None)
    return None if value in (None, "") else str(value)


def _find(quests, area):
    """そのダンジョンを持つ依頼の id。無ければ None。"""
    for key, quest in (quests.items() if isinstance(quests, dict) else ()):
        if _area(quest) == area:
            return str(key)
    return None


def restore(app):
    """受けている依頼がストーリークエストなのに種類が既定に落ちていれば戻し、その id を返す。直すものが無ければ None。"""
    quest = frames.attr(app, "current_quest_data", None)
    area = _area(quest) if quest is not None else None
    if area is None or ui.quest_value(quest, FIELD, None) not in (None, NORMAL):
        return None
    world = frames.attr(app, "world", None)
    found = _find(frames.attr(world, "story_quests", None), area)
    if found is None or _find(frames.attr(world, "quests", None), area) is not None:
        return None         # 街の依頼か、どちらとも決められない
    if isinstance(quest, dict):
        quest[FIELD] = STORY
    else:
        setattr(quest, FIELD, STORY)
    return found


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)

    def after_load(call):
        try:
            found = restore(call.app)
        except Exception:
            ctx.log_exc("story quest kind: cannot check the quest in progress")
            return
        if found is not None:
            write("the quest in progress is story quest {}; restored its kind".format(found))

    loads.on(OWNER, ctx, (loads.LOAD,), after=after_load, write=write)
