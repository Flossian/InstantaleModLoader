# -*- coding: utf-8 -*-
r"""人物の絵を、場面ごとの服装の絵に替える連携 API（TECH.md §3.3.46）。

服装を決める MOD（`413_`）が「この人物は今どの服装か」を答える関数を登録し、
絵を見せる側（`expressions.show` と、ゲームが絵を載せる入口を包む MOD）がここを通して絵のパスを引く。
MOD どうしは import しない（TECH.md §3.2.3）ので、服装の答えと絵の置き場の決まりをここに置く。

    決める側（apply() の中）   outfits.offer(owner, ctx, fn)     fn(app, 人物のフォルダ) -> 服装の名前か None
    見せる側                   outfits.current(folder)           今の服装の名前。ふだんの服なら None
                               outfits.resolve(path)             ゲームの絵のパスを、今の服装の絵のパスに直す
                               outfits.dress(widget)             部品の絵を今の服装のものに替える（メインスレッド）
                               outfits.route(folder, base)       表情を探すフォルダとふだんの顔（`expressions.show` が使う）
                               outfits.variant(folder, 表情)     服装のフォルダの表情の絵。無ければ None
                               outfits.shows(path, folder)       部品の絵が、その人物の服装の立ち絵か表情か

置き場は立ち絵のフォルダ（`worlds\<世界>\characters\<名前>\`）の下の、服装の名前のフォルダ。

    <服装>\reduced_color_image.png    立ち絵
    <服装>\face_image.png             顔の絵（仲間欄）
    <服装>\expressions\<表情>.png     表情（`expressions` の置き場と同じ形。在れば出す。印も `source.json` も見ない）

絵は遊ぶ側が置く。ローダも MOD も描かない。
在るファイルだけ替える（顔の絵が無ければ顔はふだんのまま。立ち絵が無ければ立ち絵と表情はふだんのまま）。
服装の表情が無い表情は、その服装の立ち絵を見せる（ふだんの服の表情を混ぜない）。

登録は持ち主ごとに1つ（同じ持ち主の登録は差し替える）。持ち主の名前の順に聞いて、最初に答えた服装を使う。
登録した ctx が用済みになった登録は数えない（`alive`）。登録が1つも無ければ、どの関数も何も替えない。
置き場は `sys` の属性（`_instantale_outfits`）。注入し直しをまたいで残る。
"""
import os
import re

from . import alive
from . import state

#: 服装の名前に使える形（フォルダ名になる）。
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,31}$")

#: 服装のフォルダの立ち絵と顔の絵のファイル名（ゲームの人物のフォルダと同じ名前）。
FULLBODY = "reduced_color_image.png"
FACE = "face_image.png"

#: ゲームが立ち絵として載せるファイル名（ふだんの服へ戻すときに探す順）。
FULLBODY_NAMES = (FULLBODY, "generated_image.png")

#: 表情の置き場のフォルダ名（`expressions.FOLDER` と同じ。服装の名前には使えない）。
EXPRESSIONS = "expressions"

#: 人物のフォルダの親のフォルダ名と、世界のフォルダの親のフォルダ名。
CHARACTERS = "characters"
WORLDS = "worlds"

STORE_ATTR = "_instantale_outfits"


def _store():
    store = state.process_store(STORE_ATTR, {"offers": {}})
    store.setdefault("failed", set())       # 例外を記録した持ち主（同じ失敗を呼ぶたびに書かない）
    return store


def _norm(path):
    return os.path.normcase(os.path.normpath(str(path)))


def is_valid_name(name):
    """服装の名前に使えるか。"""
    return isinstance(name, str) and bool(NAME_PATTERN.match(name)) and name != EXPRESSIONS


# ---- 登録 ------------------------------------------------------------------

def offer(owner, ctx, fn):
    """`owner` が服装を答える関数を登録する。`fn(app, 人物のフォルダ)` は服装の名前か None を返す。"""
    store = _store()
    store["offers"][str(owner)] = (ctx, fn)
    store["failed"].discard(str(owner))


def withdraw(owner):
    """登録を下げる。"""
    _store()["offers"].pop(str(owner), None)


def owners():
    """いま数えている登録の持ち主。"""
    return sorted(owner for owner, (ctx, _fn) in _store()["offers"].items() if alive(ctx))


def reset():
    """登録を全部捨てる（検査用）。"""
    store = _store()
    store["offers"].clear()
    store["failed"].clear()


def _app():
    from . import ui
    return ui.find_app()


def current(character_folder, app=None):
    """その人物の今の服装の名前。ふだんの服・登録が無い・服装のフォルダが無いなら None。"""
    if not character_folder:
        return None
    store = _store()
    offers = store["offers"]
    if not offers:
        return None
    for owner in sorted(offers):
        ctx, fn = offers[owner]
        if not alive(ctx):
            continue
        if app is None:
            app = _app()
        try:
            name = fn(app, character_folder)
        except Exception:
            # 絵を載せるたびに呼ばれるので、持ち主ごとに1回だけ書く
            log_exc = getattr(ctx, "log_exc", None)
            if owner not in store["failed"] and callable(log_exc):
                store["failed"].add(owner)
                log_exc("outfits: the offer of {} failed (logged once)".format(owner))
            continue
        if is_valid_name(name) and os.path.isdir(os.path.join(character_folder, name)):
            return name
    return None


# ---- パス ------------------------------------------------------------------

def parse(path):
    """人物の絵のパスを `(人物のフォルダ, 服装か None, 表情か None, ファイル名)` に分ける。人物の絵でなければ None。

    読める形は、人物のフォルダの直下・その表情の置き場・服装のフォルダの直下・その表情の置き場。
    人物のフォルダは `worlds/<世界>/characters/<名前>`（`characters` という名前の世界や人物を読み違えない）。
    服装の名前は小文字に直して返す。
    """
    if not isinstance(path, str) or not path:
        return None
    path = os.path.normpath(path)
    filename = os.path.basename(path)
    parent = os.path.dirname(path)
    chain = []
    # 人物のフォルダまで、深くても2段（服装・表情の置き場）しか遡らない
    for _ in range(3):
        upper = os.path.dirname(parent)
        if os.path.basename(upper).lower() == CHARACTERS \
                and os.path.basename(os.path.dirname(os.path.dirname(upper))).lower() == WORLDS:
            break
        chain.insert(0, os.path.basename(parent))
        upper = os.path.dirname(parent)
        if upper == parent:
            return None
        parent = upper
    else:
        return None
    if not os.path.basename(parent):
        return None
    outfit, expression = None, None
    if chain and chain[-1].lower() == EXPRESSIONS:
        chain = chain[:-1]
        stem, ext = os.path.splitext(filename)
        if ext.lower() != ".png":
            return None
        expression = stem
    if chain:
        if len(chain) != 1 or not is_valid_name(chain[0].lower()):
            return None
        outfit = chain[0].lower()
    return parent, outfit, expression, filename


def owns(path, character_folder):
    """絵のパスが、その人物のフォルダ（服装と表情の置き場を含む）のものか。"""
    got = parse(path)
    return got is not None and bool(character_folder) and _norm(got[0]) == _norm(character_folder)


def shows(path, character_folder):
    """絵のパスが、その人物の服装の立ち絵か表情か（`expressions.show` が、服装の絵を出している部品を見分ける）。"""
    got = parse(path)
    if got is None or got[1] is None or not character_folder or _norm(got[0]) != _norm(character_folder):
        return False
    return got[2] is not None or got[3].lower() in FULLBODY_NAMES


def variant(outfit_folder, expression):
    """服装のフォルダの表情の絵のパス。ふだんの顔・一覧に無い名前・ファイルが無いなら None。

    `expressions.image` と違い、印も `source.json` も見ない。服装のフォルダの絵は置いた人が決めたもので、
    描く側に描かせた表情をフォルダごと移した絵も出す。
    """
    from . import expressions
    if not outfit_folder or not expressions.is_name(expression) or expression == expressions.NEUTRAL:
        return None
    path = os.path.join(outfit_folder, EXPRESSIONS, expression + ".png")
    return path if os.path.isfile(path) else None


def _casual_base(root):
    for name in FULLBODY_NAMES:
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return None


def resolve(path, app=None):
    """ゲームの人物の絵のパスを、今の服装で見せる絵のパスに直す。人物の絵でなければ None。

    - 立ち絵と顔の絵は、服装のフォルダに同じ役のファイルが在ればそれ、無ければふだんの服の絵
    - 表情は、服装の立ち絵が在れば、服装の同じ表情（無ければ服装の立ち絵）。
      服装を脱いだときは、ふだんの服の同じ表情（`expressions.image`。無ければふだんの立ち絵）
    - 替える先が無いとき・もう合っているときは、渡されたパスをそのまま返す
    """
    got = parse(path)
    if got is None:
        return None
    root, shown, expression, filename = got
    if not _store()["offers"]:
        return path
    outfit = current(root, app)
    if outfit is not None and not os.path.isfile(os.path.join(root, outfit, FULLBODY)):
        dressed = None
    else:
        dressed = outfit
    if expression is not None:
        if dressed is not None:
            return variant(os.path.join(root, dressed), expression) or os.path.join(root, dressed, FULLBODY)
        if shown is None:
            return path
        from . import expressions
        return expressions.image(root, expression) or _casual_base(root) or path
    if filename.lower() in FULLBODY_NAMES:
        if dressed is not None:
            return os.path.join(root, dressed, FULLBODY)
        if shown is None:
            return path
        return _casual_base(root) or path
    if outfit is not None:
        want = os.path.join(root, outfit, filename)
        if os.path.isfile(want):
            return want
    if shown is None:
        return path
    want = os.path.join(root, filename)
    return want if os.path.isfile(want) else path


def dress(widget, app=None):
    """部品の絵を今の服装のものに替える。メインスレッドで呼ぶ。

    合っている絵でも、前に見せたときから書き直されていたら読み直す（`expressions.put`）。
    ふだんの服の絵を出している部品でも同じ（登録が在る間）。
    替えた・読み直した絵のパスを返す。何もしなければ None。
    """
    if widget is None or not _store()["offers"]:
        return None
    try:
        want = resolve(getattr(widget, "source", None), app)
        if not want:
            return None
        from . import expressions
        return expressions.put(widget, want)
    except Exception:
        store = _store()
        if "dress" not in store["failed"]:
            store["failed"].add("dress")
            from . import log_exc
            log_exc("outfits: dress failed (logged once)")
        return None


def route(character_folder, base, app=None):
    """表情を探すフォルダとふだんの顔の絵。服装の立ち絵が在ればその服装のもの、無ければ渡されたまま。"""
    if not character_folder or not _store()["offers"]:
        return character_folder, base
    outfit = current(character_folder, app)
    if outfit is None:
        return character_folder, base
    folder = os.path.join(character_folder, outfit)
    fullbody = os.path.join(folder, FULLBODY)
    if not os.path.isfile(fullbody):
        return character_folder, base
    return folder, fullbody
