"""Turns a render of the orb into the app icon: python packaging/make_icon.py home.png icon.ico"""
import sys

from PIL import Image, ImageDraw

shot = Image.open(sys.argv[1]).convert("RGBA").crop((66, 62, 234, 230))
big = shot.resize((1024, 1024), Image.LANCZOS)
mask = Image.new("L", big.size, 0)
ImageDraw.Draw(mask).ellipse((38, 38, 986, 986), fill=255)
big.putalpha(mask)
big.crop((38, 38, 986, 986)).resize((256, 256), Image.LANCZOS).save(
    sys.argv[2], sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
