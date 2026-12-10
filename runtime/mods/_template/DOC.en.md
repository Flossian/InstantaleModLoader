# `_template`: Template for a new MOD

Write here what changes from the player's point of view (TECH.md §2.7).
`docs\MODS.md` is a collection of this file from each MOD, assembled by `tools\build_mods.py`.

If the name on the first line does not match the folder name, the build stops.
After you copy it and give it a number, rewrite this too.

When assembled, the headings go down two levels (`#` → `###`, `##` → `####`),
so write the subheadings inside with `##`.

Write the English description in `DOC.en.md` in the same folder (it is bound into `docs\en\MODS.md`).
A MOD whose screen text or prompts are written in English adds `"source_lang": "en"` to `mod.json` (TECH.md §5.17).

A MOD with settings puts them in a table. Write the same things as `settings` in `mod.json`,
in the player's words (this template has no settings).

| Setting | Meaning |
| --- | --- |
| (the `label` text) | The default value, and what changes when you change it |

## When something goes wrong

Write what to look at when it did not work.
If you can write down to which log in `out\` and which line, a report becomes material as it is.

| Symptom | What to do |
|---|---|
| Nothing appears in the log | The `applied` line in `out\modloader.log`. Whether the MOD was loaded |

<!-- ja-source: 0=da39a3ee5e 1=2c018b38c6 2=9153f09a68 -->
