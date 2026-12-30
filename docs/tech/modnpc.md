# 5.7 MOD が持つ NPC（`modnpc`）

MOD だけが持つ NPC を生成し、正規の NPC にはプロンプトの文とフックを追加する。
MOD の NPC はセーブの `npcs` に書き込まれず、MOD を外すと世界に存在しなくなる。
MOD を外した後も残す NPC は、`npcs.make_npc`（[§3.2.3](shared-code.md)、GAME.md [§2.23](../game/npc.md#223-npc-を作る)）で正規の NPC として生成し、クリーンアップは MOD が行う。

## 使い方

```python
from instantale_modloader import modnpc

def apply(ctx):
    modnpc.install(ctx, write=write)          # 共通フック。複数の MOD が呼んでも1回だけ設置される

    modnpc.register("900_my_mod", key="innkeeper",            # id は mod:900_my_mod:innkeeper
                    fields={"name": "宿の主", "profile": "..."}, on={"world": on_world})
    modnpc.register("900_my_mod", npc_id="42", notes=lambda info: "…")   # 正規 NPC のプロンプトに文を追加する

def on_world(info):                           # セーブを読み込んだ直後
    app, npc_id, world = info["app"], info["npc_id"], info["world"]
    modnpc.spawn(app, npc_id, world=world)    # インスタンスを構築し、world.characters に登録する
    modnpc.place(app, npc_id, area_id, facility_id, owner=True, world=world)
```

| 目的 | 使う関数 |
|---|---|
| 店の所有者など、MOD のコードで定義済みの NPC を追加する | `register` → `spawn` → `place` |
| 募集した冒険者など、プレイ中に決まる NPC を追加する | `adopt` と `create` |
| 会話のプロンプトに文を追加する | `register(..., notes=…)`。この機能だけを使う MOD も、先に `install` を呼ぶ |

### `modnpc.register(owner, npc_id=None, …)`

レイヤーを1つ追加し、id を返す。
同じ `(owner, npc_id)` の登録は置き換えられるので、注入のたびに呼んでよい（[§3.5](lifecycle.md#35-注入し直してもラッパーが重複しない世代管理)）。

| 引数 | 内容 |
|---|---|
| `owner` | 登録する MOD のフォルダ名 |
| `npc_id` | 正規 NPC の id。`modnpc.ANY`（`"*"`）なら、会話相手が誰でも適用される |
| `key` | MOD の NPC を識別するキー。`npc_id` の代わりに渡す。id は `mod:<owner>:<key>` の文字列 |
| `fields` | MOD の NPC の初期値。セーブの項目名（`npcs.NEW_NPC_TEMPLATE` の33項目）で書く。記録にスナップショットがあれば、その値を優先する |
| `place` | `(エリア id, 施設 id)`。`spawn` がインスタンスの構築後に、この施設へ配置する |
| `notes` | 会話相手の素性（`profile`）の末尾に追加する文を返す関数 `fn(info) -> str / None`。追加先は `Character` のコピーで、元の `profile` には書き込まない |
| `sites` | `notes` を追加するプロンプトの集合。省略時は `NOTES_SITES`（会話の5関数。要約と雇用は含まない） |
| `priority` | `notes` を連結する順。小さいほど先。同じ値なら id 指定 → `ANY` → 登録順。同梱の MOD は −6〜−1 を使う（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)） |
| `prompt` | 会話の関数（`llm_manager:conversation_*`）の引数 `info["args"]` を直接書き換える関数 `fn(info)`（GAME.md [§2.24](../game/conversation.md#224-会話中の-npc-に知識を持たせる)） |
| `on` | イベントごとのフック `{イベント名: fn(info)}` |
| `hireable` | 仲間にできる NPC か。既定は `False` |

`prompt` と `notes` に渡される `info` は `site` / `app` / `npc_id` / `character` / `args` / `owner` / `lang` を持つ。
追加する文の言語は `info["lang"]`（プロンプトの言語。`llm.Request.lang` と同じ規則で決まる）で選ぶ（[§5.3](llm.md#53-llm-の共通モジュールllm)）。
複数の MOD が同じ文を返した場合は、1つだけ追加する。

### イベントのフック（`on`）

`info` は `site` / `app` / `npc_id` / `character` / `args` / `world` / `owner` を持つ。
フックの例外はローダが捕捉してログに書き、ほかの MOD のフックは続けて実行される。

| イベント | 呼ばれる時点 |
|---|---|
| `world` | セーブを読み込んだ直後。`info["world"]` が新しい世界 |
| `conversation_start` / `conversation_end` | 会話の開始の直前 / 要約の生成後 |
| `detail` | 詳細生成の前。MOD の NPC では、`False` を返すと詳細生成を実行しない |
| `detail_done` | 詳細生成の後 |
| `image` | 立ち絵の再生成の前。`False` を返すと再生成を実行しない |
| `save` | 保存の直前と直後。`args["phase"]` が `hide` / `restore` |
| `party_refused` | ローダが仲間への加入を拒否した後 |

### 世界への追加と削除

| 関数 | 動作 |
|---|---|
| `spawn(app, npc_id, *, world=None)` | `Character` のインスタンスを構築して `world.characters` に登録し、そのインスタンスを返す。既に登録されていれば再構築しない |
| `place(app, npc_id, area_id, facility_id, *, owner=False, listed=True, world=None)` | 施設に配置する。`owner=True` で施設の所有者（`Facility.owner`）にする。`listed=False` なら「会話する」の一覧に表示しない |
| `unplace(app, npc_id)` | 施設への配置を解除する。施設の所有者と NPC の居場所は元の値に戻る |
| `despawn(app, npc_id)` | 世界から取り除く。正規 NPC は削除せず、`place` による変更だけを元に戻す |
| `unregister(owner, npc_id=None, app=None)` | レイヤーを解除する。MOD の NPC は世界と記録からも削除する。`npc_id` を省略すると、`ANY` の分も含めてすべて解除する |
| `snapshot_all(app)` | MOD の NPC 全員のスナップショットを記録に保存する。保存のたびにローダも呼ぶ |
| `names_in_use(app, skip=(), world=None, save_data_dict=None)` | その世界で使われているキャラクター名のリストを返す |
| `is_hidden(app)` | 保存のために MOD の NPC を世界から外している間か。`True` の間は `place` / `unplace` を呼び出さない |
| `is_mod_npc(npc_id)` | MOD の NPC の id か |
| `is_hireable(npc_id)` / `is_unhireable(npc_id)` | 仲間にできる MOD の NPC か / 仲間にできない MOD の NPC か |

`place` で配置していない NPC と会話させる場合は、MOD が `process_choice(ConversationStartManager(app, id), 名前)` を呼ぶ。

### ハンドル（`Npc`）

`get` は、MOD の NPC と正規の NPC のどちらにも同じ型のハンドルを返す。
属性の読み書きは、`Character` のインスタンスに直接反映される。

```python
npc = modnpc.get(app, "mod:900_my_mod:innkeeper")   # 存在しなければ None
npc.is_dead                                         # config['is_dead']（読み書き）
npc.profile / npc.skills / npc.image_src            # セーブの33項目が同名のプロパティ
npc.physical_integrity                              # ローダが定義していない属性も Character の属性として読み書きする
npc.character / npc.config / npc.data / npc.snapshot()   # Character／その config／MOD の NPC の生データ／現在のスナップショット
npc.in_world / npc.exists / npc.is_mod
npc.place(area, facility) / npc.despawn() / npc.unregister(owner)
```

- 正規 NPC に書いた値はゲームのデータの変更になり、ゲームがセーブに書き込む。元に戻す処理は、書いた MOD が実装する
- `data` は正規 NPC では `None`。生データを読み書きする場合は `save_data_dict['npcs']` を直接使う
- HP を変更するときは `current_hp` / `max_hp` / `original_max_hp` の3つを整合させる（GAME.md [§2.22](../game/npc.md#222-npc-の退場は-configis_dead)）

## 制約

### 名前を世界内で一意にする

NPC を生成する前に `names_in_use(app)` を確認する。
戻り値は、`world.characters`・セーブの生データ・ほかの MOD が現在の世界に追加している NPC・プレイヤーの名前を集めたもの。
名前が重複すると立ち絵のフォルダ（GAME.md [§2.31](../game/images.md#231-画像とセーブの保存先)）を共有し、後から生成した NPC に、既存のキャラクターの立ち絵が使われる（VERIFICATION.md [§3.68](../verification/3.68.md)）。

- 再構築するときは、自分の id を `skip` に渡す
- `World.__init__` の中では `names_in_use(app, world=self, save_data_dict=save_data_dict)` と呼ぶ

### `place` には `world` を渡す

`World.__init__` のフックの実行中、`app.world` はまだ前の世界を指している。
`world` を渡さないと前の世界の施設に配置される。エラーは発生せず、「会話する」の一覧に表示されない（GAME.md [§2.23](../game/npc.md#223-npc-を作る)）。
配置済みかどうかは、世界を読み込むたびに、記録ではなくインスタンスの状態で確認する。

### 戦闘の前に詳細生成を実行する

HP・スキル・立ち絵は、会話の直前の詳細生成（`generate_npc_detail`）で設定される。
設定される前に戦闘へ出すと、空のスキルや `None` の `image_src` が原因で例外が発生する。`on["detail"]` で詳細生成を止めた NPC も戦闘に出さない。

### `world.characters` を走査するとき

- `world.characters` には MOD の NPC も含まれる。ゲームの NPC と同じに扱えない NPC は `is_unhireable(id)` で除外する。`is_mod_npc` では雇用できる NPC まで除外される
- 保存は別スレッドで実行され、その間に `app.party` を反復しても雇用できる NPC は列挙されない。人数を数えるなら `ui.party_member_ids`、辞書全体を読むなら `ui.whole_store(app.party)` を使う

## プレイ中に生成する NPC（`adopt` / `create`）

```python
OWNER = "900_my_mod"                            # 記録に保存されるので変更しない

def apply(ctx):
    modnpc.install(ctx, write=write)
    modnpc.adopt(OWNER, ctx, write=write)       # 記録にある NPC を、1人ずつ register せずに復元する

npc_id = modnpc.create(app, OWNER, fields, area_id, facility_id,    # 生成して配置する。id はこの関数が割り当てる
                       config={"level_of_detail": 1, "difficulty_level": 12}, write=write)
```

| 関数 | 動作 |
|---|---|
| `adopt(owner, ctx, *, hireable=True, on=None)` | 記録にある `owner` の NPC を、ロード時と再注入時に復元する。`on` は `create` で生成した NPC にも適用される |
| `create(app, owner, fields, area_id, facility_id, *, config=None, enrolled=True, hireable=True)` | NPC を1人生成して施設に配置し、id を返す。引数は `npcs.make_npc` と同じ。`enrolled` が `True` なら、エリアの冒険者の一覧（`Area.adventurer_npcs`）にも登録する。生成できなければ `None` を返す |
| `settle(app, npc_id, area_id, facility_id)` | 雇用できる NPC を施設へ移動する（ゲームの `move_npc_to_facility` を呼ぶ） |
| `enroll(app, npc_id, area_id)` | 雇用できる NPC をエリアの冒険者の一覧に登録する |

生成後に NPC のデータを変更した場合（詳細生成・強さの調整）は、`snapshot_all` でスナップショットを更新する。
実装例は `320_`（雇用できる）と `339_`（雇用できない）。

### 雇用できる NPC（`hireable=True`）

雇用・同行・離脱に、ゲーム本来の処理を使う。
雇用できるかどうかは、id に含まれる登録元（`owner`）のレイヤーの `hireable` だけで決まる。
既定（`False`）の NPC を仲間に加えようとすると、ローダが `add_party_member` の呼び出しを止める。

| 項目 | 動作 |
|---|---|
| 構築 | `World.generate_character` で構築する。ほかの MOD のフック（改名など）も適用される |
| 居場所 | ゲームとほかの MOD が移動させるので `place` は使わない。保存のたびにインスタンスから読み取る |
| 保存 | パーティ・戦闘の離脱者と降参した敵のリスト・冒険者の一覧からも取り除く |
| 記録 | 居場所、パーティ内の位置と人数、登録されている冒険者の一覧、装備中のアイテム、戦闘の離脱者か |
| ロード | ゲームが仲間を構築する前に、パーティへ id を戻す。MOD を外している間に人数が埋まっていれば戻さず、NPC は最後にいた街に残る |
| `unload` | パーティと冒険者の一覧からも取り除く。記録は残るので、再注入すると仲間に戻る |

### 雇用できない NPC（`hireable=False`）

`adopt` と `create` の両方に `hireable=False` を渡す。

- スナップショットの無い記録（生成の途中でゲームが終了したもの）からは構築しない。再注入では再構築せず、既存のインスタンスを使い続ける
- 移動には `place` を使う。`create` で生成した NPC では、生データの居場所（`current_location` / `initial_location`）も移動先に書き換わる。`unplace` で外すと、どの施設にも居ない状態になり、ロードの後もそのまま
- 不要になったら `unregister(owner, npc_id, app=app)` で削除する
- 戦闘の敵にできる（`BattleStartManager(app, 'specific', [id])`）。戦闘中のセーブを読み込むと、敵は `world.characters` の NPC とは別のインスタンスになり、`id` は `None`（VERIFICATION.md [§3.98](../verification/3.98.md)）

## 持ち物（`items`）

持ち物は `ItemContainer` と `Item` のオブジェクトで、そのままでは JSON に変換できない。
`modnpc.items_of(character)` はセーブと同じ12項目の辞書に変換し、`modnpc.set_items(app, character, records)` はその辞書からゲームの関数でアイテムを再生成して持ち物に戻す。

アイテムを生成するゲームの関数をフックするときは、戻り値をアイテムとして扱わない（GAME.md [§2.13.1.5](../game/shops.md#21315-アイテムを生成する関数の戻り値はアイテムそのものではない)、VERIFICATION.md [§3.121](../verification/3.121.md)）。
`generate_item_from_item_data` は `(Item, キー)`、`generate_item_from_dict` は `None` を返す。
アイテムは `items.made_item(関数の名前, 戻り値, args, kwargs)` で取得する（`args` は `self` を除いた位置引数）。

## セーブに残るデータ

ロード時に id で検索され、対象が無いと例外になる参照は、セーブに残さない。
`npcs`・パーティ・ボタンの引数・敵の辞書・会話の続きがこれにあたる。

### 残る足跡

住人の記憶（`current_log` / `life_log`）とプレイヤーの記憶には、MOD の NPC の名前が残る。
ゲームが書いた文章で id ではないので、MOD を外しても例外は発生しない。
名前を取り除くと文が成立しなくなるか、正規の記憶まで削除することになるので、残したままにする。

### 会話の続きはセーブに書かない

書き込むと、ローダごと外してセーブを読んだときに、会話相手の id を `world.characters` から取得できず、`KeyError` でゲームが異常終了する（VERIFICATION.md [§3.162](../verification/3.162.md)）。
そのため、ファイルへの書き出しの直前（`scripts.save_codec:write_obfuscated_json_file`）に、書き出す辞書のコピーから取り除く。
実行中の `app` の値は変更しない。

| `game_variables` の項目 | 書き込む値 |
|---|---|
| `in_conversation` が MOD の NPC | `False`。`in_action_in_conversation` も `False`、`current_conversation_history` は空 |
| その場合の `buttons` / `function_dict_correspond_to_input` | 会話の前の値（`buttons_backup` / `input_backup`） |
| `buttons` / `buttons_backup` / `buttons_backup_for_shopping` | MOD の NPC を参照するボタンを除く。`buttons` にボタンが1つも残らなければ「やめる」（`JustSetButtonToNormalPhase`）を入れる |
| 自由入力の3つ（`function_dict_correspond_to_input` / `input_backup` / `input_backup_for_shopping`）が MOD の NPC を参照する | `FreeInputStart` |
| `pending_employment` が MOD の NPC を参照する | `None` |

取り除いた値は `state\modnpc\<周回のキー>.talk` に保存し、ロードで NPC を復元した後にセーブの辞書へ戻す。
MOD を入れたままなら、保存の前と同じ画面から再開する。

- MOD なしでプレイして保存し直したセーブには戻さない。書き込んだ項目と経過日数から計算したハッシュ（`talk_stamp`）が一致するかで判定する
- 会話相手が世界に存在しない項目は戻さない。ボタンのリストは、参照する NPC が存在するボタンだけを戻す
- MOD を外してロードすると、会話の前の画面から始まる。依頼の途中・戦闘中のセーブも例外なくロードできる

## 設計の理由

ローダのこの部分を変更するときに読む。

```text
保存    snapshot_all → hide → （ゲームが書き込む。その直前に strip_talk_from、直後に keep_talk）→ restore
ロード  forget → World.__init__ → on["world"] → restore_world → put_talk_back
```

記録は `state\modnpc\<世界×主人公>.json` で、登録元（`owner`）ごとに `{id: {snapshot, spawned, place}}` を持つ。
`restore_world` は、登録元がレイヤーを登録している NPC だけを再構築して配置する。
`forget`（前の世界のインスタンスと記録のコピーの破棄）は、`World.__init__` より前に実行する。
MOD のロード後の処理（`loads.WORLD` の `after`）は `World.__init__` のフックの内側で動くことがあり、後で破棄すると、その処理の `spawn` が前の世界のインスタンスや古い記録を使う（VERIFICATION.md [§3.177](../verification/3.177.md)）。
`World.__init__` が例外を送出したときは、破棄した記録を元に戻す。
MOD 固有の継続データ（帳簿など）は `state.WorldStore` に保存する（[§5.4](state.md)）。

| 設計 | 理由 |
|---|---|
| id を `mod:` で始まる文字列にする | ゲームが割り当てる id は整数の連番なので、重複しない |
| 値の正本は `world.characters` のインスタンスだけとする。正規 NPC の表示だけを変更する機能は持たない | 値を差し替えて保存の直前に元へ戻す方式では、その間にゲームが書いた値が失われる。差し替えた値が別の世界に残ることや、保存のタイミングによってセーブに書き込まれることもある |
| 保存の間、`world.characters` と生データの `npcs` を `_RosterView`（反復では列挙せず、id では取得できる辞書）に差し替える | 辞書から取り除くと、別スレッドでの保存中にゲーム自身が id で検索して `KeyError` になる。`settings/loader.json` の `"modnpc_lift_roster": false` で無効にできる（計測用） |
| `scrub_saved_refs` が自由入力・パーティ・敵からも id を取り除く | `world.characters` 以外の属性にも id が含まれる。id を含む属性を新たに見つけたら `SAVED_SPEC_ATTRS` / `SAVED_PARTY_ATTRS` / `SAVED_ENEMY_ATTRS` に追加する |
| 会話中の相手（`talking_with`）と実行中の選択肢は `app` から取り除かない | 取り除くと、会話の途中や一覧を表示したままの保存から再開できない |
| 保存の後に戻すのは、取り除いた id だけ | 保存中にも `world.characters` とパーティは更新される。複数の保存が重なった場合は、最後に終わった保存が戻す |
| 再構築するのは、`hireable=False` の NPC を登録元が再登録し、かつインスタンスが前の世代のものだったときだけ | 登録元以外の登録でもインスタンスを破棄すると、別の MOD がレイヤーを追加するたびに施設の所有者が一覧から消える。世代で判定するので、再描画のたびに `register` を呼んでも再構築しない |
| 「レイヤーが無いときだけ登録する」実装にしない | レジストリは再注入の後も残るので、前のバージョンの `notes` や `fields` が適用され続ける。ログを減らすには、`apply()` ごとに空で初期化する集合を使い、1回だけ登録する |
| 詳細生成の後に `replace_if_stale` で再配置する | ゲームは詳細生成の後に `Character` を再生成し、`world.characters[id]` を差し替える |
| `spawn` が `plain_data` の辞書を `save_data_dict['npcs']` と `world_dict['npcs']` に登録する | 詳細生成が LLM の応答をこの辞書に書き込む。辞書が無いと、`KeyError` で会話のスレッドが停止する |
| 詳細生成の応答の `speech_style` を、MOD が書いた口調に差し替える（`llm.on_request` の `first`） | ゲームは口調も10文字以内で生成し、上書きする。書き込み後に戻すと、応答の口調に追記する MOD（`132_`）の分が失われる。口調を書いていない NPC は、ゲームの口調のまま |
| `level_of_detail` を 1 として構築する | 2 だと、ゲームは詳細生成が済んだと判定する |
| 関係の初期値は `default_relationship()` | `DEFAULT_RELATIONSHIP`（値は日本語の原文）のコピーで、語を `i18n.game` でゲームの言語に変換したもの。英語の世界では `Wary` / `Stranger` |
| `generate_character` の直後に、雇用できない NPC を記録の場所へ再配置する | ロードの後のフレームでも、ゲームは NPC を1人ずつ再構築する。生データに居場所が無いので、再配置しないと最初の街の入口に配置される |
| `names_in_use` は、レイヤーだけが残っている NPC を数えない | レジストリは世界を切り替えても残るので、前にロードした周回の NPC と名前が重複し、現在の NPC が改名される |
| `unload` はフックを解除する前に MOD の NPC を世界から取り除く（[§3.10](lifecycle.md#310-パッチを解除するunload)） | 共通フックだけを解除すると、次の保存でセーブに書き込まれる。再注入すると記録から復元される（`spawn` / `rejoin`） |
| 会話の続きと建物の中の立ち位置（[§5.8](modfacility.md)）は、`_savecopy.stage` の順に取り除く | どちらも `game_variables` の同じ項目を書き換える。書き出しは会話 → 立ち位置、ロードはその逆の順に処理する |
| 会話の続きで NPC の id とみなすのは、登録された id と `Conversation…` の `PhaseSpec` の引数だけ | `MovePhaseManager` などの引数には MOD の施設の id が入る |
| `notes` のための `Character` のコピーと差し替えは、共通フックが1回だけ行う | MOD ごとに実装すると、コピーをさらにコピーすることになり、連結の順も MOD の適用順でしか決まらない（VERIFICATION.md [§3.113](../verification/3.113.md)） |

検査は `test_modnpc.py`、実機で確認した範囲は VERIFICATION.md [§3.59](../verification/3.59.md)。
