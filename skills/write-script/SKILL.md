---
name: write-script
description: "Write the voiceover script of a Delta episode in the chat: outline, two full versions, checks, and the user's pick. Use it when the user says \"write the script\", \"rewrite the intro\", \"make the script shorter\", or when an episode stops at the script stage."
---

# Script

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

1. `delta brief epXX script` prints the idea, the title, the length, the channel's rules and its style guides. Follow them: they are the user's taste.
2. Check the facts you are not sure about. A wrong fact in a video cannot be fixed after upload. If it is a legend or a theory, the script says so. If the source needs credit (for example CC BY-SA), tell the user.
3. Write the outline for yourself, then each version in its own `.txt` file, with UTF-8 encoding.
4. `delta put epXX script FILE1 FILE2`. It refuses headings, lists and stage directions (the voice would read them aloud), and a length far from the target.
5. Tell the user in two lines how the versions differ. After the pick: `delta pick epXX script N`.

## What the engine needs from the text
- One spoken sentence or short group per line. Each line becomes one to three pictures, so a line of more than about 25 words is hard to illustrate.
- Every item starts with a line like `Number one. The Giant Squid.` The chapters, the grid and the thumbnail are made from these lines.
- Write numbers and symbols the way they are spoken.

## Changes after the voice exists
The voice, the timings and the scenes follow the script line by line. Changing `script.txt` later means making the voice again, so ask before you do it.
