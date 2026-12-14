# FileNest — Build Guide
### FileNest by MEEM ONLINE ACADEMY

Requirements: Windows 10/11 64-bit, Python 3.12, PySide6, PyInstaller.

## Local build
```
build_windows.bat
```
Produces `dist\FileNest.exe` (single file, icon + version metadata:
Company MEEM ONLINE ACADEMY, Product FileNest).

## GitHub Actions build
Push to `main` in `alquraninstitute/filenest`. The workflow runs the test
suite, builds the single-file EXE and the portable folder, packages
`FileNest_Complete_Package.zip`, uploads artifacts and creates Release v1.0.0.

## Tests
```
python tests/test_filenest.py
```

© 2026 MEEM ONLINE ACADEMY. All Rights Reserved.
