# 手配・衛兵・拘束・噂

犯罪に関わる MOD が、互いを直接参照せずに値とイベントを受け渡すための連携 API。

| 目的 | 連携 API | 節 |
|---|---|---|
| 手配の重さを計算する、全域手配の基準値・追手の戦闘の終了・店の値段の変動率を受け渡す | `wanted` | §3.3.9 |
| 強さを指定して衛兵の戦闘を開始する | `guards` | §3.3.10 |
| 主人公が牢に拘束されているかを判定する | `confinement` | §3.3.13 |
| 証拠の無い行いの噂を送信する・受信する | `rumors` | §3.3.45 |
| 主人公が犯した罪を記録する・参照する | `crimes` | §3.3.47 |

どの API も `apply()` の中で登録し、登録は登録元（`owner`）ごとに1つ。
`ctx` の世代が終了した登録は対象にしない。
登録した関数が例外を送出したら、登録が無いものとして扱う。

## 3.3.9 手配の重さと追手（`wanted`）

### 重さ

重さは、手配度が 0 を下回っている分の大きさを表す数値。
手配されていないエリアでは 0。

| 関数 | 戻り値 |
|---|---|
| `wanted.weight_of(手配度)` | 1つのエリアの重さ |
| `wanted.total_of({エリア: 手配度})` | 重さの合計 |
| `wanted.total_weight(character)` | そのキャラクターの、すべてのエリアの重さの合計 |

### 全域手配の基準値

重さの合計が基準値以上になると、手配されていないエリアでも追手が現れる。
手配度を時間の経過で回復させる MOD は、回復によって重さの合計が基準値を下回らないように、この値を参照する。

```python
wanted.declare_hunted(owner, ctx, fn)       # 基準値を提供する側。fn(app) -> 重さの合計の基準値 / None（現在、全域手配は無効）
line, by = wanted.hunted_line(app)          # 参照側。基準値が無ければ (None, None)
```

- 複数の登録があれば、最小の値を使う
- 基準値が無いときは、全域手配の仕組みが無いものとして扱う
- 追手が現れない設定なら、基準値を提供する側は `None` を返す

### 追手の戦闘の終了

```python
wanted.on_hunt_end(owner, ctx, fn)          # 通知を受け取る側。fn(app, hunt)
wanted.hunt_ended(app, hunt)                # 追手の戦闘を開始した側。BattleEndManager.end_phase の後に呼ぶ
```

`hunt` は `{"by", "outcome", "difficulty", "here", "total"}`。
`outcome` には `BattleEndManager` の `end_type`（`'won'` / `'escaped'`）を渡す。

`hunt_ended` を呼ぶのは、追手の戦闘を開始した MOD だけ。
追手の戦闘はゲームの衛兵と同じ戦闘を使うので、ほかの MOD は戦闘のデータから追手の戦闘かどうかを判定できない。
開始した MOD は、自分が構築したマネージャの `start_battle` でフラグを `True` にし、戦闘の終了時に1回だけ通知する。
別の戦闘が始まったら、フラグを `False` に戻す。

### 店の値段の変動率

手配中のエリアで店の値段を変える大きさ（変動率）と、上げるか下げるか（方向）を、別々の MOD が決められる。

```python
wanted.declare_shop_pressure(owner, ctx, fn) # 変動率を提供する側。fn(app) -> 現在のエリアの変動率（0〜1）/ None
taker = wanted.shop_pressure_taker()        # 変動率を提供する側が確認する。値段への適用を引き受けた登録元 / None

wanted.take_shop_pressure(owner, ctx)       # 方向を決めて値段に適用する側
rate, by = wanted.shop_pressure(app)        # 変動率を取得する。無ければ (0.0, None)
```

- 適用を引き受けた MOD がある間、変動率を提供する側は値段を変更せず、メッセージも表示しない。引き受けた MOD が無ければ、自分の規則で値段に適用する
- 変動率の登録が複数あれば、最大の値を使う
- 適用を引き受ける MOD が複数あれば、名前順で先頭の MOD を使う

検査は `test_wanted.py`。

## 3.3.10 衛兵の戦闘を開始する（`guards`）

ゲームの衛兵の戦闘を、強さだけを指定して開始する。

```python
guards.install(ctx)                      # apply() の中で呼ぶ。複数の MOD が呼んでもフックは1回だけ
phase = guards.build(app, difficulty)    # 戦闘のマネージャを返す。difficulty が None なら強さを変更しない。構築できなければ None を返す
screen.start_phase(app, phase, "衛兵")   # 戦闘は MOD が開始する
guards.arm(phase, difficulty)            # 構築の後に強さを変更する。None で指定を解除する
```

敵の名前と、戦闘を開始する時点は MOD が決める。

| 設計 | 理由 |
|---|---|
| `create_guard_enemies` から呼ばれる2つの関数（GAME.md [§2.20](../game/crime.md)）には、ローダがそれぞれ1つだけフックを付ける | MOD ごとにフックすると、どの MOD が指定した強さが適用されるかが、ラッパーの重なる順で決まってしまう |
| 難易度を差し替えるのは、`guards` で強さを指定したマネージャの `start_battle` の実行中だけ。終了したら指定を解除する | ゲーム自身が開始した衛兵の戦闘の強さを変えない |
| 難易度の引数は、キーワード引数 `difficulty` があればそれを使う。位置引数では、数値が1つならそれ、複数なら5番目を使い、見つからなければ差し替えずにゲームの関数を呼ぶ | ゲームの更新で引数が増減しても、敵の生成が止まらない |

## 3.3.13 拘束中かどうかの判定（`confinement`）

ゲームは服役中も主人公の居場所を変更せず、拘束中を表すフラグも持たない（GAME.md [§2.20](../game/crime.md)）。
主人公を拘束する MOD が、現在拘束中かどうかを返す関数を登録する。

```python
confinement.declare(owner, ctx, fn)   # 拘束する側。fn(app) -> 理由の文字列 / None
why, by = confinement.why(app)        # 参照側。拘束中でなければ (None, None)
```

- 参照側は、拘束中には、居場所や画面が切り替わる選択肢（依頼・移動・雇用など）を追加せず、同様の出来事（追手など）も発生させない。追加すると、主人公が牢から出られてしまう
- 拘束する側は、牢の中の画面のうち、ゲームの服役のボタンが表示されない画面で理由を返す。服役中に1年ごとに表示される画面は、そのボタンの有無で判定できる

## 3.3.45 証拠の無い行いの噂（`rumors`）

手配されなかった犯罪行為を噂として扱い、評判や、勢力からの評価を変化させる。
送信側は受信側の MOD を参照せず、受信側は送信元の MOD によって処理を分けない。

```python
rumors.listen(owner, ctx, heard, preview=None)       # 受信側
heard(app, rumor) -> 受け取ったら真と評価される値
preview(app, rumor) -> [(見出し, 内容, 種別), …] / None（受け取らない）

rumors.spread(app, area_id, weight, what, by)        # 噂を送信する。受け取った登録元のリストを返す
rumors.preview(app, area_id, weight, what, by)       # 送信した場合の結果を表す行 / None（受け取る登録が無い）
```

| `rumor` のキー | 内容 |
|---|---|
| `area` | 噂が広まるエリアの id（文字列） |
| `weight` | 行いの重さ（1 以上の整数）。手配された場合に下がる手配度と同じ尺度 |
| `what` | 行いの名前（名詞）。プロンプトの言語で渡す |
| `by` | 送信元の MOD の名前（ログ用） |

- 噂の影響の大きさは受信側が決める
- `preview` は何度も呼ばれるので、状態を変更しない。受け取るが表示する行が無いときは空のリストを返す
- `preview` の行は画面の言語で返す。種別の値は `board` の `rows`（[§3.3.12](quests.md#3312-掲示板に表示しない依頼と依頼の付加情報board)）と同じ
- エリアが不明な噂と、重さが 1 以上の整数でない噂は、どの受信側にも渡されない

検査は `test_rumors.py`。

## 3.3.47 主人公が犯した罪の記録（`crimes`）

ゲームに残るのはエリアごとの手配度だけで、手配されなかった罪はどこにも残らない。
罪を起こす MOD がここへ記録し、罪によって動作を変える MOD がここから参照する。

```python
crimes.install(ctx, write)                                       # apply() の中
crimes.record(app, what, stage, spread=crimes.SECRET, area=None, target="", seen=None, by=OWNER)
crimes.settle(app, area=None, how="fine")                        # 償ったことにする。変えた件数を返す
crimes.leak(app, npc_id)                                         # そのキャラクターが居合わせた秘密の罪を噂にする
crimes.rows(app) / crimes.known_to(app, npc_id) / crimes.public(app, area=None)
crimes.weight(app, since_id=0)                                   # 知られていて償っていない罪の重さの合計
crimes.rumor_weight(row)                                         # rumors.spread に渡す重さ
crimes.story(app, rows, lang)                                    # プロンプトに入れる文
```

| 段階 | 罪 | 重さ（`weight`） | 噂の重さ（`rumor_weight`） |
|---|---|---|---|
| `PETTY` | 無銭飲食・小さな乱暴など | 1 | 5 |
| `THEFT` | 盗み・密輸・盗掘 | 3 | 10 |
| `SABOTAGE` | 破壊工作・脱獄の手引き | 5 | 20 |
| `ROBBERY` | 強盗 | 8 | 20 |
| `KILLING` | 殺し | 12 | 30 |

`rumors` の重さは手配度の下がり幅と同じ単位なので、`weight` の値は渡さない。

| `spread` | 意味 | 知っているキャラクター |
|---|---|---|
| `FOUND` | 発覚した | 全員 |
| `RUMOR` | 噂になっている | 全員 |
| `SECRET` | 誰にも気づかれていない | `seen` に含まれる、その場に居た仲間 |

- `what` と `target` は、記録する側がプロンプトの言語で渡す
- `known_to`・`public`・`witnessed`・`rows` に `unsettled=True` を渡すと、償っていない罪だけを返す
- 償った罪も記録には残る。`weight` は数えない
- 記録が始まる前の罪は `crimes.import_once(app, owner, build)` で引き継ぐ。セーブデータと `owner` ごとに1回だけ `build` を呼ぶ
- 前のセーブデータを読み込むと、その日付より後の罪・償い・噂は無かったことになる（[people.md](people.md)）。`last_id` は戻らないので、控えた番号より後の罪を数える処理はそのまま使える
- 記録は `state/crimes/<世界>×<主人公>.json`。ゲームの `memory`・`knowledge` には書かない
- 登録ではなく記録なので、書いた MOD を無効にしても残る

検査は `test_crimes_bonds.py`。
