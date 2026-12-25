# -*- coding: utf-8 -*-
r"""契約と保管庫の履歴。読んだセーブの時点の中身へ戻すために持つ。

控え（`state\real_estate\<世界名×主人公名>.json`）はセーブと別のファイルなので、
前のセーブに戻しても先の中身のまま残る。
預ける前のセーブなら品が持ち物と保管庫の両方に在り、取り出す前のセーブならどちらにも無い。
そこで、ゲームの保存が済むたびに中身を `<世界名×主人公名>.history.json` へ残し、
ロードのときに、読んだセーブと対になる中身を探す（`pick`）。

    {"entries": [{"t": 保存を始めた時刻, "day": ゲームの日数, "saves": "印 印 …",
                  "contracts": [[契約の印, {鍵: 品の印}], …], "seized": {鍵: 品の印}, "shared": {…}}, …],
     "pool": {印: 契約か品の辞書}}

- 中身が前と同じ保存では、行を足さずに `saves`（セーブファイルの中身から作った印）だけを足す
- 品と契約は `pool` に1つずつ持ち、行には印だけを並べる。出し入れのたびに全部の品を写すと、すぐ数 MB になる
- 先の行は、前のセーブに戻した後も消さない。戻した先のセーブをもう一度読んだときに要る

ゲームにも画面にも触らない（辞書を受け取り、辞書を返すだけ）。
"""

import hashlib
import json

#: 残す行の数。超えたら、古い側にある同じ日の途中の行から捨てる。
MAX_ENTRIES = 200
#: 同じ日の途中の行も捨てずに残す、新しい側の行の数。
KEEP_RECENT = 100
#: 残すセーブの印の数（全部の行の合計）。超えたら古い方から捨てる。
MAX_MARKS = 4000
#: 更新日時の比べ方のゆとり（秒）。zip から戻したファイルの更新日時は2秒の刻みに丸められる。
SLACK = 2.0

#: 行のうち中身の欄。
CONTENT_KEYS = ("contracts", "seized", "shared")


def digest(data):
    """辞書の印。欄の並びが違っても、中身が同じなら同じになる。"""
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def mark_of(raw):
    """セーブファイルの中身（bytes）の印。"""
    return hashlib.sha1(raw).hexdigest()[:10]


def refs_of(bucket):
    """控えの中身を印に置き換える。`(印だけの中身, {印: 辞書})`。"""
    pool = {}

    def put(data):
        key = digest(data)
        pool[key] = data
        return key

    def box(items):
        return {str(key): put(data) for key, data in items.items()} if isinstance(items, dict) else {}

    contracts = []
    for record in bucket.get("contracts") or []:
        if isinstance(record, dict):
            body = {key: value for key, value in record.items() if key != "storage"}
            contracts.append([put(body), box(record.get("storage"))])
    return {"contracts": contracts, "seized": box(bucket.get("seized")),
            "shared": box(bucket.get("shared"))}, pool


def is_empty(refs):
    return not any(refs.get(key) for key in CONTENT_KEYS)


def same(entry, refs):
    return all((entry.get(key) or type(refs[key])()) == refs[key] for key in CONTENT_KEYS)


def entries_of(log):
    entries = log.get("entries") if isinstance(log, dict) else None
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def begin(log):
    """空の行を最初に置く。空の控えから始まったと分かっているときだけ、最初の契約の前に呼ぶ。

    契約より前のセーブを読んだ回と、契約した後の保存の前に終わった回に、空へ戻せるようにする。
    置いたら True。
    """
    if entries_of(log):
        return False
    log["entries"] = [{"t": 0, "day": None, "saves": "", "contracts": [], "seized": {}, "shared": {}}]
    return True


def commit(log, refs, pool, at, day, mark=None):
    """保存が済んだ中身を履歴に残す。履歴を書き換えたら True。"""
    entries = entries_of(log)
    if not entries and is_empty(refs):
        return False
    changed = False
    if not entries or not same(entries[-1], refs):
        entries.append(dict({"t": at, "day": day, "saves": ""}, **refs))
        known = log.get("pool")
        # 控えの辞書はこの後も書き換えられるので、写しを持つ
        log["pool"] = dict(known if isinstance(known, dict) else {}, **json.loads(json.dumps(pool, default=str)))
        changed = True
    if mark and mark not in str(entries[-1].get("saves") or "").split():
        entries[-1]["saves"] = (str(entries[-1].get("saves") or "") + " " + mark).strip()
        changed = True
    if changed:
        log["entries"] = entries
        _trim(log)
    return changed


def _trim(log):
    entries = log["entries"]
    dropped = False
    while len(entries) > MAX_ENTRIES:
        # 同じ日の行が後ろに続く古い行から捨てる。日付の違う行は、日付で探すときに要る
        middle = next((i for i in range(len(entries) - KEEP_RECENT)
                       if entries[i].get("day") is not None
                       and entries[i]["day"] == entries[i + 1].get("day")), 0)
        del entries[middle]
        dropped = True
    over = sum(len(str(e.get("saves") or "").split()) for e in entries) - MAX_MARKS
    for entry in entries:
        if over <= 0:
            break
        marks = str(entry.get("saves") or "").split()
        entry["saves"] = " ".join(marks[over:])
        over -= min(over, len(marks))
    if dropped:
        used = set()
        for entry in entries:
            for body, items in entry.get("contracts") or []:
                used.add(body)
                used.update(items.values())
            used.update((entry.get("seized") or {}).values())
            used.update((entry.get("shared") or {}).values())
        log["pool"] = {key: data for key, data in (log.get("pool") or {}).items() if key in used}


def pick(log, refs, changed_at, mark=None, written_at=None, day=None):
    """読んだセーブと対になる行。いまの控えのままでよければ None。

    | 引数 | |
    |---|---|
    | `refs` / `changed_at` | いまの控えの中身と、そのファイルの更新日時 |
    | `mark` / `written_at` | 読んだセーブファイルの印と更新日時。分からなければ None |
    | `day` | 読んだセーブの日付 |

    1. 印の合う行。更新日時の変わったセーブ（写し・zip からの展開）でも、保存した回が分かる
    2. 更新日時までに残した最後の行。印の無いセーブ（MOD を切って遊んだ回・外部のツールで直したもの）
    3. 2 の行がセーブの日付より先なら、日付が合うまで前の行
    """
    entries = entries_of(log)
    if not entries:
        return None
    if mark:
        for entry in reversed(entries):
            if mark in str(entry.get("saves") or "").split():
                return entry
    index = len(entries) - 1
    if written_at is not None:
        index = max([i for i, e in enumerate(entries) if (e.get("t") or 0) <= written_at + SLACK] or [0])

    def later(entry):
        return day is not None and isinstance(entry.get("day"), int) and entry["day"] > day

    last = entries[-1]
    if index == len(entries) - 1 and not later(last) and not same(last, refs) \
            and changed_at is not None and changed_at > (last.get("t") or 0) \
            and (written_at is None or changed_at <= written_at):
        # 最後の行より後に控えが動き、その後にセーブも書かれている（履歴を持たない版で遊んだ回など）
        return None
    while index > 0 and later(entries[index]):
        index -= 1
    return entries[index]


def contents(log, entry):
    """行の中身を控えの形に戻す。`{"contracts": …, "seized": …, "shared": …}`。品が欠けていれば None。"""
    pool = log.get("pool") if isinstance(log.get("pool"), dict) else {}

    def take(key):
        return json.loads(json.dumps(pool[key]))

    def box(items):
        return {key: take(value) for key, value in (items or {}).items()}

    try:
        contracts = []
        for body, items in entry.get("contracts") or []:
            contracts.append(dict(take(body), storage=box(items)))
        return {"contracts": contracts, "seized": box(entry.get("seized")), "shared": box(entry.get("shared"))}
    except KeyError:
        return None
