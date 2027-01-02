# `357_world_map`: World map

Open the map with "World Map" in the mod list at the bottom left of the screen.
The map is made automatically, once per world.
You can also replace it with a picture of your own.

## How to use

- The first time you open it, "Making the map…" is shown. You can close it while you wait. When the map is ready, it appears on the open screen
- Press a town to see its description, its recommended Lv, the route from where you are and the neighboring towns in the right panel. The route is also shown in gold on the map
- While you are at a quest's destination, your location is marked at the town that posted the quest
- Press "Remake" to choose how to remake the map in the right panel
  - Keep the towns in place: town pictures and positions stay the same, and the land and roads around them are drawn anew. The AI is not called. If the number of towns has changed, they are laid out anew
  - Remake everything: the AI chooses the town pictures again and a different map is drawn. The towns are also laid out anew
- A road opened later appears when you open the map again. It is drawn around the pictures of other towns. To fit the forests and houses to the road as well, redraw with "Keep the towns in place"
- Press "Style" to choose how the map is drawn in the right panel. The towns stay where they are and the AI is not called. The style is remembered for each world
- Press "World Map" again, or ×, to close it

When the AI cannot answer, the pictures are chosen from the words in the descriptions of the world and the towns.

## Styles

| Name | Look |
|---|---|
| Illustrated | A map of pictures: towns, mountains, woods and rows of houses. This is the one shown first |
| Simple | A map without pictures of buildings. Colors and contour lines show the height of the land, small symbols show mountains and trees, and circles show towns |
| Hologram | A map seen from straight above, drawn in blue light on a grid of hexagons. Towns are block plans, laid out differently for castles, skyscrapers, harbors, ruins and so on |
| Engraving | The same pictures as Illustrated, as line art printed in one ink on old paper |
| Star chart | A map like the constellations of the night sky. Towns are stars and roads are golden lines |

A style takes a few seconds to draw the first time you choose it.
Styles you have drawn once are switched to right away.
"Remake" draws in the style you have chosen.

## Using your own picture

1. Press "Open picture folder" on the map screen (the folder is `state\world_map\<world name>\`)
2. Put your picture in that folder under the name `map.png` (`map.jpg`, `map.jpeg` and `map.webp` also work)
3. Open the map again

As long as the picture is there, it is the one shown.
The AI is not called and no map is drawn. "Style" and "Remake" do not appear either.
If the towns are in the wrong places, press "Move towns" and drag them to match the picture. It is saved each time you let go.
Delete `map.png` or give it another name to go back to the map made automatically.

The game draws the town names, the roads and your location on top, so prepare a picture without writing or roads.
Any size and proportions will do (a picture whose longer side is over 4096 is shown scaled down).

### Using the automatic map as a draft

Choose "Illustrated" under "Style", then give `made.png` in the same folder to an image generation AI and have it redrawn. You get a better picture with the towns still in the right places.

    Redraw the attached map as a single hand-drawn world map, keeping the same composition.
    Do not change the position or size of the towns, mountains, woods and water.
    Do not draw any writing, roads, markers, frames or legends.
    Output it at 1536 wide by 1024 high.

### `map.json`

The file written by "Move towns". You can also edit it by hand.
Positions are fractions, with the top left of the picture as 0, 0 and the bottom right as 1, 1.

| Item | Content |
|---|---|
| `towns` | For each area id: the center `x`, `y` of the town's picture, its size `w`, `h`, and the name of its faction `group` |
| `groups` | The `name` and `color` of each faction. They are listed at the top of the screen, and the left edge of each town's name tag takes the color. If written, they take priority over the factions of `339_town_factions` |
| `roads` | Points a road passes through. The key is `smaller id-larger id`, and the points run from the town with the smaller id. Roads not listed are drawn straight, or bent around the picture of another town in their way |
| `dark` | Set to `true` to draw the roads in a light color that suits a dark picture |

<!-- ja-source: 0=da39a3ee5e 1=ba4c21c9fc 2=4dd6e7ddda 3=1ee2469bf9 4=d3e366f1bc 5=f6de4d4623 6=94a345c31f -->
