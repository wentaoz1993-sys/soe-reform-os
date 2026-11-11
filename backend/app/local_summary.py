"""Deterministic local summarization. No model, network, or third-party service."""
LABEL = '本地模板生成，非 AI 服务'

def summarize(snapshot):
    projects = snapshot['projects']
    done = sum(p['status'] == '已完成' for p in projects)
    overview = f'本次纳入{len(projects)}个项目，当前已完成{done}个；项目完成占比{round(done / len(projects) * 100, 2) if projects else 0}%。状态来自生成时台账，不代表周期内新增成果。'
    rank = {'高':0,'中':1,'低':2}
    risks = sorted([(r,p['name']) for p in projects for r in p['open_risks']],key=lambda pair:(rank[pair[0]['level']],pair[0]['id']))[:5]
    risk_lines = [f"{i+1}. {name}｜{r['level']}风险：{r['description']}；应对：{r['mitigation'] or '待补充'}" for i,(r,name) in enumerate(risks)] or ['待补充（无开放风险记录）']
    overdue = sorted([p for p in projects if p['is_overdue']],key=lambda p:(p['planned_end_date'],p['id']))
    overdue_lines = [f"{p['name']}｜计划完成：{p['planned_end_date']}｜当前状态：{p['status']}" for p in overdue] or ['无逾期项目（按生成日判断）']
    next_lines = [f"{p['name']}：{p['next_steps'] or '待补充'}" for p in projects] or ['待补充']
    text = '\n'.join([LABEL, '进度概览', overview, '风险 Top 5（高→中→低，同级按记录编号）', *risk_lines,
        '逾期清单', *overdue_lines, '下一步汇总', *next_lines])
    return {'source':LABEL, 'original_text':text, 'text':text, 'edited':False}
