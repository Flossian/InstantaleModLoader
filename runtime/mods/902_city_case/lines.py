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
#: 「近くを通った」に言い換えられると、施設の主の話（刻ごとの客の数）と食い違わなくなる。
OUTSIDE = ("の近く", "のそば", "の外", "の前を", "の裏", "の帰り", "通りかか", "向かいの")


def _by_id(rows):
    return {row["id"]: row for row in rows or []}


def band_words(night):
    return [band["word"] for band in night["bands"]]


def number_word(night, count):
    """人数の言い方（定型文に使う語）。表に無い人数は数字で言う。"""
    numbers = night["numbers"]
    return numbers[count][0] if 0 <= count < len(numbers) else "{}人".format(count)


def counts_text(night, rng, place, counts):
    """施設の主の話。刻ごとの客の数を言う。名前は言わない。"""
    if not any(counts):
        return rng.choice(night["counts_none"]).format(place=place)
    words = band_words(night)
    return rng.choice(night["counts"]).format(
        place=place, b0=words[0], b1=words[1], b2=words[2],
        n0=number_word(night, counts[0]), n1=number_word(night, counts[1]), n2=number_word(night, counts[2]))


def place_text(night, rng, place, entry, trait_words):
    """居場所の供述。戻り値は `(文, 居合わせた相手を言う一言)`。"""
    words = band_words(night)
    first, last = entry["span"]
    if first == last:
        text = rng.choice(night["only"]).format(band=words[first], place=place)
    else:
        text = rng.choice(night["range"]).format(first=words[first], last=words[last], place=place)
    saw = entry.get("saw")
    if saw:
        sight = rng.choice(night["saw"]).format(trait=trait_words.get((saw["axis"], saw["value"]), ""))
    else:
        sight = rng.choice(night["saw_none"])
    return "{}。{}".format(text, sight), sight


def tell_of(traits, axes, shorts, sex_word=""):
    """特徴を1行にする。引いた軸の順に並べて、最後に性別。"""
    parts = [shorts.get((axis["id"], traits.get(axis["id"])), "") for axis in axes]
    parts.append(sex_word)
    return "・".join(part for part in parts if part)


def compose(plot, book, rng, names, venue_names, victim, item, trait_words):
    """定型文で1件ぶんの文を組む。

    `names` は人物の番号順の名前、`venue_names` は施設の番号から呼び方への表、
    `trait_words` は `(軸, 値)` から連体形の語（「黒髪の」）への表。

    戻り値は `{"statements": 人物ごとの {種類: {"text", "retort", "why"}}（居場所には `saw` も）, "cards": {話の id: 文},
    `why` は言い直しのうち、ほかの者の話を継ぐ前の部分（決着の後の真相の画面に出す）。
    "miss": 人物ごとの一言, "confession": 人物ごとの一言}`。
    """
    talk = book["talk"]
    night, ties = book["night"], _by_id(talk["ties"])
    cards = {}
    for card in plot["cards"]:
        if card["kind"] == plot_mod.VENUE:
            cards[card["id"]] = counts_text(night, rng, venue_names[card["venue"]], card["counts"])
        elif card["kind"] == plot_mod.SALE:
            cards[card["id"]] = rng.choice(talk["sale"]).format(
                item=item, trait=trait_words.get((card["axis"], card["value"]), ""))
        elif card.get("tie"):
            cards[card["id"]] = ties[card["tie"]]["fact"].format(victim=victim)
        else:
            cards[card["id"]] = rng.choice(talk["seen"]).format(
                item=item, trait=trait_words.get((card["axis"], card["value"]), ""))
    statements = []
    for who, row in enumerate(plot["statements"]):
        out = {}
        for slot in SLOTS:
            entry = row[slot]
            sight = None
            if slot == "place":
                text, sight = place_text(night, rng, venue_names[entry["venue"]], entry, trait_words)
            elif slot == "tie":
                text = ties[entry["tie"]]["deny"].format(victim=victim)
            else:
                text = rng.choice(talk["deny_means"]).format(item=item)
            plain, retort = retort_of(plot, book, rng, who, slot, cards, venue_names)
            out[slot] = {"text": text, "retort": retort, "why": plain}
            if sight is not None:
                out[slot]["saw"] = sight
        statements.append(out)
    return {"statements": statements, "cards": cards,
            "miss": [rng.choice(talk["miss"]) for _who in names],
            "confession": [rng.choice(talk["confess"]) for _who in names]}


def retort_of(plot, book, rng, who, slot, card_texts, venue_names):
    """崩れたときの言い直し。正直な供述にも入れる（使われないが、AI への指定の形を揃える元になる）。

    居場所の言い直しは、別の施設に居た（`back`）か、どこにも居なかったかを必ず言う。
    戻り値は `(言い直しだけの文, 話の継ぎまで入れた文)`。
    """
    talk = book["talk"]
    entry = plot["statements"][who][slot]
    secret = _by_id(talk["secrets"][slot]).get(entry.get("secret"))
    back = entry.get("back") if slot == "place" else None
    pool = talk["evasions"][slot]
    if slot == "place":
        pool = [line for line in pool if ("{place}" in line) == (back is not None)]
    line = secret["retort"] if secret else rng.choice(pool)
    if back is not None:
        line = line.format(place=venue_names[back])
    plain = line
    if entry.get("yields"):
        joint = "" if line.endswith(("。", "！", "？", "…")) else "。"
        line = "{}{}{}".format(line, joint, rng.choice(talk["lead"]).format(fact=card_texts[entry["yields"]]))
    return plain, line


def orders_for(plot, book, who, names, venue_names, victim, item, composed, trait_hints=None,
               sex_words=()):
    """容疑者1人ぶんの、AI への指定。供述3本と言い直し3本。嘘かどうかは載せない。

    `mean` は書いてほしい中身（定型文）、`must` は入っていなければならない語、`any` と `also` はそれぞれ
    どれか1つ入っていればよい語、`avoid` は入っていてはならない語。検査（`accept`）も同じ表を見る。
    `trait_hints` は `(軸, 値)` から認める語の並びへの表（言い直しの中で特徴を言う話に使う）。
    """
    night, ties = book["night"], _by_id(book["talk"]["ties"])
    words = band_words(night)
    trait_hints = trait_hints or {}
    others = [name for index, name in enumerate(names) if index != who]
    row = plot["statements"][who]
    orders = {}
    for slot in SLOTS:
        entry = row[slot]
        mine = composed["statements"][who][slot]
        say = {"mean": mine["text"], "must": [], "any": [], "avoid": list(others)}
        if slot == "place":
            first, last = entry["span"]
            say["must"] = [venue_names[entry["venue"]]] + sorted({words[first], words[last]}, key=words.index)
            # 言っていない刻の語が混ざると、主の言う人数との合い方が変わる
            say["avoid"] += [word for index, word in enumerate(words) if not first <= index <= last]
            say["avoid"] += [word for word in OUTSIDE if word not in mine["text"]]
            saw = entry.get("saw")
            if saw:
                # 居合わせた相手は特徴1つで言う。ほかの軸の特徴や性別まで語られると、読みが変わる
                key = (saw["axis"], saw["value"])
                say["also"] = [word for word in trait_hints.get(key, ())
                               if not any(sex in word for sex in sex_words)]
                say["avoid"] += list(sex_words) + [hint for other, hints in sorted(trait_hints.items())
                                                   if other[0] != key[0] for hint in hints
                                                   if hint not in mine["text"]]
            else:
                say["also"] = list(night["saw_none_hints"])
                say["avoid"] += [hint for _key, hints in sorted(trait_hints.items()) for hint in hints
                                 if hint not in mine["text"]]
        else:
            say["any"] = list(DENIALS)
            if slot == "means":
                say["must"] = [item]
            else:
                # 何を否定しているかが変わると、種類で相手を言う話と合わなくなる
                own = ties[entry["tie"]]
                say["also"] = list(own.get("hints") or [])
                say["avoid"] += [hint for other in book["talk"]["ties"] if other["id"] != own["id"]
                                 for hint in other.get("hints") or []
                                 if hint not in mine["text"] and hint not in say["also"]]
        # 言い直しから出る話は名前を言わない。関わりは種類の語、品は特徴の語で相手を言う
        back = {"mean": mine["retort"], "must": [], "any": [], "also": [], "avoid": list(others)}
        if slot == "place":
            # 言い直した居場所は、施設の主の話と見比べる。別の施設の名前や、言っていない刻が混ざると裏が取れない
            first, last = entry["span"]
            if entry.get("back") is not None:
                back["must"] = [venue_names[entry["back"]]]
            else:
                back["also"] = list(night["alone_hints"])
            back["avoid"] += [name for index, name in sorted(venue_names.items())
                              if index not in (entry["venue"], entry.get("back")) and name not in mine["retort"]]
            back["avoid"] += [word for index, word in enumerate(words) if not first <= index <= last]
        if entry.get("yields"):
            card = plot_mod.card_by_id(plot, entry["yields"])
            if card.get("tie"):
                back["any"] = list(ties[card["tie"]].get("hints") or [])
            else:
                key = (card["axis"], card["value"])
                back["must"] = back["must"] + [item]
                back["any"] = [word for word in trait_hints.get(key, ())
                               if not any(sex in word for sex in sex_words)]
                back["avoid"] += list(sex_words) + [hint for other, hints in sorted(trait_hints.items())
                                                    if other[0] != key[0] for hint in hints
                                                    if hint not in mine["retort"]]
        orders[slot] = {"say": say, "back": back}
    return orders


def accept(text, order):
    """AI の書いた1本が指定どおりか。落ちた理由を返す（通れば None）。"""
    if not isinstance(text, str) or not text.strip():
        return "空"
    missing = [word for word in order.get("must") or [] if word and word not in text]
    if missing:
        return "{} が入っていない".format(missing)
    for group in ("any", "also"):
        wanted = [word for word in order.get(group) or [] if word]
        if wanted and not any(word in text for word in wanted):
            return "{} のどれも入っていない".format(wanted)
    leaked = [word for word in order.get("avoid") or [] if word and word in text]
    if leaked:
        return "{} に触れている".format(leaked)
    if order.get("counts"):
        return counts_wrong(text, order["counts"])
    return None


def counts_wrong(text, spec):
    """刻ごとの人数が指定どおりに言えているか。落ちた理由を返す（通れば None）。

    `spec` は `{"bands": 刻の語3つ, "want": 刻ごとの認める語の並び, "others": 刻ごとの、言ってはならない人数の語}`。
    刻の語が早い順に出てくること、それぞれの刻の語から次の刻の語までの間に、その刻の人数だけが言われていることを見る。
    """
    marks, start = [], 0
    for word in spec["bands"]:
        at = text.find(word, start)
        if at < 0:
            return "刻の語 {} が順に入っていない".format(word)
        marks.append((at, at + len(word)))
        start = at + len(word)
    for index, (_at, after) in enumerate(marks):
        until = marks[index + 1][0] if index + 1 < len(marks) else len(text)
        part = text[after:until]
        if not any(word in part for word in spec["want"][index]):
            return "{} の人数が {} のどれでもない".format(spec["bands"][index], spec["want"][index])
        wrong = [word for word in spec["others"][index] if word in part]
        if wrong:
            return "{} に別の人数 {} が入っている".format(spec["bands"][index], wrong)
    return None


def fact_orders(plot, book, names, venue_names, owners, item, composed, trait_hints, sex_words):
    """施設の主と店の主の話の、AI への指定。言い直しから出る話は頼まない（言い直しの台詞の中で語られる）。

    `owners` は話の id から語り手の名前への表、`trait_hints` は `(軸, 値)` から認める語の並びへの表。
    """
    night = book["night"]
    orders = []
    for card in plot["cards"]:
        if card["kind"] == plot_mod.WORD:
            continue
        order = {"id": card["id"], "speaker": owners.get(card["id"], ""),
                 "mean": composed["cards"][card["id"]], "must": [], "any": [], "avoid": list(names)}
        if card["kind"] == plot_mod.VENUE:
            numbers = night["numbers"]
            counts = card["counts"]
            if not any(counts):
                # 誰も居なかった、の1文。人数の語（一人・二人…）が出たら別の話になる。「一人も」は認める
                order["any"] = list(night["counts_none_hints"])
                order["avoid"] += [word for row in numbers[2:] for word in row]
            else:
                def said(count):
                    return list(numbers[count]) if 0 <= count < len(numbers) else ["{}人".format(count)]
                order["counts"] = {
                    "bands": band_words(night), "want": [said(count) for count in counts],
                    # 0人を言う語（居ない・誰も）は言い回しの中に紛れやすいので、取り違えは1人以上の語だけで見る
                    "others": [[word for index, row in enumerate(numbers) if index and index != count
                                for word in row] for count in counts]}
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
