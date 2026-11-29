import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import * as echarts from 'echarts/core';
import { PieChart, BarChart, TreeChart, ScatterChart } from 'echarts/charts';
import { TooltipComponent, LegendComponent, GridComponent, GraphicComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { EChartsCoreOption } from 'echarts/core';
import type { Project } from './types';
echarts.use([PieChart, BarChart, TreeChart, ScatterChart, TooltipComponent, LegendComponent, GridComponent, GraphicComponent, CanvasRenderer]);
export function Icon({name, size = 20}: {name: string; size?: number}) {
  const paths: Record<string, ReactNode> = {
    dashboard: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    company: <><path d="M4 21V5h11v16M15 10h5v11M2 21h20M8 9h3M8 13h3M8 17h3"/></>,
    project: <><rect x="4" y="5" width="16" height="16" rx="2"/><path d="M8 5V3h8v2M8 10h8M8 14h8M8 18h4"/></>,
    risk: <><path d="m12 3 10 18H2L12 3ZM12 9v5M12 17v1"/></>,
    chevron: <path d="m9 5 7 7-7 7"/>, plus: <path d="M12 5v14M5 12h14"/>, search: <><circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/></>,
    check: <path d="m5 12 4 4L19 6"/>, clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    grid: <><circle cx="12" cy="5" r="2"/><path d="M12 7v5M5 12h14M5 12v5M19 12v5"/><rect x="2" y="17" width="6" height="4"/><rect x="16" y="17" width="6" height="4"/></>,
    close: <path d="m6 6 12 12M6 18 18 6"/>, refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5 8a8 8 0 0 1 13-3l2 3M4 16l2 3a8 8 0 0 0 13-3"/></>,
    book: <><path d="M4 3h14a2 2 0 0 1 2 2v16H6a2 2 0 0 1-2-2V3ZM4 17h16M8 7h8M8 11h5"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.book}</svg>;
}
export function Badge({value}: {value: string}) { const tone = ['已完成','已关闭','存续','正常','已登记','低'].includes(value) ? 'green' : ['延期','逾期','高'].includes(value) ? 'red' : ['进行中','开放'].includes(value) ? 'blue' : value === '中' ? 'amber' : 'gray'; return <span className={`badge ${tone}`}><i/>{value}</span>; }
export function Progress({value, source}: {value: number; source?: string}) {return <div className="progress-cell"><div className="progress-label"><span>{value}%</span>{source && <small>{source}</small>}</div><div className="progress-track"><div style={{width: `${Math.max(0, Math.min(100, value))}%`}}/></div></div>;}
export function PageTitle({eyebrow, title, description, actions}: {eyebrow?: string; title: string; description?: string; actions?: ReactNode}) {return <div className="page-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div><div className="heading-actions">{actions}</div></div>;}
export function Panel({title, extra, children, className = ''}: {title?: string; extra?: ReactNode; children: ReactNode; className?: string}) {return <section className={`panel ${className}`}>{title && <div className="panel-heading"><h2>{title}</h2>{extra}</div>}{children}</section>;}
export function Empty({text = '暂无记录'}: {text?: string}) {return <div className="empty"><Icon name="project" size={28}/><span>{text}</span></div>;}
export function ErrorBox({message, retry}: {message: string; retry?: () => void}) {return <div className="error-box" role="alert"><span>{message}</span>{retry && <button className="btn small" onClick={retry}>重新加载</button>}</div>;}
export function Loading() { return <div className="loading" role="status">正在读取数据库记录…</div>; }
export function Modal({title, children, close}: {title: string; children: ReactNode; close: () => void}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const old = document.body.style.overflow; document.body.style.overflow = 'hidden';
    const previous = document.activeElement as HTMLElement;
    const getFocusable = () => Array.from(ref.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href]') || []);
    getFocusable()[0]?.focus();
    const key = (e: KeyboardEvent) => {
      if(e.key === 'Escape') close();
      if(e.key === 'Tab') { const fields = getFocusable(); const first = fields[0]; const last = fields[fields.length-1]; if(e.shiftKey && document.activeElement === first) {e.preventDefault(); last?.focus();} else if(!e.shiftKey && document.activeElement === last) {e.preventDefault(); first?.focus();} }
    };
    document.addEventListener('keydown', key); return () => {document.body.style.overflow = old; document.removeEventListener('keydown',key); previous?.focus();};
  }, [close]);
  return <div className="modal-backdrop"><div ref={ref} className="modal" role="dialog" aria-modal="true" aria-label={title}><div className="modal-header"><h2>{title}</h2><button type="button" className="icon-button" onClick={close} aria-label="关闭表单"><Icon name="close"/></button></div>{children}</div></div>;
}
export function Chart({option, label, height}: {option: EChartsCoreOption; label: string; height?:number}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if(!ref.current) return; const chart = echarts.init(ref.current); chart.setOption({...option, animation: false}); const observer = new ResizeObserver(() => chart.resize()); observer.observe(ref.current); return () => {observer.disconnect(); chart.dispose();}; }, [option]);
  return <div ref={ref} style={height?{height}:undefined} className="chart" role="img" aria-label={label}/>;
}
export function ProjectTable({projects}: {projects: Project[]}) {return projects.length ? <div className="table-scroll"><table><thead><tr><th>改革项目 / 所属企业</th><th>改革类型</th><th>负责人</th><th>计划完成</th><th>任务进度</th><th>项目状态</th><th/></tr></thead><tbody>{projects.map(p => <tr key={p.id}><td><Link className="table-title" to={`/projects/${p.id}`}>{p.name}</Link><small className="cell-sub">{p.company_name}</small></td><td>{p.project_type}</td><td>{p.owner}</td><td><span className={p.is_overdue ? 'text-danger' : ''}>{p.planned_end_date}</span>{p.is_overdue && <small className="cell-sub text-danger">已逾期</small>}</td><td><Progress value={p.progress} source={p.progress_source}/></td><td><Badge value={p.status}/></td><td><Link className="text-link" to={`/projects/${p.id}`}>查看 <span aria-hidden="true">→</span></Link></td></tr>)}</tbody></table></div> : <Empty text="暂无符合条件的改革项目"/>;}
export function Field({label, children, wide = false, hint}: {label: string; children: ReactNode; wide?: boolean; hint?: string}) {return <label className={`field ${wide ? 'wide' : ''}`}><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;}
export function DetailItem({label, children}: {label: string; children: ReactNode}) {return <div className="detail-item"><dt>{label}</dt><dd>{children || '—'}</dd></div>;}
