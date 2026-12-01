import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, useApi } from './api';
import { useAuth, useCanWrite } from './Auth';
import { ErrorBox, Field, Panel } from './components';
import type { Project, Update } from './types';

function monday(date: Date) {
  const start = new Date(date);
  start.setDate(start.getDate() - (start.getDay() + 6) % 7);
  start.setHours(0, 0, 0, 0);
  return start;
}

export default function PersonalNotes() {
  const {user} = useAuth();
  const writable = useCanWrite();
  const projects = useApi<Project[]>('/projects');
  const options = (projects.data ?? []).filter(p => user.role !== '业务经办' || p.company_id === user.company_id);
  const [selected, select] = useState('');
  const id = selected || String(options[0]?.id ?? '');
  const [note, setNote] = useState('');
  const [issues, setIssues] = useState('');
  const [nextSteps, setNextSteps] = useState('');
  const [edited, setEdited] = useState(false);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState('');
  const [message, setMessage] = useState('');

  async function save() {
    setBusy(true);
    setMessage('');
    try {
      await api('/projects/' + id + '/updates', 'POST', {
        progress: note.trim(),
        author: user.name,
        ...(issues.trim() && {issues: issues.trim()}),
        ...(nextSteps.trim() && {next_steps: nextSteps.trim()}),
      });
      setNote('');
      setIssues('');
      setNextSteps('');
      setMessage('已保存到项目进展记录');
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  }

  async function generate() {
    if (edited && !window.confirm('重新生成会替换手工编辑的周报，继续吗？')) return;
    setBusy(true);
    setMessage('');
    try {
      const now = new Date();
      const start = monday(now);
      const groups: string[][] = [[], [], []];
      const range = new URLSearchParams({start: start.toISOString(), end: now.toISOString()});
      type WeeklyUpdate = Update & {project_id: number; project_name: string};
      const updates = await api<WeeklyUpdate[]>('/projects/weekly/updates?' + range);
      const byProject = new Map<number, WeeklyUpdate[]>();
      for (const update of updates) {
        const rows = byProject.get(update.project_id);
        if (rows) rows.push(update);
        else byProject.set(update.project_id, [update]);
      }
      for (const current of byProject.values()) {
        for (const [i, key] of (['progress','issues','next_steps'] as const).entries()) {
          const lines = current.map(u => u[key]?.trim()).filter(Boolean);
          if (lines.length) groups[i].push(current[0].project_name + '：' + [...new Set(lines)].join('；'));
        }
      }
      const headings = ['一、本周进展', '二、存在问题', '三、下周计划（据本周记录整理，待确认）'];
      const sections = headings.map((h,i) => h + '\n' + (groups[i].join('\n') || '本周暂无填写'));
      setEdited(false);
      setDraft('工作周报（' + start.toLocaleDateString('zh-CN') + ' 至 ' + now.toLocaleDateString('zh-CN') + '）\n\n' + sections.join('\n\n'));
    } catch (error) { setMessage((error as Error).message); }
    finally { setBusy(false); }
  }

  return <Panel title="个人工作台"><div className="phase-form">
    {projects.error && <ErrorBox message={projects.error} retry={projects.reload}/>}
    {writable && <>
      <Field label="项目"><select value={id} disabled={busy} onChange={e=>select(e.target.value)}>
        {options.map(p=><option value={p.id} key={p.id}>{p.name}</option>)}
      </select></Field>
      <Field label="快速记进展"><textarea value={note} disabled={busy} onChange={e=>setNote(e.target.value)} placeholder="记下刚办的事，也可以使用手机键盘语音输入"/></Field>
      <details><summary>补充问题和下一步（选填）</summary>
        <Field label="存在问题"><textarea value={issues} disabled={busy} onChange={e=>setIssues(e.target.value)}/></Field>
        <Field label="下一步措施"><textarea value={nextSteps} disabled={busy} onChange={e=>setNextSteps(e.target.value)}/></Field>
      </details>
      <button className="btn primary" disabled={busy || !id || !note.trim()} onClick={save}>保存进展</button>
    </>}
    {!projects.loading && !projects.error && !options.length && <p>暂无可用项目。<Link to="/projects">查看项目</Link></p>}
    <button className="btn" disabled={busy || !options.length} onClick={generate}>生成本周进展</button>
    {(draft || edited) && <>
      <Field label="周报初稿（可编辑）"><textarea rows={12} disabled={busy} value={draft} onChange={e=>{setDraft(e.target.value);setEdited(true);}}/></Field>
      <button className="btn" onClick={async()=>{try {await navigator.clipboard.writeText(draft); setMessage('周报已复制');} catch {setMessage('请长按周报文本，选择全选并复制');}}}>复制周报</button>
    </>}
    <div role="status">{busy ? '处理中…' : message}</div>
  </div></Panel>;
}
