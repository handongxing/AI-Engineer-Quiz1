"""Acceptance coverage for the composable-search assignment."""
import csv
import io
import os
import tempfile
import uuid

os.environ.setdefault("KEEPSTACK_DATA_DIR", tempfile.mkdtemp(prefix="keepstack-assignment-test-"))
os.environ.setdefault("KEEPSTACK_AI_ENABLED", "false")

from keepstack import ingest, search
from keepstack.db import get_conn, init_db


PREFIX = "quizharbor-"


def setup_module(_):
    init_db()


def _asset(title, created_at="2026-01-01T00:00:00Z", description=""):
    conn = get_conn()
    value = str(uuid.uuid4())
    cursor = conn.execute(
        """INSERT INTO assets (uuid, sha256, filename, original_filename, mime_type, media_type,
           ext, size, title, description, status, storage_key, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (value, value, f"{title}.jpg", f"{title}.jpg", "image/jpeg", "image", "jpg", 1,
         title, description, "active", value, created_at, created_at),
    )
    conn.execute(
        "INSERT INTO asset_fts (rowid, title, description, alt_text, filename, tags, metadata_text, custom_text) "
        "VALUES (?,?,?,?,?,?,?,?)", (cursor.lastrowid, title, description, "", f"{title}.jpg", "", "", ""),
    )
    conn.commit()
    return cursor.lastrowid, value


def _tag(asset_id, name):
    conn = get_conn()
    conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
    tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
    conn.execute("INSERT INTO asset_tags (asset_id, tag_id, source) VALUES (?,?,?)", (asset_id, tag_id, "manual"))
    ingest.reindex_fts(asset_id)


def _collection_with(asset_id):
    conn = get_conn()
    cursor = conn.execute(
        "INSERT INTO collections (uuid, name, kind, created_at) VALUES (?,?,?,?)",
        (str(uuid.uuid4()), "Quiz collection", "folder", "2026-01-01T00:00:00Z"),
    )
    conn.execute("INSERT INTO collection_assets (collection_id, asset_id) VALUES (?,?)", (cursor.lastrowid, asset_id))
    conn.commit()
    return cursor.lastrowid


def test_combined_filter_and_conflicting_tags_return_expected_assets():
    good_id, good_uuid = _asset(PREFIX + "good")
    internal_id, _ = _asset(PREFIX + "internal")
    incomplete_id, _ = _asset(PREFIX + "incomplete")
    for tag in ("approved", "campaign"):
        _tag(good_id, tag); _tag(internal_id, tag)
    _tag(internal_id, "internal"); _tag(incomplete_id, "approved")
    collection_id = _collection_with(good_id)

    result = search.search(q="quizharbor", collection_id=collection_id,
                           include_tags=["APPROVED", "campaign", "campaign"], exclude_tags=["internal"])
    assert [item["uuid"] for item in result["items"]] == [good_uuid]
    assert search.search(q="quizharbor", include_tags=["approved"], exclude_tags=["approved"])["total"] == 0


def test_pagination_is_stable_when_created_at_is_identical():
    created = [_asset(f"{PREFIX}page-{index:02d}")[1] for index in range(30)]
    first = search.search(q="quizharbor", sort="created_asc", limit=24, offset=0)
    second = search.search(q="quizharbor", sort="created_asc", limit=24, offset=24)
    page_ids = [item["uuid"] for item in first["items"] + second["items"]]
    assert len(page_ids) == len(set(page_ids))
    assert set(created).issubset(set(page_ids))


def test_csv_export_matches_list_and_handles_quoted_unicode_fields():
    asset_id, wanted_uuid = _asset(PREFIX + "csv", description='中文, "quoted"\nnext line')
    _tag(asset_id, "approved"); _tag(asset_id, "campaign")
    listing = search.search(q="quizharbor", include_tags=["approved", "campaign"], sort="created_desc", limit=200)
    payload = search.export_csv(q="quizharbor", include_tags=["approved", "campaign"], sort="created_desc")
    rows = list(csv.DictReader(io.StringIO(payload)))
    assert [row["uuid"] for row in rows] == [item["uuid"] for item in listing["items"]]
    exported = next(row for row in rows if row["uuid"] == wanted_uuid)
    assert exported["description"] == '中文, "quoted"\nnext line'


def test_reindexed_edit_is_visible_to_next_search_and_export():
    asset_id, asset_uuid = _asset(PREFIX + "before", description="old words")
    conn = get_conn()
    conn.execute("UPDATE assets SET title = ?, description = ? WHERE id = ?", ("edited harbor title", "edited words", asset_id))
    conn.commit(); ingest.reindex_fts(asset_id)
    assert asset_uuid in [item["uuid"] for item in search.search(q="edited harbor", limit=200)["items"]]
    assert asset_uuid in [row["uuid"] for row in search.export_rows(q="edited harbor")]
