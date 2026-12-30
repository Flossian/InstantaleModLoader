# 2.20 手配度

## 要点

- 手配度は、エリアごとの数値 `lawfulness`。平常時の値は 10 で、小さいほど手配が重い
- 値は直接書き換えてよい。読み書き用の関数は無い
- 手配されているエリアで施設に到着すると、ゲームが衛兵の出現を抽選する
- 衛兵に捕まると裁判になり、判決は懲役か死刑。無罪は無い
- 衛兵との戦闘・闘技場からの逃走・特定のキャラクターとの戦闘で、そのエリアの手配度が 10 下がる

## データ

手配度は `Character` の `area_history` に、エリアの id（文字列）をキーにして保存される。
プレイヤーと NPC で形式は同じ。

```python
player_data["area_history"] = {
    "0": {"residency": {"total_days": 909, "last_stay_end": 104},
          "achievements": ["…"], "lawfulness": 10},   # ← エリア id ごとに1つ
}
```

| 項目 | 内容 |
| --- | --- |
| `lawfulness` | 手配度。0 未満で犯罪者として扱われる。最小で `-170` を観測し、下限は確認できていない。上限は未確認 |
| `residency` | `total_days` は滞在日数の累計、`last_stay_end` は最後に滞在してからの経過日数（いま居るエリアは 0）。訪れていないエリアにも記録があり、`total_days` は 0、`last_stay_end` は世界の経過日数と同じ値 |
| `achievements` | そのエリアでの功績の文の配列。依頼をクリアするたびに LLM が1〜2文を追加し、エリアの変化も書く |

会話の5つの関数のうち3つは引数 `area_residency` / `area_achievements` を受け取るが、値は常に None（[§2.24](conversation.md#224-会話中の-npc-に知識を持たせる)）。
実際の功績は、system プロンプトの【プレイヤーキャラの情報】に「この土地での活躍: ['<功績の文>']」の形で含まれる。

市民権のクラス（`DisplayCitizenshipChoice` / `GetCitizenshipManager` など）との関係は未確認。

### 手配度の増減

| 出来事 | 変化 |
| --- | --- |
| 衛兵との戦闘（勝っても逃げても） | -10。手配されていないエリアでも同じ |
| 特定のキャラクターとの戦闘（勝っても逃げても） | -10 |
| 闘技場 | 勝つと +5、逃げると -10 |
| 自由行動での悪事 | 行動の最後の要約が返す `lawfulness_loss` によって下がる。返された値と下がる量は一致しない（5 が返って 20 下がった例と、3 が返って下がらなかった例がある） |
| 釈放 | そのエリアだけ 10 に戻る |

戦闘では、終了処理（`BattleEndManager.execute` / `end_phase`）の完了後に手配度が下がる。
次の画面の選択肢を表示する `refresh_choice_buttons` の時点では、すでに下がっている。

## 衛兵の抽選

ゲームは、施設へ移動する `MovePhaseManager.move_phase` の中で、移動先のエリアの手配度を参照して衛兵の出現を抽選する。
衛兵が出現すると、施設の選択肢の代わりに「大人しく捕まる」「抵抗する！」が表示される。

- 施設の種類は条件に使われない。裏の事務所でも出現する
- exe の定数に `0.333333` があり、手配されている場合の出現率は約3分の1と推定される。手配と判定される手配度のしきい値は未確認
- 情景描写（`narrator`）のリクエストに、手配度は含まれない
- 移動先は `MovePhaseManager(app, connected_node_id, facility_move_to_id, area_id)` の引数で決まる

移動の処理の間だけ手配度を平常時の値に書き換えると、抽選を回避できる。
実装例は `336_` の裏の事務所の処理で、連携 API `arrivals` の `enter` / `leave` を使う（TECH.md [§3.3.21](../tech/loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）。

## 逮捕・裁判・服役

```text
衛兵の呼び止め  「大人しく捕まる」→ TrialStartManager(app, 罪状, 出来事)
                「抵抗する！」    → BattleStartManager（衛兵との戦闘）
TrialStartManager     LLM が検察の求刑を生成する → ボタン「わかりました」「濡れ衣だ」
TrialPhaseManager     LLM が判事の判決を生成する
   懲役 → どのボタンを押しても ImprisonmentStartManager(app, 年数, 罪状, 出来事)
   死刑 → 「嫌だ！」→ ExecutionPhaseManager → GameOverManager
ImprisonmentStartManager   →「服役する」
ImprisonmentPhaseManager(app, 残り年数, 罪状, 出来事, 刑期)   ボタンを1回押すと1年経過する。残り年数が0なら「出る」
ImprisonmentEndManager(app, 刑期)
```

### 裁判

| 項目 | 内容 |
| --- | --- |
| 求刑 | `TrialPhaseManager` の args の先頭の要素として、`{'prosecutor_statement': '<台詞>', 'sentencing_request': {'type': 'imprisonment', 'years': 15}}` の形で渡される |
| 釈明 | 押したボタンの文言が判事のプロンプトに渡される。自由入力で送った文も同じように渡されるが、画面に案内は表示されない |
| 判決の返却型 | `sentence_generator` が `Verdict {statement, sentence}` を返す。`sentence` は `{type: "imprisonment", years: 整数}` か `{type: "death"}` |
| 判決の基準 | 判事のプロンプトは、釈明がふざけていれば「懲役300年」や死刑、反省していれば情状酌量とするよう指示している。主人公の経歴も判断の材料になる |
| 無罪 | 返却型に無い。懲役0年が返ると、0年の服役に進む。`336_` は、無罪の条件を満たす釈明のあった裁判に限り、0年を無罪として扱う |
| 死刑 | 「嫌だ！」の画面で釈明を送っても処刑される。`savedata.json` が削除される |

検察と判事へのリクエスト（`get_sentence_sought` / `get_sentence`）では、`人生ログの全体象: ` の後に、文ではなく `<scripts.characters.Character object at 0x…>` が入る。
オブジェクトを文字列に変換してしまうゲームの不具合で、人生の記録は LLM に渡らない。
`336_` は、この部分を `context_manager.get_life_log_text` が返す文に置き換える。

### 服役

| 項目 | 内容 |
| --- | --- |
| 1年の経過 | 「服役する」を1回押すと、`elapse_days(365)` が1回実行され、年齢が +1 され、`save_game` が1回実行される |
| 現在地・所持金・持ち物・装備 | 変わらない。釈放のときの「かつての所持品」は文章に出るだけ |
| 寿命 | 獄中死は `DieFromOldAgePrison` が処理する。プロンプトの文では 60 歳（服役中でなければ 65 歳）。実際のしきい値は未確認 |
| 釈放 | 服役していたエリアの入口へ移動する。ほかのエリアの手配度は変わらない |
| 背景 | 牢の外へ出ても更新されない。`change_background_image_to_current_location` を呼ぶと更新される |
| 会話 | `ConversationStartManager(app, キャラクターの id)` を `process_choice` に渡すと開始できる。会話を終えると服役の画面に戻る |
| 同行者がいるとき | 未確認 |

## 衛兵との戦闘（`enemy_type='guard'`）

```text
BattleStartManager(app, enemy_type='guard', enemy_content=None)
  .execute -> .start_battle -> sb_1 -> create_guard_enemies
      guard_npc_generator(area, world, 20)              -> EnemyData 1件
      generate_enemy_instance_from_quest_dict(
          {'type': 'normal', 'data': ...},
          base_image, pixelated_image, pos_prompt, neg_prompt, 20)   × 3体
        get_enemy_exp_lvl('normal', 20)                 -> 21
        get_enemy_attributes_base_point('normal', 20)   -> 11.37
  -> app.current_enemy_dict = {'衛兵1': …, '衛兵2': …, '衛兵3': …}
  -> BattleEndManager.end_phase -> guard_battle_summarizer(area, world, player, combat_log)
```

敵の強さは、難易度の数値1つで決まる。
レベルは難易度+1 で、敵の数は難易度に関わらず3体。

| 難易度 | レベル | 能力値の基準点 | 敵の数 | HP |
| --- | --- | --- | --- | --- |
| 20 | 21 | 11.37 | 3 | 228〜248 |
| 75 | 76 | 12.62 | 3 | 776〜908 |

ゲームが渡す難易度は、観測した範囲では 20。
プレイヤーのレベルとも手配度とも連動していない。
難易度の決まり方は未確認（VERIFICATION_LOG.md [§2.51](../verification/2.51.md)）。

`generate_enemy_instance_from_quest_dict` の戻り値は `None` で、生成された敵は `app.current_enemy_dict` に追加される。

`guard_npc_generator` が返す `EnemyData`:

| 項目 | 値 |
| --- | --- |
| `description` | 説明文（日本語で数百文字） |
| `look` | `category`（`monster` / `human_female` / `human_male`）と `image_generation_prompt`（英語の語の配列） |
| `race` | 値の制限が無い文字列（`Human` など） |
| `size` | `tiny` / `small` / `medium` / `large` / `huge` |
| `archetype` | `balanced` 固定 |

名前の項目は無く、`衛兵` という名前はマネージャが設定する。

### MOD から開始する方法

| 目的 | 方法 |
| --- | --- |
| 戦闘を開始する | `BattleStartManager(app, 'guard', None)` を生成し、`execute` を呼ぶ |
| 強さを変える | `guard_npc_generator` の第3引数と、`generate_enemy_instance_from_quest_dict` の最後の引数の両方を差し替える |
| 名前を変える | `start_battle` が返った直後に、`current_enemy_dict` のキーと `Character.name` を書き換える。`current_enemy_dict` には新しい辞書を代入せず、同じ辞書オブジェクトの内容だけを入れ替える |

実装例は `336_` の追手（VERIFICATION_LOG.md [§2.52](../verification/2.52.md)）。

## 特定のキャラクターとの戦闘（`enemy_type='specific'`）

```text
BattleStartManager(app, 'specific', [<キャラクターの id>])
```

- 敵は、`world.characters` にあるキャラクターのオブジェクトそのもの。戦闘の後も、HP は 0 を下回ったまま残る
- 戦闘の途中のセーブを読み直すと、敵は `current_enemy_data` から生成された別の `Character` になり、`id` は None
- 体力が 0 になった相手には、ゲームの `BattlePhaseManager.check_character_death` が `config['is_dead'] = True` を書く（[§2.22](npc.md#222-npc-の退場は-configis_dead)）。生かしておくには、MOD が `BattleEndManager.execute` の前に `False` へ戻す（`execute` は中で `save_game` を呼ぶ）

使われる終了処理は、戦闘の開始方法で変わる。

| 開始方法 | 終了処理 | 手配度 |
| --- | --- | --- |
| 会話を閉じてから MOD が開始する | `BattleEndManager`（`won` / `escaped`） | 勝っても逃げても -10 |
| 会話の発言から始まる（`FreeInputStart` の中） | `BattleEndInFreeAction`。勝敗を示す値は無い | 行動の最後の要約が返す `lawfulness_loss` による |

前者の戦闘の要約は `guard_battle_summarizer` が生成する。
system プロンプトの状況説明が「衛兵に発見されて戦闘が始まった」に固定されているので、相手が誰でも衛兵との戦闘として書かれる（VERIFICATION.md [§3.98](../verification/3.98.md)）。

## 施設の選択肢

ゲームは `Facility.choices` の並び順でボタンを構築し、最後に「会話する」を追加する。

| 施設 | 画面での並び順 |
| --- | --- |
| 店 | 売買する / 出る / 会話する |
| 鍛冶屋 | 装備の強化 / 出る / 会話する |
| 役場（`administrative_office`） | 労働の募集をみる / 市民権の発行 / 出る / 会話する |
| 裏の事務所 | 裏の依頼掲示板 / 闇労働の募集をみる / 情報屋 / 出る / 会話する |
| 宿屋 | 出る / 宿泊する(Nヵ月) / 会話する |

- 「出る」の位置は施設によって違う。ボタンを挿入・検索する位置を、特定の並び順や文字列を前提に決めない
- 宿屋の `choices` は「出る」だけで、「宿泊する」（`DisplayVacationChoice(app, period_months)`）は後から追加される。`135_` が並べ替える
- ロード時は、セーブに保存されたボタンの並び順がそのまま復元される（[§2.3](ui.md#23-選択肢を変える手順)）
- 会話が終わると選択肢が再構築される。MOD のボタンは連携 API `choices` で追加する（TECH.md [§3.3.14](../tech/choices.md)）
- 裏の事務所では、選択肢が左の欄の4つに収まらず、右の欄が開く
- 裏の依頼掲示板と情報屋は、公式が未実装としている選択肢（`NotImplementedManager`）。闇労働は `DisplayIllegalLaborChoice`

手配を解除する選択肢は、MOD なしのゲームには無い。

## 役場の労働

```text
労働の募集をみる                    DisplayLongTermLaborChoice     get_labor_reward(app.highest_cleared_quest_difficulty)
  16ヵ月(n) / 32ヵ月(n) / やめる    LaborChoiceManager(app, 4, 4 か 8, 1回の賃金)
する / やめとく                     LaborStartManager(app, 4, 回数, 1回の賃金)
働く / やめる                       LaborPhaseManager(app, 4, 残りの回数, 1回の賃金, 始めた日, ここまでの稼ぎ)
                                    LaborCancelManager(app, 始めた日)
```

第2引数の 4 は「働く」1回あたりの月数で、年齢によって変わる（下の表）。

| 項目 | 内容 |
| --- | --- |
| 1回の賃金 | `get_labor_reward` が、クリアした依頼の最高の難易度から計算する（難易度 89 で 514） |
| 「働く」1回の処理 | `elapse_days(120)`（4ヵ月のとき）を実行し、所持金に1回の賃金を加算し、`save_game` を1回実行する。LLM は呼ばない |
| 選択肢に表示される金額 | 16ヵ月は賃金 × 4 × 1.125、32ヵ月は賃金 × 8 × 1.25 |
| 実際に支払われる金額 | 賃金 × 回数だけ。選択肢の表示に含まれる割増は支払われない |
| 途中でやめる | ペナルティは無く、それまでの賃金は残る |
| 人生の記録 | 満了でも途中の放棄でも、`life_log` に `〈労働の記録〉` で始まる文が1件追加される |
| 滞在日数 | `area_history[エリアの id]["residency"]["total_days"]` が、経過した日数だけ増える |

ボタンの文言は、32ヵ月の契約の途中から「働く...」「やめる！」に変わる。

### 年齢による違い

| 年齢 | 役場の「働く」1回の月数 | 裏の事務所の1期の月数 |
| --- | --- | --- |
| 29 まで | 3ヵ月 | 3ヵ月 |
| 30〜34 | 4ヵ月 | 4ヵ月 |
| 35〜39 | 5ヵ月 | 5ヵ月 |
| 40〜44 | 6ヵ月 | 6ヵ月 |
| 45〜49 | 7ヵ月 | 7ヵ月 |
| 50〜54 | 8ヵ月 | 断られる |
| 55 以上 | 断られる | 断られる |

- 回数（役場は4回か8回、裏の事務所は3期）と1回の賃金は、年齢によって変わらない
- 断られるかどうかは年齢だけで決まり、体力と怪我は条件に使われない。断られた画面には「乞食をする」（`BeggingStartManager`）が表示される
- 寿命による死亡の処理（`DieFromOldAgeManager` など）は、`elapse_days` を呼んだだけでは実行されない。「乞食をする」から進む処理には `DieFromOldAgeBegging` がある
