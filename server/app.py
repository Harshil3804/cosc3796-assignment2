import hmac
import io
import logging
import os
import secrets
import threading
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory, Response
from PIL import Image, UnidentifiedImageError

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024
ROOT = Path(__file__).parent / 'uploads'
ROOT.mkdir(exist_ok=True)
TOKEN = os.environ.get('LAB_UPLOAD_TOKEN', '')
LOCK = threading.Lock()
Image.MAX_IMAGE_PIXELS = 4000000
logging.basicConfig(level=logging.INFO)


@app.before_request
def authenticate():
    if request.path == '/health':
        return
    supplied = request.headers.get('Authorization', '')
    bearer_ok = bool(TOKEN) and hmac.compare_digest(supplied, 'Bearer ' + TOKEN)
    auth = request.authorization
    browser_ok = bool(TOKEN) and auth is not None and auth.type == 'basic' and auth.username == 'lab' and hmac.compare_digest(auth.password or '', TOKEN)
    if not bearer_ok and not (browser_ok and request.method == 'GET'):
        return Response('Authentication required', 401, {'WWW-Authenticate': 'Basic realm="Authorized lab gallery"'})


@app.get('/health')
def health():
    return jsonify(status='ok')


@app.post('/upload')
def upload():
    incoming = request.files.get('image')
    if incoming is None:
        abort(400)
    try:
        with Image.open(incoming.stream) as image:
            if image.format not in ('PNG', 'JPEG'):
                abort(415)
            image.load()
            encoded = io.BytesIO()
            image.convert('RGB').save(encoded, format='PNG')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        abort(415)
    data = encoded.getvalue()
    if len(data) > 2 * 1024 * 1024:
        abort(413)
    with LOCK:
        existing = list(ROOT.glob('*.png'))
        if len(existing) >= 20 or sum(p.stat().st_size for p in existing) + len(data) > 20 * 1024 * 1024:
            abort(507)
        name = secrets.token_hex(16) + '.png'
        (ROOT / name).write_bytes(data)
    app.logger.info('Accepted test image %s (%d bytes)', name, len(data))
    return jsonify(filename=name), 201


@app.get('/images/<name>')
def image(name):
    return send_from_directory(ROOT, name)


@app.get('/images')
def images():
    return jsonify(sorted(p.name for p in ROOT.glob('*.png')))


@app.get('/')
def gallery():
    return send_from_directory(Path(__file__).parent, 'index.html')


if __name__ == '__main__':
    if not TOKEN:
        raise SystemExit('Set LAB_UPLOAD_TOKEN before starting the server.')
    app.run(host=os.environ.get('LAB_BIND', '127.0.0.1'), port=5000, debug=False)
