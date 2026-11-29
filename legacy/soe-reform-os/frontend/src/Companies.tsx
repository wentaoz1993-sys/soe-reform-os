import { WriteButton } from './Auth';
import { useCallback, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, number, query, useApi } from './api';
import { Badge, DetailItem, Empty, ErrorBox, Icon, Loading, Modal, PageTitle, Panel, ProjectTable } from './components';
import { CompanyForm } from './forms';
import type { Company } from './types';

export function Companies() {
  const [search,setSearch]=useState(''); const [level,setLevel]=useState(''); const [newCompany,setNewCompany]=useState(false);
  const {data,loading,error,reload}=useApi<Company[]>(`/companies?${query({search,level})}`);
  const all=useApi<Company[]>('/companies'); const navigate=useNavigate();
  const close=useCallback(()=>setNewCompany(false),[]);
  return <><PageTitle eyebrow="CORPORATE REGISTRY / 企业档案" title="企业管理" description="建立法人主体台账，明确企业层级、产权与主责主业。" actions={<WriteButton mode="admin" className="btn primary" onClick={()=>setNewCompany(true)}><Icon name="plus" size={17}/>新建企业</WriteButton>}/>
    <Panel><div className="filters"><div className="search-input"><Icon name="search" size={18}/><input aria-label="搜索企业" placeholder="搜索企业名称、简称或信用代码" value={search} onChange={e=>setSearch(e.target.value)}/></div><select aria-label="企业层级筛选" value={level} onChange={e=>setLevel(e.target.value)}><option value="">全部层级</option>{Array.from({length:20},(_,i)=>i+1).map(n=><option value={n} key={n}>{n}级企业</option>)}</select><button className="btn" onClick={()=>{setSearch('');setLevel('');reload();}}>重置 / 刷新</button></div>
    {error?<ErrorBox message={error} retry={reload}/>:loading?<Loading/>:data?.length?<><div className="table-caption">共 {data.length} 家企业 <span>资本单位：万元</span></div><div className="table-scroll"><table><thead><tr><th>企业名称</th><th>层级 / 类型</th><th>注册资本</th><th>实缴资本</th><th>存续状态</th><th>产权登记</th><th/></tr></thead><tbody>{data.map(c=><tr key={c.id}><td><Link className="table-title" to={`/companies/${c.id}`}>{c.short_name}</Link><small className="cell-sub">{c.name}</small><small className="cell-sub mono">{c.credit_code}</small></td><td>{c.level}级企业<small className="cell-sub">{c.company_type}</small></td><td>{number(c.registered_capital)}</td><td>{number(c.paid_capital)}</td><td><Badge value={c.survival_status}/></td><td><Badge value={c.property_status}/></td><td><Link className="text-link" to={`/companies/${c.id}`}>查看档案 →</Link></td></tr>)}</tbody></table></div></>:<Empty text="暂无匹配企业，可新建集团及下属企业"/>}</Panel>
    {newCompany&&<Modal title="新建企业档案" close={close}>{all.error?<ErrorBox message={all.error} retry={all.reload}/>:all.data?<CompanyForm companies={all.data} cancel={close} saved={id=>{close();navigate(`/companies/${id}`);}}/>:<Loading/>}</Modal>}
  </>;
}
export function CompanyDetail() {
  const {id}=useParams(); const result=useApi<Company>(`/companies/${id}`); const all=useApi<Company[]>('/companies');
  const [editing,setEditing]=useState(false); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const navigate=useNavigate();
  const close=useCallback(()=>setEditing(false),[]);
  if(result.error) return <ErrorBox message={result.error} retry={result.reload}/>;
  if(result.loading||!result.data) return <Loading/>;
  const c=result.data;
  async function remove(){if(!window.confirm(`确认删除企业“${c.name}”？此操作不可撤销；有关联项目或下属企业时会阻止删除。`))return;setBusy(true);setError('');try{await api(`/companies/${id}`,'DELETE');navigate('/companies');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <><Link className="back-link" to="/companies">← 返回企业台账</Link><PageTitle eyebrow={`CORPORATE FILE / ${c.level}级企业`} title={c.short_name} description={c.name} actions={<><WriteButton companyId={c.id} className="btn danger" disabled={busy} onClick={remove}>删除企业</WriteButton><WriteButton companyId={c.id} className="btn primary" onClick={()=>setEditing(true)}>编辑档案</WriteButton></>}/>{error&&<ErrorBox message={error}/>}
    <div className="detail-columns"><Panel title="企业基本信息"><dl className="detail-grid"><DetailItem label="统一社会信用代码">{c.credit_code}</DetailItem><DetailItem label="企业类型">{c.company_type}</DetailItem><DetailItem label="注册资本">{number(c.registered_capital)} 万元</DetailItem><DetailItem label="实缴资本">{number(c.paid_capital)} 万元</DetailItem><DetailItem label="父级企业">{c.parent_id?<Link className="text-link" to={`/companies/${c.parent_id}`}>{all.data?.find(x=>x.id===c.parent_id)?.short_name||`企业 #${c.parent_id}`} ↗</Link>:'无（集团主体）'}</DetailItem><DetailItem label="企业层级">{c.level}级</DetailItem><DetailItem label="存续状态"><Badge value={c.survival_status}/></DetailItem><DetailItem label="工商状态"><Badge value={c.business_status}/></DetailItem><DetailItem label="产权登记状态"><Badge value={c.property_status}/></DetailItem><DetailItem label="主责主业">{c.business}</DetailItem></dl></Panel><Panel title="股东构成" extra={<span className="muted small-text">合计 {c.shareholder_total}%</span>}><div className="padded">{c.shareholders.length?c.shareholders.map((s,i)=><div className="shareholder" key={i}><div><span>{s.name}</span><strong>{s.ratio}%</strong></div><div className="progress-track"><div style={{width:`${s.ratio}%`}}/></div></div>):<Empty text="暂无股东记录"/>}<p className="info-note">{c.shareholder_notice}</p></div></Panel></div>
    <Panel title="关联股权无偿划转项目"><ProjectTable projects={(c.projects||[]).filter(p=>p.project_type==='股权无偿划转')}/></Panel>
    <Panel title="关联改革项目" extra={<Link className="text-link" to={`/projects?new=1&company_id=${c.id}`}>+ 新增项目</Link>}><ProjectTable projects={c.projects||[]}/></Panel>
    {editing&&<Modal title="编辑企业档案" close={close}>{all.error?<ErrorBox message={all.error} retry={all.reload}/>:all.data?<CompanyForm initial={c} companies={all.data} cancel={close} saved={()=>{close();result.reload();all.reload();}}/>:<Loading/>}</Modal>}
  </>;
}
