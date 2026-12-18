import io  # Reads streamed ZIP bytes in memory
import os  # Sets isolated test env variables before importing app.main
import tempfile  # Creates isolated SQLite DB & FAISS cache directory per test run
import zipfile  # Inspects exported clean ZIP contents
from pathlib import Path  # Path helper for temp test DB

# Isolate test database & FAISS cache before FastAPI settings/engine initialize
_TMP_DIR = tempfile.mkdtemp(prefix="codeaudit_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR) / 'test.db'}"
os.environ["CACHE_DIR"] = str(Path(_TMP_DIR) / "cache")
os.environ["DEMO_MODE"] = "true"
os.environ["GROQ_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def test_health_and_sample_scan_lifecycle():
    """Exercise /health, sample scan, fix endpoint, RAG chat, AuditBot, and delete."""
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        scan_resp = client.post("/api/scans", json={"source_type": "sample"})
        assert scan_resp.status_code == 201
        scan_data = scan_resp.json()
        scan_id = scan_data["id"]

        assert scan_data["repo_name"] == "root_mind_exemplar"
        assert scan_data["total_files"] == 4
        assert len(scan_data["files"]) == 4
        assert scan_data["memory_leaks"] >= 1
        assert scan_data["race_conditions"] >= 1
        assert scan_data["anti_patterns"] >= 4

        list_resp = client.get("/api/scans")
        assert list_resp.status_code == 200
        assert any(item["id"] == scan_id for item in list_resp.json())

        finding_id = scan_data["findings"][0]["id"]
        fix_resp = client.post(f"/api/findings/{finding_id}/fix")
        assert fix_resp.status_code == 200
        assert fix_resp.json()["ai_explanation"]

        chat_resp = client.post(
            f"/api/scans/{scan_id}/chat",
            json={"question": "Where is audio buffer memory allocated and processed?"},
        )
        assert chat_resp.status_code == 200
        assert len(chat_resp.json()["citations"]) >= 1

        bot_resp = client.post(
            "/api/assistant",
            json={"message": "How do I fix the memory leak?", "scan_id": scan_id, "history": []},
        )
        assert bot_resp.status_code == 200
        assert bot_resp.json()["reply"]

        del_resp = client.delete(f"/api/scans/{scan_id}")
        assert del_resp.status_code == 204


def test_upload_edit_reaudit_and_download_zip():
    """Verify multi-file upload, manual edit + re-audit to 0 issues, and clean ZIP export."""
    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/scans/upload",
            json={
                "repo_name": "multi-lang-sample",
                "source_type": "upload",
                "files": [
                    {
                        "file_path": "app.py",
                        "content": "import os\n\ndef add_item(x=[]):\n    return x\n",
                    },
                    {
                        "file_path": "index.ts",
                        "content": "var token = 1;\nconsole.log(token);\n",
                    },
                ],
            },
        )
        assert upload_resp.status_code == 201
        data = upload_resp.json()
        scan_id = data["id"]
        assert data["total_files"] == 2
        assert data["total_findings"] >= 4

        # Save rectified app.py and confirm re-audit drops remaining issues to 0
        save_resp = client.put(
            f"/api/scans/{scan_id}/files",
            json={
                "file_path": "app.py",
                "content": "def add_item(x=None):\n    return [] if x is None else x\n",
            },
        )
        assert save_resp.status_code == 200
        save_data = save_resp.json()
        assert save_data["is_clean"] is True
        assert save_data["remaining_count"] == 0
        assert save_data["scan"]["resolved_findings"] >= 2

        # Export ZIP and verify rectified file content is included
        zip_resp = client.get(f"/api/scans/{scan_id}/download")
        assert zip_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            assert set(zf.namelist()) == {"app.py", "index.ts"}
            assert "x=None" in zf.read("app.py").decode("utf-8")

        client.delete(f"/api/scans/{scan_id}")
