from datetime import date, timedelta
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from ..models import Project
from ..phase2_models import WorkflowTemplate, TemplateNode, ProjectNode, ProofFile
from ..phase2_schemas import TemplateInput, ApplyInput, NodeInput, DISCLAIMER
from ..services import DB, require, record, audit, update_fields
from ..file_storage import safe_path, validate_filename, validate_content, MIME, MAX_FILE_SIZE

router = APIRouter(prefix='/api', tags=['专项办理'])
def template_view(t):
    return {**record(t), 'nodes': [record(n) for n in t.nodes], 'disclaimer': DISCLAIMER}
def node_view(n):
    return {**record(n), 'is_overdue': bool(n.planned_end_date and n.planned_end_date < date.today() and n.status != '已完成'),
            'files': [{k: v for k, v in record(f).items() if k != 'storage_name'} for f in n.files]}
def workflow_view(db, id):
    nodes = db.scalars(select(ProjectNode).where(ProjectNode.project_id == id).order_by(ProjectNode.position)).all()
    done = sum(n.status == '已完成' for n in nodes)
    return {'nodes': [node_view(n) for n in nodes], 'completed': done, 'total': len(nodes),
            'progress': round(done / len(nodes) * 100, 2) if nodes else 0, 'disclaimer': DISCLAIMER}
@router.get('/workflow-templates')
def templates(db: DB):
    return [template_view(t) for t in db.scalars(select(WorkflowTemplate).order_by(WorkflowTemplate.id))]
@router.post('/workflow-templates', status_code=201)
def create_template(data: TemplateInput, db: DB):
    obj = WorkflowTemplate(**data.model_dump(exclude={'nodes'}))
    obj.nodes = [TemplateNode(**n.model_dump()) for n in data.nodes]
    db.add(obj)
    db.flush()
    audit(db, obj, action='新建')
    for n in obj.nodes:
        audit(db, n, action='新建')
    db.commit()
    return template_view(obj)
@router.put('/workflow-templates/{id}')
def edit_template(id: int, data: TemplateInput, db: DB):
    obj = require(db, WorkflowTemplate, id)
    before = record(obj)
    update_fields(obj, data.model_dump(exclude={'nodes'}))
    audit(db, obj, before)
    for n in obj.nodes:
        audit(db, n, record(n), action='删除')
    obj.nodes = [TemplateNode(**n.model_dump()) for n in data.nodes]
    db.flush()
    for n in obj.nodes:
        audit(db, n, action='新建')
    db.commit()
    return template_view(obj)
@router.delete('/workflow-templates/{id}', status_code=204)
def delete_template(id: int, db: DB):
    obj = require(db, WorkflowTemplate, id)
    audit(db, obj, record(obj), action='删除')
    db.delete(obj)
    db.commit()
@router.get('/projects/{id}/workflow')
def workflow(id: int, db: DB):
    require(db, Project, id)
    return workflow_view(db, id)
@router.post('/projects/{id}/workflow', status_code=201)
def apply_template(id: int, data: ApplyInput, db: DB):
    project = require(db, Project, id)
    template = require(db, WorkflowTemplate, data.template_id)
    if db.scalar(select(ProjectNode.id).where(ProjectNode.project_id == id)):
        raise HTTPException(409, '该项目已应用模板，不能重复覆盖办理记录')
    if template.project_type != project.project_type:
        raise HTTPException(422, '模板适用类型与项目类型不一致')
    planned = data.start_date
    try:
        for n in template.nodes:
            planned += timedelta(days=n.suggested_days)
            values = {k: v for k, v in record(n).items() if k not in ('id', 'template_id')}
            obj = ProjectNode(**values, project_id=id, template_name=template.name, status='未开始', planned_end_date=planned, notes='')
            db.add(obj)
            db.flush()
            audit(db, obj, action='应用模板', project_id=id)
    except OverflowError:
        raise HTTPException(422, '建议天数超出可用日期范围')
    db.commit()
    # Nodes were inserted by project_id; invalidate any previously loaded collection.
    db.expire(project, ['workflow_nodes'])
    return workflow_view(db, id)
@router.put('/project-nodes/{id}')
def edit_node(id: int, data: NodeInput, db: DB):
    obj = require(db, ProjectNode, id)
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before, project_id=obj.project_id)
    db.commit()
    return node_view(obj)
@router.post('/project-nodes/{id}/files', status_code=201)
async def upload(id: int, filename: str, request: Request, db: DB):
    node = require(db, ProjectNode, id)
    ext = validate_filename(filename)
    length = request.headers.get('content-length')
    if length and (not length.isdigit() or int(length) > MAX_FILE_SIZE):
        raise HTTPException(413, '文件大小不得超过20MB')
    root = request.app.state.upload_dir
    root.mkdir(parents=True, exist_ok=True)
    name = f'{uuid4().hex}.{ext}'
    path = safe_path(root, name)
    size = 0
    try:
        with path.open('xb') as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_FILE_SIZE:
                    raise HTTPException(413, '文件大小不得超过20MB')
                f.write(chunk)
        if size == 0:
            raise HTTPException(422, '文件不能为空')
        validate_content(path, ext)
        obj = ProofFile(node_id=id, original_name=filename, storage_name=name, content_type=MIME[ext], size=size)
        db.add(obj)
        db.flush()
        audit(db, obj, action='上传证明', project_id=node.project_id)
        db.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return {k: v for k, v in record(obj).items() if k != 'storage_name'}
@router.get('/proof-files/{id}/download')
def download(id: int, request: Request, db: DB):
    obj = require(db, ProofFile, id)
    path = safe_path(request.app.state.upload_dir, obj.storage_name)
    if not path.is_file():
        raise HTTPException(404, '文件不存在')
    return FileResponse(path, filename=obj.original_name, media_type=obj.content_type, headers={'X-Content-Type-Options': 'nosniff'})
