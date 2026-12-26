import json
import pathlib

from PIL import Image, ImageDraw

PID = "11_Chemistry_1_p161"
js = next(pathlib.Path(f"data/sample/tool_out/mineru_kit_chemistry/{PID}").glob("*.json"))
data = json.loads(js.read_text(encoding="utf-8"))
img = Image.open(f"data/sample/images/{PID}.png").convert("RGB")
d = ImageDraw.Draw(img)
n = 0
for page in data.get("pages", []):
    for b in page.get("blocks", []):
        if b.get("type") == "equation" and b.get("bbox"):
            x0, y0, x1, y1 = b["bbox"]
            d.rectangle([x0 * img.width, y0 * img.height, x1 * img.width, y1 * img.height],
                        outline=(255, 0, 0), width=3)
            n += 1
out = pathlib.Path("data/sample/evidence/box_checks")
out.mkdir(parents=True, exist_ok=True)
image_path = out / f"mineru_{PID}.png"
img.save(image_path)
print(n, "equation boxes drawn ->", image_path)
