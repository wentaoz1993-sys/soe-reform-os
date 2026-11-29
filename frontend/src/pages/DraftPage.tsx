import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useBoot } from "../Shell";
import type { DraftDetail } from "../types";
import { DOC_KINDS, messageOf } from "../vocab";

export default function DraftPage() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const { boot, reload } = useBoot();
  const [draft, setDraft] = useState<DraftDetail | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("已打开");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [exportPath, setExportPath] = useState("");
  const [ask, setAsk] = useState("");
  const [suggestion, setSuggestion] = useState("");
  const [aiMessage, setAiMessage] = useState("");
  const loaded = useRef("");
  const ran = useRef("");

  function apply(data: DraftDetail) {
    setDraft(data);
    loaded.current = JSON.stringify({
      title: data.title,
      doc_kind: data.doc_kind,
      recipient: data.recipient,
      signer: data.signer,
      sign_date: data.sign_date,
      body: data.body,
    });
  }

  useEffect(() => {
    api<DraftDetail>(`/api/drafts/${id}`).then(apply).catch((err) => setError(messageOf(err)));
    api("/api/usage", { method: "POST", body: JSON.stringify({ type: "draft_open", draft_id: id }) }).catch(() => undefined);
    reload();
  }, [id]);

  useEffect(() => {
    if (!draft) return;
    const payload = {
      title: draft.title,
      doc_kind: draft.doc_kind,
      recipient: draft.recipient,
      signer: draft.signer,
      sign_date: draft.sign_date,
      body: draft.body,
    };
    const serialized = JSON.stringify(payload);
    if (serialized === loaded.current) return;
    setSaved("保存中");
    const timer = window.setTimeout(() => {
      api<DraftDetail>(`/api/drafts/${id}`, { method: "PUT", body: JSON.stringify(payload) })
        .then((data) => {
          loaded.current = serialized;
          setDraft((current) => current ? { ...current, updated_at: data.updated_at, versions: data.versions } : current);
          setSaved("已保存");
        })
        .catch((err) => { setSaved("没有保存"); setError(messageOf(err)); });
    }, 600);
    return () => window.clearTimeout(timer);
  }, [draft, id]);

  async function keepVersion() {
    if (!draft) return;
    await api(`/api/drafts/${id}`, { method: "PUT", body: JSON.stringify(draft) });
    const version = await api(`/api/drafts/${id}/versions`, { method: "POST", body: JSON.stringify({ label: "留版本" }) });
    setSaved("已留版本");
    apply({ ...draft, versions: [version as DraftDetail["versions"][number], ...draft.versions] });
  }

  async function restore(versionId: string) {
    const data = await api<DraftDetail>(`/api/drafts/${id}/restore`, { method: "POST", body: JSON.stringify({ version_id: versionId }) });
    apply(data);
    setSaved("已恢复");
  }

  async function exportDraft(format: "docx" | "md") {
    setWarnings([]);
    const result = await api<{ path: string; warnings: string[] }>(`/api/drafts/${id}/export`, {
      method: "POST",
      body: JSON.stringify({ format }),
    });
    setExportPath(result.path);
    setWarnings(result.warnings || []);
    const fresh = await api<DraftDetail>(`/api/drafts/${id}`);
    apply(fresh);
  }

  async function askModel() {
    setAiMessage("");
    try {
      const result = await api<{ suggestion: string }>(`/api/drafts/${id}/ai`, {
        method: "POST",
        body: JSON.stringify({ input: ask, use_cloud: false, endpoint_id: boot.local_endpoint?.id }),
      });
      setSuggestion(result.suggestion);
    } catch (err) {
      setAiMessage(err instanceof ApiError ? err.message : messageOf(err));
    }
  }

  async function adopt() {
    if (!suggestion.trim()) return;
    const data = await api<DraftDetail>(`/api/drafts/${id}/adopt`, { method: "POST", body: JSON.stringify({ text: suggestion }) });
    apply(data);
    setSuggestion("");
    setSaved("已采纳，并留下了上一版");
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        if (draft) {
          api(`/api/drafts/${id}`, { method: "PUT", body: JSON.stringify(draft) }).then(() => setSaved("已保存")).catch((err) => setError(messageOf(err)));
        }
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [draft, id]);

  useEffect(() => {
    const cmd = params.get("cmd");
    if (!cmd) {
      ran.current = "";
      return;
    }
    if (!draft || ran.current === cmd) return;
    ran.current = cmd;
    const next = new URLSearchParams(params);
    next.delete("cmd");
    setParams(next, { replace: true });
    if (cmd === "version") keepVersion().catch((err) => setError(messageOf(err)));
    if (cmd === "docx") exportDraft("docx").catch((err) => setError(messageOf(err)));
    if (cmd === "md") exportDraft("md").catch((err) => setError(messageOf(err)));
  }, [draft, params]);

  if (error && !draft) return <p className="error">{error}</p>;
  if (!draft) return <p className="muted">正在打开文稿…</p>;

  return (
    <div className="draft-layout">
      <div>
        <p className="kicker"><Link to={`/cases/${draft.case_id}`}>{draft.case_title}</Link> · {saved}</p>
        <input className="case-title" value={draft.title} aria-label="文稿标题" onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
        <div className="inline" style={{ marginTop: 10 }}>
          <select className="select" style={{ width: "auto" }} value={draft.doc_kind} aria-label="文种" onChange={(event) => setDraft({ ...draft, doc_kind: event.target.value })}>
            {DOC_KINDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <input className="line" style={{ width: 160 }} value={draft.recipient} placeholder="主送" aria-label="主送" onChange={(event) => setDraft({ ...draft, recipient: event.target.value })} />
          <input className="line" style={{ width: 140 }} value={draft.signer} placeholder="落款" aria-label="落款" onChange={(event) => setDraft({ ...draft, signer: event.target.value })} />
          <input className="line" style={{ width: 150 }} value={draft.sign_date} placeholder="2026-09-09" aria-label="成文日期" onChange={(event) => setDraft({ ...draft, sign_date: event.target.value })} />
        </div>
        <textarea className="editor" value={draft.body} aria-label="正文" onChange={(event) => setDraft({ ...draft, body: event.target.value })} placeholder="正文。用空行分段，用 ## 写「一、」这一层标题。" />
        <div className="inline">
          <button className="primary" onClick={() => keepVersion().catch((err) => setError(messageOf(err)))}>留版本</button>
          <button className="icon-button" onClick={() => exportDraft("docx").catch((err) => setError(messageOf(err)))}>导出 Word</button>
          <button className="icon-button" onClick={() => exportDraft("md").catch((err) => setError(messageOf(err)))}>导出 Markdown</button>
        </div>
        {error && <p className="error">{error}</p>}
        {exportPath && <p className="muted">已写入 {exportPath}。这是普通正式稿，不是红头发文。</p>}
        {warnings.length > 0 && <div className="note">{warnings.join("\n")}</div>}
        <section className="block">
          <h2>请模型看一遍</h2>
          <p className="muted">将发往本机 {boot.local_endpoint?.base_url || "（未配置）"} / {boot.local_endpoint?.model || "未填模型名"}。本机失败不会改走云端。</p>
          <textarea className="area" value={ask} onChange={(event) => setAsk(event.target.value)} placeholder="希望它注意什么。可以留空。" />
          <button className="primary" onClick={askModel}>看一遍</button>
          {aiMessage && <p className="error">{aiMessage}</p>}
          {suggestion && (
            <>
              <textarea className="area" value={suggestion} onChange={(event) => setSuggestion(event.target.value)} aria-label="模型建议" />
              <button className="text-button" onClick={() => adopt().catch((err) => setError(messageOf(err)))}>采纳并替换，先留下这一版</button>
            </>
          )}
        </section>
      </div>
      <aside className="side-list">
        <h2>版本</h2>
        <ul>
          {draft.versions.length === 0 && <li className="empty">还没有留版本。</li>}
          {draft.versions.map((version) => (
            <li key={version.id}>
              <div>{version.label || "留版本"}</div>
              <div className="meta">{version.created_at.replace("T", " ")}</div>
              <button className="text-button" onClick={() => restore(version.id).catch((err) => setError(messageOf(err)))}>恢复</button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
