# `114_ui_input_focus`: Return focus to the input box after free input

Every time you sent free input, the focus left the input box,
and you had to click again before typing your next line.
This MOD lets you keep typing after sending.
Focus returns whether you send with Enter or press the send button.
It does not touch the contents of the input box or the way sending works.

While waiting for the LLM's response the game blocks input, so focus is not returned during that time; it returns the moment the response arrives.
It does not steal focus while another window is open or while you are typing in another input box.

| Setting | Meaning |
| --- | --- |
| Restore focus whenever it is lost | Default ON. Focus returns to the input box after sending, and also when you touch anywhere on the screen. If you turn it OFF, only the next item takes effect |
| Restore focus when the reply arrives | Default ON. Returns focus the moment the response arrives and input is unblocked |
| Delay before restoring focus (seconds) | Default 0.05. If focus drops again right after returning, raise it to 0.1 to 0.2 |

Because focus is always in the input box,
other keyboard operations become harder to trigger.
In that case, turn `Restore focus whenever it is lost` (`フォーカスが外れたら戻す`) OFF, and focus returns only after sending.
Which input box is targeted is shown in `out\input_focus.log`.

<!-- ja-source: 0=da39a3ee5e 1=57d3a33fd8 -->
