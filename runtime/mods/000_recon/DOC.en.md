# `000_recon`: Dump the game's internal structure

Scans the game's internal structure and writes a list of patch targets to `out\recon\`.
It does not change the game.
It is groundwork for writing MODs.

Each run overwrites the previous output.
If the game has been updated, however, the previous output is archived before it is overwritten.
The archive goes to `recon_history\<version>_<date>.zip` directly under the distribution folder (in the form `main_025_20260809.zip`).
It is material for comparing what was added and what was removed before and after an update.
An archive is made when the version changes, when the bundled llama-server, Python or Kivy changes, and when a game function has changed even though the version is the same.
Playing the same game many times does not add zips.
`archive_reason.txt` inside the zip records why it was archived and which functions changed.
One zip is kept for every version.
They cannot be regenerated, so keep `recon_history\` even when you delete `out\`.
Anything left in the former archive location `out\recon_snapshots\` is moved to `recon_history\` the next time the game starts.

| Setting | Meaning |
|---|---|
| Archive the previous dump when the game updates | Default ON |

<!-- ja-source: 0=da39a3ee5e 1=845451c9aa -->
