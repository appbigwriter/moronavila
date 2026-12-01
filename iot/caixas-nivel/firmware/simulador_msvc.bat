@echo off
rem Compila o simulador da logica das bombas com o MSVC (mesma lib/logica do firmware).
rem Uso: simulador_msvc.bat            (compila e deixa .pio\msvc\simulador.exe)
rem      simulador_msvc.bat cenario    (compila e roda simulador\cenarios\CENARIO.txt)
setlocal
set FW=%~dp0.
set OUT=%FW%\.pio\msvc
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul
if not exist "%OUT%" mkdir "%OUT%"
pushd "%OUT%"
cl /nologo /EHsc /std:c++17 /W4 /utf-8 /D_CRT_SECURE_NO_WARNINGS /I "%FW%\lib\logica\src" ^
  "%FW%\simulador\simulador.cpp" "%FW%\lib\logica\src\bomba.cpp" "%FW%\lib\logica\src\controle.cpp" ^
  /Fe:simulador.exe
if errorlevel 1 (popd & echo Falha ao compilar o simulador. & exit /b 1)
if "%~1"=="" (popd & echo Pronto: %OUT%\simulador.exe & exit /b 0)
.\simulador.exe "%FW%\simulador\cenarios\%~1.txt"
set R=%errorlevel%
popd
exit /b %R%
