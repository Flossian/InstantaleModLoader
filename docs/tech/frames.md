# 5.2 値と引数の取得（`frames`）

ゲームのオブジェクトや LLM の応答から値を取得する、フックの中で引数を差し替える、呼び出し元を特定するための共通モジュール。
どの関数も、値を取得できないときに例外を送出せず、関数ごとに決まった値を返す。

## 値の取得と書き込み

| 関数 | 動作 |
|---|---|
| `frames.text_of(obj, name)` | 文字列の属性を取得する。属性が無い・取得時に例外が発生する・値が文字列でない場合は None を返す |
| `frames.field(holder, name, default=None)` | 辞書のキーまたはオブジェクトの属性から値を1つ取得する。存在しない・取得できない場合は `default` を返す。辞書の値が None なら None を返す |
| `frames.set_field(holder, name, value)` | `field` と同じ方法で値を書き込む。書き込めたかを `True` / `False` で返す |
| `frames.attr(obj, name, default=frames.MISSING)` | 属性を取得する。属性が無ければ `default`、取得中に例外が発生すれば `"<XxxError while reading>"` の形式の文字列を返す |
| `frames.is_number(value)` | 値が int か float で、bool ではないかを返す。`nan` / `inf` は `True`、`"3"` は `False` |
| `frames.to_number(value, default=None)` | 数値、または数値に変換できる文字列を、数値にして返す（下の表） |

- `field` は、同じ項目が辞書とオブジェクトの両方の形で渡される処理で使う。LLM の応答（pydantic のモデルか辞書）や、`Item` のインスタンスとセーブの辞書など
- `set_field` は、変更できない（frozen の）モデルや、型の合わない値では `False` を返す。ログへの記録は呼び出し側で行う
- 数値の判定に `isinstance(value, (int, float))` を使わない。`True` が数値の 1 として判定を通過する

`to_number` の戻り値:

| 値 | 戻り値 |
|---|---|
| int / float | そのまま（型も変えない） |
| 文字列 | 値が整数なら int、そうでなければ float（`"3"` と `"3.0"` は 3、`"2.5"` は 2.5、`"+4"` は 4）。数値に変換できなければ `default` |
| bool・None・リスト・`Decimal` など | `default` |

常に float が必要なら `float(to_number(v))` にする。
LLM の応答の値を範囲内の整数にするには `llm.whole`（[§5.3](llm.md#53-llm-の共通モジュールllm)）を使う。

### `MISSING` の扱い

`frames.MISSING` は「属性が無い」ことを None と区別するための値で、実体は文字列（`"<missing>"`）。

- 属性の有無は `is frames.MISSING` で判定する
- 取得した値をほかの値と比較する場合は、`frames.attr(w, "source", None)` のように既定値を渡す。`MISSING` のまま `==` で比較すると、その属性を持たないオブジェクトどうしがすべて一致する
- 文字列が必要な場合は `attr` ではなく `text_of` を使う。`isinstance(value, str)` では、`MISSING` も取得の失敗を表す文字列も除外できず、例外も発生しない

## 引数の取得と差し替え

`@ctx.wrap` の中で使う。
呼び出し側はコンパイル済みのコードなので、引数が位置引数とキーワード引数のどちらで渡されるかを前提にしない。

| 関数 | 動作 |
|---|---|
| `frames.arg(args, kwargs, name, index, default=None)` | 引数を1つ取得する。キーワード引数を先に調べる |
| `frames.replace_arg(args, kwargs, name, index, value, insert=False)` | 渡された形式（位置引数かキーワード引数）のまま値を差し替え、`(args, kwargs, 差し替えたか)` を返す |

- `index` は位置（0 から数える番号）か、引数名を順に並べたリスト（`("quest_data", "player", ...)`）。リストに無い名前は、キーワード引数だけを調べる
- `replace_arg` は、引数がどちらの形式でも渡されていなければ何もしない。`insert=True` ならキーワード引数として追加するが、元の関数がその名前の引数を受け付けないと `TypeError` になる

## 文字列の整形

| 関数 | 動作 |
|---|---|
| `frames.short(value, limit)` | 表示・ログ用に `limit` 文字までに切り詰める。None は空文字列にする。`limit=None` なら前後の空白を取り除くだけ |
| `frames.short(value, limit, collapse=True)` | 改行・タブ・全角の空白を半角の空白1つにまとめてから切り詰める。`collapse` はキーワード専用引数 |
| `frames.safe_format(template, **values)` | 設定に書かれた書式に値を埋め込む。値の無い名前は `{名前}` のまま残し、書式が不正なら元の文字列を返す |

- `short` で切り詰めたときの「…」は、`limit` 文字の後ろに付く
- 通貨の表記も置き換える場合は `ui.fill_template`（[§5.1.3](ui.md#513-用途別の一覧)）を使う

## 呼び出し元の特定

調査用の MOD で使う。

| 関数 | 動作 |
|---|---|
| `frames.caller()` | ゲーム側の呼び出し元を、近い順に連結した文字列を返す。間にフックのラッパーが入るので、呼び出し元をフレームの段数で特定しない |
| `frames.mod_caller(start, own_file=None, scan_depth=80)` | 呼び出しの起点が MOD なら、その位置の説明を返す。ゲームなら None を返す |
| `frames.passes_to_orig(frame, inner)` | その MOD のフレームが、受け取った `orig` を呼び出している途中かを返す |
| `frames.owner_of(code)` | `method_1` や `execute` のコードオブジェクトを定義しているクラスを、「クラス名.メソッド名」の形式で返す。特定できなければ None を返す |
| `frames.repr_value(value)` | 値の短い文字列表現を返す。辞書は、キーとキーの型を返す |
| `frames.format_locals(...)` | 例外のトレースバックから、ゲーム側の各フレームのローカル変数を文字列にして返す |
| `frames.describe_instance(...)` | オブジェクトの型名と、id や名前の属性の値を文字列にして返す |
