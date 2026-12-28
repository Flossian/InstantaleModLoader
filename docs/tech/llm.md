# LLM

会話の要約リクエストに指示文と応答のフィールドを追加するなら [§3.3.16](talk.md#3316-会話の要約リクエストに判定を追加するtalk_summary)、ゲームのプロンプトの特定の位置を検索して書き換えるなら [§5.18](prompts.md) を使う。

| 目的 | 使うもの | 節 |
|---|---|---|
| リクエスト名で対象を選び、文や返却型のフィールドを追加する | `llm.on_request` | §3.3.42 |
| リクエスト名によらず、送信するすべての本文を書き換える | `llm.wrap_outgoing` | §5.3 |
| プロンプトを作る関数をフックする | `llm.wrap_prompt` | §5.3 |
| MOD から LLM を呼び出す | `llm.ask` | §5.3 |
| 応答から JSON・真偽値・整数を取得する | `llm.parse_json` / `llm.truthy` / `llm.whole` | §5.3 |
| ゲームが本文に追加する1行を書き換える・表示しない | `text_filters.on` | §3.3.31 |

## 3.3.42 リクエストの書き換え（`llm.on_request`）

リクエスト名（`manager_name`）で対象を選び、messages と返却型を書き換える。
送信関数はローダが1か所でフックするので、MOD は自分でフックせず、処理を登録する。

```python
def add_rule(req):                                   # 送信前に呼ばれる。req は llm.Request
    return llm.edit_turn(req.message, lambda text: text.rstrip() + "\n\n" + RULE)

llm.on_request(OWNER, ctx, add_rule, managers=("referee_attack",),
               targets=llm.send_targets("llm_manager_battle"), after=fn2, write=write)
llm.off_request(OWNER)
```

### `on_request` の引数

`fn` と `after` の少なくとも一方を渡す。

| 引数 | 内容 |
|---|---|
| `fn(req)` | 送信前に呼ばれる。新しい messages のリストを返すか `req.message` に代入すると、それを送信する。返却型は `req.structure` に代入して変更する。None を返し、代入もしなければ変更しない |
| `managers` | 対象のリクエスト名。None（すべて）・名前1つ・名前のコレクション・`fn(manager_name) -> bool` |
| `targets` | 対象の送信関数。`send_targets(...)` で選ぶ。None ならすべて。日本語用の名前を渡すと、言語別のモジュールにある同じ関数にも適用される。`LANGUAGE_SEND_TARGETS` の名前を渡すと、その言語だけに適用される |
| `after(req)` | 応答を受け取った後に呼ばれる（例外のときは呼ばれない）。`req.result` が応答。応答の参照と、オブジェクトの内容の変更はできるが、戻り値を別のオブジェクトに差し替えることはできない |
| `write` | MOD のログ関数。`fn` / `after` で発生した例外を WARN として出力する |
| `late` | `True` なら、`late` でない登録の `fn` をすべて呼んだ後に呼ぶ（[§5.18](prompts.md)） |
| `first` | `True` なら、`after` をほかの登録の `after` より先に呼ぶ。応答の値を差し替え、後の MOD にその値へ追記させるときに使う（1.25.0） |

### `req`（`llm.Request`）

| 属性 | 内容 |
|---|---|
| `manager_name` | リクエスト名。文字列でなければ None |
| `message` | 送信する messages。先に呼ばれた MOD の書き換えを反映した値 |
| `structure` | 返却型。`ns` のリクエストでは None で、代入すると WARN を出力し、その `fn` の変更を取り消す |
| `ns` | `send_request_with_no_structure` で送信するなら `True` |
| `target` | フックした送信関数の名前 |
| `part` | 日本語用の送信関数の名前（`target` を日本語用のモジュールの名前に変換した値） |
| `provider` | プロバイダ名 |
| `result` | 応答（`after` で参照する） |
| `memo` | `fn` から `after` へ値を渡す辞書。キーは登録元の名前にする |
| `app` | 実行中の app |
| `lang` | プロンプトの本文の言語コード。追加する文と検索するアンカーの言語は、この値で選ぶ |
| `send_lang` | 送信関数の言語コード。出力言語の指示を追加するかは、この値で決める。`borrowed` のとき以外は `lang` と同じ |
| `borrowed` | 日本語用の関数が、`lend_senders` で貸し出された言語別の送信関数を使って送信したなら `True`。このとき `lang` は `ja` |

### 送信関数を選ぶ（`llm.send_targets`）

`llm.send_targets(*modules, ns=None)` は、条件に一致する送信関数の名前のタプルを返す。
送信関数の名前の文字列を MOD に書かずに指定できる。

| 引数 | 内容 |
|---|---|
| `modules` | `llm_manager` / `llm_manager_battle` / `llm_manager_world_generate` / `llm_manager_character_create`。省略するとすべて。未定義の名前は `ValueError` |
| `ns` | None なら両方、`True` なら `send_request_with_no_structure` だけ、`False` なら `send_request` だけ |

### messages の1件を書き換える（`llm.edit_turn`）

`llm.edit_turn(message, edit, *, role="system", last=False, unless=None)` は、1件の本文を書き換えた messages のコピーを返す。
書き換えなかったときは None を返す。

```python
llm.edit_turn(message, rule)                                                     # 先頭の system の末尾に追加する
llm.edit_turn(message, lambda text: text + NOTE, role="user", last=True, unless=MARK)   # 最後の user に1度だけ追加する
```

| 引数 | 内容 |
|---|---|
| `edit(content)` | 本文を受け取り、新しい本文か None を返す。None ならその発言を変更せず、次の発言で呼ばれる。それ以外の型を返すと `TypeError` |
| `role` | 対象の role。None なら role で絞り込まない |
| `last` | `True` なら末尾から検索する |
| `unless` | この文字列を含む発言が1つでもあれば、書き換えずに None を返す。重複して追加しないために使う |

- 書き換わるのは、`edit` が新しい本文を返した最初の1件だけ
- ゲームが保持する list と dict は変更しない。ゲームは同じ list を再利用することがあり、直接変更すると送信のたびに文が重複して追加される

### 返却型にフィールドを追加する（`llm.extend_structure`）

`llm.extend_structure(structure, fields, *, replace=False, name=None, missing=None)` は、フィールドを追加したサブクラスを返す。
追加できなければ None を返す（型の作成に失敗したときは、ローダのログに記録する）。

```python
child = llm.extend_structure(structure, {"expression": (str, Field(..., description="..."))})
```

| 引数 | 内容 |
|---|---|
| `fields` | `{"フィールド名": 型}`（必須のフィールド）か `{"フィールド名": (型, 既定値か Field)}` |
| `replace` | `False`（既定）なら、元の型に同名のフィールドがあるとき None を返す。`True` なら上書きする。元の説明と既定値を残すには、`Field` に指定する |
| `name` | サブクラスの名前。省略すると元の型と同じ |
| `missing` | `{"フィールド名": 値}`。応答にフィールドが無いとき、または null のときに代入する値（1.25.0）。指定しないと、追加したフィールドが1つ欠けただけで応答全体が検証エラーになる。送信するスキーマは変わらず、フィールドは必須のまま |

- 元の型のサブクラスなので、ゲームは追加したフィールドを無視し、元の型と同じように扱える
- 追加したフィールドは、スキーマの文と grammar の両方に反映される
- 同じ型と同じ `fields` の組み合わせには、作成済みの型を返す。キャッシュするのは直近の 64 組（`llm.EXTENDED_LIMIT`）
- 応答から追加したフィールドを除き、元の型に戻すには `talk_summary.restore(raw, structure, added)` を使う（[§3.3.16](talk.md#3316-会話の要約リクエストに判定を追加するtalk_summary)）

### 制約

- 日本語の文を追加・検索する MOD は、`req.lang` に応じた言語の文を用意する。英語表示では、英語のプロンプトが英語用の送信関数で送信される（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）
- messages は list、返却型は型（`type`）だけを受け付ける。それ以外の値は WARN を出力し、その `fn` の変更を取り消す
- ローカル実行でも適用される。クラウドだけに適用するには、`fn` の中で `llm.is_local_runtime()` を確認する
- 登録は登録元ごとに1つ。同じ登録元で再度登録すると、前の登録を置き換える
- 次の処理は `on_request` では実装できないので、送信関数を自分でフックする: 失敗したら元のリクエストで再送する、応答のオブジェクトを差し替える、別の名前や型で再送する（実装例は `153_`）

### 設計の理由

| 実装 | 理由 |
|---|---|
| `fn` は登録の新しい順、`after` は古い順に呼ぶ。`late` の `fn` は最後に、登録の新しい順で呼ぶ。`first` の `after` は最初に呼ぶ | MOD が個別にフックを重ねたときと同じ順になる（[§3.3.21](loads.md#3321-ゲームのイベントの前後に処理を追加するloads--durationson_days--arrivalson--quest_ends--saving)） |
| 全 MOD の適用後に、最も外側のラッパーとしてフックする | ゲームが送信関数を作り直しても、登録した順にフックし直すので、最も外側のままになる |
| 1回のリクエストに1度だけ適用する | 送信関数は、言語のラッパーと別名によって入れ子に呼ばれることがある |
| `fn` / `after` の例外は記録して処理を続け、例外が発生した `fn` の変更は取り消す | 1つの MOD の例外で、リクエスト全体を失敗させない |
| 送信中は `llm.current_request()` が `req` を返す | 内側で実行される `wrap_outgoing` の書き換えが、リクエスト名と言語を参照できる |

検査は `test_window_c9.py`。

## 5.3 LLM の共通モジュール（`llm`）

### 送信するすべての本文を書き換える（`wrap_outgoing`）

送信経路によらず、送信する本文を1つの関数で書き換える。
渡されるのは本文の文字列だけなので、リクエスト名や返却型が必要なら `on_request`（§3.3.42）を使う。

```python
from instantale_modloader.llm import wrap_outgoing

def rewrite(texts, site):
    """texts は、1回の推論で送信する本文のリスト。変更しないなら None を返す。"""
    return [t.replace("前", "後") for t in texts]

hooks = wrap_outgoing(ctx, rewrite, label="my mod")
hooks.armed()          # 現在存在する対象の名前（起動直後は、クラウドの送信関数の別名がまだ無い）
```

`rewrite` は `texts` と同じ長さのリストを返す。
長さが異なれば WARN を出力して戻り値を無視し、例外が発生したら元の本文をそのまま送信する。
`local` / `cloud`（どちらも既定は `True`）で対象の経路を限定する。後から作られた対象をフックしたときは、`on_arm(target)` が呼ばれる。

| 経路 | フックする対象 | `site` |
|---|---|---|
| ローカル | `LlamaCppClient.chat` | `chat` |
| ローカル | `LlamaCppClient._apply_chat_template` | `template` |
| ローカル | `LlamaCppClient._post_with_model_loading_retry` | `payload` |
| クラウド | 4つの LLM モジュールの `send_request` / `send_request_with_no_structure`（`llm.MANAGER_SEND_TARGETS` と `llm.LANGUAGE_SEND_TARGETS`） | プロバイダ名。`send_request_with_no_structure` は末尾に `_ns` が付く |

制約:

- 2回適用されても結果が変わらない書き換えにする。`chat` が戻った後に別のスレッドが送信する経路では、2回適用されることがある。適用済みを示す文字列を本文に残すか、自分の出力を記録しておき、2回目は書き換えない
- ほかの MOD の書き換えとの適用順は保証されない。クラウドでは、先にフックした側が内側になる。ほかの MOD が検索する文字列を壊さないように書く
- 追加する文と検索する文字列の言語は、`llm.request_language()` で選ぶ
- クラウドで渡されるのは、呼び出し側が渡した `message` だけ。送信関数の中で追加される文（Gemini のスキーマの文など）は書き換えられない（GAME.md [§1.8](../game/versions.md#18-クラウドの-llm-では適用されないフック)）

### 送信中のリクエストと言語を取得する

| 関数 | 戻り値 |
|---|---|
| `current_request()` | このスレッドで送信中のリクエスト（`Request`）。送信関数の外なら None |
| `request_language()` | 送信中のプロンプトの言語。送信関数の外なら `prompt_language()` と同じ |
| `prompt_language()` | ゲームが使用しているプロンプトのモジュールの言語。`ja` / `en` / `zh-Hant`。`ru` 表示では `en` |
| `output_language()` | LLM に出力させる言語。画面の言語と同じ（`ru` 表示では `ru`） |

### 言語別のプロンプトのモジュール

英語表示のゲームは、プロンプトを作る関数と送信関数に、`scripts.llm.english` にある同名のモジュールのものを使う。
このとき、日本語用のモジュールの送信関数は None のままになる（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）。
`on_request` と `wrap_outgoing` は両方の送信関数に適用されるので、MOD が言語別に対象を指定する必要は無い。

| 名前 | 内容 |
|---|---|
| `PROMPT_PACKAGES` | 言語コード → パッケージの辞書（`en` → `scripts.llm.english`、`zh-Hant` → `scripts.llm.traditional_chinese`） |
| `BASE_PROMPT_PACKAGE` / `BASE_PROMPT_LANGUAGE` | 日本語用のパッケージ（`scripts.llm`）と言語コード（`ja`） |
| `LANGUAGE_PARTS` | 言語別に存在する4つのモジュールの名前。`llm_manager_free_facility` は含まない |
| `MANAGER_SEND_TARGETS` / `LANGUAGE_SEND_TARGETS` | 日本語用の送信関数の一覧と、言語別の送信関数の一覧 |
| `all_send_targets()` | 上の2つを、日本語用を先にして連結したもの |
| `prompt_module(part="llm_manager", lang=None)` | 言語 `lang` のモジュール `part`。未読み込みなら None。未定義のモジュール名は `ValueError` |
| `manager()` | 日本語用の `llm_manager` のモジュール |
| `target_language(target)` | 対象の言語コード。言語別に存在するモジュールの対象でなければ None |
| `language_target(target, lang)` | 言語 `lang` のモジュールでの対象の名前。関数が存在するかは確認しない |
| `base_target(target)` | 日本語用のモジュールでの対象の名前 |
| `language_targets(target, *, languages=None)` | 日本語用の対象に対応する、言語別の対象のタプル。モジュールが読み込み済みで、関数が存在するものだけを含む。LLM のモジュールが読み込まれる前は空 |

### プロンプトを作る関数をフックする（`prompt_targets` / `wrap_prompt`）

`ctx.wrap("scripts.llm.llm_manager:narrator")` は日本語用の関数だけをフックするので、英語表示では呼ばれない。
英語表示にも適用するには `wrap_prompt` を使う。

```python
from instantale_modloader import llm

# ctx.wrap(TARGET, safe=True)(narrator) の代わりに書く
@llm.wrap_prompt(ctx, "scripts.llm.llm_manager:narrator", safe=True)
def narrator(orig, *args, **kwargs):
    ...

# 対象を個別にフックする場合
for name in llm.prompt_targets("scripts.llm.llm_manager:narrator"):
    ctx.wrap(name, required=False)(narrator)
```

| 名前 | 内容 |
|---|---|
| `wrap_prompt(ctx, target, **kw)` | `target` を `ctx.wrap(target, **kw)` でフックし、言語別のモジュールの同じ関数も `required=False` でフックするデコレータ |
| `prompt_targets(target)` | 日本語用の対象と、読み込み済みの言語別のモジュールの対象のタプル。日本語用が先頭。言語別に存在するモジュールの対象でなければ `(target,)` |

- フックは英語のプロンプトにも適用されるようになる。日本語の文字列を照合・追記するフックは、`prompt_language()` で処理を分岐してから `wrap_prompt` に置き換える
- 英語用のモジュールに無い関数（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）は含まれない。`modloader.log` に `llm: <名前> is not in the <言語> prompts; ...` を1行出力する
- 送信関数を監視するなら `all_send_targets()`、プロンプトの関数を直接呼ぶなら `prompt_module()` を使う

### 日本語用の関数を英語表示で実行する（`lend_senders`）

英語用のモジュールには、ゲームが呼び出すのに定義されていない関数がある（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）。
日本語用の同名の関数で代替するときは、`with` ブロックの間だけ、言語別の送信関数を日本語用のモジュールに設定する（貸し出す）。

```python
from instantale_modloader import llm

with llm.lend_senders("llm_manager", "en"):
    result = llm.manager().colosseum_enemy_generator(*args)
```

| 名前 | 内容 |
|---|---|
| `lend_senders(part="llm_manager", lang=None)` | コンテキストマネージャ。`lang` を省略すると `prompt_language()`。`as` で受け取る値は日本語用のモジュール（無ければ None）。未定義のモジュール名は `ValueError` |
| `lending()` | いずれかのスレッドが貸し出し中なら `True` |
| `lending_here()` | このスレッドが `lend_senders` のブロックの中なら `True` |

- リクエストは、`req.borrowed` が `True`、`req.lang` が `ja` の状態で渡される。出力言語の指示は MOD が追加する（実装例は `151_`）
- ゲームの関数は、関数名と異なるリクエスト名で送信することがある（`colosseum_battle_summarizer` は `guard_battle_summarizer`）。リクエスト名ではなく、呼び出しているスレッドで判別する
- 日本語表示のとき、またはモジュールや言語別の送信関数が無いときは、何も貸し出さない

### 出力の言語の指示

MOD が自分で作るプロンプトは日本語で書き、日本語表示でないときだけ、出力言語の指示を1行追加する。

```python
message = llm.add_language_rule([{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
limit = t.pick({"ja": 120, "en": 300}, _lang=llm.prompt_language())   # 文字数の上限は、言語ごとの値を MOD が持つ。値が無い言語では英語の値
mark = llm.for_language({"ja": "【土地情報】", "en": "【Region information】"})   # 値が無い言語では None
```

| 名前 | 内容 |
|---|---|
| `add_language_rule(message, lang=None, *, source=None)` | 先頭の system（無ければ先頭の user）の末尾に指示を追加した messages のコピー。追加する指示が無いときと、すでに含まれているときは `message` をそのまま返す |
| `language_rule(lang=None, *, source=None)` | 1行の指示。原文の言語と同じなら空文字列 |
| `language_name(lang=None, *, source=None)` | プロンプトに埋め込む言語の名前（`日本語` / `英語` / `繁体字中国語` / `ロシア語`）。表に無い言語は `英語` |
| `for_language(table, lang=None, *, fallback=None)` | `table` から言語 `lang` の値を取得する。無ければ None。`fallback` に言語コードを渡すと、代わりにその言語の値を返す |

`lang` を省略すると、`for_language` は `prompt_language()`、ほかの3つは `output_language()` を使う。
`source` はプロンプトの原文の言語で、省略すると日本語になる。
英語で書いた MOD（`mod.json` の `"source_lang": "en"`。[§5.17](i18n.md)）は次のように渡す。
日本語表示では、日本語で書くよう求める英語の指示が追加され、英語表示では何も追加されない。

```python
message = llm.add_language_rule(message, source=i18n.source_lang(__file__))
```

指示の文面は「入力に在る名前と id は訳さず、そのまま写す。新しく書く文（説明・台詞を含む）と、新しく作る名前は{language}で書く。」。
同じ指示を MOD のプロンプトに重ねて書く必要は無い。
文面を変更するときは、`llm.py` の次の定数を変更する。

| 原文 | 言語の名前 | 表に無い言語 | 指示の文面 |
|---|---|---|---|
| 日本語 | `LANGUAGE_NAMES` | `LANGUAGE_NAME_FALLBACK` | `LANGUAGE_RULE` |
| 日本語以外 | `LANGUAGE_NAMES_EN` | `LANGUAGE_NAME_FALLBACK_EN` | `LANGUAGE_RULE_EN` |

言語ごとの値の定義と取得:

| 値 | 取得方法 | 値が無い言語 |
|---|---|---|
| プロンプトに追加する文 | 日本語の原文をコードに、ほかの言語を `lang/<言語>.json` に書き、`t(原文, _lang=言語)` で取得する（[§5.17](i18n.md)） | 英語 |
| 文字数の上限、語のリスト | コードに辞書で定義し、`t.pick(表, _lang=言語)` で取得する | 英語 |
| 照合に使うアンカー | `for_language(表)`。`prompts`（[§5.18](prompts.md)）でもよい | None。ほかの言語のアンカーでは代替しない |

未確認: 指定した文字数に対して英語の応答が実際に何文字になるか、`ru` 表示での応答の言語（ゲームの指示と MOD の指示の両方がプロンプトに含まれる）。

### MOD から LLM を呼び出す（`ask`）

```python
from instantale_modloader import llm

text = llm.ask(ctx, "mod_my_question", [{"role": "user", "content": "..."}],
               timeout=30, label="my mod", write=write)

structure = llm.create_structure(ctx, "MyAnswer", {"attribute": (str, ...)})
data = llm.ask(ctx, "mod_my_question", message, timeout=30, structure=structure)
```

応答が返るまで呼び出し元のスレッドをブロックするので、バックグラウンドのスレッドから呼ぶ（[§5.5](jobs.md#55-バックグラウンドのワーカーinstantale_modloaderjobs)）。
戻り値は、`structure` を渡すと辞書、渡さなければ文字列になる。
通信エラーなどで応答を取得できなければ None を返す。

| 引数 | 内容と制約 |
|---|---|
| `manager_name` | MOD 専用の名前にする。応答の記録が `output_data/` に名前ごとに保存される |
| `message` | リストで渡す。文字列を渡すと、送信処理の中で `TypeError` になる（GAME.md [§2.12](../game/llm.md)） |
| `timeout` | 必須。待ち時間の目安で、経過しても処理を打ち切らない。経過した時点で `still waiting`、その後に応答が返った時点で `returned after` の WARN を出力する |
| `structure` | `create_structure(ctx, 名前, fields)` で作成した型。`create_structure` は、作成できなければ None を返す |
| `max_tokens` | 指定したときだけ送信関数に渡される |
| `errors` | list を渡すと、送信中に発生した例外が追加される。None が返った原因によって処理を分けるときに使う |
| `write` | MOD のログ関数。所要時間（秒）と結果を1行で出力する |

- 型に `Literal` を使わない。選択肢が空の `Literal[]` は型の作成時に `AssertionError` になり、捕捉されなければゲームが異常終了する。`str` で受け取り、選択肢に含まれる値かを受け取った側で確認する
- 真偽値の項目は `bool` で受け取る。`str` で受け取ると、ローカルのモデルが文章を書き続けて `max_tokens` で途切れることがある（VERIFICATION.md [§3.178](../verification/3.178.md)）
- 打ち切らないのは、ローカルの生成速度が GPU によって何倍も異なるため。打ち切ると、処理の遅い環境では MOD の機能が毎回動作しなくなる（VERIFICATION.md [§3.101](../verification/3.101.md)）
- 送信関数を直接呼ぶ MOD も、同様に打ち切らない

### 応答から値を取得する

```python
data = llm.parse_json(raw)                  # コードフェンスと前置きを除き、辞書を1つ取得する
body = llm.strip_fence(raw)                 # コードフェンスを取り除くだけ（JSON でない文章も受け付ける MOD 用）
changed = llm.truthy(data.get("changed", True))                  # 判定できない語は True
violation = llm.truthy(data.get("content_violation"), unknown=False)  # 判定できない語は False
step = llm.whole(data.get("step"), -2, 2)                  # 段階・尺度・増減。範囲内に制限する
stance = llm.whole(data.get("stance"), choices=(2, 1, 0))   # 指定した値のどれか。それ以外なら None
```

「JSON だけを返せ」と指示しても、モデルはコードフェンスと前置きを付けることがある。

| 関数 | 動作 |
|---|---|
| `as_dict(raw)` | 応答のオブジェクト（pydantic のモデル・辞書・JSON 文字列）を辞書に変換する。変換できなければ None |
| `parse_json(raw)` | `as_dict` に加えて、文章に含まれる JSON の辞書を1つ抽出する。返却型を使う経路と使わない経路の両方で使える。抽出できなければ None |
| `strip_fence(raw)` | コードフェンスと言語名を取り除く |
| `truthy(value, *, unknown=True)` | 真偽値に変換する。「いいえ」「なし」も `False`。どちらとも判定できない語は `unknown` の値になる |
| `whole(value, low=None, high=None, *, choices=None)` | 整数に変換する。変換できなければ None |

`truthy` の `unknown` には、判定できなかったときの影響が小さい側の値を指定する。
`changed` を `False` と判定すると抽出した内容が破棄され、`content_violation` を `True` と判定すると問題の無い台詞が表示されなくなる。

`whole` の仕様:

- `"+2"` や `" 3 "` は変換する。真偽値・NaN・inf は None
- 小数は 0 の方向へ切り捨てる（`"2.7"` は 2、`-2.7` は -2）。四捨五入はしない
- `choices` を渡すと、端数のある小数は None になる。範囲内に制限した後の値が `choices` に無いときも None
- 数値の文字列を、整数に丸めずに数値へ変換するだけなら `frames.to_number`（[§5.2](frames.md)）

### 使用中の LLM を判定する

```python
llm.game_choice()   # {"inference": "cloud_api_key", "provider": "Claude API", "model": "claude-sonnet-5"}。読み込めなければ None
llm.CLOUD_API_KEY   # inference が「API キーでクラウド」のときの値
llm.local_model_name()   # 内蔵の llama.cpp か互換サーバーのモデル名。クラウドのときと、読み込めないときは None
```

`game_choice` と `local_model_name` は `config.json` を読むので、最初のリクエストの前でも取得できる。
`provider` と `model` は、ゲームの設定画面の表記と同じ。
LLM を切り替えるとゲームが再起動するので、注入時に1回読めばよい。

| 関数 | `True` になる条件 |
|---|---|
| `is_local_runtime()` | 内蔵の llama.cpp を使っている |
| `is_cloud_runtime()` | 内蔵の llama.cpp 以外の送信モジュールが読み込まれている。任意の OpenAI 互換サーバーも含む |
| `is_any_server_runtime()` | 任意の OpenAI 互換サーバー（LM Studio など）を使っている |
| `is_grammar_runtime()` | 返却型から作った grammar で出力を制約する経路を使っている。内蔵の llama.cpp か、互換サーバー |

`is_grammar_runtime` 以外の3つは、最初のリクエストまで `False` を返す。
`is_grammar_runtime` は、使用中の送信モジュールが決まるまでは `game_choice()` で判定する（互換サーバーの `provider` は `llm.ANY_SERVER_PROVIDER`）。
`config.json` を読み込めなければ `False` を返す。

grammar で制約する経路の注意点:

- 型の配列に件数の上限（`maxItems`）を付ける。上限が無いと、モデルが要素を生成し続けてコンテキスト長を使い切ることがある（VERIFICATION.md [§3.135](../verification/3.135.md)）
- 上限を付けるかは `is_grammar_runtime()` で判定する。`is_local_runtime()` で判定すると、互換サーバーが対象から漏れる
- 互換サーバーの経路では、ゲームはスキーマの文をプロンプトに含めない。型の `description` に書いた指示は、プロンプトの本文にも書く

非推奨の関数（v2.0.0 で削除する。[§3.9](api-contract.md)）:

| 関数 | 内容 |
|---|---|
| `runs_bundled_llm()` | 同梱の llama.cpp で推論しているか。`config.json` を読み込めなければ `True` |
| `text_limit(600)` | 同梱の llama.cpp なら 600、それ以外は None。追加する文を文字数で切り詰めるための関数だが、世界の概要を全文追加してもコンテキスト長に収まる（VERIFICATION.md [§3.95](../verification/3.95.md)） |

### 設計の理由

送信関数を直接フックする MOD の開発者と、ローダのこのモジュールを変更する開発者向けの説明。

送信関数は起動後に作られ、その後もゲームによって作り直される（GAME.md [§2.12](../game/llm.md)）。
直接フックするなら、対象の送信関数の一覧を `llm.watch_aliases(ctx, targets, install, *, label="llm", on_arm=None)` に渡す。
対象が作られたとき（作り直されたときも含む）に `install(target)` が呼ばれる。

| 実装 | 理由 |
|---|---|
| クラウドでは、プロバイダのモジュールではなく4つの LLM モジュールの `send_request*` をフックする | どのプロバイダでも必ず呼ばれる。モジュールごとに別の関数なので、すべてフックする。同じ関数を参照しているときは、`watch_aliases` が重複を避ける |
| `watch_aliases` が属性を監視する | ローダの保留はモジュール単位で、モジュールの読み込み後に追加される属性を検出しない |
| 監視スレッドは、`boot()` のロックを取得し、現在の世代かを確認してからフックする | ロックを取得しないと、次の `boot()` と重なったときに、古い世代のラッパーが重複して適用される |
| MOD の適用より前に `set_ai_models` をフックする（`install_rebuild_hook`） | 「開始する」のたびに、送信関数が新しい関数に置き換わる。その直後に、登録した順にフックし直す（`rearm_watches`） |
| 作り直しの実行中（`rebuilding()`）と貸し出し中（`lending()`）は、`LATER` を返してフックしない | 作り直しの途中の関数をフックすると、別名の置き換えによってラッパーが重複する（VERIFICATION.md [§3.151](../verification/3.151.md)） |
| ローダのラッパーかどうかは `patch.is_ours` で判定する | ゲームが `functools.wraps` で属性をコピーすると、`patch.SELF_MARK` もコピーされる。コピーされた値は、コピー先の関数自身を参照していない |
| ローカル実行では、`wrap_outgoing` は `llm_manager` 側の送信関数で書き換えない | `send_request` は別スレッドから `chat` を呼ぶので、適用済みのフラグが引き継がれず、書き換えが2回適用される |
| `ALIAS_WATCH_SECONDS` の経過で監視を終了するとき、使用していない言語の対象は WARN にしない | 送信関数が None のままなのが正常な状態。`not used in this display language` を1行だけ出力する |
| `wrap_outgoing` の書き換えが一致した回数は、言語別に `manager@en` の形で集計する | 日本語を検索する書き換えが英語のプロンプトに一致しないことを、ゲームの更新で一致しなくなったと誤判定しない |
| `ask` は、現在のプロンプトの言語の送信関数を先に取得する（`resolve_send`） | 英語表示では、日本語用の送信関数が None になる |
| 注入の終了時とアンロード後に `rebind_cloud_resources()` を呼ぶ | SDK のリソース（`client.messages` など）は、作成時の `SyncAPIClient.post` を保持し続ける。参照を更新しないと、前の世代のラッパーが使われ続ける（GAME.md [§2.12](../game/llm.md)） |
| `lend_senders` はロックで同時に1つのスレッドだけに貸し出し、ブロックを抜けるときに必ず元の値へ戻す | 貸し出しが重なったり値が残ったりすると、次に貸し出すときに、元の値を誤って記録する |

ローダのほかの共通モジュールも、言語別の関数をフックする。
`install` の戻り値は日本語用の対象だけなので、言語別の対象は次の関数で取得する。

| モジュール | 対象 | フックした言語別の対象 |
|---|---|---|
| `quest_generation` | `random_quest_generator` | なし |
| `guards` | `guard_npc_generator` | `guards.wrapped_language_targets()` |
| `items` | `master_ai_item_generate`（`MASTER_ITEM`） | `items.wrapped_language_targets()` |
| `modnpc` | 会話の関数（`CONVERSATION_SITES`） | `modnpc.wrapped_language_targets()` |
| `talk_summary` | `conversation_resolver` と `llm_manager:send_request` | `talk_summary.wrapped_language_targets()` |
| `arrivals.opening` | `conversation_starter` | `arrivals.opening_language_targets()` |
| `gates.Gate` | `also=` の関数が返す対象 | `Gate.wrapped_also()`。すべての対象なら `Gate.targets()` |

MOD の関数には、送信するプロンプトの言語が渡される（`modnpc` は `info["lang"]`、`talk_summary` は `talk["lang"]`、`arrivals.opening` は `call.lang`）。

## 3.3.31 本文の1行の書き換え（`text_filters`）

ゲームが本文に1行を追加するたびに（`InstantaleApp.add_text`）、その文を書き換えるか、表示しないようにする。
`add_text` を自分でフックせず、1行の文を受け取って結果を返す関数を登録する。

```python
text_filters.on(owner, ctx, fn, write=write)    # apply() の中で呼ぶ
fn(text, app) -> None                # 変更しない（次の MOD の fn に渡す）
             -> "書き換えた文"       # 差し替える（次の MOD の fn にはこの文を渡す）
             -> text_filters.DROP    # この行を表示しない（残りの MOD の fn と orig を呼ばない）

text_filters.on_shown(owner, ctx, fn, write=write)   # 参照だけの登録。本文に表示された後に fn(text, app) を呼ぶ
```

`text_filters.off(owner)` は両方の登録を解除する。

- `text` は文字列でないこともある。`fn` の中で型を確認する
- `on` の `fn` は登録の新しい順に呼ばれる。後から呼ばれる MOD が書き換える文や、表示しないようにする文も渡される
- 本文に表示された行を参照するだけなら `on_shown` を使う。書き換え後の文が渡され、`DROP` で表示されなかった行では呼ばれない。戻り値は無視される
- `fn` の例外は記録され、その MOD は変更しなかったものとして処理を続ける
- 1行の後ろに自分の行を追加する処理は対象外。`add_text` を自分でフックする（実装例は `306_`）

検査は `test_text_filters.py`。
