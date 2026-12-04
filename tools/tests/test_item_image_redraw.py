# -*- coding: utf-8 -*-
"""128_item_image_variety の描き直し・候補の幅の上限・色と材質の補正をゲーム抜きで通す。

    python tools/tests/test_item_image_redraw.py

- 同梱の描き直し: `images/redraw/<品種>/<鍵>.png` の鍵と `data/redraw/<品種>.json` の鍵が同じで、埋め込みは 384 次元。
  `data/tags.json` の語の組は本体の `parse_tags` で読め、`tags_text` に戻すと同じ文字列
- 素の絵のパスの読み方（区切りが / でも \\ でも。写し `xs.<元の部位>.<鍵>` は元の部位へ）と語の組の決まり
- 偽のゲームと偽の 128 のフォルダで選定の関数を呼び、
  描き直しのある素の絵は描き直しの埋め込みで選ばれること・切れば素の埋め込みに戻ること・
  候補の幅の上限（SIM_GAP）で外れた絵が使われないこと・色が食い違う絵が下がること・
  対応表の前の絵は今の候補に入っていれば使い続け、外れていれば選び直すこと
- 品の絵を描く所で、描き直しのある素の絵だけ描く部品に渡すパスを替え、品の image_src（セーブに残る値）は変えないこと

torch と numpy は使わない（CI に無い）。本体が使う演算だけ素の Python で真似る。
"""
import importlib.util
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_DIR = os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, "runtime"))
MOD_DIR = os.path.join(RUNTIME_DIR, "mods", "128_item_image_variety")
if RUNTIME_DIR not in sys.path:
    sys.path.insert(0, RUNTIME_DIR)

import instantale_modloader as ml  # noqa: E402
import instantale_modloader.llm as llm  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + name + ((" -- " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


# ---- 同梱の描き直し ---------------------------------------------------------------
redraw_images = os.path.join(MOD_DIR, "images", "redraw")
redraw_data = os.path.join(MOD_DIR, "data", "redraw")
pngs = {slot: {n[:-4] for n in os.listdir(os.path.join(redraw_images, slot)) if n.endswith(".png")}
        for slot in os.listdir(redraw_images)}
dicts = {n[:-5]: json.load(io.open(os.path.join(redraw_data, n), encoding="utf-8"))
         for n in os.listdir(redraw_data) if n.endswith(".json") and n != "captions.json"}
check("描き直しの絵がある", sum(len(v) for v in pngs.values()) > 0)
lost = sorted("{}/{}".format(s, k) for s, keys in pngs.items() for k in keys - set(dicts.get(s, {}).get("index", {})))
check("描き直しの絵はどれも埋め込みがある", not lost, lost[:5])
extra = sorted("{}/{}".format(s, k) for s, d in dicts.items() for k in set(d["index"]) - pngs.get(s, set()))
check("埋め込みの鍵はどれも絵がある", not extra, extra[:5])
dims = {len(v) for d in dicts.values() for v in d["vectors"]}
check("埋め込みは 384 次元", dims == {384}, dims)
check("番号は埋め込みの範囲内", all(0 <= i < len(d["vectors"]) for d in dicts.values() for i in d["index"].values()))

spec = importlib.util.spec_from_file_location("iiv_redraw_pure", os.path.join(MOD_DIR, "item_image_variety.py"))
pure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pure)
tags = json.load(io.open(os.path.join(MOD_DIR, "data", pure.TAGS_FILE), encoding="utf-8"))
check("語の組の表は own と redraw", set(tags) == {"own", "redraw"}, list(tags))
bad = [(g, s, k, t) for g, table in tags.items() for s, keys in table.items() for k, t in keys.items()
       if pure.tags_text(pure.parse_tags(t)) != t or not t]
check("語の組は読めて同じ文字列に戻る", not bad, bad[:3])

# ---- 素の絵のパスと語の組の決まり ---------------------------------------------------
check("パス", pure.stock_key("Assets/images/item_candidates_dark/accessory/46.png") == ("accessory", "46"))
check("パス（\\ 区切り）", pure.stock_key("Assets\\images\\item_candidates_dark\\potion\\3.png") == ("potion", "3"))
check("写しは元の部位", pure.stock_key("Assets/images/item_candidates_dark/potion/xs.medicine.12.png") == ("medicine", "12"))
check("素の絵でないパス", pure.stock_key("C:/x/y.png") is None and pure.stock_key(None) is None)
check("色と材質", pure.tags_of("A rusted iron dagger with a teal gem.") == (
    frozenset({"orange", "brown", "green", "blue"}), frozenset({"metal"})), pure.tags_of("A rusted iron dagger with a teal gem."))
check("日本語の文は空", pure.tags_of("青い小瓶") == (frozenset(), frozenset()))
blue, orange = pure.tags_of("a pale blue vial"), pure.tags_of("an orange glass vial")
check("色が食い違えば引く", pure.tag_penalty(blue, orange, 0.05) == -0.05)
check("片方に語が無ければ引かない", pure.tag_penalty(blue, pure.tags_of("a vial"), 0.05) == 0.0)
check("色と材質が両方違えば2回", pure.tag_penalty(pure.tags_of("a red wooden box"), pure.tags_of("a blue glass box"), 0.05) == -0.1)


# ---- torch の代わり（本体が使う演算だけ） ----------------------------------------
def f32(x):
    return struct.unpack("f", struct.pack("f", float(x)))[0]


def _map(a, fn):
    return [_map(v, fn) for v in a] if isinstance(a, list) else fn(a)


def _zip(a, b, fn):
    if isinstance(a, list):
        if not isinstance(b, list):
            return [_zip(x, b, fn) for x in a]
        if len(b) == 1:
            return [_zip(x, b[0], fn) for x in a]
        return [_zip(x, y, fn) for x, y in zip(a, b)]
    return fn(a, b)


def _dot(u, v):
    total = 0.0
    for x, y in zip(u, v):
        total = f32(total + f32(x * y))
    return total


class T:
    def __init__(self, a):
        self.a = _map(a, f32) if isinstance(a, list) else f32(a)

    dtype = "float32"

    def __matmul__(self, o):
        if isinstance(self.a[0], list):
            return T([_dot(row, o.a) for row in self.a])
        return T(_dot(self.a, o.a))

    def __add__(self, o):
        return T(_zip(self.a, o.a if isinstance(o, T) else o, lambda x, y: f32(x + y)))

    def __truediv__(self, o):
        return T(_zip(self.a, o.a if isinstance(o, T) else o, lambda x, y: f32(x / y)))

    def __getitem__(self, i):
        return T(self.a[i])

    def __float__(self):
        return float(self.a)

    def __int__(self):
        return int(self.a)

    def norm(self, dim=None, keepdim=False):
        if dim is None:
            return T(f32(_dot(self.a, self.a) ** 0.5))
        rows = [f32(_dot(row, row) ** 0.5) for row in self.a]
        return T([[r] for r in rows] if keepdim else rows)

    def clamp_min(self, v):
        return T(_map(self.a, lambda x: max(x, v)))

    def max(self, dim=0):
        i = max(range(len(self.a)), key=lambda k: (self.a[k], -k))
        return T(self.a[i]), T(i)

    def argsort(self, descending=False):
        order = sorted(range(len(self.a)), key=lambda k: -self.a[k] if descending else self.a[k])
        return types.SimpleNamespace(tolist=lambda: list(order))

    def detach(self):
        return self

    def reshape(self, *shape):
        return T(self.a)

    def to(self, dtype=None):
        return self


torch = types.ModuleType("torch")
torch.float32 = "float32"
torch.tensor = lambda data, dtype=None: T(data)
sys.modules["torch"] = torch

# ---- 偽のゲームと偽の 128 のフォルダ ------------------------------------------------
# 素の辞書: 1 は軸0、2 は軸1、3 は軸2。描き直しの辞書は 1 を軸3 に替える（描き直しの一文の埋め込みの代わり）
GAME = tempfile.mkdtemp()
FAKE_MOD = tempfile.mkdtemp()
os.makedirs(os.path.join(GAME, "Data", "item_embeddings"))
json.dump({"1": [1, 0, 0, 0, 0], "2": [0, 1, 0, 0, 0], "3": [0, 0, 1, 0, 0]},
          open(os.path.join(GAME, "Data", "item_embeddings", "tool.json"), "w"))
for key in ("1", "2", "3"):
    path = os.path.join(GAME, "Assets", "images", "item_candidates_dark", "tool", key + ".png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(b"stock")
for name in ("item_image_variety.py", "categories.json", "genres.json"):
    shutil.copy(os.path.join(MOD_DIR, name), FAKE_MOD)
os.makedirs(os.path.join(FAKE_MOD, "data", "redraw"))
json.dump({"index": {"1": 0}, "vectors": [[0, 0, 0, 1, 0]]}, open(os.path.join(FAKE_MOD, "data", "redraw", "tool.json"), "w"))
json.dump({"own": {"tool": {"2": "orange|glass"}}, "redraw": {"tool": {"1": "grey|metal"}}},
          open(os.path.join(FAKE_MOD, "data", "tags.json"), "w"))
REDRAWN = os.path.join(FAKE_MOD, "images", "redraw", "tool", "1.png")
os.makedirs(os.path.dirname(REDRAWN))
open(REDRAWN, "wb").write(b"redraw")
os.chdir(GAME)

QUERIES = {}
emb = types.ModuleType("Embedding.get_similar_id")
emb.text_to_embedding = lambda text: T(QUERIES[text])
emb.get_similar_embedding_id = lambda *a, **k: "orig"
sys.modules["Embedding.get_similar_id"] = emb
llm.wrap_outgoing = lambda *a, **k: None
main = sys.modules["__main__"]
main.instantale_app = types.SimpleNamespace(world_dict={"world_data": {"name": "描き直しの試し"}})
STATE = tempfile.mkdtemp()
OUT = tempfile.mkdtemp()


class FakeCtx:
    def __init__(self):
        self.mod_dir = FAKE_MOD
        # 窓口に名乗る持ち主の名前（本物は apply() の間だけフォルダ名）。
        self.mod_name = os.path.basename(self.mod_dir)
        self.hooks = {}
        self._mod = None

    def out_path(self, *parts):
        return os.path.join(OUT, *parts)

    def state_path(self, *parts):
        path = os.path.join(STATE, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def read_json(self, path, default=None):
        return ml.read_json(path, default)

    def write_json(self, path, data, **kw):
        return ml.write_json(path, data, **kw)

    def logger(self, name, **kw):
        return lambda msg: io.open(os.path.join(OUT, name), "a", encoding="utf-8").write(msg + "\n")

    def log(self, msg, level="INFO"):
        pass

    def wrap(self, target, **kw):
        def decorator(func):
            self.hooks[target] = func
            return func
        return decorator


def load(keep_state=False, **settings):
    """本体を読み直して当てる。対応表（使用数）は毎回空から（keep_state なら前の対応表を残す）。"""
    if not keep_state:
        shutil.rmtree(os.path.join(STATE, "item_image"), ignore_errors=True)
    spec = importlib.util.spec_from_file_location("iiv_redraw_under_test", os.path.join(FAKE_MOD, "item_image_variety.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CROSS_SLOT = False
    for _name, setting in mod.IMAGE_SETS:
        setattr(mod, setting, "off")
    mod.USE_REDRAW = True       # 描き直しを測る検査なので入れて測る（既定は切）
    for name, value in settings.items():
        setattr(mod, name, value)
    ctx = FakeCtx()
    mod.apply(ctx)
    hook = ctx.hooks["Embedding.get_similar_id:get_similar_embedding_id"]
    return ctx, (lambda text, sub="tool": hook(emb.get_similar_embedding_id, text, sub))


def unit(*v):
    """長さ 1 に余りの次元（5つ目）で合わせた外見文。"""
    v = list(v) + [0.0] * (4 - len(v))
    return v + [max(0.0, 1.0 - sum(x * x for x in v)) ** 0.5]


# 既定は切: 素の絵をそのまま見せる
with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as f:
    shipped = json.load(f)["settings"]["USE_REDRAW"]["default"]
spec = importlib.util.spec_from_file_location("iiv_redraw_default", os.path.join(MOD_DIR, "item_image_variety.py"))
default_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(default_mod)
check("描き直しの既定は切（mod.json と本体）", shipped is False and default_mod.USE_REDRAW is False,
      (shipped, default_mod.USE_REDRAW))

# 描き直しの埋め込みで選ぶ: 軸3 に近い外見文は、描き直しを使えば 1、切れば素の 1 は似ないので 2
QUERIES["redraw-like"] = unit(0.0, 0.5, 0.0, 0.8)
_ctx, pick = load()
check("描き直しのある素の絵は描き直しの埋め込みで選ぶ", pick("redraw-like") == "1")
_ctx, pick = load(USE_REDRAW=False)
check("切れば素の埋め込みで選ぶ", pick("redraw-like") == "2")

# 候補の幅の上限: 2 が 0.60・3 が 0.57。幅 0.05 なら2つ目の外見文は使っていない 3、0.02 なら 2 だけ
QUERIES["near-a"] = unit(0.0, 0.60, 0.57)
QUERIES["near-b"] = unit(0.0, 0.60, 0.57)
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.0)
first, second = pick("near-a"), pick("near-b")
check("幅の内なら使っていない絵へ散らす", (first, second) == ("2", "3"), (first, second))
_ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0)
first, second = pick("near-a"), pick("near-b")
check("幅の外の絵は使わない", (first, second) == ("2", "2"), (first, second))

# 色の食い違い: 2 は橙（own の語の組）。「青い」外見文では 2 が 0.05 下がって 3 が先に選ばれる
QUERIES["a pale blue vial"] = unit(0.0, 0.60, 0.57)
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.05)
check("色が食い違う絵を下げる", pick("a pale blue vial") == "3")
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.0)
check("0 なら下げない", pick("a pale blue vial") == "2")
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.05, USE_REDRAW=False)
check("描き直しを切っていると下げない", pick("a pale blue vial") == "2")
QUERIES["a pale orange vial"] = unit(0.0, 0.60, 0.57)
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.05)
check("色が合う絵は下げない", pick("a pale orange vial") == "2")
QUERIES["a deep blue flask"] = unit(0.0, 0.60, 0.30)
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.05)
check("合う絵が無ければ下げた絵でも選ぶ", pick("a deep blue flask") == "2")
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
line = next((l for l in log if "a deep blue flask" in l and " chose " in l), "")
check("下げた絵を選んだら記録に残す", " tag -0.05" in line, line)

# 覚えている絵: 今の候補に入っていれば使い続け、外れていれば捨てて選び直す
def seed(table):
    """対応表を前の選択で置く（置き場の名前は本体が書いたものに合わせる）。"""
    folder = os.path.join(STATE, "item_image")
    name = next(n for n in os.listdir(folder) if n.endswith(".json"))
    json.dump({"images": table}, io.open(os.path.join(folder, name), "w", encoding="utf-8"), ensure_ascii=False)
    return os.path.join(folder, name)


_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.0)
pick("near-a")
path = seed({"tool/near-a": "3", "tool/redraw-like": "2"})
_ctx, pick = load(keep_state=True, SIM_GAP=0.05, TAG_PENALTY=0.0)
check("候補に入っている前の絵は使い続ける", pick("near-a") == "3")
check("候補から外れた前の絵は選び直す", pick("redraw-like") == "1")
check("選び直した絵を対応表に書く", json.load(io.open(path, encoding="utf-8"))["images"] == {"tool/near-a": "3", "tool/redraw-like": "1"})
check("選び直した後は同じ絵", pick("redraw-like") == "1" and pick("near-a") == "3")
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
check("捨てた絵を記録に残す", any("dropped 2 " in l and "redraw-like" in l for l in log))

# 物の種類を LLM に確かめる（KIND_CHECK）: 似た順は 2（0.60）・3（0.57）・1。LLM の答えは偽の送信口で決める
with io.open(os.path.join(MOD_DIR, "mod.json"), encoding="utf-8") as f:
    shipped = json.load(f)["settings"]["KIND_CHECK"]["default"]
check("種類の確かめの既定は切（mod.json と本体）", shipped is False and default_mod.KIND_CHECK is False)
check("答えの番号は範囲内だけを重複なしで", pure.kind_numbers({"same_kind": [3, 1, 3, 9, 0]}, 3) == [1, 3])
check("無しの答えは空", pure.kind_numbers({"same_kind": []}, 3) == [])
check("読めない答えは None", pure.kind_numbers(None, 3) is None and pure.kind_numbers({"same_kind": "1"}, 3) is None
      and pure.kind_numbers({"same_kind": [[1]]}, 3) is None)
check("いちばん合う1枚は同じ種類の中から", pure.kind_best({"best": 3}, [1, 3]) == 3 and pure.kind_best({"best": "3"}, [1, 3]) == 3)
check("同じ種類に無い・読めない1枚なら、いちばん似た絵", pure.kind_best({"best": 2}, [1, 3]) == 1
      and pure.kind_best({}, [2, 3]) == 2 and pure.kind_best({"best": None}, [2, 3]) == 2)
check("本文は似た順に番号を振る", pure.kind_prompt("A belt.", ["A pouch.", "A band."]).splitlines()[:4]
      == ["Item: A belt.", "Pictures:", "1. A pouch.", "2. A band."])
with io.open(os.path.join(MOD_DIR, "data", "captions.json"), encoding="utf-8") as f:
    shipped_captions = json.load(f)
check("同梱のキャプションは {品種: {鍵: 文}}", shipped_captions and all(
    isinstance(t, dict) and all(isinstance(v, str) and v for v in t.values()) for t in shipped_captions.values()))
json.dump({"tool": {"2": "A brown leather pouch.", "3": "A leather band."}},
          open(os.path.join(FAKE_MOD, "data", "captions.json"), "w"))
json.dump({"tool": {"1": "A grey iron key."}}, open(os.path.join(FAKE_MOD, "data", "redraw", "captions.json"), "w"))
asked = []
ANSWER = {"value": {"same_kind": [2], "best": 2}}


def fake_ask(ctx, manager_name, message, **kw):
    asked.append((manager_name, message, kw))
    return ANSWER["value"]


llm.ask = fake_ask
llm.create_structure = lambda ctx, name, fields, **kw: (name, fields)
QUERIES["a leather belt"] = unit(0.0, 0.60, 0.57)
_ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0)
check("切なら LLM に聞かない", pick("a leather belt") == "2" and not asked)
_ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
check("違う種類の1位を外して同じ種類の絵を選ぶ", pick("a leather belt") == "3", asked[-1:] and asked[-1][1])
check("似た順にキャプションを見せる", len(asked) == 1 and asked[0][0] == "mod_item_image_kind"
      and "1. A brown leather pouch.\n2. A leather band.\n3. A grey iron key." in asked[0][1][-1]["content"]
      and asked[0][2].get("timeout") and asked[0][2].get("structure") is not None, asked)
check("同じ外見文は聞き直さない", pick("a leather belt") == "3" and len(asked) == 1)
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
check("外した1位を記録に残す", any("kind: top1 2 " in l and "is another kind" in l and "now 3 " in l for l in log))
_ctx, pick = load(keep_state=True, SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
check("読み直しても、確かめて選んだ絵は聞き直さずに使い続ける", pick("a leather belt") == "3" and len(asked) == 1)
for answer, want, label in (({"same_kind": [], "best": 0}, "2", "同じ種類の絵が無ければ今までどおり"),
                            (None, "2", "答えが無ければ今までどおり"),
                            ({"same_kind": [1, 2], "best": 1}, "2", "1位がいちばん合う1枚なら1位のまま"),
                            ({"same_kind": [1, 2], "best": 2}, "3", "同じ種類でも、いちばん合う1枚が別ならその絵"),
                            ({"same_kind": [2, 3]}, "3", "1枚の答えが無ければ、同じ種類の中でいちばん似た絵")):
    ANSWER["value"] = answer
    del asked[:]
    _ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
    got = pick("a leather belt")
    check(label, got == want and len(asked) == 1, (got, asked))
# 同じ種類の絵が無ければ、LLM が答えた物の種類の名詞句だけで選び直す（1 の描き直しは 4 つ目の次元）
check("名詞句は空白を詰め、句点と引用符を外す", pure.kind_noun({"noun": ' "iron  key." '}) == "iron key")
check("読めない名詞句は None", pure.kind_noun({}) is None and pure.kind_noun({"noun": 3}) is None
      and pure.kind_noun({"noun": " . "}) is None and pure.kind_noun({"noun": "x" * (pure.KIND_NOUN_LIMIT + 1)}) is None)
check("名詞句を答えさせる", '"noun"' in pure.KIND_SYSTEM and '"noun"' in pure.kind_prompt("A belt.", ["A pouch."]))
QUERIES["iron key"] = unit(0.0, 0.0, 0.0, 0.9)
ANSWER["value"] = {"same_kind": [], "best": 0, "noun": "iron key"}
del asked[:]
_ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
check("同じ種類の絵が無ければ名詞句で選び直す", pick("a leather belt") == "1" and len(asked) == 1, asked)
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
check("名詞句で選び直したことを記録に残す", any("noun 'iron key': top1 1 " in l for l in log)
      and any("chose 1 " in l and "by noun 'iron key'" in l for l in log))
saved = json.load(io.open(os.path.join(STATE, "item_image", os.listdir(os.path.join(STATE, "item_image"))[0]), encoding="utf-8"))
check("名詞句を対応表と一緒に書く", saved.get("nouns") == {"tool/a leather belt": "iron key"}, saved)
_ctx, pick = load(keep_state=True, SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
check("読み直しても、名詞句で選んだ絵は聞き直さずに使い続ける", pick("a leather belt") == "1" and len(asked) == 1, asked)
ANSWER["value"] = {"same_kind": [1], "best": 1, "noun": "belt"}
_ctx, pick = load(keep_state=True, SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=False)
check("確かめない設定に戻すと選び直し、名詞句を消す", pick("a leather belt") == "2" and len(asked) == 1)
saved = json.load(io.open(os.path.join(STATE, "item_image", os.listdir(os.path.join(STATE, "item_image"))[0]), encoding="utf-8"))
check("選び直した後の対応表に名詞句は残らない", "nouns" not in saved, saved)
QUERIES["odd gadget"] = unit(0.0, 0.0, 0.0, pure.KIND_NOUN_MIN - 0.05)
ANSWER["value"] = {"same_kind": [], "best": 0, "noun": "odd gadget"}
del asked[:]
_ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
got = pick("a leather belt")
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
check("名詞句でも近い絵が無ければ選び直さない", got == "2" and any("noun 'odd gadget'" in l and "too far" in l for l in log), got)
for noun in ("", None):
    ANSWER["value"] = {"same_kind": [], "best": 0, "noun": noun}
    del asked[:]
    _ctx, pick = load(SIM_GAP=0.02, TAG_PENALTY=0.0, KIND_CHECK=True)
    got = pick("a leather belt")
    check("名詞句が読めなければ今までどおり（{!r}）".format(noun), got == "2" and len(asked) == 1, (got, asked))
# 1位がいちばん合う1枚のとき、候補から外すのは違う種類の絵だけ（幅の内の 3 が違う種類なら、2つ目の外見文も 2）
QUERIES["a leather pouch"] = unit(0.0, 0.60, 0.57)
QUERIES["another leather pouch"] = unit(0.0, 0.60, 0.57)
ANSWER["value"] = {"same_kind": [1], "best": 1}
_ctx, pick = load(SIM_GAP=0.05, TAG_PENALTY=0.0, KIND_CHECK=True)
first, second = pick("a leather pouch"), pick("another leather pouch")
check("使用数で散らす先から違う種類の絵を外す", (first, second) == ("2", "2"), (first, second))
log = io.open(os.path.join(OUT, "item_image.log"), encoding="utf-8").read().splitlines()
check("合う絵が無い外見文を記録に残す", any("kind: no picture of the same kind among 3" in l and "a leather belt" in l for l in log))

# 品の絵を描く所: 描き直しのある素の絵だけ、描く部品に渡すパスを替える。品の image_src は変えない
for flag in (True, False):
    ctx, _pick = load(USE_REDRAW=flag)
    shown = ctx.hooks["scripts.hud.new_hud:InventoryItem.__init__"]
    drawn = []
    src = "Assets/images/item_candidates_dark/tool/1.png"
    item = types.SimpleNamespace(image_src=src)
    shown(lambda self, *a, **k: drawn.append(a[2] if len(a) > 2 else k.get("image_src")), object(), 1, 1, src, "common", "品", "i1", item, None)
    shown(lambda self, *a, **k: drawn.append(a[2] if len(a) > 2 else k.get("image_src")), object(), 1, 1, image_src=src)
    other = "Assets/images/item_candidates_dark/tool/2.png"
    shown(lambda self, *a, **k: drawn.append(a[2] if len(a) > 2 else k.get("image_src")), object(), 1, 1, other, "common", "品", "i2", item, None)
    cross = "Assets/images/item_candidates_dark/medicine/xs.tool.1.png"
    shown(lambda self, *a, **k: drawn.append(a[2] if len(a) > 2 else k.get("image_src")), object(), 1, 1, cross, "common", "品", "i3", item, None)
    if flag:
        check("描き直しを描く（位置引数）", drawn[0] == REDRAWN, drawn[0])
        check("描き直しを描く（キーワード）", drawn[1] == REDRAWN, drawn[1])
        check("描き直しの無い絵は素のまま", drawn[2] == other, drawn[2])
        check("部位をまたいだ写しは元の部位の描き直し", drawn[3] == REDRAWN, drawn[3])
    else:
        check("切れば素の絵を描く", drawn == [src, src, other, cross], drawn)
    check("品の image_src は素の絵のまま（{}）".format("描き直しあり" if flag else "切った"), item.image_src == src, item.image_src)
    # 自前の画面で品の絵を描く MOD が引くローダの窓口も、所持品の部品と同じ絵を返す
    from instantale_modloader import items as loader_items
    answered = [loader_items.shown_image(path) for path in (src, src, other, cross)]
    check("窓口の見せる絵は所持品の部品と同じ（{}）".format("描き直しあり" if flag else "切った"), answered == drawn,
          (answered, drawn))

os.chdir(HERE)
for folder in (GAME, FAKE_MOD, STATE, OUT):
    shutil.rmtree(folder, ignore_errors=True)
print("")
print("%d failed" % len(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
