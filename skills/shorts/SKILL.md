---
name: shorts
description: "Cut vertical Shorts, Reels or TikToks with captions out of a finished Delta episode. Use it when the user asks for shorts, clips or vertical versions of an episode or wants to promote a long video."
---

# Shorts

`delta` means `python "${CLAUDE_PLUGIN_ROOT}/engine/boo.py"`. `delta home` prints the workspace, where episodes, channels and the `.env` file live.

Shorts are cut from the exported video, so the user exports the MP4 from CapCut first. Ask where the file is.

1. Choose 3 to 5 moments from `script.txt` and `vo/starts.json` (the start time of every line). A good one makes sense alone, opens with the strange part in the first second, lasts 20 to 50 seconds and ends on an answer or a loop back to its start. One short per item works well.
2. Show the list (time, first words, why) and let the user choose.
3. If the **viral-shorts-clipper** skill is installed (`delta doctor` lists it), use it for the cut and the animated captions. Give it your chosen times.
4. Without it, cut with ffmpeg. This puts the 16:9 picture over a blurred copy of itself:

```
ffmpeg -ss START -to END -i video.mp4 -filter_complex "[0:v]split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" -c:a aac out.mp4
```

Save to `episodes/epXX/pack/shorts/`. Check the first and the last frame of each clip: a cut in the middle of a word is the most common mistake. If clips came from a CapCut project the user edited, the times moved, so find them again in the exported file.
