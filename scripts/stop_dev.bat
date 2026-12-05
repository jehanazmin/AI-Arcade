@echo off
rem Developer build: stops the windows that start_dev.bat opened, and the Docker helpers.
cd /d "%~dp0.."
for %%t in ("mystery :8301" "kitchen :8302" "quiz :8303" "gateway :8300" "page :3100" "caddy :443") do (
  taskkill /fi "WINDOWTITLE eq %%~t*" /t /f >nul 2>&1
)
docker compose -f docker-compose.dev.yml --env-file .env stop
echo Stopped. Your data stays in Docker; scripts\start_dev.bat starts everything again.
