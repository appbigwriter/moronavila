@echo off
rem Roda os testes da logica pura com o compilador da Microsoft (MSVC), para
rem maquinas Windows sem gcc no PATH, onde "pio test -e native" nao compila.
rem Usa a Unity que o PlatformIO baixa em .pio\libdeps\native\Unity (rode
rem "pio test -e native" uma vez antes, mesmo que falte o gcc).
rem Uso (dentro de firmware\):  scripts\testes_msvc.cmd
setlocal
set VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat
if not exist "%VCVARS%" (
  echo vcvars64.bat nao encontrado: instale o Visual Studio Build Tools ou um gcc.
  exit /b 2
)
call "%VCVARS%" >nul
set UNITY=.pio\libdeps\native\Unity\src
if not exist "%UNITY%\unity.c" (
  echo Unity nao encontrada em %UNITY%: rode "pio test -e native" uma vez.
  exit /b 2
)
if not exist .pio\msvc mkdir .pio\msvc
cl /nologo /W4 /WX /EHsc /std:c++17 /D_CRT_SECURE_NO_WARNINGS ^
  /I lib\NobreakLogica\src /I %UNITY% ^
  test\test_logica\test_main.cpp lib\NobreakLogica\src\nobreak_logica.cpp %UNITY%\unity.c ^
  /Fo.pio\msvc\ /Fe.pio\msvc\testes.exe
if errorlevel 1 exit /b 1
.pio\msvc\testes.exe
