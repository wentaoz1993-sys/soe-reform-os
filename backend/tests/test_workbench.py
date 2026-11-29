"""Fictional cases only. Nothing here is a real work file."""

import json
import shutil
from pathlib import Path

from backend.app.ai_router import AiConnectionError
from backend.app.main import create_app
from backend.app.models import Draft, ExportRecord, Material, Version
from backend.app.paths import REPO_ROOT, is_portable_relative
from backend.app.settings_store import load_settings, save_settings
from backend.tests.client import TestClient


def test_first_run_creates_a_pack_outside_the_repo(tmp_path, monkeypatch):
    pointer = tmp_path / "pointer"
    monkeypatch.setenv("LVZHI_POINTER_FILE", str(pointer))
    monkeypatch.delenv("LVZHI_DATA_ROOT", raising=False)
    app = create_app()
    with TestClient(app) as client:
        status = client.get("/api/bootstrap")
        assert status.status_code == 200
        assert status.json()["configured"] is False
        refused = client.post("/api/setup", json={"path": str(REPO_ROOT / "not-a-pack")})
        assert refused.status_code == 400
        root = tmp_path / "履职台"
        created = client.post("/api/setup", json={"path": str(root)})
        assert created.status_code == 200, created.text
        body = created.json()
        assert body["configured"] is True
        assert (root / "config" / "settings.json").is_file()
        assert (root / "config" / "prompts" / "ask.md").is_file()
        assert (root / "config" / "prompts" / "rehearse.md").is_file()
        assert (root / "config" / "prompts" / "review.md").is_file()
        settings = json.loads((root / "config" / "settings.json").read_text(encoding="utf-8"))
        assert settings["cloud_enabled"] is False
        assert settings["endpoints"][0]["kind"] == "local"
        assert settings["endpoints"][0]["base_url"].startswith("http://127.0.0.1")
        assert all(item["kind"] != "cloud" for item in settings["endpoints"])
        assert str(root) not in (root / "config" / "settings.json").read_text(encoding="utf-8")
    reopened = create_app()
    assert reopened.state.configured is True
    assert reopened.state.data_root == root.resolve()
    reopened.state.engine.dispose()


def test_case_today_import_draft_and_copy(client, pack, tmp_path):
    created = client.post("/api/cases", json={"title": "虚构：仓库屋顶漏水", "sensitivity": "sensitive"})
    assert created.status_code == 200, created.text
    case_id = created.json()["id"]
    overdue = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：补一张现场说明", "due_at": "2026-11-20"})
    today_item = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：今天要交的口径", "due_at": "2026-11-29"})
    week_item = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：下周核对", "due_at": "2026-12-06"})
    later = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：更后面的事", "due_at": "2026-12-07"})
    floating = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：还没定日子"})
    done = client.post(f"/api/cases/{case_id}/items", json={"title": "虚构：已经做完", "due_at": "2026-11-01"})
    assert done.status_code == 200
    assert client.patch(f"/api/items/{done.json()['id']}", json={"status": "done"}).status_code == 200

    bare = client.post("/api/cases", json={"title": "虚构：只有案件期限", "sensitivity": "non_sensitive"})
    bare_id = bare.json()["id"]
    assert client.patch(f"/api/cases/{bare_id}", json={"due_at": "2026-11-29", "facts": "虚构事实，没有真实单位。"}).status_code == 200
    loose = client.post("/api/cases", json={"title": "虚构：有期限也有未排期事项", "sensitivity": "unset"})
    loose_id = loose.json()["id"]
    client.patch(f"/api/cases/{loose_id}", json={"due_at": "2026-11-29"})
    client.post(f"/api/cases/{loose_id}/items", json={"title": "虚构：未排期但仍要看见"})

    from backend.app import today_brief

    original = today_brief.today_local
    today_brief.today_local = lambda: "2026-11-29"
    try:
        brief = client.get("/api/today")
    finally:
        today_brief.today_local = original
    assert brief.status_code == 200, brief.text
    data = brief.json()
    assert data["date"] == "2026-11-29"

    def titles(name):
        return [row["title"] for row in data[name]]

    assert "虚构：补一张现场说明" in titles("overdue")
    assert "虚构：今天要交的口径" in titles("today")
    assert "本案期限" in titles("today")
    assert "虚构：下周核对" in titles("upcoming")
    assert "虚构：还没定日子" in titles("unscheduled")
    assert "虚构：未排期但仍要看见" in titles("unscheduled")
    assert "虚构：更后面的事" not in titles("overdue") + titles("today") + titles("upcoming") + titles("unscheduled")
    assert "虚构：已经做完" not in titles("overdue")
    case_due_titles = [row["case_title"] for row in data["today"] if row["kind"] == "case_due"]
    assert "虚构：只有案件期限" in case_due_titles
    assert "虚构：有期限也有未排期事项" in case_due_titles
    assert overdue.json()["id"]
    assert today_item.json()["id"] and week_item.json()["id"] and later.json()["id"] and floating.json()["id"]

    source = tmp_path / "incoming"
    source.mkdir()
    (source / "虚构依据.txt").write_text("这是虚构的依据，不是内部文件。", encoding="utf-8")
    nested = source / "notes"
    nested.mkdir()
    (nested / "虚构数据.csv").write_text("项目,数值\n虚构,1\n", encoding="utf-8")
    assert client.post("/api/import-roots", json={"path": str(source)}).status_code == 200
    imported = client.post(
        f"/api/cases/{case_id}/materials/import",
        json={"paths": [str(source)], "kind": "basis"},
    )
    assert imported.status_code == 200, imported.text
    added = imported.json()["added"]
    assert len(added) == 2
    for item in added:
        assert is_portable_relative(item["stored_path"])
        assert (pack / item["stored_path"]).read_bytes()
        assert item["source_path"].startswith(str(source))
    outside = client.post(
        f"/api/cases/{case_id}/materials/import",
        json={"paths": ["/etc"], "kind": "other"},
    )
    assert outside.status_code == 200
    assert outside.json()["added"] == []
    assert outside.json()["skipped"]

    draft = client.post(f"/api/cases/{case_id}/drafts", json={"title": "关于虚构屋顶漏水的请示", "doc_kind": "request"})
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["id"]
    saved = client.put(
        f"/api/drafts/{draft_id}",
        json={
            "recipient": "虚构办公室",
            "signer": "虚构处",
            "sign_date": "2026-09-09",
            "body": "这是正文需要缩进。\n\n## 一、情况\n\n第二段仍是虚构。",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["body"].startswith("这是正文")
    version = client.post(f"/api/drafts/{draft_id}/versions", json={"label": "送出前"})
    assert version.status_code == 200, version.text
    assert is_portable_relative(version.json()["snapshot_path"])

    exported = client.post(f"/api/drafts/{draft_id}/export", json={"format": "docx"})
    assert exported.status_code == 200, exported.text
    export_body = exported.json()
    assert is_portable_relative(export_body["path"])
    assert export_body["path"].endswith(".docx")
    assert (pack / export_body["path"]).is_file()
    assert any("方正小标宋简体" in line for line in export_body["warnings"])
    markdown = client.post(f"/api/drafts/{draft_id}/export", json={"format": "md"})
    assert markdown.status_code == 200
    md_text = (pack / markdown.json()["path"]).read_text(encoding="utf-8")
    assert "2026年9月9日" in md_text
    assert "2026年09月" not in md_text
    assert "虚构办公室" in md_text

    blocked = client.get("/api/files", params={"path": "../config/secrets.json"})
    assert blocked.status_code == 400
    assert client.get("/api/files", params={"path": "/etc/passwd"}).status_code == 400
    opened = client.get("/api/files", params={"path": added[0]["stored_path"]})
    assert opened.status_code == 200
    assert "虚构" in opened.content.decode("utf-8")

    client.post("/api/usage", json={"type": "app_open"})
    client.post("/api/usage", json={"type": "case_open", "case_id": case_id})
    summary = client.get("/api/usage/summary").json()
    assert summary["app_open"] == 1
    assert summary["case_open"] == 1
    assert summary["version_kept"] >= 1
    assert summary["export_done"] == 2

    copied = tmp_path / "other-machine" / "pack"
    shutil.copytree(pack, copied)
    moved = create_app(copied)
    try:
        with TestClient(moved) as other:
            again = other.get(f"/api/cases/{case_id}")
            assert again.status_code == 200, again.text
            assert again.json()["title"] == "虚构：仓库屋顶漏水"
            draft_again = other.get(f"/api/drafts/{draft_id}")
            assert "这是正文需要缩进" in draft_again.json()["body"]
            material = again.json()["materials"][0]
            assert is_portable_relative(material["stored_path"])
            assert (copied / material["stored_path"]).is_file()
            assert other.get("/api/files", params={"path": material["stored_path"]}).status_code == 200
            version_path = draft_again.json()["versions"][0]["snapshot_path"]
            assert is_portable_relative(version_path)
            assert (copied / version_path).is_file()
            session = moved.state.Session()
            try:
                for row in session.query(Material):
                    assert is_portable_relative(row.stored_path)
                for row in session.query(Draft):
                    assert is_portable_relative(row.body_path)
                for row in session.query(Version):
                    assert is_portable_relative(row.snapshot_path)
                for row in session.query(ExportRecord):
                    assert is_portable_relative(row.output_path)
            finally:
                session.close()
    finally:
        if moved.state.engine is not None:
            moved.state.engine.dispose()


def test_training_queue_uses_the_same_records(client, monkeypatch):
    from backend.app import today_brief

    monkeypatch.setattr(today_brief, "today_local", lambda: "2026-11-29")
    case = client.post("/api/cases", json={"title": "虚构：口径还没想清", "sensitivity": "unset"}).json()
    home = client.get("/api/training").json()
    assert any(item["id"] == case["id"] for item in home["ask"])
    assert any(item["id"] == case["id"] for item in home["rehearse"])
    assert home["review"] == []
    manual = client.post(
        f"/api/cases/{case['id']}/training",
        json={"type": "ask", "input": "虚构问题：这句依据从哪来？", "output": "虚构回答", "takeaway": "虚构要点：先写来源", "status": "done"},
    )
    assert manual.status_code == 200, manual.text
    home = client.get("/api/training").json()
    assert all(item["id"] != case["id"] for item in home["ask"])
    assert any(item["takeaway"] == "虚构要点：先写来源" for item in home["done"])
    found = client.get("/api/training", params={"q": "先写来源"}).json()
    assert len(found["done"]) == 1
    assert client.patch(f"/api/cases/{case['id']}", json={"status": "closed"}).status_code == 200
    home = client.get("/api/training").json()
    assert any(item["id"] == case["id"] for item in home["review"])
    assert all(item["id"] != case["id"] for item in home["ask"])
    summary = client.get("/api/usage/summary").json()
    assert summary["training_completed"] == 1


def test_ai_router_blocks_before_http(client, pack, monkeypatch):
    calls = []

    def explode(url, payload, headers, timeout=90):
        calls.append(url)
        raise AssertionError(f"should not call {url}")

    monkeypatch.setattr("backend.app.ai_router.http_post", explode)
    case = client.post("/api/cases", json={"title": "虚构：敏感请示", "sensitivity": "sensitive"}).json()
    client.patch(f"/api/cases/{case['id']}", json={"facts": "虚构事实标记-不应出现在审计里"})
    client.patch("/api/settings/endpoints/local-default", json={"model": "qwen-test"})
    cloud = client.post(
        "/api/settings/endpoints",
        json={
            "kind": "cloud",
            "base_url": "https://203.0.113.10/v1",
            "model": "cloud-test",
            "billing": "free",
            "enabled": True,
        },
    )
    assert cloud.status_code == 200, cloud.text
    cloud_id = cloud.json()["id"]

    off = client.post(
        f"/api/cases/{case['id']}/training/run",
        json={"purpose": "ask", "input": "虚构追问", "use_cloud": True, "cloud_confirmed": True, "endpoint_id": cloud_id},
    )
    assert off.status_code == 403
    assert "云端未开启" in off.json()["message"]
    assert calls == []

    client.put("/api/settings/cloud", json={"enabled": True})
    blocked = client.post(
        f"/api/cases/{case['id']}/training/run",
        json={"purpose": "ask", "input": "虚构追问", "use_cloud": True, "cloud_confirmed": True, "endpoint_id": cloud_id},
    )
    assert blocked.status_code == 403, blocked.text
    assert "没有发到云端" in blocked.json()["message"]
    assert calls == []

    unmarked = client.post("/api/cases", json={"title": "虚构：还没标明", "sensitivity": "unset"}).json()
    unmarked_block = client.post(
        f"/api/cases/{unmarked['id']}/training/run",
        json={"purpose": "rehearse", "input": "虚构预演", "use_cloud": True, "cloud_confirmed": True, "endpoint_id": cloud_id},
    )
    assert unmarked_block.status_code == 403
    assert calls == []

    clear = client.post("/api/cases", json={"title": "虚构：明确非敏感", "sensitivity": "non_sensitive"}).json()
    upload = client.post(
        f"/api/cases/{clear['id']}/materials/upload",
        data={"kind": "other"},
        files={"files": ("虚构.txt", "虚构附件正文".encode(), "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    material_id = upload.json()["added"][0]["id"]
    client.patch(f"/api/materials/{material_id}", json={"sensitivity_override": "sensitive"})
    override = client.post(
        f"/api/cases/{clear['id']}/training/run",
        json={
            "purpose": "ask",
            "input": "虚构追问",
            "material_ids": [material_id],
            "use_cloud": True,
            "cloud_confirmed": True,
            "endpoint_id": cloud_id,
        },
    )
    assert override.status_code == 403
    assert calls == []

    settings = load_settings(pack)
    for item in settings["endpoints"]:
        if item["id"] == cloud_id:
            item["billing"] = "unknown"
            item["enabled"] = True
    save_settings(pack, settings)
    billing = client.post(
        f"/api/cases/{clear['id']}/training/run",
        json={"purpose": "ask", "input": "虚构追问", "use_cloud": True, "cloud_confirmed": True, "endpoint_id": cloud_id},
    )
    assert billing.status_code == 403
    assert "批准" in billing.json()["message"]
    assert calls == []

    audit = client.get("/api/ai/audit").json()
    assert audit
    assert all(row["blocked"] for row in audit)
    blob = json.dumps(audit, ensure_ascii=False)
    assert "虚构事实标记" not in blob
    assert "虚构附件正文" not in blob
    assert "super-secret" not in blob


def test_local_failure_does_not_fall_back_to_cloud(client, pack, monkeypatch):
    calls = []

    def fail(url, payload, headers, timeout=90):
        calls.append(url)
        if "203.0.113.10" in url:
            raise AssertionError("fell back to cloud")
        raise AiConnectionError("down")

    monkeypatch.setattr("backend.app.ai_router.http_post", fail)
    client.patch("/api/settings/endpoints/local-default", json={"model": "qwen-test"})
    client.post(
        "/api/settings/endpoints",
        json={
            "kind": "cloud",
            "base_url": "https://203.0.113.10/v1",
            "model": "cloud-test",
            "billing": "free",
            "enabled": True,
        },
    )
    client.put("/api/settings/cloud", json={"enabled": True})
    case = client.post("/api/cases", json={"title": "虚构：本机失败", "sensitivity": "non_sensitive"}).json()
    response = client.post(
        f"/api/cases/{case['id']}/training/run",
        json={"purpose": "review", "input": "虚构复盘", "use_cloud": False},
    )
    assert response.status_code == 502, response.text
    assert "没有改走云端" in response.json()["message"]
    assert len(calls) == 1
    assert "127.0.0.1" in calls[0]


def test_allowed_local_call_keeps_a_training_record(client, monkeypatch):
    def ok(url, payload, headers, timeout=90):
        assert "127.0.0.1" in url
        assert "虚构追问" in payload["messages"][1]["content"]
        return {"choices": [{"message": {"content": "虚构模型：依据还要补一句。"}}]}

    monkeypatch.setattr("backend.app.ai_router.http_post", ok)
    client.patch("/api/settings/endpoints/local-default", json={"model": "qwen-test"})
    case = client.post("/api/cases", json={"title": "虚构：本机追问", "sensitivity": "sensitive"}).json()
    response = client.post(
        f"/api/cases/{case['id']}/training/run",
        json={"purpose": "ask", "input": "虚构追问", "use_cloud": False},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "local"
    assert body["training"]["output"] == "虚构模型：依据还要补一句。"
    assert body["training"]["case_id"] == case["id"]
    listed = client.get(f"/api/cases/{case['id']}").json()["training"]
    assert listed[0]["id"] == body["training"]["id"]
    secret = client.put("/api/settings/endpoints/local-default/secret", json={"api_key": "local-only-secret"})
    assert secret.status_code == 200
    assert "local-only-secret" not in client.get("/api/settings").text
    assert client.get("/api/settings").json()["endpoints"][0]["has_api_key"] is True


def test_public_cloud_url_cannot_be_saved_as_local(client):
    response = client.patch(
        "/api/settings/endpoints/local-default",
        json={"base_url": "https://api.example.com/v1"},
    )
    assert response.status_code == 400
    assert "公网" in response.json()["detail"]
