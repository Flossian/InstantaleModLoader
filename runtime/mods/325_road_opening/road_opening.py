# -*- coding: utf-8 -*-
"""機能追加: 「新たな道を探す」。まだ繋がっていない街への道を、プレイヤー起点で切り開く。

素の世界の街どうしの繋がり（`Area.connections`）は、開始地点をハブに3本の一本道が
伸びる木で固定されている（0→1→2→3 / 0→4→5→6 / 0→7→8。GAME.md §2.25）。
この MOD は「他の土地へ行く」の一覧に「新たな道を探す」を1つ足す。

    [他の土地へ行く]  隣の街A / 隣の街B / 新たな道を探す / やめる
                                            ↓
                      まだ繋がっていない街の一覧（金額と道の難易度つき）
                                            ↓
                      お金を支払い委託する ─ 支払い、PAY_DAYS 日後に道が開く（移動はしない）
                      自ら切り拓く ─ 道中のクエストを作って受注。踏破すれば道が開き、
                                     そのままその街に着く。放棄すれば開かない

委託は世界ごとの控えの `commissions` に期日（ゲーム内の日付）で持ち、
日数が進んだとき（`elapse_days` の後）と画面が組み直されたときに期日を見て開く。
開通の1行は手が空いてから出す（移動の文の最中に割り込まない）。
委託と踏破は同じ道に重ねない。委託中の道は自ら切り拓けず、道中の依頼が出ている道には払えない
（重なると、残った側が期日や完了でもう一度開通させ、払った代金が何も生まない）。

開いた道は両側の `Area.connections` へ対称に足す。
以後は素の「他の土地へ行く」に普通に並び、徒歩でも馬車でも行ける。

## 距離補正

いまの接続の上で最短経路を辿り（BFS。開いた道も算入）、
「間に挟む街の数」を金額と難易度に加算する。

    金額     = PRICE_BASE + PRICE_PER_HOP × 挟む街の数
    難易度   = 基準（DIFFICULTY_MODE。`307_` と同じ語彙）+ DIFFICULTY_PER_HOP × 挟む街の数
               + DIFFICULTY_OFFSET

隣の隣は安く軽く、木の反対側の枝の先端へは高く重くなる。
移動網から孤立した街（エディタで足した直後の街。BFS が届かない）は
挟む街の数が定義できないので `ISOLATED_HOPS`（既定 5 ＝ 9街の木の最遠と同じ）を使う。
この場合「新たな道を探す」がその街への唯一の正規の導入経路になる。

## 街の見分けは `size`

id 0〜8 の決め打ちではなく `size` が village / town / city のエリアを街とみなす
（冒険エリアは dungeon。実データで確認。GAME.md §2.11 の「エリアBGM」）。
エディタで後から足した街も自動で候補になる。

**実行時の `Area.size` は読めない**（`207_` と `324_` の実機で取れず。GAME.md §2.7）。
ローダの `ui.area_size` で、実行時の属性 → `app.save_data_dict` の `areas`
→ `app.world_dict` の `areas` → 実行時の土地の表 と落ちる（VERIFICATION.md §3.50）。

## world_data.json には書かない（不可侵の原本）

接続の変更は実行時の `Area.connections` だけ。
`world_dict` に書くと世界のファイルに焼かれ、同じ世界で新しく始めた別のキャラクタにまで乗る
（GAME.md §2.9.1）。
実行時の list が骨格側と共有されている可能性があるので、**中身を書き換えず、
新しい list を作って属性ごと差し替える**（`321_` の descriptions と同じ）。

差し替えはセーブに残らないので、ロードすると素の接続へ戻る。それでよい。
開通の記録は `state\\road_opening\\<世界名×主人公名>.json` に持ち、
ロードの1回（`World.__init__`）で当て直す（`318_` / `321_` と同型）。
鍵に主人公を入れるのは、同じ世界で作り直した主人公に前の主人公の道と委託を渡さないため
（`world_dict` に書かない理由と同じ。TECH.md §5.4）。
**MOD を外せば世界は素のまま**になり、後始末が要らない。

## ダンジョン踏破は `307_` と同じ機構

「2地点間の道中クエスト生成 → 踏破で目的地に到着 → 放棄で出発地に留まる」は
`307_area_move_dungeon` が持っている（体力の門・依頼概要への行き先明記・紐付けの解除まで）。
この MOD は同じ機構を自前で持つ（`307_` を入れていない環境でも動く。番号で import しない。
TECH.md §3.2.3）。違いは3点:

1. 対象が非接続の街であること（確認画面が無いので、ゲームのボタンの `args` を写せない。
   到着の移動は実測の `mode`（`on_foot`。GAME.md §2.18）で組み、組めなければ
   その街の確認画面（`AreaMoveCofirmation`）を開いて手段を選ばせる）
2. 難易度に距離補正が乗ること
3. 完了時に接続を書くこと

到着の移動にかかる日数は `ARRIVAL_DAYS`（既定 14 ＝ 馬車と同じ。`307_` の `TRAVEL_DAYS` と同じ理由）。
日数はローダの関所へ望みを出して当てる（TECH.md §3.3.3）。
道中のクエストは日数を進めない（GAME.md §2.18）。

## 状態はゲーム自身に聞く

道中の控えは世界ごとの控えの `pending` に持ち、段階で進める:

    offered   道を選んでクエストを作った（まだ受注していない）
    armed     ゲームがそのクエストを進めている
    ready     踏破した。道は開いた。移動を起こしてよい
    arriving  移動を起こす予約をした
    moving    移動を渡した。着いたか、期限が来たら外す

`QuestStartManager.__init__` の一瞬に頼らず、`app.current_quest_data` の id で判定する
（`307_` の教訓）。

## 自前のクラス名を `PhaseSpec` に書かない

ボタンはセーブに焼かれうる。無害な既存クラスを持たせ、押下は `on_button_press` を包んで
ボタン辞書の印で横取りする（印のキーは `mod_road_opening`。他の MOD と別）。

遊び方の説明は DOC.md、検証の物差しは VERIFICATION.md §3.50。

`QuestStartManager.__init__`・`add_text`・`random_quest_generator` のフックは、
引数を受け取った形のまま元の関数へ渡す（名前付きで受けて位置引数に直さない。TECH.md の規則の表）。
依頼の放棄（`quest_ends.on_retire`）と街の移動の組み立て（`arrivals` の `AREA_SETUP`）は
ローダの窓口が包み、ここは前後の処理だけを渡す（TECH.md §3.3.21）。
生成のプロンプトへの差し込みは、来た側に合わせて `area_description` と `quest_difficulty` を差し替える。
"""

import datetime
import random
import sys
import time

from instantale_modloader import (arrivals, choices, durations, frames, i18n, llm, loads, quest_ends,
                                  quest_generation, text_filters, ui)
from instantale_modloader.state import UNKNOWN_WORLD, WorldStore, ordered

#: 画面の文の訳（`lang/<言語>.json`。TECH.md §5.17）。
t = i18n.translator(__file__)


LOG_BASENAME = "road_opening.log"

#: 周回（世界×主人公）ごとの控え `state/road_opening/<世界名×主人公名>.json`。
#: 開いた道（`roads`）と、進行中の道中（`pending`）。
STATE_DIRNAME = "road_opening"

#: 控えの置き場（`sys` の属性名）。注入し直しをまたいで残す。
STATE_STORE_ATTR = "__instantale_road_opening_store__"

#: 自前のボタンに付ける印（ほかの MOD が見分けるため。窓口 `choices` の `marks`。押下の振り分けには使わない）。
#: 他の MOD と別のキーにすること。
MARK = "mod_road_opening"

#: 自前のボタンに印として載せる対象の街の id（`marks`）。押下は窓口がボタンに持たせた処理が行き先を持つ。
TARGET_KEY = "mod_road_opening_target"
#: 候補の画面と手段の画面の名前（窓口 `choices` の MOD だけの画面）。
CANDIDATES_SCREEN = "candidates"
MEANS_SCREEN = "means"

# ---------------------------------------------------------------- 設定（mod.json）
# ここの定数だけが GUI から変えられる（ローダは入口モジュールのグローバルへ書き込む。
# TECH.md §3.8）。
#
# 「他の土地へ行く」の一覧に足すボタンの文字列。
SEARCH_LABEL = "新たな道を探す"

# お金で開くときの基本額と、挟む街1つあたりの加算額。
# 馬車の運賃が 1000G（実測。GAME.md §2.18）。道は一度開けば以後ずっと使えるので、
# 隣の隣（挟む街1つ）で馬車3回ぶんになる値にしてある。
PRICE_BASE = 2000
PRICE_PER_HOP = 1000

# 道の難易度の基準の決め方（`307_` と同じ語彙）。
#   "between"     現在地と対象の間から一様に選ぶ（既定）
#   "destination" 対象に合わせる
#   "harder"      高いほう
# 対象の街の適正が読めない（未訪問で依頼が無い）ときは、読めた側だけで決める。
DIFFICULTY_MODE = "between"

# 挟む街1つあたりの難易度の下駄。
DIFFICULTY_PER_HOP = 2

# 選んだ難易度に足す下駄（距離とは無関係に一律）。
DIFFICULTY_OFFSET = 0

# 移動網から孤立した街（BFS が届かない）に使う「挟む街の数」。
# 既定 5 ＝ 9街の木で最も遠い2つの街（枝の先端どうし）の間に挟まる数。
ISOLATED_HOPS = 5

# 踏破した後の到着の移動にかかる日数。上限ではなく、この日数になる。
# 既定 14 は馬車と同じ（`307_` の `TRAVEL_DAYS` と同じ判断）。0 なら進めない。
ARRIVAL_DAYS = 14

# 体力（スタミナ）がこの割合を下回っていたら踏破の道を断る。0 で見ない（`307_` と同じ）。
STAMINA_MIN_PERCENT = 33

# 開通のときに出す1行。空で出さない。使える変数: {a} {b}（両側の街の名前）。
OPEN_TEXT = "{a}と{b}を結ぶ道が開かれた。"

# お金で開いたとき `area_history.achievements` に書く1件。空で書かない。変数は同じ。
# 踏破のときは書かない（依頼クリアそのものをゲームが功績に書く）。
ACHIEVEMENT_TEXT = "{a}と{b}を結ぶ新しい道が開かれた。"

# 到着の移動中、ゲームが出す「徒歩で目指す。長旅だ...」を伏せるか。
HIDE_TRAVEL_TEXT = True

# 街とみなす `Area.size` の値。カンマ区切り。
TOWN_SIZES = "village,town,city"

# 候補の1行の表示。使える変数: {name} {price} {difficulty} {hops}。
CANDIDATE_LABEL = "{name}（{price}G／難易度 {difficulty}）"

# 手段を選ぶ画面の2つのボタン。
# 委託: 使える変数 {price} {days}。切り拓く: {difficulty}。
PAY_LABEL = "お金を支払い委託する（{price}G／{days}日）"
DUNGEON_LABEL = "自ら切り拓く（難易度 {difficulty}）"

# 委託してから開通するまでの日数。0 で支払った場で開通する。
# 期日はゲーム内の日付（`world.days_elapsed`）で数え、日数が進んだときに開く。
PAY_DAYS = 14

# 委託したときに出す1行。空で出さない。使える変数: {price} {target} {days}。
COMMISSION_TEXT = "{price}G を支払い、{target}への道の開削を委託した。開通まで {days}日。"

#: 訳を引く原文（上の設定の既定値と同じ文字列）。設定の値がこの形のときだけ引き、手で書き換えた形は書いたまま出す。
#: `ACHIEVEMENT_TEXT` はセーブの功績に入り LLM へ渡るので、画面の言語ではなくプロンプトの言語（世界の言語）で引く
#: （`prompt_text`）。英語の世界に日本語の功績を書かないため（日本語の世界では前と同じ文）。
DEFAULT_SEARCH_LABEL = i18n.mark("新たな道を探す")
DEFAULT_OPEN_TEXT = i18n.mark("{a}と{b}を結ぶ道が開かれた。")
DEFAULT_CANDIDATE_LABEL = i18n.mark("{name}（{price}G／難易度 {difficulty}）")
DEFAULT_PAY_LABEL = i18n.mark("お金を支払い委託する（{price}G／{days}日）")
DEFAULT_DUNGEON_LABEL = i18n.mark("自ら切り拓く（難易度 {difficulty}）")
DEFAULT_COMMISSION_TEXT = i18n.mark("{price}G を支払い、{target}への道の開削を委託した。開通まで {days}日。")
DEFAULT_ACHIEVEMENT_TEXT = i18n.mark("{a}と{b}を結ぶ新しい道が開かれた。")


def setting_text(value, default):
    """画面に出す設定の文。既定のままなら画面の言語で引き、書き換えた形はそのまま返す。"""
    return t(value) if value == default else value


def prompt_text(value, default, lang=None):
    """セーブと LLM へ渡す設定の文。既定のままなら言語 `lang`（省けば今のプロンプトの言語）で引き、書き換えた形はそのまま返す。"""
    return t.lookup(value, lang or llm.prompt_language()) if value == default else value


# ---------------------------------------------------------------- コード側の設定
#: 日数が 0 のときの委託ボタン（{days} を出さない）。
PAY_LABEL_NOW = i18n.mark("お金を支払い委託する（{price}G）")
#: ゲームの「やめる」と同じ字。画面ではゲームの訳の表で引く（`i18n.game`）。
BACK_LABEL = "やめる"
#: 一覧を開き直すときに渡すゲームのボタンの字（同じくゲームの表で引く）。
MOVE_LIST_LABEL = "他の土地へ行く"


def our_label_prefixes():
    """版6までがセーブに焼いた自前のボタンの文言の前方一致（ローダの窓口 `choices` の `labels`）。

    今の設定の文言から組む（読み込みの時点に固めると、文言を設定で変えた後の残骸を掃除できない）。
    汎用語（「やめる」）は入れない。

    `{` より前を頭にする。頭が短すぎるもの（空や1字）は、ほかのボタンまで巻き込むので使わない。
    """
    heads = [SEARCH_LABEL] + [str(label).split("{")[0] for label in (PAY_LABEL, PAY_LABEL_NOW, DUNGEON_LABEL)]
    return tuple(dict.fromkeys(head for head in heads if isinstance(head, str) and len(head) >= 2))

#: 行き先一覧の1行の spec のクラス名と、`args` の並び `[target_area_id]`
#: （`133_` の実測。GAME.md §2.18）。
TOWN_CLS = "AreaMoveCofirmation"

#: 到着の移動に使う `AreaMoveManager` の `mode`。**実機で観測した値**（GAME.md §2.18）。
#: 確認画面が無い相手なのでゲームのボタンから写せない。組めなければ確認画面へ落とす。
WALK_MODE = "on_foot"

#: `QuestChoiceManager(app, quest_type, quest_id)` の `quest_type`。
#: `world.quests` に対して通るのはこれだけ（GAME.md §2.9）。
QUEST_TYPE = "settlement_quest"

#: 依頼の難易度をその土地に結ぶ鍵（ゲーム自身の関数が無いときの落とし所。GAME.md §2.9）。
QUEST_AREA_KEY = "neighboring_settlement_id"
QUEST_DIFFICULTY_KEY = "difficulty"

#: 到着の移動中だけ伏せる文言（`307_` と同じ実測値）。
MUTED_MOVE_TEXTS = ("徒歩で目指す", "長旅だ", "馬車で目指す")
#: 伏せる文のうち、ゲームの訳の表に行がある文（原文）。英語の世界の文はこの行の訳の形で探す（`i18n.game_forms`）。
#: 表に無い文（馬車の側）は英語の形を測っていないので、日本語の手掛かりだけで探す。
GAME_MUTED_MOVE_TEXTS = ("徒歩で目指す。長旅だ...",)


def is_muted_move_text(text):
    """到着の移動中に伏せる文か。日本語の手掛かり（`MUTED_MOVE_TEXTS`）か、表に行のある文のどれかの言語の形を含めば True。"""
    if not isinstance(text, str):
        return False
    if any(word in text for word in MUTED_MOVE_TEXTS):
        return True
    return any(form and form in text for original in GAME_MUTED_MOVE_TEXTS for form in i18n.game_forms(original))

#: 集落の画面と見なす spec のクラス名（`307_` と同じ）。
SETTLEMENT_MARKS = ("MovePhaseManager", "DisplayTalkChoice", "DisplayAreaMoveChoice")

#: 画面に出す文言。
NO_CANDIDATE_TEXT = i18n.mark("（ここから新たに繋げられる街は無い）")
NO_GOLD_TEXT = i18n.mark("（{price}G に足りない。手持ち {gold}G）")
ALREADY_TEXT = i18n.mark("（{target}への道はもう開いている）")
PAID_TEXT = i18n.mark("{price}G を支払い、{target}への道を拓いた。")
ALREADY_COMMISSIONED_TEXT = i18n.mark("（{target}への道は開削を委託済み。開通まであと {days}日）")
ALREADY_DUNGEON_TEXT = i18n.mark("（{target}へ抜ける道の依頼が出ている。踏破すれば道が開く）")
REFUSE_TEXT = i18n.mark("この道を行くには、今は体力が無い。")
REFUSE_DETAIL = i18n.mark("（体力 {value}/{limit}。休むか、医者にかかるかだ）")
LOOKING_TEXT = i18n.mark("{target}へ抜ける道の話を聞いている……")
FOUND_TEXT = i18n.mark("「{title}」。{target}へ抜ける道は、そう呼ばれている。")
DANGER_TEXT = i18n.mark("（この道のりの危険度: {difficulty} ／ 踏破すれば{target}への道が開く）")
ARRIVE_TEXT = i18n.mark("道は抜けた。{target}が見えてくる。")
RETIRE_TEXT = i18n.mark("道を引き返した。{origin}と{target}を結ぶ道は開かれなかった。")
NO_ROAD_TEXT = i18n.mark("（その道は今は見つからない）")
NO_QUEST_TEXT = i18n.mark("（道の話はまとまらなかった）")
BUSY_TEXT = i18n.mark("……いま道の話を聞いているところだ。")
NAMELESS_ROAD = i18n.mark("名も無い道")
#: ゲームのボタンと同じ字。ゲームの訳の表で引く（`i18n.game`）。
BOARD_LABEL = "クエスト掲示板"

#: 土地の名前が引けないときの呼び名。
#: 控えと生成のプロンプトには原文のまま入り、画面に出す所でだけ `shown_place()` で引く。
TARGET_FALLBACK = i18n.mark("その土地")
ORIGIN_FALLBACK = i18n.mark("この土地")
DESTINATION_FALLBACK = i18n.mark("目的地")
HOME_FALLBACK = i18n.mark("元の土地")
TOWN_FALLBACK = i18n.mark("その街")
PLACE_FALLBACKS = (TARGET_FALLBACK, ORIGIN_FALLBACK, DESTINATION_FALLBACK, HOME_FALLBACK, TOWN_FALLBACK)


def shown_place(name):
    """画面に出す土地の名前。既定の呼び名のときだけ訳す（本物の地名は `t()` に通さない）。"""
    return t(name) if name in PLACE_FALLBACKS else name


ARRIVAL_NOTE = "\n\n※このクエストをクリアすると「{origin}」と「{target}」を結ぶ道が開き、「{target}」に移動します。"
ARRIVAL_NOTE_MARK = "※このクエストをクリアすると"
#: 言語別のプロンプトのモジュールが書いた依頼に足す一文と目印（言語コード → (一文, 目印)）。`307_` と同じ扱い。
#: 依頼概要はその世界の言語で書かれ、後の依頼のプロンプトにも入るので、世界の言語で足す。表に無い言語は日本語の一文。
ARRIVAL_NOTES = {
    "en": ("\n\nNote: Clearing this quest will open a road between \"{origin}\" and \"{target}\" and take you "
           "to \"{target}\".", "Note: Clearing this quest will open a road"),
}


def arrival_note(lang=None):
    """依頼概要に足す一文と目印 `(一文, 目印)`。`lang` を省けば今のプロンプトの言語（`llm.prompt_language()`）。"""
    return llm.for_language(ARRIVAL_NOTES, lang) or (ARRIVAL_NOTE, ARRIVAL_NOTE_MARK)


def arrival_note_marks():
    """足した一文を外すときに探す目印の全部（日本語と表の言語）。"""
    return (ARRIVAL_NOTE_MARK,) + tuple(mark for _note, mark in ARRIVAL_NOTES.values())

#: 控えの寿命（秒）と、最後の移動を外す期限（秒）。`307_` と同じ。
#: 生成への差し込みの寿命はローダの窓口が持つ（`quest_generation.TTL`）。
PENDING_TTL = 7 * 24 * 3600.0
MOVE_TIMEOUT = 300.0
SETTLE = 0.4

#: 難易度の下限。上は抑えない。
MIN_DIFFICULTY = 1

#: 乱数は MOD 専用（TECH.md §6.1）。
_RNG = random.Random()


# ================================================================ 純粋な部品
#: 設定のテンプレートを埋める。書式に無い名前は {名前} のまま残し、壊れたテンプレートは素の文字列で返す
#: （ローダの `frames.safe_format`。`133_` と同じ写しを持っていたのを寄せた）。
fmt = frames.safe_format


def parse_sizes(text):
    """`TOWN_SIZES` を集合にする。"""
    if not isinstance(text, str):
        return set()
    return {part.strip().lower() for part in text.split(",") if part.strip()}


def size_of(app, area, area_id=None):
    """土地の種類（小文字）。読めなければ None。

    実行時の `Area.size` は読めない（GAME.md §2.7）ので、実際に効くのはセーブ側の土地の表。
    読み方はローダの `ui.area_size`（土地の属性 → セーブと骨格の表 → 実行時の表）。
    `area_id` は表の鍵が土地の `id` と違うときのために、土地で引けなかったら引き直す。
    """
    size = ui.area_size(app, area)
    if size is None and area_id is not None:
        size = ui.area_size(app, area_id)
    return size


def is_town(app, area, sizes, area_id=None):
    size = size_of(app, area, area_id)
    return size is not None and size in sizes


def connections_of(area):
    """その土地の接続先 id を文字列の一覧で。無ければ空。"""
    value = getattr(area, "connections", None)
    if not isinstance(value, (list, tuple)):
        return []
    return [str(v) for v in value]


def build_graph(areas):
    """`{id: set(id)}` の無向グラフ。片方向しか無い辺も両方向に張る。"""
    graph = {}
    for area_id, area in areas.items():
        key = str(area_id)
        graph.setdefault(key, set())
        for other in connections_of(area):
            graph[key].add(other)
            graph.setdefault(other, set()).add(key)
    return graph


def hops_between(graph, origin, target):
    """最短経路で間に挟む街の数。届かなければ None。同じ街なら None。"""
    origin, target = str(origin), str(target)
    if origin == target:
        return None
    seen = {origin}
    frontier = [origin]
    edges = 0
    while frontier:
        edges += 1
        following = []
        for node in frontier:
            for other in sorted(graph.get(node, ())):
                if other in seen:
                    continue
                if other == target:
                    return edges - 1
                seen.add(other)
                following.append(other)
        frontier = following
    return None


def price_for(hops):
    return max(0, int(PRICE_BASE) + int(PRICE_PER_HOP) * max(0, int(hops)))


def difficulty_for(origin_level, target_level, hops, rng=_RNG):
    """基準（`DIFFICULTY_MODE`）に距離の下駄と一律の下駄を足す。

    読めない側（None）は除いて決める。両方読めなければ下限から。
    """
    known = [int(v) for v in (origin_level, target_level) if frames.is_number(v)]
    if not known:
        base = MIN_DIFFICULTY
    elif DIFFICULTY_MODE == "destination":
        base = int(target_level) if frames.is_number(target_level) else known[0]
    elif DIFFICULTY_MODE == "harder":
        base = max(known)
    else:
        low, high = min(known), max(known)
        base = rng.randint(low, high)
    value = base + int(DIFFICULTY_PER_HOP) * max(0, int(hops)) + int(DIFFICULTY_OFFSET)
    return max(MIN_DIFFICULTY, value)


def add_connection(area, other_id):
    """`connections` に相手を足す。足したら True。**新しい list を作って属性ごと差し替える。**"""
    current = connections_of(area)
    other_id = str(other_id)
    if other_id in current:
        return False
    old = getattr(area, "connections", None)
    if isinstance(old, (list, tuple)) and old and not isinstance(old[0], str):
        # 既存の要素の型に合わせる（実データは文字列だが、決めつけない）。
        try:
            merged = list(old) + [type(old[0])(other_id)]
        except Exception:
            merged = list(old) + [other_id]
    else:
        merged = list(old or []) + [other_id]
    area.connections = merged
    return True


#: 言語別のプロンプトのモジュールで生成するときに足す文（言語コード → 書式）。ゲームの英語の依頼生成のプロンプトの途中に入る。
#: 埋めるのは `{origin}` / `{target}` / `{difficulty}`。表に無い言語は日本語の文（`road_brief` の本体）。
ROAD_BRIEFS = {
    "en": (
        "\n\n【Nature of This Quest: Reflect This With Top Priority】\n"
        "This is not an errand taken up in town; it is **the journey of cutting open a new road from "
        "\"{origin}\" to \"{target}\"**. No one has traveled this road yet.\n"
        "- Set it on the untraveled way between the two places (a mountain pass, an old underground passage, "
        "a forest, a marsh, an abandoned road, or the like). Do not set it inside a town.\n"
        "- Design the area as a single path that advances along that way.\n"
        "- Make the quest_title show that it is about opening the road from \"{origin}\" to \"{target}\".\n"
        "- Write the request_summary with the goal of \"cutting open the road and reaching '{target}'\".\n"
        "- Make the boss the presence blocking that road (its master, the leader of a pack, whatever brought "
        "on a collapse). The story should be that driving it off makes the road passable.\n"
        "- Make the client_statement the words of a local who longs for (or fears) the new road.\n"
        "- The danger level of this journey is {difficulty}. Place opponents to match it."
    ),
}
#: 書式の `{origin}` / `{target}` に入れる、名前が無いときの呼び名（言語コード → (出発地, 目的地)）。
ROAD_BRIEF_FALLBACKS = {"en": ("the starting point", "the destination")}


def road_brief(origin_name, target_name, difficulty, lang=None):
    """生成プロンプトの `area_description` に足す文（`307_` と同じ手口）。

    英語などのプロンプトの言語（`lang`。省けば `llm.prompt_language()`）では `ROAD_BRIEFS` の文で足す。
    """
    template = llm.for_language(ROAD_BRIEFS, lang)
    if template is not None:
        fallback = llm.for_language(ROAD_BRIEF_FALLBACKS, lang) or ("", "")
        return template.format(origin=shown_place(origin_name) if origin_name else fallback[0],
                               target=shown_place(target_name) if target_name else fallback[1],
                               difficulty=difficulty)
    origin = origin_name or "出発地"
    target = target_name or "目的地"
    return (
        "\n\n【この依頼の性質。最優先で反映すること】\n"
        "これは町で受ける雑事ではなく、**「{origin}」から「{target}」へ通じる"
        "新しい道を切り開く旅路そのもの**である。まだ誰も通ったことのない道である。\n"
        "- 舞台は2つの土地を繋ぐ未踏の道中（峠・古い地下道・森・湿地・廃道など）"
        "とすること。町の中を舞台にしてはならない。\n"
        "- area は、その道中を進んでいく一本道として設計すること。\n"
        "- quest_title は「{origin}」から「{target}」への道を拓くことが分かるもの"
        "とすること。\n"
        "- request_summary は「道を切り開いて『{target}』へ到達する」ことを"
        "目的として書くこと。\n"
        "- boss は、その道を塞いでいる存在（主・群れの長・崩落を招いた何か）"
        "とすること。討ち払えば道が通れるようになる、という筋にすること。\n"
        "- client_statement は、新しい道を望む（あるいは恐れる）土地の者の言葉"
        "とすること。\n"
        "- この道のりの危険度は {difficulty} である。それに見合う相手を配置すること。"
    ).format(origin=origin, target=target, difficulty=difficulty)


#: 控えの鍵の並び（`ordered_bucket`）。
BUCKET_KEYS = ("roads", "commissions", "pending")


def ordered_bucket(bucket):
    """控えを書く前に並びを固定する（`state/` の差分を読めるように）。

    3つの鍵は必ず置き、知らない鍵は捨てずに後ろへ回す（後半はローダの `state.ordered`）。
    """
    if not isinstance(bucket, dict):
        return {"roads": [], "commissions": [], "pending": None}
    return ordered(dict(bucket, roads=list(bucket.get("roads") or []),
                        commissions=list(bucket.get("commissions") or []),
                        pending=bucket.get("pending")), BUCKET_KEYS)


def describe_pending(record):
    if not isinstance(record, dict):
        return "none"
    return "{}:{}->{}".format(record.get("stage"), record.get("quest_id"),
                              record.get("target_name"))


# ================================================================ 本体
def apply(ctx):
    store = getattr(sys, STATE_STORE_ATTR, None)
    if not isinstance(store, dict):
        store = {
            "worlds": WorldStore(ctx, STATE_DIRNAME, order=ordered_bucket),
            "state": {
                "generating": False,
                # 自前のフェーズが動いている間の旗。押下はここが立っている間は無視する。
                # 押してから次のフレームで選択肢が差し替わるまでの間に同じボタンをもう一度
                # 押せてしまい、支払いが二重に起きた（実機。VERIFICATION.md §3.50）。
                "acting": False,
                "scan_warned": False,
                "unsized_noted": False,
            },
        }
        setattr(sys, STATE_STORE_ATTR, store)
    state = store["state"]

    log_path = ctx.out_path(LOG_BASENAME)
    write = ctx.logger(LOG_BASENAME)
    owner = ctx.mod_name or "road_opening"
    worlds = store["worlds"].rebind(ctx, write)
    screen = ui.Screen(ctx, write, tag="road opening", mark=MARK)
    save_soon = ui.saver(ctx, write, "road opening")

    # ------------------------------------------------------------ 控え
    def bucket_of(key):
        bucket = worlds.load(key)
        bucket.setdefault("roads", [])
        bucket.setdefault("pending", None)
        return bucket

    def roads_of(key):
        return [r for r in bucket_of(key).get("roads") or [] if isinstance(r, dict)]

    def pending_of(app, *stages):
        """いま有効な道中の控え。段階が合わなければ None。`moving` は期限を見る。"""
        if app is None:
            return None
        key = worlds.playthrough(app)
        bucket = bucket_of(key)
        record = bucket.get("pending")
        if not isinstance(record, dict):
            return None
        stale = time.time() - float(record.get("at") or 0) > PENDING_TTL
        if stale and record.get("stage") == "armed" \
                and str(ui.current_quest_id(app)) == str(record.get("quest_id")):
            stale = False       # ゲームがまだその依頼を進めている（ダンジョンの途中で長く中断した）
        if stale:
            write("pending: dropped a stale record ({})".format(describe_pending(record)))
            drop_pending(app, "stale record")      # 依頼概要に足した一文も消す
            return None
        if record.get("stage") == "moving" and \
                time.time() - float(record.get("moving_at") or 0) > MOVE_TIMEOUT:
            drop_pending(app, "the move did not finish in {:.0f}s".format(MOVE_TIMEOUT))
            return None
        if stages and record.get("stage") not in stages:
            return None
        return record

    def set_pending(app, record):
        key = worlds.playthrough(app)
        bucket_of(key)["pending"] = record
        worlds.save(key)

    def advance(app, stage, **fields):
        record = pending_of(app)
        if record is None:
            return None
        record["stage"] = stage
        record.update(fields)
        worlds.save(worlds.playthrough(app))
        return record

    def drop_pending(app, why, clear_note=True):
        """道中の紐付けを外す。依頼概要に足した一文も消す（`307_` と同じ理由）。"""
        key = worlds.playthrough(app)
        bucket = bucket_of(key)
        record = bucket.get("pending")
        if not isinstance(record, dict):
            return False
        if clear_note and record.get("quest_id"):
            removed = sum(strip_quest_value(app, str(record["quest_id"]), "request_summary", mark)
                          for mark in arrival_note_marks())
            if removed:
                write("note: removed the arrival line from quest {!r} ({} store(s))"
                      .format(record["quest_id"], removed))
        write("pending: dropped ({}) {}".format(why, describe_pending(record)))
        bucket["pending"] = None
        worlds.save(key)
        return True

    # ------------------------------------------------------------ 依頼の読み書き
    def strip_quest_value(app, quest_id, name, mark):
        written = 0
        for qstore in ui.quest_stores(app):
            target = qstore.get(quest_id)
            if target is None:
                continue
            current = ui.quest_value(target, name, "")
            if not isinstance(current, str) or mark not in current:
                continue
            trimmed = current[:current.rfind(mark)].rstrip()
            try:
                if isinstance(target, dict):
                    target[name] = trimmed
                else:
                    setattr(target, name, trimmed)
                written += 1
            except Exception:
                write("WARN note: cannot strip {} on {!r}".format(name, quest_id))
        return written

    def append_quest_value(app, quest_id, name, suffix, mark):
        written = 0
        for qstore in ui.quest_stores(app):
            target = qstore.get(quest_id)
            if target is None:
                continue
            current = ui.quest_value(target, name, "") or ""
            if not isinstance(current, str) or (mark and mark in current):
                continue
            try:
                if isinstance(target, dict):
                    target[name] = current + suffix
                else:
                    setattr(target, name, current + suffix)
                written += 1
            except Exception:
                write("WARN note: cannot append to {} on {!r}".format(name, quest_id))
        return written

    def write_difficulty(app, quest_id, difficulty, when):
        """選んだ難易度を両方の格納先へ書く（`307_` と同じ。受注の時点でもう一度書く）。"""
        written = ui.set_quest_value(
            app, str(quest_id), QUEST_DIFFICULTY_KEY, int(difficulty),
            on_error=lambda msg: write("WARN difficulty: " + msg))
        write("{}: difficulty {} written to {} store(s) for quest {!r}".format(
            when, difficulty, written, quest_id))
        return written

    def note_arrival(app, quest_id, origin_name, target_name):
        note, mark = arrival_note()
        # 日本語の一文には控えの名前をそのまま入れる（前の版と同じ）。ほかの言語は既定の呼び名だけ訳す（`307_` と同じ）
        if mark != ARRIVAL_NOTE_MARK:
            origin_name, target_name = shown_place(origin_name), shown_place(target_name)
        written = append_quest_value(
            app, str(quest_id), "request_summary",
            note.format(origin=origin_name, target=target_name), mark)
        if written:
            write("note: added the arrival line to request_summary ({} store(s))"
                  .format(written))
        return written

    # ------------------------------------------------------------ 土地の読み
    def area_name(area, fallback):
        """土地の名前。切らずに返す（ローダの `ui.area_name`。ここで渡すのは土地そのもの）。"""
        return ui.area_name(None, area, fallback, limit=None)

    def shown_area(area):
        """画面に出す行き先の名前（名前が無ければ既定の呼び名を画面の言語で）。"""
        return shown_place(area_name(area, TARGET_FALLBACK))

    def difficulties_of(app, area):
        """その土地の依頼の難易度の一覧。ゲーム自身の関数に聞く（`133_` と同じ）。"""
        world = getattr(app, "world", None)
        functions = sys.modules.get("scripts.functions")
        fn = getattr(functions, "get_quest_difficulties", None) if functions else None
        if fn is not None:
            try:
                return [v for v in (fn(area, world) or []) if frames.is_number(v)]
            except Exception as exc:
                write("WARN get_quest_difficulties failed on {!r}: {}: {}".format(
                    area_name(area, "?"), type(exc).__name__, exc))
        elif not state["scan_warned"]:
            state["scan_warned"] = True
            write("WARN scripts.functions.get_quest_difficulties not found; "
                  "scanning world.quests instead")
        quests = getattr(world, "quests", None)
        found = []
        if isinstance(quests, dict):
            wanted = ui.area_id_of(area)
            for quest in quests.values():
                owner = ui.quest_value(quest, QUEST_AREA_KEY, None)
                if owner is not None and str(owner) == wanted:
                    value = ui.quest_value(quest, QUEST_DIFFICULTY_KEY, None)
                    if frames.is_number(value):
                        found.append(value)
        return found

    def level_of(app, area):
        """その土地の適正（依頼の難易度の平均）。依頼が無ければ None（未訪問の街）。"""
        values = difficulties_of(app, area)
        if not values:
            return None
        return max(MIN_DIFFICULTY, int(round(sum(values) / float(len(values)))))

    def candidates_of(app, origin):
        """まだ繋がっていない街の一覧 `[(area, hops), ...]`。id の順。"""
        areas = ui.world_areas(app)
        origin_id = ui.area_id_of(origin)
        sizes = parse_sizes(TOWN_SIZES)
        graph = build_graph(areas)
        linked = graph.get(origin_id, set())
        found = []
        unsized = []
        for area_id in sorted(areas, key=ui.id_sort_key):
            area = areas[area_id]
            aid = str(area_id)
            if aid == origin_id or aid in linked:
                continue
            size = size_of(app, area, aid)
            if size is None:
                unsized.append(aid)
                continue
            if size not in sizes:
                continue
            hops = hops_between(graph, origin_id, aid)
            found.append((area, hops))
        if unsized and not state["unsized_noted"]:
            # 種類が読めない土地は候補にしない。黙って抜けず、一度だけ残す。
            state["unsized_noted"] = True
            write("WARN size: cannot read the size of area(s) {}; they cannot be "
                  "candidates (looked at Area.size, save_data_dict, world_dict)".format(unsized))
        return found

    def offer_of(app, origin, target, hops):
        """候補1つぶんの金額と難易度。孤立した街は `ISOLATED_HOPS` を使う。"""
        isolated = hops is None
        used = int(ISOLATED_HOPS) if isolated else int(hops)
        origin_level = level_of(app, origin)
        target_level = level_of(app, target)
        # 抜き出しの難易度（`between`）は乱数なので、同じ日の同じ道は1回だけ引いて使い回す
        # （一覧・手段の画面・受注で毎回引くと、「難易度 9」の道を選ぶとボタンは 21、依頼は 27 になった）
        rolls = state.setdefault("difficulty_rolls", {})
        roll_key = (worlds.playthrough(app), ui.area_id_of(origin), ui.area_id_of(target),
                    origin_level, target_level, used, ui.game_day(app),
                    DIFFICULTY_MODE, DIFFICULTY_PER_HOP, DIFFICULTY_OFFSET, MIN_DIFFICULTY)
        difficulty = rolls.get(roll_key)
        if difficulty is None:
            if len(rolls) > 256:
                rolls.clear()
            difficulty = rolls[roll_key] = difficulty_for(origin_level, target_level, used)
        return {
            "hops": used,
            "isolated": isolated,
            "price": price_for(used),
            "difficulty": difficulty,
            "origin_level": origin_level,
            "target_level": target_level,
        }

    # ------------------------------------------------------------ 接続の反映
    def apply_roads(world, key, why):
        """控えの道を実行中の `Area.connections` へ当てる。足した辺の数を返す。"""
        areas = ui.areas_of_world(world)
        if not areas:
            return 0
        added = 0
        missing = []
        for road in roads_of(key):
            a, b = str(road.get("from", "")), str(road.get("to", ""))
            side_a, side_b = areas.get(a), areas.get(b)
            if side_a is None or side_b is None:
                missing.append((a, b))
                continue
            added += int(add_connection(side_a, b)) + int(add_connection(side_b, a))
        if missing:
            write("WARN {}: {} road(s) point at areas this world does not have: {}"
                  .format(why, len(missing), missing))
        if added:
            write("{}: applied {} edge(s) from {} road(s) to world {!r}".format(
                why, added, len(roads_of(key)), key))
        return added

    def achievements_note(app, area, text):
        """`area_history.achievements` に1件足す。記録が無い（未訪問の）街には作らない。"""
        record = ui.area_record(getattr(app, "player", None), ui.area_id_of(area))
        if not isinstance(record, dict):
            return False
        items = record.get("achievements")
        if not isinstance(items, list):
            return False
        if text in items:
            return False
        items.append(text)
        return True

    def open_road(app, origin, target, via, extra, idle=False):
        """道を開く。両側の接続・控え・1行・功績。

        `idle=True` は日数送りの最中（移動・宿泊）に期日が来た委託。
        流れているテキストに割り込まず、手が空いてから1行出す（待ちきれなくても出す）。
        """
        key = worlds.playthrough(app)
        origin_id, target_id = ui.area_id_of(origin), ui.area_id_of(target)
        origin_name = area_name(origin, ORIGIN_FALLBACK)
        target_name = area_name(target, TARGET_FALLBACK)
        added = int(add_connection(origin, target_id)) + int(add_connection(target, origin_id))
        bucket = bucket_of(key)
        already = any(str(r.get("from")) == origin_id and str(r.get("to")) == target_id
                      or str(r.get("from")) == target_id and str(r.get("to")) == origin_id
                      for r in roads_of(key))
        if not already:
            record = {"from": origin_id, "to": target_id,
                      "from_name": origin_name, "to_name": target_name,
                      "via": via, "day": ui.game_day(app),
                      "at": datetime.datetime.now().isoformat(timespec="seconds")}
            record.update(extra or {})
            bucket["roads"].append(record)
        worlds.save(key)
        write("opened: {!r}({}) <-> {!r}({}) via {} edges+{} recorded={} {}".format(
            origin_name, origin_id, target_name, target_id, via, added, not already,
            extra))
        if OPEN_TEXT:
            line = fmt(setting_text(OPEN_TEXT, DEFAULT_OPEN_TEXT), a=shown_place(origin_name),
                       b=shown_place(target_name))
            if idle:
                screen.when_idle(app, lambda: screen.say(app, line),
                                 proceed_on_timeout=True, tag="open announce")
            else:
                screen.say(app, line)
        if via in ("pay", "commission") and ACHIEVEMENT_TEXT:
            text = fmt(prompt_text(ACHIEVEMENT_TEXT, DEFAULT_ACHIEVEMENT_TEXT), a=origin_name, b=target_name)
            wrote = [ui.area_id_of(a) for a in (origin, target)
                     if achievements_note(app, a, text)]
            write("achievement: written to area_history of {}".format(wrote or "nobody"))
        return added

    # ------------------------------------------------------------ 画面
    def settle(app, then):
        screen.when_idle(app, then, settle=SETTLE, proceed_on_timeout=True, tag="settle")

    def show_candidates(app):
        """候補の画面を開く（窓口 `choices` の MOD だけの画面。ボタンは `candidates_screen` が組む）。"""
        origin = ui.current_area(app)
        if origin is None:
            write("search: no current area")
            return
        found = candidates_of(app, origin)
        if not found:
            screen.say(app, t(NO_CANDIDATE_TEXT))
            choices.repaint(app)
            return
        for area, hops in found:
            offer = offer_of(app, origin, area, hops)
            write("candidate: {!r}({}) hops={}{} price={} difficulty={} "
                  "(levels origin={} target={})".format(
                      area_name(area, "?"), ui.area_id_of(area), offer["hops"],
                      " isolated" if offer["isolated"] else "", offer["price"],
                      offer["difficulty"], offer["origin_level"], offer["target_level"]))
        choices.open_screen(app, state["owner"], CANDIDATES_SCREEN)

    def back_choice():
        """「やめる」。ゲームの無害なボタンの写しで、押下はゲームへ流す（素の画面へ戻る）。"""
        label = i18n.game(BACK_LABEL)
        back = screen.button(label)
        return choices.Choice(label, base=back) if back is not None else None

    def candidates_screen(app, _view, _data):
        """候補のボタン（組み直しのたびに、いまの街から組む）。候補が無ければ閉じる（None）。"""
        origin = ui.current_area(app)
        found = candidates_of(app, origin) if origin is not None else []
        if not found:
            return None
        out = []
        for area, hops in found:
            offer = offer_of(app, origin, area, hops)
            label = fmt(setting_text(CANDIDATE_LABEL, DEFAULT_CANDIDATE_LABEL), name=area_name(area, "?"),
                        price=ui.money(offer["price"]), difficulty=offer["difficulty"],
                        hops=offer["hops"])
            target_id = ui.area_id_of(area)
            out.append(choices.Choice(label, marks={MARK: "pick", TARGET_KEY: target_id},
                                      on_press=_press("pick", target_id, label)))
        back = back_choice()
        if back is not None:
            out.append(back)
        return out

    def show_means(app, target_id):
        """手段の画面を開く（委託・切り拓く・やめる。ボタンは `means_screen` が組む）。"""
        origin = ui.current_area(app)
        target = ui.world_areas(app).get(str(target_id))
        if origin is None or target is None:
            screen.say(app, t(NO_ROAD_TEXT))
            return
        waiting = commission_of(worlds.playthrough(app), ui.area_id_of(origin), target_id)
        if waiting is not None:
            # 候補には残す（選べば開通までの日数が分かる）。払うのも切り拓くのも断る。
            refuse_commissioned(app, target, waiting, "means")
            return
        offer = means_offer(app, origin, target, target_id)
        write("means: {!r} price={} difficulty={} hops={}".format(
            area_name(target, "?"), offer["price"], offer["difficulty"], offer["hops"]))
        choices.open_screen(app, state["owner"], MEANS_SCREEN, {"target": str(target_id)})

    def means_offer(app, origin, target, target_id):
        graph = build_graph(ui.world_areas(app))
        return offer_of(app, origin, target, hops_between(graph, ui.area_id_of(origin),
                                                          str(target_id)))

    def means_screen(app, _view, data):
        """手段のボタン。選んだ行き先は画面の控え（`data`）に持つ（ロードの後も同じ行き先の画面に戻る）。"""
        target_id = str((data or {}).get("target") or "")
        origin = ui.current_area(app)
        target = ui.world_areas(app).get(target_id)
        if origin is None or target is None:
            return None
        offer = means_offer(app, origin, target, target_id)
        days = max(0, int(PAY_DAYS))
        pay_template = setting_text(PAY_LABEL, DEFAULT_PAY_LABEL) if days > 0 else t(PAY_LABEL_NOW)
        pay_label = fmt(pay_template, price=ui.money(offer["price"]), days=days)
        dungeon_label = fmt(setting_text(DUNGEON_LABEL, DEFAULT_DUNGEON_LABEL),
                            difficulty=offer["difficulty"])
        out = [choices.Choice(pay_label, marks={MARK: "pay", TARGET_KEY: target_id},
                              on_press=_press("pay", target_id, pay_label)),
               choices.Choice(dungeon_label, marks={MARK: "dungeon", TARGET_KEY: target_id},
                              on_press=_press("dungeon", target_id, dungeon_label))]
        back = back_choice()
        if back is not None:
            out.append(back)
        return out

    def reopen_move_list(app):
        """素の「他の土地へ行く」を開き直す（開いた道が並んでいるのを見せる）。

        手段の画面は先に閉じる（委託の後は一覧の形が変わらず、窓口の見張りでは閉じないため）。
        """
        choices.close_screen(app, state["owner"], repaint_now=False)
        display_cls = ui.cls_of("DisplayAreaMoveChoice")
        if display_cls is None:
            choices.repaint(app)
            return
        try:
            manager = display_cls(app)
        except Exception:
            ctx.log_exc("road opening: cannot build DisplayAreaMoveChoice")
            return
        screen.start_phase(app, manager, i18n.game(MOVE_LIST_LABEL))

    # ------------------------------------------------------------ お金で開く
    def pay_road(app, target_id):
        origin = ui.current_area(app)
        target = ui.world_areas(app).get(str(target_id))
        if origin is None or target is None:
            screen.say(app, t(NO_ROAD_TEXT))
            return
        offer = means_offer(app, origin, target, target_id)
        price = offer["price"]
        waiting = commission_of(worlds.playthrough(app), ui.area_id_of(origin), target_id)
        if waiting is not None:
            refuse_commissioned(app, target, waiting, "pay")
            return
        road = dungeon_of(app, ui.area_id_of(origin), target_id)
        if road is not None:
            # 道中の依頼が出ている道に委託を重ねると、踏破で開いた後に期日でもう一度開通し、
            # 代金が何も生まない。受注前（offered）も掲示板から受けられるので断る。
            write("pay: {!r} has a road quest {!r} ({}); not charging".format(
                area_name(target, "?"), road.get("quest_id"), road.get("stage")))
            screen.say(app, t(ALREADY_DUNGEON_TEXT, target=shown_area(target)))
            settle(app, lambda: reopen_move_list(app))
            return
        if str(target_id) in connections_of(origin):
            # 二重押しの2発目（旗をすり抜けた場合）や、開いた直後の古い画面からの押下。
            # **支払わない。** 開いた道は一度きり。
            write("pay: {!r} is already linked to {!r}; not charging".format(
                area_name(target, "?"), area_name(origin, "?")))
            screen.say(app, t(ALREADY_TEXT, target=shown_area(target)))
            settle(app, lambda: reopen_move_list(app))
            return
        gold = ui.gold_of(app)
        if gold is None:
            write("pay: cannot read the player's gold; refusing")
            screen.say(app, t(NO_ROAD_TEXT))
            return
        if gold < price:
            write("pay: refused; price {} > gold {}".format(price, gold))
            screen.say(app, t(NO_GOLD_TEXT, price=ui.money(price), gold=ui.money(gold)))
            settle(app, lambda: show_means(app, target_id))
            return
        after = ui.add_gold(app, -price,
                            on_error=lambda msg: write("WARN pay: " + msg))
        if after is None:
            screen.say(app, t(NO_ROAD_TEXT))
            return
        write("pay: {} -> {} (price {})".format(gold, after, price))
        days = max(0, int(PAY_DAYS))
        today = ui.game_day(app) if days > 0 else None
        if days > 0 and today is None:
            write("WARN pay: cannot read the game day; opening the road now instead of "
                  "in {} day(s)".format(days))
        if days <= 0 or today is None:
            screen.say(app, t(PAID_TEXT, price=ui.money(price), target=shown_area(target)))
            open_road(app, origin, target, "pay", {"price": price, "hops": offer["hops"]})
        else:
            key = worlds.playthrough(app)
            bucket = bucket_of(key)
            bucket.setdefault("commissions", []).append({
                "from": ui.area_id_of(origin), "to": str(target_id),
                "from_name": area_name(origin, ORIGIN_FALLBACK),
                "to_name": area_name(target, TARGET_FALLBACK),
                "price": price, "hops": offer["hops"],
                "paid_day": today, "due_day": today + days,
                "at": datetime.datetime.now().isoformat(timespec="seconds"),
            })
            worlds.save(key)
            write("commissioned: {!r} <-> {!r} due day {} (today {} + {})".format(
                area_name(origin, "?"), area_name(target, "?"), today + days, today, days))
            if COMMISSION_TEXT:
                screen.say(app, fmt(setting_text(COMMISSION_TEXT, DEFAULT_COMMISSION_TEXT),
                                    price=ui.money(price), target=shown_area(target), days=days))
        # 道と委託の控えはその場でファイルになるが、払った額がセーブに入るのは次の保存のとき。
        # 保存しないまま落ちると道だけがタダで残るので、ゲーム自身の保存を少し後に1回呼ぶ。
        save_soon(app, "pay")
        refresh_status(app)
        settle(app, lambda: reopen_move_list(app))

    def commission_of(key, origin_id, target_id):
        """その2つの街の間で期日待ちの委託。無ければ None。"""
        ends = {str(origin_id), str(target_id)}
        for item in bucket_of(key).get("commissions") or []:
            if isinstance(item, dict) and {str(item.get("from")), str(item.get("to"))} == ends:
                return item
        return None

    def refuse_commissioned(app, target, waiting, why):
        """期日待ちの委託がある道を断り、行き先の一覧へ戻す。

        二度払いのほか、委託中に自ら切り拓くのも断る。踏破で開いても委託の行は残り、
        期日にもう一度開通して代金が何も生まないため。
        """
        today = ui.game_day(app)
        left = max(0, int(waiting.get("due_day", 0)) - int(today)) if today is not None else "?"
        write("{}: {!r} is already commissioned (due day {}); refusing".format(
            why, area_name(target, "?"), waiting.get("due_day")))
        screen.say(app, t(ALREADY_COMMISSIONED_TEXT, target=shown_area(target), days=left))
        settle(app, lambda: reopen_move_list(app))

    def dungeon_of(app, origin_id, target_id):
        """その2つの街の間の道中の控え（受注前と受注後）。無ければ None。"""
        record = pending_of(app, "offered", "armed")
        if record is None:
            return None
        ends = {str(origin_id), str(target_id)}
        if {str(record.get("origin_id")), str(record.get("target_id"))} != ends:
            return None
        return record

    def check_commissions(app, why):
        """期日が来た委託を開く。開いた数を返す。日数が進んだとき・画面が組み直されたときに呼ぶ。"""
        if app is None:
            return 0
        key = worlds.playthrough(app)
        bucket = bucket_of(key)
        items = [c for c in bucket.get("commissions") or [] if isinstance(c, dict)]
        if not items:
            return 0
        today = ui.game_day(app)
        if today is None:
            return 0
        areas = ui.world_areas(app)
        keep = []
        opened = 0
        for item in items:
            try:
                due = int(item.get("due_day"))
            except (TypeError, ValueError):
                write("WARN commission without a due day dropped: {!r}".format(item))
                continue
            if due > today:
                keep.append(item)
                continue
            origin = areas.get(str(item.get("from")))
            target = areas.get(str(item.get("to")))
            if origin is None or target is None:
                write("WARN {}: commission {!r}->{!r} points at areas this world does not "
                      "have; dropped".format(why, item.get("from"), item.get("to")))
                continue
            write("{}: commission due (day {} >= {}); opening {!r} <-> {!r}".format(
                why, today, due, item.get("from_name"), item.get("to_name")))
            open_road(app, origin, target, "commission",
                      {"price": item.get("price"), "hops": item.get("hops"),
                       "paid_day": item.get("paid_day")}, idle=True)
            opened += 1
        if len(keep) != len(items):
            bucket["commissions"] = keep
            worlds.save(key)
        return opened

    def refresh_status(app):
        """所持金の表示を今の値に合わせる（ローダの `ui.refresh_status`。次のフレームで塗る）。"""
        ui.refresh_status(app, later=True)

    # ------------------------------------------------------------ ダンジョン踏破
    def stamina_refusal(app):
        percent = max(0, min(100, int(STAMINA_MIN_PERCENT)))
        if percent <= 0:
            return None
        player = getattr(app, "player", None)
        value = getattr(player, "physical_integrity", None)
        limit = getattr(player, "max_physical_integrity", None)
        if not frames.is_number(limit) or limit <= 0:
            limit = getattr(player, "original_max_physical_integrity", None)
        if not frames.is_number(value) or not frames.is_number(limit) or limit <= 0:
            write("WARN stamina: cannot read physical_integrity; letting the road through")
            return None
        if value * 100 >= limit * percent:
            return None
        return t(REFUSE_DETAIL, value=int(value), limit=int(limit))

    def start_dungeon(app, target_id):
        if state["generating"]:
            screen.say(app, t(BUSY_TEXT))
            return
        origin = ui.current_area(app)
        target = ui.world_areas(app).get(str(target_id))
        if origin is None or target is None:
            screen.say(app, t(NO_ROAD_TEXT))
            return
        waiting = commission_of(worlds.playthrough(app), ui.area_id_of(origin), target_id)
        if waiting is not None:
            # 手段の画面は委託中なら開かないので、ここに来るのは支払う前の古い画面からの押下。
            refuse_commissioned(app, target, waiting, "dungeon")
            return
        refusal = stamina_refusal(app)
        if refusal is not None:
            write("refused: not enough stamina {}".format(refusal))
            screen.say(app, t(REFUSE_TEXT))
            screen.say(app, refusal)
            settle(app, lambda: show_means(app, target_id))
            return
        offer = means_offer(app, origin, target, target_id)
        origin_name = area_name(origin, ORIGIN_FALLBACK)
        target_name = area_name(target, TARGET_FALLBACK)
        difficulty = offer["difficulty"]
        write("=" * 78)
        write("dungeon: {!r}({}) -> {!r}({}) hops={} difficulty={} (mode={} per_hop={} "
              "offset={} levels origin={} target={})".format(
                  origin_name, ui.area_id_of(origin), target_name, str(target_id),
                  offer["hops"], difficulty, DIFFICULTY_MODE, DIFFICULTY_PER_HOP,
                  DIFFICULTY_OFFSET, offer["origin_level"], offer["target_level"]))

        quest_id, quest = generate(app, origin_name, target_name, difficulty)
        if quest_id is None:
            return
        if pending_of(app) is not None:
            drop_pending(app, "replaced by a new road")
        set_pending(app, {
            "stage": "offered",
            "quest_id": str(quest_id),
            "origin_id": ui.area_id_of(origin),
            "origin_name": origin_name,
            "target_id": str(target_id),
            "target_name": target_name,
            "difficulty": difficulty,
            "hops": offer["hops"],
            "at": time.time(),
            "days_spent": 0,
            "moving_at": 0.0,
        })
        title = ui.quest_value(quest, "quest_title", "") or ""
        screen.busy_off(app, restore=False)
        settle(app, lambda: open_acceptance(app, quest_id, title, target_name, difficulty))

    def generate(app, origin_name, target_name, difficulty):
        """ゲーム自身の生成経路を、道の性質を添えて呼ぶ。`(id, quest)`。ここで最後までやりきる。"""
        display_cls = ui.cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("dungeon: DisplayQuestChoice not found")
            screen.say(app, t(NO_ROAD_TEXT))
            return None, None
        state["generating"] = True
        # 生成に道の性質と選んだ難易度を渡す（ローダの窓口。1回で使い切る。TECH.md §3.3.30）。
        quest_generation.offer(owner, ctx, brief=road_brief(origin_name, target_name, difficulty),
                               difficulty=difficulty, after=generated, tag="inject", write=write)
        screen.busy_on(app)
        screen.say(app, t(LOOKING_TEXT, target=shown_place(target_name)))
        started = time.monotonic()
        before = set(ui.quest_ids(app))
        try:
            display_cls(app).generate_random_quest()
        except Exception:
            ctx.log_exc("road opening: generate_random_quest failed")
            state["generating"] = False
            quest_generation.cancel(owner)
            screen.busy_off(app)
            settle(app, lambda: screen.say(app, t(NO_QUEST_TEXT)))
            return None, None
        added = sorted(set(ui.quest_ids(app)) - before, key=ui.id_sort_key)
        state["generating"] = False
        quest_generation.cancel(owner)
        write("dungeon: took {:.1f}s; new quest ids={}".format(
            time.monotonic() - started, added))
        if not added:
            screen.busy_off(app)
            settle(app, lambda: screen.say(app, t(NO_QUEST_TEXT)))
            return None, None
        quest_id = added[-1]
        write_difficulty(app, quest_id, difficulty, "generated")
        note_arrival(app, quest_id, origin_name, target_name)
        return quest_id, ui.quest_of(app, quest_id)

    def open_acceptance(app, quest_id, title, target_name, difficulty):
        choices.close_screen(app, state["owner"], repaint_now=False)   # 手段の画面を閉じて受注へ
        shown_target = shown_place(target_name)
        screen.say(app, t(FOUND_TEXT, title=title or t(NAMELESS_ROAD), target=shown_target))
        screen.say(app, t(DANGER_TEXT, difficulty=difficulty, target=shown_target))
        choice_cls = ui.cls_of("QuestChoiceManager")
        if choice_cls is not None:
            try:
                manager = choice_cls(app, QUEST_TYPE, str(quest_id))
            except Exception:
                ctx.log_exc("road opening: QuestChoiceManager({!r}, {!r}) failed".format(
                    QUEST_TYPE, quest_id))
                manager = None
            if manager is not None:
                write("acceptance: process_choice(QuestChoiceManager, {!r})".format(quest_id))
                screen.start_phase(app, manager, title or setting_text(SEARCH_LABEL, DEFAULT_SEARCH_LABEL))
                return
        display_cls = ui.cls_of("DisplayQuestChoice")
        if display_cls is None:
            write("acceptance: no way to open the quest; it is still listed")
            return
        write("acceptance: falling back to the quest board")
        screen.start_phase(app, display_cls(app), i18n.game(BOARD_LABEL))

    def observe_quest(app):
        """ゲームが道中のクエストを進めているなら控えを本決まりにする（`307_` と同じ）。"""
        record = pending_of(app, "offered")
        if record is None:
            return False
        quest = getattr(app, "current_quest_data", None)
        current = quest.get("id") if isinstance(quest, dict) else getattr(quest, "id", None)
        if current is None or str(current) != record.get("quest_id"):
            return False
        advance(app, "armed", at=time.time())
        write("armed: the game is running quest {!r}; the road to {!r} waits at the end"
              .format(record.get("quest_id"), record.get("target_name")))
        return True

    def arrived_check(app):
        record = pending_of(app, "moving")
        if record is None:
            return False
        if ui.area_id_of(ui.current_area(app)) != record.get("target_id"):
            return False
        write("arrived: {!r} reached; the move took {} day(s) (set to {})".format(
            record.get("target_name"), record.get("days_spent"), ARRIVAL_DAYS))
        if not record.get("days_noted") and not record.get("days_spent"):
            write("WARN arrived: elapse_days was never seen; "
                  "the {}-day setting did not apply to this build".format(ARRIVAL_DAYS))
        drop_pending(app, "arrived", clear_note=False)
        return True

    def in_settlement(buttons):
        if not isinstance(buttons, (list, tuple)):
            return False
        return any(ui.spec_cls_name(entry) in SETTLEMENT_MARKS for entry in buttons)

    def depart(app):
        """開いた道を通って対象の街へ。実測の `mode` で組み、組めなければ確認画面へ落とす。"""
        record = pending_of(app, "ready")
        if record is None:
            return
        target_id = str(record.get("target_id"))
        target_name = shown_place(record.get("target_name") or DESTINATION_FALLBACK)
        cls = ui.cls_of("AreaMoveManager")
        manager = None
        if cls is not None:
            try:
                manager = cls(app, target_id, WALK_MODE)
            except Exception:
                ctx.log_exc("road opening: AreaMoveManager({!r}, {!r}) failed".format(
                    target_id, WALK_MODE))
        if manager is None:
            confirm_cls = ui.cls_of(TOWN_CLS)
            if confirm_cls is None:
                write("arrive: neither AreaMoveManager nor {} is available; "
                      "the road is open, travel by the normal list".format(TOWN_CLS))
                drop_pending(app, "no way to move", clear_note=False)
                return
            write("arrive: falling back to the confirmation screen for {!r}".format(
                target_name))
            drop_pending(app, "handed over to the confirmation screen", clear_note=False)
            try:
                settle(app, lambda: screen.start_phase(app, confirm_cls(app, target_id),
                                                       target_name))
            except Exception:
                ctx.log_exc("road opening: cannot open the confirmation screen")
            return
        advance(app, "moving", moving_at=time.time())
        screen.say(app, t(ARRIVE_TEXT, target=target_name))
        write("arrive: process_choice(AreaMoveManager, {!r}, {!r})".format(
            target_id, WALK_MODE))
        screen.start_phase(app, manager, target_name)
        arrived_check(app)

    # ------------------------------------------------------------ 押下の処理
    # 押下はローダの `screen.run_phase` が使い捨てのフェーズに包んで `process_choice` へ流す
    # （`PhaseSpec` に載せない注意もそちら）。`acting` は処理の間だけ立つ連打よけの旗。
    def run_action(app, action, target_id):
        if action == "search":
            show_candidates(app)
        elif action == "pick":
            show_means(app, target_id)
        elif action == "pay":
            pay_road(app, target_id)
        elif action == "dungeon":
            start_dungeon(app, target_id)
        else:
            write("WARN unknown action {!r}".format(action))

    # ================================================================ フック
    @ctx.wrap("__main__:DisplayAreaMoveChoice.update_button_display", required=False)
    def move_choice_buttons(orig, self, *args, **kwargs):
        """行き先が並ぶ前に開いた道を当て直す。ボタンは窓口 `choices` の `offer` が組む（`move_list_offer`）。"""
        app = getattr(self, "app", None) or ui.find_app()
        try:
            if app is not None:
                apply_roads(getattr(app, "world", None), worlds.playthrough(app), "list")
                state["move_list"] = True
        except Exception:
            ctx.log_exc("road opening: cannot re-apply the roads before the list")
        return orig(self, *args, **kwargs)

    def is_move_list(buttons):
        """「他の土地へ行く」の一覧か。行き先（`AreaMoveCofirmation`）とゲームの「やめる」だけの画面。

        行き先が1つも無い一覧は形で見分けられないので、一覧を組んだ印（`move_list`）も見る（押せば降りる）。
        """
        towns = [entry for entry in buttons if ui.spec_cls_name(entry) == TOWN_CLS]
        rest = [entry for entry in buttons if ui.spec_cls_name(entry) != TOWN_CLS]
        if any(ui.spec_cls_name(entry) != ui.SAFE_CLS for entry in rest):
            return False
        return bool(towns) or bool(state.get("move_list"))

    def move_list_offer(app, view):
        """一覧に「新たな道を探す」を「やめる」の手前に出す（窓口 `choices` の `offer`）。

        ゲームが `connections` を別の場所（骨格の辞書）から読んでいて開いた道が
        並ばなかったときは、同じ形（`AreaMoveCofirmation` + `[target_area_id]`）の
        ボタンの写しをこちらで出し（押下はゲームへ流す）、WARN を残す（VERIFICATION.md §3.50）。
        """
        buttons = view.buttons
        if not buttons or not is_move_list(buttons):
            return None
        origin = ui.current_area(app)
        if origin is None:
            return None
        origin_id = ui.area_id_of(origin)
        areas = ui.world_areas(app)
        listed = {str((ui.spec_args(entry) or [None])[0]) for entry in buttons
                  if ui.spec_cls_name(entry) == TOWN_CLS and ui.spec_args(entry)}
        out = []
        for road in roads_of(worlds.playthrough(app)):
            ends = {str(road.get("from")), str(road.get("to"))}
            if origin_id not in ends:
                continue
            other = (ends - {origin_id}).pop() if len(ends) == 2 else None
            if other is None or other in listed or other not in areas:
                continue
            entry = screen.button(area_name(areas[other], other), cls_name=TOWN_CLS, args=[other])
            if entry is None:
                break
            out.append(choices.Choice(entry["text"], base=entry, place=choices.before(ui.SAFE_CLS)))
            listed.add(other)
            write("WARN list: the game did not list the opened road to {!r}; "
                  "added the button myself (the game reads connections from "
                  "somewhere other than Area.connections)".format(other))
        if not candidates_of(app, origin):
            if state.get("no_candidates") != origin_id:
                state["no_candidates"] = origin_id
                write("list: no unlinked town from {!r}; not adding {!r}".format(
                    area_name(origin, origin_id), SEARCH_LABEL))
            return out
        state["no_candidates"] = None
        search_label = setting_text(SEARCH_LABEL, DEFAULT_SEARCH_LABEL)
        out.append(choices.Choice(search_label, place=choices.before(ui.SAFE_CLS), marks={MARK: "search"},
                                  on_press=_press("search", None, search_label)))
        return out

    def look_at_press(_app, _entry, _index):
        """どのボタンが押されても、一覧を組んだ印は降ろす（窓口の `intercept`。押下は握らない）。"""
        state["move_list"] = False
        return False

    def _press(action, target_id, text):
        """自前のボタンの押下（窓口がボタンに持たせる処理）。ゲームと同じ経路（`process_choice`）で動かす。"""
        def on_press(app):
            if state["acting"] or state["generating"]:
                # 前の押下がまだ動いている。連打の2発目は捨てる（支払いの二重を防ぐ）。
                write("ignored {!r}: the previous press is still running".format(text))
                return None
            write("pressed {!r} ({} target={})".format(text, action, target_id))
            screen.run_phase(app, text, run_action, action, target_id, label=action,
                             acting=(state, "acting"))
            return None
        return on_press

    def world_loaded(call):
        """セーブを読み込んだ直後、開いた道をこの世界へ当て直す（`318_` / `321_` と同型）。

        例外は窓口 `loads` が記録する（TECH.md §3.3.21）。
        """
        self, save_data_dict, app = call.obj, call.save_data, call.app
        key = worlds.playthrough(app, save_data_dict)
        if key and key != UNKNOWN_WORLD:
            worlds.forget(key)
            apply_roads(self, key, "load")

    loads.on(owner, ctx, (loads.WORLD,), after=world_loaded, write=write)

    def refresh_choice_buttons(self, _buttons):
        """集落の選択肢に戻ったら、待っている移動を起こす（保険の経路。`307_` と同じ）。

        例外は窓口 `choices` が記録する。
        """
        observe_quest(self)
        arrived_check(self)
        check_commissions(self, "refresh")
        record = pending_of(self, "ready")
        if record is not None and in_settlement(getattr(self, "buttons", None)):
            advance(self, "arriving")
            write("arrive: back in a settlement; leaving for {!r}".format(
                record.get("target_name")))

            def go():
                current = pending_of(self)
                if current is not None and current.get("stage") == "arriving":
                    advance(self, "ready")
                depart(self)

            screen.when_idle(self, go, settle=SETTLE, proceed_on_timeout=True,
                             tag="arrive")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14 の宣言型の口）に預ける。
    # 一覧の「新たな道を探す」は `offer`、候補と手段は MOD だけの画面。集落に戻ったときの移動の起こし直しは `refresh`
    state["owner"] = choices.provide(
        ctx, screen, refresh=refresh_choice_buttons, offer=move_list_offer, intercept=look_at_press,
        screens={CANDIDATES_SCREEN: candidates_screen, MEANS_SCREEN: means_screen},
        labels=lambda app: our_label_prefixes())

    @ctx.wrap("__main__:QuestStartManager.__init__", required=False, safe=True)
    def quest_start(orig, self, *args, **kwargs):
        """道中のクエストが始まったら控えを本決まりにし、難易度と一文を書き直す。"""
        try:
            # (app, quest_type, quest_id)。受け取った形のまま元の関数へ渡す。
            app = frames.arg(args, kwargs, "app", 0)
            quest_id = frames.arg(args, kwargs, "quest_id", 2)
            record = pending_of(app, "offered", "armed")
            if record is not None:
                if str(quest_id) == record.get("quest_id"):
                    advance(app, "armed", at=time.time())
                    write("armed: quest {!r} started; the road to {!r} waits at the end"
                          .format(quest_id, record.get("target_name")))
                    if isinstance(record.get("difficulty"), int):
                        write_difficulty(app, quest_id, record["difficulty"], "armed")
                    note_arrival(app, quest_id, record.get("origin_name"),
                                 record.get("target_name"))
                else:
                    drop_pending(app, "another quest started ({})".format(quest_id))
        except Exception:
            ctx.log_exc("road opening: cannot arm the road")
        return orig(self, *args, **kwargs)

    def quest_end_after(call):
        """踏破。道を開き、帰還処理が済んだその場で移動する（ローダの窓口 `quest_ends`）。"""
        app, ended = call.app, call.quest_id
        record = pending_of(app, "offered", "armed")
        if record is not None and (ended == record.get("quest_id")
                                   or (ended is None
                                       and record.get("stage") == "armed")):
            areas = ui.world_areas(app)
            origin = areas.get(str(record.get("origin_id")))
            target = areas.get(str(record.get("target_id")))
            if origin is None or target is None:
                write("WARN cleared: areas {!r}/{!r} not found; cannot open".format(
                    record.get("origin_id"), record.get("target_id")))
                drop_pending(app, "areas missing")
            else:
                open_road(app, origin, target, "dungeon",
                          {"difficulty": record.get("difficulty"),
                           "hops": record.get("hops"),
                           "quest_id": record.get("quest_id")})
                advance(app, "ready", at=time.time())
                write("cleared: quest {!r} ended; leaving for {!r}".format(
                    ended or record.get("quest_id"), record.get("target_name")))
                settle(app, lambda: depart(app))
        elif record is not None:
            write("quest {!r} ended but the road is for {!r}; not opening".format(
                ended, record.get("quest_id")))

    quest_ends.on(owner, ctx, after=quest_end_after, write=write)

    def quest_retire_after(call):
        """放棄。道は開かない。出発地に留まる（ローダの窓口 `quest_ends.on_retire`）。

        放棄する依頼の id は窓口が `orig` の前に読んである（読めなかった回は None）。
        例外は窓口が記録する。
        """
        app, ended = call.app, call.quest_id
        record = pending_of(app, "offered", "armed", "ready")
        if record is not None and ended is not None \
                and ended != record.get("quest_id"):
            write("quest {!r} was abandoned but the road is for {!r}; leaving it"
                  .format(ended, record.get("quest_id")))
        elif record is not None and (ended is not None
                                     or record.get("stage") != "offered"):
            origin = shown_place(record.get("origin_name") or HOME_FALLBACK)
            target = shown_place(record.get("target_name") or TOWN_FALLBACK)
            drop_pending(app, "the quest was abandoned")
            settle(app, lambda: screen.say(
                app, t(RETIRE_TEXT, origin=origin, target=target)))

    quest_ends.on_retire(owner, ctx, after=quest_retire_after, write=write)

    def area_move_before(call):
        """自分が起こしたのでない移動が始まったら、待っている道中は捨てる（窓口 `arrivals` の `AREA_SETUP`）。

        自分が起こす移動（`depart`）は段階が `ready` のときに組むので、ここでは落ちない。
        行き先と手段は窓口が引数から読んである。例外は窓口が記録する。
        """
        if pending_of(call.app, "offered", "armed") is not None:
            drop_pending(call.app, "the player travelled by other means (mode={!r})"
                         .format(call.mode))

    arrivals.on(owner, ctx, (arrivals.AREA_SETUP,), before=area_move_before, write=write)

    def arrival_text(context, app):
        """到着の移動中だけ、ゲームの「徒歩で目指す。長旅だ...」を伏せる（`307_` と同じ。ローダの窓口 `text_filters`）。"""
        record = pending_of(app, "moving") if HIDE_TRAVEL_TEXT else None
        if record is not None and isinstance(context, str) \
                and is_muted_move_text(context):
            write("muted while arriving: {!r}".format(context))
            return text_filters.DROP
        return None

    text_filters.on(owner, ctx, arrival_text, write=write)

    # 日数そのものはローダの関所が渡す（TECH.md §3.3.3）。
    # こちらは「到着の移動は何日か」を答える側に回る。
    def days_wish(app, days):
        """到着の移動にかかる日数（`ARRIVAL_DAYS`）を望む。段階 `moving` の最初の1回だけ。

        道を行っていないときは何も望まない（None）。
        `since` は移動が始まった時刻で、同じ移動に `314_`（街移動の設定）が
        望みを出していても、**起こしたのはこちら**なので日数はこちらが決める。
        """
        observe_quest(app)
        record = pending_of(app, "moving")
        if record is None:
            return None
        if record.get("days_noted") or int(record.get("days_spent") or 0) > 0:
            # この道ではもう渡している（0 日を渡した回も含む。日数だけでは「まだ」と見分けられない）
            write("days: {} left alone (the road to {!r} already took {} day(s))"
                  .format(days, record.get("target_name"), record.get("days_spent")))
            return None
        return {"days": max(0, int(ARRIVAL_DAYS)),
                "since": record.get("moving_at")}

    def days_note(app, days, granted):
        """道が実際に取った日数を控える（到着の検算が読む）。"""
        record = pending_of(app, "moving")
        if record is None or record.get("days_noted") or int(record.get("days_spent") or 0) > 0:
            return
        advance(app, "moving", days_spent=max(0, int(granted)), days_noted=True)
        write("road: the road to {!r} takes {} day(s)".format(
            record.get("target_name"), granted))

    durations.claim_days(owner, days_wish, note=days_note, write=write)
    durations.install(ctx, write)

    def travels_after_quest(app, quest_id):
        """片付けるとこの道の先へ移動する依頼か（`quest_end` と同じ見分け方）。"""
        record = pending_of(app, "offered", "armed")
        return record is not None and (quest_id == record.get("quest_id")
                                       or (quest_id is None and record.get("stage") == "armed"))

    durations.declare_quest_travel(owner, travels_after_quest)

    def after_days(call):
        """日数が進んだ後に、期日が来た委託を開く（`check_commissions`）。

        日数そのものには触らない（それは関所の `claim_days`）。後処理は同じ関所の `on_days` に預ける。
        例外は窓口が記録する（TECH.md §3.3.21）。
        """
        check_commissions(call.app, "days")

    durations.on_days(owner, ctx, after=after_days, write=write)

    # 生成への差し込みはローダの窓口が1枚だけ包む（`generate` が `offer` で置く。TECH.md §3.3.30）。
    quest_generation.install(ctx, write)

    def generated(result):
        """差し込んだ生成が返したもの（窓口の `after`）。"""
        if isinstance(result, dict):
            write("inject: generated {!r}".format(result.get("quest_title")))

    # ------------------------------------------------------------ 初回の当て直し
    def initial_apply():
        """世界が既に読み込まれた後に注入されたとき（`World.__init__` を通らない）。"""
        app = ui.find_app()
        world = getattr(app, "world", None) if app is not None else None
        if world is None:
            return
        try:
            key = worlds.playthrough(app)
            if key and key != UNKNOWN_WORLD:
                apply_roads(world, key, "ready")
        except Exception:
            ctx.log_exc("road opening: cannot re-apply the roads at start")

    ctx.on_ready(initial_apply)

    # 距離・金額・規模の読み・接続の差し替えの確かめは固定の入力なので、注入のたびではなく
    # tools/tests/test_road_opening.py で行う（TECH.md §6.1）。ここには効いている設定だけを残す。
    ctx.log("road opening: price={}+{}/hop difficulty={} +{}/hop offset={} isolated={} "
            "arrival_days={} stamina>={}% log={}".format(
                PRICE_BASE, PRICE_PER_HOP, DIFFICULTY_MODE, DIFFICULTY_PER_HOP,
                DIFFICULTY_OFFSET, ISOLATED_HOPS, ARRIVAL_DAYS, STAMINA_MIN_PERCENT,
                log_path))
