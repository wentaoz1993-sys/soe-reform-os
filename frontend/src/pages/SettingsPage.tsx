import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useBoot } from "../Shell";
import type { AuditRow, Endpoint, Settings } from "../types";
import { messageOf } from "../vocab";

const USAGE = [
  ["app_open", "打开"],
  ["case_open", "案件"],
  ["draft_open", "文稿"],
  ["version_kept", "留版本"],
  ["export_done", "导出"],
  ["training_completed", "研修完成"],
] as const;

export default function SettingsPage() {
  const { boot, reload } = useBoot();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [rootPath, setRootPath] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cloudForm, setCloudForm] = useState({ base_url: "", model: "", billing: "unknown" });

  function load() {
    api<Settings>("/api/settings").then(setSettings).catch((err) => setError(messageOf(err)));
    api<Record<string, number>>("/api/usage/summary").then(setCounts).catch(() => undefined);
    api<AuditRow[]>("/api/ai/audit?limit=8").then(setAudit).catch(() => undefined);
  }
  useEffect(() => { load(); }, []);

  const local = settings?.endpoints.find((item) => item.kind === "local");

  async function saveLocal(patch: Partial<Endpoint>) {
    if (!local) return;
    try {
      await api(`/api/settings/endpoints/${local.id}`, { method: "PATCH", body: JSON.stringify(patch) });
      setNotice("");
      load();
      reload();
    } catch (err) {
      setError(messageOf(err));
    }
  }

  async function addRoot(event: FormEvent) {
    event.preventDefault();
    try {
      setSettings(await api<Settings>("/api/import-roots", { method: "POST", body: JSON.stringify({ path: rootPath }) }));
      setRootPath("");
      setError("");
    } catch (err) {
      setError(messageOf(err));
    }
  }

  async function toggleCloud(enabled: boolean) {
    if (enabled && !window.confirm("打开后，只有你每次另外确认，并且案件和附件都标明非敏感，才会走云端。敏感和未标明的内容仍会被拦截。")) return;
    await api("/api/settings/cloud", { method: "PUT", body: JSON.stringify({ enabled }) });
    load();
    reload();
  }

  async function addCloud(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/settings/endpoints", {
        method: "POST",
        body: JSON.stringify({ kind: "cloud", base_url: cloudForm.base_url, model: cloudForm.model, billing: cloudForm.billing, enabled: false }),
      });
      setCloudForm({ base_url: "", model: "", billing: "unknown" });
      load();
    } catch (err) {
      setError(messageOf(err));
    }
  }

  async function probe() {
    try {
      const result = await api<{ message: string }>("/api/ai/probe", { method: "POST", body: JSON.stringify({ endpoint_id: local?.id }) });
      setNotice(result.message);
      setError("");
    } catch (err) {
      setNotice("");
      setError(messageOf(err));
    }
  }

  return (
    <>
      <div className="page-head"><h1 className="page-title">设置</h1></div>
      <p className="lede">数据根里的路径都相对这个文件夹。换电脑时复制整个文件夹，启动时用 LVZHI_DATA_ROOT 指到新位置。本机模型不要打进数据包。</p>
      <section className="block">
        <h2>数据根</h2>
        <p>{boot.data_root}</p>
      </section>
      <section className="block">
        <h2>导入目录</h2>
        <p className="muted">只在你登记的文件夹里浏览和复制。这是这台电脑上的路径，换机器后要重新登记。</p>
        {(settings?.import_roots || []).map((path) => (
          <div className="row" key={path}>
            <span />
            <span>{path}</span>
            <button className="danger" onClick={() => api("/api/import-roots", { method: "DELETE", body: JSON.stringify({ path }) }).then(() => load())}>移除</button>
          </div>
        ))}
        <form className="inline" onSubmit={addRoot}>
          <input className="line" value={rootPath} onChange={(event) => setRootPath(event.target.value)} placeholder="本机文件夹路径" aria-label="导入目录" />
          <button className="icon-button">登记</button>
        </form>
      </section>
      <section className="block">
        <h2>本机模型</h2>
        <p className="muted">默认是本机 OpenAI 兼容接口，例如 Ollama 或 llama.cpp。地址必须是本机或局域网。</p>
        {local && (
          <div className="stack">
            <input className="line" defaultValue={local.base_url} key={local.base_url} aria-label="本机地址" onBlur={(event) => saveLocal({ base_url: event.target.value })} />
            <input className="line" defaultValue={local.model} key={local.model || "model"} placeholder="模型名，例如 qwen2.5" aria-label="模型名" onBlur={(event) => saveLocal({ model: event.target.value })} />
            <div className="inline">
              <button className="primary" onClick={probe}>检查本机接口</button>
              <span className="muted">{local.has_api_key ? "已保存密钥" : "无密钥"}</span>
            </div>
            <input className="line" type="password" placeholder="本机密钥，一般留空。保存后不再显示" aria-label="本机密钥" onBlur={(event) => {
              if (!event.target.value) return;
              api(`/api/settings/endpoints/${local.id}/secret`, { method: "PUT", body: JSON.stringify({ api_key: event.target.value }) }).then(() => { event.target.value = ""; load(); });
            }} />
          </div>
        )}
        {notice && <p className="note">{notice}</p>}
      </section>
      <section className="block">
        <h2>云端</h2>
        <label className="choice">
          <input type="checkbox" checked={Boolean(settings?.cloud_enabled)} onChange={(event) => toggleCloud(event.target.checked)} />
          手动开启云端总开关，默认关闭
        </label>
        <form className="stack" onSubmit={addCloud}>
          <input className="line" value={cloudForm.base_url} onChange={(event) => setCloudForm({ ...cloudForm, base_url: event.target.value })} placeholder="云端地址，默认不填" aria-label="云端地址" />
          <input className="line" value={cloudForm.model} onChange={(event) => setCloudForm({ ...cloudForm, model: event.target.value })} placeholder="模型名" aria-label="云端模型" />
          <select className="select" value={cloudForm.billing} aria-label="计费" onChange={(event) => setCloudForm({ ...cloudForm, billing: event.target.value })}>
            <option value="unknown">尚未确认是否收费（不会调用）</option>
            <option value="free">我确认这个接口免费</option>
          </select>
          <button className="icon-button">添加云端接口（不启用）</button>
        </form>
        {(settings?.endpoints || []).filter((item) => item.kind === "cloud").map((item) => (
          <CloudRow key={item.id} item={item} onChange={load} />
        ))}
      </section>
      <section className="block">
        <h2>本机记录</h2>
        <p>{USAGE.map(([key, label]) => `${label} ${counts[key] || 0}`).join(" · ")}</p>
        {audit.map((row) => (
          <p className="meta" key={row.id}>{row.created_at.replace("T", " ")} · {row.purpose} · {row.blocked ? `已拦截 ${row.block_reason}` : row.success ? "已完成" : "未完成"} · {row.actual_kind || row.intended_kind || "未发出"}</p>
        ))}
      </section>
      {error && <p className="error">{error}</p>}
    </>
  );
}

function CloudRow({ item, onChange }: { item: Endpoint; onChange: () => void }) {
  const [note, setNote] = useState("");
  return (
    <div className="block">
      <div>{item.base_url} · {item.model || "未填模型"} · {item.billing}</div>
      <div className="inline">
        <button className="text-button" onClick={() => api(`/api/settings/endpoints/${item.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !item.enabled }) }).then(onChange).catch((err) => alert(messageOf(err)))}>
          {item.enabled ? "停用" : "启用"}
        </button>
        <button className="text-button" onClick={() => api(`/api/settings/endpoints/${item.id}`, { method: "PATCH", body: JSON.stringify({ billing: "free" }) }).then(onChange).catch((err) => alert(messageOf(err)))}>标为免费</button>
        <button className="text-button" onClick={() => api(`/api/settings/endpoints/${item.id}/approve`, { method: "POST", body: JSON.stringify({ note }) }).then(onChange)}>我批准这个付费接口</button>
        <button className="danger" onClick={() => api(`/api/settings/endpoints/${item.id}`, { method: "DELETE" }).then(onChange)}>删除</button>
      </div>
      <input className="line" value={note} onChange={(event) => setNote(event.target.value)} placeholder="批准时的一句话，可选" aria-label="批准说明" />
    </div>
  );
}
