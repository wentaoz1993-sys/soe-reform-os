import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApi, time } from './api';
import { Badge, Chart, Empty, ErrorBox, Icon, Loading, PageTitle, Panel, Progress } from './components';
import { type Dashboard as DashboardData, STATUSES } from './types';

export default function Dashboard() {
  const [year,setYear]=useState(new Date().getFullYear());
  const {data:d,error,loading,reload}=useApi<DashboardData>(`/dashboard?year=${year}`);
  return <><PageTitle eyebrow="REFORM OVERVIEW / 改革全局" title="领导驾驶舱" description="一屏掌握改革全局，一表跟踪目标任务。" actions={<><select aria-label="统计年度" className="year-select" value={year} onChange={e=>setYear(Number(e.target.value))}>{Array.from({length:11},(_,i)=>new Date().getFullYear()+2-i).map(y=><option key={y} value={y}>{y} 年度</option>)}</select><button className="btn" onClick={reload} aria-label="刷新驾驶舱"><Icon name="refresh" size={17}/></button><Link className="btn primary" to="/projects?new=1"><Icon name="plus" size={17}/>新增改革项目</Link></>}/>
    {error?<ErrorBox message={error} retry={reload}/>:loading?<Loading/>:d&&<>
      <div className="data-note"><span><i/> 数据库实时汇总</span><span>{d.scope}</span><small>更新于 {time(d.as_of)}</small></div>
      <div className="metrics-grid">{[
        {label:'年度改革任务',value:d.total_projects,unit:'项',icon:'project',note:'按项目开始年度统计',tone:'navy'},
        {label:'已完成',value:d.status_counts['已完成'],unit:'项',icon:'check',note:`年度完成率 ${d.completion_rate}%`,tone:'green'},
        {label:'进行中',value:d.status_counts['进行中'],unit:'项',icon:'clock',note:'持续跟踪任务推进',tone:'blue'},
        {label:'延期',value:d.status_counts['延期'],unit:'项',icon:'risk',note:'人工维护的项目状态',tone:'red'},
        {label:'未启动',value:d.status_counts['未启动'],unit:'项',icon:'project',note:'待启动的年度任务',tone:'gray'},
        {label:'法人主体',value:d.total_companies,unit:'家',icon:'company',note:'已登记的全部企业档案',tone:'navy'},
      ].map(m=><div className={`metric ${m.tone}`} key={m.label}><div className="metric-top"><span>{m.label}</span><Icon name={m.icon} size={18}/></div><div className="metric-value">{m.value}<small>{m.unit}</small></div><div className="metric-note">{m.note}</div></div>)}</div>
      <div className="dashboard-charts"><Panel title="任务状态分布" extra={<span className="muted small-text">{year} 年度</span>}>
        {d.total_projects?<Chart label={STATUSES.map(s=>`${s}${d.status_counts[s]}项`).join('，')} option={{color:['#b6c0ce','#356ab6','#288c7c','#d96363'],tooltip:{trigger:'item'},legend:{bottom:12,icon:'circle',itemWidth:8,itemHeight:8,textStyle:{color:'#64748b',fontSize:12}},series:[{name:'项目状态',type:'pie',radius:['52%','72%'],center:['50%','44%'],avoidLabelOverlap:true,label:{show:false},itemStyle:{borderColor:'#fff',borderWidth:4},data:STATUSES.map(s=>({name:s,value:d.status_counts[s]}))}],graphic:[{type:'text',left:'center',top:'33%',style:{text:`${d.total_projects}`,fontSize:34,fontWeight:600,fill:'#162b44'}},{type:'text',left:'center',top:'49%',style:{text:'年度改革任务',fontSize:12,fill:'#7a8798'}}]}}/>:<Empty text="本年度暂无改革任务"/>}
      </Panel><Panel title="改革类型分布" extra={<span className="muted small-text">单位：项</span>}>
        {d.total_projects?<Chart label={d.type_distribution.map(t=>`${t.name}${t.value}项`).join('，')} option={{color:['#3f6fa7'],tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},grid:{left:115,right:32,top:16,bottom:30},xAxis:{type:'value',minInterval:1,splitLine:{lineStyle:{color:'#edf1f5'}},axisLabel:{color:'#8793a3'}},yAxis:{type:'category',inverse:true,data:d.type_distribution.map(t=>t.name),axisLine:{show:false},axisTick:{show:false},axisLabel:{color:'#64748b',fontSize:11}},series:[{type:'bar',barWidth:12,data:d.type_distribution.map(t=>t.value),itemStyle:{borderRadius:[0,3,3,0]},label:{show:true,position:'right',color:'#617187'}}]}}/>:<Empty text="本年度暂无改革任务"/>}
      </Panel></div>
      <div className="dashboard-lower"><Panel title="各单位任务完成情况" extra={<Link className="text-link" to="/projects">全部项目 →</Link>}>
        {d.company_completion.length?<div className="table-scroll"><table className="compact-table"><thead><tr><th>责任单位 / 项目穿透</th><th>任务数</th><th>已完成</th><th>完成率</th></tr></thead><tbody>{d.company_completion.map(c=><tr key={c.id}><td><Link className="table-title" to={`/companies/${c.id}`}>{c.name}</Link>{c.projects.length>0&&<div className="unit-projects">{c.projects.map(p=><Link key={p.id} to={`/projects/${p.id}`} title={p.name}>{p.name.replace('（虚构演示）','')} <span>↗</span></Link>)}</div>}</td><td>{c.total}</td><td>{c.completed}</td><td><Progress value={c.completion_rate}/></td></tr>)}</tbody></table></div>:<Empty text="暂无企业档案"/>}
      </Panel><Panel title="近期到期节点" extra={<span className="badge gray">未来30天</span>}>
        {d.upcoming_milestones.length?<div className="due-list">{d.upcoming_milestones.map(m=><Link to={`/projects/${m.project_id}?tab=milestones`} key={m.id} className="due-item"><div className="date-tile"><strong>{m.planned_end_date.slice(8)}</strong><small>{m.planned_end_date.slice(5,7)}月</small></div><div className="min-w-0 flex-1"><strong>{m.name}</strong><p>{m.project_name}</p><small>{m.owner} · {m.planned_end_date}</small></div><Icon name="chevron" size={16}/></Link>)}</div>:<Empty text="未来30天暂无待完成节点"/>}
      </Panel></div>
      <Panel title="重大风险与逾期预警" extra={<div className="inline-actions"><span className="badge red">{d.high_risk_count} 项高风险</span><span className="badge amber">{d.overdue_count} 项逾期</span><Link className="text-link" to="/risks">查看全部 →</Link></div>}>
        {d.high_risks.length+d.overdue_projects.length?<div className="alert-list">{d.high_risks.map(r=><Link className="alert-row" to={`/projects/${r.project_id}?tab=risks`} key={`r${r.id}`}><span className="alert-icon"><Icon name="risk" size={19}/></span><div><strong>{r.description}</strong><p>{r.project_name} · 应对措施：{r.mitigation||'待补充'}</p></div><Badge value="高"/><Icon name="chevron" size={16}/></Link>)}{d.overdue_projects.map(p=><Link className="alert-row" to={`/projects/${p.id}`} key={`p${p.id}`}><span className="alert-icon amber"><Icon name="clock" size={19}/></span><div><strong>{p.name}</strong><p>{p.company_name} · 责任人 {p.owner} · 计划完成 {p.planned_end_date}</p></div><Badge value="逾期"/><Icon name="chevron" size={16}/></Link>)}</div>:<Empty text="暂无开放高风险或逾期项目"/>}
      </Panel>
    </>}
  </>;
}
