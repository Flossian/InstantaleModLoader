# -*- coding: utf-8 -*-
"""アイテム画像の拡充: 偏りを散らし、素材に無い絵を足す。

素のゲームはアイテム生成時の外見文（item_appearance、英語一文）を埋め込み、
`Data/item_embeddings/<item_detail>.json` の画像埋め込みと突き合わせて最も似た1枚を選ぶ（`Embedding.get_similar_id.get_similar_embedding_id`）。
乱数が無い argmax なので、外見文が定型化している品種では同じ画像に集中する（実測: potion は 52個中35個が同じ1枚。
調査の全数値は VERIFICATION.md §3 の 128_ の項）。

仕様は2行に尽きる:

- **同じアイテムの再入手は同じ絵**（同じ敵の同じドロップ・再ドロップ）
- **別のアイテムには別の絵**（別名なのに同じ見た目、を避ける）

これを1つの表で達成する。**「外見文 → 絵」の対応を世界ごとに
`state/item_image/<世界>.json` へ永続化**し、

- 対応表にある外見文 → その絵を返す（ログは `kept`）。その絵が今の辞書と設定で候補から外れていれば、
  捨てて選び直す（ログは `dropped`。描き直しや足した絵で辞書の説明が替わった後に、前の版の選択を引きずらない）。
  ドロップの定義（名前と外見文）はクエスト生成時に作られてセーブに保存される
  ので、同じドロップは必ず同じ外見文で来る ― 名前の解決は要らない
- 初めての外見文 → 類似度が top1 の SIM_FLOOR 倍以上の候補を最大 TOP_K 件とり、
  **対応表でまだ使われていない（使用数最少の）絵**を割り当てる（同数なら
  類似度の高いほう。乱数は無い）。ログは `chose`

使用数は対応表の値から数えるので、別のカウントは持たない。過去の版が
`counts` として残した累計は `legacy_counts` として読み、使用数の下駄に
足し続ける（見せた履歴を捨てないため。新規には書かない）。

併せて、素の埋め込み辞書に無い305枚（document 105 / creature_part 171 /
mushroom 28 / accessory 1）の追加辞書 `data/<item_detail>.json` を実行時に
合成して選択肢に加える（キャプションを付けて同じ埋め込み空間で作ったもの。
作り方は build/README.md）。

もう1つ、素材に無い絵を足す。銃と爆発物・中世の武器と防具・魔法武器・防具と服と装身具。
どれも画像生成 AI で作った一枚絵から起こした。
分類は同じ種類の元画像をまとめた単位（品の種類：ジャンル。`categories.json` の `sources`）。
絵と辞書は分類ごとのフォルダに分ける（`images/<分類>/`・`data/<分類>/<品種>.json`）。
分類ごとの設定で使い方を決める（使わない／素の絵と混ぜる／別扱い）。使わない分類は辞書を読まない。分類のフォルダを消しても動く。
絵はゲームのフォルダには置かず、`images/<分類>/Assets/images/item_candidates_dark/<品種>/` に
持つ。ゲームは絵を `Assets/images/item_candidates_dark/<品種>/<鍵>.png` の相対パスで
引き、Kivy はそのパスが無いと探し先（`resource_add_path`）を順に見るので、
`images/<分類>/` を探し先に足せば同じ相対パスのまま表示される（作り方と出どころは
build/README.md）。
別扱いの分類の絵は、top1 がその分類のときだけ候補にし、そのときはその分類だけを候補にする。
素の絵も合う絵が無い外見文（top1 の類似度が低い大剣など）で、使用数最少の規則が
未使用の銃や制服を選ぶのを防ぐため。逆に銃の外見文で、まだ使っていない剣が選ばれることも無い。

素の絵は、同じ物・同じ向きのまま足した絵の絵柄で描き直した絵（`images/redraw/`）で見せる（USE_REDRAW）。
品の絵を描く部品に渡すパスだけを替え、品の image_src は素の絵のパスのまま。選ぶときも、描き直しのある素の絵の説明を
描き直しの一文の埋め込み（`data/redraw/`）に替える。候補は top1 から SIM_GAP より離れた絵を外し、
外見文と色・材質の語が食い違う絵は TAG_PENALTY だけ下げてから決める（USE_REDRAW を入れているときだけ。作り方は build/README.md、測った値は VERIFICATION.md §3.26）。

セーブには何も足さない。選ばれた image_src がアイテムに書かれるのは素の
ゲームと同じ。履歴を消してやり直したいときは該当世界の
`state/item_image/<世界>.json` を消せばよい。

対象はゲーム側の関数1つだけ。`__main__` への別名の張り替えはローダに任せる:

    Embedding.get_similar_id:get_similar_embedding_id(query_text, item_sub_type)
"""

import os
import re
import shutil
import sys
import threading
import typing

from instantale_modloader import frames, items, llm, patch, read_json
from instantale_modloader.state import (UNKNOWN_WORLD, WorldSettings,
                                        world_filename, world_key)

# 候補を類似度上位から最大何件まで広げるか。
TOP_K = 10

# 候補に入れる類似度の下限（top1 の類似度に対する比）。
# クエリの近傍が密な品種では TOP_K 件まで開き、
# 急落する品種（clothing 等）では自動的に絞れる。
SIM_FLOOR = 0.8

# 候補の幅の上限（類似度の差）。top1 からこれより離れた絵は、SIM_FLOOR の比の内でも候補にしない。0 なら比だけで決める。
# 比だけだと top1 0.83 の外見文に 0.67 の絵まで候補に入り、使用数最少の規則で色や物の違う絵が付いた（VERIFICATION.md §3.26）
SIM_GAP = 0.05

# 外見文と絵の説明文で、色の語（または材質の語）が食い違う絵の類似度から引く値。0 なら引かない。
# 埋め込みは物の名前を重く、色の語を軽く見るので、「淡い青の小瓶」に橙の小瓶が付く。説明文の分かる絵だけを比べる
# （足した絵・追加辞書の絵・描き直した素の絵。説明文はビルドで語の組 `data/tags.json` にしておく）
# 引くのは USE_REDRAW を入れているときだけ（切っていると素の絵の語の組が無く、足した絵だけが下がる）
TAG_PENALTY = 0.05
TAGS_FILE = "tags.json"
# 語の組。1つの語が2つの組に入ってよい（teal は緑と青）。dark・pale のような明暗の語は色に数えない
COLOR_WORDS = {
    "red": "red crimson scarlet ruby blood-red maroon",
    "orange": "orange amber copper rust rusty rusted",
    "yellow": "yellow golden gold yellowed",
    "green": "green emerald jade olive moss mossy teal",
    "blue": "blue azure navy cyan sapphire teal turquoise",
    "purple": "purple violet lavender magenta amethyst",
    "pink": "pink rose rose-colored",
    "brown": "brown tan bronze copper rust rusty rusted wooden",
    "black": "black obsidian charcoal ebony",
    "white": "white ivory cream milky bone-white",
    "grey": "grey gray silver silvery iron-grey ashen steel",
}
MATERIAL_WORDS = {
    "metal": "iron steel metal metallic bronze brass copper silver gold golden tin alloy chrome rusted rusty",
    "wood": "wood wooden oak timber bark",
    "leather": "leather hide pelt",
    "cloth": "cloth linen silk wool fabric cotton burlap canvas",
    "glass": "glass crystal crystalline",
    "stone": "stone rock marble granite pebble",
    "bone": "bone bones ivory",
    "paper": "paper parchment",
    "ceramic": "ceramic clay pottery porcelain earthen",
    "plastic": "plastic",
}

# 描き直しを使うか。描き直しは素の絵を同じ物・同じ向きで、足した絵の絵柄に揃えて描き直した絵（`images/redraw/<品種>/<鍵>.png`）。
# 使うと、素の絵を表示するときは描き直しを見せ、選ぶときの素の絵の説明も描き直しの一文の埋め込み（`data/redraw/<品種>.json`）に替える。
# 画面に出る絵の説明で選ぶので、素の説明が絵と違う物を指していた絵も外見文に合う（VERIFICATION.md §3.26）。
# セーブの image_src は素の絵のパスのまま。切れば素の絵と素の説明に戻る。描き直しの無い鍵は素の絵のまま。既定は切
USE_REDRAW = False
REDRAW_DIRNAME = "redraw"

# 物の種類を LLM に確かめる。文の埋め込みは色・材質・付属物の一致を物の名前より重く見ることがあり、
# 革のベルトに革の小袋、短い槍に長剣が付く。似た順の上位 KIND_TOP 枚のキャプションを LLM に見せて、外見文と同じ種類の物を
# 写している絵と、その中でいちばん合う1枚を答えさせる。いちばん似た絵がその1枚なら、候補から違う種類の絵だけを外す
# （使用数で散らすのは今までどおり）。別の絵なら、その1枚を付ける。同じ種類の絵が無いときは、同じ答えで返させた
# 物の種類の名詞句（色・材質・飾りを除いた短い英語）だけで似た順を出し直して選ぶ（飾りの語が物の名前より重く効いて、
# 合う絵が上位の外に押し出された外見文を拾う。見せる枚数は増やさない）。名詞句で出し直しても自分の部位の
# いちばん似た絵が KIND_NOUN_MIN 未満で、ほかの部位にも CROSS_SLOT_MIN 以上の絵が無いときは、合う絵が無い物として
# 選び直さない（外見文の飾りに合う絵のほうが近い）。LLM が答えない・名詞句が読めない
# ときは、確かめないときと同じ選び方。聞くのは初めての外見文だけ（同じ外見文は対応表から引く）。既定は切
# （素のゲームに無い LLM へのリクエストが1品につき1回増える。測った値は VERIFICATION.md §3.26）
KIND_CHECK = False
KIND_TOP = 10
KIND_TIMEOUT = 20
KIND_MAX_TOKENS = 128
KIND_NOUN_LIMIT = 60
KIND_NOUN_MIN = 0.40
KIND_MANAGER = "mod_item_image_kind"
CAPTIONS_FILE = "captions.json"
KIND_SYSTEM = ("You check which pictures show the same kind of object as a game item. "
               "Each picture is described by a caption.\n"
               "List every picture whose caption shows the same kind of object as the item "
               "(a belt is not a pouch, a spear is not a sword, a pot of ointment is not a cup of tea, a tooth is not a paw). "
               "Ignore colour, material and small details: a red vial and a blue vial are the same kind.\n"
               "If no caption shows the same kind of object, answer with an empty list.\n"
               "Then give in \"best\" the number of the one listed picture that fits the item best (0 if the list is empty).\n"
               "Finally give in \"noun\" the kind of object the item is, as a short English noun phrase "
               "without colour, material or decoration (for example \"spear\" or \"pot of ointment\"). "
               "If the bare noun can also name a different object, add the word that tells which one "
               "(\"dragon scale\" or \"weighing scale\", not \"scale\").")


def kind_prompt(text, captions):
    """物の種類を確かめるリクエストの本文。絵は似た順に 1 から番号を振る。"""
    lines = ["Item: " + text, "Pictures:"]
    lines += ["{}. {}".format(n, caption) for n, caption in enumerate(captions, 1)]
    lines.append('Answer with JSON: {"same_kind": [<numbers of the pictures>], "best": <number>, "noun": "<kind of object>"}')
    return "\n".join(lines)


def kind_numbers(data, count):
    """LLM の答えから、同じ種類と答えた絵の番号（1〜count、重複なし、小さい順）。
    同じ種類の絵が無いという答えは空のリスト。読めない答えは None。"""
    if isinstance(data, dict):
        data = data.get("same_kind")
    if not isinstance(data, (list, tuple)):
        return None
    numbers = set()
    for value in data:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            return None
        try:
            number = int(value)
        except ValueError:
            return None
        if 1 <= number <= count:
            numbers.add(number)
    return sorted(numbers)


def kind_best(data, numbers):
    """LLM がいちばん合うと答えた絵の番号。同じ種類と答えた番号（`kind_numbers`。空でないこと）に無い・読めない答えなら、
    その中でいちばん似た絵（番号の小さいもの）。"""
    best = data.get("best") if isinstance(data, dict) else None
    if isinstance(best, bool) or not isinstance(best, (int, float, str)):
        return numbers[0]
    try:
        best = int(best)
    except ValueError:
        return numbers[0]
    return best if best in numbers else numbers[0]


def kind_noun(data):
    """LLM が答えた物の種類の名詞句（空白を詰め、前後の句点と引用符を外したもの）。
    無い・文字列でない・空・KIND_NOUN_LIMIT 字を超えるときは None。"""
    noun = data.get("noun") if isinstance(data, dict) else None
    if not isinstance(noun, str):
        return None
    noun = " ".join(noun.split()).strip(" .\"'")
    if not noun or len(noun) > KIND_NOUN_LIMIT:
        return None
    return noun

# 同梱の追加辞書（素の辞書に無かった305枚。`data/<品種>.json`）を使うか。
# 切ると素の辞書だけで均しをかける（切り分け用）。足した絵の分類（下の IMAGE_SETS）は別の設定。
USE_EXTRA_DICT = True

# 部位をまたいで探す。ゲームが付けた部位に合う絵が無い外見文（包帯が道具、ダイナマイトが薬瓶で来るなど）は、
# 自分の部位でいちばん似た絵が CROSS_SLOT_BELOW 未満のときだけ、同じ 32x32 の部位（CROSS_SLOTS）も見て、
# そちらの最良が CROSS_SLOT_MIN 以上かつ自分 + CROSS_SLOT_MARGIN 以上ならその絵にする。
# 装備品は部位ごとに絵の寸法が違うのでまたがない。決まりの値は選んだ「きつめ」（VERIFICATION.md §3.26）。
# 絵は頼まれた部位のフォルダに `xs.<元の部位>.<鍵>` の名で写す（`state/item_image_cross/`。探し先に足す）。
# 一度付いた絵は、設定を切っても対応表のとおり同じ絵のまま。
CROSS_SLOT = True
CROSS_SLOT_BELOW = 0.55
CROSS_SLOT_MIN = 0.65
CROSS_SLOT_MARGIN = 0.15
CROSS_SLOTS = ("food", "drink", "medicine", "potion", "plant", "mushroom", "tool", "relic", "scrap", "magical_material",
               "other_material", "creature_part", "document", "scroll", "liquid_material", "treasure", "metal", "gem",
               "ore", "accessory")
CROSS_PREFIX = "xs."
CROSS_DIRNAME = "item_image_cross"
IMAGE_REL = os.path.join("Assets", "images", "item_candidates_dark")
# 外した絵の付け替え先の表（`data/` の下。build/build_retired.py が書く）
RETIRED_FILE = "retired.json"
# 埋め込みのモデルの語彙に無い武器の合成語（battleaxe・longsword・shortsword など）は細切れに分かれ、
# 同じ綴りの説明文にしか当たらない（battleaxe が刀剣、shortsword がナイフに当たる）。
# 外見文も足した絵の説明文も、埋め込む前に2語に分ける（build_guns.embed_caption も同じ規則。VERIFICATION.md §3.26）
SPLIT_COMPOUND = (r"\b(battle|war|great|long|short|broad|pole|hand|pick)"
                  r"(swords?|axes?|hammers?|bows?|spears?|shields?|clubs?|scythes?|picks?|maces?)\b")


def split_compound(text):
    """埋め込む文の武器の合成語を2語に分ける（battleaxe → battle axe）。"""
    return re.sub(SPLIT_COMPOUND, r"\1 \2", text, flags=re.IGNORECASE) if isinstance(text, str) else text


def _word_groups(table):
    out = {}
    for group, words in table.items():
        for word in words.split():
            out.setdefault(word, set()).add(group)
    return out


_COLOR_OF = _word_groups(COLOR_WORDS)
_MATERIAL_OF = _word_groups(MATERIAL_WORDS)
_WORD = re.compile(r"[a-z]+(?:-[a-z]+)?")


def tags_of(text):
    """文の (色の組, 材質の組)。どちらも frozenset。英語の語だけを見る（日本語の文は空）。"""
    colors, materials = set(), set()
    for word in _WORD.findall(text.lower()) if isinstance(text, str) else ():
        colors |= _COLOR_OF.get(word, set())
        materials |= _MATERIAL_OF.get(word, set())
    return frozenset(colors), frozenset(materials)


def tags_text(tags):
    """`data/tags.json` に書く形（"red,white|metal"）。どちらも空なら空の文字列。"""
    colors, materials = tags
    return "" if not colors and not materials else "{}|{}".format(",".join(sorted(colors)), ",".join(sorted(materials)))


def parse_tags(text):
    """`tags_text` の逆。読めない値は空の組。"""
    if not isinstance(text, str) or "|" not in text:
        return frozenset(), frozenset()
    colors, _, materials = text.partition("|")
    return frozenset(c for c in colors.split(",") if c), frozenset(m for m in materials.split(",") if m)


def tag_penalty(query_tags, image_tags, penalty):
    """外見文と絵の語の組から、絵の類似度に足す値（0 か負）。色と材質を別々に見て、両方が食い違えば2回引く。
    片方に語が無ければ食い違いとしない（説明文に色を書いていない絵は下げない）。"""
    total = 0.0
    for q, im in zip(query_tags, image_tags):
        if q and im and not (q & im):
            total -= penalty
    return total


def stock_key(src):
    """素の絵の相対パスなら (品種, 鍵)。部位をまたいだ写し `xs.<元の部位>.<鍵>` は元の部位と鍵。それ以外は None。"""
    if not isinstance(src, str):
        return None
    norm = src.replace("\\", "/")
    marker = IMAGE_REL.replace(os.sep, "/") + "/"
    at = norm.find(marker)
    if at < 0 or not norm.endswith(".png"):
        return None
    slot, _, key = norm[at + len(marker):-4].partition("/")
    if key.startswith(CROSS_PREFIX):
        slot, _, key = key[len(CROSS_PREFIX):].partition(".")
    if not slot or not key or "/" in key:
        return None
    return slot, key

# 足した絵の分類ごとの使い方。分類は同じ種類の元画像をまとめた単位（`categories.json`）。
#   off       使わない（その分類の辞書を読まない）
#   mix       素の絵と同じ候補に混ぜる
#   separate  外見文にいちばん似た絵がその分類のときだけ、その分類の中から選ぶ
#             （ダークファンタジーの「麻のチュニック」に制服、を防ぐ。銃の外見文に剣、も起きない）
MODES = ("off", "mix", "separate")
SET_GUN_CYBER = "separate"
SET_GUN_CORP = "separate"
SET_GUN_FANTASY = "separate"
SET_GUN_FUTURE = "separate"
SET_GUN_MODERN = "separate"
SET_GUN_FLINTLOCK = "separate"
SET_GUN_SHOTGUN = "separate"
SET_GUN_SNIPER = "separate"
SET_GUN_EXPLOSIVE = "separate"
SET_WEAPON_MEDIEVAL = "mix"
SET_WEAPON_MAGIC = "mix"
SET_WEAPON_MAGIC_FUSION = "separate"
SET_WEAPON_SF = "separate"
SET_WEAPON_WA = "separate"
SET_WEAPON_MODERN = "separate"
SET_WEAPON_POSTAPOC = "separate"
SET_WEAPON_HIGHFANTASY = "mix"
SET_WEAPON_DARKFANTASY = "mix"
SET_WEAR_MEDIEVAL = "mix"
SET_WEAR_FANTASY = "mix"
SET_WEAR_HIGHFANTASY = "mix"
SET_WEAR_DARKFANTASY = "mix"
SET_WEAR_MAGIC_SF = "separate"
SET_WEAR_EARLYMODERN = "mix"
SET_WEAR_ACCESSORY = "mix"
SET_WEAR_SCHOOL = "separate"
SET_WEAR_MODERN = "separate"
SET_WEAR_CYBER = "separate"
SET_WEAR_SF = "separate"
SET_WEAR_STEAMPUNK = "separate"
SET_WEAR_POSTAPOC = "separate"
SET_WEAR_WESTERN = "separate"
SET_WEAR_JAPANESE = "separate"
SET_WEAR_MILITARY = "separate"
SET_PART_SF = "separate"
SET_PART_STEAMPUNK = "separate"
SET_PART_MAGITECH = "mix"
SET_FOOD_RATION = "separate"
SET_FOOD_BASIC = "mix"
SET_FOOD_DISHES = "separate"
SET_FOOD_EARLYMODERN = "separate"
SET_MEDIC_FANTASY = "mix"
SET_MEDIC_MODERN = "separate"
SET_MEDIC_EARLYMODERN = "separate"
SET_MATERIAL_MAGIC = "mix"
SET_MATERIAL_CREATURE = "mix"
SET_MATERIAL_MODERN = "separate"
SET_TOOL_FANTASY = "mix"
SET_TOOL_GENRE = "separate"
SET_TOOL_JAPANESE = "separate"
SET_TREASURE_FANTASY = "mix"
SET_TREASURE_MODERN = "separate"
SET_TREASURE_HIGHFANTASY = "mix"
SET_TREASURE_DARKFANTASY = "mix"
SET_TREASURE_EARLYMODERN = "separate"
SET_DOCUMENT_MODERN = "separate"
SET_DOCUMENT_FANTASY = "mix"
SET_DOCUMENT_EARLYMODERN = "separate"
IMAGE_SETS = (
    ("gun_cyber", "SET_GUN_CYBER"),
    ("gun_corp", "SET_GUN_CORP"),
    ("gun_fantasy", "SET_GUN_FANTASY"),
    ("gun_future", "SET_GUN_FUTURE"),
    ("gun_modern", "SET_GUN_MODERN"),
    ("gun_flintlock", "SET_GUN_FLINTLOCK"),
    ("gun_shotgun", "SET_GUN_SHOTGUN"),
    ("gun_sniper", "SET_GUN_SNIPER"),
    ("gun_explosive", "SET_GUN_EXPLOSIVE"),
    ("weapon_medieval", "SET_WEAPON_MEDIEVAL"),
    ("weapon_magic", "SET_WEAPON_MAGIC"),
    ("weapon_magic_fusion", "SET_WEAPON_MAGIC_FUSION"),
    ("weapon_sf", "SET_WEAPON_SF"),
    ("weapon_wa", "SET_WEAPON_WA"),
    ("weapon_modern", "SET_WEAPON_MODERN"),
    ("weapon_postapoc", "SET_WEAPON_POSTAPOC"),
    ("weapon_highfantasy", "SET_WEAPON_HIGHFANTASY"),
    ("weapon_darkfantasy", "SET_WEAPON_DARKFANTASY"),
    ("wear_medieval", "SET_WEAR_MEDIEVAL"),
    ("wear_fantasy", "SET_WEAR_FANTASY"),
    ("wear_highfantasy", "SET_WEAR_HIGHFANTASY"),
    ("wear_darkfantasy", "SET_WEAR_DARKFANTASY"),
    ("wear_magic_sf", "SET_WEAR_MAGIC_SF"),
    ("wear_earlymodern", "SET_WEAR_EARLYMODERN"),
    ("wear_accessory", "SET_WEAR_ACCESSORY"),
    ("wear_school", "SET_WEAR_SCHOOL"),
    ("wear_modern", "SET_WEAR_MODERN"),
    ("wear_cyber", "SET_WEAR_CYBER"),
    ("wear_sf", "SET_WEAR_SF"),
    ("wear_steampunk", "SET_WEAR_STEAMPUNK"),
    ("wear_postapoc", "SET_WEAR_POSTAPOC"),
    ("wear_western", "SET_WEAR_WESTERN"),
    ("wear_japanese", "SET_WEAR_JAPANESE"),
    ("wear_military", "SET_WEAR_MILITARY"),
    ("part_sf", "SET_PART_SF"),
    ("part_steampunk", "SET_PART_STEAMPUNK"),
    ("part_magitech", "SET_PART_MAGITECH"),
    ("food_ration", "SET_FOOD_RATION"),
    ("food_basic", "SET_FOOD_BASIC"),
    ("food_dishes", "SET_FOOD_DISHES"),
    ("food_earlymodern", "SET_FOOD_EARLYMODERN"),
    ("medic_fantasy", "SET_MEDIC_FANTASY"),
    ("medic_modern", "SET_MEDIC_MODERN"),
    ("medic_earlymodern", "SET_MEDIC_EARLYMODERN"),
    ("material_magic", "SET_MATERIAL_MAGIC"),
    ("material_creature", "SET_MATERIAL_CREATURE"),
    ("material_modern", "SET_MATERIAL_MODERN"),
    ("tool_fantasy", "SET_TOOL_FANTASY"),
    ("tool_genre", "SET_TOOL_GENRE"),
    ("tool_japanese", "SET_TOOL_JAPANESE"),
    ("treasure_fantasy", "SET_TREASURE_FANTASY"),
    ("treasure_modern", "SET_TREASURE_MODERN"),
    ("treasure_highfantasy", "SET_TREASURE_HIGHFANTASY"),
    ("treasure_darkfantasy", "SET_TREASURE_DARKFANTASY"),
    ("treasure_earlymodern", "SET_TREASURE_EARLYMODERN"),
    ("document_modern", "SET_DOCUMENT_MODERN"),
    ("document_fantasy", "SET_DOCUMENT_FANTASY"),
    ("document_earlymodern", "SET_DOCUMENT_EARLYMODERN"),
)
# 旧い設定名（元画像1枚＝1分類だったころの名前）で書かれたワールド個別設定を読むための表
OLD_SETTINGS = {
    "SET_CREATURE_FANG": "SET_MATERIAL_CREATURE",
    "SET_CREATURE_MATERIAL": "SET_MATERIAL_CREATURE",
    "SET_CREATURE_MUTANT": "SET_MATERIAL_CREATURE",
    "SET_FOOD_GENERAL": "SET_FOOD_BASIC",
    "SET_FOOD_MEAT": "SET_FOOD_DISHES",
    "SET_FOOD_SEAFOOD": "SET_FOOD_DISHES",
    "SET_FOOD_SEASIA": "SET_FOOD_DISHES",
    "SET_FOOD_SWEETS": "SET_FOOD_DISHES",
    "SET_FOOD_TRAVEL": "SET_FOOD_BASIC",
    "SET_FOOD_WESTERN": "SET_FOOD_DISHES",
    "SET_GUN_CORP_BIO": "SET_GUN_CORP",
    "SET_GUN_CORP_BULLPUP": "SET_GUN_CORP",
    "SET_GUN_CORP_CHEAP": "SET_GUN_CORP",
    "SET_GUN_CORP_HEAVY": "SET_GUN_CORP",
    "SET_GUN_CORP_LASER": "SET_GUN_CORP",
    "SET_GUN_CORP_LUXURY": "SET_GUN_CORP",
    "SET_GUN_CORP_MELEE": "SET_GUN_CORP",
    "SET_GUN_CORP_MILITARY": "SET_GUN_CORP",
    "SET_GUN_CORP_PRINT": "SET_GUN_CORP",
    "SET_GUN_CORP_RAIL": "SET_GUN_CORP",
    "SET_GUN_CORP_SPACE": "SET_GUN_CORP",
    "SET_GUN_CORP_WHITE": "SET_GUN_CORP",
    "SET_GUN_CORP_YAKUZA": "SET_GUN_CORP",
    "SET_GUN_CYBER2": "SET_GUN_CYBER",
    "SET_MAGIC_CORE": "SET_MATERIAL_MAGIC",
    "SET_MAGIC_CRYSTAL": "SET_MATERIAL_MAGIC",
    "SET_MAGIC_ESSENCE": "SET_MATERIAL_MAGIC",
    "SET_MAGIC_RELIC": "SET_MATERIAL_MAGIC",
    "SET_MAGIC_VESSEL": "SET_MATERIAL_MAGIC",
    "SET_MAG_CYBER": "SET_WEAPON_MAGIC_FUSION",
    "SET_MAG_EXTRA": "SET_WEAPON_MAGIC",
    "SET_MAG_ONEHANDED": "SET_WEAPON_MAGIC",
    "SET_MAG_POSTAPOC": "SET_WEAPON_MAGIC_FUSION",
    "SET_MAG_SF": "SET_WEAPON_MAGIC_FUSION",
    "SET_MAG_STAFF_POLEARM": "SET_WEAPON_MAGIC",
    "SET_MAG_STEAM": "SET_WEAPON_MAGIC_FUSION",
    "SET_MAG_TWOHANDED": "SET_WEAPON_MAGIC",
    "SET_MAG_WA": "SET_WEAPON_MAGIC_FUSION",
    "SET_MEDIC_POTION": "SET_MEDIC_FANTASY",
    "SET_MED_BLUNT_STAFF": "SET_WEAPON_MEDIEVAL",
    "SET_MED_BOW": "SET_WEAPON_MEDIEVAL",
    "SET_MED_ONEHANDED": "SET_WEAPON_MEDIEVAL",
    "SET_MED_POLEARM": "SET_WEAPON_MEDIEVAL",
    "SET_MED_SHIELD_ARMOR": "SET_WEAR_MEDIEVAL",
    "SET_MED_SHORT_THROWING": "SET_WEAPON_MEDIEVAL",
    "SET_MED_TWOHANDED": "SET_WEAPON_MEDIEVAL",
    "SET_MODERN_DOCUMENT": "SET_DOCUMENT_MODERN",
    "SET_MODERN_GEAR": "SET_WEAPON_MODERN",
    "SET_MODERN_INDUSTRIAL": "SET_MATERIAL_MODERN",
    "SET_MODERN_MEDICINE": "SET_MEDIC_MODERN",
    "SET_MODERN_TREASURE": "SET_TREASURE_MODERN",
    "SET_PART_BROKEN_BODY": "SET_PART_MAGITECH",
    "SET_PART_GEARS": "SET_PART_MAGITECH",
    "SET_PART_MAGITECH_CORE": "SET_PART_MAGITECH",
    "SET_SF_ARMOR": "SET_WEAR_SF",
    "SET_SF_MELEE": "SET_WEAPON_SF",
    "SET_SF_ONEHANDED": "SET_WEAPON_SF",
    "SET_SF_POLEARM": "SET_WEAPON_SF",
    "SET_SF_SHORT_THROWING": "SET_WEAPON_SF",
    "SET_SF_TWOHANDED": "SET_WEAPON_SF",
    "SET_TOOL_MODERN": "SET_TOOL_GENRE",
    "SET_TOOL_ODDITIES": "SET_TOOL_FANTASY",
    "SET_TOOL_POSTAPOC": "SET_TOOL_GENRE",
    "SET_TOOL_SF": "SET_TOOL_GENRE",
    "SET_TOOL_TRAVEL": "SET_TOOL_FANTASY",
    "SET_TOOL_WA": "SET_TOOL_GENRE",
    "SET_TOOL_WESTERN": "SET_TOOL_GENRE",
    "SET_TREASURE_COIN": "SET_TREASURE_FANTASY",
    "SET_TREASURE_CROWN": "SET_TREASURE_FANTASY",
    "SET_TREASURE_GEM": "SET_TREASURE_FANTASY",
    "SET_WASTELAND_GEAR": "SET_WEAPON_POSTAPOC",
    "SET_WA_ARMOR": "SET_WEAR_JAPANESE",
    "SET_WA_GOODS": "SET_TOOL_JAPANESE",
    "SET_WA_SWORDS": "SET_WEAPON_WA",
    "SET_WA_WEAPONS": "SET_WEAPON_WA",
    "SET_WEAR_CYBER1": "SET_WEAR_CYBER",
    "SET_WEAR_CYBER2": "SET_WEAR_CYBER",
    "SET_WEAR_DARKFANTASY1": "SET_WEAR_DARKFANTASY",
    "SET_WEAR_DARKFANTASY2": "SET_WEAR_DARKFANTASY",
    "SET_WEAR_EARLYMODERN_ARMOR": "SET_WEAR_EARLYMODERN",
    "SET_WEAR_EARLYMODERN_CLOTHES": "SET_WEAR_EARLYMODERN",
    "SET_WEAR_MEDIEVAL_ARMOR": "SET_WEAR_MEDIEVAL",
    "SET_WEAR_MEDIEVAL_CLOTHES": "SET_WEAR_MEDIEVAL",
    "SET_WEAR_MODERN_ARMOR": "SET_WEAR_MODERN",
    "SET_WEAR_MODERN_CASUAL": "SET_WEAR_MODERN",
    "SET_WEAR_MODERN_HARD": "SET_WEAR_MODERN",
    "SET_WEAR_POSTAPOC_ARMOR": "SET_WEAR_POSTAPOC",
    "SET_WEAR_SCHOOL_BOYS": "SET_WEAR_SCHOOL",
    "SET_WEAR_SCHOOL_CASUAL": "SET_WEAR_SCHOOL",
    "SET_WEAR_SCHOOL_COAT": "SET_WEAR_SCHOOL",
    "SET_WEAR_SCHOOL_DRESS": "SET_WEAR_SCHOOL",
    "SET_WEAR_SCHOOL_GIRLS": "SET_WEAR_SCHOOL",
    "SET_WEAR_SCHOOL_UNIFORM": "SET_WEAR_SCHOOL",
    "SET_WEAR_SF_ARMOR": "SET_WEAR_SF",
    "SET_WEAR_WA_ARMOR": "SET_WEAR_JAPANESE",
    "SET_WEAR_WESTERN_ARMOR": "SET_WEAR_WESTERN",
    "SET_WEAR_WIZARD": "SET_WEAR_FANTASY",
}

# 別扱い（separate）の分類を選んでよい類似度の下限。これに届かない外見文（日本語の文は埋め込みでは
# [UNK] になり、どの絵とも似ない）は素の側から選ぶ。銃の外見文の top1 は 0.55 以上（VERIFICATION.md §3.26）
SEPARATE_MIN_SIM = 0.4
# 別扱いの分類を選ぶには、素の側でいちばん似た絵よりこれだけ多く似ている必要がある。
# 「光る短剣」のように素の絵とほぼ同点の外見文は素の側に残す（ファンタジーの外見文に SF の絵が付かない）
SEPARATE_MARGIN = 0.05

# 世界のジャンルの重み（0〜1）。0 なら素の選び方と同じ。ワールド個別設定で、その世界のジャンルに重みを置く。
# 絵の類似度に「世界のジャンルの重み × 分類のジャンル内の重み × GENRE_BONUS」を足してから選ぶ
# （ジャンルが複数当たるときは一番大きい値）。分類のジャンル内の重みの既定は `genres.json`、
# 変えた値は `state/item_image_genres/weights.json`（設定画面の「ジャンル内の重み」タブ。既定と違う値だけ）
GENRE_MEDIEVAL = 0.0
GENRE_FANTASY = 0.0
GENRE_HIGHFANTASY = 0.0
GENRE_DARKFANTASY = 0.0
GENRE_WA = 0.0
GENRE_EARLYMODERN = 0.0
GENRE_MODERN = 0.0
GENRE_SF = 0.0
GENRE_CYBER = 0.0
GENRE_POSTAPOC = 0.0
GENRE_SETTINGS = (
    ("medieval", "GENRE_MEDIEVAL"),
    ("fantasy", "GENRE_FANTASY"),
    ("highfantasy", "GENRE_HIGHFANTASY"),
    ("darkfantasy", "GENRE_DARKFANTASY"),
    ("wa", "GENRE_WA"),
    ("earlymodern", "GENRE_EARLYMODERN"),
    ("modern", "GENRE_MODERN"),
    ("sf", "GENRE_SF"),
    ("cyber", "GENRE_CYBER"),
    ("postapoc", "GENRE_POSTAPOC"),
)
# 重み 1 のジャンルの絵に足す類似度の上限（試算で 0.1〜0.15 が効いた。VERIFICATION.md §3.26）
GENRE_BONUS = 0.15
GENRE_WEIGHTS_DIRNAME = "item_image_genres"
GENRE_WEIGHTS_FILE = "weights.json"

# ワールド個別の設定の控え（`state/item_image_variety/<世界>.json`。一括設定と違う項目だけ）。
# 名前は設定画面の道具（`modtool.state_dirname`）が作る名前と同じ。TECH.md §3.12.1
SETTINGS_DIRNAME = "item_image_variety"
# 世界ごとに上書きできる設定（mod.json の settings と同じ並び）
SETTING_NAMES = (("TOP_K", "SIM_FLOOR", "SIM_GAP", "TAG_PENALTY", "USE_EXTRA_DICT", "USE_REDRAW", "CROSS_SLOT", "KIND_CHECK")
                 + tuple(setting for _genre, setting in GENRE_SETTINGS) + ("GENRE_BONUS",)
                 + tuple(setting for _name, setting in IMAGE_SETS))


def _quiet(_message):
    """`read_genre_weights` の既定の記録先。設定画面からも呼ぶので、ローダのログへは書かない。"""


def read_genre_weights(mod_dir, user_path, report=None):
    """`(素の絵の重み, {分類: {ジャンル: 重み}})`。既定（`genres.json`）に、変えた値（user_path）を重ねる。
    読めない・形の違う値は既定のまま。ジャンルは `GENRE_SETTINGS` にあるものだけ。
    読み方はローダの `read_json`（BOM 付きも読む）。在るのに読めないファイルは `report` に1行渡す。"""
    known = {genre for genre, _setting in GENRE_SETTINGS}

    def clean(table):
        out = {}
        if isinstance(table, dict):
            for genre, value in table.items():
                if genre in known and isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[genre] = max(0.0, min(1.0, float(value)))
        return out
    report = report or _quiet
    base = read_json(os.path.join(mod_dir, "genres.json"), {}, report=report)
    base = base if isinstance(base, dict) else {}
    stock = clean(base.get("stock"))
    weights = {cat: clean(table) for cat, table in (base.get("weights") or {}).items()}
    user = read_json(user_path, {}, report=report)
    if isinstance(user, dict):
        if "stock" in user:
            stock.update(clean(user.get("stock")))
        for cat, table in (user.get("weights") or {}).items():
            if cat in weights:
                weights[cat].update(clean(table))
    return stock, weights

EMBEDDING_MODULE = "Embedding.get_similar_id"

# ゲームのイベントの判定（field_event_evaluator / quest_referee_event_resolve）は、入手する品の外見文の
# 書き方を指示していないので、本文と同じ日本語で返る。日本語の外見文は埋め込みで [UNK] だけになり、
# 品と関係ない絵が付く。効果の get_item の行に、店の品揃えの頼みと同じ書き方の指示を足す（VERIFICATION.md §3.26）
EVENT_ITEM_MARK = "- get_item: プレイヤーが何らかのアイテムを入手する。"
EVENT_ITEM_NOTE = ("入手するアイテムの item_appearance は英語で短い一文、画像の選択に使う。"
                   "(例:['A rusted longsword with a chipped blade and worn leather grip.'])")
# 言語ごとの目印と指示（言語コード → 文）。英語表示では英語のプロンプトのモジュールの文が来る（GAME.md §2.12.3）。
# 英語の目印は英語の field_event_evaluator / quest_referee_event_resolve の効果の行。
# 指示の言い回しは、英語のプロンプトが店の品の item_appearance に付けている説明に揃えた。
# 表に無い言語は目印が無いので足さない（`llm.for_language` は日本語へ落とさない）。
EVENT_ITEM_MARKS = {"ja": EVENT_ITEM_MARK,
                    "en": "- get_item: The player obtains some kind of item."}
EVENT_ITEM_NOTES = {"ja": EVENT_ITEM_NOTE,
                    "en": (" The obtained item's item_appearance is a short English sentence used to choose its image."
                           " (Example: ['A rusted longsword with a chipped blade and worn leather grip.'])")}


def event_item_note(texts, _site=None, lang=None):
    """`wrap_outgoing` の書き換え。目印の行の後ろに指示を1回だけ足す。変えないなら None。

    目印と指示はプロンプトの言語（`lang`。省けば `llm.prompt_language()`）の行を引く。
    """
    mark = llm.for_language(EVENT_ITEM_MARKS, lang)
    note = llm.for_language(EVENT_ITEM_NOTES, lang)
    if not mark or not note:
        return None
    out = [t.replace(mark, mark + note, 1)
           if mark in t and note not in t else t for t in texts]
    return out if out != list(texts) else None


def mode_of(setting):
    """分類の使い方。知らない値は使わない扱い（手で直した控えの綴り違いで、意図しない絵が混ざらないように）。"""
    value = globals().get(setting)
    return value if value in MODES else "off"


def apply(ctx):
    # 分類の絵の探し先。使わない分類も足す（探し先に足すだけでは絵を読まない。
    # 既にその分類の絵が付いている品の表示を保つため）。フォルダが無い分類は足さない。
    # 選定の関数を待つより先に足す（ロード直後の所持品の表示に間に合わせる）。重ねて足しても1つ。
    # 部位をまたいだ絵の写しの置き場も同じく足す（前の起動で写した絵の表示を保つ）
    cross_root = ctx.state_path(CROSS_DIRNAME)
    try:
        from kivy.resources import resource_add_path
        for name, _flag in IMAGE_SETS:
            folder = os.path.join(ctx.mod_dir, "images", name)
            if os.path.isdir(folder):
                resource_add_path(folder)
        os.makedirs(cross_root, exist_ok=True)
        resource_add_path(cross_root)
    except Exception as exc:
        ctx.log("item_image_variety: cannot add the image path: {!r}".format(exc))

    # イベントで入手する品の外見文を英語で頼む（選定の関数とは別の経路なので、待たずに先に掛ける）
    from instantale_modloader.llm import wrap_outgoing
    wrap_outgoing(ctx, event_item_note, label="item image: event appearance")

    # 外した絵の付け替え。描き直しで外した鍵の絵は消えるので、その絵の付いた品（セーブに相対パスで残る）は
    # 白い枠になる。品が作られるとき（セーブの読み込みも通る）に絵が見つからなければ、
    # `data/retired.json`（build_retired.py が書く。外した鍵 → 同じ品種のいちばん近い今の絵）で付け替える。
    # 書き換えた `image_src` は次の保存でセーブに残る。選定の関数を待たずに掛ける（ロード直後の所持品に間に合わせる）
    retired = ctx.read_json(os.path.join(ctx.mod_dir, "data", RETIRED_FILE), default=None)
    retired = retired if isinstance(retired, dict) else {}
    retire_log = ctx.logger("item_image.log")
    owner = ctx.mod_name or "128_item_image_variety"
    seen = {}

    def visible(src):
        """絵が引けるか（ゲームのフォルダか探し先に在るか）。パスごとに1回だけ確かめる。"""
        if src not in seen:
            found = os.path.isfile(src)
            if not found:
                try:
                    from kivy.resources import resource_find
                    found = resource_find(src) is not None
                except Exception:
                    found = False
            seen[src] = found
        return seen[src]

    def replacement(src):
        """見つからない絵のパスの付け替え先（同じ書き方のパス）。表に無ければ None。
        部位をまたいだ絵の写し `xs.<元の部位>.<鍵>` は、元の部位の今の絵を直に指す（`stock_key` が元の部位と鍵を返す）。"""
        sk = stock_key(src)
        new = None if sk is None else retired.get("{}/{}".format(*sk))
        if new is None:
            return None
        norm = src.replace("\\", "/")
        marker = IMAGE_REL.replace(os.sep, "/") + "/"
        return "{}{}/{}.png".format(norm[:norm.find(marker) + len(marker)], sk[0], new)

    def remapped(src, where, once=False):
        """足した絵のパスが見つからなければ、付け替え先のパス。付け替えないなら None。

        `once` を真にすると、付け替えの行は `where` とパスの組ごとに1回だけ書く（品の `image_src` を直せない呼び先。
        直さないので、同じ品を描くたびに同じパスで来る）。
        """
        if not (isinstance(src, str) and IMAGE_REL.replace(os.sep, "/") in src.replace("\\", "/")) or visible(src):
            return None
        new = replacement(src)
        if new is not None and visible(new):
            if not once or seen.get(("retired", where, src)) is None:
                if once:
                    seen[("retired", where, src)] = True
                retire_log("retired: {} -> {}{}".format(src, new, where))
            return new
        if seen.get(("missing", src)) is None:
            seen[("missing", src)] = True
            retire_log("retired: no image for {}".format(src))
        return None

    def item_built(call):
        # 品を組み終えた後に絵を付け替える。`Item.__init__` はローダの窓口 `items` が1枚だけ包む（TECH.md §3.3.21）
        item = call.obj
        new = remapped(getattr(item, "image_src", None), "")
        if new is not None:
            item.image_src = new

    items.on(owner, ctx, (items.BUILD,), after=item_built, write=retire_log)

    # 品の絵を描く所（所持品・装備欄・売買・クラフトの窓が同じ部品を組む）でも付け替える。
    # 読み込みが起動直後の当て直しの最中に重なると `Item.__init__` の包みが抜けていて、
    # 品は外した鍵のまま作られる（VERIFICATION.md §3.26）。
    # 描く前に直せば、どの入れ物の品でも、読み込みの時刻によらず白い枠にならない。品の `image_src` も直すので次の保存で残る
    # 描き直しの置き場（ctx.mod_dir は包みが走るときには残っていない。ここで控える）
    redraw_root = os.path.join(ctx.mod_dir, "images", REDRAW_DIRNAME)
    redraw_found = {}

    def redrawn(src):
        """素の絵のパスなら、描き直しの絵の絶対パス。描き直しが無い・使わない設定なら None。パスごとに1回だけ確かめる。"""
        if not USE_REDRAW:
            return None
        if src not in redraw_found:
            sk = stock_key(src)
            path = None if sk is None else os.path.join(redraw_root, sk[0], sk[1] + ".png")
            redraw_found[src] = path if path is not None and os.path.isfile(path) else None
            if redraw_found[src]:
                retire_log("redraw: shown {} -> {}/{}".format(src, sk[0], sk[1]))
        return redraw_found[src]

    def shown_image(src):
        """所持品の部品に渡すのと同じ、見せる絵のパス（外した絵の付け替えと描き直し）。変えないなら None。
        自前の画面で品の絵を描く MOD が、ローダの窓口 `items.shown_image` を通して引く（TECH.md §3.3.21）。"""
        new = remapped(src, " (shown)", once=True)
        return redrawn(new or src) or new

    items.declare_shown_image(owner, shown_image, write=retire_log)

    @ctx.wrap("scripts.hud.new_hud:InventoryItem.__init__", required=False, safe=True)
    def inventory_item_init(orig, self, *args, **kwargs):
        # InventoryItem.__init__(self, width_slots, height_slots, image_src, rarity, text, item_id, item_instance, inventory)
        # 位置は self を除いて数える
        original = frames.arg(args, kwargs, "image_src", 2)
        src = original
        new = remapped(src, " (shown)")
        if new is not None:
            item = frames.arg(args, kwargs, "item_instance", 6)
            if item is not None and getattr(item, "image_src", None) == src:
                item.image_src = new
            src = new
        # 描き直しは描く部品に渡すパスだけ替える。品の image_src（セーブに残る値）は素の絵のパスのまま
        shown = redrawn(src)
        if shown is not None:
            src = shown
        if src != original:
            args, kwargs, _ = frames.replace_arg(args, kwargs, "image_src", 2, src)
        return orig(self, *args, **kwargs)

    # 無ければローダの保留に積んで降りる（`patch.await_module`）。来たらローダが当て直す。
    # `sys.modules` を見て自分で降りると保留に載らず、ほかに保留が無い構成ではその起動で一度も当たらない。
    emb_mod = patch.await_module(EMBEDDING_MODULE, "text_to_embedding", "get_similar_embedding_id")
    if emb_mod is None:
        ctx.log("{} not loaded yet; waiting for it".format(EMBEDDING_MODULE))
        return

    # 付け替えと同じファイルなので同じロガー（錠はロガーごと。別に作ると2本の追記が直列化されない）
    log = retire_log
    # ctx.mod_dir / ctx.state_path は apply() の外を当てにしない。ここで控える。
    mod_dir = ctx.mod_dir
    state_dir = ctx.state_path("item_image")
    # 品物の生成は LLM のワーカースレッドから来る（同時に2本まで観測済み）。
    # 表の読み書きも控えの書き出しもここで直列化する。
    # `ctx.write_json` は隣に `<名前>.tmp` を書いてから差し替える形なので、
    # 2本が同時に通ると **片方が書きかけの tmp をもう片方が置き換える**。
    # 控えが壊れ、次の `read_json` で丸ごと失われる。
    lock = threading.Lock()
    # 辞書を組む錠（`load_pool`）。組むのは重い（JSON と行列）ので上の錠とは分ける。
    # 分けないまま錠の外で組むと、同じ分類の初回に2本のワーカーが重なって同じ辞書を2回組む
    pool_lock = threading.RLock()
    state = {
        "world": None,   # images を読んだ世界（world_key）。替わったら読み直す
        "file": None,    # その世界の控え（state/item_image/<世界>.json）
        "images": {},    # (sub_type, 外見文) -> 絵。この表が仕様の本体
        "nouns": {},     # (sub_type, 外見文) -> 物の種類の名詞句。その名詞句で選び直した絵だけ（KIND_CHECK）
        "legacy": {},    # (sub_type, 絵) -> 旧版が数えた累計。使用数の下駄
        "usage": {},     # (sub_type, 絵) -> 使用数（images の値 + legacy から導出）
        "pools": {},     # (sub_type, 分類の使い方の署名) -> (keys, 正規化済み行列, キー集合, 側) のキャッシュ
        "tags": None,    # data/tags.json（{"own": {品種: {鍵: 語の組}}, "redraw": {...}}）。初めて辞書を組むときに読む
        "captions": None,  # (足した絵, 描き直し) の {品種: {鍵: キャプション}}。物の種類を初めて確かめるときに読む
        "kind": {},        # 物の種類を確かめる LLM の返却型の控え
        "checked": set(),  #(世界, 辞書の署名, 外見文, 絵)。覚えている絵が今も候補に入ると確かめた組
    }

    # ワールド個別の設定。控えのある世界ではその値を、無い世界では一括設定（ローダが注入した値）を使う。
    # 読み方・型の照合・変わったときだけ反映するのはローダの `state.WorldSettings`（TECH.md §3.12.1）。
    # 注入のたびにモジュールは作り直され、一括設定を注入してからここへ来るので、ここで作れば写す値が一括設定になる。
    # 旧い設定名（OLD_SETTINGS）で書かれた値は、まとめた分類の設定として読む（新しい名前が先）。
    world_settings = WorldSettings(ctx, SETTINGS_DIRNAME, SETTING_NAMES, globals(), write=log,
                                   aliases=OLD_SETTINGS)

    def refresh_settings(app):
        """その世界の個別設定を一括設定に重ねて、モジュールの値にする。型の違う値は使わない。"""
        if not world_settings.refresh(app, globals()):
            return
        base_settings = world_settings.base
        changed = [n for n in SETTING_NAMES if globals()[n] != base_settings[n]]
        if changed:
            log("settings {!r}: {}".format(world_settings.world(app), ", ".join(
                "{}={}".format(n, globals()[n]) for n in changed)))

    def ensure_world(settings=True):
        """世界が替わっていたら、その世界の対応表を読み直す。個別設定は毎回見る（変わっていれば読み直す）。

        `settings=False` は同じ呼び出しの2回目以降（設定は1回目で読んだ。世界の入れ替わりだけ見る）。
        """
        app = getattr(sys.modules.get("__main__"), "instantale_app", None)
        world = world_key(app) if app is not None else UNKNOWN_WORLD
        if settings or world != state["world"]:
            refresh_settings(app)
        if world == state["world"]:
            return
        if world == UNKNOWN_WORLD:
            # 世界名が読めない窓（読み込み中・新規作成中）。実在の世界として
            # 扱うと通った全世界の対応が1ファイルに混ざるので、控えを持たずに
            # その場をしのぐ（`902_city_case` と同じ判断）。
            state.update(world=world, file=None, images={}, nouns={}, legacy={}, usage={})
            log("seed: the world name is unreadable; not keeping the table for now")
            return
        path = os.path.join(state_dir, world_filename(world, ".json"))
        images = {}
        nouns = {}
        legacy = {}
        stored = ctx.read_json(path, default=None)
        if isinstance(stored, dict):
            for label, key in (stored.get("images") or {}).items():
                folder, _, text = label.partition("/")
                if folder and text and isinstance(key, str) and key:
                    images[(folder, text)] = key
            for label, noun in (stored.get("nouns") or {}).items():
                folder, _, text = label.partition("/")
                if (folder, text) in images and isinstance(noun, str) and noun:
                    nouns[(folder, text)] = noun
            # 旧版（〜版5）の counts は「過去に見せた累計」。捨てずに下駄として残す。
            for label, n in (stored.get("legacy_counts")
                             or stored.get("counts") or {}).items():
                folder, _, key = label.partition("/")
                if folder and key and isinstance(n, int) and n > 0:
                    legacy[(folder, key)] = n
        usage = dict(legacy)
        for (folder, _text), key in images.items():
            spot = (folder, key)
            usage[spot] = usage.get(spot, 0) + 1
            if key.startswith(CROSS_PREFIX):
                # 写しが消えていたら置き直す（ロードしたセーブの品は選定を通らずに絵を引く）
                place_cross(folder, key)
        state.update(world=world, file=path, images=images, nouns=nouns,
                     legacy=legacy, usage=usage)
        log("seed {!r}: {} texts mapped, legacy {} kinds".format(
            world, len(images), len(legacy)))

    def persist():
        """対応表を書く。失敗はローダが記録する（ゲームには流れない）。"""
        if not state["file"]:
            return
        data = {"images": {"{}/{}".format(folder, text): key
                           for (folder, text), key in sorted(state["images"].items())}}
        if state["nouns"]:
            data["nouns"] = {"{}/{}".format(folder, text): noun
                             for (folder, text), noun in sorted(state["nouns"].items())}
        if state["legacy"]:
            data["legacy_counts"] = {"{}/{}".format(folder, key): n
                                     for (folder, key), n in sorted(state["legacy"].items())}
        ctx.write_json(state["file"], data)

    genre_path = os.path.join(ctx.state_path(GENRE_WEIGHTS_DIRNAME), GENRE_WEIGHTS_FILE)
    genre_cache = {"stamp": None, "table": ({}, {}), "bonus": {}}

    def genre_table():
        """分類のジャンル内の重み。変えた値のファイルが書き換わったら読み直す（設定画面で保存したらその場で効く）。"""
        try:
            stamp = os.path.getmtime(genre_path)
        except OSError:
            stamp = None
        if genre_cache["stamp"] != (stamp,):
            genre_cache["stamp"] = (stamp,)
            genre_cache["table"] = read_genre_weights(mod_dir, genre_path, report=lambda m: log("WARN " + m))
            genre_cache["bonus"] = {}
        return genre_cache["table"]

    def genre_bonus(pool_key, cats):
        """鍵ごとに足す類似度（torch のベクトル）。世界のジャンルの重みが全部 0 なら None（素の選び方）。"""
        world = {genre: globals()[setting] for genre, setting in GENRE_SETTINGS}
        if GENRE_BONUS <= 0 or not any(w > 0 for w in world.values()):
            return None
        stock, weights = genre_table()
        signature = (pool_key, GENRE_BONUS, tuple(sorted(world.items())))
        # 引き直さず手元の値を返す（間に別のスレッドの `genre_table` がキャッシュを空にすると KeyError になる）
        bonus = genre_cache["bonus"].get(signature)
        if bonus is None:
            import torch

            def bonus_of(cat):
                table = stock if cat == "" else weights.get(cat, {})
                return GENRE_BONUS * max([world.get(g, 0.0) * w for g, w in table.items()] or [0.0])
            per_cat = {cat: bonus_of(cat) for cat in set(cats)}
            bonus = genre_cache["bonus"][signature] = torch.tensor([per_cat[c] for c in cats], dtype=torch.float32)
        return bonus

    def load_pool(sub_type):
        """同じ分類の辞書を2本のワーカーが同時に組まないよう、錠の中で組む（`_load_pool`）。"""
        with pool_lock:
            return _load_pool(sub_type)

    def _load_pool(sub_type):
        """素の辞書と同梱の追加辞書を合成して (keys, tensor, キー集合, 側, 分類, 署名, 語の組) を返す。
        側は鍵ごとに、別扱い（separate）の分類ならその分類の名前、それ以外（素の絵と mix の分類）は空。
        分類は鍵ごとの分類の名前（素の絵と同梱の追加辞書は空。ジャンルの重みを引く）。
        語の組は鍵ごとの (色, 材質)。説明文の分からない絵（描き直しの無い素の絵）は空。"""
        # 分類の使い方は世界ごとに変わりうるので、署名ごとに持つ
        modes = tuple(mode_of(setting) for _n, setting in IMAGE_SETS)
        cache_key = (sub_type, USE_EXTRA_DICT, USE_REDRAW) + modes
        if cache_key in state["pools"]:
            return state["pools"][cache_key]
        import torch

        # ゲーム自身と同じ相対パス（カレントはゲーム本体のフォルダ）。
        base_path = os.path.join("Data", "item_embeddings", sub_type + ".json")
        if not os.path.isfile(base_path):
            state["pools"][cache_key] = None
            return None
        # 在るのに読めなければローダが記録し、素の選び方に任せる（控えないので次の品で読み直す）
        table = ctx.read_json(base_path, default=None)
        if table is None:
            return None
        n_base = len(table)
        side = {}
        category = {}
        extra_paths = []
        if USE_EXTRA_DICT:
            extra_paths.append((os.path.join(mod_dir, "data", sub_type + ".json"), "", ""))
        for (name, _setting), mode in zip(IMAGE_SETS, modes):
            if mode != "off":
                extra_paths.append((os.path.join(mod_dir, "data", name, sub_type + ".json"),
                                    name if mode == "separate" else "", name))
        for extra_path, extra_side, extra_cat in extra_paths:
            if not os.path.isfile(extra_path):
                continue
            extra = ctx.read_json(extra_path, default=None)
            if isinstance(extra, dict) and "index" in extra and "vectors" in extra:
                # 同じキャプションのベクトルを1つにまとめた形（build_wear.py）
                vectors = extra["vectors"]
                extra = {key: vectors[i] for key, i in extra["index"].items()}
            if extra:
                for key, vec in extra.items():
                    if key not in table:     # 素の辞書が同じキーを得たら素を優先
                        table[key] = vec
                        if extra_side:
                            side[key] = extra_side
                        if extra_cat:
                            category[key] = extra_cat
        if state["tags"] is None:
            tags_file = ctx.read_json(os.path.join(mod_dir, "data", TAGS_FILE), default=None)
            state["tags"] = tags_file if isinstance(tags_file, dict) else {}
        own_tags = (state["tags"].get("own") or {}).get(sub_type) or {}
        redraw_tags = (state["tags"].get("redraw") or {}).get(sub_type) or {}
        # 描き直しのある素の絵（素の辞書と追加辞書の鍵）は、描き直しの一文の埋め込みで選ぶ。足した絵の分類の鍵は替えない
        redrawn_keys = set()
        if USE_REDRAW:
            redraw = ctx.read_json(os.path.join(mod_dir, "data", REDRAW_DIRNAME, sub_type + ".json"), default=None)
            if isinstance(redraw, dict) and "index" in redraw and "vectors" in redraw:
                vectors = redraw["vectors"]
                for key, i in redraw["index"].items():
                    vec = vectors[i] if isinstance(i, int) and 0 <= i < len(vectors) else None
                    # 寸法の違う埋め込み（ゲームの更新で辞書の模型が変わったとき）は替えない
                    if key in table and key not in category and isinstance(vec, list) and len(vec) == len(table[key]):
                        table[key] = vec
                        redrawn_keys.add(key)
        keys = list(table)
        matrix = torch.tensor([table[k] for k in keys], dtype=torch.float32)
        matrix = matrix / matrix.norm(dim=1, keepdim=True).clamp_min(1e-12)
        tags = [parse_tags(redraw_tags.get(k) if k in redrawn_keys else own_tags.get(k)) for k in keys]
        pool = (keys, matrix, frozenset(keys), [side.get(k, "") for k in keys],
                [category.get(k, "") for k in keys], cache_key, tags)
        state["pools"][cache_key] = pool
        log("pool {}: base={} merged={} redrawn={}".format(sub_type, n_base, len(keys), len(redrawn_keys)))
        return pool

    def rank(pool, query, query_tags=None):
        """辞書1つの中で候補を決める（別扱いの側・ジャンルの重み・色と材質の食い違い・候補の幅）。
        `top` は側を決めた後のいちばん似た絵、`qualified` は使用数で選ぶ候補（`top_sim` が 0 以下なら `top` だけ）。
        `query_tags` は外見文の (色, 材質)。None か空なら食い違いを見ない。"""
        keys, matrix, _key_set, sides, cats, pool_key, tags = pool
        sims = matrix @ query
        raw = sims
        # 世界のジャンルの重みの分を足す（重みが全部 0 なら足さない）。似ていない外見文の下限は足す前の値で見る
        bonus = genre_bonus(pool_key, cats)
        if bonus is not None:
            sims = sims + bonus
        # 色・材質が外見文と食い違う絵を下げる（候補を決める前に引く。使用数で選ぶ段で引いても、候補に残れば選ばれる）
        penalty = None
        if TAG_PENALTY > 0 and query_tags is not None and (query_tags[0] or query_tags[1]):
            values = [tag_penalty(query_tags, t, TAG_PENALTY) for t in tags]
            if any(values):
                import torch
                penalty = torch.tensor(values, dtype=torch.float32)
                sims = sims + penalty

        top_sim, top_idx = sims.max(dim=0)
        top_sim, top_idx = float(top_sim), int(top_idx)
        qualified = [top_idx]
        listed = [top_idx]
        if top_sim > 0:
            ranked = sims.argsort(descending=True).tolist()
            side = sides[top_idx]
            if side:
                plain = next((i for i in ranked if sides[i] == ""), None)
                if float(raw[top_idx]) < SEPARATE_MIN_SIM or (
                        plain is not None and top_sim - float(sims[plain]) < SEPARATE_MARGIN):
                    side = ""
            listed = [i for i in ranked if sides[i] == side][:max(TOP_K, KIND_TOP)]
            top_idx, top_sim, qualified = qualify(listed[:TOP_K], sims, raw, top_idx, top_sim)
        return {"keys": keys, "raw": raw, "bonus": bonus, "penalty": penalty, "top": top_idx, "top_sim": top_sim,
                "qualified": qualified, "sims": sims, "listed": listed}

    def qualify(order, sims, raw, top_idx, top_sim):
        """似た順の並びから (いちばん似た絵, その値, 使用数で選ぶ候補)。並びが空なら渡された top だけ。"""
        if order:
            top_idx = order[0]
            top_sim = float(sims[order[0]])
        # 候補の幅は足す前の値で決め、比べるのは足した後の値（VERIFICATION.md §3.26）。
        # 比を足した後の値に掛けると、全部の絵に同じだけ足す世界で幅が 0.2 × 加算だけ広がった
        floor = top_sim - (1.0 - SIM_FLOOR) * float(raw[top_idx])
        if SIM_GAP > 0:
            floor = max(floor, top_sim - SIM_GAP)
        return top_idx, top_sim, [i for i in order if float(sims[i]) >= floor] or [top_idx]

    def captions_of(sub_type):
        """鍵 → キャプション（足した絵と、描き直した素の絵）。初めて使うときに読む。
        描き直しは素の絵と同じ物を描いているので、描き直しを見せない設定でも物の種類の判定には使える。"""
        if state["captions"] is None:
            own = ctx.read_json(os.path.join(mod_dir, "data", CAPTIONS_FILE), default=None)
            redraw = ctx.read_json(os.path.join(mod_dir, "data", REDRAW_DIRNAME, CAPTIONS_FILE), default=None)
            state["captions"] = (own if isinstance(own, dict) else {}, redraw if isinstance(redraw, dict) else {})
        own, redraw = state["captions"]
        table = dict(redraw.get(sub_type) or {})
        table.update(own.get(sub_type) or {})
        return table

    def kind_structure():
        """LLM の返却型（同じ種類の絵の番号の並び・いちばん合う1枚の番号・物の種類の名詞句）。作れなければ None。並びには件数の上限を付ける
        （ローカルの LLM は上限が無いと同じ番号を書き続けて出力を使い切る。VERIFICATION.md §3.26）。"""
        if "structure" not in state["kind"]:
            field = (typing.List[int], ...)
            try:
                import pydantic
                limit = "max_length" if str(getattr(pydantic, "VERSION", "1")).split(".")[0] != "1" else "max_items"
                field = (typing.List[int], pydantic.Field(..., **{limit: KIND_TOP}))
            except Exception:
                pass
            state["kind"]["structure"] = llm.create_structure(
                ctx, "ModItemImageKind", {"same_kind": field, "best": (int, ...), "noun": (str, ...)}, label="item image kind")
        return state["kind"]["structure"]

    def embed(text, dtype):
        """文の埋め込み（長さ 1）。外見文と同じく、つないだ語を分けてから計算する。"""
        query = emb_mod.text_to_embedding(split_compound(text))
        query = query.detach().reshape(-1).to(dtype=dtype)
        return query / query.norm().clamp_min(1e-12)

    def rank_by_noun(pool, noun, query_tags):
        """物の種類の名詞句だけで出し直した `rank` の結果。"""
        return rank(pool, embed(noun, pool[1].dtype), query_tags)

    def noun_fits(sub_type, pool, noun, by_noun, query_tags):
        """名詞句で出し直した結果に、合う絵があるか。自分の部位のいちばん似た絵が KIND_NOUN_MIN 以上か、
        部位をまたぐ探しで付く絵（名詞句で CROSS_SLOT_MIN 以上）がほかの部位にあれば真。
        KIND_NOUN_MIN + CROSS_SLOT_MARGIN が CROSS_SLOT_MIN 以下なので、後者はフック本体の部位をまたぐ決まりと同じ判定になる。"""
        if by_noun["top_sim"] <= 0:
            return False
        if float(by_noun["raw"][by_noun["top"]]) >= KIND_NOUN_MIN:
            return True
        if not CROSS_SLOT or sub_type not in CROSS_SLOTS:
            return False
        other = best_other_slot(sub_type, embed(noun, pool[1].dtype), query_tags)
        return other is not None and float(other[1]["raw"][other[1]["top"]]) >= CROSS_SLOT_MIN

    def same_kind(sub_type, pool, pick, query_text, query_tags):
        """上位の絵のうち、外見文と同じ種類の物を写している絵に候補を絞った `rank` の結果。
        いちばん似た絵が LLM の答えたいちばん合う1枚なら、候補から違う種類の絵だけを外す。別の絵なら、その1枚だけを候補にする。
        同じ種類の絵が無ければ、LLM が答えた物の種類の名詞句だけで出し直した結果（`noun` に名詞句を持つ）。
        確かめない・キャプションの分かる絵が2枚に満たない・LLM が答えない・同じ種類の絵が無く名詞句も読めないときは、
        渡された結果のまま。"""
        if not KIND_CHECK or pick["top_sim"] <= 0:
            return pick
        captions = captions_of(sub_type)
        keys = pick["keys"]
        shown = [(i, captions[keys[i]]) for i in pick["listed"][:KIND_TOP] if captions.get(keys[i])]
        if len(shown) < 2:
            return pick
        structure = kind_structure()
        if structure is None:
            return pick
        message = [{"role": "system", "content": KIND_SYSTEM},
                   {"role": "user", "content": kind_prompt(query_text, [text for _i, text in shown])}]
        data = llm.ask(ctx, KIND_MANAGER, message, timeout=KIND_TIMEOUT, structure=structure,
                       max_tokens=KIND_MAX_TOKENS, label="item image kind", write=log)
        numbers = kind_numbers(data, len(shown))
        if numbers is None:
            log("{}: kind: no answer for {!r}".format(sub_type, query_text[:80]))
            return pick
        if not numbers:
            # 合う絵が上位に無い外見文。足す絵を決める材料になるので、いちばん似た絵と名詞句で選び直した絵を残す
            noun = kind_noun(data)
            by_noun = rank_by_noun(pool, noun, query_tags) if noun else None
            fits = by_noun is not None and noun_fits(sub_type, pool, noun, by_noun, query_tags)
            log("{}: kind: no picture of the same kind among {} (top1 {} {:.3f}) for {!r}; {}".format(
                sub_type, len(shown), keys[pick["top"]], pick["top_sim"], query_text[:80],
                "no noun" if by_noun is None else "noun {!r}: top1 {} {:.3f}{}".format(
                    noun, keys[by_noun["top"]], float(by_noun["raw"][by_noun["top"]]), "" if fits else ", too far")))
            return dict(by_noun, noun=noun) if fits else pick
        allowed = {shown[n - 1][0] for n in numbers}
        best = shown[kind_best(data, numbers) - 1][0]
        if best == pick["top"]:
            return dict(pick, qualified=[i for i in pick["qualified"] if i in allowed] or [best])
        log("{}: kind: top1 {} {:.3f} {}; {} of {} are the same kind, now {} {:.3f} for {!r}".format(
            sub_type, keys[pick["top"]], pick["top_sim"],
            "is the same kind but fits less" if pick["top"] in allowed else "is another kind",
            len(allowed), len(shown), keys[best], float(pick["sims"][best]), query_text[:80]))
        return dict(pick, top=best, top_sim=float(pick["sims"][best]), qualified=[best])

    def best_other_slot(sub_type, query, query_tags=None):
        """ほかの 32x32 の部位で、いちばん似た絵（足す前の値）が最も高い部位とその候補。無ければ None。"""
        best = None
        for other in CROSS_SLOTS:
            if other == sub_type:
                continue
            pool = load_pool(other)
            if pool is None:
                continue
            pick = rank(pool, query, query_tags)
            if pick["top_sim"] <= 0:
                continue
            sim = float(pick["raw"][pick["top"]])
            if best is None or sim > best[0]:
                best = (sim, other, pick)
        return None if best is None else best[1:]

    def place_cross(sub_type, key):
        """部位をまたいだ絵 `xs.<元の部位>.<鍵>` の写しを、頼まれた部位のフォルダに置く。置けたら（もうあれば）True。
        元はゲームのフォルダ（カレント）か、分類の絵のフォルダ。"""
        slot, _, src_key = key[len(CROSS_PREFIX):].partition(".")
        dest = os.path.join(cross_root, IMAGE_REL, sub_type, key + ".png")
        if os.path.isfile(dest):
            return True
        rel = os.path.join(IMAGE_REL, slot, src_key + ".png")
        sources = [rel] + [os.path.join(mod_dir, "images", name, rel) for name, _setting in IMAGE_SETS]
        src = next((path for path in sources if os.path.isfile(path)), None)
        if src is None:
            log("cross: no image for {} ({})".format(key, rel))
            return False
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(src, dest + ".tmp")
            os.replace(dest + ".tmp", dest)
        except OSError as exc:
            log("cross: cannot place {}: {!r}".format(key, exc))
            return False
        return True

    def kept_image(sub_type, query_text, key_set):
        """対応表にある絵（今も出せるものだけ）。部位をまたいだ絵は写しを確かめる。錠の中で呼ぶ。"""
        kept = state["images"].get((sub_type, query_text))
        if kept is not None and (kept in key_set or (kept.startswith(CROSS_PREFIX) and place_cross(sub_type, kept))):
            return kept
        return None

    def still_candidate(kept, own, query, query_tags):
        """覚えている絵が、今の辞書と設定でもその外見文の候補（`rank` の qualified）に入っているか。
        部位をまたいだ絵は元の部位の候補で見る。"""
        pick = own
        if kept.startswith(CROSS_PREFIX):
            slot, _, kept = kept[len(CROSS_PREFIX):].partition(".")
            other_pool = load_pool(slot)
            if other_pool is None:
                return False
            pick = rank(other_pool, query, query_tags)
        return any(pick["keys"][i] == kept for i in pick["qualified"])

    def still_noun_candidate(kept, pool, noun, query_tags):
        """名詞句で選び直した絵が、覚えている名詞句で出し直した候補に入っているか。
        部位をまたいだ絵も、元の部位を名詞句で出し直した候補で見る（選んだときと同じ探し方）。"""
        noun_query = embed(noun, pool[1].dtype)
        return still_candidate(kept, rank(pool, noun_query, query_tags), noun_query, query_tags)

    @ctx.wrap("Embedding.get_similar_id:get_similar_embedding_id", safe=True)
    def get_similar_embedding_id(orig, query_text, item_sub_type, *args, **kwargs):
        # 世界とその個別設定を先に揃える（どの分類を候補に入れるかが決まってから辞書を組む）
        with lock:
            ensure_world()
        pool = load_pool(item_sub_type)
        if pool is None:
            return orig(query_text, item_sub_type, *args, **kwargs)
        key_set = pool[2]

        # 同じ外見文には同じ絵。埋め込みの計算より先に引けるので、再入手は速い。
        with lock:
            # 表の差し替えも錠の中で。外で2本が同時に読み直すと、
            # 片方が足した対応を、もう片方が読み直した表で上書きして失う。
            ensure_world(settings=False)
            stale = kept_image(item_sub_type, query_text, key_set)
            stale_noun = state["nouns"].get((item_sub_type, query_text)) if stale is not None else None
            checked = (state["world"], pool[5], TOP_K, SIM_FLOOR, SIM_GAP, TAG_PENALTY, KIND_CHECK, query_text, stale)
            if stale is not None and checked in state["checked"]:
                log("{}: kept {} for {!r}".format(item_sub_type, stale, query_text[:80]))
                return stale

        query = embed(query_text, pool[1].dtype)
        # 描き直しを切っていると、語の組で判定できるのが足した絵だけになり、足した絵だけが下がる（VERIFICATION.md §3.26）
        query_tags = tags_of(query_text) if TAG_PENALTY > 0 and USE_REDRAW else None
        own = rank(pool, query, query_tags)
        # 覚えている絵は、今の辞書と設定でも候補に入っているときだけ使い続ける。辞書の説明が替わって
        # （描き直し・足した絵）候補から外れた絵は捨てて選び直す。確かめるのは外見文ごとに1回（VERIFICATION.md §3.26）
        # 物の種類を確かめて選んだ絵は似た順の候補の外にありうるので、確かめる設定の間は LLM に見せる範囲に
        # 入っていれば使い続ける（外すと、同じ外見文が来るたびに LLM に聞き直し、同じ外見文に別の絵が付く）。
        # 名詞句で選び直した絵は、覚えている名詞句で出し直した候補に入っていれば使い続ける
        if stale is not None and (still_candidate(stale, own, query, query_tags) or (
                KIND_CHECK and any(own["keys"][i] == stale for i in own["listed"][:KIND_TOP])) or (
                KIND_CHECK and stale_noun and still_noun_candidate(stale, pool, stale_noun, query_tags))):
            with lock:
                state["checked"].add(checked)
            log("{}: kept {} for {!r}".format(item_sub_type, stale, query_text[:80]))
            return stale
        # 外見文と違う種類の物を写している絵を候補から外す（KIND_CHECK。錠の外で LLM に聞く）
        own = same_kind(item_sub_type, pool, own, query_text, query_tags)
        # 部位をまたぐ候補。比べる自分の値は実際に見せる絵（使用数で選ぶ）の値なので、候補の中に
        # 0.55 未満の絵があれば先に探しておく（選んだ試算と同じ比べ方。VERIFICATION.md §3.26）。
        # 名詞句で選び直したときは、比べる値を揃えるためほかの部位も名詞句で探し、その候補にも名詞句を持たせる
        # （覚えておかないと、次の起動の確かめ直しが外見文で探して、ほかの部位の絵を捨てる）
        other = None
        if CROSS_SLOT and item_sub_type in CROSS_SLOTS and own["top_sim"] > 0 and min(
                float(own["raw"][i]) for i in own["qualified"]) < CROSS_SLOT_BELOW:
            noun = own.get("noun")
            other = best_other_slot(item_sub_type, embed(noun, pool[1].dtype) if noun else query, query_tags)
            if other is not None and noun:
                other = (other[0], dict(other[1], noun=noun))

        # 選定と割り当ては1つの錠で。錠を分けると、同時に来た別の外見文が
        # 同じ最少の絵を取り、同じ外見文なら後の1本が先の対応を別の絵で上書きする。
        # 埋め込みの計算中に他のスレッドが同じ外見文を入れていれば、それを返す。
        with lock:
            ensure_world(settings=False)
            kept = kept_image(item_sub_type, query_text, key_set)
            if kept is not None and kept != stale:
                log("{}: kept {} for {!r}".format(item_sub_type, kept, query_text[:80]))
                return kept
            if kept is not None:
                # 候補から外れた前の絵。使用数から抜いて選び直す（対応は下で上書きする）
                spot = (item_sub_type, kept)
                state["usage"][spot] = max(0, state["usage"].get(spot, 0) - 1)
                log("{}: dropped {} (no longer a candidate) for {!r}".format(item_sub_type, kept, query_text[:80]))
            # 先に試す順（部位をまたいだ候補が決まりを満たせば先頭。写しを置けなければ自分の部位へ戻る）
            own_pick = min(own["qualified"], key=lambda i: state["usage"].get((item_sub_type, own["keys"][i]), 0))
            own_sim = float(own["raw"][own_pick])
            picks = [(item_sub_type, own)]
            if other is not None and own_sim < CROSS_SLOT_BELOW and float(other[1]["raw"][other[1]["top"]]) >= max(
                    CROSS_SLOT_MIN, own_sim + CROSS_SLOT_MARGIN):
                picks.insert(0, other)
            for slot, pick in picks:
                keys = pick["keys"]
                names = keys if slot == item_sub_type else ["{}{}.{}".format(CROSS_PREFIX, slot, k) for k in keys]
                # 近い候補がまったく無い（top_sim が 0 以下）なら qualified は top だけ ＝ 素の挙動どおり
                chosen = min(pick["qualified"],
                             key=lambda i: state["usage"].get((item_sub_type, names[i]), 0))
                key = names[chosen]
                if slot == item_sub_type or place_cross(item_sub_type, key):
                    break
            state["images"][(item_sub_type, query_text)] = key
            if pick.get("noun"):
                state["nouns"][(item_sub_type, query_text)] = pick["noun"]
            else:
                state["nouns"].pop((item_sub_type, query_text), None)
            spot = (item_sub_type, key)
            state["usage"][spot] = state["usage"].get(spot, 0) + 1
            persist()

        raw, bonus, penalty, top_idx = pick["raw"], pick["bonus"], pick["penalty"], pick["top"]
        log("{}: chose {} (rank {} of {} qualified, sim {:.3f}{}{}, top1 {} {:.3f}{}{}) "
            "for {!r}".format(
                item_sub_type, key, pick["qualified"].index(chosen), len(pick["qualified"]),
                float(raw[chosen]),
                "" if bonus is None else " +genre {:.3f}".format(float(bonus[chosen])),
                "" if penalty is None or not float(penalty[chosen]) else " tag {:.2f}".format(float(penalty[chosen])),
                keys[top_idx], pick["top_sim"],
                "" if slot == item_sub_type else ", from {} over own {:.3f}".format(slot, own_sim),
                ", by noun {!r}".format(pick["noun"]) if pick.get("noun") else "",
                query_text[:80]))
        return key

    ctx.log("item_image_variety: installed (TOP_K={}, SIM_FLOOR={}, SIM_GAP={}, TAG_PENALTY={}, extra dict={}, redraw={}, "
            "cross slot={}, image sets={})".format(
        TOP_K, SIM_FLOOR, SIM_GAP, TAG_PENALTY, "on" if USE_EXTRA_DICT else "off", "on" if USE_REDRAW else "off",
        "on" if CROSS_SLOT else "off",
        ", ".join("{} {}".format(name, mode_of(setting)) for name, setting in IMAGE_SETS)))
