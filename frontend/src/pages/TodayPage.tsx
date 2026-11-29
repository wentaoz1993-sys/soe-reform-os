import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { Today, TodayRow } from "../types";
import { SUGGEST, formatDay, messageOf, shortDay } from "../vocab";

function Row({ row, onToggle }: { row: TodayRow; onToggle: (row: TodayRow) => void }) {
  return (
    <div className="row">
      {row.kind === "item" ? (
        <input className="check" type="checkbox" aria-label={`完成 ${row.title}`} onChange={() => onToggle(row)} />
      ) : (
        <span />
      )}
      <div>
        <Link to={`/cases/${row.case_id}`} className={row.due_at && row.title !== "本案期限" ? undefined : undefined}>
          <span className={undefined}>{row.title}</span>
        </Link>
        <div className="meta">
          {row.case_title}
          {row.draft_id && <> · <Link className="inline-link" to={`/drafts/${row.draft_id}`}>文稿</Link></>}
        </div>
        {row.suggest.length > 0 && (
          <div className="suggest">
            {row.suggest.map((kind) => (
              <Link key={kind} to={`/cases/${row.case_id}#compose`}>{SUGGEST[kind]}</Link>
            ))}
          </div>
        )}
      </div>
      <span className={row.title === "本案期限" ? "meta" : "meta"}>{shortDay(row.due_at)}</span>
    </div>
  );
}

export default function TodayPage() {
  const [data, setData] = useState<Today | null>(null);
  const [error, setError] = useState("");

  function load() {
    api<Today>("/api/today").then(setData).catch((err) => setError(messageOf(err)));
  }
  useEffect(() => { load(); }, []);

  async function toggle(row: TodayRow) {
    await api(`/api/items/${row.id}`, { method: "PATCH", body: JSON.stringify({ status: "done" }) });
    load();
  }

  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">正在整理今天…</p>;
  const groups: [string, TodayRow[], boolean][] = [
    ["过期", data.overdue, true],
    ["今天", data.today, false],
    ["七日内", data.upcoming, false],
    ["未排期", data.unscheduled, false],
  ];
  const total = data.overdue.length + data.today.length + data.upcoming.length + data.unscheduled.length;

  return (
    <>
      <div className="page-head">
        <h1 className="page-title">{formatDay(data.date)}</h1>
        <div className="counts">
          <span className="late">过期 <b>{data.overdue.length}</b></span>
          <span>今天 <b>{data.today.length}</b></span>
          <span>七日内 <b>{data.upcoming.length}</b></span>
          <span>未排期 <b>{data.unscheduled.length}</b></span>
        </div>
      </div>
      {total === 0 && <p className="empty">今天没有要盯的事。<Link to="/cases">去记一条案件</Link></p>}
      {groups.map(([label, rows, late]) => (
        <section className="section" key={label}>
          <h2 className={late ? "late" : undefined}>{label}</h2>
          {rows.length === 0 && <p className="empty">无</p>}
          {rows.map((row) => (
            <div key={`${row.kind}-${row.id}`} className={late ? "late-title" : undefined}>
              <Row row={row} onToggle={toggle} />
            </div>
          ))}
        </section>
      ))}
    </>
  );
}
