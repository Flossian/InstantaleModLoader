# -*- coding: utf-8 -*-
"""裏の仕事（裏の事務所で受ける違法な依頼）の決まり。ゲームに触らない部品。

依頼の形はゲームの通常の依頼と同じダンジョン（道中のイベント・敵・ボス）で、
種類ごとに「何をする依頼か」「敵とボスに何を立てるか」を生成の頼み文へ差し込む。
"""

import re

from instantale_modloader import i18n, llm

t = i18n.translator(__file__)

#: 種類の表。並びは解禁の軽い順。
#: `unlock` は解禁に要る、片付けた裏の仕事の件数（その主人公の合計）、`mult` は報酬の倍率、
#: `loss` はクリアしたときに依頼の街で下がる手配度。設定の調整（%）はこれに掛ける。
#: `name` は生成のプロンプトと依頼の概要にも入るので値は原文のまま持ち、画面に出す所でだけ訳す（`office`）。
#: 生成のプロンプトと概要に入る文は、その言語で lang/ の表から引く（名前は文脈 prompt のキー。`PROMPT_NAMES`）。
KINDS = (
    {"key": "smuggling", "name": i18n.mark("密輸"), "unlock": 0, "mult": 5, "loss": 10,
     "brief": i18n.mark("禁制品を目的の場所まで運び込む。道中には検問と巡回の兵が待ち受ける"),
     "enemies": i18n.mark("検問の兵・巡回の兵・関所の番犬など"), "boss": i18n.mark("関所の隊長")},
    {"key": "grave_robbing", "name": i18n.mark("盗掘"), "unlock": 0, "mult": 5, "loss": 10,
     "brief": i18n.mark("立ち入りを禁じられた墓所や封じられた遺跡を荒らし、副葬品を持ち出す"),
     "enemies": i18n.mark("墓守・遺跡の番人・眠りを妨げられた死者など"), "boss": i18n.mark("墓所や遺跡の守護者")},
    {"key": "sabotage", "name": i18n.mark("破壊工作"), "unlock": 2, "mult": 7, "loss": 20,
     "brief": i18n.mark("倉庫・砦・水門などに忍び込み、焼き討ちか爆破で使い物にならなくする"),
     "enemies": i18n.mark("警備兵・見張り・番兵など"), "boss": i18n.mark("守備の責任者")},
    {"key": "jailbreak", "name": i18n.mark("脱獄の手引き"), "unlock": 2, "mult": 7, "loss": 20,
     "brief": i18n.mark("牢獄へ潜り込み、捕らわれた者を連れ出す。帰り道も追手がかかる"),
     "enemies": i18n.mark("看守・獄卒・牢の番兵など"), "boss": i18n.mark("典獄長")},
    {"key": "robbery", "name": i18n.mark("強盗"), "unlock": 4, "mult": 8, "loss": 20,
     "brief": i18n.mark("商家の屋敷・商隊・金庫に押し入り、財貨を奪う"),
     "enemies": i18n.mark("衛兵・私兵・用心棒など"), "boss": i18n.mark("金庫番か警護隊長")},
    {"key": "assassination", "name": i18n.mark("暗殺"), "unlock": 6, "mult": 10, "loss": 30,
     "brief": i18n.mark("標的の屋敷や隠れ家へ潜り込み、標的を始末する"),
     "enemies": i18n.mark("護衛・刺客・番兵など"), "boss": i18n.mark("標的本人かその護衛長")},
)

KIND_BY_KEY = {kind["key"]: kind for kind in KINDS}

#: 生成のプロンプトと依頼の概要に入る種類の名前（`KINDS` の `name` と同じ原文。画面の名前とは別の訳を持つ文脈 prompt）。
PROMPT_NAMES = (i18n.mark("密輸", _ctx="prompt"), i18n.mark("盗掘", _ctx="prompt"),
                i18n.mark("破壊工作", _ctx="prompt"), i18n.mark("脱獄の手引き", _ctx="prompt"),
                i18n.mark("強盗", _ctx="prompt"), i18n.mark("暗殺", _ctx="prompt"))

#: 依頼の概要の末尾に足す1行と、その目印（何度足しても二重にしない）。生成の頼み文と、名前が引けないときの呼び名。
#: ほかの言語の文はその言語で lang/ の表から引く（表に無い言語は英語。TECH.md §5.17）。
#: 英語の表の見出しはゲームの英語のプロンプトの角括弧の形にしてある。前の版は表に無い言語は日本語の文だった。
#: 1行の目印は、原文と、lang/ に表を持つ言語（`t.languages()`。TECH.md §5.17）の形を全部探す。
NOTE_MARK = i18n.mark("【裏の仕事：")
TOWN_FALLBACK = i18n.mark("この街")
BROKER_FALLBACK = i18n.mark("素性を明かさない人物")
NOTE_TEXT = i18n.mark("\n\n【裏の仕事：{name}】報酬は表の相場の{mult}倍。証拠が残れば{town}の手配度が {loss} 下がる。"
                      "持ち込まれてから{days}日で取り下げられる。")

BRIEF_TEXT = i18n.mark(
    "\n\n【裏の仕事】この依頼はギルドを通さない裏社会の依頼として作ること。"
    "依頼人は{town}の裏の事務所を仕切る{broker}。"
    "種類は「{name}」：{brief}。"
    "依頼の中身は違法で、成功すれば{town}の官憲に追われることになる。"
    "quest_title は裏の仕事らしい名前にし、client_name は{broker}とすること。"
    "enemies には{enemies}を、boss には{boss}を立てること。"
    "依頼人の言葉（client_statement）は表の依頼のような丁寧な頼みではなく、裏の取引の口ぶりにすること。"
)

#: 帰還の報酬の文（`(数)ゴールドの報酬を受け取った。` GAME.md §2.29）の目印。
#: 通貨の呼び名は `130_` が変えうるので、単位ではなくこちらで見る。
REWARD_MARK = "の報酬を受け取った"
#: 報酬の文のゲームの正規表現の訳の表の原文（日本語でない世界の文は `i18n.game_patterns` の訳の形で読む）。
REWARD_PATTERN = "(\\d+)ゴールドの報酬を受け取った。"
#: 生成の指示（`BRIEF_TEXT`）の頭の、括弧で囲んだ見出し。
_HEAD = re.compile(r"[【\[][^】\]]*[】\]]")
_AMOUNT = re.compile(r"([0-9][0-9,]*)")


def scaled(value, pct):
    """表の値に設定の調整（%）を掛ける。0 未満にしない。"""
    return max(0, int(round(value * max(0, pct) / 100.0)))


def unlocked(done, unlock_pct):
    """裏の仕事を `done` 件片付けた主人公が受けられる種類（表の並び）。"""
    count = max(0, int(done or 0))
    return [kind for kind in KINDS if count >= scaled(kind["unlock"], unlock_pct)]


def coverup_pct(loss, per_ten):
    """証拠隠滅の費用に回す割合（%）。下がるはずの手配度 10 につき、報酬の `per_ten` %。全額は超えない。"""
    return min(100.0, max(0, loss) * max(0, per_ten) / 10.0)


def multiplier(kind, reward_pct):
    """報酬の倍率（設定の調整込み）。1 未満にしない。"""
    return max(1.0, kind["mult"] * max(0, reward_pct) / 100.0)


def mult_text(value):
    """画面に出す倍率。整数なら整数で。"""
    return str(int(value)) if float(value).is_integer() else "{:.1f}".format(value)


def _lang(lang=None):
    """文を引く言語。`lang` を省けば今のプロンプトの言語。"""
    return lang or llm.prompt_language()


def _town(town, lang):
    """土地の名前。名前が無い・既定の呼び名のときは、言語 `lang` の呼び名（日本語は前と同じく原文の呼び名）。"""
    return t(TOWN_FALLBACK, _lang=lang) if town in (None, "", TOWN_FALLBACK) else town


def _kind_words(kind, lang):
    """種類 `kind` の名前・中身・敵・ボスの、言語 `lang` の文。"""
    return {"name": t(kind["name"], _ctx="prompt", _lang=lang), "brief": t(kind["brief"], _lang=lang),
            "enemies": t(kind["enemies"], _lang=lang), "boss": t(kind["boss"], _lang=lang)}


def prompt_name(kind, lang=None):
    """種類の名前の、プロンプトの言語（省けば今の言語）の形。噂（ローダの窓口 `rumors`）に渡す。"""
    return t(kind["name"], _ctx="prompt", _lang=_lang(lang))


def brief(kind, town, broker, lang=None):
    """生成の頼み文（`area_description`）の末尾に足す文。`lang` はプロンプトの言語（省けば今の言語）。"""
    lang = _lang(lang)
    words = _kind_words(kind, lang)
    return t(BRIEF_TEXT, _lang=lang).format(town=_town(town, lang), broker=broker or t(BROKER_FALLBACK, _lang=lang),
                                           name=words["name"], brief=words["brief"],
                                           enemies=words["enemies"], boss=words["boss"])


def note(kind, town, mult, loss, days, lang=None):
    """依頼の概要の末尾に足す1行。`days` は受注期限（日）。`lang` は概要の言語（省けば今の言語）。"""
    lang = _lang(lang)
    return t(NOTE_TEXT, _lang=lang).format(name=_kind_words(kind, lang)["name"], mult=mult_text(mult),
                                          town=_town(town, lang), loss=loss, days=days)


def has_note(summary):
    """依頼の概要に、どれかの言語の1行（`note`）が既にあるか。"""
    if not isinstance(summary, str):
        return False
    marks = [NOTE_MARK] + [t(NOTE_MARK, _lang=code) for code in t.languages()]
    return any(mark in summary for mark in marks)


def _note_at(summary):
    """`note` が足した1行の始まる位置（どれかの言語の形で、末尾にあるもの）。無ければ None。"""
    for template in [NOTE_TEXT] + [t(NOTE_TEXT, _lang=code) for code in t.languages()]:
        form = re.sub(r"\\\{\w+\\\}", lambda _m: r"[^【】\[\]\n]+?", re.escape(template.strip()))
        found = re.search(form + r"\s*$", summary)
        if found:
            return found.start()
    return None


def without_note(summary):
    """依頼の概要から、末尾に足した1行（`note`）と、モデルが写した生成の指示の見出しを除いた文。

    足した1行も同じ語の見出しで始まるので、先に1行を丸ごと切る。形の合わない1行（前の版の文）は目印で切る。
    """
    if not isinstance(summary, str):
        return ""
    summary = summary.strip()
    summary = summary[:_note_at(summary)].rstrip()
    copied = _HEAD.match(summary)
    for brief in [BRIEF_TEXT] + [t(BRIEF_TEXT, _lang=code) for code in t.languages()]:
        head = _HEAD.match(brief.strip())
        if copied and head and head.group()[1:-1].lower() in copied.group().lower():   # 「【裏の仕事・非公開】」の形も
            summary = summary[copied.end():].lstrip()
            break
    cuts = [summary.find(mark) for mark in [NOTE_MARK] + [t(NOTE_MARK, _lang=code) for code in t.languages()]
            if mark and mark in summary]
    return summary[:min(cuts)].rstrip() if cuts else summary


def reward_amount(text):
    """報酬の文から額を読む。報酬の文でなければ None。

    日本語の文は `REWARD_MARK` の前の数。日本語でない世界の文はゲームの正規表現の訳の形（`i18n.game_patterns`）で読む
    （訳の形は通貨の呼び名まで含むので、`130_` が呼び名を変えた文には合わない）。
    """
    if not isinstance(text, str):
        return None
    if REWARD_MARK not in text:
        for regex in i18n.game_patterns(REWARD_PATTERN)[1:]:
            match = regex.search(text)
            if match is not None:
                try:
                    return int(match.group("g1"))
                except (IndexError, ValueError):
                    return None
        return None
    head = text.split(REWARD_MARK, 1)[0]
    found = _AMOUNT.findall(head)
    if not found:
        return None
    try:
        return int(found[-1].replace(",", ""))
    except ValueError:
        return None


def replace_amount(text, base, want):
    """文の中の額だけを置き換える。書けなければ None（桁区切りは元の書き方に合わせる）。"""
    if not isinstance(text, str):
        return None
    for form in ("{:,}".format(base), str(base)):
        if form in text:
            new = "{:,}".format(want) if "," in form else str(want)
            return text.replace(form, new, 1)
    return None
