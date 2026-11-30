"""Test saved authorization using Windows DPAPI and synthetic input only."""
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from waitress import create_server
import authorized_session as authorization
import desktop_capture_demo as demo
import mario_launcher as launcher
from server import app as receiver


def main():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='cosc3796-one-click-') as directory:
        store = authorization.SessionStore(Path(directory) / 'authorization')
        with patch.object(demo.ImageGrab, 'grab', side_effect=AssertionError('Real capture prohibited')) as grab:
            assert store.load() is None
            try:
                store.save('http://127.0.0.1:5000/upload', 'test', 10)
                raise AssertionError('Missing consent accepted')
            except ValueError:
                pass
            print('PASS absent session and absent authorization fail closed')
            session = store.save('http://127.0.0.1:5000/upload', 'test-token', 10, authorized=True)
            assert store.load()['id'] == session['id']
            assert b'test-token' not in store.path.read_bytes()
            assert b'expires_utc' not in store.path.read_bytes()
            print('PASS current-user DPAPI roundtrip and encrypted configuration')
            with patch.object(authorization.time, 'time', return_value=session['issued_utc'] - 1):
                assert authorization.remaining(session) == 0
            print('PASS clock rollback before issuance rejected')
            with patch.object(authorization.time, 'time', return_value=session['expires_utc'] + 1):
                assert store.load() is None
            print('PASS expiry invalidates and removes saved session')
            session = store.save('http://127.0.0.1:5000/upload', 'test-token', 10, authorized=True)
            with patch.object(authorization, 'SessionStore', return_value=store), patch.object(demo, 'main') as ui:
                launcher.main([])
                assert ui.call_args.kwargs['authorized_session']['id'] == session['id']
                assert ui.call_args.kwargs['session_store'] is store
            print('PASS valid session selects visible automatic-controller dispatch')
            lease = authorization.SessionLease(session['id'])
            try:
                assert lease.acquired
                second = authorization.SessionLease(session['id'])
                try:
                    assert not second.acquired
                finally:
                    second.close()
                pg, game_module = MagicMock(), MagicMock()
                with patch.object(authorization, 'SessionStore', return_value=store), patch.object(demo, 'main') as ui, patch.dict(sys.modules, {'pygame': pg, 'source.main': game_module}):
                    launcher.main([])
                    ui.assert_not_called()
                    game_module.main.assert_called_once()
            finally:
                lease.close()
            print('PASS duplicate launch plays game without a duplicate capture controller')
            store.revoke()
            pg, game_module = MagicMock(), MagicMock()
            with patch.object(authorization, 'SessionStore', return_value=store), patch.object(demo, 'main') as ui, patch.dict(sys.modules, {'pygame': pg, 'source.main': game_module}):
                launcher.main([])
                ui.assert_not_called()
                game_module.main.assert_called_once()
            print('PASS revoked session falls back to game-only launch')
            session = store.save('http://127.0.0.1:5000/upload', 'test-token', 10, authorized=True)
            store.path.write_bytes(b'corrupt test authorization')
            assert store.load() is None
            store.revoke()
            print('PASS corrupt authorization rejected')
            receiver.ROOT = Path(directory) / 'images'
            receiver.ROOT.mkdir()
            receiver.TOKEN = 'synthetic-one-click-test'
            server = create_server(receiver.app, host='127.0.0.1', port=0, threads=2)
            threading.Thread(target=server.run, daemon=True).start()
            endpoint = f'http://127.0.0.1:{server.effective_port}/upload'
            png = demo.encode_png(Image.new('RGB', (640, 360), 'blue'))
            cancel, events = threading.Event(), queue.Queue()
            game = None
            worker = None
            try:
                session = store.save(endpoint, receiver.TOKEN, 5, authorized=True)
                expiry = session['expires_utc']

                def valid():
                    current = store.load()
                    return current is not None and current['id'] == session['id']

                environment = os.environ.copy()
                environment['SDL_VIDEODRIVER'] = 'dummy'
                environment['SDL_AUDIODRIVER'] = 'dummy'
                game = subprocess.Popen([str(root / 'dist/MarioOneClick/MarioOneClick.exe'), '--play-only'], cwd=directory, env=environment)
                time.sleep(0.5)
                assert game.poll() is None
                worker = demo.start_authorized_worker(endpoint, receiver.TOKEN,
                    authorization.remaining(session), True, cancel, events,
                    interval=0.15, capture=lambda: png, valid_session=valid)
                time.sleep(0.4)
                assert len(list(receiver.ROOT.glob('*.png'))) > 0
                game.terminate(); game.wait(timeout=5)
                before = len(list(receiver.ROOT.glob('*.png')))
                time.sleep(0.35)
                assert len(list(receiver.ROOT.glob('*.png'))) > before
                assert store.load()['expires_utc'] == expiry
                print('PASS uploads after headless game exit without extending authorization')
                store.revoke(session['id'])
                worker.join(timeout=8)
                assert not worker.is_alive()
                before = len(list(receiver.ROOT.glob('*.png')))
                time.sleep(0.2)
                assert len(list(receiver.ROOT.glob('*.png'))) == before
                print('PASS external revocation stops further scheduled uploads')
                session = store.save(endpoint, receiver.TOKEN, 1, authorized=True)
                worker = demo.start_authorized_worker(endpoint, receiver.TOKEN,
                    authorization.remaining(session), True, cancel, events,
                    interval=0.2, capture=lambda: png, valid_session=valid)
                worker.join(timeout=8)
                assert not worker.is_alive() and store.load() is None
                print('PASS fixed expiry stops worker and invalidates saved authorization')
                assert grab.call_count == 0
                print('PASS no desktop screenshots taken; no real authorization file created')
            finally:
                cancel.set()
                if worker is not None:
                    worker.join(timeout=8)
                if game is not None and game.poll() is None:
                    game.terminate(); game.wait(timeout=5)
                store.revoke()
                server.close()
    print('Temporary credentials, receiver, game and synthetic storage cleaned')


if __name__ == '__main__':
    main()
