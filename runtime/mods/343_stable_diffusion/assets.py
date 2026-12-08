# -*- coding: utf-8 -*-
r"""モデルの置き場と、TAESD デコーダのダウンロード。

ゲームのフォルダを触らずに SDXL へ移るには、チェックポイント・TAESD・VAE・LoRA を
**ゲームの外**に置く必要がある（ゲーム内の選択は `runtime\models\sd15\checkpoints\`
の中しか見ないため。DOC.md）。その置き場をここで決める。

    state\stable_diffusion\models\sd15\checkpoints\  taesd\  vae\  lora\
    state\stable_diffusion\models\sdxl\checkpoints\  taesd\  vae\  lora\

**系統を先に切る。**
壊れ方（プロセスごと落ちる）は系統の食い違いで起きるので、
1つのフォルダの中身が常に揃った組になる形にしてある。
中の名前はゲームの `runtime\models\sd15\...` と同じにして、置き場所の説明を減らす。

`state\stable_diffusion\` の下に置くのは、プリセット・規則・タグの一覧と1か所にまとめるため。
MOD のフォルダ名では切らない（正式化で番号が変わると行方不明になる）。
v1.18.0（916）は `state\models\` に置いていた。`migrate` が新しい置き場へ移し、
設定に残った古いパスは `relocate` が読み替える。
"""
import io
import os

try:                      # MOD 本体からはパッケージの隣、道具と検査からは素の名前で
    from . import sizes
except ImportError:
    import sizes  # noqa: E402  自分の隣（チェックポイントの系統）


def mark(text):
    """何もせずに `text` を返す。画面に出す原文の印（`tools/i18n_extract.py` が拾う。TECH.md §5.17）。

    このファイルはローダを読まないので、訳は道具画面が `say` に渡す翻訳関数で引く。
    """
    return text


def _plain(text, **values):
    """`say` の既定。原文に値を埋めるだけ（道具画面は翻訳関数 `t` を渡す）。"""
    return text.format(**values) if values else text


#: `state\` の下の根。
ROOT = os.path.join("stable_diffusion", "models")

#: v1.18.0（916）の根。見つけたら `migrate` で移す。
OLD_ROOT = "models"

#: パスを持つ設定の項目（`relocate` で読み替える）。
PATH_KEYS = ("CHECKPOINT_PATH", "TAESD_PATH", "VAE_PATH", "LORA_DIR")

#: 系統と、その下のフォルダ。ゲームの `runtime\models\sd15\` と同じ並び。
FAMILIES = ("sd15", "sdxl")
KINDS = ("checkpoints", "taesd", "vae", "lora")

#: モデルの拡張子（探すときに使う）。
SUFFIXES = (".safetensors", ".ckpt", ".gguf", ".pt")

#: ダウンロードできるもの。TAESD は小さい（約 9.8MB）ので画面から取れる。
#: URL は元 MOD の SDXL 手順書が案内しているものと同じ。
DOWNLOADS = {
    ("sdxl", "taesd"): {
        "label": mark("TAESDXL（SDXL 用のデコーダ）"),
        "url": "https://huggingface.co/madebyollin/taesdxl/resolve/main/"
               "diffusion_pytorch_model.safetensors",
        "name": "diffusion_pytorch_model.safetensors",
        "license": mark("MIT（madebyollin/taesdxl）"),
        "about": mark("SDXL のチェックポイントを使うときに要ります。系統が違うと絵が崩れます"),
    },
    ("sd15", "taesd"): {
        "label": mark("TAESD（SD1.5 用のデコーダ）"),
        "url": "https://huggingface.co/madebyollin/taesd/resolve/main/"
               "diffusion_pytorch_model.safetensors",
        "name": "diffusion_pytorch_model.safetensors",
        "license": mark("MIT（madebyollin/taesd）"),
        "about": mark("ゲームに同梱されているものと同じです。ゲームのフォルダを読ませたくないときだけ使います"),
    },
}

#: ダウンロードしたファイルがこれより小さければ失敗とみなす（HTML が返ることがある）。
MIN_BYTES = 1024 * 1024


def root_dir(state_dir):
    return os.path.join(state_dir, ROOT)


def dir_of(state_dir, family, kind):
    """`state\\stable_diffusion\\models\\<系統>\\<種類>\\` の絶対パス。"""
    return os.path.join(root_dir(state_dir), family, kind)


def migrate(state_dir):
    """古い置き場（`state\\models\\`）の中身を新しい置き場へ移す。移したものの一覧を返す。

    同じ名前が新しい置き場に既に在るものは移さず残す（上書きしない）。
    空になったフォルダは消す。同じドライブの中なので移すのは名前の付け替えで、数 GB でも一瞬。
    """
    old = os.path.join(state_dir, OLD_ROOT)
    if not state_dir or not os.path.isdir(old):
        return []
    new = root_dir(state_dir)
    moved = []
    for here, _dirs, names in os.walk(old):
        for name in names:
            source = os.path.join(here, name)
            dest = os.path.join(new, os.path.relpath(source, old))
            if os.path.exists(dest):
                continue
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                os.replace(source, dest)
                moved.append(dest)
            except Exception:
                pass
    for here, _dirs, _names in sorted(os.walk(old), key=lambda row: -len(row[0])):
        try:
            os.rmdir(here)
        except OSError:
            pass
    return moved


def relocate(path, state_dir):
    """古い置き場を指す絶対パスを、新しい置き場の同じ所へ読み替える。それ以外はそのまま。"""
    text = str(path or "")
    if not text or not state_dir or not os.path.isabs(text):
        return path
    old = os.path.normcase(os.path.normpath(os.path.join(state_dir, OLD_ROOT)))
    here = os.path.normpath(text)
    if os.path.normcase(here) != old and not os.path.normcase(here).startswith(old + os.sep):
        return path
    return os.path.join(root_dir(state_dir), here[len(old):].lstrip(os.sep))


def relocate_values(values, state_dir):
    """設定の並びのうち、パスの項目だけを `relocate` した写し。"""
    got = dict(values or {})
    for key in PATH_KEYS:
        if key in got:
            got[key] = relocate(got[key], state_dir)
    return got


def ensure_dirs(state_dir):
    """置き場を作る。作れたフォルダの一覧を返す（既に在るものは含めない）。"""
    made = []
    for family in FAMILIES:
        for kind in KINDS:
            path = dir_of(state_dir, family, kind)
            if not os.path.isdir(path):
                try:
                    os.makedirs(path)
                    made.append(path)
                except Exception:
                    pass
    return made


def files_in(state_dir, family, kind):
    """その置き場に在るモデルのファイル名。"""
    path = dir_of(state_dir, family, kind)
    try:
        names = sorted(os.listdir(path))
    except Exception:
        return []
    return [name for name in names
            if os.path.splitext(name)[1].lower() in SUFFIXES]


def foreign(state_dir, family):
    """チェックポイントの置き場に在る、中身がその系統ではないファイル名。

    ヘッダの名前で見分ける（`sizes.family_of`）。Stable Cascade のように
    ゲームの stable-diffusion.cpp が読めないものは系統が出ないので、ここに入る。
    """
    path = dir_of(state_dir, family, "checkpoints")
    return [name for name in files_in(state_dir, family, "checkpoints")
            if sizes.family_of(os.path.join(path, name)) != family]


def newest(state_dir, family, kind):
    """その置き場で一番新しいファイルの絶対パス。無ければ空。

    チェックポイントは中身がその系統のものだけから選ぶ（`foreign` は飛ばす）。
    """
    path = dir_of(state_dir, family, kind)
    skip = set(foreign(state_dir, family)) if kind == "checkpoints" else set()
    found = [(os.path.getmtime(os.path.join(path, name)), name)
             for name in files_in(state_dir, family, kind) if name not in skip]
    if not found:
        return ""
    found.sort(reverse=True)
    return os.path.join(path, found[0][1])


def describe(state_dir, say=_plain):
    """置き場に何が在るかを行の並びで。画面にそのまま出す。`say` は文を引く関数（省けば原文）。"""
    lines = []
    for family in FAMILIES:
        parts = []
        for kind in KINDS:
            names = files_in(state_dir, family, kind)
            parts.append("{} {}".format(kind, len(names) if names else say(mark("なし"))))
        lines.append("{}: {}".format(family, " / ".join(parts)))
        for name in foreign(state_dir, family):
            lines.append(say(mark("  ※ {name} は {family} のチェックポイントとして読めない（プリセットでは選ばない）"),
                             name=name, family=family.upper().replace("SD15", "SD1.5")))
    return lines


def download(url, dest, timeout=120, opener=None, say=_plain):
    """1つダウンロードして `dest` へ置く。`(できたか, 伝える文)` を返す。

    書き途中のファイルを残さないよう、`.part` に書いてから置き換える。
    小さすぎる応答（HTML のエラー頁など）は失敗として扱う。
    `opener` は検査用の差し替え口（既定は `urllib.request.urlopen`）。
    `say` は伝える文を引く関数（`say(原文, **値)`。省けば原文）。
    """
    if opener is None:
        from urllib.request import Request, urlopen

        def opener(target, seconds):
            return urlopen(Request(target, headers={"User-Agent": "InstantaleModLoader"}),
                           timeout=seconds)

    part = dest + ".part"
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with opener(url, timeout) as response:
            with io.open(part, "wb") as fh:
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
    except Exception as exc:
        _drop(part)
        return False, say(mark("ダウンロードできませんでした: {error}"), error=exc)

    size = os.path.getsize(part) if os.path.isfile(part) else 0
    if size < MIN_BYTES:
        _drop(part)
        return False, say(mark("応答が小さすぎます（{size} バイト）。"
                               "URL をブラウザで開いて確かめてください"), size=size)
    try:
        os.replace(part, dest)
    except Exception as exc:
        _drop(part)
        return False, say(mark("置き換えられませんでした: {error}"), error=exc)
    return True, say(mark("{path} に置きました（{size}MB）"), path=dest,
                     size="{:.1f}".format(size / float(1024 * 1024)))


def _drop(path):
    try:
        os.remove(path)
    except Exception:
        pass


def manual_steps(entry, dest_dir, say=_plain):
    """ダウンロードが使えないときの案内。URL と置き場と名前を出す。`say` は文を引く関数（省けば原文）。"""
    return "\n".join([
        say(mark("{label}（{license}）"), label=say(entry["label"]), license=say(entry["license"])),
        say(mark("  1. {url} をブラウザで開いて保存してください"), url=entry["url"]),
        say(mark("  2. {folder} へ置いてください"), folder=dest_dir),
        say(mark("  3. 名前は {name} のままで構いません"), name=entry["name"]),
    ])
