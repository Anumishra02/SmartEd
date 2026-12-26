import json
import pathlib
import re

RAW = pathlib.Path("data/sample/mineru_raw")
OUT = pathlib.Path("data/sample/tool_out/mineru")
OUT.mkdir(parents=True, exist_ok=True)

for f in sorted(RAW.glob("*.md")):
    md = f.read_text(encoding="utf-8")
    md = re.sub(r"!\[\]\(data:image[^)]*\)", "![figure]", md)   # drop huge base64 images
    block = re.findall(r"\$\$(.+?)\$\$", md, flags=re.S)
    rest = re.sub(r"\$\$.+?\$\$", " ", md, flags=re.S)
    inline = re.findall(r"\$(.+?)\$", rest, flags=re.S)
    forms = [x.strip() for x in block + inline]
    (OUT / f"{f.stem}.txt").write_text(md, encoding="utf-8")
    (OUT / f"{f.stem}.formulas.json").write_text(
        json.dumps(forms, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f.stem, "| display formulas:", len(block), "| inline formulas:", len(inline))