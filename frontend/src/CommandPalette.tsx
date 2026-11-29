import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "./api";
import type { Boot, CaseBrief } from "./types";

type Command = { id: string; title: string; hint?: string; run: () => void };

export default function CommandPalette({ boot, onClose }: { boot: Boot; onClose: () => void }) {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [cases, setCases] = useState<CaseBrief[]>([]);
  const [index, setIndex] = useState(0);

  useEffect(() => { input.current?.focus(); }, []);

  useEffect(() => {
    const text = query.trim();
    if (!text) {
      setCases([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api<{ cases: CaseBrief[] }>(`/api/search?q=${encodeURIComponent(text)}`)
        .then((data) => setCases(data.cases))
        .catch(() => setCases([]));
    }, 160);
    return () => window.clearTimeout(timer);
  }, [query]);

  function go(path: string) {
    navigate(path);
    onClose();
  }

  function emit(name: string) {
    window.dispatchEvent(new CustomEvent("lvzhi-command", { detail: name }));
    onClose();
  }

  const commands = useMemo<Command[]>(() => {
    const draft = boot.last_draft;
    const list: Command[] = [
      { id: "today", title: "前往今日", run: () => go("/today") },
      { id: "cases", title: "前往案件", run: () => go("/cases") },
      { id: "training", title: "前往研修", run: () => go("/training") },
      { id: "settings", title: "打开设置", run: () => go("/settings") },
      { id: "new", title: "新建案件", run: () => go("/cases?new=1") },
    ];
    if (draft) {
      list.push(
        { id: "draft", title: `打开当前稿 · ${draft.title}`, run: () => go(`/drafts/${draft.id}`) },
        { id: "version", title: "留版本", hint: "当前稿", run: () => go(`/drafts/${draft.id}?cmd=version`) },
        { id: "docx", title: "导出 Word", hint: "普通正式稿", run: () => go(`/drafts/${draft.id}?cmd=docx`) },
        { id: "md", title: "导出 Markdown", run: () => go(`/drafts/${draft.id}?cmd=md`) },
        { id: "ask", title: "开始追问", run: () => go(`/cases/${draft.case_id}#compose`) },
        { id: "rehearse", title: "开始预演", run: () => go(`/cases/${draft.case_id}#compose`) },
        { id: "review", title: "开始复盘", run: () => go(`/cases/${draft.case_id}#compose`) },
      );
    } else {
      list.push({ id: "ask", title: "开始追问", run: () => emit("ask") });
    }
    for (const item of cases) {
      list.push({ id: item.id, title: item.title, hint: item.status_label, run: () => go(`/cases/${item.id}`) });
    }
    const needle = query.trim();
    return list.filter((item) => !needle || item.title.includes(needle) || item.hint?.includes(needle));
  }, [boot.last_draft, cases, query]);

  useEffect(() => { setIndex(0); }, [query, cases.length]);

  function onKey(event: KeyboardEvent) {
    if (event.key === "Escape") onClose();
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setIndex((value) => Math.min(value + 1, commands.length - 1));
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setIndex((value) => Math.max(value - 1, 0));
    }
    if (event.key === "Enter" && commands[index]) commands[index].run();
  }

  return (
    <div className="palette-backdrop" onMouseDown={onClose}>
      <div className="palette" onMouseDown={(event) => event.stopPropagation()} role="dialog" aria-label="命令">
        <input ref={input} value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={onKey} placeholder="找案件，或输入命令" aria-label="命令" />
        <ul>
          {commands.map((command, position) => (
            <li key={command.id + command.title} className={position === index ? "active" : ""}>
              <button onMouseEnter={() => setIndex(position)} onClick={command.run}>
                <span>{command.title}</span>
                {command.hint && <small>{command.hint}</small>}
              </button>
            </li>
          ))}
          {commands.length === 0 && <li className="empty">没有匹配</li>}
        </ul>
      </div>
    </div>
  );
}
