"""
Generate a synthetic, text-only PDF with N pages for load and timing experiments.

No third-party dependencies: writes a minimal valid PDF by hand.

Example:
    python scripts/make_test_pdf.py --pages 50 --out data/test_50.pdf
"""
import argparse
from pathlib import Path

LINES_PER_PAGE = 40
SENTENCES = [
    "Shipment {n} left the Memphis hub at 06:{m:02d} and is routed to the Chicago depot.",
    "Carrier policy states that delayed freight older than {n} hours must be escalated.",
    "Warehouse bay {m} holds pallets for customer order number {n} awaiting pickup.",
    "Customs clearance for container {n} requires a commercial invoice and packing list.",
    "Temperature-controlled cargo must stay between 2 and 8 degrees for route {m}.",
]


def page_text(page: int) -> list[str]:
    return [SENTENCES[i % len(SENTENCES)].format(n=page * 100 + i, m=i % 60) for i in range(LINES_PER_PAGE)]


def build_pdf(pages: int) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")
    pages_obj = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids = []
    for p in range(pages):
        lines = "".join(f"({line}) Tj T* ".replace("\\", "") for line in page_text(p))
        stream = f"BT /F1 10 Tf 12 TL 40 800 Td {lines}ET".encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_ids.append(add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (pages_obj, font, content)
        ))

    kids = " ".join(f"{i} 0 R" for i in page_ids).encode()
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_obj
    objects[pages_obj - 1] = b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % pages

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref)
    return bytes(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_bytes(build_pdf(args.pages))
    print(f"Wrote {args.pages}-page PDF to {args.out}")


if __name__ == "__main__":
    main()
