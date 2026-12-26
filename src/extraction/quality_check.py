import json
import re
from collections import defaultdict

COMMON = {"the", "and", "of", "is", "to", "in", "that", "are", "for", "with"}

scores = defaultdict(list)

with open("data/extracted/pages.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        words = re.findall(r"[a-zA-Z]+", r["text"].lower())
        if not words:
            continue
        hit = sum(1 for w in words if w in COMMON) / len(words)
        key = f'{r["class"]}-{r["subject"]}-{r["part"]}'
        scores[key].append(hit)

for key, vals in sorted(scores.items()):
    avg = sum(vals) / len(vals)
    flag = "OK " if avg > 0.12 else "BAD"
    print(f"{flag} {key:25s} common-word rate = {avg:.3f}")