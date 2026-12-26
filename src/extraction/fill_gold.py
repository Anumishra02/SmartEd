import json
import os
import pathlib

GOLD = pathlib.Path("data/sample/gold")
IMG = pathlib.Path("data/sample/images")

IDS = [
    "11_Chemistry_1_p227",
    "11_Chemistry_2_p69",
    "11_Chemistry_2_p84",
]

def ask_lines(title):
    print(f"\n{title}")
    print("One per line. Press Enter on an empty line to finish.")
    out = []
    while True:
        s = input("  > ").strip()
        if not s:
            break
        out.append(s)
    return out


for pid in IDS:
    path = GOLD / f"{pid}.json"
    data = json.loads(path.read_text(encoding="utf-8"))

    if data["text_excerpt"].strip():
        print(f"skip (already filled): {pid}")
        continue

    print("\n" + "=" * 60)
    print("PAGE:", pid)
    os.startfile(str((IMG / f"{pid}.png").resolve()))   # opens the image

    data["text_excerpt"] = input(
        "\nType 1-2 sentences from a body paragraph:\n> "
    ).strip()
    data["equations_latex"] = ask_lines("Equations in LaTeX (single backslash)")
    data["figure_labels"] = ask_lines("Figure labels, e.g. Fig. 7.2")
    try:
        data["n_figures"] = int(input("\nHow many figures on this page? > "))
    except ValueError:
        data["n_figures"] = len(data["figure_labels"])
    data["notes"] = input("Notes (or Enter to skip): ").strip()

    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("saved:", path.name)