# `216_probe_llm_overlap`

Counts multiple sending of LLM requests inside the process (how much the queue waiting caused by `--parallel 1` of `127_` happens in real play). Local llama.cpp path only. From version 3, it also leaves the character count of the `chat` response, the reason it stopped and exceptions, one line each, and for runs over 60 seconds it also records the tail of the response (to see why quest generation takes 100 to 120 seconds, fails, and is resent by the game)

<!-- ja-source: 0=da39a3ee5e 1=059ed777c0 -->
