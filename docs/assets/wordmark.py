"""word.py IN OUT : the wordmark on the sun"""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
def mark(im, tag=True):
    im = im.convert("RGB"); W, H = im.size; k = W/1280; S = 3
    f = ImageFont.truetype("Bagel.ttf", int(150*k*S)); f2 = ImageFont.truetype("Bagel.ttf", int(27*k*S))
    lay = Image.new("RGBA", (W*S, H*S), (0,0,0,0)); d = ImageDraw.Draw(lay); ink = (45, 32, 110, 255)
    d.text((W*S*.497, H*S*.235), "Duckline", font=f, fill=ink, anchor="mm")
    if tag: d.text((W*S*.497, H*S*.385), "your idea in, a finished reel out", font=f2, fill=ink, anchor="mm")
    lay = lay.resize((W, H), Image.LANCZOS); im.paste(lay, (0,0), lay); return im
if __name__ == "__main__": mark(Image.open(sys.argv[1])).save(sys.argv[2])
