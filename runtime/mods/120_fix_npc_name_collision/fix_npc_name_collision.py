# -*- coding: utf-8 -*-
"""修正: NPC の名前が重複する（「バルガス」と「ヴァルガス」が同居する）のを直す。

## 何が起きているか

NPC の名前は LLM が生成する。
小さいモデル（Gemma 系）ほど同じ語を何度も引くので、1つの世界に近い名前が並ぶ。
実際に多いのは次の3種で、完全一致は少数派:

| 形 | 例 |
|---|---|
| 表記ゆれ | バルガス / ヴァルガス（`ヴァ` と `バ`、`ティ` と `チ`、長音の有無） |
| 修飾語付き | 「隻眼の」バルガス / 隻眼のバルガス |
| 姓名の片方だけ一致 | バルガス / バルガス・ドレイク |

完全一致だけを弾いても体感は変わらない。
読んで同じ人に見えるものを重複として扱う。

## どこを直すか

素データ（`npcs` の辞書）と `Character` の両方を、生まれる前に直す。

| 仕掛ける先 | 役目 |
|---|---|
| `__main__:World.generate_character` | 本命。`character_value` の `name` を `orig` の前に直す。ここで直せば `Character` は最初から新しい名前で生まれる |
| `scripts.characters:Character.__init__` | 受け皿。`generate_character` を通らない経路があっても捕まえる |
| `__main__:InstantaleApp.load_game_new` / `start_game` | 名簿を控え直す（世界が変わったら突き合わせ相手も変わる） |
| `save_area_json:write_area_data_to_world_dict`（一括生成の間だけ） | 遊ぶ前に書かれた住人を、その世界の住人と突き合わせて直す（下の節） |
| `__main__:InstantaleApp.run_world_bulk_generation` | 一括生成が走っている間の印 |

`Character.__init__` は名前の唯一の入口（`110_` が確かめた）だが、
そこだけでは足りない。
新しい NPC は `save_data_dict['npcs'][id]` へ先に書かれてから組み立てられる（GAME.md
§2.23）。
だから `self.name` だけ直しても素データには古い名前が残り、次の保存で戻ってくる。
改名したときは id を鍵に持っている辞書（`save_data_dict` / `world_dict` の
`npcs`）を全部書き換える。
既にある鍵への代入なので、セーブの項目の並びは動かない（§2.23）。

## 誰を対象にするか

敵と魔物は対象外。
同じ戦闘に「ゴブリン」が3体並ぶのは重複ではない。
`Character` は敵にも使われる（`generate_character_from_enemy_data`）ので、
受け皿の側では **`npcs` の辞書に id がある個体だけ**を見る。
敵はそこに載らない。

プレイヤーは改名しない。
手で付けた名前を勝手に変えない。
ただし突き合わせ相手には入れる（プレイヤーと同名の NPC が出るのは同じ不具合）。

## 既にいる重複は既定で触らない（`FIX_EXISTING`）

`110_` は既存キャラクタを改名したが、あれは**壊れた名前のディレクトリが
Windows 上に存在し得ない**ことが根拠だった。
こちらは違う。
`worlds/<世界>/characters/<名前>/` はもう在って画像が入っている。
改名すると次に作る画像だけが新しい名前の側へ行く。

ロード中（`load_game_new` / `start_game` の最中）に見つけた重複は、
既定では記録だけして名簿に載せる。
載せておけば「後から作られる NPC がそれと衝突する」判定には効く。
設定で `FIX_EXISTING` を立てると、既にいる重複も改名する。

## 名づけを丸ごと引き取る（`ALWAYS_RENAME`。既定は切）

重複しているかに関わらず、これから生まれる NPC の名前を全部こちらで付ける。
LLM が書いた名前は捨てて名簿から引く。
重複が消えるだけでなく、
名前の傾向そのものが名簿で決まる（`npc.json` を入れ替えれば世界の空気が変わる）。

既定は切。
素のゲームが付けた名前を勝手に捨てるのは、直しではなく作り替えなので、
設定で選んだときだけにする。

| | 既定（切） | `ALWAYS_RENAME` |
|---|---|---|
| これから生まれる NPC | 重複したときだけ付け直す | 全員こちらで付ける |
| 既に世界に居る NPC | 触らない（`FIX_EXISTING` で重複だけ） | 同じ。触らない |
| プレイヤー・敵・魔物 | 触らない | 同じ。触らない |

「既に居る人」を取り違えないことが要点。
`world.characters` と `npcs` は件数が違う（GAME.md §2.23）ので、
名簿を控えるときに**素データの `npcs` も全部控える**。
これを怠ると、
後から組み立てられただけの古参が新顔に見え、**昔からの知り合いが突然改名する**。
同じ NPC を二度裁かない歯止めも要る（`resolve` の頭の番人）。
重複を見て動く既定の側では「衝突していない ＝ 何もしない」が歯止めになっていたが、
`ALWAYS_RENAME` では名前だけでは見分けられない。

> LLM に名前を作らせるのをやめるわけではない。
> 止められるのは結果だけで、生成そのものはゲームのプロンプトの中にある（そこは未調査）。
> 推論の費用は変わらず、出てきた名前を捨てている。

## 近さの測り方（`SIMILARITY` / `FOLD_VOICING`）

名前を読みの骨だけに削った鍵へ写して比べる。

    「隻眼の」バルガス  ->  バルガス
    ヴァルガス          ->  バルガス
    バルガス・ドレイク  ->  バルガス + ドレイク

1. NFKC で正規化し、括弧とその中身（`「」『』()【】…`）を落とす
2. 残った先頭の修飾語（`〜の`）を落とす。
   `の` は助詞なので、片仮名の `ノ` は落とさない。
   **`の` の手前が仮名だけなら切らない**（`たけのうち` は名前そのもの）
3. `・` `＝` 空白で姓名に割る
4. 平仮名を片仮名へ寄せ、拗音の綴りを潰す（`ヴァ`→`バ` `ティ`→`チ` `ファ`→`ハ` `ジェ`→`ゼ`）、長音 `ー`・促音
   `ッ`・小書きを落とす
5. ラテン文字は小文字にして `v`→`b` `c`→`k` `ph`→`f` などに寄せる

**濁点は鍵に残す。** 落とすのは比べるときだけで、
しかも落として完全一致した場合に限る（`_near`）。
鍵の段階で落とすと編集距離と二重に効いて、
`バルガス` と `アルカス` が同じ人になる（VERIFICATION.md §3.30）。

比べ方は4つ。
どれか1つでも当たれば重複とみなす。

| 判定 | 例 |
|---|---|
| 鍵が同じ | バルガス / ヴァルガス |
| 片方の姓名がもう片方に含まれる | バルガス / バルガス・ドレイク |
| 編集距離が近い | バルガス / バルガド |
| 濁点を落とすと完全一致（`FOLD_VOICING`） | バルド / バルト |

編集距離の許容は `SIMILARITY` で決める。
短い名前ほど1文字の差が効くので、鍵の長さで段を付ける（`ジル` と
`ジン` を同一視しない）。

| 値 | 許容 |
|---|---|
| `strict` | 0（鍵が完全に一致するときだけ） |
| `normal` | 鍵が4文字以上なら1 |
| `loose` | 3文字以上で1、6文字以上で2 |

## 付け直す名前は名簿から選ぶ

**名前を機械が組み立てると読み物として悪くなる**（音を替えると `ヴァルガス` →
`ヴァロガバ`、LLM に書かせると当たり外れが出る）。
だから用意した名簿から選ぶ。

名簿は `npc.json`（同梱は `npc.default.json`）。

| 鍵 | 中身 |
|---|---|
| `male` / `female` | 名前（同梱はそれぞれ 600 件） |
| `epithets` | 二つ名（同梱 300 件）。`「死神」` `沈黙の` `死を運ぶ` の3つの形 |

読むのはこの3つだけで、知らない鍵は在っても黙って無視する。
別の道具で作った名簿を持ってくることがあるので、知らない鍵で撥ねない。
撥ねてよいのは書き込む側（`@ctx.patch` が名前を新設しないのはそれ）で、
これは読む側のデータ。

### 男女はセーブの `category` で決める

`category` は年代と性別を1つで持っている（実データ: `young man` /
`middle-aged woman` / `teenage girl` / `old man` の8種）。
**`woman` は `man` を含む**ので、女性を先に見る。
どちらとも読めなければ引く（名簿を分けている以上、どちらかに倒すしかない）。

### 二つ名は `EPITHET_CHANCE`（既定 10%）

`ALWAYS_RENAME` で全員を名簿から命名する遊び方だと、
30% では10人に3人が異名持ちになり「特別な人の印」が薄まる。
10% なら NPC 20人の世界に1人くらいは居て、居れば目立つ。
重複時のみ改名する既定の遊び方ではそもそも改名が稀なので、見せたければ設定で上げる。

名簿の二つ名は3つの形ともそのまま名前の前に付く（`「死神」ドルレイン` /
`沈黙のドルレイン` / `死を運ぶドルレイン`）。

元の名前に付いていた二つ名は引き継がない。
新しい名前は元とは別物なので、元の持ち主の二つ名を連れてくる理由が無い。

### 選び方は乱数（世界ごとに顔ぶれが変わる）

id から位置を決める（`crc32(id)` など）と、**世界をまたぐと同じ
id が毎回同じ名前になる**。
遊ぶたび同じ顔ぶれの名前が並ぶ。
名前を選ぶのに再現性は要らないので、乱数で選ぶ（VERIFICATION.md §3.30）。

乱数は **MOD 専用の `random.Random`**（`RNG`）から引く。
グローバルの `random` を使うとゲーム自身の乱数列がずれる（GAME.md §2.11）。

名簿は全部を混ぜてから前へ進む。
位置を1つ選んでそこから前へ進む形にすると、名簿の前の方だけが繰り返し使われる。

> 乱数でも名前は落ち着く。
> 改名は `character.name` と素データの両方に書くので、
> 次にその NPC を見たときには衝突が無く、二度目の改名は起きない。
> 名前が振れるのは「改名したがセーブせずにやめた」ときだけ。

名簿が読めないとき・名簿が全部使われているときは、
`110_` と同じ立場で記録だけして元の名前のまま通す。
名前を発明する経路は持たない。

## 改名したら、文の中の名前も直す

同じ町の人物の紹介文と性格には、互いの名前が書かれていることがある（主人と使用人・貸し借りの相手など）。
名前だけを直すと、町に居ない人の名前が文に残る。
改名した人物と同じ町（`initial_location.area`）の人物の `profile` と `personality` で、古い名前を新しい名前に替える。
素データと、もう組み立てられた `Character` の両方を直す。

- 名前がほかの語の一部になっている所は替えない（前後に同じ種類の字が続く所。`NAME_RUN`）。敬称が続く所は替える
- 別の人物の名前の一部になっている所も替えない。同じ名簿に古い名前を含む名前の人物が居れば、その全名の所を避ける。
  名簿に居なくても、姓名や二つ名に見える形は避ける（前後に `・` `＝` で名前が続く、直前が `」`、直後が `「`、
  英語で大文字で始まる語が隣にある）。英語の敬称（`TITLES`）と文頭の語は隣にあっても替える
- 同じ町に古い名前の人物がほかにも居る時は、どちらを指すか決められないので触らない
- 平仮名だけの名前は、助詞や別の語と見分けられないので触らない

## 一括生成で書かれる住人

街の住人は、その街に初めて入ったときに `write_area_data_to_world_dict` が素データに書き、
遊んでいる途中で `World.generate_character` が組み立てる（GAME.md §2.23）。ここで改名していた。
一括生成（main_026。GAME.md §2.27）は同じ書き込みを遊ぶ前にまとめて走らせ、組み立ては起きない。
次に読み込んだときには「既に世界に居る人」になるので、既定では直さず、重複がそのまま残っていた
（VERIFICATION.md §3.101）。

一括生成が走っている間（`run_world_bulk_generation` の中）の書き込みでは、書いた後の素データから
新しく増えた住人を見つけ、その世界の住人（書く前から居た人と、先に裁いた新しい人）と突き合わせて直す。
並べて走るので、突き合わせは1つずつ順に行う。
一括生成の開始の後にローダが MOD を適用し直すので、走っている印は `state.process_store` に置く
（版11 までは世代ごとに持っていて、適用し直した後の書き込みを一括生成の外と見ていた。VERIFICATION.md §3.178）。
遊んでいる間の書き込みは今までどおり `generate_character` で裁く（二重に裁かない）。
主人公は一括生成の世界の素データに居ないので、突き合わせの相手に入らない。

## 名簿は言語ごと

英語などの言語別のプロンプトのモジュールが名前を書く世界では、名前もその言語の字で書かれる。
日本語の名簿（片仮名）から付け直すと、英語の世界に片仮名の名前が混ざる。
そこで名簿を言語ごとに分け、プロンプトの言語（`llm.prompt_language()`）の名簿を引く。

| 言語 | 手元 | 同梱 |
|---|---|---|
| 日本語 | `npc.json` | `npc.default.json` |
| 英語 | `npc.en.json` | `npc.default.en.json` |

表に無い言語（日本語を除く。繁体字など）は英語の名簿を引く（`roster_language`。TECH.md §5.17。前の版は日本語の名簿だった）。
その言語の名簿が手元にも同梱にも無ければ日本語の名簿を引く。
英語の二つ名は名前の後ろに付く（`Arthur the Silent`。`EPITHET_FORMATS`）。二つ名の付け方は名簿の言語で決まる。
後ろに付いた配った二つ名も、読みの骨を採るときに剥がす（`_strip_epithet`）。
"""

import os
import random
import re
import threading
import unicodedata

from instantale_modloader import frames, llm, loads, read_json, state, ui

LOG_BASENAME = "npc_name.log"

#: 改名した時に、文の中の名前も直す項目。
TEXT_FIELDS = ("profile", "personality")
#: 名前の端の字の種類。同じ種類の字が続いていれば、別の語の一部とみなす。
NAME_RUN = ("\u30a0-\u30fa\u30fc-\u30ff", "\u3400-\u9fff\u3005", "A-Za-z0-9\u00c0-\u024f\u0400-\u04ff")
#: 名前の後ろに続いていても、名前の一部とはみなさない語。
HONORIFICS = "(?:様|殿|氏|家|達|先生|親方|自身|本人|以外)"
#: 名前の前にあっても、別の人物の名前の一部とはみなさない英語の敬称（大文字で始まる）。
TITLES = frozenset(("Mr", "Mrs", "Ms", "Miss", "Sir", "Madam", "Lady", "Lord", "Dame", "Master", "Mistress", "Captain",
                    "Father", "Mother", "Brother", "Sister", "Uncle", "Aunt", "Old", "Young", "Elder", "King", "Queen",
                    "Prince", "Princess", "Doctor", "Dr"))
#: 名前のすぐ前・すぐ後ろの、空白で区切られた語。
WORD_BEFORE = re.compile(r"([^\W\d_][\w'\u2019-]*)\.? \Z")
WORD_AFTER = re.compile(r" ([^\W\d_])")


def name_pattern(name):
    """文の中の `name` を探す正規表現。探せない名前（1字・平仮名で始まるか終わる）は None。"""
    name = (name or "").strip()
    if len(name) < 2:
        return None
    first = next((run for run in NAME_RUN if re.match("[{}]".format(run), name[0])), None)
    last = next((run for run in NAME_RUN if re.match("[{}]".format(run), name[-1])), None)
    if first is None or last is None:
        return None
    runs = "".join(NAME_RUN)
    return re.compile("(?<![{first}])(?<![{runs}][・＝])(?<![」』]){name}(?![「『])(?![・＝][{runs}])(?={honor}|(?![{last}]))".format(
        first=first, runs=runs, name=re.escape(name), honor=HONORIFICS, last=last))


def beside_capital(text, start, end):
    """`text[start:end]` の隣に、大文字で始まる語が空白を挟んで続くか（英語の姓名や地名の一部）。敬称と文頭の語は除く。"""
    after = WORD_AFTER.match(text, end)
    if after is not None and after.group(1).isupper():
        return True
    before = WORD_BEFORE.search(text[:start])
    if before is None or not before.group(1)[0].isupper() or before.group(1) in TITLES:
        return False
    lead = text[:before.start(1)].rstrip()
    return bool(lead) and lead[-1] not in ".!?:;\"\u201c\u201d。！？"


def replace_name(text, old, new, others=()):
    """文の中の `old` を `new` に替える。`others`（`old` を含む別の人物の名前）の所は替えない。"""
    pattern = name_pattern(old)
    if pattern is None:
        return text
    keep = "|".join(re.escape(name) for name in sorted(others, key=len, reverse=True))
    if keep:
        pattern = re.compile("(?P<other>{})|{}".format(keep, pattern.pattern))

    def swap(found):
        if (keep and found.group("other")) or beside_capital(text, found.start(), found.end()):
            return found.group(0)
        return new

    return pattern.sub(swap, text)


def area_of(entry):
    """素データの人物が住む町の id（文字列）。読めなければ None。"""
    place = entry.get("initial_location") if isinstance(entry, dict) else None
    area = place.get("area") if isinstance(place, dict) else None
    return None if area is None else str(area)


def longer_names(npcs, cid, old):
    """`npcs` の、`cid` 以外の人物の名前のうち `old` を含む長い名前。"""
    names = (entry.get("name") for other, entry in list(npcs.items()) if isinstance(entry, dict) and str(other) != str(cid))
    return {name for name in names if isinstance(name, str) and old in name and name != old}


def rename_in_texts(npcs, cid, old, new, only=None):
    """`npcs`（id を鍵に持つ素データ）で、`cid` と同じ町の人物の文の中の `old` を `new` に替える。替えた人物の id。

    `only` を渡すと、その id の人物の文だけを直す。
    """
    me = npcs.get(cid, npcs.get(str(cid)))
    area = area_of(me)
    if name_pattern(old) is None or area is None:
        return []
    rows = [(other, entry) for other, entry in list(npcs.items()) if area_of(entry) == area]
    if any(entry.get("name") == old and str(other) != str(cid) for other, entry in rows):
        return []
    others = longer_names(npcs, cid, old)
    touched = []
    for other, entry in rows:
        if only is not None and str(other) != str(only):
            continue
        for field in TEXT_FIELDS:
            text = entry.get(field)
            if isinstance(text, str) and old in text:
                fixed = replace_name(text, old, new, others)
                if fixed != text:
                    entry[field] = fixed
                    touched.append(str(other))
    return sorted(set(touched))

# MOD 専用の乱数。
# グローバルの `random` から引くとゲーム自身の乱数列がずれる（GAME.md §2.11）。
# 検査は `RNG.seed(0)` で固定する。
RNG = random.Random()

# 近さの許容（docstring の表）。
SIMILARITY = "normal"
# 濁点・半濁点だけが違う名前を同じ音として扱う（`バルガス` / `バルカス`）。
# Gemma はここが揺れる。
# **編集距離とは足し合わせない**（`_near`）。落として完全一致したときだけ。
FOLD_VOICING = True
# 既に世界に居る重複も改名する。
# 既定では記録だけ（画像のディレクトリが在るため）。
FIX_EXISTING = False
# 重複していなくても、これから生まれる NPC の名前は全部こちらで付ける。
# 既定は切（素のゲームの名前を勝手に捨てないため）。
ALWAYS_RENAME = False
# 二つ名を付ける割合（%）。
# 0 で付けない。
EPITHET_CHANCE = 10

# 名簿。
# 手元のものが在ればそちら、無ければ同梱を読む（TECH.md §3.1.1）。
NAMES_FILE_NAME = "npc.json"
DEFAULT_NAMES_FILE_NAME = "npc.default.json"
#: 言語ごとの名簿の名前（言語コード → (手元, 同梱)）。日本語は上の名簿、表に無い言語は英語の名簿（docstring の「名簿は言語ごと」）。
NAMES_FILE_NAMES = {"en": ("npc.en.json", "npc.default.en.json")}

#: 一括生成が走っている数を置く `sys` の属性（適用し直しをまたぐ。`state.process_store`）。
BULK_ATTR = "_mod120_bulk"
#: 表に無い言語が引く名簿の言語。
FALLBACK_NAMES_LANGUAGE = "en"
#: 二つ名の付け方（言語コード → 書式）。日本語は二つ名をそのまま名前の前に付ける（`「死神」ドルレイン`）。
#: 表に無い言語は `roster_language` で英語の書式。
EPITHET_FORMATS = {"en": "{name} {epithet}"}
# 読む鍵。
# 知らない鍵は在っても無視する。
NAME_KEYS = ("male", "female")
EPITHET_KEY = "epithets"

# 名前に使えない文字（`110_` の対象。入ると立ち絵が無言で作られなくなる）。
# 名簿に混ざっていたらその1件だけ捨てる。
BAD_NAME_CHARS = set('"<>:|?*/\\')
# 名前の上限。
# 名簿が壊れていたときの用心。
NAME_LIMIT = 24

# `category` から男女を読む語。
# `woman` は `man` を含むので女性を先に見る。
FEMALE_WORDS = ("woman", "women", "girl", "female", "lady")
MALE_WORDS = ("man", "men", "boy", "male", "guy")

# ---------------------------------------------------------------- 鍵の作り方

# NFKC を通した後に残る括弧だけを並べる（`（）` は `()` に、
# `［］` は `[]` になる）。
BRACKETS = (("「", "」"), ("『", "』"), ("〈", "〉"), ("《", "》"), ("【", "】"),
            ("〔", "〕"), ("(", ")"), ("[", "]"), ("{", "}"),
            ("“", "”"), ("‘", "’"), ('"', '"'))

# 姓名の区切り。
# `ー` は長音なので入れない。
SEPARATORS = "・･=,、。/\\ \t　"

# 拗音の綴りゆれ。
# 長いものから当てる（`ヴァ` を `ヴ` より先に見る）。
DIGRAPHS = (
    ("ヴァ", "バ"), ("ヴィ", "ビ"), ("ヴゥ", "ブ"), ("ヴェ", "ベ"), ("ヴォ", "ボ"),
    ("ヴュ", "ビュ"), ("ヴ", "ブ"),
    ("ティ", "チ"), ("テュ", "チュ"), ("ディ", "ジ"), ("デュ", "ジュ"),
    ("トゥ", "ツ"), ("ドゥ", "ズ"),
    ("ファ", "ハ"), ("フィ", "ヒ"), ("フェ", "ヘ"), ("フォ", "ホ"), ("フュ", "ヒュ"),
    ("シェ", "セ"), ("ジェ", "ゼ"), ("チェ", "セ"),
    ("ウィ", "イ"), ("ウェ", "エ"), ("ウォ", "オ"), ("イェ", "エ"),
    ("クァ", "カ"), ("クィ", "キ"), ("クェ", "ケ"), ("クォ", "コ"), ("グァ", "ガ"),
    ("ツァ", "ツ"), ("ツィ", "ツ"), ("ツェ", "ツ"), ("ツォ", "ツ"),
)

# 小書き・長音・促音。
# 綴りの飾りなので鍵からは落とす。
SMALL_KANA = {"ァ": "ア", "ィ": "イ", "ゥ": "ウ", "ェ": "エ", "ォ": "オ",
              "ャ": "ヤ", "ュ": "ユ", "ョ": "ヨ", "ヮ": "ワ", "ヵ": "カ", "ヶ": "ケ",
              "ッ": "", "ー": "", "〜": "", "～": ""}

# ラテン文字の綴りゆれ。
# 長いものから当てる。
LATIN_FOLD = (("ph", "f"), ("th", "t"), ("ck", "k"), ("qu", "k"), ("x", "ks"),
              ("c", "k"), ("v", "b"), ("w", "u"), ("y", "i"), ("j", "i"))

VOICED = "゙"      # 濁点（結合文字）
SEMI_VOICED = "゚"  # 半濁点（結合文字）


# ============================================================ 鍵（読みの骨）

def _strip_brackets(text):
    """括弧とその中身を落とす。閉じていない括弧文字は最後にまとめて落とす。"""
    for opener, closer in BRACKETS:
        while True:
            start = text.find(opener)
            if start < 0:
                break
            end = text.find(closer, start + len(opener))
            if end < 0:
                break
            text = text[:start] + text[end + len(closer):]
    for opener, closer in BRACKETS:
        text = text.replace(opener, "").replace(closer, "")
    return text


#: この MOD が配る二つ名。長いものから順に見る（`remember_epithets`）。
#: 名簿を読んだ時点で埋まる。読む前は空で、その場合は下の助詞の判定だけが効く。
_KNOWN_EPITHETS = []


def remember_epithets(epithets):
    """配る二つ名を覚える。`canonical` が読みの骨を採るときに剥がすため。

    **助詞の判定だけでは足りない。**
    同梱 300 件の内訳は括弧型 126・`〜の` 型 120・動詞句型 54 で、
    動詞句型（`波を裂く…`）には `の` が無いので下の判定では落ちない。
    落ちないまま読みの骨に混ざると、`波を裂くカトリーヌ` と `カトリーヌ` が
    別人と判定され、**衝突を直すはずの MOD が同名を1組作る**。
    配った側は何を足したかを知っているので、ここで覚えておく。
    """
    global _KNOWN_EPITHETS
    known = {row for row in epithets if isinstance(row, str) and row.strip()}
    # 長いものから当てる（短いものが先に当たると途中で切れる）。
    _KNOWN_EPITHETS = sorted(known, key=len, reverse=True)
    return len(_KNOWN_EPITHETS)


def _is_kana(ch):
    """仮名（と長音・波ダッシュ）か。二つ名の見分けに使う。"""
    return "ぁ" <= ch <= "ヿ" or ch in "ー～〜"


def _strip_epithet(text):
    """先頭の修飾語（`隻眼の…` / `波を裂く…`）を落とす。

    まず**配ったことのある二つ名**をそのまま当てる（`remember_epithets`）。
    当たらなければ助詞の `の` で見るが、**`の` の手前が仮名だけなら切らない**。
    `たけのうち` `みのり` は名前そのもので、切ると鍵が `ウチ` `リ` に化ける
    （VERIFICATION.md §3.30）。
    二つ名は `隻眼の` `重鉄の` `元傭兵の` のように漢字を含むので、
    そこで見分ける（仮名だけの二つ名は取りこぼすが、
    名前を壊すよりは取りこぼすほうがよい）。
    落とした残りが2文字未満になるなら、修飾語ではなく名前そのもの。
    英語の名簿の二つ名は空白を挟んで後ろに付く（`EPITHET_FORMATS`）ので、ラテン文字だけの二つ名は後ろも見る。
    """
    for epithet in _KNOWN_EPITHETS:
        if text.startswith(epithet):
            rest = text[len(epithet):]
            if len(rest) >= 2:
                return rest
    for epithet in _KNOWN_EPITHETS:
        if epithet.isascii() and text.endswith(" " + epithet):
            rest = text[:-(len(epithet) + 1)].rstrip()
            if len(rest) >= 2:
                return rest
    index = text.rfind("の")
    if index <= 0:
        return text
    head, rest = text[:index], text[index + 1:]
    if len(rest) < 2:
        return text
    if all(_is_kana(ch) for ch in head):
        return text          # 仮名だけの前置き ＝ 名前の一部
    return rest


def _fold_voicing(text):
    """濁点・半濁点を落とす。合成済みの文字を一度分解して結合文字を捨てる。"""
    decomposed = unicodedata.normalize("NFD", text)
    stripped = decomposed.replace(VOICED, "").replace(SEMI_VOICED, "")
    return unicodedata.normalize("NFC", stripped)


def to_katakana(text):
    """平仮名を片仮名へ（`ゐ` `ゑ` まで。`ゝ` などは対象外）。"""
    return "".join(chr(ord(ch) + 0x60) if 0x3041 <= ord(ch) <= 0x3096 else ch
                   for ch in text)


def _fold_kana(text):
    """平仮名を片仮名へ寄せ、綴りの飾りを落とす。"""
    text = to_katakana(text)
    for src, dst in DIGRAPHS:
        text = text.replace(src, dst)
    for src, dst in SMALL_KANA.items():
        text = text.replace(src, dst)
    return text


def _fold_latin(text):
    text = text.lower()
    for src, dst in LATIN_FOLD:
        text = text.replace(src, dst)
    # 重ねた字（`Bell` / `Bel`）は同じ読み。
    # ラテン文字だけ。
    # 仮名で潰すと `ナナシ` が `ナシ` になり、別人が同じ鍵に落ちる。
    out = []
    for ch in text:
        if out and out[-1] == ch and "a" <= ch <= "z":
            continue
        out.append(ch)
    return "".join(out)


def canonical(name):
    """名前を「読みの骨」の並びにする。姓名は分けたまま返す。

    戻り値は文字列のタプル。
    比べられるものが何も残らなければ空のタプル。
    """
    if not isinstance(name, str) or not name.strip():
        return ()
    text = unicodedata.normalize("NFKC", name)
    text = _strip_brackets(text)
    text = _strip_epithet(text)
    # 通し番号（`バルガス2`）は名前の違いではない。
    text = re.sub(r"[0-9]+", "", text)

    segments = []
    for chunk in re.split("[" + re.escape(SEPARATORS) + "]", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        chunk = _fold_kana(chunk)
        # 濁点はここでは落とさない（`_near` が比べるときだけ落とす）。
        # 鍵の段階で落とすと、濁点の違いと本当の1文字違いが区別できなくなり、
        # 編集距離の許容と二重に効く（`_near` を参照）。
        chunk = _fold_latin(chunk)
        # 記号と、寄せ切れなかった飾りを落とす。
        # 漢字はそのまま残す。
        chunk = "".join(ch for ch in chunk if ch.isalnum())
        if chunk:
            segments.append(chunk)
    return tuple(segments)


def distance(a, b, limit):
    """編集距離。`limit` を超えると分かった時点で打ち切る。"""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, 1):
        current = [i]
        for j, ch_b in enumerate(b, 1):
            current.append(min(previous[j] + 1,
                               current[j - 1] + 1,
                               previous[j - 1] + (ch_a != ch_b)))
        if min(current) > limit:
            return limit + 1
        previous = current
    return previous[-1]


def allowance(length):
    """この長さの鍵で、何文字までの違いを「同じ」とみなすか。"""
    if SIMILARITY == "strict":
        return 0
    if SIMILARITY == "loose":
        if length >= 6:
            return 2
        return 1 if length >= 3 else 0
    return 1 if length >= 4 else 0


def _near(a, b):
    """2つの鍵が同じ読みか。

    **濁点の違いは編集距離と足し合わせない。**
    鍵を作る段階で濁点を落としてから編集距離を許すと、
    「濁点で1文字寄せて、さらに1文字違ってもよい」＝実質2文字違いが
    同一人物になり、別人の NPC を改名してしまう（VERIFICATION.md §3.30）。

    そこで2段に分ける:

      1. 濁点を残したまま近いか（`SIMILARITY` の許容まで）
      2. 濁点を落として**完全に一致する**か（`FOLD_VOICING`）

    `バルド` / `バルト` は 2 で拾い、`バルガス` / `アルカス` は
    どちらでも拾わない。
    """
    if a == b:
        return True
    limit = allowance(min(len(a), len(b)))
    if limit > 0 and distance(a, b, limit) <= limit:
        return True
    return bool(FOLD_VOICING) and _fold_voicing(a) == _fold_voicing(b)


def too_close(left, right):
    """2つの鍵が同じ人に見えるか。"""
    if not left or not right:
        return False
    if _near("".join(left), "".join(right)):
        return True
    # 片方が姓名、もう片方が名だけ（バルガス / バルガス・ドレイク）。
    if len(left) == 1 or len(right) == 1:
        return any(_near(one, other) for one in left for other in right)
    # どちらも姓名なら、全部が含まれているときだけ同一とみなす。
    # 姓か名の片方だけが同じ（アレン・スミス / アレン・ジョーンズ）は別人。
    return all(any(_near(one, other) for other in right) for one in left) \
        or all(any(_near(one, other) for other in left) for one in right)


# ================================================== 名簿から名前を選ぶ

def names_path(mod_dir, basename):
    """`mod_dir` は `apply()` の外では None（GAME.md §2.12）。呼ぶ側が控えること。"""
    return os.path.join(mod_dir, basename) if mod_dir else None


def roster_language(lang):
    """言語 `lang` が引く名簿の言語。名簿を持つ言語（`NAMES_FILE_NAMES`）はその言語、日本語と省いたときは None（日本語の名簿）。

    表に無い言語は `FALLBACK_NAMES_LANGUAGE`（英語。TECH.md §5.17）。
    """
    if not lang or lang == "ja":
        return None
    return lang if lang in NAMES_FILE_NAMES else FALLBACK_NAMES_LANGUAGE


def pick_path(mod_dir, lang=None):
    """手元の名簿が在ればそれ、無ければ同梱を返す。どちらも無ければ None。

    `lang` は名簿の言語。省けば日本語の名簿（前の版と同じ）。表に無い言語は英語の名簿（`roster_language`）。
    その言語の名簿（`NAMES_FILE_NAMES`）が手元にも同梱にも無ければ、日本語の名簿へ落ちる。
    """
    code = roster_language(lang)
    names = [NAMES_FILE_NAMES[code]] if code in NAMES_FILE_NAMES else []
    for user_name, bundled_name in names + [(NAMES_FILE_NAME, DEFAULT_NAMES_FILE_NAME)]:
        user = names_path(mod_dir, user_name)
        if user and os.path.isfile(user):
            return user
        bundled = names_path(mod_dir, bundled_name)
        if bundled and os.path.isfile(bundled):
            return bundled
    return None


def usable(value):
    """名簿の1件として使える文字列か。壊れた1件はその1件だけ捨てる。"""
    if not isinstance(value, str):
        return False
    got = value.strip()
    return bool(got) and len(got) <= NAME_LIMIT and not any(
        ch in BAD_NAME_CHARS or ord(ch) < 0x20 for ch in got)


def read_roster(path, report=None):
    """名簿を読む。`(名前の表, 二つ名)` を返す。読めなければ `({}, [])`。

    知らない鍵は黙って無視する。
    別の道具で作った名簿をそのまま置けるようにするため。
    読む鍵が1つも無ければ空で返り、呼んだ側が警告を出す。
    読みはローダの `read_json`（手で直して BOM が付いた名簿も読み、在るのに読めなければ `report` に残す）。
    """
    if not path:
        return {}, []
    data = read_json(path, None, report=report)
    if not isinstance(data, dict):
        return {}, []
    names = {}
    for key in NAME_KEYS:
        rows = data.get(key)
        if isinstance(rows, list):
            # 名簿に同じ名前が2度出ていたら1度だけ数える。
            picked, seen = [], set()
            for row in rows:
                got = row.strip() if isinstance(row, str) else row
                if usable(got) and got not in seen:
                    seen.add(got)
                    picked.append(got)
            names[key] = picked
    epithets = [row.strip() for row in data.get(EPITHET_KEY, [])
                if usable(row)] if isinstance(data.get(EPITHET_KEY), list) else []
    # 読みの骨を採るときに剥がせるよう、配る二つ名を覚えておく。
    remember_epithets(epithets)
    return names, epithets


def gender_of(context):
    """`male` / `female` のどちら側の名簿を引くか。

    `category` は年代と性別を1つで持っている（`young man` / `teenage girl`）。
    `woman` は `man` を含むので女性を先に見る。
    読めなければ引く（名簿を男女で分けている以上、どちらかに倒すしかない）。
    """
    text = ""
    if isinstance(context, dict):
        for key in ("category", "gender", "sex"):
            value = context.get(key)
            if isinstance(value, str):
                text += " " + value.lower()
    if any(word in text for word in FEMALE_WORDS):
        return "female"
    if any(word in text for word in MALE_WORDS):
        return "male"
    return RNG.choice(NAME_KEYS)


def wants_epithet():
    return RNG.random() * 100 < EPITHET_CHANCE


def epithet_for(epithets):
    """二つ名。名簿の3つの形（`「死神」` / `沈黙の` / `死を運ぶ`）はどれも
    そのまま名前の前に付く。"""
    return RNG.choice(epithets) if epithets else ""


def with_epithet(name, epithet, lang=None):
    """名前に二つ名を付ける。付け方は `lang`（省けば今のプロンプトの言語）の名簿の言語（`roster_language`）の書式（`EPITHET_FORMATS`）。

    日本語は前に付ける（前の版と同じ）。表に無い言語は英語の書式（前の版は前に付けていた）。二つ名が空なら名前のまま。
    """
    if not epithet:
        return name
    template = EPITHET_FORMATS.get(roster_language(lang or llm.prompt_language()))
    if template is not None:
        return template.format(name=name, epithet=epithet)
    return epithet + name


def candidates(pool):
    """名簿を引く順に並べて返す。

    位置を頭から探さない。
    名簿の前の方だけが使われて、遊ぶたび同じ名前が並ぶことになる。
    全部を混ぜてから前へ進むので、空いている名前が均等に出る。
    """
    order = list(pool)
    RNG.shuffle(order)
    return order


# ================================================================== 本体

def apply(ctx):
    log_path = ctx.out_path(LOG_BASENAME)
    # 名簿は MOD のフォルダの中。
    # **`ctx.mod_dir` は `apply()` の中で控える**（外では None になる。
    # GAME.md §2.12 で実際に踏んでいる）。
    mod_dir = ctx.mod_dir
    # 言語コード → (名簿の言語, パス, 名前の表, 二つ名)。名簿はプロンプトの言語で引く（docstring の「名簿は言語ごと」）。
    # 注入の時点で言語が決まっていないこともあるので、付け直すときにも引き直す（`roster_for`）。
    rosters = {}
    current = {"lang": None}

    def roster_for(lang=None):
        code = lang or llm.prompt_language()
        if code not in rosters:
            path = pick_path(mod_dir, code)
            # 落ちた先が日本語の名簿なら、二つ名の付け方も日本語（`with_epithet`）。表に無い言語は英語の名簿（`roster_language`）
            key = roster_language(code)
            used = key if key in NAMES_FILE_NAMES and path and \
                os.path.basename(path) in NAMES_FILE_NAMES[key] else "ja"
            got_names, got_epithets = read_roster(path, report=ctx.log_exc)
            rosters[code] = (used, path, got_names, got_epithets)
            current["lang"] = code
            if len(rosters) > 1:
                write("roster for {}: {}".format(code, os.path.basename(path) if path else None))
        elif current["lang"] != code:
            # 読みの骨で剥がす二つ名を、今の言語の名簿のものに戻す
            remember_epithets(rosters[code][3])
            current["lang"] = code
        return rosters[code]

    _used, roster_path, names, epithets = roster_for()
    # id -> (鍵, 表示上の名前)。
    # 世界を読み直すたびに作り直す。
    known = {}
    # ロード中は「既にいる人」を見ている。
    # 深さで数えるのは start_game の中から
    # load_game_new が呼ばれても壊れないようにするため。
    loading = {"depth": 0}
    # (id, 元の名前) ごとに1回だけ記録する。
    # 同じ NPC が2つの経路から来ても、直せない重複がロードのたびに現れても、
    # 行が増えないように。
    seen = set()

    write = ctx.logger(LOG_BASENAME, tag="[NPCNAME]")

    find_app = ui.find_app     # 走っている app の探し方はローダの語彙

    def npc_tables(app):
        """id を鍵に持つ素データの辞書を全部返す（GAME.md §2.23）。"""
        tables = []
        for holder_name in ("save_data_dict", "world_dict"):
            holder = frames.attr(app, holder_name, None)
            if isinstance(holder, dict):
                npcs = holder.get("npcs")
                if isinstance(npcs, dict):
                    tables.append(npcs)
        return tables

    def is_npc(app, cid):
        """素データに載っている id か。敵と魔物はここに載らない。"""
        if cid is None:
            return False
        return any(str(cid) in npcs for npcs in npc_tables(app))

    def raw_npc(app, cid):
        """その NPC の素データ（職業・人物像）。頼み文に載せる用。"""
        for npcs in npc_tables(app):
            entry = npcs.get(str(cid))
            if isinstance(entry, dict):
                return entry
        return None

    def rewrite_raw(app, cid, old, new):
        """id を鍵に持つ辞書の `name` を全部書き換える。

        既にある鍵への代入なので、セーブの項目の並びは動かない（GAME.md §2.23）。
        """
        touched = 0
        for npcs in npc_tables(app):
            entry = npcs.get(str(cid))
            if isinstance(entry, dict) and entry.get("name") == old:
                entry["name"] = new
                touched += 1
        return touched

    def rewrite_texts(app, cid, old, new):
        """同じ町の人物の文の中の古い名前を直す（docstring の節）。組み立て済みの人物も直す。直した人数。"""
        touched, others = set(), set()
        for npcs in npc_tables(app):
            touched.update(rename_in_texts(npcs, cid, old, new))
            others |= longer_names(npcs, cid, old)
        if not touched:
            return 0
        world = frames.attr(app, "world", None)
        people = frames.attr(world, "characters", None) if world is not None else None
        people = list(people.values()) if isinstance(people, dict) else list(people or ())
        for person in people:
            if str(frames.attr(person, "id", None)) in touched:
                rewrite_own_texts(person, old, new, others)
        return len(touched)

    def rewrite_own_texts(person, old, new, others):
        """組み立て済みの1人（`Character`）の文を直す。"""
        for field in TEXT_FIELDS:
            text = frames.attr(person, field, None)
            if isinstance(text, str) and old in text:
                setattr(person, field, replace_name(text, old, new, others))

    def rewrite_copy(app, cid, value, old, new):
        """ゲームから渡された辞書が素データの写しなら、その文も直す。素データそのものなら、もう直っている。"""
        tables = npc_tables(app) if app is not None else []
        if tables and not any(npcs.get(str(cid)) is value for npcs in tables):
            rename_in_texts(dict(tables[0], **{str(cid): value}), cid, old, new, only=cid)

    def clash_with(key, cid, roster=None):
        """名簿（既定は今の世界の控え `known`）の中で `key` と同じ人に見える相手。無ければ None。

        舐めるのは写し。起動の当て直しの種まき（ワーカーのスレッド）が舐めている間に、ゲームのスレッドの
        人物の登録が `remember` で書き足し、`dictionary changed size during iteration` で種まきが落ちた（VERIFICATION.md §3.109）。
        """
        for other_id, (other_key, other_name) in list((known if roster is None else roster).items()):
            if str(other_id) == str(cid):
                continue
            if too_close(key, other_key):
                return other_id, other_name
        return None

    def remember(cid, key, name):
        known[str(cid)] = (key, name)

    def rename_to(name, cid, context, roster=None):
        """名簿から、まだ使われていない名前を選ぶ。選べなければ None。

        名簿は男女で分かれているので、片方が尽きたらもう片方も見る（尽きるほど NPC が居る世界で、
        名前が付かないほうを選ぶ理由が無い）。
        """
        used, _path, pool_names, pool_epithets = roster_for()
        gender = gender_of(context)
        pools = [gender] + [key for key in NAME_KEYS if key != gender]
        head = epithet_for(pool_epithets) if wants_epithet() else ""
        for pool_name in pools:
            for candidate in candidates(pool_names.get(pool_name) or []):
                fresh = with_epithet(candidate, head, used)
                key = canonical(fresh)
                if not key or clash_with(key, cid, roster) is not None:
                    continue
                return fresh
        return None

    def resolve(cid, name, where, app=None, context=None):
        """名前を1つ裁く。改名したときだけ新しい名前を返す。

        控えへの登録はここで必ず行う（改名しなかった重複も相手として残す）。
        """
        kept = known.get(str(cid))
        if kept is not None and kept[1] == name:
            # この NPC はもう裁いた。
            # `generate_character` で付けた名前を受け皿の
            # `Character.__init__` がもう一度付け直さないための番人で、
            # `ALWAYS_RENAME` のときはこれが唯一の歯止めになる（衝突していなくても改名する経路なので、
            # 名前で見分けられない）。
            return None
        key = canonical(name)
        if not key:
            return None

        found = clash_with(key, cid)
        mark = (str(cid), name)
        if loading["depth"] > 0:
            # 既に世界に居る人。
            # 重複だけを、しかも許しがあるときだけ直す。
            wanted = found is not None and FIX_EXISTING
        else:
            # これから生まれる人。
            # `ALWAYS_RENAME` なら重複していなくても付け直す。
            wanted = ALWAYS_RENAME or found is not None
        # 直そうとして名簿が尽きたのか、既にいる人なので直さなかったのか
        why = "no free name in the roster" if wanted else "already in the world"

        fresh = rename_to(name, cid, context) if wanted else None
        if fresh is None:
            # 直せなくても控えには載せる。
            # 3人目が来たときの相手になる。
            remember(cid, key, name)
            if found is not None and mark not in seen:
                seen.add(mark)
                write("{}: id={!r} {!r} clashes with id={!r} {!r} -- left as it is ({})"
                      .format(where, cid, name, found[0], found[1], why))
            return None

        remember(cid, canonical(fresh), fresh)
        touched = rewrite_raw(app, cid, name, fresh) if app is not None else 0
        told = rewrite_texts(app, cid, name, fresh) if app is not None else 0
        if mark not in seen:
            seen.add(mark)
            write("{}: id={!r} {!r} -> {!r}  ({}; {} raw table(s); texts of {} resident(s))".format(
                where, cid, name, fresh,
                "clashed with id={!r} {!r}".format(*found) if found is not None
                else "always renaming", touched, told))
        return fresh

    def seed(app, where):
        """名簿を控え直す。世界が変わったら突き合わせ相手も変わる。

        ここで見つかる重複は既に世界に居るので、
        `FIX_EXISTING` が立っていない限り改名しない（`loading` を立てたまま裁く）。
        """
        known.clear()
        if app is None:
            return 0
        world = frames.attr(app, "world", None)
        characters = frames.attr(world, "characters", None) if world is not None else None
        # 名簿の入れ物は辞書とは限らない（GAME.md §2.8）。
        if isinstance(characters, dict):
            people = list(characters.values())
        elif isinstance(characters, (list, tuple)):
            people = list(characters)
        else:
            people = []
        player = frames.attr(app, "player", None)
        if player is not None:
            # プレイヤーは改名しないが、突き合わせ相手には入れる。
            name = frames.attr(player, "name", None)
            key = canonical(name) if isinstance(name, str) else ()
            if key:
                remember(frames.attr(player, "id", None) or "__player__", key, name)
        fixed = 0
        for character in people:
            name = frames.attr(character, "name", None)
            cid = frames.attr(character, "id", None)
            if not isinstance(name, str):
                continue
            fresh = resolve(cid, name, where, app, raw_npc(app, cid))
            if fresh is not None:
                try:
                    character.name = fresh
                    fixed += 1
                except Exception:
                    ctx.log_exc("npc name: could not rename {!r}".format(name))

        # まだ組み立てられていないが、セーブの素データには居る人も控える。
        # `world.characters` と `npcs` は件数が違う（GAME.md §2.23）ので、
        # ここを控えないと、後から組み立てられた古参を新顔と取り違える。
        # `ALWAYS_RENAME` のときはそれがそのまま「昔からの知り合いが突然改名する」になるので、
        # この控えがその歯止めになっている。
        for npcs in npc_tables(app):
            # 写しを回す。ゲームの辞書なので、種まきの間にゲームのスレッドが人物を足すと `clash_with` と同じに落ちる
            for cid, entry in list(npcs.items()):
                if str(cid) in known or not isinstance(entry, dict):
                    continue
                raw = entry.get("name")
                if isinstance(raw, str):
                    # 突き合わせにも通す（控えるだけだと、片方が未組み立ての既存の重複を記録も改名もしない。
                    # 組み立てた後は `resolve` の番人が素通しにする）。
                    resolve(cid, raw, where, app, entry)
        return fixed

    # -------------------------------------------------- 本命: 素データを直す
    @ctx.wrap("__main__:World.generate_character")
    def generate_character(orig, self, *args, **kwargs):
        # 引数は来た形のまま orig へ渡し、値は名前でも位置でも読む
        character_id = frames.arg(args, kwargs, "character_id", 0)
        value = frames.arg(args, kwargs, "character_value", 1)
        try:
            if isinstance(value, dict):
                name = value.get("name")
                if isinstance(name, str):
                    app = find_app()
                    # 素データそのものが人物像。
                    # 頼み文にそのまま載せる。
                    fresh = resolve(character_id, name, "generate_character",
                                    app, value)
                    if fresh is not None:
                        # 渡された辞書と、素データの辞書の両方を直す。
                        # 同じ辞書のこともあるが、二重に書いても結果は変わらない。
                        value["name"] = fresh
                        rewrite_copy(app, character_id, value, name, fresh)
        except Exception:
            # 名前のために NPC の生成を落とさない。
            ctx.log_exc("npc name: could not check {!r}".format(character_id))
        return orig(self, *args, **kwargs)

    # ------------------------------------------------------------ 受け皿
    @ctx.wrap("scripts.characters:Character.__init__")
    def character_init(orig, self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            if not frames.attr(self, "is_player", False):
                name = frames.attr(self, "name", None)
                cid = frames.attr(self, "id", None)
                app = find_app()
                # 敵と魔物は素データの `npcs` に載らない。
                # 同じ名前が並んでよい。
                if isinstance(name, str) and is_npc(app, cid):
                    fresh = resolve(cid, name, "Character.__init__", app,
                                    raw_npc(app, cid))
                    if fresh is not None:
                        self.name = fresh
        except Exception:
            ctx.log_exc("npc name: sanitize failed; leaving the name as it is")
        return result

    # ------------------------------------------ 世界が変わったら控え直す
    # ロードと新規開始の前後はローダの窓口 `loads` から呼ばれる（TECH.md §3.3.21）。
    def before_load(call):
        # ロードの最中に組み立てられる NPC も、その後の控え直しも、
        # どちらも「既に世界に居る人」として裁く。
        # 外側の1回で前の世界の控えを捨てる。
        # 残すと、ロードの最中に組まれる NPC を別の世界の名前と突き合わせ、
        # `FIX_EXISTING` では居もしない相手との衝突で改名してしまう。
        # 入れ子（start_game の中の load_game_new）では、外側が控えた分を消さない。
        if loading["depth"] == 0:
            known.clear()
        loading["depth"] += 1

    def after_load(call):
        # `always=True`。ロードが投げても深さは戻す。
        try:
            if call.error is None:
                try:
                    self = call.obj
                    app = (self if frames.attr(self, "world", None) is not None
                           else find_app())
                    fixed = seed(app, call.label)
                    if fixed:
                        ctx.log("npc name: renamed {} duplicate(s) already in the world; "
                                "see out/{}".format(fixed, LOG_BASENAME))
                except Exception:
                    ctx.log_exc("npc name: seeding the roster failed")
        finally:
            loading["depth"] -= 1

    loads.on(ctx.mod_name or "120_fix_npc_name_collision", ctx, (loads.LOAD, loads.NEW_GAME),
             before=before_load, after=after_load, always=True, write=write)

    # ------------------------------------- 一括生成で書かれる住人（docstring の節）
    # 開始の後にローダが MOD を適用し直し、書き込みは新しい世代のフックが受けるので、`sys` に置いて引き継ぐ。
    bulk = state.process_store(BULK_ATTR, {"depth": 0})
    bulk_lock = threading.Lock()

    @ctx.wrap("__main__:InstantaleApp.run_world_bulk_generation", required=False)
    def run_world_bulk_generation(orig, self, *args, **kwargs):
        bulk["depth"] += 1
        try:
            return orig(self, *args, **kwargs)
        finally:
            bulk["depth"] -= 1

    def fix_written(npcs, before, area_id):
        """`npcs` に新しく増えた住人を、その世界の住人と突き合わせて直す。直した数。"""
        roster = {}
        # 写しを回す（ゲームの辞書。ほかの2か所と同じく、回している間にゲームのスレッドが人物を足すと落ちる）
        rows = list(npcs.items())
        fresh_ids = [cid for cid, _entry in rows if cid not in before]
        for cid, entry in rows:
            if cid in fresh_ids or not isinstance(entry, dict):
                continue
            name = entry.get("name")
            key = canonical(name) if isinstance(name, str) else ()
            if key:
                roster[str(cid)] = (key, name)
        # まだ裁いていない新顔の名前。付け直す先に選ぶと、後でその新顔が重複になる
        waiting = {}
        for cid in fresh_ids:
            name = npcs[cid].get("name") if isinstance(npcs.get(cid), dict) else None
            key = canonical(name) if isinstance(name, str) else ()
            if key:
                waiting[str(cid)] = (key, name)
        fixed = 0
        for cid in sorted(fresh_ids, key=lambda value: (len(str(value)), str(value))):
            entry = npcs.get(cid)
            name = entry.get("name") if isinstance(entry, dict) else None
            key = canonical(name) if isinstance(name, str) else ()
            if not key:
                continue
            waiting.pop(str(cid), None)
            found = clash_with(key, cid, roster)
            fresh = None
            if ALWAYS_RENAME or found is not None:
                # 新顔の名前まで避けると残らないときは、裁き終えた人だけを避ける
                fresh = (rename_to(name, cid, entry, dict(waiting, **roster))
                         or rename_to(name, cid, entry, roster))
            if fresh is None:
                roster[str(cid)] = (key, name)
                if found is not None:
                    write("bulk area {}: id={!r} {!r} clashes with id={!r} {!r} -- left as it is "
                          "(no free name in the roster)".format(area_id, cid, name, found[0], found[1]))
                continue
            entry["name"] = fresh
            told = rename_in_texts(npcs, cid, name, fresh)
            roster[str(cid)] = (canonical(fresh), fresh)
            fixed += 1
            write("bulk area {}: id={!r} {!r} -> {!r}  ({}; texts of {} resident(s))".format(
                area_id, cid, name, fresh,
                "clashed with id={!r} {!r}".format(*found) if found is not None else "always renaming", len(told)))
        return fixed

    @ctx.wrap("save_area_json:write_area_data_to_world_dict", required=False)
    def write_area_data_to_world_dict(orig, world_dict, *args, **kwargs):
        if not bulk["depth"]:
            return orig(world_dict, *args, **kwargs)
        npcs = world_dict.get("npcs") if isinstance(world_dict, dict) else None
        before = set(npcs) if isinstance(npcs, dict) else set()
        result = orig(world_dict, *args, **kwargs)
        try:
            npcs = world_dict.get("npcs") if isinstance(world_dict, dict) else None
            if isinstance(npcs, dict):
                with bulk_lock:
                    fix_written(npcs, before, frames.arg(args, kwargs, "area_id", 0))
        except Exception:
            # 名前のために一括生成を落とさない
            ctx.log_exc("npc name: could not check the residents written by the bulk generation")
        return result

    # 注入した時点で世界が動いていれば、そこから名簿を作る。
    loading["depth"] += 1
    try:
        seed(find_app(), "injection")
    except Exception:
        ctx.log_exc("npc name: boot seeding failed")
    finally:
        loading["depth"] -= 1

    # 名簿が読めていないと改名が1件も起きない。
    # 必ず名指しで報告する（黙って何もしない MOD になるのが一番分かりにくい）。
    if not any(names.get(key) for key in NAME_KEYS):
        ctx.log("npc name dedup: no roster; nothing will be renamed. expected {} or {} "
                "in the mod folder (tried {})".format(
                    NAMES_FILE_NAME, DEFAULT_NAMES_FILE_NAME, roster_path),
                level="WARN")
    else:
        ctx.log("npc name dedup: roster={} ({}); epithets={} at {}%; "
                "similarity={} fold_voicing={} fix_existing={}; log={}".format(
                    os.path.basename(roster_path),
                    " ".join("{}={}".format(key, len(names.get(key) or ""))
                             for key in NAME_KEYS),
                    len(epithets), EPITHET_CHANCE,
                    SIMILARITY, FOLD_VOICING, FIX_EXISTING, log_path))
