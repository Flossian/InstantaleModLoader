# -*- coding: utf-8 -*-
"""会話の中身で NPC の好感度が上下する。

素のゲームの好感度（`relationship.player.affinity`）は依頼のクリアで同行者に +20 され、
会話ではほとんど動かない（会話を閉じた192回のうち1回。GAME.md §2.25.1）。
このMODは会話を閉じるたびに、その会話で相手の気持ちがどう動いたかを -3〜+3 で判定させ、
好感度へ足す。遊び方は DOC.md、決めた仕様と確認項目は VERIFICATION.md §3.89。

##### どこで聞くか（要約の頼みに相乗りする）

LLM を別に呼ばない。
ゲームが会話の終わりに回す要約（`llm_manager:conversation_resolver`）の頼みに、判定の項目を足す。
要約の頼みには相手の人物像・プレイヤーへの今の感情・会話の全文がもう載っているので、材料は足さなくてよい。
ゲームは要約が終わるまで会話を閉じきらないので（GAME.md §2.5）、別に呼ぶとその待ちがそのぶん延びた。

相乗りの包みはローダの窓口 `talk_summary`（TECH.md §3.3.16）が持つ。
版1はこの MOD が自分で `send_request` を包んでいたが、要約に乗る MOD が2本目（街の勢力）になったので窓口へ移した。

- 要約は同じスレッドで `llm_manager:send_request(manager_name, message, structure, ...)` を通る
  （`213_` の記録。ローカルでもクラウドでも同じ別名）。
  窓口はそこで `structure`（要約の返却型 `Result{summary}`）を、判定の2項目を足した子の型に差し替え、
  先頭の system の頼み文に判定の決まりを書き足す。
  スキーマ文は `send_request` の中で型から作られるので（入口で4件、記録では5件）、足した項目もそこに出る
- 返ってきたら判定の2項目を抜き、元の型に戻してゲームへ返す（要約の記録とセーブに判定を混ぜない）
- 足した形で送って失敗したら、元の頼みのまま送り直す（要約を落とさないのが先）
- 英語表示では英語の要約のプロンプトに英語の決まりの文を足す（`lang/en.json`。TECH.md §5.17）

感情の文（`affinity_text`）はゲームが会話の始まりと終わり、依頼のクリアで好感度から作り直すので
（GAME.md §2.25.1）、この MOD は好感度の数だけを書く。
書くのは要約が返った直後で、ゲームが終わりの感情の文を作り直すより前。
動いたことは本文に出さない（ナレーションは要らない）。ログにだけ残す。

##### 釣り合い

依頼のクリア1回が同行者全員に +20 なので、会話はそれより小さく動かす。

- 上がるときは1段 `GAIN_PER_STEP`（既定 2、最大 +6）、下がるときは1段 `LOSS_PER_STEP`（既定 4、最大 -12）
- 会話だけで上げられるのは `TALK_CEILING`（既定 60＝「仲間だと感じている」）まで。それより上は冒険を共にして上げる
- 話すだけでも上がる（単純接触）。判定が 0 以上の会話に `CONTACT_GAIN` を足し、判定の分はその上に乗る。
  届くのは `CONTACT_CEILING`（20＝「嫌いではない」）まで。好感度がマイナスの相手と、不快にさせた会話には足さない
- 他の MOD が相手ごとに上限を狭めていれば、それに従う（ローダの窓口 `talk_affinity`。TECH.md §3.3.8）
- 上がるのは同じ相手から1日1回まで（日数は宿泊・街の移動でしか進まないので、同じ街で話し続けても稼げない）。
  話すだけの分と判定の分は別に数える（先に挨拶だけした日に、後の良い会話の分が消えないように）。
  下がる方は毎回効く（回数の制限を付けない）
- 話しかけて閉じただけの会話は判定を足さない。
  プレイヤーが何か言ったか、決まりきった行動（`TRIVIAL_ACTIONS`）以外の行動（贈り物・売り買い・別れなど）があれば判定する
- MOD の NPC（id が `mod:` で始まる。330 の管理人・331 の主人）は対象にしない。
  動かしてよいと窓口で知らされた人物（`talk_affinity.include`。935 の住人）は対象にする
"""

from instantale_modloader import (frames, i18n, llm, modnpc, npcs, state as loader_state, talk_affinity,
                                  talk_summary, ui)

#: 要約に足す決まりの文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
GAIN_PER_STEP = 2             # 上がる1段あたりの好感度
LOSS_PER_STEP = 4             # 下がる1段あたりの好感度
GAIN_BY_TALKING = True        # 話すだけでも好感度が上がる（`CONTACT_GAIN`）
TALK_CEILING = 60             # 会話だけで上げられる好感度の上限
DAILY_GAIN_ONCE = True        # 同じ相手から上がるのは1日1回

# ---- 設定にしない定数 ----------------------------------------------------
OWNER = "337_conversation_affinity"
LOG_BASENAME = "conversation_affinity.log"
STATE_DIRNAME = "conversation_affinity"
STORE_ATTR = "_instantale_conversation_affinity"
CHANGE_FIELD = "affinity_change"
REASON_FIELD = "affinity_reason"
ADDED_FIELDS = (CHANGE_FIELD, REASON_FIELD)
STEP_LIMIT = 3                # 段の絶対値の上限
CONTACT_GAIN = 2              # 話すだけで上がる好感度
CONTACT_CEILING = 20          # 話すだけで届く好感度（ゲームの段の「嫌いではない」の始まり）
CONTACT_KEY = "contact:"      # 話すだけの分を上げた日の控えのキー（後ろに id）。判定の分は id だけのキー
REASON_CHARS = 80
AFFINITY_FLOOR = -100         # 好感度の下限（ゲームの段は -41 以下が最下段）
MOD_NPC_PREFIX = talk_summary.MOD_NPC_PREFIX
TRIVIAL_ACTIONS = talk_summary.TRIVIAL_ACTIONS

#: 要約のプロンプトに足す決まりの文（埋める前の形）。ほかのプロンプトの言語の文は `lang/<言語>.json` から引く
#: （表に無い言語は英語。TECH.md §5.17）。英語の見出しの形はゲームの英語のプロンプトの【…】に揃えてある。
#: 前の版は英語の文を言語ごとの表に持ち、表に無い言語は日本語の原文だった。
INSTRUCTION = i18n.mark("""【追加の判定】
要約とは別に、この会話で{name}の{player}への好感がどう動いたかを判定し、
affinity_change に -3〜+3 の整数で答えること。
- 0: 変わらない。用件だけのやり取りや普通の雑談はほぼ 0
- +1: 少し好感を持った / +2: はっきり好感を持った / +3: 強く心を動かされた
- -1: 少し不快だった / -2: はっきり不快だった / -3: 強い怒りや屈辱を感じた
{name}の性格・立場と、{player}に対する今の感情から判断すること。{player}がおだてたり媚びたりしただけでは上げないこと。
affinity_reason には判定の理由を{name}の立場から1文で書くこと。
summary にはこの判定のことを書かないこと。""")

#: ログに残す理由の字数の上限の言語ごとの表（英語は同じ1文が日本語のおよそ2.5倍の字数になる見積もり）。
#: 行の無い言語は英語の値（TECH.md §5.17）。前の版は日本語の値だった。
REASON_LIMITS = {"ja": REASON_CHARS, "en": 200}

#: 窓口の `talk["status"]` を、ログの理由へ。
STATUS_REASONS = {
    "not_sent": "the summary did not pass send_request",
    "no_structure": "the summary had no structure",
    "no_system": "the summary had no system message",
    "cannot_extend": "cannot extend the summary structure",
    "retried": "the extended summary failed and was sent as is",
    "unreadable": "no answer",
}


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（TECH.md §3.5。ローダの `state.process_store`）。"""
    return loader_state.process_store(STORE_ATTR, {"worlds": None})


# ============================================================ 部品（ゲームに触らない）
def clamp_step(value):
    """LLM の答えを -3〜+3 の整数に均す。読めなければ None（ローダの `llm.whole`）。"""
    return llm.whole(value, -STEP_LIMIT, STEP_LIMIT)


def plan_change(before, step, *, gain_per_step, loss_per_step, ceiling, gained_today):
    """`(新しい好感度, 理由)` を返す。動かさないときは `(before, 理由)`。

    | 理由 | |
    |---|---|
    | `"gain"` / `"loss"` | 動かした |
    | `"zero"` | 段が 0 |
    | `"daily"` | 今日はもう上げた |
    | `"ceiling"` | 会話で上げられる上限に届いている |
    """
    if not step:
        return before, "zero"
    if step > 0:
        if gained_today:
            return before, "daily"
        if before >= ceiling:
            return before, "ceiling"
        return min(ceiling, before + step * max(0, int(gain_per_step))), "gain"
    # 下限より下に居る相手を下限まで引き上げない（下がる判定で上がらない）。
    return max(min(before, AFFINITY_FLOOR), before + step * max(0, int(loss_per_step))), "loss"


def plan_contact(before, step, *, amount, ceiling, gained_today):
    """話すだけで上がる分。`CONTACT_CEILING` と `ceiling`（会話で上げられる上限）の低い方を越えない。

    不快にさせた会話（段が負）・好感度がマイナスの相手・今日はもう足した相手は 0。
    """
    if step < 0 or before < 0 or gained_today:
        return 0
    return max(0, min(max(0, int(amount)), min(CONTACT_CEILING, ceiling) - before))


def instruction(lang=None):
    """プロンプトの言語 `lang`（省けば今のプロンプトの言語）の決まりの文（埋める前の形）。表に無い言語は英語の文。"""
    return t(INSTRUCTION, _lang=lang or llm.prompt_language())


def reason_limit(lang=None):
    """ログに残す理由の字数の上限（プロンプトの言語 `lang` の値。省けば今のプロンプトの言語。行の無い言語は英語の値）。"""
    return t.pick(REASON_LIMITS, _lang=lang or llm.prompt_language())


action_of = talk_summary.action_of
player_engaged = talk_summary.player_engaged
with_instruction = talk_summary.with_instruction


def restore(raw, structure):
    """足した型で返ってきた答えを、元の型の形に戻す（窓口の `restore`）。"""
    return talk_summary.restore(raw, structure, ADDED_FIELDS)


# ============================================================ 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(ctx, STATE_DIRNAME, write=write)
    worlds = store["worlds"].rebind(ctx, write)

    def begin(talk):
        """この要約に判定を足すなら決まりの文、足さないなら None。"""
        npc_id, name, character = talk["npc_id"], talk["name"], talk["character"]
        if not npc_id or npc_id == "player" \
                or (modnpc.is_unhireable(npc_id) and not talk_affinity.included(talk["app"], npc_id)):
            return None
        if npcs.affinity_value(character) is None:
            write("skip: {} ({}) has no affinity".format(name, npc_id))
            return None
        if not player_engaged(talk["messages"]):
            write("skip: {} ({}) the player only opened and closed the talk".format(name, npc_id))
            return None
        # 言語はローダが渡す要約のプロンプトの言語（`talk["lang"]`）。無ければ今のプロンプトの言語
        return instruction(talk.get("lang")).format(name=name, player=talk["player"])

    def settle(talk, answer):
        """要約が返った後。判定を読んで好感度を書く。"""
        app, character = talk["app"], talk["character"]
        npc_id, name = talk["npc_id"], talk["name"]
        if answer is None:
            write("skip: {} ({}) {}{}".format(
                name, npc_id, STATUS_REASONS.get(talk["status"], talk["status"]),
                " ({})".format(talk["detail"]) if talk.get("detail") else ""))
            return
        step = clamp_step(answer.get(CHANGE_FIELD))
        reason = frames.short(str(answer.get(REASON_FIELD) or "").strip(), reason_limit(talk.get("lang")))
        if step is None:
            write("skip: {} ({}) unreadable change {!r}".format(
                name, npc_id, answer.get(CHANGE_FIELD)))
            return
        # 要約を待つ間にゲームが足した分（依頼のクリアの +20 など）を消さないよう、足す元はここで読む。
        before = npcs.affinity_value(character)
        if before is None:
            return
        day = ui.game_day(app)
        key = worlds.playthrough(app)
        with worlds.lock:
            bucket = worlds.load(key)
            once = DAILY_GAIN_ONCE and day is not None
            gained_today = bool(once and bucket.get(npc_id) == day)
            touched_today = bool(once and bucket.get(CONTACT_KEY + npc_id) == day)
        ceiling, limited_by = talk_affinity.ceiling(app, npc_id, TALK_CEILING)
        contact = plan_contact(before, step, amount=CONTACT_GAIN if GAIN_BY_TALKING else 0, ceiling=ceiling, gained_today=touched_today)
        after, why = plan_change(before + contact, step, gain_per_step=GAIN_PER_STEP,
                                 loss_per_step=LOSS_PER_STEP, ceiling=ceiling,
                                 gained_today=gained_today)
        write("judge: {} ({}) step {:+d} -> {} {} -> {} ({}){}{}".format(
            name, npc_id, step, why, before, after, reason,
            " [contact +{}]".format(contact) if contact else "",
            " [ceiling {} by {}]".format(ceiling, limited_by) if limited_by else ""))
        if after == before:
            return
        npcs.set_affinity(app, npc_id, after, character=character)
        if day is not None and (why == "gain" or contact):
            with worlds.lock:
                bucket = worlds.load(key)
                if why == "gain":
                    bucket[npc_id] = day
                if contact:
                    bucket[CONTACT_KEY + npc_id] = day
                worlds.save(key)

    talk_summary.install(ctx, write)
    talk_summary.ride(OWNER, ctx, begin, settle, {CHANGE_FIELD: int, REASON_FIELD: str})

    ctx.log("conversation affinity: installed (gain {}/step, loss {}/step, contact {}, ceiling {}, "
            "daily {}, state {})".format(GAIN_PER_STEP, LOSS_PER_STEP,
                                         CONTACT_GAIN if GAIN_BY_TALKING else "off", TALK_CEILING,
                                         "on" if DAILY_GAIN_ONCE else "off", worlds.dir_path()))
