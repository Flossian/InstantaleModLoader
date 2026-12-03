# -*- coding: utf-8 -*-
"""筋に文を載せる: 供述・施設の主の話・言い直しを定型文で組み、AI に書かせるときの指定も作る。

ゲームのことを知らない。名前と施設の呼び方は呼ぶ側が渡す。
誰が嘘をついているかは筋（`plot`）から読むが、AI への指定（`orders_for`）には載せない。
指定は嘘をつく者も正直な者も同じ形で、供述3本・言い直し3本・一言2つを頼む。
形を揃えておくと、AI が犯人の供述だけを怪しく書く余地が無い。

AI が書いた文は1本ずつ検査し（`accept_*`）、落ちた1本だけ定型文のまま残す。
"""

from . import plot as plot_mod

SLOTS = plot_mod.SLOTS

#: 関わりと品の供述が否定の形になっているかを見る語。
#: 否定でない供述（「世話になっている」）が返ると、それを崩す話と食い違わなくなる。
DENIALS = ("無い", "ない", "知らん", "ません", "ねえ", "ぬ")

#: 居場所の供述で、その施設の中に居なかったことになる語。
#: 「近くを通った」に言い換えられると、施設の主の話（閉めていた・貸し切りだった）と食い違わなくなる。
OUTSIDE = ("の近く", "のそば", "の外", "の前を", "の裏", "の帰り", "通りかか", "向かいの")


def _by_id(rows):
    return {row["id"]: row for row in rows or []}


def tell_of(traits, axes, shorts, sex_word=""):
    """特徴を1行にする。引いた軸の順に並べて、最後に性別。"""
    parts = [shorts.get((axis["id"], traits.get(axis["id"])), "") for axis in axes]
    parts.append(sex_word)
    return "・".join(part for part in parts if part)


def compose(plot, book, rng, names, venue_names, victim, item, trait_words):
    """定型文で1件ぶんの文を組む。

    `names` は人物の番号順の名前、`venue_names` は施設の番号から呼び方への表、
    `trait_words` は `(軸, 値)` から連体形の語（「黒髪の」）への表。

    戻り値は `{"statements": 人物ごとの {種類: {"text", "retort"}}, "cards": {話の id: 文},
    "miss": 人物ごとの一言, "confession": 人物ごとの一言}`。
    """
    talk = book["talk"]
    nights, stays, ties = _by_id(book["nights"]), _by_id(book["stays"]), _by_id(talk["ties"])
    cards = {}
    for card in plot["cards"]:
        if card["kind"] == plot_mod.VENUE:
            cards[card["id"]] = nights[card["night"]]["fact"].format(place=venue_names[card["venue"]])
        elif card["kind"] == plot_mod.SALE:
            cards[card["id"]] = rng.choice(talk["sale"]).format(
                item=item, trait=trait_words.get((card["axis"], card["value"]), ""))
        elif card.get("tie"):
            cards[card["id"]] = ties[card["tie"]]["fact"].format(name=names[card["about"]], victim=victim)
        else:
            cards[card["id"]] = rng.choice(talk["seen"]).format(name=names[card["about"]], item=item)
    statements = []
    for who, row in enumerate(plot["statements"]):
        out = {}
        for slot in SLOTS:
            entry = row[slot]
            if slot == "place":
                text = stays[entry["stay"]]["claim"].format(place=venue_names[entry["venue"]])
            elif slot == "tie":
                text = rng.choice(talk["deny_tie"]).format(victim=victim)
            else:
                text = rng.choice(talk["deny_means"]).format(item=item)
            out[slot] = {"text": text, "retort": retort_of(plot, book, rng, who, slot, cards)}
        statements.append(out)
    return {"statements": statements, "cards": cards,
            "miss": [rng.choice(talk["miss"]) for _who in names],
            "confession": [rng.choice(talk["confess"]) for _who in names]}


def retort_of(plot, book, rng, who, slot, card_texts):
    """崩れたときの言い直し。正直な供述にも入れる（使われないが、AI への指定の形を揃える元になる）。"""
    talk = book["talk"]
    entry = plot["statements"][who][slot]
    secret = _by_id(talk["secrets"][slot]).get(entry.get("secret"))
    line = secret["retort"] if secret else rng.choice(talk["evasions"][slot])
    if entry.get("yields"):
        joint = "" if line.endswith(("。", "！", "？", "…")) else "。"
        line = "{}{}{}".format(line, joint, rng.choice(talk["lead"]).format(fact=card_texts[entry["yields"]]))
    return line


def orders_for(plot, book, who, names, venue_names, victim, item, composed):
    """容疑者1人ぶんの、AI への指定。供述3本と言い直し3本。嘘かどうかは載せない。

    `mean` は書いてほしい中身（定型文）、`must` は入っていなければならない語、`any` はどれか1つ入っていれば
    よい語、`avoid` は入っていてはならない語。検査（`accept`）も同じ表を見る。
    """
    stays = _by_id(book["stays"])
    others = [name for index, name in enumerate(names) if index != who]
    row = plot["statements"][who]
    orders = {}
    for slot in SLOTS:
        entry = row[slot]
        mine = composed["statements"][who][slot]
        say = {"mean": mine["text"], "must": [], "any": [], "avoid": list(others)}
        if slot == "place":
            stay = stays[entry["stay"]]
            say["must"] = [venue_names[entry["venue"]]]
            say["any"] = list(stay.get("hints") or [])
            # 別の過ごし方の語が混ざると、施設の様子との合い方が変わる。自分の定型文に在る語は除く
            say["avoid"] += [hint for other in book["stays"] if other["id"] != stay["id"]
                             for hint in other.get("hints") or []
                             if hint not in stay["claim"] and hint not in say["any"]]
            say["avoid"] += [word for word in OUTSIDE if word not in mine["text"]]
        else:
            say["any"] = list(DENIALS)
            if slot == "means":
                say["must"] = [item]
        back = {"mean": mine["retort"], "must": [], "any": [], "avoid": list(others)}
        if entry.get("yields"):
            about = plot_mod.card_by_id(plot, entry["yields"])["about"]
            back["must"] = [names[about]]
            back["avoid"] = [name for name in others if name != names[about]]
        orders[slot] = {"say": say, "back": back}
    return orders


def accept(text, order):
    """AI の書いた1本が指定どおりか。落ちた理由を返す（通れば None）。"""
    if not isinstance(text, str) or not text.strip():
        return "空"
    missing = [word for word in order.get("must") or [] if word and word not in text]
    if missing:
        return "{} が入っていない".format(missing)
    wanted = [word for word in order.get("any") or [] if word]
    if wanted and not any(word in text for word in wanted):
        return "{} のどれも入っていない".format(wanted)
    leaked = [word for word in order.get("avoid") or [] if word and word in text]
    if leaked:
        return "{} に触れている".format(leaked)
    return None


def fact_orders(plot, book, names, venue_names, owners, item, composed, trait_hints, sex_words):
    """施設の主と店の主の話の、AI への指定。言い直しから出る話は頼まない（名指しの文で、定型文のまま使う）。

    `owners` は話の id から語り手の名前への表、`trait_hints` は `(軸, 値)` から認める語の並びへの表。
    """
    nights = _by_id(book["nights"])
    orders = []
    for card in plot["cards"]:
        if card["kind"] == plot_mod.WORD:
            continue
        order = {"id": card["id"], "speaker": owners.get(card["id"], ""),
                 "mean": composed["cards"][card["id"]], "must": [], "any": [], "avoid": list(names)}
        if card["kind"] == plot_mod.VENUE:
            order["any"] = list(nights[card["night"]].get("hints") or [])
            order["avoid"] += [hint for other in book["nights"] if other["id"] != card["night"]
                               for hint in other.get("hints") or [] if hint not in order["any"]]
        else:
            order["must"] = [item]
            key = (card["axis"], card["value"])
            order["any"] = [word for word in trait_hints.get(key, ())
                            if not any(sex in word for sex in sex_words)]
            # ほかの軸の特徴や性別まで語られると、その1文で相手が決まりすぎる
            order["avoid"] += list(sex_words) + [hint for other, hints in sorted(trait_hints.items())
                                                 if other[0] != key[0] for hint in hints]
        orders.append(order)
    return orders
