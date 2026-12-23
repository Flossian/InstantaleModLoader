# -*- coding: utf-8 -*-
"""検査（`test_*.py`）が共有する補助。MOD の置き場を探す関数と、`apply(ctx)` に渡す `ctx` の代わり。

    from modkit import BaseCtx, find_entry, find_mod

    MOD_DIR, MOD_PATH = find_mod("_craft_overhaul")

    class FakeCtx(BaseCtx):
        def log_exc(self, msg):                 # その検査だけ違う所を上書きする
            raise AssertionError(msg)

検査は1本ずつ `python tools/tests/test_xxx.py` で走るので、このフォルダは `import` の探し先に入っている。
これ自体は検査ではない（`test_*.py` の一括の実行には入らない）。
"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir))
MODS_DIR = os.path.join(ROOT, "runtime", "mods")


# ---------------------------------------------------------------- MOD の置き場
def mod_folder(suffix):
    """名前が `suffix` で終わる同梱 MOD のフォルダ。番号は変わるので名前で探す。1つに決まらなければ終了する。"""
    matches = sorted(name for name in os.listdir(MODS_DIR)
                     if name.endswith(suffix)
                     and os.path.isfile(os.path.join(MODS_DIR, name, "mod.json")))
    if len(matches) != 1:
        raise SystemExit("*{} が {} で1つに決まらない: {}".format(suffix, MODS_DIR, matches))
    return os.path.join(MODS_DIR, matches[0])


def find_mod(suffix):
    """`(フォルダ, 入口のファイル)`。入口は `mod.json` の `entry`。"""
    folder = mod_folder(suffix)
    with io.open(os.path.join(folder, "mod.json"), encoding="utf-8") as fh:
        return folder, os.path.join(folder, json.load(fh)["entry"])


def find_entry(suffix):
    """入口のファイルだけ。"""
    return find_mod(suffix)[1]


# ---------------------------------------------------------------- ctx の代わり
class BaseCtx(object):
    """`apply(ctx)` に渡す `ctx` の代わり。フックは当てずに覚え、記録と読み書きは本物の `ModContext` を通す。

    | 属性 | 中身 |
    |---|---|
    | `hooks` | `{対象: フックの関数}`。同じ対象を2回包んだら後のもの |
    | `errors` | `log_exc` に渡された文 |
    | `logs` | `log` に渡された `(level, 文)` |

    3つは `__init__` の前に作るので、検査の側の `__init__` から親を呼ばなくてよい。
    ログと読み書きを自前で書かないのは、検査だけが別のログ処理を通ったり、壊れない書き方を通らなくなったりするのを避けるため。
    `generation`・`state_dir`・`mod_dir`・`resolve`・`on_ready` は持たせていない。有無や値で動きが分かれるので、
    要る検査が自分で決める。
    """
    _mod = None
    mod_name = None

    def __new__(cls, *_args, **_kwargs):
        self = object.__new__(cls)
        for name, empty in (("hooks", dict), ("errors", list), ("logs", list)):
            if not hasattr(cls, name):          # 検査がクラスの側に持たせていれば（全部の実体で共有）そのまま使う
                setattr(self, name, empty())
        return self

    def __init__(self, out_dir=None, state_dir=None):
        if out_dir is not None:
            self.out_dir = out_dir
        if state_dir is not None:
            self.state_dir = state_dir

    # ---- フック
    def wrap(self, target, required=True, safe=False, alias_scan=True):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator

    def superseded(self):
        return False

    # ---- 記録
    def log(self, msg, level="INFO"):
        self.logs.append((level, msg))

    def log_exc(self, msg):
        self.errors.append(msg)

    def logger(self, name, **kw):
        return _loader().ModContext.logger(self, name, **kw)

    def jsonl(self, name, **kw):
        return _loader().ModContext.jsonl(self, name, **kw)

    def warner(self, tag):
        return _loader().ModContext.warner(self, tag)

    def once(self, write, *args, **kw):
        return _loader().ModContext.once(self, write, *args, **kw)

    # ---- ファイル
    def out_path(self, *parts):
        return _under(self.out_dir, parts)

    def state_path(self, *parts):
        return _under(self.state_dir, parts)

    def read_json(self, path, default=None):
        return _loader().read_json(path, default, report=self.log_exc)

    def write_json(self, path, data, *, indent=1):
        return _loader().write_json(path, data, indent=indent, report=self.log_exc)

    def write_text(self, path, text):
        return _loader().write_text(path, text, report=self.log_exc)


def _loader():
    # 検査がローダを読み込んだ後に引く（読む前に環境を整える検査がある）
    import instantale_modloader
    return instantale_modloader


def _under(root, parts):
    path = os.path.join(root, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path
