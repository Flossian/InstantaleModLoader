# -*- coding: utf-8 -*-
"""修正: 主人公が逃げると、仲間も一緒に戦闘から逃げる。

## 原因（GAME.md §2.10「逃げたときと倒れたとき」）

ゲームの「逃げる」は、逃げた者を `app.party` から外して `app.escaped_member_in_battle` に預ける
（`resolve_battle_effect` の `remove_party_member('player')`）。
`check_battle_end` は一覧が空になったときに逃走で終え（敵の一覧を空にして `BattleEndManager(app, 'escaped')`）、
その終わり方の中で預かりを全員一覧へ戻す。

主人公1人（闘技場）なら外した時点で一覧が空になって終わる。
仲間がいると一覧が空にならないので、主人公だけが抜けて仲間が戦い続け、
画面には主人公の手番のボタンが並んだまま残った（2026-10-21 の実機。VERIFICATION.md §3.110）。

## 直し方

主人公が逃げた手（`resolve_battle_effect` で主人公が新しく預かりに入った手）の直後に、
一覧に残った仲間も預かりへ移す。主人公1人で逃げたときと同じ状態になるので、
終わらせるのも全員を一覧へ戻すのもゲーム自身。
預かりに入れた仲間をゲームが戻すことは `334_colosseum_custom` の実機で見えている
（倒れた仲間を預けた回。`fallen: escaped: … is back in the party`）。

逃げる手で敵も倒し切ると、判定は先に全滅を見て勝ちの終わり方へ進み、預かりを戻さない（GAME.md §2.10）。
`107_fix_battle_flag_stuck` が戻すが、入っていなくても仲間が消えないよう、
戦闘の終わり方の後で、ここで移した仲間が一覧に居なければ手で戻す。

審判の文は主人公の逃走しか書かないので、その手の地の文の後に1行足す（`FOLLOW_TEXT`）。

ゲームは預かりの全員を `add_party_member` で一覧へ戻し、この関数は雇われている印（`同行中`）を
在っても呼ぶたびに1つ足す。移した仲間は逃げるたびに印が増え、別れた後も1つ残っていた（docs/verification/3.151.md）。
移す前の印の数を控え、戦闘の終わりの後に増えた分だけ外す（`trim_party_marks`）。

1手（`resolve_battle_effect` / `handle_battle_situation`）と終わり方3つは、ローダの窓口 `battles` に
前後の処理として預ける（TECH.md §3.3.21）。`check_battle_end` は窓口に無いので自分で包む。
"""

import threading

from instantale_modloader import battles, i18n, loads, ui

t = i18n.translator(__file__)

LOG_BASENAME = "party_flee.log"

PLAYER_KEY = "player"
#: 仲間が後に続いたときの本文。{names} は仲間の名前（「と」と「、」でつなぐ）。
FOLLOW_TEXT = i18n.mark("{names}も後に続いて戦いを離れた。")
#: 名前のつなぎ。2人は「と」、3人以上は区切りでつなぎ、最後だけ別のつなぎ（語順が言語で変わるので別の原文にする）。
PAIR_TEXT = i18n.mark("{first}と{second}")
LIST_SEP = i18n.mark("、")
LAST_TEXT = i18n.mark("{head}、{last}")

CHECK_TARGET = "__main__:BattlePhaseManager.check_battle_end"
#: 雇われている印（`relationship["player"]["relationship"]` の語。GAME.md §2.25.2）。
PARTY_MARK = "同行中"


def join_names(names):
    """「A」「AとB」「A、B、C」。"""
    names = [name for name in names if name]
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return t(PAIR_TEXT, first=names[0], second=names[1])
    return t(LAST_TEXT, head=t(LIST_SEP).join(names[:-1]), last=names[-1])


def follow(party, escaped):
    """主人公が預かりに入っていれば、一覧に残った仲間も預かりへ移す。移した `[(id, 値)]` を返す。"""
    if not isinstance(party, dict) or not isinstance(escaped, dict):
        return []
    if PLAYER_KEY not in escaped or PLAYER_KEY in party:
        return []
    moved = []
    for member_id, value in list(party.items()):
        escaped[member_id] = value
        del party[member_id]
        moved.append((member_id, value))
    return moved


def party_marks(character):
    """人物の主人公との関係の印のリスト（そのもの）。読めなければ None。"""
    rows = getattr(character, "relationship", None)
    row = rows.get(PLAYER_KEY) if isinstance(rows, dict) else None
    marks = row.get("relationship") if isinstance(row, dict) else None
    return marks if isinstance(marks, list) else None


def count_party_marks(character):
    """雇われている印の数（ゲームの訳の形も数える）。印が読めなければ None。"""
    marks = party_marks(character)
    if marks is None:
        return None
    forms = i18n.game_forms(PARTY_MARK)
    return sum(1 for mark in marks if mark in forms)


def trim_party_marks(character, keep):
    """雇われている印を `keep` 個まで減らす（後ろから外す）。外した数を返す。

    ゲームは逃走の終わりに預かりの全員を `add_party_member` で一覧へ戻し、
    この関数は印が在っても呼ぶたびに1つ足す（実機。docs/verification/3.151.md）。
    ここで預かりへ移した仲間は戻るたびに印が増え、別れた後も1つ残っていた。
    """
    marks = party_marks(character)
    if marks is None or keep is None:
        return 0
    forms = i18n.game_forms(PARTY_MARK)
    removed = 0
    while sum(1 for mark in marks if mark in forms) > keep:
        index = max(i for i, mark in enumerate(marks) if mark in forms)
        del marks[index]
        removed += 1
    return removed


def apply(ctx):
    write = ctx.logger(LOG_BASENAME, tag="party flee:")
    owner = ctx.mod_name or "147_fix_party_flee"
    lock = threading.Lock()
    # 移した仲間（戦闘の終わりまで）と、まだ出していない本文の1行。
    # 移した仲間の、移す前の雇われている印の数（戦闘の終わりに増えた分を外す。`trim_party_marks`）。
    state = {"moved": [], "line": None, "marks": {}}

    def name_of(app, member_id, value):
        name = getattr(value, "name", None)
        if isinstance(name, str) and name:
            return name
        return ui.character_name(app, member_id, fallback=str(member_id))

    def say_pending(app):
        with lock:
            line, state["line"] = state["line"], None
        if not line or app is None:
            return
        try:
            app.add_text(line)
        except Exception:
            ctx.log_exc("party flee: add_text failed")

    def effect_before(call):
        # 主人公が前から抜けていたかは orig の前に読む（orig の中で預かりに入る）。
        escaped = getattr(call.app, "escaped_member_in_battle", None)
        return {"was_out": isinstance(escaped, dict) and PLAYER_KEY in escaped}

    def effect_after(call):
        # 前の処理が投げて控えが無い回は、逃げたかを決められないので動かさない。
        app = call.app
        if not isinstance(call.memo, dict) or call.memo["was_out"] or app is None:
            return
        moved = follow(getattr(app, "party", None), getattr(app, "escaped_member_in_battle", None))
        if moved:
            names = [name_of(app, member_id, value) for member_id, value in moved]
            with lock:
                state["moved"].extend(moved)
                for member_id, value in moved:
                    state["marks"].setdefault(member_id, count_party_marks(value))
                state["line"] = t(FOLLOW_TEXT, names=join_names(names))
            write("the player fled; {} followed into escaped_member_in_battle".format(
                ", ".join("{} ({})".format(member_id, name)
                          for (member_id, _value), name in zip(moved, names))))

    # 例外は窓口が握って modloader.log と write に残す。
    battles.on(owner, ctx, (battles.EFFECT,), before=effect_before, after=effect_after, write=write)

    def forget_on_load(_call):
        # ロード・新規開始は戦闘を抜ける（end_phase を通らない）。移した仲間の控えを残すと、
        # 次の戦闘の終わりで古い Character を一覧へ戻し、外した仲間や別の世界の人物が混ざる
        with lock:
            dropped, state["moved"] = state["moved"], []
            state["line"] = None
            state["marks"] = {}
        if dropped:
            write("load: forgot {} member(s) moved in the last battle".format(len(dropped)))

    loads.on(owner, ctx, (loads.LOAD, loads.NEW_GAME), before=forget_on_load, write=write)

    # 1手ぶん。中で `resolve_battle_effect` → 地の文と回る（`308_battle_damage_display` の記録）。
    battles.on(owner, ctx, (battles.ACTION,), after=lambda call: say_pending(call.app), write=write)

    @ctx.wrap(CHECK_TARGET, required=False, safe=True)
    def check_battle_end(orig, self, *args, **kwargs):
        # 1手ぶんの包みを通らない経路でも、終わり方の本文より先に出す
        say_pending(getattr(self, "app", None) or ui.find_app())
        return orig(self, *args, **kwargs)

    def ensure_back(app, where):
        """ここで移した仲間が一覧に居なければ戻す（勝ちの終わり方はゲームが預かりを戻さない）。"""
        with lock:
            moved, state["moved"] = state["moved"], []
            state["line"] = None
            marks, state["marks"] = state["marks"], {}
        if not moved or app is None:
            return
        party = getattr(app, "party", None)
        if not isinstance(party, dict):
            write("WARN {}: the party is {}; cannot check {}".format(
                where, type(party).__name__, [member_id for member_id, _v in moved]))
            return
        # 戻し方はローダの語彙（`107_` / `334_` / 窓口 `defeat` と同じ1つ）。
        back, _missing = ui.put_back_party(app, moved)
        if back:
            write("{}: the game did not bring {} back; put back by hand".format(where, back))
        else:
            write("{}: the party is back ({})".format(where, [member_id for member_id, _v in moved]))
        for member_id, value in moved:
            removed = trim_party_marks(value, marks.get(member_id))
            if removed:
                write("{}: {} ({}) had {} extra {!r} mark(s) from coming back; removed".format(
                    where, member_id, name_of(app, member_id, value), removed, PARTY_MARK))

    # 終わり方3つの後。orig が返った回だけ（投げた回は前と同じく何もしない）。
    battles.on(owner, ctx, (battles.END,), after=lambda call: ensure_back(call.app, call.label),
               write=write)

    ctx.log("party flee: the party follows when the player flees ({})".format(ctx.out_path(LOG_BASENAME)))
