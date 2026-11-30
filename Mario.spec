# Build from this specification with the dedicated Python environment.
from pathlib import Path

project = Path(SPECPATH)
a = Analysis(
    [str(project / 'mario_launcher.py')],
    pathex=[str(project)],
    binaries=[],
    datas=[(str(project / 'resources'), 'resources'),
           (str(project / 'source' / 'data'), 'source/data')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['flask', 'waitress', 'requests', 'pyautogui'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='MarioOneClick',
          debug=False, bootloader_ignore_signals=False, strip=False,
          upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='MarioOneClick')
