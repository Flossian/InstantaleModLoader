# -*- coding: utf-8 -*-
"""事件の筋を組む: 誰がどの供述で嘘をつき、どの話がそれを崩すか。

ゲームのことも文言も知らない。扱うのは人物の番号と候補の id だけで、
名前・施設・文は入口（`city_case`）が後から載せる。
乱数器は呼ぶ側が渡す。

##### 供述と嘘

人物ごとに供述が3本ある（`SLOTS`）。

    place  その晩のどの刻に、どの施設に居たか。居合わせた相手を特徴1つで言うことがある
    tie    被害者との関わり。人物ごとに別の種類（借金・口論…）を否定する
    means  手口に使われた品

嘘の本数は役で決まる。犯人は3本とも、濃い容疑者（無実の1人）は2本、ほかの無実の者は1本。
3本とも崩れた者が犯人で、2本崩れた者は犯人か濃い容疑者のどちらかになる。

##### 嘘を崩す話

    venue  施設の主が語る、あの晩の刻ごとの客の数。名前は言わない。
           その施設を挙げた place の嘘を全部崩す。誰が嘘かは、言い分の人数と見比べて読む
    sale   店の主が語る、品を渡した相手。特徴1つで言い、人物の中で1人に決まる。means の嘘を1本崩す
    word   崩れた供述の言い直しから出る話。別の人物の嘘を1本崩す。名前は言わない。
           tie を崩す話は関わりの種類で、means を崩す話は特徴1つで相手を言う

tie の嘘は word でしか崩れない。犯人は tie でも嘘をつくので、
言い直しを1つはたどらないと3本目に届かない。
どの話も名指しをしないので、誰のどの供述に当てるかは、聞いた供述と見た目から決める。

##### 役が割れない条件

言い直しが話を出すかどうかで役が割れると、崩した時点で犯人が分かる。
犯人の嘘も1本は話を出し、無実の嘘にも話を出さないものを残す。
言い直しで別の事情を語るか濁すかも、役と関わりなく引く。
"""

SLOTS = ("place", "tie", "means")

#: 役ごとの嘘の本数。
LIES_CULPRIT = 3
LIES_HEAVY = 2
LIES_OTHER = 1

#: 人数の下限。犯人・濃い容疑者・ほかの無実の者が1人ずつ要る。
LEAST_SUSPECTS = 3

#: 店の話で崩す means の嘘の割合。残りは言い直しの話で崩す。
SALE_CHANCE = 0.5

#: 言い直しで別の事情を語らず、濁す割合。役によらない。
EVADE_CHANCE = 1.0 / 3

VENUE = "venue"
SALE = "sale"
WORD = "word"


#: あの晩の刻の数（宵・夜半・明け方）。呼び方は候補の束（`venues.json`）が持つ。
BANDS = 3
#: 居場所の供述が言う刻の範囲 `(始め, 終わり)`。
SPANS = ((0, 0), (0, 1), (1, 2), (0, 2), (1, 1), (2, 2))
#: 嘘をつく者が誰かを「見た」と言う割合を、その事件の正直な者の割合に寄せる倍率と、正直な者が居ないときの割合。
#: 見たと言うかどうかで嘘が読めないようにする（言い分の重なる相手が居ない分だけ、倍率を1より上に置く）。
FALSE_SIGHT_SCALE = 1.4
FALSE_SIGHT_CHANCE = 0.3


def covers(span, band):
    return span[0] <= band <= span[1]


def meets(place_a, place_b):
    """2人の言い分が、同じ施設の同じ刻に重なるか。`place` は `(施設, 範囲)`。"""
    return place_a[0] == place_b[0] and place_a[1][0] <= place_b[1][1] and place_b[1][0] <= place_a[1][1]


def head_counts(places, liars, venue):
    """その施設に、刻ごとに本当に居た人数。嘘をつく者は、挙げた施設に一度も居なかった。"""
    return [sum(1 for who, (named, span) in sorted(places.items())
                if who not in liars and named == venue and covers(span, band)) for band in range(BANDS)]


def readings(places, counts, sights):
    """聞ける話だけから読める「居場所で嘘をついている者の組」の並び。

    使うのは3つ。全員の言い分（施設と刻の範囲）、施設の主の言う刻ごとの人数、
    言い分に添えた「誰を見たか」（正直な者の言う分は本当。嘘をつく者の言う分は当てにならない）。
    1通りに決まるなら、突きつける前に相手を読み切れる。
    """
    import itertools
    people = sorted(places)
    found = []
    for size in range(len(people) + 1):
        for picked in itertools.combinations(people, size):
            liars = set(picked)
            if any(head_counts(places, liars, venue) != list(said) for venue, said in sorted(counts.items())):
                continue
            fine = True
            for who in people:
                if who in liars:
                    continue
                seen = sights.get(who)
                if seen is None:
                    fine = not any(other != who and other not in liars and meets(places[who], places[other])
                                   for other in people)
                else:
                    fine = seen not in liars and meets(places[who], places[seen])
                if not fine:
                    break
            if fine:
                found.append(liars)
    return found


def _roles(rng, count):
    culprit = rng.randrange(count)
    heavy = rng.choice([i for i in range(count) if i != culprit])
    lies = {}
    for who in range(count):
        if who == culprit:
            slots = list(SLOTS)
        elif who == heavy:
            slots = rng.sample(SLOTS, LIES_HEAVY)
        else:
            slots = rng.sample(SLOTS, LIES_OTHER)
        for slot in slots:
            lies[(who, slot)] = None
    return culprit, heavy, lies


#: 特徴を振り直す回数の上限。
TRAIT_ATTEMPTS = 200


def _traits(rng, count, axes):
    """特徴を振る。役は見ない（役で配り方を縛ると、配り方から役が読める）。

    全員が「その人物だけの特徴」を1つは持つまで振り直す。
    特徴1つで相手を言う話（店の話・品を見たという話）を、誰についても作れるようにしておく。
    嘘をつく者にだけ求めると、1人に決まる特徴の無い者は品で嘘をついていないと読める。
    """
    traits = []
    for _attempt in range(TRAIT_ATTEMPTS):
        traits = [{axis["id"]: rng.choice([v["id"] for v in axis["values"]]) for axis in axes}
                  for _who in range(count)]
        if all(unique_trait(traits, who) for who in range(count)):
            break
    return traits


def unique_trait(traits, who):
    """その人物だけが持つ特徴 `(軸, 値)`。無ければ None。"""
    found = []
    for axis, value in sorted(traits[who].items()):
        if sum(1 for other in traits if other.get(axis) == value) == 1:
            found.append((axis, value))
    return found


def _places(rng, count, lies, venues):
    """place の供述を配る。戻り値は `(人物ごとの (施設, 刻の範囲), 人物ごとの見たと言う相手 か None)`。

    正直な者は、同じ施設の同じ刻に本当に居合わせた相手を1人言う（居なければ言わない）。
    嘘をつく者は、言い分が重なる相手を見たと言うことがある。
    """
    if venues < 1:
        return None
    liars = {who for who in range(count) if (who, "place") in lies}
    places = {who: (rng.randrange(venues), rng.choice(SPANS)) for who in range(count)}
    sights = {}
    honest = [who for who in range(count) if who not in liars]
    for who in honest:
        near = [other for other in honest if other != who and meets(places[who], places[other])]
        sights[who] = rng.choice(near) if near else None
    chance = FALSE_SIGHT_CHANCE
    if honest:
        chance = max(chance, min(1.0, FALSE_SIGHT_SCALE * sum(1 for who in honest if sights[who] is not None) / len(honest)))
    for who in sorted(liars):
        near = [other for other in range(count) if other != who and meets(places[who], places[other])]
        sights[who] = rng.choice(near) if near and rng.random() < chance else None
    return places, sights


def lay(rng, count, venues, shop, book):
    """筋を1つ組む。`(筋, None)` か `(None, 組めなかった理由)`。

    `venues` は挙げられる施設の数、`shop` は品の出どころの店が在るか。
    `book` は候補の束で、`ties` / `secrets` / `axes` を見る。
    条件に落ちたら組み直すのは呼ぶ側（`draw`）。
    """
    if count < LEAST_SUSPECTS:
        return None, "人数が足りない"
    ties, secrets = book.get("ties") or [], book.get("secrets") or {}
    axes = book.get("axes") or []
    culprit, heavy, lies = _roles(rng, count)
    traits = _traits(rng, count, axes)
    if any(not unique_trait(traits, who) for who in range(count)):
        return None, "特徴1つで決まらない人物が居る"

    # 関わりの供述は、人物ごとに別の種類を否定する。種類が重なると、名前を言わない話の相手が決まらない
    if len(ties) < count:
        return None, "関わりの候補が足りない"
    tie_of = rng.sample([tie["id"] for tie in ties], count)

    placed = _places(rng, count, lies, venues)
    if placed is None:
        return None, "place の供述を配れない"
    place_of, sight_of = placed
    place_liars = {who for who in range(count) if (who, "place") in lies}
    named = sorted({venue for venue, _span in place_of.values()})
    count_of = {venue: head_counts(place_of, place_liars, venue) for venue in named}
    # 居場所の嘘は、突きつける前に読み切れること。読みが割れる筋は、当てずっぽうで刻を使わせるだけになる
    if readings(place_of, count_of, sight_of) != [place_liars]:
        return None, "居場所の読みが1通りに決まらない"
    # 嘘をつく者だけが挙げた枠ばかりだと、主の「誰も居なかった」と見比べるだけで全部決まる
    if not any(any(count_of[place_of[who][0]][band] for band in range(BANDS) if covers(place_of[who][1], band))
               for who in place_liars):
        return None, "人数を見比べるだけで居場所の嘘が全部決まる"
    cards = []

    def card(kind, breaks, **extra):
        found = dict(extra, id="k{}".format(len(cards) + 1), kind=kind, breaks=sorted(breaks))
        cards.append(found)
        return found["id"]

    for venue in named:
        hit = [(who, "place") for who in sorted(place_liars) if place_of[who][0] == venue]
        made = card(VENUE, hit, venue=venue, counts=count_of[venue])
        for key in hit:
            lies[key] = made

    # means: 店の話で崩すのは1本まで（店は1つ、話も1つ）。相手は特徴1つで1人に決まる者に限る
    if shop:
        for who in rng.sample(range(count), count):
            if (who, "means") not in lies or rng.random() >= SALE_CHANCE:
                continue
            marks = unique_trait(traits, who)
            if not marks:
                continue
            axis, value = rng.choice(marks)
            lies[(who, "means")] = card(SALE, [(who, "means")], buyer=who, axis=axis, value=value)
            break

    # 言い直しの話: まだ崩す話の無い嘘へ、別の人物の嘘を割り当てる。輪にならないよう、崩せる順に足す
    waiting = [key for key in sorted(lies) if lies[key] is None]
    rng.shuffle(waiting)
    ready = [key for key in sorted(lies) if lies[key] is not None]
    yields = {}
    for target in waiting:
        givers = [key for key in ready if key[0] != target[0] and key not in yields]
        if not givers:
            return None, "言い直しの話を出す嘘が足りない"
        giver = rng.choice(givers)
        extra = {"giver": list(giver), "about": target[0]}
        if target[1] == "tie":
            extra["tie"] = tie_of[target[0]]
        else:
            marks = unique_trait(traits, target[0])
            if not marks:
                return None, "品の話の相手が特徴1つで決まらない"
            extra["axis"], extra["value"] = rng.choice(marks)
        made = card(WORD, [target], **extra)
        yields[giver] = made
        lies[target] = made
        ready.append(target)

    if not any(key[0] == culprit for key in yields):
        return None, "犯人の嘘が話を出さない"
    if all(key in yields for key in lies if key[0] != culprit):
        return None, "無実の嘘がすべて話を出す"

    statements = []
    for who in range(count):
        row = {}
        for slot in SLOTS:
            lying = (who, slot) in lies
            entry = {"lie": lying, "by": lies.get((who, slot)), "yields": yields.get((who, slot))}
            if slot == "place":
                entry["venue"], entry["span"] = place_of[who][0], list(place_of[who][1])
                seen = sight_of.get(who)
                entry["saw"] = None
                if seen is not None:
                    axis, value = rng.choice(unique_trait(traits, seen))
                    entry["saw"] = {"who": seen, "axis": axis, "value": value}
            if slot == "tie":
                entry["tie"] = tie_of[who]
            if lying:
                # 犯人も無実の者も同じ引き方にする。役で分けると、1本崩した時点で犯人かどうかが分かる
                pool = [s["id"] for s in (secrets.get(slot) or [])]
                evades = not pool or rng.random() < EVADE_CHANCE
                entry["secret"] = None if evades else rng.choice(pool)
            row[slot] = entry
        statements.append(row)
    plot = {"count": count, "culprit": culprit, "heavy": heavy, "traits": traits,
            "statements": statements, "cards": cards}
    return plot, None


def draw(rng, count, venues, shop, book, attempts=300):
    """条件を満たす筋が出るまで組み直す。戻り値は `(筋, 落ちた理由の数え)`。"""
    reasons = {}
    for _attempt in range(max(1, attempts)):
        plot, why = lay(rng, count, venues, shop, book)
        if plot is not None:
            problems = check(plot, book)
            if not problems:
                return plot, reasons
            why = problems[0]
        reasons[why] = reasons.get(why, 0) + 1
    return None, reasons


# ---------------------------------------------------------------- 検算
def lies_of(plot, who=None):
    """嘘の供述 `(人物, 種類)` の並び。"""
    return [(index, slot) for index, row in enumerate(plot["statements"]) for slot in SLOTS
            if row[slot]["lie"] and (who is None or index == who)]


def card_by_id(plot, card_id):
    for card in plot["cards"]:
        if card["id"] == card_id:
            return card
    return None


def needs(plot, key, seen=None):
    """その嘘を崩すまでに崩しておく嘘の集合（自分を含む）。輪があれば None。"""
    seen = set() if seen is None else seen
    trail = []
    while key not in seen:
        if key in trail:
            return None
        trail.append(key)
        card = card_by_id(plot, plot["statements"][key[0]][key[1]]["by"])
        if card is None:
            return None
        if card["kind"] != WORD:
            break
        key = tuple(card["giver"])
    seen.update(trail)
    return seen


def breaks_for(plot, who, count):
    """その人物の嘘を `count` 本崩すのに要る、崩す嘘の最少の本数。届かなければ None。"""
    import itertools
    own = lies_of(plot, who)
    best = None
    for picked in itertools.combinations(own, count):
        seen = set()
        for key in picked:
            if needs(plot, key, seen) is None:
                seen = None
                break
        if seen is not None and (best is None or len(seen) < best):
            best = len(seen)
    return best


def check(plot, book):
    """筋が条件を満たしているか。満たしていない点を文の並びで返す（空なら良い）。"""
    problems = []
    count, culprit, heavy = plot["count"], plot["culprit"], plot["heavy"]
    for who in range(count):
        want = LIES_CULPRIT if who == culprit else LIES_HEAVY if who == heavy else LIES_OTHER
        if len(lies_of(plot, who)) != want:
            problems.append("人物 {} の嘘が {} 本でない".format(who, want))
    breakers = {}
    for card in plot["cards"]:
        if not card["breaks"] and card["kind"] != VENUE:
            # 施設の主の話は、正直な者しか挙げていない施設にも在る（言い分の裏が取れる）
            problems.append("話 {} が何も崩さない".format(card["id"]))
        for who, slot in card["breaks"]:
            breakers.setdefault((who, slot), []).append(card["id"])
            if not plot["statements"][who][slot]["lie"]:
                problems.append("話 {} が正直な供述を崩す".format(card["id"]))
    for key in lies_of(plot):
        got = breakers.get(key, [])
        if len(got) != 1 or plot["statements"][key[0]][key[1]]["by"] != got[0]:
            problems.append("嘘 {} を崩す話が1つでない".format(key))
        elif needs(plot, key) is None:
            problems.append("嘘 {} へ届かない".format(key))
        if key[1] == "tie" and got and card_by_id(plot, got[0])["kind"] != WORD:
            problems.append("関わりの嘘 {} が言い直し以外で崩れる".format(key))
    if any(not unique_trait(plot["traits"], who) for who in range(count)):
        problems.append("特徴1つで決まらない人物が居る")
    places = {who: (row["place"]["venue"], tuple(row["place"]["span"]))
              for who, row in enumerate(plot["statements"])}
    place_liars = {who for who, row in enumerate(plot["statements"]) if row["place"]["lie"]}
    sights = {who: (row["place"].get("saw") or {}).get("who") for who, row in enumerate(plot["statements"])}
    counts = {}
    for card in plot["cards"]:
        if card["kind"] != VENUE:
            continue
        counts[card["venue"]] = card["counts"]
        if list(card["counts"]) != head_counts(places, place_liars, card["venue"]):
            problems.append("話 {} の人数が、正直な者の言い分と合わない".format(card["id"]))
        if sorted(card["breaks"]) != [(who, "place") for who in sorted(place_liars)
                                      if places[who][0] == card["venue"]]:
            problems.append("話 {} が崩す供述が、その施設を挙げた嘘と違う".format(card["id"]))
    if sorted(counts) != sorted({venue for venue, _span in places.values()}):
        problems.append("挙げられた施設と、主の話の在る施設が違う")
    for who, seen in sorted(sights.items()):
        saw = plot["statements"][who]["place"].get("saw")
        if seen is None:
            continue
        if not meets(places[who], places[seen]) or (who not in place_liars and seen in place_liars):
            problems.append("人物 {} の見たと言う相手が、居合わせていない".format(who))
        if (saw["axis"], saw["value"]) not in unique_trait(plot["traits"], seen):
            problems.append("人物 {} の見たと言う相手が、特徴1つで決まらない".format(who))
    if not problems and readings(places, counts, sights) != [place_liars]:
        problems.append("居場所の読みが1通りに決まらない")
    kinds = [row["tie"].get("tie") for row in plot["statements"]]
    if None in kinds or len(set(kinds)) != len(kinds):
        problems.append("関わりの種類が人物ごとに別でない")
    for card in plot["cards"]:
        if card["kind"] == SALE and (card["axis"], card["value"]) not in unique_trait(
                plot["traits"], card["buyer"]):
            problems.append("店の話 {} の特徴が1人に決まらない".format(card["id"]))
        if card["kind"] != WORD:
            continue
        if card["giver"][0] == card["about"]:
            problems.append("話 {} が自分の嘘を崩す".format(card["id"]))
        if card.get("tie"):
            if card["tie"] != plot["statements"][card["about"]]["tie"].get("tie"):
                problems.append("話 {} の関わりの種類が相手の供述と違う".format(card["id"]))
        elif (card.get("axis"), card.get("value")) not in unique_trait(plot["traits"], card["about"]):
            problems.append("話 {} の特徴が1人に決まらない".format(card["id"]))
    givers = {tuple(card["giver"]) for card in plot["cards"] if card["kind"] == WORD}
    if not any(key[0] == culprit for key in givers):
        problems.append("犯人の嘘が話を出さない")
    if all(key in givers for key in lies_of(plot) if key[0] != culprit):
        problems.append("無実の嘘がすべて話を出す")
    return problems
