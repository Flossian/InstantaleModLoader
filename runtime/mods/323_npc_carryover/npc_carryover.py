# -*- coding: utf-8 -*-
r"""別の世界から書き出した NPC を、この世界のロード時に1体ずつ入れる。

書き出しと予約はゲームの外の画面（`tool.py`）でやる。
ここがするのは**予約された世界をロードしたときに、その予約を果たすこと**だけ。

##### いつ入れるか

`InstantaleApp.load_game_new` / `start_game` を包み、**戻った後**に1回。
`120_` と `110_` が名簿を控え直しているのと同じ地点で、
そこでは素データも施設も揃っている（`224_probe_npc_carryover` が地点ごとに数える）。

予約は `state/npc_carryover/pending.json` の `status` で1回きりになる。
セーブには独自キーを足さない（MOD を外しても壊れないため）。

##### 置いた人の残り方

世界への入れ方はローダの `modnpc.create`（雇える ModNPC。TECH.md §5.7）。
`mod:` の id はセーブにも世界の骨格にも残らず、ローダの控え（`state/modnpc/<周回>.json`）にだけ残る。
控えは周回ごとなので、同じ世界で始めた次の主人公には引き継がれない。
版8までは `npcs.make_npc` でセーブに残る本物として作っていて、骨格にも入るので、
次の主人公の世界にも居た（GAME.md §2.32）。
セーブにだけ書く形は採らない。骨格に居ない人物は、初めて話すときの詳細の生成で `KeyError` になる
（VERIFICATION.md §3.106）。
版8までに置いた人はそのまま残す（id を変えると記憶とほかの MOD の記録が切れる）。

控えは置いた時に書くので、保存せずに終えても次のロードで戻る。
控えを書けなかった回のために、**保存されたかどうかは別に控える**（`saved`）。
次のロードで「`placed` なのに `saved` が無く、その NPC も世界に居ない」なら、
その予約は果たされていないので `pending` に戻して置き直す。

保存まで済んだ予約（`saved` 有り）は二度と触らない。

##### 世界から外す

画面の「この世界から外す」は予約の行に印（`carryover.LEAVE_KEY`）を付けるだけで、外すのはここ。
ロードの直後は、ゲームがまだ人物を1人ずつ組み直している（TECH.md §5.7）ので、
選択肢の組み直しのうち、人物が揃って `choices.from_save()` が下りた後の最初の1回で外す。
仲間・会話の相手・戦闘中・出ている選択肢に id が在る・保存の途中は外さず、次のロードまで待つ。
引き抜くと、ゲームがその id を引いたときに `KeyError` になる。
写した記憶（`311_` / `403_`）も一緒に消す。立ち絵のフォルダは残す（同じ名前の人がまた使う）。

##### 誰をどこへ

置き先はダンジョン以外のエリアから引く（実セーブの `size` は
`town` / `village` / `city` / `dungeon` で、実セーブでは 54個中 45個がダンジョン）。
土地を引いてから、その土地の**ギルドか宿を半々で**引く。
旅の者が流れて来た、という位置づけなので、宿に居ても不自然ではない。
どちらも `adventurer_npcs` に載せる（宿でも会話の一覧に出ることは実機で確認済み）。

##### 名前がぶつかったら見送る

検査の主役は予約する画面のほう（ゲームを起動する前に分かる）。
ここに残してあるのは、**予約してからロードするまでの間に生まれた衝突**
― その世界を遊んでいる間にゲームや `320_` が同じ名前の NPC を作る場合 ―
を黙って通さないため。
持ち込む NPC は固有の人物なので勝手に改名しない。
見送ったことは `pending.json` に理由ごと残し、ゲーム内にも1度出す
（黙って出てこないとバグに見える）。

##### 決めたこと（要件確認済み。再検討しない）

| 論点 | 決定 |
| --- | --- |
| 実現形態 | ゲーム内 MOD。書き出しと予約はゲームの外の画面（`tool.py`）、配置はロード時 |
| 取り込み元 | 他世界のセーブ（`saves/<世界名>/savedata.json`）を直接読む。読むだけで書き戻さない |
| 書き出しの持ち方 | 1体1 zip で `state/npc_carryover/<元の世界名>/` に置く。形式はセーブエディタの NPC 移植と同じ |
| 置き先の指定 | 世界名で予約する（`pending.json`）。同名の人物が居るかは予約の時点で突き合わせる |
| 配置先 | ダンジョン以外のエリアを引き、その土地のギルドか宿を半々で引く。旅の冒険者として `adventurer_npcs` に載せる |
| 同名の人物が既に居たら | 予約後に生まれた衝突だけゲーム内で見送り、理由を1度出す。勝手に改名しない |
| 持ち物と装備 | 持ち込まない。id の台帳と値段の経済が世界ごとなので、採り直す意味が薄い |
| 記憶（`311_` / `403_`） | 設定で選べる。zip に同梱して自己完結にし、置き先の世界のファイルへ新しい id で写す |

##### 担当の切り分け

- `403_` の社会関係は**相手の id を鍵にしている**ので、置き先に同じ名前の人物が居ればその id へ付け替え、
  居なければ落とす（`relink_social`）。世界をまたいで同じ人を指せるのは名前だけで、
  取り込みの可否も名前で決めているので、そこに揃える。書くのはこの MOD、読んで会話に載せるのは `403_`
- 似た名前（表記ゆれ・修飾語付き）の改名は `120_` の管轄。こちらが見送るのは完全一致だけで、
  改名されたことに気づいて知らせるところまでがこの MOD の担当

##### MOD を外すと居なくなる

`320_` と同じ性質で、DOC.md に明記してある。入れ直すと控えから戻る。
"""

import datetime
import io
import json
import os
import random

import instantale_modloader as loader
from instantale_modloader import choices, frames, i18n, loads, modnpc, npcs, saving, state as loader_state, ui

from . import carryover

#: ゲーム内の知らせの訳（`lang/<言語>.json`。TECH.md §5.17）。
#: 予約に残す見送りの理由（`reason`）と関係の印はデータなので訳さない。
t = i18n.translator(__file__)

# ---- 設定（既定値は mod.json の "settings" と一致させること。
#      `tools/check_mods.py` が AST で突き合わせる）------------------------
INHERIT_MEMORY = True         # 311_ / 403_ の記録を新しい世界へ写す
INHERIT_RELATIONSHIP = True   # セーブの relationship
INHERIT_LIFE_LOG = True       # セーブの life_log
ANNOUNCE = True               # 到着と見送りをゲーム内の文で知らせる

# ---- 設定にしない定数 ----------------------------------------------------
LOG_BASENAME = "npc_carryover.log"

#: `modnpc` の持ち主の名前。人物の id（`mod:<持ち主>:<鍵>`）と控えの鍵に入るので変えない。
OWNER = "323_npc_carryover"

#: 置き先を引く乱数。MOD 専用にする（ゲーム全体の乱数の並びをずらさない。TECH.md §6.1）。
_rng = random.Random()

#: ロードの入口。新規と続きの両方（名前では決められない。GAME.md §1.3）。
#: 包むのはローダの窓口 `loads`（TECH.md §3.3.21）。
LOAD_KINDS = (loads.LOAD, loads.NEW_GAME)

#: 置けないエリアの `size`。
DUNGEON_SIZE = "dungeon"

#: 初対面に戻すときの関係（実セーブの語彙）。
#: `affinity_text` は配列の形で持つ（文字列でも配列でもゲームは読む。GAME.md §2.25.1）。
FRESH_RELATIONSHIP = {"player": {"affinity": 0,
                                 "affinity_text": ["警戒心がある"],
                                 "relationship": ["初対面"],
                                 "conversation_count": 0}}


def fresh_relationship():
    """`FRESH_RELATIONSHIP` の深い写しの、感情と関係の語をゲームの訳（`i18n.game`）にしたもの。

    英語の世界のセーブの関係は英語で書かれる（`Wary` / `Stranger`。TECH.md §5.17）。
    日本語の世界では `FRESH_RELATIONSHIP` と同じ中身。
    """
    data = json.loads(json.dumps(FRESH_RELATIONSHIP))
    for record in data.values():
        for key in ("affinity_text", "relationship"):
            if isinstance(record.get(key), list):
                record[key] = [i18n.game(word) for word in record[key]]
    return data

#: `carryover.MEMORY_STORES` のうち、相手の id を鍵に持つほう（付け替えが要る）。
SOCIAL_KEY = "social"

#: ゲームの保存。ここを通ったら、予約に `saved` の印を付ける。
SAVE_TARGET = saving.TARGET   # ローダの窓口 `saving` が1枚だけ包む

ARRIVED = i18n.mark("{name}が旅の末に{where}へ流れて来たらしい。")
SKIPPED = i18n.mark("{name}はこの世界に同名の人物が居るため現れなかった。")
LEFT = i18n.mark("{name}はこの世界を去った。")
STAYING = i18n.mark("{name}は仲間か、会話か戦闘の途中なので、まだこの世界から外していない。"
                    "別れて会話や戦闘を終え、保存して読み直すと外れる。")
DEAD = i18n.mark("{name}は元の世界で既に亡くなっているため現れなかった。")
#: 知らせの `{name}` に入れる名前の括り。
QUOTED_NAME = i18n.mark("「{name}」")
#: 知らせの `{where}`。「〈エリア名〉の〈施設名〉」。
PLACE = i18n.mark("{area}の{spot}")
#: エリアの名前が読めなかったときの `{area}`。
SOMEWHERE = i18n.mark("どこかの町")

#: 仲間の印（`relationship.player.relationship`。GAME.md §2.18）。持ち込むときに外す。
#: 外すときはゲームの訳の表の形の全部（`i18n.game_forms`）と比べる。英語の世界の語は測っていない（表に行が無い）。
PARTY_MARK = "同行中"

#: 施設の名前が読めなかったときに `{where}` の後ろへ入れる語。
#: 鍵は `carryover.PLACEABLE_TYPES`。
#: 名前が在るならそちらを出す（「灰の交易都市の灯り亭」であって
#: 「灰の交易都市の宿」ではない）。
KIND_WORDS = {"guild": i18n.mark("ギルド"), "inn": i18n.mark("宿")}

#: 世代をまたいで持つものの置き場（TECH.md §3.5）。
#:
#: `apply()` は1プロセスで何度も呼ばれる。
#: 閉包に持たせると、注入し直した瞬間に前の世代の中身が消える
#: （ロードの後、画面が出る前に注入し直しが走ることがある。VERIFICATION_LOG.md §2.81）。
#: 到着の知らせは**ロードの後・最初の選択肢の組み直し**まで持ち越すものなので、
#: その間に世代が変わっても残る場所に置く。
STORE_ATTR = "_instantale_npc_carryover"


def _store():
    """世代をまたぐ入れ物。プロセスに1つ（足りない鍵と型の変わった鍵だけ埋める。TECH.md §3.5）。"""
    return loader_state.process_store(STORE_ATTR, {"words": [], "leaving": []})


def apply(ctx):
    write = ctx.logger(LOG_BASENAME)
    # `ctx` の値は `apply()` の間だけ（フック実行時には読めない）。
    # 場所は今のうちに控える。
    state_dir = ctx.state_dir
    # ロードの後、最初に選択肢が組み直される瞬間まで持ち越す言付け。
    # 閉包ではなくプロセスに持たせる（注入し直しを跨ぐ。TECH.md §3.5）。
    pending_words = _store()["words"]
    # 「この世界から外す」を頼まれている世界の名前（ロードで入れ、外すのを1度試したら空にする）。
    leaving = _store()["leaving"]

    # 持ち込んだ人はローダが控えから戻す（ロードと、読み直さない注入し直しのとき）。
    # 予約を果たす `on_load` より先に戻っている（`World.__init__` の中）ので、居る人を置き直さない。
    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, hireable=True, write=write)

    # ================================================== 置き先を選ぶ
    def placeable_spots(app):
        """ダンジョン以外のエリアにあるギルドと宿。

        `[(エリア, エリアid, 施設id, 種別)]`。並びは毎回同じにする
        （引くのは乱数だが、候補そのものが実行のたびに入れ替わらないように）。
        """
        found = []
        for area_id, area in (ui.world_areas(app) or {}).items():
            # 実行時の `Area.size` は読めないので、セーブ側から引くローダの1か所に任せる（GAME.md §2.7）。
            if ui.area_size(app, area_id) == DUNGEON_SIZE:
                continue
            for node in ui.nodes_of(area):
                for key, facility in ui.facilities_of(node).items():
                    kind = ui.facility_type_of(facility)
                    if kind in carryover.PLACEABLE_TYPES:
                        found.append((area, str(area_id), str(key), kind,
                                      facility))
        found.sort(key=lambda row: (int(row[1]) if row[1].isdigit() else 0,
                                    row[3], row[2]))
        return found

    def pick_spot(app):
        """置き先を1つ引く。土地を引いてから、その土地のギルドか宿を引く。

        施設から直に引かないのは、宿を2つ持つ土地があるため
        （実データ 33件中2件）。そこだけ宿が2倍出ることになる。
        土地 → 種別 → 施設 の順なら、**どの土地でもギルドと宿が半々**になる。

        旅の者としてやって来る設定なので、宿に居ても不自然ではない（VERIFICATION.md §3.44）。
        """
        spots = placeable_spots(app)
        if not spots:
            return None
        areas = sorted({spot[1] for spot in spots})
        area_id = _rng.choice(areas)
        here = [spot for spot in spots if spot[1] == area_id]
        kinds = sorted({spot[3] for spot in here})
        kind = _rng.choice(kinds)
        return _rng.choice([spot for spot in here if spot[3] == kind])

    def where_text(area, facility, kind):
        """到着の知らせに書く場所。「〈エリア名〉の〈施設名〉」。

        施設の名前を出すのは、種別の語（「ギルド」）だけだと
        その町にギルドが1つでも「どこの」が伝わらないため。
        名前を持たない施設も居るので、読めなければ種別の語で埋める。
        """
        where = frames.attr(area, "name", "") or t(SOMEWHERE)
        spot = frames.attr(facility, "name", "")
        if not isinstance(spot, str) or not spot.strip():
            spot = t(KIND_WORDS.get(kind, KIND_WORDS["inn"]))
        return t(PLACE, area=where, spot=spot)

    # ================================================== 項目を整える
    def drop_belongings(fields):
        """持ち物と装備は持ち込まない。落とした数を返す。

        ##### なぜ持ち込まないのか

        アイテムの id は世界ごとの台帳（`index['item']`）で振られる。
        持ち込むなら置き先の台帳で採り直さないと、ゲームが次に配る id と
        衝突して上書きで消える。
        採り直し自体はできる（`ids.claim`）が、**持ち込む価値に対して
        管理が重い** ― 品物は世界の経済（§2.13）に紐づいた値段を持っていて、
        別の世界へ移すと釣り合いの根拠が無くなる。

        持ってこないと決めれば、台帳を触る必要そのものが消える。

        ##### 装備はそもそも空

        実データ5世界 369体の `equipments` は**全て空**だった。
        素のゲームは NPC に装備を持たせない。
        持ち物のほうは 28体（7.6%）が持っている。
        """
        dropped = len(fields.get("inventory") or {})
        fields["inventory"] = {}
        fields["equipments"] = {}
        return dropped

    def place_images(package, world, name):
        """zip の画像を置き先の世界へ展開する。`{鍵: 新しいパス}` を返す。

        置き場は `worlds/<世界>/characters/<名前>/`（`image_src` が指す先）。
        書けなければ空を返し、`image_src` は全部 None にする
        （元の世界の絶対パスを残すと、その世界を消した瞬間に切れる）。
        """
        if not package.images:
            return {}
        folder = carryover.characters_dir(world, name)
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            write("images: cannot make {}: {}".format(folder, exc))
            return {}
        written = {}
        for entry, blob in package.images.items():
            # zip の中の名前は信頼しない（`read_package` が既にファイル名だけに
            # 落としているが、書く直前にもう一度確かめる）。
            safe = os.path.basename(entry)
            if not safe:
                continue
            path = os.path.join(folder, safe)
            try:
                with io.open(path, "wb") as fh:
                    fh.write(blob)
                written[safe] = path
            except OSError as exc:
                write("images: cannot write {}: {}".format(path, exc))
        return written

    def rewrite_image_src(fields, written):
        """`image_src` の各値を、展開した先の絶対パスへ貼り替える。

        元は絶対パス（実セーブで確認）なので、ファイル名だけを取って
        置き先のフォルダに繋ぎ直す（エディタの `RewriteImageSrc` と同じ）。
        """
        src = fields.get("image_src")
        if not isinstance(src, dict):
            return
        for key, value in list(src.items()):
            if not isinstance(value, str) or not value:
                src[key] = None
                continue
            src[key] = written.get(os.path.basename(value.replace("\\", "/")))

    def drop_party_mark(fields):
        """主人公との関係から「同行中」を外す。外して空になったら「初対面」。

        元の世界で仲間だった人は `['同行中']` のまま出ている。
        置き先では仲間の名簿に居ないのに、エリア移動の分岐はこの配列だけを読む（GAME.md §2.18）。
        """
        player = npcs.player_row(fields)
        marks = player.get("relationship") if player is not None else None
        party_marks = i18n.game_forms(PARTY_MARK)
        if not isinstance(marks, list) or not any(mark in party_marks for mark in marks):
            return
        kept = [mark for mark in marks if mark not in party_marks]
        player["relationship"] = kept or list(fresh_relationship()["player"]["relationship"])
        write("    relationship: dropped {!r}".format(PARTY_MARK))

    def prepare(app, package, inherit, world):
        """`modnpc.create` に渡す項目を作る。`(項目, config)`。

        足りない項目は `modnpc` のひな型（`NEW_NPC_TEMPLATE`）が埋める。
        ここでするのは値の入れ替えだけ。
        """
        fields = json.loads(json.dumps(package.npc))     # 深い複製
        config = fields.pop("config", None)
        fields.pop("id", None)
        # 場所は `modnpc.create` が置き先で埋める。
        # `location`（いま居る場所）はエディタと同じく空に戻す。
        fields["location"] = {"area": None, "node": None, "facility": None}
        fields.pop("current_area", None)
        fields.pop("current_location", None)
        fields.pop("initial_location", None)
        fields["display_position_in_battle"] = None
        if not inherit.get("relationship", INHERIT_RELATIONSHIP):
            fields["relationship"] = fresh_relationship()
        drop_party_mark(fields)
        if not inherit.get("life_log", INHERIT_LIFE_LOG):
            fields["life_log"] = []
        dropped = drop_belongings(fields)
        written = place_images(package, world, fields.get("name") or "")
        rewrite_image_src(fields, written)
        write("    prepared: dropped {} item(s), images={}".format(
            dropped, len(written)))
        return fields, config if isinstance(config, dict) else {}

    # ================================================== 記憶を写す
    def relink_social(app, record):
        """`403_` の社会関係を置き先の世界向けに直す。`(記録, 落とした件数)`。

        ##### なぜ付け替えが要るのか

        `403_` の記録は**相手の id を鍵にしている**:

            {"name": "<持ち込む NPC>",
             "relations": {"9": {"name": "<元の世界の相手>", "relationship": ...}}}

        この `"9"` は元の世界の id で、置き先では別人か、誰も居ない。
        そのまま写すと、赤の他人についての記憶を持ったことになる。

        ##### 相手は名前で引き直す

        世界をまたいで同じ人を指せるのは名前だけ
        （id は世界ごとの台帳で振られる）。
        置き先に同じ名前の人物が居ればその id へ付け替え、
        居なければその項は落とす。

        名前で引くのはこの MOD 全体の前提と同じで、
        取り込みの可否も名前の一致で決めている（`bring_in`）。
        置き先に同名の別人が居る場合は、その別人に関係が付く。
        名前より確かな手がかりがセーブに無いので、ここは割り切る。
        """
        relations = record.get("relations")
        if not isinstance(relations, dict) or not relations:
            return record, 0
        by_name = {}
        for other_id, other in npcs.save_npcs(app).items():
            name = other.get("name") if isinstance(other, dict) else None
            if isinstance(name, str) and name:
                by_name.setdefault(name, str(other_id))
        kept, dropped = {}, 0
        for relation in relations.values():
            name = relation.get("name") if isinstance(relation, dict) else None
            found = by_name.get(name) if isinstance(name, str) else None
            if found is None:
                dropped += 1
                continue
            kept[found] = relation
        fresh = dict(record)
        fresh["relations"] = kept
        return fresh, dropped

    def carry_memories(app, package, world, npc_id):
        """`311_` / `403_` の記録を、置き先の世界の控えへ新しい id で書く。

        相手がこのプロセスで控えを持っていれば、相手の `WorldStore` を通して書く
        （`state.owner_of`。錠とキャッシュが相手と同じになる）。ファイルを直に書くと、
        その世界を既に読んでいた相手が次に保存したとき、持ち込んだ記憶が消える。
        持っていなければファイルを書く。書き方は相手と同じ「隣に作ってから差し替える」。
        相手が入っていなければ何もしない（空のフォルダを作らない。TECH.md §3.11）。
        """
        done = []
        for dirname, key in carryover.MEMORY_STORES:
            record = package.extra.get(key)
            if not isinstance(record, dict):
                continue
            if key == SOCIAL_KEY:
                record, dropped = relink_social(app, record)
                if dropped:
                    write("    memory: dropped {} relation(s) whose other "
                          "side is not in this world".format(dropped))
            owner = loader_state.owner_of(dirname)
            if owner is not None:
                with owner.lock:
                    owner.load(world)[str(npc_id)] = record
                    saved = owner.save(world)
                if saved:
                    done.append(dirname)
                else:
                    write("    memory: cannot write {} for {}".format(dirname, world))
                continue
            folder = os.path.join(state_dir, dirname)
            if not os.path.isdir(folder):
                continue                # その MOD を入れていない
            path = os.path.join(folder, loader_state.world_filename(world))
            # 「無い」と「在るのに読めない（一時のロック・壊れた）」を分ける。読めないのに空とみなして書くと、
            # その世界の全員の記憶が持ち込んだ1人だけになる。読めなければ書かずに見送る。
            exists = os.path.exists(path)
            data = loader.read_json(path, None, report=ctx.log_exc)
            if exists and not isinstance(data, dict):
                write("    memory: cannot read {}; {} was not written".format(path, dirname))
                continue
            data = data if isinstance(data, dict) else {}
            data[str(npc_id)] = record
            if loader.write_json(path, data, report=ctx.log_exc):
                done.append(dirname)
            else:
                write("    memory: cannot write {}".format(path))
        if done:
            write("    memory: carried {} for {}".format(", ".join(done), npc_id))
        return done

    def drop_memories(world, npc_id):
        """`carry_memories` が写した記録を消す。書き方も同じ（相手の控えが在ればそれを通す）。"""
        for dirname, _key in carryover.MEMORY_STORES:
            owner = loader_state.owner_of(dirname)
            if owner is not None:
                with owner.lock:
                    if owner.load(world).pop(str(npc_id), None) is not None and not owner.save(world):
                        write("    memory: cannot write {} for {}".format(dirname, world))
                continue
            path = os.path.join(state_dir, dirname, loader_state.world_filename(world))
            data = loader.read_json(path, None, report=ctx.log_exc) if os.path.exists(path) else None
            if isinstance(data, dict) and data.pop(str(npc_id), None) is not None:
                if not loader.write_json(path, data, report=ctx.log_exc):
                    write("    memory: cannot write {}".format(path))

    # ================================================== 世界から外す
    def held_by(app, npc_id, buttons):
        """いま外すとゲームが引けなくなる理由。無ければ空。"""
        if getattr(app, modnpc.SAVING_ATTR, None) is not None:
            return "saving"
        if ui.battle_flags(app):
            return "in a battle"
        if modnpc.talking_with(app) == npc_id:
            return "in a conversation"
        if npc_id in ui.party_member_ids(app):
            return "in the party"
        variables = getattr(app, "game_variables", None)
        variables = variables if isinstance(variables, dict) else {}
        for attr in modnpc.SAVED_PARTY_ATTRS + modnpc.SAVED_BATTLE_LISTS:
            for store in (getattr(app, attr, None), variables.get(attr)):
                if isinstance(store, (dict, list, tuple)) and any(
                        str(ui.element_id(member)) == npc_id for member in store):
                    return "in " + attr
        shown = [buttons] + [where for attr in modnpc.SAVED_CHOICE_ATTRS
                             for where in (getattr(app, attr, None), variables.get(attr))]
        for entries in shown:
            for entry in entries if isinstance(entries, list) else ():
                # セーブから戻った直後の spec は辞書のまま（`ui.spec_args` はオブジェクトだけを読む）
                spec = ui.spec_of(entry)
                args = spec.get("args") if isinstance(spec, dict) else ui.spec_args(entry)
                if any(str(arg) == npc_id for arg in args or ()):
                    return "on the choices"
        return ""

    def send_off(app, world, buttons):
        """「この世界から外す」を頼まれた人を外す。知らせの文を返す。"""
        try:
            rows = carryover.load_pending(state_dir, strict=True)
        except carryover.PendingUnreadable as exc:
            write("WARN leave: the reservations cannot be read ({}); nobody was taken out".format(exc))
            return []
        words, changed = [], False
        for row in rows:
            if (not row.get(carryover.LEAVE_KEY) or not carryover.can_leave(row)
                    or row.get("target_world") != world):
                continue
            npc_id = str(row["npc_id"])
            name = t(QUOTED_NAME, name=ui.character_name(app, npc_id, limit=None, fallback=row.get("name") or ""))
            reason = held_by(app, npc_id, buttons)
            if reason:
                write("  {}: asked to leave, but {}; waiting for the next load".format(npc_id, reason))
                words.append(t(STAYING, name=name))
                continue
            modnpc.unregister(OWNER, npc_id, app=app, write=write)
            drop_memories(world, npc_id)
            row["status"] = carryover.LEFT
            row.pop(carryover.LEAVE_KEY, None)
            row["left_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            changed = True
            write("  {} ({}): taken out of {}".format(row.get("name"), npc_id, world))
            words.append(t(LEFT, name=name))
        if changed and not carryover.save_pending(state_dir, rows):
            # 印が残るので、次のロードでもう一度ここを通って印だけ済む
            write("WARN leave: could not record who left")
        return words

    # ================================================== 予約を果たす
    def names_in_world(app):
        """いま世界で使われている名前（ほかの MOD の人物も含む。集め方はローダの `modnpc.names_in_use`）。"""
        return set(modnpc.names_in_use(app))

    def bring_in(app, row, world):
        """予約1件を果たす。`(果たしたか, 言付け)`。"""
        path = carryover.package_path(state_dir, row)
        package = carryover.read_package(path)
        if package is None:
            row["status"] = carryover.SKIPPED
            row["reason"] = "zip を読めない"
            write("  {}: cannot read {}".format(row.get("name"), path))
            return False, ""
        name = package.name
        if npcs.is_dead(package.npc):
            # 元の世界で死んでいた（`config['is_dead']`。GAME.md §2.22）。生き返らせない。
            row["status"] = carryover.SKIPPED
            row["reason"] = "死亡"
            write("  {}: skipped; they are dead in the original world".format(name))
            return False, t(DEAD, name=t(QUOTED_NAME, name=name))
        if name in names_in_world(app):
            row["status"] = carryover.SKIPPED
            row["reason"] = "同名の人物が居る"
            write("  {}: skipped; the world already has that name".format(name))
            return False, t(SKIPPED, name=t(QUOTED_NAME, name=name))

        spot = pick_spot(app)
        if spot is None:
            write("  {}: no place to put them (no guild or inn outside "
                  "a dungeon)".format(name))
            return False, ""            # 予約は `pending` のまま残す
        area, area_id, facility_id, kind, facility = spot

        inherit = row.get("inherit") if isinstance(row.get("inherit"), dict) else {}
        fields, config = prepare(app, package, inherit, world)
        npc_id = modnpc.create(app, OWNER, fields, area_id, facility_id,
                               config=config, write=write)
        if npc_id is None:
            write("  {}: could not be created".format(name))
            return False, ""
        renamed = ui.character_name(app, npc_id, limit=None, fallback=name)
        if renamed and renamed != name:
            # `modnpc.create` は `World.generate_character` を通る。
            # `120_fix_npc_name_collision` はそこを包んでいて、
            # **似た名前**（表記ゆれ・修飾語付き・姓名の片方一致）なら改名する。
            # 完全一致はこちらが先に見送るので当たらないが、似た名前は通る。
            # 勝手に直しはしない（あちらの判断には根拠がある）が、
            # 別名で現れたことは必ず残す ― 黙っていると別人が来たように見える。
            write("  {} arrived as {!r}; another mod renamed them "
                  "(120_ renames names that look like an existing one)"
                  .format(name, renamed))
            ctx.log("npc carryover: {} was renamed to {} on arrival"
                    .format(name, renamed), level="WARN")
            name = renamed
        if inherit.get("memory", INHERIT_MEMORY):
            carry_memories(app, package, world, npc_id)

        row["status"] = carryover.PLACED
        row["npc_id"] = npc_id
        row["placed_area"] = area_id
        row["placed_facility"] = facility_id
        write("  {}: placed as {} at area {} / facility {} ({})".format(
            name, npc_id, area_id, facility_id, kind))
        return True, t(ARRIVED, name=t(QUOTED_NAME, name=name),
                       where=where_text(area, facility, kind))

    def unsaved(app, rows, world):
        """置いたが保存されずに終わった予約。`pending` に戻した数を返す。

        見分け方は3つ揃ったとき ― `placed` で、`saved` の控えが無く、
        その NPC が世界に居ない。
        保存まで済んだ予約（`saved` 有り）は触らない
        （後から消したのはプレイヤーの意思）。
        """
        here = names_in_world(app)
        back, caught_up = 0, []
        for row in rows:
            if (row.get("status") != carryover.PLACED
                    or row.get("target_world") != world
                    or row.get("saved") or row.get(carryover.LEAVE_KEY)):
                continue
            if row.get("name") in here:
                # 居る＝ローダの控えから戻った（版8までに置いた人ならセーブから）。
                # 印が遅れているだけなので追いつかせる。
                row["saved"] = datetime.datetime.now().isoformat(timespec="seconds")
                caught_up.append(row.get("name"))
                continue
            write("  {}: placed last time but never saved; "
                  "putting the reservation back".format(row.get("name")))
            row["status"] = carryover.PENDING
            for key in ("npc_id", "placed_area", "placed_facility"):
                row.pop(key, None)
            back += 1
        if caught_up:
            write("  already in the world, marking as saved: {}".format(
                "、".join(str(name) for name in caught_up)))
        return back + len(caught_up)

    def run(app, world, label):
        """この世界に予約されているものを全部果たす。"""
        try:
            rows = carryover.load_pending(state_dir, strict=True)
        except carryover.PendingUnreadable as exc:
            write("WARN {}: the reservations cannot be read ({}); nothing brought in".format(label, exc))
            return
        if any(row.get(carryover.LEAVE_KEY) and carryover.can_leave(row)
               and row.get("target_world") == world for row in rows):
            leaving[:] = [world]
        returned = unsaved(app, rows, world)
        if returned and not carryover.save_pending(state_dir, rows):
            write("WARN {}: could not write the reservations back".format(label))
        mine = [row for row in rows
                if row.get("status") == carryover.PENDING
                and row.get("target_world") == world]
        if not mine:
            return
        write("== {} ({}): {} reservation(s)".format(world, label, len(mine)))
        words = []
        for row in mine:
            try:
                _done, said = bring_in(app, row, world)
            except Exception:
                ctx.log_exc("npc carryover: bringing one in failed")
                continue
            if said:
                words.append(said)
        if not carryover.save_pending(state_dir, rows):
            write("WARN {}: could not record the placed reservations".format(label))
        if ANNOUNCE and words:
            pending_words.extend(words)

    # ================================================== フック
    def on_load(call):
        # 例外は窓口 `loads` が記録する（TECH.md §3.3.21）。
        app, label = call.app, call.label
        del leaving[:]              # 前に読んだ世界の分は持ち越さない
        if app is not None:
            world = loader_state.world_key(app)
            if world and world != loader_state.UNKNOWN_WORLD:
                run(app, world, label)
            else:
                write("{}: the world has no name yet; "
                      "nothing brought in".format(label))

    owner = ctx.mod_name or OWNER
    loads.on(owner, ctx, LOAD_KINDS, after=on_load, write=write)

    def new_game_before(call):
        """新しい主人公を始める前に、その世界で置いた予約を「終了」にする（`carryover.end_reservations`）。"""
        world = getattr(call, "world", None)
        if not world:
            return
        try:
            rows = carryover.load_pending(state_dir, strict=True)
        except carryover.PendingUnreadable as exc:
            write("WARN {}: the reservations cannot be read ({}); none ended".format(world, exc))
            return
        ended = carryover.end_reservations(
            rows, world, datetime.datetime.now().isoformat(timespec="seconds"))
        if not ended:
            return
        if carryover.save_pending(state_dir, rows):
            write("{}: a new protagonist started; ended {} placed reservation(s): {}".format(
                world, len(ended), "、".join(ended)))
        else:
            write("WARN {}: could not end the placed reservations".format(world))

    # 同じ持ち主の登録は差し替わるので、`on_load`（後の処理）とは別の名で登録する。
    loads.on(owner + ":new_game", ctx, (loads.NEW_GAME,), before=new_game_before, write=write)

    def save_after(call):
        """保存が済んだら、置いた予約に印を付ける（ローダの窓口 `saving`）。"""
        app = call.app
        world = loader_state.world_key(app) if app is not None else ""
        try:
            rows = carryover.load_pending(state_dir, strict=True)
        except carryover.PendingUnreadable as exc:
            write("WARN save: the reservations cannot be read ({}); not stamped".format(exc))
            return
        stamped = []
        for row in rows:
            if (row.get("status") == carryover.PLACED
                    and row.get("target_world") == world
                    and not row.get("saved")):
                row["saved"] = datetime.datetime.now().isoformat(
                    timespec="seconds")
                stamped.append(row.get("name"))
        if stamped:
            if carryover.save_pending(state_dir, rows):
                write("saved: {} now live in {}".format(
                    "、".join(str(name) for name in stamped), world))
            else:
                write("WARN save: could not stamp {} as saved".format(
                    "、".join(str(name) for name in stamped)))

    saving.on(owner, ctx, after=save_after, write=write)

    def refresh_choice_buttons(self, buttons):
        if leaving and choices.ready(self) and not choices.from_save():
            world = leaving[0]
            del leaving[:]          # 試すのは1回のロードに1度
            if loader_state.world_key(self) == world:
                pending_words.extend(send_off(self, world, buttons))
        # 言付けはロードの直後ではなく、画面が出来てから出す。
        if pending_words:
            words, pending_words[:] = list(pending_words), []
            for text in words:
                try:
                    self.add_text(text)
                except Exception:
                    ctx.log_exc("npc carryover: cannot say it in game")

    # 選択肢と押下はローダの窓口 `choices`（TECH.md §3.3.14）に預ける。
    choices.provide(ctx, None, refresh=refresh_choice_buttons)

    ctx.log("npc carryover: installed (state: {})".format(
        carryover.carryover_dir(state_dir)))
