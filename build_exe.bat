@echo off
rem Zbirka RepairFix_UART_Analyzer.exe (Windows, Python 3.8+ z python.org)
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install pyserial pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name RepairFix_UART_Analyzer ^
  --hidden-import reference_log --hidden-import wiring_images --hidden-import hint_images ^
  deck_uart_analyzer.py
echo.
echo Gotovo: dist\RepairFix_UART_Analyzer.exe
echo Foto tochek zamera vshity v programmu (hint_images.py), papka hints NE nuzhna.
echo Chtoby pereopredelit' foto bez peresborki - polozhi papku hints ryadom s .exe.
pause
