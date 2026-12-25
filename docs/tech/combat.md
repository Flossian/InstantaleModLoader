# 戦闘の数値と効果

戦闘の数値を扱う MOD は、互いを import せず、ローダの連携 API を通して値を受け渡す。
値を提供する MOD が関数を登録し、値を使う MOD またはローダがその関数を呼び出す。
登録元（`owner`）には MOD のフォルダ名を渡す。
MOD を無効にすると、ローダがこの名前の登録を解除する（`durations.forget`）。

## 3.3.5 装備の数値と敵の倍率（`combat`）

この API が受け渡すのは数値だけ。
装備欄と装備中のアイテムは `equipment`（[§3.3.6](equipment.md)）が扱う。

```python
from instantale_modloader import combat

# 装備の値を提供する側。装備が無ければ None を返す
combat.declare(combat.ATTACK, lambda app, holder: ..., owner=owner, write=write)
combat.declare(combat.DEFENSE, lambda app, holder: ..., owner=owner, write=write)
# 値を利用する側。None ならゲームの値を変更しない
weapon = combat.attack(app, attacker)
armor = combat.defense(app, defender)

# 敵の体力とダメージに倍率（％）を掛ける側。登録してから敵ごとに呼び出す。最後の引数は、倍率を返す登録が無いときの既定値
combat.declare(combat.ENEMY_SCALER, lambda app, holder: True, owner="319_battle_tactics")
percent = combat.enemy_percent(combat.ENEMY_HP, app, enemy, ENEMY_HP)
percent = combat.enemy_percent(combat.ENEMY_DAMAGE, app, attacker, ENEMY_DAMAGE)
# 特定の敵の倍率を提供する側。対象外の敵には None を返す
combat.declare_enemy(combat.ENEMY_HP, lambda app, enemy: ..., owner="339_town_factions")
combat.enemy_scaler()                      # 倍率を掛けている MOD の名前 / ""
```

- 装備の関数は、装備の値だけを返す（複数の装備を合算する場合はその合計）。1回の命中ダメージへの換算は利用側が実装する
- 登録した関数が例外を送出したとき、または 0 以下の数・数でない値を返したときは `None` になる。アイテムを貸している間（[§3.3.6](equipment.md)）は、貸したアイテムの値を返す
- 同じ種類の `declare` は、後の登録が有効になる。`declare_enemy` は複数の MOD が登録でき、登録順に呼び出して最初に得られた正の数を使う
- `enemy_scaler()` が `""` なら、敵の倍率を提供する側の MOD が自分で敵の体力を増やす
- 登録した関数は戦闘の計算の中から呼ばれる。その中で装備欄を再構築しない
- ロードの後、装備欄の画面をまだ開いていないキャラクターにも値を返す。ゲームは仲間の `equipments` を保存しない（VERIFICATION.md [§3.77](../verification/3.77.md)）

| 設計 | 理由 |
|---|---|
| 仲間の装備の値は、倍率を掛けて元の値に加算する | 弱い武器で元の値より下がる方式では、装備することが不利になる。大きいほうを採用する方式では、仲間の元の値が常に採用される（VERIFICATION.md [§3.70](../verification/3.70.md)） |
| 主人公の装備はこの API で扱わない | ゲームが `get_base_damage_value` / `get_instant_damage` に装備の値を渡す |

検査は `test_combat.py`。

## 3.3.26 価値と難易度の上限値（`value_limits`）

ゲームは、報酬・才能点・アイテムの値段・武器と回復の数値の計算で、難易度と価値を 76 で頭打ちにする（VERIFICATION.md [§3.112](../verification/3.112.md)）。
76 を超えた分も計算に反映する MOD が上限値を登録し、アイテムを生成する MOD は価値をその上限値以下に制限する。

```python
value_limits.provide(owner, ctx, fn)    # 上限を引き上げる側。apply() の中で呼ぶ。fn() -> 上限値（整数）
top = value_limits.value_max()          # 価値を制限する側。登録が無ければゲームの上限（QUEST_DIFFICULTY_VALUE_MAX、76）
by = value_limits.raised_by()           # ゲームの上限より引き上げている登録元 / None
```

- 登録された上限値のうち最大の値を使う。ゲームの上限より小さくはならない
- 価値を制限する側は、制限するたびに `value_max()` を呼ぶ。値を定数にコピーすると、引き上げる側の設定の変更が反映されない
- LLM に渡す価値の目盛り（「最高が76」）は変えない。引き上げると、生成されるアイテムの価値が全体に高くなる
- 登録は登録元ごとに1つ。`ctx` が無効になった（MOD の世代が終了した）登録は対象にしない。`fn` の例外は `errors` に記録し、登録が無いものとして扱う

検査は `test_value_limits.py`。

## 3.3.27 能力値の補正（`abilities`）

装備・食事・病気などで能力値を増減する MOD は、補正をこの API に登録する。
ローダは、ゲームが能力値を読む特定の関数の実行中だけ補正を加算した値を返し、キャラクターの能力値には書き込まない。

```python
# 状態から決まる補正（装備など）。能力値が必要になるたびに呼ばれる
abilities.declare(owner, fn, label="名前")    # fn(app, holder) -> {"strength": 3, …} | None
# 期限つきの補正
entry = abilities.add(app, holder, {"strength": 2}, until=abilities.days(3), owner=owner, label="宿の朝食")
abilities.remove(app, entry)
```

| 関数 | 動作 |
|---|---|
| `declare(owner, fn, write=None, label=None)` | 補正を返す関数を登録する。登録元ごとに1つ。`label` は内訳に表示する名前（文字列か `label(app, holder)`）で、省略すると登録元の名前 |
| `add(app, holder, amounts, until=None, owner="", label="")` | 補正を追加して、その id を返す。追加できなければ `None` |
| `scores(app, holder)` / `bonus(app, holder)` | 補正を加算した6つの能力値（下限 1）/ 補正だけの合計。補正が適用される処理の外で能力値を使う MOD が呼ぶ |
| `score(app, holder, "dexterity")` | 補正を加算した能力値1つ。補正を計算できなければ `ui.ability_score` の値（補正なし）、それも取得できなければ `None`。自前の判定で能力値を1つだけ使う MOD が呼ぶ |
| `breakdown(app, holder)` | 内訳 `[{owner, label, amounts, until}]` |
| `raw(holder, name)` | 補正を加算しない元の値。補正が適用される処理の中から呼んでも同じ値を返す |
| `situations(app, holder)` | `SITUATIONS`（`always` / `quest` / `battle` / `boss` / `low_hp`）のうち、現在該当する状況。条件つきの補正の判定と表示に使う。`quest` は依頼の進行中 |

`until` は `abilities.days(n)`（n 日間）、`abilities.REST`（次に宿で部屋を選ぶまで）、`abilities.BATTLE`（次の戦闘の終了まで）、`None`（`remove` を呼ぶまで）のどれか。

### 補正が適用される処理

| 関数 | 補正を加算する値 | 影響する計算 |
|---|---|---|
| `BattlePhaseManager.calculate_battle_effect` | `attack_power` に筋力 × m、`magic_power` に知力 × m | 素点（主人公・仲間・敵） |
| `Character.get_npc_defense` | `ability_scores` | 防御 |
| `BattlePhaseManager.battle` | `ability_scores` | 行動順 |
| `QuestEventManager.execute` | `ability_scores` | 依頼の出来事の換算 |
| `document_emotion_scores_new` | 第2引数（主人公の魅力） | 会話と依頼の後の印象 |

m はレベル係数 (レベル + 5) / 5（GAME.md [§2.10.4](../game/battle.md#2104-戦闘の値の式)）。
最大 HP には反映されない。
ステータス画面の能力値には、ローダが補正の合計を `筋力: 30(+4)` の形で追記する。

- 表の関数を MOD 側でフックして補正を加算しない。その関数に付けた MOD のラッパーの中で読む値には、すでに補正が加算されている
- 補正に上限が必要な場合は、補正を返す MOD が制限する
- 敵には id が無いので `add` を使えない。`declare` で登録した関数から返す
- 無効にした MOD の期限つきの補正は、集計の対象から外れるだけで、ファイルには残る

| 設計 | 理由 |
|---|---|
| 補正を書き込んで後で戻すのではなく、読み取りのたびに加算する | 途中でゲームが能力値を再計算すると、戻すときに引きすぎる |
| `Character` の3つの属性にアクセサ（データデスクリプタ）を設定する。上の表の関数の外での読み取りと、すべての書き込みは元の値を扱う | 保存・画面・ほかの MOD が読む値に補正が混入しない |
| 筋力と知力の補正は、攻撃力・魔力に換算して加算する | 素点の計算は `attack_power` / `magic_power` だけを読み、`attack_power` はロードの後に再計算されない |
| ラッパーは、ローダが最も外側に1つだけ付ける（`boot()` → `install`） | MOD のラッパーの中で読む値にも補正が加算される |
| 魅力の補正は、渡された値が主人公の元の魅力と等しいときだけ加算する | ほかの値で呼ばれたときに加算しない |
| 下限は 1 | 攻撃力 0 ではゲームの `geometric_mean` が例外を送出する（GAME.md [§2.10.2](../game/battle.md#2102-語彙から数値への変換)） |
| 期限つきの補正は `state/abilities/<世界>×<主人公>.json` に保存する | セーブと同じ寿命にする（[§3.11](files.md)） |
| `REST` の補正は `VacationStartManager.execute` の前に取り除く | 宿泊の処理の中で追加された補正を残す |
| 登録した関数の例外は補正なしとして扱い、その関数の中で読む能力値は元の値にする | 戦闘を止めない。アクセサとの無限再帰を防ぐ |
| 先に設定されていたデータデスクリプタはアクセサの内側で呼び出す。後から設定するデスクリプタは、アクセサを置き換えずに `inner` に格納する | 監視用の MOD（`244_`）が同じ属性にデスクリプタを設定する |

検査は `test_abilities.py`。

## 3.3.28 戦闘の効果（`battle_effects`）

装備の効果や主人公の特質のように、戦闘の計算に影響する効果を持つ MOD は、キャラクターごとの効果を返す関数だけを登録する。
効果を適用する処理は、ローダに1つだけある。

```python
def effects(app, holder):                  # 効果が無ければ None
    return {"critical": 15, "reduce": 10, "slayer": {"boss": 30}}

def on_kill(app, actor, defender):         # 敵を倒したときに呼ばれる。本文欄に表示する行のリストを返してよい
    return ["（…が手に馴染んできた: 討伐 10）"]

battle_effects.declare(owner, effects, on_kill=on_kill, write=write)    # 登録元ごとに1つ。on_kill は省略できる
```

| 関数 | 動作 |
|---|---|
| `effects_for(app, holder)` | すべての登録の戻り値を合計した辞書を返す |
| `text_of(kind, amount, target, lang)` | 値の表記を返す。`ボス戦 +30%`・`受けるダメージ -10%`。効果の名前は `LABELS` |
| `boons(app, holder)` | 現在付いている状態異常のうち、良い効果の名前の集合。記録の無いものは悪い効果として扱う |
| `mark_boon(app, holder, name, good=True)` | 良い効果か悪い効果かを記録する。`Character.status` に直接書き込む MOD が、書き込んだ後に呼ぶ |
| `used_effects(skills, skill, response)` | 審判（戦闘の判定をする LLM 呼び出し）の応答で使われたスキルの効果 `[(効果, [対象の名前])]`。主人公の行動の応答にはスキルの名前が無いので、変換関数の引数 `skill` を渡す |

値は正の %。
特効だけは `{相手: %}`。

| 区分 | 種類（`KINDS`） |
|---|---|
| 攻撃側 | 会心 `critical`・吸収 `lifesteal`・貫通 `pierce`・特効 `slayer`・毒 `venom`・怯み `daunt`・呪い `curse`・成長 `growth`・処刑 `execute`・連携 `teamwork` |
| 防御側 | 不屈 `endure`・棘 `thorns`・再生 `regen`・守護 `guardian`・耐性 `resist`・軽業 `evade`・火事場 `desperate`・重装 `heavy`・呪縛 `binding` |
| アイテムに付かない利点 | 代償の無い軽減 `reduce`・回復促進 `mend` |
| 代償（`COST_KINDS`） | 脆さ `fragile`・隙 `falter`・回復阻害 `unmend`・反動 `backlash`。値が大きいほど不利 |
| 値段の効果 | 威光 `presence`。戦闘では使わない |

各効果の適用方法は `battle_effects.py` の先頭に書いてある。

- 登録元が異なる戻り値はローダが合計し、`CAPS` を上限とする（軽減は 90%）。同じ MOD の中での合算方法は、提供側が決める
- 攻撃側の効果は味方の行動にだけ適用し、敵については登録した関数を呼び出さない
- 重装による器用の低下と威光による買値の変更は、効果を提供する MOD が能力値（§3.3.27）と値段（[§3.3.4](prices.md#334-宿代prices-の-inn_room)）の連携 API に登録する
- 登録した関数が例外を送出したときは、効果なしとして扱う

| 設計 | 理由 |
|---|---|
| 軽減・重装・呪縛・火事場は、加算せずに順に乗算する | 加算すると、種類の異なる効果を組み合わせるだけで 100% に達する |
| 隙は1行動の最初の命中計算で1回だけ抽選し、当選したらその行動のダメージをすべて 0 にする | 命中計算ごとに抽選すると、対象の敵が多い行動ほど、行動全体が失敗する確率が下がる |
| ゲームの回復量は、`resolve_battle_effect` の前後の体力の差から補正する。吸収で回復した分は差から除く | 回復量を引数で受け取る関数が見つかっていない |
| 耐性は、敵の行動の `convert_llm_output_to_instruction_dict` と `resolve_battle_effect` の直後に、新しく付いた状態異常だけを対象に判定する。`boons` に含まれるものは取り除かない | 能力の低下は `319_` が前者で書き込み、審判による状態異常はゲームが後者で書き込む |
| 良い効果か悪い効果かは、付いた時点で記録する。良い効果とするのは、`effects_per_turn` に回復があってダメージの無いものと、`mark_boon` で良いと記録されたもの | `Character.status` には名前・説明・残りターン数しか無く、文言からは判別できない |
| 反動は、`check_battle_end` が真と評価される値を返したときに1回だけ適用する。逃走して `escaped_member_in_battle` に入ったキャラクターにも適用する | その戻り値は、戦闘のループを終了する条件になる（GAME.md [§2.10](../game/battle.md)） |
| ラッパーは MOD より外側、能力値の連携 API より内側に付ける（`boot()` → `install`） | `319_` が差し替えた後のダメージに加算する |

適用された効果の行は `out\battle_effects.log` に出力される。
検査は `test_battle_effects.py`・`test_equipment_bonuses.py`・`test_player_trait_effects.py`。
