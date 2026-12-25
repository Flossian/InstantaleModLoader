# 2.8 パーティ

## 要点

- パーティの一覧（`app.party` など）が格納される変数と型を固定の前提にしない。`ui.party_stores` / `pick_store` で取得する
- 仲間をパーティから外す処理と、外した後に施設へ配置する処理には、ゲームの関数を使う
- 画面のパーティ欄は3枠で固定。4人目以降は画面に表示されないだけで、会話にも戦闘にも参加する

## パーティの一覧

| 格納場所 | 型 |
| --- | --- |
| セーブの `game_variables['party']` | `['player', '63', ...]` の id のリスト |
| `app.party` / `app.escaped_member_in_battle` | `{id: Character}` の辞書 |
| `app.original_party` / `app.surrendered_characters` | リスト |

実行時の `app.party` から、常にパーティの一覧を取得できるとは限らない。
ローダの2つの関数は次のように検索する。

| 関数 | 戻り値 |
| --- | --- |
| `ui.party_stores(app)` | パーティの一覧の候補になるコンテナすべて。`(取得元, コンテナ)` のリスト。`app` / `game_variables` / `world_dict` / `world` / `player` の `party` と、名前に `party` を含む属性を調べる |
| `ui.pick_store(app)` | 候補のうち、実際のパーティの一覧と判定したもの。`(取得元, id のリスト)`。`'player'` を含むコンテナを選ぶ |

- コンテナは `list` の場合と `dict` の場合があり、要素は id の文字列の場合と `Character` の場合がある
- 書き込むときは、同じ id を含むコンテナをすべて更新する。一部だけ更新すると、画面とセーブの内容が一致しなくなる
- `original_party` は一時的に差し替えるときのバックアップで、差し替え中かどうかの判定には使えない（VERIFICATION.md [§3.3](../verification/3.3.md)）

関連する `game_variables`: `quest_party_accompany_backgrounds` / `is_party_member_talk_enabled`。

### ロード

- `World.__init__` の後に、`game_variables['party']` の id から仲間の `app.party` を構築する。順序はリストの順ではなく `world.characters` の順になる
- 会話の途中のセーブをロードすると、`in_conversation` の id が `world.characters` で検索される。該当するキャラクターがいないと、`update_character_image` の `KeyError` でゲームが異常終了する
- そのためローダは、MOD の NPC との会話の途中の状態をセーブに書き込まない（TECH.md [§5.7](../tech/modnpc.md)、VERIFICATION.md [§3.162](../verification/3.162.md)）
- 会話を始めると選択肢が `buttons_backup` にコピーされる。会話を終えると、`buttons` が `buttons_backup` から、自由入力の設定が `input_backup` から復元される
- 雇用を申し出てから確定するまでの間は、`pending_employment` に `{"npc_id", "price"}` が入る
- パーティの id に対応する NPC が `npcs` に無い場合の挙動は未確認

## 画面のパーティ欄

```text
bottom_info_layout
  party_cells               range(0, 3)  ← ここが 3 で固定
    ClickableFloatLayout    size_hint=(1, 0.33) / member_id 属性を持つ
      StencilFloatLayout → Image（立ち絵）
InstanTaleHUD.update_party_display(*args)          party_members（DictProperty）が変わると呼ばれる
InstantaleApp.on_member_label_press(label_index)   -> party_cells[i].member_id
                                                   -> process_party_member_choice(id)
```

枠を追加する・並べ替える MOD の実装例は `116_`。

- 押したときの会話相手は `party_cells` の添字で決まる。`party_cells` を並べ替えると、押した枠に表示されている仲間と会話相手が一致しなくなる
- `update_party_display` は、`bottom_info_layout` の子ウィジェットをすべて枠として描画する。枠以外のウィジェットを追加すると `IndexError` になる
- 枠のウィジェットを複製しても、枠線は複製されない。`scripts.hud.new_hud` の `add_border(widget)` / `add_border_before(widget)` を呼ぶ
- 枠の `size_hint_y` は 1/3 ではなく `0.33`。比率で再計算すると位置が数 px ずれるので、実測した座標で配置する
- どの枠がどの仲間に対応するかは、使用中の枠と `party_members` を照合して判定する
- 選択肢ボタンの `disabled` の値を保存して後で書き戻さない。応答待ちの間の値を保存すると、待機が終わった後もボタンが無効のまま残る

## 冒険者が誘いに応じるか

「雇いたい」と伝えたときの可否は、会話の返事（`conversation_facilitator`）の中で決まる。別のリクエストは送信されない。

```json
"action": {"type": "recruitment_response", "accepted": true, "statement": "…"}
```

- プロンプトは「よほど嫌でない限り応じる」と指示しているので、断る返事はまれ
- `accepted` が `false` なら、雇用の選択肢は表示されない
- 家族の「パーティに入れる」（`FamilyPartyJoinManager`）は LLM へリクエストを送信せず、必ず加わる

## 仲間をパーティから外す

```text
InstantaleApp.remove_party_member(member_id)
InstantaleApp.get_party_leave_facility(character_instance)      -> (施設, ノード)
InstantaleApp.move_npc_to_facility(character_id, character_instance,
                                   target_facility, target_node=None, register_facility=True)
```

- パーティの一覧を書き換えるのは `remove_party_member`。外すかどうかを制御する MOD は、この関数をフックして `orig` を呼ぶか呼ばないかを決めるだけでよい
- `remove_party_member` は NPC を施設に配置しない。呼び出し元が、パーティから外した後に配置する
- 会話の返事で仲間が離脱を告げると（`action.type` が `leave_party_response` で `accepted` が `true`）、ゲームがその場でパーティから外し、雇い賃の一部を払い戻す。会話は続く
- 配置先の施設を決めてからパーティから外す。ダンジョンのように配置先を取得できないエリアで外すと、NPC はどの施設にも配置されない状態になる
- `get_party_leave_facility` はタプルを返す。タプルを展開せずに `move_npc_to_facility` へ渡すと、パーティからは外れるが、施設への配置が例外で失敗する

ゲームには、移動させた NPC を元の施設へ戻す処理は無い。
NPC を移動させる MOD は、移動前の `location` と `current_node` を保存し、移動が不要になったら元の施設へ戻す。
保存しておかないと、MOD を削除しても NPC は移動先に残る。

### 依頼のクリアでの解散

```text
add_text('パーティは帰還した...') → 報酬・才能
remove_party_member('71')  from QuestEndManager.method_1
                           <- QuestEndManager.execute <- run（別スレッド）
add_text('…はパーティから離脱した。')
```

- 帰還の処理が先に実行されるので、解散の時点で `player.current_area` は既に町になっている
- ゲームが NPC を配置する施設は `initial_location`（雇用された場所）
- 依頼の放棄は、依頼中の自由入力に対して審判（依頼の進行を判定する LLM 呼び出し）が retire を選ぶと発生する。`QuestRetireManager` が処理し、「パーティは撤退した...」の表示の後にパーティを解散し、主人公をエリアの入口へ移動させる

解散の処理から呼ばれたかどうかは、`frames.owner_of` で呼び出し元のクラスを取得して判定する。

- スタックの段数で判定しない。`@ctx.wrap` のラッパーのフレームが1段追加される
- 関数名で判定しない。`method_1` / `execute` は多くのマネージャに定義されている
- `move_npc_to_facility` は NPC の日常の移動でも呼ばれる。スタックは参照せず、解散で外した NPC を記録した辞書に id があるかで判定する
