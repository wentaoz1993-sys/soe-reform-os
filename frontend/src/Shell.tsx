import { createContext, useContext, useEffect, useState, type FormEvent } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "./api";
import CommandPalette from "./CommandPalette";
import type { Boot } from "./types";
import { messageOf } from "./vocab";

type BootValue = { boot: Boot; reload: () => void };
const BootContext = createContext<BootValue | null>(null);
export function useBoot() {
  const value = useContext(BootContext);
  if (!value) throw new Error("还没有打开工作台");
  return value;
}

function Setup({ boot, onReady }: { boot: Boot; onReady: () => void }) {
  const [path, setPath] = useState(boot.suggestion);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await api("/api/setup", { method: "POST", body: JSON.stringify({ path }) });
      onReady();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="setup">
      <form onSubmit={submit}>
        <h1>履职台</h1>
        <p className="lede">案件、文稿和复盘都放在你这台电脑上。先选定一个数据根。换电脑时，把整个文件夹拷走，再指到新位置。</p>
        {boot.pointer_missing && <p className="error">上次记的数据根已经不在了。请重新选一个文件夹。</p>}
        <label className="stack">
          <span className="kicker">数据根</span>
          <input className="line" value={path} onChange={(event) => setPath(event.target.value)} aria-label="数据根路径" />
        </label>
        <div className="inline" style={{ marginTop: 14 }}>
          <button className="primary" disabled={pending || !path.trim()}>创建并使用</button>
        </div>
        {error && <p className="error">{error}</p>}
      </form>
    </div>
  );
}

export default function Shell() {
  const [boot, setBoot] = useState<Boot | null>(null);
  const [error, setError] = useState("");
  const [palette, setPalette] = useState(false);
  const navigate = useNavigate();

  function reload() {
    return api<Boot>("/api/bootstrap").then(setBoot).catch((err) => setError(messageOf(err)));
  }

  useEffect(() => { reload(); }, []);

  useEffect(() => {
    if (!boot?.configured) return;
    if (sessionStorage.getItem("lvzhi-open")) return;
    sessionStorage.setItem("lvzhi-open", "1");
    api("/api/usage", { method: "POST", body: JSON.stringify({ type: "app_open" }) }).catch(() => undefined);
  }, [boot?.configured]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((open) => !open);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (!boot) return <div className="boot">{error || "正在打开本机数据…"}</div>;
  if (!boot.configured) return <Setup boot={boot} onReady={reload} />;

  const draft = boot.last_draft;
  return (
    <BootContext.Provider value={{ boot, reload }}>
      <div className="shell">
        <aside className="rail">
          <div className="brand">
            <strong>履职台</strong>
            <span>本机</span>
          </div>
          <nav>
            <NavLink to="/today">今日</NavLink>
            <NavLink to="/cases">案件</NavLink>
            <NavLink to="/training">研修</NavLink>
          </nav>
          <div className="current-draft">
            <small>当前稿</small>
            {draft ? <NavLink to={`/drafts/${draft.id}`}>{draft.title}</NavLink> : <span className="muted">还没有打开文稿</span>}
          </div>
        </aside>
        <div className="workspace">
          <header className="topbar">
            <span className="muted">{boot.cloud_enabled ? "云端已手动开启" : "数据在本机"}</span>
            <button className="icon-button" onClick={() => setPalette(true)}>命令</button>
          </header>
          <main className="content">
            <Outlet />
          </main>
        </div>
        <nav className="bottom-nav">
          <NavLink to="/today">今日</NavLink>
          <NavLink to="/cases">案件</NavLink>
          <NavLink to="/training">研修</NavLink>
          <a
            href={draft ? `/drafts/${draft.id}` : "/cases"}
            onClick={(event) => {
              event.preventDefault();
              navigate(draft ? `/drafts/${draft.id}` : "/cases");
            }}
          >文稿</a>
        </nav>
        {palette && <CommandPalette boot={boot} onClose={() => setPalette(false)} />}
      </div>
    </BootContext.Provider>
  );
}
