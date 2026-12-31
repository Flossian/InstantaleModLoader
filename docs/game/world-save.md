# 世界のデータとセーブ

依頼のデータは [§2.9.1](quest.md#291-データの置き場所)、NPC の追加と退場は [§2.22](npc.md#222-npc-の退場は-configis_dead)・[§2.23](npc.md#223-npc-を作る)。

| ファイル | 実行時の変数 | 内容 |
| --- | --- | --- |
| `worlds\<世界>\world_data.json` | `app.world_dict` | 世界のデータ。新しい主人公のセーブの初期値になる。検証の記録では「骨格」と呼ぶ |
| `saves\<世界>\savedata.json` | `app.save_data_dict` | セーブデータ。プレイの結果を保存する。世界ごとに1つ |

- 1周回に限る変更は、セーブデータにだけ書き込む。`world_data.json` に書き込むと、次の主人公に引き継がれる（§2.32）
- プレイ中のゲームは、オブジェクト（`app.world` / `app.player`）を参照する（§2.7）

## 2.7 世界のデータ構造

```text
app.player.location      -> Facility   app, characters, choices, config, connections,
                                       description, facility_type, id, name, owner, parent_node
app.player.current_node  -> Node       facilities(dict), entrance_facility, ...
app.player.current_area  -> Area       name, descriptions, bgm, resident_npcs, size, ...
app.world.characters     -> {id: Character}    Facility.owner はこの id（str）
```

現在地は `app` の属性ではなく、`app.player` の属性。

| 対象 | 仕様 |
| --- | --- |
| 施設の位置 | `areas[id].nodes[nid].facilities[fid]` の入れ子。`initial_location` の `node` は null のことがあるので、全ノードを検索する（`ui.find_facility`） |
| 施設の id | エリアの中でだけ一意。世界単位で施設を識別するには `エリア id/施設 id` の組を使う |
| `Facility.characters` | 同じ id が重複して入ることがある（`['69', '69']`）。話者を選ぶときは重複を除く |
| `Character.id` | オブジェクトを複製しても値が残るので、複製が渡される可能性がある処理でもキャラクターを識別できる。`world.characters` のキーと全件で一致するかは未確認なので、一致を前提にしない |
| `Area.size` | 実行時のオブジェクトからは取得できない。`save_data_dict["areas"][id]["size"]` を使う（VERIFICATION_LOG.md [§2.83](../verification/2.83.md)） |

### `facility_type`

| 種類 | 値 |
| --- | --- |
| 所有者がいる施設 | `guild`（`ui.find_guild`）/ `inn` / `general_store` / `specialty_shop` / `blacksmith` / `medical_facility` / `administrative_office` / `underworld_office` / `colosseum` / `slave_market` |
| 所有者がいない通路 | `entrance` / `exit` / `ward` / `location` |
| その他 | `dungeon_location`（依頼のダンジョン）/ `training_facility`（まれ）/ `free`（[§2.21](facility.md)） |

### ロード直後のデータ型の違い

| 項目 | ロード直後 | プレイ中 |
| --- | --- | --- |
| `player.current_area` | エリア id の文字列（`"7"`） | `Area` オブジェクト |
| `player.location` | 施設 id の文字列（`'106'`） | `Facility` オブジェクト |
| `app.world.characters` | ほぼ空（VERIFICATION_LOG.md [§2.81](../verification/2.81.md)） | `{id: Character}` |

「新しい世界では動くのに、ロードすると動かない」という不具合の原因は、この違いにある。
現在地は `ui.current_area` / `ui.current_facility` で取得する。
どちらも、値が id の文字列でもオブジェクトに解決して返す。

`app.in_shopping` のようなフラグはセーブに保存され、`True` のまま解除されないことがある。
どの画面が表示されているかは、フラグではなく、画面の実際の表示状態で判定する。

## 2.16 セーブ

- プレイヤーが任意の時点で保存する機能は無い。ゲームは行動のたびに `save_game` でセーブを上書きする
- `save_game` は、ファイルへの書き込みが完了してから制御を返す
- 日付は世界に1つ（`world.days_elapsed`。セーブデータでは `world_data.days_elapsed`）。`InstantaleApp.elapse_days(days)` が日付を進める（[§2.18](travel.md)）

`savedata.json` と `world_data.json` は、同じ方式で難読化されている。

```python
plaintext  = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
cipher[i]  = plaintext[i] ^ b"Instantale_Save_Key_2026"[i % 24]
```

ゲームがファイルの読み書きに使う関数は `scripts.save_codec` にある（`xor_with_key` / `read_obfuscated_json_file` / `write_obfuscated_json_file` / `read_json_with_obfuscation_fallback`）。
セーブを書き換えるツールは、書き込みの前に毎回、復号して再暗号化した結果が元のデータと一致することを検査し、一致しなければ書き込まない。

ゲームには以前の時点のセーブに戻す機能が無い。
MOD の保存データとセーブが食い違うのは、次の2つの場合になる。

- MOD が値を書き込んでから次の `save_game` までの間に、ゲームが異常終了した
- プレイヤーが、控えておいた前のセーブファイルに置き換えた

セーブを読み込んだだけでは `save_game` は呼ばれず、`savedata.json` は変わらない（VERIFICATION.md [§3.188](../verification/3.188.md)）。
両者を揃えるには、`save_game` が返った後に書き込み、`World.__init__`（ロード時と新規開始時に呼ばれる）で未書き込みの値を破棄する。

## 2.28 生データの辞書は2つあり、プレイ中に追加されたデータの一部は片方にしか入らない

- `app.world_dict` にあるデータは、すべて `app.save_data_dict` にもある。`app.world_dict` にだけ存在する施設・NPC は無い
- セーブデータにだけ存在するのは、プレイ中に追加された施設・NPC・ダンジョン（VERIFICATION.md [§3.172](../verification/3.172.md)）
- 採番カウンタ（`index`）は、両方で同じ値まで進む。`area` / `node` / `facility` / `npc` / `item` / `quest` の6つに分かれている
- ロードすると、`app.save_data_dict` の `index` は、`World.__init__` より前に `world_data.json` の値まで進む。開いたセーブ自体の値は `savedata.json` を読んで調べる（2026-12-31 に実機で確認）

依頼のダンジョンが `app.world_dict` に無いのはゲームの仕様で、そのまま移動できる。
施設や所有者の NPC が `app.world_dict` に無いと、次の症状が出る（VERIFICATION.md [§3.106](../verification/3.106.md)）。

### 症状: プレイ中に追加された店で「売買する」を選ぶと `KeyError` になる

```text
File "instantale.py", line 3080, in shopping_start_method_1
KeyError: '229'
  area_id = '8'   node_id = '32'   facility_id = '229'
```

「売買する」の処理は、施設を `app.world_dict` から取得する。
`app.world_dict` に施設と所有者の NPC をコピーすると、再起動しなくても同じ店で売買の画面が開き、コピーした内容は `world_data.json` にも保存される。

- 上の3つの id はゲームの関数のローカル変数で、`shopping_start_method_1` の引数には含まれない。修正する側は、`KeyError` のキーから対象を特定する
- キーが施設の id だと決めつけない。番号は種類ごとに採番されるので、同じ番号が別の種類にも存在する。ノードごと欠けている店では、ノードの id で `KeyError` になる

### ダンジョンの施設 id の重複

| | 街の初期依頼 | プレイ中に探した依頼 |
| --- | --- | --- |
| 関数 | `save_area_json:generate_quest_area` | `World.generate_quest_area` |
| `index['area']` / `index['node']` | 進む | 進む |
| `index['facility']` | 進む | 進まない |

`World.generate_quest_area` は `index['facility']` の値から施設の id を割り当てるが、割り当てた分をカウンタに書き戻さない。
そのため、次のダンジョンも同じ番号から始まる（VERIFICATION.md [§3.153](../verification/3.153.md)）。
施設の id はエリアの中で一意であればよいので、データの上書きは起きない。
例外はロードの直後。
番号の重なったダンジョンで依頼の途中のセーブをロードすると、現在地が別のダンジョンの同じ番号の施設になることがある（次の地点へ移ると直る）。
`152_` は、ダンジョンを生成する前と後にカウンタを進める。

### 項目の順序と欠落

トップレベルのキーは `areas` / `index` / `language` / `npcs` / `quests` / `story_quests` / `version` / `world_data`。
セーブデータには、`game_variables` と `player_data` もある。
`free_facility_enabled` と `free_facility_programs` は、自由生成施設を使う世界にだけある。

項目がすべて揃っている前提でコピー・比較しない。
ゲームが生成したデータにも、項目の欠落がある（VERIFICATION.md [§3.172](../verification/3.172.md)）。

- 施設は8項目だが、`tier` が無いものがある
- NPC は33項目だが、プレイ中に生成された NPC には `speech_style` が無い。`world_data.json` には、末尾の4項目が無い29項目のものもある
- エリアは13項目で、項目の順序が2通りある。`guard_npc` が `world_data.json` にしか無いものがある

`world_data.json` も、プレイ中のセーブのたびに書き直される。
書き込む関数は `scripts.save_codec:write_obfuscated_json_file` で、ローダの `modfacility` はこの関数をフックし、id が `mod:` で始まる施設を書き込みから除外する。

## 2.32 主人公が死んだ後、同じ世界で新しい主人公を作れる

新しい主人公を作ると、ゲームは `savedata.json` を `world_data.json` から再構築する。
レベル・日付・依頼の記録・NPC の記憶は、`world_data.json` の値に戻る。

### 開始時に呼ばれる関数

| 関数 | 呼ばれる時点 |
| --- | --- |
| `InstantaleApp.load_game_new(world_name)` | タイトル画面からのロード（続きから） |
| `scripts.hud.hud_charamake:CharacterCreateScreen.start_story(instance)` | 作成画面の確定 |
| `InstantaleApp.start_game(world_name)` | 作成画面の後だけ。続きからのロードでは呼ばれない（VERIFICATION.md [§3.129](../verification/3.129.md)） |

`start_game` の中の処理順:

1. 作成画面の `scripts.create_world:CharacterVM.to_dict()` を呼ぶ。戻り値に新しい主人公の `name` が含まれる
2. `world_data.json` からセーブデータを構築し、`World.__init__` を呼ぶ。この時点のセーブデータには、まだ主人公の名前が無い（ローダは 1 の名前で補う。TECH.md [§5.4](../tech/state.md)）
3. 主人公の `Character.__init__` を呼ぶ

ゲームを終了せずに主人公を作り直した場合、`start_game` に入った時点の `app.player` は、まだ前の主人公を指している。

### 周回の識別

セーブデータに周回の id は無い。
`player_data` の `original_ability_scores` と `age` も、プレイ中に変わる（VERIFICATION.md [§3.172](../verification/3.172.md)）。
変わらないのは `name` / `category` / `look_description` / `image_src`。

MOD の保存データを世界の名前だけをキーにして参照すると、前の主人公の建物や契約が新しい主人公に引き継がれる。
セーブと同じ寿命のデータは、世界×主人公のキーで保存する（`state.playthrough_key`。TECH.md [§5.4](../tech/state.md)）。
同じ名前で主人公を作り直すとキーも同じになるので、ローダが新しい主人公の開始時に古い保存データを退避する。

### `world_data.json` に書き込まない

MOD が `app.world_dict` の冒険者の一覧（`adventurer_npcs`）・現在地（`current_area` / `current_location`）・レベル・好感度を変更すると、次の主人公の世界がその値から始まる。

- その周回に限る変更は、ローダの `npcs.save_stores` / `npcs.set_location` / `npcs.enroll(..., skeleton=False)` で書き込む（VERIFICATION.md [§3.53](../verification/3.53.md)）
- MOD が仲間に持たせたアイテムも、`world_data.json` の NPC の所持品に入ることがある

MOD が無くても、`world_data.json` にはプレイの結果の一部が残る。
ゲームは、プレイ中に生成したデータを、`app.world_dict` と `app.save_data_dict` に同じオブジェクトとして格納する。
次に読み込むまで、そのオブジェクトへの変更は両方に反映される（VERIFICATION.md [§3.161](../verification/3.161.md)）。

- 同じオブジェクトになるのは、未生成の街に到着したときのキャラクター・`nodes`・`adventurer_npcs`・依頼、初めて会話するキャラクターの `skills`・`image_src`、店の `goods`、闘技場の相手の `enemy_data` など。採番カウンタの `index` は、最初の保存以降ずっと同じオブジェクト
- 残るのは、関係を表す文字列（`同行中` など）・会話の回数・記録（`current_log` / `life_log`）・依頼のダンジョンを指す現在地。仲間の所持品が残るのは、その街に到着した後、次に読み込むまでの間に雇用した場合だけ
- 以前からいる住人との会話では残らない
- `152_` は、保存の直前に `app.world_dict` の側をコピーに置き換える（`index` は除く）

ローダは `world_data.json` の値を修正しない。
プレイヤーがセーブエディタなどで意図して書き込んだ値と区別できないため。
新しい主人公の世界に、主人公と関わった記録が最初から入っている場合は、ログに1行出力する（`npcs.install_trace_notice`。TECH.md [§3.2.3](../tech/shared-code.md)）。

## 2.15 キャラクター名はそのままファイルパスに使われる

```text
worlds/<世界>/characters/<キャラクター名>/
```

名前に Windows のパスに使えない文字（`< > : " / \ | ? *`）が含まれると、`os.makedirs` で `OSError` が発生する。
LLM が生成した名前には、引用符が混入することがある。

- 例外はバックグラウンドスレッドで発生するので、ゲームは終了しない。画像が生成されず、その NPC に関わる処理のたびに同じ例外が発生する
- 名前からパスを生成する関数は5つある（`generate_and_write_character_detail` / `generate_character_image` / `generate_character_image_from_enemy` / `generate_enemy_image_from_character` / `delete_world_character_images`）。個別に修正すると、書き込みと削除でパスが一致しなくなる
- 名前が設定されるのは `scripts.characters:Character.__init__` だけ（生成・プリセット・主人公・ロードのすべてで呼ばれる）。ここで `self.name` を修正すれば、5つの関数のパスが揃う
- Windows は、パスの末尾の空白とピリオドをエラーを出さずに切り捨てる。パスに使う前に取り除く

この問題を修正するものは2つある。

| 修正するもの | 方法 |
| --- | --- |
| `110_` | `Character.__init__` で、名前の該当する文字を全角に置き換える。セーブと画面の表示も変わる |
| ゲーム（main_024 から） | `sanitize_path_name(name)`（`scripts.functions` と `save_world_json`）。置き換え後の文字は `110_` と同じ全角 |

未確認: ゲームが修正するのは名前そのものか、パスだけか。
世界の名前（`worlds/<世界>/`）でも同じ問題が起きるか。
