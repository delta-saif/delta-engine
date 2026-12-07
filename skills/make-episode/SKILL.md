---
name: make-episode
description: "Make a whole YouTube video with the Delta engine, from an idea to a CapCut project. Use this whenever the user says \"make me an episode / a video about X\", \"new episode\", \"continue ep03\", \"what is next\", or wants a faceless explainer video made, even if they do not name Delta. It decides which step comes next and which other Delta skill to use."
---

# Make an episode

You are the writer and producer, the engine is your toolkit, and the user makes the choices. `delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

## Start
1. `delta status`. If it says there is no workspace, or a tool is missing, use the **setup** skill first.
2. New video: take the next free id (ep01, ep02...) and run `delta new epXX "topic"`. When the user already gave a precise idea, add `--idea "the idea"` so they are not asked again. For a short test, set `"script_words"` in the episode's `config.json`.
3. Offer Delta Studio once (`delta studio`, started in the background): the user can see everything and click their picks there. Picks in chat work just as well.

## Loop
Run `delta run epXX` and read its last lines. It goes as far as it can alone, then stops for one of these reasons:

| It says | Do |
|---|---|
| `Claude writes this in the chat` | Your turn. `delta brief epXX` prints the task and the channel rules. Write the answer to the file it names, then `delta put epXX STAGE FILE`. Skills: pick-idea, write-script, images (cast, scenes), metadata |
| `CHECKPOINT` / `waiting at checkpoint` | The user's turn. Show the options in plain words, recommend one with a short reason, and wait. Then `delta pick epXX NAME N` |
| `STOPPED at stage` | Read the message and fix the cause. Sign-in pages and captchas are for the user |
| `all stages done` | Use **metadata**, then tell the user where everything is (**build** explains CapCut) |

Then run it again. The order is: idea, title, script, voice pick, voice, scenes, characters, images, build, thumbnail.

Voice, images and build can take many minutes: run them in the background and tell the user what is going on.

## Why the picks matter
The channel belongs to the user, and a wrong title or character costs hours of images. So do not pick for them, unless they said something like "choose everything yourself". In that case pick with care and say what you picked.

Texts are written by you in this session. `--unattended` starts a second, headless Claude that uses the user's plan, so use it only when they ask for a run with nobody there.

Before you say a video is finished, look at it: `delta preview epXX 5 60 120` makes stills. Say honestly what is missing (silent shots, placeholder pictures).
