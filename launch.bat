@echo off
rem Radish DICOM Viewer Launcher
rem Virtual environment resolution (first match wins): .venv, venv, env, virtualenv.
rem If none exist, create/setup targets .venv.
rem Keep this candidate list in sync with launch.command (enforced by check_repo_harness.py).
rem
rem Avoid EnableDelayedExpansion so checkout paths containing "!" are not corrupted.

setlocal
set "ROOT=%~dp0"
call :RESOLVE_VENV
rem CI hook: DICOMVIEWER_LAUNCHER_SELFTEST=system or venv runs one Python gate and exits.
rem Unset in normal use, so the menu below is unchanged.
if defined DICOMVIEWER_LAUNCHER_SELFTEST goto :SELFTEST

:MENU
cls
echo ===============================
echo   Radish DICOM Viewer Launcher
echo ===============================
echo.

if exist "%VENV_PY%" if not exist "%VENV_PY%\" goto :MENU_FOUND
goto :MENU_MISSING

:MENU_FOUND
echo Virtual environment: FOUND
echo   %VENV%
echo.
echo   1  Run Radish DICOM Viewer
echo   2  Reinstall / update requirements
echo   3  Delete virtual environment
echo   4  Build documentation and open in browser
echo   5  Exit
echo.
set "CHOICE="
set /p "CHOICE=Choose [1-5]: "
if "%CHOICE%"=="1" goto :RUN
if "%CHOICE%"=="2" goto :REINSTALL
if "%CHOICE%"=="3" goto :DELETE
if "%CHOICE%"=="4" goto :BUILD_DOCS
if "%CHOICE%"=="5" goto :END
goto :MENU

:MENU_MISSING
echo Virtual environment: NOT FOUND
echo.
echo What is a venv? A separate folder of Python packages used only by this app.
echo It avoids mixing versions with other Python programs on your PC and makes
echo updates or cleanup simpler. Using one is recommended, not required.
echo You can run with system Python instead ^(option 2 below^) if you prefer.
echo.
echo   1  Create venv, install requirements, then run
echo   2  Run using system Python ^(no venv^)
echo   3  Exit
echo.
set "CHOICE="
set /p "CHOICE=Choose [1-3]: "
if "%CHOICE%"=="1" goto :SETUP
if "%CHOICE%"=="2" goto :RUN_SYS
if "%CHOICE%"=="3" goto :END
goto :MENU

:SETUP
echo.
call :CHECK_SYSTEM_PYTHON
if errorlevel 1 goto :END
echo Creating virtual environment...
python -m venv "%VENV%"
if errorlevel 1 (
    echo ERROR: Failed to create virtual environment.
    echo Make sure Python is installed and on your PATH.
    pause
    goto :END
)
if exist "%VENV_PY%" if not exist "%VENV_PY%\" goto :SETUP_PY_OK
    echo ERROR: Virtual environment was created but python.exe is missing:
    echo   %VENV_PY%
    pause
    goto :END
:SETUP_PY_OK
call :INSTALL_REQUIREMENTS
if errorlevel 1 goto :END
goto :RUN_ACTIVATED

:REINSTALL
if exist "%VENV_PY%" if not exist "%VENV_PY%\" goto :REINSTALL_PY_OK
    echo ERROR: Virtual environment python not found:
    echo   %VENV_PY%
    pause
    goto :END
:REINSTALL_PY_OK
call :INSTALL_REQUIREMENTS
if errorlevel 1 goto :END
goto :RUN_ACTIVATED

:INSTALL_REQUIREMENTS
call :CHECK_VENV_PYTHON
if errorlevel 1 exit /b 1
echo.
echo Installing requirements into:
echo   %VENV_PY%
echo This can take several minutes. Do not close this window.
rem Always use the venv interpreter explicitly. Relying on "activate" + bare
rem "pip"/"python" is fragile on Windows when pyenv or multiple Pythons are on PATH.
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo ERROR: Failed to upgrade pip inside the virtual environment.
    pause
    exit /b 1
)
"%VENV_PY%" -m pip install --require-hashes -r "%ROOT%requirements.txt"
if errorlevel 1 (
    echo ERROR: Failed to install requirements into the virtual environment.
    echo The venv folder may exist but be incomplete. Choose option 2
    echo ^(Reinstall / update requirements^) after fixing the error, or delete
    echo the venv and create it again.
    pause
    exit /b 1
)
rem Canary imports: enough of the app stack that a half-finished pip install still fails.
"%VENV_PY%" -c "import pydicom, PySide6, numpy, PIL"
if errorlevel 1 (
    echo ERROR: Requirements appeared to install, but required packages are still missing.
    echo Try option 2 ^(Reinstall / update requirements^) or delete and recreate the venv.
    pause
    exit /b 1
)
echo Requirements installed successfully.
exit /b 0

:CHECK_SYSTEM_PYTHON
rem The hashed requirements*.txt locks are compiled for Python 3.12 or newer.
where python 1>nul 2>nul
if errorlevel 1 (
    echo ERROR: Python was not found on PATH. Install Python 3.12 or newer and make sure it is on your PATH.
    if not defined DICOMVIEWER_LAUNCHER_SELFTEST pause
    exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 1>nul 2>nul
if errorlevel 1 (
    echo ERROR: Radish DICOM Viewer needs Python 3.12 or newer.
    echo Found:
    python --version
    echo Install Python 3.12 or newer, then run this launcher again.
    if not defined DICOMVIEWER_LAUNCHER_SELFTEST pause
    exit /b 1
)
exit /b 0

:CHECK_VENV_PYTHON
rem The hashed requirements*.txt locks are compiled for Python 3.12 or newer.
"%VENV_PY%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 1>nul 2>nul
if errorlevel 1 (
    echo ERROR: Radish DICOM Viewer needs Python 3.12 or newer.
    echo This virtual environment uses:
    "%VENV_PY%" --version
    echo Install Python 3.12 or newer. Then choose option 3 ^(Delete virtual environment^)
    echo and create the venv again.
    if not defined DICOMVIEWER_LAUNCHER_SELFTEST pause
    exit /b 1
)
exit /b 0

:RUN
if exist "%VENV_PY%" if not exist "%VENV_PY%\" goto :RUN_PY_OK
    echo ERROR: Virtual environment python not found:
    echo   %VENV_PY%
    pause
    goto :END
:RUN_PY_OK
call :CHECK_VENV_PYTHON
if errorlevel 1 goto :END
rem Recover from a half-created venv (folder exists, packages never installed).
"%VENV_PY%" -c "import pydicom, PySide6, numpy, PIL" 1>nul 2>nul
if errorlevel 1 (
    echo.
    echo Virtual environment is incomplete ^(required packages missing^).
    echo Installing requirements before starting...
    call :INSTALL_REQUIREMENTS
    if errorlevel 1 goto :END
)
goto :RUN_ACTIVATED

:RUN_ACTIVATED
echo.
echo Starting Radish DICOM Viewer...
"%VENV_PY%" "%ROOT%run.py"
if errorlevel 1 (
    echo.
    echo Radish DICOM Viewer exited with an error.
    pause
)
goto :END

:RUN_SYS
call :CHECK_SYSTEM_PYTHON
if errorlevel 1 goto :END
echo.
echo Starting Radish DICOM Viewer (system Python)...
python "%ROOT%run.py"
if errorlevel 1 (
    echo.
    echo Radish DICOM Viewer exited with an error.
    echo If you see ModuleNotFoundError, install requirements for this Python
    echo ^(Python 3.12 or newer is required^):
    echo   python -m pip install --require-hashes -r "%ROOT%requirements.txt"
    pause
)
goto :END

:DELETE
echo.
set "CONFIRM="
set /p "CONFIRM=Delete the virtual environment? This cannot be undone. (y/n): "
if /i not "%CONFIRM%"=="y" goto :MENU
echo Deleting virtual environment...
echo   %VENV%
rmdir /s /q "%VENV%"
if exist "%VENV%" (
    echo ERROR: Could not delete the virtual environment ^(files may be in use^).
    echo Close the app and any terminals using that Python, then try again.
    echo   %VENV%
    pause
    goto :MENU
)
echo Virtual environment deleted.
call :RESOLVE_VENV
pause
goto :MENU

:BUILD_DOCS
if exist "%VENV_PY%" if not exist "%VENV_PY%\" goto :BUILD_DOCS_PY_OK
    echo ERROR: Virtual environment python not found:
    echo   %VENV_PY%
    pause
    goto :MENU
:BUILD_DOCS_PY_OK
call :CHECK_VENV_PYTHON
if errorlevel 1 goto :MENU
echo.
echo Installing documentation builder (zensical)...
rem Hashed lock: pip verifies every artifact, including transitive dependencies.
"%VENV_PY%" -m pip install -q --require-hashes -r "%ROOT%requirements-docs.txt"
if errorlevel 1 (
    echo ERROR: Failed to install the documentation builder into the virtual environment.
    pause
    goto :MENU
)
echo.
echo Building documentation...
"%VENV_PY%" "%ROOT%scripts\build_offline_docs.py"
if errorlevel 1 (
    echo ERROR: Documentation build failed. The browser was not opened.
    pause
    goto :MENU
)
start "" "%ROOT%site\index.html"
if errorlevel 1 (
    echo ERROR: Documentation was built, but the browser could not be opened.
    echo Open this file manually:
    echo   %ROOT%site\index.html
    pause
    goto :MENU
)
echo Documentation built and opened in the browser.
pause
goto :MENU

:RESOLVE_VENV
rem First existing among .venv, venv, env, virtualenv; otherwise create target .venv.
rem Require python.exe as a file (exist alone is true for a same-named directory).
set "VENV="
if exist "%ROOT%.venv\Scripts\python.exe" if not exist "%ROOT%.venv\Scripts\python.exe\" set "VENV=%ROOT%.venv"
if not defined VENV if exist "%ROOT%venv\Scripts\python.exe" if not exist "%ROOT%venv\Scripts\python.exe\" set "VENV=%ROOT%venv"
if not defined VENV if exist "%ROOT%env\Scripts\python.exe" if not exist "%ROOT%env\Scripts\python.exe\" set "VENV=%ROOT%env"
if not defined VENV if exist "%ROOT%virtualenv\Scripts\python.exe" if not exist "%ROOT%virtualenv\Scripts\python.exe\" set "VENV=%ROOT%virtualenv"
if not defined VENV set "VENV=%ROOT%.venv"
set "VENV_PY=%VENV%\Scripts\python.exe"
exit /b 0

:SELFTEST
if /i "%DICOMVIEWER_LAUNCHER_SELFTEST%"=="system" goto :SELFTEST_SYSTEM
if /i "%DICOMVIEWER_LAUNCHER_SELFTEST%"=="venv" goto :SELFTEST_VENV
echo ERROR: DICOMVIEWER_LAUNCHER_SELFTEST must be system or venv.
exit /b 2
:SELFTEST_SYSTEM
call :CHECK_SYSTEM_PYTHON
exit /b %errorlevel%
:SELFTEST_VENV
call :CHECK_VENV_PYTHON
exit /b %errorlevel%

:END
endlocal
