# 施設への到着

施設に到着した直後に、NPC が主人公に話しかける会話を開始する MOD が使う。
会話を開始する MOD は `offer` / `winner`（§3.3.7）で決め、その会話の第一声は `opening`（§3.3.41）で差し替える。

## 3.3.7 会話を開始する MOD の選択（`arrivals.offer`）

1回の到着で2つの MOD が会話を開始しないように、各 MOD が優先度を付けて申請し、優先度が最も高い1つだけが開始する。

```python
from instantale_modloader import arrivals

arrivals.install(ctx, write)                    # apply() の中
arrivals.offer(app, owner, priority)            # 移動の直後、会話を開始すると決めたとき
if arrivals.winner(app) not in (None, owner):   # ゲームが操作を受け付ける状態になり、会話を開始する直前
    return                                      # 別の MOD が選ばれたので開始しない
arrivals.withdraw(app, owner)                   # 会話を開始する前に取りやめたときだけ
```

- 優先度が最も高い申請が選ばれる。同じなら先に申請した MOD。ほかの MOD の申請を優先させる MOD は、優先度を 0 にする
- `offer` を呼び出す MOD は、必ず `install` も呼び出す。呼び出さないと到着の番号が進まず、申請が次の到着まで残る
- 会話を開始した後は `withdraw` を呼び出さない。呼び出すと、後から `winner` を確認した MOD が2つ目の会話を開始する
- 会話の開始を取りやめたら（施設を出た、ゲームが操作を受け付ける状態にならなかったなど）、`withdraw` を呼び出す。呼び出さないと、選ばれなかった MOD もその到着では会話を開始しない
- 移動時の本文に1行を追加するだけの MOD は申請しない。1行の追加は `winner` の結果で取りやめる処理ではないので、申請すると、ほかの MOD の会話を止めるだけになる

到着は、移動の番号で識別する。
施設と時刻で識別すると、同じ施設に入り直したときに前の申請が残るため。
`install` を呼び出す MOD が1つも無いときだけ、施設と時刻（`WINDOW_SECONDS`）で識別する。

### 到着の前後の処理

`arrivals.on(owner, ctx, (arrivals.FACILITY,), after=fn)` で登録する（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)）。
到着の番号を数えるフックも同時に設置されるので、`install` を呼び出す必要はない。

| 種類 | 対象の処理 |
|---|---|
| `FACILITY` | 施設への到着（`MovePhaseManager.move_phase`） |
| `AREA` | 街から街への移動（`AreaMoveManager.execute`） |
| `AREA_SETUP` | 街から街への移動の準備（`AreaMoveManager.__init__`）。行き先は `move_of` でも取得できる |

### 声をかける処理（`approach`）

用件のある NPC が施設で声をかけ、ゲームの通常の会話を開始する MOD は、`approach.Approach` を使う（`338_` の街の人の頼み）。
上の `offer` / `winner` / `withdraw` と、第一声の `opening`（§3.3.41）を、決まった順序で呼び出す。

```python
from instantale_modloader import approach

talker = approach.Approach(ctx, screen, OWNER, priority=5, tag="plea", write=write)   # apply() の中
talker.begin(app, npc_id, line, still=still, done=done)
```

| 引数 | 内容 |
|---|---|
| `line(call)` | 第一声の指示の文を返す関数。`opening` の `text_or_fn` と同じ |
| `still()` | 会話を開始する直前に呼ばれる。用件が無くなっていれば、理由の文字列を返す |
| `done(call)` | 第一声が返った後に呼ばれる。声をかけたことの記録は、ここで初めて行う |

- ゲームが操作を受け付ける状態になるまで待つ。待つ間に別のセーブが開かれた、戦闘やほかの会話が始まった、ウィンドウが開いた、優先度の高い申請があったなどのときは、開始せずに申請を取り下げる
- 開始できなかった回は `done` を呼び出さない。MOD は次の到着でやり直す
- `talker.starting` は、開始を待っている間 `True`。1つの `Approach` が同時に開始するのは1つ
- `approach.blocked(app)` は、NPC から声をかけられない理由（戦闘中・依頼中・拘束中・施設の画面でないなど）を返す。無ければ None
- `approach.is_at(character, facility)` は、キャラクターがその施設に居るかを返す

検査は `test_arrivals.py`・`test_town_pleas.py`。

## 3.3.41 MOD が開始する会話の第一声（`arrivals.opening`）

MOD が会話を開始するとき、プロンプトの `messages` の最後の1件（主人公が話しかけたことを示す文）を、「NPC の方から声をかけた」のような文に差し替える。
`conversation_starter` を MOD が直接フックしない。

```python
arrivals.install_opening(ctx, write)          # apply() の中
arrivals.opening(app, owner, npc_id, text_or_fn, ttl=60.0, keep_rest=False,
                 done=None, dropped=None, write=write)   # process_choice(ConversationStartManager, ...) の直前
arrivals.cancel_opening(owner)                # 会話を開始できなかったとき。dropped は呼ばれない
```

| 引数 | 内容 |
|---|---|
| `npc_id` | 会話の相手の id。次の `conversation_starter` の `character_instance.id` と一致するときだけ差し替える |
| `text_or_fn` | 差し替え後の文か、文を返す `fn(call)`。`call.content` は元の文、`call.lang` はプロンプトの言語。None か空なら差し替えない |
| `ttl` | 予約の有効期間（秒） |
| `keep_rest` | `True` なら1行目だけを差し替え、2行目以降を残す。既定では全体を差し替える |
| `done(call)` | 差し替えを適用した会話で、`orig` が返った後に呼ばれる。`call.result` は戻り値、`call.text` は差し替え後の文 |
| `dropped(call)` | 予約が使われずに破棄されたときに呼ばれる。`call.reason` が理由、`call.partner` が会話の相手の id |
| `write` | 差し替えの記録と、破棄した理由を出力するログ関数 |

| `call.reason` | 理由 |
|---|---|
| `arrivals.DROP_STALE` | 期限切れ |
| `arrivals.DROP_PARTNER` | 相手が違うか、相手の id を取得できない |
| `arrivals.DROP_REPLACED` | 同じ相手への新しい予約があった |
| `arrivals.DROP_MESSAGES` | プロンプトの最後の1件を取得できない |

- 予約は登録元（`owner`）ごとに1つ。次に `conversation_starter` が呼ばれたとき、使われたかどうかに関係なく、すべての予約が削除される
- 差し替え後の文の言語は、MOD がプロンプトの言語に合わせる。関数なら `call.lang`、文字列なら `llm.prompt_language()` で言語を判定する。日本語の文だけを渡すと、英語表示の会話のプロンプトに日本語が混ざる
- どの MOD も `install_opening` を呼び出していないと、予約したときに WARN が記録され、差し替えは適用されない

主人公が話しかけたことを示す行は、日本語表示が `<行動: 話しかける>`、英語表示が `<Action: Talk>`。

| 設計 | 理由 |
|---|---|
| 次に `conversation_starter` が呼ばれたとき、すべての予約を削除する | 開始されなかった会話の予約が残ると、後の通常の会話の文を差し替える |
| 相手を id で照合する | 名前で照合すると、同名の別のキャラクターにも一致する |
| `messages` のコピーを差し替える | ゲームのリストを直接書き換えると、会話履歴に残る |
| すべての MOD を適用した後に、ラッパーを一番外側に1つ設置する | ほかの MOD が同じ1件に追加する文を消さないため |
| 言語別のモジュールの `conversation_starter` にもラッパーを設置する（`llm.language_targets`。[§5.3](llm.md#53-llm-の共通モジュールllm)）。設置した対象は `arrivals.opening_language_targets()` が返す。`install_opening` の戻り値は `[OPENING_TARGET]` だけ | 英語表示では英語の関数が呼ばれる（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)） |

検査は `test_window_c5.py` と `test_llm_languages.py`。
