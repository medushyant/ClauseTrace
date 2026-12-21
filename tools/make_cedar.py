"""Rebuild the standalone fictional renewal example. No evaluation labels."""

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

FOLDER = Path(__file__).resolve().parents[1] / "examples" / "F"
SHARED = ("Service desk", "Cedar provides weekday support by email and telephone.")
DRAFTS = [
    [
        SHARED,
        ("Renewal", "The term renews automatically for 12 months unless either party opts out."),
        ("Invoices", "Invoices are due within 15 calendar days after receipt."),
        ("Liability", "The aggregate liability cap is INR 500,000."),
    ],
    [
        SHARED,
        ("Invoices", "Invoices are due within 30 calendar days after receipt."),
        ("Liability", "The aggregate liability cap is INR 800,000."),
        (
            "Duration",
            "At the end of each year, the parties are bound for a further twelve months unless either side objects.",
        ),
    ],
]


def build():
    FOLDER.mkdir(parents=True, exist_ok=True)
    for revision, clauses in enumerate(DRAFTS, 1):
        pdf = Canvas(str(FOLDER / f"v{revision}.pdf"), pagesize=(520, 660), invariant=1)
        pdf.setTitle(f"Cedar Studio | Service agreement | v{revision}")
        for page in (1, 2):

            def line(y, value, size=12, font="Helvetica", ink="#1d3436", pdf=pdf):
                pdf.setFont(font, size)
                pdf.setFillColor(HexColor(ink))
                pdf.drawString(40, 660 - y, value)

            line(
                42,
                f"CEDAR STUDIO     /     FICTIONAL DRAFT     /     V{revision}",
                10,
                "Helvetica-Bold",
                "#006D65",
            )
            line(87, "Service agreement", 26, "Times-Bold")
            line(109, "Cedar Studio and Fieldwork Systems", 11)
            pdf.setStrokeColor(HexColor("#9FB6B4"))
            for y in (132, 594):
                pdf.line(40, 660 - y, 480, 660 - y)
            for slot in range(2):
                i = 2 * (page - 1) + slot
                heading, body = clauses[i]
                y = 195 + slot * 178
                line(y, f"{i + 1}. {heading}", 18, "Helvetica-Bold")
                for offset, chunk in enumerate(simpleSplit(body, "Helvetica", 13, 427)):
                    line(y + 31 + offset * 20, chunk, 13)
            line(
                619,
                f"Synthetic example   /   No legal effect                                              Page {page} of 2",
                10,
            )
            pdf.showPage()
        pdf.save()
    (FOLDER / "requests.txt").write_text(
        "Delete the entire renewal clause.\nSet invoice payment to 30 calendar days after receipt.\n"
    )


if __name__ == "__main__":
    build()
