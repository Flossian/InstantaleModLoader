# 2.18 エリア移動

日数・運賃・同行者の拒否は、どれも `AreaMoveManager.execute` の中で決まる。

## 流れ

```python
process_choice(DisplayAreaMoveChoice, '他の土地へ行く')
process_choice(AreaMoveCofirmation,   '<エリア名>')
process_choice(AreaMoveManager,       '馬車(1000G)' / '徒歩(3ヵ月)')
```

| クラス | `__init__` | 役割 |
| --- | --- | --- |
| `DisplayAreaMoveChoice` | `(app)` | 行き先の一覧を表示する |
| `AreaMoveCofirmation` | `(app, target_area_id)` | 移動手段の確認画面を表示する。綴りは `Cofirmation` |
| `AreaMoveManager` | `(app, target_area_id, mode)` | 移動を実行する。`method_1` / `show_loading_text` を持つ |
| `AreaMoveRestriction` | `(app, target_area_id)` | 移動できないときの画面を表示する |

| 移動手段 | `mode` | 日数 | 運賃 |
| --- | --- | --- | --- |
| 徒歩 | `'on_foot'` | `elapse_days(90)` | なし |
| 馬車 | `'coach'` | `elapse_days(14)` | 1000G |

- MOD からエリア移動を実行するときは、`mode` の値を MOD に直接書かず、確認画面のボタンの `args`（`[target_area_id, mode]`）をコピーして使う（実装例は `307_`）
- 所持金が運賃に足りなくても馬車のボタンは表示される。押すと「金が足りない...」だけが表示され、日数も所持金も変わらない。`AreaMoveRestriction` は使われない

## 画面と記録の文

| 対象 | 文 |
| --- | --- |
| 徒歩のときの画面 | `徒歩で目指す。長旅だ...` → `.` `..` `...` → `辿り着いた。` |
| 馬車のときの画面 | `1000ゴールドを支払った。快適な旅だ...` → 点の表示 → `辿り着いた。` |
| 主人公と仲間の `life_log` | `<旅の記録>[…]は徒歩で、3ヵ月の時間をかけて「A」から「B」へと移動した。`。馬車は `は馬車を利用し、14日間の時間をかけて` |

画面の文は `add_text(context)` で表示され、点は `AreaMoveManager.show_loading_text` が表示する。

文に含まれる金額と日数は、文に埋め込まれた定数。
MOD が運賃や `elapse_days` に渡す日数を変えても、文は変わらない。
`life_log` の文の日数は、ローダの `durations` が実際の日数に書き換える（VERIFICATION.md [§3.126](../verification/3.126.md)）。
`life_log` の `day_start` / `day_end` には実際の値が入る。

## 同行者の拒否

雇った NPC が同行していると、運賃の支払いと `elapse_days` の呼び出しより前に、移動を拒否される。

- 判定が参照するのは、同行者の `relationship["player"]["relationship"]` のリストだけ。好感度も `state` も参照しない（VERIFICATION.md [§3.56](../verification/3.56.md)）
- 雇った NPC の値は `['同行中']`。`家族` を含む同行者は拒否しない（`329_` がこの判定を利用する）
- 拒否の台詞は、LLM が `llm_manager:area_move_rejector(character_life_log, player, character_instance, worldview)` で生成する
- 拒否の後、NPC と主人公の両方の `current_log` に、同行を拒否した・拒否されたことを記録する `<会話: …>` の1文が追加される

会話の「家族になろう」（`conversation_become_family_response`）を選ぶと、`relationship.player.relationship` に `家族` が追加される。
以後は「雇いたい」の代わりに「パーティに入れる」（`FamilyPartyJoinManager`、代金なし）が表示される。

ゲームは保存のとき、`Character` の値を `save_data_dict["npcs"]` へコピーしてからファイルに書き出す。
保存は拒否の処理の途中でも実行されるので、判定の間だけ値を差し替える MOD は、保存の前に元の値へ戻す。

## クエスト中は日数が進まない

依頼の中では `elapse_days` が呼ばれない（記録 2,029 件で0件。VERIFICATION_LOG.md [§2.50](../verification/2.50.md)）。

LLM が日数を進める手段は、自由行動の `process` に書ける操作（[§2.26](conversation.md#226-依頼の外の判定マスターai-の-roll_the_dice)）だけ。
1回に進む日数は、ほとんどが 0〜1日で、最大は 7日だった。
依頼の途中で日付が進むとすれば、途中で自由行動が実行された場合に限られる。
