# -*- coding: utf-8 -*-
"""NPC を作って世界に入れる手順（GAME.md §2.23）。

「誰を作るか・何を書くか」は MOD が決める。
ここにあるのは素データの置き場所・採番・組み立て・配置という手順だけ。
`320_` などが同じものを使う（写して回るものはローダの語彙。TECH.md §3.2.3）。

##### 実測に基づく前提（GAME.md §2.23）

2つの入口を試して、どちらも「作る側」ではなかった:

| 試したもの | 結果 |
|---|---|
| `World.generate_character(id, value)` | `KeyError: '<id>'`。**セーブの `npcs` を id で引く側**で、無い id は引けない |
| `save_area_json:generate_npc(...)` | 例外は出ないが、`world_dict` にも `world.characters` にも何も現れない |

`KeyError` の出方が答えを教えている。
`generate_character` は素データを id で引く。ならば先にそこへ書けばよい:

  1. 空いている id を取る（実在する id とゲームの採番台帳 `index['npc']` の
     大きいほう。取ったら台帳を進める。片方だけ見ると次の町の生成で衝突する）
  2. 素データの辞書すべてにセーブの形で書く（決め打ちすると外す）
  3. `World.generate_character(id, data)` で実行時の `Character` を組む
  4. `move_npc_to_facility` で施設に置く（`302_` が実証済みの経路）

生成した NPC は HP・スキル・装備・立ち絵のいずれも空でよい
（ゲームが会話の直前に `ensure_npc_detail_generated` で埋める）。

##### 戦闘はそこを通らない

以前ここには「会話や戦闘の直前に埋める」と書いてあったが、**戦闘では埋まらない**。
スキルが空のまま敵ターンを迎えると、ゲームが空の `Literal[]` を組んで落ちる
（VERIFICATION_LOG.md §2.40）。
立ち絵も `image_src` が `None` のままだと `StringProperty` への代入で落ちる（同 §2.42）。

本体が空を守っていないのは事実だが、**実測で落ちた相手はここを通して作った
詳細生成前の NPC** で、
素の住人が落ちた記録は無い。素の住人は会話の直前に `ensure_npc_detail_generated` で
HP・スキル・立ち絵が埋まるので、会話から挑んでも落ちない。
「ゲーム自身が作った街の住人が落ちた」と書いていた時期があるが、それは §2.40 の
「HP 100 の街の住人」という**状態の描写**を出どころと読み違えたもの。

ここを通して NPC を作る MOD は、その NPC が戦闘に入りうるなら
先に会話を1度通させるか、`skills` と `image_src` を自分で持たせること。
本体側を塞ぐ（VERIFICATION.md §3.6 の1位と2位）かどうかとは別の話。

##### セーブに残る

NPC は独自キーではなくゲーム自身の項目なので壊れないが、
MOD を外しても世界に残る。
README の「MOD を消せば完全に元通り」からは外れる性質なので、
これを使う MOD は自分の DOC.md にその旨を書くこと。
"""

import copy
import math
import sys

from . import frames, i18n, ids, ui

#: 主人公の家族に付く関係の印（ゲームの日本語の原文）。
FAMILY_MARK = "家族"

#: 生成直後の NPC の素データのひな型。
#:
#: HP・スキル・装備・立ち絵は空でよい。
#: ゲームが会話の直前に `ensure_npc_detail_generated` で埋める。
#: だから MOD は軽く作れる。
#:
#: 戦闘はそこを通らない（この文書の冒頭の「戦闘はそこを通らない」）。
#: スキルと立ち絵が空のまま戦闘に入ると落ちるが、
#: それはゲーム本体のバグで、ここで埋めて隠す話ではない。
#:
#: ##### 並び順は「合っていればよい」ではなく、この順でなければならない
#:
#: セーブは辞書をそのまま JSON に落とすので、ここに書いた順がそのまま
#: ファイルの行順になる。
#: そしてセーブを読む側には、項目を上から順に並べて見せる道具がある
#: （別途あるセーブエディタ）。
#: 順番が変わると、項目は全部揃っているのに表示が崩れる。
#:
#: だから項目は「揃えた」だけでは足りない。
#: ゲーム自身が書く順と1つずつ一致させる。
#: 下の並びは実際のセーブから起こしたもの:
#:
#: saves/<世界名>/savedata_plain.json の npcs
#: 51体中50体がこの33項目・この順（残る1体は speech_style が無いだけで
#: 順番は同じ）。
#: プリセットの world_data は先頭29項目までで、後ろの4つ
#: （current_area / current_location / knowledge /
#: display_position_in_battle）は遊び始めてから増える。
#:
#: `make_npc` はこの並びを崩さない。
#: `dict.update` は既にある鍵の位置を動かさないので、
#: **33項目を漏らさず先に持っている**限り順番は保たれる。
#: 逆に1つでも欠けていると、その項目だけが末尾に足されて並びが壊れる。
#: 項目を足すときは必ずこの表の正しい位置へ差し込むこと。
#: 末尾に足さない。
NEW_NPC_TEMPLATE = {
    "name": None,
    "id": None,
    "category": None,
    "profile": None,
    "personality": None,
    "look_description": None,
    "speech_style": None,
    "job": None,
    "state": "",
    # 6つの鍵は必須。空の {} だと `World.generate_character` が
    # `KeyError: 'constitution'` で落ちる（実機。
    # VERIFICATION_LOG.md §2.72）。値は None でよい ―
    # 詳細生成前（level_of_detail=1）の実物がこの形（GAME.md §2.23）。
    "ability_scores": {"strength": None, "dexterity": None,
                       "constitution": None, "intelligence": None,
                       "wisdom": None, "charisma": None},
    "experience_level": None,
    "experience_point": 0,
    "original_max_hp": None,
    "max_hp": None,
    "current_hp": None,
    "age": None,
    "skills": {},
    "equipments": {},
    "weakness": None,
    "location": {"area": None, "node": None, "facility": None},
    "inventory": {},
    "image_src": {"base_normal": None, "base_upscaled": None,
                  "fullbody": None, "opponent": None, "face": None},
    "look": [],
    "memory": {"life_log": "", "memory_archive": [], "session_log": [],
               "prior_area_summary": "", "brief_summary": "ゲーム開始"},
    "life_log": [],
    "current_log": [],
    "relationship": None,
    "initial_location": {"area": None, "node": None, "facility": None},
    "config": {},
    "current_area": None,
    "current_location": None,
    # リストであってディクショナリではない。
    # 実際のセーブでは `[]`。
    "knowledge": [],
    "display_position_in_battle": None,
}

#: セーブに書くときの項目の並び。
#: `NEW_NPC_TEMPLATE` の定義順がそのまま
#: 正解なので、そこから起こす（二重に持つと必ず片方が古くなる）。
NPC_FIELD_ORDER = tuple(NEW_NPC_TEMPLATE)

#: `config` の既定。
#: 実機で観測した生成直後の NPC に合わせてある。
#: `level_of_detail` を 1 にして渡すと、詳細（HP・スキル）は最初の会話や
#: 戦闘の直前にゲーム自身が埋める。
DEFAULT_CONFIG = {"level_of_detail": 2, "is_player": False,
                  "is_dead": False, "difficulty_level": 4}


def character_ids(app):
    """実行時の名簿に載っている id。"""
    characters = getattr(getattr(app, "world", None), "characters", None)
    return set(characters) if isinstance(characters, dict) else set()


def npc_stores(app, max_depth=2):
    """NPC の素データが入っていそうな辞書を全部集める。

    `[(どこにあるか, 辞書), ...]`。

    ##### なぜ探すのか

    `World.generate_character(id, value)` は id で素データを引くが、
    どこから引くのかが分からない。
    `app.world_dict['npcs']` に書いてから呼んでも `KeyError` のままだった（実測）。
    `World.__init__` は `save_data_dict` を受け取っているので、
    `app.world_dict` とは別の辞書を握っている可能性が高い。

    1か所に決め打つと外すことがあるので、決め打ちをしない。
    `302_` がパーティ名簿でやっているのと同じ手（`ui.party_stores`）で、
    心当たりを全部集めて全部に書く。
    余分に書いても、同じ id に同じ値が入るだけで害が無い。

    ##### 見分け方は2つ持つ

    もとは「実行時の名簿（`world.characters`）と鍵が重なるか」の1つだった。
    これは**ロードの直後には効かない** ―
    その時点の `world.characters` はまだ埋まっておらず、
    突き合わせる相手が居ないので、素データを1つも見つけられない。

    > 実機（`323_` の作業で踏んだ）:
    > ロード直後に呼んだ `npc_stores` が `<none>` を返し、
    > `save_data_dict['npcs']`（GAME.md §2.23 が「★ ここが本体」と書いている辞書）へ
    > 何も書かれないまま `generate_character` が `KeyError` で落ちた。
    > 直後に測った `224_` の記録では `world.characters` は**1件**だった。

    そこで**中身の形**でも見分ける。
    値が NPC の素データなら `name` と `ability_scores` を持っている
    （`ability_scores` の6鍵が無いと `generate_character` が落ちるので、
    これは「素データである」ことの必要条件そのもの）。

    2つのどちらかに当たれば素データとみなす。
    名簿が埋まっている場面では前と同じ結果になり、
    空の場面でだけ余計に見つかる。
    """
    seen, out = set(), []
    known = character_ids(app)

    def looks_like_npcs(value):
        """NPC の素データの辞書か。

        既存の character id が鍵になっているか、
        中身が NPC の形（`name` と `ability_scores` を持つ）か。
        """
        if not isinstance(value, dict) or not value:
            return False
        keys = {str(key) for key in value}
        if known & keys:
            return True
        sample = next(iter(value.values()), None)
        return (isinstance(sample, dict) and "name" in sample
                and "ability_scores" in sample)

    def visit(holder, label, depth):
        if depth > max_depth or id(holder) in seen:
            return
        seen.add(id(holder))
        try:
            items = (holder.items() if isinstance(holder, dict)
                     else vars(holder).items())
        except Exception:
            return
        for name, value in list(items):
            if not isinstance(value, dict):
                continue
            where = "{}.{}".format(label, name)
            if name in ("characters", "npcs") and looks_like_npcs(value):
                out.append((where, value))
            elif "npcs" in value and looks_like_npcs(value.get("npcs")):
                out.append((where + "['npcs']", value["npcs"]))
            elif depth < max_depth:
                visit(value, where, depth + 1)

    world = getattr(app, "world", None)
    if world is not None:
        visit(world, "world", 0)
    visit(app, "app", 0)
    return out


def save_stores(app):
    """素データの辞書のうち、セーブの側だけ。`[(どこにあるか, 辞書), ...]`。遊んだ結果を書くときはこれを回す。

    `npc_stores` から、実行時の名簿（素データではない）と世界の骨格（`world_dict`）を除いたもの。
    骨格は世界のファイルに保存され、同じ世界で始めた次の主人公にも効く（GAME.md §2.28・§2.32）ので、
    居場所・レベル・好感度のような、その周回で変わる値は書かない。
    """
    return [(where, store) for where, store in npc_stores(app)
            if "characters" not in where.rsplit(".", 1)[-1] and "world_dict" not in where]


def set_location(app, npc_id, area_id, facility_id):
    """セーブの側の `current_area` / `current_location` を置き先に合わせる。書いた所の数を返す。

    ゲームがロードで名簿を組み直すときに読むのはこちら（施設は名簿を持たず、NPC の側の居場所から組む）。
    実行時の人物は動かさない（ゲームの `move_npc_to_facility` で動かした後に呼ぶ）。
    世界の骨格には書かない（`save_stores`）。
    """
    written = 0
    for _where, store in save_stores(app):
        data = store.get(str(npc_id))
        if isinstance(data, dict):
            data["current_area"] = str(area_id)
            data["current_location"] = str(facility_id)
            written += 1
    return written


def save_npcs(app):
    """素データの辞書を1つにまとめて返す（読む用）。

    置き場所は1つではない（`npc_stores`）ので、
    掃除の対象を探すときは全部を重ねて見る。
    書くのには使わない。
    書くほうは `npc_stores` を回して全部に書く。
    """
    merged = {}
    for where, store in npc_stores(app):
        if "characters" in where.rsplit(".", 1)[-1]:
            continue                    # 実行時の名簿。素データではない
        for npc_id, data in store.items():
            if isinstance(data, dict):
                merged.setdefault(str(npc_id), data)
    return merged


# --------------------------------------------------------------------------
# プレイヤーへの好感度（GAME.md §2.25）
# --------------------------------------------------------------------------
# 置き場所は `relationship["player"]["affinity"]`。実行時の Character では属性、
# セーブの素データでは辞書の項目だが、中の形は同じ。

def player_row(holder):
    """人物の `relationship["player"]` の欄（好感度・感情の文・関係の印の辞書）。無ければ None。

    実行時の Character（属性 `relationship`）でも、セーブの素データの辞書（項目 `relationship`）でも読む。
    返すのは欄そのもので写しではないので、書き換えると人物の欄が変わる。
    欄が無いときに作りはしない（作ると `affinity_text` などが欠けた欄になる。`set_affinity` の註）。
    """
    relationship = (holder.get("relationship") if isinstance(holder, dict)
                    else getattr(holder, "relationship", None))
    row = relationship.get("player") if isinstance(relationship, dict) else None
    return row if isinstance(row, dict) else None


def hit_points(character):
    """`(今の体力, 最大)`。読めなければ None。"""
    now, full = getattr(character, "current_hp", None), getattr(character, "max_hp", None)
    if not frames.is_number(now) or not frames.is_number(full) or full <= 0:
        return None
    return int(now), int(full)


def status_names(character):
    """戦闘などで付いている状態（`Character.status`）の名前の並び。良い効果も含む。"""
    status = getattr(character, "status", None)
    rows = status.values() if isinstance(status, dict) else status if isinstance(status, (list, tuple)) else ()
    names = [frames.field(row, "status_name", None) for row in rows]
    return [name for name in names if isinstance(name, str) and name]


def has_mark(holder, *marks):
    """主人公との関係の印（`["relationship"]["player"]["relationship"]`）に `marks` のどれかが在るか。

    `marks` はゲームの日本語の原文。どの言語で書かれた印でも見分ける。
    """
    row = player_row(holder)
    known = row.get("relationship") if row is not None else None
    return isinstance(known, (list, tuple)) and any(form in known for mark in marks for form in i18n.game_forms(mark))


def relationship_marks(holder):
    """主人公との関係の印の並び（画面に出す用）。同じ印は1つにする（ゲームは雇うたびに「同行中」を足す）。"""
    marks = (player_row(holder) or {}).get("relationship")
    words = [mark.strip() for mark in marks if isinstance(mark, str)] if isinstance(marks, (list, tuple)) else []
    return list(dict.fromkeys(i18n.game(word) for word in words if word))


def is_family(holder):
    """主人公の家族か（「家族になろう」で付く印。docs/game/conversation.md）。"""
    return has_mark(holder, FAMILY_MARK)


#: 公開名 `player_row` の前の名前。中で使っている所と、名前で引いていた MOD のために残す。
_player_row = player_row


def affinity_value(holder):
    """人物の好感度。実行時の Character でもセーブの辞書でも読む。読めなければ None。

    ゲームと MOD が書くのは整数だけだが、float が入っていても None にはしない。
    None を返すと、読めないものとして0から数え直して書き戻す MOD があり、値を失う。
    float は小数点以下を切り捨てた int で返す（0 の方向。書き換えはしない）。
    """
    row = _player_row(holder)
    value = row.get("affinity") if row is not None else None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    return None


def affinity_of(app, npc_id):
    """その NPC の好感度。実行時の人物を先に、読めなければセーブの素データ。

    ロード直後の実行時の名簿（`world.characters`）はほとんど空なので（`npc_stores` の註）、
    名簿に居ない相手は素データから読む。
    """
    value = affinity_value(ui.character_of(app, npc_id))
    if value is None:
        value = affinity_value(save_npcs(app).get(str(npc_id)))
    return value


def set_affinity(app, npc_id, value, character=None):
    """好感度を書く。実行時の人物（`character` を渡せばそれも）と、素データの心当たり全部。

    `player` の欄が無い所には書かない（好感度だけの欄を作ると `affinity_text` などが欠ける）。
    ただし実行時の人物に欄が無く素データに欄があるときは、素データの欄を丸ごと写してから書く。
    保存のときゲームは実行時の値を写すので、素データにだけ書くと保存で消える。
    名簿に居ない相手は素データにしか居ないので両方に書く。
    世界の骨格（`world_dict`）には書かない。骨格は世界のファイルに保存され、同じ世界で始めた別の主人公にも
    効く（GAME.md §2.9.1）。好感度はその周回の主人公への感情なので、セーブの素データまでにとどめる。
    書いた所の数を返す。
    """
    raw_rows = []
    for _where, holder in save_stores(app):
        raw_rows.append(_player_row(holder.get(str(npc_id)) if isinstance(holder, dict) else None))
    template = next((row for row in raw_rows if row is not None), None)
    live = [character, ui.character_of(app, npc_id)]
    for holder in live:
        relationship = getattr(holder, "relationship", None) if holder is not None else None
        if template is not None and isinstance(relationship, dict) and _player_row(holder) is None:
            relationship["player"] = dict(template)
    rows = [_player_row(holder) for holder in live] + raw_rows
    written = 0
    seen = set()
    for row in rows:
        if row is None or id(row) in seen:
            continue
        seen.add(id(row))
        row["affinity"] = value
        written += 1
    return written


#: ゲームが人物の素データに書く関係の印の、初めの値（`relationship["player"]["relationship"]`。GAME.md §2.25.2）。
STRANGER_MARK = "初対面"
#: ダンジョンのエリアの `size`。
DUNGEON_SIZE = "dungeon"
#: 人物の記憶のうち、遊んだ記録が入る項目（`memory` の中。GAME.md §2.25）。
#: `brief_summary` はゲームの初期値（`ゲーム開始`）から動かないので見ない。
_MEMORY_RECORDS = ("life_log", "memory_archive", "session_log", "prior_area_summary")


def _relationship_is_fresh(row) -> bool:
    """主人公への欄が、誰とも話していない人物の形か（好感度 0・会話 0 回・印は `初対面` か空）。"""
    from . import i18n
    marks = row.get("relationship")
    strangers = i18n.game_forms(STRANGER_MARK)
    return (not row.get("affinity") and not row.get("conversation_count")
            and (not isinstance(marks, list) or all(mark in strangers for mark in marks)))


def player_traces(data):
    """世界のデータ（`npcs` と `areas` を持つ辞書）の人物のうち、主人公と関わった記録がある人の id。読むだけ。

    `{"relationship": [...], "memory": [...], "place": [...]}` で返す。

    | 鍵 | 何があるか |
    |---|---|
    | `relationship` | 主人公への好感度・印・会話の回数が、誰とも話していない人物の値でない |
    | `memory` | 会話と出来事の記録（`life_log` / `current_log` / `memory` の中）がある |
    | `place` | 初期位置が街の中なのに、ダンジョンか、もう無いエリアに居る |

    前の主人公のときに残ったものか、遊ぶ人が意図して書いたものかは見分けられない。
    MOD の人物（`modnpc`）は数えない。骨格に見えるのは、保存の間は隠す写し。
    """
    from . import modnpc
    found = {"relationship": [], "memory": [], "place": []}
    rows = data.get("npcs") if isinstance(data, dict) else None
    if not isinstance(rows, dict):
        return found
    areas = data.get("areas") if isinstance(data.get("areas"), dict) else {}
    areas = {str(key): area for key, area in areas.items() if isinstance(area, dict)}

    def in_town(area_id):
        area = areas.get(str(area_id))
        return area is not None and str(area.get("size")).strip().lower() != DUNGEON_SIZE

    for npc_id, entry in rows.items():
        if not isinstance(entry, dict) or modnpc.is_mod_npc(npc_id):
            continue
        row = player_row(entry)
        if row is not None and not _relationship_is_fresh(row):
            found["relationship"].append(str(npc_id))
        memory = entry.get("memory")
        if (entry.get("life_log") or entry.get("current_log")
                or isinstance(memory, dict) and any(memory.get(key) for key in _MEMORY_RECORDS)):
            found["memory"].append(str(npc_id))
        home, here = entry.get("initial_location"), entry.get("current_area")
        if (areas and here is not None and not in_town(here) and isinstance(home, dict)
                and home.get("facility") is not None and in_town(home.get("area"))):
            found["place"].append(str(npc_id))
    return found


def install_trace_notice(ctx, write=None):
    """新しい主人公の世界に、主人公と関わった記録が初めから入っていたら、ログに1行出す。ローダが注入のたびに立てる。

    世界の骨格は次の主人公のセーブの元なので、骨格に記録が残っていると、初対面の相手が続きから始まる（GAME.md §2.32）。
    遊ぶ人が意図して骨格に書いた値と見分けられないので、骨格もセーブも書き換えない。
    """
    from . import loads, state

    def before_world(call):
        if not write or state.new_game_world() is None:
            return
        found = {key: ids for key, ids in player_traces(call.save_data).items() if ids}
        if found:
            write("npcs: the new protagonist's world starts with records toward a protagonist "
                  "(left as they are): {}".format(found))

    loads.on("(loader):trace_notice", ctx, (loads.WORLD,), before=before_world, write=write)


# --------------------------------------------------------------------------
# 死の印と人生の記録（`326_` / `336_` / `339_` / `327_` / `341_` に写されていた読み方）
# --------------------------------------------------------------------------
def is_dead(character) -> bool:
    """人物が死んでいるか。読めなければ False（死んでいないと読む）。

    死の印の置き場は人物の種類で違う。ゲームの人物は `config['is_dead']`（GAME.md §2.22）、
    modnpc の取っ手（`modnpc.Npc`）は属性 `is_dead`（中身は同じ `config['is_dead']`）。
    写しのうち両方を見ていたのは `336_` の救出だけで、ほかは `config` だけを見て取っ手の死を見落とした。
    ここは両方を見る。セーブの素データの辞書（`save_npcs` の値）は項目 `config` を読む。

    `339_` の写しは人物が引けないときも「生きていない」としていたが、ここは人物を受ける関数なので
    None は False にする（引けないことを死とみなすかは呼び側が決める）。
    属性の読み取りが投げたとき（`frames.attr` の番人の文字列）も印とはみなさない。
    """
    if character is None:
        return False
    if isinstance(character, dict):
        config = character.get("config")
    else:
        mark = frames.attr(character, "is_dead", None)
        if mark and not isinstance(mark, str) and not callable(mark):
            return True
        config = frames.attr(character, "config", None)
    return isinstance(config, dict) and bool(config.get("is_dead"))


#: 人生の記録を組むゲームの関数の在り処（`get_life_log_text(app, character)`）。
LIFE_LOG_MODULE = "scripts.llm.context_manager"


def _life_log_raw(app, character):
    """ゲームの `get_life_log_text` の戻り値そのもの。引けない・投げたら None。

    投げても記録しない（写しの3本とも黙って空に倒していた。頼みの組み立ての途中で毎回呼ばれる）。
    """
    build = getattr(sys.modules.get(LIFE_LOG_MODULE), "get_life_log_text", None)
    if not callable(build):
        return None
    try:
        return build(app, character)
    except Exception:
        return None


def life_log(app, character) -> dict:
    """人物の人生の記録を、ゲーム自身の作り方（`context_manager.get_life_log_text`）で組んだ辞書。

    ゲームの戻り値は名前に反して `{"460日前-416日前": 文, …}` の辞書（GAME.md §2.25、VERIFICATION.md §3.54）。
    辞書でなければ・引けなければ・投げたら `{}`（`327_` の `life_log_dict` と同じ答え）。
    """
    value = _life_log_raw(app, character)
    return value if isinstance(value, dict) else {}


def add_life_record(app, character, text, *, mark="", start=None, end=None) -> bool:
    """人物の人生の記録（`character.life_log`）に1行足す。足したら True（1.24.0）。

    | 引数 | |
    |---|---|
    | `text` | 記録の文。世界の言語（`i18n.context().world`）で書く。ゲームはこの記録を訳さずに LLM へ渡す |
    | `mark` | 頭の印（`〈労働の記録〉` など）。`text` と同じく世界の言語の形を渡す（ゲームの訳の表は印だけの行を持たないので、ここでは訳さない） |
    | `start` / `end` | 記録の日の範囲（ゲームの日）。省けば今日（`ui.game_day`） |

    形はゲームが書く記録と同じ `{"day_start", "day_end", "summarized_count": 0, "content": 印 + 文 + 改行}`。
    人物が記録を持たない・今日が読めないときは足さない。349・350・351 が同じ形を写していた。
    """
    logs = getattr(character, "life_log", None)
    if not isinstance(logs, list) or not isinstance(text, str) or not text:
        return False
    day = ui.game_day(app) if start is None or end is None else None
    start = day if start is None else start
    end = day if end is None else end
    if any(isinstance(value, bool) or not isinstance(value, int) for value in (start, end)):
        return False
    logs.append({"day_start": start, "day_end": end, "summarized_count": 0,
                 "content": (mark or "") + text + "\n"})
    return True


def life_log_text(app, character, limit=None) -> str:
    """人物の人生の記録を、頼みに載せる文にする。読めなければ空文字。

    `336_` / `341_` の `life_log_text` と同じ答え。ゲームの戻り値を `str()` にする
    （辞書なら Python の辞書の表記のまま）。空の値は空文字。
    `limit` 字を超えたら `limit` 字で切って「…」を付ける（None は切らない）。
    """
    value = _life_log_raw(app, character)
    if not value:
        return ""
    text = str(value)
    return text if limit is None or len(text) <= limit else text[:limit] + "…"


def index_stores(app):
    """採番台帳を持つ辞書を全部集める。本体は `ids.stores`。"""
    return ids.stores(app)


def next_game_id(app):
    """ゲーム自身が次に振る NPC の id（`index['npc']`）。本体は `ids.counter`。"""
    return ids.counter(app, "npc")


def free_id(app, npcs=None):
    """まだ使われていない id。台帳は進めない（進めるのは `make_npc`）。

    本体は `ids.next_id`。実在 id の最大値+1 と台帳 `index['npc']` の
    大きいほうを採る。実在 id だけを見て `max + 1` で採ると、次の町の生成で
    ゲームが同じ番号を踏む（`ids` の冒頭。VERIFICATION_LOG.md §2.77）。
    """
    if npcs is None:
        npcs = save_npcs(app)
    return ids.next_id(app, "npc", used=list(npcs or {}))


def advance_index(app, npc_id, write=None):
    """採番台帳の `npc` を `npc_id + 1` まで進める。本体は `ids.advance`。"""
    moved = ids.advance(app, "npc", npc_id)
    if write and moved:
        write("make_npc: index['npc'] -> {} via {}".format(
            int(str(npc_id)) + 1, moved))
    return moved


def make_npc(app, fields, area, facility, config=None, write=None):
    """NPC を1体作って世界に入れる。作れたら id、作れなければ None。

    | 引数 | |
    |---|---|
    | `fields` | NPC の項目（`NEW_NPC_TEMPLATE` の鍵に合わせる）。id と場所はこちらで埋める |
    | `area` / `facility` | 置き先の id（str）。施設はそのエリアの中のもの |
    | `config` | `config` へ足すもの。`DEFAULT_CONFIG` の上に重なる |
    | `write` | 呼んだ MOD 自身のログ関数。無くてよい |

    連続で呼ぶときは、返った id が前と同じでないか呼び側で確かめること
    （まとめて作った人物が全員同じ id になり、前の人物を上書きしていた）。

    失敗しても壊れないように、途中で落ちたら書いた分を取り消す。
    """
    world_dict = getattr(app, "world_dict", None)
    if not isinstance(world_dict, dict):
        if write:
            write("make_npc: app.world_dict is not a dict; cannot create")
        return None
    world = getattr(app, "world", None)
    build = getattr(world, "generate_character", None)
    if not callable(build):
        if write:
            write("make_npc: World.generate_character is not available")
        return None

    npcs = world_dict.get("npcs")
    if not isinstance(npcs, dict):
        npcs = {}
        world_dict["npcs"] = npcs

    # 台帳が実在に追いついていなければ記録に残す（ゲームが踏む前に気づくため）。
    ids.audit(app, write)
    npc_id = free_id(app, npcs)
    # 並び順を崩さない。
    # テンプレートが33項目を全部持っているので、上書きだけしている限り
    # 位置は動かない（`dict.update` は既存の鍵を動かさない）。
    # テンプレートに無い鍵だけが末尾に足されて並びを壊すので、
    # そうなったら記録に残す。
    # 黙って通すと、セーブを上から順に見せる道具の表示が崩れてから
    # 気づくことになる。
    # 深い複製にするのは、浅い複製だと入れ子（ability_scores / memory /
    # image_src …）が作った NPC 全員で同じ辞書になるから。
    # ゲームが1人の能力値を埋めると全員が同じ値になる。
    data = copy.deepcopy(NEW_NPC_TEMPLATE)
    fields = {key: value for key, value in dict(fields or {}).items()
              if key != "config"}
    stray = [key for key in fields if key not in NEW_NPC_TEMPLATE]
    if stray and write:
        write("make_npc: spec has field(s) the template does not know; they "
              "will be appended and break the save field order: {}"
              .format(sorted(stray)))
    data.update(fields)
    data["id"] = npc_id
    data["initial_location"] = {"area": str(area), "node": None,
                                "facility": str(facility)}
    # 生成直後の実物は current_area / current_location にも id が入っている
    # （実セーブの level_of_detail=1 の個体。GAME.md §2.23）。
    data["current_area"] = str(area)
    data["current_location"] = str(facility)
    data["config"] = dict(DEFAULT_CONFIG, **dict(config or {}))

    # 心当たりの辞書すべてに書く。
    # どこから引かれるか分からないので、1箇所に賭けない。
    # 世界の骨格（`world_dict`）へは写しを入れる。同じ辞書を入れると、この後の遊びで変わった値
    # （好感度・居場所・記憶）が骨格にも入り、同じ世界で始めた次の主人公に効く。
    stores = npc_stores(app)
    wrote = []
    for where, store in stores:
        if "characters" in where.rsplit(".", 1)[-1]:
            continue                    # 実行時の名簿。素データは入れない
        store[npc_id] = copy.deepcopy(data) if store is npcs or "world_dict" in where else data
        wrote.append(where)
    if npc_id not in npcs:
        npcs[npc_id] = copy.deepcopy(data)
    if write:
        write("make_npc: npc stores = {}".format(
            [(where, len(store)) for where, store in stores] or "<none>"))

    character = None
    try:
        character = build(npc_id, data)
    except Exception as exc:
        if write:
            write("make_npc: generate_character({}) failed: {}: {} "
                  "(wrote to {})".format(npc_id, type(exc).__name__, exc,
                                         wrote or "nothing"))
    if character is None:
        character = ui.character_of(app, npc_id)
    if character is None:
        # 最後の手段: `Character` を直に組む。
        # コンストラクタは `scripts.characters` に完全な署名で露出している
        # （リコンより）。
        # ゲームの登録処理を経ないぶん行儀は悪いが、`generate_character` が
        # どこを読んでいるか分からない以上、これが確実に通る唯一の道。
        character = _build_character(app, npc_id, data, write)
        if character is None:
            for where, store in stores:
                store.pop(npc_id, None)
            npcs.pop(npc_id, None)
            if write:
                write("make_npc: could not create {}".format(npc_id))
            return None
        characters = getattr(getattr(app, "world", None), "characters", None)
        if isinstance(characters, dict):
            characters[npc_id] = character

    # ゲームの採番台帳を進める。ここを忘れると次の町の生成で
    # ゲームがこの番号を踏み、店主の素データが差し替わる（`free_id`）。
    advance_index(app, npc_id, write)

    placed = _place(app, npc_id, character, area, facility, write)
    if write:
        write("make_npc: created {} {!r} at {}/{} (placed={} npcs={})".format(
            npc_id, data.get("name"), area, facility, placed, len(npcs)))
    return npc_id


#: `Character.__init__` に実在する引数だけ（リコンの署名より）。
#: **セーブの項目名とは違うものがある**。
#: `ability_scores` は
#: `original_ability_scores`、`knowledge` は `knowledges`。
CHARACTER_KWARGS = (
    "name", "id", "category", "profile", "personality", "job",
    "look_description", "look", "speech_style", "state", "age",
    "experience_level", "experience_point", "initial_location", "config",
)


def _build_character(app, npc_id, data, write=None):
    """`Character` を直に組む。`generate_character` が通らないときの最後の手段。"""
    module = sys.modules.get("scripts.characters")
    cls = getattr(module, "Character", None)
    if cls is None:
        if write:
            write("    scripts.characters.Character is not available")
        return None
    kwargs = {key: data[key] for key in CHARACTER_KWARGS if key in data}
    scores = data.get("ability_scores")
    if scores:
        kwargs["original_ability_scores"] = scores
    try:
        character = cls(**kwargs)
    except Exception as exc:
        if write:
            write("    Character(**{}) failed: {}: {}".format(
                sorted(kwargs), type(exc).__name__, exc))
        return None
    if write:
        write("    built Character directly for {}".format(npc_id))
    return character


def _place(app, npc_id, character, area, facility, write=None):
    """施設の名簿に載せる。`302_` が実証した経路を通す。

    載らなくても NPC そのものは世界に居る（`world.characters` から引ける）ので、
    失敗しても捨てない。
    ただし施設の会話には出てこなくなるので記録は残す。
    """
    move = getattr(app, "move_npc_to_facility", None)
    area_obj = ui.world_areas(app).get(str(area))
    if not callable(move) or area_obj is None:
        return False
    try:
        target, node = ui.find_facility(area_obj, str(facility))
    except Exception:
        target, node = None, None
    if target is None:
        return False
    try:
        move(npc_id, character, target, node)
        return True
    except Exception as exc:
        if write:
            write("    move_npc_to_facility failed: {}: {}".format(
                type(exc).__name__, exc))
        return False


def enroll(app, area, area_id, npc_id, skeleton=True) -> list:
    """NPC を土地の冒険者名簿（`adventurer_npcs`）に載せる。書けた場所の名前を返す。

        wrote = npcs.enroll(app, area, area_id, npc_id)
        write("enroll: {} -> adventurer_npcs of area {} via {}".format(
            npc_id, area_id, wrote or "nothing (roster not found)"))

    戻りは `["area", "world_dict", "save_data_dict"]` の並び（書けたものだけ）。
    **ログの文言は呼び側が決める** ― 既にあるログの見た目を変えないため
    （`320_` と `323_` で字下げが違い、どちらも VERIFICATION_LOG.md に引用がある）。

    ##### なぜ1箇所ではなく心当たりを全部見るのか

    **セーブの形＝実行時の形ではない**（GAME.md §2.7）。
    実行中の `Area` オブジェクトに足しただけでは、次のセーブで消える。
    素データ側にも同じ名前のリストがあり、そちらは
    `world_dict` と `save_data_dict` の2本、さらにその中の `world_data` の下にも居る。
    どれがその世界で生きているかは決めつけられないので、
    **在るものには全部書く**（`raw is not roster` で同じ実体への二重書きだけ避ける）。

    `skeleton=False` なら世界の骨格（`world_dict`）には書かない。
    骨格は同じ世界で始めた次の主人公にも効く（GAME.md §2.32）。骨格の名簿に載せてよいのは、
    `make_npc` で作ってその土地に置いた人（骨格の側にも居て、初期位置がその土地）だけで、
    もとから世界に居る人を遊んでいる間に載せるときは偽を渡す。

    書けた場所が1つも無ければ空のリスト。
    呼び側はそれを「名簿が見つからなかった」として記録する
    （例外にしない ― NPC は作れているので、一覧に出ないだけ）。
    """
    wrote = []
    roster = frames.attr(area, "adventurer_npcs", None)
    if isinstance(roster, list) and npc_id not in roster:
        roster.append(npc_id)
        wrote.append("area")
    for label, root in (("world_dict", getattr(app, "world_dict", None)),
                        ("save_data_dict", getattr(app, "save_data_dict", None))):
        if not isinstance(root, dict) or (label == "world_dict" and not skeleton):
            continue
        holders = [root]
        inner = root.get("world_data")
        if isinstance(inner, dict):
            holders.append(inner)
        for holder in holders:
            areas = holder.get("areas")
            entry = areas.get(area_id) if isinstance(areas, dict) else None
            raw = entry.get("adventurer_npcs") if isinstance(entry, dict) else None
            if isinstance(raw, list) and raw is not roster and npc_id not in raw:
                raw.append(npc_id)
                wrote.append(label)
    return wrote


# --------------------------------------------------------------------------
# LLM に書かせた NPC の項目を均す（`320_` / `336_` の同房者 / `339_` の追手に同じ本体が写されていた）
# --------------------------------------------------------------------------
#: 名前の長さの上限（字）。名前はそのまま立ち絵のフォルダ名になる（GAME.md §2.15）。
NAME_MAX = 24
#: 立ち絵の見た目の種類（`look` の先頭の語）。LLM に選ばせる語彙。
LOOK_CATEGORIES = ("young man", "young woman", "teenage boy", "teenage girl",
                   "middle-aged man", "middle-aged woman", "old man", "old woman")
#: `look` に残す語の数（種類を除く）。
LOOK_TOKENS_MAX = 7


def clean_text(value, limit=400):
    """空白を1つに畳んで `limit` 字で切る。文字列でなければ空文字。"""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def clean_name(value, limit=NAME_MAX):
    """名前はそのままファイルパスになる（GAME.md §2.15）。ファイル名に使えない字は落とす。"""
    name = clean_text(value, limit * 2)
    for bad in "\\/:*?\"<>|":
        name = name.replace(bad, "")
    return name.strip()[:limit]


def clean_category(value, categories=LOOK_CATEGORIES):
    """見た目の種類を語彙の中のどれかに均す。当たらなければ先頭の候補。"""
    text = clean_text(value, 40).lower().strip()
    for known in categories:
        if known in text:
            return known
    return categories[0]


def clean_look(value, category, limit=LOOK_TOKENS_MAX):
    """カンマ区切りの英語の語をリストにする。先頭は `category`（同じ語は重ねない）。"""
    tokens = [token.strip() for token in clean_text(value, 240).split(",")]
    return [category] + [token for token in tokens if token and token.lower() != category][:limit]


def area_notes(area):
    """土地の説明。`descriptions` は dict（overview / area_description / facilities）にも文字列にもなりうる。無ければ空文字。"""
    notes = frames.attr(area, "descriptions", None)
    if isinstance(notes, dict):
        for key in ("overview", "area_description", "facilities"):
            value = notes.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return notes if isinstance(notes, str) else ""


def exp_level(difficulty):
    """難易度に当たる経験値レベル（1〜100）。ゲーム自身の対応表（`scripts.functions.get_npc_exp_level`）で引く。

    呼べなければ実測の対（0→7 / 20→24 / 48→51 / 60→69）に沿う近似。
    実セーブの生成直後の個体は `experience_level` が整数で入っている（GAME.md §2.23）ので、None にしない。
    """
    table = getattr(sys.modules.get("scripts.functions"), "get_npc_exp_level", None)
    if callable(table):
        try:
            level = table(difficulty)
            if isinstance(level, int) and not isinstance(level, bool):
                return min(100, max(1, level))
        except Exception:
            from . import log_exc
            log_exc("npcs: get_npc_exp_level failed")
    return min(100, max(1, difficulty + 5))
