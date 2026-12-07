---
name: build
description: "Build the CapCut project of a Delta episode (camera moves, captions, sound effects, music), find free CC0 sounds, preview stills, and install the draft into CapCut. Use it when the user says \"build the video\", \"put it in CapCut\", \"add sound effects\", \"use my own sounds\", \"the captions are wrong\", or when an episode reaches the build stage."
---

# Sounds, build, CapCut

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

## Sounds
The engine looks in this order: the workspace library (`library/sfx`, `library/music`), the user's own folders, then Freesound.
- Own folder: `delta library add "D:/My sounds"`. The files stay where they are. `delta library` lists the folders.
- Freesound (needs `FREESOUND_API_KEY`): `delta sounds epXX` fetches what the scenes ask for, CC0 only, and saves author, license and link. `delta sounds --search "door creak"` to look around. A simple key gives preview quality, which is fine under a voice.
- Nothing found: the shot stays silent and the build goes on. Say which ones.

Music is a list in the episode's `config.json`: `"music": [[0, "calm_piano"], [40, "dark_drone"]]` means from script line 0 and from line 40. Use files the user has the right to use.

## Build and look
`delta run epXX --stage build`, then `delta preview epXX 3 30 90 200` and open `build/preview.jpg`. Check the framing, the missing pictures and the captions before you offer it.

## Into CapCut (Windows)
1. The user makes an empty project in CapCut and closes CapCut. A draft written while CapCut is open gets lost.
2. Put that project folder in `capcut.target` of the episode's `config.json`.
3. Ask, then `delta install epXX`. It replaces the content of that project. The old draft is saved in its `_boo_backup` folder, but still make sure it is not a project they edited by hand.

Export from CapCut is done by the user.
