# -*- coding: utf-8 -*-
"""引退のエピローグの決まり。ゲームにも Kivy にも触らない。

ゲームのエピローグのプロンプトは、役所で身分を買った主人公のために書かれている。
引退では、身分を買ったことを述べる文を引退の文に替え、「冒険者とは使い捨ての肉体労働者」という前提の文を外す。
"""
import re

from instantale_modloader import i18n

#: エピローグを書くゲームの頼み（見込みの評価と、本文の生成）。
EVALUATOR, GENERATOR = "epilogue_pre_evaluator", "epilogue_generator"

#: 冒険者の身分の前提。言語ごとに、評価の形と生成の形（見出しごと）。
PREMISE = {
    "ja": re.compile(r"この世界の前提として、冒険者とは.*?認められるためだ。"
                     r"|【前提】\s*- 冒険者とは.*?認められるためだ。\s*", re.S),
    "en": re.compile(r"In this world, adventurers are extremely dangerous.*?full citizens of the nation\.\s*"
                     r"|【Premise】\s*- In this world, adventurers are.*?full citizens of the nation\.\s*", re.S),
    "zh-Hant": re.compile(r"本世界的前提是：冒險者是.*?受限制的勞動。"
                          r"|【前提】\s*- 冒險者是.*?受限制的勞動。\s*", re.S),
}
#: 身分を買ったことを述べる文。後ろの「そして残された人生の生き方として…」は残す。
BOUGHT = {
    "ja": re.compile(r"今、プレイヤー(?:キャラ)?は役所に莫大な料金を支払って.*?(?=そして残された人生の生き方として)", re.S),
    "en": re.compile(r"(?:Right now|Now), the player(?: character)? has paid an enormous fee to the authorities to have "
                     r".*?(?=And as the way they wish)", re.S),
    "zh-Hant": re.compile(r"現在，玩家(?:角色)?已向官署支付巨額費用，申辦了.*?(?=接著，作為餘生的活法|並以餘生的活法)", re.S),
}
RETIRED = i18n.mark("今、プレイヤーキャラは冒険者を引退すると決めた。頼れるのはこれまでの稼ぎと縁だ。")

MOMENT_HEAD = i18n.mark("【引退の時点】")
MOMENT_AGE = i18n.mark("- 年齢: {age}歳")
MOMENT_MONEY = i18n.mark("- 所持金: {money}")
MOMENT_WITH = i18n.mark("- 共に生きる人: {people}")
PERSON = i18n.mark("{name}（主人公への気持ち: {feeling}）")
PEOPLE_SEP = i18n.mark("、")

#: 身分を買った後の画面で、生き方を尋ねるゲームの文（言語ごと）。
ASKS = ("あなたは残された人生を...", "You will spend the rest of your life...",
        "你剩下的人生，將會……", "Остаток жизни вы проведёте...")


def plain(text):
    """入力欄の文を1行に直す。ゲームは生き方を1行の文として引用符で囲んでプロンプトに入れる。"""
    lines = [line.strip() for line in str(text or "").splitlines()]
    out = ""
    for line in lines:
        if not line:
            continue
        # 英語のように語を空白で分ける文は、行の間に空白を残す
        gap = " " if out and out[-1].isascii() and line[0].isascii() else ""
        out += gap + line
    return out


def feeling(row):
    """人物が主人公に抱く気持ち（好感度の段階の文）。文字列のことも配列のこともある（GAME.md §2.25.1）。"""
    value = row.get("affinity_text") if isinstance(row, dict) else None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    return value.strip() if isinstance(value, str) else ""


def with_preset(text, phrase):
    """候補を押した後の入力欄の文。空ならその文、何か書いてあれば次の行に足す。もう入っていれば変えない。"""
    if not text.strip():
        return phrase
    return text if phrase in text else text.rstrip() + "\n" + phrase


def moment(t, lang, info):
    """プロンプトの末尾に足す、引退の時点の主人公。"""
    lines = [t(MOMENT_HEAD, _lang=lang)]
    if info.get("age") is not None:
        lines.append(t(MOMENT_AGE, age=info["age"], _lang=lang))
    if info.get("money"):
        lines.append(t(MOMENT_MONEY, money=info["money"], _lang=lang))
    if info.get("people"):
        names = [t(PERSON, name=name, feeling=felt, _lang=lang) if felt else name for name, felt in info["people"]]
        lines.append(t(MOMENT_WITH, people=t(PEOPLE_SEP, _lang=lang).join(names), _lang=lang))
    return "\n".join(lines) if len(lines) > 1 else ""


def asks(text):
    """生き方を尋ねるゲームの文か。"""
    return isinstance(text, str) and text.strip().endswith(ASKS)
