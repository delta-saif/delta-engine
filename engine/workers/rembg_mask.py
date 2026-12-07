"""Runs in tools/py: rembg_mask.py picture mask.png model"""
import sys
from PIL import Image
from rembg import new_session
src, out, model = sys.argv[1:4]
new_session(model, providers=['CPUExecutionProvider']).predict(Image.open(src).convert('RGB'))[0].convert('L').save(out)
