# -*- coding: utf-8 -*-
"""MOD が持つ NPC と、正規 NPC への被せ。

`npcs.make_npc`（GAME.md §2.23）が作るのは**セーブに残る本物**で、
MOD を外しても世界に残る。
こちらはその裏返しで、**ゲームが id で引く場所に現れない** NPC を MOD の側が丸ごと持つ。
残さないのは機械的な参照（`npcs` の項目・`party`・ボタンの引数・敵の辞書）で、
ほかの住人の記憶に残る名前は消さない（TECH.md §5.7「残る足跡」）。
同じ仕掛けを正規 NPC の上に被せれば、本物の素データを書き換えずに拡張できる。

##### 2つの使い方が1つの登録簿に乗る

| 対象 | id | 実体 | 保存のとき |
|---|---|---|---|
| MOD の NPC | `mod:<持ち主>:<鍵>` | ここで組む | 実体を控えに写し、名簿と素データの反復から隠す |
| 正規の NPC | ゲームの整数の id | ゲームのもの | 何もしない（層は頼み文とフックにだけ効く） |

どちらも「id に層を積む」という同じ形になる。
層（`register` の1回）は MOD 1本ぶんの登録で、同じ id に複数の MOD が積める。
持ち主（`owner`）が同じ層は積み重ならず差し替わるので、注入し直しても増えない。

##### なぜ id を文字列にするのか

`ids.claim` で採るとセーブの採番台帳（`index['npc']`）が進み、足跡が残る。
かといって適当な整数を振ると、ゲームが次の町を生成するときに同じ番号を踏む
（GAME.md §2.23 の事故）。
ゲームの採番は整数の連番なので、文字列にすれば名前空間が分かれて両方を避けられる。
`world.characters` は辞書なので、文字列の鍵でも載る。

##### 関所は1箇所

id で引かれる場所に残さないことを守っているのは、**保存の直前に引き上げる**ことだけ。
その関所を MOD ごとに持つと、MOD が増えるほど漏れる口が増える。
`install(ctx)` が包むのは1箇所で、どの MOD から呼ばれても1つしか立たない
（登録簿が空なら何もせずに素通しする）。

引き上げる先は4つあり、**名簿と素データだけでは足りない**:

| 器 | なぜ |
|---|---|
| `world.characters` | 保存が舐めて書く |
| `save_data_dict['npcs']` / `world_dict['npcs']` | 素データの写し |
| 自由入力の `PhaseSpec` | `args` に id が載る（`SAVED_SPEC_ATTRS`） |
| 選択肢（`buttons` / `buttons_backup` / …）と会話の続き | 実行中の値は**落とさない**。セーブのファイルに書く写しから外して `<周回の鍵>.talk` に控え、読み込みで戻す（「会話の続き」の節） |
| パーティ（`ui.party_stores`）と戦闘中の敵 | 名簿と同じく id の並び |

##### 何を差し替えられるか

| 登録するもの | 効く場所 |
|---|---|
| `fields` | MOD の NPC を組むときの初期値（控えの写しが在ればそちらが勝つ） |
| `on["conversation_start"]` / `["conversation_end"]` | 会話の開始・要約の後 |
| `prompt` | 会話の頼み文を組む直前（`llm_manager:conversation_*` の引数） |
| `on["detail"]` / `["detail_done"]` | 詳細生成（`ensure_npc_detail_generated`）の前と後 |
| `on["image"]` | 立ち絵の作り直し |
| `on["world"]` | セーブを読んだ直後。建て直すならここ |
| `on["save"]` | 保存の直前と直後 |

`fields` は**セーブの項目名**（`npcs.NEW_NPC_TEMPLATE` の33項目）で受ける。
`Character` 側で名前が違うものは `FIELD_TO_ATTR` が吸収する。

##### 真実は実体1つ

値の変換も戻しもしない。MOD の NPC は実体に直接書き、保存のたびにローダが実体を控えへ写す
（正規 NPC でゲームがやっている保存を、場所を変えてやる）。
正規 NPC の項目を書けばそれは本物の変更で、ゲームがセーブに書く。
「セーブに残さず画面上だけ変える」機構は持たない（往復の機構は同期の穴を作るので外した）。
頼み文だけに効かせるなら `notes` / `prompt`。

##### パーティ

**パーティ加入は既定でできない**（関所が断る）。
仲間は `save_data_dict['npcs']` に素データが在ることが前提で（実セーブで確認）、
ここで組む NPC はそこに出ない。
雇える人物にするなら `hireable=True` で登録する（下の「雇える人物」）。

##### 雇える人物（`hireable=True`）

冒険者のように、雇う・連れ歩く・別れるをゲームの処理のまま通す人物。`adopt` でまとめて登録する。

| | 既定 | `hireable=True` |
|---|---|---|
| 組み立て | `build`（`Character` を直に） | ゲームの `World.generate_character`。HP・持ち物・装備も本物の NPC と同じに戻る |
| 居場所 | MOD が `place` で決める | ゲームが動かす。控えは実体の居場所に合わせる（`_sync_spot`） |
| パーティ | 断る | 通す。保存の間は外し、並び順を控え、ロードの途中で戻す |
| ギルドの名簿（`adventurer_npcs`） | 載せない | `enroll` で載せる。保存の間は外し、ロードで戻す |

セーブと世界の骨格には残らないので、MOD を外すと仲間からも街からも居なくなる。

##### 戦闘

ここで組んだ人物も、特定の相手との戦闘（`BattleStartManager(app, 'specific', [id])`）の敵にできる。
**先に詳細生成（`generate_npc_detail` か、会話の直前の `ensure_npc_detail_generated`）を通すこと。**
HP・スキルが埋まらないまま戦闘に出すと落ちる（素の住人でも同じ。GAME.md §2.23）。

戦闘の途中の保存には、ゲームが敵の中身を名前の鍵で書く（`current_enemy_data`）。id は入らない。
読み直すとゲームはそこから敵を組むので、**続きの戦闘の敵は名簿の人物とは別の実体で、`id` は None**。
倒しても名簿の人物の HP は減らず、勝敗は MOD が戦闘の終わり（窓口 `battles`）で受ける。

##### 控えはローダが持つ

`state\\modnpc\\<世界>.json` に、持ち主ごとに MOD の NPC の 存在・置き場所・実体の写し を控える。
世界を読み直すと、その持ち主の層が登録されているものだけ組み直して置く（`restore_world`）。
MOD を外せば何も戻らない。MOD 固有の続き（例えば出資の帳簿）は `state.WorldStore` で MOD が持つ。
"""

import copy
import hashlib
import inspect
import json
import sys
import threading
import uuid

from . import _layered, _savecopy, frames, i18n, items, log, log_exc, log_unrepeated, npcs, patch, state, ui


#: MOD の NPC の id の接頭辞。
#: ゲームの採番は整数の連番なので、ここが被ることはない。
PREFIX = "mod:"

#: 登録簿の置き場所。
#: `apply()` は1プロセスで何度も呼ばれる（TECH.md §3.5）ので、
#: モジュールのグローバルではなく `sys` に置いて注入をまたがせる。
REGISTRY_ATTR = "_instantale_modnpc_registry"

#: 関所を立てた世代の控え。同じ世代で二度立てない。
INSTALLED_ATTR = "_instantale_modnpc_installed"

#: 保存の間、MOD の NPC を名簿の**反復**から隠すか。
#: 最初は名簿から外していたが、外している窓（実機で約0.5秒。保存は別スレッド）の間は
#: ゲーム自身のコードもその id を引けず、`ConversationStartManager.__init__` と
#: `resolve_conversation` が `KeyError` で落ちた。
#: いまは `world.characters` を `_RosterView`（反復では隠し、id では引ける）に
#: 差し替えるので、窓は無い。保存が名簿を読まないと分かれば False にしてよい。
#: 切り替えは `settings/loader.json` の `"modnpc_lift_roster"`（`install` が注入のたびに読む）。
#: 元は `229_probe_mod_npc` の設定がこの旗を書き換えていて、229 を入れている間は
#: ModNPC を使う全 MOD（`330_` など）に効いていた。ローダ全体の旗なのでローダの設定へ移した。
LIFT_ROSTER = True

#: `settings/loader.json` で `LIFT_ROSTER` を決める鍵。無ければ既定（True）。
LIFT_ROSTER_FLAG = "modnpc_lift_roster"


class _RosterView(dict):
    """保存の間だけ `world.characters` に成り代わる名簿。

    **格納しているのは見せる分だけ**なので、反復・`len`・`dict(view)`・`json` の
    どれで舐めても MOD の NPC は出ない（dict の C レベルの複製は `items()` を
    呼ばず内部の格納を写すので、隠し方を Python 側の `items()` だけに頼れない）。
    隠した分は `hidden` に持ち、id で引く読み（`[]` / `get` / `in`）だけそこへ落ちる。
    保存が名簿を舐めて書く経路でも書かれず（実機: 舐めている。
    来訪者を残すと `AttributeError` で保存が落ち、外すと通った）、
    その間にゲームが id で引いても `KeyError` にならない。
    書き込みは元の辞書にも通す（保存中に生まれた NPC を失わない）。
    隠している id と MOD の NPC への書き込みは、見せる側には入れない（保存に焼かれる）。
    `clear` が消すのは見えている分だけ。反復して集めてから空にする側は、隠した分を知らない。
    隠した分まで扱う側は `source` を読み、`clear_all` で空にする（`ui.whole_store`）。
    """

    def __init__(self, source, hidden_ids):
        hidden = set(hidden_ids)
        dict.__init__(self, {k: v for k, v in source.items() if k not in hidden})
        self.source = source
        self.hidden = {k: source[k] for k in hidden if k in source}

    def __getitem__(self, key):
        try:
            return dict.__getitem__(self, key)
        except KeyError:
            return self.hidden[key]

    def get(self, key, default=None):
        if dict.__contains__(self, key):
            return dict.__getitem__(self, key)
        return self.hidden.get(key, default)

    def __contains__(self, key):
        return dict.__contains__(self, key) or key in self.hidden

    def __setitem__(self, key, value):
        if key in self.hidden or is_mod_npc(key):
            self.hidden[key] = value
        else:
            dict.__setitem__(self, key, value)
        self.source[key] = value

    def __delitem__(self, key):
        if dict.__contains__(self, key):
            dict.__delitem__(self, key)
        self.hidden.pop(key, None)
        self.source.pop(key, None)

    def pop(self, key, *default):
        found = dict.__contains__(self, key) or key in self.hidden
        if not found:
            if default:
                return default[0]
            raise KeyError(key)
        value = self[key]
        del self[key]
        return value

    def popitem(self):
        for key in reversed(list(dict.keys(self))):
            return key, self.pop(key)
        raise KeyError("popitem(): dictionary is empty")

    def clear(self):
        for key in list(dict.keys(self)):
            del self[key]

    def clear_all(self):
        """隠した分も含めて空にする。"""
        dict.clear(self)
        self.hidden.clear()
        self.source.clear()

    def setdefault(self, key, default=None):
        if key in self:
            return self[key]
        self[key] = default
        return default

    def update(self, *args, **kwargs):
        for key, value in dict(*args, **kwargs).items():
            self[key] = value

    def __repr__(self):
        return "RosterView({} visible, {} hidden)".format(
            dict.__len__(self), len(self.hidden))


#: セーブの項目名 → `Character` の属性名。
#: 2つだけ名前が違う（`npcs.CHARACTER_KWARGS` の注記）。
FIELD_TO_ATTR = {"ability_scores": "original_ability_scores",
                 "knowledge": "knowledges"}

#: 誰とも話していない NPC の `relationship`。
#: ひな型（`npcs.NEW_NPC_TEMPLATE`）は None だが、実セーブでは詳細生成前の個体を含む
#: 87/87 がこの形だった。`make_npc` の側はゲームが埋めるが、
#: ここは素データを通らないので自分で持つ。
#: 値は日本語の原文のまま（公開の定数）。組む人物に書くのは `default_relationship()` の、ゲームの言語の写し。
DEFAULT_RELATIONSHIP = {"player": {"affinity": 0, "affinity_text": "警戒心がある",
                                   "relationship": ["初対面"],
                                   "conversation_count": 0}}


def default_relationship():
    """`DEFAULT_RELATIONSHIP` の写しの、感情と関係の語をゲームの訳（`i18n.game`）にしたもの。

    英語の世界のセーブの関係は英語で書かれている（`Wary` / `Stranger`。TECH.md §5.7）。
    日本語表示では `DEFAULT_RELATIONSHIP` と同じ中身。
    """
    data = copy.deepcopy(DEFAULT_RELATIONSHIP)
    for record in data.values():
        if isinstance(record.get("affinity_text"), str):
            record["affinity_text"] = i18n.game(record["affinity_text"])
        if isinstance(record.get("relationship"), list):
            record["relationship"] = [i18n.game(word) for word in record["relationship"]]
    return data

#: 組んだ直後の `config`。`npcs.DEFAULT_CONFIG` と違って `level_of_detail` は **1**。
#: 2（詳細生成済みの値）で組むと、ゲームは「もう埋まっている」とみなして
#: 会話の直前の `ensure_npc_detail_generated` を呼ばない（実機。
#: 一覧を組むときも `config` を読んでいる）。素の生成直後の住人は 1。
#: `fields["config"]` で上書きできる。
DEFAULT_CONFIG = dict(npcs.DEFAULT_CONFIG, level_of_detail=1)

#: 頼み文を組む直前に通る関数（`scripts.llm.llm_manager`）。
#: どれも `character_instance` を引数で受け取るので、相手を名前で拾える
#: （位置では拾わない。並びは版で動く。GAME.md §2.24）。
CONVERSATION_SITES = (
    "conversation_starter",
    "conversation_facilitator",
    "conversation_facilitator_after_retrieval",
    "conversation_starter_in_quest",
    "conversation_facilitator_in_quest",
    "conversation_resolver",
    "conversation_join_message",
    "conversation_join_message_family",
    "conversation_become_family_response",
    "conversation_recruitment_response",
    "conversation_recruitment_negotiator",
)

#: 相手を限定しない層の鍵。`register(owner, "*", notes=...)` で積む。
#: 誰と話していても呼ばれる（`311_` / `317_` / `403_` が全員に足しているもの）。
ANY = "*"

#: `notes` を足す頼み文。`311_` / `317_` / `321_` / `403_` が包んでいた5つで、
#: 要約（`conversation_resolver`）や加入・雇用の頼み文には足さない
#: （足した文が要約に写って記憶に残る）。層ごとに `sites=` で変えられる。
NOTES_SITES = frozenset((
    "conversation_starter",
    "conversation_facilitator",
    "conversation_facilitator_after_retrieval",
    "conversation_starter_in_quest",
    "conversation_facilitator_in_quest",
))

#: 関所を立てる先。
SAVE_TARGET = "__main__:InstantaleApp.save_game"
WORLD_TARGET = "__main__:World.__init__"
#: セーブのファイルの書き手（GAME.md §2.28）。会話の続きを写しから外す（「会話の続き」の節）。
WRITE_TARGET = "scripts.save_codec:write_obfuscated_json_file"
#: 素データから人物を1人組む関数。ロードが返った後のフレームでも、ゲームは街の人を1人ずつ組み直す（実機）。
GENERATE_TARGET = "__main__:World.generate_character"
CONVERSATION_START_TARGET = "__main__:ConversationStartManager.__init__"
CONVERSATION_END_TARGET = "__main__:ConversationEndManager.resolve_conversation"
DETAIL_TARGET = "__main__:InstantaleApp.ensure_npc_detail_generated"
#: 会話の直前の詳細生成が実際に通る入口。`ConversationStartManager.generate_npc_detail_and_ready`
#: （別スレッド）がここを直に呼ぶ（実機。`ensure_npc_detail_generated` は通らなかった）。
#: LLM の答えを `save_data_dict['npcs'][id]` へ書くので、素データの写しが無いと `KeyError`。
DETAIL_GEN_TARGET = "__main__:InstantaleApp.generate_npc_detail"
IMAGE_TARGET = "__main__:InstantaleApp.update_character_image"
#: 仲間に加える入口。MOD の NPC はここで断る（`_install` の `add_party_member`）。
PARTY_TARGET = "__main__:InstantaleApp.add_party_member"


# --------------------------------------------------------------------------
# 名乗る
# --------------------------------------------------------------------------
def make_id(owner, key):
    """`mod:<持ち主>:<鍵>`。同じ MOD の中で鍵が違えば別人になる。"""
    return "{}{}:{}".format(PREFIX, owner, key)


def is_mod_npc(npc_id):
    """MOD が持つ NPC の id か。"""
    return isinstance(npc_id, str) and npc_id.startswith(PREFIX)


def owner_of_id(npc_id):
    """`mod:` の id から持ち主の名乗りを取る。MOD の id でなければ None。"""
    if not is_mod_npc(npc_id):
        return None
    rest = npc_id[len(PREFIX):]
    return rest.split(":", 1)[0] if rest else None


def npc_id_of(app, character, world=None):
    """実体から id を引く。引けなければ空文字。

    `world.characters` の鍵から引く。`.id` は保険に下げる
    （`Character` が `id` を持つことは確かめてあるが、全件が鍵と一致するかは
    確かめていない。GAME.md §2.7）。
    `world=` を受けるのは、ロードの途中で `app.world` がまだ差し替わっていない
    場面があるため（`World.__init__` の中）。
    """
    if character is None:
        return ""
    characters = _roster(app, world)
    if isinstance(characters, dict):
        # 頼み文の包みと詳細生成は別スレッドで走り、その間にメインスレッドが
        # 名簿を変えうる。複製してから回す（`names_in_use` と同じ）。
        for key, value in list(characters.items()):
            if value is character:
                return str(key)
    value = getattr(character, "id", None)
    return str(value) if value is not None else ""


# --------------------------------------------------------------------------
# 登録簿
# --------------------------------------------------------------------------
#: 控えの置き場所（`sys` の属性。注入をまたぐ）とフォルダ名。控えの読み書きは下の「控え」の節。
STORE_ATTR = "_instantale_modnpc_store"
STATE_DIRNAME = "modnpc"
#: 建て直しの間だけ立つ「いまの世界の鍵」。`World.__init__` の中では `app.world_dict` が
#: まだ前の世界を指していることがあるので、鍵を引数の `save_data_dict` から決めて持ち回る。
_KEY_OVERRIDE_ATTR = "_instantale_modnpc_key_override"

#: 繋ぎ方は `modnpc` / `modfacility` で同じなので `state` に1つ（違うのは上の3つの名前だけ）。
_stores = state.SysWorldStore(STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR)

#: 会話の続きの控え（下の「会話の続き」の節）。同じフォルダの `<周回の鍵>.talk`。
TALK_STORE_ATTR = "_instantale_modnpc_talk_store"
TALK_SUFFIX = ".talk"
_talk_stores = state.SysWorldStore(TALK_STORE_ATTR, STATE_DIRNAME, _KEY_OVERRIDE_ATTR, suffix=TALK_SUFFIX)


#: `adopt` の控え（`{持ち主: {"generation", "layer"}}`）を置く `sys` の属性。
ADOPT_ATTR = "_instantale_modnpc_adopted"


def _new_record(npc_id):
    """その id の記録の初めの形。"""
    return {
        "id": npc_id,
        "layers": [],        # 積んだ順。同じ持ち主は1つだけ
        "character": None,   # MOD の NPC の実体（名簿に居ればそちらが真実）
        "built_in": None,    # その実体を組んだ世代（`patch._generation`）
        "stale_placed": False,  # 名簿の実体が差し替わった。置き直しが要る
        "snapshot": None,    # 控えから読んだ実体の写し（次の spawn の材料）
        "placed": None,      # (area_id, facility_id, 主の元の値, 主か, 一覧に出すか)
        "logged": {},        # 持ち主 -> (世代, 層の数)。`registered` の行を書いた印
    }


#: 登録簿・控えの1件の読み書き・場面の通知・関所の確かめの本体（`modfacility` と同じ形。`_layered`）。
_reg = _layered.LayeredRegistry(
    "modnpc", REGISTRY_ATTR, INSTALLED_ATTR, _stores,
    id_key="npc_id", obj_key="character",
    gate_mark="__instantale_modnpc_gate__", save_target=SAVE_TARGET,
    off_text="off the world", new_record=_new_record)

#: 前に書いた定型の行の中身（種類 -> 中身）。同じ中身なら繰り返さない（`_changed`）。
#: 注入し直すとこのモジュールごと読み直されるので空に戻り、新しいログの頭には必ず出る。
_LAST_WRITTEN = _reg.last_written
_changed = _reg.changed

#: `{npc_id: 記録}`。書き換えてよいのはこのモジュールだけ。
registry = _reg.registry
_record = _reg.record                # その id の記録。無ければ作る
#: その id に積まれている層。積んだ順。
layers = _reg.layers


def layers_for(npc_id):
    """その id に効く層。id 指定の層の後に `ANY` の層。どちらも `priority` 順。

    `priority` が同じなら積んだ順。id 指定を先にするのは、
    その相手のために書いたものを、全員向けの定型より先に読ませるため。
    """
    specific = [(layer.get("priority", 0), 0, i, layer)
                for i, layer in enumerate(layers(str(npc_id)))]
    common = [(layer.get("priority", 0), 1, i, layer)
              for i, layer in enumerate(layers(ANY))] if str(npc_id) != ANY else []
    return [layer for _p, _k, _i, layer in sorted(specific + common,
                                                   key=lambda t: t[:3])]


def has_layers(npc_id):
    """その id に効く層が1つでもあるか（`ANY` を含む）。"""
    return bool(layers(str(npc_id))) or bool(layers(ANY))


#: 登録されている id。`owner` を渡すとその MOD の分だけ。
entries = _reg.entries


def names_in_use(app, skip=(), world=None, save_data_dict=None):
    """その世界で既に使われている人名。**人を作る前にここを見る。**

    集めるのは3つ。実行時の名簿（`world.characters`）・セーブの素データ
    （`npcs.save_npcs`。まだ実体になっていない人も載っている）・
    登録されている MOD の NPC のうち**今の世界に居る**もの（持ち主はまたぐ）。
    プレイヤーの名も入れる。

    登録簿は `sys` に置かれ、世界が変わっても層は残る（`forget` が捨てるのは実体と
    置き場所だけ）。層の名前を全部数えると、同じプロセスで前に読んだ周回の人物の名前まで
    「使用中」になり、今の世界に居ない人と重なったという理由で今の人物が改名される。
    そこで登録簿からは、名簿に載っているか今の世界のどこかに置かれている id だけを数える。

    `world=` / `save_data_dict=` は `World.__init__` の中から呼ぶためのもの。
    その時点では `app.world` も `app` の辞書も `app.player` も前の周回を指していることがある
    （`state.playthrough_key` の注記）。`save_data_dict` を渡すと、素データと主人公の名は
    `app` からではなくその辞書から読む。

    名前が既存の人物と重なると、**名前でしか相手を引けない場所**で別人に当たる
    （ゲームの人物欄は `visible_character_sheet_data` に id を持たず、名前しか渡さない。
    実機。`330_` の管理人と素の NPC が同じ名前になり、
    `120_` の衝突の記録にも並んだ）。
    MOD どうしは相手の名簿を知らないので、**跨ぐ集約はローダが持つ**
    （`330_` と `331_` の主人が同じ名前になった回も、ここを見ていれば避けられた）。

    `skip` はその id の名前を数えない（自分の建て直しで自分の名前を避けないため）。
    返すのは重複を畳んだ並び（`taken` にそのまま渡せる）。
    """
    skip = {str(one) for one in (skip or ())}
    found = []

    def add(name):
        name = str(name or "").strip()
        if name and name not in found:
            found.append(name)

    if save_data_dict is not None:
        add(state.player_name_of_dict(save_data_dict))
    else:
        add(getattr(getattr(app, "player", None), "name", None))
    roster = _roster(app, world) or {}
    for npc_id, character in list(roster.items()):
        if str(npc_id) in skip:
            continue
        add(getattr(character, "name", None))
    try:
        if save_data_dict is not None:
            plain = save_data_dict.get("npcs") if isinstance(save_data_dict, dict) else None
            plain = _plain_source(plain) if isinstance(plain, dict) else {}
        else:
            plain = npcs.save_npcs(app)
        for npc_id, entry in list(plain.items()):
            if str(npc_id) in skip or not isinstance(entry, dict):
                continue
            add(entry.get("name"))
    except Exception:
        log_exc("modnpc: cannot read the plain npc data for the names in use")
    reg = registry()
    for npc_id in entries():
        if str(npc_id) in skip:
            continue
        # 名簿の `in` は `_RosterView` でも隠した分まで答える（保存の最中でも数える）。
        if npc_id not in roster and not (reg.get(npc_id) or {}).get("placed"):
            continue
        add(fields_of(npc_id).get("name"))
    return found


def register(owner, npc_id=None, *, key=None, fields=None, prompt=None,
             notes=None, sites=None, priority=0, on=None, place=None,
             app=None, write=None, hireable=False):
    """層を1つ積む。id を返す。

    | 引数 | |
    |---|---|
    | `owner` | 登録する MOD の名乗り。フォルダ名を使う（ログに出る名前と揃う） |
    | `npc_id` | 正規 NPC に被せるならその id。MOD の NPC なら省いて `key` を渡す。`ANY`（`"*"`）なら誰にでも効く |
    | `key` | MOD の中で人物を見分ける鍵。id は `mod:<owner>:<key>` になる |
    | `fields` | MOD の NPC を組むときの初期値（セーブの項目名。`npcs.NEW_NPC_TEMPLATE` の33項目）。控えの写しが在ればそちらが勝つ |
    | `prompt` | 頼み文を組む直前に呼ぶ関数。`fn(info)`。引数一式（`info["args"]`）を直に触る口 |
    | `notes` | 相手の素性に足す文章を返す関数。`fn(info) -> str / None`。差し込みの手順は関所が持つ（`compose_notes`） |
    | （`info`） | `prompt` と `notes` に渡る辞書。`site` / `app` / `npc_id` / `character` / `args` / `owner` と、プロンプトの言語 `lang`（包んだ関数のモジュールの言語。`llm.Request.lang` と同じ決め方） |
    | `sites` | `notes` を足す頼み文の名前の集合。省くと `NOTES_SITES`（会話の5関数） |
    | `priority` | `notes` を繋ぐ順。小さいほど先。同じなら id 指定 → `ANY`、それぞれ積んだ順 |
    | `on` | 場面ごとのフック（`CONVERSATION_SITES` ではなく `fire` の site 名） |
    | `place` | `(エリア id, 施設 id)`。MOD の NPC を置く先 |
    | `app` | いまは使わない（互換のため残す） |
    | `hireable` | True なら雇って連れ歩ける（既定は False。モジュールの説明「雇える人物」） |

    `notes` は「何を書くか」だけを MOD に残すための口。
    `311_` / `317_` / `321_` / `403_` は「相手を複製して `profile` に足し、引数を
    差し替える」手順を4本とも自前で持っていて（確認済み）、
    外側の層から順に複製の複製ができ、繋ぐ順は `load_order.json` の並びでしか決まらなかった。
    ここに寄せると複製は1つ、順は宣言、ログは1行になる。
    2026-10-22 に `301_` / `326_` を含む6本をここへ乗せ替えた（TECH.md §3.3.21）。

    同じ `(owner, npc_id)` の層は差し替える。
    注入し直すたびに `apply()` が走る（TECH.md §3.5）ので、
    ここで重ねると世代のぶんだけ層が積み上がる。
    """
    if npc_id is None:
        if key is None:
            raise ValueError("register needs either npc_id or key")
        npc_id = make_id(owner, key)
    npc_id = str(npc_id)
    layer = {"owner": owner, "fields": dict(fields or {}),
             "prompt": prompt, "notes": notes,
             "sites": frozenset(sites) if sites is not None else NOTES_SITES,
             "priority": int(priority), "on": dict(on or {}), "place": place,
             "hireable": bool(hireable)}
    record = _record(npc_id)
    record["layers"] = [old for old in record["layers"]
                        if old["owner"] != owner]
    record["layers"].append(layer)
    if record.get("character") is not None and is_mod_npc(npc_id) \
            and owner == owner_of_id(npc_id) \
            and not hireable \
            and record.get("built_in") != getattr(patch, "_generation", None):
        # **その id の持ち主**が登録し、実体は**前の世代**で組んだもの＝注入し直された。
        # 登録簿は注入をまたいで生きるので、前の版の `build` と `fields` で組んだ実体が残る
        # （実機。`build` を直しても古い実体が使い回されて同じ場所で落ちた）。
        # 次の `spawn` で今の `fields` と今の `build` から組み直す。
        #
        # 見るのは**世代**で「登録し直したか」ではない（`modfacility` の `built_in` と同じ）。
        # 後者だと、塗り直しのたびに層を積む MOD が毎回実体を組み直してしまう。
        # それを避けようと MOD 側が「層は一度だけ積む」とすると、今度は登録簿が注入をまたぐぶん
        # **前の版の層（`notes` / `fields`）が残り続ける**（実機。
        # 331 の主人に足したはずの出資者の一文が、注入し直しても頼み文に出なかった）。
        #
        # 別の持ち主が層を積み直しただけ（`229_` が施設の主に被せる）では捨てない。
        # 捨てると `place` / `unplace` / `snapshot_all` が実体に触れなくなり、
        # `.location` が据わらないまま会話の一覧から消える（実機。331 の主人）。
        record["character"] = None
        record["built_in"] = None
        record["rebuild"] = True          # 次の `spawn` は名簿に居ても採らず組み直す
    # 同じ持ち主・同じ世代・同じ層の数なら書かない（`modfacility.register` と同じ。
    # `331_` は毎手、主人の層を積み直す）。
    logged = record.setdefault("logged", {})
    mark = (getattr(patch, "_generation", None), len(record["layers"]))
    if write and logged.get(owner) != mark:
        logged[owner] = mark
        write("modnpc: {} registered {} ({} layer(s))".format(
            owner, npc_id, len(record["layers"])))
    return npc_id


def is_hireable(npc_id):
    """雇って連れ歩ける MOD の NPC か。持ち主の層の `hireable` だけを見る（被せた別の MOD には決めさせない）。"""
    owner = owner_of_id(npc_id)
    layer = _reg.layer_of(owner, str(npc_id)) if owner else None
    return bool(layer and layer.get("hireable"))


def is_unhireable(npc_id):
    """仲間にできない MOD の NPC（店や施設の主など）か。

    ゲームの人物と同じに扱ってよい相手かを選ぶ MOD が使う。雇える人物はゲームの人物と同じに扱ってよい。
    """
    return is_mod_npc(npc_id) and not is_hireable(npc_id)


def adopt(owner, ctx, *, hireable=True, on=None, write=None):
    """`owner` の控えに在る人物を、1人ずつ `register` しなくてもロードで戻るようにする。

    募集した冒険者のように、人数も鍵も遊んでいる間に決まる MOD のための口。`install` の後に `apply()` で呼ぶ。
    ロードの後と、読み直さずに注入し直した後には、世界から抜けている人を控えから戻し、
    雇えない人は元の施設へ置き直す（`rejoin`）。
    """
    adopted = getattr(sys, ADOPT_ATTR, None)
    if not isinstance(adopted, dict):
        adopted = {}
        setattr(sys, ADOPT_ATTR, adopted)
    adopted[owner] = {"generation": getattr(patch, "_generation", None),
                      "layer": {"hireable": bool(hireable), "on": dict(on or {})}}
    # 登録簿は注入をまたぐ。居る人の層を今の世代の `on` に替える
    for npc_id in entries(owner):
        if is_mod_npc(npc_id) and owner_of_id(npc_id) == owner:
            _adopted_layer(owner, npc_id)
    from . import loads
    loads.on("{}:modnpc".format(owner), ctx, (loads.LOAD,),
             after=lambda call: rejoin(owner, call.app, write=write), write=write, catch_up=True)


def _adopted(owner):
    """`owner` が今の世代で `adopt` した中身。していなければ None。"""
    found = (getattr(sys, ADOPT_ATTR, None) or {}).get(owner)
    return found if found and found["generation"] == getattr(patch, "_generation", None) else None


def _adopted_layer(owner, npc_id, write=None):
    """`adopt` した持ち主の人物に層を積んで返す。今の世代で `adopt` されていなければ None。"""
    found = _adopted(owner)
    if not found or owner_of_id(npc_id) != owner:
        return None
    old = _reg.layer_of(owner, str(npc_id))
    record = _record(str(npc_id))
    standing = record.get("character")
    register(owner, npc_id, fields=(old or {}).get("fields"), write=write, **found["layer"])
    # 遊んでいる間に作った人で、初期値は MOD のコードに無い。注入し直しでも組み直さず、居る実体を使い続ける
    # （組み直すと、戦闘の途中の体力などが最後の保存まで戻る）
    record["rebuild"] = False
    if standing is not None and record.get("character") is None:
        record.update(character=standing, built_in=getattr(patch, "_generation", None))
    return _reg.layer_of(owner, str(npc_id))


def unregister(owner, npc_id=None, app=None, write=None):
    """層を外す。外した id を返す。

    `npc_id` を省くとその MOD の層を全部外す。
    層が1つも残らなくなった id は、`app` を渡してあれば素の状態へ戻してから
    記録ごと捨てる（MOD の NPC は世界から降り、被せは素の値に戻る）。
    """
    # 登録簿は層を外してから降ろす。雇える人物かは層で決まるので、外す前に見ておく
    hireable = {target for target in registry() if is_hireable(target)}

    def take_down(app, target, write=None):
        return _despawn(app, target, target in hireable, write=write)
    return _reg.unregister(owner, npc_id, app, write, take_down, _drop_persisted)


def purge(app=None, write=None):
    """登録簿を空にする。MOD の NPC は世界からも降ろす。

    ローダの `unload` はパッチを剥がすだけで、世界に書いた値は戻さない
    （TECH.md §3.10）。
    片付けたい MOD はこれを自分で呼ぶ。

    雇える人物はパーティと名簿からも外す。`adopt` の人物（雇えない人も）の控えは残すので、
    注入し直すか MOD を入れ直してロードすると戻る。
    """
    adopted = getattr(sys, ADOPT_ATTR, None) or {}
    kept = [npc_id for npc_id in registry()
            if is_hireable(npc_id) or (is_mod_npc(npc_id) and owner_of_id(npc_id) in adopted)]
    if app is not None and kept:
        try:
            snapshot_all(app, write=write)      # いまの状態を控えてから外す
        except Exception:
            log_exc("modnpc: cannot take the last snapshot before the purge")
        for npc_id in kept:
            try:
                if not is_hireable(npc_id):
                    _unplace(app, npc_id, world=None, write=None, persist=False)
                _withdraw(app, npc_id, write=write)
            except Exception:
                log_exc("modnpc: cannot take {} off the party and the rosters".format(npc_id))
            registry().pop(npc_id, None)
    _reg.purge(app, write, despawn)


# --------------------------------------------------------------------------
# 組む
# --------------------------------------------------------------------------
#: `scripts.characters.Character`。引けなければ None（`items.character_class` と同じもの）。
_character_class = items.character_class


def fields_of(npc_id):
    """積まれた層の `fields` を1つに重ねる。後から積んだ層が勝つ。"""
    merged = {}
    for layer in layers(npc_id):
        merged.update(layer["fields"])
    return merged


def plain_data(fields, npc_id=None):
    """組む人物の素データ（`npcs.NEW_NPC_TEMPLATE` の33項目、セーブと同じ形と並び）。

    `build` の材料であり、`spawn` が `save_data_dict['npcs']` / `world_dict['npcs']` に
    **同じ辞書**として置く（`install_plain`）。ゲームの詳細生成はそこへ書く。
    保存の間は反復から隠す（`hide`）ので、ディスクには出ない。
    """
    data = copy.deepcopy(npcs.NEW_NPC_TEMPLATE)
    data["relationship"] = default_relationship()
    data.update({key: value for key, value in dict(fields or {}).items()
                 if key != "config"})
    if npc_id is not None:
        data["id"] = str(npc_id)
    data["config"] = dict(DEFAULT_CONFIG,
                          **dict((fields or {}).get("config") or {}))
    return data


def build(fields, npc_id=None, write=None, data=None):
    """`Character` を直に組む。組めなければ None。`data=` に `plain_data` の戻りを渡せる。

    `World.generate_character` は通さない。
    あちらは `save_data_dict['npcs']` を id で引く側なので、
    素データを書いていない id は `KeyError` になる（GAME.md §2.23）。
    ここは素データを一切書かないことが目的なので、引かれる前に自分で組む。

    ひな型は `npcs.NEW_NPC_TEMPLATE` をそのまま使う。
    セーブに出さないので並び順は要らないが、控えに落とした中身を
    セーブと見比べられる形にしておく（`330_` の保管庫と同じ考え）。
    深い複製にするのは、入れ子（`ability_scores` / `memory` / `image_src`）が
    作った NPC 全員で同じ辞書になるのを避けるため。
    """
    cls = _character_class()
    if cls is None:
        if write:
            write("WARN modnpc: scripts.characters.Character is not available")
        return None
    if data is None:
        data = plain_data(fields, npc_id)
    # 実体にも id を持たせる（`plain_data` が入れる）。
    # 頼み文の関数は `character_instance` しか渡してこないので、
    # 名簿を走査できない場面（`app` が引けないとき）はここが唯一の手掛かりになる。
    # ひな型の項目のうち `Character.__init__` が受けるものは**全部**渡す。
    # `npcs.CHARACTER_KWARGS` の15個だけだと `life_log` / `current_log` /
    # `memory` / `knowledges` が既定の None のままになり、会話の第一声を組む
    # `context_manager.get_life_log_text` が `'NoneType' object is not iterable`
    # で落ちる（実機）。素データ経由なら `[]` / `{}` が渡る項目。
    kwargs = {}
    accepts = _accepted_kwargs(cls)
    for field, value in data.items():
        name = FIELD_TO_ATTR.get(field, field)
        if accepts is None or name in accepts:
            kwargs[name] = value
    # `original_ability_scores` は添字で読まれるので、6つの鍵が要る。
    # 値は None でよい（実機で窓が開かなかった原因。GAME.md §2.23）。
    scores = data.get("ability_scores")
    kwargs["original_ability_scores"] = (
        scores if isinstance(scores, dict) and scores
        else dict(npcs.NEW_NPC_TEMPLATE["ability_scores"]))
    try:
        return cls(**kwargs)
    except Exception as exc:
        if write:
            write("WARN modnpc: Character(**{}) failed: {}: {}".format(
                sorted(kwargs), type(exc).__name__, exc))
        return None


def _accepted_kwargs(cls):
    """`cls.__init__` が名前で受ける引数。`**kwargs` を持つか読めなければ None（全部渡す）。"""
    try:
        params = inspect.signature(cls).parameters.values()
    except (TypeError, ValueError):
        return None
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params):
        return None
    return {p.name for p in params}


# --------------------------------------------------------------------------
# 載る
# --------------------------------------------------------------------------
def _roster(app, world=None):
    """実行時の名簿（`world.characters`）。読めなければ None。

    保存の間は `_RosterView` が成り代わっている。dict の派生なのでそのまま返す
    （書き込みは元へ通る）。"""
    target = world if world is not None else getattr(app, "world", None)
    characters = getattr(target, "characters", None)
    return characters if isinstance(characters, dict) else None


def spawn(app, npc_id, *, world=None, write=None):
    """MOD の NPC を組んで名簿に載せる。実体を返す。

    既に居れば組み直さない（ロードのたびに呼んでよい）。
    層の `place` があれば施設にも置く。
    """
    npc_id = str(npc_id)
    if not is_mod_npc(npc_id):
        if write:
            write("WARN modnpc: {} is not a mod npc; spawn refused".format(npc_id))
        return None
    if not gate_is_live():
        # 関所の無い世界に載せると、次の保存が名簿を舐めて落ちる（`gate_is_live`）。
        log("modnpc: the save gate is not up in this generation; {} not spawned"
            .format(npc_id), level="WARN")
        if write:
            write("WARN modnpc: the save gate is not up; {} not spawned".format(npc_id))
        return None
    record = _record(npc_id)
    character = record.get("character")
    if character is None:
        # 参照だけ落ちて実体は名簿に居る（別の持ち主の層の積み直しなど）なら、それを採る。
        # 組み直すと会話の記憶や HP がその時点の写しまで巻き戻る。
        roster_now = _roster(app, world)
        found = roster_now.get(npc_id) if isinstance(roster_now, dict) else None
        if found is not None and not record.get("rebuild"):
            character = record["character"] = found
            record["built_in"] = getattr(patch, "_generation", None)
    if character is None:
        # 材料は 宣言時の初期値（fields）の上に控えの写し（snapshot）。
        # 写しはゲームの保存と同じ時点の実体なので、記憶も HP も死もそこから戻る。
        fields = dict(fields_of(npc_id))
        snapshot = record.get("snapshot")
        if not isinstance(snapshot, dict):
            # 登録簿に写しが無い（`unload` の `purge` が登録簿を空にした後、読み直さずに注入し直した）なら、
            # この周回の控えの写しを使う。控えは層を外すと消える（`unregister`）ので、同じ id の別人は拾わない。
            entry = _persisted_entry(app, owner_of_id(npc_id), npc_id)
            snapshot = entry.get("snapshot") if entry is not None else None
        if isinstance(snapshot, dict):
            fields.update(copy.deepcopy(snapshot))
        data = plain_data(fields, npc_id)
        if is_hireable(npc_id):
            return _spawn_by_game(app, npc_id, data, world=world, write=write)
        character = build(fields, npc_id=npc_id, write=write, data=data)
        if character is None:
            return None
        record["data"] = data
        if str(getattr(character, "id", "")) != npc_id:
            try:
                character.id = npc_id
            except Exception:
                log_exc("modnpc: cannot put the id on {}".format(npc_id))
        # 持ち物は `Character.__init__` が受けないので、組んだ後に戻す。
        set_items(app, character, fields.get("inventory"), write=write)
        record["character"] = character
        record["built_in"] = getattr(patch, "_generation", None)
        record["rebuild"] = False
    characters = _roster(app, world)
    if characters is not None:
        characters[npc_id] = character
    elif write:
        write("WARN modnpc: the world has no roster; {} is not listed".format(npc_id))
    install_plain(app, npc_id, write=write)
    for layer in layers(npc_id):
        if layer.get("place"):
            area_id, facility_id = layer["place"]
            place(app, npc_id, area_id, facility_id, world=world, write=write)
            break
    if write:
        write("modnpc: {} {!r} is in the world".format(
            npc_id, frames.short(getattr(character, "name", None), 20)))
    _persist(app, owner_of_id(npc_id), npc_id, spawned=True)
    return character


# --------------------------------------------------------------------------
# 雇える人物（`hireable`）
# --------------------------------------------------------------------------
def _spawn_by_game(app, npc_id, data, *, world=None, write=None):
    """素データを置いて、ゲームの `World.generate_character` に組ませる（`spawn` の中身）。"""
    target = world if world is not None else getattr(app, "world", None)
    make = getattr(target, "generate_character", None)
    if not callable(make):
        if write:
            write("WARN modnpc: World.generate_character is not available; {} not spawned".format(npc_id))
        return None
    record = _record(npc_id)
    record["data"] = data
    install_plain(app, npc_id, write=write, world=world)
    try:
        made = make(npc_id, data)
    except Exception as exc:
        log_exc("modnpc: generate_character({}) failed".format(npc_id))
        if write:
            write("WARN modnpc: generate_character({}) failed: {}: {}".format(
                npc_id, type(exc).__name__, exc))
        made = None
    characters = _roster(app, world)
    character = characters.get(npc_id) if isinstance(characters, dict) else None
    if character is None:
        character = made if hasattr(made, "config") else None
        if character is not None and isinstance(characters, dict):
            characters[npc_id] = character
    if character is None:
        record["data"] = None
        remove_plain(app, npc_id, world=world)
        return None
    record["character"] = character
    record["built_in"] = getattr(patch, "_generation", None)
    record["rebuild"] = False
    if write:
        write("modnpc: {} {!r} is in the world (hireable)".format(
            npc_id, frames.short(getattr(character, "name", None), 20)))
    _persist(app, owner_of_id(npc_id), npc_id, spawned=True)
    return character


def create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True, write=None):
    """人物を1人作って街に置く。作れたら id、作れなければ None。`npcs.make_npc` の、セーブに残さない側。

    `fields` / `config` は `make_npc` と同じ。鍵はここで振る。`enrolled` なら土地の冒険者の名簿にも載せる。
    `hireable=False` なら雇えない人物（勢力の刺客など）。名簿には載せない。`adopt` の `hireable` と揃える。
    作った後に詳細生成などで中身を変えたら `snapshot_all` を呼ぶ（次の保存より前に落ちると変える前の姿で戻る）。
    呼ぶ MOD は `apply()` で `install` と `adopt` を済ませておく（ロードで戻すのは `adopt` した持ち主の人だけ）。
    """
    place_of = {"area": str(area_id), "node": None, "facility": str(facility_id)}
    data = dict(fields or {}, initial_location=place_of,
                current_area=str(area_id), current_location=str(facility_id))
    if config:
        data["config"] = dict(data.get("config") or {}, **config)
    adopted = _adopted(owner)
    npc_id = register(owner, key=uuid.uuid4().hex[:12], fields=data, hireable=hireable, write=write,
                      on=adopted["layer"]["on"] if adopted else None)
    put = settle if hireable else place
    if spawn(app, npc_id, write=write) is None or not put(app, npc_id, area_id, facility_id, write=write):
        unregister(owner, npc_id, app=app, write=write)
        return None
    if hireable and enrolled and not enroll(app, npc_id, area_id) and write:
        write("WARN modnpc: no adventurer roster in area {}; {} is not listed there".format(area_id, npc_id))
    # 次の保存より前に落ちても中身の無い人が戻らないように、ここで一度控える
    _persist(app, owner, npc_id, **_changes_of(app, npc_id, _character_at(app, npc_id)))
    return npc_id


def settle(app, npc_id, area_id, facility_id, *, world=None, write=None):
    """雇える人物を施設に置く。ゲームの `move_npc_to_facility` を通す（本物の NPC と同じ動かし方）。置けたら True。"""
    npc_id = str(npc_id)
    character = _character_at(app, npc_id, world)
    areas = ui.areas_of_world(world) if world is not None else ui.world_areas(app)
    facility, node = ui.find_facility(areas.get(str(area_id)), str(facility_id))
    move = getattr(app, "move_npc_to_facility", None)
    if character is None or facility is None or not callable(move):
        if write:
            write("WARN modnpc: cannot settle {} at {}/{}".format(npc_id, area_id, facility_id))
        return False
    try:
        move(npc_id, character, facility, node)
    except Exception:
        log_exc("modnpc: move_npc_to_facility failed for {}".format(npc_id))
        return False
    _sync_spot(app, npc_id, world=world)
    return True


def enroll(app, npc_id, area_id, *, world=None):
    """雇える人物を、その土地の冒険者の名簿に載せる。載っている名簿の数を返す。保存の間は外れる。"""
    listed = 0
    npc_id = str(npc_id)
    with _SAVING_LOCK:
        session = getattr(app, SAVING_ATTR, None)
        for found, roster in _area_rosters(app, world):
            if found != str(area_id):
                continue
            if npc_id not in _whole_list(app, roster):
                if session is not None:
                    # 保存に焼かれないように、保存の後の戻しに混ぜる
                    session["payload"]["scrubbed"].append(("list", roster, [(len(roster), npc_id)]))
                else:
                    roster.append(npc_id)
            listed += 1
    return listed


def _area_rosters(app, world=None):
    """冒険者の名簿（`adventurer_npcs`）を全部。`[(土地の id, 並び), ...]`。実行時の土地と素データの両方。"""
    out, seen = [], set()

    def add(area_id, roster):
        if isinstance(roster, list) and id(roster) not in seen:
            seen.add(id(roster))
            out.append((str(area_id), roster))

    areas = ui.areas_of_world(world) if world is not None else ui.world_areas(app)
    for area_id, area in list((areas or {}).items()):
        add(area_id, getattr(area, "adventurer_npcs", None))
    for holder in _plain_holders(app, world):
        for root in (holder, holder.get("world_data")):
            raw = root.get("areas") if isinstance(root, dict) else None
            for area_id, entry in list(raw.items()) if isinstance(raw, dict) else ():
                add(area_id, entry.get("adventurer_npcs") if isinstance(entry, dict) else None)
    return out


def _sync_spot(app, npc_id, world=None):
    """実体のいまの居場所を記録に写す。`[エリア, 施設, 主か, 一覧に出すか]` を返す。読めなければ前の記録のまま。

    雇える人物はゲーム（雇う・別れる）とほかの MOD（旅など）が動かすので、`place` の記録では追えない。
    """
    record = _record(npc_id)
    character = _character_at(app, npc_id, world)

    def key(value):
        return value if isinstance(value, str) else ui.area_id_of(value)

    area_id = key(getattr(character, "current_area", None))
    facility_id = key(getattr(character, "location", None))
    if area_id and facility_id and facility_of(app, area_id, facility_id, world) is not None:
        record["placed"] = (area_id, facility_id, None, False, True)
        record["was_at"] = None
        record["stale_placed"] = False
    spot = record.get("placed")
    return [spot[0], spot[1], False, True] if spot else None


def _membership(app, npc_id):
    """パーティと名簿への載り方。控えに入れる形。

    `party` / `original_party` は `[位置, 人数]`、`escaped`（戦闘から逃げて預かりに居る）は
    `[位置, 預かりの人数, パーティの人数]`。載っていなければ None。
    ほかの保存が id を隠している最中でも、隠す前の並びで読む（`_whole_list`）。
    """
    def spot(attr):
        stores = [list(ui.whole_store(members)) for name, members in _party_dicts(app, (attr,))] \
            + [_whole_list(app, store) for _label, store in _party_lists(app, (attr,))]
        for store in stores:
            members = [str(ui.element_id(member)) for member in store]
            if npc_id in members:
                return [members.index(npc_id), len(members)]
        return None

    found = {attr: spot(attr) for attr in SAVED_PARTY_ATTRS}
    found["rosters"] = sorted({area_id for area_id, roster in _area_rosters(app)
                               if npc_id in [str(one) for one in _whole_list(app, roster)]})
    held = spot(ESCAPED_ATTR) if found["party"] is None else None
    found["escaped"] = held + [len(ui.party_ids(app))] if held else None
    return found


def _return_to_party(npc_id, entry, variables, write=None):
    """ロードの途中で、セーブの `game_variables` のパーティへ id を戻す。ゲームはこの後にここから仲間を組む。

    MOD を外して遊んだ間に別の人を雇っていれば、控えの人数を超えるので戻さない（最後に居た街に残る）。
    実行時の並びはこのリストの順にならない。ゲームは登場人物の辞書の順に組み、MOD の人物は先に組まれているので前に来る。
    """
    back = []
    for attr in SAVED_PARTY_ATTRS:
        spot = entry.get(attr)
        store = variables.get(attr) if isinstance(variables, dict) else None
        if not (isinstance(spot, (list, tuple)) and len(spot) == 2 and isinstance(store, list)):
            continue
        if npc_id in store or len(store) >= spot[1]:
            continue
        store.insert(min(spot[0], len(store)), npc_id)
        back.append(attr)
    held = entry.get("escaped")
    if isinstance(held, (list, tuple)) and len(held) == 3 and isinstance(variables, dict):
        # 戦闘の途中のセーブなら預かりへ。MOD を外して戦闘を終えていれば、預かりを戻す処理はもう済んでいるので仲間へ
        fighting = any(variables.get(flag) for flag in BATTLE_FLAGS)
        attr, room = (ESCAPED_ATTR, held[1]) if fighting else ("party", held[2] + 1)
        store = variables.get(attr)
        if isinstance(store, list) and npc_id not in store and len(store) < room:
            store.insert(min(held[0], len(store)) if fighting else len(store), npc_id)
            back.append(attr)
    if back and write:
        write("modnpc: {} is back in {}".format(npc_id, ", ".join(back)))
    return back


def _restore_hireable(app, npc_id, entry, *, world=None, variables=None, write=None):
    """控えの1人を世界へ戻す（組む・置く・名簿・パーティ）。組めたら True。"""
    if not isinstance(entry.get("snapshot"), dict):
        return False                # 作る途中で落ちた。中身が無い
    if spawn(app, npc_id, world=world, write=write) is None:
        return False
    spot = entry.get("place")
    if isinstance(spot, (list, tuple)) and len(spot) >= 2:
        _record(npc_id)["placed"] = (str(spot[0]), str(spot[1]), None, False, True)
    for area_id in entry.get("rosters") or ():
        enroll(app, npc_id, area_id, world=world)
    if variables is not None:
        # 差し込む位置がずれないよう、位置の小さい人から戻す（`restore_world` が並べて呼ぶ）
        _return_to_party(npc_id, entry, variables, write=write)
    return True


def _restore_kept(app, npc_id, entry, *, world=None, write=None):
    """控えの雇えない1人を世界へ戻す（組む・置く）。組めたら True。"""
    if spawn(app, npc_id, world=world, write=write) is None:
        return False
    spot = entry.get("place")
    if isinstance(spot, (list, tuple)) and len(spot) >= 2:
        place(app, npc_id, spot[0], spot[1],
              owner=bool(spot[2]) if len(spot) > 2 else False,
              listed=bool(spot[3]) if len(spot) > 3 else True,
              world=world, write=write)
    return True


def _put_kept_back(app, npc_id, write=None, world=None):
    """世界に居る雇えない人物を、記録の置き場所へ据え直す。

    ロードの途中（`World.__init__` の後）で置いても、ゲームはその後に素データから人物を組み直す。
    素データに居場所は無いので、新しい実体は最初の街の入口に立っていた（実機）。
    組み直しはロードが返った後にも来るので、組まれた直後（`GENERATE_TARGET`）に呼ぶ。
    """
    record = registry().get(npc_id)
    if not isinstance(record, dict):
        return
    character = _character_at(app, npc_id, world)
    spot = record.get("placed")
    if not spot:
        return
    area_id, facility_id, _owner_was, _was_owner, listed = _spot_of(spot)
    if listed and getattr(character, "location", None) is not facility_of(app, area_id, facility_id, world):
        record["stale_placed"] = True
    replace_if_stale(app, npc_id, world=world, write=write)


def rejoin(owner, app, write=None):
    """`owner` の人物（`adopt`）のうち、世界から抜けている人を控えから戻す。戻した id を返す。

    ロードの後は、`World.__init__` の途中では届かなかった素データの辞書（`app.world_dict`）へ写しを置き直し、
    雇えない人を元の施設へ据え直す（`_put_kept_back`）。抜けている人はふつう居ない。
    読み直さずに注入し直したときは、ここでパーティにも戻す。
    """
    _key, bucket = _bucket(app)
    owned = (bucket or {}).get(owner)
    back = []
    for npc_id, entry in _by_party_order(owned):
        if not isinstance(entry, dict) or not entry.get("spawned"):
            continue
        if _adopted_layer(owner, npc_id) is None:
            continue
        if not is_hireable(npc_id):
            if npc_id in (_roster(app) or {}):
                install_plain(app, npc_id)
                _put_kept_back(app, npc_id, write=write)
            elif isinstance(entry.get("snapshot"), dict) and _restore_kept(app, npc_id, entry, write=write):
                back.append(npc_id)
            continue
        if npc_id in (_roster(app) or {}):
            _character_at(app, npc_id)
            install_plain(app, npc_id)
            # 名簿は控えでなく、いまの土地のほうを写す。控えの名簿は保存の時の形で、旅に出ている人は帰る家の名簿に載っている
            for area_id, area in list((ui.world_areas(app) or {}).items()):
                if npc_id in (getattr(area, "adventurer_npcs", None) or ()):
                    enroll(app, npc_id, area_id)
            continue
        if not _restore_hireable(app, npc_id, entry, write=write):
            continue
        spot = entry.get("place")
        if spot:
            settle(app, npc_id, spot[0], spot[1], write=write)
        add = getattr(app, "add_party_member", None)
        held = getattr(app, ESCAPED_ATTR, None)
        if entry.get("escaped") and isinstance(held, dict) and any(getattr(app, flag, None) for flag in BATTLE_FLAGS):
            held[npc_id] = _character_at(app, npc_id)
        elif (entry.get("party") or entry.get("escaped")) and npc_id not in ui.party_member_ids(app) \
                and callable(add):
            add(npc_id)
        back.append(npc_id)
    if back and write:
        write("modnpc: {} rejoined the running world".format(", ".join(back)))
    return back


def _by_party_order(owned):
    """控えの人物を、パーティの位置の小さい順に（居ない人は後ろ）。"""
    def order(pair):
        spot = pair[1].get("party") if isinstance(pair[1], dict) else None
        return (0, spot[0]) if spot else (1, 0)
    return sorted((owned or {}).items(), key=order)


def _withdraw(app, npc_id, write=None):
    """雇える人物を世界から降ろす。パーティ・名簿・素データからも外す。控えには触らない。"""
    if npc_id in ui.party_member_ids(app):
        remove = getattr(app, "remove_party_member", None)
        if callable(remove):
            remove(npc_id)
    for _attr, members in _party_dicts(app, SAVED_PARTY_ATTRS + SAVED_BATTLE_LISTS):
        members.pop(npc_id, None)
    for _label, store in _party_lists(app, SAVED_PARTY_ATTRS + SAVED_BATTLE_LISTS):
        store[:] = [member for member in store if str(ui.element_id(member)) != npc_id]
    for _area_id, roster in _area_rosters(app):
        if npc_id in roster:
            roster[:] = [one for one in roster if str(one) != npc_id]
    character = _character_at(app, npc_id)
    roster = getattr(getattr(character, "location", None), "characters", None)
    if isinstance(roster, list):
        roster[:] = [one for one in roster if str(one) != npc_id]
    remove_plain(app, npc_id)
    (_roster(app) or {}).pop(npc_id, None)
    if write:
        write("modnpc: {} is off the world, the party and the rosters".format(npc_id))


def despawn(app, npc_id, *, world=None, write=None):
    """世界から降ろす。実体は記録に残したまま名簿と施設から外す。

    **名簿から外すのは MOD の NPC だけ。**
    正規 NPC に対してはこちらが施設へ足した分を外すだけで、本物を世界から消すことはしない
    （ここを分けないと、層を外す呼びがゲームの住人を1人消す）。
    """
    npc_id = str(npc_id)
    return _despawn(app, npc_id, is_hireable(npc_id), world=world, write=write)


def _despawn(app, npc_id, hireable, *, world=None, write=None):
    """`despawn` の中身。雇える人物かは呼ぶ側が決める。"""
    record = registry().get(npc_id)
    if not isinstance(record, dict):
        return False
    if hireable:
        _withdraw(app, npc_id, write=write)
        _persist(app, owner_of_id(npc_id), npc_id, spawned=False)
        record.update(character=None, placed=None, snapshot=None, data=None)
        return True
    unplace(app, npc_id, write=write)
    if not is_mod_npc(npc_id):
        return False
    remove_plain(app, npc_id)
    _persist(app, owner_of_id(npc_id), npc_id, spawned=False)
    characters = _roster(app, world)
    if characters is not None and npc_id in characters:
        characters.pop(npc_id, None)
        if write:
            write("modnpc: {} is off the world".format(npc_id))
        return True
    return False


def forget(write=None):
    """実体だけ捨てる（層は残す）。世界が変わったときに呼ぶ。

    別の世界を読めば施設もエリアも別物なので、前の世界で組んだ実体は
    どこにも繋がらない。
    層は MOD のものなので消さない ―
    建て直すかどうかは `on["world"]` を受けた MOD が決める。
    """
    for record in registry().values():
        record["character"] = None
        record["built_in"] = None
        record["data"] = None
        record["snapshot"] = None
        record["placed"] = None
    if write:
        write("modnpc: the world changed; every instance was dropped")


# --------------------------------------------------------------------------
# 素データの写し
# --------------------------------------------------------------------------
#: 素データの辞書を持っている入れ物と、その中の鍵。
#: `app.world_dict['npcs']` と `app.save_data_dict['npcs']` は別の辞書（GAME.md §2.28）。
#: `World` も `save_data_dict` を握っている（`World.__init__` の引数）。
PLAIN_HOLDERS = (("save_data_dict", "npcs"), ("world_dict", "npcs"))


#: 組み立て中の世界のセーブ（`restore_world` の間だけ入る）。`World.__init__` の途中では `app` から引けないことがある。
_BUILDING = {"save_data_dict": None}


def _plain_holders(app, world=None):
    """素データの入れ物の辞書（重複なし）。世界を組み立てている間は、そのセーブの辞書も。"""
    holders = [getattr(app, name, None) for name, _key in PLAIN_HOLDERS]
    holders.append(getattr(world if world is not None else getattr(app, "world", None), "save_data_dict", None))
    holders.append(_BUILDING["save_data_dict"])
    out = []
    for holder in holders:
        if isinstance(holder, dict) and all(holder is not seen for seen in out):
            out.append(holder)
    return out


def _plain_containers(app, world=None):
    """`[(入れ物の辞書, 鍵), ...]`。値が辞書のものだけ。"""
    return [(holder, "npcs") for holder in _plain_holders(app, world)
            if isinstance(holder.get("npcs"), dict)]


def _plain_source(store):
    return store.source if isinstance(store, _RosterView) else store


def install_plain(app, npc_id, write=None, world=None):
    """素データの写しを素データの辞書すべてに置く。置いた数を返す。

    ゲームの詳細生成（`generate_npc_detail`）は結果を `save_data_dict['npcs'][id]` へ書く
    （実機: 無いと LLM の答えが返った直後に `KeyError` で会話のスレッドが死ぬ）。
    置くのは `plain_data` の**同じ辞書**なので、どこに書かれても1つに集まる。
    保存の間は `hide` が反復から隠す。
    """
    npc_id = str(npc_id)
    record = registry().get(npc_id)
    data = record.get("data") if isinstance(record, dict) else None
    if not isinstance(data, dict):
        return 0
    placed = 0
    for holder, key in _plain_containers(app, world):
        store = _plain_source(holder[key])
        if store.get(npc_id) is not data:
            store[npc_id] = data
        placed += 1
    if write and placed:
        write("modnpc: the plain data of {} is in {} store(s)".format(npc_id, placed))
    return placed


def remove_plain(app, npc_id, world=None):
    """素データの写しを全部外す。"""
    npc_id = str(npc_id)
    for holder, key in _plain_containers(app, world):
        _plain_source(holder[key]).pop(npc_id, None)


def _character_at(app, npc_id, world=None):
    """その id の実体。**名簿に居ればそれが真実**で、記録の参照は名簿に合わせる。

    ゲームは詳細生成（会話の直前）の後に `Character` を作り直して名簿を差し替える
    （実機。331 の主人が `config['difficulty_level']` を変えて別の実体になり、
    記録が掴んでいた古い実体に `.location` を据えても新しい方には届かず、
    会話の一覧から消えた）。記録だけを信じると、置いたつもりの人物がどこにも居ない。
    """
    record = registry().get(npc_id)
    characters = _roster(app, world)
    listed = characters.get(str(npc_id)) if isinstance(characters, dict) else None
    if isinstance(record, dict) and is_mod_npc(npc_id) and listed is not None:
        if record.get("rebuild"):
            # 注入し直して組み直しを待っている（`register`）。名簿の実体は前の世代の `build` で組んだもの。
            # 記録に戻すと次の `spawn` が組み直さずに使い続けるので、読ませるだけにする
            return listed
        if record.get("character") is not listed:
            record["character"] = listed
            record["built_in"] = getattr(patch, "_generation", None)
            record["stale_placed"] = True     # 置いたのは前の実体。置き直しが要る
        return listed
    if isinstance(record, dict) and record.get("character") is not None:
        return record["character"]
    return listed


def replace_if_stale(app, npc_id, world=None, write=None):
    """名簿の実体が差し替わっていたら、控えの置き場所へ置き直す。置き直したら True。

    差し替えは `_character_at` が見つけて印（`stale_placed`）を立てる。
    ここで消すのは印だけで、置き場所は記録の `placed`（エリア・施設・主か・一覧に出すか）を使う。
    """
    npc_id = str(npc_id)
    record = registry().get(npc_id)
    if not isinstance(record, dict) or not record.get("stale_placed"):
        return False
    record["stale_placed"] = False
    spot = record.get("placed")
    if spot and is_hireable(npc_id):
        # ゲームが素データの居場所から組み直している。施設に居なければ置き直す
        character = _character_at(app, npc_id, world)
        facility = facility_of(app, spot[0], spot[1], world)
        if getattr(character, "location", None) in (facility, str(spot[1])):
            return False
        return settle(app, npc_id, spot[0], spot[1], world=world, write=write)
    if not spot:
        return False
    area_id, facility_id, owner_was, was_owner, listed = _spot_of(spot)
    record["placed"] = None          # 前の実体の置き場所。`place` に据え直させる
    if write:
        write("modnpc: {} was rebuilt by the game; placing the new instance again"
              .format(npc_id))
    done = place(app, npc_id, area_id, facility_id, owner=bool(was_owner),
                 listed=listed, world=world, write=write)
    current = record.get("placed")
    if done and was_owner and current:
        # 施設の主は前の実体のときから自分なので、`place` が取った「元の主」は自分の id。
        # そのままだと `unplace` が主を自分へ戻し、保存に `mod:` の id が焼かれる。
        record["placed"] = current[:2] + (owner_was,) + tuple(current[3:])
    return done


def _spot_of(spot):
    """記録の `placed` を `(area, facility, 主の元の値, 主か, 一覧に出すか)` に揃える。"""
    spot = tuple(spot)
    listed = bool(spot[4]) if len(spot) > 4 else True
    return spot[0], spot[1], spot[2], spot[3], listed


# --------------------------------------------------------------------------
# 置く
# --------------------------------------------------------------------------
def place(app, npc_id, area_id, facility_id, *, owner=False, listed=True,
          world=None, write=None):
    """施設の名簿に載せる。載ったら True。

    **`world` を渡すこと。** `World.__init__` を包んでいる間は `app.world` がまだ
    前の世界を指していて、渡さないと**前の世界の施設**に置く（そこには前の建物が
    残っている）。実体の `.location` が古いオブジェクトになるので、
    「会話する」の一覧はその人物を出さない（実機。331 の主人が消えた）。

    `move_npc_to_facility` は通さない。
    あちらは素データ側にも登録する引数（`register_facility`）を持っていて、
    何を書くのかを確かめていない。
    ここで触るのは実行時の `Facility` だけにする
    （`Facility.characters` は重複を持つことがあるので、入れる前に見る。
    GAME.md §2.7）。

    `owner=True` は施設の主にも据える。
    元の主は記録に控えて `unplace` で戻す（`330_` の滞在中の差し替えと同じ形）。

    `listed=False` は**主に据えるだけで「会話する」の一覧には出さない**。
    ゲームの宿泊は主を名簿から引くだけなので、これでも通る。
    自分の家のように「他人がそこに住んでいるように見えてはいけない」建物のため
    （`330_` の大家）。店の主人のように話せる相手は既定（`listed=True`）のまま。
    """
    return _place(app, npc_id, area_id, facility_id, owner=owner, listed=listed,
                  world=world, write=write, persist=True)


def _place(app, npc_id, area_id, facility_id, *, owner, listed, world, write,
           persist):
    """`place` の中身。`persist=False` は控えを書かない（保存の間の戻し）。

    保存の窓の外し・戻しは置き場所を変えない。控えを書くと保存のたびに
    2回書き込み、間で落ちると控えに `place=None` が残る。
    """
    npc_id = str(npc_id)
    # 置いたままもう一度置かれた。別の場所なら前の置き場所（名簿・主・`.location`）を先に戻す。
    # 同じ場所なら元の主と元の居場所の控えを引き継ぐ（取り直すと自分を「元の主」に控え、
    # `unplace` で主が戻らなかった）。
    previous = _spot_of(_record(npc_id)["placed"]) if _record(npc_id).get("placed") else None
    again = previous is not None and (str(previous[0]), str(previous[1])) == (str(area_id), str(facility_id))
    if previous is not None and not again:
        _unplace(app, npc_id, world=world, write=None, persist=False)
    kept_was_at = _record(npc_id).get("was_at") if again else None
    areas = ui.areas_of_world(world) if world is not None else ui.world_areas(app)
    area = areas.get(str(area_id))
    facility, node = None, None
    if area is not None:
        try:
            facility, node = ui.find_facility(area, str(facility_id))
        except Exception:
            facility, node = None, None
    if facility is None:
        if write:
            write("WARN modnpc: facility {}/{} not found; {} was not placed"
                  .format(area_id, facility_id, npc_id))
        return False
    roster = getattr(facility, "characters", None)
    if listed and isinstance(roster, list) and npc_id not in roster:
        roster.append(npc_id)
    # 「会話する」の一覧は `world.characters` を舐めて各人物の `.location` を
    # 今の施設と突き合わせる（実機。名簿に居ても `.location` が
    # 施設オブジェクトでなければ出ない）。実行時の NPC と同じ形で持たせる。
    # 保存には出ない（`_RosterView` が反復から隠す）ので、オブジェクトを持っても焼かれない。
    was_at = None
    record = _record(npc_id)
    character = _character_at(app, npc_id, world)     # 名簿に居ればそれ（記録も合わせる）
    record["stale_placed"] = False
    if not listed:
        # `.location` を据えない＝「会話する」の一覧に出ない（主にはなる）。
        character = None
    if character is not None:
        was_at = kept_was_at if isinstance(kept_was_at, dict) else {
            name: getattr(character, name, None)
            for name in ("location", "current_node", "current_area")}
        for name, value in (("location", facility), ("current_node", node),
                            ("current_area", area)):
            try:
                setattr(character, name, value)
            except Exception:
                log_exc("modnpc: cannot set {}.{}".format(npc_id, name))
    owner_was = None
    if owner:
        owner_was = getattr(facility, "owner", None)
        if again and previous[3] and str(owner_was) == npc_id:
            owner_was = previous[2]         # 置き直し。自分を「元の主」にしない
        try:
            facility.owner = npc_id
        except Exception as exc:
            if write:
                write("WARN modnpc: cannot set the owner of {}/{}: {}: {}"
                      .format(area_id, facility_id, type(exc).__name__, exc))
            owner_was = None
    record["placed"] = (str(area_id), str(facility_id), owner_was, bool(owner),
                        bool(listed))
    record["was_at"] = was_at
    if persist and is_mod_npc(npc_id):
        _persist(app, owner_of_id(npc_id), npc_id,
                 place=[str(area_id), str(facility_id), bool(owner), bool(listed)])
    if write:
        write("modnpc: {} is at {}/{}{}{}".format(
            npc_id, area_id, facility_id, " as the owner" if owner else "",
            "" if listed else " (not in the talk list)"))
    return True


def unplace(app, npc_id, world=None, write=None):
    """施設の名簿から外し、主を元へ戻す。"""
    return _unplace(app, npc_id, world=world, write=write, persist=True)


def _unplace(app, npc_id, *, world, write, persist):
    """`unplace` の中身。`persist=False` は控えを書かない（保存の間の外し）。"""
    npc_id = str(npc_id)
    record = registry().get(npc_id)
    if not isinstance(record, dict) or not record.get("placed"):
        return False
    area_id, facility_id, owner_was, was_owner, _listed = _spot_of(record["placed"])
    facility = facility_of(app, area_id, facility_id, world)
    if facility is None:
        record["placed"] = None
        return False
    roster = getattr(facility, "characters", None)
    if isinstance(roster, list):
        roster[:] = [key for key in roster if str(key) != npc_id]
    character = _character_at(app, npc_id, world)
    if character is not None and isinstance(record.get("was_at"), dict):
        for name, value in record["was_at"].items():
            try:
                setattr(character, name, value)
            except Exception:
                log_exc("modnpc: cannot restore {}.{}".format(npc_id, name))
        record["was_at"] = None
    if was_owner and str(getattr(facility, "owner", None)) == npc_id:
        try:
            facility.owner = owner_was
        except Exception:
            log_exc("modnpc: cannot restore the owner of {}/{}".format(
                area_id, facility_id))
    record["placed"] = None
    if persist and is_mod_npc(npc_id):
        _persist(app, owner_of_id(npc_id), npc_id, place=None)
    if write:
        write("modnpc: {} left {}/{}".format(npc_id, area_id, facility_id))
    return True


def facility_of(app, area_id, facility_id, world=None):
    """エリア id と施設 id から実行時の `Facility`。引けなければ None。"""
    area = (ui.areas_of_world(world) if world is not None else ui.world_areas(app)).get(str(area_id))
    if area is None:
        return None
    try:
        facility, _node = ui.find_facility(area, str(facility_id))
    except Exception:
        return None
    return facility


# --------------------------------------------------------------------------
# 控え（state\modnpc\<世界>.json）
# --------------------------------------------------------------------------
# 置き場所の名前（`STORE_ATTR` / `STATE_DIRNAME` / `_KEY_OVERRIDE_ATTR`）と `_stores` は「登録簿」の節。
bind_store = _stores.bind           # 控えを今の世代の `ctx` に繋ぐ（`install` が毎回呼ぶ）
store = _stores.store               # 控え。`install` がまだなら None（控えずに動く）
_current_key = _stores.current_key
_bucket = _stores.bucket            # `(周回の鍵, 控え)` か `(None, None)`
_jsonable = state.jsonable

#: `with modnpc.keyed(key):` の間、控えをその周回の鍵で読み書きする（`modfacility.keyed` と対で使う）。
keyed = _reg.keyed

# 1人ぶんの控えの読み書き。控えの形は
# `{持ち主: {id: {"snapshot": {...}, "spawned": bool, "place": [area, facility, 主か]}}}`。
# `snapshot` は実体の写しで、JSON に落ちる項目だけ（実行時のオブジェクトは落とさない）。
# 検査は `modnpc._persist` を差し替える。呼び元はこのモジュールの名前を通して引くので差し替えが届く。
_persist = _reg.persist
_put_entry = _reg.put_entry
_drop_persisted = _reg.drop_persisted
_persisted_entry = _reg.persisted_entry
_layer_of = _reg.layer_of


#: 写しに入れない項目。実行時のオブジェクトで、置き場所は `place` の控えが持つ。
SNAPSHOT_SKIP = frozenset(("location", "current_area", "current_location"))


def items_of(character, write=None):
    """持ち物を控えの形（`{鍵: 辞書}`）で。読めなければ None。

    入れ物も品も JSON に落ちないオブジェクトなので、`items` が1件ずつ均す。
    素直に属性を控えると持ち物が丸ごと落ちる（実機。
    `331_` の店の主人に品が並んでいても控えは空だった。入れ物だけ剥がしても
    中身が `Item` のままなので、やはり落ちる）。
    """
    records, _lost = items.to_records(character, write=write)
    return records


def set_items(app, character, records, write=None):
    """控えの持ち物を実体へ戻す。戻した件数を返す。

    入れ物は `Character.__init__` が作る（`inventory` は受け取らない）。
    品はゲーム自身に作り直させる（`items.rebuild`）。
    """
    made = items.rebuild(app, character, records, write=write)
    if made and write:
        write("modnpc: {} item(s) put back".format(made))
    return made


def snapshot_of(character):
    """実体の33項目のうち JSON に落ちるものを写す（セーブの項目名で）。"""
    out = {}
    for field in npcs.NEW_NPC_TEMPLATE:
        if field in SNAPSHOT_SKIP:
            continue
        attr = FIELD_TO_ATTR.get(field, field)
        if not hasattr(character, attr):
            continue
        value = getattr(character, attr)
        if field == "inventory":
            value = items_of(character)      # 入れ物ではなく1件ずつ均した辞書
        if _jsonable(value):
            out[field] = copy.deepcopy(value)
    return out


def _keep_equipment(app, npc_id, character, snapshot):
    """身に着けている品を写しに入れる。`equipments` は id にそろえ、持ち物の外に居る品も持ち物として足す。

    装備欄の MOD（`333_`）は着けた品を持ち物から抜いて自分で持ち、セーブの書き出しで足している。
    ここも同じ形にしないと、読み直しで装備が消える（実機）。
    貸しの間は元の装備の id を書き、その品は前の写しから引く（貸した品は控えない）。
    """
    from . import equipment
    lent = equipment._entry(character)
    worn = getattr(character, "equipments", None)
    refs = dict(worn) if isinstance(worn, dict) else {}
    if lent is not None:
        refs.update(lent["kept"])
    refs = {key: equipment._ref_id(ref) for key, ref in refs.items()}
    snapshot["equipments"] = {key: ref for key, ref in refs.items() if ref is not None}
    inventory = snapshot.setdefault("inventory", {})
    if not isinstance(inventory, dict):
        return
    if lent is None:
        for _region, item in equipment.worn(app, character):
            key, data = getattr(item, "id", None), items.to_dict(item)
            if key is not None and data is not None:
                inventory.setdefault(str(key), data)
    before = (_persisted_entry(app, owner_of_id(npc_id), npc_id) or {}).get("snapshot") or {}
    for key in snapshot["equipments"].values():
        if key not in inventory and key in (before.get("inventory") or {}):
            inventory[key] = copy.deepcopy(before["inventory"][key])


def _changes_of(app, npc_id, character):
    """1人ぶんの控えの書き換え。雇える人物は居場所・パーティ・名簿も入れ、素データも写しに合わせる。"""
    snapshot = snapshot_of(character)
    if not is_hireable(npc_id):
        return {"snapshot": snapshot}
    _keep_equipment(app, npc_id, character, snapshot)
    changes = dict(_membership(app, npc_id), snapshot=snapshot, spawned=True)
    spot = _sync_spot(app, npc_id)
    if spot:
        changes["place"] = spot
        # ゲームの組み立ては素データの居場所を読む
        snapshot.update(current_area=spot[0], current_location=spot[1])
    data = _record(npc_id).get("data")
    if isinstance(data, dict):
        data.update(copy.deepcopy(snapshot))     # 本物の NPC も、保存のたびに素データが実体に追いつく
    return changes


def snapshot_all(app, write=None):
    """世界に居る MOD の NPC 全員の実体を控えに写す。ゲームの保存と同じ時点で呼ぶ。

    正規 NPC はゲームがセーブに書く。MOD の NPC はそこに出さないので、
    同じ時点で同じ中身をこちらが控える（会話の記憶・HP・詳細生成の結果・`is_dead`）。
    """
    # 写しを全員ぶん控えに入れてから1回だけ書き出す（1人ごとに書くと控えのファイル全体を人数ぶん書き直す）。
    key, bucket = _bucket(app)
    if key is None:
        return []
    taken = []
    for npc_id, record in list(registry().items()):
        if not is_mod_npc(npc_id):
            continue
        character = _character_at(app, npc_id)
        if character is None:
            continue
        if not (record.get("placed") or npc_id in (_roster(app) or {})):
            continue
        owner = owner_of_id(npc_id)
        if not owner:
            continue
        _put_entry(bucket, owner, npc_id, _changes_of(app, npc_id, character))
        taken.append(npc_id)
    done = taken if taken and store().save(key, bucket) else []
    # 控えは保存のたびに取るが、行は写した顔ぶれが変わったときだけ書く（`modfacility` と同じ）。
    if write and done and _changed("snapshot", tuple(done)):
        write("modnpc: snapshot of {} taken".format(", ".join(done)))
    return done


def restore_world(app, world=None, save_data_dict=None, write=None):
    """世界を読んだ直後、控えから建て直す。

    控えは持ち主ごとなので、**その持ち主の層が今の世代に登録されているものだけ**戻す
    （MOD を外していれば何も戻らない）。
    `spawned` なら写し（`snapshot`）を材料に組み直して置く。
    """
    found = store()
    if found is None:
        return []
    key = state.playthrough_key_of_dict(save_data_dict, None) if save_data_dict is not None else None
    if not key:
        key = state.playthrough_key(app)
    if not key or key == state.UNKNOWN_WORLD:
        return []
    done = []
    _BUILDING["save_data_dict"] = save_data_dict
    try:
        return _restore_bucket(app, found, key, done, world, save_data_dict, write)
    finally:
        _BUILDING["save_data_dict"] = None


def _restore_bucket(app, found, key, done, world, save_data_dict, write):
    """`restore_world` の中身。"""
    with keyed(key):
        bucket = found.load(key, fresh=True)
        for owner, owned in list((bucket or {}).items()):
            if not isinstance(owned, dict):
                continue
            for npc_id, entry in _by_party_order(owned):
                layer = _layer_of(owner, npc_id) or _adopted_layer(owner, npc_id, write=write)
                if layer is None or not isinstance(entry, dict) or not is_mod_npc(npc_id):
                    continue
                record = _record(npc_id)
                snap = entry.get("snapshot")
                record["snapshot"] = copy.deepcopy(snap) if isinstance(snap, dict) else None
                if entry.get("spawned") and layer.get("hireable"):
                    variables = (save_data_dict or {}).get("game_variables")
                    _restore_hireable(app, npc_id, entry, world=world, write=write,
                                      variables=variables if isinstance(variables, dict) else {})
                elif entry.get("spawned") and (isinstance(snap, dict) or not _adopted(owner)):
                    # `adopt` の人は初期値がコードに無い。写しの無い控え（作る途中で落ちた）からは組まない。
                    # 読み直しの最中は `app.world` がまだ前の世界なので `world` を渡す。
                    _restore_kept(app, npc_id, entry, world=world, write=write)
                done.append((owner, npc_id))
    if write and done:
        write("modnpc: restored {} entr(y/ies) from the state of {!r}".format(
            len(done), key))
    return done


# --------------------------------------------------------------------------
# 取っ手
# --------------------------------------------------------------------------
#: `config` の中で個別に読み書きしたい鍵。
CONFIG_KEYS = ("is_dead", "is_player", "level_of_detail", "difficulty_level")


class Npc(object):
    """1人ぶんの取っ手。`modnpc.get(app, id)` で得る。

        npc = modnpc.get(app, "35")            # 正規 NPC
        npc = modnpc.get(app, "mod:x:clerk")   # MOD の NPC
        npc.is_dead                            # config['is_dead']
        npc.profile = npc.profile + "\n…"     # 実体へそのまま書く
        npc.physical_integrity                 # ローダが知らない属性も実体へそのまま素通し

    **隠さない。** セーブの33項目は同名のプロパティで実体を読み書きし
    （`ability_scores` ↔ `original_ability_scores`、`knowledge` ↔ `knowledges` の名前の違いだけ
    吸収する）、それ以外の名前も実体へそのまま通す。
    真実は実体1つで、ローダは変換も戻しもしない:

    - MOD の NPC: 書いた値はそのまま生き、保存のたびに控えへ写され（`snapshot_all`）、
      読み直しで戻る。写しの辞書（`data`）にも同じ値を入れる（ゲームがそこを読む）
    - 正規 NPC: 書いた値は**本物の変更**で、ゲームがセーブに書く。MOD を外しても残るので、
      戻すのは書いた MOD の責任（`npcs.make_npc` と同じ性質。頼み文だけに効かせたいなら `notes`）
    - HP は `current_hp` / `max_hp` / `original_max_hp` の3つ組（GAME.md §2.22）。1つだけ動かすと
      本体の不変条件を破る
    """

    __slots__ = ("app", "npc_id", "world")

    def __init__(self, app, npc_id, world=None):
        object.__setattr__(self, "app", app)
        object.__setattr__(self, "npc_id", str(npc_id))
        object.__setattr__(self, "world", world)

    # -- 生のもの -----------------------------------------------------------
    @property
    def is_mod(self):
        return is_mod_npc(self.npc_id)

    @property
    def record(self):
        """登録簿の記録。層が無ければ None。"""
        return registry().get(self.npc_id)

    @property
    def layers(self):
        return layers_for(self.npc_id)

    @property
    def character(self):
        """実体。世界に居なければ None（MOD の NPC は降ろした後も記録に残る）。"""
        return _character_at(self.app, self.npc_id, self.world)

    @property
    def exists(self):
        """実体があるか。"""
        return self.character is not None

    @property
    def in_world(self):
        """名簿（`world.characters`）に載っているか。ゲームから見えるかはこちら。"""
        characters = _roster(self.app, self.world)
        return isinstance(characters, dict) and self.npc_id in characters

    @property
    def data(self):
        """MOD の NPC の素データの写し（`spawn` が置いたもの）。正規 NPC では None（本物はここから触らない）。"""
        record = self.record
        if isinstance(record, dict) and isinstance(record.get("data"), dict):
            return record["data"]
        return None

    # -- 書く ----------------------------------------------------------------------
    def _write(self, attr, value, field=None):
        character = _character_at(self.app, self.npc_id, self.world)
        if character is None:
            raise AttributeError("{} is not in the world; cannot set {!r}".format(
                self.npc_id, attr))
        setattr(character, attr, value)
        data = self.data
        if field is not None and isinstance(data, dict) and field in data:
            data[field] = value                 # 写しも同じ値に（ゲームがそこを読む）

    def _config_get(self, key):
        character = self.character
        config = getattr(character, "config", None) if character is not None else None
        return config.get(key) if isinstance(config, dict) else None

    def _config_set(self, key, value):
        character = self.character
        config = getattr(character, "config", None) if character is not None else None
        if not isinstance(config, dict):
            raise AttributeError("{} has no config".format(self.npc_id))
        config[key] = value                     # 写しとは同じ辞書

    def set(self, field, value):
        """`npc.profile = …` と同じ（名前が変数に入っているとき用）。"""
        setattr(self, field, value)

    # -- 実体の属性 -------------------------------------------------------------
    def __getattr__(self, name):
        # プロパティと slot 以外はここへ来る。実体へ素通し。
        character = _character_at(self.app, self.npc_id, self.world)
        if character is None:
            raise AttributeError("{} is not in the world; cannot read {!r}".format(
                self.npc_id, name))
        return getattr(character, name)

    def __setattr__(self, name, value):
        if name in Npc.__slots__ or isinstance(getattr(type(self), name, None), property):
            object.__setattr__(self, name, value)
            return
        self._write(name, value)

    def __repr__(self):
        return "Npc({!r}, {})".format(self.npc_id, "in world" if self.exists else "absent")

    # -- 既存の関数の同名メソッド ---------------------------------------------
    def register(self, owner, **kwargs):
        return register(owner, self.npc_id, **kwargs)

    def unregister(self, owner, write=None):
        return unregister(owner, self.npc_id, app=self.app, write=write)

    def spawn(self, write=None):
        return spawn(self.app, self.npc_id, world=self.world, write=write)

    def despawn(self, write=None):
        return despawn(self.app, self.npc_id, world=self.world, write=write)

    def place(self, area_id, facility_id, owner=False, write=None, listed=True):
        # 取っ手の世界も渡す（`spawn` / `despawn` と同じ。`World.__init__` の中では app.world がまだ前の世界）
        return place(self.app, self.npc_id, area_id, facility_id, owner=owner, listed=listed,
                     world=self.world, write=write)

    def unplace(self, write=None):
        return unplace(self.app, self.npc_id, world=self.world, write=write)

    def snapshot(self):
        """いまの実体の写し（`snapshot_of`）。控えには書かない。"""
        character = self.character
        return snapshot_of(character) if character is not None else None


def _field_property(field):
    attr = FIELD_TO_ATTR.get(field, field)

    def getter(self):
        character = self.character
        if character is not None and hasattr(character, attr):
            return getattr(character, attr)
        data = self.data
        return data.get(field) if isinstance(data, dict) else None

    def setter(self, value):
        self._write(attr, value, field=field)

    getter.__doc__ = "セーブの項目 `{}`（実体では `{}`）。".format(field, attr)
    return property(getter, setter)


def _config_property(key):
    return property(lambda self: self._config_get(key),
                    lambda self, value: self._config_set(key, value))


for _field in npcs.NEW_NPC_TEMPLATE:
    setattr(Npc, _field, _field_property(_field))
for _key in CONFIG_KEYS:
    setattr(Npc, _key, _config_property(_key))
del _field, _key


def get(app, npc_id, world=None):
    """id から取っ手を返す。登録簿にも名簿にも居なければ None。"""
    npc_id = str(npc_id)
    handle = Npc(app, npc_id, world)
    if handle.record is not None or handle.character is not None:
        return handle
    return None


# --------------------------------------------------------------------------
# 呼ぶ
# --------------------------------------------------------------------------
def fire(site, app, npc_id, *, character=None, args=None, world=None,
         write=None):
    """その id に積まれた層のフックを順に呼ぶ。`[(持ち主, 戻り値), ...]`。

    フックの例外は飲む（1本の MOD の失敗で関所を止めない）。
    飲んだことはローダのログに残す（`safe=True` と同じ考えで、見えなくするためではない）。
    `info` は `{"site", "app", "npc_id", "character", "args", "world", "owner"}`。
    層は `layers_for` の順（id 指定の層の後に `ANY` の層）。
    """
    return _reg.fire(site, app, npc_id, layers_for(npc_id), character,
                     args=args, world=world, write=write)


def fire_all(site, app, *, args=None, world=None, write=None):
    """登録されている全員に同じ場面を通知する。`on["world"]` 用。"""
    return _reg.fire_all(fire, site, app, args=args, world=world, write=write)


# --------------------------------------------------------------------------
# 関所
# --------------------------------------------------------------------------
#: セーブに焼かれる、NPC の id を載せた選択肢の器（`app` の属性。`game_variables` はここから組まれる）。
#: 実セーブの `game_variables.buttons_backup` に
#: `{"spec": {"cls_name": "ConversationStartManager", "args": ["35"]}}` が在る（確認済み）。
#: **ここは落とさない**。落としていた頃は、「会話する」の一覧を出したまま保存すると
#: MOD の NPC の項目だけが抜けた一覧が焼かれ、ロードで「やめる」だけの画面が戻った
#: （実機。店で主人の一覧を出したまま保存→ロードで「店の選択肢が消えた」）。
#: ゲームは一覧を出したままの保存を再開できるので、その挙動を壊さない（会話の途中と同じ判断）。
#: 押されるのは `restore_world` が NPC を戻した後なので id は解ける。
#: セーブのファイルには書かない。書き出しの直前に写しから外して控え、読み込みで戻す（「会話の続き」の節）。
SAVED_CHOICE_ATTRS = ("buttons", "buttons_backup", "buttons_backup_for_shopping")
#: 選択肢と同じ形の `PhaseSpec` を1つだけ持つ器（自由入力が次に呼ぶもの）。
SAVED_SPEC_ATTRS = ("function_correspond_to_input", "input_backup",
                    "input_backup_for_shopping")
#: 戦闘中の敵。id を鍵に持つ項目だけを外す。特定の相手との戦闘では鍵が名前なので残り、
#: セーブには敵の中身が入る（id は入らない）。戦闘の途中から読み直すのに要るので、名前の項目は外さない。
SAVED_ENEMY_ATTRS = ("current_enemy_dict",)
#: 相手の id を持つ旗。`in_conversation` は真偽ではなく**話している相手の id**が入る
#: （実機）。**実行中の値は落とさない。** 保存の間だけ落として戻す形は、その間の画面と会話に響く。
#: セーブのファイルには書かず、控えから戻して会話から再開する（「会話の続き」の節）。
CONVERSATION_ATTR = "in_conversation"
#: パーティの id が並ぶ器。`ui.party_stores` は「いまのパーティ」だけを見るが、
#: セーブには `original_party`（クエスト前の編成）も焼かれる。
#:
#: 雇えない人物の加入は関所が断る（`PARTY_TARGET`）。
#: 雇える人物は保存の間ここから外し、載っていた位置と人数を控えて（`_membership`）ロードで戻す（`_return_to_party`）。
SAVED_PARTY_ATTRS = ("party", "original_party")
#: 戦闘の間だけ id が並ぶリスト（逃がした仲間・降参した敵）。
ESCAPED_ATTR = ui.ESCAPED_ATTR
SAVED_BATTLE_LISTS = (ESCAPED_ATTR, "surrendered_characters")
#: 戦闘の途中かの旗（`app` の属性と `game_variables` の同名の項目）。
BATTLE_FLAGS = ("in_battle", "in_boss_battle", "in_colosseum_battle")


def _spec_mentions(value, mod_ids):
    """`PhaseSpec`（またはその辞書）の `args` が MOD の NPC を指しているか。

    実行時は `PhaseSpec` のオブジェクト、セーブから復元された直後は辞書のことがある。
    どちらでも読む（`ui.spec_data` はオブジェクトだけを見る）。
    """
    data = value if isinstance(value, dict) and "cls_name" in value else ui.spec_data(value)
    args = data.get("args") if isinstance(data, dict) else None
    if not isinstance(args, (list, tuple)):
        return False
    return any(str(arg) in mod_ids for arg in args)


def _party_dicts(app, attrs=SAVED_PARTY_ATTRS):
    """実行時のパーティ。`app.party` は `{id: Character}` の辞書で、保存はその鍵を並べて書く（実機）。`[(属性, 辞書), ...]`。"""
    return [(attr, getattr(app, attr)) for attr in attrs
            if isinstance(getattr(app, attr, None), dict)]


def _party_lists(app, attrs=SAVED_PARTY_ATTRS):
    """パーティの id が並ぶリスト。`app` の属性と `game_variables` の同名の両方。辞書の分は `_party_dicts`。"""
    seen, out = set(), []

    def add(label, value):
        if isinstance(value, list) and id(value) not in seen:
            seen.add(id(value))
            out.append((label, value))

    for attr in attrs:
        add("app." + attr, getattr(app, attr, None))
    variables = getattr(app, "game_variables", None)
    if isinstance(variables, dict):
        for attr in attrs:
            add("game_variables[{!r}]".format(attr), variables.get(attr))
    return out


def _entry_mentions(entry, mod_ids):
    """ボタン1つ（`{"text":…, "spec":…}`）が MOD の NPC を指しているか。"""
    if not isinstance(entry, dict):
        return False
    return _spec_mentions(entry.get("spec"), mod_ids)


def scrub_saved_refs(app, mod_ids, write=None, undo=None, members=None):
    """保存に焼かれる器から MOD の NPC への参照を落とす。戻すための控えを返す。

    落とすのは保存の窓の間だけで、`unscrub_saved_refs` が元の器へ戻す
    （ゲームが同じ器を握っているので、器そのものは替えない）。
    保存は別スレッドで走り、その間にも名簿や預かりは書き換わる。
    控えるのは落とした分だけで、戻すときも落とした分だけを差し込む。
    `members` はパーティと名簿から外す id。省くと `mod_ids` と同じ（会話の相手はここにだけ入る。`hide`）。
    `undo` に並びを渡すと、書き換えるたびにそこへ積む（途中で投げても、
    そこまでに落としたものは戻せる）。
    """
    if undo is None:
        undo = []
    mod_ids = set(str(npc_id) for npc_id in mod_ids)
    members = mod_ids if members is None else set(str(npc_id) for npc_id in members)
    if not mod_ids and not members:
        return undo
    # 選択肢（`SAVED_CHOICE_ATTRS`）は落とさない。落とすと一覧を出したまま保存したセーブが
    # 「やめる」だけの画面で戻る（実機。定数の注記）。
    for attr in SAVED_SPEC_ATTRS:
        value = getattr(app, attr, None)
        if value is None or not _spec_mentions(value, mod_ids):
            continue
        try:
            setattr(app, attr, None)
        except Exception:
            log_exc("modnpc: cannot scrub {}".format(attr))
            continue
        undo.append(("attr", attr, value))
        if write:
            write("modnpc: save: {} pointed at a mod npc; lifted".format(attr))
    _hide_from_party(app, members, undo, write=write)
    lists = _party_lists(app, SAVED_PARTY_ATTRS + SAVED_BATTLE_LISTS)
    if any(is_hireable(npc_id) for npc_id in members):
        lists.extend(("adventurer_npcs of area {}".format(area_id), roster)
                     for area_id, roster in _area_rosters(app))
    for label, store in lists:
        gone = [(index, member) for index, member in enumerate(store)
                if str(ui.element_id(member)) in members]
        if not gone:
            continue
        undo.append(("list", store, gone))
        store[:] = [member for member in store if str(ui.element_id(member)) not in members]
        if write:
            write("modnpc: save: a mod npc lifted from {}".format(label))
    for attr in SAVED_ENEMY_ATTRS:
        value = getattr(app, attr, None)
        if not isinstance(value, dict):
            continue
        present = [key for key in value if str(key) in mod_ids]
        if not present:
            continue
        undo.append(("dict", value, (list(value), {key: value[key] for key in present})))
        for key in present:
            value.pop(key, None)
        if write:
            write("modnpc: save: {} mod npc(s) lifted from {}".format(
                len(present), attr))
    return undo


def _hide_from_party(app, mod_ids, undo, write=None):
    """実行時のパーティの辞書を、保存の間だけ `_RosterView`（反復では隠し、id では引ける）に替える。

    もう隠している最中なら、前に隠した分と合わせて元の辞書から作り直す（重ねると、前の分が引けなくなる）。
    """
    for attr, members in _party_dicts(app, SAVED_PARTY_ATTRS + SAVED_BATTLE_LISTS):
        present = [key for key in members if str(key) in mod_ids]
        if not present:
            continue
        before = list(members.hidden) if isinstance(members, _RosterView) else []
        view = _RosterView(_plain_source(members), present + before)
        setattr(app, attr, view)
        undo.append(("view", attr, view))
        if write:
            write("modnpc: save: {} mod npc(s) hidden from app.{}".format(len(present), attr))


def _put_back(store, gone):
    """`store`（並び）へ、落とした `[(位置, 中身), ...]` を差し戻した並びを返す。`store` は書き換えない。

    その間に足された人と外された人はそのまま残す。登録簿から外れた MOD の NPC は戻さない。
    """
    out = list(store)
    ids = {str(ui.element_id(member)) for member in out}
    for index, member in sorted(gone, key=lambda pair: pair[0]):
        npc_id = str(ui.element_id(member))
        if npc_id in ids or (is_mod_npc(npc_id) and npc_id not in registry()):
            continue
        out.insert(min(index, len(out)), member)
        ids.add(npc_id)
    return out


def _whole_list(app, store):
    """保存の間に落としている分も入れた並び。保存の最中でなければ写しを返すだけ。"""
    session = getattr(app, SAVING_ATTR, None)
    out = list(store)
    for kind, target, gone in reversed(session["payload"]["scrubbed"] if session else []):
        if kind == "list" and target is store:
            out = _put_back(out, gone)
    return out


def unscrub_saved_refs(app, undo):
    """`scrub_saved_refs` が落としたものを戻す。"""
    for kind, target, old in reversed(undo or []):
        try:
            if kind == "attr":
                if getattr(app, target, None) is None:      # 保存の間に新しい値が入っていれば、そちらを残す
                    setattr(app, target, old)
            elif kind == "view":
                if getattr(app, target, None) is old:
                    setattr(app, target, old.source)
            elif kind == "list":
                target[:] = _put_back(target, old)
            elif kind == "dict":
                # 落とした分だけを元の並びの位置へ戻す。保存の間に足された分は後ろ、消された分は消えたまま
                before, gone = old
                now = dict(target)
                merged = {key: now[key] if key in now else gone[key]
                          for key in before if key in now or key in gone}
                merged.update((key, value) for key, value in now.items() if key not in merged)
                target.clear()
                target.update(merged)
        except Exception:
            log_exc("modnpc: cannot put {} back after the save".format(target))


def talking_with(app):
    """いま会話している相手の id。会話していなければ空。

    `in_conversation` は真偽ではなく**相手の id**が入る（実機）。
    """
    value = getattr(app, CONVERSATION_ATTR, None)
    return str(value) if isinstance(value, str) and value else ""


#: 保存で隠している最中の状態（`app` の属性）。`{"depth": 重なっている保存の数, "payload": 戻すための控え}`。
SAVING_ATTR = "_instantale_modnpc_saving"
#: 隠す・戻す・保存の間に名簿へ載せる、の3つを重ねない。
_SAVING_LOCK = threading.RLock()


def hide(app, *, world=None, write=None, into=None):
    """保存の直前。MOD の NPC を名簿と素データの反復から隠す。

    戻すための控えを返す（`restore` にそのまま渡す）。
    `into` に空の dict を渡すと控えをそこへ書くたびに積むので、途中で投げても
    そこまでに外したものは `restore(app, into)` で戻る（保存の関所はこちらを使う）。

    **いま話している相手だけは痕跡を残す。** ゲームは会話の途中を保存して再開できる
    （`in_conversation` に相手の id、`current_conversation_history` に流れ、選択肢は会話のもの）。
    その id を選択肢や旗から落とすと、**ロードしても会話から再開できない** ―
    相手の居ない会話の残骸だけが並ぶ（実機。「NPC が消えた」）。
    ロードは `restore_world` が名簿を戻してから続きが動くので、id は解ける。

    保存が重なったら、前の保存が隠している状態に加わる。戻すのは最後に終わった保存（`restore`）。
    """
    hidden = into if into is not None else {}
    with _SAVING_LOCK:
        session = getattr(app, SAVING_ATTR, None)
        if session is None:
            hidden.update({"taken": [], "placed": [], "view": None,
                           "plain_views": [], "scrubbed": [], "world": world})
            session = {"depth": 0, "payload": hidden}
            setattr(app, SAVING_ATTR, session)
        else:
            hidden.update(session["payload"])
        session["depth"] += 1
        hidden["session"] = session
        return _hide(app, hidden, session["payload"], world, write)


def _hide(app, hidden, payload, world, write):
    """`hide` の中身。書き換えるたびに `payload` へ積む。すでに隠している物はそのまま。"""
    taken, placed = [], payload["placed"]
    scrubbed, plain_views = payload["scrubbed"], payload["plain_views"]
    characters = _roster(app, world)
    talking = talking_with(app)
    # 名簿と素データだけでは足りない。選択肢・自由入力・パーティ・敵にも id が載る。
    # 会話中の相手は除く（上の注記）。
    others = [npc_id for npc_id in registry() if is_mod_npc(npc_id) and npc_id != talking]
    # 会話の相手でも、雇える人物はパーティと名簿からは外す。残すと MOD を外した後のロードで仲間を組めない
    scrub_saved_refs(app, others, write=write, undo=scrubbed,
                     members=others + [talking] if talking and is_hireable(talking) else others)
    if talking and is_mod_npc(talking) and write:
        write("modnpc: save: {} is in a conversation; its trace is kept so the "
              "save can pick it up".format(talking))
    for npc_id in list(registry()):
        if not is_mod_npc(npc_id):
            continue
        record = registry()[npc_id]
        spot = record.get("placed")
        if spot and not is_hireable(npc_id):     # 雇える人物は施設に何も書いていない
            # 置き場所は変わらないので控えは書かない（`_place` の注記）。
            # 積むのは外し終えてから。外す前に投げた人を戻しで置き直すと、
            # 自分を「元の主」として取り直してしまう。
            _unplace(app, npc_id, world=world, write=None, persist=False)
            placed.append((npc_id, spot))
        if LIFT_ROSTER and characters is not None and npc_id in characters:
            taken.append(npc_id)
    if taken:
        # 名簿から外さない。反復だけ隠す辞書に差し替える（`_RosterView`）。
        target = world if world is not None else getattr(app, "world", None)
        source = characters.source if isinstance(characters, _RosterView) else characters
        view = _RosterView(source, taken)
        try:
            target.characters = view
            payload["view"] = hidden["view"] = view
            payload["taken"][:] = taken
        except Exception:
            log_exc("modnpc: cannot swap the roster for the save")
    # 素データの写しも同じ形で隠す（保存は `save_data_dict['npcs']` をそのまま書く）。
    if LIFT_ROSTER:
        mod_ids = [npc_id for npc_id in registry() if is_mod_npc(npc_id)]
        for holder, key in _plain_containers(app):
            source = _plain_source(holder[key])
            present = [npc_id for npc_id in mod_ids if npc_id in source]
            if not present or (isinstance(holder[key], _RosterView)
                               and all(npc_id in holder[key].hidden for npc_id in present)):
                continue
            plain_view = _RosterView(source, present)
            holder[key] = plain_view
            plain_views.append((holder, key, plain_view))
    if write and taken:
        write("modnpc: save: {} instance(s) hidden from the roster".format(len(taken)))
    return hidden


def restore(app, hidden, *, world=None, write=None):
    """保存の直後。引き上げたものを戻す。`hide` が途中で投げた控えも受ける。

    ほかの保存がまだ書いていれば戻さない。最後に終わった保存が、まとめて戻す。
    """
    with _SAVING_LOCK:
        session = hidden.pop("session", None) if isinstance(hidden, dict) else None
        if session is None:
            return
        session["depth"] -= 1
        if session["depth"] > 0:
            return
        if getattr(app, SAVING_ATTR, None) is session:
            setattr(app, SAVING_ATTR, None)
        _restore(app, session["payload"], world, write)


def _restore(app, hidden, world, write):
    """`restore` の中身。"""
    if world is None:
        world = hidden.get("world")
    view = hidden.get("view")
    if view is not None:
        target = world if world is not None else getattr(app, "world", None)
        if getattr(target, "characters", None) is view:
            try:
                target.characters = view.source
            except Exception:
                log_exc("modnpc: cannot put the roster back after the save")
    unscrub_saved_refs(app, hidden.get("scrubbed"))
    for holder, key, view in hidden.get("plain_views") or ():
        if holder.get(key) is view:
            holder[key] = view.source
    for npc_id, spot in hidden.get("placed") or ():
        area_id, facility_id, _owner_was, was_owner, listed = _spot_of(spot)
        try:
            # 置き場所は保存の前と同じなので控えは書かない。`listed` も引き継ぐ
            # （落とすと一覧に出さない人が保存のたびに一覧へ出る）。
            _place(app, npc_id, area_id, facility_id, owner=bool(was_owner),
                   listed=listed, world=world, write=None, persist=False)
        except Exception:
            log_exc("modnpc: cannot place {} back after the save".format(npc_id))


# --------------------------------------------------------------------------
# 会話の続き
# --------------------------------------------------------------------------
# セーブには、MOD の人物を指す会話の続きと選択肢を書かない。ローダごと外して読んでも落ちない形にする
# （外した側にはフックが無いので、読み込みでは避けられない。GAME.md §2.8、VERIFICATION.md §3.162）。
#
#   書き出し  `write_obfuscated_json_file` に渡る辞書の**写し**から外し、外した分を `<周回の鍵>.talk` に控える。
#             実行中の `app` の値は触らない（画面も会話もそのまま続く）
#   読み込み  `World.__init__` の後、控えの印がセーブと合い、相手が世界に居れば、セーブの辞書へ戻す。
#             ゲームはその後にここから会話の続きを組む
#
# MOD なしで遊んで保存し直したセーブは印が合わないので、控えは使わない。

#: セーブの `game_variables` のうち、MOD の人物を指しうる項目。
TALK_LIST_KEYS = ("buttons", "buttons_backup", "buttons_backup_for_shopping")
TALK_SPEC_KEYS = ("function_dict_correspond_to_input", "input_backup", "input_backup_for_shopping")
TALK_FLAG_KEYS = ("in_conversation", "in_action_in_conversation", "current_conversation_history")
TALK_OTHER_KEYS = ("pending_employment",)
TALK_KEYS = TALK_LIST_KEYS + TALK_SPEC_KEYS + TALK_FLAG_KEYS + TALK_OTHER_KEYS
#: 会話の外の自由入力（会話の前の `function_dict_correspond_to_input`。実セーブ）。
FREE_INPUT_SPEC = {"cls_name": "FreeInputStart", "args": []}
#: 会話の前の選択肢が1つも残らないときに置くボタン（ゲームの「やめる」。施設の選択肢へ戻る）。
BACK_BUTTON = {"text": "やめる", "spec": {"cls_name": "JustSetButtonToNormalPhase", "args": []}}
#: 引数に人物の id を取る、会話の `PhaseSpec`。登録簿に居ない `mod:` の id でも人物として扱う。
TALK_SPEC_PREFIX = "Conversation"
#: 書き出す写しから外す段の名前と順（`_savecopy`）。`modfacility` の立ち位置の段より先に外し、後に戻す。
TALK_STAGE = "talk"
TALK_STAGE_ORDER = 10

talk_store = _talk_stores.store
bind_talk_store = _talk_stores.bind


def _saved_npc_ids(spec):
    """セーブの形の `PhaseSpec`（`{"cls_name", "args"}`）が指す MOD の人物の id。"""
    if not isinstance(spec, dict):
        return []
    args = spec.get("args")
    if not isinstance(args, (list, tuple)):
        return []
    talking = str(spec.get("cls_name") or "").startswith(TALK_SPEC_PREFIX)
    known = registry()
    return [arg for arg in args
            if isinstance(arg, str) and is_mod_npc(arg) and (arg in known or talking)]


def _saved_ids_of(key, value):
    """`game_variables` の1項目が指す MOD の人物の id（重複なし、出た順）。"""
    found = []
    if key in TALK_LIST_KEYS:
        for entry in value if isinstance(value, list) else ():
            found.extend(_saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None))
    elif key in TALK_SPEC_KEYS:
        found.extend(_saved_npc_ids(value))
    elif key == CONVERSATION_ATTR:
        if isinstance(value, str) and is_mod_npc(value):
            found.append(value)
    elif key in TALK_OTHER_KEYS and value is not None:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            text = ""
        found.extend(npc_id for npc_id in registry() if is_mod_npc(npc_id) and npc_id in text)
    return list(dict.fromkeys(found))


def _without_mod_entries(entries):
    """ボタンの並びから、MOD の人物を指すものを除いた並び。"""
    return [entry for entry in entries
            if not _saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None)]


def strip_talk_from(data):
    """書き出す辞書から、MOD の人物を指す会話の続きと選択肢を外した**写し**を返す。`(辞書, 外した分)`。

    外すものが無ければ元の辞書と空の辞書。元の辞書は触らない。
    MOD の人物と会話している最中なら、会話の前の形にする
    （選択肢は `buttons_backup`、自由入力は `input_backup`。ゲームが会話の終わりに戻すのと同じ値。VERIFICATION.md §3.162）。
    """
    variables = data.get("game_variables") if isinstance(data, dict) else None
    if not isinstance(variables, dict):
        return data, {}
    new = dict(variables)
    if _saved_ids_of(CONVERSATION_ATTR, variables.get(CONVERSATION_ATTR)):
        before = variables.get("buttons_backup")
        new["buttons"] = list(before) if isinstance(before, list) else []
        spec = variables.get("input_backup")
        new["function_dict_correspond_to_input"] = spec if isinstance(spec, dict) else dict(FREE_INPUT_SPEC)
        new[CONVERSATION_ATTR] = False
        new["in_action_in_conversation"] = False
        new["current_conversation_history"] = []
    for key in TALK_LIST_KEYS:
        if isinstance(new.get(key), list):
            kept = _without_mod_entries(new[key])
            if len(kept) != len(new[key]):
                new[key] = kept
    if not new.get("buttons") and variables.get("buttons"):
        # 字はゲームの訳の表で引く（英語の表示のセーブに日本語の字を残さない）
        back = copy.deepcopy(BACK_BUTTON)
        back["text"] = i18n.game(back["text"])
        new["buttons"] = [back]
    for key in TALK_SPEC_KEYS:
        if _saved_npc_ids(new.get(key)):
            new[key] = dict(FREE_INPUT_SPEC)
    for key in TALK_OTHER_KEYS:
        if _saved_ids_of(key, new.get(key)):
            new[key] = None
    kept = {key: variables[key] for key in TALK_KEYS
            if key in variables and new.get(key) != variables[key]}
    if not kept:
        return data, {}
    out = dict(data)
    out["game_variables"] = new
    return out, kept


def talk_stamp(data):
    """セーブの辞書の、会話の続きの控えと突き合わせる印。読めなければ空。

    外した後の項目と経過日数から作る。MOD なしで遊んで保存し直したセーブでは合わなくなる。
    """
    variables = data.get("game_variables") if isinstance(data, dict) else None
    if not isinstance(variables, dict):
        return ""
    world = data.get("world_data")
    seen = {key: variables.get(key) for key in TALK_KEYS}
    seen["days_elapsed"] = world.get("days_elapsed") if isinstance(world, dict) else None
    try:
        text = json.dumps(seen, sort_keys=True, ensure_ascii=True, default=str)
    except Exception:
        return ""
    return hashlib.sha1(text.encode("ascii", "replace")).hexdigest()


def keep_talk(data, kept, write=None):
    """外した分を、書き出した辞書の印と一緒に控える。外した分が無ければ、前の控えを空にする。"""
    found = talk_store()
    key = state.playthrough_key_of_dict(data, None) if isinstance(data, dict) else None
    if found is None or not key or key == state.UNKNOWN_WORLD:
        return False
    record = {"stamp": talk_stamp(data), "kept": copy.deepcopy(kept)} if kept else {}
    with found.lock:
        if found.load(key) == record:
            return False
        done = found.save(key, record)
    if write and done and _changed("talk", (key, tuple(sorted(kept)))):
        write("modnpc: save: kept {} out of the save of {!r}".format(
            ", ".join(sorted(kept)) or "nothing", key))
    return done


def put_talk_back(save_data_dict, characters, write=None):
    """読み込んだセーブの辞書へ、控えた会話の続きを戻す。戻した項目の名前を返す。

    印が合わないとき（MOD なしで保存し直した・別の周回）は戻さない。
    相手が世界に居ない項目は戻さない（その持ち主の MOD を外している）。選択肢は、居る相手の分だけ戻す。
    """
    found = talk_store()
    variables = save_data_dict.get("game_variables") if isinstance(save_data_dict, dict) else None
    key = state.playthrough_key_of_dict(save_data_dict, None) if isinstance(variables, dict) else None
    if found is None or not key or key == state.UNKNOWN_WORLD:
        return []
    record = found.load(key, fresh=True)
    kept = record.get("kept") if isinstance(record, dict) else None
    if not isinstance(kept, dict) or not kept:
        return []
    if record.get("stamp") != talk_stamp(save_data_dict):
        if write:
            write("modnpc: load: the save of {!r} was written without the kept conversation; "
                  "left as it is".format(key))
        return []
    here = characters if isinstance(characters, dict) else {}

    def present(k):
        return all(npc_id in here for npc_id in _saved_ids_of(k, kept.get(k)))

    back = []
    # 会話の最中の値（旗・流れ・会話の選択肢・会話の自由入力）は、相手が居るときだけ一式で戻す
    in_talk = TALK_FLAG_KEYS + ("buttons", "function_dict_correspond_to_input")
    talking = CONVERSATION_ATTR in kept and present(CONVERSATION_ATTR)
    for k, value in kept.items():
        if k not in TALK_KEYS:
            continue
        if k in in_talk and CONVERSATION_ATTR in kept and not talking:
            continue
        if k in TALK_LIST_KEYS and isinstance(value, list):
            value = [entry for entry in value
                     if all(npc_id in here for npc_id in
                            _saved_npc_ids(entry.get("spec") if isinstance(entry, dict) else None))]
        elif not present(k):
            continue
        variables[k] = copy.deepcopy(value)
        back.append(k)
    if write and back:
        write("modnpc: load: put {} back into the save of {!r}".format(", ".join(sorted(back)), key))
    return back


#: 関所の状態。`{"generation", "owner", "targets"}` か、立っていなければ None。
installed = _reg.installed


def gate_is_live():
    """保存の関所が**今の世代で**立っているか。

    登録簿は `sys` に在って関所より長生きする。
    関所を立てた MOD の `apply()` が失敗した世代では、前の世代の実体が名簿に残ったまま
    関所だけが無く、次の保存が名簿を舐めて落ちる（実機。
    `AttributeError: 'NoneType' object has no attribute 'id'`）。
    だから `spawn` はここが真でなければ載せない。
    """
    return _reg.gate_is_live()


def install(ctx, write=None):
    """関所を立てる。包んだ対象の名前を返す。

    フレームワークを使う MOD が `apply()` の中で呼ぶ。
    何本の MOD が呼んでも、1つの世代につき関所は1つしか立たない
    （2つ立つと、外側と内側が同じものを二度引き上げて二度戻す）。

    立てた MOD が外されていても、`apply()` は注入のたびに全 MOD で走るので
    次の世代では別の MOD が立てる。
    """
    patch.note_gate_writer("modnpc", write)
    bind_store(ctx, write)
    bind_talk_store(ctx, write)
    _read_lift_roster(ctx, write)
    generation = getattr(ctx, "generation", None)
    done = installed()
    if done is not None and done.get("generation") == generation:
        return done.get("targets", [])
    language = []
    targets = _install(ctx, write, language)
    setattr(sys, INSTALLED_ATTR, {"generation": generation,
                                  "owner": getattr(ctx, "_mod", None),
                                  "targets": targets,
                                  "language_targets": language})
    log_unrepeated("modnpc: the gate was declared on {} target(s)".format(len(targets)))
    # 対象は boot ごとに同じなので、変わったときだけ書く（遅れて当て直す boot で繰り返していた）。
    if write and _changed("gate", tuple(targets)):
        write("modnpc: the gate was declared on {}".format(", ".join(targets)))
    return targets


def wrapped_language_targets():
    """今の世代の関所が、言語別のプロンプトのモジュールで包んだ会話の関数の名前（GAME.md §2.12.3）。

    `install` の戻り値は日本語用の対象だけなので、言語別の対象はここで引く。関所が立っていなければ空。
    """
    done = installed()
    return list(done.get("language_targets") or []) if isinstance(done, dict) else []


def _read_lift_roster(ctx, write):
    """`settings/loader.json` の `LIFT_ROSTER_FLAG` を `LIFT_ROSTER` に写す。

    無いか真偽値でなければ既定（True）に戻す。
    前の注入で切ったまま `loader.json` から消した場合も、ここで戻る。
    """
    global LIFT_ROSTER
    runtime_dir = getattr(ctx, "runtime_dir", None)
    if runtime_dir:
        from . import config
        LIFT_ROSTER = config._flag(runtime_dir, LIFT_ROSTER_FLAG, True, "modnpc")
    else:
        LIFT_ROSTER = True
    if not LIFT_ROSTER:
        log("modnpc: {} is off; the mod npcs stay in the roster during saves".format(
            LIFT_ROSTER_FLAG), level="WARN")
        if write:
            write("modnpc: {} is off".format(LIFT_ROSTER_FLAG))


def _install(ctx, write, language=None):
    """関所の中身。宣言した対象の名前を集めて返す。

    言語別のプロンプトのモジュールの会話の関数（GAME.md §2.12.3）も包み、その名前は戻り値に入れずに
    `language`（list）へ積む。

    実際に当たったかはここでは分からない。
    対象のモジュールがまだ読み込まれていなければ保留になり、
    読み込まれた時点で当たる（TECH.md §3.4）。
    当たったかどうかは `ctx.patches()` か `out/status.json` が持つ。
    """
    targets = []

    def save_game(orig, self, *args, **kwargs):
        """保存の間だけ、MOD の持ち物を世界から外す。"""
        # 控えは先に作って `hide` に埋めさせる。途中で投げても、そこまでに
        # 外したもの（パーティ・敵・施設の主など）は後ろの `restore` が戻す。
        hidden = {}
        try:
            fire_all("save", self, args={"phase": "hide"}, write=write)
            snapshot_all(self, write=write)     # ゲームの保存と同じ時点で実体を写す
            hide(self, write=write, into=hidden)
        except Exception:
            log_exc("modnpc: cannot lift the mod npcs before the save")
        try:
            return orig(self, *args, **kwargs)
        finally:
            try:
                restore(self, hidden, write=write)
                fire_all("save", self, args={"phase": "restore"}, write=write)
            except Exception:
                log_exc("modnpc: cannot put the mod npcs back after the save")
    # ローダの `wrap` は差し込むラッパではなく元の関数を返すので、
    # 印は差し込んだ後に対象を引き直して付ける（`gate_is_live` が見る）。
    ctx.wrap(SAVE_TARGET, required=False)(save_game)
    try:
        _owner, _name, current = patch.resolve(SAVE_TARGET)
        if getattr(current, "__wrapper_of__", None) == SAVE_TARGET:
            current.__instantale_modnpc_gate__ = True
    except Exception:
        pass
    targets.append(SAVE_TARGET)

    @ctx.wrap(WORLD_TARGET, required=False, safe=True)
    def world_init(orig, self, save_data_dict=None, app=None, *args, **kwargs):
        """セーブを読んだ直後。前の世界の実体を捨て、建て直しの合図を出す。"""
        _savecopy.entering_load()
        done = False
        try:
            result = orig(self, save_data_dict, app, *args, **kwargs)
            # 控えの鍵は引数の `save_data_dict` から決めて持ち回る。
            # `app.world_dict` はこの時点でまだ前の世界を指していることがあり、
            # `on["world"]` の中で MOD が `spawn` すると前の世界の控えに書いてしまう。
            key = state.playthrough_key_of_dict(save_data_dict, None)
            with keyed(key):
                try:
                    forget(write=write)
                    fire_all("world", app, world=self,
                             args={"save_data_dict": save_data_dict}, write=write)
                    restore_world(app, world=self, save_data_dict=save_data_dict, write=write)
                except Exception:
                    log_exc("modnpc: cannot tell the mods that the world changed")
            done = True
        finally:
            # 人物を戻した後。会話の続きは、建物の中の立ち位置（`modfacility`）の後に戻す（`_savecopy`）
            _savecopy.loaded(save_data_dict, self, app, done)
        return result
    targets.append(WORLD_TARGET)

    @ctx.wrap(WRITE_TARGET, required=False)
    def write_obfuscated_json_file(orig, file_path=None, data=None, *args, **kwargs):
        """書き出しの直前。MOD の人物を指す会話の続きと選択肢を、写しから外して控える。"""
        # 外すのも控えるのも段（`talk`）がする。外側の包みが1回だけ通す（`_savecopy`）
        cleaned, token = _savecopy.outgoing(data)
        try:
            result = orig(file_path, cleaned, *args, **kwargs)
        except BaseException:
            _savecopy.written(token, done=False)
            raise
        _savecopy.written(token)
        return result
    targets.append(WRITE_TARGET)

    def keep_stage(cleaned, kept):
        if isinstance(cleaned, dict) and isinstance(cleaned.get("game_variables"), dict):
            keep_talk(cleaned, kept, write=write)

    def back_stage(save_data_dict, world, _app):
        put_talk_back(save_data_dict, getattr(world, "characters", None), write=write)

    # 会話の続きは建物の中の立ち位置より先に外し、後に戻す（TECH.md §5.7）
    _savecopy.stage(TALK_STAGE, TALK_STAGE_ORDER, strip=strip_talk_from, keep=keep_stage,
                    back=back_stage, live=gate_is_live)

    @ctx.wrap(GENERATE_TARGET, required=False, safe=True)
    def generate_character(orig, self, *args, **kwargs):
        """ゲームが素データから組んだ直後。雇えない MOD の人物なら、元の施設へ据え直す。"""
        result = orig(self, *args, **kwargs)
        npc_id = next((str(value) for value in list(args[:1]) + list(kwargs.values())
                       if is_mod_npc(value)), None)
        if npc_id is not None and not is_hireable(npc_id):
            try:
                app = ui.find_app()
                if app is not None:
                    _put_kept_back(app, npc_id, world=self, write=write)
            except Exception:
                log_exc("modnpc: cannot re-place {} after the game rebuilt it".format(npc_id))
        return result
    targets.append(GENERATE_TARGET)

    @ctx.wrap(CONVERSATION_START_TARGET, required=False, safe=True)
    def conversation_start(orig, self, app=None, character_id=None,
                           *args, **kwargs):
        """会話が組まれる直前。相手が登録されていれば知らせる。"""
        try:
            if character_id is not None and has_layers(character_id):
                fire("conversation_start", app, character_id,
                     character=ui.character_of(app, character_id),
                     args={"manager": self}, write=write)
        except Exception:
            log_exc("modnpc: the conversation_start hook failed")
        return orig(self, app, character_id, *args, **kwargs)
    targets.append(CONVERSATION_START_TARGET)

    @ctx.wrap(CONVERSATION_END_TARGET, required=False, safe=True)
    def conversation_end(orig, self, character_id=None, *args, **kwargs):
        """要約が回った後。記憶を控えるならここ（GAME.md §2.25）。"""
        result = orig(self, character_id, *args, **kwargs)
        try:
            if character_id is not None and has_layers(character_id):
                app = getattr(self, "app", None) or ui.find_app()
                fire("conversation_end", app, character_id,
                     character=ui.character_of(app, character_id),
                     args={"manager": self}, write=write)
        except Exception:
            log_exc("modnpc: the conversation_end hook failed")
        return result
    targets.append(CONVERSATION_END_TARGET)

    def detailing(orig, self, character_instance, args, kwargs, site):
        """詳細生成の2つの入口に共通の中身。

        MOD の NPC は素データの写しを置いてから本体に埋めさせる（既定）。
        層が `on["detail"]` で **False** を返したときだけ止める。
        埋めた後は `on["detail_done"]` で知らせる（何が埋まったかを測る口）。
        """
        npc_id = npc_id_of(self, character_instance)
        if not npc_id or not has_layers(npc_id):
            return orig(self, character_instance, *args, **kwargs)
        answers = fire("detail", self, npc_id, character=character_instance,
                       args={"site": site}, write=write)
        if is_mod_npc(npc_id) and any(answer is False for _owner, answer in answers):
            if write:
                write("modnpc: detail generation skipped for {}".format(npc_id))
            return None
        if is_mod_npc(npc_id):
            if is_hireable(npc_id):
                spot, data = _sync_spot(self, npc_id), _record(npc_id).get("data")
                if spot and isinstance(data, dict):
                    data.update(current_area=spot[0], current_location=spot[1])
            install_plain(self, npc_id, write=write)
        result = orig(self, character_instance, *args, **kwargs)
        if is_mod_npc(npc_id):
            # 本体は埋めた後に `Character` を作り直して名簿を差し替えることがある。
            # 置き場所は前の実体に付いているので、新しい実体へ据え直す。
            try:
                _character_at(self, npc_id)
                replace_if_stale(self, npc_id, write=write)
            except Exception:
                log_exc("modnpc: cannot re-place {} after the detail generation".format(npc_id))
        fire("detail_done", self, npc_id, character=_character_at(self, npc_id),
             args={"result": result, "site": site}, write=write)
        return result

    @ctx.wrap(DETAIL_TARGET, required=False, safe=True)
    def detail(orig, self, character_instance=None, *args, **kwargs):
        return detailing(orig, self, character_instance, args, kwargs, "ensure")
    targets.append(DETAIL_TARGET)

    @ctx.wrap(DETAIL_GEN_TARGET, required=False, safe=True)
    def detail_gen(orig, self, character_instance=None, *args, **kwargs):
        return detailing(orig, self, character_instance, args, kwargs, "generate")
    targets.append(DETAIL_GEN_TARGET)

    @ctx.wrap(PARTY_TARGET, required=False, safe=True)
    def add_party_member(orig, self, character_id=None, *args, **kwargs):
        """雇えない MOD の NPC の加入を断って記録を残す。`hireable=True` で登録した人は通す。

        仲間は `save_data_dict['npcs']` に素データが在ることが前提
        （実セーブで確認: `game_variables.party` の id が `npcs` の鍵を指す）。
        MOD の NPC の素データは保存の直前に隠すので、加入したまま保存するとロードで組み立てられない。
        雇える人は保存の間パーティからも外し、ロードで控えから戻す（`_return_to_party`）。
        """
        if character_id is not None and is_mod_npc(character_id) and not is_hireable(character_id):
            log("modnpc: {} cannot join the party (not registered with hireable=True)".format(character_id),
                level="WARN")
            if write:
                write("WARN modnpc: {} cannot join the party; refused".format(
                    character_id))
            fire("party_refused", self, character_id,
                 character=ui.character_of(self, character_id), write=write)
            return None
        return orig(self, character_id, *args, **kwargs)
    targets.append(PARTY_TARGET)

    @ctx.wrap(IMAGE_TARGET, required=False, safe=True)
    def image(orig, self, character_id=None, *args, **kwargs):
        """立ち絵の作り直し。層が False を返せば本体を通さない。

        名前がそのままファイルのパスになる（GAME.md §2.15）ので、
        MOD が持つ絵を使わせたい層はここで断る。
        """
        npc_id = str(character_id) if character_id is not None else ""
        if npc_id and has_layers(npc_id):
            answers = fire("image", self, npc_id,
                           character=ui.character_of(self, npc_id), write=write)
            if any(answer is False for _owner, answer in answers):
                return None
        return orig(self, character_id, *args, **kwargs)
    targets.append(IMAGE_TARGET)

    # 言語別のモジュールの同じ関数にも当てる（GAME.md §2.12.3）。包みは引数を名前で読み、
    # 層の `prompt` / `notes` に渡すだけで文の中身には頼らない（足す文は層の MOD が用意する）。
    # `site` は言語によらず関数の名前のまま（層の `sites` の名前と同じ）。
    # 戻り値は日本語用の対象だけ（前と同じ中身）。言語別の対象は `language` に集める（`wrapped_language_targets`）。
    from . import llm
    for name in CONVERSATION_SITES:
        target = "scripts.llm.llm_manager:{}".format(name)
        _wrap_prompt(ctx, target, name, write)
        targets.append(target)
        for each in llm.language_targets(target):
            _wrap_prompt(ctx, each, name, write)
            if language is not None:
                language.append(each)
    return targets


def _wrap_prompt(ctx, target, site, write):
    """頼み文の関数を1つ包む。

    引数は名前で受け渡す（位置で決め打たない。GAME.md §2.24）。
    `character_instance` から相手の id を引き、層の `prompt` に
    引数一式を渡す。
    層が `info["args"]` を書き換えたものがそのまま本体へ渡る。
    `info["lang"]` は包んだ関数のモジュールの言語（`llm.Request.lang` と同じ決め方。日本語用は `"ja"`）。
    """
    from . import llm
    lang = llm.target_language(target) or llm.BASE_PROMPT_LANGUAGE

    @ctx.wrap(target, required=False, safe=True)
    def prompt_site(orig, *args, **kwargs):
        bound = _bind(target, args, kwargs)
        if bound is None:
            _warn_once(site, "the signature could not be read; passing through",
                       write)
            return orig(*args, **kwargs)
        character = bound.arguments.get("character_instance")
        if character is None:
            _warn_once(site, "no character_instance among {}; passing through"
                       .format(sorted(bound.arguments)), write)
            return orig(*args, **kwargs)
        app = ui.find_app()
        npc_id = npc_id_of(app, character)
        if not npc_id or not has_layers(npc_id):
            return orig(*args, **kwargs)
        info = {"site": site, "app": app, "npc_id": npc_id,
                "character": character, "args": bound.arguments, "lang": lang}
        stack = layers_for(npc_id)
        for layer in stack:
            fn = layer.get("prompt")
            if not callable(fn):
                continue
            info["owner"] = layer["owner"]
            try:
                fn(info)
            except Exception:
                log_exc("modnpc: the prompt hook of {} on {} failed".format(
                    layer["owner"], site))
                if write:
                    write("WARN modnpc: the prompt hook of {} on {} failed"
                          .format(layer["owner"], site))
        apply_notes(info, stack, write=write)
        return orig(*bound.args, **bound.kwargs)

    return prompt_site


def compose_notes(info, stack):
    """層の `notes` を呼んで繋ぐ。`(本文, [持ち主, ...])`。何も無ければ `("", [])`。

    - その頼み文（`info["site"]`）を `sites` に持つ層だけ呼ぶ
    - 空・非文字列は飛ばす。**同じ文章が2本から来たら1つにする**
      （311 と 403 が同じ会話の事実を別々に書く形が GAME.md §2.25 にある）
    - 例外は飲んで記録する（1本の失敗で他の層を巻き込まない）
    """
    blocks, owners, seen_text = [], [], set()
    site = info.get("site")
    for layer in stack:
        fn = layer.get("notes")
        if not callable(fn) or site not in layer.get("sites", NOTES_SITES):
            continue
        info["owner"] = layer["owner"]
        try:
            text = fn(info)
        except Exception:
            log_exc("modnpc: the notes hook of {} on {} failed".format(
                layer["owner"], site))
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        text = text.strip()
        if text in seen_text:
            continue
        seen_text.add(text)
        blocks.append(text)
        owners.append(layer["owner"])
    return "\n\n".join(blocks), owners


def apply_notes(info, stack, write=None):
    """`notes` の本文を相手の複製の `profile` に足し、引数を複製に差し替える。

    手順は `311_` の `with_profile` と同じ（浅い複製、`profile` の末尾、
    引数の `character_instance` を差し替え）。本物には触らない
    （足した文が要約や記憶に残らないように。実体には何も書かない）。
    足した字数と持ち主を返す。何も足さなければ `(0, [])`。
    """
    text, owners = compose_notes(info, stack)
    if not text:
        return 0, []
    character = info.get("character")
    base = getattr(character, "profile", "")
    if base is None:
        # まだ細部の生成されていない個体（`level_of_detail` が低い）。空欄と同じに扱う
        base = ""
    if not isinstance(base, str):
        # 読めない形の素性は捨てずに素通しする（文だけに置き換えると元の素性が頼み文から消える。
        # 乗せ替える前の 301 / 311 / 317 / 321 / 326 / 403 も足さずに渡していた。TECH.md §3.3.21）
        _warn_once(info.get("site"), "the profile of {} is {}; notes dropped".format(
            info.get("npc_id"), type(base).__name__), write)
        return 0, []
    try:
        clone = copy.copy(character)
    except Exception as exc:
        _warn_once(info.get("site"), "cannot copy {} ({}); notes dropped".format(
            type(character).__name__, type(exc).__name__), write)
        return 0, []
    clone.profile = (base.rstrip() + "\n\n" + text) if base.strip() else text
    args = info.get("args")
    if isinstance(args, dict):
        args["character_instance"] = clone
    info["character"] = clone
    _note_once(info.get("site"), info.get("npc_id"), owners, len(text), write)
    return len(text), owners


#: 直前と同じ足し方（頼み文・相手・持ち主・字数）は書かない。会話は1ターンに何度も回る。
_NOTED_ATTR = "_instantale_modnpc_noted"


def _note_once(site, npc_id, owners, chars, write=None):
    key = (site, npc_id, tuple(owners), chars)
    if getattr(sys, _NOTED_ATTR, None) == key:
        return
    setattr(sys, _NOTED_ATTR, key)
    if write:
        write("modnpc: {}: +{} chars into the profile of {} from {}".format(
            site, chars, npc_id, ", ".join(owners)))


#: 頼み文の包みが素通りした理由。同じ理由は1度しか書かない
#: （会話は1ターンに何度も回る）。
_WARNED_ATTR = "_instantale_modnpc_warned"


def _warn_once(site, message, write=None):
    warned = state._process_value(_WARNED_ATTR, set)
    key = (site, message)
    if key in warned:
        return
    warned.add(key)
    log("modnpc: {}: {}".format(site, message), level="WARN")
    if write:
        write("WARN modnpc: {}: {}".format(site, message))


def _bind(target, args, kwargs):
    """引数を名前つきで取り出す。署名が読めなければ None。

    署名は `orig` ではなく**素の関数**から取る。
    同じ対象を包む MOD が他に居ると `orig` は内側の MOD のラッパで、
    その署名は `(*args, **kwargs)` でしかない（実機。
    `conversation_starter` に9本が載っていて、名前が1つも引けずに素通りした）。
    `safe=True` の包みでは `orig` 自体がローダの閉包で `__original__` すら持たない
    （同日。底が `(*a, **kw)` で止まった）ので、`orig` からはたどらない。
    対象名でいま差し込まれている実物を引き、`__original__` を底までたどる
    （ローダのラッパは必ずこれを持つ）。
    それでも読めなければ素通しする（位置で当て推量をしない）。
    """
    try:
        _owner, _name, current = patch.resolve(target)
        signature = inspect.signature(patch.original_of(current))
        bound = signature.bind(*args, **kwargs)
    except (LookupError, AttributeError, TypeError, ValueError):
        return None
    try:
        bound.apply_defaults()
    except Exception:
        pass
    return bound
