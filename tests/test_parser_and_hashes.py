from app.schemas.document import ContentBlock, Section
from app.services.ingestion import _node_payload
from app.services.pdf_parser import build_hierarchy


def test_duplicate_headings_are_not_dropped():
    sections = build_hierarchy([
        "1. Root", "1.1 Same heading", "first body", "1.2 Same heading", "second body",
    ])
    assert [child.number for child in sections[0].children] == ["1.1", "1.2"]
    assert len(sections[0].children) == 2


def test_nested_section_gets_the_correct_parent():
    sections = build_hierarchy(["1. Root", "1.1 Parent", "1.1.1 Child", "1.2 Sibling"])
    root = sections[0]
    assert root.children[0].number == "1.1"
    assert root.children[0].children[0].number == "1.1.1"
    assert root.children[1].number == "1.2"


def test_content_hash_changes_when_body_changes():
    before = Section(number="1", title="Overview", level=1, content=[ContentBlock(type="paragraph", text="before")])
    after = Section(number="1", title="Overview", level=1, content=[ContentBlock(type="paragraph", text="after")])
    assert _node_payload(before)[2] != _node_payload(after)[2]
