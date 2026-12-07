---
name: thumbnail
description: "Make and choose the YouTube thumbnail of a Delta episode: three variants in 4K and in 1280x720 under 2 MB. Use it when the user asks for a thumbnail, a cover picture, A/B test variants, or wants the title word, colours or icons on it changed."
---

# Thumbnail

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

1. `delta run epXX --stage thumbnail` makes three variants in `pack/variants`: the title with one key word in colour, and a grid of round icons, one per item.
2. Open all three and check: can you read it at phone size, is every icon the right item, is no name cut off?
3. Show them to the user, recommend one, then `delta pick epXX thumbnail N`. The files land in `pack/thumbnail_4k.jpg` and `pack/thumbnail_720.jpg`. All three can go into YouTube's Test & Compare.

## Changes
- Icons: `"thumb_icons": {"The Giant Squid": "refs/approved/CR_SQUID.png"}` in the episode's `config.json`. Without it, the approved character with that name is used.
- Colours and fonts: `thumbnail` in the channel's `profile.json`.
- To make them again, rename `checkpoints/thumbnail.json` first, because options are made once and kept.

Yellow with black stands out in light and dark mode. White melts into a light page.
