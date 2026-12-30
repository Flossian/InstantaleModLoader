# -*- coding: utf-8 -*-
"""街の住民の決まりのうち、ゲームに触らずに決められる部分。

- 町の生成の返答から、住民と、どの町の返答かの手掛かりを取り出す
- 名前が「村の老人」のような呼び方だけの人を外す
- 住民の居場所を抽選する
"""
import re

#: 町の生成のプロンプトから街の名前を読む（日本語・英語とも同じ項目名）。
TOWN_NAME = re.compile(r"settlement_name:[ \t]*(.+)")

#: 住民が居てよい施設の種類。裏の事務所・自由生成施設・ただの場所・入口と出口は入れない。
PLACE_TYPES = ("ward", "inn", "general_store", "specialty_shop", "blacksmith", "guild",
               "administrative_office", "medical_facility")

#: 留守（自宅や仕事場に居て、街では会えない）の印。施設の id と同じ場所に入れる。
HOME = "home"

#: 控えに残す住民の項目（町の生成の返答と同じ名前）。
PERSON_FIELDS = ("name", "category", "description", "personality", "look_description", "image_generation_prompt")

#: 下書き（どの世界のどの街のものかがまだ決まらない返答）を残す街の数。
DRAFTS_MAX = 120

#: 名前がこの語で終わる人は、呼び方だけで固有の名前が無い（「村の老人」「村の子供たち」「塩の掘り手」）。
#: 「男」「女」「達」「手」だけでは決めない（「義男」「綾女」「安達」は人の名前）。
ROLE_ENDINGS = ("住民", "住人", "村人", "町人", "老人", "老婆", "老女", "老爺", "子供", "子ども", "たち",
                "者達", "人達", "供達", "少年", "少女", "若者", "商人", "旅人", "職人", "番人", "農夫", "漁師",
                "の男", "の女", "い男", "い女", "の手", "り手", "い手", "の役", "り役", "の係", "り係", "親子", "夫婦",
                "使い", "見習い", "狩人", "売り", "掘り", "守り", "の娘", "の息子", "青年", "門番", "女将", "農婦",
                "未亡人", "紳士", "婦人", "物乞い", "羊飼い", "詩人", "母親", "父親", "パン屋", "の主人", "の店主")
#: 英語の呼び方に使う語。名前の語が全部これなら、固有の名前が無い（"Village Elder"、"Old Fisherman"。"Old Tom" は残る）。
ROLE_WORDS = frozenset("""old young elderly aged little blind lonely retired wandering local village town city market of the
    man woman men women boy girl child children elder widow widower mother father couple villager villagers resident residents
    townsfolk traveler traveller beggar guard gatekeeper fisherman fisherwoman farmer shepherd merchant peddler innkeeper
    craftsman artisan apprentice minstrel bard miner baker""".split())
#: 名前の後ろに付いた読み仮名など（「潮見 凪（しおみ なぎ）」）。
NAME_NOTE = re.compile(r"\s*[（(][^（）()]*[）)]\s*$")
NAMELESS = ("無名", "名も無", "名もな", "名無し", "unnamed", "nameless")
#: カタカナの名前の後ろに付いた呼び方（「ヨハン老人」）は、名前があるとみなす。
NAMED_ROLE = re.compile(r"[ァ-ヶー・]{2,}(?:老人|老婆|老女|老爺|少年|少女|青年|商人|職人|農夫|農婦|漁師|門番|羊飼い|詩人|婦人|夫婦)")
ARTICLES = ("a ", "an ", "the ", "some ")


def has_own_name(name):
    """固有の名前を持つか。呼び方だけの名前と空は偽。"""
    text = " ".join(str(name or "").split())
    if not text:
        return False
    low = text.lower()
    if any(word in low for word in NAMELESS) or low.startswith(ARTICLES) or set(low.split()) <= ROLE_WORDS:
        return False
    return bool(NAMED_ROLE.fullmatch(text)) or not text.endswith(ROLE_ENDINGS)


def person_of(row):
    """返答の1人ぶんを控えの形にする。名前と紹介文が無ければ None。"""
    if not isinstance(row, dict):
        return None
    person = {}
    for key in PERSON_FIELDS:
        value = row.get(key)
        if key == "image_generation_prompt":
            if isinstance(value, str):
                value = value.split(",")
            value = [str(one).strip() for one in value or [] if str(one).strip()] if isinstance(value, (list, tuple)) else []
        else:
            value = " ".join(value.split()) if isinstance(value, str) else ""
        person[key] = value
    person["name"] = NAME_NOTE.sub("", person["name"])
    return person if person["name"] and person["description"] else None


def people_of(rows):
    """使える住民だけを返す。同じ名前は最初の1人だけ。"""
    found, names = [], set()
    for row in rows if isinstance(rows, (list, tuple)) else ():
        person = person_of(row)
        if person and has_own_name(person["name"]) and person["name"] not in names:
            names.add(person["name"])
            found.append(person)
    return found


def town_name_of(messages):
    """町の生成のリクエストから街の名前。読めなければ空文字。"""
    for turn in reversed(messages if isinstance(messages, (list, tuple)) else ()):
        text = turn.get("content") if isinstance(turn, dict) else None
        found = TOWN_NAME.findall(text) if isinstance(text, str) else None
        if found:
            return found[-1].strip()
    return ""


def facility_names(structure):
    """返答の `settlement_structure` に書かれた区画・施設の名前。"""
    names = []
    for entry in structure if isinstance(structure, (list, tuple)) else ():
        if isinstance(entry, dict):
            if isinstance(entry.get("name"), str) and entry["name"].strip():
                names.append(entry["name"].strip())
            names.extend(facility_names(entry.get("locations")))
    return names


def add_draft(drafts, town, names, people):
    """下書きを足した新しい並び。同じ街の同じ返答は差し替え、古いものから落とす。"""
    kept = [row for row in drafts if isinstance(row, dict)
            and not (row.get("town") == town and row.get("facilities") == names)]
    kept.append({"town": town, "facilities": names, "people": people})
    return kept[-DRAFTS_MAX:]


def match_draft(drafts, town, names):
    """その街の下書きの番号。街の名前が同じで、施設の名前の半分以上が一致する新しいもの。無ければ None。

    別の世界に同じ名前の街があり得るので、街の名前だけでは決めない。
    """
    here = set(names)
    for index in range(len(drafts) - 1, -1, -1):
        row = drafts[index]
        if not isinstance(row, dict) or row.get("town") != town:
            continue
        written = set(row.get("facilities") or ())
        if written and len(written & here) * 2 >= len(written):
            return index
    return None


def is_due(last, today, days):
    """抽選し直す時か。日付が戻っているとき（前のセーブを読んだ）も抽選する。"""
    if today is None:
        return False
    return last is None or today < last or today - last >= days


def draw(now, places, chance, limit, rng, away=0):
    """居場所を1回だけ抽選する。`{id: 施設の id か HOME}`。

    `now` は `{id: 今の施設の id か HOME か None}`。`places` に無い所に居る人は必ず移す。
    `chance`（%）に当たった人だけが抽選し、そのうち `away`（%）は留守（`HOME`）になる。
    残りは今と違う所へ行く。1か所は `limit` 人まで。空きが無いときは、いちばん人の少ない所へ入れる。
    `away` が 0 なら、留守の人は必ず出てくる。
    """
    places = list(places)
    if not places:
        return {}
    stay, go = {}, []
    for key, place in now.items():
        settled = away > 0 if place == HOME else place in places
        if not settled or rng.randrange(100) < chance:
            go.append(key)
        else:
            stay[key] = place
    count = {place: 0 for place in places}
    for place in stay.values():
        if place != HOME:
            count[place] += 1
    result = dict(stay)
    rng.shuffle(go)
    for key in go:
        if rng.randrange(100) < away:
            result[key] = HOME
            continue
        other = [place for place in places if place != now[key]] or places
        room = [place for place in other if count[place] < limit]
        if not room:
            least = min(count[place] for place in other)
            room = [place for place in other if count[place] == least]
        place = rng.choice(room)
        count[place] += 1
        result[key] = place
    return result
