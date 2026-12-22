# 5.18 ゲームのプロンプトの書き換え（`prompts`）

ゲームが構築したプロンプトの書き換える位置を、日本語のアンカー（位置を特定するために検索する文字列）で指定する連携 API。
ゲームはプロンプトを構築する関数を言語ごとに別のモジュールに持ち、見出しの表記も `【クエスト情報】` / `[Quest Information]` のように異なる（GAME.md [§2.12.3](../game/llm.md#2123-プロンプトのモジュールは言語ごとに別)）。
この連携 API は、日本語のアンカーをプロンプトの言語の文に変換してから検索する。

## 使い方

```python
from instantale_modloader import i18n, prompts

t = i18n.translator(__file__)
conv = prompts.window(OWNER, ctx, "conversation_facilitator", write=write)

@conv.edit
def add_trade_rule(p):                              # 送信前に1回呼ばれる。p は Prompt
    p.line("- 売買の提案の場合:").after(t("  - 値段を必ず添える。", _lang=p.lang))
    p.section("【クエスト情報】").append(t("- 期限: {days}日", days=days, _lang=p.lang))
    p.rule(t("取引の提案には値段を添える。", _lang=p.lang))   # 先頭の system の末尾に追加
    if p.has("【土地情報】"):
        ...

@conv.answer
def read(req):                                      # 応答が返った後に呼ばれる（req.result）
    ...
```

### `prompts.window(owner, ctx, managers=None, *, write=None, targets=None, late=False)`

`llm.on_request`（[§3.3.42](llm.md#3342-リクエストの書き換えllmon_request)）を使って実装されていて、言語別のモジュールの送信関数にも適用される。

| 引数 | 内容 |
|---|---|
| `managers` | 対象のリクエスト。リクエストの名前1つ・名前のコレクション・`fn(name) -> bool`・None（すべて） |
| `targets` | 対象の送信関数を限定する場合に、`llm.send_targets(...)` の戻り値を渡す |
| `late` | `True` なら、ほかの書き換えの後に呼び出す（下の「書き換えの順」） |

登録元（`owner`）・`managers`・`late` がすべて同じ呼び出しを再び行うと、以前の登録を置き換える。
戻り値（`Window`）の2つのデコレータで処理を登録する。

| デコレータ | 呼び出される時点 |
|---|---|
| `Window.edit(func)` | 送信前に `func(p)` を呼び出す。返却型を変更する場合は `p.req.structure` に代入する |
| `Window.answer(func)` | 応答が返った後に `func(req)` を呼び出す（`on_request` の `after`） |

### `p`（`Prompt`）の属性

| 属性 | 内容 |
|---|---|
| `manager` | リクエストの名前 |
| `lang` | このプロンプトの本文の言語（`llm.Request.lang`） |
| `context` | `i18n.context()` の戻り値 |
| `req` | 元の `llm.Request` |
| `messages` | 現在の messages のコピー |
| `site` | ログに記録する送信先の名前。プロバイダ名で、返却型を指定しない送信では末尾に `_ns` が付く |

### アンカーで位置を指定する

| 関数 | 動作 |
|---|---|
| `p.line(アンカー, *, role=None)` | アンカーを含む行を表す `Spot` を返す |
| `p.section(見出し, *, role=None)` | 見出しの次の行から、次の見出し（`【`、または `[` と大文字で始まる行）の手前までを表す `Spot` を返す |
| `p.replace(アンカー, 文)` | アンカーに一致した部分だけを置き換える。行全体を置き換える場合は `p.line(…).replace` を使う |
| `p.find(アンカー)` / `p.has(アンカー)` | 本文で見つかった、アンカーのその言語での文字列（無ければ None）を返す / 見つかるかを返す。見つからなくても `misses()` の回数に加算しない |

`Spot` の操作は次のとおり。
アンカーが見つからなければ、どの操作も何もしない。

| 操作 | 行の場合 | 節の場合 |
|---|---|---|
| `after(文)` | 次の行に追加する | 節の最後の行の次に追加する |
| `before(文)` | 前の行に追加する | 節の内容の前に追加する |
| `replace(文)` | 行全体を置き換える | 節の内容を置き換える |
| `append(文)` | 行の末尾に連結する | `after` と同じ |
| `text` / `found` | 現在の文 / 見つかったかどうか | 同じ |

### メッセージの末尾に追加する

| 関数 | 追加する位置 |
|---|---|
| `p.rule(文, *, role="system", unless=None, sep="\n", strip=True)` | 先頭の system の末尾。system が無ければ先頭の user の末尾 |
| `p.append(文, *, role="user", last=True, unless=None, sep="\n", strip=True)` | 最後の user の末尾 |

- 同じ文がいずれかのメッセージに含まれていれば追加しない。`unless` に文字列を渡すと、代わりにその文字列の有無で判定する
- `strip` は、追加する前に本文の末尾から取り除く文字の指定。`True` は空白と改行、文字列はそれに含まれる文字を取り除き、`False` は何も取り除かない

### アンカーで指定できない書き換え

| 関数 | 動作 |
|---|---|
| `p.content(i)` / `p.set(i, 文)` | `i` 番目（0 から数える）のメッセージの本文を返す / 本文全体を置き換える |
| `p.insert(i, role, 文)` | `i` 番目の前にメッセージを挿入する。`len(p.messages)` を渡すと末尾に追加する |
| `p.sub(正規表現, 置き換え, *, role=None, count=0)` | すべての本文に `re.subn` を適用し、置き換えた数を返す。アンカーの変換は行わないので、正規表現は `t.pick(表, _lang=p.lang)` で選ぶ |
| `p.each(fn, *, role=None)` | 本文ごとに `fn(本文)` を呼び出し、戻り値が文字列なら本文をその値に置き換える。置き換えた数を返す |
| `p.batch(fn, *, role=None)` | 空でない本文のリストを `fn(リスト)` に渡し、同じ長さのリストが返れば、値が変わった本文だけを置き換える。置き換えた数を返す |

`role` を渡すと、その role のメッセージだけが対象になる。

### 登録せずにアンカーを変換する

| 関数 | 動作 |
|---|---|
| `forms(アンカー, lang, manager=None, *, exact=False)` | その言語のプロンプトで検索する文字列のリストを返す。アンカーの検索や計数を自分で行う MOD が使う |
| `candidates(アンカー, lang, manager=None, *, exact=False)` | `forms` が絞り込む前の候補を返す（日本語のアンカー自体も含む）。`exact=True` では、アンカーと同じ行ではなく、アンカーを一部に含む行の対訳を除外する |
| `function_of(リクエストの名前)` | プロンプトを構築する関数の名前を返す。`field_event_evaluator` → `quest_referee_event_evaluate_new` など、リクエストの名前と異なるものは `MANAGER_FUNCTIONS` に定義されている |
| `misses()` | 見つからなかったアンカーの回数 `{(登録元, リクエスト, 言語, アンカー): 回数}` を返す |

## 制約

- 追加する文は `t(原文, _lang=p.lang)` で翻訳する。`ru` 表示でもプロンプトは英語なので、画面の言語で翻訳するとロシア語が混ざる
- アンカーは行の単位で選ぶ。翻訳では行の中の語順が変わるので、行の途中を書き換えられるのは、アンカー自体に対応する文字列がある言語だけ（`p.replace`）
- アンカーが見つからないと、その操作だけが何もしない。`modloader.log` に `prompts: … could not find … that edit was skipped` が、登録元・リクエスト・言語・アンカーの組み合わせごとに1回記録される
- ゲームの list と dict は書き換えない（コピーを変更し、送信する messages をそのコピーに置き換える）

## アンカーを変換する順

| 順 | 参照元 | 内容 |
|---|---|---|
| 1 | アンカー自体 | 日本語のプロンプトと、`- vfx:` のような言語に依存しないアンカーに一致する |
| 2 | 手動で修正した表 | `runtime/instantale_modloader/data/prompt_map_fixes.json`。`{言語: {リクエストの名前か "*": {アンカー: 文か [文]}}}` |
| 3 | プロンプトの地図 | `runtime/instantale_modloader/data/prompt_map.json`。行全体がアンカーと同じ行、アンカーを一部に含む行の順で、どちらも同じ関数の行を優先する |
| 4 | ゲームの翻訳テーブル | `i18n.game_forms(アンカー)`。ゲームが `tr` で翻訳してからプロンプトに入れる文（会話の選択肢の規則など） |

## 書き換えの順

1回の送信に対して、次の順に適用される。

| 順 | 段階 | 同じ段階の中の順 |
|---|---|---|
| 1 | `prompts.window` と `llm.on_request`（`late` でないもの） | 登録の新しい順 |
| 2 | `late=True` の `prompts.window` と `on_request` | 登録の新しい順 |
| 3 | 送信関数を MOD が直接フックしたもの（`ctx.wrap`） | ラッパーの外側から内側の順 |
| 4 | `llm.wrap_outgoing` | 登録の新しい順 |

- ほかの MOD の追加がすべて終わった文を書き換える MOD（語の置き換えなど）は `late=True` にする
- `wrap_outgoing` を使い続けるのは、最初に適用される MOD（`130_`）だけにする。それより後に適用される MOD が使うと、`late` の MOD との順序が逆になる。適用順は `load_order.json` で決まり、番号順ではない

## プロンプトの地図（`tools/prompt_map.py`）

プロンプトの地図は、日本語用と言語別のプロンプトの行の対応表で、ゲームの exe から生成する。
ゲームのバージョンが上がったら、リコンの後に生成し直す。

```powershell
python tools/prompt_map.py              # settings\gui.json の game_path の exe から生成して保存する
python tools/prompt_map.py --exe <exe>  # exe を指定する
python tools/prompt_map.py --check      # 保存済みの地図が現在の exe から生成したものかを確認する（違えば終了コード 1）
```

- exe に含まれる文字列（GAME.md [§1](../GAME.md#1-調査方法とバージョン)）を関数ごとに対応付け、日本語を含む行の対だけを保存する。関数の名前は `out/recon/targets.txt` から取得する
- 自動の対応付けが正しいのは8割前後（VERIFICATION.md [§3.152](../verification/3.152.md)）。誤っている行は、手動で修正した表に正しい対応を書く。このツールは手動で修正した表を書き換えない
- 繁体字の対応付けが正しいかは未確認
