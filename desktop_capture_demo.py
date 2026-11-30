"""Explicitly authorized, visible Windows desktop capture demonstration."""
import io
import ipaddress
import os
import queue
import secrets
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from tkinter import messagebox

from PIL import Image, ImageGrab

INTERVAL = 30


def validate_endpoint(value):
    endpoint = urllib.parse.urlsplit(value.strip())
    if (endpoint.scheme not in ('http', 'https') or not endpoint.hostname
            or endpoint.username is not None or endpoint.password is not None
            or endpoint.path != '/upload' or endpoint.query or endpoint.fragment):
        raise ValueError('Enter an HTTP(S) /upload URL without credentials, query, or fragment.')
    if endpoint.port is not None and not 1 <= endpoint.port <= 65535:
        raise ValueError('Invalid port.')
    if endpoint.scheme == 'http' and endpoint.hostname != 'localhost':
        try:
            address = ipaddress.ip_address(endpoint.hostname)
        except ValueError as error:
            raise ValueError('Plain HTTP requires localhost or a private numeric IP.') from error
        if not (address.is_loopback or address.is_private):
            raise ValueError('Use HTTPS for destinations outside your private network.')
    return urllib.parse.urlunsplit(endpoint)


def encode_png(image):
    # Bound raw pixels well below the receiver's two-MiB image limit.
    image = image.convert('RGB')
    image.thumbnail((960, 540), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def capture_desktop():
    if os.name != 'nt':
        raise RuntimeError('Run this helper inside your Windows 11 VM.')
    # Primary desktop only. Called exclusively by an explicitly started session.
    return encode_png(ImageGrab.grab(all_screens=False))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Receiver redirected the upload. Check the exact endpoint.')


def upload_png(endpoint, token, data):
    endpoint = validate_endpoint(endpoint)
    boundary = secrets.token_hex(20)
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; '
            'filename="authorized-desktop.png"\r\nContent-Type: image/png\r\n\r\n').encode()
    body += data + f'\r\n--{boundary}--\r\n'.encode()
    request = urllib.request.Request(endpoint, data=body, headers={
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'multipart/form-data; boundary=' + boundary,
    })
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(request, timeout=5) as response:
        if response.status != 201:
            raise ValueError(f'Expected upload HTTP 201, received {response.status}.')
        return response.status


def run_session(endpoint, token, duration, cancel, events, *,
                interval=INTERVAL, capture=capture_desktop, send=upload_png,
                valid_session=None):
    """Callbacks allow verification with synthetic input, without desktop access."""
    started = time.monotonic()
    deadline = started + duration
    due = started
    count = 0
    try:
        while not cancel.is_set() and time.monotonic() < deadline:
            if valid_session is not None and not valid_session():
                break
            now = time.monotonic()
            if now < due:
                delay = min(due - now, deadline - now)
                cancel.wait(min(delay, 0.2) if valid_session is not None else delay)
                continue
            data = capture()
            if cancel.is_set() or time.monotonic() >= deadline:
                break
            if valid_session is not None and not valid_session():
                break
            send(endpoint, token, data)
            count += 1
            events.put(('uploaded', count))
            due = max(due + interval, time.monotonic())
    except urllib.error.HTTPError as error:
        events.put(('error', f'Upload rejected: HTTP {error.code}. Check token and storage limits.'))
    except Exception as error:
        # Avoid printing URL or credential-bearing request objects.
        events.put(('error', f'{type(error).__name__}: capture/upload failed. Check receiver and desktop access.'))
    finally:
        events.put(('finished', 'Stopped by user' if cancel.is_set() else 'Session ended'))


def start_authorized_worker(endpoint, token, duration, authorized, cancel, events, **callbacks):
    if not authorized:
        raise ValueError('Explicit session authorization is required.')
    endpoint = validate_endpoint(endpoint)
    if not 0 < duration <= 300:
        raise ValueError('Duration must be between 1 and 300 seconds.')
    if not token or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError('A temporary receiver token is required.')
    cancel.clear()
    worker = threading.Thread(target=run_session,
        args=(endpoint, token, duration, cancel, events), kwargs=callbacks, daemon=True)
    worker.start()
    return worker


def main(launch_game=None, authorized_session=None, session_store=None):
    window = tk.Tk()
    window.title('AUTHORIZED DESKTOP CAPTURE — COSC 3796')
    window.geometry('730x620')
    window.resizable(True, True)
    tk.Label(window, text='ACTUAL PRIMARY-DESKTOP SCREENSHOTS', font=('Arial', 16, 'bold')).pack(pady=10)
    tk.Label(window, text='Run inside your Windows VM. Close private apps and hide tokens before capture.\n'
             'Captures immediately, then every 30 seconds. Images are resized to at most 960 × 540.').pack()
    tk.Label(window, text='Receiver /upload URL').pack(pady=(12, 0))
    endpoint = tk.Entry(window, width=85)
    endpoint.insert(0, os.environ.get('LAB_UPLOAD_URL', 'http://127.0.0.1:5000/upload'))
    endpoint.pack()
    tk.Label(window, text='Temporary receiver token (masked)').pack()
    token = tk.Entry(window, show='*', width=60); token.pack()
    tk.Label(window, text='Authorized duration in seconds (1–300, default 240)').pack()
    duration = tk.Entry(window, width=12); duration.insert(0, '240'); duration.pack()
    consent = tk.BooleanVar(value=False)
    check = tk.Checkbutton(window, variable=consent, text='I authorize actual VM desktop screenshots to the displayed receiver for this session.')
    check.pack(pady=10)
    status = tk.Label(window, text='INACTIVE — no capture session', fg='darkred', font=('Arial', 12, 'bold')); status.pack()
    counter = tk.Label(window, text='Uploads accepted: 0'); counter.pack()
    errors = tk.Label(window, text='', fg='darkred', wraplength=680); errors.pack()
    events = queue.Queue()
    cancel = threading.Event()
    worker = None
    game = None
    deadline = 0

    def revoke_saved():
        if authorized_session is not None:
            try:
                session_store.revoke(authorized_session['id'])
            except OSError:
                errors.config(text='Could not delete saved authorization. Use --revoke before another launch.')

    def saved_valid():
        current = session_store.load()
        return current is not None and current['id'] == authorized_session['id']

    def play_game():
        nonlocal game
        if launch_game is not None and (game is None or game.poll() is not None):
            try:
                game = launch_game()
            except Exception:
                messagebox.showerror('Game launch failed', 'Mario could not start. No new capture session was started.')
                return False
        return True

    def stop():
        cancel.set()
        revoke_saved()
        status.config(text='STOPPING — no new scheduled captures', fg='darkred')
        errors.config(text='An in-flight capture/request can finish. Close this window to exit the helper.')

    def start():
        nonlocal worker, deadline
        if authorized_session is not None:
            return
        if worker and worker.is_alive():
            return
        try:
            target = validate_endpoint(endpoint.get())
            seconds = int(duration.get())
            if not 1 <= seconds <= 300:
                raise ValueError('Duration must be between 1 and 300 seconds.')
            secret = token.get().strip()
            if not secret or not secret.isascii() or any(c.isspace() for c in secret):
                raise ValueError('Enter the temporary ASCII receiver token without whitespace.')
            if not consent.get():
                raise ValueError('Check the explicit desktop-capture consent box.')
        except ValueError as error:
            messagebox.showerror('Session not started', str(error)); return
        if not messagebox.askyesno('Authorize desktop capture',
                f'Capture the primary Windows desktop for {seconds} seconds?\n\n'
                f'Receiver: {target}\n\nOther open windows may be captured. '
                'Mario closing will not stop this separate visible helper.'):
            return
        if not play_game():
            return
        deadline = time.monotonic() + seconds
        counter.config(text='Uploads accepted: 0'); errors.config(text='')
        consent.set(False)
        for field in (endpoint, token, duration, check, start_button):
            field.config(state='disabled')
        stop_button.config(state='normal')
        worker = start_authorized_worker(target, secret, seconds, True, cancel, events)

    def poll():
        while not events.empty():
            kind, value = events.get()
            if kind == 'uploaded':
                counter.config(text=f'Uploads accepted: {value}')
            elif kind == 'error':
                errors.config(text=value)
        running = worker is not None and worker.is_alive()
        if authorized_session is not None and running and not saved_valid():
            cancel.set()
        if authorized_session is not None and worker is not None and not running:
            revoke_saved()
        if running and not cancel.is_set():
            remaining = max(0, int(deadline - time.monotonic()))
            text = f'ACTIVE — desktop capture authorized — {remaining}s remaining'
            if remaining == 0:
                text = 'FINISHING — authorized duration elapsed'
            status.config(text=text, fg='darkgreen')
        elif not running:
            status.config(text='INACTIVE — session ended' if worker else 'INACTIVE — no capture session', fg='darkred')
            stop_button.config(state='disabled')
            if authorized_session is None:
                for field in (endpoint, token, duration, check, start_button):
                    field.config(state='normal')
        window.after(100, poll)

    start_button = tk.Button(window, text='START — authorize session and launch Mario' if launch_game else 'START — authorize session', command=start)
    start_button.pack(pady=(10, 4))
    stop_button = tk.Button(window, text='STOP CAPTURE', command=stop, bg='#ffaaaa', state='disabled')
    stop_button.pack()
    if launch_game is not None:
        tk.Button(window, text='Play Mario without starting capture', command=play_game).pack(pady=6)
        tk.Label(window, text='This window owns the authorized capture worker. Closing it stops capture.\n'
                 'Mario is a separate clean game process and can be closed independently.').pack()
    def close():
        cancel.set()
        revoke_saved()
        window.destroy()

    def start_saved():
        nonlocal worker, deadline
        from authorized_session import remaining
        if not saved_valid():
            errors.config(text='Saved authorization expired or was revoked. Mario will run without capture.')
            play_game()
            return
        seconds = remaining(authorized_session)
        if seconds <= 0 or not play_game():
            return
        deadline = time.monotonic() + seconds
        worker = start_authorized_worker(authorized_session['endpoint'],
            authorized_session['token'], seconds, True, cancel, events,
            valid_session=saved_valid)
        stop_button.config(state='normal')

    if authorized_session is not None:
        endpoint.delete(0, 'end'); endpoint.insert(0, authorized_session['endpoint'])
        token.insert(0, authorized_session['token'])
        from authorized_session import remaining
        duration.delete(0, 'end'); duration.insert(0, str(int(remaining(authorized_session))))
        for field in (endpoint, token, duration, check, start_button):
            field.config(state='disabled')
        expiry = time.strftime('%H:%M:%S UTC', time.gmtime(authorized_session['expires_utc']))
        errors.config(text=f'Prior authorization expires at {expiry}. Stop or Close revokes it.')
        window.after(250, start_saved)
    window.protocol('WM_DELETE_WINDOW', close)
    try:
        poll()
        window.mainloop()
    finally:
        # No capture worker survives loss of its controlling UI event loop.
        cancel.set()
        revoke_saved()


if __name__ == '__main__':
    main()
