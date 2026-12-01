import { Audit, Backups } from './System';
import Approvals from './Approvals';
import Imports from './Imports';
import { AuthGate, Account, useAuth } from './Auth';
import { useState } from 'react';
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { useApi } from './api';
import { Badge, Empty, ErrorBox, Icon, Loading, PageTitle, Panel, ProjectTable } from './components';
import PersonalNotes from './PersonalNotes';
import Dashboard from './Dashboard';
import { Companies, CompanyDetail } from './Companies';
import { Projects, ProjectDetail } from './Projects';
import Structures from './Structures';
import { Templates } from './Workflows';
import Kpis from './Kpis';
import Reports from './Reports';
import type { Project, Risk } from './types';

const phaseFeatures: Record<string,{name:string}> = {equity:{name:'股权结构图'},templates:{name:'专项模板'},indicators:{name:'考核指标'},reports:{name:'报告中心'}};
function PhaseTwo(){const {feature}=useParams();return feature==='equity'?<Structures/>:feature==='templates'?<Templates/>:feature==='indicators'?<Kpis/>:feature==='reports'?<Reports/>:<Empty text="页面不存在"/>;}
function Risks() {
  const risks=useApi<Risk[]>('/risks');const projects=useApi<Project[]>('/projects');const [status,setStatus]=useState('开放');const [level,setLevel]=useState('');
  const filtered=risks.data?.filter(r=>(!status||r.status===status)&&(!level||r.level===level));
  return <><PageTitle eyebrow="RISK MONITOR / 风险防控" title="风险与预警" description="跟踪全部年度的项目风险和逾期任务，在项目详情中维护应对措施。" actions={<button className="btn" onClick={()=>{risks.reload();projects.reload();}}><Icon name="refresh" size={16}/>刷新</button>}/>
    <Panel title="风险台账"><div className="filters"><select aria-label="风险状态筛选" value={status} onChange={e=>setStatus(e.target.value)}><option value="">全部状态</option><option>开放</option><option>已关闭</option></select><select aria-label="风险等级筛选" value={level} onChange={e=>setLevel(e.target.value)}><option value="">全部等级</option><option>高</option><option>中</option><option>低</option></select></div>{risks.error?<ErrorBox message={risks.error} retry={risks.reload}/>:risks.loading?<Loading/>:filtered?.length?<div className="table-scroll"><table><thead><tr><th>风险描述 / 所属项目</th><th>等级</th><th>应对措施</th><th>状态</th><th/></tr></thead><tbody>{filtered.map(r=><tr key={r.id}><td><Link className="table-title" to={`/projects/${r.project_id}?tab=risks`}>{r.description}</Link><small className="cell-sub">{projects.data?.find(p=>p.id===r.project_id)?.name||`项目 #${r.project_id}`}</small></td><td><Badge value={r.level}/></td><td>{r.mitigation||'待补充'}</td><td><Badge value={r.status}/></td><td><Link className="text-link" to={`/projects/${r.project_id}?tab=risks`}>管理 →</Link></td></tr>)}</tbody></table></div>:<Empty text="暂无符合条件的风险"/>}</Panel>
    <Panel title="逾期项目" extra={<span className="muted small-text">计划日期已过且尚未完成</span>}>{projects.error?<ErrorBox message={projects.error} retry={projects.reload}/>:projects.loading?<Loading/>:<ProjectTable projects={projects.data?.filter(p=>p.is_overdue)||[]}/>}</Panel>
  </>;
}
function Layout() {
  const {user}=useAuth();
  const location=useLocation();const [menu,setMenu]=useState(false);
  const section=location.pathname.startsWith('/companies')?'企业管理':location.pathname.startsWith('/projects')?'改革项目':location.pathname.startsWith('/risks')?'风险与预警':location.pathname.startsWith('/phase2')?(phaseFeatures[location.pathname.split('/')[2]]?.name||'改革专项'):location.pathname==='/imports'?'数据导入':location.pathname==='/approvals'?'项目审批':location.pathname==='/audit'?'系统审计':location.pathname==='/backups'?'备份恢复':'领导驾驶舱';
  return <div className="app-shell"><aside className={`sidebar ${menu?'open':''}`}><Link to="/" className="brand" onClick={()=>setMenu(false)}><span className="brand-mark"><i/><i/><i/></span><div><strong>国企改革</strong><small>SOE REFORM OS</small></div></Link><div className="workspace-label"><span>改革统筹工作台</span><small>第三阶段 · 本地演示</small></div><div className="nav-caption">工作空间</div><nav aria-label="主导航">{[['/','领导驾驶舱','dashboard'],['/companies','企业管理','company'],['/projects','改革项目','project'],['/risks','风险与预警','risk'],['/imports','数据导入','book'],['/approvals','项目审批','check'],['/audit','系统审计','book'],['/backups','备份恢复','book']].filter(([path])=>path!=='/backups'||user.is_platform_admin).map(([path,label,icon])=><NavLink end={path==='/'} key={path} to={path} onClick={()=>setMenu(false)}><Icon name={icon}/><span>{label}</span><Icon name="chevron" size={13}/></NavLink>)}</nav><div className="nav-caption phase-caption">改革专项</div><nav className="phase2-nav" aria-label="第二阶段功能">{Object.entries(phaseFeatures).map(([key,v])=><NavLink to={`/phase2/${key}`} key={key} onClick={()=>setMenu(false)}><Icon name={key==='equity'?'grid':'book'} size={18}/><span>{v.name}</span></NavLink>)}</nav><div className="sidebar-bottom"><div className="local-dot"/><div><strong>本地数据工作区</strong><small>SQLite 持久化存储</small></div><span>V3.0</span></div></aside>
    {menu&&<button className="sidebar-overlay" aria-label="收起导航" onClick={()=>setMenu(false)}/>}
    <div className="main-shell"><header className="topbar"><div className="breadcrumb"><button className="icon-button mobile-menu" aria-label="展开导航" onClick={()=>setMenu(!menu)}><Icon name="dashboard"/></button><span>国企改革智能驾驶舱</span><Icon name="chevron" size={13}/><strong>{section}</strong></div><div className="topbar-right"><span className="demo-label">虚构数据演示环境</span><time>{new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric'})}</time><Account/></div></header><main><Routes><Route path="/" element={<><PersonalNotes/><Dashboard/></>}/><Route path="/companies" element={<Companies/>}/><Route path="/companies/:id" element={<CompanyDetail/>}/><Route path="/projects" element={<Projects/>}/><Route path="/projects/:id" element={<ProjectDetail/>}/><Route path="/audit" element={<Audit/>}/><Route path="/backups" element={<Backups/>}/><Route path="/approvals" element={<Approvals/>}/><Route path="/imports" element={<Imports/>}/><Route path="/risks" element={<Risks/>}/><Route path="/phase2/:feature" element={<PhaseTwo/>}/><Route path="*" element={<Panel><Empty text="页面不存在"/><Link className="btn" to="/">返回驾驶舱</Link></Panel>}/></Routes><footer className="page-footer"><span>SOE Reform OS · 国企改革任务统筹</span><span>种子企业、项目及人员均为虚构演示数据</span></footer></main></div></div>;
}
export default function App(){return <AuthGate><BrowserRouter><Layout/></BrowserRouter></AuthGate>;}
