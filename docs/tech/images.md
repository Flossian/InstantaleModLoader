# 画像・表情・服装

| 目的 | 使用する API | 節 |
|---|---|---|
| キャラクター・敵の画像を生成する関数をフックする | `imagegen.wrap_creature` | §5.11 |
| 場所の画像・立ち絵を事前に生成する | `imagegen.draw_background` / `imagegen.draw_portrait` | §5.11 |
| 生成方法（txt2img・img2img・2段階）を選択する | `imagegen.methods` | §3.3.24 |
| 会話の立ち絵を表情に応じて切り替える | `expressions` | §3.3.29 |
| 状況やプレイヤーの選択に応じた服装の画像に切り替える | `outfits` | §3.3.46 |

## 5.11 画像生成（`imagegen`）

キャラクターと敵の画像を生成するモジュールは、画像生成のバックエンドごとに別のパッケージにあり、ゲームは選択された1つだけを import する（GAME.md [§2.33](../game/images.md#233-画像生成のバックエンド)）。
MOD は関数名だけを渡し、バックエンドの違いはローダが吸収する。

```python
from instantale_modloader import imagegen

@imagegen.wrap_creature(ctx, "generate_character_image", safe=True)   # 選択されたバックエンドの同名の関数をラップする
def generated(orig, *args, **kwargs): ...
```

| 関数・定数 | 内容 |
|---|---|
| `wrap_creature(ctx, 関数名, **options)` | 選択されたバックエンドの同名の関数をフックするデコレータ。`options` は `ctx.wrap` に渡される |
| `creature_targets(関数名)` | フック対象（`モジュール:関数`）のリスト |
| `creature_module()` / `background_module()` | import 済みの `image_generation_creature` / `image_generation_background` モジュール。無ければ None |
| `backend()` | `config.json` のバックエンド名（`sd_backend.name`）。取得できなければ None |
| `quality("portrait")` | `config.json` の画質（`portrait` / `enemy` / `background`）。取得できなければ None。呼び出すたびに `config.json` を読む |
| `FAMILIES` / `CREATURE_FORMAT` | バックエンド名からパッケージ名への対応表と、モジュール名の書式 |

- バックエンド名を取得できない場合や未知の名前の場合は、4つのバックエンドすべてを対象にフックを登録する。import されないバックエンドへのフックは、保留のまま適用されない
- `required` を省略すると、既知のバックエンド名を取得できたときだけ `True` になる
- バックエンドを切り替えるとゲームが再起動するので、バックエンド名の取得は注入時の1回でよい

### 場所の画像を事前に生成する

ゲームは、主人公が場所に到着したときにその場所の画像を生成する。
到着前に画像を表示する MOD は、`draw_background` でゲームと同じ手順（GAME.md [§2.35](../game/world-generation.md#235-キャラクターの作成と画像プロンプトの前置き)）を先に実行する。
到着時にはその画像が使われるので、生成する枚数は増えない。

```python
imagegen.take_turns(ctx)                   # apply() の中で呼ぶ。ゲームと MOD の画像生成を1枚ずつに直列化する
imagegen.draw_background(world_name, area_name, location_name)   # バックグラウンドのスレッドで呼ぶ。場所の画像を1枚生成してパスを返す。生成できなければ None
```

- バックグラウンドのスレッドで呼ぶ。LLM へのリクエスト1回と画像生成1回で、10秒ほどかかる
- `draw_background` を使う MOD は、`apply()` の中で `take_turns(ctx)` を呼ぶ。モデルと GPU は1つなので、ゲームの画像生成と同時に実行できない
- 画像がすでに存在すれば、生成せずにそのパスを返す
- 生成中のファイルを読まない。戻り値を待つ
- LLM と画像生成の例外は、そのまま呼び出し元に送出される。生成できなかったときの表示は MOD が決める

順番を待つ間に同じ場所の画像が生成された場合、`take_turns` が登録したラッパーは、再び生成せずにその画像のパスを返す。
待ち始める前に生成済みだった画像は再利用しないので、「画像の再生成」を押せば新しく生成される。
ゲームがプロンプトを生成している間にバックグラウンドの画像生成が終わった場合だけ、ゲームは同じ場所の画像をもう1回生成する。

人物の立ち絵も同じように先に生成できる。
ゲームが立ち絵を生成するのは、その人物と初めて会話を開始したとき。

```python
imagegen.draw_portrait(world_name, name, character.category, character.look)   # バックグラウンドのスレッドで呼ぶ。{"fullbody": パス, "face": パス} を返す。生成できなければ None
imagegen.portrait_files(world_name, name)   # すでにある画像のパス。無ければ None
```

- LLM は呼び出さない。所要時間は画質の設定による（10〜40秒）
- 会話の開始時には、ゲームがその画像を使う。生成中に会話を開始しても、`take_turns` のラッパーが同じ人物の画像を2回生成しない

検査は `test_imagegen.py`。

## 3.3.24 画像の生成方法の選択（`imagegen.methods`）

画像を再生成するときの生成方法を、提供側の MOD と選択側の MOD の間で受け渡す。
現在は `343_` が生成方法を提供し、`343_` 自身と `335_` がプレイヤーに選択させる。

```python
imagegen.declare_methods(owner, ctx, fn)    # 提供側。apply() の中で呼ぶ。fn(種類) -> 使える生成方法のリスト（"img2img" / "chain"）
imagegen.methods("portrait")                # 選択側。先頭は必ず "txt2img"。提供側の MOD が無ければ txt2img だけ
with imagegen.drawing_method("img2img"):    # 選択側。生成する関数をこのブロックの中で呼ぶ（同じスレッド）
    ...
imagegen.method_now()                       # 生成側。このスレッドで選択されている生成方法（無ければ None）
imagegen.METHOD_LABELS                      # 選択肢に表示する名前（chain は「txt2img→img2img」）
```

| 生成方法 | 内容 |
|---|---|
| `txt2img` | ゲームの処理のまま |
| `img2img` | 現在の画像を入力にする |
| `chain` | 2つのモデルで続けて生成する |

- 種類は `portrait` / `enemy` / `background`
- `methods` の戻り値が txt2img だけなら、選択画面を表示せずに生成する
- 選択した生成方法は、`with` ブロックの中の同じスレッドだけで有効。ほかの画像生成には影響しない
- 未知の生成方法は txt2img として処理する
- 登録は登録元（`owner`）ごとに1つ。`fn` が例外を送出した場合は、その MOD が何も提供しなかったものとして処理する

## 3.3.29 会話の立ち絵の表情（`expressions`）

キャラクターの表情差分を、生成側の MOD（`343_`）と表示側の MOD（`347_`・`404_`）の間で受け渡す。
表示側の MOD が宣言したときだけ、生成側の MOD が差分を生成する。

### 表示側

```python
expressions.want(owner, ctx)                    # apply() の中で呼ぶ。差分の生成を要求すると宣言する

# LLM に選択させるとき
expressions.guide()                             # LLM に渡す表情の説明（現在の一覧の表情と選び方）
expressions.name_of(answer.get("expression"))   # LLM が返した値を表情の名前に変換する。現在の一覧に無ければ neutral

# 表示するとき（メインスレッド）
base = expressions.portrait_path(character)     # キャラクターの立ち絵のパス（image_src の fullbody）
expressions.show(widget, folder, "smile", base) # ウィジェットの画像を差分（無ければ base）に切り替える。ほかのキャラクターの画像なら変更しない
```

| 関数・定数 | 内容 |
|---|---|
| `names()` / `entries()` | 現在の表情の名前 / `(名前, 意味)` のリスト。先頭は `neutral` |
| `guide(lang=None)` | 表情の説明。`lang` に `llm.prompt_language()` か `req.lang` を渡す。省略すると日本語、`GUIDE_FORMS` に無い言語は英語 |
| `image(folder, 表情)` | 現在の立ち絵に対応する差分のパス。無ければ None（呼び出し側はゲームの立ち絵を表示する） |
| `put(widget, path)` | ウィジェットの画像を切り替える。同じパスでも、ファイルが更新されていれば再読み込みする |
| `character_dir(world, name)` | キャラクターのフォルダ |
| `NAMES` / `VARIANTS` / `GUIDE` | 基本表情の一覧 / そのうち差分を生成するもの / 日本語の説明 |
| `MEANINGS` / `MEANINGS_BY_LANGUAGE` | 基本表情の意味（日本語 / ほかの言語） |

- 基本表情は `neutral` / `smile` / `angry` / `sad` / `surprised`。`neutral` の差分は生成せず、ゲームの立ち絵を表示する
- 一覧は生成側が登録する。登録が無ければ基本表情の5つになるので、`NAMES` ではなく `names()` を使う
- 返却型の表情のフィールドは `str` で宣言し、`name_of` で変換する。返却型で値を制限すると、一覧に無い値が返ったときに応答全体が検証エラーになり、台詞が表示されない
- 服装を決める MOD があれば、`show` は服装のフォルダの画像を使う（§3.3.46）

### 生成側

```python
expressions.define(owner, ctx, rows)            # apply() の中で呼ぶ。使う表情の一覧を返す関数を登録する（追加の表情）

if expressions.wanted():                        # 宣言した MOD があるときだけ生成する
    folder = expressions.character_dir(world, name)
    stamp = expressions.stamp(folder)           # 元画像（generated_image.png）の SHA-1。生成を始める前に取得する
    plan = expressions.plan(folder, wanted, stamp)  # source.json の SHA-1 が stamp と一致すれば、生成・名前の変更・削除の対象。一致しなければ None
    if plan is None:
        expressions.clear(folder)               # すべて再生成する
    else:
        expressions.tidy(folder, plan)          # 名前の変更と削除を実行し、plan["draw"] だけ生成する
    ...差分を expressions.variant_path(folder, "smile") などへ保存する（png にマーク MARK_KEY: MARK_VALUE を書く）
    expressions.seal(folder, stamp, names=表示する表情, complete=全部生成できたか, tags=表情ごとのタグ, ids=追加の表情の id)
```

| 関数 | 内容 |
|---|---|
| `define(owner, ctx, rows)` | `rows()` は `[{"name": 名前, "meaning": 意味}, ...]` を返す。一覧を参照するたびに呼ばれるので、設定の変更は次の会話から反映される |
| `is_valid_name(name)` | 追加の表情の名前に使えるか。英小文字で始まる英小文字・数字・`_`（`NAME_PATTERN`）で、基本表情と重複しないもの |
| `plan(folder, wanted, stamp)` | `wanted` は `[{"name", "tags", "id"}, ...]`。`{"keep", "draw", "rename", "remove", "stale"}` を返す。タグが変わった表情だけを再生成し、名前だけが変わった表情はファイル名を変更する |
| `needs(folder, wanted)` | 差分の生成・名前の変更・削除のどれかが必要なキャラクターか |
| `complete(folder)` | `source.json` に、全部の表情を生成できたと記録されているか。`False` のキャラクターは次回に再生成する |
| `is_placed(folder, 表情)` | プレイヤーが配置した画像か。`True` なら生成せず、`seal` の `names` にも含めない |

制約:

- 差分の png には、必ず `MARK_KEY` のマーク（tEXt チャンク）を書く。マークの無い png は、プレイヤーが配置した画像として扱われる
- 一部の表情を生成できなかった場合は、生成できた表情だけを `names` に入れ、`complete=False` で `seal` を呼ぶ。生成できた差分は表示される
- タグが変わったが再生成に失敗した表情は、前の画像を残して `names` に入れ、前のタグ（`plan["stale"]`）を `tags` に渡す。次回に再び生成の対象になる
- 顔を検出できないキャラクターにも、`names` を空にして `seal` を呼ぶ。同じ画像に対する検出の繰り返しを防ぐ
- バックグラウンドのスレッドで `wanted()` が `False` なら、`ctx.wait_booted` で全 MOD の適用の完了を待ち、もう一度呼び出す。後から適用される MOD の宣言がまだ登録されていないことがある（VERIFICATION.md [§3.132](../verification/3.132.md)）
- 生成側に、差分の ON / OFF の設定を設けない。生成するかどうかは、表示側の宣言だけで決まる

### 保存先と表示条件

キャラクターのフォルダ（`worlds\<世界>\characters\<名前>\`）の下の `expressions\` に保存する。

| ファイル | 内容 |
|---|---|
| `<表情>.png` | 差分。生成側が保存した画像と、プレイヤーが配置した画像が同じフォルダに入る |
| `source.json` | 元画像の SHA-1、表示する表情、タグ、id |

| 画像 | 表示条件 | 生成側の処理 |
|---|---|---|
| マークのある差分 | `source.json` に記録があり、SHA-1 が現在の元画像と一致する | 立ち絵が再生成されたら、削除して生成し直す |
| プレイヤーが配置した画像 | 常に表示する。立ち絵が再生成されても変わらない | 生成も削除もしない |

### 設計の理由

| 設計 | 理由 |
|---|---|
| 元画像の SHA-1 と照合する | 立ち絵はゲームのボタンやほかの MOD からも再生成される。どの経路で再生成されても、古い差分を表示しない |
| すべて再生成する間は `source.json` を削除しておき、`image` は `source.json` に記録された表情だけを返す | 書き込み途中の差分や、前の立ち絵に対するジョブが遅れて保存した差分を表示しない |
| プレイヤーが配置した画像かどうかを、png の中のマークで判別する | 保存先を1つにできる。生成が中断されて `source.json` の無い差分も、生成側のものと判別できる |
| 配置された画像を、更新時刻を理由に除外しない | ファイルをコピーしても更新時刻は変わらないので、配置した画像が表示されなくなる |
| マークを書かない生成側にも対応する（`marked` / `legacy`） | マークの無い差分は、`source.json` に名前があれば生成側のものとする。全部の差分にマークが付いたら `marked` を記録し、以後はマークだけで判別する。削除できなかったマークなしの差分は `legacy` に記録し、表示しない |
| `source.json` を読めない間は、マークの無い画像を、配置された画像と判定しない | どちらの画像か判別できないので表示しない。この間に再生成すると、プレイヤーが配置した画像も削除される |
| `source.json` は `write_json` で保存し、読み込んだ内容はファイル番号・サイズ・更新時刻をキーにキャッシュする | 会話の応答のたびにメインスレッドで参照する。Windows では、ファイルの置き換えが一時的に拒否されることがある |
| `show` は、更新時刻が変わった画像を再読み込みする | 同じファイル名で再生成されるので、Kivy の画像キャッシュが古い画像を返し続ける |

検査は `test_expressions.py` と `test_sd_variants.py`。

## 3.3.46 状況ごとの服装（`outfits`）

依頼中や戦闘中だけ、またはプレイヤーが衣装を選択している間、キャラクターの画像を別の服装の画像に切り替える。
画像はプレイヤーが配置し、ローダも MOD も生成しない。
現在は `413_`（状況による切り替え）と `415_`（プレイヤーの選択）が服装を決め、表情を表示する MOD は `expressions.show` を通して自動で対応する。

```python
outfits.offer(owner, ctx, fn)        # 服装を決める側。apply() の中で呼ぶ
fn(app, キャラクターのフォルダ) -> 服装の名前 / None（普段の服装）
outfits.dress(widget)                # ウィジェットの画像を現在の服装のものに切り替える（メインスレッド）。切り替えた・再読み込みした画像のパス / None
outfits.follow(owner, ctx)           # ゲームが画像を設定した直後とロードの後に、現在の服装の画像に切り替え続ける。apply() の中で呼ぶ
outfits.paint(app)                   # 表示中の画像をすべて現在の服装のものに切り替える（メインスレッド）。服装の答えが変わったときに呼ぶ
```

画像は、キャラクターのフォルダ（`worlds/<世界>/characters/<名前>/`）の下に配置する。

| ファイル | 用途 |
|---|---|
| `<服装>/reduced_color_image.png` | 立ち絵 |
| `<服装>/face_image.png` | 顔の画像（仲間欄） |
| `<服装>/expressions/<表情>.png` | 表情。現在の一覧にある名前なら表示される |

プレイヤーが選択する衣装は、`outfits` フォルダに画像を1枚配置すれば1着になる。
ファイル名が衣装の名前で、日本語も使える。
`fn` が返す服装の名前は `outfits/<衣装>` で、`outfits.costume(衣装)` で作る。

| ファイル | 用途 |
|---|---|
| `outfits/<衣装>.png` | 立ち絵（`.jpg`・`.jpeg`・`.webp` も可。同じ名前なら png を優先する） |
| `outfits/<衣装>.txt` | 衣装の説明（無くてもよい） |
| `outfits/<衣装>/face_image.png` | 顔の画像（仲間欄） |
| `outfits/<衣装>/expressions/<表情>.png` | 表情 |

| 関数 | 内容 |
|---|---|
| `current(folder)` | 現在の服装の名前。普段の服装なら None |
| `resolve(path)` | ゲームが使うキャラクターの画像のパスを、現在の服装で表示する画像のパスに変換する |
| `route(folder, base)` | 表情を検索するフォルダと、`neutral` で表示する立ち絵 |
| `variant(服装のフォルダ, "smile")` | 服装のフォルダにある表情の画像。無ければ None |
| `parse(path)` | `(キャラクターのフォルダ, 服装 / None, 表情 / None, ファイル名)`。キャラクターの画像でなければ None |
| `owns(path, folder)` | そのキャラクターのフォルダにある画像か（服装と表情を含む） |
| `shows(path, folder)` | そのキャラクターの、服装の立ち絵か表情か |
| `owners()` / `withdraw(owner)` | 現在有効な登録の登録元 / 登録を解除する |
| `is_valid_name(name)` | 服装の名前に使えるか（英小文字で始まる英小文字・数字・`_`。`expressions` と `outfits` は不可） |
| `costumes(folder)` | 配置されている衣装の名前のリスト |
| `description(folder, name)` | 衣装の説明。UTF-8・UTF-16・Shift_JIS を読む。無ければ空文字列 |
| `costume(name)` / `costume_of(outfit)` | 衣装の名前から服装の名前を作る / 服装の名前が衣装ならその名前、違えば None |

仕様:

- 存在するファイルだけを切り替える。顔の画像が無ければ顔は普段の服装のまま、立ち絵が無ければ立ち絵と表情は普段の服装のまま
- 服装のフォルダに無い表情では、その服装の立ち絵を表示する。普段の服装の表情は使わない
- 登録が複数あれば、登録元の名前の順に `fn` を呼び出し、最初に返された服装を使う。例外・使えない名前・フォルダの無い服装・立ち絵の無い衣装は無視して、次の登録へ進む
- 登録が無ければ、どの関数も画像を変更しない
- ウィジェットの画像を切り替えるのは、`dress`・`paint` を呼んだときと、`follow` のフックが実行されたときだけ。画像を設定する関数（GAME.md [§2.5](../game/conversation.md#25-会話)）の実行後に呼び、周期的に実行される関数からは呼ばない
- `follow` がフックするのは、会話の立ち絵・キャラクターシート・仲間欄の画像を設定する関数（`outfits.ENTRIES`）。複数の MOD が呼んでも、ラップは1つ

設計の理由:

| 設計 | 理由 |
|---|---|
| キャラクターのデータ（`image_src`）を読み書きせず、ウィジェットの画像のパスだけを参照する | セーブされるデータを変更しない |
| 服装の表情では、マークも `source.json` も参照しない | 配置した人が選んだ画像なので、生成側の差分をフォルダごと移したものも表示する |
| `dress` は、パスが一致している画像でも、ファイルが更新されていれば再読み込みする | プレイ中に画像を差し替えても反映される |

検査は `test_outfits.py` と `test_companions_outfits.py`。
