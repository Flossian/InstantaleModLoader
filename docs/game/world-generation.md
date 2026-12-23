# 世界とキャラクターの生成

## 2.27 世界の生成

### 要点

- 入力した概要が使われるのは、最初のプロンプトだけ。保存されるのは LLM が書き直した文章で、以後の生成と依頼のプロンプトは保存された側を参照する
- `generate_new_world` をフックしても、ラッパーが呼ばれないことがある。画面が、フックより前に関数オブジェクトを受け取って保持しているため
- 「一括生成」は、世界の未生成の部分をプレイ前にまとめて生成する。プレイ中と同じ送信関数を通る

### 処理の流れ

```text
scripts.hud.hud_world_generate:WorldGenerateScreen
  world_name_input.text / world_overview_input.text
    ├ 概要が空でなければ llm_manager_world_generate:check_world_content_violation(name, overview)
    └ save_world_json:generate_new_world(world_name, world_overview, free_facility_enabled)
         ├ 概要あり → llm_manager_world_generate:create_world_overview_from_plot(world_name, world_overview)
         ├ 概要なし → llm_manager_world_generate:create_world_overview()
         │              どちらも World(world_name, overview, structure_description, structure) を返す
         ├ create_story(world_base, area_name_list)              物語・噂・ストーリークエスト5本
         ├ create_settlement_detail(world_overview=..., ...)     9エリアの施設と NPC
         └ world_data.json へ書き込む
```

関数の呼び出し順は、exe に含まれる定数から読み取ったもの。
分岐の条件（概要が空かどうか）は推定。

LLM が返す `World` の項目:

| 項目 | 内容 |
| --- | --- |
| `world_name` | LLM が書いた世界の名前。`world_data["name"]` に入るのがこの値か入力した名前かは未確認 |
| `overview` | LLM が書き直した世界観。`world_data["overview"]` になる |
| `structure_description` | 地理と各地の名称の説明（500文字程度） |
| `structure` | 3層9エリアの入れ子（`StartingArea` → `connected_settlement_1..3` → `MidArea` → `LateArea`） |

エリアの数と規模はプロンプトで指定されていて、中心から外側へ広がる。

| 層 | エリア |
| --- | --- |
| 序盤 | Town 1・Village 2（うち1つが開始地点） |
| 中盤 | Town 2・City 1 |
| 終盤 | Village・Town・City が1つずつ |

`world_data` のキーは次の順で保存される（順序が表示に影響する理由は [§2.23](npc.md#223-npc-を作る)）。

```text
name / overview / structure_description / story / days_elapsed
story = {world_situation, story_flow, current_rumor, current_story_phase}
```

入力した文章をそのまま世界の概要にする MOD は `145_`（VERIFICATION.md [§3.96](../verification/3.96.md)）。

### フックする関数

画面は `generate_new_world` を引数（`generate_new_world_callback`）で受け取り、その関数オブジェクトを保持する。
画面はタイトルの表示より前に構築されるので、遅延 import を待ってから適用したラッパーは間に合わないことがある。
呼び出し元が、呼び出しのたびにモジュールの属性を参照する関数をフックする。
保存をフックするなら `save_world_json:write_obfuscated_json_file`（VERIFICATION.md [§3.4](../verification/3.4.md)）。

### 一括生成

タイトル画面の「世界」→「一括生成」。
集落の詳細・集落の依頼・キャラクターの詳細・店の商品・画像のうち、未生成のものを生成して世界のデータに書き込む。

```text
InstantaleApp.show_world_bulk_screen
InstantaleApp.run_world_bulk_generation(world_path, stop_event, progress)
  scripts.world_bulk_generation:BulkGenerator.run → _run
    plan_tasks(world, root)                       タスクの一覧
    GameGenerationBackend.generate(task, world)   タスク1件（scripts.world_bulk_backend）
    atomic_world_write(path, world)               タスクごとに世界のデータを保存する
  scripts.hud.hud_world_bulk:WorldBulkScreen.update_progress(state)   画面の「完了／残り／失敗」
scripts.llm.batch_worker（RequestWorker / batch_requests）   送信の失敗を呼び出し元へ例外で渡す
```

- 開始と終了をフックするなら `run_world_bulk_generation` を使う。`scripts.world_bulk_*` は「開始／再開」を押した後に import され、ローダが MOD を再適用した時点では `BulkGenerator.run` がすでに実行中になっている
- 開始時に `set_ai_models` が呼ばれ、送信関数が作り直される（[§2.12](llm.md)）。タスクが1件も無い場合は呼ばれない（VERIFICATION.md [§3.132](../verification/3.132.md)）
- 「中断する」は `stop_event` を設定する。次に実行すると、残りのタスクから再開する
- タスクは1件ずつ順に実行される。生成したものに応じて、残りのタスクが増える
- 住人は `save_area_json:write_area_data_to_world_dict` が生データへ書き込む。キャラクターのオブジェクトの生成（`World.generate_character`）は呼ばれない
- ワールドの生成で作られる最初の町は `write_area_data_to_world_dict` を通らない（`save_world_json:generate_new_world` が直接書き込む。VERIFICATION.md [§3.178](../verification/3.178.md)）
- MOD によるプロンプトの書き換えは適用される（VERIFICATION.md [§3.100](../verification/3.100.md)）

`progress(state)` はどのスレッドから呼んでもよい。
`state` のキーは `status`・`completed`・`remaining`・`failed`・`kind`・`label`。
`kind` が `portrait`、`label` が名前の場合、画面に「NPCの画像: 名前」と表示される。

| タスク | 1件で生成するもの | 1件の時間（ローカルの LLM と画像生成） |
| --- | --- | --- |
| `area` | 集落の詳細と依頼。残りのタスクが約60件増える | 44秒 |
| `story` | 固定の依頼。背景5件とモンスター4〜6件のタスクが増える | 15秒 |
| `npc` | キャラクターの詳細 | 1.5秒 |
| `shop` | 店の商品。1軒を3件に分ける。`ids` は `(エリア, ノード, 施設, 段階)`。リクエストは売買と同じ `shop_item_generator_ordinary` / `shop_additional_item_generator_ordinary` | 3.1秒 |
| `portrait` | 立ち絵（画像2枚） | 12.0秒 |
| `background` | 背景（画像1枚） | 7.2秒 |
| `monster` | モンスターの画像1枚 | 14.3秒 |

世界1つの残りのタスクを最後まで実行すると、632 件で 89 分かかり、タスクの実行時間の 73% を画像生成が占めた（VERIFICATION.md [§3.173](../verification/3.173.md)）。
モンスターのタスクは、画像を生成した後も `plan_tasks` の戻り値に残る。
戻り値の件数を、残りの件数として使わない。

## 2.35 キャラクターの作成と、画像プロンプトの前置き

### 要点

- ランダム作成と立ち絵のプロンプトには、世界の情報が含まれない。そのままでは、どの世界でも似た傭兵が生成されやすい
- キャラクターと背景の画像のプロンプトには、`medieval` を含む固定の語をゲームが必ず付ける
- 特質の `severity` を、作成後に参照する処理は見つかっていない

### 作成画面

画面は `scripts.create_world:StoryApp(screen_manager, start_game_callback, world_name, generate_character_image_callback)`。

| 調べる対象 | 参照先 |
| --- | --- |
| 作成中のキャラクターが属する世界 | `StoryApp.world_name`。`app.world_dict` は別の世界のデータのことがある。`worlds\<世界名>\world_data.json`（[§2.16](world-save.md#216-セーブ) の XOR）を読む |
| 作成画面が表示されているか | ゲームの app の `root.current` が `'character_create'`。「戻る」の後は `'world_choice'`。「戻る」は `InstantaleApp.return_to_title` を通らない |
| 作成中のキャラクター | `StoryApp.character_vm`（`CharacterVM`）。Kivy のプロパティなので `vars()` に含まれない。`properties()` で取得する |
| 残りの才能点 | 属性には無い。画面の「残り才能: 2497(-61)」という文字列だけにある。括弧の中は、このキャラクターが使う点数 |

`CharacterVM` の項目:

- `name` / `gender` / `age` / `backstory` / `look_description` / `category` / `gold` / `point_use`
- `attribute_*`（能力値6つ）/ `skill_1` / `skill_2` / `trait_1`

生成中の状態:

| 値 | 意味 |
| --- | --- |
| `StoryApp.loading_fields` | 欄の名前 → 生成中か。真の欄の文は `_update_loading_animation` が「…」に書き換える |
| `StoryApp.dice_disabled` | 真の間はランダム作成が無効。続けて作る立ち絵が完成するまで真のまま |
| 画面の `is_image_generating` | 真の間は、立ち絵の欄を押しても作り直しが始まらない |
| 画面の `image_load_text` | 立ち絵の欄の文。文が入っている間は生成中とみなされ、「人生を始める」が無効になる |

スキルと特質の生成（`run_with_loading_cleanup`）は、例外で終了してもこれらの値が元に戻る。
ランダム作成・立ち絵・「人生を始める」の審査では戻らないので、ローダの `stalls` が戻す（TECH.md [§5.12](../tech/jobs.md#512-ワーカースレッドが異常終了したときの待機instantale_modloaderstalls)）。

主人公がいる世界のカードを選ぶと、続きのロードになる。
作成画面は、主人公がいない世界のカードから開く。

### LLM へのリクエスト

どの関数も `scripts.llm.llm_manager_character_create` にある。

| 関数 | 呼ばれる時点 | 渡される値 |
| --- | --- | --- |
| `create_character(talent_point_left)` | ランダム作成（`on_dice_press` → `generate_random_character`） | 才能点だけ |
| `create_look(name, gender, profile, look)` | ランダム作成の応答の1〜2秒後 | 名前・性別・出自・日本語の外見 |
| `create_skill(character_data, skill_request)` | スキルの枠の「生成」 | キャラクターのデータとリクエスト |
| `create_trait(character_data, trait_request)` | 特質の枠の「生成」 | 同上 |

- どのリクエストにも、世界の名前・概要・情勢が含まれない。NPC を生成するリクエスト（`create_settlement_detail` など）には、世界の概要と地図の構造が含まれる
- 記録は `output_data\unknown\unknown\` の下に保存される。世界名と主人公名のフォルダ名が `unknown` になる
- 主人公の立ち絵に使われるのは、`create_look` が返す英語の要素（8つ以下）。ランダム作成の応答の `image_generation_prompt` は使われない
- 立ち絵は、世界のフォルダの `characters\<名前>` に保存される
- スキルと特質のプロンプトは、属性の例（火、水、毒、闇など）も【その他】も、魔法のある世界を前提にしている

世界の情報を追加する MOD は `143_`（VERIFICATION.md [§3.93](../verification/3.93.md)）。
追加する文は、`world_dict["world_data"]` の `overview`（概要）と `story.world_situation`（情勢）から取得する。

### 才能点

ランダム作成に渡される値は、累積した才能点（`common_savedata.json` の `talent_point`）そのもの。
物語を開始しても減らない。

| プロンプトが示す目安 | 内容 |
| --- | --- |
| 強さ | 10 で貧弱、30 で一端の冒険者、60 で名の知れた実力者、150 で伝説 |
| 配分 | スキル・能力・年齢におおむね 1/3 ずつ |
| 年齢 | 44歳が 0。40歳 1、33歳 4、30歳 7、25歳 23、20歳 66。45歳から上は1歳ごとに1点が戻る |

目安を追加しても、LLM が能力値・スキル・特質に使うのは 10〜30 点ほど（VERIFICATION.md [§3.93](../verification/3.93.md)）。
画面が使用点を計算する式（`StoryApp.set_point_use`）は、コンパイル済みのため読み取れない。
才能点を使って年齢を下げる利点は、宿の休養などの期間が短くなること（[§2.17](growth.md#217-経験値レベル訓練)）。

### 特質

- 特質の欄は `trait_1` の1つだけ。ランダム作成の応答に2つあっても1つしか入らず、空のこともある
- `TraitVM` の項目は `name` / `description` / `severity`。`to_dict()` の戻り値は、セーブの `player_data.traits` の1件と同じ形式
- `severity`（-10〜+10）は `create_trait` が返す才能点の消費・取得量で、作成後に参照する処理は見つかっていない
- 説明の文は、会話・戦闘・依頼の30種以上のリクエストに含まれるが、数値の計算には使われない。計算に反映する MOD は `346_`（VERIFICATION.md [§3.130](../verification/3.130.md)）
- プレイ中に特質が増減する処理は無い

枠（`scripts.hud.hud_charamake:TraitButton`）を押すと `TraitPopup`（`ModalView`、625×500）が開く。

| ウィジェット | 名前 |
| --- | --- |
| 名前と説明の `TextInput`（編集できる） | `trait_popup_name` / `trait_popup_description` |
| 「消費ポイント: n」の `Label` | `trait_popup_point_label` |

説明の欄の文字列には表示用の改行（`insert_newlines`）が含まれ、`trait_1.description` には含まれない。
「生成」を押すと、欄の名前と説明をリクエストとして `trait_1` を生成し直す。ポップアップは開いたままで、欄の内容が更新される。
スクリプトから押下のイベント（`click`・`on_press` / `on_release`）を発生させても、リクエストは送信されない。

### 画像プロンプトの前置き

`image_generation.<方式>.image_generation_creature` と `image_generation_background` が、LLM の返した要素の前後に固定の語を付ける。

| 画像 | 前 | 後 |
| --- | --- | --- |
| キャラクター（`generate_character_image(world_name, name, category, prompt)`） | `full-body, masterpiece,high quality, detailed face, medieval, dark fantasy, watercolor, standing,shabby, ` ＋ category | `empty background,black background,wallpaper` |
| 背景（`generate_background_image(world_name, location, prompt)`） | `masterpiece, best quality, watercolor, fantasy setting, medieval, highly detailed, ` | なし（ネガティブプロンプトに `photoreal, modern, urban, ...`） |

- プロンプトが「自動で追加される」と説明する一覧（`[medieval, masterpiece, high quality, full body, standing, black background]`）は、実際の前置きと異なる
- キャラクターの場合は、前置きを含む文を `prompts.json` に書き込んでから、方式ごとの描画関数（`generate_image_anime` / `generate_upscaled_image_anime` / `generate_image_real_lcm` など）の第1引数に渡す
- 背景の場合は、`generate_and_save_background(world_name, location, positive_prompt, negative_prompt)` が `prompts.json` への書き込みと描画をする
- 敵・モンスターの画像では `prompts.json` が作られない。前置きは未確認

### 依頼の行き先の背景

主人公が到着した時点で、次の順に描画される。

1. `scripts.llm.llm_manager.background_image_creator_new_2(エリアの名前, None, "<エリアの名前> - 入口", "")` が、語のリストを `prompt` に持つ pydantic のオブジェクトを返す
2. 語を `, ` で連結し、`generate_background_image(world_name, "<エリアの名前> - 入口", prompt)` に渡す。リストのまま渡すと、`['…', '…']` という文字列が `prompts.json` に入る
3. `worlds\<世界名>\backgrounds\<場所の名前>\image.png` のパスが返る。ファイルがすでに存在する場合は描画しない

「入口」は表示言語で変わる（英語は `- Entrance`、ロシア語は `- Вход`、繁体字は `- 入口`）。
どちらの関数もバックグラウンドスレッドから呼べる。
MOD からはローダの `imagegen.draw_background` を使う（TECH.md [§5.11](../tech/images.md#511-画像生成imagegen)）。

## 2.36 プロンプトに固定で書かれた世界観

世界の設定に関係なく同じ文がプロンプトに含まれ、ジャンルや世界の暮らしを規定しているものが5種類ある。
取り除く MOD は `144_`（VERIFICATION.md [§3.95](../verification/3.95.md)）。

| 種類 | 含まれるリクエスト | 内容 |
| --- | --- | --- |
| 役割を指定する一文 | ゲームのリクエストの約半分（58種のうち29種） | 「あなたはダークファンタジーTRPGの〜」など（下の表） |
| 会話の調子 | 会話の4種（`conversation_facilitator` など） | 「この世界は救いのないダークファンタジーであり、…」。ゲームの文ではなく、`111_` の同梱ルールが追加する |
| 許可の理由 | 会話・`master_ai_facilitator`・`check_world_content_violation`・`check_illegal_content` | 「ダークファンタジーであるため、…などの犯罪行為は許可する。」 |
| 【共通世界観】 | `create_world_overview`・`create_story`・`create_settlement_detail` | 冒険者はギルドに属し、社会的立場が低く、多くは死ぬか後遺を負って引退する |
| 画像プロンプトの前置き | キャラクターと背景の画像 | §2.35 の表 |

役割を指定する一文の書き出し:

| 書き出し | リクエスト |
| --- | --- |
| `あなたはダークファンタジーTRPGの〜` | 語り（`quest_starter` / `quest_summarizer` / `quest_referee_event_resolve` / `field_event_evaluator` など）・休暇・訓練・`life_detail_setter` |
| `あなたはダークファンタジーRPGの〜` | NPC の生成（`master_ai_npc_generater` / `npc_detail_generater` / `guard_npc_generator` / `colosseum_enemy_generator`）・`narrator` / `narrator_initial`・世界と町の生成 |
| `あなたは大人向けの無骨で無慈悲なダークファンタジーRPG『Instantale』の〜` | `create_character`（`create_skill` と `create_trait` の文には『Instantale』が無い） |
| `あなたはいわゆる大人向けのダークファンタジーRPGの〜` | `create_look` / `check_illegal_content` |
| `あなたは中世ファンタジーRPGビジュアルノベルの〜` | `background_image_creator` |
| `あなたはダークファンタジーTRPGシステムのベースモデルとして` | `quest_referee_with_free_action` |

- 29種のうち20種は、リクエストのどこにも世界の情報が無く、LLM に渡る世界観は役割を指定する一文だけになる。語り・依頼の進行と要約・休暇・訓練・NPC の詳細・背景・キャラクターの審査が該当する
- 【共通世界観】の後ろに「- エリア:」の項が続くのは、`create_settlement_detail` だけ。ほかの2つでは、直後に【予め指定済みの設定】【手順】が続く。`create_story` では項の途中に改行もある
- エリアの項（エリアごとに拠点が1つ）は、世界観ではなくゲームの仕組みの説明
