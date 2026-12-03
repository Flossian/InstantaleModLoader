# -*- coding: utf-8 -*-
"""事件の筋を組む: 誰がどの供述で嘘をつき、どの話がそれを崩すか。

ゲームのことも文言も知らない。扱うのは人物の番号と候補の id だけで、
名前・施設・文は入口（`city_case`）が後から載せる。
乱数器は呼ぶ側が渡す。

##### 供述と嘘

人物ごとに供述が3本ある（`SLOTS`）。

    place  その晩どこに居たか
    tie    被害者との関わり
    means  手口に使われた品

嘘の本数は役で決まる。犯人は3本とも、濃い容疑者（無実の1人）は2本、ほかの無実の者は1本。
3本とも崩れた者が犯人で、2本崩れた者は犯人か濃い容疑者のどちらかになる。

##### 嘘を崩す話

    venue  施設の主が語る、その晩の施設の様子。その施設を挙げた place の嘘を全部崩す。
           同じ施設を挙げた正直な者の供述とは話が合う
    sale   店の主が語る、品を渡した相手。特徴1つで言い、人物の中で1人に決まる。means の嘘を1本崩す
    word   崩れた供述の言い直しから出る話。名指しで別の人物の嘘を1本崩す

tie の嘘は word でしか崩れない。犯人は tie でも嘘をつくので、
言い直しを1つはたどらないと3本目に届かない。

##### 役が割れない条件

言い直しが話を出すかどうかで役が割れると、崩した時点で犯人が分かる。
犯人の嘘も1本は話を出し、無実の嘘にも話を出さないものを残す。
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

VENUE = "venue"
SALE = "sale"
WORD = "word"


def fits(stay, night_id):
    """その過ごし方が、施設の様子と話が合うか。"""
    return night_id in (stay.get("fits") or ())


def usable_nights(nights, stays):
    """嘘に使える様子（食い違う過ごし方が1つは在る）と、正直な者も挙げられる様子（合う過ごし方が在る）。"""
    for_lies = [n for n in nights if any(not fits(s, n["id"]) for s in stays)]
    for_truth = [n for n in for_lies if any(fits(s, n["id"]) for s in stays)]
    return for_lies, for_truth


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


def _traits(rng, count, axes):
    """特徴を自由に振る。条件は後で見る（配り方を縛ると、配り方から役が読める）。"""
    return [{axis["id"]: rng.choice([v["id"] for v in axis["values"]]) for axis in axes}
            for _who in range(count)]


def unique_trait(traits, who):
    """その人物だけが持つ特徴 `(軸, 値)`。無ければ None。"""
    found = []
    for axis, value in sorted(traits[who].items()):
        if sum(1 for other in traits if other.get(axis) == value) == 1:
            found.append((axis, value))
    return found


def _places(rng, count, lies, venues, nights, stays):
    """place の供述を配る。戻り値は `(人物ごとの (施設, 過ごし方), 施設ごとの様子)`。組めなければ None。"""
    for_lies, for_truth = usable_nights(nights, stays)
    liars = [who for who in range(count) if (who, "place") in lies]
    honest = [who for who in range(count) if (who, "place") not in lies]
    if not liars or not for_lies or venues < 1:
        return None
    named, night_of = {}, {}
    for index, who in enumerate(liars):
        named[who] = rng.randrange(venues)
        if named[who] in night_of:
            continue
        # 正直な者が挙げられる施設を1つは作る。最初の施設の様子を、合う過ごし方の在るものから引く
        pool = for_truth if (honest and index == 0 and for_truth) else for_lies
        night_of[named[who]] = rng.choice(pool)["id"]
    open_to_truth = [v for v, night in sorted(night_of.items())
                     if any(fits(s, night) for s in stays)]
    if honest and not open_to_truth:
        return None
    stay_of, used = {}, {}
    for who in liars + honest:
        if who in honest:
            named[who] = rng.choice(open_to_truth)
        night = night_of[named[who]]
        lying = who in liars
        pool = [s["id"] for s in stays if fits(s, night) != lying]
        # 同じ施設で同じ過ごし方が並ぶと、片方が崩れた時点でもう片方の真偽も分かる。別のものを先に使う
        fresh = [s for s in pool if s not in used.setdefault(named[who], set())]
        stay_of[who] = rng.choice(fresh or pool)
        used[named[who]].add(stay_of[who])
    return {who: (named[who], stay_of[who]) for who in range(count)}, night_of


def lay(rng, count, venues, shop, book):
    """筋を1つ組む。`(筋, None)` か `(None, 組めなかった理由)`。

    `venues` は挙げられる施設の数、`shop` は品の出どころの店が在るか。
    `book` は候補の束で、`nights` / `stays` / `ties` / `secrets` / `axes` を見る。
    条件に落ちたら組み直すのは呼ぶ側（`draw`）。
    """
    if count < LEAST_SUSPECTS:
        return None, "人数が足りない"
    nights, stays = book.get("nights") or [], book.get("stays") or []
    ties, secrets = book.get("ties") or [], book.get("secrets") or {}
    axes = book.get("axes") or []
    culprit, heavy, lies = _roles(rng, count)
    traits = _traits(rng, count, axes)

    placed = _places(rng, count, lies, venues, nights, stays)
    if placed is None:
        return None, "place の供述を配れない"
    place_of, night_of = placed
    cards = []

    def card(kind, breaks, **extra):
        found = dict(extra, id="k{}".format(len(cards) + 1), kind=kind, breaks=sorted(breaks))
        cards.append(found)
        return found["id"]

    for venue in sorted(night_of):
        hit = [(who, "place") for who in range(count)
               if (who, "place") in lies and place_of[who][0] == venue]
        made = card(VENUE, hit, venue=venue, night=night_of[venue])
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
    yields, tie_ids = {}, [tie["id"] for tie in ties]
    rng.shuffle(tie_ids)
    for target in waiting:
        givers = [key for key in ready if key[0] != target[0] and key not in yields]
        if not givers:
            return None, "言い直しの話を出す嘘が足りない"
        giver = rng.choice(givers)
        extra = {"giver": list(giver), "about": target[0]}
        if target[1] == "tie":
            if not tie_ids:
                return None, "関わりの候補が足りない"
            extra["tie"] = tie_ids.pop()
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
                entry["venue"], entry["stay"] = place_of[who]
            if lying and who != culprit:
                pool = [s["id"] for s in (secrets.get(slot) or [])]
                entry["secret"] = rng.choice(pool) if pool else None
            row[slot] = entry
        statements.append(row)
    plot = {"count": count, "culprit": culprit, "heavy": heavy, "traits": traits,
            "nights": {str(venue): night for venue, night in sorted(night_of.items())},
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
    stays = {s["id"]: s for s in book.get("stays") or []}
    for who in range(count):
        want = LIES_CULPRIT if who == culprit else LIES_HEAVY if who == heavy else LIES_OTHER
        if len(lies_of(plot, who)) != want:
            problems.append("人物 {} の嘘が {} 本でない".format(who, want))
    breakers = {}
    for card in plot["cards"]:
        if not card["breaks"]:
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
    for who, row in enumerate(plot["statements"]):
        entry = row["place"]
        night = plot["nights"].get(str(entry["venue"]))
        stay = stays.get(entry["stay"])
        if night is None or stay is None:
            problems.append("人物 {} の挙げた施設か過ごし方が無い".format(who))
        elif fits(stay, night) == entry["lie"]:
            problems.append("人物 {} の過ごし方と施設の様子の合い方が、嘘かどうかと逆".format(who))
    for card in plot["cards"]:
        if card["kind"] == SALE and (card["axis"], card["value"]) not in unique_trait(
                plot["traits"], card["buyer"]):
            problems.append("店の話 {} の特徴が1人に決まらない".format(card["id"]))
        if card["kind"] == WORD and card["giver"][0] == card["about"]:
            problems.append("話 {} が自分の嘘を崩す".format(card["id"]))
    givers = {tuple(card["giver"]) for card in plot["cards"] if card["kind"] == WORD}
    if not any(key[0] == culprit for key in givers):
        problems.append("犯人の嘘が話を出さない")
    if all(key in givers for key in lies_of(plot) if key[0] != culprit):
        problems.append("無実の嘘がすべて話を出す")
    return problems
