# -*- coding: utf-8 -*-
"""雇った仲間がエリア移動を拒まなくなる。

素のゲームは `AreaMoveManager.execute` → `method_1` で同行者を見て、条件に当たると
`llm_manager:area_move_rejector` に拒否の一言を書かせて戻る（運賃も日数も動かない。
GAME.md §2.18、`217_` の `out\\area_move.log` で `days=[] texts=1`）。

分岐が読むのは `relationship["player"]["relationship"]` の配列（`228_` の実機記録。
雇用 NPC は `['同行中']`）。友好度も `Character.state` も読んでいない（VERIFICATION.md §3.56）。
「家族になろう」の会話で `二人は家族になった。` と書く経路がこの配列に `家族` を入れると読む。

やること: `execute` に入った時点で同行者全員のこの配列を `['家族']` に置き換え、
判定を通り抜けた印である `elapse_days` の直前で元の配列に戻す。
拒否・所持金不足のときは `execute` を抜けるときに戻す（どちらも `elapse_days` を通らない）。
`save_game` の直前にも戻す（拒否の途中の保存に一時値が乗る。VERIFICATION.md §3.56）。
戻すときは `save_data_dict["npcs"][id]` に同じ値が写っていればそちらも戻す。

外れの検知: 置いた後も `area_move_rejector` が呼ばれたら `WARN rejected:` を書く。

英語の世界のセーブの関係の語は英語で書かれる（`家族` は `Family`。TECH.md §5.17）ので、置く値はゲームの訳（`i18n.game`）。
拒否の一言の包みは言語別のプロンプトのモジュールにも当てる（`llm.wrap_prompt`。TECH.md §5.3）。
"""

from instantale_modloader import arrivals, durations, frames, i18n, llm, npcs, saving, ui

LOG_BASENAME = "area_move_party.log"

#: 判定の間だけ置く関係の配列。本体が「家族になろう」で付ける値（exe の定数表の `家族`）。日本語の原文。
FAMILY = ["家族"]
REJECTOR_TARGET = "scripts.llm.llm_manager:area_move_rejector"


def family_marker():
    """判定の間だけ置く関係の配列の値。ゲームの言語の語（日本語の世界では `FAMILY` と同じ中身）。"""
    return [i18n.game(word) for word in FAMILY]


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    # lifted: {npc_id: (relationship["player"] の欄, 元の配列 or MISSING, save_data_dict 側の元の配列 or MISSING)}
    state = {"lifted": None, "rejected": False, "marker": None, "family": list(FAMILY)}
    MISSING = object()

    def save_entry(app, npc_id):
        saved_npcs = (getattr(app, "save_data_dict", None) or {}).get("npcs")
        entry = saved_npcs.get(str(npc_id)) if isinstance(saved_npcs, dict) else None
        return entry if isinstance(entry, dict) else None

    # `relationship["player"]` の欄は Character でもセーブの辞書でも同じ形で、読み方はローダが持つ。
    slot_of = npcs.player_row

    def restore(app, reason):
        lifted = state["lifted"]
        state["lifted"] = None
        if not lifted:
            return
        for npc_id, (slot, before, saved_before) in lifted.items():
            if slot.get("relationship") is state["marker"]:
                if before is MISSING:
                    del slot["relationship"]
                else:
                    slot["relationship"] = before
            else:
                write("WARN restore ({}): {} relationship is no longer the marker ({!r}); left as is"
                      .format(reason, npc_id, slot.get("relationship")))
            saved = slot_of(save_entry(app, npc_id))
            family = state["family"]
            if saved is not None and saved.get("relationship") == family and saved_before != family:
                if saved_before is MISSING:
                    del saved["relationship"]
                else:
                    saved["relationship"] = saved_before
                write("restore ({}): {} save_data_dict copied {!r}; put back {!r}"
                      .format(reason, npc_id, family, saved_before))
        write("restore ({}): {}".format(reason, ", ".join(sorted(lifted))))

    def lift(app):
        """同行者の配列を `['家族']` に置き換える。控え（`state["lifted"]`）には1人書くごとに積む。

        書き終えてから控えを返す形だと、途中で落ちたとき（名前の引き方など）に、
        それまでに書いた `['家族']` を戻す手掛かりが無くなり、そのままセーブに残る。
        """
        lifted = state["lifted"] = {}
        family = state["family"] = family_marker()
        state["marker"] = list(family)   # 同一性で見分けるので毎回新しい list
        for npc_id in ui.party_member_ids(app):
            character = ui.character_of(app, npc_id)
            slot = slot_of(character)
            if slot is None:
                write("skip: {} has no relationship['player'] ({!r})".format(npc_id, character))
                continue
            before = slot.get("relationship", MISSING)
            if before == family:
                continue
            saved = slot_of(save_entry(app, npc_id))
            saved_before = saved.get("relationship", MISSING) if saved is not None else MISSING
            slot["relationship"] = state["marker"]
            lifted[str(npc_id)] = (slot, before, saved_before)
            write("lift: {} ({}) relationship {!r} -> {!r}".format(
                npc_id, ui.character_name(app, npc_id), before, family))

    # 街の移動の前後・日数が進む前はローダの窓口（`arrivals` / `durations.on_days`。TECH.md §3.3.21）。
    owner = ctx.mod_name or "329_area_move_with_party"

    def move_begin(call):
        state["rejected"] = False
        try:
            lift(call.app)
        except Exception:
            ctx.log_exc("area move party: cannot lift relationship")

    def move_end(call):
        # `always=True`。移動が投げても戻す。
        restore(call.app, "execute done")
        if state["rejected"]:
            write("WARN rejected: the game refused the move although every companion "
                  "had relationship {!r}; the check reads something else (VERIFICATION.md §3.56)".format(state["family"]))

    arrivals.on(owner, ctx, (arrivals.AREA,), before=move_begin, after=move_end, always=True, write=write)

    def days_begin(call):
        restore(call.app, "elapse_days({})".format(call.days))

    durations.on_days(owner, ctx, before=days_begin, write=write)

    def save_before(call):
        """保存の前に、移動の間だけ変えていた仲間の値を戻す（ローダの窓口 `saving`）。"""
        restore(call.app, "save_game")

    saving.on(owner, ctx, before=save_before, write=write)

    @llm.wrap_prompt(ctx, REJECTOR_TARGET, required=False, safe=True)
    def area_move_rejector(orig, *args, **kwargs):
        state["rejected"] = True
        # (character_life_log, player, character_instance, worldview)。受け取った形のまま渡し、読むだけ。
        character_instance = frames.arg(args, kwargs, "character_instance", 2)
        write("rejector: {} relationship={!r}".format(
            getattr(character_instance, "name", character_instance),
            getattr(character_instance, "relationship", None)))
        return orig(*args, **kwargs)

    ctx.log("area move party: installed -> {}".format(ctx.out_path(LOG_BASENAME)))
