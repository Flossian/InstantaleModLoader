# -*- coding: utf-8 -*-
"""鍛冶場の規則（表と式）。Kivy もゲームも読まない（`tools/tests` から直に試す）。

素の強化の実測は GAME.md §2.13.4。素は `get_weapon_spec(新しい value)` × レア度の倍率で攻撃力・防御力を
引き直すだけで、段が上がっても強くなるとは限らない。この MOD は同じ式を土台にして、

    仕上がりの幅 = get_weapon_spec(新しい value) の散らばり × レア度の倍率 × 鍛えの段の割増（× 得意なら上端）

を鍛え方で絞り、打ち込みの出来で幅のどこに落ちるかを決める。

画面に出る呼び名は `i18n.mark` で印を付けた日本語の原文のまま持つ（品の鍵・控えの値・LLM への候補にも使うので訳さない）。
画面の言語に引くのは使う所（入口と `window.py`）の `t()`（TECH.md §5.17）。
"""
import hashlib

from instantale_modloader import i18n, items

# ---------------------------------------------------------------- 表
#: レア度の倍率。exe の定数の並び（common の後に 1.05 / 1.1 / 1.2 / 1.33 / 1.44）。
#: 実測で合ったのは common・rare・mythic（GAME.md §2.13.4）。ほかは並びからの推定。
RARITY_MULT = {"common": 1.0, "rare": 1.05, "magical": 1.1, "epic": 1.2, "legendary": 1.33, "mythic": 1.44}
RARITIES = ("common", "rare", "magical", "epic", "legendary", "mythic")

#: 鍛えられる品の種類と、書き換える数の名前（品の `attributes` の鍵。画面に出すときだけ `t()` で引く）。
STAT_KEYS = {"weapon": i18n.mark("攻撃力"), "wearable": i18n.mark("防御力")}
#: 品の値段の欄（素の強化と同じく、鍛えたら外す。次に売買の画面を開くとゲームと値段の MOD が付け直す）。
PRICE_KEYS = ("売価", "買価")
#: 補正の行に出さない属性。
NOT_BONUS = ("item_detail",) + PRICE_KEYS

#: 品の細分の呼び名（得意の表示と、LLM に選ばせる候補。LLM の答えとの照合にも使うので値は原文のまま）。
DETAIL_NAMES = {
    "small_weapon": i18n.mark("片手の武器"), "medium_weapon": i18n.mark("中くらいの武器"),
    "large_weapon": i18n.mark("大きな武器"), "long_weapon": i18n.mark("長物"),
    "throwable_weapon": i18n.mark("投げ物"),
    "headgear": i18n.mark("頭の防具"), "body_armor": i18n.mark("胴の防具"), "legwear": i18n.mark("脚の防具"),
    "gauntlets": i18n.mark("籠手"), "shield": i18n.mark("盾"), "accessory": i18n.mark("装飾品"),
    "clothing": i18n.mark("衣服"),
}
DETAILS = tuple(DETAIL_NAMES)

#: 鍛え方。値段の倍率（%）と幅の扱い。
CAREFUL, NORMAL, BOLD = "careful", "normal", "bold"
WAYS = (CAREFUL, NORMAL, BOLD)
WAY_NAMES = {CAREFUL: i18n.mark("丁寧に打つ"), NORMAL: i18n.mark("ふつうに打つ"), BOLD: i18n.mark("攻めて打つ")}
WAY_NOTES = {CAREFUL: i18n.mark("幅の上の半分だけ。弱くならない"), NORMAL: i18n.mark("素の鍛え方。弱くならない"),
             BOLD: i18n.mark("上を狙う。今より下がることがある")}
#: 幅が今の値より下へ伸びない攻めて打つ（見本が散らない値など）と、どの鍛え方でも伸びない品の説明。
NOTE_BOLD_SAFE = i18n.mark("上を狙う。この品は下がらない")
NOTE_FLAT = i18n.mark("伸びしろが無い。数は変わらない")
#: 押せない鍛え方の理由の鍵（文は入口の MOD が持つ）。
SAME_AS_NORMAL, FLAT = "same", "flat"

#: 鍛えて上がる主の好感度の上限（`349_` の AFFINITY_MAX と同じ。上限より上に居る相手は下げない）。
AFFINITY_MAX = 100

#: 打ち込みの帯の区切り（中央からの距離。帯の幅を 1 として）と、その出来の値。
#: 名前は打ち込みの画面の控え（data["strikes"]）と LLM への状況にも入るので原文のまま持つ。
ZONES = ((i18n.mark("会心"), 0.05, 1.0), (i18n.mark("良"), 0.14, 0.75), (i18n.mark("並"), 0.32, 0.45),
         (i18n.mark("鈍"), 0.5, 0.15))
#: お任せで打った1回の名前（ZONES の名前と同じく控えに入る）。
AUTO_NAME = i18n.mark("お任せ")
STRIKES = 3
#: お任せで打つときの1回の出来（幅の真ん中に落ちる）。
AUTO_QUALITY = 0.5
#: 印が帯を往復する時間（秒）。器用で遅くなる（押しやすくなる）。
SWEEP_BASE = 1.2
SWEEP_PER_DEX = 0.04
SWEEP_MIN, SWEEP_MAX = 1.0, 3.0

#: 腕前の★。主の Lv の境目（この Lv 以上で★が1つ増える）。
STAR_LEVELS = (15, 30, 45, 65)
#: ★ごとの打てる段（素の上限は 5）。
CAP_BY_STARS = {1: 5, 2: 5, 3: 5, 4: 6, 5: 7}
BASE_CAP = 5

#: 好感度の値引き（好感度の下限, %）。
DISCOUNTS = ((100, 15), (60, 10), (30, 5))
#: 素の強化の値段の割合（`get_equipment_price(value)` × 0.9。GAME.md §2.13.4）。
GAME_PRICE_RATE = 0.9


# ---------------------------------------------------------------- 数の読み方
def number(value, default=0.0):
    """数に読む（"+3" や "12.5%" も）。読めなければ `default`。"""
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().rstrip("%").replace(",", "")
        try:
            return float(text)
        except ValueError:
            return default
    return default


def rarity_of(value):
    return value if value in RARITY_MULT else "common"


def stat_key(item_type):
    """書き換える数の名前。鍛えられない種類は None。"""
    return STAT_KEYS.get(item_type)


def forgeable(info):
    return isinstance(info, dict) and stat_key(info.get("item_type")) is not None


def level_of(info):
    return max(0, int(number((info or {}).get("upgrade_level"), 0)))


def bonus_rows(attributes):
    """補正の行（「器用 +4」）。数の名前・値段・細分は除く（英語の世界の `Attack` / `Sell Price` も除く）。"""
    out = []
    for key, value in (attributes or {}).items():
        if key in NOT_BONUS or key in STAT_KEYS.values() or is_named_key(key, PRICE_KEYS + tuple(STAT_KEYS.values())):
            continue
        out.append("{} {}".format(key, value))
    return out


# ---------------------------------------------------------------- 品の鍵（TECH.md §3.3.40 の「アイテムの属性のキー」）
# 鍵の名前は原文（`STAT_KEYS` / `PRICE_KEYS`）で持ち、品に在る綴りはローダの `items.attr_key` で引く。
# 英語の世界の品は `Attack` / `Defense` / `Buy Price` / `Sell Price` で書かれている。
def is_named_key(key, names):
    """品の `attributes` の鍵 `key` が、原文の鍵 `names` のどれかの綴りか。"""
    return any(items.attr_is(key, name) for name in names)


def stat_value(attributes, stat):
    """品の数 `stat`（原文の鍵）を、品に在る綴りから読む。無ければ None。"""
    return items.attr_get(attributes, stat)


def tidy_stat(attributes, stat):
    """原文の鍵と別の綴りを両方持った品を1つの鍵にまとめる。まとめたら True。

    前の版は英語の世界の品にも原文の鍵（`攻撃力`）を書き足していた（ゲームが読むのは `Attack`）。
    書き足した原文の鍵の値（鍛えた後の数）を、ゲームの綴りの鍵の位置へ移して原文の鍵を外す。
    原文の鍵しか持たない品（日本語の世界）には何もしない。
    """
    if not isinstance(attributes, dict) or stat not in attributes:
        return False
    others = [key for key in attributes if key != stat and items.attr_is(key, stat)]
    if not others:
        return False
    value = attributes[stat]
    rebuilt = []
    for key, old in attributes.items():
        if key == others[0]:
            rebuilt.append((key, value))
        elif key != stat and key not in others:
            rebuilt.append((key, old))
    attributes.clear()
    attributes.update(rebuilt)
    return True


def write_stat(attributes, stat, value):
    """品の数 `stat` に `value` を書き、書いた綴りを返す。

    品に在る綴りへ書く。無ければ品のほかの鍵の書き方に合わせる（英語の世界の品はゲームの訳）。
    原文と別の綴りを両方持った品は、先に `tidy_stat` で1つにまとめてから書く。
    """
    tidy_stat(attributes, stat)
    return items.attr_set(attributes, stat, value)


def drop_prices(attributes):
    """値段の欄を綴りによらず外す（素の強化と同じ。次に売買の画面を開くとゲームと値段の MOD が付け直す）。"""
    for key in [key for key in attributes if key in PRICE_KEYS or is_named_key(key, PRICE_KEYS)]:
        attributes.pop(key, None)


# ---------------------------------------------------------------- 主
def stars_of(level):
    """主の Lv から★（1〜5）。読めなければ★1。"""
    lv = number(level, 0)
    return 1 + sum(1 for edge in STAR_LEVELS if lv >= edge)


def cap_of(stars):
    return CAP_BY_STARS.get(int(stars), BASE_CAP)


def discount_percent(affinity):
    value = number(affinity, 0)
    for edge, percent in DISCOUNTS:
        if value >= edge:
            return percent
    return 0


def affinity_after(current, gain):
    """鍛えた後の好感度。`AFFINITY_MAX` までしか上げず、上限より上に居る相手は下げない。"""
    current = int(number(current, 0))
    return max(current, min(AFFINITY_MAX, current + int(gain)))


def next_discount(affinity):
    """次の値引き `(好感度, %)`。もう上が無ければ None。"""
    value = number(affinity, 0)
    for edge, percent in reversed(DISCOUNTS):
        if value < edge:
            return edge, percent
    return None


def fallback_favorite(owner_key, stock_details=()):
    """LLM が選べなかったときの得意。店の棚の細分で一番多いもの、無ければ主の id から決まる1つ。"""
    counts = {}
    for detail in stock_details or ():
        if detail in DETAIL_NAMES:
            counts[detail] = counts.get(detail, 0) + 1
    if counts:
        return sorted(counts.items(), key=lambda kv: (-kv[1], DETAILS.index(kv[0])))[0][0]
    digest = hashlib.md5(str(owner_key).encode("utf-8")).hexdigest()
    return DETAILS[int(digest[:8], 16) % len(DETAILS)]


def normalize_favorite(value):
    """LLM の答えを細分の鍵にする。呼び名でも鍵でも受ける。読めなければ None。"""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text in DETAIL_NAMES:
        return text
    for key, name in DETAIL_NAMES.items():
        if text == name or name in text:
            return key
    return None


# ---------------------------------------------------------------- 値段
def price_of(equipment_price, way, affinity, careful_rate=150):
    """鍛える値段。素の値段（`get_equipment_price(value)` × 0.9）に鍛え方の倍率と好感度の値引き。"""
    base = number(equipment_price, 0) * GAME_PRICE_RATE
    rate = careful_rate / 100.0 if way == CAREFUL else 1.0
    price = base * rate * (100 - discount_percent(affinity)) / 100.0
    return max(1, int(round(price)))


# ---------------------------------------------------------------- 幅
class Config(object):
    """設定のうち幅に効くもの。"""

    def __init__(self, level_bonus=4, favorite_bonus=5, bold_spread=25, material_max=30, careful_rate=150):
        self.level_bonus = level_bonus
        self.favorite_bonus = favorite_bonus
        self.bold_spread = bold_spread
        self.material_max = material_max
        self.careful_rate = careful_rate


def base_range(spec_samples, rarity, new_level, favorite, cfg):
    """土台の幅 `(下, 上)`。`spec_samples` は `get_weapon_spec(新しい value)` を何度か呼んだ値。"""
    values = [number(v, None) for v in spec_samples or () if number(v, None) is not None]
    if not values:
        return None
    mult = RARITY_MULT[rarity_of(rarity)] * (1.0 + cfg.level_bonus / 100.0 * int(new_level))
    lo, hi = min(values) * mult, max(values) * mult
    if favorite:
        hi *= 1.0 + cfg.favorite_bonus / 100.0
    return lo, hi


def material_percent(material_value, item_value, cfg):
    """素材で下限を押し上げる割合（幅に対する %）。素材の価値が品の価値と同じで上限。

    下限そのものを % で上げると、幅（同じ値でも1割ほど）より大きく動いて、丁寧に打つ幅が潰れた（2026-11-28 の実機）。
    """
    mv, iv = number(material_value, 0), max(1.0, number(item_value, 1))
    if mv <= 0:
        return 0
    return int(round(min(float(cfg.material_max), cfg.material_max * mv / iv)))


def way_range(base, current, way, cfg, material=0):
    """鍛え方の幅 `(下, 上)`（整数）。丁寧とふつうは今の値より下にしない。攻めて打つも 0 より下にしない。"""
    lo, hi = base
    cur = number(current, 0)
    if way == BOLD:
        # 上下に広げたうえで、下限は必ず今の値より下まで伸ばす（今の値が幅より下にある品でも、攻めると下がりうる。
        # 広げるだけだと下限が今の値より上に残り、「下がることがある」が嘘になった。2026-11-28 の実機）
        span = hi - lo
        spread = span * cfg.bold_spread / 100.0
        if hi + spread <= cur:
            # 攻めても今の値を超えない品は、どの鍛え方でも伸びない。伸びないのに下がるだけになるので下げない
            lo, hi = cur, cur
        else:
            lo, hi = max(0.0, min(lo - spread, cur - spread)), hi + spread
    elif way == CAREFUL:
        lo = (lo + hi) / 2.0
    if material:
        lo = lo + (hi - lo) * min(100.0, material) / 100.0
    if way in (CAREFUL, NORMAL):
        lo = max(lo, cur)
        hi = max(hi, lo)
    return int(round(lo)), int(round(hi))


def way_note(way, lo, hi, now):
    """鍛え方の札の説明。幅が今の値に張り付く鍛え方と、下がらない攻めて打つは説明を替える。"""
    if lo == hi == int(round(number(now, 0))):
        return NOTE_FLAT
    if way == BOLD and lo >= int(round(number(now, 0))):
        return NOTE_BOLD_SAFE
    return WAY_NOTES[way]


def pointless(way, ranges, now):
    """払っても意味の無い鍛え方の理由（`SAME_AS_NORMAL` / `FLAT`）。押せるなら None。

    `ranges` は鍛え方ごとの `(下, 上)`。丁寧に打つの幅がふつうと同じなら高いだけ、
    攻めて打つの幅が今の値に張り付いているなら打つ意味が無い。ふつうに打つは段と価値が上がるので止めない。
    """
    lo_hi = ranges.get(way)
    if lo_hi is None or way == NORMAL:
        return None
    if way == CAREFUL and lo_hi == ranges.get(NORMAL):
        return SAME_AS_NORMAL
    if way == BOLD and lo_hi[0] == lo_hi[1] == int(round(number(now, 0))):
        return FLAT
    return None


# ---------------------------------------------------------------- 打ち込み
def zone_of(fraction):
    """印の位置（0〜1、帯の左端が 0）の出来 `(名前, 値)`。"""
    distance = abs(number(fraction, 0.5) - 0.5)
    for name, edge, quality in ZONES:
        if distance <= edge:
            return name, quality
    return ZONES[-1][0], ZONES[-1][2]


def sweep_seconds(dexterity):
    seconds = SWEEP_BASE + SWEEP_PER_DEX * number(dexterity, 10)
    return max(SWEEP_MIN, min(SWEEP_MAX, seconds))


def sweep_words(seconds):
    return i18n.mark("遅い") if seconds >= 2.1 else (i18n.mark("速い") if seconds < 1.5 else i18n.mark("ふつう"))


def marker_at(elapsed, seconds):
    """往復する印の位置（0〜1）。"""
    if seconds <= 0:
        return 0.5
    phase = (float(elapsed) / seconds) % 2.0
    return phase if phase <= 1.0 else 2.0 - phase


def quality_of(strikes):
    """打ち込みの出来（0〜1）。`strikes` は1回ごとの値。"""
    values = [number(v, AUTO_QUALITY) for v in strikes or ()]
    return sum(values) / len(values) if values else AUTO_QUALITY


def result_of(way_lo, way_hi, quality, jitter=0.0):
    """仕上がりの値。幅の中の位置は出来 + 少しの揺れ。"""
    q = max(0.0, min(1.0, quality + jitter))
    return int(round(way_lo + (way_hi - way_lo) * q))


def worn_ids(equipments, inventory):
    """ゲームの装備の辞書（`equipments`）にある品の `id()`。

    セーブから読んだ直後の値は品の id の文字列なので、持ち物（`inventory`）から引き当てる（ローダの `equipment.worn` と同じ）。
    引けない値・真偽値・None は数えない。
    """
    found = set()
    if not isinstance(equipments, dict):
        return found
    inventory = inventory if isinstance(inventory, dict) else {}
    for value in equipments.values():
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, (str, int)):
            value = inventory.get(str(value))
            if value is None:
                continue
        found.add(id(value))
    return found


def strike_counts(names):
    """出来ごとの回数 `[(名前, 回数)]`。並びは会心 → 鈍 → お任せで、0 回の出来は入れない。"""
    order = [zone[0] for zone in ZONES] + [AUTO_NAME]
    counts = {}
    for name in names or ():
        counts[name] = counts.get(name, 0) + 1
    return [(name, counts[name]) for name in order if counts.get(name)]


def strike_summary(names):
    """「会心2・良1」（LLM への状況に入れる原文。画面の形は入口が `strike_counts` から組む）。"""
    return "・".join("{}{}".format(name, count) for name, count in strike_counts(names))
