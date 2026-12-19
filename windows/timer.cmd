@echo off
setlocal
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
cd /d "%~dp0out\native-score"
cl /nologo /O2 /MT /LD ..\..\timer.c /Fe:timer.dll
