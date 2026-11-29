from pathlib import Path
import os
from urllib.parse import unquote
from fastapi import HTTPException

DATA_ROOT = Path(__file__).resolve().parents[1] / 'data'
MAX_FILE_SIZE = 20 * 1024 * 1024
MIME = {'pdf': 'application/pdf', 'doc': 'application/msword',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'xls': 'application/vnd.ms-excel', 'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'png': 'image/png', 'jpg': 'image/jpeg'}
def safe_path(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if path.parent != root or Path(name).name != name or '\\' in name:
        raise HTTPException(422, '非法文件路径')
    return path

def validate_filename(name):
    decoded = name
    for _ in range(5):
        decoded = unquote(decoded)
    if not name or len(name) > 200 or any(c in decoded for c in '/\\\x00\r\n') or decoded in ('.', '..') or ':' in decoded:
        raise HTTPException(422, '非法文件名或路径穿越')
    ext = Path(name).suffix.lower().lstrip('.')
    if ext not in MIME:
        raise HTTPException(422, '仅支持 pdf/doc/docx/xls/xlsx/png/jpg')
    return ext

def validate_content(path, ext):
    import zipfile
    with path.open('rb') as stream:
        head = stream.read(8)
    valid = {'pdf': head.startswith(b'%PDF-'), 'png': head == b'\x89PNG\r\n\x1a\n',
             'jpg': head.startswith(b'\xff\xd8\xff'),
             'doc': head == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',
             'xls': head == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'}
    if ext in ('docx', 'xlsx'):
        try:
            with zipfile.ZipFile(path) as z:
                valid[ext] = ('word/document.xml' if ext == 'docx' else 'xl/workbook.xml') in z.namelist() and '[Content_Types].xml' in z.namelist()
        except (zipfile.BadZipFile, OSError):
            valid[ext] = False
    if not valid.get(ext):
        raise HTTPException(422, '文件内容与扩展名不匹配')


def storage_root_for(engine):
    configured = os.getenv('SOE_STORAGE_ROOT')
    if configured:
        return Path(configured).resolve()
    if engine.dialect.name == 'sqlite' and engine.url.database and engine.url.database != ':memory:':
        return Path(engine.url.database).resolve().parent
    return DATA_ROOT
