# 依頼

依頼のデータは GAME.md [§2.9](../game/quest.md)、依頼の終了・放棄のイベントは [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)。

`board`・`quest_claims`・`quest_clients`・`quest_bands` の登録には、次の共通の規則がある。

- `apply()` の中で、登録元（`owner`）ごとに1つ登録する。再登録すると置き換わる
- 登録時の `ctx` の世代が終了していれば（`ctx.superseded()`）、その登録は対象にしない
- `fn` が例外を送出したら、何も返さなかったものとして扱う（`errors` に記録する）
- 画面に表示する文は、登録する側が画面の言語に翻訳して渡す

`quest_claims` と `quest_clients` の `fn` の中で、自分の保存データのロックの解放を待たない。
参照側の MOD も自分のロックを保持したまま `fn` を呼び出すので、待つとデッドロックになる。
`lock.acquire(blocking=False)` でロックを取得できたときだけ保存データを読んでコピーを保持し、取得できなければ前回のコピーから値を返す。

## 3.3.12 掲示板に表示しない依頼と、依頼の付加情報（`board`）

ギルドの掲示板に表示せず MOD 独自の画面から受注させる依頼と、MOD が変更した報酬などの付加情報を、ほかの MOD に公開する。
世界の依頼の一覧から依頼を選ぶ MOD は `kept_off` を確認する。
確認しないと、隠した依頼まで処理の対象になる。

```python
board.declare_kept_off(owner, ctx, fn, secret=True)   # 隠す側。fn(app) -> 掲示板に表示しない依頼の id のリスト
board.kept_off(app)                      # 参照側。文字列の id の集合（無ければ空）
board.secret(app)                        # 参照側。`kept_off` のうち、実行者を伏せる依頼の id の集合

board.declare_notes(owner, ctx, fn, story=False)   # 付加情報を登録する側。fn(app, quest_id) -> 付加情報の辞書 / None
board.notes(app, quest_id, story=False)            # 参照側。全 MOD の付加情報を統合した辞書

board.declare_listing(owner, ctx, fn)    # 独自の画面に依頼の一覧を表示する側。fn(app) -> {"title": 題, "search": 探すボタンの文言} / None
board.listing(app)                       # 参照側。現在表示中の MOD の一覧（`owner` を追加した辞書）/ None
board.fee(reward, pct)                   # 両側。報酬から `pct`（%）で差し引く額（端数は切り捨て）
```

登録する付加情報の辞書のキーは、どれも省略できる。
`notes` が返す辞書には、すべてのキーがある。

| キー | 内容 | 複数の MOD が登録したとき |
|---|---|---|
| `mult` | 報酬の倍率 | 乗算する |
| `stamina` | 依頼を完了したときに減る、主人公のスタミナの量（下限） | 後の登録を使う |
| `kind` | 依頼の種類の名前 | 後の登録を使う |
| `summary` | 依頼の概要の代わりに表示する文。空文字列は、表示する概要が無いことを表す | 後の登録を使う |
| `days` | 取り下げられるまでの日数 | 最小の値を使う |
| `rows` | `(見出し, 内容, 種別)` のリスト。種別は `"gain"` / `"loss"` / `None` | 連結する |
| `options` | 受注前にオン・オフを切り替えられる項目のリスト。1件は `{"text", "note", "pct", "on", "press"}` | 連結する |

`options` の `pct` は、オンのときに、倍率を掛けた後の報酬から差し引く割合（省略すると 0）。
`press(app)` は登録した側の状態を切り替えるだけなので、参照側は押下の後に `notes` を呼び直して再描画する。

- 参照側は、`kept_off` の依頼を対象に選ばない・自分で隠さない・未完了の件数から差し引かない。隠す処理と件数の調整は登録した MOD が実装しているので、参照側でも差し引くと二重になる
- 主人公が実行者だと知られてよい依頼（`358_` の個人の頼み）は、`secret=False` で登録する。`339_` は `secret` の依頼だけを、勢力の評価の対象から除外する
- 差し引く額は、登録側と参照側の両方が `board.fee` で計算する。画面に表示する額と実際に差し引く額が一致する
- ストーリーの依頼は id が街の依頼と重複する（GAME.md [§2.9.1](../game/quest.md#291-データの置き場所)）。`story=True` を指定して別に登録し、参照も別に呼び出す。両方の付加情報を返す MOD は2回登録する
- 完了した依頼を `kept_off` に含めてもよい。`301_` は、掲示板に表示しない依頼の噂を、実行者を伏せた文で生成する

検査は `test_board.py`。

## 3.3.18 主人公以外が対象にする・達成する依頼（`quest_claims`）

依頼を達成するキャラクター（ライバルの冒険者など）を追加する MOD と、依頼の結果に応じて世界の状態を変える MOD の間で、依頼の状況を受け渡す。
相手の MOD の保存データのファイルを直接読まない。

```python
quest_claims.declare(owner, ctx, fn)          # 達成する側。fn(app) -> [{"quest", "area", "title", "by", "state", "day"}]
quest_claims.declare_urgent(owner, ctx, fn)   # 急ぎの依頼を登録する側。fn(app) -> [{"quest", "area", "why", "kind", "note"}]。最後の2つは省略できる
rows = quest_claims.claims(app, state=None)   # 参照側。state は AIMING（対象にしている）/ DONE（達成した）
row = quest_claims.claim_of(app, quest_id)    # その依頼の行。DONE の行を優先して返す。無ければ None
rows = quest_claims.urgent(app)               # 急ぎの依頼の行
quest_claims.declare_reserved(owner, ctx, fn) # 主人公だけの依頼を登録する側。fn(app) -> 依頼の id の並び
ids = quest_claims.reserved(app)              # 主人公だけの依頼の id（文字列）の集合
```

`declare_reserved` に登録するのは、掲示板には表示するが、主人公以外に達成させない依頼。
達成すると移動する依頼のように、主人公が達成しなければ成立しないものを登録する。
依頼を達成するキャラクターを追加する MOD は、対象を選ぶときに `reserved` の依頼を除外する。
掲示板に表示しない依頼は `board.declare_kept_off` に登録する。

- 戻り値の各行には登録元（`owner`）が追加され、依頼とエリアの id は文字列に統一される
- `by` は依頼を達成するキャラクターの名前。そのキャラクターは後で入れ替わることがあるので、参照側は名前を自分の保存データにコピーして保持する
- `why` には出来事の名前と段階だけを入れる。画面に表示する文は `kind`（急ぎの理由の種類）と `note`（放置した場合の結果）に入れる

検査は `test_quest_claims.py`。

## 3.3.23 依頼人（`quest_clients`）

依頼の `client_name` は名前の文字列だけで、名前で照合すると同名の別のキャラクターに一致することがある（GAME.md [§2.9](../game/quest.md)、VERIFICATION.md [§3.115](../verification/3.115.md)）。
世界に存在するキャラクターを依頼人にした MOD は、その対応をこの API に登録する。

```python
quest_clients.declare(owner, ctx, fn)       # 登録する側。fn(app) -> [{"quest", "npc_id", "npc_name"}]
rows = quest_clients.clients(app)           # 参照側。行に登録元（owner）を追加して返す
row = quest_clients.client_of(app, quest_id)   # その依頼の行。無ければ None
quest_clients.decline(owner, ctx, fn)       # 依頼人にできないキャラクターを登録する側。fn(app, npc_id) -> 理由の文字列 / None
why, by = quest_clients.declined(app, npc_id)  # 参照側。理由を返す登録が無ければ (None, None)
quest_clients.hold(owner, ctx, fn)          # 会話から別の依頼を作成させないキャラクターを登録する側。fn(app, npc_id) -> 理由の文字列 / None
why, by = quest_clients.held(app, npc_id)   # 参照側。理由を返す登録が無ければ (None, None)。ignore=OWNER で自分の登録を除外する
```

- 依頼とキャラクターの id は文字列に統一される。`quest` の無い行と、`npc_id` も `npc_name` も無い行は破棄する
- 完了した依頼の行も返し続ける。依頼人に結果を伝える MOD（`301_`）が参照する
- 依頼が完了したかどうかは行に含めない。参照側がセーブから読む
- 後で世界からいなくなるキャラクターを追加する MOD は、`decline` で依頼人の対象から除外する。`301_` は、そのキャラクターとの会話に、依頼を作成する・受ける選択肢を表示しない
- 主人公に依頼の達成を頼んでいるキャラクター（`338_` の街の人の頼み）は、`hold` に登録する。会話から依頼を作成すると、同じ話の依頼が2つになる。`301_` は依頼を作成する選択肢だけを表示せず、依頼を受ける選択肢は表示する
- 実行者を伏せる依頼かどうかは `board.kept_off`（§3.3.12）で判定する

検査は `test_quest_clients.py`。

## 3.3.25 街ごとの難易度の範囲（`quest_bands`）

ゲームは街の依頼の難易度を、街の id ごとに決まった範囲から乱数で選ぶ（GAME.md [§2.9](../game/quest.md)。id 9 以降は 1〜76 の全域）。
範囲を変更する MOD（`318_`）が、範囲を表示する MOD（`133_`）へ値を渡すための API。
登録してもゲームが選ぶ難易度は変わらないので、ゲームの処理の差し替えは範囲を変更する側が実装する。

```python
quest_bands.provide(owner, ctx, fn)          # 範囲を変更する側。fn(app, area_id) -> (下限, 上限)（両端を含む）/ None
band, by = quest_bands.band_of(app, area_id)   # 参照側。by は範囲を返した登録元。どの MOD も返さなければ (None, None)
```

- 新しい登録から順に呼び出し、最初に得られた範囲を使う
- 下限と上限が逆の範囲は入れ替える。2つの整数でなければ、何も返さなかったものとして扱う
- `(None, None)` なら、参照側はゲームの範囲（参照側の MOD が持つ表）を使う

難易度を自分で決めて依頼を生成する MOD は、その値も登録する。
街の難易度をまとめて変更する MOD（`318_`）は、登録された依頼をその値のままにする。

```python
quest_bands.declare_fixed(owner, ctx, fn)     # 難易度を決めた側。fn(app) -> {依頼の id: 難易度}
values = quest_bands.fixed(app)               # 変更する側。{依頼の id（文字列）: 難易度}
```

検査は `test_town_quest_bands.py` と `test_area_difficulty_growth.py`。

## 3.3.30 依頼の生成への指示の追加と難易度の差し替え（`quest_generation`）

生成の関数（`random_quest_generator`）に渡される `area_description` に指示を追加し、`quest_difficulty` を差し替える（GAME.md [§2.9](../game/quest.md)）。
MOD は、この関数を自分でフックしない。

```python
quest_generation.install(ctx, write)            # offer を使う MOD は apply() の中で呼ぶ
# 次の1回の生成だけに適用する。生成を呼ぶ直前に登録し、呼び出しが終わったら（失敗しても）取り消す
quest_generation.offer(owner, ctx, brief="…", difficulty=12, rewrite=None, after=fn, tag="road", write=write)
quest_generation.cancel(owner)
# ゲームに依頼を1つ生成させ、追加された依頼の id を受け取る（offer と cancel も中で行う）
quest_id = quest_generation.make(app, owner, ctx, brief="…", difficulty=12, after=fn, tag="road", write=write)
# すべての生成に適用する。apply() の中で登録し、生成のたびに引数を見て変更するかを決める
quest_generation.on(owner, ctx, rewrite, write=write)
# 掲示板を開いたときに、先に依頼を生成させてから表示する。apply() の中で登録する
quest_generation.on_board(owner, ctx, plan, write=write)
# on_board の依頼を生成させずに掲示板を開く（表示する依頼を絞って開くとき）
app.process_choice(quest_generation.as_is(DisplayQuestChoice(app)), text)
rewrite(request)    # request.get(name) / request.set(name, value)
after(result)       # 生成の戻り値
plan(app)           # 生成させる依頼があれば引数の無い関数を、無ければ None を返す
```

1回の生成での適用順は次のとおり。

| 順 | 適用する処理 | 例 |
|---|---|---|
| 1 | `on` の `rewrite`（登録の新しい順） | `328_` が街の3つの項目を伏せる |
| 2 | `offer` の `rewrite`（登録順の逆） | `318_` がエリアに応じた難易度を加算する |
| 3 | `brief` を `area_description` の末尾に追加し、`quest_difficulty` を `difficulty` に差し替える（登録順） | `325_` の道の性質と、選択された難易度 |
| 4 | ゲームの生成 | |
| 5 | `offer` の `after`（登録順） | `301_` が生成された依頼の題を記録する |

項目を伏せる処理が先に適用されるので `brief` は失われない。
`difficulty` は加算の後に適用されるので、画面に表示した難易度と一致する。

- `make` は LLM の応答を待つので、行動の `execute` のスレッドから呼ぶ。生成に失敗したとき、依頼が追加されなかったとき、待つ間に別のセーブデータが開かれたときは None を返す（1.25.0）
- `make` を呼ぶ側も、呼ぶ前に `state.other_save(app)` を作る。理由が返ったら、記録も表示もせずに `Screen.busy_leave(app)` で抜ける（[§5.4](state.md)）
- 応答を待つ間に別のセーブデータが読み込まれていたら、生成の関数が `quest_generation.SaveChanged` を送出し、ゲームは依頼を書き込まない。`after` は呼ばれない。例外は `make` と、「クエストを探す」（`QuestSearchManager.execute`）に付けたラッパーが捕捉する。生成の関数を直接呼ぶ処理は、自分で捕捉する（1.25.0）
- `on_board` は、掲示板を開くボタン（`DisplayQuestChoice.execute`）が押されるたびに `plan` を呼ぶ。`plan` が返した関数は待機表示の間に呼ばれ、その中で `make` を使う。依頼を追加できたら、本文に表示する1行（空文字でもよい）を返し、できなければ None を返す（1.26.0）
- 依頼が追加されたら、ローダが待機表示を消し、返された行を表示して、掲示板を開き直す。複数の MOD が依頼を追加しても、待機表示と開き直しは1回。開き直した掲示板では `plan` を呼ばず、生成に失敗した MOD は、次に掲示板を開いたときにもう一度呼ばれる。生成中に掲示板のボタンがもう一度押されたら無視する。生成中に別のセーブデータが読み込まれたら、残りの MOD の処理も表示も行わずに終了する
- `as_is` は、`DisplayQuestChoice` のインスタンスに「依頼を生成させずに開く」フラグを付けて返す。`301_` が、会話の相手の依頼だけに絞って掲示板を開くときに使う（生成しても表示されないため）（1.26.0）
- `offer` は登録元ごとに1つで、適用すると登録が解除される。登録から `ttl` 秒（既定 300）を過ぎたものは適用せずに破棄し、ログに1行書く
- `difficulty` に使えるのは int だけ。int 以外なら WARN を出して無視し、指示だけを適用する
- 引数は受け取った形式（位置引数かキーワード引数）のまま渡し、渡されていない引数は追加しない（`frames.replace_arg` の既定）
- `rewrite` と `after` の例外はログに記録し、ほかの MOD の処理と生成は続ける
- `on_board` を使う MOD は、掲示板のボタンをフックせず、待機表示と開き直しも実装しない。`install` と、`make` の前の `state.other_save(app)` も呼ばなくてよい（ローダが行う）
- `offer` は `apply()` の外で呼ばれるので、ラッパーを付けない。通常は、全 MOD の適用後にローダがラッパーを付ける（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）。`install` は、検査と、ローダがラッパーを付けられなかった場合のためにある

検査は `test_quest_generation.py`。
