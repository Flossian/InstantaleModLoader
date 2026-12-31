# -*- coding: utf-8 -*-
"""街の冒険者が旅に出る。別の街のギルドか宿に現れ、期限が来たら帰る。

素のゲームの NPC は生成された施設から一歩も動かない（GAME.md §2.8。
「動かした NPC は自主的には持ち場へ戻らない」）。
このMODは、日数が進むたびに各街のギルドの冒険者から出発する者を引き、
ゲーム自身の `move_npc_to_facility` で置き直す。
**動かした者はこのMODが帰す**（同 §2.8 の「戻す責任」）。
誰がどこへ何日まで、は `state\\npc_travel\\<世界×主人公>.json` の台帳に持つ。

この版の対象は冒険者（`Area.adventurer_npcs` に載っている者）だけ。
店主や住人へ広げる余地を名前に残してある。

##### 決まり

- 出るのは好感度（`relationship.player.affinity`）が閾値以上の者。
  出発の瞬間だけ見る
- 各街に必ず `STAY_MIN` 人（既定2）を残す。
  数えるのは「いまギルドの一覧に出る人」（生存・非同行・旅に出ていない）
- 別の街へは 30〜90 日（既定）。行き先は施設が生成済みの街のギルドか宿
- 同じ街の中なら 7 日（既定）。行き先はギルド以外の施設
  （通路は除く。`travel.PASSAGE_TYPES`）
- **同じ街の中に居る間はギルドの一覧に残す**（`adventurer_npcs` から外さない）。
  施設を探し回らずにギルドから話せる。ゲームが居場所で一覧を絞る作りだった場合に備えて、
  一覧が開かれたときに漏れている者のボタンを足す（`320_` と同じ差し込み方）
- 別の街へ出た者は元の街の一覧から外す。着いた先がギルドならそこの一覧に載る＝雇える
- **同じ街の中の移動は、プレイヤーが居る街でだけ、その街に着いた時に引く**
  （日が進んだときにも引く）。前に引いてからの日数ぶんをまとめて引くので、
  宿に泊まっても、旅から戻っても、着いた街が動いている。
  街の間の移動は素のゲームで最短 14 日（馬車。徒歩は90日。GAME.md §2.18）で、
  他の街の 7 日の移動より長いので、着く前に必ず終わっていて一度も見えない
  （移動を 7 日より短くする設定を入れているときはこの限りではない。VERIFICATION.md §3.53）。
  別の街への旅は全部の街で、日が進んだときに引く ― 次にその街へ着いたときの
  「1人欠けている」「知らない冒険者が来ている」を作っているのがそれなので。
  月あたりの出発確率は「同じ街へ向かう割合」で2つに割り当て、
  それぞれの契機で引く
- 帰ってきた人は `REST_DAYS`（既定 90）の間は次の旅に出ない
  （同じ人が続けて旅に出ないため。VERIFICATION.md §3.53。旅先で雇われて解散した人も同じ）
- 出発も帰還も、プレイヤーがその施設に居る間は次の機会まで延ばす
  （目の前で消えたり湧いたりしない）
- 旅先で雇われた者は旅を終える。帰さない。解散のときにゲームが
  `initial_location`＝元の街へ戻すか、`303_` が居る街のギルドへ置くかは
  こちらでは決めない。**解散した後に実際に居る街の名簿へ入れる**
  （台帳の `hired` に控えて、パーティから外れた時点で見る）。死んだ者も帰さない
- 名簿の街と実体の居る街が食い違う人（`303_` が別の街に置いた人）は
  旅に出さない。帰り先が決められないため
- 旅先で話しかけると、会話の文脈に「〜から来ている」を1文足す。
  元の街では何も出さない（決めた仕様）。
  まだ細部の生成されていない個体は `profile` が `None` のことがあるので空欄として扱う
  （生成そのものはゲームが会話の直前に行う。`ensure_npc_detail_generated`。
  こちらは触らない）

##### 世界の骨格には書かない

旅の名簿と居場所を書くのは、実行時の世界とセーブだけ。
骨格（`app.world_dict`）は同じ世界で始めた次の主人公のセーブの元になる（GAME.md §2.32）。
版7までは骨格にも書いていて、次の主人公では、居ない街の「冒険者達と話す」に名前が出て、
元の街の一覧からは消えていた。
残っている分はロードのときに直す（`clean_up`。VERIFICATION.md §3.53）。

##### ロードのとき

台帳は state\\、居場所はセーブに在る。
両方が揃って初めて成り立つので、ロードの直後（最初に選択肢が組まれた時）に
突き合わせる:

- セーブの日付が出発日より前（古いセーブを読んだ）→ その旅は無かったことにする
- 台帳の行き先に居ない → 置き直す
- `RETURN_ALL_ON_LOAD` が入 → 全員をその場で帰す（MODを外す前の片付け）

ロードの直後は `world.characters` がほぼ空（GAME.md §2.7 の表）なので、
ロードのフックの中では動かさず、人物が揃った最初の組み直しで1回だけ突き合わせる
（ローダの窓口 `loads.on_settled`）。

冒険者の一覧と「会話する」の一覧は同じ形なので、どちらが出ているかはローダの窓口 `choices` が見分ける
（`choices.listing()`）。
"""

import os
import random
import re
import sys

from instantale_modloader import (absences, arrivals, choices, durations, i18n, llm, loads, modnpc, npcs, save_lookup,
                                  state as loader_state, ui)

from . import travel

#: 画面に出す文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
DEPART_CHANCE_PERCENT = 30   # 冒険者1人あたり、月あたりの出発確率（%）
LOCAL_CHANCE_PERCENT = 50    # 出発のうち同じ街の中へ向かう割合（%）
STAY_MIN = 2                 # 各街に必ず残す人数
AFFINITY_MIN = 20            # 出発できる好感度の下限
AWAY_DAYS_MIN = 30           # 別の街への滞在日数の下限
AWAY_DAYS_MAX = 90           # 同 上限
LOCAL_DAYS = 7               # 同じ街の中の滞在日数
CAPACITY_PER_FACILITY = 2    # 1施設に旅で来られる人数。0 で上限なし
REST_DAYS = 90               # 帰ってから次に出るまでの日数
RETURN_ALL_ON_LOAD = False   # ロードのとき台帳の全員を帰す（片付け）
LOCAL_LIST_SUFFIX = "（{where}）"   # 同じ街に出ている者の、一覧での居場所の添え字
SHOW_LEVEL = True            # 冒険者の一覧に Lv を出す
LOCAL_ONLY_HERE = True       # 同じ街の中の移動はプレイヤーが居る街でだけ起こす
AWAY_CONTEXT = "{name}は{origin}から旅をして来て、いまは{where}に滞在している（あと{days}日ほど）。"
LOCAL_CONTEXT = "{name}はいつものギルドを離れ、いまは{where}に来ている（あと{days}日ほど）。"
# 上の AWAY_CONTEXT / LOCAL_CONTEXT は会話のプロンプトに足す文。画面の言語ではなくプロンプトの言語で引く。

#: 会話のプロンプトに足す1文の既定（mod.json の default と同じ文）。設定がこの文のままのときだけ、
#: プロンプトの言語の訳（`lang/<言語>.json`）を足す（手で書いた文は書いたまま）。設定画面も同じ表で既定値を引く。
DEFAULT_AWAY_CONTEXT = i18n.mark("{name}は{origin}から旅をして来て、いまは{where}に滞在している（あと{days}日ほど）。")
DEFAULT_LOCAL_CONTEXT = i18n.mark("{name}はいつものギルドを離れ、いまは{where}に来ている（あと{days}日ほど）。")
#: 会話のプロンプトに入れる居場所「〈土地〉の〈施設〉」と、土地名が読めないときの予備。
#: ほかの言語の形はプロンプトの言語で lang/ の表から引く（文脈 prompt。画面の形とは別のキー。TECH.md §5.17）。
PROMPT_WHERE = i18n.mark("{town}の{facility}", _ctx="prompt")
PROMPT_AREA_FALLBACK = i18n.mark("土地{id}", _ctx="prompt")

# 一覧の添え字の既定の形（mod.json の既定値と同じ文字列）。設定の値がこの形のときだけ訳を引く。
DEFAULT_LIST_SUFFIX_TEXT = i18n.mark("（{where}）")
#: 一覧の名前と添え字のつなぎ（既定の形のときだけ使う。手で書いた添え字は名前の直後にそのまま付ける）。
LIST_LABEL_TEXT = i18n.mark("{name}{suffix}")
#: 一覧に出す居場所の「〈土地〉の〈施設〉」と、土地名が読めないときの予備。
WHERE_TEXT = i18n.mark("{town}の{facility}")
AREA_FALLBACK_TEXT = i18n.mark("土地{id}")

# ---- 設定にしない定数 ----------------------------------------------------
LOG_BASENAME = "npc_travel.log"
STATE_DIRNAME = "npc_travel"          # state\ 直下のフォルダ。MOD専用の名前
STORE_ATTR = "_instantale_npc_travel"  # 世代をまたぐ入れ物（sys の属性）
GUILD_TYPE = "guild"
MARK = "mod_travel_list"              # ui.Screen の印のキー（版2までは足した会話のボタンに付けていた。いまは付けない）
LOCAL_CATCHUP_MAX = 30                # 街中の移動をまとめて引く日数の上限
CONVERSATION_SPEC = "ConversationStartManager"

#: 一覧の名前の末尾に付けた Lv。付け直す前に剥がす（何度描き直しても増えない）。
LEVEL_RE = re.compile(r"\s*Lv\d+$")

#: ロードの入口。新規と続きの両方（名前では決められない。GAME.md §1.3）。
#: 包むのはローダの窓口 `loads`（TECH.md §3.3.21）。
LOAD_KINDS = (loads.LOAD, loads.NEW_GAME)

#: 会話の相手の `profile` に旅の文を足す順（ローダの `modnpc` の notes。小さいほど先）。
#: 自分で包んでいたときの重なり（外側から 321・317・403・311・326・301）を保つ。TECH.md §3.3.21。
NOTES_PRIORITY = -2


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（TECH.md §3.5）。"""
    store = getattr(sys, STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {"worlds": None, "rng": random.Random()}
        setattr(sys, STORE_ATTR, store)
    return store


# ============================================================ 世界を読む部品
# （方針を持たない。ゲームのどこに何があるかだけ）

def id_of(obj):
    """施設・エリア・Character の id。文字列で。読めなければ ""。"""
    if obj is None:
        return ""
    if isinstance(obj, (str, int)) and not isinstance(obj, bool):
        return str(obj)
    value = getattr(obj, "id", None)
    return str(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def roster_lists(app, area, area_id):
    """`adventurer_npcs` の心当たり（実行時 + セーブ側）。

    世界の骨格（`world_dict`）は入れない。骨格は同じ世界で始めた次の主人公のセーブの元で、
    旅はこの周回だけのもの（GAME.md §2.32）。
    """
    found = []
    roster = getattr(area, "adventurer_npcs", None) if area is not None else None
    if isinstance(roster, list):
        found.append(roster)
    root = getattr(app, "save_data_dict", None)
    for holder in ((root, root.get("world_data")) if isinstance(root, dict) else ()):
        areas = holder.get("areas") if isinstance(holder, dict) else None
        entry = areas.get(str(area_id)) if isinstance(areas, dict) else None
        raw = entry.get("adventurer_npcs") if isinstance(entry, dict) else None
        if isinstance(raw, list) and all(raw is not seen for seen in found):
            found.append(raw)
    return found


def roster_add(app, area, area_id, npc_id):
    npc_id = str(npc_id)
    for roster in roster_lists(app, area, area_id):
        if npc_id not in roster:
            roster.append(npc_id)


def roster_drop(app, area, area_id, npc_id):
    npc_id = str(npc_id)
    for roster in roster_lists(app, area, area_id):
        while npc_id in roster:
            roster.remove(npc_id)


def facility_drop(facility, npc_id):
    """施設の名簿（`Facility.characters`）から外す。重複も全部。"""
    present = getattr(facility, "characters", None)
    if isinstance(present, list):
        npc_id = str(npc_id)
        while npc_id in present:
            present.remove(npc_id)


def save_rows(app):
    """セーブの側の NPC の素データ `{id: 行}`。世界の骨格は見ない（この周回で消えた人も骨格には居る）。"""
    rows = {}
    for _where, store in npcs.save_stores(app):
        for npc_id, row in store.items():
            if isinstance(row, dict):
                rows.setdefault(str(npc_id), row)
    return rows


def exists(app, npc_id):
    """その NPC がまだ世界に居るか（実行時の名簿かセーブの素データのどちらか）。素データが読めなければ居るとみなす。

    別の MOD やセーブエディタが消した人の行を台帳に残さないため。
    ロード直後は実行時の名簿が空なので、素データも見る。
    """
    if ui.character_of(app, npc_id) is not None:
        return True
    rows = save_rows(app)
    return not rows or str(npc_id) in rows


def level_of(app, npc_id):
    """その NPC のレベル。読めなければ None。

    実行時の `Character.experience_level`。まだ細部の生成されていない個体でも
    セーブには入っている（GAME.md §2.23）ので、そちらにも下がる。
    """
    for value in (getattr(ui.character_of(app, npc_id), "experience_level", None),
                  (save_rows(app).get(str(npc_id)) or {}).get("experience_level")):
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def facility_of_character(character):
    """Character の今の施設 id。`location` は Facility か id の文字列（GAME.md §2.7）。"""
    return id_of(getattr(character, "location", None))


def player_at(app, area_id, facility_id) -> bool:
    """プレイヤーがその施設に居るか。読めなければ False（居ないとみなす）。"""
    player = getattr(app, "player", None)
    if player is None:
        return False
    here_area = id_of(getattr(player, "current_area", None))
    here_facility = id_of(getattr(player, "location", None))
    return here_area == str(area_id) and here_facility == str(facility_id)


def area_of_facility(app, facility_id, preferred=""):
    """その施設 id を持つ土地の id。まず `preferred`、次に全土地。無ければ ""。

    施設 id は土地の中でしか一意でない（GAME.md §2.7）ので、
    心当たりの土地を先に見る。
    """
    if not facility_id:
        return ""
    areas = ui.world_areas(app) or {}
    order = ([str(preferred)] if str(preferred) in areas else []) + \
        [str(key) for key in areas if str(key) != str(preferred)]
    for area_id in order:
        facility, _node = ui.find_facility(areas.get(area_id), facility_id)
        if facility is not None:
            return area_id
    return ""


def prompt_form(text, lang=None):
    """会話のプロンプトに入れる形（原文 `text`）の、言語 `lang`（省けば今のプロンプトの言語）の形。

    lang/ の表の文脈 prompt のキーを引く。表に無い言語は英語の形（前の版は日本語の形だった）。
    """
    return t(text, _ctx="prompt", _lang=lang or llm.prompt_language())


def context_template(template, lang=None):
    """会話に足す1文の文型。設定が既定の文のままなら言語 `lang`（省けば今のプロンプトの言語）の訳（無ければ設定のまま）。"""
    if template in (DEFAULT_AWAY_CONTEXT, DEFAULT_LOCAL_CONTEXT):
        return t.lookup(template, lang or llm.prompt_language())
    return template


def area_name(app, area, area_id, shown=False, lang=None):
    """土地の名前。読めなければ「土地{id}」（ローダの `ui.area_name`。切らない）。

    `shown` が真のときは画面に出す形（予備の呼び名を訳す）。偽なら LLM へ渡す形で、
    予備の呼び名は言語 `lang`（省けば今のプロンプトの言語）の形（`PROMPT_AREA_FALLBACK`）。
    """
    fallback = (t(AREA_FALLBACK_TEXT, id=area_id) if shown
                else prompt_form(PROMPT_AREA_FALLBACK, lang).format(id=area_id))
    return ui.area_name(app, area, fallback=fallback, limit=None)


# ============================================================ 本体
def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name or "326_npc_travel"
    store = _store()
    if store["worlds"] is None:
        store["worlds"] = loader_state.WorldStore(
            ctx, STATE_DIRNAME, default=travel.new_bucket,
            order=travel.order_bucket, write=write)
    worlds = store["worlds"].rebind(ctx, write)
    rng = store["rng"]

    def bucket_of(app):
        """この周回（世界×主人公）の `(鍵, 台帳)`。

        旅の居場所はセーブに書かれ、同じ世界で主人公を作り直すとセーブは組み直される。
        世界名だけの鍵だと、前の主人公の旅が新しいセーブの冒険者に当て直される。
        世界名だけの台帳は `worlds.playthrough` が移す（TECH.md §5.4）。
        `World.__init__` は包んでいないので、`app` から引いてよい。
        """
        key = worlds.playthrough(app)
        return key, worlds.load(key)

    def ledger(app):
        """この周回の `(鍵, 旅の表)`。"""
        key, bucket = bucket_of(app)
        return key, travel.trips_of(bucket)

    def hired_table(app):
        _key, bucket = bucket_of(app)
        return travel.hired_of(bucket)

    def rest_table(app):
        _key, bucket = bucket_of(app)
        return travel.rest_of(bucket)

    def seen_table(app):
        _key, bucket = bucket_of(app)
        return travel.seen_of(bucket)

    def returned_table(app):
        _key, bucket = bucket_of(app)
        return travel.returned_of(bucket)

    def start_rest(app, npc_id, name, day):
        """帰ってきた（解散した）日を控える。日が読めないときは休み無し。"""
        if day is None or REST_DAYS <= 0:
            return
        rest_table(app)[str(npc_id)] = travel.make_rest(name, day, REST_DAYS)

    # ------------------------------------------------------------ 街と施設
    def known_towns(app):
        """施設が生成済みの街 `{area_id: Area}`。ダンジョン・未生成は入らない。"""
        towns = {}
        for area_id, area in (ui.world_areas(app) or {}).items():
            area_id = str(area_id)
            # 実行時の `Area.size` は読めないのでセーブ側から（ローダの `ui.area_size`。GAME.md §2.7）
            size = ui.area_size(app, area_id)
            if size and not travel.is_town(size):
                continue
            if not any(ui.facilities_of(node) for node in ui.nodes_of(area)):
                continue
            towns[area_id] = area
        return towns

    def spots_in(area, area_id, kinds=None, exclude_types=(), exclude_facility=""):
        """`[(area_id, facility_id, 種別)]`。並びは毎回同じ。"""
        found = []
        for node in ui.nodes_of(area):
            for key, facility in ui.facilities_of(node).items():
                kind = ui.facility_type_of(facility)
                facility_id = id_of(facility) or str(key)
                if kinds is not None and kind not in kinds:
                    continue
                if kind in exclude_types or not kind:
                    continue
                if facility_id == str(exclude_facility):
                    continue
                found.append((str(area_id), facility_id, kind))
        found.sort(key=lambda row: (ui.id_sort_key(row[1]), row[2]))
        return found

    def with_room(trips, spots):
        if CAPACITY_PER_FACILITY <= 0:
            return spots
        return [spot for spot in spots
                if travel.occupancy(trips, spot[0], spot[1]) < CAPACITY_PER_FACILITY]

    def away_spots(app, trips, towns, origin_id):
        found = []
        for area_id, area in towns.items():
            if area_id == str(origin_id):
                continue
            found.extend(spots_in(area, area_id, kinds=travel.AWAY_TYPES))
        return with_room(trips, found)

    def local_spots(app, trips, area, area_id, current_facility):
        found = spots_in(area, area_id,
                         exclude_types=(GUILD_TYPE,) + travel.PASSAGE_TYPES,
                         exclude_facility=current_facility)
        return with_room(trips, found)

    def where_text(app, area_id, facility_id, shown=False, lang=None):
        """「〈土地〉の〈施設〉」。施設名が読めなければ土地だけ。

        `shown` が真のときは画面に出す形（訳を引く）。会話のプロンプトに足す文には偽で呼び、
        形は言語 `lang`（省けば今のプロンプトの言語）で選ぶ。
        """
        area = (ui.world_areas(app) or {}).get(str(area_id))
        town = area_name(app, area, area_id, shown=shown, lang=lang)
        facility, _node = ui.find_facility(area, facility_id)
        name = ui.facility_name(app, facility) if facility is not None else ""
        if not name:
            return town
        if shown:
            return t(WHERE_TEXT, town=town, facility=name)
        return prompt_form(PROMPT_WHERE, lang).format(town=town, facility=name)

    # ------------------------------------------------------------ 冒険者を数える
    def guild_members(app, area, area_id, trips, day):
        """`(一覧に出る人数, 出発できる id の並び)`。

        一覧に出る＝名簿に在り、生きていて、同行していない。
        `Area.adventurer_npcs` は刈り込まれない（死亡も同行中も残る。`320_`）ので
        自分で引き直す。
        同じ街の中に出ている人はギルドから話せるので**居る人として数える**。
        休み中の人も一覧には出る。どちらも出発の候補にはしない。
        """
        rosters = roster_lists(app, area, area_id)
        roster = rosters[0] if rosters else []
        party = {str(member) for member in ui.party_member_ids(app)}
        hired = hired_table(app)
        rest = rest_table(app)
        present, eligible = [], []
        for raw in roster:
            npc_id = str(raw)
            if npc_id in party or npc_id in hired:
                continue
            trip = trips.get(npc_id)
            if isinstance(trip, dict) and trip.get("kind") != travel.LOCAL:
                continue
            character = ui.character_of(app, npc_id)
            if character is None or npcs.is_dead(character) or absences.is_away(app, npc_id):
                continue
            if npc_id in present:
                continue
            present.append(npc_id)
            if npc_id in trips:
                continue                # 同じ街に出ている最中。数えるが、また出さない
            affinity = npcs.affinity_of(app, npc_id)
            if affinity is None or affinity < AFFINITY_MIN:
                continue
            if travel.is_resting(rest, npc_id, day):
                continue
            here = facility_of_character(character)
            stands_in = area_of_facility(app, here, area_id) if here else str(area_id)
            if stands_in != str(area_id):
                # 名簿は area_id だが実体は別の街（`303_` が置いた人）。
                # 一覧には出るので残す人数には数え、旅には出さない（帰り先を決められない）。
                write("skip: {} is listed in area {} but stands in area {!r}"
                      .format(npc_id, area_id, stands_in))
                continue
            eligible.append(npc_id)
        return present, eligible

    # ------------------------------------------------------------ 置く・戻す
    def move(app, npc_id, character, area, area_id, facility_id):
        """ゲーム自身の `move_npc_to_facility` で置く。成否を返す。"""
        target, node = ui.find_facility(area, facility_id)
        mover = getattr(app, "move_npc_to_facility", None)
        if target is None or not callable(mover):
            write("move: facility {}/{} not found or move_npc_to_facility missing"
                  .format(area_id, facility_id))
            return False
        before = facility_of_character(character)
        before_area = id_of(getattr(character, "current_area", None))
        try:
            mover(npc_id, character, target, node)
        except Exception:
            ctx.log_exc("npc travel: move_npc_to_facility({!r}) failed".format(npc_id))
            return False
        # 前の施設の名簿に残っていたら外す（ゲームが外すかは版による。二重にならない）。
        if before and before != str(facility_id):
            old_area = (ui.world_areas(app) or {}).get(before_area or str(area_id))
            for candidate_area in (old_area, area):
                old, _n = ui.find_facility(candidate_area, before)
                if old is not None and old is not target:
                    facility_drop(old, npc_id)
                    break
        npcs.set_location(app, npc_id, area_id, facility_id)
        return True

    def depart(app, key, trips, day, npc_id, area, area_id, kind, spot):
        """出発させる。`"gone"` / `"waits"`（延期）/ `""`（出せない）を返す。"""
        character = ui.character_of(app, npc_id)
        if character is None:
            return ""
        origin_facility = facility_of_character(character)
        if not origin_facility:
            guild, _node = ui.find_guild(area)
            origin_facility = id_of(guild)
        if not origin_facility:
            write("depart: {} has no facility to come back to; skipped".format(npc_id))
            return ""
        stands_in = area_of_facility(app, origin_facility, area_id)
        if stands_in != str(area_id):
            # 名簿は area_id だが実体は別の街（`303_` が置いた人）。帰り先を決められない。
            write("depart: {} is listed in area {} but stands in area {!r}; skipped"
                  .format(npc_id, area_id, stands_in))
            return ""
        if player_at(app, area_id, origin_facility):
            write("depart: player is at {}/{}; {} waits".format(
                area_id, origin_facility, npc_id))
            return "waits"
        dest_area_id, dest_facility, dest_kind = spot
        if player_at(app, dest_area_id, dest_facility):
            # 目の前に湧かせない（出発を止めるのと同じ扱いで、次の機会に回す）。
            write("depart: player is at the destination {}/{}; {} waits".format(
                dest_area_id, dest_facility, npc_id))
            return "waits"
        dest_area = (ui.world_areas(app) or {}).get(dest_area_id)
        if not move(app, npc_id, character, dest_area, dest_area_id, dest_facility):
            return ""
        days = (travel.pick_duration(rng, AWAY_DAYS_MIN, AWAY_DAYS_MAX)
                if kind == travel.AWAY else max(1, int(LOCAL_DAYS)))
        enrolled = kind == travel.AWAY and dest_kind == GUILD_TYPE
        if kind == travel.AWAY:
            # 同じ街の中の移動では外さない（ギルドから話せるように残す）。
            roster_drop(app, area, area_id, npc_id)
        if enrolled:
            roster_add(app, dest_area, dest_area_id, npc_id)
        name = ui.character_name(app, npc_id)
        trips[npc_id] = travel.make_trip(
            name, kind, area_id, origin_facility, dest_area_id, dest_facility,
            day, days, enrolled)
        write("depart: {} ({}) {} {}/{} -> {}/{} [{}] day {} .. {}".format(
            name, npc_id, kind, area_id, origin_facility, dest_area_id,
            dest_facility, dest_kind, day, day + days))
        return "gone"

    def restore_rosters(app, npc_id, trip):
        origin_area = (ui.world_areas(app) or {}).get(trip["origin_area"])
        dest_area = (ui.world_areas(app) or {}).get(trip["dest_area"])
        if trip.get("enrolled"):
            roster_drop(app, dest_area, trip["dest_area"], npc_id)
        roster_add(app, origin_area, trip["origin_area"], npc_id)

    def come_back(app, trips, npc_id, trip, reason):
        """帰す。帰せたら台帳から落として True。"""
        character = ui.character_of(app, npc_id)
        if character is None:
            write("return: {} is not in world.characters; kept".format(npc_id))
            return False
        origin_area = (ui.world_areas(app) or {}).get(trip["origin_area"])
        if origin_area is None:
            write("return: origin area {} missing; kept".format(trip["origin_area"]))
            return False
        facility_id = trip["origin_facility"]
        target, _node = ui.find_facility(origin_area, facility_id)
        if target is None:
            guild, _node = ui.find_guild(origin_area)
            facility_id = id_of(guild)
        if not facility_id:
            write("return: nowhere to put {} in area {}; kept".format(
                npc_id, trip["origin_area"]))
            return False
        if not move(app, npc_id, character, origin_area, trip["origin_area"], facility_id):
            return False
        dest_area = (ui.world_areas(app) or {}).get(trip["dest_area"])
        dest, _node = ui.find_facility(dest_area, trip["dest_facility"])
        if dest is not None:
            facility_drop(dest, npc_id)
        restore_rosters(app, npc_id, trip)
        trips.pop(npc_id, None)
        # 出発は「セーブの日付 < 出発の日」で巻き戻せるが、帰したことは台帳から行が消えるので手掛かりが残らない。
        # 次の save_game より前に落ちると、セーブでは旅先に居るのに旅の行が無く、誰も帰さない。
        # 旅の写しを残し、次のロードで帰したことがセーブに届いていなければ旅を戻す（`reconcile`）。
        returned_table(app)[str(npc_id)] = {"name": trip.get("name"), "home_day": ui.game_day(app),
                                            "trip": dict(trip)}
        start_rest(app, npc_id, trip.get("name"), ui.game_day(app))
        write("return: {} ({}) -> {}/{} ({})".format(
            trip.get("name"), npc_id, trip["origin_area"], facility_id, reason))
        return True

    def close_without_moving(app, trips, npc_id, trip, reason):
        """死んだ。動かさずに旅を終え、名簿は元に戻す（死者は名簿に残る。GAME.md §2.22）。"""
        restore_rosters(app, npc_id, trip)
        trips.pop(npc_id, None)
        write("closed: {} ({}) {}".format(trip.get("name"), npc_id, reason))

    def close_hired(app, trips, npc_id, trip, day):
        """旅先で雇われた。名簿はそのまま（同行中は一覧に出ない）にして、解散を待つ。"""
        hired_table(app)[npc_id] = travel.make_hired(trip, day)
        trips.pop(npc_id, None)
        write("closed: {} ({}) hired on the road; roster settled after the party splits"
              .format(trip.get("name"), npc_id))

    def settle_hired(app, party):
        """解散した人を、いま実際に居る街の名簿へ入れる。

        ゲームは `initial_location`（元の街）へ戻し、`303_` は居る街のギルドへ置く。
        どちらでも、置かれた施設の土地の名簿に載れば一覧と実体が一致する。
        """
        hired = hired_table(app)
        changed = False
        for npc_id in sorted(hired, key=ui.id_sort_key):
            row = hired[npc_id]
            if not isinstance(row, dict):
                hired.pop(npc_id, None)
                changed = True
                continue
            if npc_id in party:
                continue
            character = ui.character_of(app, npc_id)
            if character is None:
                if not exists(app, npc_id):
                    hired.pop(npc_id, None)
                    changed = True
                    write("hired: {} is no longer in the world; forgotten".format(npc_id))
                continue
            facility_id = facility_of_character(character)
            home = area_of_facility(app, facility_id, row.get("origin_area", ""))
            if not home:
                write("hired: {} left the party but stands nowhere known ({!r}); kept"
                      .format(npc_id, facility_id))
                continue
            areas = ui.world_areas(app) or {}
            for other in (row.get("origin_area"), row.get("dest_area")):
                if other and str(other) != home:
                    roster_drop(app, areas.get(str(other)), other, npc_id)
            roster_add(app, areas.get(home), home, npc_id)
            hired.pop(npc_id, None)
            start_rest(app, npc_id, row.get("name"), ui.game_day(app))
            changed = True
            write("hired: {} ({}) left the party; enrolled in area {} (from {})"
                  .format(row.get("name"), npc_id, home, row.get("origin_area")))
        return changed

    # ------------------------------------------------------------ 1回の見回り
    def settle(app, day, reason):
        """期限の来た者を帰す。変更があれば台帳を書く。"""
        key, trips = ledger(app)
        party = {str(member) for member in ui.party_member_ids(app)}
        changed = False
        for npc_id in sorted(trips, key=ui.id_sort_key):
            trip = trips.get(npc_id)
            if not isinstance(trip, dict):
                trips.pop(npc_id, None)
                changed = True
                continue
            character = ui.character_of(app, npc_id)
            if character is None and not exists(app, npc_id):
                # 世界から消された人（別の MOD・セーブエディタ）。名簿だけ元に戻して忘れる。
                close_without_moving(app, trips, npc_id, trip, "no longer in the world")
                changed = True
                continue
            if npc_id in party:
                close_hired(app, trips, npc_id, trip, day)
                changed = True
                continue
            if character is not None and npcs.is_dead(character):
                close_without_moving(app, trips, npc_id, trip, "died on the road")
                changed = True
                continue
            if day is None or not travel.is_due(trip, day):
                continue
            if player_at(app, trip["dest_area"], trip["dest_facility"]) \
                    or player_at(app, trip["origin_area"], trip.get("origin_facility")):
                # 出発と同じく、行き先にも帰り先にもプレイヤーが居る間は動かさない（目の前で消えも湧きもしない）
                write("return: player is at the destination or the origin of {}; it waits".format(npc_id))
                continue
            if come_back(app, trips, npc_id, trip, reason):
                changed = True
        if settle_hired(app, party):
            changed = True
        if travel.prune_rest(rest_table(app), day):
            changed = True
        if changed:
            worlds.save(key)
        return changed

    def local_areas(app, towns):
        """街中の移動を引く街。既定はプレイヤーが居る街だけ（`LOCAL_ONLY_HERE`）。"""
        if not LOCAL_ONLY_HERE:
            return sorted(towns, key=ui.id_sort_key)
        here = id_of(getattr(getattr(app, "player", None), "current_area", None))
        return [here] if here in towns else []

    def send_off(app, day, days, kind):
        """出発を引く。`kind` ごとに契機も窓も違う（変更があれば台帳を書く）。

        `away` … 全部の街。窓はいま進んだ日数
        `local` … `local_areas` の街。窓はその街で前に引いてからの日数
                  （`seen`。上限 `LOCAL_CATCHUP_MAX`）＝**着いたときに引く**
        """
        key, trips = ledger(app)
        towns = known_towns(app)
        seen = seen_table(app)
        area_ids = (sorted(towns, key=ui.id_sort_key) if kind == travel.AWAY
                    else local_areas(app, towns))
        changed = False
        for area_id in area_ids:
            area = towns.get(area_id)
            if area is None:
                continue
            window = (days if kind == travel.AWAY
                      else travel.catchup_days(seen, area_id, day, LOCAL_CATCHUP_MAX))
            if window <= 0:
                continue
            chance = travel.kind_chance(DEPART_CHANCE_PERCENT, LOCAL_CHANCE_PERCENT,
                                        kind, window)
            if chance <= 0.0:
                if kind == travel.LOCAL:
                    seen[str(area_id)] = int(day)
                    changed = True
                continue
            present, eligible = guild_members(app, area, area_id, trips, day)
            chosen = travel.pick_departures(rng, eligible, len(present), STAY_MIN, chance)
            if not chosen:
                if kind == travel.LOCAL:
                    seen[str(area_id)] = int(day)
                    changed = True
                continue
            write("roll[{}]: area {} present={} eligible={} chosen={} "
                  "(chance {:.3f} over {} day(s))".format(
                      kind, area_id, len(present), len(eligible), chosen, chance, window))
            deferred = False
            for npc_id in chosen:
                character = ui.character_of(app, npc_id)
                here = facility_of_character(character) if character is not None else ""
                if kind == travel.AWAY:
                    spots = away_spots(app, trips, towns, area_id)
                    if not spots and area_id in local_areas(app, towns):
                        # 行ける街が1つも無い世界。せめて街の中で動く。
                        spots = local_spots(app, trips, area, area_id, here)
                else:
                    spots = local_spots(app, trips, area, area_id, here)
                spot = travel.pick_spot(rng, spots)
                if spot is None:
                    write("roll: nowhere for {} to go from area {}".format(npc_id, area_id))
                    continue
                going = travel.AWAY if spot[0] != str(area_id) else travel.LOCAL
                result = depart(app, key, trips, day, npc_id, area, area_id,
                                going, spot)
                if result == "gone":
                    changed = True
                elif result == "waits":
                    deferred = True
            if kind == travel.LOCAL and not deferred:
                # 引いた窓は消費する（当たり外れに関わらず、同じ日数を二度引かない）。
                # 延期した人が居る間は消費しない。プレイヤーがその場を離れたら
                # 同じ窓でもう一度引けるように。延期の有無も控えも街ごとに見る
                # （ループの外で見ると最後の街だけが控えられ、街が無いと area_id が無い）。
                seen[str(area_id)] = int(day)
                changed = True
        if changed:
            worlds.save(key)
        return changed

    def patrol(app, days, reason):
        """帰還の後始末と出発の抽選。

        日が進んだとき（`days > 0`）は別の街への旅を全部の街で引く。
        街中の移動は**居る街に着くたび**に、前に引いてからの日数ぶんを引く
        （移動でも宿泊でも、着いた街で起こる）。
        """
        if app is None or getattr(app, "world", None) is None:
            return
        day = ui.game_day(app)
        with worlds.lock:
            settle(app, day, reason)
            if day is None:
                return
            if days > 0:
                send_off(app, day, days, travel.AWAY)
            send_off(app, day, 0, travel.LOCAL)

    # ------------------------------------------------------------ ロードの突き合わせ
    def revive_returns(app, trips, day):
        """帰したことがセーブに届いていない旅を台帳へ戻す。戻したら True。

        届いていないとみなすのは、セーブの日付が帰した日より前か、その人がまだ旅先に居るとき
        （施設での移動は日数が進まないので日付だけでは見分けられない）。
        どちらでもなければ帰したことはセーブに入っているので、写しを捨てるだけ。
        """
        returned = returned_table(app)
        if not returned:
            return False
        rest = rest_table(app)
        for npc_id in sorted(returned, key=ui.id_sort_key):
            row = returned.pop(npc_id)
            trip = row.get("trip") if isinstance(row, dict) else None
            if not isinstance(trip, dict) or npc_id in trips:
                continue
            character = ui.character_of(app, npc_id)
            if character is None:
                continue
            home_day = row.get("home_day")
            before_return = (day is not None and isinstance(home_day, int) and day < home_day)
            still_away = (facility_of_character(character) == trip.get("dest_facility")
                          and id_of(getattr(character, "current_area", None)) == trip.get("dest_area"))
            if before_return or still_away:
                trips[npc_id] = trip
                rest.pop(npc_id, None)
                write("reconcile: the return of {} ({}) did not reach the save; the trip is back"
                      .format(trip.get("name"), npc_id))
        return True

    def reconcile(app):
        key, trips = ledger(app)
        if not trips and not hired_table(app) and not rest_table(app) and not returned_table(app):
            return
        day = ui.game_day(app)
        rewound = revive_returns(app, trips, day)      # セーブの方が古くて変えた
        changed = False
        write("reconcile: playthrough {!r} day {} trips {}".format(key, day, len(trips)))
        for npc_id in sorted(trips, key=ui.id_sort_key):
            trip = trips[npc_id]
            if not isinstance(trip, dict):
                trips.pop(npc_id, None)
                changed = True
                continue
            if day is not None and day < int(trip.get("depart_day", 0)):
                # 旅より古いセーブ。セーブの中では出発していない。
                trips.pop(npc_id, None)
                rewound = True
                write("reconcile: {} left on day {} but the save is on day {}; forgotten"
                      .format(npc_id, trip.get("depart_day"), day))
                continue
            if RETURN_ALL_ON_LOAD:
                if come_back(app, trips, npc_id, trip, "RETURN_ALL_ON_LOAD"):
                    changed = True
                continue
            character = ui.character_of(app, npc_id)
            if character is None:
                continue
            # 施設の id は土地の中でしか一意でない。別の街の同じ id の施設と取り違えないよう土地も見る
            if facility_of_character(character) != trip["dest_facility"] \
                    or id_of(getattr(character, "current_area", None)) != trip["dest_area"]:
                dest_area = (ui.world_areas(app) or {}).get(trip["dest_area"])
                if move(app, npc_id, character, dest_area, trip["dest_area"],
                        trip["dest_facility"]):
                    write("reconcile: {} put back at {}/{}".format(
                        npc_id, trip["dest_area"], trip["dest_facility"]))
            origin_area = (ui.world_areas(app) or {}).get(trip["origin_area"])
            if trip.get("kind") == travel.LOCAL:
                roster_add(app, origin_area, trip["origin_area"], npc_id)
            else:
                roster_drop(app, origin_area, trip["origin_area"], npc_id)
            if trip.get("enrolled"):
                dest_area = (ui.world_areas(app) or {}).get(trip["dest_area"])
                roster_add(app, dest_area, trip["dest_area"], npc_id)
        hired = hired_table(app)
        for npc_id in list(hired):
            row = hired[npc_id]
            if day is not None and isinstance(row, dict) \
                    and day < int(row.get("hired_day", 0)):
                hired.pop(npc_id, None)
                rewound = True
                write("reconcile: {} was hired on day {} but the save is on day {}; forgotten"
                      .format(npc_id, row.get("hired_day"), day))
        rest = rest_table(app)
        for npc_id in list(rest):
            row = rest[npc_id]
            if day is not None and isinstance(row, dict) \
                    and day < int(row.get("home_day", 0)):
                # 帰る前のセーブ。休みも始まっていない。
                rest.pop(npc_id, None)
                rewound = True
        if rewound:
            worlds.hold(key)            # 見ただけで元のセーブに戻せるように、書くのは次のゲームの保存のとき
        if rewound or changed:
            worlds.save(key)
        settle(app, day, "reconcile")

    # ------------------------------------------------------------ 骨格に残った旅の片付け
    def traces(app):
        """同じ世界のほかの周回（退避した分も含む）の台帳に残る旅の跡。"""
        mine = worlds.playthrough(app)
        world = loader_state.world_of_key(mine)
        folder = worlds.dir_path()
        paths = [os.path.join(folder, name) for name in loader_state.playthrough_files(folder, world)
                 if name != loader_state.world_filename(mine)]
        root = os.path.dirname(folder)
        for relative in loader_state.retired_playthroughs(root, world):
            retired = os.path.join(root, *(relative.split("/") + [STATE_DIRNAME]))
            paths.extend(os.path.join(retired, name)
                         for name in loader_state.playthrough_files(retired, world))
        return travel.traces_of(ctx.read_json(path) for path in paths)

    def mend(app, fresh, marks, traced):
        """前の周回の旅が混じった名簿と居場所を直す。直した人数を返す。

        直すのは、どれかの周回の台帳に旅の跡がある人だけ（`travel.repair_skeleton` と同じ）。
        `fresh` は新しい主人公を始めた直後。誰もまだ動いていないので、跡のある人は初期位置に居るのが正しい。
        `marks` はほかの周回の跡、`traced` はこの周回も含めた跡のある人の id。
        続きを読んだときは、ほかの理由でそこに居る人（解散した仲間・ほかの MOD が置いた人）と見分けがつく分だけ直す:

        - 初期位置の街に居るのに、ほかの街の名簿に載っている
        - いま居る街の名簿に載っていて、ほかの街の名簿にも載っている
        - どの名簿にも無い
        - ほかの周回の台帳に残る旅先に立ったまま

        この周回の旅の途中の人は、旅と関係ない街の名簿から外すだけ。
        旅先で雇った人・同行中・死んだ人には触らない。
        """
        _key, trips = ledger(app)
        hired, rest = hired_table(app), rest_table(app)
        party = {str(member) for member in ui.party_member_ids(app)}
        areas = {str(key): area for key, area in (ui.world_areas(app) or {}).items()}
        rows = save_rows(app)
        towns = travel.home_towns(rows)
        where = {}
        for area_id, area in areas.items():
            if area_id not in towns:
                continue
            for roster in roster_lists(app, area, area_id):
                for one in roster:
                    where.setdefault(str(one), set()).add(area_id)
        mended = 0
        for npc_id, row in sorted(rows.items(), key=lambda pair: ui.id_sort_key(pair[0])):
            home_area, home_facility = travel.home_of(row)
            if not travel.is_adventurer(row) or home_area not in areas or not home_facility:
                continue
            if npc_id not in traced or npc_id in hired or npc_id in party:
                continue
            trip = trips.get(npc_id)
            if isinstance(trip, dict):
                # 旅の途中。載っていてよいのは、同じ街の中なら元の街、別の街のギルドなら行き先だけ
                right = trip.get("origin_area") if trip.get("kind") == travel.LOCAL else (
                    trip.get("dest_area") if trip.get("enrolled") else None)
                wrong = sorted(where.get(npc_id, set()) - {str(right)})
                for area_id in wrong:
                    roster_drop(app, areas.get(area_id), area_id, npc_id)
                if wrong:
                    mended += 1
                    write("mend: {} ({}) is on a trip; dropped from {}".format(row.get("name"), npc_id, wrong))
                continue
            character = ui.character_of(app, npc_id)
            if character is None or npcs.is_dead(character):
                continue
            here = (id_of(getattr(character, "current_area", None)), facility_of_character(character))
            home, moved = (home_area, home_facility), False
            stray = here != home and travel.is_town(ui.area_size(app, here[0]) if here[0] else None)
            if stray and (fresh or (npc_id not in rest and here in marks.get(npc_id, ()))):
                if player_at(app, *here) or not move(
                        app, npc_id, character, areas[home_area], home_area, home_facility):
                    continue
                here, moved = home, True
            listed = where.get(npc_id, set())
            if here[0] == home_area:
                home_facility_now, _node = ui.find_facility(areas[home_area], home_facility)
                want = listed or ui.facility_type_of(home_facility_now) == GUILD_TYPE
            else:
                want = here[0] in listed
            wrong = sorted(listed - {here[0]}) if want else []
            missing = bool(want) and here[0] not in listed
            if not (moved or wrong or missing):
                continue
            for area_id in wrong:
                roster_drop(app, areas.get(area_id), area_id, npc_id)
            if missing:
                roster_add(app, areas[here[0]], here[0], npc_id)
            mended += 1
            write("mend: {} ({}) stands at {}/{}{}; dropped from {} {}".format(
                row.get("name"), npc_id, here[0], here[1], " (moved home)" if moved else "",
                wrong, "and listed there" if missing else ""))
        return mended

    def clean_up(app, fresh):
        """骨格に残った旅を片付け、いまのセーブの名簿も直す。"""
        marks = traces(app)
        traced = set(marks) | set(travel.traces_of([bucket_of(app)[1]]))
        world_dict = save_lookup.world_of(app)      # 窓口が引き先を差し替えている間も、本来の骨格
        if not isinstance(world_dict, dict) or world_dict is getattr(app, "save_data_dict", None):
            write("mend: the world file is not at hand; its rosters are left as they are")
        else:
            listed, places = travel.repair_skeleton(world_dict, traced)
            if listed or places:
                write("mend: world file: {} roster(s) {} and {} place(s) {} put back to the initial location".format(
                    len(listed), listed, len(places), places))
        mended = mend(app, fresh, marks, traced)
        if mended:
            write("mend: {} adventurer(s) mended ({})".format(mended, "new game" if fresh else "load"))

    # ------------------------------------------------------------ 会話の文脈
    def travel_note(app, npc_id, trip, lang=None):
        """会話に足す旅の1文。`lang` は足す先のリクエストの言語（省けば今のプロンプトの言語）。"""
        day = ui.game_day(app)
        origin_area = (ui.world_areas(app) or {}).get(trip["origin_area"])
        fields = {"name": trip.get("name") or ui.character_name(app, npc_id),
                  "origin": area_name(app, origin_area, trip["origin_area"], lang=lang),
                  "where": where_text(app, trip["dest_area"], trip["dest_facility"], lang=lang),
                  "days": travel.days_left(trip, day) if day is not None else ""}
        template = AWAY_CONTEXT if trip.get("kind") == travel.AWAY else LOCAL_CONTEXT
        return travel.format_context(context_template(template, lang), **fields)

    def travel_notes(info):
        """会話相手が旅の途中なら、`profile` に足す1文。

        ローダの `modnpc` の notes から呼ばれる（複製と差し替えは関所が1回だけ行う。TECH.md §5.7）。
        `profile` が `None`（まだ細部の生成されていない個体）でも足す（関所が空欄と同じに扱う）。
        """
        app = info.get("app") or ui.find_app()
        npc = info.get("character")
        if npc is None or app is None:
            return None
        npc_id = id_of(npc) or str(info.get("npc_id") or "")
        if not npc_id:
            current = getattr(app, "in_conversation", None)
            npc_id = str(current) if current is not None else ""
        _key, trips = ledger(app)
        trip = trips.get(npc_id)
        if not isinstance(trip, dict):
            return None
        # 言語はローダが渡すリクエストの言語（包んだ会話の関数のモジュールの言語）。前の版のローダには無いので今のプロンプトの言語
        note = travel_note(app, npc_id, trip, info.get("lang"))
        if note:
            write("context[{}]: {} +{} chars".format(info.get("site"), trip.get("name"), len(note)))
        return note or None

    # ------------------------------------------------------------ ギルドの一覧
    # 同じ街の中に出ている人が一覧から漏れていたら足す。
    # 名簿には残してあるので、ゲームが名簿だけで組むならここは何もしない
    # （足す前に spec の引数で突き合わせるので二重にならない）。
    screen = ui.Screen(ctx, write, tag="npc travel", mark=MARK)

    def local_trips_here(app, area_id):
        """この街の中に出ている人 `{npc_id: 行}`。"""
        _key, trips = ledger(app)
        return {npc_id: trip for npc_id, trip in trips.items()
                if isinstance(trip, dict) and trip.get("kind") == travel.LOCAL
                and trip.get("origin_area") == str(area_id)}

    def listed_ids(buttons):
        """一覧に並んでいる会話相手の id。**spec の引数をそのまま読む**（ui.spec_args）。"""
        found = set()
        for entry in buttons:
            if ui.spec_cls_name(entry) != CONVERSATION_SPEC:
                continue
            args = ui.spec_args(entry)
            if args:
                found.add(str(args[0]))
        return found

    def list_label(app, npc_id, trip):
        name = ui.character_name(app, npc_id, fallback=trip.get("name") or npc_id)
        where = where_text(app, trip["dest_area"], trip["dest_facility"], shown=True)
        if LOCAL_LIST_SUFFIX == DEFAULT_LIST_SUFFIX_TEXT:
            suffix = travel.format_context(t(DEFAULT_LIST_SUFFIX_TEXT), where=where, name=name)
            return t(LIST_LABEL_TEXT, name=name, suffix=suffix) if suffix else name
        suffix = travel.format_context(LOCAL_LIST_SUFFIX, where=where, name=name)
        return "{}{}".format(name, suffix) if suffix else name

    def with_level(app, npc_id, text):
        """名前の末尾に ` Lv12` を付ける。付いていれば付け直す。"""
        base = LEVEL_RE.sub("", text or "")
        level = level_of(app, npc_id)
        return "{} Lv{}".format(base, level) if level is not None else base

    def show_levels(app, buttons):
        """一覧に並んだ相手すべてにレベルを添える（こちらが足したボタンも含む）。"""
        for entry in buttons:
            if not isinstance(entry, dict) or ui.spec_cls_name(entry) != CONVERSATION_SPEC:
                continue
            args = ui.spec_args(entry)
            if args:
                entry["text"] = with_level(app, str(args[0]), entry.get("text"))

    def fix_adventurer_list(app, buttons):
        """冒険者の一覧なら、同じ街に出ている人を並べ（居場所を添え）、レベルを出す。

        「会話する」の一覧と同じ形なので、どちらの一覧かはローダの窓口 `choices` が見分ける（`choices.listing()`）。
        """
        if choices.listing() != choices.LISTING_ADVENTURER:
            return
        at = screen.back_button_index(buttons)
        if at is None:
            return                      # 「やめる」が無い＝一覧が組み上がっていない
        area = ui.current_area(app)
        area_id = ui.area_id_of(area)
        trips = local_trips_here(app, area_id)
        if not trips:
            if SHOW_LEVEL:
                show_levels(app, buttons)
            return
        party = {str(member) for member in ui.party_member_ids(app)}
        listed = listed_ids(buttons)
        added = []
        for npc_id in sorted(trips, key=ui.id_sort_key):
            trip = trips[npc_id]
            character = ui.character_of(app, npc_id)
            if npc_id in party or (character is not None and npcs.is_dead(character)) \
                    or absences.is_away(app, npc_id):
                continue
            label = list_label(app, npc_id, trip)
            if npc_id in listed:
                # ゲームが並べている。居場所だけ添える。
                for entry in buttons:
                    if (ui.spec_cls_name(entry) == CONVERSATION_SPEC
                            and (ui.spec_args(entry) or [None])[0] is not None
                            and str((ui.spec_args(entry) or [""])[0]) == npc_id
                            and isinstance(entry, dict)
                            and entry.get("text") != label):
                        entry["text"] = label
                continue
            # ゲームの会話のボタン（spec はゲームの `ConversationStartManager`）として足す。
            # セーブに残っても、MOD の無い起動でもその人と話せる。印は付けない（誰も読まない）
            entry = screen.button(label, cls_name=CONVERSATION_SPEC, args=[npc_id])
            if entry is None:
                continue
            buttons.insert(at, entry)
            at += 1
            added.append(label)
        if added:
            write("list: added {} to the adventurer list of area {}".format(
                added, area_id))
        if SHOW_LEVEL:
            show_levels(app, buttons)

    # ================================================================ 窓口
    # 一覧の印を立てる包みは全 MOD の適用の後に boot が立てるが、ここで呼んでも同じ世代では1回だけ。
    choices.install_listing(ctx)

    def after_days(call):
        """日が進んだ後に見回る（ローダの日数の関所 `durations.on_days`）。日数の進め方には触らない。

        数えるのは暦の前後の差（`call.moved`。暦が読めなければ関所が渡した日数）。
        例外は窓口が記録する（TECH.md §3.3.21）。
        """
        patrol(call.app, call.moved, "days elapsed")

    durations.on_days(owner, ctx, after=after_days, write=write)

    def after_move(call):
        """プレイヤーが施設を移った後（ローダの窓口 `arrivals`）。待たせていた帰還があれば果たす。"""
        patrol(call.app, 0, "player moved")

    arrivals.on(owner, ctx, (arrivals.FACILITY,), after=after_move, write=write)

    def on_load(call):
        worlds.forget()
        write("{}: reconcile armed".format(call.label))

    loads.on(owner, ctx, LOAD_KINDS, after=on_load, write=write)

    def reconcile_after_load(call):
        """ロードの後、人物が揃った最初の組み直しで1回（ローダの窓口 `loads.on_settled`）。

        ロードの直後は `world.characters` がほぼ空なので、ロードのフックの中では突き合わせない。
        例外は窓口が記録する（TECH.md §3.3.21）。
        """
        with worlds.lock:
            reconcile(call.app)
            clean_up(call.app, call.kind == loads.NEW_GAME)

    # 冒険者の一覧の手当て（下の refresh）の後に突き合わせるので、choices.provide より前に登録する
    # （後から預けた refresh が先に呼ばれる）。
    loads.on_settled(owner, ctx, reconcile_after_load, kinds=LOAD_KINDS, write=write)

    def refresh_choice_buttons(self, _buttons):
        """冒険者の一覧の手当て。"""
        try:
            buttons = getattr(self, "buttons", None)
            if isinstance(buttons, list):
                fix_adventurer_list(self, buttons)
        except Exception:
            ctx.log_exc("npc travel: cannot fix the adventurer list")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    choices.provide(ctx, screen, refresh=refresh_choice_buttons)

    # 会話の5関数へ足す文は、ローダの `modnpc` の notes に預ける（自分で包まない）。
    # 足す順は前に自分で包んでいたときの重なりと同じ（`NOTES_PRIORITY`）。
    modnpc.install(ctx, write=write)
    modnpc.register(owner, modnpc.ANY, notes=travel_notes, priority=NOTES_PRIORITY, write=write)

    ctx.log("npc travel: installed (chance {}%/month, stay {}, affinity >= {}, "
            "away {}..{} days, local {} days, rest {} days, state {})".format(
                DEPART_CHANCE_PERCENT, STAY_MIN, AFFINITY_MIN, AWAY_DAYS_MIN,
                AWAY_DAYS_MAX, LOCAL_DAYS, REST_DAYS, worlds.dir_path()))
