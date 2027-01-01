# 経験値・訓練・体力

戦闘の HP の計算式は [§2.10.4](battle.md#2104-戦闘の値の式)。

## 2.17 経験値・レベル・訓練

### 要点

- 能力値はレベルが上がっても増えない。増えるのは訓練と、依頼を終えた仲間の成長だけ
- 才能点を大量に追加せずに作成した主人公の能力値は 9〜16
- 宿泊も訓練も、日数の経過と代金の支払いは処理の中で1回ずつ実行される
- 宿泊1回につき活動は1回で、日付は「宿泊する(Nヵ月)」の N × 30 日進む。訓練の1年は 365 日

### 経験値とレベル

```text
Character.experience_level / experience_point        値（既定は 0 / 0）
Character.gain_exp(exp) / check_levelup() / levelup() / calculate_exp()
Character.calculate_current_required_exp_on_display() / _gained_exp_on_display(gained)
```

- `gain_exp` はレベルアップまで処理する（NPC の写しで確認。VERIFICATION.md [§3.191](../verification/3.191.md)）
- `calculate_current_required_exp_on_display()` は `(次のレベルに要る値, 今の値)` を返す。画面左の `Exp:今/要る` と同じ値で、主人公にも NPC にも使え、人物は変更しない
- レベルが上がるのは、表示が満ちる前。レベル 28〜90 では、今の値が要る値の約 87% になった時点で上がる（レベル 76 で `6635/7632`）
- 生成された NPC の `experience_point` はレベルに関係なく 0 から始まるので、表示用の今の値が負になる（レベル 28 で `-257/79`）。埋まるまでレベルは上がらない
- 支給する経験値を計算するのは `scripts.functions` の `get_training_experience_point`・`get_days_elapsed_experience_point`（経験値ではなく率を返す）・`get_enemy_exp_lvl`・`training_efficiency_ratio`
- 支給された経験値を使う MOD は、計算式を再現せず、実際に支給された値を取得して使う（実装例は `306_`。VERIFICATION.md [§3.12](../verification/3.12.md)）

### 作成時の能力値

作成時に使った才能点（`point_use`）で決まる。

| 主人公 | `point_use` | 6能力値の合計 | 各値 |
| --- | --- | --- | --- |
| 既定値のまま | 16 | 66 | 11 |
| 才能点を少し追加した | 31 | 71 | 9〜15 |
| 才能点を大量に追加した | 300 | 142 | 18〜26 |

セーブで確認した最大値は 30。
能力値にしきい値を設けるなら、9〜16 を基準にする。
24 前後をしきい値にすると、作成直後の主人公では条件が一度も成立しない。

### 依頼を終えた仲間の成長

main_026 以降、仲間の成長は日数の経過に応じて分割して加算される。

```text
InstantaleApp.award_companion_growth(difficulty, member_ids)   依頼を終えたときに呼ばれる。仲間ごとに、後で加算する量を記録する
InstantaleApp.release_companion_growth(days)                    日数が経過するたびに呼ばれる。記録した量を日割りで加算する
npcs[id].config.companion_quest_growth = {xp, base, days, stage}
```

- 1回に加算される量は `未加算の量 × 経過した日数 ÷ 残りの日数`。残りの日数の初期値は 180 日
- `xp` は経験値。`base` は6つの能力値すべてに同じ量だけ加算され、能力値は小数のまま保持される
- `member_ids` には `'player'` も含まれるが、`award_companion_growth` の戻り値に含まれるのは仲間だけ
- レベルが高い仲間には加算されない（Lv72 では `xp` も `base` も 0）
- `award_companion_growth` の戻り値の `stat_budget` が何を表すかは未確認

Lv8 の仲間が難易度4の依頼を終えた例では、`xp` が 75.5、`base` が 0.42（VERIFICATION.md [§3.171](../verification/3.171.md)）。

### 宿泊と訓練のマネージャ

すべて `__main__` に定義されている。

| クラス | `__init__` | 役割 |
| --- | --- | --- |
| `DisplayVacationChoice` | `(app, period_months)` | 宿の部屋の選択肢を表示する |
| `VacationStartManager` | `(app, months, quality)` | 選んだ部屋で宿泊を始める。連泊の「まだ宿泊する」も同じクラスが処理する |
| `VacationTrainManager` / `VacationRestManager` | `(app, months, quality)` | 訓練 / 休養 |
| `VacationLaborManager` / `VacationSocializeManager` / `VacationBeggingManager` | `(app, months, quality)` | 労働 / 交流 / 物乞い |
| `VacationEndManager` | `(app)` | 宿泊を終える |
| `DisplayTrainingChoice` | `(app, training_type)` | 施設での訓練の選択肢を表示する |
| `TrainingStartManager` | `(app, training_years, training_price)` | 施設の所有者に代金を払い、訓練を始める |
| `TrainingPhaseManager` | `(app, training_type, remaining_years, training_log)` | 訓練の各段階を処理する |

### 宿泊の流れ

```text
process_choice(DisplayVacationChoice, '宿泊する(4ヵ月)')
process_choice(VacationStartManager,  '個室(100G)')        args=[4, 'private_room']
    change_background_image_to_inn_room(quality)
    elapse_days(months * 30)   ← 日数の経過はここで1回だけ
    宿代の引き落とし            ← 所持金の減算もここで1回だけ
process_choice(VacationRestManager, '休養をとる')   日数も所持金も変わらない。体力は全快する
process_choice(VacationStartManager, 'まだ宿泊する') 連泊。宿代の引き落としと日数の経過がもう1回実行される
process_choice(VacationEndManager,   '宿泊を終える')
```

| 部屋 | `quality` | 宿代 |
| --- | --- | --- |
| 犬小屋 | `'kennel'` | 0 |
| 簡易寝台 | `'bunk'` | 10 |
| 個室 | `'private_room'` | 100 |
| 高級個室 | `'luxury_suite'` | 1000 |

- 1回の宿泊で活動は1回。日数は宿泊の開始時に全日数分進むので、活動の途中では日付が変わらない
- 「宿泊する(Nヵ月)」の N が1回の宿泊の長さ。ゲームは部屋のボタンの `args` に N を入れ、`VacationStartManager` の `months` に渡す。`315_vacation_custom` で週単位や1ヵ月にしている間は 1 が渡る
- N は年齢で決まる。20〜26歳で 3、31・34歳で 4、42歳で 6、49歳で 7。`max(3, 年齢 // 7)` はこのすべてに一致するが、ゲームの計算式は未確認
- 休養すると、どの部屋でも体力が全快する。仲間も回復する
- `execute` はワーカースレッドで実行される（`process_choice` 自体はメインスレッド）

訓練の処理の実行中かどうかを判定する MOD では、`frames.MethodWatch` を使うより、自分のラッパーで設定するフラグを参照するほうが速い（TECH.md [§6.3](../TECH.md#63-計測と観測)）。

#### 宿泊の期間を含む文

宿泊の期間・部屋・宿代を変える MOD は、次の文も変更後の値に合わせて書き換える（実装例は `315_`。VERIFICATION.md [§3.28](../verification/3.28.md)）。

| 文 | 含まれる内容 |
| --- | --- |
| 活動の描写のプロンプト | 「このエリアで数ヵ月の宿泊をし」という固定の文。月数は含まれない |
| 宿の主との会話の `response_prompt_instruction` | 「Nヵ月単位の宿泊が可能」と、部屋ごとの宿代。金額は `scripts.languages:tr` で変換されるので、通貨の表記が変わっていることがある |
| 宿の主の `life_log` | `〈生活の記憶〉<主人公>を高級個室に1ヵ月間宿泊させた。`。`VacationStartManager.ufl_method_1` が追加する |
| 主人公の `life_log` | 活動の記録（`〈生活の記憶〉…しばらく休暇をとり` など） |

`life_log` の `day_end` は宿泊を終えた日、`day_start` はその月数 × 30 日前。
`elapse_days` に渡す日数を減らしても、この期間は短くならない。

活動の描写のプロンプトに、宿泊した施設は含まれない。
含まれるのは上の文と、エリアの全施設の説明（`【エリアの構造】`）だけ。
MOD が宿泊できる施設を追加すると、別の施設に宿泊した内容の描写が生成されることがある（VERIFICATION.md [§3.62](../verification/3.62.md)）。

#### 交流のプロンプト

| 段階 | 関数 | 判別に使う見出し |
| --- | --- | --- |
| 相手と場所を決める | `life_detail_setter` | |
| 場面の生成 | `vacation_scene_generator` | `【指定された参加予定NPC】` |
| 終了処理 | `vacation_scene_resolver` | `【参加NPC】` と `【イベントの描写】` |

- 終了処理のリクエストも `vacation_scene_generator` の名前で送信され、`output_data` の同じフォルダに保存される。表の見出しがプロンプトに含まれるかで判別する
- 場所は施設の名前1つで、場面の生成の `location`・終了処理のマネージャの `location_name`・終了処理の `location` の3か所に渡される。相手だけを差し替えると、場所は元の相手の施設のまま残る
- 選択肢は、場面の生成の応答の `answer_options`。10文字ほどの返事を1〜3つ生成するよう指示されている
- プロンプトの注意書きは初対面の相手との交流を前提としていて、無根拠な好意や不自然な友好を禁じている
- 主人公の情報に口調の項目は無い。人格の項目も空のことがある
- 終了処理のプロンプトは「具体的な次の行動につながる結論を出さない」と指示する。場面の中で交わした約束は、次の交流に引き継がれない

### 訓練の流れ

```text
process_choice(DisplayTrainingChoice, '訓練する')          args=['訓練']（training_type）
process_choice(TrainingStartManager, '訓練を受ける(300G)')  args=[3, 300]（年数・代金）
    所持金 -300（代金の支払いはここ）。日数は進まない
process_choice(TrainingPhaseManager, '新たな技を学ぶ(3年)')  args=[type, remaining_years, training_log]
    elapse_days(1095)    ← 3年 × 365日。この処理の中で1回だけ
    残り 3-3=0 →「訓練を終えた。卒業だ...」
```

| 活動 | `type` | 年数 |
| --- | --- | --- |
| ただ鍛える | `'simple'` | 1 |
| 基礎を積む | `'fundamental'` | 2 |
| 技を磨く | `'train_skill'` | 2 |
| 新たな技を学ぶ | `'learn_new_skill'` | 3 |

- 残り年数の初期値は 3、代金は 300。どちらも `TrainingStartManager` の引数なので、MOD が差し替えられる
- 段階を終えるごとに `remaining_years` が減り、残り年数以下の活動だけが選択肢に表示される
- `training_log` には、前の段階で表示された文が渡される
- 活動ごとの年数と、残り年数から引かれる量は引数に含まれないので、MOD から変更できない
- 卒業した施設では、以後の訓練を断られる（「十分に学んだ。」）。代金は引かれず、日数も進まない
- 訓練の途中で施設を出た後に再開できるか、施設によって年数が違うかは未確認

ローダの `durations.TRAINING` は、1年の日数と活動ごとの年数を保持する（TECH.md [§3.3.2](../tech/durations.md#332-ゲームが決めている期間durations)）。
代金と期間を変える実装例は `332_`（VERIFICATION.md [§3.64](../verification/3.64.md)）。

## 2.19 体力（スタミナ）

体力は `Character.physical_integrity`、上限は `max_physical_integrity`。
戦闘の HP（`current_hp` / `max_hp`）とは別の値。

### 要点

- 依頼を1件クリアすると、上限の半分の体力を失う
- 体力が上限の半分以下だと、ギルドの掲示板を開けない
- 主人公の体力は宿の休養で全快する。日数が経過しても回復しない
- 体力が減ると最大 HP も下がる

### 増減

| 処理 | 主人公 | 同行者 |
| --- | --- | --- |
| 依頼のクリア（`QuestEndManager.method_1`） | `round(今の値 − 上限/2)`。難易度は影響しない | 同じ |
| 宿の休養（`VacationRestManager`） | 全快 | 全快 |
| 日数の経過（`elapse_days`） | 回復しない | 全快 |

- `round` は Python の丸め（.5 は偶数へ）
- 依頼のクリアで、主人公と同行者の `exhausted` が True になる。主人公は休養で False に戻る。休養による変化は属性の代入を経由しないので、属性への代入を監視しても検出できない
- 依頼中に HP が大きく減った回では、体力が上限の半分より多く減った例がある。追加で減る原因は未確認（VERIFICATION.md [§3.171](../verification/3.171.md)）
- 馬車の移動では減らない。徒歩の移動は未確認
- `142_` は、クリア時に減る量を難易度と被ダメージから計算した値に変える

### 依頼を受けられる条件

体力が上限の半分より多いことが条件になる。
この条件を判定するのは掲示板を開く `DisplayQuestChoice` だけで、`QuestChoiceManager` と `QuestStartManager` は判定しない。
MOD が依頼のボタンを直接表示すると、体力が半分以下でも依頼を受けられる。
判定に使うのは体力の値で、`exhausted` は参照しない。

### 上限と最大 HP

上限はレベルに応じて増える（`get_max_physical_integrity(level)`）。

| レベル | 1 | 5 | 8 | 15 | 22 | 25 | 30 | 41 | 49 | 50 | 55 | 58 | 73 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 上限 | 10 | 11 | 12 | 15 | 19 | 22 | 26 | 34 | 39 | 40 | 42 | 43 | 50 |

`Character.__init__` の既定値は 100 だが、通常のプレイではこの値に達しない。
怪我による低下を除き、上限がレベルに対応する値と一致しないセーブは、データが壊れている（VERIFICATION_LOG.md [§2.36](../verification/2.36.md)）。

体力が減ると `max_hp` が下がる。
`original_max_hp` は変わらない。

| 体力（上限 100） | `max_hp` | `exhausted` |
| --- | --- | --- |
| 100 | 1560（`original_max_hp` と同じ） | `False` |
| 50 | 1365 | `True` |
| 0 | 1170 | `True` |

計算式は未確認。
`current_hp` が `max_hp` を超えていることもある（2591 と 1560）。
HP を条件に使うとき、`current_hp <= max_hp` を前提にしない。

### 2.19.1 怪我（`body_parts`）

```python
player.body_parts = {"head": {"injury": 0, "stage": "intact", "state": "", "description": ""}, ...}
```

部位は6つで、順序は `head` `body` `arms` `legs` `organs` `sanity`。
セーブに保存される。

`InstantaleApp.check_body_damage(character)` が、`injury`（怪我の重さ）から段階（`stage`）を再計算する。
`injury` を下げてから呼ぶと、段階も軽くなる。

| `injury` | `stage` | 体力の上限への倍率 |
| --- | --- | --- |
| 10 未満 | `intact` | なし |
| 10 から | `hurt` | ×0.97 |
| 30 から | `damaged` | ×0.95 |
| 60 から | `disabled` | ×0.9 |
| 100 から | `lost` | ×0.85 |

`lost` は倍率による低下が最も大きいだけの段階で、部位を失う処理も死亡の処理も無い。

能力値への倍率:

| 部位 | `hurt` | `damaged` | `disabled` | `lost` |
| --- | --- | --- | --- | --- |
| `arms` | 器用 ×0.95 | 筋力 ×0.95・器用 ×0.85 | 筋力 ×0.85・器用 ×0.75 | 筋力 ×0.75・器用 ×0.75 |
| `legs` | 器用 ×0.95 | 耐久 ×0.95・器用 ×0.85 | 耐久 ×0.85・器用 ×0.75 | 耐久 ×0.75・器用 ×0.75 |
| `body` | 耐久 ×0.95 | 筋力 ×0.95・耐久 ×0.85 | 筋力 ×0.85・耐久 ×0.75 | 筋力 ×0.75・耐久 ×0.75 |
| `head` | 魅力 ×0.95 | 知力 ×0.95・魅力 ×0.85 | 知力 ×0.85・魅力 ×0.75 | 知力 ×0.75・魅力 ×0.75 |
| `organs` | 耐久 ×0.95 | 耐久 ×0.85 | 耐久 ×0.75 | 耐久 ×0.75 |
| `sanity` | 判断 ×0.95 | 知力 ×0.95・判断 ×0.85 | 知力 ×0.85・判断 ×0.75 | 知力 ×0.75・判断 ×0.75 |

段階を再計算した後、`check_body_damage` は次の3つの関数を呼ぶ。

| 関数 | 計算 |
| --- | --- |
| `update_ability_scores` | `original_ability_scores` から再計算する。複数の部位が同じ能力値を下げるときは、部位の順序で倍率を掛け、1つ掛けるごとに `round` で丸める |
| `update_max_physical_integrity` | 呼ぶたびに、現在の上限に対して倍率を重ねて掛ける。上限が下がると現在の体力も下がり、上限が戻っても体力は戻らない |
| `update_max_hp` | 段階による倍率は無い。体力が上限より減った分だけ下がる |

- 計算の例: `body` が `disabled`、`arms` が `damaged` のとき、筋力は 30 → 26 → 25
- ロードすると、段階は保持されるが能力値は元の値に戻る。次に `check_body_damage` が呼ばれるまで、怪我が能力値に反映されない。`152_` が修正する
- `injury` が増えるのは、フィールドイベントの判定（`QuestEventManager.method_1`）。記録では1回に 3 か 9 増えた
- 審判（戦闘の判定をする LLM 呼び出し）の応答にも `body_part_damage` の項目があるが、記録ではすべて空
- `injury` の初期値は、主人公によって 0 か 9。理由は未確認
- プロフィール欄には `arms: hurt, ` のように英語のまま表示される。`121_` が日本語の表記に変える

計測の方法は VERIFICATION.md [§3.131](../verification/3.131.md)。

### 治療

医療施設の `MedicalTreatmentManager(app, treatment_price)`（VERIFICATION.md [§3.134](../verification/3.134.md)）。

- 日付が 90 日進む
- `injury` が 100 未満の部位は、すべて 0 に戻る。100 以上（`lost`）の部位は変わらない
- 体力の上限は、治った部位の分だけ戻る。現在の体力・最大 HP・`exhausted` は変わらない
