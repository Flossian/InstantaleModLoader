# VERIFICATION LOG: 実機・実データでの検証記録

[VERIFICATION.md](VERIFICATION.md) の §2 の目次。
節の本文は1節1ファイルで [verification/](verification/) に置く（`§2.50` は `verification/2.50.md`）。

何をどう確かめたのかを1件ずつ、結論と、根拠になった数字だけ残す。
生ログの貼り付け・作り直しの途中経過・設計の理由は置かない
（設計は TECH.md、ゲームの挙動は GAME.md）。

- 現在地（一覧・未確認項目・確認手順）は VERIFICATION.md（§1 / §3 / §4）
- 節番号は VERIFICATION.md と通し。
  番号は他の md とソースから参照されているので、欠番になっても詰めない
- 下の目次は `tools/build_verification.py` が各ファイルの1行目から作る。
  手で書き換えても次の生成で消える
- 本文の `§2.x` / `§3.x` は同じツールがその節へのリンクにする。書くときは番号だけでよい

---

## 2. 実機・実データでの検証記録

<!-- verification-index: begin -->
- [2.1 Kivy 終了時のクラッシュ](verification/2.1.md)
- [2.2 `KeyError: 80`](verification/2.2.md)
- [2.3 プロンプトの肥大化の対策](verification/2.3.md)
- [2.4 BGM の偏りの是正](verification/2.4.md)
- [2.5 戦闘BGM の原因と注入時の掃除](verification/2.5.md)
- [2.6 ロードすると戦闘BGMで始まる（`in_battle` の下ろし忘れ）](verification/2.6.md)
- [2.7 遅延 import の保留と再適用](verification/2.7.md)
- [2.8 施設到着イベント](verification/2.8.md)
- [2.9 仲間と別れる](verification/2.9.md)
- [2.10 依頼受注の絞り込み](verification/2.10.md)
- [2.11 オフライン検証](verification/2.11.md)
- [2.12 `107_` 戦闘終了時の発火](verification/2.12.md)
- [2.13 `301_` 会話からの依頼受注・生成](verification/2.13.md)
- [2.14 名前が原因で画像が生成できない（`OSError: [WinError 123]`）](verification/2.14.md)
- [2.15 `110_` 名前の消毒](verification/2.15.md)
- [2.16 `108_` 売買画面の `IndexError`](verification/2.16.md)
- [2.17 `109_` アイテム説明の自動リサイズ](verification/2.17.md)
- [2.18 クエスト1件を頭から終わりまで実測](verification/2.18.md)
- [2.19〜2.22（欠番）](verification/2.19.md)
- [2.23 待機表示を共通部品へ移した](verification/2.23.md)
- [2.24 `111_` プロンプトの置換](verification/2.24.md)
- [2.25 `112_` 本文の行間](verification/2.25.md)
- [2.26 `113_` 本文の表示域の拡張](verification/2.26.md)
- [2.27 `114_` 自由入力の欄からフォーカスが外れる](verification/2.27.md)
- [2.28 `115_` アイテム一覧が画面の上へはみ出す](verification/2.28.md)
- [2.29 `209_` / `210_` シーン記述エンジンと NPC の退場](verification/2.29.md)
- [2.30 シーン記述エンジンは普通の施設でも走る](verification/2.30.md)
- [2.31 残骸の掃除が他の MOD のボタンを消していた](verification/2.31.md)
- [2.32 `112_` が効かなくなっていた](verification/2.32.md)
- [2.33 HUD への置き場所を「先頭の子」で選んでいた](verification/2.33.md)
- [2.34 本文の表示速度](verification/2.34.md)
- [2.35 NPC の名前が重複する](verification/2.35.md)
- [2.36 新規キャラが最初からレベル60](verification/2.36.md)
- [2.37 ミニイベントの判定に能力値が入っていない](verification/2.37.md)
- [2.38 NPC の記憶と会話プロンプトの重複（`213_`）](verification/2.38.md)
- [2.39 実機ログの棚卸しで潰した残件](verification/2.39.md)
- [2.40 スキル0件の敵で `Literal[]` が空になる](verification/2.40.md)
- [2.41 `119_` の注入がローカル LLM 専用だった](verification/2.41.md)
- [2.42 立ち絵の無い人物で `image_portrait` が None](verification/2.42.md)
- [2.43 `output_data/` には `111_` を当てた後が記録される](verification/2.43.md)
- [2.44 `116_` パーティ欄の拡張](verification/2.44.md)
- [2.45 `118_` 本文の出し方と打ち切り](verification/2.45.md)
- [2.46 `121_` プレイヤーの人物欄](verification/2.46.md)
- [2.47 `126_` タイトル画面の版表示](verification/2.47.md)
- [2.48 `127_` ローカルLLMの速度と VRAM](verification/2.48.md)
- [2.49 既存ログの再棚卸し](verification/2.49.md)
- [2.50 全 MOD の監査と修正](verification/2.50.md)
- [2.51 衛兵の戦闘の道（`220_`）](verification/2.51.md)
- [2.52 賞金首狩り（`316_`）](verification/2.52.md)
- [2.53 ゲーム自身の衛兵とぶつかった（`316_`）](verification/2.53.md)
- [2.54 追手が「辿り着いた。」より前に出ていた（`316_`）](verification/2.54.md)
- [2.55 自由行動からは一度も出ていなかった（`316_`）](verification/2.55.md)
- [2.56 画面が整う合図（`220_` → `316_`）](verification/2.56.md)
- [2.57 時計をやめた（`316_` 版5）](verification/2.57.md)
- [2.58 イベント駆動の版（`316_` 版5）](verification/2.58.md)
- [2.59 戦闘の選択肢と敵の表示の重なり（`220_`）](verification/2.59.md)
- [2.60 枠を動かしている処理（`220_` → `316_`）](verification/2.60.md)
- [2.61 残りの分岐（`316_`）](verification/2.61.md)
- [2.62 片付いた依頼が会話に届く（`301_` 版2）](verification/2.62.md)
- [2.63 二つ名の偏り（`317_`）](verification/2.63.md)
- [2.64 通貨の呼び名（`130_`）](verification/2.64.md)
- [2.65 店の在庫はその土地の依頼の難易度（`318_` / `221_`）](verification/2.65.md)
- [2.66 前提が2つとも外れた（`318_`）](verification/2.66.md)
- [2.67 版2 で鎖が端から端まで繋がる（`318_` / `221_`）](verification/2.67.md)
- [2.68 戦闘の数の作られ方（`222_`）](verification/2.68.md)
- [2.69 戦闘の戦術の実機1回目（`319_` / `222_`）](verification/2.69.md)
- [2.70 防御ボタン・状態異常の復元・レベル差（`319_` 版2）](verification/2.70.md)
- [2.71 構え・自由入力の防御・AttributeEffect（`319_` 版3〜5）](verification/2.71.md)
- [2.72 `generate_character` は `ability_scores` のキーを要求する（`320_`）](verification/2.72.md)
- [2.73 補充した冒険者が一覧に並ぶ（`320_` 版2）](verification/2.73.md)
- [2.74 会話・雇用・セーブロード（`320_`）](verification/2.74.md)
- [2.75 編纂・差し替え・下流への波及（`321_`）](verification/2.75.md)
- [2.76 クリア契機・ロードの再適用・会話（`321_`）](verification/2.76.md)
- [2.77 MOD が作った NPC の id をゲームの町生成が重複して振った（`npcs.py`）](verification/2.77.md)
- [2.78 仲間全員と話す（`404_`）](verification/2.78.md)
- [2.79 戦闘BGMの選曲（`322_`）](verification/2.79.md)
- [2.80 立ち絵の高画質化と顔の検出の経緯（`131_`）](verification/2.80.md)
- [2.81 別の世界の NPC を連れてくる（`323_`）](verification/2.81.md)
- [2.82 NPC の外見・性格・経歴が同じ形に寄る](verification/2.82.md)
- [2.83 街・施設BGMの選曲（`324_`）](verification/2.83.md)
- [2.84 街の依頼の難易度は初訪問で決まる（`225_`）](verification/2.84.md)
- [2.85 審判が何を出しているか（`output_data`）](verification/2.85.md)
- [2.86 画像生成の出口とバックエンド（`230_`）](verification/2.86.md)
- [2.87 インベントリの装備欄（`333_`）](verification/2.87.md)
- [2.88 犯罪まわりの全面改修（`336_`）](verification/2.88.md)
- [2.89 ゲームのフラグ 7 つを誰が立てて誰が下ろすか（`239_`）](verification/2.89.md)
- [2.90 `choices` に乗せ替えた後の押下](verification/2.90.md)
- [2.91 会話による好感度の変動（`337_`）](verification/2.91.md)
- [2.92 街の出来事（`338_`）](verification/2.92.md)
- [2.93 街の勢力（`339_`）](verification/2.93.md)
- [2.94 `408_` の取り込みと `138_` / `335_` の切り出し](verification/2.94.md)
- [2.95 ライバル冒険者（`354_`）](verification/2.95.md)
<!-- verification-index: end -->
