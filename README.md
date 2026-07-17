# CT-200 PDF Parsing API

This assignment backend extracts a technical manual's native PDF text and reconstructs its numbered document hierarchy: headings, sections, subsections, numbered lists, paragraphs, and recognised tables. It uses FastAPI, SQLAlchemy, SQLite, Pydantic, and optional MongoDB storage.

## Structure

```
app/
  api/routes/       # HTTP endpoints (document upload and parsing)
  core/             # configuration
  db/               # SQLite catalog and MongoDB parsed documents
  models/           # SQLAlchemy document catalog table
  schemas/          # Pydantic API and hierarchy models
  services/         # PDF extraction and hierarchy reconstruction
```

## Run locally

```bash
python -m venv .venv
.venv\\Scripts\\Activate.ps1    # Windows PowerShell
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for Swagger UI. SQLite creates `ct200.db` automatically. MongoDB is optional: leave `MONGODB_URL` blank to return parsed structures without persisting their full JSON representation.

## API

- `GET /api/v1/health`
- `POST /api/v1/documents/parse?version_label=v1` - upload a PDF as form field `pdf`
- `GET /api/v1/documents?version_id=2` - list top-level sections (latest by default)
- `GET /api/v1/versions` - list document versions
- `GET /api/v1/node/{id}` - retrieve a node, its immediate children, full text, and hash
- `GET /api/v1/node/{id}/changes` - show the node's change status and diff preview
- `GET /api/v1/search?q=pressure&version_id=1` - search titles and body text
- `GET /api/v1/changes?to_version=2&from_version=1` - version diff summary
- `POST /api/v1/selection` - save a node selection for QA generation
- `GET /api/v1/generations?selection_id=1` - retrieve generated QA cases with freshness status
- `GET /api/v1/node/{id}/generations` - retrieve QA cases traced to a node

Example request:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/v1/documents/parse?version_label=v1" `
  -F "pdf=@C:\\path\\to\\ct200_manual_v2.pdf"
```

The ingestion response includes the new version metadata and a compact change summary. Use `GET /api/v1/documents?version_id=2` to browse its top-level sections and `GET /api/v1/node/{id}` to read a section and its children. SQLite holds the hierarchy; when `MONGODB_URL` is configured, MongoDB also stores the complete parsed tree in `parsed_documents`.

## Versioning and QA generation

Ingest `v1` and then `v2` using the same source manual name. Each node receives a stable logical ID and a SHA-256 content hash. The version endpoint reports added, modified, unchanged, and removed nodes.

Create a selection with `POST /api/v1/selection`, then call `POST /api/v1/generations` with its `selection_id`. Set `GEMINI_API_KEY` and `MONGODB_URL` in `.env` first. Generated QA cases are Pydantic-validated, retried up to three times for malformed output, and stored in MongoDB. Submitting the same selection creates a separate generation to preserve an audit trail. Retrieve cases by selection (`GET /api/v1/generations?selection_id=1`) or source node (`GET /api/v1/node/{id}/generations`), and check freshness with `GET /api/v1/generations/{generation_id}/staleness?version_id=2`.

## Tests

```bash
pytest
```

The tests cover duplicate headings, parent-child assignment, and content-hash changes.

## Docker (optional)

```bash
docker compose up --build
```
