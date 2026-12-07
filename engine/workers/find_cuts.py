"""Runs in tools/py: find_cuts.py video out.json threshold   -> {cuts: [seconds], duration, method}
Adaptive detector: a cut is a jump compared with the frames around it, so a low threshold catches white-on-white cuts without counting camera moves."""
import json, sys
from scenedetect import AdaptiveDetector, open_video, SceneManager
v = open_video(sys.argv[1]); m = SceneManager(); m.add_detector(AdaptiveDetector(adaptive_threshold=3.0, min_content_val=float(sys.argv[3]), min_scene_len=8))
m.detect_scenes(v); s = m.get_scene_list(start_in_scene=True)
json.dump(dict(cuts=[round(a.seconds, 3) for a, _ in s[1:]], duration=round(s[-1][1].seconds, 3) if s else 0, method='scenedetect'), open(sys.argv[2], 'w'))
