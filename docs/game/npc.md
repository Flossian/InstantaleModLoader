# NPC を作る・退場させる

セーブにデータを残さない NPC は、ローダの `modnpc` で作る（TECH.md [§5.7](../tech/modnpc.md)）。

## 2.22 NPC の退場は `config['is_dead']`

```python
character.config = {"level_of_detail": 2, "is_player": False,
                    "is_dead": True, "difficulty_level": 4}
```

`is_dead` を True にすると、その NPC は会話の相手にも呼び出しの対象にも表示されなくなる。
施設のキャラクターの一覧（`Facility.characters`）には残り、一覧を参照するゲームの処理が `is_dead` を見て除外する。
NPC への参照は維持されるので不整合は起きず、False に戻すと再び表示される。
`move_npc_to_facility` で別の施設へ移動させる必要は無い。

ゲームが `True` を書くのは、戦闘で体力が 0 になったとき（`BattlePhaseManager.check_character_death`）。
戦った相手を生かしておくには、`BattleEndManager.execute` の前に `False` へ戻す。
`execute` は中で `save_game` を呼ぶので、後から戻すと `True` のセーブが残る。

- 施設の所有者（`Facility.owner`）には使わない。その施設で会話できる相手がいなくなる
- `state` は死亡と無関係（常に `''`）
- HP は `current_hp` / `max_hp` / `original_max_hp`。`physical_integrity`（[§2.19](growth.md#219-体力スタミナ)）とは別の値

## 2.23 NPC を作る

```python
from instantale_modloader import npcs

npc_id = npcs.make_npc(app, fields, area_id, facility_id,
                       config={"level_of_detail": 1}, write=write)   # 作れなければ None
```

`fields` には、下の33項目のうち値を指定する項目だけを渡す。
id と場所の項目は `make_npc` が設定する。
MOD が `make_npc` を使わずに同じ処理を実装しない。

| `make_npc` の処理 | 理由 |
| --- | --- |
| 実在する id の最大値+1 と `index['npc']` の大きいほうを id にし、作った後に `index['npc']` を進める | ゲームは新しい町の住人に `index['npc']` から連番の id を割り当て、同じ id の NPC が既に存在しても上書きする（VERIFICATION_LOG.md [§2.77](../verification/2.77.md)） |
| `NEW_NPC_TEMPLATE` に `fields` を上書きする | 項目の順序を保つ |
| 生データを `save_data_dict['npcs']` と `world_dict['npcs']` の両方に書き込む（後者にはコピーを書き込む） | 2つは別の辞書。`generate_character` が参照するのは前者 |
| `World.generate_character(id, データ)` で `Character` を生成する | 失敗したときは `Character` のコンストラクタを直接呼び、それも失敗したときは書き込んだデータを取り消して None を返す |
| `move_npc_to_facility` で施設に配置する | 配置に失敗しても NPC は世界に残る |

作った NPC はゲームの通常のデータとしてセーブに残り、MOD を外しても消えない。

### NPC を作るときの制約

- **キーはすべて必要**。値は空でよい。`ability_scores` の6つのキー（strength / dexterity / constitution / intelligence / wisdom / charisma）が欠けると `generate_character` で `KeyError` になる（VERIFICATION_LOG.md [§2.72](../verification/2.72.md)）
- 名前は `generate_character` を呼ぶ前に決める。後から変えるなら、id をキーに持つ辞書をすべて書き換える（実装例は `120_`）。`Character` の `self.name` だけを変えても、次の保存で元の名前に戻る
- ロードでは、`load_game_new` が返った後のフレームで `generate_character` が街の NPC の `Character` を再生成する。ロードの直後に `Character` へ直接書き込んだ値は残らない
- 仲間（`game_variables.party`）には生データ（`save_data_dict['npcs']` の辞書）が必要。生データの無い NPC を入れると、ロードのときに `Character` を生成できない。仲間の id は `areas/<エリア>/adventurer_npcs` にも登録される

| 関数 | 注意 |
| --- | --- |
| `World.generate_character(id, value)` | 新しい NPC は作らない。生データを id で検索するので、存在しない id は `KeyError` になる |
| `save_area_json:generate_npc(...)` | 呼んでも NPC は作られない。`world_dict` を返す |
| `scripts.characters:Character(...)` | 直接呼び出せる。`life_log` / `current_log` / `memory` / `knowledges` はリストと辞書で渡す。None を渡すと、会話の開始時に NPC の最初の発言を生成する処理で `TypeError` になる |

### 詳細の生成

HP・スキル・立ち絵は、会話の直前にゲームが生成して設定する。
この処理が実行されるのは `config['level_of_detail']` が 1 のときだけ。
2 は生成済みとして扱われる。`make_npc` の既定値（`DEFAULT_CONFIG`）も 2 なので、これらの値を空のまま作るなら 1 を渡す。

```text
ConversationStartManager.generate_npc_detail_and_ready（別スレッド）
  → InstantaleApp.generate_npc_detail(character_instance)
```

- LLM の応答（`speech_style` / `archetype` / `skills`）を `save_data_dict['npcs'][id]` に書き込み、スキル（`通常攻撃` / `逃げる`）・HP・立ち絵を設定して `level_of_detail` を 2 にする
- `speech_style` は10文字以内で生成され、生成前に入っていた値を上書きする。ローダの `modnpc` で生成した NPC では、MOD が書いた口調を残す（TECH.md [§5.7](../tech/modnpc.md)）
- 生データの無い id では `KeyError` でスレッドが終了し、画面が待機表示のまま止まる
- **戦闘の前には生成されない**。スキルが空のまま敵のターンになると、選択肢が空の `Literal[]` が作られて例外が発生する（VERIFICATION_LOG.md [§2.40](../verification/2.40.md)）。`image_src` が `None` だと `StringProperty` への代入で例外が発生する（VERIFICATION_LOG.md [§2.42](../verification/2.42.md)）
- 戦闘に参加する可能性のある NPC は、先に会話を1度実行するか、`skills` と `image_src` に値を設定しておく

生成直後（`level_of_detail` が 1）のゲームの NPC には、`experience_level`（難易度 48 で 51）・`age`（常に 20）・現在地の id・関係値（好感度 0、`警戒心がある`、`初対面`）が入っている。
`speech_style` は null。

`age` は、その後の会話やロード、日数の経過でも 20 のまま変わらない。
プロンプトには渡されない。
NPC を生成するリクエスト（`create_settlement_detail` / `master_ai_npc_generater`）の返却型にも年齢の項目は無い。
返却型に `age` を足しても、ゲームは読まずに 20 を書く。

`age` は強さに影響する。
`Character.set_attributes` は、最大 HP と攻撃力に `Character.check_age_status_decrease` の戻り値を掛ける。

| 年齢 | 49 以下 | 50 | 55 | 60 | 65 | 70 | 71 | 72 | 75 | 80 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 倍率 | 1 | 0.99 | 0.94 | 0.77 | 0.5 | 0.12 | 0.03 | −0.06 | −0.37 | −0.97 |

- 主人公にも NPC にも同じ倍率が掛かる。全員 20 歳のゲームの NPC では 1 になる
- ロードでは掛からない。セーブの `original_max_hp` に倍率を掛けた値が残っていても、ロードすると元の値に戻る
- NPC の `age` を 50 以上にする MOD は、この倍率を防ぐ必要がある（`132_` の `ages.py`。VERIFICATION.md [§3.178](../verification/3.178.md)）

### ゲームがキャラクターを検索する対象

| 処理 | 参照するもの |
| --- | --- |
| 「会話する」の一覧（`DisplayTalkChoice.update_button_display`） | `world.characters` の全員の `.location` を、現在の施設と比較する。`Facility.characters` に追加しても表示されない。コンストラクタで直接生成した `Character` を表示するには、`.location` に実行時の `Facility` を代入する（`modnpc.place` が代入する） |
| 保存 | `world.characters` の全員。生データの無い id があると、保存が `AttributeError` で失敗する。保存は別スレッドで実行されるので、保存の間だけ `world.characters` から除くと、同時に動作するゲームの id による検索が `KeyError` になる |

`load_game_new` を直接呼ぶと、LLM の初期化（`AIManager(app, config).set_ai_models()`）が実行されない。送信関数が None のままになり、`conversation_starter` で例外が発生する。

### 項目の順序

セーブは辞書の項目を順序のとおりに JSON へ書き出し、セーブエディタは先頭から順に表示する。
順序が変わると、項目がすべてあっても表示が崩れる。

| # | 項目 | | # | 項目 | | # | 項目 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `name` | | 12 | `experience_point` | | 23 | `look` |
| 2 | `id` | | 13 | `original_max_hp` | | 24 | `memory` |
| 3 | `category` | | 14 | `max_hp` | | 25 | `life_log` |
| 4 | `profile` | | 15 | `current_hp` | | 26 | `current_log` |
| 5 | `personality` | | 16 | `age` | | 27 | `relationship` |
| 6 | `look_description` | | 17 | `skills` | | 28 | `initial_location` |
| 7 | `speech_style` | | 18 | `equipments` | | 29 | `config` |
| 8 | `job` | | 19 | `weakness` | | 30 | `current_area` |
| 9 | `state` | | 20 | `location` | | 31 | `current_location` |
| 10 | `ability_scores` | | 21 | `inventory` | | 32 | `knowledge` |
| 11 | `experience_level` | | 22 | `image_src` | | 33 | `display_position_in_battle` |

- 30〜33 はプレイの開始後に追加される。プリセットの `world_data` は29項目
- `knowledge` は辞書ではなくリスト（`[]`）
- 順序を保つには、全項目を含むテンプレートの値を上書きするだけにする。`dict.update` は既存のキーの位置を変えない
- テンプレートに無い項目を `fields` に渡すと末尾に追加され、順序が崩れる。このとき `make_npc` がログに記録する
