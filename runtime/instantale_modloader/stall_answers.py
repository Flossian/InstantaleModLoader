# -*- coding: utf-8 -*-
"""LLM のリクエストが失敗した行動を、途中で止めずに終わらせるための代わりの答え（`stalls` の一部）。

`stalls` は失敗したリクエストの呼び出し元に `LLMRequestFailed` を投げ、行動を中断して選択肢を返す。
次の場面は、中断すると続けられないか、やり直すたびに損をする（VERIFICATION.md §3.92）。

  * 人生の始まりの語り（`narrator_initial`） … 選択肢がまだ無く、セーブも無いので、キャラを失う
  * 場所の移動の語り（`narrator`） … 移動は済んでいるのに、選択肢が移動前のまま残る
  * 依頼中の戦闘の後（`quest_battle_log_summarizer`、ボスの `quest_boss_battle_log_summarizer`、
    ボスから逃げたときの `quest_boss_battle_escaped_log_summarizer`）
    … 戦闘は終わっていて、戻す選択肢が無い
  * 依頼からの帰還（`quest_summarizer` と、ストーリークエストの2つ） … 報酬を払った後なので、押し直すたびにまた払われる
  * 会話の終わり（`conversation_resolver`） … 毎回失敗する会話（内容の拒否など）から出られない。
    押し直せば済む失敗もあるので、同じ相手で続けて `RESOLVER_TRIES` 回失敗したときだけ答える

ここでは `llm_manager` の関数を包み、失敗の例外の代わりに決まった文の答えを返す。
失敗の理由は `stalls` が本文の欄に出しているので、画面には残る。
MOD が同じ関数に当てた包みには、今までどおり例外が届く（ここの包みは MOD の層より外側）。

訓練を受ける行動（`TrainingStartManager`）は、代金を払ってから語りを頼む。
代わりの答えでは済まない（訓練の中身を LLM が決める）ので、中断したら所持金を押す前の額に戻す。
"""
from __future__ import annotations

import sys
import types

from . import frames, i18n, llm, log, state, ui

t = i18n.translator(__file__)

LLM_MANAGER = "scripts.llm.llm_manager:"
TRAINING_TARGET = "__main__:TrainingStartManager.execute"

#: 会話の要約は、同じ相手でこの回数続けて失敗したら代わりの要約で終える。
RESOLVER_TRIES = 2
#: 戦闘の記録を要約の代わりに使うときの字数の上限（後のプロンプトに毎回入る）。終わりの側を残す。
BATTLE_LOG_LIMIT = 1200

_STATE_ATTR = "_instantale_stall_answers"

BATTLE_OVER_TEXT = i18n.mark("戦いは終わった。")
GO_ON_CHOICE = i18n.mark("先へ進む")
BOSS_OVER_TEXT = i18n.mark("戦いは終わった。あとは帰還するだけだ。")
QUEST_DONE_TEXT = i18n.mark("{names}は依頼「{title}」を果たした。")
QUEST_DONE_NO_TITLE_TEXT = i18n.mark("{names}は依頼を果たした。")
NAME_JOIN = i18n.mark("、", _ctx="names")
TALKED_TEXT = i18n.mark("{player}と言葉を交わした。")


def _failures():
    """会話の要約が続けて失敗した回数（(周回の鍵, 相手の名前) → 回数）。注入をまたいで持つ。"""
    return vars(sys).setdefault(_STATE_ATTR, {})


def _arg(args, kwargs, name, index, default=None):
    if name in kwargs:
        return kwargs[name]
    return args[index] if len(args) > index else default


def structured(exc, **fields):
    """ゲームが頼んだ返却型の答えを作る。型が分からなければ、同じ項目を持つ物。

    型は `stalls` が送信関数の引数から例外に記録している（`exc.structure`）。
    検証は通さない（MOD が足した項目が欠けていても、ゲームが読むのは自分の項目だけ）。
    """
    structure = getattr(exc, "structure", None)
    known = getattr(structure, "model_fields", None)
    build = getattr(structure, "model_construct", None)
    if isinstance(known, dict) and callable(build):
        return build(**{name: value for name, value in fields.items() if name in known})
    return types.SimpleNamespace(**fields)


# --------------------------------------------------------------------------
# 場面ごとの答え。`(例外, 引数, 名前つきの引数)` を受け取る。None なら例外のまま（行動の中断）。
# --------------------------------------------------------------------------
def narration(_exc, _args, _kwargs):
    """語りの代わり。何も書かない（失敗の理由は本文の欄に出ている）。"""
    return ""


def battle_over(exc, args, kwargs):
    combat = str(_arg(args, kwargs, "combat_log", 3, "") or "")
    return structured(exc, battle_log_summary=combat[-BATTLE_LOG_LIMIT:] or t(BATTLE_OVER_TEXT),
                      narration=t(BATTLE_OVER_TEXT), choices=[t(GO_ON_CHOICE)])


def boss_over(exc, args, kwargs):
    combat = str(_arg(args, kwargs, "combat_log", 3, "") or "")
    return structured(exc, battle_log_summary=combat[-BATTLE_LOG_LIMIT:] or t(BOSS_OVER_TEXT),
                      narration=t(BOSS_OVER_TEXT))


def quest_done(exc, args, kwargs):
    """帰還の要約の代わり。ストーリークエストでは、次の噂に次の依頼の概要をそのまま使う。"""
    quest = _arg(args, kwargs, "quest_data", 0)
    party = _arg(args, kwargs, "party", 2)
    title = quest.get("quest_title") if isinstance(quest, dict) else frames.attr(quest, "quest_title", None)
    members = party.values() if isinstance(party, dict) else party if isinstance(party, (list, tuple)) else ()
    names = [name for name in (frames.attr(member, "name", None) for member in members) if name]
    if not names:
        return None
    names = t(NAME_JOIN, _ctx="names").join(str(name) for name in names)
    text = t(QUEST_DONE_TEXT, names=names, title=title) if title else t(QUEST_DONE_NO_TITLE_TEXT, names=names)
    return structured(exc, summary_for_party=text, summary_for_area=text, summary_for_story=text,
                      next_rumor=str(_arg(args, kwargs, "next_quest_overview", 7, "") or ""))


def talk_over(exc, args, kwargs):
    who = _talk_key(args, kwargs)
    failures = _failures()
    failures[who] = failures.get(who, 0) + 1
    if failures[who] < RESOLVER_TRIES:
        return None
    del failures[who]
    player = frames.attr(_arg(args, kwargs, "player", 0), "name", None)
    if not player:
        return None
    return structured(exc, summary=t(TALKED_TEXT, player=player))


def _talk_key(args, kwargs):
    app = ui.find_app()
    return (state.playthrough_key(app) if app is not None else "",
            str(frames.attr(_arg(args, kwargs, "character_instance", 3), "name", None)))


def _talk_answered(args, kwargs):
    _failures().pop(_talk_key(args, kwargs), None)


#: 関数の名前: (代わりの答えを作る関数, 答えが届いたときに呼ぶ関数)
ANSWERS = {
    "narrator_initial": (narration, None),
    "narrator": (narration, None),
    "quest_battle_log_summarizer": (battle_over, None),
    "quest_boss_battle_log_summarizer": (boss_over, None),
    # 逃げた後は依頼が続くので、選択肢が要る（送信の名前はボスを倒したときと同じ）。
    "quest_boss_battle_escaped_log_summarizer": (battle_over, None),
    "quest_summarizer": (quest_done, None),
    "quest_summarizer_story": (quest_done, None),
    "quest_summarizer_story_final": (quest_done, None),
    "conversation_resolver": (talk_over, _talk_answered),
}


def answering(name, failed):
    """`llm_manager` の関数の包み。`failed(exc)` が真の例外だけを答えに替える。"""
    build, answered = ANSWERS[name]

    def ask(orig, *args, **kwargs):
        try:
            result = orig(*args, **kwargs)
        except Exception as exc:
            if not failed(exc):
                raise
            answer = build(exc, args, kwargs)
            if answer is None:
                raise
            log("stall guard: {} answered with the fixed text".format(name))
            return answer
        if answered is not None:
            answered(args, kwargs)
        return result
    return ask


def refunding(failed):
    """訓練を受ける行動の包み。リクエストの失敗で中断したら、所持金を押す前の額に戻す。"""
    def execute(orig, self, *args, **kwargs):
        player = frames.attr(frames.attr(self, "app", None), "player", None)
        before = frames.attr(player, "gold", None)
        try:
            return orig(self, *args, **kwargs)
        except Exception as exc:
            now = frames.attr(player, "gold", None)
            if failed(exc) and frames.is_number(before) and frames.is_number(now) and now < before:
                player.gold = before
                log("stall guard: refunded {} for the training that did not start".format(before - now))
            raise
    return execute


def install(ctx, failed):
    """`stalls.install` が呼ぶ。`failed(exc)` は、リクエストの失敗の例外なら真。"""
    for name in ANSWERS:
        llm.wrap_prompt(ctx, LLM_MANAGER + name, required=False, safe=True)(answering(name, failed))
    ctx.wrap(TRAINING_TARGET, required=False, safe=True)(refunding(failed))
