# -*- coding: utf-8 -*-
"""機能追加: 高級宿のメリット追加・改善。

素のゲームでは 10G の部屋と 1000G の部屋で起きることが同じで、
高い部屋を選ぶ理由が無い（体力の回復・仲間の回復はどの部屋でも全快。実測）。
この MOD は等級に3つの意味を足す。

1. **1回の宿泊でできる活動の数**が部屋で変わる。
   素のゲームは宿泊1回につき活動1回（GAME.md §2.17）。
   宿代は活動1回の料金で、同時に暦を30日払っている。
   個室なら2回、高級個室なら3回を同じ宿代・同じ30日で過ごせる。
   買っているのは暦で、金が余る終盤でも日数は他で買えない。
2. **宿の主が常連を覚える**。
   宿泊のたびに宿の主の好感度（`relationship["player"]["affinity"]`）が等級ぶん上がり、
   宿泊由来の累計は上限で止まる（泊まり続けて家族同然になるのは不自然）。
   宿の主と話すときは、会話の頼みに宿泊の履歴を1行足す。
   記録は `state\\inn_regular\\<世界名×主人公名>.json`（好感度と同じくセーブと同じ寿命なので周回の鍵。
   TECH.md §5.4）。
3. **交流で会う相手を同行者から選ぶ**。
   素のゲームの交流は、エリアの施設を1つ選んでそこの主と会う
   （【イベントの場所】が宿なら宿の主、ギルドならギルドの主。宿の名簿 `Facility.characters` を
   差し替えても選ばれる相手は変わらない。VERIFICATION.md §3.54）。
   だから相手は LLM へ渡る直前で差し替える。
   `vacation_scene_generator` / `vacation_scene_resolver` の `npc_list`（要素は
   `{'instance': Character, 'life_log_dict': {...}}`。実測）と、
   `VacationSocializeResolveManager.__init__` の `npc_id_list` の3か所を同じ1人にそろえる
   （schema の `const` も名前→id の対応も、この3つから組まれる）。
   `life_log_dict` はゲーム自身の `context_manager.get_life_log_text` で作る（読めなければ空）。
   相手の優先は部屋を問わず 同行者 → エリア内の好感度の高い NPC → エリア内の生成済み NPC からランダム。
   場面の場所（【イベントの場所】）も、ゲームは元の相手の施設で決めている。
   相手だけを差し替えると、同行者が店やギルドで客のように話し、元の主が場面を取ることがあった
   （VERIFICATION.md §3.147）。
   場所は `vacation_scene_generator` / `vacation_scene_resolver` の `location` と
   `VacationSocializeResolveManager.__init__` の `location_name` の3か所で、
   同行者なら泊まっている宿、ほかの相手ならその人の居る施設にそろえる。
   相手が同行者のときは、場面のプロンプトの選択肢の行（10文字程度の応答文の例）を
   「主人公が返す短い一言の例（主人公の性別・人柄・これまでの話し方に合う口調）」に言い替え、
   同行者であることを1行足す（ローダの窓口 `prompts.window`。TECH.md §5.18）。
   主人公の口調の決め手はゲームのプロンプトに無く（口調の指示は NPC の側だけ）、選択肢が主人公を問わず荒い口調になった

活動の数の作り:

- 活動の一覧はゲームが最初に出す「何をして過ごす？」の画面から写す
  （`refresh_choice_buttons` の直前に `app.buttons` を読む。ボタンの `cls` と `args` をそのまま）。
  文言も語彙もこちらでは持たない
- 活動が終わって「まだ宿泊する／宿泊を終える」だけの画面になったとき、
  残りがあれば写した活動をその前に並べ直す。
  spec はゲーム自身のクラスなので、押せばゲームが普通に活動を起こす
- 残りは `VacationStartManager.execute` ごとに積み直す（連泊の2周目も同じ数）。
  数えるのは活動マネージャの `execute`（交流の `...ResolveManager` は数えない）
- 宿泊が成立したかは窓の中で `elapse_days` が呼ばれたかで見る
  （金が足りないときは日数が動かない。GAME.md §2.18 の馬車と同型）

常連の作り:

- 宿の主は、いま居る施設（`ui.current_facility`。宿泊中は `Facility`）の `owner`（GAME.md §2.7）
- 好感度は `npcs.affinity_of` / `npcs.set_affinity` で、実行時の人物と素データの `relationship` に足す。文（`affinity_text`）は本体が会話のたびに
  書き直すので触らない（GAME.md §2.25.1）。`"player"` の欄が無い初対面の主には足さず記録だけ残す
  （欄を新設しない。TECH.md §6.4）
- 記録（`stays` / `granted` ほか）はメモリの中だけで動かし、ゲームの `save_game` が通った後に
  `state\\` へ書く。ロードと新規開始（`World.__init__`）では、まだ書いていない分を捨てて読み直す。
  好感度はセーブに入り、記録は `state\\` に入るので、その場で書くと保存の前に落ちたときに
  記録だけが進み、実際には上がっていない好感度で上限を使い切る
- 1行はローダの `modnpc` の prompt の口で、宿の主との会話の頼みに足す。第一声（`conversation_starter*`）は
  `messages` の最後、返事（`conversation_facilitator*`）は `response_prompt_instruction` の末尾。
  相手の素性（notes）に置いた事実は第一声にも返事にも効かなかった（`301_` の比べ方。VERIFICATION.md §3.115）。
  会話している間に出る、会話でない頼みには入らない
- `311_` / `403_` / `300_` の控えは読みも書きもしない

遊び方の説明は DOC.md、検証の経過は VERIFICATION.md §3.54。
"""

import random

from instantale_modloader import (absences, choices, durations, frames, i18n, llm, loads, modnpc, npcs, prices, prompts,
                                  saving, stays, ui)
from instantale_modloader.state import WorldStore, process_store

LOG_BASENAME = "inn_quality.log"
STATE_DIRNAME = "inn_regular"
STORE_ATTR = "__instantale_inn_quality_store__"
MARK = "mod_inn_quality"

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる。他のファイルへ移さないこと。
# 1回の宿泊でできる活動の数。素のゲームは全部屋 1。
ACTIONS_KENNEL = 1
ACTIONS_BUNK = 1
ACTIONS_PRIVATE = 2
ACTIONS_LUXURY = 3

# 宿の主が常連を覚える（好感度と会話の1行）。
REGULAR_MEMORY = True

# 宿泊1回で宿の主の好感度に足す量。
AFFINITY_KENNEL = 0
AFFINITY_BUNK = 1
AFFINITY_PRIVATE = 2
AFFINITY_LUXURY = 4

# 宿泊由来の好感度の累計の上限。
# 好感度の段は 0/10/20/30/40（GAME.md §2.25.1）。20 で「嫌いではない」まで。
AFFINITY_CAP = 20

# 宿の主と話すとき、会話の頼みに足す1行。
# {name} 宿の主 / {stays} 宿泊回数 / {rooms} 部屋ごとの内訳 / {ago} 最後の宿泊からの日数（読めなければ「不明」）
REGULAR_LINE = ("【宿の客として】プレイヤーは{name}の宿にこれまで{stays}回泊まっている"
                "（{rooms}）。最後の宿泊は{ago}日前。")

#: 上の1行の既定（mod.json の default と同じ文）。設定がこの文のままのときだけ、プロンプトの言語の訳
#: （`lang/<言語>.json`）を引く（手で書いた1行は書いたまま）。設定画面も同じ表で既定値を画面の言語に引く。
DEFAULT_REGULAR_LINE = i18n.mark("【宿の客として】プレイヤーは{name}の宿にこれまで{stays}回泊まっている"
                                 "（{rooms}）。最後の宿泊は{ago}日前。")
t = i18n.translator(__file__)
#: 中に埋める語。ほかの言語の形は `lang/<言語>.json`（表に無い言語は英語。TECH.md §5.17）。
#: 宿の主の名前が読めないとき・日数が読めないとき・内訳が無いときの語、部屋ごとの回数の形と区切り。
#: 前の版は言語ごとの表をコードに持ち、表に無い言語では日本語の語を埋めていた。
REGULAR_KEEPER = i18n.mark("宿の主")
REGULAR_UNKNOWN = i18n.mark("不明")
REGULAR_NONE = i18n.mark("内訳なし")
REGULAR_COUNT = i18n.mark("{room}{count}回")
REGULAR_SEP = i18n.mark("・")

# 1行を置く会話の関数（ローダの `modnpc` の prompt の口の site）。
# 第一声は `messages` の最後、返事は `response_prompt_instruction` に足す（置き場所が効く。モジュールの説明）
OPENING_SITES = ("conversation_starter", "conversation_starter_in_quest")
REPLY_SITES = ("conversation_facilitator", "conversation_facilitator_after_retrieval",
               "conversation_facilitator_in_quest")

# 交流で会う相手を 同行者 → 好感度の高い NPC → ランダム の順で選ぶ（部屋を問わず）。
# 切ると素のゲームのまま（宿の名簿から選ぶ）。
SOCIAL_PRIORITY = True

# 「好感度の高い NPC」とみなす下限（好感度の段は 0/10/20/30/40。10 で「好きでも嫌いでもない」）。
FRIEND_AFFINITY = 10

# ---------------------------------------------------------------- コード側の設定
SOCIALIZE_CLASS = "VacationSocializeManager"
#: 交流の場面と締めの頼みの名前（`output_data` のフォルダ名。場面も締めも同じ名前で送られる）。
SCENE_MANAGER = "vacation_scene_generator"
#: 場面のプロンプトの選択肢の行の目印（日本語の訳の表の行）。ほかの言語の形は窓口 `prompts` が引き直す
#: （英語は手で直した表。TECH.md §5.18）。前の版は言語ごとの (ゲームの文, 言い替え, 1行) の組をコードに持っていた。
SCENE_OPTION = "それに対する10文字程度の簡潔な応答文の例を1-3つ生成する。"
#: 相手が同行者のときの選択肢の行の言い替えと、足す1行（`{name}` は相手）。ほかの言語の文は `lang/<言語>.json`。
SCENE_OPTION_COMPANION = i18n.mark(
    "それに対して主人公が返す短い一言の例を1-3つ、主人公の性別・人柄・これまでの話し方に合う口調で生成する。")
SCENE_COMPANION_NOTE = i18n.mark("【同行者との交流】\n{name}は主人公と旅を共にしている同行者で、同じ宿に泊まっている。")
#: 場面の頼みにだけある見出し（締めの頼みには無い）。選択肢の行が見つからないときの WARN に使う。
SCENE_MARK = "【指定された参加予定NPC】"
#: MOD 専用の乱数（ゲーム自身の乱数列をずらさない。TECH.md §6.1）。
RNG = random.Random()

# `quality` の実値 → 設定名の接尾（実機で観測した4つ。GAME.md §2.17）。
SLOT_OF_QUALITY = {"kennel": "KENNEL", "bunk": "BUNK",
                   "private_room": "PRIVATE", "luxury_suite": "LUXURY"}
#: 部屋の呼び名が読めないときの名前（素のゲームの名前）。ふだんはローダの `prices.inn_room_name` から読む
#: （`315_vacation_custom` で名前を変えると、宿の主に渡す行もその名前になる）。
ROOM_NAMES = {"kennel": "犬小屋", "bunk": "簡易寝台",
              "private_room": "個室", "luxury_suite": "高級個室"}

# 数える活動（targets.txt の実在クラス）。交流の Resolve は同じ活動の後半なので数えない。
ACTIVITY_CLASSES = ("VacationTrainManager", "VacationRestManager",
                    "VacationLaborManager", "VacationSocializeManager",
                    "VacationBeggingManager")
START_CLASS = "VacationStartManager"
END_CLASS = "VacationEndManager"
REST_CLASS = "VacationRestManager"

#: 宿泊の途中で保存したときの、残りの活動の控え `{"quality", "left", "day"}`（`day` は保存した日付）。
#: 宿の主の id と同じ入れ物に置くので、id には使われない名前にする。ゲームを起動し直してロードしたときに、残りを戻す（`resume_stay`）。
STAY_KEY = "_stay"

RECORD_KEYS = ("name", "facility_id", "stays", "by_quality", "last_day", "granted")


def setting(prefix, quality, default=0):
    slot = SLOT_OF_QUALITY.get(str(quality))
    if slot is None:
        return default
    try:
        return int(globals().get(prefix + slot, default))
    except (TypeError, ValueError):
        return default


def actions_for(quality):
    return max(1, setting("ACTIONS_", quality, 1))


def ordered(bucket):
    """`state/` の差分が読めるよう並びを固定する。"""
    out = {}
    for owner in sorted((key for key in bucket if key != STAY_KEY), key=ui.id_sort_key):
        record = bucket[owner]
        if isinstance(record, dict):
            out[owner] = {k: record[k] for k in RECORD_KEYS if k in record}
    if isinstance(bucket.get(STAY_KEY), dict):
        out[STAY_KEY] = dict(bucket[STAY_KEY])
    return out


def inn_owner(app):
    """宿泊中の宿の主の `(id, 施設)`。読めなければ `(None, None)`。"""
    facility = ui.current_facility(app)     # ロード直後の施設 id の文字列も引き当てる
    if facility is None:
        return None, None
    # 主の id の読み方はローダの `ui.facility_owner`（空・dict・list の主は「主なし」）。
    owner, _character = ui.facility_owner(app, facility)
    if owner is None:
        return None, None
    return owner, facility


def prompt_lang(lang=None):
    """宿の主に渡す1行の言語。`lang`（省けば今のプロンプトの言語）。

    その言語の訳が `lang/` に無ければ、引く所（`t`・`prices.inn_room_name`）が英語に落とす。
    """
    return lang or llm.prompt_language()


def room_name(app, quality, lang=None):
    """部屋の呼び名。ローダの窓口（名前を変える MOD の答え）から読み、読めなければ素の名前。

    `lang` を渡すと、素の名前をその言語の形にする（ローダの `prices.inn_room_name` の `lang`。部屋のボタンと同じ綴り）。
    部屋の名前を変える MOD の名前は、その MOD の答えのまま使う。省けば前と同じ。
    """
    try:
        name = prices.inn_room_name(app, quality, lang=lang)
    except Exception:
        name = None
    return name or ROOM_NAMES[quality]


def rooms_text(by_quality, app=None, lang=None):
    """部屋ごとの泊まった回数の並び。`lang` は宿の主に渡す1行の言語（省けば日本語。前と同じ）。"""
    code = prompt_lang(lang) if lang else "ja"
    parts = []
    for quality in SLOT_OF_QUALITY:
        count = by_quality.get(quality)
        if count:
            parts.append(t(REGULAR_COUNT, room=room_name(app, quality, code), count=count, _lang=code))
    return t(REGULAR_SEP, _lang=code).join(parts) or t(REGULAR_NONE, _lang=code)


def regular_line(record, app, lang=None):
    """宿の主に渡す1行。設定が既定のままなら今のプロンプトの言語の訳（`DEFAULT_REGULAR_LINE`）。"""
    code = prompt_lang(lang)
    template = str(REGULAR_LINE)
    if template == DEFAULT_REGULAR_LINE:
        template = t.lookup(template, code)
    day = ui.game_day(app)
    last = record.get("last_day")
    ago = (day - last) if isinstance(day, int) and isinstance(last, int) else t(REGULAR_UNKNOWN, _lang=code)
    return template.format(
        name=record.get("name") or t(REGULAR_KEEPER, _lang=code), stays=record.get("stays", 0),
        rooms=rooms_text(record.get("by_quality") or {}, app, code), ago=ago)


def area_npc_ids(app):
    """いまのエリアの施設の名簿と主に載っている NPC の id（生成済み＝`world.characters` に居る）。"""
    found = []
    for node in ui.nodes_of(ui.current_area(app)):
        for facility in ui.facilities_of(node).values():
            members = getattr(facility, "characters", None)
            ids = list(members) if isinstance(members, (list, tuple)) else []
            ids.append(getattr(facility, "owner", None))
            for value in ids:
                if value is None or isinstance(value, (dict, list)):
                    continue
                key = str(value)
                if key not in found and ui.character_of(app, key) is not None:
                    found.append(key)
    return found


def pick_partner(app, rng=RNG):
    """交流の相手を1人選ぶ。`(id, 段)`。触らないなら `(None, 理由)`。"""
    if not SOCIAL_PRIORITY:
        return None, "game default"
    party = [m for m in ui.party_member_ids(app) if ui.character_of(app, m) is not None]
    # 休んでいて姿を見せない人物と、死んだ人物には会えない
    others = [n for n in area_npc_ids(app) if n not in party and n != ui.PLAYER_ID
              and not absences.is_away(app, n) and not npcs.is_dead(ui.character_of(app, n))]
    if party:
        return rng.choice(party), "party"
    scored = [(npcs.affinity_of(app, n), n) for n in others]
    scored = [(a, n) for a, n in scored if a is not None and a >= int(FRIEND_AFFINITY)]
    if scored:
        best = max(a for a, _n in scored)
        return rng.choice([n for a, n in scored if a == best]), "friends"
    if others:
        return rng.choice(others), "random"
    return None, "no candidate"


def facility_of_npc(app, npc_id):
    """いまのエリアで、その人物が主の施設。無ければ名簿に載っている施設。どちらも無ければ None。

    主の施設を先に見る。ほかの施設の名簿にも載っている主を、施設の並び順でその店でない所に置かないため。
    """
    key = str(npc_id)

    def same(value):
        return value is not None and not isinstance(value, (dict, list)) and str(value) == key

    facilities = [facility for node in ui.nodes_of(ui.current_area(app))
                  for facility in ui.facilities_of(node).values()]
    for facility in facilities:
        if same(getattr(facility, "owner", None)):
            return facility
    for facility in facilities:
        members = getattr(facility, "characters", None)
        if isinstance(members, (list, tuple)) and any(same(value) for value in members):
            return facility
    return None


def partner_location(app, npc_id, tier):
    """交流の場面の場所の名前。同行者なら泊まっている宿、ほかの相手ならその人の居る施設。引けなければ None。"""
    facility = ui.current_facility(app) if tier == "party" else facility_of_npc(app, npc_id)
    if facility is None:
        return None
    return ui.facility_name(app, facility, limit=None) or None


def life_log_dict(app, character):
    """ゲーム自身の作り方で人生ログの辞書を組む。読めなければ空（ローダの `npcs.life_log`）。"""
    return npcs.life_log(app, character)


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    mod_owner = ctx.mod_name or "327_inn_quality"
    screen = ui.Screen(ctx, write, tag="inn quality", mark=MARK)

    # 置き場は `sys`（`315_` と同じ理由。当て直しが宿泊の最中に挟まっても窓と残りが消えない）。
    # 入れ物はローダの state.process_store（前の版が置いた入れ物の足りない鍵も埋める）。
    store = process_store(STORE_ATTR, {
        "state": {
            "window": None,   # `VacationStartManager.execute` の中: {"quality", "elapsed"}
            "stay": None,     # 宿泊中: {"quality", "left"}
            "menu": None,     # 写した活動の一覧 [(text, cls, args)]
            "partner": None,  # 交流で差し替えた相手 (id, 名前)
            "resume": False,  # ロードした直後。最初の組み直しで残りの活動を控えから戻す
        },
        # 器は作るだけで台帳に載るので、既定値の中では作らない（下で1回だけ作る）。
        "worlds": None,
        # 書き換えたがまだ `state\` へ書いていない世界の鍵。ゲームの保存が通ったら書く。
        "pending": set(),
    })
    if store["worlds"] is None:
        store["worlds"] = WorldStore(ctx, STATE_DIRNAME, order=ordered)
    state = store["state"]
    state.setdefault("partner", None)   # 前の版の控えが `sys` に残っていても落ちない
    state.setdefault("resume", False)
    pending = store["pending"]
    worlds = store["worlds"].rebind(ctx, write)

    # ============================================================ 活動の数
    # 宿泊の始まりの前後はローダの窓口 stays（TECH.md §3.3.21）。部屋（`call.quality`）は
    # 窓口が `VacationStartManager.__init__` の引数から読んで控える。
    def start_before(call):
        state["window"] = {"quality": call.quality, "elapsed": False}
        state["stay"] = None
        state["partner"] = None

    def start_after(call):
        quality = call.quality
        window, state["window"] = state["window"], None
        try:
            if window and window["elapsed"]:
                state["stay"] = {"quality": quality, "left": actions_for(quality)}
                write("stay: quality={!r} actions={}".format(
                    quality, state["stay"]["left"]))
                if REGULAR_MEMORY:
                    remember(call.app, quality)
            else:
                write("stay: no elapse_days in the window (quality={!r}); "
                      "not counted".format(quality))
        except Exception:
            ctx.log_exc("inn quality: cannot open the stay")

    stays.on(mod_owner, ctx, (stays.START,), before=start_before, after=start_after,
             always=True, write=write)

    def days_begin(call):
        """日数が進む前（ローダの日数の関所 `durations.on_days`。TECH.md §3.3.21）。"""
        window = state["window"]
        if window is not None:
            window["elapsed"] = True

    durations.on_days(mod_owner, ctx, before=days_begin, write=write)

    def count_activity(cls_name):
        # 入口で数える。活動は自分の `execute` の中で次の画面を描くので、
        # 出口で数えると最後の活動の後にもう1回並んでしまう。
        stay = state["stay"]
        if stay is not None:
            stay["left"] -= 1
            write("activity: {} left={}".format(cls_name, stay["left"]))

    def install_counter(cls_name):
        @ctx.wrap("__main__:{}.execute".format(cls_name), required=False)
        def activity_execute(orig, self, *args, **kwargs):
            count_activity(cls_name)
            return orig(self, *args, **kwargs)

    # 休養はローダの窓口 stays の REST の前で数える。ほかの活動（訓練・労働・物乞い）には窓口が無いので自分で包む。
    stays.on(mod_owner, ctx, (stays.REST,), before=lambda call: count_activity(REST_CLASS), write=write)
    for name in ACTIVITY_CLASSES:
        if name not in (SOCIALIZE_CLASS, REST_CLASS):
            install_counter(name)

    @ctx.wrap("__main__:VacationSocializeManager.execute", required=False)
    def socialize_execute(orig, self, *args, **kwargs):
        """数えるのは他の活動と同じ。加えて、この交流の相手と場所を決めて控える（差し替えは下の3か所）。

        控えは `(id, 名前, 段, 場所の名前)`。場所が引けなければ None で、場所は元のまま送る。
        """
        stay = state["stay"]
        if stay is not None:
            stay["left"] -= 1
            write("activity: {} left={}".format(SOCIALIZE_CLASS, stay["left"]))
        app = getattr(self, "app", None) or ui.find_app()
        state["partner"] = None
        try:
            partner, tier = pick_partner(app)
            if partner is not None:
                where = partner_location(app, partner, tier)
                state["partner"] = (partner, ui.character_name(app, partner, limit=None), tier, where)
                write("social: -> {} ({}) by {} at {}".format(ui.character_name(app, partner), partner, tier, where))
            else:
                write("social: untouched ({})".format(tier))
        except Exception:
            ctx.log_exc("inn quality: cannot pick the social partner")
        return orig(self, *args, **kwargs)

    def swap_npc_list(site, index, args, kwargs):
        """`npc_list` を選んだ相手1人にする。要素の形は元の1つ目を写す。"""
        partner = state.get("partner")
        if partner is None:
            return args, kwargs
        app = ui.find_app()
        character = ui.character_of(app, partner[0])
        npc_list = frames.arg(args, kwargs, "npc_list", index)
        if character is None or not isinstance(npc_list, (list, tuple)):
            write("social: {} npc_list not replaced (character {} / list {})".format(
                site, character is not None, type(npc_list).__name__))
            return args, kwargs
        before = [getattr(n.get("instance") if isinstance(n, dict) else n, "name", "?")
                  for n in npc_list]
        template = npc_list[0] if npc_list and isinstance(npc_list[0], dict) else {}
        entry = dict(template)
        entry["instance"] = character
        entry["life_log_dict"] = life_log_dict(app, character)
        args, kwargs, done = frames.replace_arg(args, kwargs, "npc_list", index, [entry])
        write("social: {} npc_list {} -> [{}]{}".format(
            site, before, partner[1], "" if done else " (argument not reached)"))
        return args, kwargs

    def swap_location(site, name, index, args, kwargs):
        """場面の場所を、控えた相手の場所の名前にする。控えが無い・同じ名前なら触らない。"""
        partner = state.get("partner")
        where = partner[3] if partner is not None and len(partner) > 3 else None
        if not where:
            return args, kwargs
        before = frames.arg(args, kwargs, name, index)
        if not isinstance(before, str):
            write("social: {} {} not replaced ({})".format(site, name, type(before).__name__))
            return args, kwargs
        if before == where:
            return args, kwargs
        args, kwargs, done = frames.replace_arg(args, kwargs, name, index, where)
        write("social: {} {} {} -> {}{}".format(
            site, name, before, where, "" if done else " (argument not reached)"))
        return args, kwargs

    # 場面と締めの関数は言語別のモジュールにも在る（英語表示では英語のモジュールの関数が呼ばれる）。
    # 包みは `llm.wrap_prompt` で全言語へ当てる（TECH.md §5.3）。差し替えるのは引数だけで、文は足さない。
    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:vacation_scene_generator", required=False)
    def scene_generator(orig, *args, **kwargs):
        """(player, life_log, area_data, introduction, choice_text, location, npc_list)"""
        try:
            args, kwargs = swap_npc_list("scene", 6, args, kwargs)
            args, kwargs = swap_location("scene", "location", 5, args, kwargs)
        except Exception:
            ctx.log_exc("inn quality: cannot replace the partner (scene)")
        return orig(*args, **kwargs)

    @llm.wrap_prompt(ctx, "scripts.llm.llm_manager:vacation_scene_resolver", required=False)
    def scene_resolver(orig, *args, **kwargs):
        """(player, life_log, area_data, introduction, choice_text, event_scene_depiction,
        answer_text, location, npc_list)"""
        try:
            args, kwargs = swap_npc_list("resolve", 8, args, kwargs)
            args, kwargs = swap_location("resolve", "location", 7, args, kwargs)
        except Exception:
            ctx.log_exc("inn quality: cannot replace the partner (resolve)")
        return orig(*args, **kwargs)

    warned_scene = []
    # 送り口は前の版の `llm.on_request` と同じ（llm_manager の構造つきの送り口）。窓口は TECH.md §5.18
    scene = prompts.window(mod_owner + ":scene", ctx, SCENE_MANAGER,
                           targets=llm.send_targets("llm_manager", ns=False), write=write)

    @scene.edit
    def companion_scene(p):
        """相手が同行者の場面の頼み。選択肢の行を言い替え、同行者であることを1行足す。

        言い替えの文を持つ言語（日本語と `lang/` の表の言語）のプロンプトだけを触る。
        前の版も、ほかの言語のプロンプトには日本語・英語の形が無く、触らず WARN も出さなかった。
        """
        partner = state.get("partner")
        if partner is None or len(partner) < 3 or partner[2] != "party":
            return
        if p.lang != "ja" and p.lang not in t.languages():
            return
        if p.find(SCENE_OPTION, role="user") and p.replace(
                SCENE_OPTION, t(SCENE_OPTION_COMPANION, _lang=p.lang), role="user"):
            # 前の版と同じつなぎ: 本文の末尾の空白を削り、空行を挟んで1行を足す
            p.append(t(SCENE_COMPANION_NOTE, name=partner[1], _lang=p.lang), role="user", sep="\n\n")
            write("social: scene prompt for the companion {}".format(partner[1]))
            return
        if not warned_scene and p.has(SCENE_MARK):
            warned_scene.append(True)
            write("WARN social: the options line of the scene prompt was not found (game text changed?)")

    @ctx.wrap("__main__:VacationSocializeResolveManager.__init__", required=False)
    def resolve_init(orig, self, *args, **kwargs):
        """感情の反映は `npc_id_list` から引かれるので、ここも同じ1人にする。場所も締めへ渡るのでそろえる。

        引数は (app, months, quality, life_overview_narration, event_choice_text,
        event_scene_depiction, location_name, npc_id_list)。受け取った形のまま渡す。
        """
        try:
            partner = state.get("partner")
            if partner is not None:
                before = frames.arg(args, kwargs, "npc_id_list", 7)
                args, kwargs, done = frames.replace_arg(args, kwargs, "npc_id_list", 7, [partner[0]])
                write("social: npc_id_list {} -> [{}]{}".format(
                    before, partner[0], "" if done else " (argument not reached)"))
                args, kwargs = swap_location("manager", "location_name", 6, args, kwargs)
        except Exception:
            ctx.log_exc("inn quality: cannot replace npc_id_list")
        return orig(self, *args, **kwargs)

    def end_before(call):
        """宿泊を終える前（ローダの窓口 stays の END）。"""
        state["stay"] = None
        state["partner"] = None

    stays.on(mod_owner, ctx, (stays.END,), before=end_before, write=write)

    def note_stay(app):
        """いまの宿泊の残りを控えに写す（保存の直前。書くのは保存が通った後）。残りが無ければ外す。"""
        if app is None or getattr(app, "world", None) is None:
            return
        resume_stay(app)            # ロードの後、画面が組まれる前の保存で控えを消さない
        key = worlds.playthrough(app)
        stay, window = state["stay"], state["window"]
        if window and window["elapsed"]:
            # 宿泊の始まりの中の保存。残りはまだ数えていないが、読み直せばここから活動を選ぶ
            stay = {"quality": window["quality"], "left": actions_for(window["quality"])}
        note = {"quality": str(stay["quality"]), "left": stay["left"], "day": ui.game_day(app)} \
            if stay and stay["left"] > 0 else None
        bucket = worlds.load(key)
        if bucket.get(STAY_KEY) == note:
            return
        if note is None:
            del bucket[STAY_KEY]
        else:
            bucket[STAY_KEY] = note
        pending.add(key)

    def resume_stay(app):
        """ロードした後の最初の組み直しで、宿泊の途中だったセーブの残りの活動を戻す。

        宿泊の画面でないセーブに控えだけが残っていても、並べ直すのは「宿泊を終える」の在る画面だけで、
        次の宿泊の始まりで上書きされる。活動の一覧（`menu`）は、読み直した画面のボタンから写し直す。
        控えの日付が読んだセーブと違えば、別の時点のセーブなので使わない。
        """
        if not state["resume"] or app is None or getattr(app, "world", None) is None:
            return
        state["resume"] = False
        if state["stay"] is not None:
            return
        note = worlds.load(worlds.playthrough(app)).get(STAY_KEY)
        if not isinstance(note, dict):
            return
        day = ui.game_day(app)
        if day is None or note.get("day") != day:
            write("stay: the note is of day {!r}, not of this save (day {!r}); not used".format(note.get("day"), day))
            return
        if frames.is_number(note.get("left")) and note["left"] > 0:
            state["stay"] = {"quality": note.get("quality"), "left": int(note["left"])}
            write("stay: resumed after loading (quality={!r} left={})".format(
                note.get("quality"), state["stay"]["left"]))

    def refresh_buttons(self, _buttons):
        """描かれる直前に、活動の一覧を写す／残りがあれば並べ直す。"""
        try:
            resume_stay(self)
            buttons = getattr(self, "buttons", None)
            if isinstance(buttons, list):
                activities = [e for e in buttons
                              if ui.spec_cls_name(e) in ACTIVITY_CLASSES]
                if activities:
                    # 写し直した活動も同じ並びなので、どれを写しても一覧は同じ
                    state["menu"] = [(e.get("text"), ui.spec_cls_name(e),
                                      ui.spec_args(e) or []) for e in activities]
                elif state["stay"] and state["stay"]["left"] > 0 \
                        and state["menu"] \
                        and ui.find_spec_button(buttons, END_CLASS) is not None:
                    # ゲームの活動のボタン（spec はゲームのまま）を写し直す。押下はゲームが受ける。
                    # セーブに残っても、MOD の無い起動でそのまま活動を選べる。印は付けない
                    entries = [screen.button(text, cls_name=cls, args=argv)
                               for text, cls, argv in state["menu"]]
                    entries = [e for e in entries if e is not None]
                    buttons[0:0] = entries
                    write("menu: {} activit{} again (left={})".format(
                        len(entries), "y" if len(entries) == 1 else "ies",
                        state["stay"]["left"]))
        except Exception:
            ctx.log_exc("inn quality: cannot rebuild the activity menu")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    choices.provide(ctx, screen, refresh=refresh_buttons)

    # ============================================================ 常連
    def remember(app, quality):
        owner, facility = inn_owner(app)
        if owner is None:
            write("regular: no facility owner under the player; not recorded")
            return
        key = worlds.playthrough(app)
        with worlds.lock:
            bucket = worlds.load(key)
            record = bucket.get(owner)
            if not isinstance(record, dict):
                record = bucket[owner] = {"stays": 0, "by_quality": {}, "granted": 0}
            record["name"] = ui.character_name(app, owner)
            record["facility_id"] = str(getattr(facility, "id", ""))
            record["stays"] = int(record.get("stays", 0)) + 1
            by_quality = record.setdefault("by_quality", {})
            by_quality[str(quality)] = int(by_quality.get(str(quality), 0)) + 1
            day = ui.game_day(app)
            if isinstance(day, int):
                record["last_day"] = day
            gain = min(setting("AFFINITY_", quality, 0),
                       int(AFFINITY_CAP) - int(record.get("granted", 0)))
            if gain > 0:
                # ロード直後の名簿はほとんど空なので、名簿に居ない主はセーブの素データから読み書きする
                # （実行時の人物と素データの両方に書く。`npcs.set_affinity`）。
                affinity = npcs.affinity_of(app, owner)
                if affinity is not None and npcs.set_affinity(app, owner, affinity + gain):
                    record["granted"] = int(record.get("granted", 0)) + gain
                    write("regular: {} affinity {} -> {} (granted {}/{})".format(
                        record["name"], affinity, affinity + gain,
                        record["granted"], AFFINITY_CAP))
                else:
                    write("regular: {} has no relationship['player']['affinity']; "
                          "recorded only".format(record["name"]))
            pending.add(key)
        write("regular: {} stays={} rooms={} (written at the next save)".format(
            record["name"], record["stays"], record["by_quality"]))

    # ============================================================ 記録の確定
    def save_before(call):
        """保存の間ずっと控えの錠を持つ（ローダの窓口 `saving`。放すのは `save_after`）。

        宿泊の書き換え（好感度と記録を同じ錠の中で動かす）が
        保存の途中に割り込むと、セーブに入らなかった好感度の記録だけを確定してしまう。
        """
        worlds.lock.acquire()
        try:
            note_stay(call.app)
        except Exception:
            ctx.log_exc("inn quality: cannot note the stay")
        return True

    def save_after(call):
        """ゲームの保存が通ったら、まだ書いていない記録を `state\\` へ書いて錠を放す。

        `orig` が投げたら書かない（次の保存でまとめて書く）。錠は投げた回も放す。
        """
        if not call.memo:
            return
        try:
            if call.error is None:
                for key in sorted(pending):
                    if worlds.cached(key) is None:
                        # 読み直しで捨てた控え。空の控えで上書きしない。
                        pending.discard(key)
                    elif worlds.save(key):
                        pending.discard(key)
                        write("save: records of {} written".format(key))
        finally:
            worlds.lock.release()

    saving.on(mod_owner, ctx, before=save_before, after=save_after, always=True, write=write)

    def world_init(call):
        """ロードと新規開始（世界を組み立てた後。ローダの窓口 `loads`）。

        まだ書いていない記録を捨て、次に引くときに `state\\` から読み直す。
        """
        with worlds.lock:
            dropped = sorted(pending)
            pending.clear()
            worlds.forget()
        # 前に読んでいた世界の宿泊を持ち越さない。途中のセーブなら `resume_stay` が戻す
        state["stay"], state["menu"], state["partner"] = None, None, None
        state["resume"] = True
        if dropped:
            write("load: unsaved records of {} dropped".format(dropped))

    loads.on(mod_owner, ctx, (loads.WORLD,), after=world_init, write=write)

    def regular_prompt(info):
        """宿の主との会話の頼みに1行足す（ローダの `modnpc` の prompt。会話の関数だけに入る）。

        出ていく本文すべてを包む口（`llm.wrap_outgoing`）だと、宿の主と話している間に出る
        会話でない頼み（`311_` の抽出・`301_` の依頼の生成など）にも入ってしまう。
        置き場所は第一声なら `messages` の最後、返事なら `response_prompt_instruction`
        （相手の素性に置いた事実は効かなかった。モジュールの説明）。引数は写しなので会話履歴には残らない。
        """
        if not REGULAR_MEMORY:
            return
        site, args = info.get("site"), info.get("args")
        app = info.get("app") or ui.find_app()
        npc = info.get("npc_id")
        if app is None or not npc or not isinstance(args, dict):
            return
        record = worlds.load(worlds.playthrough(app)).get(str(npc))
        if not isinstance(record, dict) or not record.get("stays"):
            return
        # 言語はローダが渡すリクエストの言語（送り口のモジュールの言語）。前の版のローダには無いので今のプロンプトの言語
        line = regular_line(record, app, info.get("lang"))
        if site in OPENING_SITES:
            messages = args.get("messages")
            if (isinstance(messages, list) and messages and isinstance(messages[-1], dict)
                    and isinstance(messages[-1].get("content"), str)):
                if line in messages[-1]["content"]:
                    return
                last = dict(messages[-1], content=messages[-1]["content"] + "\n" + line)
                args["messages"] = messages[:-1] + [last]
                write("prompt at {}: {}".format(site, line))
        elif site in REPLY_SITES:
            text = args.get("response_prompt_instruction")
            if isinstance(text, str) and line not in text:
                args["response_prompt_instruction"] = text.rstrip() + "\n" + line
                write("prompt at {}: {}".format(site, line))

    modnpc.install(ctx, write=write)
    modnpc.register(mod_owner, modnpc.ANY, prompt=regular_prompt, write=write)

    ctx.log("inn quality: actions {}/{}/{}/{} affinity cap {}".format(
        ACTIONS_KENNEL, ACTIONS_BUNK, ACTIONS_PRIVATE, ACTIONS_LUXURY, AFFINITY_CAP))
