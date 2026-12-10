# -*- coding: utf-8 -*-
"""募集のウィンドウと契約の帯に出す中身を組む（Kivy を使わない。描くのは `window.py`）。

入口（`labor_overhaul.py`）が募集と契約の控えを渡し、ここが画面の札・帯のマスの辞書にする。
金額の書き方（3桁区切りと通貨の表記）は入口が `money(値)` で渡す。
"""

from instantale_modloader import i18n

from . import rules

t = i18n.translator(__file__)

#: 施設の種類の呼び名（札の題の横に小さく出す。品を作るプロンプトにも原文で埋める）。
#: 画面では `kind_name` で引く。ゲームの表にある「宿屋」「ギルド」はゲームの訳、ほかは印を付けて MOD の表。
FACILITY_KIND_NAMES = {
    "blacksmith": i18n.mark("鍛冶屋"), "inn": "宿屋", "general_store": i18n.mark("雑貨屋"),
    "specialty_shop": i18n.mark("専門店"), "medical_facility": i18n.mark("医療施設"), "guild": "ギルド",
    "administrative_office": i18n.mark("役場"), "training_facility": i18n.mark("訓練所"),
    "colosseum": i18n.mark("闘技場"),
}

#: 色の鍵（`window.py` が色に引く）。
GOOD, BAD, PLAIN, GOLD, ACCENT, DANGER = "good", "bad", "plain", "gold", "accent", "danger"

#: 帯に並べるマスの上限。超えたら、いまの期の前後だけを並べる。
STRIP_CELLS_MAX = 12
#: 帯で、いまの期より前に残すマスの数（上限を超えたとき）。
STRIP_CELLS_BEFORE = 5

# 画面の文。組（項目名, 値の形）は要素ごとに印を付ける。項目名「能力」はゲームの表で引く（`ability_row_label`）
PER_TEXT = i18n.mark("1回 {pay}")
OWNER_ROW = (i18n.mark("雇い主"), i18n.mark("{owner}（好感度 {affinity}）"))
OWNER_ROW_PLAIN = (i18n.mark("雇い主"), "{owner}")
WORK_ROW = i18n.mark("仕事")
ABILITY_ROW = ("能力", i18n.mark("{scores}　賃金 ×{rate}"))
ABILITY_ROW_PLAIN = ("能力", "{words}")
PORTER_ABILITY_ROW = ("能力", i18n.mark("問わない"))
#: 雇い主と勤続のない札（人足・臨時）の行。勤続のある札と行の高さをそろえる。
PORTER_OWNER_ROW = (i18n.mark("雇い主"), i18n.mark("その日ごと"))
NO_TENURE_ROW = (i18n.mark("勤続"), i18n.mark("付かない"))
RELIEF_EVENT_ROW = (i18n.mark("街の様子"), i18n.mark("{event}（段階 {stage}）"))
ILLEGAL_ROWS = ((i18n.mark("仕事"), "{detail}"), ("能力", "{scores}"), (i18n.mark("危険"), "{risks}"))
#: 契約のボタン。長さは契約の全体（1回の長さ × 回数）で出す。
SHORT_BUTTON = i18n.mark("短い契約（{period}）")
LONG_BUTTON = i18n.mark("長い契約（{period}）")
ONE_BUTTON = i18n.mark("引き受ける（{period}）")
#: ボタンの2段目の額。満了の割増が付く仕事は満了までの合計、裏の仕事（割増なし）は全部の回の合計。
BUTTON_FULL = i18n.mark("満了で {total}")
BUTTON_TOTAL = i18n.mark("計 {total}")
BARRED_NOTE = i18n.mark("途中でやめたため、あと {days}日は雇われない")
NEXT_RANK = i18n.mark("昇格まで あと {days}日")
TOP_RANK = i18n.mark("最高位")
RANK_EFFECT = i18n.mark("賃金 ×{pay}")
RANK_EFFECT_DISCOUNT = i18n.mark("賃金 ×{pay}・買値 {discount}%引き")
PLACEHOLDER_ANYONE = (i18n.mark("誰でも"), "")
#: 雇い主の顔の絵が見つからない札。まだ話していない人で、別の機械で作った世界では絵のパスが向こうのまま（GAME.md の `image_src` の節）。
PLACEHOLDER_UNMET = (i18n.mark("未対面"), "")
PLACEHOLDER_RELIEF = (i18n.mark("臨時"), i18n.mark("街の出来事"))
PLACEHOLDER_RISK = "{risk}%"
PLACEHOLDER_RISK_NOTE = i18n.mark("1回ごとの危険")
CORNER_RISK = i18n.mark("危険 {risk}%")
BADGE_AGAIN = i18n.mark("前回の仕事")
BADGE_RELIEF = i18n.mark("臨時")
SCORE_PART = "{name}({score})"
#: 臨時の募集の札の種類の札と、街の出来事の名前が無いときの呼び名、裏の仕事の札の種類の札。
RELIEF_KIND = i18n.mark("街の出来事")
TROUBLE_FALLBACK = i18n.mark("困り事")
DANGER_KIND = i18n.mark("危険度 {danger}")
#: 能力値・危険の名前を並べる区切り。
LIST_SEP = i18n.mark("・")

STRIP_SUB = i18n.mark("{kind}　{terms}回・1回 {period}")
STRIP_SUB_ILLEGAL = i18n.mark("闇労働　{terms}回・1回 {period}　危険度 {danger}")
STRIP_KIND = {True: i18n.mark("長い契約"), False: i18n.mark("短い契約")}
STRIP_OWNER = i18n.mark("雇い主 {owner}")
STRIP_TENURE = i18n.mark("　勤続 {rank}（{next}）")
STRIP_TENURE_TOP = i18n.mark("　勤続 {rank}")
STRIP_EARNED = i18n.mark("稼ぎ {earned}")
#: 割増の額は最後のマスに出すので、ここは「割増込み」だけ（4:3 の窓では右の欄が狭い）
STRIP_LEFT = i18n.mark("あと{left}回　満了で {total}（割増込み）")
STRIP_LEFT_PLAIN = i18n.mark("あと{left}回　満了で {total}")
STRIP_LEFT_ILLEGAL = i18n.mark("あと{left}回　務め終えると {total}")
STRIP_DONE = i18n.mark("務め終えた　割増 {bonus}")
STRIP_DONE_PLAIN = i18n.mark("務め終えた")
STRIP_TERM = i18n.mark("{n}回目")
STRIP_NOW = i18n.mark("次の回")
STRIP_RISK = i18n.mark("危険 {risk}%（{risks}）")
STRIP_FINAL_BONUS = i18n.mark("満了 +{bonus}")
STRIP_BANNER = i18n.mark("勤続が上がった　{before} → {after}（{effect}）")
TAG_EVENT = i18n.mark("出来事 {delta}")
TAG_EVENT_PLAIN = i18n.mark("出来事")
TAG_FIRED = i18n.mark("打ち切り")
TAG_SAFE = i18n.mark("無事")
TAG_CRACKDOWN = i18n.mark("取り締まり　手配度 −{law}")
TAG_RETALIATION = i18n.mark("仕返し −{loss}")
TAG_RETALIATION_PLAIN = i18n.mark("仕返し")
TAG_BETRAYAL = i18n.mark("裏切り")
TAG_AVOIDED = i18n.mark("{risk} 回避")
TAG_SETTLED = i18n.mark("仕返し 収めた")
TAG_WITHDREW = i18n.mark("手を引いた")
TAG_ITEM = i18n.mark("品をもらった")
UNKNOWN_PAY = "—"


def signed(value, money):
    """「+80」「−40」の形（通貨の表記込み）。"""
    value = int(value)
    return ("+" if value >= 0 else "−") + money(abs(value))


def rate_text(percent):
    """%（125.0）を「1.25」の倍率の文字にする。"""
    return "{:g}".format(round(float(percent) / 100.0, 2))


# ---------------------------------------------------------------- 画面に出す語
# 控え（募集・契約）と規則の表は原文のまま持ち、ここで画面に出す形にする。
def game_or_own(text):
    """ゲームの表で訳せる語はゲームの訳、ほかは MOD の表で引く（日本語ではどちらも原文）。

    `i18n.game` はゲームの言語で引き、画面の言語の上書き（`i18n.override`）を見ない。上書きで画面だけ英語にした間は
    ゲームの訳が原文のまま返るので、ゲームの表を画面の言語で直に引く（`i18n.game_translations`）。
    それでも無い語だけ MOD の表で引く（能力値の名前が MOD の表の抜けとして記録されたため）。
    """
    shown = i18n.game(text)
    if shown != text:
        return shown
    found = i18n.game_translations(text).get(t.lang())
    if isinstance(found, str) and found and found != text:
        return found
    return t(text)


def period_words(days, lang=None):
    """日数の言い方（画面に出す形。`lang` を省けば画面の言語。プロンプトと日本語の世界の人生の記録は `rules.days_in_words` の原文の形）。"""
    return rules.days_in_words(days, t(rules.MONTHS_WORDS, _lang=lang), t(rules.DAYS_WORDS, _lang=lang))


def ability_name(key):
    """能力値の鍵（`strength` など）の画面の名前。知らない鍵は鍵のまま。"""
    name = rules.ABILITY_NAMES.get(key)
    return game_or_own(name) if name else key


def ability_list(abilities):
    """「筋力・耐久」（画面に出す形）。効く能力値が無ければ空。"""
    return rules.ability_words(abilities, ability_name, t(LIST_SEP))


def risk_list(job):
    """「取り締まり・仕返し」（画面に出す形）。"""
    return rules.risk_words(job, lambda risk: t(rules.RISK_NAMES[risk]), t(LIST_SEP))


def kind_name(job):
    """施設の種類の呼び名（画面に出す形）。知らない種類は空。"""
    name = FACILITY_KIND_NAMES.get(job)
    return game_or_own(name) if name else ""


def row_label(label):
    """札の行の項目名。「能力」はゲームの表、ほかは MOD の表で引く。"""
    return i18n.game(label) if label == ABILITY_ROW[0] else t(label)


def rank_names():
    """勤続の段の名前の並び（画面に出す形）。"""
    return [t(rank[0]) for rank in rules.RANKS]


def event_label(name, lang=None):
    """街の出来事の名前（窓口から来た名前はそのまま。名前が無いときの呼び名だけ `lang`（省けば画面の言語）で訳す）。"""
    return t(TROUBLE_FALLBACK, _lang=lang) if name in (None, "", TROUBLE_FALLBACK) else name


def tenure_view(days, discount=True):
    """勤続の帯に出すもの。`{"stage", "name", "ratio", "next", "effect"}`。"""
    days = max(0, int(rules._number(days)))
    stage = rules.rank_index(days)
    row = rules.RANKS[stage]
    left = rules.days_to_next_rank(days)
    if left is None:
        ratio, nxt = 1.0, t(TOP_RANK)
    else:
        start, end = row[1], rules.RANKS[stage + 1][1]
        ratio = max(0.0, min(1.0, (days - start) / float(max(1, end - start))))
        nxt = t(NEXT_RANK, days=left)
    if discount and row[3] > 0:
        effect = t(RANK_EFFECT_DISCOUNT, pay=rate_text(row[2]), discount=row[3])
    else:
        effect = t(RANK_EFFECT, pay=rate_text(row[2]))
    return {"stage": stage, "name": t(row[0]), "ratio": ratio, "next": nxt, "effect": effect}


def score_words(abilities, scores):
    """「筋力 21・耐久 17」。読めない能力値は名前だけ。"""
    parts = []
    for name in abilities or ():
        label = ability_name(name)
        score = (scores or {}).get(name)
        parts.append(SCORE_PART.format(name=label, score=int(score)) if rules._number(score, None) is not None
                     else label)
    return t(LIST_SEP).join(parts)


def contract_buttons(offer, total_of, money):
    """札の契約のボタン `[(文言, 額, [札の番号, 回数, 長い契約か])]`。"""
    out = []
    rows = offer.get("terms") or []
    for terms, long_contract in rows:
        terms = int(terms)
        period = period_words(int(offer["term_days"]) * terms)
        if len(rows) == 1:
            label = t(ONE_BUTTON, period=period)
        else:
            template = LONG_BUTTON if long_contract else SHORT_BUTTON
            label = t(template, period=period)
        template = BUTTON_TOTAL if offer.get("kind") == rules.ILLEGAL else BUTTON_FULL
        amount = t(template, total=money(total_of(offer, terms, bool(long_contract))))
        out.append((label, amount, [terms, bool(long_contract)]))
    return out


def title_keep(name, place):
    """施設の仕事の名前「〈施設名〉の〈役名〉」の「の〈役名〉」。題を詰めるときに残す。施設の仕事でなければ空。"""
    name, place = name or "", place or ""
    if place and name.startswith(place + "の") and len(name) > len(place) + 1:
        return name[len(place):]
    return ""


def work_rows(offer):
    """仕事の中身の1行（募集に説明があれば。説明は MOD が決めた文なので表で引く）。"""
    return [(t(WORK_ROW), t(offer["work"]))] if offer.get("work") else []


def shown_pair(pair):
    """札の行・絵の欄の組（項目名, 値）を画面に出す形にする。値の空・埋め所だけの形はそのまま。"""
    label, value = pair
    return row_label(label), (t(value) if value and not value.startswith("{") else value)


def office_card(offer, total_of, money, discount=True):
    """役場の募集1件の札。題（`name`）と雇い主の名前（`owner_name`）は、呼び側が画面に出す形にして渡す。"""
    card = {"title": offer["name"], "kind": kind_name(offer.get("job")), "badge": None,
            "face": offer.get("face"), "placeholder": None if offer.get("face") else shown_pair(PLACEHOLDER_UNMET),
            "per": t(PER_TEXT, pay=money(offer["pay"])),
            "rows": [], "tenure": None, "buttons": contract_buttons(offer, total_of, money), "grey": False,
            "note": None, "keep": title_keep(offer["name"], offer.get("place"))}
    job = offer.get("job")
    if job == rules.PORTER:
        card["kind"] = kind_name("administrative_office")
        card["placeholder"] = shown_pair(PLACEHOLDER_ANYONE)
        card["rows"] = ([shown_pair(PORTER_OWNER_ROW)] + work_rows(offer)
                        + [shown_pair(PORTER_ABILITY_ROW), shown_pair(NO_TENURE_ROW)])
        return card
    scores = score_words(offer.get("abilities"), offer.get("scores"))
    rate = rate_text(offer.get("ability_percent") or 100)
    ability_label, ability_text = ABILITY_ROW
    if job == rules.RELIEF:
        card["kind"] = t(RELIEF_KIND)
        card["placeholder"] = shown_pair(PLACEHOLDER_RELIEF)
        card["placeholder_tone"] = ACCENT
        card["badge"] = (t(BADGE_RELIEF), ACCENT)
        event_row, event_text = RELIEF_EVENT_ROW
        card["rows"] = [(t(event_row), t(event_text, event=event_label(offer.get("event_name")),
                                         stage=offer.get("event_stage") or 1))]
        card["rows"] += work_rows(offer) + [(row_label(ability_label), t(ability_text, scores=scores, rate=rate)),
                                            shown_pair(NO_TENURE_ROW)]
        return card
    affinity = offer.get("affinity")
    if rules._number(affinity, None) is not None:
        owner_label, owner_text = OWNER_ROW
        card["rows"].append((t(owner_label), t(owner_text, owner=offer.get("owner_name"), affinity=int(affinity))))
    else:
        owner_label, owner_text = OWNER_ROW_PLAIN
        card["rows"].append((t(owner_label), owner_text.format(owner=offer.get("owner_name"))))
    card["rows"] += work_rows(offer)
    card["rows"].append((row_label(ability_label), t(ability_text, scores=scores, rate=rate)))
    if offer.get("tenure") is not None:
        card["tenure"] = tenure_view(offer["tenure"], discount)
    if offer.get("again"):
        card["badge"] = (t(BADGE_AGAIN), ACCENT)
    elif card["tenure"] is not None and card["tenure"]["stage"] == len(rules.RANKS) - 1:
        card["badge"] = (card["tenure"]["name"], GOLD)
    return card


def barred_card(row, discount=True):
    """途中でやめて、まだ雇ってもらえない雇い主の札（押せない）。題と雇い主の名前は呼び側が画面の形にして渡す。"""
    owner_label, owner_text = OWNER_ROW_PLAIN
    ability_label, ability_text = ABILITY_ROW_PLAIN
    return {"title": row["name"], "kind": kind_name(row.get("job")), "badge": None,
            "face": row.get("face"), "placeholder": None if row.get("face") else shown_pair(PLACEHOLDER_UNMET),
            "per": "",
            "rows": [(t(owner_label), owner_text.format(owner=row.get("owner_name"))),
                     (row_label(ability_label), ability_text.format(words=ability_list(row.get("abilities"))))],
            "tenure": tenure_view(row.get("tenure") or 0, discount), "buttons": [], "grey": True,
            "note": t(BARRED_NOTE, days=max(1, int(row.get("days_left") or 1))),
            "keep": title_keep(row["name"], row.get("place"))}


def illegal_card(offer, total_of, money):
    """裏の仕事1件の札。題（`name`）は呼び側が画面に出す形にして渡す。"""
    job = rules.ILLEGAL_JOB_BY_KEY.get(offer.get("job")) or {}
    risk = offer.get("risk")
    detail = offer.get("work") or job.get("detail") or ""
    values = {"detail": t(detail) if detail else "",
              "scores": score_words(offer.get("abilities"), offer.get("scores")),
              "risk": "{:g}".format(round(float(risk), 1)) if rules._number(risk, None) is not None else "?",
              "risks": risk_list(job) if job else ""}
    danger = int(offer.get("danger") or 1)
    tone = DANGER if danger >= rules.MAX_DANGER else (ACCENT if danger > 1 else PLAIN)
    # 顔の欄には仕事の様子のアイコンを出し、危険の確率を右下に重ねる（雇い主は全部の札で同じ人なので、見出しに名前だけ出す）。
    # アイコンが無ければ、危険の確率を欄いっぱいに出す
    icon = offer.get("icon")
    return {"title": offer["name"], "kind": t(DANGER_KIND, danger=danger),
            "badge": None, "face": icon, "placeholder": (PLACEHOLDER_RISK.format(risk=values["risk"]),
                                                          t(PLACEHOLDER_RISK_NOTE)),
            "corner": (t(CORNER_RISK, risk=values["risk"]), tone) if icon else None,
            "placeholder_tone": tone,
            "per": t(PER_TEXT, pay=money(offer["pay"])),
            "rows": [(row_label(label), text.format(**values)) for label, text in ILLEGAL_ROWS],
            "tenure": None, "buttons": contract_buttons(offer, total_of, money), "grey": False, "note": None,
            "danger": int(offer.get("danger") or 1) >= rules.MAX_DANGER,
            # 契約が1つで勤続の帯も無いので、1回の額をボタンの段へ寄せた詰めた札にする
            "compact": True}


# ---------------------------------------------------------------- 帯
def tag_of(entry, money):
    """1期の結果の印 `(文, 色の鍵)`。印の無い期は None。"""
    if not isinstance(entry, dict):
        return None
    kind = entry.get("kind")
    if kind in rules.RISK_NAMES and entry.get("avoided"):
        if entry.get("how") == "sure":
            return (t(TAG_SETTLED) if kind == rules.RETALIATION else t(TAG_WITHDREW)), PLAIN
        return t(TAG_AVOIDED, risk=t(rules.RISK_NAMES[kind])), GOOD
    if kind == "event":
        if entry.get("fired"):
            return t(TAG_FIRED), BAD
        if entry.get("item"):
            return t(TAG_ITEM), GOOD
        delta = int(rules._number(entry.get("delta")))
        tone = entry.get("tone") or PLAIN
        if delta:
            return t(TAG_EVENT, delta=signed(delta, money)), (GOOD if delta > 0 else BAD)
        return t(TAG_EVENT_PLAIN), tone
    if kind == rules.CRACKDOWN:
        return t(TAG_CRACKDOWN, law=int(rules._number(entry.get("law")))), BAD
    if kind == rules.RETALIATION:
        loss = int(rules._number(entry.get("loss")))
        return (t(TAG_RETALIATION, loss=money(loss)) if loss else t(TAG_RETALIATION_PLAIN)), BAD
    if kind == rules.BETRAYAL:
        return t(TAG_BETRAYAL), BAD
    if kind == "safe":
        return t(TAG_SAFE), PLAIN
    return None


def strip_window(terms, done):
    """並べる期の範囲 `(最初, 終わりの次)`。上限を超えたら、いまの期の前後だけ。"""
    terms = max(0, int(terms))
    if terms <= STRIP_CELLS_MAX:
        return 0, terms
    first = max(0, min(int(done) - STRIP_CELLS_BEFORE, terms - STRIP_CELLS_MAX))
    return first, first + STRIP_CELLS_MAX


def strip_model(contract, money, *, face=None, tenure=None, risk=None, discount=True, finished=False,
                bonus=0, rank_up=None):
    """契約の帯に出すもの。

    `tenure` はいまの勤続の日数（雇い主の無い仕事は None）、`risk` は裏の仕事のこの期の危険（%）。
    `finished` は務め終えた後の帯（全部のマスが済み）。`rank_up` は `(前の段の番号, 後の段の番号)`。
    題（`name`）と雇い主の名前（`owner_name`）は、呼び側が画面に出す形にした控えの写しを渡す。
    """
    illegal = contract.get("kind") == rules.ILLEGAL
    terms = int(contract.get("terms") or 0)
    done = int(contract.get("done") or 0)
    pay = int(contract.get("pay") or 0)
    period = period_words(contract.get("term_days") or 0)
    log = [entry for entry in contract.get("log") or [] if isinstance(entry, dict)]
    if illegal:
        sub = t(STRIP_SUB_ILLEGAL, terms=terms, period=period, danger=contract.get("danger") or 1)
    else:
        sub = t(STRIP_SUB, kind=t(STRIP_KIND[bool(contract.get("long"))]), terms=terms, period=period)
    line = ""
    if contract.get("owner"):
        line = t(STRIP_OWNER, owner=contract.get("owner_name") or "")
        if tenure is not None:
            view = tenure_view(tenure, discount)
            line += (t(STRIP_TENURE_TOP, rank=view["name"]) if view["stage"] == len(rules.RANKS) - 1
                     else t(STRIP_TENURE, rank=view["name"], next=view["next"]))
    earned = int(contract.get("earned") or 0)
    left = max(0, terms - done)
    relief = contract.get("job") == rules.RELIEF
    whole_bonus = 0 if illegal else rules.finish_bonus(pay * terms, bool(contract.get("long")), relief=relief)
    if finished:
        right2 = t(STRIP_DONE, bonus=money(bonus)) if bonus > 0 else t(STRIP_DONE_PLAIN)
    elif illegal:
        right2 = t(STRIP_LEFT_ILLEGAL, left=left, total=money(earned + pay * left))
    else:
        rest = earned + pay * left
        bonus_left = rules.finish_bonus(rest, bool(contract.get("long")), relief=relief)
        right2 = (t(STRIP_LEFT, left=left, total=money(rest + bonus_left))
                  if bonus_left > 0 else t(STRIP_LEFT_PLAIN, left=left, total=money(rest)))
    cells = []
    first, end = strip_window(terms, done)
    for index in range(first, end):
        cell = {"n": t(STRIP_TERM, n=index + 1), "pay": money(pay), "tag": None, "tone": PLAIN, "note": None}
        if index < done or finished:
            cell["state"] = "done"
            entry = log[index] if index < len(log) else None
            if entry is not None:
                cell["pay"] = money(int(rules._number(entry.get("pay"))))
                found = tag_of(entry, money)
                if found is not None:
                    cell["tag"], cell["tone"] = found
                if int(rules._number(entry.get("pay"))) <= 0:
                    cell["pay_tone"] = BAD
            else:
                cell["pay"] = UNKNOWN_PAY
        elif index == done:
            if illegal:
                cell["state"] = "danger"
                if risk is not None:
                    job = rules.ILLEGAL_JOB_BY_KEY.get(contract.get("job")) or {}
                    cell["note"] = t(STRIP_RISK, risk="{:g}".format(round(float(risk), 1)),
                                     risks=risk_list(job) if job else "")
                    cell["tone"] = DANGER
            else:
                cell["state"] = "now"
                cell["note"] = t(STRIP_NOW)
                cell["tone"] = GOOD
        else:
            cell["state"] = "next"
        if index == terms - 1 and not finished and not illegal and whole_bonus > 0 and index >= done:
            cell["tag"], cell["tone"] = t(STRIP_FINAL_BONUS, bonus=money(whole_bonus)), GOLD
        cells.append(cell)
    banner = None
    if rank_up is not None and rank_up[1] > rank_up[0] and tenure is not None:
        banner = t(STRIP_BANNER, before=t(rules.RANKS[rank_up[0]][0]), after=t(rules.RANKS[rank_up[1]][0]),
                   effect=tenure_view(tenure, discount)["effect"])
    return {"face": face, "title": contract.get("name") or "", "sub": sub, "line": line,
            "keep": title_keep(contract.get("name"), contract.get("place")) if not illegal else "",
            "right": t(STRIP_EARNED, earned=money(earned + (bonus if finished else 0))),
            "right2": right2, "cells": cells, "banner": banner, "illegal": illegal, "finished": bool(finished)}


def event_summary(log, limit=3):
    """雇い主の一言の頼みに渡す、働いた間の出来事の行（新しい順に `limit` 件まで、古い順に並べ直す）。"""
    rows = [entry for entry in log or [] if isinstance(entry, dict) and entry.get("summary")]
    return [entry["summary"] for entry in rows[-int(limit):]]
