# GAME: Instantale 内部リファレンス

MOD の実装に必要な、Instantale の画面・データ構造・計算式・内部関数の仕様。

ローダの使い方と MOD の書き方は [TECH.md](TECH.md)、導入と使い方は [README.md](README.md)。

- 記載しているのは、実行中のゲームで確認した仕様だけ。ゲームは Nuitka（standalone）でコンパイルされていて、ソースコードは参照できない
- 確認していない事項は「未確認」と明記するか、[VERIFICATION.md](VERIFICATION.md) の未確認項目に記載する
- ゲームの更新で仕様が変わることがある。バージョンごとの差分は [§1.5](game/versions.md#15-ゲームの更新履歴)

## 目的別の索引

| 内容 | 参照先 |
| --- | --- |
| フックする関数の名前の調べ方 | [§1.1](game/recon.md#11-リコンの一覧outrecon)・[§1.3](game/recon.md#13-一覧に含まれないもの)・[§3](game/recon.md#3-調査手法) |
| ゲームの更新による変更点 | [§1.5](game/versions.md#15-ゲームの更新履歴)・[§1.6](game/versions.md#16-公式の修正と-mod-の重複) |
| 処理が実行されるスレッド | [§2.1](game/ui.md#21-スレッド) |
| 選択肢のボタンのデータ構造と、差し替える手順 | [§2.2](game/ui.md#22-選択肢ボタン)・[§2.3](game/ui.md#23-選択肢を変える手順) |
| 待機表示（「…」）と、割り込み可能なタイミング | [§2.4](game/ui.md#24-待機表示のアニメーション)・[§2.6](game/ui.md#26-割り込みのタイミング) |
| 会話の処理の流れ、会話の記憶、好感度を表す文 | [§2.5](game/conversation.md#25-会話)・[§2.24](game/conversation.md#224-会話中の-npc-に知識を持たせる)・[§2.25](game/conversation.md#225-会話の記憶current_log--relationship--life_log) |
| 依頼の外での自由入力の判定 | [§2.26](game/conversation.md#226-依頼の外の判定マスターai-の-roll_the_dice) |
| 世界と街のデータ構造、セーブされるデータ | [§2.7](game/world-save.md#27-世界のデータ構造)・[§2.16](game/world-save.md#216-セーブ)・[§2.28](game/world-save.md#228-生データの辞書は2つありプレイ中に追加されたデータの一部は片方にしか入らない) |
| パーティ（仲間） | [§2.8](game/party.md) |
| 依頼の処理の流れと、進行を判定する LLM 呼び出し | [§2.9](game/quest.md) |
| 戦闘の処理の流れ、ダメージの計算式、審判が返す値 | [§2.10](game/battle.md) |
| BGM と効果音 | [§2.11](game/bgm.md)・[§2.10.5](game/battle.md#2105-攻撃の演出と効果音) |
| LLM への送信、プロンプト、返却型 | [§2.12](game/llm.md) |
| インベントリ、価格、装備、強化（鍛冶屋）、クラフト | [§2.13](game/items.md#213-インベントリのグリッド)・[§2.14](game/items.md#214-アイテム詳細ボックス) |
| 店の品揃えと値切り | [§2.13.1](game/shops.md) |
| 経験値、レベル、訓練、体力、怪我 | [§2.17](game/growth.md#217-経験値レベル訓練)・[§2.19](game/growth.md#219-体力スタミナ) |
| エリア間の移動 | [§2.18](game/travel.md) |
| 手配度、衛兵、逮捕、役場の労働 | [§2.20](game/crime.md) |
| 自由生成施設 | [§2.21](game/facility.md) |
| NPC の追加と退場 | [§2.22](game/npc.md#222-npc-の退場は-configis_dead)・[§2.23](game/npc.md#223-npc-を作る) |
| 世界の生成、キャラクターのランダム作成 | [§2.27](game/world-generation.md#227-世界の生成)・[§2.35](game/world-generation.md#235-キャラクターの作成と画像プロンプトの前置き)・[§2.36](game/world-generation.md#236-プロンプトに固定で書かれた世界観) |
| 主人公の死亡と、同じ世界での新しい主人公の作成 | [§2.32](game/world-save.md#232-主人公が死んだ後同じ世界で新しい主人公を作れる) |
| 画面の文字列と言語 | [§2.29](game/language.md) |
| 画像の生成と保存先 | [§2.30](game/images.md#230-画像の生成工程)・[§2.31](game/images.md#231-画像とセーブの保存先)・[§2.33](game/images.md#233-画像生成のバックエンド) |
| 画面左下のアイコンの列 | [§2.34](game/ui.md#234-画面左下のアイコンの列icon_button_layout) |

## 節番号順の目次

### 1. 調査方法とバージョン

<!-- section-index: 1 -->
- [1.1 リコンの一覧（`out/recon/`）](game/recon.md#11-リコンの一覧outrecon)
- [1.2 ゲーム自身のモジュール](game/recon.md#12-ゲーム自身のモジュール)
- [1.3 一覧に含まれないもの](game/recon.md#13-一覧に含まれないもの)
- [1.4 環境の基本値](game/recon.md#14-環境の基本値)
- [1.5 ゲームの更新履歴](game/versions.md#15-ゲームの更新履歴)
- [1.6 公式の修正と MOD の重複](game/versions.md#16-公式の修正と-mod-の重複)
- [1.7 起動直後に注入したときの適用の進み方](game/versions.md#17-起動直後に注入したときの適用の進み方)
- [1.8 クラウドの LLM では適用されないフック](game/versions.md#18-クラウドの-llm-では適用されないフック)
<!-- section-index: end -->

### 2. ゲームの内部

<!-- section-index: 2 -->
- [2.1 スレッド](game/ui.md#21-スレッド)
- [2.2 選択肢ボタン](game/ui.md#22-選択肢ボタン)
- [2.3 選択肢を変える手順](game/ui.md#23-選択肢を変える手順)
- [2.4 待機表示（「…」のアニメーション）](game/ui.md#24-待機表示のアニメーション)
- [2.5 会話](game/conversation.md#25-会話)
- [2.6 割り込みのタイミング](game/ui.md#26-割り込みのタイミング)
- [2.7 世界のデータ構造](game/world-save.md#27-世界のデータ構造)
- [2.8 パーティ](game/party.md)
- [2.9 依頼](game/quest.md)
  - [2.9.1 データの置き場所](game/quest.md#291-データの置き場所)
- [2.10 戦闘](game/battle.md)
  - [2.10.1 審判の語彙](game/battle.md#2101-審判の語彙)
  - [2.10.2 語彙から数値への変換](game/battle.md#2102-語彙から数値への変換)
  - [2.10.3 審判が実際に出したもの](game/battle.md#2103-審判が実際に出したもの)
  - [2.10.4 戦闘の値の式](game/battle.md#2104-戦闘の値の式)
  - [2.10.5 攻撃の演出と効果音](game/battle.md#2105-攻撃の演出と効果音)
- [2.11 BGM と効果音](game/bgm.md)
- [2.12 LLM の経路とプロンプト](game/llm.md)
  - [2.12.1 設定欄の起動引数のうち `--ctx-size` は反映されない](game/llm.md#2121-設定欄の起動引数のうち---ctx-size-は反映されない)
  - [2.12.2 `--parallel` は KV キャッシュの割り当て方を変える](game/llm.md#2122---parallel-は-kv-キャッシュの割り当て方を変える)
  - [2.12.3 プロンプトのモジュールは言語ごとに別](game/llm.md#2123-プロンプトのモジュールは言語ごとに別)
- [2.13 インベントリのグリッド](game/items.md#213-インベントリのグリッド)
  - [2.13.1 店の品揃え（`ShoppingStartManagerRemake`）](game/shops.md)
  - [2.13.2 アイテムの値付け](game/items.md#2132-アイテムの値付け)
  - [2.13.3 装備と装備欄](game/items.md#2133-装備と装備欄)
  - [2.13.4 装備の強化（鍛冶屋）](game/items.md#2134-装備の強化鍛冶屋)
- [2.14 アイテム詳細ボックス](game/items.md#214-アイテム詳細ボックス)
  - [2.14.1 自由入力のアイテム一覧（`ToolListPopup`）](game/items.md#2141-自由入力のアイテム一覧toollistpopup)
  - [2.14.2 クラフト画面（`craft_inventory_*`）](game/items.md#2142-クラフト画面craft_inventory_)
- [2.15 キャラクター名はそのままファイルパスに使われる](game/world-save.md#215-キャラクター名はそのままファイルパスに使われる)
- [2.16 セーブ](game/world-save.md#216-セーブ)
- [2.17 経験値・レベル・訓練](game/growth.md#217-経験値レベル訓練)
- [2.18 エリア移動](game/travel.md)
- [2.19 体力（スタミナ）](game/growth.md#219-体力スタミナ)
  - [2.19.1 怪我（`body_parts`）](game/growth.md#2191-怪我body_parts)
- [2.20 手配度](game/crime.md)
- [2.21 自由生成施設（`scripts.free_facility`）](game/facility.md)
  - [2.21.1 施設との結び付き](game/facility.md#2211-施設との結び付き)
  - [2.21.2 ステップと効果](game/facility.md#2212-ステップと効果)
  - [2.21.3 フラグは施設ごと](game/facility.md#2213-フラグは施設ごと)
  - [2.21.4 上限と禁止事項](game/facility.md#2214-上限と禁止事項)
- [2.22 NPC の退場は `config['is_dead']`](game/npc.md#222-npc-の退場は-configis_dead)
- [2.23 NPC を作る](game/npc.md#223-npc-を作る)
- [2.24 会話中の NPC に知識を持たせる](game/conversation.md#224-会話中の-npc-に知識を持たせる)
- [2.25 会話の記憶（`current_log` / `relationship` / `life_log`）](game/conversation.md#225-会話の記憶current_log--relationship--life_log)
  - [2.25.1 プレイヤーへの感情の文（`affinity_text`）と好感度](game/conversation.md#2251-プレイヤーへの感情の文affinity_textと好感度)
  - [2.25.2 関係のラベル（`relationship["player"]["relationship"]`）](game/conversation.md#2252-関係のラベルrelationshipplayerrelationship)
- [2.26 依頼の外の判定（マスターAI の `roll_the_dice`）](game/conversation.md#226-依頼の外の判定マスターai-の-roll_the_dice)
- [2.27 世界の生成](game/world-generation.md#227-世界の生成)
- [2.28 生データの辞書は2つあり、プレイ中に追加されたデータの一部は片方にしか入らない](game/world-save.md#228-生データの辞書は2つありプレイ中に追加されたデータの一部は片方にしか入らない)
- [2.29 文言と言語](game/language.md)
  - [2.29.1 英語の訳の欠落](game/language.md#2291-英語の訳の欠落)
- [2.30 画像の生成工程](game/images.md#230-画像の生成工程)
- [2.31 画像とセーブの保存先](game/images.md#231-画像とセーブの保存先)
- [2.32 主人公が死んだ後、同じ世界で新しい主人公を作れる](game/world-save.md#232-主人公が死んだ後同じ世界で新しい主人公を作れる)
- [2.33 画像生成のバックエンド](game/images.md#233-画像生成のバックエンド)
- [2.34 画面左下のアイコンの列（`icon_button_layout`）](game/ui.md#234-画面左下のアイコンの列icon_button_layout)
- [2.35 キャラクターの作成と、画像プロンプトの前置き](game/world-generation.md#235-キャラクターの作成と画像プロンプトの前置き)
- [2.36 プロンプトに固定で書かれた世界観](game/world-generation.md#236-プロンプトに固定で書かれた世界観)
- [2.37 プレイ画面（`hud`）の追加と削除](game/ui.md#237-プレイ画面hudの追加と削除)
<!-- section-index: end -->

### 調査手法

実行中のゲームから仕様を調べる手法は [§3](game/recon.md#3-調査手法)。
