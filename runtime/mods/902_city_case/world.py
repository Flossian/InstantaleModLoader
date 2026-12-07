# -*- coding: utf-8 -*-
"""ゲームのどこに何があるか。この MOD の方針は持たない。

「誰を犯人にするか」「いくら払うか」は入口が決める。
ここは引き当てと書き込みの手順だけを知っている。
`307_` の `world.py` と同じ立場（TECH.md §3.1.1.1）。

##### 実測に基づく前提（GAME.md §2.7 / §2.22）

- 施設は `areas[id].nodes[nid].facilities[fid]` の入れ子
- `Facility.owner` は character の id（str）。
  主を消すと店が壊れる
- `Facility.characters` は id の配列。
  重複が入りうる
- 死亡の印は `Character.config['is_dead']`。
  立てても名簿からは外れない（読む側が飛ばす）
"""

from instantale_modloader import frames, modfacility, modnpc, npcs as _npcs, ui
from instantale_modloader.npcs import npc_stores
from instantale_modloader.npcs import make_npc as npcs_make_npc
from instantale_modloader.state import UNKNOWN_WORLD, world_key

# NPC の語彙はローダ（`instantale_modloader.npcs`）に在る。
# `game.save_npcs(app)` や `world.NEW_NPC_TEMPLATE` の名前で引けるように再輸出する。
NEW_NPC_TEMPLATE = _npcs.NEW_NPC_TEMPLATE
save_npcs = _npcs.save_npcs


def world_name(app):
    """控えを紐付ける鍵。引けなければ空文字（そのときは紐付けない）。

    見分け方はローダの語彙（`state.world_key`）。
    ここに写した版は `app.world` の属性しか見ておらず、ロード直後は必ず空文字になっていた。
    そのとき `app.world` はまだ組み上がっておらず、世界名はセーブ側（`world_dict["world_data"]`）にしか無い。
    空文字は呼び側で「どの世界か分からない」の合図なので、控えの世界照合（`current`）と後始末（`sweep`）が **ロードした直後だけ黙って素通り**していた（TECH.md §3.2.3・`state.py`）。

    空文字の契約はそのまま保つ。
    ローダは読めないとき `"_"` を返すので、ここで戻し直す。
    この MOD は「分からないなら紐付けない」に倒す作りで、知らない世界の控えを1つの鍵にまとめてしまうより安全側。
    """
    key = world_key(app)
    return "" if key == UNKNOWN_WORLD else key



def facility_type(app):
    return ui.facility_type_of(ui.current_facility(app))


def area_id(app):
    return ui.area_id_of(ui.current_area(app))


def facility_name(app, limit=40):
    return ui.facility_name(app, ui.current_facility(app), limit=limit)


def node_id(app):
    """主人公がいま居る区画の id。引けなければ空文字。

    1つの土地が区画を何組も持つ世界がある（ローダの `modfacility.node_here`）。
    区画どうしは繋がっていないので、事件はいま居る区画の中だけで組む。
    外の区画に容疑者や話の持ち主を置くと、歩いて会いに行けない。
    """
    try:
        return modfacility.node_id_of(modfacility.node_here(app, ui.current_area(app)))
    except Exception:
        return ""


def _nodes(area, node=""):
    """見る区画。`node`（区画の id）が引ければその1つ、空か引けなければ土地の全部。"""
    nodes = ui.nodes_of(area)
    if node:
        here = [n for n in nodes if modfacility.node_id_of(n) == str(node)]
        if here:
            return here
    return nodes


def _owner_of(facility, app=None):
    """施設の主の id。居なければ空文字。

    読み方はローダの `ui.facility_owner`（空白だけ・真偽値・辞書の owner も主なしとみなす）。
    `app` は主の人物を引くためだけに使うので、id だけ要るここでは無くてよい。
    """
    return ui.facility_owner(app, facility)[0] or ""


def _spot(area, facility_type, node=""):
    """その種類で手がかりを置く施設。主の居る最初のもの、居なければ最初のもの。

    証言者（`owner_in`）と案内先（`place_name`）が同じ施設を指すよう、選び方をここ1か所に置く。
    別々に「最初の1つ」を探すと、飛ばす条件の違いで別の施設を指しうる。
    """
    first = None
    for part in _nodes(area, node):
        for _fid, facility in ui.facilities_of(part).items():
            if ui.facility_type_of(facility) != facility_type:
                continue
            if _owner_of(facility):
                return facility
            if first is None:
                first = facility
    return first


def facility_types_in(app, target_area_id, node=""):
    """その土地にある、主の居る施設の `facility_type` の集合。

    手がかりの置き場所はここから選ぶ。
    町の構成は世界ごとに違い、闇市や診療所が無い町もある。
    無い施設に手がかりを置くと、その事件は永久に解けなくなる。
    主の居ない種類も外す。
    証言者は施設の主なので（`owner_in`）、主が居なければ誰からも拾えない。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return set()
    kinds = set()
    for part in _nodes(area, node):
        for _fid, facility in ui.facilities_of(part).items():
            kind = ui.facility_type_of(facility)
            if kind and _owner_of(facility):
                kinds.add(kind)
    return kinds


def facilities_in(app, target_area_id, node=""):
    """その土地の `(facility_id, facility_type)` の一覧。

    生成した NPC を町へ散らすのに使う。
    全員が同じ場所に立っていると、その施設だけ不自然に人が増える。
    MOD が足した施設（主人公の家など。ローダの `modfacility`）は入れない。町の人が立つ場所ではない。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return []
    out = []
    for part in _nodes(area, node):
        for facility_id, facility in ui.facilities_of(part).items():
            if modfacility.is_mod_facility(facility_id):
                continue
            out.append((str(facility_id), ui.facility_type_of(facility)))
    return out


def owner_in(app, target_area_id, facility_type, node=""):
    """その土地の、その種類の施設の主の id。無ければ空文字。

    手がかりの証言者はこの人物。
    **事件を組むときに控えておく**。
    そうすれば「誰が何を知っているか」が id の突き合わせだけで決まり、どう話しかけられたかに依存しなくなる。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return ""
    facility = _spot(area, facility_type, node)
    return _owner_of(facility) if facility is not None else ""


def _short(value, limit):
    """文字列として取り出して詰める。取れなければ空文字。

    渡ってくるのはセーブから読んだ値なので、`MISSING`・`None`・辞書・リストのどれでもありうる。
    ここで受け止めておかないと、頼み文を組む途中で落ちて事件が始まらなくなる（描写の都合で遊びが止まる）。
    詰め方はローダの `frames.short(collapse=True)`（空白を畳み、切ったら「…」）。
    文字列でないものを `str()` にせず空文字に倒すのはこちらの判断。
    """
    if not isinstance(value, str) or value == frames.MISSING:
        return ""
    return frames.short(value, limit, collapse=True)


def area_name(app, target_area_id, limit=40):
    """町の名前。施設の名前ではない。

    以前は「町」として `place_name(..., 'guild')` を渡していた。
    それはギルドの名前で、実機の頼み文に `【町】鉄錆の徴収所` と出ていた。
    町の名前は `Area.name` にある（引き方はローダの `ui.area_name`）。
    """
    return ui.area_name(app, target_area_id, fallback="", limit=limit)


def area_notes(app, target_area_id, limit=240):
    """その町の説明。AI に「どこの話か」を教えるために渡す。

    読み方はローダの `npcs.area_notes`。長いので頭だけ使う。
    事件の文章を書かせるのに要るのは「どういう町か」であって、町の全部ではない。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    return _short(_npcs.area_notes(area), limit) if area is not None else ""


def world_notes(app, limit=240):
    """世界の説明。町より一段上の文脈。"""
    for holder in (getattr(app, "world_dict", None),
                   getattr(app, "save_data_dict", None)):
        if not isinstance(holder, dict):
            continue
        data = holder.get("world_data")
        if isinstance(data, dict):
            for key in ("overview", "structure_description", "story"):
                got = _short(data.get(key), limit)
                if got:
                    return got
    return ""


def facility_notes(app, target_area_id, limit=12, node=""):
    """その町に実在する施設の `(名前, 種類, 主の名前)`。

    実在の場所を渡すと「その町の事件」になる。
    架空の宿屋を書かれるより、いま歩いている町の宿屋の名前を出したい。
    そのほうが地に足が付く。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return []
    out = []
    for part in _nodes(area, node):
        for _fid, facility in ui.facilities_of(part).items():
            name = _short(frames.attr(facility, "name"), 40)
            if not name:
                continue
            owner_id = _owner_of(facility, app)
            out.append((name, ui.facility_type_of(facility) or "",
                        name_of(app, owner_id) if owner_id else ""))
            if len(out) >= limit:
                return out
    return out


def facility_of(app, target_area_id, npc_id, limit=40):
    """その人物がいま居る施設の名前。分からなければ空文字。

    施設の名簿を舐めて探す。
    **置いたときの id を控えるのではなく、今を見る**。
    ゲームは NPC を動かすことがあるので、控えは古くなりうる。
    名簿は `Facility.characters` に居る（`move_npc_to_facility` が入れる先）。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None or not npc_id:
        return ""
    want = str(npc_id)
    for node in ui.nodes_of(area):
        for _fid, facility in ui.facilities_of(node).items():
            roster = frames.attr(facility, "characters")
            for member in (roster if isinstance(roster, list) else []):
                if str(ui.element_id(member)) == want:
                    return _short(frames.attr(facility, "name"), limit)
    return ""


def resident_names(app, target_area_id, limit=12):
    """その町に居る人物の名前。同じ名前を作らせないために渡す。"""
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return []
    seen = []
    for node in ui.nodes_of(area):
        for _fid, facility in ui.facilities_of(node).items():
            roster = frames.attr(facility, "characters")
            for member in (roster if isinstance(roster, list) else []):
                name = name_of(app, ui.element_id(member))
                if name and name not in seen:
                    seen.append(name)
                    if len(seen) >= limit:
                        return seen
    return seen


def place_name(app, target_area_id, facility_type, limit=40, node=""):
    """その土地でその種類の施設の名前。無ければ None。

    案内に使う。
    「宿屋へ行け」ではなく「『欠けた月亭』へ行け」と言えると、プレイヤーは画面の移動先の文字列とそのまま突き合わせられる。
    種類の名前しか出せないと、施設が複数ある町で結局迷う。
    """
    area = ui.world_areas(app).get(str(target_area_id))
    if area is None:
        return None
    # 証言者の居る施設を指す（`_spot`）。
    # 名前の無いときに別の施設の名前へ逃げると、案内先と証言者がずれる。
    facility = _spot(area, facility_type, node)
    if facility is None:
        return None
    name = ui.facility_name(app, facility, limit=limit)
    if isinstance(name, str) and name.strip():
        return name
    return None


def character_of(app, npc_id):
    return ui.character_of(app, npc_id)


def name_of(app, npc_id, limit=40):
    return ui.character_name(app, npc_id, limit=limit)


def remove_npc(app, npc_id, write=None):
    """セーブに書かれた NPC を世界から完全に消す。痕跡を残さない。

    いまの容疑者はローダの `modnpc` の人物で、ここは通らない（`drop_suspect`）。
    使うのは、容疑者をセーブに書いていた前の形の置き去りの掃除だけ。

    ##### なぜ死亡の印を立てるだけでは足りなかったのか

    死亡の印は名簿に残す。
    事件が1件で終わるならそれでよかったが、繰り返し遊ぶとセーブが太り続けた。
    実測:

    - 生成直後の NPC が約 1.4KB、ゲームが中身を埋めると 3〜8KB
    - `npcs` はセーブ全体の約2割（実セーブ 790KB / 51体で計測）
    - 1件につき4体。
      10件遊べば 40体増える

    害はバイト数より町が見知らぬ人で埋まることのほうが大きい。
    人数は土地の人物一覧にも、ゲームが組む文脈にも効く。

    ##### 消せる根拠

    セーブの施設は名簿を持っていない。
    実セーブを見ると `facility` の項目は `name` / `id` / `description` / `facility_type` / `owner` / `connections` / `config` だけで、誰が居るかは NPC 側の `location` から実行時に組み直されている。
    だから `npcs` から消せば、次に読み込んだ世界には現れない。
    クエストも `client_name`（名前の文字列）で持っていて id では参照しない。

    実行時のぶん（`world.characters` と、施設に組まれた名簿）も同時に外す。
    こちらを残すと、そのセッションの間だけ幽霊が立ち続ける。

    ##### 消さない場合

    パーティーに居る者は消さない。
    プレイヤーが連れ歩いている相手を消すと、パーティーの参照が切れて何が起きるか分からない。
    事件の容疑者が仲間になる経路は用意していないが、他の MOD やゲーム側の都合で入りうる。
    """
    npc_id = str(npc_id)
    if npc_id in {str(i) for i in (ui.party_ids(app) or [])}:
        if write:
            write("remove_npc: {} is in the party; left alone".format(npc_id))
        return False

    gone = []
    for where, store in npc_stores(app):
        if npc_id in store:
            try:
                del store[npc_id]
                gone.append(where)
            except Exception:
                pass
        elif int_key(store, npc_id) is not None:
            try:
                del store[int_key(store, npc_id)]
                gone.append(where + "(int)")
            except Exception:
                pass

    rosters = _drop_from_rosters(app, npc_id)
    if write:
        write("remove_npc: {} removed from {} store(s) {} and {} roster(s)"
              .format(npc_id, len(gone), gone or "-", rosters))
    return bool(gone)


def int_key(store, npc_id):
    """id が数値の鍵で入っている場合の受け皿（辞書によって型が違う）。"""
    try:
        number = int(npc_id)
    except (TypeError, ValueError):
        return None
    return number if number in store else None


def _drop_from_rosters(app, npc_id):
    """施設に組まれた実行時の名簿から外す。戻り値は外した箇所の数。

    セーブには無い構造なので、消し忘れてもファイルは汚れない。
    ただしそのセッションの間だけ、消したはずの人物が施設に立ち続ける。
    """
    dropped = 0
    for _area_id, area in (ui.world_areas(app) or {}).items():
        for node in ui.nodes_of(area):
            for _fid, facility in ui.facilities_of(node).items():
                roster = frames.attr(facility, "characters")
                if not isinstance(roster, list):
                    continue
                keep = [m for m in roster
                        if str(ui.element_id(m)) != str(npc_id)]
                if len(keep) != len(roster):
                    roster[:] = keep
                    dropped += 1
    return dropped


def add_gold(app, amount):
    """報酬を渡す。DSL の `gold_add` ではなくこちらで払う。

    DSL 側で払うと、`prices` / `payouts` の宣言と経済の規則（仕様書 DESIGN RULES 3）へ従うことになる。
    事件の報酬は一度きりの支払いなので、そこへは噛み合わない。
    `309_` が実証した経路で直接渡す。
    """
    return ui.add_gold(app, amount, refresh=True)


# --------------------------------------------------------------------------
# 容疑者を出す・片付ける
# --------------------------------------------------------------------------
# 容疑者はローダの `modnpc` の人物にする。事件のあいだだけ居る人物なので、セーブの `npcs` には書かない
# （採番も進めない）。控えは `state\modnpc\` にローダが持ち、会話の記憶もそこに残る。
# 仲間には加えられない（ローダが断る）。

#: `modnpc` に名乗る持ち主。人物の id は `mod:<持ち主>:<鍵>` になる。
OWNER = "902_city_case"


def suspect_id(token, index):
    """事件ごとの印（`token`）と並びの番号から、容疑者の id。"""
    return modnpc.make_id(OWNER, "{}-{}".format(token, index))


def is_suspect_id(npc_id):
    """この MOD が `modnpc` で出した人物の id か。前の形（セーブに書いた NPC）の id は整数。"""
    return modnpc.is_mod_npc(npc_id) and modnpc.owner_of_id(npc_id) == OWNER


def suspect_fields(spec):
    """`modnpc.register` の `fields`。推理用の項目（traits / tell）は人物の項目に混ぜない。"""
    return {key: value for key, value in spec.items() if key not in ("traits", "tell")}


def register_suspect(npc_id, fields, write=None):
    """層を積む。世界を読み直した後と注入し直した後にも呼ぶ（同じ持ち主の層は差し替わる）。"""
    return modnpc.register(OWNER, npc_id=npc_id, fields=dict(fields or {}), write=write)


def stands_at(app, npc_id, area, facility, world=None):
    """その人物が、いまの世界のその施設の実体に立っているか。

    記録ではなく実体の `.location` を見る。
    世界を読み直すと施設は別のオブジェクトになる。
    """
    handle = modnpc.get(app, str(npc_id), world=world)
    character = getattr(handle, "character", None) if handle is not None else None
    spot = modnpc.facility_of(app, area, facility, world=world)
    return character is not None and spot is not None and getattr(character, "location", None) is spot


def stand_suspect(app, npc_id, area, facility, world=None, write=None):
    """名簿に居なければ組み、その施設に立っていなければ置く。立っていれば True。

    読み直しの最中は `app.world` がまだ前の世界なので、`world` を渡す。
    """
    npc_id = str(npc_id)
    holder = world if world is not None else getattr(app, "world", None)
    roster = getattr(holder, "characters", None)
    if not (isinstance(roster, dict) and npc_id in roster):
        if modnpc.spawn(app, npc_id, world=world, write=write) is None:
            return False
    if stands_at(app, npc_id, area, facility, world=world):
        return True
    return bool(modnpc.place(app, npc_id, area, facility, world=world, write=write))


def drop_suspect(app, npc_id, write=None):
    """世界から降ろし、ローダの控えからも消す。

    層が積まれていない id（注入し直した後・作りかけで落ちた後）でも消せるよう、空の層を積んでから外す。
    """
    npc_id = str(npc_id)
    if not is_suspect_id(npc_id):
        return False
    if not any(layer.get("owner") == OWNER for layer in modnpc.layers(npc_id)):
        modnpc.register(OWNER, npc_id=npc_id)
    modnpc.unregister(OWNER, npc_id, app=app, write=write)
    return True


def settle_down(app, npc_id, area, facility, write=None):
    """事件の人物を、町に残る本物の住人に作り替える。新しい id、作れなければ None。

    残る人物はセーブに書く（`npcs.make_npc`）。
    中身は実体の写し（会話の記憶ごと）。先に降ろすのは、同じ名前が世界に2人居る間を作らないため。
    """
    handle = modnpc.get(app, str(npc_id))
    character = getattr(handle, "character", None) if handle is not None else None
    fields = modnpc.snapshot_of(character) if character is not None else None
    if not isinstance(fields, dict) or not fields.get("name"):
        fields = dict(modnpc.fields_of(str(npc_id)))
    fields = {key: value for key, value in fields.items() if key != "id"}
    config = fields.pop("config", None)
    drop_suspect(app, npc_id, write=write)
    return npcs_make_npc(app, fields, area, facility, config=config, write=write)


def names_in_use(app):
    """世界で使われている人名（人名は世界で1つ。集め方はローダの `modnpc.names_in_use`）。"""
    return set(modnpc.names_in_use(app))
