---
name: voice
description: "Make the voiceover of a Delta episode and its word timings: free local Kokoro voice by default, Gemini voices as an option. Use it when the user wants to hear or change the voice, says \"make the voiceover\", \"the voice sounds wrong\", \"use Gemini\", hits a TTS quota, or when an episode stops at the voice pick or voice stage."
---

# Voice

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

- **Kokoro** (default): runs on this PC, free, no key, no limit.
- **Gemini** (optional): needs `GEMINI_API_KEY` in `.env`, about 10 free requests a day. Switch one episode with `"tts_backend": "gemini"` in its `config.json`, or the whole channel in `profile.json`. Change it before the voice is made: one episode never mixes two voices.

## Steps
1. `delta run epXX` makes short samples of three voices. The user listens in Delta Studio, or opens the files it lists. You cannot hear them, so do not judge the sound.
2. `delta pick epXX voice N`. It becomes the channel voice, and later episodes skip this step (`delta run epXX --new-voice` asks again).
3. `delta run epXX --until voice` makes all parts, joins them and writes the timings (`vo/words.json`, `vo/starts.json`). Finished parts are never made again, so a stopped run just continues.

## Problems
- Gemini quota reached: continue tomorrow (the finished parts are kept), or `delta voice epXX --local`, which makes every part again with Kokoro. Let the user choose.
- A name is pronounced badly: spell it the way it sounds in `script.txt` before the voice is made. Captions show that spelling, so tell the user.
- `delta vocheck FILE.wav` measures if a long take gets faster, quieter or higher towards the end.
