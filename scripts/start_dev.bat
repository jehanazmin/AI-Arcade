@echo off
rem Developer build: starts the helpers in Docker, then the three games, the gateway and the page,
rem each in its own window. Run it from the project folder:  scripts\start_dev.bat
rem Uses .venvs\<service> made by scripts\setup_dev.py; without them, the conda environments arcade-<service>.
rem Stop everything with scripts\stop_dev.bat (or close the windows one by one).

cd /d "%~dp0.."
set ROOT=%cd%

netstat -ano | findstr "127.0.0.1:15433" | findstr LISTENING >nul
if errorlevel 1 (
  echo Starting Postgres, Redis and Mailpit in Docker...
  docker compose -f docker-compose.dev.yml --env-file .env up -d --wait
) else (
  echo Postgres is already running on port 15433.
)

call :service mystery 8301
call :service kitchen 8302
call :service quiz 8303
call :service gateway 8300
start "page :3100" cmd /k "cd /d %ROOT%\web && set NUXT_TRUST_PROXY=true&& npm run dev"

set CADDY_STARTED=no
where caddy >nul 2>nul
if %errorlevel%==0 (
  start "caddy :443" cmd /k "cd /d %ROOT% && caddy run"
  set CADDY_STARTED=yes
) else (
  echo Caddy is not on PATH, so the HTTPS front door was not started. See SECURITY.md.
)

echo Windows are starting: mystery 8301, kitchen 8302, quiz 8303, gateway 8300, page 3100.
if "%CADDY_STARTED%"=="yes" echo Caddy is starting on port 443.
echo Wait until each service says "Application startup complete", then open:
echo   http://localhost:3100          the arcade
echo   http://localhost:8025          Mailpit, for password reset emails
if "%CADDY_STARTED%"=="yes" echo   https://arcade.localhost       HTTPS through Caddy
goto :eof

:service
if exist "%ROOT%\.venvs\%1\Scripts\python.exe" (
  start "%1 :%2" cmd /k "cd /d %ROOT%\%1 && set PYTHONPATH=%ROOT%\shared&& "%ROOT%\.venvs\%1\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port %2"
) else (
  start "%1 :%2" cmd /k "call conda activate arcade-%1 && cd /d %ROOT%\%1 && set PYTHONPATH=%ROOT%\shared&& python -m uvicorn main:app --host 127.0.0.1 --port %2"
)
goto :eof
