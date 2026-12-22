# 2.11 BGM と効果音

## 要点

- 再生中の曲への参照は `app.music` だけ。この参照を失うと、その曲を停止できなくなる
- 効果音は、呼び出した関数の実行中には再生されず、少し後にメインスレッドで再生される
- エリアの曲はエリアの生成時に決まり、セーブデータに保存される
- 戦闘の曲は1曲に固定されている。戦闘の種類は、曲の再生時点のフラグで判別する
- 闘技場の相手の強さは、そのエリアの依頼の難易度と勝利回数で決まる

## 曲の再生と停止

`SoundManager` のメソッド:

| 関数 | 動作 |
| --- | --- |
| `play_music_from_src(app, src)` | `app.music` を新しい曲に差し替えて再生する。絶対パスも使える |
| `stop_music(app)` | `app.music` の曲を停止する |
| `apply_music_volume(app)` | `app.music` を差し替えない。main_023 で追加された |
| `play_sound(app, 名前)` / `play_sound_from_src(app, パス)` / `stop_sound` | 効果音の再生と停止（下の「効果音」） |

- チャンネルは8本。停止できない曲で埋まると、効果音も再生されなくなる
- `BattleEndInFreeAction` の後に元の曲へ戻す呼び出しでは、引数 `app` に `app` 以外のオブジェクトが渡されることがある。フックでは、受け取った値が app かどうかを確認する
- 停止できなくなった曲は、`app.music` に代入し直すと、再生を途切れさせずにゲームの `stop_music` で停止できる状態に戻る

再生中の音は、自分で記録せず pygame から取得する。
`Sound.get_num_channels()` と `pygame.mixer.Channel(i)` で分かる。
曲は再生のたびに `Sound(パス)` で生成される。
`SoundManager.sounds`（起動時に読み込む15種）と `play_sound*` の音を除いて残ったループ再生の音が、曲にあたる。

## 効果音

| 関数 | 渡す値 |
| --- | --- |
| `play_sound(app, 名前)` | `SoundManager.sounds` のキー。戦闘の `斬撃`・`ダメージ1` など（[§2.10.5](battle.md#2105-攻撃の演出と効果音)） |
| `play_sound_from_src(app, パス)` | 画面操作の効果音のファイル |

`Assets/sounds/sounds/ui/` の下の主なファイル:

| 再生される操作 | ファイル |
| --- | --- |
| 装備する・外す | `常時/装備する.wav`・`常時/装備を外す.wav`。`ItemEquipManager.equip_item` / `ItemUnequipManager.unequip_item` の呼び出し1回ごとに1回 |
| 所持品の画面を開く | `常時/アイコン_鞄.wav` |
| 屋外から屋内へ移動する | `拠点/移動(屋外-屋内).wav` |
| 雑魚との戦闘を開始する | `クエスト/戦闘開始(雑魚).wav` |

どちらの関数も、`Clock` に登録されたコールバックからメインスレッドで呼ばれる。
戦闘中の行動はワーカースレッドで処理されるので、その効果音は数百ミリ秒遅れて再生される。
このため、「ある関数の実行中だけ音を止める」ラッパーでは止められない。
効果音を再生させないには、効果音の原因になる処理を呼ばない。

## エリアBGM

曲のパスはエリアの生成時に決まり、セーブデータに書き込まれる。

```python
areas["7"]["bgm"] = "Assets/sounds/musics/town/solemn/Ambient 7 Loop.mp3"
```

`musics/` の下は、`town|village|city|dungeons|battle` ／ 雰囲気（`calm`・`eerie`・`majestic` など）の2階層。

曲を選び直す MOD の制約:

- フォルダは `area["size"]` から決める。保存済みのパスから決めると、誤ったフォルダの曲が設定されたエリアが修正されない
- エリアの値は `dungeon`（単数形）、フォルダ名は `dungeons`（複数形）
- `musics/` 直下の曲が設定されたエリアは、意図した指定とみなして変更しない
- どの処理で `bgm` が決まるかは特定できていない。何回実行しても結果が同じになる実装にして、候補をすべてフックする（VERIFICATION.md [§3.4](../verification/3.4.md)）
- 乱数は、MOD 専用の `random.Random` のインスタンスから生成する。グローバルの乱数を使うと、ゲームの乱数列が変わる

ゲームがエリアの曲を再生するのは、ロードの直後・タイトル画面から入ったとき・エリアの移動・戦闘の終了・依頼の開始と終了。
施設に出入りしても再生し直さない（VERIFICATION.md [§3.171](../verification/3.171.md)）。

## 戦闘BGM

戦闘の曲は `Assets/sounds/musics/battle/1. Echoes of Valhalla.mp3` に固定されている。
ゲームは `Clock` のコールバックで、`play_music_from_src` にこのパスを渡す。

| 戦闘の種類 | 曲の再生時点のフラグ | `BattleStartManager(app, enemy_type, ...)` の `enemy_type` |
|---|---|---|
| 通常（依頼中の遭遇） | `in_battle=1` | `'in_quest'` |
| ボス（`QuestEncounterFinalBoss`） | `in_battle=1 in_boss_battle=1` | `'in_quest'`（通常と同じ） |
| 闘技場（`ColosseumMatchStart`） | `in_battle=1 in_colosseum_battle=1` | `'colosseum'` |
| 衛兵 | `in_battle=1` | `'guard'`（[§2.20](crime.md)） |

`106_` は、パスに `/musics/battle/` を含む曲を戦闘の曲と判定する。
ゲームのフォルダの外に置いた曲も、この名前のフォルダに入っていれば戦闘の曲と判定される。

## 闘技場

相手は `scripts.llm.llm_manager:colosseum_enemy_generator(location, area, world, npc_difficulty_level)` が生成する。
施設の `config` に、`current_phase` と `enemy_data`（相手の生データ）が蓄積される。
`enemy_data` のキーは、セーブから読み込んだものが文字列（`"0"`・`"2"`）、読み込み後の試合で追加されたものが整数（`0`・`2`）で、次に読み込むまで両方の型が混在する。

プロンプトに含まれるのは、世界観・エリアの名前と概要・施設の名前と概要・強さのランクの4つだけ。
過去の相手は含まれない。

| 現象 | 原因 | 対処 |
| --- | --- | --- |
| 同じ施設で同じキャラクターばかり生成される | 過去の相手がプロンプトに含まれない | 過去の相手の名前を概要に追加する（実装例は `331_`） |
| 相手に主人公の名前が付く | エリアの概要に主人公の名前がある | `334_` |
| 主人公の攻撃が主人公自身にも命中する | 相手と主人公が同じ名前で、攻撃対象が名前で検索される | 同上（VERIFICATION.md [§3.126](../verification/3.126.md)） |

### 相手のランク

```text
rank(n) = round(D * (9 + 4n) / 18)     D = そのエリアの依頼の難易度、n = current_phase / 2
```

- `D` は、`get_quest_difficulties(area, world)` が返す一覧の平均を四捨五入した値（店の品揃えと同じ。[§2.13.1.1](shops.md#21311-品揃えの段階はエリアの依頼の難易度で決まる)）
- 初戦のランクは `D` の半分で、1試合ごとに `D` の 2/9 ずつ増える。上限は無い
- プレイヤーのレベルには依存しない
- プロンプトは、ランク1を雑魚、70 を「歴史に名を残す勇者や魔王」と説明している

| `D` | ランク（1試合目から） |
| --- | --- |
| 32 | 16 / 23 / 30 / 37 |
| 60 | 30 / 43 / 57 / 70 / 83 / 97 |
| 69 | 34 / 50 |

ゲームは、決めたランクを3か所で別々に使う。
強さを変更するには、3か所すべてを同じ値にする。
プロンプトの値だけを変更しても、相手は弱くならない。

| 用途 | 対象 |
|---|---|
| プロンプトに含める | `colosseum_enemy_generator` の第4引数 |
| 施設のデータに書き込む | `config.enemy_data.<phase>.data.rank` |
| 相手の能力の数値を計算する | `scripts.functions:get_enemy_exp_lvl` / `get_enemy_attributes_base_point` の第2引数（[§2.20](crime.md)） |

敵のレベルはランク + 1。
HP は同じランクでもばらつく（ランク44 で 440 と 640）。

### 試合の終了

| 終わり方 | 呼ばれる処理 | `current_phase` |
| --- | --- | --- |
| 勝利 | `BattleEndInColosseum.execute` → `end_phase` → `colosseum_battle_summarizer` | +2 |
| 逃走 | `BattleEndManager.end_phase` | 変わらない。次に申し込むと、同じランクの相手が生成し直される |
| 敗北 | `check_character_death` → `GameOverManager` | ゲームオーバー |

- 勝利の要約は、`output_data` に `guard_battle_summarizer` の名前で記録される
- 手配度（`lawfulness`）は、勝利で 5 上がり、逃走で 10 下がる（[§2.20](crime.md)）

### 報酬

報酬は勝利した場合だけで、`end_phase` の中で所持金に加算される。
参加費は無く、額に乱数は使われない。

| `D` | ランク → 額（1試合目から） |
|---|---|
| 32 | 16 → 133 / 23 → 154 / 30 → 177 / 37 → 244 |
| 60・61 | 30 → 173 / 43 → 282・44 → 288 / 58 → 359 / 71 → 426 / 85 → 452 / 97 → 454 |
| 69 | 34 → 211 / 50 → 317 / 65 → 393 / 80 → 450 / 96 → 452 / 111 → 454 |

- 額の計算式は未確認。ランク70 を超えると、増加が小さくなる
- 同じランク30 でも、`D` によって額が異なる（173 と 177）
- 施設に書き込まれた `data.rank` を下げても、額は下げる前のランクに基づく。額を変更するには、額に倍率を掛ける（実装例は `334_`）
