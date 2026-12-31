# `415_party_click_menu`: Clicking a companion lets you talk or watch from afar

Clicking a companion's card at the bottom right opens a small menu instead of starting a conversation at once.
The menu shows the companion's portrait, level, HP, current status effects, relationship and affinity.

| Button | What it does |
|---|---|
| Talk | Starts a conversation as before |
| Watch | Lets you see what the companion is doing without being noticed |
| View status | Opens the screen with that companion's status. Appears only with `416_npc_status` |
| Close | Does nothing |

## Watching

- The companion does not speak to you. Two or three sentences describe their actions, gestures and expression, to suit the place, what has just happened, their personality and their condition
- When you choose "Talk" or speak to them from the text box, they notice you for the first time and it becomes a normal conversation. What you saw while watching is part of the conversation
- If you choose "Finish" without saying anything, it is not kept in their memory or in the number of times you have talked
- If you load a save made while you were watching, you carry on from there

It also works during a quest.
During a battle, in the middle of a conversation, while another window is open, and while text or a reply is on its way, the menu does not open and the game behaves as it did before.

| Setting | Meaning |
| --- | --- |
| Show the portrait in the menu | Off: a smaller menu without the portrait |
| Describe what they are doing | Off: only a line saying they have not noticed you appears, with no wait for the AI to write. "Keep watching" does not appear |
| Show the other buttons while watching | Normally only "Talk" and "Finish" appear. On: the buttons of a normal conversation, such as transferring items, and "Keep watching" appear too. "Keep watching" describes them again a little later, and you can choose it as many times as you like |

## Troubleshooting

| Symptom | What to do |
|---|---|
| You chose to watch, but the companion spoke to you | The model did not follow the instruction. Choose "Finish" and start again from the card |
| "You lost sight of them for a moment" appears | No reply came from the model. Choose "Keep watching" again |

<!-- ja-source: 0=da39a3ee5e 1=7124c3b235 2=27ee0eb97f 3=8ad96ba1d7 -->
