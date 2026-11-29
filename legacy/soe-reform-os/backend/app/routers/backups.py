"""Single-process SQLite instance backups. Full-instance restore, never tenant merging."""
import asyncio
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from datetime import datetime, timezone
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import delete
from ..database import Base
from ..models import OperationLog
from ..auth_models import LoginSession
from ..file_storage import safe_path
from .imports import read_upload
router=APIRouter(prefix='/api/backups',tags=['实例备份恢复'])
LIMIT=100*1024*1024

class LocalRequestGate:
    """One local worker: keep all requests/files quiescent during snapshot or replacement."""
    def __init__(self, app):
        self.app=app;self.lock=asyncio.Lock()
    async def __call__(self,scope,receive,send):
        if scope['type']=='http' and scope['path'].startswith('/api/'):
            async with self.lock:
                await self.app(scope,receive,send)
        else:
            await self.app(scope,receive,send)

def admin(request):
    u=request.state.user
    if u['role']!='系统管理员' or not u.get('is_platform_admin'):
        raise HTTPException(403,'整实例备份/恢复仅实例管理员可用（包含全部租户）')
    engine=request.app.state.engine
    if engine.dialect.name!='sqlite' or not engine.url.database or engine.url.database==':memory:':
        raise HTTPException(422,'内置备份恢复仅支持本地SQLite文件；其他数据库请使用原生备份工具')
    return u

def backup_log(request,action,message):
    user=request.state.user
    with request.app.state.session_factory() as db:
        db.add(OperationLog(tenant_id=user['tenant_id'],object_type='backups',object_id=0,project_id=None,
            action=action,field='package',old_value=None,new_value=message,actor_id=user['id'],actor_name=user['name']))
        db.commit()

def make_backup(request,prefix='backup'):
    state=request.app.state
    root=state.backup_dir;root.mkdir(parents=True,exist_ok=True)
    name=f'{prefix}-{uuid4().hex}.zip'
    target=safe_path(root,name)
    try:
        with TemporaryDirectory(dir=root) as temp:
            dbcopy=Path(temp)/'database.sqlite'
            with closing(sqlite3.connect(str(state.engine.url.database))) as src, closing(sqlite3.connect(dbcopy)) as dest:
                src.backup(dest)
            files={'database.sqlite':dbcopy}
            for folder in ('uploads','reports'):
                directory=state.report_dir if folder=='reports' else state.upload_dir
                if directory.exists():
                    for p in directory.rglob('*'):
                        if p.is_symlink():
                            raise HTTPException(422,'存储目录含符号链接，拒绝备份')
                        if p.is_file():
                            files[f'{folder}/{p.relative_to(directory).as_posix()}']=p
            if sum(p.stat().st_size for p in files.values()) > 250*1024*1024:
                raise HTTPException(413,'数据超出内置备份恢复容量，请使用离线备份工具')
            manifest={'format':'soe-reform-os','version':3,'scope':'全部租户整实例','created_at':datetime.now(timezone.utc).isoformat(),
                'note':'包含数据库、uploads、reports；恢复会注销所有会话。仅可在单进程SQLite实例恢复。',
                'files':{name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files.items()}}
            with ZipFile(target,'w',ZIP_DEFLATED) as archive:
                for entry,path in files.items():archive.write(path,entry)
                archive.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
            if target.stat().st_size > LIMIT:
                raise HTTPException(413,'备份包超过内置恢复容量，请使用离线备份工具')
    except BaseException:
        target.unlink(missing_ok=True);raise
    return name

@router.post('',status_code=201)
def create(request: Request):
    admin(request)
    name=make_backup(request)
    backup_log(request,'生成备份',name)
    return {'name':name,'download_url':f'/api/backups/{name}/download','scope':'全部租户整实例'}

@router.get('')
def listing(request: Request):
    admin(request)
    root=request.app.state.backup_dir
    return [{'name':p.name,'size':p.stat().st_size,'download_url':f'/api/backups/{p.name}/download'} for p in sorted(root.glob('*.zip'),key=lambda p:p.stat().st_mtime,reverse=True)] if root.exists() else []

@router.get('/{name}/download')
def download(name: str,request: Request):
    admin(request)
    path=safe_path(request.app.state.backup_dir,name)
    if not path.is_file() or path.suffix!='.zip':raise HTTPException(404,'备份不存在')
    return FileResponse(path,filename=path.name,media_type='application/zip')

def unpack_checked(content,stage):
    try:
        with ZipFile(content) as archive:
            entries=archive.infolist();names=[i.filename for i in entries]
            if len(names)!=len(set(names)) or len(names)>20000 or sum(i.file_size for i in entries)>250*1024*1024:
                raise ValueError('重复条目、条目过多或解压体积超限')
            for i in entries:
                path=PurePosixPath(i.filename)
                if '\\' in i.filename or path.is_absolute() or '..' in path.parts or i.filename!=path.as_posix() or stat.S_ISLNK(i.external_attr>>16) or i.is_dir():
                    raise ValueError('包含非法路径或链接')
                if i.filename not in ('database.sqlite','manifest.json') and not (len(path.parts)>1 and path.parts[0] in ('uploads','reports')):
                    raise ValueError('备份含未授权路径')
            manifest=json.loads(archive.read('manifest.json'))
            if not isinstance(manifest,dict) or not isinstance(manifest.get('files'),dict):
                raise ValueError('备份清单必须为对象')
            if manifest.get('format')!='soe-reform-os' or manifest.get('version')!=3 or set(names)!=set(manifest['files'])|{'manifest.json'}:
                raise ValueError('备份格式或清单不匹配')
            if 'database.sqlite' not in manifest['files']:raise ValueError('缺少数据库')
            for name,digest in manifest['files'].items():
                data=archive.read(name)
                if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('文件校验和不匹配')
                target=stage/ name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        with closing(sqlite3.connect(stage/'database.sqlite')) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('数据库完整性校验失败')
            if db.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','view')").fetchall():
                raise ValueError('不接受额外触发器或视图')
            for table in Base.metadata.sorted_tables:
                columns={r[1] for r in db.execute(f'PRAGMA table_info("{table.name}")')}
                if columns!=set(table.c.keys()):raise ValueError('数据库结构与当前版本不一致')
    except (BadZipFile, KeyError, ValueError, TypeError, sqlite3.DatabaseError, OSError, RuntimeError) as exc:
        raise HTTPException(422,'备份校验失败：'+str(exc))

@router.post('/restore')
async def restore(request: Request):
    admin(request)
    content=await read_upload(request,LIMIT)
    state=request.app.state
    state.backup_dir.mkdir(parents=True,exist_ok=True)
    if Path(state.engine.url.database).parent.stat().st_dev != state.backup_dir.stat().st_dev:
        raise HTTPException(422,'内置恢复要求数据库和文件存储位于同一文件系统')
    with TemporaryDirectory(dir=state.backup_dir) as temp:
        stage=Path(temp);package=stage/'upload.zip';package.write_bytes(content)
        unpack_checked(package,stage)
        safety=make_backup(request,'safety')
        backup_log(request,'恢复前安全备份',safety)
        for folder in ('uploads','reports'):(stage/folder).mkdir(exist_ok=True)
        state.engine.dispose()
        targets=[(stage/'database.sqlite',Path(state.engine.url.database)),(stage/'uploads',state.upload_dir),(stage/'reports',state.report_dir)]
        installed=[];old=[]
        try:
            for index,(source,target) in enumerate(targets):
                target.parent.mkdir(parents=True,exist_ok=True)
                previous=stage/f'previous-{index}'
                if target.exists():os.replace(target,previous);old.append((previous,target))
                os.replace(source,target);installed.append(target)
            with state.session_factory() as db:
                db.execute(delete(LoginSession));db.commit()
            backup_log(request,'恢复备份',f'已恢复；安全包：{safety}')
        except BaseException:
            state.engine.dispose()
            for target in reversed(installed):
                if target.is_dir():shutil.rmtree(target)
                else:target.unlink(missing_ok=True)
            for previous,target in reversed(old):os.replace(previous,target)
            state.engine.dispose()
            raise
    return {'restored':True,'safety_backup':safety,'message':'恢复完成，所有会话已注销，请重新登录'}
