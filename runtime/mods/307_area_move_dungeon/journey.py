# -*- coding: utf-8 -*-
"""進行中の道中の控え（`state/road_travel.json`）。ゲームには触らない部分。

危険な道は「押す → 生成 → 受注 → 踏破 → 移動」と長く、
その間にゲームの再起動も MOD の注入し直しも挟まりうる。
だから状態はプロセスの中ではなくファイルに持ち、段階（`stage`）で進める。

    offered   道を選んでクエストを作った（まだ受注していない）
    armed     ゲームがそのクエストを進めている
    ready     踏破した。移動を起こしてよい
    arriving  移動を起こす予約をした（二重に起こさないための札）
    moving    移動を渡した。着いたか、期限が来たら外す

ファイルが正本。
注入し直すと `apply()` がもう一度走り、新しい層は新しい `Journey` を持つ。
古い層が走り続けている（LLM を待っている）間に書いた控えを見落とさないよう、
読む前に更新時刻を見て読み直す（`sync`）。
これが無いと、注入し直しをまたいだ時点で道が切れる。

控えは周回（世界×主人公の鍵）ごとに1件。
ファイルは1つで、中を鍵で分ける（`{"roads": {鍵: 控え}}`）。
版11 までは全部の世界で1件だけだったので、別の世界で道を選ぶと元の世界の道が切れた。
その形（`{"pending": 控え}`）で残っているファイルは、控えの `world` を鍵にして引き継ぐ。
読む前に `select(鍵)` でどの周回を見るかを決める。

ゲームへ渡した日数（`days_spent`）もここが持つ。
危険な道は「危険だが早い」ことが値打ちで、最後のエリア移動が
`TRAVEL_DAYS` 日で済む（道中のクエストは日数を進めない。GAME.md §2.18）。
控えに書くのは記録のためで、0 のまま着いたら
`elapse_days` を通らなかった合図になる。
"""

import os
import time

from instantale_modloader import read_json, write_json


class Journey(object):
    """道中の控え。`record` は選んである周回の1件で、無い状態（None）も普通の状態。"""

    def __init__(self, path, write, move_timeout):
        self.path = path
        self.write = write            # MOD 自身のログ関数
        self.move_timeout = move_timeout  # `moving` のまま残さない期限（秒）
        self.roads = {}               # 周回の鍵 → 控え
        self.key = ""                 # いま見ている周回の鍵
        self._stat = None

    @property
    def record(self):
        return self.roads.get(self.key)

    def select(self, key, *aliases):
        """見る周回を選ぶ。`aliases` は前の版が付けた鍵で、在れば今の鍵へ付け替える（書くのは次の保存）。"""
        self.key = key
        for alias in aliases:
            if alias != key and key not in self.roads and alias in self.roads:
                self.roads[key] = self.roads.pop(alias)

    # -- ファイル -----------------------------------------------------------
    def _file_stat(self):
        try:
            info = os.stat(self.path)
            return (info.st_mtime, info.st_size)
        except OSError:
            return None

    def _read(self):
        """ファイルから読む。無い・壊れているときは空。

        **読みも `read_json` を通す**（TECH.md §3.11.1）。
        素朴な `open` + 広い `except` だと「まだ道に出ていない（正常）」と「在るのに読めない（一時ロック・外部破損）」が同じ
        空になり、後者でも
        `sync()` が「道が消えた」と判断して進行中の道中が黙って捨てられる。
        読めなかったことは MOD のログに残す。
        """
        data = read_json(self.path, None,
                         report=lambda msg: self.write("WARN pending: " + msg))
        if not isinstance(data, dict):
            return {}
        roads = data.get("roads")
        found = {str(key): record for key, record in roads.items()
                 if isinstance(record, dict)} if isinstance(roads, dict) else {}
        old = data.get("pending")               # 版11 までの形
        if isinstance(old, dict):
            found.setdefault(str(old.get("world") or ""), old)
        return found

    def save(self):
        # この控えは注入をまたぐ。
        # 道中は「押す → 生成 → 受注 → 踏破 → 移動」と長く、
        # その間にゲームの再起動も注入し直しも挟まりうる。
        # つまり落ちうる局面をまたいで書き続ける。
        # 素朴に open(..., "w") で書くと、その瞬間に落ちれば道が切れる。
        # 差し替えの作法は `instantale_modloader.write_json` に一本化してある。
        write_json(self.path, {"roads": self.roads},
                   report=lambda msg: self.write("WARN pending: " + msg))
        self._stat = self._file_stat()

    def reload(self):
        """明示的にファイルから読み直す（`apply()` の時点で1回）。"""
        self._stat = self._file_stat()
        self.roads = self._read()
        for record in self.roads.values():
            self.write("pending: restored {!r} -> {!r} (stage={}, quest={})".format(
                record.get("origin_area_name"),
                record.get("target_area_name"),
                record.get("stage"), record.get("quest_id")))

    def sync(self):
        """外から変わっていたら読み直す。読む前に必ず通す。"""
        stat = self._file_stat()
        if stat == self._stat:
            return
        self._stat = stat
        roads = self._read()
        if roads != self.roads:
            self.write("pending: reloaded from disk ({} -> {})".format(
                describe(self.record), describe(roads.get(self.key))))
            self.roads = roads

    # -- 段階 ---------------------------------------------------------------
    def start(self, record):
        self.roads[self.key] = record
        self.save()

    def drop(self, why):
        record = self.record
        if record is None:
            return False
        self.write("pending: dropped ({}) target={!r} quest={!r} stage={!r}".format(
            why, record.get("target_area_name"), record.get("quest_id"),
            record.get("stage")))
        self.roads.pop(self.key, None)
        self.save()
        return True

    def advance(self, stage, **fields):
        """段階を進めて保存する。`fields` は一緒に書き換える項目。"""
        if self.record is None:
            return None
        self.record["stage"] = stage
        self.record.update(fields)
        self.save()
        return self.record

    def current(self, stages=()):
        """いま有効な控え。段階が合わなければ None（周回の照合は呼び手の `road_of`）。

        `moving`（最後の移動を渡した後）だけは実時間の期限を見て、
        過ぎていたらその場で外す。
        残ったままだと無関係な日数送りまで切り詰めてしまう。
        """
        record = self.record
        if record is None:
            return None
        if record.get("stage") == "moving" and \
                time.time() - float(record.get("moving_at") or 0) > self.move_timeout:
            self.drop("the move did not finish in {:.0f}s".format(self.move_timeout))
            return None
        if stages and record.get("stage") not in stages:
            return None
        return record

    # -- 日数 ---------------------------------------------------------------
    def days_spent(self):
        """この道でゲームへ渡した日数（`advance("moving", days_spent=N)` で書く）。

        0 のまま着いた ＝ **`elapse_days` を一度も通らなかった**の合図で、
        `arrived_check` がそれを WARN に出す。
        道中は日数を進めないので、積み上げて数える相手は無い（VERIFICATION.md §3.13）。
        """
        if self.record is None:
            return 0
        return int(self.record.get("days_spent") or 0)


def describe(record):
    """ログ1行に収まる形。"""
    if not isinstance(record, dict):
        return "none"
    return "{}:{}->{}".format(record.get("stage"), record.get("quest_id"),
                              record.get("target_area_name"))
