"""Review and remove generated test PNGs after the demo server is stopped."""
import re
from pathlib import Path

root = Path(__file__).parent / 'server' / 'uploads'
files = [p for p in root.glob('*.png') if re.fullmatch(r'[0-9a-f]{32}\.png', p.name)]
print('Generated test files:', len(files))
for path in files:
    print(path.name)
if input('Stop server first. Type DELETE TEST IMAGES to confirm: ') == 'DELETE TEST IMAGES':
    for path in files:
        path.unlink()
    print('Removed', len(files), 'generated images. Recovery requires a backup.')
