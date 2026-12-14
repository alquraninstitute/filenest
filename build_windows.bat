@echo off
REM FileNest by MEEM ONLINE ACADEMY - local Windows build
python -m pip install --upgrade pip
pip install PySide6 PyInstaller
python tests\test_filenest.py || exit /b 1
pyinstaller --noconfirm --onefile --windowed --name "FileNest" --icon assets\icon.ico --version-file version_info.txt --add-data "assets;assets" main.py
echo Done: dist\FileNest.exe
pause
