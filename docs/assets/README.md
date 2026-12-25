# The Duckline crew: pictures and how to make them again

Seven ducklings, one job each: Quill (script), Echo (voice), Clap (video), Dab (cover), Lolli (the yes), Zip (post),
Tally (numbers). Made for this repo in Blender; same MIT licence as the rest.

| File | Use |
|---|---|
| `duckline-walk.webp` | the walking loop at the top of the README |
| `duckline-social.png` | the still, 1280x640: GitHub social preview, posts |
| `<name>.webp` | one portrait each |
| `ducks.py` | the whole scene as code (Blender 4.5) |
| `wordmark.py` | puts the name on the sun |

```
blender -b -P docs/assets/ducks.py -- social out.png 1280 640 64
blender -b -P docs/assets/ducks.py -- solo out.png 400 400 40 --only Quill
blender -b -P docs/assets/ducks.py -- social frames/f 1000 500 20 0 16 16
python wordmark.py out.png duckline-social.png
```
Give Blender full paths for the pictures. The third line renders the 16 frames of the walk; put them together at 60 ms a
frame. The wordmark needs Pillow and the font Bagel Fat One (Open Font License, Google Fonts) saved next to it as
`Bagel.ttf`. Colours: ink `#2D206E`, down `#FFE352`, sky `#FFB9C6` to `#A3A8FF`, film `#FF93AC`.
