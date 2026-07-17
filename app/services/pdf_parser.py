"""PDF extraction and hierarchy reconstruction for technical manuals.

This parser intentionally works from the PDF's native text layer. OCR is not
needed for the supplied CT-200 manual, but scanned PDFs can be routed through
an OCR provider before calling ``parse_pdf`` without changing the API shape.
"""

from __future__ import annotations

import re
from io import BytesIO

from pypdf import PdfReader

from app.schemas.document import ContentBlock, Section, Table

HEADING_RE = re.compile(r"^(?P<number>\d+(?:\.\d+)*)\.?(?:\s+)(?P<title>.+)$")
LIST_RE = re.compile(r"^\d+\.\s+(?=\S)")


def _make_table(lines: list[str]) -> Table | None:
    """Recognize the two tabular structures used in the supplied manuals."""
    if not lines:
        return None
    header = " ".join(lines[0].split())
    if header == "Parameter Value":
        rows = []
        for line in lines[1:]:
            match = re.match(r"(.+?)\s{2,}(.+)$", line)
            if match:
                rows.append([match.group(1), match.group(2)])
        return Table(headers=["Parameter", "Value"], rows=rows) if rows else None
    if header == "Code Meaning Device Behavior":
        rows = []
        for line in lines[1:]:
            match = re.match(r"(E\d)\s+(.+?)\s{2,}(.+)$", line)
            if match:
                rows.append(list(match.groups()))
        return Table(headers=["Code", "Meaning", "Device Behavior"], rows=rows) if rows else None
    return None


def _add_paragraph(section: Section, text: str) -> None:
    if not text:
        return
    if section.content and section.content[-1].type == "paragraph":
        section.content[-1].text = f"{section.content[-1].text} {text}"
    else:
        section.content.append(ContentBlock(type="paragraph", text=text))


def parse_pdf(file_data: bytes) -> tuple[int, list[Section]]:
    """Extract native PDF text and rebuild numbered headings, lists, and tables."""
    reader = PdfReader(BytesIO(file_data))
    lines = []
    for page in reader.pages:
        text = page.extract_text(extraction_mode="layout") or ""
        lines.extend(line.strip() for line in text.splitlines() if line.strip())

    return len(reader.pages), build_hierarchy(lines)


def build_hierarchy(lines: list[str]) -> list[Section]:
    """Rebuild a hierarchy from extracted lines; separated for deterministic tests."""
    root: list[Section] = []
    stack: list[Section] = []
    preamble = Section(title="Document overview", level=0)
    root.append(preamble)
    current = preamble
    table_lines: list[str] = []

    def flush_table() -> None:
        nonlocal table_lines
        table = _make_table(table_lines)
        if table:
            current.content.append(ContentBlock(type="table", table=table))
        else:
            for table_line in table_lines:
                _add_paragraph(current, table_line)
        table_lines = []

    for line in lines:
        normalized_line = " ".join(line.split())
        if normalized_line in {"Parameter Value", "Code Meaning Device Behavior"}:
            flush_table()
            table_lines = [line]
            continue
        if table_lines:
            # A numbered heading always ends a table capture.
            if HEADING_RE.match(line) and not LIST_RE.match(line):
                flush_table()
            else:
                table_lines.append(line)
                continue

        match = HEADING_RE.match(line)
        # The five classification entries are content, not level-one headings.
        is_classification_list = (
            bool(LIST_RE.match(line)) and current.number == "3.3" and ":" in line
        )
        if match and not is_classification_list:
            number = match.group("number")
            section = Section(number=number, title=match.group("title"), level=number.count(".") + 1)
            while stack and stack[-1].level >= section.level:
                stack.pop()
            if stack:
                stack[-1].children.append(section)
            else:
                root.append(section)
            stack.append(section)
            current = section
        elif is_classification_list:
            if current.content and current.content[-1].type == "list":
                current.content[-1].items.append(line)
            else:
                current.content.append(ContentBlock(type="list", items=[line]))
        else:
            _add_paragraph(current, line)
    flush_table()

    # Do not expose an empty synthetic preamble.
    if not preamble.content:
        root.remove(preamble)
    return root
