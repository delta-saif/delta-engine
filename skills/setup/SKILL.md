---
name: setup
description: "Set up or repair the Delta engine: workspace folder, tools and models, API keys in .env, Google Flow sign-in, channel profile, Delta Studio. Use it on the first use of Delta, when the user says \"set up delta\", \"install\", \"doctor\", \"add my key\", \"it does not work\", or when any delta command reports a missing workspace, tool, model or key."
---

# Setup

Go step by step, in plain words. Many users have never used a terminal, so you run the commands. `delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

## 1. Workspace
Ask where the videos should live (default: a `Delta` folder in their home folder; pictures and models need about 5 GB). Then `delta init` or `delta init "D:/Delta"`. It only adds what is missing.

## 2. Tools
Python 3.12 or newer is needed. Show what would be installed, with `python "${CLAUDE_PLUGIN_ROOT}/engine/setup_tools.py" --check`, and sum it up (programs, Python packages, about 1 GB of models). Ask, then run it without `--check`, in the background. It takes a while, skips what exists and deletes nothing. `--only NAME` installs one thing. Only use `--big` if the user wants the 973 MB model.

## 3. Keys (all optional)
Tell them what each key gives, and let them decide:
- `YOUTUBE_API_KEY`: the radar, proven video ideas
- `GEMINI_API_KEY`: Gemini voices (the local voice needs no key)
- `FREESOUND_API_KEY`: free CC0 sounds. Freesound handles commercial use of its API case by case, so users who earn money with videos should read https://freesound.org/help/tos_api/

Open the `.env` file of the workspace for them (Windows: `notepad "PATH"`, macOS: `open -t`, Linux: `xdg-open`). They paste the keys there and save. A key in the chat stays in the history, so never ask for one, and never print or read the `.env` file. If they paste a key in the chat anyway, advise them to replace it with a new one.

## 4. Google Flow
`delta login` opens Chrome. The user signs in to Google themselves. Flow may need a Google plan or credits, depending on their country and account.

## 5. Check
`delta doctor` really tests every tool and key. Explain what is missing and fix it. Lines with `-` are optional.

## 6. Their channel
Ask for the channel name, the topic, the audience, the look and the tone. Write it into `channels/my-channel/profile.json` (name, `image_style`, `images.context`, `thumbnail`), `rules.md` and the prompts. Those files steer everything you write later. Keep the prompts' `{{...}}` fields.

## 7. Delta Studio
`delta studio`, in the background: episodes, pictures, sounds and picks in one window. On Windows `python "${CLAUDE_PLUGIN_ROOT}/studio/build_exe.py"` makes a desktop app with a shortcut, if they want one. After a plugin update it must be made again.

End with: "Tell me: make me an episode about ..."
