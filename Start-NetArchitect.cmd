@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo Starting NetArchitect AI Community on this computer...
docker compose up -d --build --wait
if errorlevel 1 goto problem
docker compose exec -T planner python -m enterprise.doctor --web
if errorlevel 1 goto problem
echo Open http://127.0.0.1:8060/ in your browser.
echo To stop it later, run docker compose down in this directory.
popd
pause
exit /b 0

:problem
echo Check that Docker Desktop is running with Linux containers and that port 8060 is available.
echo See README.md for installation and recovery instructions.
popd
pause
exit /b 1
