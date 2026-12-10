# -*- coding: utf-8 -*-
# 分類と外見文の組ごとに、ゲームが品の絵を選ぶ関数（128 が包んでいる）を呼び、選ばれた絵の鍵を出す。
# ARGS: {"jobs": [[分類, 外見文], ...]}。理由（種類の確かめ・名詞句）は out/item_image.log に出る。


def main(say):
    import sys
    fn = None
    for name in ("Embedding.get_similar_id", "__main__"):
        fn = getattr(sys.modules.get(name), "get_similar_embedding_id", None)
        if callable(fn):
            break
    for folder, text in ARGS.get("jobs") or []:
        try:
            say("{}\t{}\t{}".format(folder, fn(text, folder), text))
        except Exception as exc:
            say("ERROR {} {!r}: {}".format(folder, text, exc))
    say("<done>")
