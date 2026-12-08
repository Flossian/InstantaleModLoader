# -*- coding: utf-8 -*-
"""入力欄に文を書いて send を押し、手が空くまで待って、所持金と手配度の変化を返す。ARGS: {"text": 送る文}

自由行動（施設の画面）でも会話の中でも、入力欄が1つ見えていれば同じ手順で送れる。
返事を LLM が書くので、`--wait` は長めに（数分）取る。
"""
KEEP_OPEN = True


def main(say):
    state = {}

    def send():
        state["gold"] = app().player.gold
        state["law"] = lawfulness()
        # 入力欄と送信ボタンは表示の言語で字が変わる（日本語 `ここに入力…`・`send`、英語 `Enter text...`・`Send`）
        boxes = [n for n in find("TextInput")
                 if any(word in (getattr(n, "hint_text", "") or "") for word in ("入力", "Enter text"))]
        say("input boxes {}".format(len(boxes)))
        boxes[0].text = ARGS["text"]
        button = find("Button", "send") or find("Button", "Send")
        say("send buttons {}".format(len(button)))
        click(button[0])
        return 5.0

    def report():
        say("gold {} -> {} ({:+d})".format(state["gold"], app().player.gold,
                                          app().player.gold - state["gold"]))
        say("lawfulness {} -> {}".format(state["law"], lawfulness()))
        say("choices {}".format(choices()))
        return 0.2

    Steps(say, [send, lambda: "wait", report], timeout=ARGS.get("timeout", 400)).start()
