"""Short-lived, current-Windows-user DPAPI authorization and visible setup."""
import ctypes
import json
import math
import os
import secrets
import tempfile
import time
from pathlib import Path


def protect(data, *, decrypt=False):
    if os.name != 'nt':
        raise RuntimeError('Windows DPAPI is required for saved authorization.')

    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.POINTER(ctypes.c_ubyte))]

    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data)
    incoming = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = Blob()
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    function.restype = ctypes.c_int
    # Current-user scope, no machine-wide flag, and no DPAPI prompt.
    if not function(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise OSError('Windows could not protect or read the authorization.')
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        kernel.LocalFree(outgoing.data)


def remaining(session):
    fields = ('issued_utc', 'expires_utc', 'issued_tick', 'expires_tick')
    if not all(isinstance(session.get(key), (int, float)) and math.isfinite(session[key]) for key in fields):
        return 0
    wall, tick = time.time(), time.monotonic()
    lifetime = session['expires_utc'] - session['issued_utc']
    tick_lifetime = session['expires_tick'] - session['issued_tick']
    if not (0 < lifetime <= 300 and 0 < tick_lifetime <= 300):
        return 0
    if wall < session['issued_utc'] or tick < session['issued_tick']:
        return 0
    return max(0, min(session['expires_utc'] - wall, session['expires_tick'] - tick))


class SessionStore:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else Path(os.environ['LOCALAPPDATA']) / 'COSC3796' / 'MarioAuthorized'
        self.path = self.directory / 'session.dpapi'

    def save(self, endpoint, token, duration, *, authorized=False):
        from desktop_capture_demo import validate_endpoint
        if not authorized:
            raise ValueError('Explicit setup authorization is required.')
        if not isinstance(duration, int) or not 1 <= duration <= 300:
            raise ValueError('Choose 1–300 seconds.')
        if not token or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError('Enter a temporary ASCII token without whitespace.')
        wall, tick = time.time(), time.monotonic()
        session = {'version': 1, 'id': secrets.token_hex(16),
                   'endpoint': validate_endpoint(endpoint), 'token': token,
                   'issued_utc': wall, 'expires_utc': wall + duration,
                   'issued_tick': tick, 'expires_tick': tick + duration}
        encrypted = protect(json.dumps(session).encode('utf-8'))
        self.directory.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix='pending-', delete=False) as pending:
                name = pending.name
                pending.write(encrypted)
            os.replace(name, self.path)
        finally:
            if name is not None:
                Path(name).unlink(missing_ok=True)
        return session

    def _read(self):
        with self.path.open('rb') as stream:
            encrypted = stream.read(32769)
        if len(encrypted) > 32768:
            raise ValueError('Invalid session file.')
        return json.loads(protect(encrypted, decrypt=True))

    def load(self):
        from desktop_capture_demo import validate_endpoint
        try:
            session = self._read()
            if session.get('version') != 1 or not isinstance(session.get('id'), str) or len(session['id']) != 32:
                return None
            validate_endpoint(session['endpoint'])
            token = session['token']
            if not isinstance(token, str) or not token or not token.isascii() or any(c.isspace() for c in token):
                return None
            if remaining(session) <= 0:
                self.revoke(session['id'])
                return None
            return session
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            # Missing, corrupt, wrong-user, unsupported or expired state fails closed.
            return None

    def revoke(self, expected_id=None):
        if expected_id is not None:
            try:
                if self._read().get('id') != expected_id:
                    return False
            except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
                return False
        self.path.unlink(missing_ok=True)
        return True


class SessionLease:
    """One visible capture controller per session on the Windows desktop."""
    def __init__(self, session_id):
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        self.kernel.CreateMutexW.restype = ctypes.c_void_p
        self.kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel.ReleaseMutex.argtypes = [ctypes.c_void_p]
        ctypes.set_last_error(0)
        self.handle = self.kernel.CreateMutexW(None, True, 'Local\\COSC3796-Mario-' + session_id)
        if not self.handle:
            raise OSError('Could not create capture controller lease.')
        self.acquired = ctypes.get_last_error() != 183

    def close(self):
        if self.handle:
            if self.acquired:
                self.kernel.ReleaseMutex(self.handle)
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def authorize_session(store=None):
    import tkinter as tk
    from tkinter import messagebox
    store = store or SessionStore()
    window = tk.Tk()
    window.title('ONE-TIME AUTHORIZATION — VM DESKTOP CAPTURE')
    window.geometry('730x400')
    tk.Label(window, text='Authorize one fixed, short desktop-capture session', font=('Arial', 14, 'bold')).pack(pady=12)
    tk.Label(window, text='Run inside the Windows VM. Later Mario launches may capture the actual VM desktop\n'
             'without another prompt, only until this fixed session expires. A visible Stop window will open.').pack()
    tk.Label(window, text='Receiver /upload URL').pack()
    endpoint = tk.Entry(window, width=85)
    endpoint.insert(0, os.environ.get('LAB_UPLOAD_URL', 'http://127.0.0.1:5000/upload')); endpoint.pack()
    tk.Label(window, text='Temporary receiver token — protected with current-user Windows DPAPI').pack()
    token = tk.Entry(window, show='*', width=60); token.pack()
    tk.Label(window, text='Seconds from authorization now (1–300, default 240)').pack()
    duration = tk.Entry(window, width=12); duration.insert(0, '240'); duration.pack()
    consent = tk.BooleanVar(value=False)
    tk.Checkbutton(window, variable=consent, text='I authorize automatic desktop capture on my Mario launches within this fixed session.').pack(pady=10)

    def save():
        if not consent.get():
            messagebox.showerror('Authorization required', 'Check the explicit authorization box.'); return
        try:
            seconds = int(duration.get())
            if not 1 <= seconds <= 300:
                raise ValueError('Choose 1–300 seconds.')
        except ValueError as error:
            messagebox.showerror('Invalid duration', str(error)); return
        if not messagebox.askyesno('Authorize upcoming launches',
                f'Authorize actual VM desktop captures to {endpoint.get()} for the next {seconds} seconds?\n'
                'This replaces any previous session. Stop, Close or --revoke cancels it.'):
            return
        try:
            session = store.save(endpoint.get(), token.get().strip(), seconds, authorized=True)
        except Exception:
            messagebox.showerror('Not saved', 'Authorization could not be validated or protected. No capture enabled.'); return
        expiry = time.strftime('%H:%M:%S UTC', time.gmtime(session['expires_utc']))
        messagebox.showinfo('Authorized session saved', f'Expires at {expiry}.\nLaunch Mario normally now. No capture occurred during setup.')
        window.destroy()

    tk.Button(window, text='AUTHORIZE UPCOMING MARIO LAUNCHES', command=save).pack()
    tk.Button(window, text='REVOKE SAVED SESSION', command=lambda: (store.revoke(), messagebox.showinfo('Revoked', 'Saved authorization revoked.'))).pack(pady=8)
    window.mainloop()
