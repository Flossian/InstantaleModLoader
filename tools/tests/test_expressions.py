# -*- coding: utf-8 -*-
"""ローダの窓口 `expressions`（会話の立ち絵の表情差分）をゲーム抜きで通す。

    python tools/tests/test_expressions.py

  宣言   … 表情を見せる MOD が宣言すれば wanted が真。同じ持ち主は差し替え、用済みの宣言は数えない
  置き場 … 立ち絵のフォルダの下の expressions\\<表情>.png
  印     … 描き終えたら元の絵の印を書く。今の元の絵と合う差分だけ image が返す
  消す   … clear は表情の一覧のファイルと印だけ消し、ほかの物は残す
  一覧   … 描く側が登録した一覧（追加の表情）に、説明・名前の見分けが従う
  判定   … plan が描く・名前を変える・消す表情を、印のタグと id から見分ける
  自分で置いた絵 … 印（PNG の tEXt）の無い絵は、元の絵と照らさずに見せ、消さず、描く対象から外す。
                   印を書く前の版の差分は、source.json に載っていれば描く側のものとして扱う

差分のファイルは、描く側が書いたものとして印つきの png で置く（`drawn`）。印の無いものは `write` で置く。
"""
import gc
import io
import os
import shutil
import sys
import tempfile
import time
import weakref

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

from instantale_modloader import expressions  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name
          + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


class Ctx(object):
    def __init__(self):
        self.old = False

    def superseded(self):
        return self.old


def write(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "wb") as fh:
        fh.write(body)


def chunk(kind, data):
    return len(data).to_bytes(4, "big") + kind + data + b"\0\0\0\0"


def png(body=b"", texts=()):
    """塊の並びだけ png の形をしたファイルの中身（絵としては開けない。印の読み取りは塊の頭しか見ない）。"""
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0" * 13)
    for key, value in texts:
        out += chunk(b"tEXt", key.encode("latin-1") + b"\0" + value.encode("latin-1"))
    return out + chunk(b"IDAT", body) + chunk(b"IEND", b"")


def drawn(path, body=b""):
    """描く側が書いた差分（印つき）。"""
    write(path, png(body, [(expressions.MARK_KEY, expressions.MARK_VALUE)]))


def placed_checks():
    print("自分で置いた絵")
    base = tempfile.mkdtemp(prefix="expressions_placed_")
    try:
        folder = os.path.join(base, "characters", "carol")
        portrait = os.path.join(folder, expressions.SOURCE)
        write(portrait, b"portrait")
        smile, angry = expressions.variant_path(folder, "smile"), expressions.variant_path(folder, "angry")

        marked = os.path.join(base, "marked.png")
        drawn(marked, b"x")
        check("印つきの png を見分ける", expressions.generated(marked) is True)
        plain = os.path.join(base, "plain.png")
        write(plain, png(b"x", [("Software", "paint"), ("Comment", expressions.MARK_KEY)]))
        check("印の無い png（ほかの tEXt は在る）は印なし", expressions.generated(plain) is False)
        write(os.path.join(base, "not.png"), b"not a png at all")
        check("png でないファイル・無いファイルは印なし",
              expressions.generated(os.path.join(base, "not.png")) is False
              and expressions.generated(os.path.join(base, "missing.png")) is False)
        drawn(plain, b"xy")
        check("書き直したら読み直す", expressions.generated(plain) is True)

        # 印（source.json）の無い人物に、自分で絵を置く
        write(smile, png(b"my smile"))
        check("印の無い絵は自分で置いた絵", expressions.is_placed(folder, "smile") is True
              and expressions.placed(folder) == ["smile"])
        check("source.json が無くても見せる", expressions.image(folder, "smile") == smile)
        check("置いていない表情は見せない", expressions.image(folder, "angry") is None)
        check("ふだんの顔は置いても見せない（ゲームの立ち絵）",
              expressions.image(folder, expressions.NEUTRAL) is None)
        write(expressions.variant_path(folder, "unknown_face"), png(b"x"))
        check("一覧に無い名前は見せない", expressions.image(folder, "unknown_face") is None)
        write(portrait, b"portrait redrawn")
        check("立ち絵が描き直されても見せる", expressions.image(folder, "smile") == smile)

        wanted = [{"name": e, "tags": e} for e in expressions.VARIANTS]
        check("印が合わなければ全部描き直し（描く側が自分で置いた表情を外す）",
              expressions.plan(folder, wanted) is None and expressions.needs(folder, wanted) is True)
        expressions.clear(folder)
        check("clear は自分で置いた絵を消さない", os.path.isfile(smile))
        now = expressions.stamp(folder)
        for e in ("angry", "sad", "surprised"):
            drawn(expressions.variant_path(folder, e), e.encode())
        expressions.seal(folder, now, names=["angry", "sad", "surprised"],
                         tags=dict((e, e) for e in expressions.VARIANTS))
        record = expressions._record(folder)
        check("seal は渡した表情だけ載せる", record["expressions"] == ["angry", "sad", "surprised"], record)
        check("載せた差分が全部印つきなら marked", record.get("marked") is True, record)
        check("描いた差分と自分で置いた絵を両方見せる",
              expressions.image(folder, "smile") == smile and expressions.image(folder, "angry") == angry)
        got = expressions.plan(folder, wanted)
        check("自分で置いた表情は描かない・消さない",
              got == {"keep": ["angry", "sad", "surprised"], "draw": [], "rename": [], "remove": [], "stale": {}},
              got)
        check("描き揃っていれば手を入れない", expressions.needs(folder, wanted) is False)

        # 描く側が描いた表情を、自分の絵で置き換える（印つきの回の source.json）
        write(angry, png(b"my angry"))
        check("印つきの回に載った表情でも、印の無い絵は自分で置いた絵",
              expressions.is_placed(folder, "angry") is True and expressions.image(folder, "angry") == angry)
        got = expressions.plan(folder, wanted)
        check("置き換えた表情は keep にも remove にも入らない",
              got["keep"] == ["sad", "surprised"] and not got["remove"] and not got["draw"], got)
        expressions.tidy(folder, got)
        expressions.clear(folder)
        check("clear は描いた差分と source.json だけ消す",
              os.path.isfile(smile) and os.path.isfile(angry)
              and not os.path.isfile(expressions.variant_path(folder, "sad"))
              and not os.path.isfile(os.path.join(expressions.folder_of(folder), expressions.SEAL)))

        # 全部を自分で置いた人物
        for e in ("sad", "surprised"):
            write(expressions.variant_path(folder, e), png(e.encode()))
        check("全部置いてあれば手を入れない（source.json は無いまま）",
              expressions.needs(folder, wanted) is False and expressions.sealed(folder) is None)
        check("追加の表情が一覧に増えたら、その表情だけ描く人物になる",
              expressions.needs(folder, wanted + [{"name": "shy", "tags": "shy"}]) is True)

        # 印を書く前の版が描いた差分（印なし・source.json に載っている）
        old = os.path.join(base, "characters", "dave")
        write(os.path.join(old, expressions.SOURCE), b"dave portrait")
        for e in expressions.VARIANTS:
            write(expressions.variant_path(old, e), png(e.encode()))
        from instantale_modloader import write_json
        write_json(os.path.join(expressions.folder_of(old), expressions.SEAL),
                   {"source": expressions.SOURCE, "sha1": expressions.stamp(old),
                    "expressions": list(expressions.VARIANTS), "complete": True})
        check("前の版の差分は描く側のもの（自分で置いた絵にしない）", expressions.placed(old) == [])
        check("前の版の差分は今までどおり見せる",
              expressions.image(old, "smile") == expressions.variant_path(old, "smile"))
        got = expressions.plan(old, [{"name": e, "tags": e} for e in expressions.VARIANTS])
        check("前の版の差分は描き直さない", got["keep"] == list(expressions.VARIANTS) and not got["draw"], got)
        expressions.seal(old, expressions.stamp(old))
        check("印の無い差分が残る回は marked を書かない", "marked" not in expressions._record(old))
        check("names を省いた seal は、前と同じく置き場に在る差分を全部載せる",
              expressions._record(old)["expressions"] == list(expressions.VARIANTS))
        write(os.path.join(old, expressions.SOURCE), b"dave portrait redrawn")
        check("前の版の差分は、立ち絵が描き直されたら見せない", expressions.image(old, "smile") is None)
        expressions.clear(old)
        check("前の版の差分は clear で消える",
              not any(os.path.isfile(expressions.variant_path(old, e)) for e in expressions.VARIANTS))
        now = expressions.stamp(old)
        for e in expressions.VARIANTS:
            drawn(expressions.variant_path(old, e), e.encode())
        expressions.seal(old, now)
        check("描き直した後は marked", expressions._record(old).get("marked") is True)

        # 描きかけで止まった回（印つきの差分だけが在り、source.json が無い）
        half = os.path.join(base, "characters", "erin")
        write(os.path.join(half, expressions.SOURCE), b"erin portrait")
        drawn(expressions.variant_path(half, "smile"), b"half")
        check("描きかけの差分は自分で置いた絵にしない・見せない",
              expressions.is_placed(half, "smile") is False and expressions.image(half, "smile") is None)
        check("描きかけの人物は描き直す", expressions.needs(half, wanted) is True)

        # 印の読み取りの端の形
        mark = expressions.MARK_KEY.encode("latin-1") + b"\0" + expressions.MARK_VALUE.encode("latin-1")
        head = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0" * 13)
        late = os.path.join(base, "late.png")
        write(late, head + chunk(b"IDAT", b"x" * 9000) + chunk(b"tEXt", mark) + chunk(b"IEND", b""))
        check("絵の中身の後ろに在る印も読む", expressions.generated(late) is True)
        after = os.path.join(base, "after.png")
        write(after, head + chunk(b"IDAT", b"x") + chunk(b"IEND", b"") + chunk(b"tEXt", mark))
        cut = os.path.join(base, "cut.png")
        write(cut, head + (10 ** 9).to_bytes(4, "big") + b"IDAT" + b"x")
        other = os.path.join(base, "other.png")
        write(other, head + chunk(b"iTXt", mark) + chunk(b"zTXt", mark) + chunk(b"IEND", b""))
        check("終わりの塊の後ろ・途中で切れた png・ほかの種類の塊は印なし",
              not expressions.generated(after) and not expressions.generated(cut)
              and not expressions.generated(other))

        def legacy_person(name):
            """印を書く前の版が描き揃えた人物（印なしの4枚と marked の無い source.json）。"""
            where = os.path.join(base, "characters", name)
            write(os.path.join(where, expressions.SOURCE), name.encode())
            for e in expressions.VARIANTS:
                write(expressions.variant_path(where, e), png(e.encode()))
            write_json(os.path.join(expressions.folder_of(where), expressions.SEAL),
                       {"source": expressions.SOURCE, "sha1": expressions.stamp(where),
                        "expressions": list(expressions.VARIANTS), "complete": True})
            return where

        real_remove = os.remove
        locked = set()

        def remove(path):
            if os.path.normcase(os.path.abspath(path)) in locked:
                raise PermissionError(13, "in use", path)
            return real_remove(path)

        def lock(path):
            locked.add(os.path.normcase(os.path.abspath(path)))

        os.remove = remove
        try:
            # 前の版の差分を clear が1枚消し損ねる（ほかのプログラムが開いている）
            who = legacy_person("frank")
            keep = expressions.variant_path(who, "smile")
            write(os.path.join(who, expressions.SOURCE), b"frank redrawn")
            lock(keep)
            expressions.clear(who)
            record = expressions._record(who)
            check("消し損ねた前の版の差分は legacy に載る",
                  os.path.isfile(keep) and record is not None and record.get("legacy") == ["smile"]
                  and record.get("expressions") == [], record)
            check("消し損ねた差分は自分で置いた絵にしない・見せない",
                  expressions.is_placed(who, "smile") is False and expressions.image(who, "smile") is None)
            check("消し損ねの印は元の絵の印を持たない（全部描き直す人物のまま）",
                  expressions.sealed(who) is None and expressions.complete(who) is False
                  and expressions.plan(who, wanted) is None and expressions.needs(who, wanted) is True)
            rest = [e for e in expressions.VARIANTS if e != "smile"]
            for e in rest:
                drawn(expressions.variant_path(who, e), e.encode())
            expressions.seal(who, expressions.stamp(who), names=rest, complete=False)
            record = expressions._record(who)
            check("seal は消せない差分を legacy に引き継ぎ、marked を書かない",
                  record.get("legacy") == ["smile"] and "marked" not in record
                  and record["expressions"] == rest, record)
            write(os.path.join(who, expressions.SOURCE), b"frank redrawn again")
            check("立ち絵を描き直しても、消し損ねた差分を見せない",
                  expressions.is_placed(who, "smile") is False and expressions.image(who, "smile") is None)
            got = expressions.plan(who, wanted, expressions.sealed(who))
            check("消し損ねた表情は描く対象に入る（自分で置いた絵として外さない）",
                  got is not None and got["draw"] == ["smile"] and got["keep"] == rest, got)
            locked.clear()
            expressions.seal(who, expressions.stamp(who), names=rest, complete=False)
            record = expressions._record(who)
            check("消せるようになった回の seal が片付けて marked を書く",
                  not os.path.isfile(keep) and "legacy" not in record and record.get("marked") is True, record)

            # 顔が見つからない回（clear の後、差分の無い印）
            who = legacy_person("gina")
            keep = expressions.variant_path(who, "angry")
            write(os.path.join(who, expressions.SOURCE), b"gina redrawn")
            lock(keep)
            expressions.clear(who)
            expressions.seal(who, expressions.stamp(who), names=[])
            record = expressions._record(who)
            check("差分の無い印も消し損ねを引き継ぐ",
                  record.get("legacy") == ["angry"] and "marked" not in record
                  and expressions.is_placed(who, "angry") is False and expressions.image(who, "angry") is None,
                  record)
            locked.clear()

            # 一覧から外れた表情を tidy が消し損ねる
            who = legacy_person("hugo")
            keep = expressions.variant_path(who, "sad")
            rest = [e for e in expressions.VARIANTS if e != "sad"]
            got = expressions.plan(who, [{"name": e, "tags": e} for e in rest])
            check("前の版の差分も、一覧から外れたら消す対象", got["remove"] == ["sad"] and got["keep"] == rest, got)
            lock(keep)
            expressions.tidy(who, got)
            expressions.seal(who, expressions.stamp(who), names=rest)
            record = expressions._record(who)
            check("tidy が消し損ねた差分も legacy に載り、自分で置いた絵にならない",
                  record.get("legacy") == ["sad"] and expressions.is_placed(who, "sad") is False, record)
            locked.clear()
        finally:
            os.remove = real_remove

        # source.json が在るのに読めない
        who = legacy_person("iris")
        write(os.path.join(who, expressions.SOURCE), b"iris redrawn")
        write(os.path.join(expressions.folder_of(who), expressions.SEAL), b"{broken")
        check("source.json が読めない間は、印の無い絵を自分で置いた絵にしない・見せない",
              expressions.placed(who) == [] and expressions.image(who, "smile") is None
              and expressions.needs(who, wanted) is True)

        # names を省いた seal は、自分で置いた絵も載せる（描く側は names を渡す）
        who = os.path.join(base, "characters", "jane")
        write(os.path.join(who, expressions.SOURCE), b"jane")
        write(expressions.variant_path(who, "smile"), png(b"mine"))
        expressions.seal(who, expressions.stamp(who))
        check("names を省いた seal に載った絵は描く側のものになる",
              expressions._record(who)["expressions"] == ["smile"] and expressions.is_placed(who, "smile") is False)

        # 前の版の差分での名前の変更・タグの変更
        who = legacy_person("kate")
        record = dict(expressions._record(who), expressions=list(expressions.VARIANTS) + ["pout"],
                      tags=dict((e, e) for e in list(expressions.VARIANTS) + ["pout"]), ids={"pout": "x1"})
        write(expressions.variant_path(who, "pout"), png(b"pout"))
        write_json(os.path.join(expressions.folder_of(who), expressions.SEAL), record)
        rows = [{"name": e, "tags": e} for e in expressions.VARIANTS]
        rows[0] = dict(rows[0], tags="changed")
        got = expressions.plan(who, rows + [{"name": "shy", "tags": "pout", "id": "x1"}])
        check("前の版の差分でも、名前の変更とタグの変更を見分ける",
              got["rename"] == [("pout", "shy")] and got["draw"] == [expressions.VARIANTS[0]]
              and got["stale"] == {expressions.VARIANTS[0]: expressions.VARIANTS[0]} and not got["remove"], got)
        write(expressions.variant_path(who, "shy"), png(b"my shy"))
        got = expressions.plan(who, rows + [{"name": "shy", "tags": "pout", "id": "x1"}])
        check("名前の変更の行き先に自分で置いた絵が在れば、変えずに前の名前を消す",
              not got["rename"] and got["remove"] == ["pout"], got)
    finally:
        shutil.rmtree(base, ignore_errors=True)
        expressions.reset()


def main():
    expressions.reset()
    print("宣言")
    check("表情の一覧はふだんの顔が先頭で、差分はその後の4つ",
          expressions.NAMES[0] == expressions.NEUTRAL == "neutral"
          and expressions.VARIANTS == ("smile", "angry", "sad", "surprised"))
    check("誰も宣言しなければ描かない", expressions.wanted() is False)
    first, second = Ctx(), Ctx()
    expressions.want("347", first)
    check("宣言すれば描く", expressions.wanted() is True and expressions.wanters() == ["347"])
    expressions.want("347", second)
    first.old = True
    check("同じ持ち主の宣言は差し替える（前の ctx が用済みでも数える）", expressions.wanted() is True)
    second.old = True
    check("用済みの ctx の宣言は数えない", expressions.wanted() is False)
    expressions.want("347", Ctx())
    expressions.withdraw("347")
    check("withdraw で下げる", expressions.wanted() is False)
    check("表情の名前の見分け", expressions.is_name("smile") and not expressions.is_name("happy")
          and not expressions.is_name(None))

    print("置き場")
    base = tempfile.mkdtemp(prefix="expressions_test_")
    try:
        folder = expressions.character_dir("世界", "アリス", base)
        check("立ち絵のフォルダは worlds\\<世界>\\characters\\<名前>",
              folder == os.path.join(base, "worlds", "世界", "characters", "アリス"), folder)
        check("世界か名前が空なら None",
              expressions.character_dir("", "アリス", base) is None
              and expressions.character_dir("世界", None, base) is None)
        check("差分は expressions\\<表情>.png",
              expressions.variant_path(folder, "smile") == os.path.join(folder, "expressions", "smile.png"))

        print("印")
        check("元の絵が無ければ印も無い", expressions.stamp(folder) is None)
        source = os.path.join(folder, expressions.SOURCE)
        write(source, b"first portrait")
        stamp = expressions.stamp(folder)
        check("印は元の絵の中身の SHA-1", isinstance(stamp, str) and len(stamp) == 40, stamp)
        for name in expressions.VARIANTS:
            drawn(expressions.variant_path(folder, name), name.encode())
        check("印を書くまでは差分を返さない（描いている途中）", expressions.image(folder, "smile") is None)
        check("印を書ける", expressions.seal(folder, stamp) is True and expressions.sealed(folder) == stamp)
        check("印の合う差分を返す", expressions.image(folder, "smile") == expressions.variant_path(folder, "smile"))
        check("ふだんの顔と一覧に無い表情は None（ゲームの立ち絵）",
              expressions.image(folder, "neutral") is None and expressions.image(folder, "happy") is None)
        os.remove(expressions.variant_path(folder, "sad"))
        check("ファイルの無い表情は None", expressions.image(folder, "sad") is None)
        time.sleep(0.01)
        write(source, b"redrawn portrait")
        check("元の絵が描き直されたら、前の差分は返さない", expressions.image(folder, "smile") is None)
        check("印の無いフォルダには印を書かない", expressions.seal(folder, None) is False)
        expressions.clear(folder)
        now = expressions.stamp(folder)
        check("差分の無い印も書ける（顔が見つからない人物。描く側が同じ元の絵に描き直しを繰り返さない）",
              expressions.seal(folder, now) is True and expressions.sealed(folder) == now
              and expressions.image(folder, "smile") is None)
        drawn(expressions.variant_path(folder, "smile"), b"left by an older job")
        check("印に載っていない表情の差分は、置き場に在っても返さない（前の立ち絵の仕事が後から書いた差分）",
              expressions.image(folder, "smile") is None)
        expressions.seal(folder, now, names=["smile"], complete=False)
        check("描き揃わなかった印は complete が偽で、載せた表情は返す",
              not expressions.complete(folder) and expressions.image(folder, "smile") is not None)
        loads = []
        real_load = expressions.json.load
        expressions.json.load = lambda fh: loads.append(1) or real_load(fh)
        try:
            for _ in range(5):
                expressions.image(folder, "smile")
            check("印が変わらない間は source.json を読み直さない", len(loads) <= 1, loads)
            drawn(expressions.variant_path(folder, "angry"), b"angry")
            expressions.seal(folder, now, names=["angry"], complete=False)     # 同じ大きさの書き直し
            check("印を書き直したら読み直す（同じ大きさでも）",
                  expressions.image(folder, "smile") is None
                  and expressions.image(folder, "angry") is not None, loads)
        finally:
            expressions.json.load = real_load
        os.remove(expressions.variant_path(folder, "angry"))
        expressions.seal(folder, now, names=[])
        check("印を書いた後に一時ファイルを残さない",
              sorted(os.listdir(expressions.folder_of(folder))) == sorted([expressions.SEAL, "smile.png"]),
              os.listdir(expressions.folder_of(folder)))

        print("消す")
        other = os.path.join(expressions.folder_of(folder), "note.txt")
        write(other, b"keep")
        expressions.clear(folder)
        left = sorted(os.listdir(expressions.folder_of(folder)))
        check("表情の一覧のファイルと印だけ消し、ほかの物は残す", left == ["note.txt"], left)
        expressions.clear(os.path.join(base, "nowhere"))
        check("無いフォルダを消しても投げない", True)

        print("選ばせる・見せる")
        check("LLM の返した表情は空白と大文字を均し、一覧に無い・読めない値はふだんの顔",
              [expressions.name_of(v) for v in (" SAD ", "happy", None, 3)] == ["sad", "neutral", "neutral", "neutral"])
        check("表情の説明は5つの表情を名指しする", all(name in expressions.GUIDE for name in expressions.NAMES))

        class Character(object):
            def __init__(self, src):
                self.image_src = src
        portrait = os.path.join(folder, "reduced_color_image.png")
        check("立ち絵のパスは image_src の fullbody か文字列。無ければ None",
              expressions.portrait_path(Character({"fullbody": portrait})) == portrait
              and expressions.portrait_path(Character(portrait)) == portrait
              and expressions.portrait_path(Character({"fullbody": " "})) is None
              and expressions.portrait_path(None) is None)

        class Widget(object):
            def __init__(self, source):
                self.source = source
                self.reloads = 0

            def reload(self):
                self.reloads += 1
        write(portrait, b"portrait")
        stamp = expressions.stamp(folder)
        for e in expressions.VARIANTS:
            drawn(expressions.variant_path(folder, e), e.encode())
        expressions.seal(folder, stamp)
        widget = Widget(portrait)
        got = expressions.show(widget, folder, "smile", portrait)
        check("部品の絵を表情の差分に替える（初めて見せる絵は読み直さない）",
              got == widget.source == expressions.variant_path(folder, "smile") and widget.reloads == 0,
              (got, widget.source, widget.reloads))
        check("同じ絵のままなら何もしない", expressions.show(widget, folder, "smile", portrait) is None
              and widget.reloads == 0)
        expressions.show(widget, folder, "neutral", portrait)
        check("ふだんの顔ならゲームの立ち絵に戻す", widget.source == portrait, widget.source)
        time.sleep(0.01)
        drawn(expressions.variant_path(folder, "smile"), b"smile redrawn")
        os.utime(expressions.variant_path(folder, "smile"), ns=(time.time_ns(), time.time_ns() + 10 ** 9))
        expressions.show(widget, folder, "smile", portrait)
        check("前に見せた後に描き直された差分は、キャッシュを捨てて読み直す",
              widget.source == expressions.variant_path(folder, "smile") and widget.reloads == 1, widget.reloads)
        # 同じ差分を出す部品が2つ。描き直しの後、1つ目が読み直しても2つ目も読み直す
        left, right = Widget(portrait), Widget(portrait)
        expressions.show(left, folder, "angry", portrait)
        expressions.show(right, folder, "angry", portrait)
        drawn(expressions.variant_path(folder, "angry"), b"angry redrawn")
        os.utime(expressions.variant_path(folder, "angry"), ns=(time.time_ns(), time.time_ns() + 2 * 10 ** 9))
        expressions.show(left, folder, "angry", portrait)
        expressions.show(right, folder, "angry", portrait)
        check("同じ差分を出す2つ目の部品も、描き直しの後に読み直す",
              left.reloads == 1 and right.reloads == 1, (left.reloads, right.reloads))
        # 部品を持ち続けない（持つと、読み直した後も前の画面が丸ごと残る）
        gone = weakref.ref(left)
        del left
        gc.collect()
        check("使い終わった部品を持ち続けない", gone() is None)
        # 消えた部品の id が別の部品に使い回されても、前の部品の記録で判断しない
        fresh = Widget(expressions.variant_path(folder, "angry"))
        expressions._store()["widget_refs"][id(fresh)] = (gone, expressions._norm(fresh.source), 1)
        check("id を使い回した部品は読み直さない",
              expressions.show(fresh, folder, "angry", portrait) is None and fresh.reloads == 0, fresh.reloads)

        class NoRef(object):
            """弱い参照を作れない部品（Kivy の `WeakProxy` にあたる）。"""
            __slots__ = ("source",)
        proxy = NoRef()
        proxy.source = portrait
        other = NoRef()
        other.source = portrait
        reloaded = []
        reload_image, expressions.ui.reload_image = expressions.ui.reload_image, reloaded.append
        check("弱い参照を作れない部品でも絵を替える",
              [expressions.show(one, folder, "angry", portrait) == one.source for one in (proxy, other)] == [True, True]
              and not reloaded)
        drawn(expressions.variant_path(folder, "angry"), b"angry again")
        os.utime(expressions.variant_path(folder, "angry"), ns=(time.time_ns(), time.time_ns() + 4 * 10 ** 9))
        for one in (proxy, other):
            expressions.show(one, folder, "angry", portrait)
        expressions.ui.reload_image = reload_image
        check("弱い参照を作れない部品も、2つとも描き直しの後に読み直す", reloaded == [proxy, other], len(reloaded))
        other_widget = Widget(os.path.join(base, "w", "characters", "someone", "reduced_color_image.png"))
        check("部品がほかの人物の絵を出しているときは触らない",
              expressions.show(other_widget, folder, "smile", portrait) is None
              and other_widget.source.endswith(os.path.join("someone", "reduced_color_image.png")))

        print("一覧の登録")
        check("登録が無ければ基本表情の5つ", expressions.names() == expressions.NAMES
              and expressions.guide() == expressions.GUIDE)
        check("説明の言語: 表に無い言語は英語（MOD の表の落とし先と同じ）、日本語は日本語",
              expressions.guide("ru") == expressions.guide("en") and expressions.guide("zh-Hant") == expressions.guide("en")
              and expressions.guide("ja") == expressions.GUIDE
              and "smile=smiling, in a good mood" in expressions.guide("en"), expressions.guide("ru"))
        owner = Ctx()
        rows = [{"name": "smile"}, {"name": "shy", "meaning": "照れる\n恥ずかしがる"}, {"name": "shy"},
                {"name": "Bad Name"}, {"name": "neutral"}, "x"]
        expressions.define("343", owner, lambda: rows)
        check("登録した一覧（ふだんの顔が先頭。重なり・使えない名前は飛ばし、基本表情の意味は窓口のもの）",
              expressions.entries() == [("neutral", "普段の顔"), ("smile", "笑う・機嫌がよい"),
                                        ("shy", "照れる 恥ずかしがる")], expressions.entries())
        check("説明・名前の見分け・値の直し方は今の一覧に従う（外した基本表情は選ばせない）",
              "shy=照れる 恥ずかしがる" in expressions.guide() and "angry" not in expressions.guide()
              and expressions.name_of(" SHY ") == "shy" and expressions.name_of("angry") == "neutral"
              and expressions.variants() == ("smile", "shy"), expressions.guide())
        rows.append({"name": "pout", "meaning": "むくれる"})
        check("一覧は使うたびに読む（設定を変えれば次の会話から効く）", "pout" in expressions.names())
        expressions.define("343", owner, lambda: 1 / 0)
        check("読み出しに失敗したら基本表情の5つ", expressions.names() == expressions.NAMES)
        expressions.define("343", owner, lambda: rows)
        owner.old = True
        check("用済みの ctx の登録は使わない", expressions.names() == expressions.NAMES)
        expressions.define("343", Ctx(), lambda: rows)
        expressions.undefine("343")
        check("undefine で下げる", expressions.names() == expressions.NAMES)
        check("追加の表情の名前の形", expressions.is_valid_name("shy_2") and not expressions.is_valid_name("smile")
              and not expressions.is_valid_name("2shy") and not expressions.is_valid_name("Shy")
              and not expressions.is_valid_name("a" * 33))

        print("描き直しの判定")
        person = expressions.character_dir("世界", "ボブ", base)
        write(os.path.join(person, expressions.SOURCE), b"bob portrait")
        now = expressions.stamp(person)
        tags = {"smile": "s1", "angry": "a1", "shy": "blush"}
        wanted = [{"name": "smile", "tags": "s1"}, {"name": "angry", "tags": "a1"},
                  {"name": "shy", "tags": "blush", "id": "x1"}]
        check("印が無ければ None（全部描く）", expressions.plan(person, wanted) is None
              and expressions.needs(person, wanted))
        for e in ("smile", "angry", "shy"):
            drawn(expressions.variant_path(person, e), e.encode())
        expressions.seal(person, now, names=["smile", "angry", "shy"], tags=tags, ids={"shy": "x1"})
        got = expressions.plan(person, wanted)
        check("描き揃っていれば何もしない",
              got == {"keep": ["smile", "angry", "shy"], "draw": [], "rename": [], "remove": [], "stale": {}}
              and not expressions.needs(person, wanted), got)
        got = expressions.plan(person, [dict(wanted[0], tags="s2")] + wanted[1:]
                               + [{"name": "pout", "tags": "pout", "id": "x2"}])
        check("タグの変わった表情と足した表情を描く（変わった表情は前のタグを返す）",
              got["draw"] == ["smile", "pout"] and got["stale"] == {"smile": "s1"}
              and got["keep"] == ["angry", "shy"], got)
        got = expressions.plan(person, wanted[:2] + [{"name": "blushing", "tags": "blush", "id": "x1"}])
        check("id が同じで名前だけ変わった表情はファイル名を変える", got["rename"] == [("shy", "blushing")]
              and got["draw"] == [] and got["remove"] == [], got)
        got = expressions.plan(person, wanted[:2] + [{"name": "blushing", "tags": "red face", "id": "x1"}])
        check("名前とタグが両方変わったら描く（前の名前は消す）", got["rename"] == [] and got["draw"] == ["blushing"]
              and got["remove"] == ["shy"], got)
        got = expressions.plan(person, wanted[:1])
        check("一覧から外した表情は消す", got["remove"] == ["angry", "shy"] and got["draw"] == [], got)
        moved = expressions.tidy(person, expressions.plan(
            person, wanted[:1] + [{"name": "blushing", "tags": "blush", "id": "x1"}]))
        check("tidy は名前を変え、外した表情を消す", moved == ["blushing"]
              and os.path.isfile(expressions.variant_path(person, "blushing"))
              and not os.path.isfile(expressions.variant_path(person, "shy"))
              and not os.path.isfile(expressions.variant_path(person, "angry")))
        expressions.seal(person, now, names=["smile"])                 # 前の版の印（タグが無い）
        got = expressions.plan(person, [{"name": "smile", "tags": "anything"}, {"name": "sad", "tags": "x"}])
        check("タグの無い印は今のタグで描いたものとみなし、足りない表情だけ描く",
              got["keep"] == ["smile"] and got["draw"] == ["sad"], got)
        expressions.seal(person, now, names=[])
        check("顔が見つからなかった印には何もしない",
              expressions.plan(person, wanted) == {"keep": [], "draw": [], "rename": [], "remove": [], "stale": {}})
        drawn(expressions.variant_path(person, "pout"), b"pout")
        expressions.seal(person, now, names=["pout"])
        expressions.clear(person)
        check("clear は印に載った追加の表情も消す（一覧にも印にも無いファイルは残す）",
              not os.path.isfile(expressions.variant_path(person, "pout"))
              and os.path.isfile(expressions.variant_path(person, "blushing")))
    finally:
        shutil.rmtree(base, ignore_errors=True)
        expressions.reset()

    placed_checks()
    print()
    if failures:
        print("FAILED: {}".format(", ".join(failures)))
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
