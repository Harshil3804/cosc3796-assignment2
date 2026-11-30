"""Visible consent-based synthetic image uploader. No screen access."""
import io
import os
import queue
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import messagebox
from PIL import Image, ImageDraw


def synthetic_png():
    image = Image.new('RGB', (480, 240), '#17334a')
    ImageDraw.Draw(image).text((30, 90), 'AUTHORIZED SYNTHETIC TEST\n' + time.strftime('%H:%M:%S'), fill='white')
    output = io.BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def upload(token):
    destination = os.environ.get('LAB_UPLOAD_URL', 'http://127.0.0.1:5000/upload')
    if destination not in ('http://127.0.0.1:5000/upload', 'http://192.168.181.129:5000/upload'):
        raise ValueError('Use the local or documented private guest receiver URL.')
    boundary = 'COSC3796SyntheticBoundary'
    body = ('--' + boundary + '\r\nContent-Disposition: form-data; name="image"; filename="synthetic.png"\r\nContent-Type: image/png\r\n\r\n').encode() + synthetic_png() + ('\r\n--' + boundary + '--\r\n').encode()
    request = urllib.request.Request(destination, data=body, headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'multipart/form-data; boundary=' + boundary})
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status


def main():
    window = tk.Tk()
    window.title('COSC 3796 — visible synthetic image demonstration')
    window.geometry('570x390')
    stop = threading.Event()
    events = queue.Queue()
    worker = None
    tk.Label(window, text='Synthetic images only — local Flask receiver', font=('Arial', 14)).pack(pady=12)
    tk.Label(window, text='Temporary server token').pack()
    token = tk.Entry(window, show='*', width=55); token.pack()
    tk.Label(window, text='Interval seconds (1–300)').pack()
    interval = tk.Entry(window); interval.insert(0, '30'); interval.pack()
    tk.Label(window, text='Fixed duration seconds (1–300)').pack()
    duration = tk.Entry(window); duration.insert(0, '90'); duration.pack()
    consent = tk.BooleanVar(value=False)
    tk.Label(window, text=os.environ.get('LAB_UPLOAD_URL', 'http://127.0.0.1:5000/upload')).pack()
    tk.Checkbutton(window, text='I authorize sending synthetic images to the displayed receiver.', variable=consent).pack(pady=8)
    status = tk.Label(window, text='STOPPED', fg='darkred'); status.pack()

    def run(secret, seconds, limit):
        deadline = time.monotonic() + limit
        while not stop.is_set() and time.monotonic() < deadline:
            try:
                events.put('ACTIVE — uploaded synthetic PNG, HTTP ' + str(upload(secret)))
            except Exception as error:
                events.put('Upload error: ' + str(error)); break
            stop.wait(min(seconds, max(0, deadline - time.monotonic())))
        events.put('STOPPED')

    def start():
        nonlocal worker
        if worker and worker.is_alive():
            return
        try:
            seconds, limit = float(interval.get()), float(duration.get())
            if not (1 <= seconds <= 300 and 1 <= limit <= 300):
                raise ValueError()
        except ValueError:
            messagebox.showerror('Invalid timing', 'Enter timing values between 1 and 300.'); return
        if not consent.get() or not token.get():
            messagebox.showerror('Consent required', 'Enter the token and check consent.'); return
        stop.clear()
        status.config(text='ACTIVE — synthetic image generation', fg='darkgreen')
        worker = threading.Thread(target=run, args=(token.get(), seconds, limit), daemon=True)
        worker.start()

    def halt():
        stop.set()
        status.config(text='STOPPED — in-flight request may finish within 5 seconds', fg='darkred')

    def poll():
        while not events.empty():
            text = events.get()
            if not stop.is_set():
                status.config(text=text)
        window.after(100, poll)

    tk.Button(window, text='Start authorized demo', command=start).pack(side='left', padx=40)
    tk.Button(window, text='STOP', command=halt, bg='#ffaaaa').pack(side='right', padx=40)
    window.protocol('WM_DELETE_WINDOW', lambda: (stop.set(), window.destroy()))
    poll(); window.mainloop()


if __name__ == '__main__':
    main()
