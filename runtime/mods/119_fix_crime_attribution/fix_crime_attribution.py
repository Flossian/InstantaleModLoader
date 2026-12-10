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

プロンプトの置換（1段目）は、ローダの窓口の後の段（`prompts.window(…, late=True)`。TECH.md §5.18）が
全部の頼みに、ローカルとクラウドの両方で掛ける。
戻り値の修正（2段目）は `llm_manager` の `master_ai_*` を包むので、プロバイダに依存しない。
1段目が届かないとマーカーが出ず、2段目は既定の素通しに倒れる（VERIFICATION_LOG.md §2.41）。

送り口・言語別のモジュール・別名の後生えの見張りはローダの担当で、この MOD が持つのはどう書き換えるかだけ。
前の版はローダの `wrap_outgoing` で送り口の内側を包んでいた。`late` の段は窓口の書き換えの後に登録の新しい順で走るので、
ほかの MOD の書き換えとの重なりは前と同じ。`111_llm_prompt_replace` も同じ段を使う。

二度当たっても壊れない（`INJECT_MARKER` が本文にあれば `already_injected` で何もしない）。

## 言語ごとの目印

英語表示ではゲームが英語のプロンプトのモジュールを使い、system 文も英語になる（GAME.md §2.12.3）。
目印は日本語の文だけを持ち、今のプロンプトの言語の形はローダの `prompts.forms` が地図から引き直す
（TECH.md §5.18。`language_anchors`）。日本語のプロンプトでは日本語の目印だけを、ほかの言語では引き直した形だけを探す。
形が1つも引けない言語は書き換えない。
置き換える本文は日本語を原文にし、ほかの言語の文は `lang/<言語>.json` から引く（表に無い言語は英語。TECH.md §5.17）。
前の版は英語の目印と本文を言語ごとの表に持っていた。
目印の言語は窓口の頼みのプロンプトの言語（`p.lang`）。本文の並び全体で目印を数える見分けは前と同じ（`rewrite_prompt`）。
戻り値を直す包みは `llm.wrap_prompt` で言語別のモジュールの同じ関数にも当てる。
LLM に付けさせるマーカー（`MARK_PLAYER` / `MARK_OTHER`）は言語によらず同じなので、戻り値の直し方は1つ。
"""


from instantale_modloader import frames, i18n, llm, prompts

#: 置き換える本文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)


# 監査ログ。
# 何を書き換え、どの戻り値をどう直したかはこちらへ残す。
# 素通しした理由もここに出るので、効いていないときはまずこれを見る。
LOG_BASENAME = "crime_attribution_fix.log"
#: 窓口の持ち主（`prompts.window`）。
OWNER = "119_fix_crime_attribution"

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
INJECT_MARKER = i18n.mark("【犯罪帰属MOD】")

# 置換の目印。
# ゲーム側の system 文から1字も違わず写したもの。
# facilitator と summarizer のどちらの並びかも、目印が何個あるかで見分ける。
# ゲームがこの文を変えると数が合わなくなり、素通し（`not_target`）へ倒れる。
#
# 逮捕の説明はゲームの更新で文面が変わった。
# 自由行動の facilitator は新しい文面を送る。
# ゲームの中には旧い文面も3か所残っていて、会話中・クエスト中の facilitator はそちらと見られる。
# どちらか片方だけでは残りの経路が素通しになるので、新旧の両方を目印にする。
# 逮捕の効果（目印の後ろ半分）は、置き換えた本文にも残す（`facilitator_replacement`）。
ARREST_EFFECT = i18n.mark("衛兵が現れ、プレイヤーを逮捕しにかかる。")
ARREST_ANCHOR = "- arrest_player: " + ARREST_EFFECT

# 旧い文面の効果は「逮捕する」と「懲役刑を受ける」の2文。後ろを落とすと逮捕を選ぶ重さが LLM に届かない。
ARREST_EFFECT_OLD = i18n.mark("プレイヤーを逮捕する。懲役刑を受けることになる。")
ARREST_ANCHOR_OLD = "- arrest_player: " + ARREST_EFFECT_OLD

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
# どれも日本語を原文にし、ほかの言語の文は `lang/<言語>.json` から引く（`{marker}` などは引いた後に埋める）。
ATTRIBUTION_RULES_TEXT = i18n.mark(
    "\n{marker}\n"
    "【犯罪主体の判定 ― 最優先】\n"
    "- 会話ログの各行がプレイヤー名で始まっていても、それだけでプレイヤーが"
    "行為を実行したとみなしてはならない。入力欄の話者ではなく、物語上の実行主体を判定する。\n"
    "- プレイヤー本人が違法行為を実行、共謀、教唆、または強要した場合だけ player とする。\n"
    "- NPC がプレイヤーや第三者を加害した場合、第三者同士の出来事、プレイヤー不在の"
    "出来事、プレイヤーが観測・叙述・会話・助言しただけの場合は other_or_none とする。\n"
)

# 逮捕の目印の置き換え先の頭（`{effect}` は元の文面の逮捕の効果）と、think にマーカーを付けさせる行。
FACILITATOR_HEAD = i18n.mark(
    "- arrest_player: プレイヤー本人が違法行為を実行、共謀、教唆、または強要し、"
    "逮捕が相応しい場合に限り{effect}NPC や第三者の犯罪、"
    "プレイヤーが被害者・観測者・叙述者にすぎない場合には使用しない。"
)
THINK_MARK_RULE = i18n.mark(
    "- think の先頭には、判定結果として必ず {player} または {other}"
    " のどちらか一つを付ける。これは一時的な機械判定用マーカーである。\n"
)

# 評判低下の目印の置き換え先の頭と、summary にマーカーを付けさせる行。
SUMMARIZER_HEAD = i18n.mark(
    "- lawfulness_loss: 物語上でプレイヤー本人が違法行為を実行、共謀、教唆、"
    "または強要し、その結果を外部が感知した場合だけ1-10を指定する。"
    "NPC や第三者の犯罪、プレイヤーが被害者・観測者・叙述者にすぎない場合、"
    "プレイヤー不在の出来事、違法でない行動、隠しおおせた行動は必ず0とする。"
    "1がただの嫌がらせ、5が暴行などの軽犯罪、10が凶悪犯罪。"
)
SUMMARY_MARK_RULE = i18n.mark(
    "- summary の先頭には、判定結果として必ず {player} または {other}"
    " のどちらか一つを付ける。これは一時的な機械判定用マーカーであり、"
    "物語本文の一部ではない。\n"
)


def attribution_rules(lang="ja"):
    """言語 `lang` の、行為主体の判定の指示（印つき）。"""
    return t(ATTRIBUTION_RULES_TEXT, _lang=lang, marker=t(INJECT_MARKER, _lang=lang))


def facilitator_replacement(effect, lang="ja"):
    """逮捕の目印を置き換える本文（言語 `lang`）。

    `effect` は元の文面が書いている逮捕の効果（言語 `lang` の文）で、目印ごとに違う。
    新しい文面の「衛兵が現れる」を消すと、ゲームが説明している効果が LLM に届かなくなる。
    """
    return (t(FACILITATOR_HEAD, _lang=lang, effect=effect)
            + attribution_rules(lang)
            + t(THINK_MARK_RULE, _lang=lang, player=MARK_PLAYER, other=MARK_OTHER))


def summarizer_replacement(lang="ja"):
    """評判低下の目印を置き換える本文（言語 `lang`）。"""
    return (t(SUMMARIZER_HEAD, _lang=lang)
            + attribution_rules(lang)
            + t(SUMMARY_MARK_RULE, _lang=lang, player=MARK_PLAYER, other=MARK_OTHER))


ATTRIBUTION_RULES = attribution_rules()
FACILITATOR_REPLACEMENT = facilitator_replacement(ARREST_EFFECT)
FACILITATOR_REPLACEMENT_OLD = facilitator_replacement(ARREST_EFFECT_OLD)
SUMMARIZER_REPLACEMENT = summarizer_replacement()

# 逮捕の目印と、それぞれの置き換え先。
FACILITATOR_ANCHORS = (
    (ARREST_ANCHOR, FACILITATOR_REPLACEMENT),
    (ARREST_ANCHOR_OLD, FACILITATOR_REPLACEMENT_OLD),
)


_ANCHORS = {}


def language_anchors(lang):
    """言語 `lang` の目印の組（印・逮捕の目印の形と置き換え先・評判低下の目印の形と置き換え先）。

    目印の形は `prompts.forms`（TECH.md §5.18）。日本語の目印で英語のプロンプトを探さず、
    ほかの形を含む長い形も外す（含まれる側で数えれば足り、両方を数えると1か所が2つに見える）。
    目印の形が1つも引けない言語は None（書き換えない）。言語ごとに1回だけ作る。
    """
    if lang in _ANCHORS:
        return _ANCHORS[lang]
    facilitator = tuple((form, facilitator_replacement(effect, lang))
                        for anchor, effect in ((ARREST_ANCHOR, t(ARREST_EFFECT, _lang=lang)),
                                               (ARREST_ANCHOR_OLD, t(ARREST_EFFECT_OLD, _lang=lang)))
                        for form in prompts.forms(anchor, lang))
    summarizer = tuple((form, summarizer_replacement(lang)) for form in prompts.forms(LAW_ANCHOR, lang))
    entry = None
    if facilitator or summarizer:
        entry = {"marker": t(INJECT_MARKER, _lang=lang), "facilitator": facilitator, "summarizer": summarizer}
    _ANCHORS[lang] = entry
    return entry


#: 自己検査で試す言語（原文と、訳の表を持つ言語。`Translator.languages`、TECH.md §5.17）。
CHECK_LANGS = ("ja",) + tuple(t.languages())

#: 書き換え済みの印の全部。どの言語の印があっても二度目は書き換えない。
INJECT_MARKERS = tuple(dict.fromkeys(t(INJECT_MARKER, _lang=code) for code in CHECK_LANGS))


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

    `lang` は目印の言語。省けば今送っている頼みの言語（`llm.request_language()`。送り口の外では今のプロンプトの言語）。
    その言語の目印の形が引けなければ（`language_anchors` が None）書き換えない。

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

    anchors = language_anchors(lang or llm.request_language())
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


def rewrite_prompt(prompt, rewrite, site):
    """窓口のプロンプト `prompt`（`prompts.Prompt`）の本文の並びを `rewrite(texts, site)` に1回通し、返った並びで替える。

    `texts` は空でない本文だけ（前の版の `wrap_outgoing` の `rewrite` と同じ形）。並びの長さが違えば替えない。
    目印の数は並び全体で数えるので、本文を1つずつ別々に通さない（`rewrite_texts`）。替えた発言の数を返す。
    """
    texts = [turn["content"] for turn in prompt.messages
             if isinstance(turn, dict) and isinstance(turn.get("content"), str) and turn["content"]]
    if not texts:
        return 0
    result = rewrite(texts, site)
    if result is None:
        return 0
    result = list(result)
    if len(result) != len(texts):
        return 0
    replies = iter(result)
    return prompt.each(lambda text: next(replies) if text else None)


def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    # 起動時の自己検査。
    # 目印を1つだけ置いた並びを自分で書き換えてみて、
    # 目印ごとに見分けた側で当たること、印が入ること、二度目が素通しになることを確かめる。
    # 逮捕の目印も新旧それぞれ試す（片方だけ当たらない、を起動時に見つけるため）。
    # 目印は原文と訳の表を持つ言語（`CHECK_LANGS`）の組の全部を、その言語を指定して試す。
    # 落ちたら MOD ごと止める。
    # プロンプトだけ書き換わってマーカーが出ない、という中途半端に効いた状態を作らないため。
    # ゲームが文面を変えたことはここでは分からない。そちらは `anchor_drift` で残す。
    check_kind, check_reason = None, None
    verified = True
    entries = [(check_lang, language_anchors(check_lang)) for check_lang in CHECK_LANGS]
    checks = [(check_lang, entry["marker"], check_anchor, expected_kind)
              for check_lang, entry in entries if entry is not None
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

    def rewrite(texts, site, lang=None):
        """窓口（`edit`）から呼ばれる。書き換えないときは None。

        `site` は頼みの名前（ログへそのまま出す）。`lang` は頼みのプロンプトの言語（窓口の `p.lang`）。
        前の版は `wrap_outgoing` の送り口の名前（ローカルの3点とクラウドの別名）だった。
        """
        if not state["enabled"]:
            return None
        new_texts, kind, reason = rewrite_texts(texts, lang)
        if kind is not None:
            state["rewrites"] += 1
            write("prompt {} rewritten at {} (count={})".format(
                kind, site, state["rewrites"]))
            return new_texts
        if reason not in ("not_target", "already_injected"):
            note_once(site + ":" + reason, "prompt unchanged at {}: {}".format(site, reason))
        return None

    # プロンプトを書き換える口はローダの窓口の後の段（`prompts.window(…, late=True)`。TECH.md §5.18）。全部の頼みに当てる。
    # 送り口・言語別のモジュール・ローカルとクラウドの別はそちらの担当。
    # 前の版は `wrap_outgoing` で送り口の内側を包んでいた。`late` の段は窓口の書き換えの後に登録の新しい順で走るので、
    # ほかの MOD の書き換えとの重なりは前と同じ。
    @prompts.window(OWNER, ctx, None, write=write, late=True).edit
    def edit(p):
        rewrite_prompt(p, lambda texts, site: rewrite(texts, site, p.lang), p.manager or "*")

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
        # 掛かった所を起動ログに出す（送り口はローダの窓口が包む）。
        ctx.log("crime attribution fix installed; prompt sites {}; log {}".format(
            "every request (prompts window, late)", log_path))
    else:
        ctx.log("crime attribution fix self-check failed: {!r}/{!r}".format(
            check_kind, check_reason), level="ERROR")
