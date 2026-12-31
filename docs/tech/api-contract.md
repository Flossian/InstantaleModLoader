# 3.9 ローダ API の契約（`"api"`）

`mod.json` の `"api"` には、その MOD が前提とするローダ API の番号を書く。
番号がローダの対応範囲に含まれない MOD は、コードを読み込む前に適用対象から除外される。
この番号で互換性を保証するのは、TECH に使い方が書いてある API だけ。

## `"api"` の値と挙動

| 条件 | 挙動 |
|---|---|
| `"api"` を書いていない | `1` として扱う（`DEFAULT_API`） |
| ローダの `API` より大きい | 読み込まない。結果は `api-too-new` |
| ローダの `MIN_API` より小さい | 読み込まない。結果は `api-too-old` |
| MOD からローダの番号を参照する | `ctx.api`（下位互換のための分岐が必要なとき） |

`API` は、互換性が失われる変更のときだけ上げる。
配布物のバージョン `__version__` は別の番号で、これが上がっても MOD が動作しなくなるとは限らない。

| `API` を上げる変更 | 上げない変更 |
|---|---|
| `ctx` のメンバを削除・改名 | `ctx` にメンバを追加 |
| 引数の順序・意味を変更 | 省略可能なキーワード引数を追加 |
| 既定値の変更（`alias_scan` / `required` など） | ログの書式の変更・内部のリファクタリング |
| `on_ready` のキーの決め方の変更 | `__version__` だけの更新 |
| `ui.Screen` の引数の変更 | ローダのモジュール（`ui` / `frames` / `state` など）への関数・クラスの追加 |
| | 動作の誤りの修正 |
| | 連携 API の追加（新しいモジュール、既存のものへの関数・種類の定数・省略可能なキーワード引数） |

## 互換性を保証する範囲

外部の MOD が使ってよいのは、次の4種類。

| 範囲 | 節 |
|---|---|
| `apply(ctx)` に渡る `ctx` | [§3.1](mod-basics.md) / [§3.6](lifecycle.md#36-1回だけの初期化ctxon_ready) / [§3.8](settings.md#38-gui-から変えられる設定ctxconfig) / [§3.11](files.md) |
| `mod.json` のキー | [§3.1](mod-basics.md) / [§3.2](load-order.md#32-適用順) / [§3.8](settings.md#38-gui-から変えられる設定ctxconfig) / §3.9 / [§3.12](settings.md#312-mod-同梱の設定画面tool) |
| 共通モジュール: `ui` / `frames` / `llm` / `state` / `jobs` / `modnpc` / `modfacility` / `prices` / `sounds` / `imagegen` / `npcs` / `saves` / `facts` | [§5](../TECH.md#5-共通モジュール) |
| 使い方が書いてある連携 API（下の一覧） | [§3.2.3](shared-code.md) / [§3.3](load-order.md#33-同じ処理を複数の-mod-が変更するとき) |

連携 API の一覧:

- 戦闘・アイテム・値段: `battles` / `battle_effects` / `combat` / `defeat` / `abilities` / `equipment` / `items` / `prices` / `value_limits`
- 会話・キャラクター: `talks` / `talk_affinity` / `talk_summary` / `expressions` / `npcs` / `outfits` / `absences` / `bonds` / `showdown`
- 依頼: `board` / `quest_bands` / `quest_claims` / `quest_clients` / `quest_ends` / `quest_generation`
- 街・店・宿・犯罪: `arrivals` / `approach` / `town_events` / `factions` / `rumors` / `shopping` / `shop_lineup` / `shop_info` / `stays` / `holdings` / `wanted` / `guards` / `confinement` / `crimes`
- 画面: `choices` / `panels` / `hud` / `hudicons` / `sheet_text` / `status_text` / `twin_windows` / `companions`
- イベント・セーブ・文字列: `durations` / `dates` / `loads` / `saving` / `saves` / `save_lookup` / `ids` / `text_filters`
- LLM: `llm` の `on_request` / `send_targets` / `edit_turn` / `extend_structure`
- メモリ: `gctuning` の `objects`

これ以外は内部の実装で、予告なく変更する。
名前の先頭に `_` が付くものと、`recon.py`・`patch_registry.py` の関数（調査用）も内部の実装に含む。

## 次の API（v2.0.0）で外すもの

互換性を保証する API は、同梱の MOD が使わなくなっても、すぐには削除しない。
代替の API を用意して移行を促し、削除は `API` を上げる v2.0.0 でまとめて行う。
v2.0.0 を作成するときは、次の表の API を削除し、`MIN_API` を上げる。

| 削除するもの | 代替 | 削除するまでの動作 |
|---|---|---|
| `ui.refresh_choices_after_load(ctx, write, tries, interval)` | `choices.provide`（[§3.3.14](choices.md)） | 従来どおり動作する。呼び出しのたびに WARN をログに書く。テストは `test_ui_after_load.py` |
| `choices.provide(presses=...)`（マークのキーの接頭辞で、押されたボタンの処理を振り分ける）と、マークを引き継ぐ機能（`record_marks` / `restore_marks`） | `offer` / `screens` / `claim` と `choices.Choice` の `on_press`（[§3.3.14](choices.md)） | 従来どおり動作する。`presses=` を渡した登録のたびに WARN をログに書く。`check_mods.py` が `note` で報告する（[§2.3](workflow.md#23-静的検査toolscheck_modspy)） |
| `choices.provide(trim=...)`（すべての MOD の `refresh` の後に、選択肢の一覧からボタンを取り除く） | `claim`（画面の選択肢を、自分のボタンだけにする） | 同上 |
| `ui.Screen.prune_stale(buttons, labels)`（マークが失われた自分のボタンを取り除く） | `choices.provide(labels=...)` | 従来どおり動作する |
| `modfacility.maintain_buttons(app)` / `modfacility.press(app, index)`（施設の選択肢を MOD が自分で構築する・押下を処理する） | 連携 API が、選択肢の再構築のたびに施設の選択肢を構築する（[§5.8](modfacility.md)） | 呼び出すと、その場で再構築する・押下を処理する |
| `llm.text_limit(local_chars, path)` / `llm.runs_bundled_llm(path)`（同梱の llama.cpp を使うときだけ、文を切り詰める） | 切り詰めずに渡す。同梱の llama.cpp のコンテキスト長 16384 に収まる（[§5.3](llm.md#53-llm-の共通モジュールllm)） | 従来どおり動作する |
| `tools\rebalance_saved_bgm.py` の `--worlds`（`world_data.json` がある `worlds` フォルダを指定する） | `--saves`（書き込み先はセーブの `savedata.json`） | 同じ親フォルダの `saves` フォルダを指定したものとして扱い、WARN を表示する。テストは `test_rebalance_saved_bgm.py` |
| `ui.language()`（en 以外の言語では、すべて ja を返す） | 画面の言語は `i18n.locale()`、セーブや世界のデータに書き込む文字列の言語は `i18n.context().world`（[§5.17](i18n.md)） | 従来どおり動作する。MOD ごとに1回、WARN をログに書く。テストは `test_i18n.py` |
| `battle_effects.language()`（`ui.language` と同じ値を返す） | 同上 | 同上 |

`--worlds` 以外の WARN は `modloader.log` に出力し、呼び出した MOD の名前と移行先を書く。

## 次の API（v2.0.0）で変えるもの

既定値や動作の変更は、修正していない MOD の挙動も変えるので、これも v2.0.0 でまとめて行う。

| 変えるもの | 現在 | v2.0.0 での値 | v2.0.0 までの対応 |
|---|---|---|---|
| `ctx.wrap` の `safe` の既定 | `False`。フックで発生した例外は、ゲームに伝播する | `True`。フックで発生した例外を、ゲームに伝播させない。伝播させたいラッパーには `safe=False` を指定する | ラッパーごとに `safe=True` を指定する（[§3.1.5](mod-basics.md#315-safetrue-のフォールバック)） |

既定にすると例外の発生に気付きにくくなるので、デバッグモードのときに例外をゲームの本文の欄に表示する機能と同時に導入する。

## 設計の理由

| 設計 | 理由 |
|---|---|
| 互換性を保証する範囲を文書で定める | 定めていないと、ローダの作者は内部の変更のつもりで変え、それを使っていた MOD が動作しなくなる |
| ローダ API の番号は宣言させ、ゲームのバージョンは宣言させない | ゲームのバージョンは確実に取得できず、依存する対象が存在するかは実行時に判定できる（`UNRESOLVED`）。ローダ API の番号は確実に取得でき、既定値の変更のような意味の変更は `hasattr` では検出できない |
