# 2.10 戦闘

## 要点

- 1行動の結果は、審判（戦闘の判定をする LLM 呼び出し）が列挙値と文章で返し（§2.10.1）、ゲームがそれを数値に変換する（§2.10.2）
- ダメージは「素点 − 防御」。素点は防御を引く前のダメージ値で、能力値・レベル・武器と、審判が選んだ強度で決まる（§2.10.4）
- 審判が返す修正（`modifications`）、能力値の増減、強化・弱体のスキルは、戦闘の数値に反映されない
- 攻撃の対象を選ぶのは審判。まれに、描写は敵への攻撃なのに対象が味方になる
- 戦闘の終了処理は3つのマネージャに分かれ、経路によって戦闘中のフラグが解除されずに残る

戦闘の開始方法は [§2.20](crime.md)、戦闘の曲と闘技場は [§2.11](bgm.md)。

## 戦闘の終わり方

| マネージャ | 使われる戦闘 | `end_phase` の後のフラグ |
| --- | --- | --- |
| `BattleEndManager(app, end_type)` | 通常の戦闘と、闘技場からの撤退 | `in_battle` は解除される。`in_colosseum_battle` は解除されない |
| `BattleEndInFreeAction` | 自由入力・会話から始まった戦闘 | `in_battle` が解除されない（ゲームの main_024 で修正済み） |
| `BattleEndInColosseum` | 闘技場で勝ったとき | どちらも解除される |

`end_type` の値は `'won'` と `'escaped'` の2つを観測している。
どちらの場合も、`BattlePhaseManager.check_battle_end` が `BattleEndManager` を生成する。

### 残ったフラグの影響

| 残るフラグ | 起きること |
| --- | --- |
| `in_battle` | セーブに書き込まれ、次のロードで戦闘の曲が再生される。このフラグを見て戦闘中の発生を止めている MOD のイベントも、発生しなくなる |
| `in_colosseum_battle` | 次の戦闘の終了時にゲームが `BattleEndInColosseum` を選び、`KeyError: 'current_phase'` でワーカースレッドが終了する。画面は待機表示のまま進まない |

プレイ中は、`app.current_enemy_dict` が空なのにフラグが `True` なら、解除されずに残ったフラグと判定できる。
ロードの直後は、この方法で判定できない（下の「戦闘の最中のセーブ」）。
どちらのフラグも `107_` が解除する。

### 逃げたときと倒れたとき

| 段階 | 逃げたとき | 倒れたとき |
|---|---|---|
| 主人公の `app.party` からの削除 | `resolve_battle_effect` の中。`app.escaped_member_in_battle` に退避する | `check_character_death` の中。退避しない |
| `check_battle_end` | `app.current_enemy_dict` を空にし、`BattleEndManager(app, 'escaped')` を生成して `True` を返す | `GameOverManager` を生成する |
| その後 | `battle` が終了処理を実行し、退避した主人公を `app.party` へ戻す | ゲームオーバー |

- `app.party` は、キーが `'player'` と仲間の id の辞書。`app.escaped_member_in_battle` も同じ形で、値は `Character`
- セーブの `game_variables` では、`party` も `escaped_member_in_battle` も配列になる
- 退避した主人公は `app.party` の末尾に戻り、画面の仲間欄もその順になる。セーブを読み直すと先頭へ戻る（`ui.player_to_front`）
- 逃げた後も、主人公の手番のボタンは表示されたまま残る

倒れた仲間は、`app.party` から削除されるだけで退避されない。
`app.party` にいる仲間は現在地（`location`）を持たないので、戦闘の後は世界のどの施設にも属さず、会話の相手の候補にも出ない。
死亡のフラグは設定されず、セーブには HP が負の値のまま残る。

### 逃げるを押しても勝ちで終わる場合

| 場合 | 結果 |
| --- | --- |
| 仲間が同じラウンドで敵を全滅させた | `'won'` で終わる |
| 逃げる行動に審判がダメージを付け、敵が全滅した | `check_battle_end` は、逃走より先に敵の全滅を判定する。勝利時の終了処理は退避した主人公を戻さないので、主人公が `app.party` にいない状態でセーブされる |

後者は `107_` が、戦闘の終了時とロードの直後に主人公を戻す。
仲間も一緒に逃げる処理は `147_` が追加する（VERIFICATION.md [§3.110](../verification/3.110.md)）。

### MOD が負けを逃走扱いで終わらせるとき

`check_battle_end` の判定によらず MOD が終了処理を起動する場合は、その前に、ゲーム自身の逃走と同じ状態にする（実装例はローダの `defeat._prepare_escape`。`334_` が使う）。

1. `app.current_enemy_dict` を空にする
2. `app.party` から削除された主人公を `app.escaped_member_in_battle` に入れる。`app.party` へ戻す処理はゲームに任せる
3. `check_battle_end` からは `True` を返す

| 満たさなかった条件 | 起きること |
| --- | --- |
| `None` を返した | 戦闘のループが終了せず、`app.current_enemy_dict` にいない敵の次の行動で `KeyError` になる（`resolve_opponents`） |
| `app.current_enemy_dict` に敵が残った | 戦闘の欄が折りたたまれた後の更新で `ZeroDivisionError` になり（`update_enemy_display`）、ゲームのプロセスが異常終了する |
| 主人公を戻さなかった | 画面右の欄が空になり、HUD の防御が 0、経験値が負の値になる |

戦闘の最中に鞄を開いたときも戦闘の欄は折りたたまれ、同じ `ZeroDivisionError` でゲームが異常終了する。
この不具合は `152_` が修正する（VERIFICATION.md [§3.123](../verification/3.123.md)）。

### 戦闘の最中のセーブ

戦闘の最中にも保存できる。
セーブの `game_variables` には `in_battle`（`"normal"` のような文字列）・`in_colosseum_battle`・`current_enemy_data`・`buttons` が書き込まれる。

ロードの後に表示されるボタンは、戦闘のボタンの場合と、施設や移動のボタンの場合がある。
どちらの場合も敵は `current_enemy_dict` に復元されるので、敵の有無では判定できない。
表示されたボタンのクラスで判定する。
戦闘のボタンのクラスは `BattlePhaseManager` / `SkillChoicePhaseManager` / `UtteranceChoiceInBattleManager` / `CancelBattleActionManager`。

| ロードの後のボタン | フラグを解除した場合 | フラグを残した場合 |
|---|---|---|
| 戦闘のボタン | 戦闘の欄が折りたたまれたままボタンだけが残り、攻撃の後に `ZeroDivisionError` でゲームが異常終了する | 戦闘が続く |
| 施設や移動のボタン | 通常の状態になる（`current_enemy_dict` も空にする） | 次の戦闘に、前の敵が加わる |

## 1行動の処理の流れ

```text
BattlePhaseManager
  battle(command, choice_text)
    handle_battle_situation(character_key, character_side, battle_action)   1行動の処理。味方も敵も通る
      calculate_battle_effect / resolve_battle_effect / process_battle_text
    reduce_status_turns_and_log / check_character_death / check_team_annihilation
    check_battle_end / enemy_delete_animation / convert_llm_output_to_instruction_dict
```

- `character_side` は日本語の文字列で、`'味方陣営'` か `'敵側'`
- 敵の `character_key` は `'<敵名>1'` のような連番付きの文字列。`Character.name` には連番が付かない
- 1行動で複数の敵に命中するスキルがある
- 倒れた敵は、1行動の処理の中で `current_enemy_dict` から削除される。行動の前後で敵を比べる場合は、行動の前に敵の参照を保持しておく
- `resolve_battle_effect` の引数は `(self, character_key, character_side, battle_action, effect_to_enemies, *args)`
- 敵の手番を処理する `enemy_turn_separate` は、`ctx.wrap` でフックできない（`UNRESOLVED` になる）
- `calculate` → `resolve` → `process` の実行順は未確認

HP の増減だけが必要なら、計算の関数をフックせず、行動の前後の HP を比べる。
計算の関数の引数は数値だけで、対象のキャラクターを特定できない。

| 対象 | HP を持つオブジェクト |
| --- | --- |
| 敵 | `app.current_enemy_dict`（キー → 敵） |
| プレイヤー | `app.player` |
| 同行者 | `app.party` の id をキーにして `world.characters` から取得する（[§2.8](party.md)） |

`Character` の HP とスタミナの属性は `current_hp` / `max_hp` / `physical_integrity` / `max_physical_integrity`。

## 2.10.1 審判の語彙

審判の関数は `scripts.llm.llm_manager_battle` にある。
入出力は `output_data/<世界>/<PC>/<関数名>/N.json` に保存される（[§1.4](recon.md#14-環境の基本値)）。

```text
referee_player_attack_new_new(combat_log, actor, party, current_enemy_dict)   通常攻撃
referee_player_skill_new_new(..., skill, ...)                                 スキル
referee_player_any_input_new_new(..., command, ...)                           自由入力
referee_player_any_input_new_new_with_skill(..., command, skill, ...)         自由入力＋スキル
referee_enemy_new / referee_npc / referee_npc_rewrite                         敵と同行者の行動
```

戻り値の項目は `narration` / `skill_effects` / `additional_effects` / `vfx`（§2.10.5）。
判定の理由を書く項目は無い。

| 型 | 内容 |
| --- | --- |
| `SkillEffect` | `effect_id` / `targets`（名前の Literal）/ `modifications` |
| `PowerModification` | `power_increase` か `power_decrease` × `small` / `medium` / `large` |
| `InstantDamage` / `InstantHeal` | `target` / `power`（`weak` / `normal` / `strong` / `very_strong` / `extreme`） |
| `TextStatusEffect` | 名前付きの状態異常。`duration` 3〜5・`intensity` 1〜5・`effects_per_turn`（毎ターンの damage / heal） |
| `RemoveTextStatusEffect` | 名前で指定した状態異常の解除 |
| `AttributeEffect` | `enhancement` / `reduction` × 6能力値（str/dex/con/wis/int/cha）× `power` の5段階 |

system プロンプトは、審判の役割を「TRPG の戦闘のダメージ計算を中立の立場で管理する役」と指定する。
user プロンプトには、プレイヤー（HP・profile・traits・武器・防具）・パーティ・敵・戦闘ログが含まれる。
自由入力の文は引数 `command` で渡され、`output_data` の記録には残らない。

### 対象の選び方

攻撃は、`skill_effects[].targets` に書かれた名前のキャラクターに命中する。
対象の候補には、行動する側のキャラクターの名前も含まれる。
敵の候補は `current_enemy_dict` のキー（連番付き）で、プロンプトの敵の欄にある `名前` には連番が付かない。

審判が、行動の向きと合わない対象を返すことがある（VERIFICATION.md [§3.127](../verification/3.127.md)）。

| 行動 | 記録の件数 | 対象が誤っていた件数 |
| --- | --- | --- |
| 主人公の通常攻撃 | 1250 | 12（仲間か主人公自身が対象） |
| 仲間の通常攻撃 | 184 | 8 |
| 敵の通常攻撃 | 937 | 29（敵側が対象） |
| 主人公のスキル | 106 | 1 |
| 仲間のスキル | 498 | 2 |

スキルは、効果ごとに正しい対象の種類（`target_type`）を持つ。
値は `single_enemy` / `all_enemies` / `self` / `all_allies`。
味方側の行動の誤った対象は `319_` が修正する。

## 2.10.2 語彙から数値への変換

```text
convert_llm_output_to_instruction_dict     審判の戻り値を、入れ子の無い辞書に変換する
calculate_battle_effect(battle_action)     素点を計算する。HP と状態異常は変更しない
resolve_battle_effect                      素点から防御を引き、HP に反映する
  resolve_allies                           味方が受ける: get_instant_damage(素点, 防具の防御力)
  resolve_opponents                        敵が受ける:   get_instant_damage(素点, get_npc_defense())
```

変換後の `battle_action` のキーは次の8つ。
`actor` / `narration` / `vfx` / `instant_damage` / `instant_heal` / `text_status` / `escape_from_battle` / `other_action`。

`instant_damage` の要素1件は `{target, category(physical|magical), power, multiplier}`。
`multiplier` は審判の `modifications` を倍率に変換した値で、0.67 / 1 / 1.5 などを観測している。

### 防御（`get_instant_damage(attack, defense)`）

| | defense ≤ attack/2 | それより大きい防御 |
| --- | --- | --- |
| ダメージ | attack − defense | 緩やかな曲線で 1 まで下がる。attack = defense で約 0.29 × attack |

防御に使う値は、プレイヤーが防具の`防御力`、敵が `get_npc_defense()`（§2.10.4）。
測定点ごとの値は VERIFICATION_LOG.md [§2.68](../verification/2.68.md)。

減算式なので、素点・防御・HP の桁が釣り合っていないと、一撃で倒れるか、ほとんどダメージが通らないかになる。

| レベル60・武器500・防具500 の例 | 素点 | 防御 | ダメージ |
| --- | --- | --- | --- |
| 主人公 → 敵（HP 428〜788） | 816〜1105 | 約 100 | 701〜1002（一撃） |
| 敵の `weak` → 主人公 | 163 | 500 | 1 |
| ボスの `extreme` → 主人公 | 850〜1027 | 500 | 389〜527 |

### 数値に反映されないもの

| 項目 | 実際の動作 |
| --- | --- |
| `modifications`（`multiplier`） | 素点にも、その後の計算にも乗算されない |
| `AttributeEffect` | 変換時に破棄される |
| スキルの強化・弱体（`type` が `buff` / `debuff`） | 変換後の辞書に対応する項目が無い。`ability_scores` は変化しない |
| `text_status` | `Character.status` に `{status_name, description, duration}` が追加されるだけ。`intensity` と `effects_per_turn` は変換時に失われる |
| 自由入力の防御の姿勢 | 描写は防御になるが、効果の項目は空（観測1件） |
| 同じ対象への2件の `instant_damage` | 後の1件の素点で上書きされる |

これらは `319_` が数値に反映する。

## 2.10.3 審判が実際に出したもの

`output_data` にある審判の記録 2,869 件を集計した分布（集計の手順は VERIFICATION_LOG.md [§2.85](../verification/2.85.md)）。
複数の世界・主人公の記録を含み、条件を揃えた比較ではない。

### 強度（`instant_damage` の `power`、878件）

| 行動の種類 | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| 全体 | 12.2% | 37.8% | 30.2% | 16.5% | 3.3% |
| 通常攻撃 | 6.9% | 60.6% | 21.2% | 9.4% | 1.9% |
| 自由入力 | 3.6% | 22.4% | 47.7% | 21.5% | 4.8% |
| スキル | 28.6% | 54.3% | 2.9% | 14.3% | 0% |
| 敵と同行者 | 39.7% | 12.3% | 19.9% | 24.0% | 4.1% |

- 自由入力の強度は通常攻撃より高い（`strong` 以上が 74% 対 32%）
- 1行動あたりの `instant_damage` の件数は、0件が 2006 行動、1件が 848 行動、2件が 15 行動
- 審判は、攻撃する側の意気込みの描写ではなく、攻撃の結果（対象がどうなったか）の描写に合わせて強度を選ぶ（VERIFICATION.md [§3.171](../verification/3.171.md)）

### 修正（`PowerModification`、690件）

全行動の 23.7% に付く。
平均の強度は、`weak` を 0、`extreme` を 4 とした値。

| 修正 | 件数 | 修正が付いた行動の平均の強度 |
| --- | --- | --- |
| `power_increase` large | 82 | 2.38 |
| `power_increase` medium | 356 | 1.45 |
| `power_increase` small | 143 | 1.00 |
| `power_decrease` medium | 41 | 0.60 |
| `power_decrease` small | 41 | 0.31 |
| 修正なし | | 1.75 |

審判は、低めの強度に増加の修正を付けて、強度の段階の中間を表す。
強度と修正は独立ではなく、修正なしより平均の強度が高いのは `power_increase` の large だけ。
スキーマに無い修正（`hit_location_specification`・`duration_change`）も返る。

### 追加の効果

| 種類 | 件数 | 内容 |
| --- | --- | --- |
| `TextStatusEffect` | 205 | 毒・拘束・怯え・体勢崩壊・足止めなど。`intensity` は 1 が 130 件、`duration` はほぼ 3 |
| `AttributeEffect` | 40 | 器用の低下が 15 件で最多。次が筋力の増減 |
| `InstantHeal` | 14 | |
| `escape_from_battle` | 0 | 審判が返した記録は無い |

## 2.10.4 戦闘の値の式

敵・仲間・プレイヤーの HP・攻撃・防御は、同じ式で計算される。

```text
m = (レベル + 5) ÷ 5                     レベル係数（Lv21 で 5.2、Lv47 で 10.4、Lv60 で 13）

max_hp            = 耐久 × 4 × m
attack_power      = 筋力 × m
magic_power       = 知力 × m
get_npc_defense() = 6能力値の平均 × m     = get_attribute_average() × m
```

- 能力値はレベルでは上がらない（[§2.17](growth.md#217-経験値レベル訓練)）。レベルが影響するのはレベル係数 m だけ
- `attack_power` は元の能力値（`original_ability_scores`）から作られた値のまま残り、怪我で `ability_scores` が下がっても変わらない。`get_npc_defense()` は呼ぶたびに今の `ability_scores` から計算する
- `Character.defense` は、観測した全員が 0。防御の計算には使われない

### 素点（`calculate_battle_effect`）

```text
NPC（敵・仲間）の物理   2 × attack_power × k
NPC（敵・仲間）の魔法   2 × magic_power × k
プレイヤーの物理        2 × √(attack_power × 武器の攻撃力) × k   （get_base_damage_value）
プレイヤーの魔法        2 × √(magic_power × 武器の攻撃力) × k
```

| 強度（`power`） | weak | normal | strong | very_strong | extreme |
| --- | --- | --- | --- | --- | --- |
| 係数 k | 1.0 | 1.2 | 1.5 | 約 1.95 | 約 2.45 |

- 素点には ±5% ほどの乱数が掛かる（測定方法は VERIFICATION.md [§3.171](../verification/3.171.md)）
- NPC の素点の計算は武器を参照しない。公式の回答でも仕様とされている
- `get_base_damage_value` は `statistics.geometric_mean` を使う。引数のどちらかが 0 だと `StatisticsError` になる
- `calculate_battle_effect` の戻り値は8要素の並びで、ダメージは1つ目の要素に `{対象の名前: 素点}` の形で入る。残りの要素は未確認

### 敵の能力値

敵の種別ごとの基準点を、アーキタイプ（`archetype`）に従って6能力値に配分する。

```text
get_enemy_attributes_base_point(種別, 難易度)     -> 基準点
get_character_attributes(基準点, アーキタイプ)    -> 6能力値
```

| 種別 | 基準点（難易度 20） | 基準点（難易度 46） | 観測したアーキタイプ |
| --- | --- | --- | --- |
| `normal`（雑魚） | 11.37 | 12.34 | `balanced` |
| `miniboss`（中ボス） | 13.37 | 14.50 | `tank` / `striker` |
| `boss`（ボス） | 16.52 | 17.92 | `striker` / `juggernaut` |

- 敵のレベルは難易度 + 1
- 基準点は、難易度が上がってもほとんど増えない。高い難易度の敵が強いのは、主にレベル係数が大きいため
- `tank` は耐久が突出し、`juggernaut` は筋力と耐久が高い。同じレベルでも、種別とアーキタイプの違いで HP は約 1.9 倍、素点は約 2.3 倍の差が出る
- NPC の生成では、`get_npc_attributes(値)` が基準点を返す

### スキルの使用回数

`Character.skills` は `{名前: {..., "current_uses": 残り, "max_uses": 上限}}`。
「逃げる」は `-1 / -1` で、上限が無い。

| 対象 | 使い切った後の動作 | 回復 |
| --- | --- | --- |
| プレイヤー | 未確認 | 依頼の終了から宿の休養までの間に戻る（どの時点かは未確認） |
| 仲間と敵 | 使用は止まらず、残り回数が負の値になる。審判に渡すスキルの一覧にも `uses_left: -23` のように含まれ、選ばれ続ける | 仲間の残り回数は、依頼が終了しても宿で休養しても戻らない |

通常攻撃（`16 / 16`）の残り回数は、NPC では減らない。
`137_` は、使い切ったスキルを審判に渡す一覧から除外し、仲間の残り回数を休養で戻す。

## 2.10.5 攻撃の演出と効果音

攻撃の演出は、`resolve_battle_effect` が `battle_action["vfx"]` を参照して選ぶ。

| vfx | 画像のフォルダ（`Assets/effects/` の下） |
|---|---|
| slash | `battle_dark_/slash1` |
| blow | `blow` |
| fire / fire_aoe | `battle_dark_/fire2` / `battle_dark_/fire_aoe3` |
| ice / ice_aoe | `battle_dark_/mix_ice_earth1` / `battle_dark_/ice_aoe1` |
| thunder / thunder_aoe | `Thunder_480p` / `Thunder_aoe` |
| earth | `battle_dark_/earth3` |
| water | `485.png_(64x64)` |

審判の返却型の `vfx` は、`blow` と `water` を除く8つの値の `Literal`。
この2つは再生の処理だけが実装されていて、MOD なしのゲームでは再生されない。
審判が選ぶ値は、記録の 87% が slash。

### 画像

| 範囲 | 経路 |
| --- | --- |
| 1体 | `InstantaleApp.effect(src, width=192, height=192, pos_hint={敵の位置})` → `InstanTaleHUD.start_effect` |
| 全体 | `InstantaleApp.window_effect` → `InstanTaleHUD.start_window_effect`。1行動に1回。画面の切り替えの演出も同じ関数を使う |

- フォルダ内のフレーム画像を、ファイル名の順に約 0.07 秒ずつ表示する。拡大は最近傍補間（`NearestNeighborImage`）
- フォルダを絶対パスで指定しても再生できる
- ダメージの無い行動と、敵が味方を攻撃する行動では、画像は表示されない
- 全体の画像は、再生が終わっても最後のフレームが画面に残る。MOD の画像を使う場合は、最後に透明なフレームを入れる

### 効果音

`SoundManager.play_sound(app, 名前)` で再生する。
名前は `クリック`・`ダメージ1`〜`ダメージ3`・`斬撃`・`打撃`・`接敵（通常）` など。
炎・雷・氷は `炎（小）`・`炎（大）` のように、大きさの違う2つずつがある。
ほかに、ボスとの接敵用と取引開始用がある。
画像の表示も音の再生も Kivy の `Clock` に登録され、行動の約 0.4 秒後に実行される（[§2.11](bgm.md)）。

### `vfx` の選択肢の追加

自由入力の審判（`referee_player_any_input_new_new`）は、LLM の応答を、送信時の返却型とは別に関数内で定義された `FormattedStructure` で検証し直す。
送信関数に渡す返却型だけを拡張すると、追加した値が `FormattedStructure` で `ValidationError` になり、手番を処理するスレッドが終了する。
`FormattedStructure` は関数内のローカルクラスなので、モジュールの属性を差し替えても置き換わらない。
実装例は `342_`（VERIFICATION.md [§3.111](../verification/3.111.md)）。
