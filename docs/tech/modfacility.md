# 5.8 MOD が追加する施設（`modfacility`）

MOD だけが持つ施設を街に追加する。
施設のデータはローダが記録し、世界をロードするたびに再構築する。
MOD を外すと、施設もその施設への移動の選択肢も残らない。

MOD が宣言するのは、施設のデータと、施設内の選択肢。
出口・街からの移動の選択肢・画面の再描画はローダが実装している。
背景はゲームが施設の名前から生成するので、MOD は描画しない。

## 使い方

```python
from instantale_modloader import modfacility

def apply(ctx):
    modfacility.install(ctx, write=write)       # 共通フック。複数の MOD が呼んでも1回だけ設置される

    fid = modfacility.register("900_my_mod", key="inn1",   # mod:900_my_mod:inn1
                               fields={"name": "灯火亭", "facility_type": "inn",
                                       "tier": "basic"},
                               choices=[{"key": "stay", "label": "滞在する",
                                         "on": start_stay}],
                               on={"world": on_world})
    modfacility.spawn(app, fid, area_id)        # そのエリアの入口に接続して建てる
```

### `modfacility.register(owner, facility_id=None, …)`

レイヤーを1つ追加し、id（`mod:<owner>:<key>` の文字列）を返す。
同じ `(owner, facility_id)` の登録は置き換えられる。

| 引数 | 内容 |
|---|---|
| `owner` / `key` | 登録する MOD のフォルダ名 / その MOD の中で施設を識別するキー |
| `fields` | 生データの初期値（`name` / `description` / `facility_type` / `tier` / `owner` / `config`）。記録があれば、記録の値を優先する |
| `choices` | 施設内の選択肢。`[{"key", "label", "on", "replaces"}, ...]` か、選択肢の構築のたびに呼ばれてこのリストを返す `fn(info)` |
| `hide` | その施設で表示しないゲームの選択肢。spec のクラス名のリストか `fn(info)` |
| `exit_label` | 出口の文言。省略すると `出る`。引数なしで文字列を返す関数も渡せ、表示のたびに呼ばれる。翻訳する文言は関数で渡す（[§5.17](i18n.md)） |
| `keep_inside` | 施設の中にいる状態のまま保存してよいか。`True` か `fn(info) -> bool`。省略すると、立ち位置を入口に替えて保存する |
| `hub` | 接続先。`"entrance"`（既定）か `"ward"`（入口に直結する区画の1つ。どの区画かは施設の id から決まる） |
| `plain` | `True` なら、主人公が中にいる間だけ生データのコピーを `world_dict` と `save_data_dict` に登録する。闘技場や売買のように、ゲームが施設 id で生データを参照する種類に使う（GAME.md [§2.28](../game/world-save.md#228-生データの辞書は2つありプレイ中に追加されたデータの一部は片方にしか入らない)） |
| `priority` | 選択肢を並べる順。小さいほど先 |
| `on` | イベントごとのフック。`world`（セーブのロード直後）/ `save` / `enter` / `leave` / `choices`（構築した選択肢 `args["choices"]` を変更する。リストを返すと、そのリストに置き換わる） |

選択肢の `on` は、選択肢が押されたときに `fn(info)` で呼ばれる。
`label` は選択肢を再構築するたびに読まれるので、売上の額のように変わる文言は `choices` を関数にして生成する。

### 関数

| 関数 | 動作 |
|---|---|
| `spawn(app, facility_id, area_id, *, world=None, fresh=False)` | 施設を構築してインスタンスを返す。既に街にあれば再構築しない。`fresh=True` は新築を表し、以前の記録を使わない |
| `despawn(app, facility_id)` | 施設を街から取り除く |
| `unregister(owner, facility_id=None, app=None)` | レイヤーを取り除く。レイヤーが1つも無くなった施設は、街から取り除いて記録も削除する |
| `get(app, facility_id)` | ハンドル（`Fac`）を返す。無ければ `None` |
| `inside(app, facility_id=None)` | 主人公が MOD の施設の中にいれば、その id を返す。いなければ空文字列 |
| `is_mod_facility(facility_id)` | MOD の施設の id かどうか |
| `can_add_here(app, buttons)` | 施設の選択肢を追加してよい画面かどうか |
| `maintain_buttons(app)` / `press(app, button_index)` | 選択肢の再構築と押下の処理を外部から実行する。ローダが呼ぶので、MOD が呼ぶ必要は無い |

ハンドルの属性の読み書きは、施設のインスタンスに直接作用する。
施設が構築されていなければ、レイヤーの `fields` と記録を参照する。

```python
place = modfacility.get(app, fid)
place.name = "灯火亭（改装）"        # 次の保存で記録へコピーされる
place.tier                          # 生データの8項目は同名のプロパティで読み書きする
place.config_set("stock_tier", 2)   # config の1つのキーだけを書き換える
```

## 施設内の選択肢

並び順は、ゲームの施設と同じ 操作 → `出る` → `会話する`（GAME.md [§2.2](../game/ui.md#22-選択肢ボタン)）。
MOD の選択肢と出口は、ゲームが末尾に並べる移動と会話のボタン（`TAIL_CLASSES`）の手前に挿入される。

ゲームも、施設の種類や所有者に応じた選択肢を表示する。
`inn` なら `宿泊する` / `会話する` が表示され、`location` では何も表示されない。

| 目的 | 書き方 |
|---|---|
| 機能しない選択肢を隠す | `hide=["DisplayTalkChoice"]`。文言ではなく spec のクラス名で指定する。セーブにも残らない |
| 隠した選択肢の位置に MOD の選択肢を表示する | `hide` に加えて、選択肢に `"replaces": "<クラス名>"` を書く |

実装例は `331_` の主人公が所有する宿（`宿泊する` を隠し、同じ位置に `無料で泊まる` を表示する）。

### 選択肢を追加しない画面

選択肢を追加してよいかは、`can_add_here` だけが判定する。

| 追加しない場合 | 判定方法 |
|---|---|
| 会話・戦闘・自由入力の実行中 | `game_is_busy`（`BUSY_FLAGS`）。会話中もゲームは `売買する` などのボタンを残すので、表示中のボタンからは判定できない |
| ゲームの下位の画面（会話相手の一覧・部屋選び・活動） | `is_top_screen`。`in_conversation` がまだ `True` になっていないので、フラグでは判定できない |

- 主人公が、街から無くなった施設の中に残っているとき（`stranded`）は、画面の種類によらず出口を表示する
- 施設の中で選択肢を追加しなかったときは、理由をログに1行書く（`nothing added inside …`）。出口が表示されないときに確認する

## 制約

- `keep_inside` の施設は、`World.__init__` の前に登録する（`loads.on` の `before=`）。起動後の最初のロードでは、`restore_world` が登録済みの id だけを再構築し、その後に立ち位置を戻すため、後から登録すると入口から始まる
- `keep_inside` に `True` を渡してよいのは、その施設がロードで必ず再構築されるときだけ。取り除く予定がある間は `False` を返す関数にする
- MOD の進行中のフラグ（宿泊中など）で画面を判定しない。ゲームはフェーズの終了処理の中で画面を再構築し、終了後に再構築は起きない
- 構築した施設に MOD の NPC を配置する場合は、`on["world"]` で MOD が配置する。`modnpc`（[§5.7](modnpc.md)）の自動の再配置は、施設が先に構築されていることを保証しない
- `plain` は必要な施設にだけ指定する
- 背景の描画や、背景の生成のリクエストをしない。ゲーム自身の描画と競合し、画像が2回読み込まれたり表示されなかったりする

## 接続先のノード

接続先は、主人公がいるノードの中から選ぶ（`node_here` → `hub_of(area, app)`）。
1つのエリアに、互いに接続されていない同じ構造のノードが2つ以上あることがあり、主人公がいない側に構築すると、その施設に入る経路が無くなる。

主人公が到達できないノードにある施設は、次の `spawn` で主人公がいるノードへ移す（`misplaced`）。
主人公の居場所を取得できないときと、主人公がその施設の中にいるときは移さない。

## 保存とロード

### 建物の中の立ち位置はセーブに書かない

ゲームのロードは、id から取得できない施設の代わりに文字列を代入し、その `.name` を読んで `AttributeError` で異常終了する。
立ち位置に MOD の施設の id が残ると、MOD やローダを外したときにその世界をロードできない（VERIFICATION.md [§3.163](../verification/3.163.md)）。
そのため、`keep_inside` の施設でもセーブのファイルには id を書かない。

ファイルへの書き出しの直前（`scripts.save_codec:write_obfuscated_json_file`）に、書き出す辞書のコピーを「入口にいて何も実行していない状態」に書き換える（`strip_place_from`）。
実行中の `app` の値は変更しない。

| セーブの項目 | 書く値 |
|---|---|
| `player_data["location"]` | そのノードの入口の id |
| `game_variables["buttons"]` | 入口の移動の選択肢（`move_choices`。MOD の施設への移動は含めない）。構築できなければ「やめる」 |
| `function_dict_correspond_to_input` | `FreeInputStart` |
| `in_conversation` / `in_action_in_conversation` / `in_shopping` / `in_battle` / `in_colosseum_battle` / `in_boss_battle` | `False` |
| `current_conversation_history` / `current_enemy_data` | 空 |
| `location_image` | 入口の画像（あれば） |

元の値は `state\modfacility\<周回のキー>.place` に保存し（`keep_place`）、ロードで施設を再構築した後にセーブの辞書へ戻す（`put_place_back`）。
MOD を入れたままなら、会話の途中でも、施設の中の保存時と同じ画面から再開する。

次の場合は戻さず、入口から再開する。

- MOD なしでプレイして保存し直した。立ち位置・書いた項目・経過日数から計算したハッシュ（`place_stamp`）が一致するかどうかで判定する
- 施設が街に無い（登録元の MOD だけを外した）

### `keep_inside` でない施設

保存の間だけ、立ち位置・選択肢・背景の3つを入口の値に差し替え、保存後に戻す（`LIFT_LOCATION`、`safe_save_location`）。

### 記録

`state\modfacility\<世界×主人公>.json` に、生データの8項目（`FACILITY_FIELDS`）を保存のたびにコピーする（`snapshot_all`）。
JSON に変換できない `config` の値は破棄し、その位置と型をログに書く（`not jsonable, dropped:`）。
int のキーは str になる。
ロードでは、`on["world"]` の後に `restore_world` が施設を再構築する。

## 設計の理由

ローダのこの部分を変更するときに読む。
`modnpc` とは、保存や一覧の生成でゲームが実行時の追加を参照するかどうかが逆になる。

| | `modnpc` | `modfacility` |
|---|---|---|
| 保存が走査する対象 | `world.characters` と `npcs` | `save_data_dict['areas']`。実行時の `node.facilities` は参照しない |
| 保存時のローダの処理 | `world.characters` を `_RosterView` に差し替える | インスタンスは隠さない。id を含むコンテナ（`scrub_saved_refs`）と立ち位置だけを書き換える |
| 実行時の追加 | ゲームが会話の一覧に表示する | 移動の一覧に表示されない（GAME.md [§2.7](../game/world-save.md#27-世界のデータ構造)）。移動の選択肢はローダが追加する |

| 設計 | 理由 |
|---|---|
| 選択肢は、連携 API `choices`（[§3.3.14](choices.md)）に登録元 `loader:modfacility` で登録する | 再構築の前（`declared_refresh`）にコピーを同期して `hide` を適用し（`drop_hidden_choices`）、`declared_offer` で選択肢・出口・移動の選択肢を返す。押下は `act` が処理し、処理中でなくなってから再構築する（`repaint_when_idle`） |
| `replaces` と `TAIL_CLASSES` の位置を、再構築のたびに計算する | 位置をマークとして保持すると、隠す対象が後から現れたときに、先に追加したボタンが後ろに残る |
| フェーズの終了時（`PHASE_END_TARGETS`）にもう一度再構築する | ゲームはフェーズの処理の中で再構築した後、終了後には再構築しない |
| 残っているのが戦闘のフラグだけで、敵がおらず、選択肢が表示されていれば、フラグを無視する（`battle_leftovers`） | ゲームは戦闘のフラグを `False` に戻さないことがあり、フラグに従うと施設から出られない（VERIFICATION.md [§3.67](../verification/3.67.md)）。フラグの値は変更しない |
| `in_shopping` を `BUSY_FLAGS` に含めない | 店に出入りするだけで `True` のまま残り、主人公が所有する店の中で選択肢が表示されなくなる |
| 以前のバージョンがセーブに残したボタンは、`our_labels`（施設の名前と文言）で判定して取り除く | マークの無いボタンは、文言でしか識別できない |
| 書き出しの直前に、画像が立ち位置と一致しているかを1か所で確認する（`keep_saved_background`） | ゲームは MOD の施設に入っても `location_image` を更新しない（GAME.md [§2.3](../game/ui.md#23-選択肢を変える手順)）。画像が空・立ち位置の施設を取得できない・その施設の画像がまだ無いときは変更しない |
| 入口の画像は、現在の画像のパスの施設名の部分だけを置き換えて探す（`picture_beside`） | 画像は施設の名前のフォルダに保存されている。空にするのは、ほかに方法が無いときだけ（空のときにロードが再描画するかは未確認） |
| `keep_inside` の施設では、実行中の `location_image` を差し替えない | 画面に表示中の背景そのものなので、保存のたびに背景が切り替わって見える |
| 戦闘のフラグと敵のデータもセーブから取り除く | 入口にいる状態で試合を終えると、ゲームが施設から試合の進行（`current_phase`）を取得できず、`KeyError` でスレッドが停止する。敵のデータだけを残すと、次の戦闘に混入する |
| 仲間の居場所（`npcs` の `current_location`）は書き換えない | ゲームがロードで、仲間を主人公のいる施設に配置し直す |
| 保存の間、主人公がいた施設の id を保持する（`hide` の `saved_inside`） | ゲームは立ち位置に書く id を途中で切り、`'mod'` だけにすることがある。保持した id を `.place` に書く。`keep_saved_location` は公開の関数として残っているが、呼ばれない |
| ロードの後に立ち位置を確認する（`repair_player_location`） | 再構築されない施設に主人公がいれば、入口へ移す |
| MOD がロードの途中で先に構築した施設にも、記録の `config` を戻す（`_bring_back_config`） | 戻さないと、次の保存で闘技場の戦績が失われる（VERIFICATION.md [§3.126](../verification/3.126.md)） |
| `plain` のコピー（`sync_plain`）は、`config` をインスタンスと同じ辞書オブジェクトにする | ゲームがどちらに書き込んでも同じ辞書に反映され、記録に残る |
| 保存の間、コピーを `_RosterView` で隠す（`veil_plain`） | 辞書から取り除くと、別スレッドで保存している間にゲームが施設 id を参照して `KeyError` になる |
| 書き出す辞書に `mod:` の施設が残っていれば、コピーから取り除いて `WARN` を書く | `world_data.json` に書き込まれると、同じ世界の別の主人公のプレイにも現れる（GAME.md [§2.9.1](../game/quest.md#291-データの置き場所)） |
| `change_background_image_from_location_id` に MOD の施設の id が渡されたら、施設の名前で画像を検索する関数を代わりに呼ぶ（主人公がその施設の中にいるときだけ） | 元の関数には、存在しない `self.app` を読んで必ず `AttributeError` になるゲームの不具合がある。ほかの id では例外を捕捉して処理を続ける（画像が変わらないだけ） |
| 会話の続き（[§5.7](modnpc.md)）とは、`_savecopy` が決める順に取り除いて戻す | どちらも `game_variables` の同じ項目を書き換える |

検査は `test_modfacility.py`、実機で確認した範囲は VERIFICATION.md [§3.62](../verification/3.62.md) と VERIFICATION.md [§3.63](../verification/3.63.md)。
