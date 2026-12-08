# -*- coding: utf-8 -*-
"""NPC の犯罪をプレイヤーへ帰属する誤判定を防ぐ。

ゲームの自由行動は facilitator が処理を決め、
その結果を summarizer が記憶と `lawfulness_loss` にまとめる。
実測では facilitator が「プレイヤーは介入していない」と判断して
`process=[]` を返した直後、summarizer だけが `lawfulness_loss=10` を返し、
プレイヤーが犯罪者になった。

この MOD は二段で防ぐ。

1. 実測済み system 文を置換し、行為主体を明示的に判定させる。
2. LLM が出した機械可読マーカーが `other_or_none` の場合だけ、
   manager の戻り値から評判低下と逮捕を除く。

マーカー欠落・未知の戻り値・書換失敗では従来結果を維持する。
本物の犯罪を推測で消すより、誤判定を残して監査ログに出す方を選ぶ。

## 二段のうち、どちらがどの経路で効くか

プロンプトの置換（1段目）は、ローダの `wrap_outgoing` がローカルとクラウドの両方に掛ける。
戻り値の修正（2段目）は `llm_manager` の `master_ai_*` を包むので、プロバイダに依存しない。
1段目が届かないとマーカーが出ず、2段目は既定の素通しに倒れる（VERIFICATION_LOG.md §2.41）。

仕掛ける場所は `instantale_modloader.llm` が持っている（TECH.md
§3.2.3 の「写して回るものが出たら、それはローダの語彙」）。
ローカルの3点とクラウドの `llm_manager` 別名、
別名の後生えの見張りまでそちらの担当で、この MOD が持つのはどう書き換えるかだけ。
`111_llm_prompt_replace` も同じ口を使う。

二度当たっても壊れない（`INJECT_MARKER` が本文にあれば
`already_injected` で何もしない）ので、印が届かない別スレッド経路でも安全。

## 言語ごとの目印

英語表示ではゲームが英語のプロンプトのモジュールを使い、system 文も英語になる（GAME.md §2.12.3）。
目印と置き換える本文は言語ごとに持ち（`LANGUAGE_ANCHORS`）、今のプロンプトの言語の組を
`llm.for_language` で引く。組の無い言語は書き換えない（日本語の目印で英語の文を探さない）。
戻り値を直す包みは `llm.wrap_prompt` で言語別のモジュールの同じ関数にも当てる。
LLM に付けさせるマーカー（`MARK_PLAYER` / `MARK_OTHER`）は言語によらず同じなので、戻り値の直し方は1つ。
"""


from instantale_modloader import frames, llm
from instantale_modloader.llm import wrap_outgoing


# 監査ログ。
# 何を書き換え、どの戻り値をどう直したかはこちらへ残す。
# 素通しした理由もここに出るので、効いていないときはまずこれを見る。
LOG_BASENAME = "crime_attribution_fix.log"

# 戻り値を直す相手。
# 同じ facilitator でも、会話中・クエスト中と場面ごとに入口が分かれている。
# 名前を並べて同じ包みを掛ける（無い名前は `required=False` で見送る）。
FACILITATOR_TARGETS = (
    "master_ai_facilitator",
    "master_ai_facilitator_from_conversation",
    "master_ai_facilitator_in_quest",
    "master_ai_faciltiator_from_conversation_in_quest",  # ゲーム側の綴り
)

# `lawfulness_loss` を返す側。
# 誤帰属がエリア内の評判低下として残るのはこちら。
SUMMARIZER_TARGETS = (
    "master_ai_process_summarizer",
    "master_ai_process_summarizer_in_conversation",
    "master_ai_process_summarizer_in_conversation_in_quest",
    "master_ai_process_summarizer_in_quest",
    "master_ai_process_summarizer_with_no_recipients",
)

# LLM に付けさせる機械可読マーカー。
# 判定を運ぶためだけのものなので、読み取った時点で本文から外す（`actor_and_clean`）。
MARK_PLAYER = "【crime_actor:player】"
MARK_OTHER = "【crime_actor:other_or_none】"

# 書き換え済みのプロンプトに置く印。
# 同じ並びへ二度当たっても壊れないのは、これを見て何もしないから（`rewrite_texts`）。
INJECT_MARKER = "【犯罪帰属MOD】"

# 置換の目印。
# ゲーム側の system 文から1字も違わず写したもの。
# facilitator と summarizer のどちらの並びかも、目印が何個あるかで見分ける。
# ゲームがこの文を変えると数が合わなくなり、素通し（`not_target`）へ倒れる。
#
# 逮捕の説明はゲームの更新で文面が変わった。
# 自由行動の facilitator は新しい文面を送る。
# ゲームの中には旧い文面も3か所残っていて、会話中・クエスト中の facilitator はそちらと見られる。
# どちらか片方だけでは残りの経路が素通しになるので、新旧の両方を目印にする。
ARREST_ANCHOR = (
    "- arrest_player: 衛兵が現れ、プレイヤーを逮捕しにかかる。"
)

ARREST_ANCHOR_OLD = (
    "- arrest_player: プレイヤーを逮捕する。懲役刑を受けることになる。"
)

# 目印は合っていないが逮捕の説明はある、を見分けるための頭。
# ゲームがまた文面を変えたときに `anchor_drift` として記録へ出す。
ARREST_HEAD = "- arrest_player:"

LAW_ANCHOR = (
    "- lawfulness_loss: プレイヤーの行動結果が犯罪または著しく非道徳的な内容であり、"
    "それを外部が感知していた場合、1-10の尺度でエリア内の評判低下量を決定する。"
    "1がただの嫌がらせ、5が暴行などの軽犯罪、10が凶悪犯罪。"
    "悪事をしてもうまく隠しおおせたか、そもそも違法にあたらない行動であった場合には"
    "0と指定すること。"
)

# 目印を置き換える本文。
# 元の指示（逮捕、評判低下の説明）はそのまま残し、
# 行為主体の判定と、判定結果をマーカーで出させる指示を足す。
ATTRIBUTION_RULES = (
    "\n{marker}\n"
    "【犯罪主体の判定 ― 最優先】\n"
    "- 会話ログの各行がプレイヤー名で始まっていても、それだけでプレイヤーが"
    "行為を実行したとみなしてはならない。入力欄の話者ではなく、物語上の実行主体を判定する。\n"
    "- プレイヤー本人が違法行為を実行、共謀、教唆、または強要した場合だけ player とする。\n"
    "- NPC がプレイヤーや第三者を加害した場合、第三者同士の出来事、プレイヤー不在の"
    "出来事、プレイヤーが観測・叙述・会話・助言しただけの場合は other_or_none とする。\n"
).format(marker=INJECT_MARKER)


def facilitator_replacement(effect):
    """逮捕の目印を置き換える本文。

    `effect` は元の文面が書いている逮捕の効果で、目印ごとに違う。
    新しい文面の「衛兵が現れる」を消すと、ゲームが説明している効果が LLM に届かなくなる。
    """
    return (
        "- arrest_player: プレイヤー本人が違法行為を実行、共謀、教唆、または強要し、"
        "逮捕が相応しい場合に限り" + effect + "NPC や第三者の犯罪、"
        "プレイヤーが被害者・観測者・叙述者にすぎない場合には使用しない。"
        + ATTRIBUTION_RULES
        + "- think の先頭には、判定結果として必ず "
        + MARK_PLAYER
        + " または "
        + MARK_OTHER
        + " のどちらか一つを付ける。これは一時的な機械判定用マーカーである。\n"
    )


FACILITATOR_REPLACEMENT = facilitator_replacement("衛兵が現れ、プレイヤーを逮捕しにかかる。")

# 旧い文面の効果は「逮捕する」と「懲役刑を受ける」の2文。後ろを落とすと逮捕を選ぶ重さが LLM に届かない。
FACILITATOR_REPLACEMENT_OLD = facilitator_replacement("プレイヤーを逮捕する。懲役刑を受けることになる。")

# 逮捕の目印と、それぞれの置き換え先。
FACILITATOR_ANCHORS = (
    (ARREST_ANCHOR, FACILITATOR_REPLACEMENT),
    (ARREST_ANCHOR_OLD, FACILITATOR_REPLACEMENT_OLD),
)

SUMMARIZER_REPLACEMENT = (
    "- lawfulness_loss: 物語上でプレイヤー本人が違法行為を実行、共謀、教唆、"
    "または強要し、その結果を外部が感知した場合だけ1-10を指定する。"
    "NPC や第三者の犯罪、プレイヤーが被害者・観測者・叙述者にすぎない場合、"
    "プレイヤー不在の出来事、違法でない行動、隠しおおせた行動は必ず0とする。"
    "1がただの嫌がらせ、5が暴行などの軽犯罪、10が凶悪犯罪。"
    + ATTRIBUTION_RULES
    + "- summary の先頭には、判定結果として必ず "
    + MARK_PLAYER
    + " または "
    + MARK_OTHER
    + " のどちらか一つを付ける。これは一時的な機械判定用マーカーであり、"
    "物語本文の一部ではない。\n"
)


# ---------------------------------------------------------------- 英語のプロンプト
# 英語の印。ゲームの英語のプロンプトの見出し（【Authority】など）と同じ形にした。
INJECT_MARKER_EN = "【Crime attribution MOD】"

# 英語の目印。ゲームの英語のモジュールの system 文から1字も違わず写したもの。
# 逮捕の説明は日本語と同じく新旧の2つの文面がある（旧い文面は会話中・クエスト中の facilitator と見られる）。
ARREST_ANCHOR_EN = "- arrest_player: Guards appear and attempt to arrest the player."

ARREST_ANCHOR_OLD_EN = "- arrest_player: Arrest the player. They will receive a prison sentence."

# 評判低下の説明は、日本語では3か所とも同じ文だが、英語では3つの言い回しに分かれている。
# 先頭は自由行動の summarizer が送る文面。残りの2つはゲームが持つ同じ行の別の言い回し。
LAW_ANCHORS_EN = (
    "- lawfulness_loss: If the player's actions amounted to a crime or were severely immoral,"
    " and this was noticed by outsiders, decide the amount of reputation loss in the area on a 1–10 scale."
    " 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
    "- lawfulness_loss: If the result of the player's actions constitutes a crime or is markedly immoral,"
    " and this has been perceived by outsiders, determine the amount of reputation loss within the area"
    " on a scale of 1–10. 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
    "- lawfulness_loss: If the result of the player's actions constitutes a crime or is markedly immoral,"
    " and this has been perceived by outsiders, determine the amount of reputation loss within the area"
    " on a 1–10 scale. 1 is a minor offense, 10 is a heinous crime."
    " If the wrongdoing was successfully concealed, or the action was not illegal at all, specify 0.",
)

# `ATTRIBUTION_RULES` の英語の文。
ATTRIBUTION_RULES_EN = (
    "\n{marker}\n"
    "【Who committed the crime (top priority)】\n"
    "- Even if a line in the conversation log begins with the player's name, do not take that alone"
    " to mean the player carried out the act. Judge who actually performed the act in the story,"
    " not who is speaking in the input field.\n"
    "- Choose player only if the player personally committed, conspired in, incited, or coerced"
    " the illegal act.\n"
    "- Choose other_or_none if an NPC harmed the player or a third party, if the event was between"
    " third parties, if the player was not present, or if the player only observed, narrated,"
    " talked, or gave advice.\n"
).format(marker=INJECT_MARKER_EN)


def facilitator_replacement_en(effect):
    """`facilitator_replacement` の英語の文。`effect` は元の文面が書いている逮捕の効果。"""
    return (
        "- arrest_player: Use only when the player personally committed, conspired in, incited,"
        " or coerced an illegal act and an arrest is appropriate. " + effect
        + " Do not use it for crimes by NPCs or third parties, or when the player is only a victim,"
        " an observer, or a narrator."
        + ATTRIBUTION_RULES_EN
        + "- At the very start of think, always put exactly one of "
        + MARK_PLAYER
        + " or "
        + MARK_OTHER
        + " as the result of this judgment. It is a temporary marker for machine processing.\n"
    )


FACILITATOR_REPLACEMENT_EN = facilitator_replacement_en(
    "Guards appear and attempt to arrest the player.")

FACILITATOR_REPLACEMENT_OLD_EN = facilitator_replacement_en(
    "Arrest the player. They will receive a prison sentence.")

SUMMARIZER_REPLACEMENT_EN = (
    "- lawfulness_loss: Specify 1–10 only if, in the story, the player personally committed,"
    " conspired in, incited, or coerced an illegal act and outsiders noticed the result."
    " Always specify 0 for crimes by NPCs or third parties, when the player is only a victim,"
    " an observer, or a narrator, for events the player was not present for, for actions that are"
    " not illegal, and for wrongdoing that was successfully concealed."
    " 1 is a minor offense, 10 is a heinous crime."
    + ATTRIBUTION_RULES_EN
    + "- At the very start of summary, always put exactly one of "
    + MARK_PLAYER
    + " or "
    + MARK_OTHER
    + " as the result of this judgment. It is a temporary marker for machine processing,"
    " not part of the story text.\n"
)

#: 言語コード → 目印の組（印・逮捕の目印と置き換え先・評判低下の目印と置き換え先）。
#: 今のプロンプトの言語の組を `llm.for_language` で引く。組の無い言語は書き換えない（docstring の「言語ごとの目印」）。
LANGUAGE_ANCHORS = {
    "ja": {
        "marker": INJECT_MARKER,
        "facilitator": FACILITATOR_ANCHORS,
        "summarizer": ((LAW_ANCHOR, SUMMARIZER_REPLACEMENT),),
    },
    "en": {
        "marker": INJECT_MARKER_EN,
        "facilitator": (
            (ARREST_ANCHOR_EN, FACILITATOR_REPLACEMENT_EN),
            (ARREST_ANCHOR_OLD_EN, FACILITATOR_REPLACEMENT_OLD_EN),
        ),
        "summarizer": tuple((anchor, SUMMARIZER_REPLACEMENT_EN) for anchor in LAW_ANCHORS_EN),
    },
}

#: 書き換え済みの印の全部。どの言語の印があっても二度目は書き換えない。
INJECT_MARKERS = tuple(entry["marker"] for entry in LANGUAGE_ANCHORS.values())


# 戻り値から項目を1つ読むのは `frames.field`。
# LLM 処理の戻り値が dict なのか属性を持つオブジェクトなのかは決めつけない。


def _set(container, name, value):
    """戻り値の項目を書き換える。書けたときだけ True。

    読み取り専用の形へ当たることがあるので、書けたかどうかを読み返して確かめる。
    呼び出し側はこれが False なら素通しへ倒れる。
    書けていないのに直したことにしないため。
    """
    try:
        if isinstance(container, dict):
            container[name] = value
            return True
        setattr(container, name, value)
        return getattr(container, name, None) == value
    except Exception:
        return False


def shape_of(value):
    """監査ログ用に、戻り値の形だけを短く書き出す。

    中身は書かない（会話の本文がそのままログへ流れる）。
    知らない形が来たときに、次にどこを見ればよいかが分かる程度に留める。
    """
    if isinstance(value, dict):
        return "dict{" + ", ".join(sorted(str(k) for k in value)[:8]) + "}"
    if isinstance(value, (list, tuple)):
        return "{}[{}]".format(type(value).__name__, len(value))
    try:
        fields = sorted(vars(value))[:8]
    except Exception:
        fields = []
    return "{}({})".format(type(value).__name__, ", ".join(fields))


def actor_and_clean(text):
    """先頭マーカーを `(actor, マーカー除去後)` にする。無ければ `(None, text)`。

    マーカーは判定を運ぶだけのものなので、読み取ったら本文から外す。
    残すと think や summary に混ざったまま記憶へ入る。
    先頭の空白は元の位置に戻し、本文の見た目は変えない。
    """
    if not isinstance(text, str):
        return None, text
    stripped = text.lstrip()
    prefix = text[:len(text) - len(stripped)]
    if stripped.startswith(MARK_PLAYER):
        return "player", prefix + stripped[len(MARK_PLAYER):].lstrip()
    if stripped.startswith(MARK_OTHER):
        return "other_or_none", prefix + stripped[len(MARK_OTHER):].lstrip()
    return None, text


def process_type(item):
    """処理1件の種類。並びの中身も dict とは限らないので `frames.field` 越しに引く。"""
    return frames.field(item, "type")


def postprocess_facilitator(result):
    """明示的に他者犯罪と判定された場合だけ `arrest_player` を除く。

    戻り値は `(結果, 理由, 除いた件数)` で、理由はそのまま監査ログの語彙になる。
    マーカーが無い・書き戻せない・`process` が知らない形、
    のどれに当たっても従来の結果をそのまま返す。
    """
    actor, cleaned = actor_and_clean(frames.field(result, "think"))
    if actor is None:
        return result, "marker_missing", 0
    if not _set(result, "think", cleaned):
        return result, "think_not_writable", 0
    if actor != "other_or_none":
        return result, "player_keep", 0

    process = frames.field(result, "process")
    if not isinstance(process, (list, tuple)):
        return result, "process_unknown", 0
    kept = [item for item in process if process_type(item) != "arrest_player"]
    removed = len(process) - len(kept)
    if not removed:
        return result, "other_no_arrest", 0
    replacement = tuple(kept) if isinstance(process, tuple) else kept
    if not _set(result, "process", replacement):
        return result, "process_not_writable", 0
    return result, "other_arrest_removed", removed


def postprocess_summarizer(result):
    """明示的に他者犯罪と判定された場合だけ `lawfulness_loss` を 0 にする。

    戻り値は `(結果, 理由, 直す前の値)`。
    真偽値を先に弾いてから数として見る（True は 1 として通ってしまう）。
    """
    actor, cleaned = actor_and_clean(frames.field(result, "summary"))
    if actor is None:
        return result, "marker_missing", None
    if not _set(result, "summary", cleaned):
        return result, "summary_not_writable", None

    loss = frames.field(result, "lawfulness_loss")
    if actor != "other_or_none":
        return result, "player_keep", loss
    if not frames.is_number(loss):
        return result, "loss_unknown", loss
    if loss <= 0:
        return result, "other_zero", loss
    if not _set(result, "lawfulness_loss", 0):
        return result, "loss_not_writable", loss
    return result, "other_loss_zeroed", loss


def rewrite_texts(texts, lang=None):
    """出ていく文章の並びのうち、対象 system 文だけを置換する。

    `(新しい並び, kind, reason)`。
    書き換えないときは渡された並びをそのまま返す（`kind` は None）。
    messages の組み直しはローダ側（`instantale_modloader.llm`）の担当なので、
    ここは文字列の並びしか見ない。

    `lang` は目印の言語。省けば今のプロンプトの言語（`llm.prompt_language()`）。
    その言語の組（`LANGUAGE_ANCHORS`）が無ければ書き換えない。

    どちらの目印が何個あるかで facilitator / summarizer を見分ける。
    片方がちょうど1つ、もう片方が0のときだけ書き換える。
    逮捕の目印は新旧の文面を合わせて数える（両方が1つずつなら知らない形）。
    評判低下の目印も、言い回しの違う文面を合わせて数える。
    数が合わないものは知らない形なので、素通しして理由を残す。
    """
    if not isinstance(texts, (list, tuple)):
        return texts, None, "not_list"
    contents = [text for text in texts if isinstance(text, str)]
    blob = "\n".join(contents)
    if any(marker in blob for marker in INJECT_MARKERS):
        return texts, None, "already_injected"

    anchors = llm.for_language(LANGUAGE_ANCHORS, lang)
    if anchors is None:
        # 目印を持たない言語。逮捕の説明があれば、効いていないことを記録へ出す。
        if ARREST_HEAD in blob:
            return texts, None, "no_anchors_for_language"
        return texts, None, "not_target"

    arrest_hits = [(anchor, replacement) for anchor, replacement in anchors["facilitator"]
                   for _ in range(blob.count(anchor))]
    law_hits = [(anchor, replacement) for anchor, replacement in anchors["summarizer"]
                for _ in range(blob.count(anchor))]
    arrest_count = len(arrest_hits)
    law_count = len(law_hits)
    if arrest_count == 1 and law_count == 0:
        (anchor, replacement), kind = arrest_hits[0], "facilitator"
    elif law_count == 1 and arrest_count == 0:
        (anchor, replacement), kind = law_hits[0], "summarizer"
    elif arrest_count == 0 and law_count == 0:
        # 逮捕の説明はあるのに目印が合わないのは、ゲームが文面を変えたとき。
        # `not_target` に混ぜるとログに出ず、効いていないことに気付けない。
        if ARREST_HEAD in blob:
            return texts, None, "anchor_drift"
        return texts, None, "not_target"
    else:
        return texts, None, "ambiguous_anchor"

    rewritten = []
    changed = 0
    for text in texts:
        if not isinstance(text, str) or anchor not in text:
            rewritten.append(text)
            continue
        rewritten.append(text.replace(anchor, replacement, 1))
        changed += 1
    if changed != 1:
        return texts, None, "anchor_change_count_{}".format(changed)
    return rewritten, kind, "rewritten"


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    # 起動時の自己検査。
    # 目印を1つだけ置いた並びを自分で書き換えてみて、
    # 目印ごとに見分けた側で当たること、印が入ること、二度目が素通しになることを確かめる。
    # 逮捕の目印も新旧それぞれ試す（片方だけ当たらない、を起動時に見つけるため）。
    # 目印は言語ごとの組（`LANGUAGE_ANCHORS`）の全部を、その言語を指定して試す。
    # 落ちたら MOD ごと止める。
    # プロンプトだけ書き換わってマーカーが出ない、という中途半端に効いた状態を作らないため。
    # ゲームが文面を変えたことはここでは分からない。そちらは `anchor_drift` で残す。
    check_kind, check_reason = None, None
    verified = True
    checks = [(check_lang, entry["marker"], check_anchor, expected_kind)
              for check_lang, entry in LANGUAGE_ANCHORS.items()
              for expected_kind in ("summarizer", "facilitator")
              for check_anchor, _replacement in entry[expected_kind]]
    for check_lang, check_marker, check_anchor, expected_kind in checks:
        rewritten, check_kind, check_reason = rewrite_texts([check_anchor], check_lang)
        if not (check_kind == expected_kind
                and check_reason == "rewritten"
                and check_marker in rewritten[0]
                and check_anchor not in rewritten[0]
                and rewrite_texts(rewritten, check_lang)[2] == "already_injected"):
            verified = False
            break
    state = {
        "enabled": verified,    # 自己検査に通ったか。落ちていれば何もしない
        "rewrites": 0,          # 書き換えた回数（ログの通し番号）
    }

    write = ctx.logger(LOG_BASENAME)
    # 素通しの理由は場所と理由の組ごとに1度だけ残す（毎回の推論で溢れさせない）。
    note_once = ctx.once(write)

    def rewrite(texts, site):
        """ローダから呼ばれる。書き換えないときは None。

        `site` はどの送り口を通ったか。
        ローカルの3点とクラウドの別名を見分けるためにログへそのまま出す。
        """
        if not state["enabled"]:
            return None
        new_texts, kind, reason = rewrite_texts(texts)
        if kind is not None:
            state["rewrites"] += 1
            write("prompt {} rewritten at {} (count={})".format(
                kind, site, state["rewrites"]))
            return new_texts
        if reason not in ("not_target", "already_injected"):
            note_once(site + ":" + reason, "prompt unchanged at {}: {}".format(site, reason))
        return None

    # プロンプトを書き換える口はローダが持っている。
    # ローカルの3点もクラウドの別名も、別名が後から生えたときの掛け直しもそちらの担当。
    # 掛け直しの時点はローダが `modloader.log` に `late-armed on` で残すので、こちらの記録には写さない。
    hooks = wrap_outgoing(ctx, rewrite, label="crime attribution fix")

    def wrap_facilitator(name):
        """`name` の戻り値を後から直す包みを1つ掛ける。

        素の処理はそのまま呼ぶ。
        直すのは戻ってきた後だけなので、マーカーが無ければ結果は素のままになる。
        言語別のモジュールの同じ関数にも当てる（`llm.wrap_prompt`）。
        """
        @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:{}".format(name), required=False)
        def facilitator(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            if not state["enabled"]:
                return result
            try:
                result, reason, removed = postprocess_facilitator(result)
                # ログは動きがあったときだけ。
                # この2つは毎回の推論で出るので、逮捕を除いたときにしか残さない。
                if removed or reason not in ("player_keep", "other_no_arrest"):
                    write("{}: {} removed={} shape={}".format(
                        name, reason, removed, shape_of(result)))
            except Exception:
                ctx.log_exc("crime attribution fix: {} postprocess failed".format(name))
            return result
        return facilitator

    def wrap_summarizer(name):
        """`name` の戻り値を後から直す包みを1つ掛ける（`lawfulness_loss` の側。言語別のモジュールにも）。"""
        @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:{}".format(name), required=False)
        def summarizer(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            if not state["enabled"]:
                return result
            try:
                result, reason, previous = postprocess_summarizer(result)
                # `player_keep` は毎回の推論で出るので、
                # 評判低下が実際に付いた回だけ残す。
                if reason != "player_keep" or previous:
                    write("{}: {} previous_loss={!r} shape={}".format(
                        name, reason, previous, shape_of(result)))
            except Exception:
                ctx.log_exc("crime attribution fix: {} postprocess failed".format(name))
            return result
        return summarizer

    for target_name in FACILITATOR_TARGETS:
        wrap_facilitator(target_name)
    for target_name in SUMMARIZER_TARGETS:
        wrap_summarizer(target_name)

    if verified:
        # 掛かった送り口を起動ログに出す。
        # クラウドの別名は起動の時点ではまだ無いことがあり、そのときは後から掛かる。
        armed = hooks.armed()
        ctx.log("crime attribution fix installed; prompt sites {}; log {}".format(
            ", ".join(armed) if armed else "none yet (waiting for the alias)",
            log_path))
    else:
        ctx.log("crime attribution fix self-check failed: {!r}/{!r}".format(
            check_kind, check_reason), level="ERROR")
