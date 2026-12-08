# `306_party_train_exp`: Party members grow from inn training too

When you spend months on training at an inn and gain experience, the party members with you gain the same amount.
After the protagonist's experience gain is shown, a line such as "... spent the same time training and gained experience." is shown,
and if a level is gained, that is shown too.
Training taught mainly at a facility is treated the same way.

| Setting | Meaning |
| --- | --- |
| Share exp from training at the inn | Default ON |
| Share exp from training at a facility | Default ON. When OFF, only inn training counts |
| Share exp from resting too | Default OFF (resting is not training) |
| Share ratio | Default 1.0 (the same points as the protagonist). `0.5` gives half |
| Announce companion level-ups | Default ON |
| Announce the exp gain as well | Default ON. One line is shown even on occasions when no level is gained (at high levels, one training session does not raise the level) |

## Troubleshooting

| Symptom | What to do |
|---|---|
| Training gives no experience to party members | Nothing is shared unless a party member is with you (hire one first). If one is with you and nothing is shared, look at `out\party_train_exp.log`. If `shared 0 gain(s)` and `WARN` appear, the game handed out the experience by another route that time |

<!-- ja-source: 0=da39a3ee5e 1=f4846e97d3 2=ef903570fd -->
