@echo off
rem Roda os testes da logica com o compilador da Microsoft (Build Tools), para
rem maquinas sem gcc, onde "pio test -e native" nao compila.
rem Precisa da Unity baixada pelo PlatformIO: rode "pio test -e native" uma vez antes
rem (ele baixa a Unity e para por falta de g++).
setlocal
set FW=%~dp0.
set OUT=%FW%\.pio\msvc
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul
if not exist "%OUT%" mkdir "%OUT%"
pushd "%OUT%"
cl /nologo /EHsc /std:c++17 /W4 /utf-8 /D_CRT_SECURE_NO_WARNINGS /DUNITY_INCLUDE_CONFIG_H ^
  /I "%FW%\lib\logica\src" /I "%FW%\.pio\libdeps\native\Unity\src" /I "%FW%\.pio\build\native\unity_config" ^
  "%FW%\test\test_logica\test_main.cpp" "%FW%\lib\logica\src\bomba.cpp" "%FW%\lib\logica\src\controle.cpp" ^
  "%FW%\lib\logica\src\protocolos.cpp" "%FW%\.pio\libdeps\native\Unity\src\unity.c" ^
  "%FW%\.pio\build\native\unity_config\unity_config.c" /Fe:testes.exe
if errorlevel 1 (popd & exit /b 1)
.\testes.exe
set R=%errorlevel%
popd
exit /b %R%
