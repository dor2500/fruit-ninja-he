import json, sys, numpy as np
from PIL import Image
from bidi.algorithm import get_display as V
S, P = sys.argv[1], sys.argv[2]
im = np.array(Image.open(P + "/screenshots/logo.png").convert("RGBA")).astype(int)
bg = im[2, 2, :3]
from scipy import ndimage
d = np.abs(im[..., :3] - bg).sum(-1)
lab, _ = ndimage.label(d < 60)
edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
outside = np.isin(lab, list(edge))
outside = ndimage.binary_dilation(outside, iterations=1) & (d < 120)
im[..., 3] = np.where(outside, 0, 255)
ys, xs = np.nonzero(im[..., 3] > 0)
Image.fromarray(im.astype("uint8")).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)).save(S + "/logo_t.png")
print("bg", bg)
play, ui = S + "/../take_play.mp4", S + "/../take_ui.mp4"
fill = "blur"
seg = [
  {"clip": play, "in": 10.3, "dur": 3.3, "fill": fill, "hook": V("מה אם הפירות היו כרטיסי מסך?")},
  {"clip": play, "in": 13.4, "dur": 3.6, "fill": fill, "title": V("חותכים כרטיסי מסך לחצי"), "transition": {"type": "slideleft", "duration": 0.25}},
  {"clip": ui,   "in": 9.0,  "dur": 3.0, "fill": fill, "title": V("כל המשחק בעברית"), "transition": {"type": "pixelize", "duration": 0.35}},
  {"clip": play, "in": 19.6, "dur": 3.6, "fill": fill, "title": V("קומבו של חומרה"), "transition": {"type": "slideright", "duration": 0.25}},
  {"clip": play, "in": 65.3, "dur": 3.4, "fill": fill, "title": V("מעבדים, זיכרונות ו-SSD"), "transition": {"type": "circleopen", "duration": 0.3}},
  {"clip": play, "in": 57.4, "dur": 3.0, "fill": fill, "title": V("עשרות דגמים של חומרה"), "transition": {"type": "smoothleft", "duration": 0.3}},
  {"clip": play, "in": 23.6, "dur": 3.2, "fill": fill, "speed": 0.5, "title": V("בהילוך איטי"), "transition": {"type": "fade", "duration": 0.25}},
  {"clip": ui,   "in": 0.2,  "dur": 2.8, "fill": fill, "title": V("עליתם שלב!"), "transition": {"type": "zoomin", "duration": 0.3}},
  {"card": {"title": "", "sub": V("בעברית מלאה · עם כרטיסי מסך במקום פירות"), "bg": "#0B1A2E", "logo": S + "/logo_t.png"}, "dur": 3.6,
   "transition": {"type": "fade", "duration": 0.4}},
]
edl = {
  "size": [1920, 1080], "fps": 30,
  "theme": {"accent": "#7CFF3B", "text": "#FFFFFF", "chip": "#0A0D12D8",
            "title_font": "C:/Windows/Fonts/ahronbd.ttf", "body_font": "C:/Windows/Fonts/segoeuib.ttf"},
  "transition": {"type": "fade", "duration": 0.3},
  "music": {"path": S + "/music.wav", "volume": 0.9, "start": 0, "fade_in": 0.1},
  "fade_out": 0.9, "normalize_audio": True,
  "segments": seg,
}
json.dump(edl, open(S + "/edl.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
