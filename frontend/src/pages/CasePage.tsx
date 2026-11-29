import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useBoot } from "../Shell";
import type { CaseDetail, Material, Training } from "../types";
import { CASE_STATUSES, DOC_KINDS, MATERIAL_KINDS, REASONS, messageOf, shortDay } from "../vocab";

type Browse = { path: string; parent: string | null; entries: { name: string; type: string; path: string }[] };

export default function CasePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { boot, reload } = useBoot();
  const [item, setItem] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");
  const [facts, setFacts] = useState("");
  const [judgment, setJudgment] = useState("");
  const [itemTitle, setItemTitle] = useState("");
  const [itemDue, setItemDue] = useState("");
  const [kind, setKind] = useState("basis");
  const [browse, setBrowse] = useState<Browse | null>(null);
  const [purpose, setPurpose] = useState<"ask" | "rehearse" | "review">("ask");
  const [prompt, setPrompt] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [useCloud, setUseCloud] = useState(false);
  const [confirmCloud, setConfirmCloud] = useState(false);
  const [aiMessage, setAiMessage] = useState("");
  const [draftKind, setDraftKind] = useState("request");
  const [due, setDue] = useState("");
  const factsLoaded = useRef("");
  const judgmentLoaded = useRef("");

  function load() {
    api<CaseDetail>(`/api/cases/${id}`).then((data) => {
      setItem(data);
      setFacts(data.facts);
      setJudgment(data.judgment);
      setDue(data.due_at || "");
      factsLoaded.current = data.facts;
      judgmentLoaded.current = data.judgment;
    }).catch((err) => setError(messageOf(err)));
  }

  useEffect(() => {
    load();
    api("/api/usage", { method: "POST", body: JSON.stringify({ type: "case_open", case_id: id }) }).catch(() => undefined);
  }, [id]);

  useEffect(() => {
    if (!item || facts === factsLoaded.current) return;
    const timer = window.setTimeout(() => {
      api(`/api/cases/${id}`, { method: "PATCH", body: JSON.stringify({ facts }) })
        .then(() => { factsLoaded.current = facts; })
        .catch((err) => setError(messageOf(err)));
    }, 700);
    return () => window.clearTimeout(timer);
  }, [facts, id, item]);

  useEffect(() => {
    if (!item || judgment === judgmentLoaded.current) return;
    const timer = window.setTimeout(() => {
      api(`/api/cases/${id}`, { method: "PATCH", body: JSON.stringify({ judgment }) })
        .then(() => { judgmentLoaded.current = judgment; })
        .catch((err) => setError(messageOf(err)));
    }, 700);
    return () => window.clearTimeout(timer);
  }, [judgment, id, item]);

  function run(work: Promise<unknown>) {
    work.then(load).catch((err) => setError(messageOf(err)));
  }

  async function patch(body: Record<string, unknown>) {
    const data = await api<CaseDetail>(`/api/cases/${id}`, { method: "PATCH", body: JSON.stringify(body) });
    setItem((current) => current ? { ...current, ...data, items: current.items, drafts: current.drafts, materials: current.materials, training: current.training } : current);
  }

  async function addItem(event: FormEvent) {
    event.preventDefault();
    if (!itemTitle.trim()) return;
    await api(`/api/cases/${id}/items`, { method: "POST", body: JSON.stringify({ title: itemTitle.trim(), due_at: itemDue }) });
    setItemTitle("");
    setItemDue("");
    load();
  }

  async function openBrowse(path: string) {
    const data = await api<Browse>(`/api/browse?path=${encodeURIComponent(path)}`);
    setBrowse(data);
  }

  async function importPaths(paths: string[]) {
    await api(`/api/cases/${id}/materials/import`, { method: "POST", body: JSON.stringify({ paths, kind }) });
    load();
  }

  async function upload(files: FileList | null) {
    if (!files || files.length === 0) return;
    const form = new FormData();
    form.set("kind", kind);
    for (const file of Array.from(files)) form.append("files", file);
    await api(`/api/cases/${id}/materials/upload`, { method: "POST", body: form });
    load();
  }

  async function createDraft() {
    const draft = await api<{ id: string }>(`/api/cases/${id}/drafts`, { method: "POST", body: JSON.stringify({ doc_kind: draftKind }) });
    await reload();
    navigate(`/drafts/${draft.id}`);
  }

  function effectiveCloudBlocked() {
    if (!item) return true;
    if (item.sensitivity !== "non_sensitive") return true;
    return item.materials.some((material) => picked.includes(material.id) && material.effective_sensitivity !== "non_sensitive");
  }

  async function runModel() {
    setAiMessage("");
    try {
      const result = await api<{ training: Training }>(`/api/cases/${id}/training/run`, {
        method: "POST",
        body: JSON.stringify({
          purpose,
          input: prompt,
          draft_id: item?.current_draft_id,
          material_ids: picked,
          use_cloud: useCloud,
          cloud_confirmed: confirmCloud,
          endpoint_id: useCloud ? undefined : boot.local_endpoint?.id,
        }),
      });
      setPrompt("");
      setAiMessage(result.training.output);
      load();
    } catch (err) {
      setAiMessage(err instanceof ApiError ? err.message : messageOf(err));
    }
  }

  async function keepNote() {
    await api(`/api/cases/${id}/training`, {
      method: "POST",
      body: JSON.stringify({ type: purpose, input: prompt, output: "", status: "open" }),
    });
    setPrompt("");
    load();
  }

  async function saveTraining(row: Training, body: Partial<Training> & { status?: string }) {
    await api(`/api/training/${row.id}`, { method: "PATCH", body: JSON.stringify(body) });
    load();
  }

  if (error && !item) return <p className="error">{error}</p>;
  if (!item) return <p className="muted">正在打开案件…</p>;

  return (
    <>
      <input
        className="case-title"
        value={item.title}
        aria-label="案件标题"
        onChange={(event) => setItem({ ...item, title: event.target.value })}
        onBlur={() => patch({ title: item.title })}
      />
      <div className="inline" style={{ marginTop: 8 }}>
        <select className="select" style={{ width: "auto" }} value={item.status} onChange={(event) => run(patch({ status: event.target.value }))} aria-label="状态">
          {CASE_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <input className="line" style={{ width: "auto" }} type="date" value={due} aria-label="期限" onChange={(event) => setDue(event.target.value)} onBlur={() => { if (due !== (item.due_at || "")) patch({ due_at: due }).catch((err) => setError(messageOf(err))); }} />
        <select className="select" style={{ width: "auto" }} value={item.sensitivity} aria-label="敏感" onChange={(event) => run(patch({ sensitivity: event.target.value }))}>
          <option value="sensitive">敏感</option>
          <option value="non_sensitive">非敏感</option>
          <option value="unset">未标明</option>
        </select>
        <select className="select" style={{ width: "auto" }} value={item.sensitivity_reason || ""} aria-label="原因" onChange={(event) => run(patch(event.target.value ? { sensitivity_reason: event.target.value } : { clear_reason: true }))}>
          <option value="">原因</option>
          {REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>
      <nav className="anchors">
        <a href="#facts">事实</a>
        <a href="#items">事项</a>
        <a href="#materials">材料</a>
        <a href="#drafts">文稿</a>
        <a href="#judgment">判断</a>
        <a href="#review">复盘</a>
      </nav>
      {error && <p className="error">{error}</p>}

      <section className="block" id="facts">
        <h2>事实</h2>
        <textarea className="area" value={facts} onChange={(event) => setFacts(event.target.value)} placeholder="要点、数据、依据。短文即可。" />
      </section>

      <section className="block" id="items">
        <h2>事项</h2>
        {item.items.map((row) => (
          <div className="row" key={row.id}>
            <input className="check" type="checkbox" checked={row.status === "done"} aria-label={row.title} onChange={() => run(api(`/api/items/${row.id}`, { method: "PATCH", body: JSON.stringify({ status: row.status === "done" ? "open" : "done" }) }))} />
            <span className={row.status === "done" ? "muted" : ""}>{row.title}</span>
            <span className="meta">{shortDay(row.due_at)}</span>
          </div>
        ))}
        <form className="inline" onSubmit={addItem}>
          <input className="line" value={itemTitle} onChange={(event) => setItemTitle(event.target.value)} placeholder="要盯的一件事" aria-label="新事项" />
          <input className="line" style={{ width: "auto" }} type="date" value={itemDue} onChange={(event) => setItemDue(event.target.value)} aria-label="事项期限" />
          <button className="primary">加上</button>
        </form>
      </section>

      <section className="block" id="materials">
        <h2>材料</h2>
        {item.materials.map((material) => (
          <MaterialRow key={material.id} material={material} onChange={load} />
        ))}
        <div className="inline">
          <select className="select" style={{ width: "auto" }} value={kind} onChange={(event) => setKind(event.target.value)} aria-label="材料类型">
            {MATERIAL_KINDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <label className="text-button">
            从本机选择文件
            <input hidden type="file" multiple onChange={(event) => upload(event.target.files)} />
          </label>
        </div>
        <ImportBrowser onOpen={openBrowse} browse={browse} onImport={importPaths} />
      </section>

      <section className="block" id="drafts">
        <h2>文稿</h2>
        {item.drafts.map((draft) => (
          <Link key={draft.id} to={`/drafts/${draft.id}`} className="row">
            <span />
            <span className="title">{draft.title}{draft.id === item.current_draft_id ? " · 当前" : ""}</span>
            <span className="meta">{draft.updated_at.slice(5, 16)}</span>
          </Link>
        ))}
        <div className="inline">
          <select className="select" style={{ width: "auto" }} value={draftKind} onChange={(event) => setDraftKind(event.target.value)} aria-label="文种">
            {DOC_KINDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <button className="primary" onClick={createDraft}>写一篇</button>
        </div>
      </section>

      <section className="block" id="judgment">
        <h2>判断</h2>
        <textarea className="area" value={judgment} onChange={(event) => setJudgment(event.target.value)} placeholder="可选路径、风险、口径。" />
        <TrainingList rows={item.training.filter((row) => row.type !== "review")} onSave={saveTraining} />
      </section>

      <section className="block" id="review">
        <h2>复盘</h2>
        <TrainingList rows={item.training.filter((row) => row.type === "review")} onSave={saveTraining} />
        <div className="stack" id="compose">
          <div className="choice">
            {(["ask", "rehearse", "review"] as const).map((value) => (
              <label key={value}>
                <input type="radio" name="purpose" checked={purpose === value} onChange={() => setPurpose(value)} />
                {value === "ask" ? "追问" : value === "rehearse" ? "预演" : "复盘"}
              </label>
            ))}
          </div>
          <textarea className="area" value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder={purpose === "review" ? "当时怎么判断，稿改了什么，结果如何。" : "你要追问或预演的问题。"} />
          {item.materials.length > 0 && (
            <div className="choice">
              {item.materials.map((material) => (
                <label key={material.id}>
                  <input
                    type="checkbox"
                    checked={picked.includes(material.id)}
                    onChange={() => setPicked((current) => current.includes(material.id) ? current.filter((one) => one !== material.id) : [...current, material.id])}
                  />
                  {material.filename}
                  <span className="mark">{material.effective_sensitivity_label}</span>
                </label>
              ))}
            </div>
          )}
          <p className="muted">
            {useCloud
              ? "你已选择这次走云端。只有非敏感且再次确认才会发出。"
              : `将发往本机 ${boot.local_endpoint?.base_url || "（未配置）"} / ${boot.local_endpoint?.model || "未填模型名"}`}
          </p>
          {boot.cloud_enabled && !effectiveCloudBlocked() && (
            <label className="choice">
              <input type="checkbox" checked={useCloud} onChange={(event) => { setUseCloud(event.target.checked); setConfirmCloud(false); }} />
              这次用云端
              {useCloud && (
                <input type="checkbox" checked={confirmCloud} onChange={(event) => setConfirmCloud(event.target.checked)} />
              )}
              {useCloud && "我确认这一次"}
            </label>
          )}
          {boot.cloud_enabled && effectiveCloudBlocked() && <p className="muted">这份案件或附件已标为敏感，或尚未标明，不能改用云端。</p>}
          {!boot.cloud_enabled && <p className="muted">云端未开启。</p>}
          <div className="inline">
            <button className="primary" onClick={runModel} disabled={useCloud && !confirmCloud}>发给模型</button>
            <button className="text-button" onClick={keepNote}>只记下来</button>
          </div>
          {aiMessage && <div className="note">{aiMessage}</div>}
        </div>
      </section>
    </>
  );
}

function MaterialRow({ material, onChange }: { material: Material; onChange: () => void }) {
  return (
    <div className="row">
      <span />
      <span>
        <a href={`/api/files?path=${encodeURIComponent(material.stored_path)}`}>{material.filename}</a>
        <span className="meta"> · {material.kind_label} · {material.effective_sensitivity_label}</span>
      </span>
      <button className="danger" onClick={() => api(`/api/materials/${material.id}`, { method: "DELETE" }).then(onChange)}>移除</button>
    </div>
  );
}

function TrainingList({ rows, onSave }: { rows: Training[]; onSave: (row: Training, body: { takeaway?: string; output?: string; status?: string }) => Promise<void> }) {
  if (rows.length === 0) return <p className="empty">还没有记录。</p>;
  return (
    <>
      {rows.map((row) => (
        <article key={row.id} className="block">
          <div className="meta">{row.type_label} · {row.status_label}{row.model_name ? ` · ${row.model_name}` : ""}</div>
          {row.input && <p>{row.input}</p>}
          <textarea className="area" defaultValue={row.output} aria-label="模型回答" onBlur={(event) => onSave(row, { output: event.target.value })} />
          <input className="line" defaultValue={row.takeaway} placeholder="留下一句要点" aria-label="要点" onBlur={(event) => onSave(row, { takeaway: event.target.value })} />
          {row.status !== "done" && <button className="text-button" onClick={() => onSave(row, { status: "done" })}>标记完成</button>}
        </article>
      ))}
    </>
  );
}

function ImportBrowser({ onOpen, browse, onImport }: { onOpen: (path: string) => void; browse: Browse | null; onImport: (paths: string[]) => Promise<void> }) {
  const [roots, setRoots] = useState<string[]>([]);
  const [path, setPath] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ import_roots: string[] }>("/api/settings").then((data) => setRoots(data.import_roots)).catch((err) => setError(messageOf(err)));
  }, []);

  async function addRoot(event: FormEvent) {
    event.preventDefault();
    try {
      const data = await api<{ import_roots: string[] }>("/api/import-roots", { method: "POST", body: JSON.stringify({ path }) });
      setRoots(data.import_roots);
      setPath("");
    } catch (err) {
      setError(messageOf(err));
    }
  }

  return (
    <div className="stack" style={{ marginTop: 12 }}>
      <form className="inline" onSubmit={addRoot}>
        <input className="line" value={path} onChange={(event) => setPath(event.target.value)} placeholder="登记一个本机文件夹" aria-label="导入目录" />
        <button className="icon-button">登记</button>
      </form>
      {error && <p className="error">{error}</p>}
      <div className="choice">
        {roots.map((root) => <button key={root} className="text-button" onClick={() => onOpen(root)}>{root}</button>)}
      </div>
      {browse && (
        <div>
          <div className="inline">
            <span className="muted">{browse.path}</span>
            {browse.parent && <button className="text-button" onClick={() => onOpen(browse.parent!)}>上一级</button>}
            <button className="text-button" onClick={() => onImport([browse.path])}>导入此文件夹</button>
          </div>
          {browse.entries.map((entry) => (
            <div className="row" key={entry.path}>
              <span />
              <button className="text-button" onClick={() => entry.type === "dir" ? onOpen(entry.path) : onImport([entry.path])}>{entry.name}</button>
              <span className="meta">{entry.type === "dir" ? "文件夹" : "文件"}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
