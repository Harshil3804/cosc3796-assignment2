# COSC 3796 — Assignment 2

Mario game with an explicitly authorized Windows desktop screenshot demonstration and a separate authenticated Flask image receiver. This source submission preserves the existing working implementation. Recorded videos and captured screenshots are not included.

## Project files

| Component | Files |
| --- | --- |
| Original Mario game | `main.py`, `source/`, `source/data/`, `resources/graphics/` |
| Authorized launcher | `mario_launcher.py`, `authorized_session.py` |
| Visible screenshot demonstration | `desktop_capture_demo.py` |
| Receiver and gallery | `run_server.py`, `server/app.py`, `server/index.html` |
| Synthetic image demonstration | `synthetic_demo.py` |
| Windows executable build | `Mario.spec`, `build.cmd` |
| Packaged launch/authorization controls | `start_mario_one_click.cmd`, `authorize_mario.cmd`, `revoke_mario.cmd` |
| Dependencies | `requirements.txt`, `requirements-lock.txt` |
| Verification | `verify_build.py`, `verify_background_integration.py`, `verify_one_click.py` |
| Source integrity and provenance | `SOURCE_MANIFEST.json`, `IMPLEMENTATION_SHA256.json`, `docs/UPSTREAM_README.md` |

## Setup on Windows

Use a Windows desktop with Python 3.13 (verified for this submission), Tcl/Tk support, and Git. The original environment used Python 3.12. Open PowerShell in the repository root. A virtual environment must be created locally; do not copy one from another computer.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

`requirements-lock.txt` records the full original dependency environment; `requirements.txt` pins the direct dependencies: pygame, PyInstaller, Flask, Pillow, and waitress. Python standard-library modules supply Tkinter, networking, threading, and Windows DPAPI integration. The desktop capture and saved authorization features require Windows.

## Play Mario

Run from the repository root so the original game can find its graphics and JSON data:

```powershell
.\.venv\Scripts\python.exe main.py
```

Or explicitly use the launcher in game-only mode:

```powershell
.\.venv\Scripts\python.exe mario_launcher.py --play-only
```

Arrow keys move; **A** jumps; **S** runs/fires. The normal launcher starts only the game when no valid saved authorization exists. `--play-only` bypasses capture even when a saved session exists.

## Run the receiver

In a separate PowerShell window, from the repository root:

```powershell
.\.venv\Scripts\python.exe run_server.py
```

The receiver defaults to `http://127.0.0.1:5000/` and uses waitress to serve Flask. It generates and prints a temporary token if `LAB_UPLOAD_TOKEN` is unset. In the browser, use username `lab` and that temporary token as the password; enter the token in the gallery to load images. Keep that token local. Stop the server with **Ctrl+C**.

The receiver exposes `/health`, authenticated `POST /upload`, `/images`, `/images/<name>`, and the gallery at `/`. Uploads use a Bearer token, accept PNG/JPEG input, and store normalized PNGs in the automatically created `server/uploads/` directory. Limits are 2 MiB per request/image, 20 images, and 20 MiB total stored images.

The unchanged server launcher permits loopback and one fixed private VM address from the original lab. Use the loopback workflow above on a single computer. Setting `LAB_BIND` to an arbitrary LAN address will be rejected. No tunnel is started automatically. `LAB_UPLOAD_URL` can configure the desktop helper's receiver URL, subject to its endpoint validation.

## Run an explicitly authorized demonstration

Start the receiver first. Then run:

```powershell
.\.venv\Scripts\python.exe mario_launcher.py --demo
```

The visible controller asks for the `/upload` URL, temporary receiver token, a duration of 1–300 seconds, and explicit consent. Select **START** and confirm to launch Mario and begin capture. The helper captures the primary Windows desktop immediately and every 30 seconds, resizing images to at most 960 × 540. The controller remains visible. Only use a desktop you are authorized to capture.

**STOP CAPTURE** or closing the controller stops further scheduled captures. A request already in flight can finish within its timeout. Closing Mario alone does not stop the separate controller.

For the existing saved-session workflow:

```powershell
.\.venv\Scripts\python.exe mario_launcher.py --authorize
.\.venv\Scripts\python.exe mario_launcher.py
.\.venv\Scripts\python.exe mario_launcher.py --revoke
```

Authorization starts a fixed deadline immediately, up to 300 seconds; subsequent launches do not extend it. A valid saved session opens the visible capture controller on launch. Missing, expired, revoked, or invalid authorization falls back to the game. A controller lease prevents duplicate workers. Authorization is encrypted for the current Windows user with DPAPI under `%LOCALAPPDATA%\COSC3796\MarioAuthorized\session.dpapi`; it is not a transferable project file.

For a demonstration using generated images rather than desktop screenshots:

```powershell
.\.venv\Scripts\python.exe synthetic_demo.py
```

Enter the temporary receiver token and explicitly authorize the synthetic delivery in its window.

## Build and run the executable

```powershell
.\build.cmd
.\dist\MarioOneClick\MarioOneClick.exe --play-only
```

The equivalent build command is:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean Mario.spec
```

The output is `dist/MarioOneClick/MarioOneClick.exe`. Transfer the entire `dist/MarioOneClick/` folder, including `_internal`, when testing elsewhere. This is a directory build, not a standalone single executable. The specification includes game resources, JSON data, authorization, capture UI, Pillow, and Tkinter; the receiver runs separately and is excluded from the game bundle. Executables are built locally and are not committed.

After building, `authorize_mario.cmd`, `start_mario_one_click.cmd`, and `revoke_mario.cmd` operate the packaged launcher. For the per-launch consent UI, run:

```powershell
.\dist\MarioOneClick\MarioOneClick.exe --demo
```

The original `start_mario_demo.cmd` referred to an older, separately generated `MarioAuthorized` build and is intentionally omitted from this submission.

## Verify the build

After building, run these existing verification scripts:

```powershell
.\.venv\Scripts\python.exe verify_build.py
.\.venv\Scripts\python.exe verify_background_integration.py
.\.venv\Scripts\python.exe verify_one_click.py
```

The first checks upstream hashes, packaged code, and resources. The other two use synthetic image input, temporary local receiver storage, headless game launches, and temporary authorization to check launch modes, consent requirements, expiration, revocation, and uploads. They explicitly prohibit real desktop screenshots during automated verification. They require Windows and the built executable.

All three verification scripts and `pip check` passed for this submission on Windows with Python 3.13.14. See [verification details](docs/VERIFICATION.md).

`IMPLEMENTATION_SHA256.json` records hashes of the implementation files copied into this submission. The upstream manifest relocates only the original README path and omits the non-runtime demo screenshots.

## Repository hygiene

The repository contains source, runtime game assets, dependencies, and build configuration. `.gitignore` excludes virtual environments, caches, executables, `build/`, `dist/`, captured uploads, local authorization, credentials, logs, archives, and recorded video. The upstream sample gameplay screenshots in `resources/demo/` are omitted because they are not needed to run the game.

The receiver creates `server/uploads/` on startup; keep it untracked. To review and remove generated test images after stopping the server, run `cleanup_test_images.py`; it requires an explicit deletion confirmation. Never commit local tokens, authorization state, or recordings.

## Attribution

The game is based on [marblexu/PythonSuperMario](https://github.com/marblexu/PythonSuperMario), upstream commit `f34087e4cc47f6cc70b46ced758b1070e64c4dc2`, itself based on [justinmeister/Mario-Level-1](https://github.com/justinmeister/Mario-Level-1). See `docs/UPSTREAM_README.md` and `SOURCE_MANIFEST.json`. Original author credits are retained. This submission does not assert ownership of the upstream game or its assets, and no new license is assigned to them.
