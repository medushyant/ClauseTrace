"""Isolated PDF reader. No HTTP, labels, database or provider credentials."""

import json
import sys

import pymupdf


def read(data, label, limit, budget):
    def reject(message):
        raise ValueError(message)

    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        reject(f"The {label} PDF is damaged or invalid.")
    with pdf:
        if pdf.needs_pass or pdf.metadata.get("encryption"):
            reject(f"The {label} PDF is encrypted. Remove its password first.")
        if pdf.is_repaired or not pdf.is_pdf or not len(pdf):
            reject(f"The {label} PDF is incomplete or damaged.")
        if len(pdf) > limit:
            reject(f"The {label} draft exceeds {limit} pages.")
        pages = []
        for number, page in enumerate(pdf, 1):
            blocks = []
            for _, y, _, _, text, _, kind in page.get_text("blocks", sort=True):
                if kind or not text.strip():
                    continue
                budget[0] -= len(text)
                if budget[0] < 0 or len(blocks) > 700:
                    reject("These drafts exceed the combined text budget. Try shorter drafts.")
                blocks.append((round(y / page.rect.height, 3), text.strip()))
            content = "".join(text for _, text in blocks)
            # A selectable page number or title above a scan is not usable coverage.
            scan = any(
                pymupdf.Rect(img["bbox"]).get_area() > page.rect.get_area() * 0.45
                for img in page.get_image_info()
            )
            if (
                (scan and len(content) < 180)
                or sum(c.isalpha() for c in content) < 5
                or content.count("\ufffd") > len(content) * 0.01
            ):
                reject(f"I couldn’t read text on page {number} of the {label} draft.")
            pages.append(blocks)
        return pages


def main():
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    split, limit, budget = map(int, sys.argv[1:])
    data = sys.stdin.buffer.read()
    remaining = [budget]
    result = []
    for label, blob in zip(("original", "revised"), (data[:split], data[split:]), strict=True):
        try:
            result.append(read(blob, label, limit, remaining))
        except ValueError as error:
            return {"field": label, "message": str(error)}
        except Exception:
            return {"field": label, "message": f"Cannot open the {label} PDF."}
    return result


if __name__ == "__main__":
    print(json.dumps(main()))
