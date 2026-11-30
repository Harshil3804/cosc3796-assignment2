"""Statically verify copied source, packaged modules and resource files."""
import hashlib
import json
import marshal
import types
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader

root = Path(__file__).parent
manifest = json.loads((root / 'SOURCE_MANIFEST.json').read_text())
for name, expected in manifest['files'].items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest().upper() == expected, name
print('PASS upstream file hashes:', len(manifest['files']))

application = root / 'dist' / 'MarioOneClick'
archive = CArchiveReader(str(application / 'MarioOneClick.exe'))
modules = archive.open_embedded_archive('PYZ.pyz')


def signature(code):
    return (code.co_code, code.co_names, code.co_varnames,
            tuple(signature(item) if isinstance(item, types.CodeType) else item
                  for item in code.co_consts))


count = 0
launcher = compile((root / 'mario_launcher.py').read_text(), 'mario_launcher.py', 'exec')
assert signature(marshal.loads(archive.extract('mario_launcher'))) == signature(launcher)
print('PASS packaged launcher matches source')
helper = compile((root / 'desktop_capture_demo.py').read_text(encoding='utf-8'), 'desktop_capture_demo.py', 'exec')
assert signature(modules.extract('desktop_capture_demo')) == signature(helper)
print('PASS packaged authorized helper matches source')
session_code = compile((root / 'authorized_session.py').read_text(encoding='utf-8'), 'authorized_session.py', 'exec')
assert signature(modules.extract('authorized_session')) == signature(session_code)
print('PASS packaged saved-session module matches source')
for path in (root / 'source').rglob('*.py'):
    name = path.relative_to(root).with_suffix('').as_posix().replace('/', '.')
    if name.endswith('.__init__'):
        name = name[:-9]
    compiled = compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec')
    assert signature(modules.extract(name)) == signature(compiled), name
    count += 1
print('PASS packaged original Python modules:', count)
count = 0
for folder in ('resources', 'source/data'):
    for path in (root / folder).rglob('*'):
        if path.is_file():
            packaged = application / '_internal' / path.relative_to(root)
            assert packaged.read_bytes() == path.read_bytes(), str(packaged)
            count += 1
print('PASS packaged resource/data files:', count)
assert not any(name.startswith(('trojan', 'stealer', 'server', 'synthetic_demo', 'flask', 'waitress')) for name in modules.toc)
assert all(name in modules.toc for name in ('desktop_capture_demo', 'PIL.ImageGrab', 'tkinter', 'threading'))
print('PASS capture UI dependencies present; receiver and untrusted modules absent')
print('EXE SHA256', hashlib.sha256((application / 'MarioOneClick.exe').read_bytes()).hexdigest())
