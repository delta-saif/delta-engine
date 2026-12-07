---
name: metadata
description: "Write the YouTube title, description with chapters, tags and credits of a Delta episode. Use it when the user asks for a description, tags, chapters, credits, SEO text, or says the video is ready to upload."
---

# Title, description, tags

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

1. `delta brief epXX meta` prints a draft with the real chapter times (from the voice) and the credit lines.
2. Write the JSON file: a hook in the first two lines (they show before "more"), then the chapters and every credit line word for word. Credits can be a license condition, so `delta put` refuses a description without them.
3. `delta put epXX meta FILE`. The title must stay under 60 characters, the tags under 500.
4. Give the user the text ready to paste, and the path of the thumbnail. Delta Studio shows it with copy buttons.

The chapters fit the build. If the user moved clips in CapCut, the times must be checked again. Uploading is done by the user. Remind them of YouTube's "altered content" question when pictures or voice look or sound real.
