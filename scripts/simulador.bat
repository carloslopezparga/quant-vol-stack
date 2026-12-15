@echo off
rem Doble clic: crea el entorno (la primera vez), instala y arranca el simulador con el panel.
setlocal
rem Vive en scripts\: trabaja desde la raiz del repo (requirements.txt, .venv, volstack).
cd /d "%~dp0.."

set "PY=python"
where py >nul 2>nul
if %errorlevel%==0 set "PY=py -3"

if not exist ".venv\Scripts\python.exe" (
  echo Creando el entorno de Python...
  %PY% -m venv .venv
  if errorlevel 1 goto nopython
)

echo Instalando dependencias...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto pipfail

echo Arrancando el simulador. Deja esta ventana abierta; para pararlo, cierrala o pulsa Ctrl+C.
rem Mercados, filtros y tamaños por defecto: ver "python -m volstack paper --help" y reports\edge_study.md
".venv\Scripts\python.exe" -m volstack paper --max-trade-pct 1 --max-market-pct 3 --open %*
pause
exit /b 0

:nopython
echo No encuentro Python. Instala Python 3.11 o superior desde https://www.python.org/downloads/
echo y marca "Add python.exe to PATH" durante la instalacion.
pause
exit /b 1

:pipfail
echo Ha fallado la instalacion de dependencias. Revisa tu conexion a internet.
pause
exit /b 1
