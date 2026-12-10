# `401_battle_character_context`: Show the battle referee your companions' characters and equipment

In this game's battles, an AI referee looks at every attack and returns a description and a ruling
(`GAME.md` §2.10). What that referee knows is mostly about the player and the enemies,
and it knows almost nothing about who the party members fighting alongside you are.
So companions get drawn as supporting characters with only a name, their way of speaking slips back to plain,
and they fight in ways unrelated to the weapon you handed them.

This MOD adds one introduction of your companions to the end of the text sent to the referee. The form is this (values are examples):

```text
【Party Member Combat Information】
For party members, refer first to the following character and equipment information.
- party_member: Glenn the Iron Fist
  HP: 576/576
  weapon: Iron Tower Shield (countless nicks remain on the warped rim)
  profile: Once a renowned knight, now a man who holds his shield in the mud.
  speech_style: Taciturn and blunt
```

If a companion switches weapons, the description changes, and if their way of speaking is set, they speak that way during battle too.
It does not add the player's own information (the game already passes it).
However, when the equipment slots MOD is installed, it adds only the protagonist's equipment (see the next section).

## When the equipment slots MOD is installed

If the equipment slots MOD (`333_equipment_slots`) is installed, equipment is written not as the 2 lines `weapon` / `wearable`
but as one line per part (version 8). The part names are those of the equipment slots MOD (`right_hand`, `left_hand`, `head`, `body`, `arms`, `legs`,
`accessory1`, `accessory2`), and attributes are separated onto the line right after the text, as in `right_hand_attributes`.
The items being worn are asked from the loader's integration API `equipment.gear` (`TECH.md` §3.3.6).

```text
【Party Member Combat Information】
player is the protagonist. The items worn in the equipment slots are listed per part (the game's weapon / wearable are a part of this).
- player: <player name>
  head: Leather Helm (well worn)
  right_hand: Steel Sword (heavy)
For party members, refer first to the following character and equipment information.
- party_member: Glenn the Iron Fist
  HP: 803/992
  right_hand: Iron Tower Shield (countless nicks remain on the warped rim)
  accessory1: Silver Ring (dull)
  profile: …
```

- The protagonist's entry (`- player:`) has only the equipment lines, and carries no HP or character (the game passes them).
  The game passes only one weapon and one armor piece, and the other parts are invisible to the referee
- The protagonist's entry also counts toward the number of people in the budget (6,000 characters are divided between the companions and the protagonist). The N in `appended N character(s)` in the log is the number of companions
- A character who does not use the equipment slots (the integration API has no answer) is written with `weapon` / `wearable` as before
- Items in the equipment slots are not in the inventory dictionary, so they cannot be looked up from the ids in `equipments`

## A companion's turn is the companion's action

On a companion's turn, a description sometimes came out as if the protagonist had attacked (it was more likely the more conspicuous the protagonist's equipment was).
Only on a companion's turn, a rule, "only this companion acts this time", is added to the end of the introduction.
It is not added on the protagonist's or an enemy's turn.

```text
【This turn's actor】
Only 'Glenn the Iron Fist' acts this time. The narration describes the actions of 'Glenn the Iron Fist' as the subject. Do not describe attacks or actions of the player (<player name>) or other members (keep them to being present on the field).
```

## How it works

- It adds only to the battle referee (the 9 kinds of `referee_*`). It does not touch other LLM processing such as conversation or generation
- Whether you are in battle is decided by `in_battle`, as normalized by 107_fix_battle_flag_stuck.
  Boss battles and the colosseum are both caught by this flag
- For character, speech style and equipment, the current values (runtime) take priority, and only the missing items are filled in
  from the saved dictionary that the game itself read at load. This cache is discarded when you return to the title
  (so that character information is not carried over to another save)
- Equipment is written as `weapon: name(description)` to match the game's notation, and attributes such as attack power are
  separated onto another line

## There is a size limit

The referee is called for every move, so this introduction is sent every turn.
Without a limit, up to 20,000 characters per person would be included on every move, so limits are placed on both each item and the whole.

| Item | Limit (characters) |
| --- | --- |
| profile | 800 |
| personality | 500 |
| speech_style / tactics | 400 |
| traits / status | 300 |
| job | 200 |
| Equipment name / description / attributes | 120 / 400 / 300 |

6,000 characters in total for everyone is the guide. It is divided by the number of people, and overflow is cut from the items at the end
(at least 900 characters per person are kept, so it never ends up as only the name and HP).
The order is the priority as it stands, and what remains is name and HP, then equipment, then character and speech style.

## It does not touch the numbers

It does not add attack power or defense directly to damage. Equipment matters only as material
for the referee to decide the description and the ruling. If `319_battle_tactics` is installed,
the referee's ruling becomes the share of damage as it is, so a description of good equipment pushes up the ruling,
and reaches the numbers indirectly.

## Troubleshooting

| Symptom | What to look at |
| --- | --- |
| You want to check that the supplement is included | `out\battle_character_context.log`. Each time it is added, `appended N character(s), M chars` appears. The actual text is at the end of the user message in the newest JSON in `output_data\<世界>\<PC>\referee_*\` (`<world>\<PC>`) (if the world name cannot be resolved, it goes into `unknown\unknown\`) |
| `appended 0 character(s), 29 chars` appears | The normal record for a battle with no companions. It only says "no party members" (if the equipment slots MOD is installed, the character count rises by the protagonist's equipment entry) |
| A companion's equipment shows only `item_id=…` | The equipment slots MOD is installed and this MOD is version 7 or earlier. Version 8 writes per part |
| `WARN cannot resolve party member` appears | The roster has the id but the entity cannot be looked up. The location of the roster also appears on the same line, so report with that line attached |

<!-- ja-source: 0=da39a3ee5e 1=ff74e2db34 2=f37bc31b61 3=544d6cf336 4=75b0afc435 5=ce7036c37d 6=8ff7eba3a6 7=56ac2deb03 -->
