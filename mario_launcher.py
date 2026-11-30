"""Normal clean game launch, or an explicitly selected authorized-demo UI."""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def launch_game_process():
    if getattr(sys, 'frozen', False):
        command = [sys.executable, '--play-only']
    else:
        command = [sys.executable, str(Path(__file__).resolve()), '--play-only']
    # Normal mode in the child has no helper or capture session.
    return subprocess.Popen(command, cwd=Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='Open visible consent controls before launching an authorized demo.')
    parser.add_argument('--authorize', action='store_true', help='Explicit one-time setup for upcoming launches, at most 300 seconds.')
    parser.add_argument('--revoke', action='store_true', help='Revoke the saved session and stop its capture controller.')
    parser.add_argument('--play-only', action='store_true', help='Play without starting a capture controller.')
    options = parser.parse_args(argv)
    if sum((options.demo, options.authorize, options.revoke, options.play_only)) > 1:
        parser.error('Choose only one explicit mode.')
    from authorized_session import SessionLease, SessionStore, authorize_session
    if options.authorize:
        authorize_session()
        return
    if options.revoke:
        SessionStore().revoke()
        from tkinter import messagebox
        messagebox.showinfo('Capture revoked', 'Saved authorization revoked. Active capture will stop.')
        return
    if options.demo:
        from desktop_capture_demo import main as demonstration
        demonstration(launch_game=launch_game_process)
        return
    if not options.play_only:
        store = SessionStore()
        session = store.load()
        if session is not None:
            try:
                lease = SessionLease(session['id'])
            except OSError:
                lease = None
            if lease is not None:
                try:
                    if lease.acquired:
                        from desktop_capture_demo import main as demonstration
                        demonstration(launch_game=launch_game_process,
                                      authorized_session=session, session_store=store)
                        return
                finally:
                    lease.close()
    os.chdir(Path(getattr(sys, '_MEIPASS', Path(__file__).parent)))
    import pygame as pg
    from source.main import main as game_main
    try:
        game_main()
    finally:
        pg.quit()

if __name__ == '__main__':
    main()
