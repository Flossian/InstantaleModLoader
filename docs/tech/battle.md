# 戦闘のイベントと敗北

戦闘の開始・1行動・終了の前後に処理を追加するときは `battles`（§3.3.33）、主人公の体力が 0 になってもゲームオーバーにしない戦闘を実装するときは `defeat`（§3.3.11）を使う。
装備の値と敵の倍率は `combat`（[§3.3.5](combat.md#335-装備の数値と敵の倍率combat)）、会心などの効果は `battle_effects`（[§3.3.28](combat.md#3328-戦闘の効果battle_effects)）が扱う。

## 3.3.33 戦闘のイベントのフック（`battles`）

```python
from instantale_modloader import battles

battles.on(owner, ctx, (battles.END,), after=fn)                    # 3種類の終了処理の後
battles.on(owner, ctx, (battles.END_NORMAL,), before=fn, after=fn, always=True)
battles.on(owner, ctx, (battles.START,), before=fn, after=fn)       # 敵の一覧が構築される前後
battles.off(owner, kinds=battles.KINDS)
```

`apply()` の中で登録する。
`before` / `after` / `always` / `enter` / `leave` と `call` の共通の属性は [§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)。

| 種類 | イベント（フックする関数） | `call` に追加される属性 |
|---|---|---|
| `BUILD` | 戦闘の構築（`BattleStartManager.__init__`） | `enemy_type` / `enemy_content` |
| `START` | 戦闘の開始（`BattleStartManager.start_battle`） | |
| `ACTION` | 1行動の処理（`BattlePhaseManager.handle_battle_situation`） | `character_key` / `character_side` / `battle_action` |
| `EFFECT` | 1行動の効果の適用（`BattlePhaseManager.resolve_battle_effect`） | `ACTION` の3つの属性と `effect_to_enemies` |
| `END_NORMAL` | 通常の戦闘の終了（`BattleEndManager.end_phase`） | `end_type`（`'won'` / `'escaped'`） |
| `END_FREE` | 自由行動の戦闘の終了（`BattleEndInFreeAction.end_phase`） | `end_type`（通常は `None`） |
| `END_COLOSSEUM` | 闘技場の戦闘の終了（`BattleEndInColosseum.end_phase`） | `end_type` |

- `END` は3種類の終了処理（`battles.ENDS`）をまとめて指定する。どの終了処理だったかは `call.kind` で判定する
- `call.app` は、`BUILD` では引数の `app`、ほかの種類ではマネージャの `app`
- `BUILD` の `before` の時点では、マネージャの構築が完了していない。引数は `call` の属性から取得する
- `call.end_type` は、`orig` の後に取得し直した値になる
- `call.label` はフックした関数の名前（ログ用）
- 登録は登録元（`owner`）ごとに1つ。同じイベントに2つの関数を登録する場合は、登録元の名前を `"<フォルダ名>:hunter"` のように分ける

`orig` を実行しない、再度呼び出す、引数を書き換える処理は `battles` では実装できないので、MOD が自分でフックする（`342_` など）。

| 設計 | 理由 |
|---|---|
| ラッパーは、最初に登録した MOD が適用された時点で付ける。最も外側にはしない | より外側のラッパーで引数を書き換える MOD があるとき、書き換えた後の値を `before` に渡すため |
| ローダ自身の戦闘のラッパー（`guards` / `battle_effects` / `abilities`）は `battles` とは別に付ける | 用途が異なる |

検査は `test_window_c1.py`。

## 3.3.11 敗北してもゲームオーバーにしない戦闘（`defeat`）

主人公の体力が 0 以下になると、ゲームは `BattlePhaseManager.check_battle_end` の中で `GameOverManager` を生成し、セーブを削除する。
闘技場のように、敗北してもゲームを続ける戦闘を追加する MOD は、その戦闘の敗北処理を引き受ける関数を登録する。
ローダは、逃走と同じ終了処理で戦闘を終了する。

```python
from instantale_modloader import defeat

defeat.install(ctx)                      # apply() の中で呼ぶ。複数の MOD が呼んでもフックは1回だけ
defeat.declare(owner, ctx, decide)

def decide(app):                         # 自分の MOD の戦闘でなければ None を返す
    return {"text": "本文に出す1行", "hp": 1, "then": after_defeat}    # hp は敗北後の体力、then(app) は戦闘の終了後に呼ばれる
```

- `decide` は、主人公の体力が 0 以下のときだけ呼ばれる。登録順に呼び出し、最初に得られた辞書を使う
- 自分の MOD が開始した戦闘かどうかは、MOD がフラグなどで判定する
- 登録は登録元（`owner`）ごとに1つ。`decide` / `then` の例外は、何も返さなかったものとして扱う
- `defeat.surrendering()` は、ローダがこの終了処理を実行している間だけ `True` を返す。その中で実行される `end_phase` のフックから判定に使う
- 体力が 0 になった仲間は処理の対象にしない。パーティに戻すかどうかは MOD が決める
- 逃走の終了処理を使うので、ゲームはそのエリアの手配度を 10 下げる。元に戻すかどうかは MOD が決める

ローダは次の順に戦闘を終了する。

1. 主人公の体力を `hp` の値にし、`text` を本文欄に表示する
2. 敵の一覧を空にし、主人公を逃走したメンバーの一覧（`escaped_member_in_battle`）に移す。ゲーム自身の逃走と同じ状態になる
3. `BattleEndManager(app, 'escaped')` を実行する
4. ゲームが主人公をパーティに戻さなかったときだけ、記録しておいた値で戻す（GAME.md [§2.10](../game/battle.md)）
5. `then(app)` を呼ぶ

戦闘の終了後も、ゲームは残りの行動を処理しようとする。
ローダは `handle_battle_situation` と `reduce_status_turns_and_log` の実行をスキップし、敵の欄の更新で発生する `ZeroDivisionError` を捕捉する。
スキップしないと、存在しない敵を参照して `KeyError` になり、ワーカースレッドが停止する。

検査は `test_colosseum_custom.py`。
