# `136_cloud_model_override`: クラウドのモデルを差し替える

ゲームの一覧に無い OpenAI / Claude / Gemini のモデル（GPT-6.3 Astra・GPT-6.1 Terra・Claude Opus 5.6・Claude Sonnet 5.6・Gemini Helium など）で遊ぶ。
Claude Sonnet 5.5・Opus 5.5・Fable 5.1 と GPT-6.1 Sol・GPT-6 Astra・GPT-5.6 系、Gemini 3.5 Flash・3.1 Pro などは、ゲームの一覧に入っているので、ゲームの設定画面で選ぶ（この MOD の一覧には載せない）。
ゲームには一覧のモデルを選ばせたまま、送る直前にモデル名を差し替える。
差し替え先が受け付けない引数も、送る前に直す。
プロンプトキャッシュのマークの置き方も、ここで選べる。
差し替えていなくても、Gemini・Claude で起きるゲームの不具合のいくつかを直す（「仕組み」の節）。

## ゲーム側で選ぶもの

差し替えは同じプロバイダの中だけで行う。
OpenAI のモデルを Claude に、Claude のモデルを Gemini に、といった変え方はできない。
ゲームはプロバイダごとに別のクライアント（`openai.OpenAI` / `anthropic.Anthropic` / `google.genai.Client`）で送り、API キーも別だから（GAME.md「プロバイダは1つだけ import される」）。
先にゲームの設定画面で、使いたい側のプロバイダを選んで API キーを入れておく。

| 使いたいモデル | ゲームの設定画面 | この MOD の設定 |
| --- | --- | --- |
| OpenAI（GPT-6.3 Astra・GPT-6.1 Terra など） | プロバイダは OpenAI、キーは OpenAI の API キー。モデルは OpenAI の一覧のどれでもよい（`gpt-5.5` を推奨。effort `none` の速い経路を組み立てる） | 「OpenAI API」の「実際に送るモデル」。既定は `off` なので必ず選ぶ。一覧に無いモデルは「一覧に無いモデル」にモデル ID を書く |
| Claude（Claude Opus 5.6 / Sonnet 5.6 / Fable 5.2 / Haiku 5.5 など） | プロバイダは Claude、キーは Anthropic の API キー。モデルは Claude の一覧のどれでもよい（MOD なしのゲームの既定は `claude-sonnet-5`） | 「Claude API」の「実際に送るモデル」。既定は `off` なので必ず選ぶ |
| Gemini（Gemini Helium / Gemini 4 Carbon / Hydrogen など） | プロバイダは Gemini、キーは Gemini の API キー。モデルは Gemini の一覧のどれでもよい（Gemma 以外を推奨） | 「Gemini API」の「実際に送るモデル」。既定は `off` なので必ず選ぶ |

ゲーム側を OpenAI にしたまま Claude の欄だけ設定しても、何も起きない。
Claude の送信が1度も走らないため。
使わない側の欄は既定のままでよい。
その SDK が読み込まれなければ、フックも適用されない。

## 設定

設定画面は「OpenAI API」「Claude API」「Gemini API」「共通」の見出しで分かれている。

### OpenAI API

| 設定 | 既定 | 意味 |
| --- | --- | --- |
| 実際に送るモデル | `off` | 一覧（ゲームの一覧に無いモデルだけ）から選ぶ。`off` で差し替えない |
| 一覧に無いモデル | 空 | モデル ID を書けば一覧より優先 |
| 推論量 | `keep` | 差し替えるときだけ効く。`keep` はゲームの値のまま（gpt-5.5 などを選んでいれば `none`）。Astra と GPT-6.1 Sol へ差し替えるときは `low` 以上で送る |
| プロンプトキャッシュ | 前回と同じ所まで控える | ゲームのまま / 使わない。GPT-5.6 以降だけに効く。「プロンプトキャッシュ」の節 |

### Claude API

| 設定 | 既定 | 意味 |
| --- | --- | --- |
| 実際に送るモデル | `off` | 一覧（ゲームの一覧に無いモデルだけ）から選ぶ。`off` で差し替えない |
| 一覧に無いモデル | 空 | 書けば一覧より優先 |
| 推論量 | `low` | `output_config.effort`。差し替えるときだけ効く。思考を切れないモデル（Opus 5.6・Sonnet 5.6 など）へ差し替えるなら、low にしないと応答が遅い |
| プロンプトキャッシュ | 5分 | 前回と同じ所までをその時間だけキャッシュさせる。1時間 / 使わない。「プロンプトキャッシュ」の節 |

### Gemini API

| 設定 | 既定 | 意味 |
| --- | --- | --- |
| 実際に送るモデル | `off` | 一覧（ゲームの一覧に無いモデルだけ）から選ぶ。`off` で差し替えない |
| 一覧に無いモデル | 空 | 書けば一覧より優先 |
| 思考の段階 | `keep` | `thinking_level`。差し替えるときだけ効く。`keep` はゲームの値のまま（ゲームで Gemini 3.5 Flash などを選んでいれば「思考しない」。タイトル画面には `budget 0` と出る）。差し替え先が受けない値は近い段階で送る（Gemini 4 Carbon / Hydrogen と Gemini 3.8 Flash は `minimal` を受けないので `low`、`xhigh` を受けるのは Gemini Helium と Gemini 4 Hydrogen だけ） |

### 共通

| 設定 | 既定 | 意味 |
| --- | --- | --- |
| 差し替えをログに出す回数 | 3 | `out\modloader.log`。効いているかの確認用。応答の入力・キャッシュの書き込み・読み出しの数も同じ回数だけ出す（Claude はキャッシュを使うときだけ） |
| タイトル画面に使うモデルを出す | オン | タイトル画面の右上に「LLM: Claude Haiku 5.5 / effort: medium」のように、実際に送っているモデルと推論量（Gemini は思考の段階）を1行出す。推論量の設定が `keep` のときは、ゲームが組む値を差し替え先が受ける値に寄せて出す（OpenAI の gpt-5.5 などなら none、Claude の Sonnet 5.5・Opus 5.5・Fable 5.1・Fable 5 なら low、Gemini を Gemini 4 Carbon へ差し替えるなら low）。ゲームが推論量を付けない Claude のモデル（Sonnet 5 など）では、API の既定を「high（既定）」のように出す。推論量を送らないモデル（Claude Haiku 4.5 など）では付かない。ゲームが API キーでクラウドを使っていて、そのプロバイダをこの MOD で差し替えているときだけ出る（差し替え先が `off` のときは出ない。ローカルの LLM のモデル名は、この設定に関係なくローダが出す）。ローダの版の行の下に並ぶ |
| 差し替えていないときも出す | オフ | 上の欄がオンのときだけ効く。ゲームが API キーで OpenAI / Claude / Gemini を使っていれば、差し替えていなくても、ゲームで選んだモデル（モデル ID）とゲームが送る推論量を同じ形で出す。推論量の設定は差し替えるときだけ効くので、ここではゲームの値を出す |

一覧の中身（画面には名前で出る。ログと「一覧に無いモデル」の欄はモデル ID）:

| プロバイダ | 名前 | モデル ID |
| --- | --- | --- |
| OpenAI | GPT-6.3 Astra | `gpt-6.3-astra` |
| OpenAI | GPT-6.1 Terra | `gpt-6.1-terra` |
| Claude | Claude Fable 5.2 | `claude-fable-5-2` |
| Claude | Claude Opus 5.6 | `claude-opus-5-6` |
| Claude | Claude Sonnet 5.6 | `claude-sonnet-5-6` |
| Claude | Claude Haiku 5.5 | `claude-haiku-5-5` |
| Claude | Claude Opus 5 | `claude-opus-5` |
| Gemini | Gemini Helium | `gemini-helium` |
| Gemini | Gemini 4 Carbon | `gemini-4-carbon` |
| Gemini | Gemini 4 Hydrogen | `gemini-4-hydrogen` |
| Gemini | Gemini 3.8 Flash | `gemini-3.8-flash` |
| Gemini | Gemini 3.6 Flash | `gemini-3.6-flash` |
| Gemini | Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` |

一覧に載せるのは、ゲームの一覧に無いモデルだけ。
ゲームの一覧（main_026）に入っているモデルは次のとおり。

- Claude: Sonnet 5.5・Opus 5.5・Fable 5.1・Fable 5・Sonnet 5・Opus 4.8・Opus 4.7・Sonnet 4.6・Haiku 4.5
- OpenAI: GPT-6.1 Sol・GPT-6 Sol・GPT-6 Luna・GPT-6 Astra・GPT-5.6 Sol / Terra / Luna・GPT-5.5・GPT-5.4 系・GPT-4.1 系
- Gemini: Gemini 3.1 Pro Preview・Gemini 3.5 Flash・Gemini 3 Flash Preview・Gemini 3.1 Flash-Lite・Gemma 4 31B / 26B A4B

版5まではこれらも一覧に並べていた。
版6 に上げると、それらを選んでいた設定は `off`（差し替えない）に戻るので、ゲームの設定画面でそのモデルを選ぶ。

OpenAI 互換の別サーバー（任意互換 / Alibaba）も `openai` の SDK を通るので、宛先が `api.openai.com` のときだけ差し替える。
Gemini も同じく、宛先が `generativelanguage.googleapis.com` のときだけ差し替える。

## 仕組み

ゲームのクラウド対応は、選べるモデル名がコード定数として埋まっている（`scripts.hud.hud_option:OptionLLMScreen.get_cloud_llm_list` と `hud_auto_configuration` に同じ表がある）。
一覧に無い名前は設定画面から選べない。

一覧に足すだけでは足りない。
`scripts.llm.request_llm_inference_openai:send_request` がモデル名で API の経路を分けているため。

```
gpt-5 / -mini / -nano                             responses.parse, effort="minimal"
gpt-6.1-sol / gpt-6-astra                         responses.parse, effort="low"
gpt-6-sol / 6-luna / 5.6 系 / 5.5 / 5.4 系 / 5.2 / 5.1   responses.parse, effort="none"
それ以外                                          beta.chat.completions, max_tokens=
```

そこで、ゲームには一覧に在る名前のまま持たせ、送信の直前に差し替える。
フックするのは各 SDK で全リクエストが最後に通る所。

```
openai._base_client:SyncAPIClient.post                     OpenAI
anthropic._base_client:SyncAPIClient.post                  Claude
google.genai._api_client:BaseApiClient.request_streamed    Gemini（ストリーム）
google.genai._api_client:BaseApiClient.request             Gemini（一括）
```

Gemini の SDK はモデル名を URL のパス（`models/<モデル>:streamGenerateContent`）に入れるので、パスのモデル名を書き換える。

### 名前だけでは通らないものを直す

ゲームが組み立てた要求は「ゲームで選んだモデル」向けなので、差し替え先が 400 で断る引数を送る前に直す。

| 差し替え先 | 直すもの |
| --- | --- |
| OpenAI（GPT-5 無印以外） | `effort="minimal"` → `"none"` |
| OpenAI Astra / GPT-6.1 Sol | `effort="none"` → `"low"`（`none` を受け付けない） |
| OpenAI GPT-5 以降 | `temperature` / `top_p` / `top_logprobs` を外す。chat.completions の `max_tokens` → `max_completion_tokens` |
| Claude Opus 4.7 以降 / Sonnet 5 以降 / Haiku 5.5 / Fable | `temperature` / `top_p` / `top_k` を外す。`thinking` の `enabled`（budget_tokens）→ `adaptive` |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Fable 5 / Fable 5.1 / Fable 5.2 | 上に加えて `thinking: disabled` を外す（思考を切れない） |
| Claude Sonnet 5.5 | 「Opus 4.7 以降」の行に加えて `thinking: disabled` → `between_tools`（同じく思考を切る指定） |
| Claude Opus 5 / Sonnet 5.5 / Haiku 5.5 | 推論量が `xhigh` / `max` のときは思考を切る指定を受け付けないので、`thinking: disabled` を外す |
| Claude Opus 5.6 / Sonnet 5.6 / Opus 5.5 / Sonnet 5.5 / Fable 5.1 / Fable 5.2 | `tool_choice` の `any` / `tool` → `auto` |
| Sonnet 5.5 以外（ゲームで Sonnet 5.5 を選んでいるとき） | ゲームが送る `thinking: between_tools` → `disabled`（思考を切れないモデルには外す。Haiku 5.5 などは `between_tools` を断る） |
| Claude Haiku 4.5 | `output_config.effort` を外す（受け付けない） |
| Gemini 3.5 Flash-Lite / 3.8 Flash / 4 Carbon（ゲームで 3.5 Flash などを選んでいるとき） | ゲームが送る `thinking_budget: 0`（思考しない）を外し、いちばん浅い段階で送る（3.5 Flash-Lite は上限 0 を断る。3.8 Flash・Carbon は受けるか確かめられていないので外す）。Gemini Helium・Gemini 4 Hydrogen・3.6 Flash は上限 0 を受けるので、そのまま送って思考せずに答えさせる |
| Gemini 4 Carbon / Hydrogen / Gemini 3.8 Flash（ゲームで Gemma を選んでいるとき） | ゲームが送る `thinking_level: minimal` → `low`（`minimal` を受け付けない） |
| Gemini 3.8 Flash ほか（思考の段階を指定したとき） | 差し替え先が受けない段階は近い段階へ（`xhigh` → `high` など）。ゲームが送る上限は外して段階で送る |

一覧に無い名前（「一覧に無いモデル」の欄）には、いちばん厳しい側の直しを適用する。
新しいモデルを試すときに書く欄なので、そちらの方が 400 が起きにくい。

### Claude で依頼が作られないのを直す

MOD なしのゲームを Claude で遊ぶと、依頼の生成（掲示板の「クエストを探す」など）が API に断られ、「リクエストを再実行」が出たまま進まない。
依頼の型が大きすぎて、Claude が出力の形を縛る文法を組めないため（`400 The compiled grammar is too large`）。
ゲームの既定の `claude-sonnet-5` でも起きる。

この MOD は、断られた要求だけ、型の一部（敵のスキルの効果の選び方）を「JSON を文字列で書く欄」に置き換えて送り直し、返ってきた文字列を元の形に戻してからゲームに渡す。
置き換えた型は覚え、同じ種類の次のプロンプトは最初から置き換えて送る。
差し替え先を `off` にしていても、これだけは効く。
ログには `grammar too large; sent with 1 choice(s) as string` の行が出る。

### Claude で世界の生成が何度も送り直しになるのを直す

MOD なしのゲームを Claude で遊ぶと、世界の生成の町の段階で検証エラーが続き、1つの世界で数回〜十数回送り直すことがある。
ゲームの型のうち「この値に限る」欄（区画の `ward`、場所の `location` など）の縛りが、送る途中で外れているため。
Claude は場所の種類に `facility` のような別の値を書けてしまい、ゲームがそれを受け取れない。

この MOD は、送る前にその縛りを戻す。
数の範囲（効果の続くターン数は 3〜5 など）も同じように外れているので、返ってきた数が範囲の外なら、ゲームに渡す前に範囲の端へ寄せる。
差し替え先を `off` にしていても効く。
ログには `const->enum` と `clamped to the type's range` の行が出る。

### Claude の返事が途中で切れて失敗するのを減らす

思考を切れないモデル（Opus 5.6・Sonnet 5.6 など）では、町の生成のような長い返事が途中で切れることがある。
ゲームは長さの上限（`max_tokens`）で切れた返事を送り直さないので、ワールドの生成なら生成ごと失敗する。
思考と、API の中で書き直されて返ってこない出力も上限に数えられるため、返事が上限より短くても起きる。

この MOD の手当ては2つ。

- 思考を切れないモデルへ送るときは、上限を 16384 から 32768 に広げる
- それでも切れたら、同じ要求を上限 32768 で1回だけ送り直す（こちらはどの Claude のモデルでも）

どちらも、JSON の形で答えさせる要求だけが対象。
差し替え先を `off` にしていても効く。
上限を広げるだけでは料金は増えない。
送り直した回は、切れた返事の分の料金も余分にかかる（ゲーム内のコスト表示には入らない）。
ログには `max_tokens 16384->32768` と `reply cut at max_tokens` の行が出る。

### Gemini・Claude で店の品揃えやエピローグの返事が無いのを直す

MOD なしのゲームには、system role だけで組んで送るリクエストが4件ある。
クラウド API で Gemini を使うと、この4件に返答が無く、裏で落ちる。
Claude を使うと、API が system を別の欄へ移すので送る会話（messages）が空になり、`400 messages: at least one message is required` で拒否される。
店では品揃えが作られず、売買の画面が開かないまま止まる。

この MOD はその4件へ最小限の user role を1件足す。
足すのは、user role が1件も無いときだけで、場所は最初の system の直後。
system role の本文には触れない。
GPT 系は system role だけでも返答できるので何も足さず、ローカル（llama.cpp）でも何も足さない。
差し替え先を `off` にしていても効く。
遊び方を変えない不具合の直しなので、切る設定は無い。
ログには `cloud model override: inserted user role for <リクエスト>` の行が出る。

| リクエスト（manager） | 足す user の本文 |
| --- | --- |
| `shop_item_generator_ordinary` | `＜売買する＞` |
| `epilogue_pre_evaluator` | `＜エピローグを評価する＞` |
| `epilogue_generator` | `＜エピローグを生成する＞` |
| `free_facility_summary` | `＜行動記録を要約する＞` |

会話の「家族になろう」への返事（`conversation_become_family_response`）は、MOD なしのゲームでは末尾が NPC の直前の発言（assistant）のまま送られる。
Gemini は NPC の発言で終わるリクエストを `400 Requests ending with a model turn are not supported` で拒否し、Claude も `400 This model does not support assistant message prefill` で拒否して、返事が出ないまま止まる。
「雇いたい」への返事は末尾にボタンの文言が user として付くので、この MOD は同じように末尾へ user の `家族になろう`（英語表示では `Let's be family.`）を1件足す。
末尾がもう user なら足さない。
こちらは Gemini・Claude に限らず、GPT 系とローカルでも足す（末尾が NPC の発言のままだと、返事でなく前の発言の続きとして書かれうるため）。
こちらも切る設定は無い。
ログには `cloud model override: appended user turn for conversation_become_family_response` の行が出る。

この直しは、元は `406_user_role_fix`（MoririnJP 様の提供を共同で仕上げた MOD）だった。
406 は取り込み済みとして無効にしてあり、デバッグモードのときだけ読み込まれる。
両方が動いても、user role がもうあるリクエストには足さないので二重には足さない。

## プロンプトキャッシュ

前のプロンプトと同じ部分をキャッシュしておき、次のプロンプトでその分の入力を安く読ませる仕組み。
ゲームのプロンプトは毎回の状況を末尾に足して組み直すので、前のプロンプトと同じなのは先頭の部分だけになる。
この MOD は、前のプロンプトと先頭から同じだった所までにマークを置く。
最初の1回は比べる相手が無いのでマークを置かず、2回目からキャッシュに書き込み、3回目から読む。

### OpenAI API

GPT-5.6 以降（GPT-6 系を含む）だけに効く。
既定は「前回と同じ所まで控える」。
GPT-5.5 以前は書き込みの割増しが無く、先頭が同じなら自動でキャッシュするので、どれを選んでも何もしない。

| 設定 | 動き |
| --- | --- |
| ゲームのまま | OpenAI がプロンプトの末尾に自動でマークを置く。末尾は毎回変わるので当たらず、入力のほぼ全部を毎回 1.25 倍で払う |
| 使わない | マークを置かない。キャッシュも割増しも無くなり、ゲームのままより入力の料金が約2割下がる |
| 前回と同じ所まで控える | 同じ部分を 1.25 倍で書き込み、次からは 0.1 倍（GPT-6.3 Astra・GPT-6.1 Sol・GPT-6.1 Terra は 0.05 倍）で読む。キャッシュは最後に使ってから30分残る |

### Claude API

ゲームは Claude へキャッシュの指定を送らないので、「使わない」が MOD なしのゲームと同じ。
既定は「5分」。
「実際に送るモデル」を `off` にしていても効く。

| 設定 | 書き込む回 | 当たった回 |
| --- | --- | --- |
| 5分 | 入力の 1.25 倍 | 入力の 0.1 倍（Opus 5.6・5.5 と Sonnet 5.6・5.5 は 0.05 倍、Fable 5.1 と Fable 5.2 は 0.025 倍） |
| 1時間 | 入力の 2 倍 | 同上 |

### Gemini API

設定は無い。
Gemini Helium と Gemini 4 は Google が同じ部分を自動でキャッシュする（暗黙のキャッシュ）だけで、マークを付ける指定を受け付けないので、この MOD は何もしない。

保持の時間は当たるたびに延びる。
「1時間」が得になるのは、同じプロンプトの間が5〜60分空く回が、書き込み3回につき2回より多いとき。
ふだんの遊び方ではプロンプトの間はほとんど5分未満なので、「5分」の方が安い（下の「効果の目安」）。

### 効果の目安

入力の料金を、キャッシュ無しを 100 として比べた。

| 設定 | 入力の料金 | 測り方 |
| --- | --- | --- |
| OpenAI「ゲームのまま」（GPT-6 Luna） | 約 125 | 実機で会話5ターン。19回で当たりは0回 |
| OpenAI「使わない」 | 100 | キャッシュも割増しも無い |
| OpenAI「前回と同じ所まで控える」（GPT-6 Luna） | 約 82 | 実機で会話5ターン。30回 |
| Claude「5分」（Sonnet 5.5） | 約 84 | 実機で会話5ターン。28回 |
| Claude「5分」 | 約 88 | 18日分のプロンプトの記録 5,055件で試算 |
| Claude「1時間」 | 約 95 | 同上 |

- 実機の5ターンは、書き込みの割合が大きく出る。
  長く遊ぶほど読み出しが増えて下がる
- 試算は、ゲームが残したプロンプトの記録を時刻の順に並べ、この MOD と同じ置き方でマークを置いて数えた。
  記録の中で、同じキャッシュを次に使うまでの間は、5分未満が 1,019回、5〜60分が 157回、60分超が 81回だった
- プロンプトの種類によっては、キャッシュが読まれずに終わってキャッシュ無しより少し高くなるものもある。
  合わせると上の数字になる

### 効かない場合

- 同じ部分がモデルごとの最小の長さに足りないプロンプトには、マークを置かない（OpenAI は 1,024 トークン、Claude は 512〜4,096 トークン）
- 効いているかは `out\modloader.log` の `usage:` の行で見る。
  2回目以降の `cache read` が 0 より大きければ当たっている。
  書き込みばかりで読み出しが 0 のままなら「使わない」に戻す

ゲーム内のコスト表示は、当たった分の値引きは入るが、書き込みの割増しは入らない。

## 困ったとき

| 症状 | 見るところ |
| --- | --- |
| 差し替わっていない | ログに `cloud model override: [...]` の行が出ているか。出ていなければ、ゲーム側のプロバイダとこの MOD で設定した側が合っていない（「ゲーム側で選ぶもの」）か、ゲームがローカル LLM で動いている |
| API がモデル名を知らないと返す | 一覧に無いモデルの欄の綴り。API キーの側でそのモデルが使えるかも見る |
| Claude で「リクエストを再実行」が出たまま依頼が作られない | ログに `grammar too large; sent with` の行が出ているか。`grammar still too large` が出ていれば、置き換えても文法が大きすぎた。そのプロンプトの種類（ログの `random_quest_generator` など）を添えて報告する |
| Claude でワールドの生成が `Claude JSON generation stopped: max_tokens` で失敗する | ログに `reply cut at max_tokens again` の行が出ているか。出ていれば、送り直した返事も切れた。もう一度生成するか、推論量を下げるか、Haiku 5.5 など思考を切れるモデルにする |
| Gemini・Claude で店の品揃え・エピローグ・自由施設の要約が返ってこない | ログに `inserted user role` の行が出ているか。出ていなければ、送信モジュール名に `gemini` も `claude` も含まれていない。上の4件以外のリクエストは対象外（ゲームの `output_data` の記録で user role が無いのはこの4件だけだった。85 種を確認） |
| 家族になろうへの返事が出ず `Requests ending with a model turn` か `assistant message prefill` の 400 が出る | ログに `appended user turn` の行が出ているか。出ていなければ、この MOD が無効 |
| 前の版で `406_user_role_fix` を使っていた | この MOD に取り込んだ。406 は取り込み済みとして無効になる。この MOD を切って 406 だけ使っていたなら、この MOD を有効にする |
| 前の版で設定「Gemini・Claude で返事の無いリクエストを直す」をオフにしていた | この設定は外し、補いはいつも効くようにした。406 を切っていた環境では、この設定がオフで引き継がれていた。残っていた値はローダの設定画面を開いたときに消える |
| 400 で引数を断られる | ログの `fixed:` に何が載っているか。ゲームが新しい引数を送り始めた可能性がある。エラー文にある引数名を添えて報告する |
| 応答が遅い | 推論量を下げる（OpenAI は `none`、Claude は `low`、Gemini は `low` か `minimal`）。Astra と GPT-6.1 Sol は `none` にできないので、速さが要るならゲームの設定画面で GPT-6 Luna / GPT-6 Sol を選ぶか、GPT-6.1 Terra へ差し替える。Gemini 4 Carbon / Hydrogen は `minimal` にできないので、速さが要るなら Gemini 3.6 Flash / 3.5 Flash-Lite へ差し替える |
| 版6 に上げたら差し替わらなくなった | 一覧から外したモデル（ゲームの一覧に入ったもの）を選んでいた。ゲームの設定画面でそのモデルを選ぶ。ログの `settings:` の行に、使えなくなった値が出ている |
| Gemini 4 Argon を選んでいたのに Gemini 4 Carbon になっている | Google が 2026-12-15 に Argon の提供を終えたので、一覧から外した。Argon を選んでいた設定は、Google が案内している後継の Carbon に切り替わる。ほかのモデルにするなら「実際に送るモデル」で選び直す |
| Gemini で `429 You exceeded your current quota` が出て「リクエストを再実行」になる | Gemini の API キーの割り当てを使い切った。無料枠は1モデルあたり1日の回数に上限があり（Gemini 4 Hydrogen は20回）、Gemini 4 Carbon は無料枠では使えない。ログの `stall guard` の行にエラー文が出る。翌日まで待つか、別のモデルへ差し替えるか、有料枠のキーにする |
| ゲーム内のコスト表示が合わない | 仕様。価格はゲームが選んだモデルの単価で計算される（表示だけで、実際の課金には関わらない） |
