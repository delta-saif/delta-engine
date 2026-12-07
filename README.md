# Delta Engine

Make faceless YouTube videos by talking to Claude. You say what the video is about and make the choices. Claude writes the texts and runs the engine, which makes the voice, the pictures, the CapCut project, the thumbnail and the description.

| Episodes | Stages | Pick an idea | Pick a script |
|---|---|---|---|
| ![Episode list](docs/studio-episodes.png) | ![The ten stages of an episode](docs/studio-stages.png) | ![Video ideas to choose from](docs/studio-ideas.png) | ![Two script versions to choose from](docs/studio-script.png) |

*Delta Studio with two sample episodes.*

## Quick start

You need [Claude Code](https://claude.com/claude-code), Python 3.12 or newer and Windows 10 or 11 (see [Limits](#limits)).

```
claude plugin marketplace add delta-saif/delta-engine
claude plugin install delta@delta-engine
```

Start Claude Code and type `/delta:setup`. Claude makes your workspace, installs what is missing (it asks first) and helps you with the optional keys. Then say:

> Make me an episode about deep sea giants

## How it works

| Step | Who |
|---|---|
| 1. Idea | Claude proposes, you pick. With a YouTube key: proven ideas from channels like yours |
| 2. Title | Claude writes, you pick |
| 3. Script | Claude writes two versions, you pick |
| 4. Voice | You pick a voice once. Kokoro speaks it on your PC |
| 5. Scenes | Claude plans every shot to the timing of the voice |
| 6. Characters | Google Flow draws 3 versions, Claude checks them, you pick, change them or upload your own |
| 7. Pictures | Google Flow draws every scene with the approved characters |
| 8. Build | The engine makes the CapCut project: camera, captions, sounds, music |
| 9. Thumbnail | Three variants, you pick |
| 10. Description | Claude writes it, with chapters and credits. You export and upload |

You can stop at any time and say "continue ep01" later.

| Command | |
|---|---|
| `/delta:new [topic]` | start a video |
| `/delta:run [ep01]` | continue until you have to choose something |
| `/delta:status` | where every video stands |
| `/delta:setup` | set up or repair |

**Delta Studio** is the app that shows it all: episodes, characters, sounds and picks. Say "open Delta Studio".

## Your files

Everything of yours is in your workspace (default: the `Delta` folder in your home folder), never in the plugin, so updates do not touch it.

- `channels/my-channel/` is your channel: look, tone, voice, rules, prompts. It starts as a neutral example. Ask Claude to make it yours.
- `episodes/ep01/` is one video.
- `library/` holds your sounds and music. You can also point to a folder you already have: "use my sounds in D:/Sounds".
- `.env` holds your keys. Paste them there yourself, never in a chat.

## Keys (all optional)

| Key | Gives you |
|---|---|
| `YOUTUBE_API_KEY` | the radar: videos that did 3 times better than their channel |
| `GEMINI_API_KEY` | Gemini voices, about 10 free requests a day |
| `FREESOUND_API_KEY` | sound effects, only CC0, with author and link saved |

**Freesound and money:** Freesound handles commercial use of its API case by case. If your videos earn money, read [their API terms](https://freesound.org/help/tos_api/) and ask them first.

## Limits

- The CapCut part was tested on one Windows 11 PC. macOS and Linux are not tested. CapCut can change its project format at any time.
- Pictures are made by controlling Google Flow in a Chrome window you are signed in to. Google can change the page, show a captcha or limit your account. Check that Google's terms allow your use. Arabic and English pages were tested; other languages are opened in English.
- "Document" shots (letters, screens with readable text) are not drawn by Flow. Claude can make them separately, otherwise those shots stay black.
- Exporting from CapCut and uploading to YouTube are done by you.
- Claude works with your Claude plan. Long scripts and shot lists use a good part of it.
- You are responsible for what you publish: facts, rights, and YouTube's rules for AI content.

## Without the plugin

```
git clone https://github.com/delta-saif/delta-engine
cd delta-engine
python engine/boo.py init
python engine/setup_tools.py --check
claude --plugin-dir .
```

`python engine/boo.py help` lists all commands.

## For developers

- `python -m unittest discover tests` runs the tests (needs `pillow`, `numpy` and `fastapi`; no network, no keys).
- `python scripts/release.py` exports a clean copy to `dist/delta-engine` and stops if it finds personal data.
- `engine/` the tools, `skills/` and `commands/` what Claude reads, `studio/` the app, `examples/channel/` the channel new users get.

## License

[MIT](LICENSE). The tools that setup installs keep their own licenses, listed in [skills.json](skills.json). Two to know: Remotion (used for Shorts captions) is free only for individuals and small companies, and the fonts in `studio/web/fonts` have their own license file.
