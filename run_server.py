"""Independent authenticated receiver; explicit bind required for VMnet1."""
import ipaddress
import os
import secrets

bind = os.environ.get('LAB_BIND', '127.0.0.1')
address = ipaddress.ip_address(bind)
if not (address.is_loopback or bind == '192.168.181.129'):
    raise SystemExit('LAB_BIND must be loopback or the documented Windows VMnet1 address.')
os.environ['LAB_UPLOAD_TOKEN'] = os.environ.get('LAB_UPLOAD_TOKEN') or secrets.token_urlsafe(32)
from server.app import app
from waitress import serve

if __name__ == '__main__':
    print(f'Gallery http://{bind}:5000/ — browser username lab', flush=True)
    print('Temporary gallery password/upload token: ' + os.environ['LAB_UPLOAD_TOKEN'], flush=True)
    print('Stop with Ctrl+C. Keep credentials out of recordings.', flush=True)
    serve(app, host=bind, port=5000, threads=4, max_request_body_size=2 * 1024 * 1024)
