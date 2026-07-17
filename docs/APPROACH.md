# CT-200 Assignment Approach Document

## 1. System overview

The service ingests a CT-200 manual PDF, reconstructs a versioned hierarchy, and exposes it through FastAPI. SQLite stores document versions, nodes, hashes, and pinned selections. MongoDB stores generated QA ideas and the exact node-hash snapshots used to create them. This split keeps relational hierarchy queries simple while preserving flexible LLM output documents.

## 2. PDF extraction approach

The supplied PDFs contain a usable native text layer, so the parser uses `pypdf` layout extraction first. This retains spacing needed for the specifications and error-code tables. The parser is deliberately document-specific rather than generic: it recognizes numbered headings, preserves hierarchy with a level stack, groups the numbered classification entries as a list, and recognizes the two table layouts in CT-200.

For a scanned PDF, native extraction would be empty or unusable. The current service should reject or flag that input for an OCR pre-processing step rather than pretending the result is correct. OCR is not invoked for these supplied source files because it would introduce avoidable recognition errors.

## 3. Hierarchy reconstruction and edge cases

Each numbered heading becomes a node with its section number, title, level, body text, tables, parent, and position. A stack closes headings at the same or lower level and attaches the next node to the nearest valid parent.

Observed CT-200 irregularities:

- The page order contains section 3.4 before 3.3. The parser preserves source order instead of sorting section numbers.
- v2 adds section 4.2 error code E6 and changes table/body content.
- The classification list under 3.3 begins with `1.` through `5.`, which resembles top-level headings. It is explicitly recognized as a list in its 3.3 context.
- PDF text layout uses wide spaces for table columns; normalized text would silently merge tables, so table capture happens before paragraph aggregation.
- Headings can start at a page boundary. Parsing lines over the entire document rather than page-local blocks prevents incorrect roots.

The first naive approach treated every `1.` pattern as a heading. That incorrectly made the classification list and the following section hierarchy wrong. Manual comparison of the extracted hierarchy to the PDF revealed this; the parser now uses the 3.3 context and list punctuation to keep those entries as list content.

## 4. Content hashes and version matching

Every node has a SHA-256 hash of a canonical JSON object containing its number, title, body text, and extracted tables. Re-ingestion never overwrites v1. A new `DocumentVersion` and a new physical node record are created for v2.

The matching key is `(section_number, title)` within a single source document. Matching nodes keep the same `logical_id`; their hashes show whether they are unchanged or modified. This works well for the supplied revisions, where sections retain their identifiers. It can break if a heading is renumbered, retitled, duplicated in the same version, or moved with semantic changes. A production system would add parent-path confidence, fuzzy matching, and a human review queue for ambiguous matches.

## 5. API and selections

`GET /documents` returns root sections for a specified version or latest version. `GET /node/{id}` returns text, hash, and children. Search queries headings and body text. Node and version change endpoints expose compact change information.

Selections contain a version ID and physical node IDs, so they are pinned to the exact text selected. A later ingestion cannot alter an old selection. The policy for submitting the same selection twice is to create a new generation record each time. This preserves an audit trail of separate LLM attempts; callers may avoid duplicates by reusing a prior generation retrieved by selection ID.

## 6. LLM generation, validation, and storage

Gemini receives only the selected node text and is asked for 3 to 5 QA cases with source node IDs. Pydantic validates the JSON schema, validates the number of cases, and confirms cited IDs are part of the selection. The service retries malformed or invalid output up to three times, then returns a clear service error instead of storing untrusted output.

Each MongoDB generation stores the selection, source version, QA cases, and a snapshot of every source logical ID and hash.

## 7. Staleness detection

At retrieval time, saved source hashes are compared with the same logical nodes in a requested/latest version. The result is:

- `current`: every source node exists with the same hash.
- `modified`: source nodes exist but one or more hashes changed.
- `outdated`: one or more source nodes no longer exist.

This is intentionally conservative. A punctuation-only edit is classified as modified just like a changed safety threshold. A stronger future implementation would compute semantic diffs and escalate numeric/unit changes more prominently.

## 8. Validation and tests

The parser was manually checked against both supplied PDFs and detects sections 1 through 8 in each. Tests explicitly cover duplicate headings, parent-child assignment, and content-hash changes. API smoke testing should be performed after installing dependencies and starting the database services.

## 9. Decision log

**What is most likely to silently give wrong results?** PDF layout extraction can merge text columns or misclassify a list as a heading while still returning valid-looking JSON. I catch this with PDF-to-tree manual comparison, targeted edge-case tests, section-count checks, and table assertions.

**Where did I choose simplicity over correctness?** Version matching uses section number and title rather than semantic similarity. It is reliable for CT-200 v1/v2 but will be the first failure point if a real author renumbers or substantially retitles a section.

**What input is not handled?** A scanned image-only PDF is not OCR-processed by this implementation. If native extraction is unusable, the correct behavior is to flag/reject it for an OCR stage instead of silently producing an incomplete hierarchy.

## 10. With more time

I would add OCR fallback with confidence reporting, visual table extraction, recursive node response trees, migration tooling, end-to-end Docker tests with MongoDB, and semantic impact classification focused on numeric safety thresholds.
