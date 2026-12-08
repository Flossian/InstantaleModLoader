# `204_probe_prompt_bloat`

Measures three prompt-bloat behaviors (EVENTLOG / DEDUP / sidecar launch), and for each local LLM request the prompt and output token counts and context length overflow. Each llama-server launch leaves one `SIDECAR launch` line, and the number of servers already alive before it (`alive_before`) shows multiple launches

<!-- ja-source: 0=da39a3ee5e 1=adc43d106d -->
