# -*- coding: utf-8 -*-
"""`326_npc_travel` の、ゲームに触らない部分。

誰を出すか・どこへ・何日か、と台帳の形。
`npc_travel.py`（フック）から呼ぶ。
ゲームのオブジェクトを受けないので `tools/tests/test_npc_travel.py` が
そのまま通せる。
"""

from instantale_modloader import modnpc, state as loader_state

#: 旅の種類。`away` は別の街、`local` は同じ街の別の施設。
AWAY = "away"
LOCAL = "local"

#: 別の街で置ける施設の種別（`323_` と同じ。ギルドか宿）。
AWAY_TYPES = ("guild", "inn")

#: 主の居ない通路。同じ街の行き先にしない（GAME.md §2.7）。
#: `free` はシーン記述エンジンが画面を持つ施設（GAME.md §2.21）で、
#: 置いても会えるか分からないので同じく外す（VERIFICATION.md §3.53）。
PASSAGE_TYPES = ("entrance", "exit", "ward", "location", "dungeon_location", "free")

#: 街とみなす `size`（`325_` の TOWN_SIZES と同じ語彙）。
TOWN_SIZES = ("village", "town", "city")

#: 台帳の版。形を変えたら上げる。
LEDGER_VERSION = 1


# ---- 台帳 ------------------------------------------------------------------

def new_bucket():
    """1周回（世界×主人公）ぶんの台帳の初期形。`WorldStore(default=new_bucket)`。

    `trips` は旅の途中の人、`hired` は旅先で雇われて解散待ちの人、
    `rest` は帰ってきて休んでいる人（次に出られる日）、
    `seen` は街ごとに「街中の移動を最後に引いた日」、
    `returned` は帰した旅の写し（帰したことがセーブに届く前に落ちたら、次のロードで旅を戻す）。
    """
    return {"version": LEDGER_VERSION, "trips": {}, "hired": {}, "rest": {},
            "seen": {}, "returned": {}}


def table_of(bucket, name) -> dict:
    """台帳の表 `{npc_id: 行}`。無ければ作る。"""
    if not isinstance(bucket, dict):
        return {}
    table = bucket.get(name)
    if not isinstance(table, dict):
        table = {}
        bucket[name] = table
    return table


def trips_of(bucket) -> dict:
    return table_of(bucket, "trips")


def hired_of(bucket) -> dict:
    return table_of(bucket, "hired")


def rest_of(bucket) -> dict:
    return table_of(bucket, "rest")


def seen_of(bucket) -> dict:
    return table_of(bucket, "seen")


def returned_of(bucket) -> dict:
    return table_of(bucket, "returned")


def _ordered(table, fields):
    ordered = {}
    for npc_id in sorted(table, key=lambda key: (len(str(key)), str(key))):
        row = table[npc_id]
        # 欄は決まった順に、知らない欄は後ろへ（ローダの `state.ordered`）
        ordered[npc_id] = loader_state.ordered(row, fields) if isinstance(row, dict) else row
    return ordered


def order_bucket(bucket):
    """書く直前に並びを固定する（`state/` の差分を読めるように）。"""
    return {"version": LEDGER_VERSION,
            "trips": _ordered(trips_of(bucket), TRIP_FIELDS),
            "hired": _ordered(hired_of(bucket), HIRED_FIELDS),
            "rest": _ordered(rest_of(bucket), REST_FIELDS),
            "seen": _ordered(seen_of(bucket), ()),
            "returned": _ordered(returned_of(bucket), RETURNED_FIELDS)}


#: 旅の1行。並びは書くときの並び。
TRIP_FIELDS = ("name", "kind", "origin_area", "origin_facility",
               "dest_area", "dest_facility", "depart_day", "return_day",
               "enrolled")


#: 旅先で雇われた人の1行。解散したら、実際に置かれた街の名簿へ入れる。
HIRED_FIELDS = ("name", "origin_area", "dest_area", "hired_day")


#: 休んでいる人の1行。`until_day` 未満の日は出発の候補にしない。
REST_FIELDS = ("name", "home_day", "until_day")


#: 帰した旅の写しの1行。`trip` は帰す前の旅の1行そのもの。
RETURNED_FIELDS = ("name", "home_day", "trip")


def make_rest(name, day, rest_days):
    return {"name": name, "home_day": int(day), "until_day": int(day) + max(0, int(rest_days))}


def is_resting(rest, npc_id, day) -> bool:
    """休み中か。日が読めなければ休み中とみなさない。"""
    row = rest.get(str(npc_id))
    if not isinstance(row, dict) or day is None:
        return False
    try:
        return int(day) < int(row.get("until_day", 0))
    except (TypeError, ValueError):
        return False


def prune_rest(rest, day) -> bool:
    """休みの明けた行を落とす。落としたら True。"""
    if day is None:
        return False
    gone = [npc_id for npc_id in rest if not is_resting(rest, npc_id, day)]
    for npc_id in gone:
        rest.pop(npc_id, None)
    return bool(gone)


def make_hired(trip, day):
    return {"name": trip.get("name"), "origin_area": trip.get("origin_area"),
            "dest_area": trip.get("dest_area"), "hired_day": int(day or 0)}


def make_trip(name, kind, origin_area, origin_facility, dest_area,
              dest_facility, depart_day, days, enrolled):
    return {"name": name, "kind": kind,
            "origin_area": str(origin_area),
            "origin_facility": str(origin_facility),
            "dest_area": str(dest_area),
            "dest_facility": str(dest_facility),
            "depart_day": int(depart_day),
            "return_day": int(depart_day) + int(days),
            "enrolled": bool(enrolled)}


def days_left(trip, day) -> int:
    try:
        return max(0, int(trip.get("return_day", 0)) - int(day))
    except (TypeError, ValueError):
        return 0


def is_due(trip, day) -> bool:
    try:
        return int(day) >= int(trip.get("return_day", 0))
    except (TypeError, ValueError):
        return False


def occupancy(trips, area_id, facility_id) -> int:
    """その施設に旅で来ている人数（受け入れ上限の判定用）。"""
    area_id, facility_id = str(area_id), str(facility_id)
    return sum(1 for row in trips.values()
               if isinstance(row, dict)
               and row.get("dest_area") == area_id
               and row.get("dest_facility") == facility_id)


# ---- 判定 --------------------------------------------------------------------

def is_town(size) -> bool:
    return isinstance(size, str) and size.strip().lower() in TOWN_SIZES


def chance_over_days(monthly_percent, days) -> float:
    """月あたりの確率（%）を、`days` 日のうちに1度でも起きる確率へ直す。

    1日あたり `p/30` として `1 - (1 - p/30)^days`。
    30日で設定値そのものより少し下（30% なら 26%）になるが、
    日数に対して単調で、90日を一度に飛ばしても 100% には張り付かない。
    """
    try:
        per_day = max(0.0, min(100.0, float(monthly_percent))) / 100.0 / 30.0
        days = max(0, int(days))
    except (TypeError, ValueError):
        return 0.0
    if per_day <= 0.0 or days <= 0:
        return 0.0
    return 1.0 - (1.0 - per_day) ** days


def pick_departures(rng, candidates, present, stay_min, chance):
    """出発する人を決める。

    `candidates` … 条件（好感度・生存・非同行・旅に出ていない）を満たした id の並び
    `present`    … いまその街のギルドに居る（＝会話の一覧に出る）人数
    `stay_min`   … 残す人数。`present - 出発 >= stay_min` を必ず守る
    `chance`     … 1人あたりの出発確率（0..1）

    候補を1人ずつ振り、当たった順に枠が尽きるまで出す。
    枠が無ければ誰も振らない（乱数の消費も無い）。
    """
    room = int(present) - int(stay_min)
    if room <= 0 or not candidates or chance <= 0.0:
        return []
    order = list(candidates)
    rng.shuffle(order)
    chosen = []
    for npc_id in order:
        if len(chosen) >= room:
            break
        if rng.random() < chance:
            chosen.append(npc_id)
    return chosen


def pick_duration(rng, lo, hi) -> int:
    """滞在日数。`lo..hi` の一様。逆なら入れ替え、1日未満にはしない。"""
    try:
        lo, hi = int(lo), int(hi)
    except (TypeError, ValueError):
        return 1
    if lo > hi:
        lo, hi = hi, lo
    lo = max(1, lo)
    hi = max(lo, hi)
    return rng.randint(lo, hi)


def kind_chance(monthly_percent, local_percent, kind, days) -> float:
    """その種類の出発確率。月あたりの確率を先に2つへ分けてから日数に直す。

    別の街への旅と街中の移動は引く契機が別（前者は日が進んだとき、
    後者はその街に居るとき）なので、1回の抽選で振り分けずに、
    **月あたりの確率のほうを割り当てる**。
    """
    try:
        share = max(0.0, min(100.0, float(local_percent))) / 100.0
    except (TypeError, ValueError):
        share = 0.5
    weight = share if kind == LOCAL else 1.0 - share
    try:
        monthly = max(0.0, min(100.0, float(monthly_percent)))
    except (TypeError, ValueError):
        return 0.0
    return chance_over_days(monthly * weight, days)


def catchup_days(seen, area_id, day, cap) -> int:
    """その街で街中の移動を前に引いてから経った日数（上限つき）。

    記録が無ければ上限そのもの（着いたときに、その街が動いていたことにする）。
    上限を置くのは、長く訪れていない街で確率が 1 に張り付かないようにするため。
    """
    if day is None:
        return 0
    try:
        cap = max(0, int(cap))
        last = seen.get(str(area_id))
        if last is None:
            return cap
        return max(0, min(cap, int(day) - int(last)))
    except (TypeError, ValueError):
        return 0


def pick_spot(rng, spots):
    """`[(エリアid, 施設id, 種別)]` から1つ。土地 → 種別 → 施設の順に引く。

    施設から直に引かないのは、宿を2つ持つ土地でそこだけ宿が2倍出るため
    （`323_` と同じ）。
    """
    if not spots:
        return None
    areas = sorted({spot[0] for spot in spots})
    area_id = rng.choice(areas)
    here = [spot for spot in spots if spot[0] == area_id]
    kinds = sorted({spot[2] for spot in here})
    kind = rng.choice(kinds)
    return rng.choice(sorted(spot for spot in here if spot[2] == kind))


def format_context(template, **fields) -> str:
    """設定の文型に値を入れる。鍵が足りなくても落とさない（空にする）。"""
    if not isinstance(template, str) or not template.strip():
        return ""

    class _Missing(dict):
        def __missing__(self, key):
            return ""

    try:
        return template.format_map(_Missing(fields)).strip()
    except (ValueError, IndexError):
        return ""


# ---- 名簿の直し ---------------------------------------------------------------
# 版7までは、旅の名簿（`adventurer_npcs`）と居場所を世界の骨格にも書いていた。骨格は同じ世界で始めた
# 次の主人公のセーブの元になる（GAME.md §2.32）ので、前の主人公の旅が残ったまま始まっていた（VERIFICATION.md §3.53）。
# MOD の手が入っていない世界では、どの冒険者も初期位置の街の名簿にだけ載っている。

ADVENTURER_JOB = "adventure"
GUILD = "guild"


def home_of(row):
    """素データの初期位置 `(土地の id, 施設の id)`。読めなければ `("", "")`。"""
    place = row.get("initial_location") if isinstance(row, dict) else None
    if not isinstance(place, dict):
        return "", ""
    area, facility = place.get("area"), place.get("facility")
    return ("" if area is None else str(area)), ("" if facility is None else str(facility))


def is_adventurer(row) -> bool:
    return isinstance(row, dict) and row.get("job") == ADVENTURER_JOB


def is_dead_row(row) -> bool:
    config = row.get("config") if isinstance(row, dict) else None
    return isinstance(config, dict) and bool(config.get("is_dead"))


def raw_facility_type(area, facility_id) -> str:
    """素データの土地の中の、施設の種類。無ければ ""。"""
    nodes = area.get("nodes") if isinstance(area, dict) else None
    for node in (nodes.values() if isinstance(nodes, dict) else ()):
        facilities = node.get("facilities") if isinstance(node, dict) else None
        facility = facilities.get(str(facility_id)) if isinstance(facilities, dict) else None
        if isinstance(facility, dict):
            return str(facility.get("facility_type") or "")
    return ""


def home_towns(rows) -> set:
    """冒険者の初期位置になっている土地の id。

    ここに無い街の名簿は直さない。同梱の世界に、別の街の冒険者だけが載っている街があり（ゲームのデータのまま）、
    外すとその街の一覧が空になる。
    """
    return {home_of(row)[0] for row in rows.values() if is_adventurer(row)}


def repair_skeleton(world_dict, traced=()):
    """世界の骨格に残った旅を片付け、名簿も居場所も初期位置へ戻す。直した id を `(名簿, 居場所)` の2つの並びで返す。

    直すのは、旅の台帳に在る冒険者（`traced`。どの周回のものでもよい）だけ。
    ほかの人の食い違いは、遊ぶ人が意図して骨格に書いたものと見分けられないので触らない。
    触るのは名簿と `current_area` / `current_location` だけ。

    - 初期位置と違う街の名簿に載っている人を外し、初期位置の街へ載せる（`home_towns` に無い街の名簿は除く）
    - どの名簿にも無い人は、初期位置がギルドなら載せる
    - 居場所は、街に居ることになっている人だけ戻す（326 は街の中にしか動かさない）
    - MOD の人物（`modnpc`）は数えない。骨格のファイルには無く、ここに見えるのは読み込みの間だけ置かれた写し
    """
    areas = world_dict.get("areas") if isinstance(world_dict, dict) else None
    rows = world_dict.get("npcs") if isinstance(world_dict, dict) else None
    if not isinstance(areas, dict) or not isinstance(rows, dict):
        return [], []
    rosters = {str(key): area["adventurer_npcs"] for key, area in areas.items()
               if isinstance(area, dict) and isinstance(area.get("adventurer_npcs"), list)}
    rows = {key: row for key, row in rows.items() if not modnpc.is_mod_npc(str(key))}
    towns = home_towns(rows)
    listed, places = [], []
    for npc_id, row in rows.items():
        npc_id = str(npc_id)
        home_area, home_facility = home_of(row)
        if npc_id not in traced or not is_adventurer(row) or home_area not in rosters or not home_facility:
            continue
        found = [key for key, roster in rosters.items() if npc_id in [str(one) for one in roster]]
        wrong = [key for key in found if key != home_area and key in towns]
        for key in wrong:
            rosters[key][:] = [one for one in rosters[key] if str(one) != npc_id]
        here = (str(row.get("current_area")), str(row.get("current_location")))
        area = areas.get(here[0])
        strayed = here != (home_area, home_facility) and isinstance(area, dict) and is_town(area.get("size"))
        missing = home_area not in found and (
            bool(wrong) or (not is_dead_row(row)
                            and raw_facility_type(areas[home_area], home_facility) == GUILD))
        if missing:
            rosters[home_area].append(npc_id)
        if wrong or missing:
            listed.append(npc_id)
        if strayed:
            row["current_area"], row["current_location"] = home_area, home_facility
            places.append(npc_id)
    return listed, places


def traces_of(buckets) -> dict:
    """ほかの周回の台帳に残る旅の跡 `{id: {(行き先の土地, 行き先の施設), …}}`。"""
    traces = {}
    for bucket in buckets:
        if not isinstance(bucket, dict):
            continue
        for npc_id, trip in trips_of(bucket).items():
            spots = traces.setdefault(str(npc_id), set())
            if isinstance(trip, dict):
                spots.add((str(trip.get("dest_area")), str(trip.get("dest_facility"))))
        for npc_id, row in returned_of(bucket).items():
            spots = traces.setdefault(str(npc_id), set())
            trip = row.get("trip") if isinstance(row, dict) else None
            if isinstance(trip, dict):
                spots.add((str(trip.get("dest_area")), str(trip.get("dest_facility"))))
        for name in ("hired", "rest"):
            for npc_id in table_of(bucket, name):
                traces.setdefault(str(npc_id), set())
    return traces
