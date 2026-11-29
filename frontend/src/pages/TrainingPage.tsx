import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { CaseBrief, Training } from "../types";
import { messageOf, shortDay } from "../vocab";

type Home = { ask: CaseBrief[]; rehearse: CaseBrief[]; review: CaseBrief[]; done: Training[] };

function Queue({ title, rows, hint }: { title: string; rows: CaseBrief[]; hint: string }) {
  if (rows.length === 0) return null;
  return (
    <section className="section">
      <h2>{title}</h2>
      {rows.map((row) => (
        <Link key={row.id} to={`/cases/${row.id}#compose`} className="row">
          <span />
          <span>
            <span className="title">{row.title}</span>
            <span className="meta"> · {hint}</span>
          </span>
          <span className="meta">{shortDay(row.due_at)}</span>
        </Link>
      ))}
    </section>
  );
}

export default function TrainingPage() {
  const [home, setHome] = useState<Home | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  function load(q = query) {
    api<Home>(`/api/training?q=${encodeURIComponent(q)}`).then(setHome).catch((err) => setError(messageOf(err)));
  }
  useEffect(() => { load(""); }, []);

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">研修</h1>
          <p className="lede">追问、预演和复盘都挂在案件上。这里只是把它们收在一处。</p>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {!home && !error && <p className="muted">正在汇总…</p>}
      {home && (
        <>
          <Queue title="可追问" rows={home.ask} hint="还没有近期追问" />
          <Queue title="可预演" rows={home.rehearse} hint="还没有近期预演" />
          <Queue title="待复盘" rows={home.review} hint="办结后还没留下复盘" />
          {home.ask.length + home.rehearse.length + home.review.length === 0 && <p className="empty">没有待做的追问、预演或复盘。</p>}
          <section className="section">
            <h2>已做</h2>
            <form className="inline" onSubmit={(event) => { event.preventDefault(); load(); }}>
              <input className="line" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜标题或你留下的要点" aria-label="搜索研修" />
              <button className="icon-button" type="submit">查找</button>
            </form>
            {home.done.length === 0 && <p className="empty">还没有完成的记录。</p>}
            {home.done.map((row) => (
              <Link key={row.id} to={`/cases/${row.case_id}`} className="row">
                <span />
                <span>
                  <span className="title">{row.case_title}</span>
                  <span className="meta"> · {row.type_label}</span>
                  {row.takeaway && <div className="meta">{row.takeaway}</div>}
                </span>
                <span className="meta">{(row.completed_at || "").slice(5, 10)}</span>
              </Link>
            ))}
          </section>
        </>
      )}
    </>
  );
}
