"""Automated synthetic-only integration checks. Never authorizes real capture."""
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
import desktop_capture_demo as demo
import mario_launcher as launcher
from server import app as receiver


def main():
    root = Path(__file__).resolve().parent
    with patch.object(demo.ImageGrab, 'grab', side_effect=AssertionError('Real capture prohibited')) as grab:
        pg = MagicMock()
        game_module = MagicMock()
        with patch('authorized_session.SessionStore.load', return_value=None), patch.dict(sys.modules, {'pygame': pg, 'source.main': game_module}):
            launcher.main([])
        game_module.main.assert_called_once()
        pg.quit.assert_called_once()
        print('PASS normal launcher routes only to game')
        with patch.object(demo, 'main') as ui:
            launcher.main(['--demo'])
            assert ui.call_args.kwargs['launch_game'] is launcher.launch_game_process
        print('PASS demo launcher requests consent UI rather than starting capture')
        cancel, events = threading.Event(), queue.Queue()
        try:
            demo.start_authorized_worker('http://127.0.0.1:5000/upload', 'test', 1,
                                         False, cancel, events)
            raise AssertionError('Unauthorized worker accepted')
        except ValueError:
            pass
        print('PASS worker rejects absent authorization')
        try:
            demo.start_authorized_worker('http://127.0.0.1:5000/upload', 'test', 301,
                                         True, cancel, events)
            raise AssertionError('Overlong worker accepted')
        except ValueError:
            pass
        print('PASS worker rejects duration above 300 seconds')
        with tempfile.TemporaryDirectory(prefix='cosc3796-background-') as directory:
            receiver.ROOT = Path(directory)
            receiver.TOKEN = 'synthetic-verification-token'
            server = create_server(receiver.app, host='127.0.0.1', port=0, threads=2)
            threading.Thread(target=server.run, daemon=True).start()
            endpoint = f'http://127.0.0.1:{server.effective_port}/upload'
            png = demo.encode_png(Image.new('RGB', (640, 360), 'green'))
            executable = root / 'dist/MarioOneClick/MarioOneClick.exe'
            environment = os.environ.copy()
            environment['SDL_VIDEODRIVER'] = 'dummy'
            environment['SDL_AUDIODRIVER'] = 'dummy'
            # Isolate the default launch from any real user authorization.
            environment['LOCALAPPDATA'] = directory
            game = None
            worker = None
            try:
                game = subprocess.Popen([str(executable)], cwd=directory, env=environment)
                time.sleep(0.6)
                assert game.poll() is None, 'Normal executable exited before test'
                print('PASS packaged default launch stays alive with capture disabled (headless)')
                worker = demo.start_authorized_worker(endpoint, receiver.TOKEN, 1.5,
                    True, cancel, events, interval=0.15, capture=lambda: png)
                time.sleep(0.4)
                assert len(list(receiver.ROOT.glob('*.png'))) > 0
                assert game.poll() is None
                print('PASS live synthetic uploads while packaged game runs')
                game.terminate(); game.wait(timeout=5)
                before = len(list(receiver.ROOT.glob('*.png')))
                time.sleep(0.35)
                assert len(list(receiver.ROOT.glob('*.png'))) > before
                print('PASS independent authorized uploads after headless game termination')
                cancel.set(); worker.join(timeout=8)
                assert not worker.is_alive()
                before = len(list(receiver.ROOT.glob('*.png')))
                time.sleep(0.2)
                assert len(list(receiver.ROOT.glob('*.png'))) == before
                print('PASS Stop and no later scheduled uploads')
                worker = demo.start_authorized_worker(endpoint, receiver.TOKEN, 1,
                    True, cancel, events, interval=0.2, capture=lambda: png)
                worker.join(timeout=8)
                assert not worker.is_alive()
                print('PASS authorized session expiry (accelerated synthetic test)')
                assert grab.call_count == 0
                print('PASS no desktop captured by automated verification')
            finally:
                cancel.set()
                if worker is not None:
                    worker.join(timeout=8)
                if game is not None and game.poll() is None:
                    game.terminate(); game.wait(timeout=5)
                server.close()
        print('Temporary receiver and owned game stopped; synthetic storage removed')


if __name__ == '__main__':
    main()
