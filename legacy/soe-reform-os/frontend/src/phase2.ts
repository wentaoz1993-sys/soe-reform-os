export const DISCLAIMER='本模板仅为工作管理辅助，不构成法定程序意见，具体程序以适用法律法规和个案核实为准。';
export interface Holding {company_id:number;company_name:string;parent_id:number|null;shareholders:{name:string;ratio:number|string}[];notice?:string}
export interface Structure {id:number;name:string;kind:string;baseline_date:string;description:string;entries:Holding[]}
export interface TemplateNode {name:string;position:number;description:string;prerequisites:string;materials:string;suggested_days:number}
export interface Template {id:number;name:string;project_type:string;description:string;nodes:TemplateNode[]}
export interface Proof {id:number;original_name:string;size:number;created_at:string}
export interface WorkNode extends TemplateNode {id:number;template_name:string;status:string;planned_end_date:string|null;actual_end_date:string|null;notes:string;is_overdue:boolean;files:Proof[]}
export interface Workflow {nodes:WorkNode[];completed:number;total:number;progress:number}
export interface Indicator {id:number;scheme_id:number;name:string;definition:string;category:string;company_id:number;target:number|null;actual:number|null;unit:string;weight:number;data_scope:string;calculation_rule:string;warning_threshold:number|null;updated_date:string|null;rating:string|null;rating_notes:string;completion_rate:number|null;completion_label:string;gap:number|null;is_warning:boolean}
export interface Scheme {id:number;year:number;name:string;version_note:string;indicators:Indicator[];weight_total:number;weight_notice:string}
export interface Report {id:number;report_type:string;period_start:string;period_end:string;project_ids:number[];created_at:string;title:string;snapshot?:{local_summary?:{source:string;text:string;original_text:string;edited:boolean};scope_note:string;sections:{title:string;paragraphs:string[]}[];kpi_schemes:Scheme[];[key:string]:unknown}}
