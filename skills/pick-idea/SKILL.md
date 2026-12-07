---
name: pick-idea
description: "Find and choose a video idea and a title with the Delta engine: proven ideas from the YouTube radar (videos that did 3x better than their channel), new ideas, and 10 short titles. Use it when the user asks \"what should my next video be\", \"find ideas\", \"check the radar\", \"competitor channels\", \"give me titles\", or when an episode stops at the idea or title stage."
---

# Idea and title

The idea decides how many people can be interested, so it deserves more care than anything after it. `delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

## Idea
1. With a YouTube key: `delta radar` (needs channels in the channel's `radar_channels.json`, like `[{"handle": "@SomeChannel"}]`; 10 to 20 channels of the same niche work well). A video at 3x its channel's average is a proven idea.
2. `delta brief epXX idea`. With 5 or more proven ideas it lists them and you write nothing. Otherwise it prints the task.
3. Write the JSON file and run `delta put epXX idea FILE`. Remake a proven idea in the channel's own way, with other items and another angle. Never copy a title or a script.

## Title
`delta brief epXX title`, write it, then `delta put epXX title FILE`. Titles of 60 characters or more are dropped. Simple words, main keyword first, and a question the viewer wants answered. The video must keep the promise of its title.

Show the options numbered, recommend one, wait for the user, then `delta pick epXX idea N` / `delta pick epXX title N`.
