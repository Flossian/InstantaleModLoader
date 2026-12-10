#!/bin/sh
# 世界の一括生成を、ゲームの起動から始めるところまで進める。
# 使い方: sh tools/drive/bulk.sh      要るもの: IML_DRIVE_WORLD・IML_GAME_DIR
# 進みは out/world_bulk.log（241_probe_world_bulk）で見る。描き直しを頼まれたときは、先に backup.sh を取る。
. "$(dirname "$0")/common.sh"
need IML_DRIVE_WORLD IML_GAME_DIR || exit 1
sh "$DRIVE/relaunch.sh" title 2>&1 | tail -1
wait_boot_settled 40
press() { drive clicktext.py --wait 20 --args "$(jarg texts "[\"$1\"]")" | grep -m1 "click"; }
for t in 世界 一括生成 世界を選択 "$IML_DRIVE_WORLD"; do press "$t"; sleep 2; done
# 一括生成の画面を開いたときにも当て直しが走る。始まるまで少し間があるので、先に待ってから終わりを見る。
sleep 10
wait_boot_settled 40
press 開始／再開
