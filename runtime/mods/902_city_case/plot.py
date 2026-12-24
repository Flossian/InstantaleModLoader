# -*- coding: utf-8 -*-
"""事件の筋を組む: 誰がどの供述で嘘をつき、どの話がそれを崩すか。

ゲームのことも文言も知らない。扱うのは人物の番号と候補の id だけで、
名前・施設・文は入口（`city_case`）が後から載せる。
乱数器は呼ぶ側が渡す。

##### 供述と嘘

人物ごとに供述が3本ある（`SLOTS`）。それぞれが、名指しの3つの証しにつながる。

    place  その晩のどの刻に、どの施設に居たか（機会）。居合わせた相手を特徴1つで言うことがある
    tie    被害者との関わり（動機）。人物ごとに別の種類（借金・口論…）を否定する
    means  手口に使われた品（品）

嘘の本数は役で決まる。犯人は3本とも、濃い容疑者（無実の1人）は2本、ほかの無実の者は1本。

##### 居場所の嘘

嘘をつく者も刻は偽らない。偽るのは施設だけで、同じ刻に別の施設に居たか、どこにも居なかった。
事件のあった刻（`CRIME`）に、犯人はどの施設にも居ない。
濃い容疑者が居場所で嘘をついているときは、必ず別の施設に居る（裏が取れて、機会が無いと分かる）。
崩れた居場所の供述は、言い直しで別の居場所を言う（`back`）。無実の者は本当のことを言う。
犯人は、どこにも居なかったと認めるか、もう1つ別の施設を騙る。騙った先の人数は、その分だけ合わない。

##### 嘘を崩す話

    venue  施設の主が語る、あの晩の刻ごとの客の数。名前は言わない。本当に居た者を全員数えるので、
           居たと偽った者が居れば言い分より少なく、黙っている者が居れば言い分より多い。
           その施設を挙げた place の嘘を全部崩す
    sale   店の主が語る、品を渡した相手。特徴1つで言い、人物の中で1人に決まる。means の嘘を1本崩す
    word   崩れた供述の言い直しから出る話。別の人物の嘘を1本崩す。名前は言わない。
           tie を崩す話は関わりの種類で、means を崩す話は特徴1つで相手を言う

tie の嘘は word でしか崩れない。
どの話も名指しをしないので、誰のどの供述に当てるかは、聞いた供述と見た目から決める。

##### 早く割れない条件

- 居場所の嘘は、挙げた刻のどれかで言い分が主の人数を上回る（主の話と食い違うと言える）。
  ほかの嘘がどの順に崩れても、残った嘘の誰かで食い違いが見えている
- 挙げた刻に誰も居なかった、という嘘は組まない（主の話を聞いただけで1人に決まる）
- 全員の供述と主の話を聞いた時点で、犯人でありうる者が2人以上残る（`suspects_left`）
- 犯人の嘘も1本は話を出し、無実の嘘にも話を出さないものを残す
- 言い直しで別の事情を語るか濁すかは、役と関わりなく引く
"""

import itertools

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
#: 事件のあった刻（夜半）。
CRIME = 1
#: 居場所の供述が言う刻の範囲 `(始め, 終わり)`。
SPANS = ((0, 0), (0, 1), (1, 2), (0, 2), (1, 1), (2, 2))
#: 嘘をつく者が誰かを「見た」と言う割合を、その事件の正直な者の割合に寄せる倍率と、正直な者が居ないときの割合。
#: 見たと言うかどうかで嘘が読めないようにする（言い分の重なる相手が居ない分だけ、倍率を1より上に置く）。
FALSE_SIGHT_SCALE = 1.2
FALSE_SIGHT_CHANCE = 0.1
#: 居場所で嘘をついた無実の者が、どの施設にも居なかった割合（濃い容疑者は除く）。
ALONE_CHANCE = 1.0 / 3
#: 犯人が言い直しで、もう1つ別の施設を騙る割合（騙れる施設が在るとき）。
#: いつも「どこにも居なかった」と言わせると、別の施設を言った者の裏を取る意味が無くなる。
SECOND_LIE_CHANCE = 0.5


def covers(span, band):
    return span[0] <= band <= span[1]


#: 事件のあった刻にかかる範囲。犯人と濃い容疑者の供述はここから引く。
CRIME_SPANS = tuple(span for span in SPANS if covers(span, CRIME))


def meets(place_a, place_b):
    """2人が、同じ施設の同じ刻に重なるか。`place` は `(施設, 範囲)`。施設が None（どこにも居ない）なら重ならない。"""
    return place_a[0] is not None and place_a[0] == place_b[0] \
        and place_a[1][0] <= place_b[1][1] and place_b[1][0] <= place_a[1][1]


def head_counts(places, venue):
    """その施設を挙げた（または居た）人数を、刻ごとに数える。"""
    return [sum(1 for named, span in places.values() if named == venue and covers(span, band))
            for band in range(BANDS)]


def suspects_left(claims, counts, sights, enough=None):
    """聞ける話だけから、犯人でありうる者の集合。

    使うのは、全員の言い分（施設と刻の範囲）、施設の主の言う刻ごとの人数、言い分に添えた「誰を見たか」。
    正直な者の言う「見た」「見知った顔は無かった」は本当で、嘘をつく者の言う分は当てにしない。
    犯人は事件の刻にどこにも居ない。ほかの者は、言い分どおりか、同じ刻に別の施設に居たか、どこにも居なかった。
    `enough` 人見つかったところで止める。
    """
    people = sorted(claims)
    found = set()
    for culprit in people:
        if not covers(claims[culprit][1], CRIME):
            continue
        rooms = [[None] if who == culprit else
                 [claims[who][0]] + [venue for venue in sorted(counts) if venue != claims[who][0]] + [None]
                 for who in people]
        for picked in itertools.product(*rooms):
            real = {who: (picked[index], claims[who][1]) for index, who in enumerate(people)}
            if any(head_counts(real, venue) != list(said) for venue, said in counts.items()):
                continue
            if all(real[who][0] != claims[who][0] or honest_sight(real, who, sights.get(who)) for who in people):
                found.add(culprit)
                break
        if enough is not None and len(found) >= enough:
            break
    return found


def honest_sight(real, who, seen):
    """正直な者の「見た」の一言が、本当の居場所と合うか。`seen` が None なら、誰とも重なっていないこと。"""
    if seen is not None:
        return meets(real[who], real[seen])
    return not any(other != who and meets(real[who], real[other]) for other in real)


def short_bands(claims, counts, who):
    """その者が挙げた刻のうち、言い分の人数が主の言う人数を上回る刻。"""
    venue, span = claims[who]
    said = head_counts(claims, venue)
    return [band for band in range(BANDS) if covers(span, band) and said[band] > counts[venue][band]]


def _roles(rng, count, venues):
    culprit = rng.randrange(count)
    heavy = rng.choice([i for i in range(count) if i != culprit])
    lies = {}
    for who in range(count):
        if who == culprit:
            slots = list(SLOTS)
        elif who == heavy:
            # 濃い容疑者の居場所の嘘は、別の施設で裏が取れるものに限る。施設が1つの町では居場所を偽らせない
            slots = rng.sample(SLOTS, LIES_HEAVY) if venues > 1 else [slot for slot in SLOTS if slot != "place"]
        else:
            slots = rng.sample(SLOTS, LIES_OTHER)
        for slot in slots:
            lies[(who, slot)] = None
    return culprit, heavy, lies


def _traits(rng, count, axes):
    """特徴を振る。役は見ない（役で配り方を縛ると、配り方から役が読める）。

    全員に「その人物だけの特徴」を1つずつ先に決め、残りはほかの者のための値から引く。
    特徴1つで相手を言う話（店の話・品を見たという話）を、誰についても作れるようにしておく。
    嘘をつく者にだけ求めると、1人に決まる特徴の無い者は品で嘘をついていないと読める。
    軸ごとに値を1つは残すので、配れるのは「値の数 - 1」の合計まで。足りなければ、決まらない人物が残る。
    """
    marks = []
    for axis in axes:
        values = [value["id"] for value in axis["values"]]
        marks += [(axis["id"], value) for value in rng.sample(values, len(values) - 1)]
    # 軸が偏らないように混ぜてから配る
    rng.shuffle(marks)
    own = dict(zip(rng.sample(range(count), count), marks))
    taken = set(own.values())
    traits = []
    for who in range(count):
        row = {}
        for axis in axes:
            if own.get(who, (None,))[0] == axis["id"]:
                row[axis["id"]] = own[who][1]
            else:
                row[axis["id"]] = rng.choice([value["id"] for value in axis["values"]
                                              if (axis["id"], value["id"]) not in taken])
        traits.append(row)
    return traits


def unique_trait(traits, who):
    """その人物だけが持つ特徴 `(軸, 値)`。無ければ None。"""
    found = []
    for axis, value in sorted(traits[who].items()):
        if sum(1 for other in traits if other.get(axis) == value) == 1:
            found.append((axis, value))
    return found


def _places(rng, count, culprit, heavy, lies, venues):
    """居場所を配る。戻り値は `(言い分, 本当の居場所, 言い直しの居場所, 見たと言う相手)`。どれも人物ごとの表。

    居場所は `(施設, 刻の範囲)` で、どこにも居なければ施設が None。
    正直な者は、同じ施設の同じ刻に本当に居合わせた相手を1人言う（居なければ言わない）。
    その相手が別の施設に居たと言っていることもある。
    嘘をつく者は、言い分が重なる相手を見たと言うことがある。
    """
    if venues < 1:
        return None
    claims = {who: (rng.randrange(venues), rng.choice(CRIME_SPANS if who in (culprit, heavy) else SPANS))
              for who in range(count)}
    named = sorted({venue for venue, _span in claims.values()})
    if venues > 1 and len(named) < 2:
        return None
    liars = {who for who in range(count) if (who, "place") in lies}
    real = {}
    for who in range(count):
        venue, span = claims[who]
        if who in liars:
            others = [other for other in named if other != venue]
            alone = who == culprit or not others or (who != heavy and rng.random() < ALONE_CHANCE)
            venue = None if alone else rng.choice(others)
        real[who] = (venue, span)
    back = {who: real[who][0] for who in liars}
    # 犯人が騙る先は、事件の刻に黙っている者の居ない施設に限る。居ると人数が合ってしまい、嘘だと言えなくなる
    open_to = [venue for venue in named if venue != claims[culprit][0] and not any(
        who in liars and real[who][0] == venue and covers(real[who][1], CRIME) for who in range(count))]
    if open_to and rng.random() < SECOND_LIE_CHANCE:
        back[culprit] = rng.choice(open_to)
    sights = {}
    honest = [who for who in range(count) if who not in liars]
    for who in honest:
        near = [other for other in range(count) if other != who and meets(real[who], real[other])]
        sights[who] = rng.choice(near) if near else None
    chance = FALSE_SIGHT_CHANCE
    if honest:
        chance = min(1.0, FALSE_SIGHT_SCALE * sum(1 for who in honest if sights[who] is not None) / len(honest))
    for who in sorted(liars):
        near = [other for other in range(count) if other != who and meets(claims[who], claims[other])]
        sights[who] = rng.choice(near) if near and rng.random() < chance else None
    return claims, real, back, sights


def _place_problems(claims, real, back, sights, liars):
    """居場所の組が条件を満たしているか。満たしていない点の並び（空なら良い）。

    食い違いは、どの順に崩していっても残っていること。
    2人が互いの居た施設を挙げていると、ほかの嘘が崩れた後に人数が合い、残りの2人を疑う手がかりが無くなる。
    """
    counts = {venue: head_counts(real, venue) for venue in {named for named, _span in claims.values()}}
    for who in sorted(liars):
        venue, span = claims[who]
        if not short_bands(claims, counts, who):
            return ["居場所の嘘が、主の話と食い違わない"]
        if not any(counts[venue][band] for band in range(BANDS) if covers(span, band)):
            return ["誰も居なかった刻だけを挙げた嘘が在る"]
    for size in range(1, len(liars)):
        for left in itertools.combinations(sorted(liars), size):
            told = {who: (back[who], claims[who][1]) if who in liars and who not in left else claims[who]
                    for who in claims}
            if not any(short_bands(told, counts, who) for who in left):
                return ["ほかの嘘が崩れると、残りの嘘の食い違いが消える"]
    if len(suspects_left(claims, counts, sights, enough=2)) < 2:
        return ["話を聞いただけで犯人が決まる"]
    return []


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
    culprit, heavy, lies = _roles(rng, count, venues)
    traits = _traits(rng, count, axes)
    if any(not unique_trait(traits, who) for who in range(count)):
        return None, "特徴1つで決まらない人物が居る"

    # 関わりの供述は、人物ごとに別の種類を否定する。種類が重なると、名前を言わない話の相手が決まらない
    if len(ties) < count:
        return None, "関わりの候補が足りない"
    tie_of = rng.sample([tie["id"] for tie in ties], count)

    placed = _places(rng, count, culprit, heavy, lies, venues)
    if placed is None:
        return None, "挙げられた施設が1つしか無い"
    place_of, real_of, back_of, sight_of = placed
    place_liars = {who for who in range(count) if (who, "place") in lies}
    problems = _place_problems(place_of, real_of, back_of, sight_of, place_liars)
    if problems:
        return None, problems[0]
    named = sorted({venue for venue, _span in place_of.values()})
    count_of = {venue: head_counts(real_of, venue) for venue in named}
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
                # `real` は本当に居た施設、`back` は言い直しで言う施設（None はどこにも居なかった）
                entry["real"], entry["back"] = real_of[who][0], back_of.get(who)
                seen = sight_of.get(who)
                entry["saw"] = None
                if seen is not None:
                    axis, value = rng.choice(unique_trait(traits, seen))
                    entry["saw"] = {"who": seen, "axis": axis, "value": value}
            if slot == "tie":
                entry["tie"] = tie_of[who]
            if lying:
                # 犯人も無実の者も同じ引き方にする。役で分けると、1本崩した時点で犯人かどうかが分かる
                # 居場所の事情は、別の施設に居たと言うものと、どこにも居なかったと言うものに分かれる
                pool = [s["id"] for s in (secrets.get(slot) or [])
                        if slot != "place" or bool(s.get("venue")) == (entry["back"] is not None)]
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
    rows = [row["place"] for row in plot["statements"]]
    claims = {who: (row["venue"], tuple(row["span"])) for who, row in enumerate(rows)}
    real = {who: (row["real"], tuple(row["span"])) for who, row in enumerate(rows)}
    place_liars = {who for who, row in enumerate(rows) if row["lie"]}
    sights = {who: (row.get("saw") or {}).get("who") for who, row in enumerate(rows)}
    named = {venue for venue, _span in claims.values()}
    if real[culprit][0] is not None or not covers(real[culprit][1], CRIME):
        problems.append("犯人が、事件の刻にどこかの施設に居る")
    if heavy in place_liars and not (real[heavy][0] in named and covers(real[heavy][1], CRIME)):
        problems.append("濃い容疑者の居場所の裏が取れない")
    for who, row in enumerate(rows):
        if row["lie"] == (row["real"] == row["venue"]):
            problems.append("人物 {} の居場所の嘘と、本当の居場所が合わない".format(who))
        if row["real"] is not None and row["real"] not in named:
            problems.append("人物 {} が、誰も挙げていない施設に居る".format(who))
        if row["lie"] and who != culprit and row["back"] != row["real"]:
            problems.append("人物 {} の言い直しが、本当の居場所と違う".format(who))
    fake = rows[culprit]["back"]
    if fake is not None and (fake == rows[culprit]["venue"] or fake not in named or any(
            who in place_liars and real[who][0] == fake and covers(real[who][1], CRIME) for who in real)):
        problems.append("犯人の騙る先で、人数の食い違いが出ない")
    counts = {}
    for card in plot["cards"]:
        if card["kind"] != VENUE:
            continue
        counts[card["venue"]] = card["counts"]
        if list(card["counts"]) != head_counts(real, card["venue"]):
            problems.append("話 {} の人数が、本当に居た人数と合わない".format(card["id"]))
        if sorted(card["breaks"]) != [(who, "place") for who in sorted(place_liars)
                                      if claims[who][0] == card["venue"]]:
            problems.append("話 {} が崩す供述が、その施設を挙げた嘘と違う".format(card["id"]))
    if set(counts) != named:
        problems.append("挙げられた施設と、主の話の在る施設が違う")
    for who, seen in sorted(sights.items()):
        saw = rows[who].get("saw")
        if who in place_liars:
            if seen is not None and not meets(claims[who], claims[seen]):
                problems.append("人物 {} の見たと言う相手と、言い分が重ならない".format(who))
        elif not honest_sight(real, who, seen):
            problems.append("人物 {} の見たという一言が、本当の居場所と合わない".format(who))
        if seen is not None and (saw["axis"], saw["value"]) not in unique_trait(plot["traits"], seen):
            problems.append("人物 {} の見たと言う相手が、特徴1つで決まらない".format(who))
    if not problems:
        back = {who: rows[who]["back"] for who in place_liars}
        problems += _place_problems(claims, real, back, sights, place_liars)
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
