import { WriteButton } from './Auth';
import { useState, type FormEvent } from 'react';
import { ErrorBox, Field } from './components';
export function useAction(reload:()=>void) {
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  async function run(work:()=>Promise<unknown>){setBusy(true);setError('');try{await work();reload();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return {busy,error,run};
}
export interface FieldDef {key:string;label:string;type?:string;required?:boolean;options?:{value:string|number;label:string}[];hint?:string;min?:number;max?:number}
export function DataForm({fields,initial={},save,cancel,children}:{fields:FieldDef[];initial?:Record<string,unknown>;save:(values:Record<string,unknown>)=>Promise<unknown>;cancel:()=>void;children?:React.ReactNode}) {
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  async function submit(e:FormEvent<HTMLFormElement>){e.preventDefault();const fd=new FormData(e.currentTarget);const values:Record<string,unknown>={};fields.forEach(f=>{const raw=String(fd.get(f.key)??'');values[f.key]=f.type==='number'?(raw===''?null:Number(raw)):f.type==='date'?(raw||null):raw;});setBusy(true);setError('');try{await save(values);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <form onSubmit={submit} className="phase-form"><div className="form-grid">{fields.map(f=><Field key={f.key} label={f.label} wide={f.type==='textarea'} hint={f.hint}>{f.options?<select name={f.key} defaultValue={String(initial[f.key]??'')} required={f.required}>{!f.required&&<option value="">未填写</option>}{f.options.map(o=><option key={o.value} value={o.value}>{o.label}</option>)}</select>:f.type==='textarea'?<textarea name={f.key} defaultValue={String(initial[f.key]??'')} required={f.required}/>:<input name={f.key} type={f.type||'text'} step={f.type==='number'?'any':undefined} min={f.min} max={f.max} defaultValue={String(initial[f.key]??'')} required={f.required}/>}</Field>)}</div>{children}{error&&<ErrorBox message={error}/>}<div className="form-actions"><button className="btn" type="button" onClick={cancel}>取消</button><WriteButton className="btn primary" disabled={busy}>保存</WriteButton></div></form>;
}
