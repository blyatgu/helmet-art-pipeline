@echo off
REM REFERENCE ONLY - original production wrapper, redacted and parameterised for publication.
REM It expects a private MOSS-Image environment and is not exercised by tests or CI.
chcp 65001 >nul
setlocal
if not defined MOSS_IMAGE_PYTHON (
  echo MOSS_IMAGE_PYTHON is not set. Point it at the private MOSS-Image virtualenv python.exe.
  exit /b 1
)
if not defined MOSS_IMAGE_REPO (
  echo MOSS_IMAGE_REPO is not set. Point it at the private MOSS-Image repository root.
  exit /b 1
)
set "PYTHONPATH=%MOSS_IMAGE_REPO%"
"%MOSS_IMAGE_PYTHON%" "%~dp0生成_legacy_design_01头盔版画.py" %*
if errorlevel 1 (
  echo 本地生图运行失败，请检查上方错误信息。
  pause
  exit /b 1
)
echo 本地版画生成完成。
