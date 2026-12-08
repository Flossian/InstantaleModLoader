# `251_probe_language`

MOD のフックに何語の文が届くかを録る。起動時・言語を選んだとき・設定を保存したとき・世界を開いた後・タイトルへ戻った後の表示言語（`scripts.languages.language`・`app.language`・世界の `language`・config.json の `ui_setting.language`・フォント）、ゲームの訳の表（`translate_dict` / `pattern_dict`）を起動後に1回、`scripts.languages:tr` の初めての入力と出力、LLM への送信の全文とメッセージごとの日本語の字の割合（ほかの MOD が書き換える前と後）、組み直した後の選択肢の文言と spec が対象。出力は `out\language_probe.log` / `out\language_tr.jsonl` / `out\language_prompts.jsonl` / `out\language_choices.jsonl` と、`out\language_probe\` の訳の表（`translate_dict.json` / `pattern_dict.json` / `other_tables.json`）と数のまとめ（`summary.json`）
