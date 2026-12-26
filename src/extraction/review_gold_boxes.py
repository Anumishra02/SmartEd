"""Interactively review equation crop boxes for dev gold_v2 annotations.

Run from repository root: python src/extraction/review_gold_boxes.py [--id PAGE_ID]
Drag a rectangle around the equation on the displayed page, then press Enter
to save it, Backspace to skip, or Escape to quit. Existing confirmed boxes are
left intact. Proposals are centered on the source text excerpt when it can be
located; otherwise the full page is shown as the initial proposal.
"""
import argparse
from datetime import date
import json
from pathlib import Path

import fitz
import pandas as pd
from PIL import Image
from pdf_source_guard import verify_manifest_row, verify_source_pdf

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"
GOLD = SAMPLE / "gold_v2"
IMAGES = SAMPLE / "images/phase1-2026-11-14"


def one_page_exists(page_id: str) -> bool:
    return (SAMPLE / "single" / f"{page_id}.pdf").exists()


def image_for(page_id: str, source_pdf: str, source_page_no: int) -> Image.Image:
    # Prefer the exact one-page crop supplied to readers. Fall back to the
    # original manifest PDF/page for dev pages whose crop has not been built.
    one_page = SAMPLE / "single" / f"{page_id}.pdf"
    if one_page.exists():
        doc_path = one_page
        page_index = 0
    else:
        doc_path = ROOT / source_pdf
        page_index = int(source_page_no) - 1
    with fitz.open(doc_path) as doc:
        pix = doc[page_index].get_pixmap(dpi=150, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def review_new_physics(annotator: str, page_filter: str = ""):
    """Annotate only new_143p dev gold, rendering guarded source pages directly."""
    manifest = pd.read_csv(SAMPLE / "manifest.csv", dtype=str, keep_default_na=False)
    rows = manifest[(manifest["id"].str.startswith("11_Physics_1n_")) &
                    (manifest["edition"] == "new_143p") &
                    (manifest["split"] == "dev") &
                    (manifest["status"] == "active")].sort_values("id")
    if page_filter:
        rows = rows[rows["id"] == page_filter]
    if rows.empty:
        raise RuntimeError("No active new-edition dev pages found")

    for page_index, (_, row) in enumerate(rows.iterrows(), start=1):
        page_id = row["id"]
        gold_path = SAMPLE / "gold_v3_new_physics" / f"{page_id}.json"
        if not gold_path.is_file():
            raise FileNotFoundError(f"Missing dev gold template: {gold_path}")
        verify_manifest_row(row)
        # Explicitly verify and render from the registered source PDF, never a
        # cached page image or a reader output.
        verify_source_pdf(row["pdf"], row["source_sha256"], ("active",))
        with fitz.open(ROOT / row["pdf"]) as doc:
            source_page = doc[int(row["page"]) - 1]
            pix = source_page.get_pixmap(dpi=150, alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        data = json.loads(gold_path.read_text(encoding="utf-8"))
        if data.get("page_id") != page_id or not isinstance(data.get("equations"), list):
            raise ValueError(f"Unexpected v3 gold template structure: {gold_path}")
        saved = len(data["equations"])
        print(f"{page_id}: {saved} equation records saved; scan the full page for in-scope formulas.")
        while True:
            import tkinter as tk
            from PIL import ImageTk

            chosen = {"box": None, "finish": False, "abort": False,
                      "start": None, "rect": None}
            scale = min(1.0, 1050 / im.width, 820 / im.height)
            shown = im.resize((round(im.width * scale), round(im.height * scale)))
            root = tk.Tk()
            root.title(f"{page_id} — full source page (scroll to inspect)")
            frame = tk.Frame(root)
            frame.pack(fill="both", expand=True)
            canvas = tk.Canvas(frame, width=min(shown.width, 1000),
                               height=min(shown.height, 800), scrollregion=(0, 0, shown.width, shown.height))
            xbar = tk.Scrollbar(frame, orient="horizontal", command=canvas.xview)
            ybar = tk.Scrollbar(frame, orient="vertical", command=canvas.yview)
            canvas.configure(xscrollcommand=xbar.set, yscrollcommand=ybar.set)
            canvas.grid(row=0, column=0, sticky="nsew")
            ybar.grid(row=0, column=1, sticky="ns")
            xbar.grid(row=1, column=0, sticky="ew")
            frame.rowconfigure(0, weight=1)
            frame.columnconfigure(0, weight=1)
            photo = ImageTk.PhotoImage(shown)
            canvas.create_image(0, 0, image=photo, anchor="nw")
            hint = tk.Label(root, text="Drag a tight box. Enter saves it; q finishes this page; Esc quits.")
            hint.pack()

            def start_box(event):
                x, y = canvas.canvasx(event.x), canvas.canvasy(event.y)
                chosen["start"] = (x, y)
                if chosen["rect"] is not None:
                    canvas.delete(chosen["rect"])
                chosen["rect"] = canvas.create_rectangle(x, y, x, y, outline="red", width=2)

            def move_box(event):
                if chosen["start"] is not None:
                    x, y = canvas.canvasx(event.x), canvas.canvasy(event.y)
                    canvas.coords(chosen["rect"], *chosen["start"], x, y)

            def end_box(event):
                if chosen["start"] is None:
                    return
                x0, y0 = chosen["start"]
                x1, y1 = canvas.canvasx(event.x), canvas.canvasy(event.y)
                shown_box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
                if shown_box[2] - shown_box[0] >= 3 and shown_box[3] - shown_box[1] >= 3:
                    chosen["box"] = tuple(round(v / scale / dim, 8)
                                           for v, dim in zip(shown_box, (im.width, im.height,
                                                                         im.width, im.height)))
                chosen["start"] = None

            def finish_page(_event=None):
                chosen["finish"] = True
                root.quit()

            def abort_review(_event=None):
                chosen["finish"] = True
                chosen["abort"] = True
                root.quit()

            def save_box(_event=None):
                if chosen["box"] is None:
                    hint.configure(text="Draw a rectangle first. Enter saves it; q finishes this page.")
                    return
                root.quit()

            canvas.bind("<ButtonPress-1>", start_box)
            canvas.bind("<B1-Motion>", move_box)
            canvas.bind("<ButtonRelease-1>", end_box)
            root.bind("<Return>", save_box)
            root.bind_all("<KeyPress-q>", finish_page)
            root.bind_all("<Escape>", abort_review)
            root.mainloop()
            root.destroy()
            if chosen.get("abort"):
                print(f"Progress: page {page_index}/{len(rows)}; {saved} equation records on {page_id}.")
                return
            if chosen.get("finish"):
                break
            if chosen["box"] is None:
                break

            latex = input("LaTeX for this formula (blank if unreadable): ").strip()
            equation_type = input("Type [inline/display]: ").strip().lower()
            while equation_type not in {"inline", "display"}:
                equation_type = input("Enter exactly inline or display: ").strip().lower()
            readable_answer = input("Readable from source image? [y/n]: ").strip().lower()
            while readable_answer not in {"y", "n", "yes", "no"}:
                readable_answer = input("Enter y or n: ").strip().lower()
            readable = readable_answer in {"y", "yes"}
            if not readable:
                latex = ""
            elif not latex:
                raise ValueError("Readable formulas require a LaTeX transcription")

            data["equations"].append({
                "id": f"{page_id}_eq{saved + 1}",
                "page_id": page_id,
                "latex": latex,
                "type": equation_type,
                "bbox_norm_topleft": list(chosen["box"]),
                "readable": readable,
                "annotator": annotator,
                "date": date.today().isoformat(),
            })
            saved += 1
            data["annotation_status"] = "in_progress"
            gold_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{page_id}: {saved} equation records saved.")

        data["annotation_status"] = "page_reviewed" if input(
            f"{page_id}: all in-scope formulas recorded after full-page scan? [y/N]: "
        ).strip().lower() in {"y", "yes"} else "in_progress"
        gold_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Progress: page {page_index}/{len(rows)}; {saved} equation records on {page_id}.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", help="review only this page id")
    parser.add_argument("--new-physics", action="store_true",
                        help="annotate new 143-page Physics dev gold_v3 from guarded source renders")
    parser.add_argument("--annotator", help="required annotator name for new-physics records")
    args = parser.parse_args()
    if args.new_physics:
        annotator = args.annotator or input("Annotator name: ").strip()
        if not annotator:
            parser.error("--annotator is required for --new-physics")
        review_new_physics(annotator, args.id or "")
        return
    import matplotlib.pyplot as plt
    from matplotlib.widgets import RectangleSelector
    manifest = pd.read_csv(SAMPLE / "manifest.csv")
    manifest = manifest[(manifest.split == "dev") & manifest.subject.isin(["Physics", "Chemistry", "Math"]) &
                        (manifest.status == "active")]
    if args.id:
        manifest = manifest[manifest.id == args.id]
    for _, row in manifest.iterrows():
        page_id = row["id"]
        path = GOLD / f"{page_id}.json"
        if not path.exists():
            continue
        ann = json.loads(path.read_text(encoding="utf-8"))
        equations = ann.get("equations_latex", [])
        boxes = ann.setdefault("equation_boxes", [None] * len(equations))
        if len(boxes) != len(equations):
            raise ValueError(f"Box/equation count differs: {row.id}")
        for i, equation in enumerate(equations):
            if boxes[i] is not None:
                continue
            # Reader boxes are deliberately not loaded or shown here.
            verify_manifest_row(row)
            im = image_for(page_id, row["pdf"], int(row["page"]))
            fig, ax = plt.subplots(figsize=(10, 12))
            ax.imshow(im)
            equation_type = ann.get("equation_types", [None] * len(equations))[i]
            ax.set_title(f"{page_id}  equation {i+1}/{len(equations)} ({equation_type})\n{equation}")
            ax.set_axis_off()
            chosen = {}
            selector = RectangleSelector(ax, lambda e1, e2: chosen.update(box=(round(e1.xdata), round(e1.ydata), round(e2.xdata), round(e2.ydata))),
                                         useblit=True, button=[1], minspanx=3, minspany=3, spancoords="pixels", interactive=True)
            def key(event):
                if event.key == "enter":
                    if "box" not in chosen:
                        print("Draw a rectangle first")
                        return
                    x1, y1, x2, y2 = chosen["box"]
                    boxes[i] = [min(x1, x2) / im.width, min(y1, y2) / im.height,
                                max(x1, x2) / im.width, max(y1, y2) / im.height]
                    ann["box_coordinate_system"] = "normalized_top_left_xyxy"
                    ann["box_image_size"] = [im.width, im.height]
                    ann["box_image_source"] = "single_page_crop" if one_page_exists(page_id) else "manifest_source_pdf"
                    ann["box_status"] = "human_confirmed" if all(b is not None for b in boxes) else "in_progress"
                    path.write_text(json.dumps(ann, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    plt.close(fig)
                elif event.key == "backspace":
                    plt.close(fig)
                elif event.key == "escape":
                    plt.close("all")
            fig.canvas.mpl_connect("key_press_event", key)
            print(f"{row.id} equation {i+1}: draw tight box; Enter saves, Backspace skips, Esc quits")
            plt.show()
            if not plt.get_fignums():
                return


if __name__ == "__main__":
    main()
