# Submission

## Implemented

- Keyword search now combines collection, media type, required tags, excluded
  tags, and the existing FTS5 query. Only `active` assets are returned.
- Required tags use AND semantics; excluded tags use OR semantics. Tag names
  are deduplicated and normalized to the application's existing lowercase
  convention. A tag in both lists produces an empty result.
- Results sort by creation time, with `uuid` as a stable tie-breaker, and the
  UI has a 24-item previous/next pagination control and total count.
- CSV export uses exactly the same query builder and ordering as the list,
  without page limits. It contains `uuid`, `title`, `description`, `filename`,
  `media_type`, `tags`, and `created_at`. Tags are joined with `|`.
- CSV is written with Python's `csv.writer`, so UTF-8, commas, quotes, and
  newlines are preserved. Empty exports still contain the column header.
- The library page exposes collection selection, comma-separated include and
  exclude tags, creation-time sorting, active-condition chips, clear filters,
  download, and load/download failure feedback.

## Run and verify

```bash
uv venv --python 3.12
uv pip install -e '.[dev]'
export KEEPSTACK_AI_ENABLED=false
export KEEPSTACK_OCR_ENABLED=false
uv run --no-sync python -m pytest -q
uv run --no-sync python -m keepstack seed
uv run --no-sync python -m keepstack
```

Open `http://localhost:8000` and sign in with `admin` / `admin` for a fresh
database. The assignment-specific tests are in
`tests/test_assignment_search_export.py` and cover combined filters, stable
multi-page ordering, list/export consistency including quoted Chinese text,
and FTS reindexing after an edit.

## Trade-offs and limits

- Pagination uses `LIMIT/OFFSET`, which is appropriate for this small SQLite
  application. It is stable when data does not change, as required, but is not
  a cross-request snapshot.
- Facet counts deliberately remain global active-asset counts; the UI does not
  label them as current-result counts.
- The existing semantic-search API remains available to external clients, but
  its UI entry is hidden because the assignment scopes acceptance to keyword
  search.
