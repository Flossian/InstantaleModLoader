# -*- coding: utf-8 -*-
r"""既存の NPC の顔画像を一括で検出し直して切り直す画面。設定もここで引き受ける。

    python runtime/mods/131_sharp_portrait/tool.py           窓を開く
    python runtime/mods/131_sharp_portrait/tool.py --dump    窓を開かず、世界ごとの数を標準出力に出す

TECH.md §3.12 の契約で動く（`322_battle_bgm` の道具と同じ）。
ローダの設定画面（`tools/gui.py`）が `mod.json` の `"tool"` を見てこのファイルを
サブプロセスで起動し、場所は環境変数で渡す。直接起動したときは自分で探す（`locate()`）。

##### 何をするか

MOD 本体は**これから作られる絵**にしか効かない。
既に居る NPC の顔（`face_image.png`）は、ゲームが見つけられずに全身の縮小になったまま。
この画面はそれを手元の全世界から数え、検出をやり直して切り直す。

  * 検出は MOD 本体と同じく YuNet（同梱の `models/`）を先に掛け、外れたらゲームの再現
    （anime → haar、1.1/3）を素の絵で試し、それも外れたら前処理
    （均一化 / CLAHE / ガンマ / ぼかし）で拾い直す。中身は `faces.py`（MOD 本体と共通）
  * 切り出し元は立ち絵（`reduced_color_image.png`）か、背景を抜いた元絵
    （`no_bg_image.png`。立ち絵が荒くても顔だけ高画質にできる）
  * 書く前に `face_image.orig.png` を残す。1体ずつ、または全部を元に戻せる
  * 検出だけ（書かない）で数を見ることもできる

##### 要るもの

検出に `cv2`（OpenCV）が要る。ゲームの同梱は使えない（別の Python なので）。
無ければ画面にその旨と「cv2 を入れる」のボタンを出す。押すとこの画面を動かしている
Python に `pip install "opencv-python-headless<5"` で入れ、入ったら窓を開き直す。
それまでは設定の部分だけ使える。
カスケードはゲームのフォルダのもの（`runtime/models/face_recognition/`）を読む。

##### 触るもの

書くのは `worlds/<世界>/characters/<名前>/face_image.png` とその `.orig.png` だけ。
セーブは読まない（`image_src` は同じファイル名を指したまま）。
MOD 本体（`sharp_portrait.py`）は import しない。共通部品は `faces.py`。
"""

import io
import os
import queue
import shutil
import struct
import sys
import threading

MOD_DIR = os.path.dirname(os.path.abspath(__file__))

if MOD_DIR not in sys.path:
    sys.path.insert(0, MOD_DIR)

# 共有の土台（`tools/modtool.py`）を import できるようにする。
# `IML_ROOT` が指す先に `tools/` が無いこと（オフラインの検査）と、
# 環境変数の無い直接起動の両方があるので、3つ上も候補に入れる。
_IML_ROOT = os.environ.get("IML_ROOT") or ""
for _tools in ([os.path.join(_IML_ROOT, "tools")] if _IML_ROOT else []) + [
        os.path.normpath(os.path.join(MOD_DIR, os.pardir, os.pardir, os.pardir, "tools"))]:
    # 見つかった最初の候補で止める（両方を先頭へ足すと、後の3つ上が IML_ROOT より先になる）
    if os.path.isfile(os.path.join(_tools, "modtool.py")):
        if _tools not in sys.path:
            sys.path.insert(0, _tools)
        break

import faces  # noqa: E402  自分の隣
import modtool  # noqa: E402

# 画面の文は MOD の表（`lang/<言語>.json`）で引く。言語は `main()` が決める（TECH.md §5.17）。
modtool.add_loader_path(_IML_ROOT, MOD_DIR)
from instantale_modloader import i18n  # noqa: E402

t = i18n.translator(__file__)

MOD_NAME = modtool.mod_name(MOD_DIR)

#: 窓の題と画面の見出し（`mod.json` の名前と同じ文）。
TITLE = i18n.mark("立ち絵・敵・背景の高画質化、背景抜きと顔認識の精度向上")

#: ディスクのセーブと世界の置き場。ローダが1つだけ持つ。
saves = modtool.saves_module(mod_dir=MOD_DIR)

#: 設定の名前と既定値は `mod.json` の "settings" が唯一の出所（写しを持たない）。
SETTING_DEFAULTS = modtool.defaults(MOD_DIR)

#: 選択式の設定と、その選択肢。
CUTOUT_SETTING = "CUTOUT_MODEL"
CUTOUT_CHOICES = ("game", "isnet-anime")

#: 数の設定。上下限は `mod.json` の宣言から引く（写しを持たない）。
SCALE_SETTING = "HUMAN_ENEMY_SCALE"

#: 設定の欄に並べる入切の項目（名前と画面の文）。
SETTING_LABELS = (
    ("SHARP_PORTRAIT", i18n.mark("立ち絵を荒くしない（縮小と減色を通さず、顔もそこから切り直す）")),
    ("SHARP_ENEMY", i18n.mark("敵の絵を荒くしない（縮小と減色を通さず、雑音を落とす。色調は残す）")),
    ("ENEMY_BORDER", i18n.mark("敵の絵に縁を付ける（「敵の絵を荒くしない」が入のときだけ効く）")),
    ("SHARP_BACKGROUND", i18n.mark("背景を荒くしない（縮小と減色を通さず、雑音を落とす。色調は残す）")),
    ("ENEMY_CUTOUT_MERGE",
     i18n.mark("敵の背景抜きを2つのモデルで合わせる（本体が消えたり透けたりしにくい。黒い地は残ることがある）")),
    ("HUMAN_ENEMY_NO_TONE", i18n.mark("人間の敵（闘技場の相手など）に暗い色調を当てない（これから描く絵に効く）")),
    ("FACE_YUNET", i18n.mark("顔の検出に YuNet を使う（ゲームの検出より先に探す）")),
    ("FACE_RETRY", i18n.mark("顔の検出をやり直す（YuNet もゲームも見つけられなかった回だけ）")),
)

#: NPC のフォルダにある絵。
GENERATED = "generated_image.png"     # SD の出力。検出はこれに対して
NO_BG = "no_bg_image.png"             # 背景を抜いた 512x1024
STANDING = "reduced_color_image.png"  # 立ち絵
FACE = "face_image.png"
FACE_BACKUP = "face_image.orig.png"

#: 顔の状態。
FOUND = "顔"            # 顔が切られている
FALLBACK = "全身の縮小"  # 見つからず、全身の縮小が顔の代わり（幅の2倍が高さ）
MISSING = "無し"        # face_image.png が無い

#: 検出に外れた1体の結果の文（顔が見えた体の数を数えるときにも見分けに使う）。
NOT_FOUND = i18n.mark("見つかりませんでした")

#: 寸法の無い絵の言い方（一覧・プレビューの枠・下の注記）。
NONE_TEXT = i18n.mark("無し")

#: 控えから戻した1体の結果の文。
RESTORED = i18n.mark("元に戻しました")

#: 切り出し元の選択。
SOURCE_STANDING = "standing"
SOURCE_NO_BG = "no_bg"

#: プレビューの一辺（px）。Tk の `PhotoImage` は整数倍しか持てない（`323_` の道具と同じ）。
FACE_BOX = 128


# ----------------------------------------------------------------- 場所と設定
def locate():
    """(root, state_dir, game_dir)。環境変数が無ければ自分で探す。"""
    return modtool.locate(MOD_DIR)


def worlds_dir(base=""):
    return saves.worlds_dir(base)


# ----------------------------------------------------------------- 絵の読み書き
def png_size(path):
    """PNG の (幅, 高さ)。ヘッダだけ読む。読めなければ None。"""
    try:
        with io.open(path, "rb") as fh:
            head = fh.read(26)
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n" or len(head) < 24:
        return None
    return struct.unpack(">II", head[16:24])


def face_state(size):
    """`face_image.png` の寸法から、顔かどうかを見分ける。"""
    if size is None:
        return MISSING
    width, height = size
    return FALLBACK if width * 2 == height else FOUND


def load_cv2():
    """`cv2` と `numpy`。無ければ (None, None)。"""
    try:
        import importlib
        importlib.invalidate_caches()          # いま pip で入れた直後でも見つかるように
        import cv2
        import numpy as np
        if not hasattr(cv2, "CascadeClassifier"):     # OpenCV 5 の headless には無い
            return None, None
        return cv2, np
    except ImportError:
        return None, None


#: 道具が使う OpenCV。5 系の headless には `CascadeClassifier` が無いので 4 系に留める。
PIP_PACKAGE = "opencv-python-headless<5"


def pip_command(user=False):
    """`cv2` を入れるコマンド。この画面を動かしている Python に入れる。"""
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", PIP_PACKAGE]
    if user:
        command.append("--user")
    return command


def install_cv2(report):
    """`cv2` を pip で入れる。出力は1行ずつ `report` へ。入ったら真。

    書き込めない場所（管理者権限の要る Python）なら `--user` で入れ直す。
    """
    import subprocess
    for user in (False, True):
        command = pip_command(user)
        report("$ " + " ".join(command[1:]))
        try:
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace")
        except OSError as exc:
            report(t("起動できません: {error}", error=exc))
            return False
        for line in proc.stdout:
            report(line.rstrip("\n"))
        code = proc.wait()
        if code == 0:
            return load_cv2()[0] is not None
        report(t("pip が {code} で終わりました。--user で入れ直します", code=code) if not user
               else t("pip が {code} で終わりました", code=code))
    return False


def read_image(cv2, np, path, flags=None):
    """日本語のパスでも読めるように、バイト列から復号する。"""
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_UNCHANGED if flags is None else flags)


def write_png(cv2, path, image):
    ok, blob = cv2.imencode(".png", image)
    if not ok:
        raise IOError("encode failed: {}".format(path))
    blob.tofile(path)


def load_cascades(cv2, game_dir, np=None):
    """ゲームのカスケードと YuNet を読む。`{ファイル名: CascadeClassifier}` と、
    `faces.YUNET` に YuNet のモデルのバイト列（`np` を渡したときだけ）。読めないものは入らない。

    YuNet は MOD のフォルダに同梱（`faces.YUNET_MODEL`）。検出器は1体ごとに作る（`detect_npc`）。
    """
    found = {}
    for name in faces.CASCADES:
        path = os.path.join(game_dir, faces.CASCADE_DIR, name)
        if os.path.isfile(path):
            cascade = cv2.CascadeClassifier(path)
            if not cascade.empty():
                found[name] = cascade
    if np is not None:
        model = faces.read_yunet(os.path.join(MOD_DIR, faces.YUNET_MODEL), np)
        if model is not None:
            found[faces.YUNET] = model
    return found


# ----------------------------------------------------------------- 世界の走査
class Npc(object):
    """NPC 1体のフォルダ。"""

    def __init__(self, world, name, folder):
        self.world = world
        self.name = name
        self.folder = folder
        self.face = png_size(os.path.join(folder, FACE))
        self.state = face_state(self.face)
        self.standing = png_size(os.path.join(folder, STANDING))
        self.has_generated = os.path.isfile(os.path.join(folder, GENERATED))
        self.has_no_bg = os.path.isfile(os.path.join(folder, NO_BG))
        self.backup = os.path.isfile(os.path.join(folder, FACE_BACKUP))

    def path(self, name):
        return os.path.join(self.folder, name)

    def label(self):
        return "{} / {}".format(self.world, self.name)


def scan(base=""):
    """手元の全世界の NPC。`[Npc]`（世界名・名前の順）。"""
    found = []
    top = worlds_dir(base)
    try:
        worlds = sorted(os.listdir(top))
    except OSError:
        return found
    for world in worlds:
        chars = os.path.join(top, world, "characters")
        if not os.path.isdir(chars):
            continue
        for name in sorted(os.listdir(chars)):
            folder = os.path.join(chars, name)
            if os.path.isdir(folder) and os.path.isfile(os.path.join(folder, GENERATED)):
                found.append(Npc(world, name, folder))
    return found


def summarize(npcs):
    """世界ごとの `(体, 顔, 全身の縮小, 無し, 控えあり)`。"""
    rows = {}
    for npc in npcs:
        row = rows.setdefault(npc.world, [0, 0, 0, 0, 0])
        row[0] += 1
        row[{FOUND: 1, FALLBACK: 2, MISSING: 3}[npc.state]] += 1
        row[4] += npc.backup
    return rows


# ----------------------------------------------------------------- 検出と切り直し
def detect_npc(cv2, np, cascades, npc):
    """`generated_image.png` に検出を掛ける。`(前処理, カスケード名, 顔の箱, 絵の寸法)` か None。

    MOD 本体と同じ順で、YuNet（`cascades` に在れば）を先に、外したらカスケードで探す。
    """
    image = read_image(cv2, np, npc.path(GENERATED), cv2.IMREAD_COLOR)
    if image is None:
        return None
    detector = faces.make_yunet(cascades.get(faces.YUNET), cv2, np)
    if detector is not None:
        hit = faces.yunet_face(image, detector)
        if hit is not None:
            return None, faces.YUNET, hit[0], (image.shape[1], image.shape[0])
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    hit = faces.detect(gray, cascades, cv2, np)
    if hit is None:
        return None
    prep, name, box = hit
    return prep, name, box, (gray.shape[1], gray.shape[0])


def crop_face(cv2, np, npc, box, detect_size, source):
    """検出した絵の座標系の箱で、切り出し元の絵から顔を切る。寸法が違えば比で合わせる。"""
    path = npc.path(NO_BG if source == SOURCE_NO_BG else STANDING)
    image = read_image(cv2, np, path)
    if image is None:
        raise IOError("cannot read {}".format(path))
    height, width = image.shape[:2]
    ratio = width / float(detect_size[0])
    left, top, right, bottom = (int(round(v * ratio)) for v in box)
    left, top = max(left, 0), max(top, 0)
    right, bottom = min(right, width), min(bottom, height)
    if right <= left or bottom <= top:
        raise ValueError("empty crop {}".format((left, top, right, bottom)))
    return image[top:bottom, left:right]


def apply_face(cv2, np, cascades, npc, source, dry_run):
    """1体ぶん。`(結果の文, 書いたか)`。書く前に `face_image.orig.png` を残す。"""
    hit = detect_npc(cv2, np, cascades, npc)
    if hit is None:
        return t(NOT_FOUND), False
    prep, name, box, detect_size = hit
    how = "{}{}".format(t("素の絵") if prep is None else prep, " + " + faces.short_name(name))
    crop = faces.crop_box(box, detect_size)
    if dry_run:
        return t("{how} で見えました {crop}（検出だけ）", how=how, crop=crop), False
    face = crop_face(cv2, np, npc, crop, detect_size, source)
    target = npc.path(FACE)
    backup = npc.path(FACE_BACKUP)
    if os.path.isfile(target) and not os.path.isfile(backup):
        shutil.copy2(target, backup)
    write_png(cv2, target, face)
    npc.face = (face.shape[1], face.shape[0])
    npc.state = face_state(npc.face)
    npc.backup = os.path.isfile(backup)
    return t("{how} で拾い、{width}x{height} に切り直しました",
             how=how, width=face.shape[1], height=face.shape[0]), True


def restore_face(npc):
    """`face_image.orig.png` を戻す。戻せたら真。"""
    backup = npc.path(FACE_BACKUP)
    if not os.path.isfile(backup):
        return False
    shutil.move(backup, npc.path(FACE))
    npc.face = png_size(npc.path(FACE))
    npc.state = face_state(npc.face)
    npc.backup = False
    return True


def targets_of(npcs, worlds, everyone):
    """対象。世界で絞り、`everyone` が偽なら全身の縮小（と無し）だけ。"""
    picked = [n for n in npcs if not worlds or n.world in worlds]
    if not everyone:
        picked = [n for n in picked if n.state != FOUND]
    return picked


# ----------------------------------------------------------------- 画面
def size_text(size):
    """絵の寸法の画面の文（`165x165`）。無ければ「無し」。"""
    return "{}x{}".format(*size) if size else t(NONE_TEXT)


def world_line(world, counts):
    """世界の一覧の1行。`counts` は `summarize` の1行（体・顔・全身の縮小・無し・控えあり）。"""
    total, _found, fallback, _missing, backups = counts
    if backups:
        return t("{world}  ({total} 体、全身の縮小 {fallback}、控え {backups})",
                 world=world, total=total, fallback=fallback, backups=backups)
    return t("{world}  ({total} 体、全身の縮小 {fallback})", world=world, total=total, fallback=fallback)


def dump(base=""):
    npcs = scan(base)
    print("worlds: {}".format(worlds_dir(base)))
    for world, (total, found, fallback, missing, backups) in summarize(npcs).items():
        print("  {:24} {:4} 体  顔 {:4}  全身の縮小 {:4}  無し {:3}  控え {:3}".format(
            world, total, found, fallback, missing, backups))
    print("total {} 体、全身の縮小 {} 体".format(len(npcs), sum(1 for n in npcs if n.state == FALLBACK)))


def build_window(root_dir, game_dir, base=""):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title(t(TITLE))
    root.minsize(980, 640)
    root.geometry("1180x760")
    modtool.setup_theme(root, root_dir)

    cv2, np = load_cv2()
    cascades = load_cascades(cv2, game_dir, np) if cv2 else {}
    npcs = scan(base)
    results = {}                       # Npc.folder -> 結果の文
    seen = set()                       # 今回の検出で顔が見えた Npc.folder（結果の文は言語で変わるので別に持つ）
    jobs = queue.Queue()
    photos = {}                        # 参照を握らないと捨てられる

    outer = ttk.Frame(root, padding=12)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text=t(TITLE), style="Title.TLabel").pack(anchor="w")
    ttk.Label(outer, style="Sub.TLabel",
              text=t("上はこれから作られる絵の設定。下は今いる NPC の顔の切り直し")).pack(anchor="w", pady=(0, 8))

    # 下段（保存と閉じる）。ほかの設定画面と同じ並びで、中身より先に詰める（窓が低いときに押し出されないように）。
    footer = ttk.Frame(outer)
    footer.pack(side="bottom", fill="x")
    ttk.Separator(outer).pack(side="bottom", fill="x", pady=8)

    # --- 設定
    settings = modtool.load_settings(root_dir, MOD_DIR)
    box = ttk.LabelFrame(outer, text=t("設定（ゲームの中で効くもの）"), padding=8)
    box.pack(fill="x")
    # 保存は渡した項目でこの MOD の項を置き換えるので、宣言した設定を全部ここに並べる。
    setting_vars = {}
    for name, text in SETTING_LABELS:
        setting_vars[name] = tk.BooleanVar(value=settings[name])
        ttk.Checkbutton(box, text=t(text), variable=setting_vars[name]).pack(anchor="w")
    cutout_row = ttk.Frame(box)
    cutout_row.pack(anchor="w", pady=(4, 0))
    ttk.Label(cutout_row, text=t("背景の切り抜きのモデル（game はゲームのまま）")).pack(side="left")
    setting_vars[CUTOUT_SETTING] = tk.StringVar(value=settings[CUTOUT_SETTING])
    ttk.Combobox(cutout_row, textvariable=setting_vars[CUTOUT_SETTING], state="readonly", width=14,
                 values=CUTOUT_CHOICES).pack(side="left", padx=(8, 0))
    scale_decl = modtool.decls(MOD_DIR).get(SCALE_SETTING) or {}
    scale_low, scale_high = scale_decl.get("min", 1.0), scale_decl.get("max", 2.0)
    scale_row = ttk.Frame(box)
    scale_row.pack(anchor="w", pady=(4, 0))
    ttk.Label(scale_row, text=t("人間の敵を戦闘画面で大きく見せる倍率（1.0 でゲームのまま）")).pack(side="left")
    setting_vars[SCALE_SETTING] = tk.DoubleVar(value=settings.get(SCALE_SETTING, scale_low))
    ttk.Spinbox(scale_row, textvariable=setting_vars[SCALE_SETTING], from_=scale_low, to=scale_high,
                increment=0.05, width=6).pack(side="left", padx=(8, 0))
    setting_status = ttk.Label(footer, style="Faint.TLabel", text=t("設定はゲームを起動し直すと効きます"))
    setting_status.pack(side="left")

    def save_now():
        values = {}
        for name, var in setting_vars.items():
            try:
                values[name] = var.get()
            except tk.TclError:
                # 数の欄に数でない字が入っている。保存せずに知らせる（既定へ黙って戻さない）
                setting_status.configure(text=t("倍率は {low}〜{high} の数で入れてください",
                                                low=scale_low, high=scale_high))
                return
        if SCALE_SETTING in values:
            values[SCALE_SETTING] = round(min(scale_high, max(scale_low, float(values[SCALE_SETTING]))), 2)
            setting_vars[SCALE_SETTING].set(values[SCALE_SETTING])
        ok = modtool.save_settings(root_dir, MOD_DIR, values)
        setting_status.configure(text=t("保存しました。ゲームを起動し直すと効きます") if ok
                                 else t("保存できませんでした（settings/mod_settings.json）"))

    ttk.Button(footer, text=t("閉じる"), command=root.destroy).pack(side="right")
    ttk.Button(footer, text=t("保存"), style="Accent.TButton", command=save_now).pack(side="right", padx=(0, 6))

    # --- 道具
    tool = ttk.LabelFrame(outer, text=t("既に居る NPC の顔を切り直す"), padding=8)
    tool.pack(fill="both", expand=True, pady=(8, 0))

    if not cv2:
        missing = ttk.Frame(tool)
        missing.pack(fill="x")
        ttk.Label(missing, foreground="#b42318", justify="left",
                  text=t("cv2（OpenCV）が見つからないので、この道具は使えません。\n"
                         "ゲームに同梱されている Python は別物なので、そちらの cv2 は借りられません。"
                         "この画面を動かしている Python に入れてください:\n"
                         "    {command}", command=" ".join(pip_command()))).pack(anchor="w")
        install_row = ttk.Frame(missing)
        install_row.pack(fill="x", pady=(4, 0))
        install_button = ttk.Button(install_row, text=t("cv2 を入れる（pip。ネットワークを使う）"))
        install_button.pack(side="left")
        install_status = ttk.Label(install_row, style="Sub.TLabel", text="")
        install_status.pack(side="left", padx=(12, 0))
        install_log = tk.Text(missing, height=6, wrap="none", state="disabled")
        install_log.pack(fill="x", pady=(4, 0))
        install_jobs = queue.Queue()

        def report(line):
            install_jobs.put(line)

        def install():
            install_button.state(["disabled"])
            install_status.configure(text=t("入れています…"))

            def work():
                ok = install_cv2(report)
                install_jobs.put(("done", ok))

            threading.Thread(target=work, daemon=True).start()
            poll_install()

        def poll_install():
            finished = None
            while True:
                try:
                    job = install_jobs.get_nowait()
                except queue.Empty:
                    break
                if isinstance(job, tuple):
                    finished = job[1]
                    break
                install_log.configure(state="normal")
                install_log.insert("end", job + "\n")
                install_log.see("end")
                install_log.configure(state="disabled")
            if finished is None:
                root.after(100, poll_install)
            elif finished:
                install_status.configure(text=t("入りました。画面を開き直します"))
                root.restart = True
                root.after(600, root.destroy)
            else:
                install_button.state(["!disabled"])
                install_status.configure(text=t("入りませんでした。上の出力を見てください"))

        install_button.configure(command=install)
    elif not cascades:
        ttk.Label(tool, foreground="#b42318", justify="left",
                  text=t("ゲームのカスケードが見つかりません: {path}\n"
                         "ローダの設定画面でゲームの場所を指定してから開き直してください",
                         path=os.path.join(game_dir or t("<ゲームのフォルダ>"), faces.CASCADE_DIR))).pack(anchor="w")

    top = ttk.Frame(tool)
    top.pack(fill="x")
    # 世界の一覧
    ttk.Label(top, text=t("世界（選ばなければ全部）")).grid(row=0, column=0, sticky="w")
    world_list = tk.Listbox(top, selectmode="extended", height=6, exportselection=False)
    world_list.grid(row=1, column=0, rowspan=4, sticky="nsw", padx=(0, 12))
    summary = summarize(npcs)
    world_names = list(summary)
    for world in world_names:
        world_list.insert("end", world_line(world, summary[world]))

    everyone_var = tk.BooleanVar(value=False)
    source_var = tk.StringVar(value=SOURCE_STANDING)
    dry_var = tk.BooleanVar(value=False)
    ttk.Label(top, text=t("対象")).grid(row=0, column=1, sticky="w")
    ttk.Radiobutton(top, text=t("顔が見つかっていない個体だけ（全身の縮小）"), variable=everyone_var,
                    value=False).grid(row=1, column=1, sticky="w")
    ttk.Radiobutton(top, text=t("全員やり直す"), variable=everyone_var, value=True).grid(row=2, column=1, sticky="w")
    ttk.Label(top, text=t("切り出し元")).grid(row=0, column=2, sticky="w", padx=(16, 0))
    ttk.Radiobutton(top, text=t("立ち絵から切る"),
                    variable=source_var, value=SOURCE_STANDING).grid(row=1, column=2, sticky="w", padx=(16, 0))
    ttk.Radiobutton(top, text=t("背景を抜いた元絵から切る（高画質）"),
                    variable=source_var, value=SOURCE_NO_BG).grid(row=2, column=2, sticky="w", padx=(16, 0))
    ttk.Checkbutton(top, text=t("検出だけ（書かない）"), variable=dry_var).grid(row=3, column=1, sticky="w")

    buttons = ttk.Frame(top)
    buttons.grid(row=4, column=1, columnspan=2, sticky="w", pady=(6, 0))
    run_button = ttk.Button(buttons, text=t("検出して切り直す"))
    run_button.pack(side="left")
    restore_button = ttk.Button(buttons, text=t("選んだ個体を元に戻す"))
    restore_button.pack(side="left", padx=(8, 0))
    restore_all_button = ttk.Button(buttons, text=t("控えのある個体を全部元に戻す"))
    restore_all_button.pack(side="left", padx=(8, 0))
    progress = ttk.Label(buttons, style="Sub.TLabel", text="")
    progress.pack(side="left", padx=(16, 0))
    if not cv2 or not cascades:
        run_button.state(["disabled"])

    # 結果の一覧とプレビュー
    body = ttk.Frame(tool)
    body.pack(fill="both", expand=True, pady=(8, 0))
    columns = ("world", "name", "before", "result")
    tree = ttk.Treeview(body, columns=columns, show="headings", selectmode="browse")
    for key, text, width in (("world", i18n.mark("世界"), 160), ("name", i18n.mark("名前"), 200),
                             ("before", i18n.mark("前"), 100), ("result", i18n.mark("結果"), 420)):
        tree.heading(key, text=t(text))
        tree.column(key, width=width, anchor="w")
    scroll = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="left", fill="y")

    side = ttk.Frame(body, padding=(12, 0, 0, 0))
    side.pack(side="left", fill="y")
    blank = tk.PhotoImage(width=FACE_BOX, height=FACE_BOX)
    panes = {}
    for key, title in (("before", i18n.mark("前（控え）")), ("after", i18n.mark("いま"))):
        ttk.Label(side, text=t(title), style="Sub.TLabel").pack(anchor="w")
        pane = tk.Label(side, borderwidth=1, relief="solid", compound="center",
                        foreground="#646b76", image=blank, text="")
        pane.pack(pady=(0, 8))
        panes[key] = pane
    note = ttk.Label(side, style="Sub.TLabel", justify="left", wraplength=FACE_BOX + 40, text="")
    note.pack(anchor="w")

    rows = {}                          # item id -> Npc

    def fit(photo):
        width, height = photo.width(), photo.height()
        if not width or not height:
            return photo
        if max(width, height) > FACE_BOX:
            step = (max(width, height) + FACE_BOX - 1) // FACE_BOX
            return photo.subsample(step, step)
        times = min(FACE_BOX // width, FACE_BOX // height)
        return photo.zoom(times, times) if times > 1 else photo

    def show(pane, path):
        photo = None
        if path and os.path.isfile(path):
            try:
                photo = fit(tk.PhotoImage(file=path))
            except Exception:
                photo = None
        photos[pane] = photo
        pane.configure(image=photo if photo is not None else blank,
                       text="" if photo is not None else t(NONE_TEXT))

    def on_select(*_a):
        item = tree.focus()
        npc = rows.get(item)
        if npc is None:
            return
        show(panes["before"], npc.path(FACE_BACKUP) if npc.backup else "")
        show(panes["after"], npc.path(FACE))
        note.configure(text=t("{npc}\n顔: {face}  立ち絵: {standing}",
                              npc=npc.label(), face=size_text(npc.face), standing=size_text(npc.standing)))

    tree.bind("<<TreeviewSelect>>", on_select)

    def fill(items):
        for item in tree.get_children():
            tree.delete(item)
        rows.clear()
        for npc in items:
            item = tree.insert("", "end", values=(
                npc.world, npc.name, size_text(npc.face),
                results.get(npc.folder, "")))
            rows[item] = npc

    def selected_worlds():
        return [world_names[i] for i in world_list.curselection()]

    def refresh_worlds():
        summary.clear()
        summary.update(summarize(npcs))
        keep = world_list.curselection()
        world_list.delete(0, "end")
        for world in world_names:
            world_list.insert("end", world_line(world, summary.get(world, (0, 0, 0, 0, 0))))
        for i in keep:
            world_list.selection_set(i)

    def run():
        picked = targets_of(npcs, selected_worlds(), everyone_var.get())
        if not picked:
            messagebox.showinfo(t("対象なし"), t("その条件に当たる NPC が居ません"))
            return
        source = source_var.get()
        if source == SOURCE_NO_BG and not all(n.has_no_bg for n in picked):
            messagebox.showwarning(t("元絵が無い個体がある"),
                                   t("元絵が無い個体は、顔を立ち絵から切ります"))
        dry = dry_var.get()
        run_button.state(["disabled"])
        results.clear()
        seen.clear()
        fill(picked)

        def work():
            done = 0
            for npc in picked:
                try:
                    src = source if (source == SOURCE_STANDING or npc.has_no_bg) else SOURCE_STANDING
                    text, _wrote = apply_face(cv2, np, cascades, npc, src, dry)
                    hit = text != t(NOT_FOUND)
                except Exception as exc:
                    text = t("失敗: {kind}: {error}", kind=type(exc).__name__, error=exc)
                    hit = False
                done += 1
                jobs.put((npc, text, done, len(picked), hit))
            jobs.put(None)

        threading.Thread(target=work, daemon=True).start()
        poll()

    def poll():
        finished = False
        while True:
            try:
                job = jobs.get_nowait()
            except queue.Empty:
                break
            if job is None:
                finished = True
                break
            npc, text, done, total, hit = job
            results[npc.folder] = text
            if hit:
                seen.add(npc.folder)
            for item, row in rows.items():
                if row is npc:
                    tree.item(item, values=(npc.world, npc.name, size_text(npc.face), text))
            progress.configure(text="{} / {}".format(done, total))
        if finished:
            run_button.state(["!disabled"])
            progress.configure(text=t("終わりました。{total} 体中 {hits} 体で顔が見えました",
                                      total=len(results), hits=len(seen)))
            refresh_worlds()
            on_select()
        else:
            root.after(100, poll)

    def restore_selected():
        npc = rows.get(tree.focus())
        if npc is None:
            return
        if restore_face(npc):
            results[npc.folder] = t(RESTORED)
        else:
            results[npc.folder] = t("控えがありません")
        fill(list(rows.values()))
        refresh_worlds()

    def restore_all():
        picked = [n for n in npcs if n.backup and (not selected_worlds() or n.world in selected_worlds())]
        if not picked:
            messagebox.showinfo(t("元に戻す"), t("元に戻せる個体が居ません"))
            return
        if not messagebox.askyesno(t("元に戻す"), t("{count} 体の顔を元に戻しますか？", count=len(picked))):
            return
        for npc in picked:
            restore_face(npc)
            results[npc.folder] = t(RESTORED)
        fill(picked)
        refresh_worlds()
        progress.configure(text=t("{count} 体を元に戻しました", count=len(picked)))

    run_button.configure(command=run)
    restore_button.configure(command=restore_selected)
    restore_all_button.configure(command=restore_all)
    fill(targets_of(npcs, [], False))
    progress.configure(text=t("{total} 体中、全身の縮小が {fallback} 体",
                              total=len(npcs), fallback=sum(1 for n in npcs if n.state == FALLBACK)))
    return root


def main(argv):
    root_dir, _state_dir, game_dir = locate()
    if "--dump" in argv:
        dump()
        return 0
    modtool.use_game_language(MOD_DIR)
    # cv2 を入れた直後は窓を組み直す（部品の有無で中身が変わるので、開き直すのが確実）。
    while True:
        window = build_window(root_dir, game_dir)
        window.restart = False
        window.mainloop()
        if not window.restart:
            return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
