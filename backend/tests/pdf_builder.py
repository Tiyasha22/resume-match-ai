"""
Builds a real, minimal PDF from plain text.

Used by the test suite (so tests need no fixture binaries or extra libraries)
and by sample_data/generate_sample_pdf.py to produce the sample resume.

This writes raw PDF syntax by hand. It is short on purpose — a PDF is just a
set of numbered objects, a cross-reference table listing each object's byte
offset, and a trailer pointing at the catalog.
"""


def _escape(text: str) -> str:
    """PDF string literals are wrapped in ( ), so those chars need escaping."""
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def build_text_pdf(lines: list[str], lines_per_page: int = 54) -> bytes:
    """Return the bytes of a PDF containing `lines` as selectable text."""

    # Latin-1 is what the built-in Helvetica font encoding expects.
    safe = [_escape(line).encode("latin-1", "replace").decode("latin-1") for line in lines]
    pages = [safe[i : i + lines_per_page] for i in range(0, len(safe), lines_per_page)] or [[""]]

    objects: list[bytes] = []

    def add(body: bytes) -> int:
        """Append an object and return its 1-based object number."""
        objects.append(body)
        return len(objects)

    # Object numbers are allocated up front so the objects can reference
    # each other: 1 = catalog, 2 = page tree, 3 = font, then page/content pairs.
    catalog_num, pages_num, font_num = 1, 2, 3
    objects.extend([b"", b"", b""])  # placeholders, filled in below

    kids: list[int] = []
    for page_lines in pages:
        # A content stream: begin text, pick the font, position, draw each
        # line, moving down 14 points between them.
        parts = ["BT", "/F1 11 Tf", "1 0 0 1 54 738 Tm", "14 TL"]
        for line in page_lines:
            parts.append(f"({line}) Tj")
            parts.append("T*")
        parts.append("ET")
        stream = "\n".join(parts).encode("latin-1")

        content_num = add(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        page_num = add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
            % (pages_num, font_num, content_num)
        )
        kids.append(page_num)

    objects[catalog_num - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_num
    objects[pages_num - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids),
        len(kids),
    )
    objects[font_num - 1] = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )

    # Serialise, recording where each object starts. Those byte offsets are
    # exactly what the xref table holds.
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"

    xref_start = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += b"%010d 00000 n \n" % off

    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        catalog_num,
        xref_start,
    )

    return bytes(out)


def build_pdf_from_text(text: str) -> bytes:
    """Convenience wrapper: split a block of text into lines and build a PDF."""
    return build_text_pdf(text.splitlines() or [""])
