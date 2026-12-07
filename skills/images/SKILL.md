---
name: images
description: "Plan and make the pictures of a Delta episode: cast, shot list, character versions, checking that every picture matches its name, the user's own reference pictures, and all scenes in Google Flow. Use it when the user talks about characters, references, scenes or images of an episode (\"this character is wrong\", \"make it taller\", \"use my picture\"), or when an episode stops at scenes, characters or images."
---

# Cast, scenes, characters, images

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

## 1. Cast and shot list (you write them)
`delta brief epXX cast`, write, `delta put epXX cast FILE`. Then the same with `scenes`. A long shot list can be split over several files: `delta put epXX scenes a.json b.json`.

The `form` of a cast member decides what its reference picture shows. A cursed mask is an `object`: called a creature, it would be drawn as a person wearing it. An open container is an `object` too, and stays empty unless its description says what is inside.

## 2. Character versions
`delta run epXX` makes 3 versions of each in Google Flow. The first time, the user signs in once: `delta login`.

**Look before you ask.** `delta check epXX` fails when ids, names, files and Flow titles do not match, and lists the pictures nobody has looked at. Open each one and compare it with its description:
- `ID_v1=ok` shows that subject, alone
- `ID_v2=warn:"background not white"` right subject, small problem
- `ID_v3=bad:"a person wears the mask"` another subject, or extra figures

`delta check epXX ID_v1=ok ID_v2=warn:"..." ID_v3=bad:"..."` saves it, and Delta Studio shows it. A picture marked bad cannot be approved by accident. This matters because every scene copies the approved picture: one wrong reference spoils dozens of images.

Then the user picks, in Studio or with `delta pick epXX characters ID=2 OTHER=1`.

**They like none of them:**
- `delta cast epXX --only ID --notes "taller, red coat"` makes 3 new versions and keeps the old ones. Look at them too.
- `delta upload epXX ID picture.png` makes their own picture the approved reference. It should show the subject alone on white, and they need the right to use it.

## 3. All scenes
`delta images epXX` (or `delta run epXX`), in the background: it can take an hour or more. It can be stopped and started again, and never makes a picture twice. Scenes are only made with approved characters. To try it first: `--limit 5`, and look at the result.

`doc` shots (a letter, a screen, readable text) are not made in Flow, because image models write nonsense letters. Make them with HyperFrames or PIL as `images/gen/<scene id>.jpg` at 1920x1080. If you skip them, tell the user which shots are missing.

## When Flow stops
A captcha, a sign-in page, a notice or "limit reached" is for the user: say what to do in the Chrome window, then run again. The engine reads Arabic and English Flow pages and opens any other language in English. If Google renamed a button, fix the label in `${CLAUDE_PLUGIN_ROOT}/engine/flow_ui.json`.
