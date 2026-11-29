import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { CaseBrief } from "../types";
import { CASE_STATUSES, messageOf, shortDay } from "../vocab";

export default function CasesPage() {
  const [params] = useSearchParams();
  const [rows, setRows] = useState<CaseBrief[] | null>(null);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [sensitivity, setSensitivity] = useState("");
  const [query, setQuery] = useState("");

  function load(q = query) {
    api<CaseBrief[]>(`/api/cases?q=${encodeURIComponent(q)}`).then(setRows).catch((err) => setError(messageOf(err)));
  }
  useEffect(() => { load(""); }, []);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!title.trim() || !sensitivity) return;
    await api("/api/cases", { method: "POST", body: JSON.stringify({ title: title.trim(), sensitivity }) });
    setTitle("");
    setSensitivity("");
    load();
  }

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">案件</h1>
      </div>
      <form className="stack" onSubmit={create}>
        <input
          className="line"
          autoFocus={params.get("new") === "1"}
          placeholder="新案件标题"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          aria-label="新案件标题"
        />
        <div className="choice">
          {[
            ["sensitive", "敏感"],
            ["non_sensitive", "非敏感"],
            ["unset", "稍后标明"],
          ].map(([value, label]) => (
            <label key={value}>
              <input type="radio" name="sensitivity" checked={sensitivity === value} onChange={() => setSensitivity(value)} />
              {label}
            </label>
          ))}
        </div>
        <div className="inline">
          <button className="primary" disabled={!title.trim() || !sensitivity}>建立</button>
          <span className="muted">未标明的案件不会送到云端。</span>
        </div>
      </form>
      <form
        className="inline"
        style={{ marginTop: 18 }}
        onSubmit={(event) => {
          event.preventDefault();
          load();
        }}
      >
        <input className="line" placeholder="搜索标题或事实" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="搜索案件" />
        <button className="icon-button" type="submit">查找</button>
      </form>
      {error && <p className="error">{error}</p>}
      {!rows && !error && <p className="muted">正在读取…</p>}
      {rows && rows.length === 0 && <p className="empty">还没有案件。</p>}
      {CASE_STATUSES.map(([status, label]) => {
        const group = (rows || []).filter((row) => row.status === status);
        if (group.length === 0) return null;
        return (
          <section className="section" key={status}>
            <h2>{label}</h2>
            {group.map((row) => (
              <Link key={row.id} to={`/cases/${row.id}`} className="row">
                <span />
                <span>
                  <span className="title">{row.title}</span>
                  {row.sensitivity !== "non_sensitive" && <span className="mark">{row.sensitivity_label}</span>}
                  {row.tags.length > 0 && <span className="meta"> · {row.tags.join(" / ")}</span>}
                </span>
                <span className="meta">{shortDay(row.due_at)}</span>
              </Link>
            ))}
          </section>
        );
      })}
    </>
  );
}
