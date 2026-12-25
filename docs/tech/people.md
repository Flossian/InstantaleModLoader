# 人物の休養・仲間との関係・対決

世界に居るキャラクターを敵として登場させる MOD と、仲間の気持ちを扱う MOD が使う連携 API。

| 目的 | 連携 API | 節 |
|---|---|---|
| キャラクターを一定の日数だけ登場させない | `absences` | §3.3.48 |
| 仲間が主人公の罪をどう受け止めたか、決別したかを記録する・参照する | `bonds` | §3.3.49 |
| キャラクターが主人公を呼び止めてから戦闘が終わるまでを進行する | `showdown` | §3.3.50 |

どの API も `apply()` の中で `install(ctx, write)` を呼んでから使う。
記録は `state/` に、世界と主人公の組ごとに保存する。

前のセーブデータを読み込むと、そのセーブデータの日付より後の記録は無かったことになる（`crimes` も同じ）。
休み・決別・受け止め方・とどめを刺さずに去った記録・進行中の対決が対象。
記録のファイルを書き換えるのは次にゲームの保存が成功したときなので、保存せずに元のセーブデータを読み直せば記録も元に戻る。
同じ日の中で戻した分は区別しない。

## 3.3.48 一定の日数だけ登場させない（`absences`）

負かしたキャラクターを死亡させずに休ませ、日数が過ぎたら元の生活に戻す。

```python
absences.rest(app, npc_id, days, why="injury", by=OWNER)   # 戻る日 / None（同行者は休ませない）
absences.is_away(app, npc_id)                              # キャラクターを選ぶ MOD は、真なら選ばない
absences.days_left(app, npc_id) / absences.away_ids(app) / absences.end(app, npc_id)
```

- 「会話する」の相手の一覧とギルドの冒険者の一覧からは、この API が除外する。抽選でキャラクターを選ぶ MOD は `is_away` を自分で確認する
- 日が来れば何もしなくても戻る。休んでいる間にさらに短い休みを指定しても、短くはならない
- 休ませるときに体力を最大まで戻す
- `config['is_dead']` では隠さない。そのキャラクターを管理する MOD が死亡とみなし、別のキャラクターを選び直すため
- `Area.adventurer_npcs` からも外さない。ゲームが世界とセーブで辞書を共有しているため、次の主人公の世界まで変わることがある

## 3.3.49 仲間の気持ちと決別（`bonds`）

```python
bonds.unspoken(app, npc_id, min_days)              # まだ話していない罪 {"stage", "rows"} / None
bonds.set_view(app, npc_id, stage, view, words)    # view は bonds.ACCEPT（納得）/ bonds.RESENT（不服）
bonds.resented(app, npc_id)                        # 不服のままの、いちばん重い罪の段階 / None
bonds.exempt(owner, ctx, fn)                       # fn(app, npc_id) が真なら、不服も離脱も無い
bonds.declare_topic(owner, ctx, fn)                # 罪のほかに仲間が打ち明ける話題
bonds.leave(app, npc_id, why, words, attacked=False)   # 決別を記録する。噂になった罪の行を返す
bonds.part_company(app, npc_id)                    # パーティから外し、施設に配置する
bonds.parting(app, npc_id)                         # 決別の記録 / None
bonds.former(app)                                  # 以前に同行し、いまは同行していないキャラクターの id
bonds.spare(app, npc_id) / bonds.spared(app, npc_id)   # とどめを刺さずに去った記録（1人に1回）
```

- 段階は `crimes` の段階（[§3.3.47](crime.md#3347-主人公が犯した罪の記録crimes)）。`PETTY` は対象にしない
- 重い段階で納得していれば、軽い段階も納得済みとして扱う。まだ話していない罪は、不服に数えない
- `leave` は、そのキャラクターだけが知っている罪を噂に変え、`rumors` へ送信する
- `leave` はパーティから外さない。会話の中で離れると告げた場合は、ゲームが返事の処理の中で先にパーティから外すので、`part_company` の戻り値で判定する

### もう一度雇うときの返事

決別したキャラクターを雇うことは禁止しない。
会話のプロンプトに決別の記録を追加し、応じるかどうかを LLM に決めさせる。

- 対象は「雇いたい」への返事と、家族の「パーティに入れる」
- 断られた後、何も変わっていなければ、リクエストを送信せずに同じ返事を表示する
- 変わったとみなすのは、新しい罪、償い、好感度の10ごとの段階、90日の経過
- もう一度同行すると、決別の記録は消え、不服だった罪とほかの話題も納得済みになる

検査は `test_crimes_bonds.py`。

## 3.3.50 対決の進行（`showdown`）

「呼び止める → 選択肢 → 会話を終える → 戦闘 → 決着」を進行する。
MOD は、誰が、なぜ来て、どう終わるかだけを `Story` のサブクラスで定義する。

```python
showdown.provide(owner, ctx, story)                              # Story のインスタンスを登録する
showdown.launch(app, owner, npc_id, data, appear="", priority=20, cancel_if=None)   # 手が空いたら呼び止める。待機に入れたら True
showdown.engaged(app)                                            # 対決が進行中、または待機中か
showdown.active(app)                                             # 進行中の対決 / None
showdown.run(app, label, fn, then=None)                          # LLM を待つ処理 fn を待機表示つきで実行する
showdown.later(app, label, fn, then=None)                        # 手が空いてから run する
showdown.candidates(app, gap=10)                                 # 雇われうる冒険者 [{"id", "former", "level"}]。主人公の家族は含まない
showdown.block(owner, ctx, fn)                                   # fn(app) が返す id を候補から外す
showdown.declare_mode(owner, ctx, fn)                            # 仲間の反応をどこまで許すか "off" / "leave" / "turn"
showdown.close(app, then=None, end_text=None, moves_on=False)    # 戦わずに会話を閉じてから then(app) を呼ぶ
showdown.strength_of(app, npc_id)                                # いまの強さ {"level", "scores"} / None
showdown.match_strength(app, npc_id, share=1.0, start=None)      # 主人公の強さに近づける。(前の Lv, 後の Lv) / None
```

| `Story` のメソッド | 内容 |
|---|---|
| `opening` / `note` / `situation` / `reason` | 第一声・会話・仲間の反応・戦闘の要約のプロンプトに入れる文 |
| `started` | 会話が始まった。現れた日などはここで記録する |
| `options` | 選択肢 `[(文言, fn(app, row))]`。戦う選択肢は `showdown.fight` |
| `scale` | 相手の体力と一撃の倍率（%） |
| `won` / `escaped` | 主人公が勝った・逃げた。`escaped` は、相手を倒した後に、相手の側に付いた仲間に負けて生き延びたときも呼ばれる |
| `lost` | 主人公が相手に負けた。`None` ならゲームオーバー、`{"text", "then"}` なら生き延びる |
| `slays` | 真なら、主人公が勝つと相手は死亡する（休ませない）。相手の側に付いた仲間は対象にならない |
| `spares` | 負けても生き延びるか。戦闘中の地の文に「死亡」と書かせないために使う |

雇われて来るキャラクターには `showdown.Challenger` を使う。
以前の仲間に思いとどまらせる・雇い賃より高く払う選択肢と、1人につき1回だけとどめを刺さずに去る処理を含む。

### 進行の規則

- 相手のレベルと能力値は、戦う前に主人公と同じ水準まで上げる（`match_strength`。下げない）。能力値の比率は変えない
- 少しずつ成長させるときは、開始時の `strength_of` を保存して `start` に渡し、`share` を開始時からの割合にする。いまの値から毎回計算すると、能力値の伸びが丸めで消える
- 戦闘は `BattleStartManager(app, "specific", [id, …])`。ゲームは衛兵との戦闘として扱い、手配度を下げるので、戦う前の値に戻す
- 負かした相手は死亡させず、`absences` で `rest_days` 日休ませる。`Story.slays` が真の対決だけは死亡させる
- 相手を倒した後で、相手の側に付いた仲間に負けたときは、`lost` を呼ばない。`spares` が真なら主人公は生き延びて `escaped` が呼ばれ、偽ならゲームオーバーになる。相手は勝ったときと同じく休む
- 会話中の自由入力で相手に攻撃した場合は、ゲームの判定の応答から戦闘を取り除き、会話が閉じた後に `showdown.fight` と同じ処理で戦闘を始める。ゲームに戦闘を任せたときの動作は GAME.md [§2.26](../game/conversation.md#226-依頼の外の判定マスターai-の-roll_the_dice)
- 会話の間に相手がパーティに入っていれば、戦う前にパーティから外す。攻撃と同じ応答にある相手の加入も取り除く。ほかのキャラクターの加入は残す
- 居合わせた別のキャラクターへの攻撃には関与しない
- 支払いや約束の記録のように取り消せない処理は、`close` の `then` で行う。会話を閉じられなかったときは、選択肢の画面に戻る
- `launch` が True を返しても、待機中に取り消されることがある（依頼に出た、`cancel_if` が理由を返した、別のセーブデータを読み込んだなど）
- 相手を選ぶ前に `engaged` を確認し、真ならその回は見送る。`launch` の False は、そのキャラクターでは開始できない場合も含む
- 処理の後に裁判などの次の場面へ進めるときは、開始する処理を `then` に渡す。`fn` の中で開始すると、元の選択肢を押せる状態に戻る
- 進行中の対決は `state/showdowns/<世界>×<主人公>.json` に保存する。会話や戦闘の途中でゲームを終了しても続きから進む
- 保存されるのは戦闘が終わるまで。負けた後に `lost` の `then` が行う処理（台詞や裁判）の途中でゲームを終了すると、続きは行われない。再開すると、裁判のように既に始まっていた処理をもう一度行うことがあるため

### 仲間の反応

選択肢を表示する前に、1回のリクエストで同行者全員の行動を決める。

| 仲間 | 選べる行動 |
|---|---|
| 納得している、まだ話していない、`bonds.exempt` の対象 | 共に戦う |
| `SABOTAGE` までの罪に不服、その場で初めて罪を知った | 共に戦う・離れる |
| `ROBBERY` 以上の罪に不服 | 共に戦う・離れる・相手の側に付く（1人まで） |

- 応答が無い、または読み取れないときは、共に戦う
- 離れる・相手の側に付く処理は、会話を終えた後に行う
- 戦わずに終わったときは、相手の側に付くと決めていた仲間も、離れた仲間として記録する
- 勢力の刺客のように、`Story.allowed` で行動を追加できる

検査は `test_showdown.py`。
