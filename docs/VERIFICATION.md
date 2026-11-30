# Submission verification

Verified on Windows with Python 3.13.14 using the supplied pinned dependency lock file.

- All 54 copied implementation, dependency, build, and runtime files matched the working project's SHA-256 hashes. No working-project files were edited.
- All Python source files parsed successfully.
- Installing `requirements-lock.txt` in a fresh virtual environment succeeded, and `python -m pip check` reported no broken requirements.
- The unchanged `Mario.spec` built `dist/MarioOneClick/MarioOneClick.exe` successfully with PyInstaller 6.22.3.
- `verify_build.py` passed: 37 upstream file hashes, packaged launcher, screenshot helper, saved-session module, 18 original Python modules, and 17 packaged resource/data files.
- `verify_background_integration.py` passed: normal game launch, explicit demo dispatch, authorization and duration checks, headless packaged game, synthetic uploads, Stop, and expiry.
- `verify_one_click.py` passed: temporary DPAPI protection, clock rollback, expiry, saved-session dispatch, duplicate-controller lease, revoke/corrupt-state fallback, and synthetic delivery after game exit.
- Automated checks prohibited actual desktop capture and used temporary synthetic receiver storage and temporary authorization. No real desktop screenshots were taken by verification.
- Included PNG assets were visually checked as game graphics. Their metadata contained image/color information, with no personal text or location metadata found.
- The submission excludes recordings, captured uploads, upstream demo screenshots, virtual environments, generated executables, build products, caches, credentials, and authorization state.

The copied implementation remains unchanged, including the original receiver's fixed private VM bind allowlist. The README uses loopback for the reproducible local workflow. Verification establishes the build and tested behavior; it does not assert compliance with an assignment rubric that was not supplied.
