# `414_quest_dungeon_route`: Quest locations are visited in order and the final boss waits at the last one

A quest area has several locations lined up in order beyond its entrance.
In the unmodified game the AI decides on every turn where the party moves next, and nothing tells it to follow that order.
So a quest can skip locations, go back to an earlier one, stay put when you write an action that moves on, or bring out the final boss and end before the last location is reached.

In a quest with two or more locations besides the entrance, this MOD works as follows until the last location is reached.

- While a next location remains, the choices get one more entry at the top, the go-on choice.
  The AI words it to fit the scene, such as "Go deeper into the hole".
  When the AI did not write one, and right after loading a save, it reads "Go on to the next location".
  On a turn where you choose it, the party always moves to the next location, whatever the AI answers.
  A battle or an event at the new location happens as in the game
- On a turn where the AI moves the party on its own, the destination becomes the next location in order.
  No location is skipped and the party never goes back
- Actions that do not move, such as "look around" or "loot", keep the party where it is.
  You can act at one location for as many turns as you like
- A turn where the AI tries to bring out the final boss before the last location becomes a turn where nothing happens.
  The text becomes the single line "Staying alert, you look to the way ahead.", and no party member speaks.
  The same goes for a turn where you only picked a choice and the AI tries to return while the final boss remains
- A final boss that appears on the turn the party moves to the last location goes through.
  You meet it right as you arrive
- Once the party is at the last location, what the AI decides is left alone.
  The final boss appears here.
  However, while the final boss remains, a turn where the AI tries to take the party back to an earlier location keeps it where it is
- Once the final boss is the only battle left, the AI is told that the final boss is at the last location, on the turn the party moves there and on the turns after it arrives.
  Even if the quest's description puts the final boss somewhere else, you can meet it at the last location.
  The AI is not told this while other battles remain
- While a next location remains, the AI is told that, apart from the text of the go-on choice, it must write only actions on the spot as choices, and not moving or going on.
  The only choice that moves on is the go-on choice, and the others are actions on the spot such as "Look around".
  The AI is also told the order of the locations and which one is next
- If the AI ignores this and writes a choice that only says to move on, such as "Go on" or "Press onward", or a choice with the same text as the go-on choice, it is merged into the go-on choice.
  A turn where you type "Go on" in the input box is treated the same as choosing the go-on choice
- If the AI writes, besides the go-on choice, a choice that says how or where to go, such as "Advance carefully" or "Go deeper into the tower", it stays as it is.
  When you choose one, the AI decides what happens, and if the party moves, the destination is the next location in order
- Choices in the middle of an event (such as "Avoid the trap and go on") are left as in the game
- If the AI offers a choice that is just a location's name, that choice is removed
- If several copies of the same final boss appear in the final boss battle at the last location, they become one, placed in the centre

It does nothing in a quest with only the entrance and one location.
If you write a free action to go back to an earlier location, the party still moves to the next location in order.
To give up the quest (retreat), write so in the input box.
While the final boss remains, a turn where you only picked a choice and the AI answers with a retreat or a return becomes a turn where nothing happens (at the last location too).
A retreat on a turn you typed yourself goes through as in the game.
If the AI answers with a return instead, it goes through as a retreat.

## Settings

- Show the destination on the go-on choice (`SHOW_PLACE`): off by default.
  When on, "(name)" is added after the text of the go-on choice

It can be used together with `412_` (remaining minibosses are fought before the quest's final boss).
Before the last location this MOD holds the final boss back first; once the party is at the last location, `412_` brings out the miniboss first.

## Troubleshooting

- Whether it worked: `out\quest_dungeon_route.log` gets lines such as `move_to '<original destination>' -> '<next location>'` or `encounter_final_boss held`
- The go-on choice does not show: you are at the last location, the quest has only one location, or a battle or event is in progress
- You reached the last location but the final boss does not appear: while other battles remain, those tend to come first.
  Even when only the final boss is left, the AI is the one that brings it out, so it can take a few turns.
  Choose an action that heads further in, or write a free action that says you look for the final boss
- Choosing it does not move the party: a `passed:` line in the same log gives the reason.
  `is not a destination this turn` means the game did not accept the next location as a destination on that turn
- The final boss appeared before the last location: a `passed:` line in the same log gives the reason
- You cannot retreat: retreats from a choice are stopped. Write in the input box that you retreat
- Other choices that move on show beside the go-on choice: the AI ignored the instruction on that turn.
  On a turn where the instruction was replaced, the same log gets a `choices instruction replaced` line

<!-- ja-source: 0=da39a3ee5e 1=e5dfc54277 2=17e1575f55 3=b08c72494d -->
