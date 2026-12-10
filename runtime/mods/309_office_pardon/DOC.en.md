# `309_office_pardon`: Pay a fine at the town office to clear your bounty

> Disabled because `336_crime_overhaul` merged it.
> It is loaded only in debug mode (README, "Debug mode").
> The "Clear bounty at the office" function of 336 shows the same choice (the DOC.md of 336). The setting values are carried over to the `PARDON_*` settings of 336.

If you are wanted in that land (lawfulness below 0),
the town office's choices include `Pay the fine and clear the bounty` (`罰金を納めて手配を解く`).
When you press it, it shows the amount and asks for confirmation, and if you pay, the lawfulness returns to the normal value (10).

```text
[Office]  Browse jobs / Issue citizenship / Pay the fine and clear the bounty (10,000G) / Leave / Talk
                                              ↓
                        Pay 10,000 Gold / Never mind
                                              ↓
                        Money -10,000 / The bounty in this land was cancelled
```

It handles only the bounty in the area you are currently in.
Bounties are attached separately to each land, so you pay for another land's bounty at that land's office.

The fine is 1000 Gold per lawfulness (default).
At lawfulness 3, it is 3,000 Gold.
If you do not have enough money, nothing happens (money and lawfulness do not change).

| Setting | Meaning |
| --- | --- |
| Fine per wanted point | Default 1000. With 0, the bounty is cleared for free |
| Wanted below this lawfulness | Default 0 (a criminal if the lawfulness is below 0). The fine is decided by the difference from this value |
| Lawfulness after paying | Default 10 (the game's normal value). Entering a value lower than the current one does not lower it. If you enter a value lower than "Wanted below this lawfulness", it is raised back to that so that the bounty is cleared |
| Mention the bounty on arrival | Default ON. One line is shown only while you are wanted |

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The choice does not appear when I enter the office | It does not appear if you are not wanted in that land (lawfulness 0 or above). If it does not appear even though you should be wanted, look at `out\office_pardon.log`. If there is not a single `offer:` line, the way the lawfulness is held is different in your version of the game, so please report it with this log attached |
| It does not appear during a conversation | It is not shown during conversations, battles, or shopping. It appears once the conversation ends |
| I paid, but it was back to the previous state when I played next | The game was closed before it saved. The fine was undone along with it, so you lose nothing (this MOD does not write saves) |
| A bounty in another land does not disappear | By design. Bounties are per land and can be cleared only at that land's office |

<!-- ja-source: 0=da39a3ee5e 1=c7adf8bc0d 2=8668f33c8a -->
