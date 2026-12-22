@echo off
title Dashboard - Spread de Infra
color 0A

echo ============================================
echo   Dashboard - Spread de Infra
echo   TAG Investimentos
echo ============================================
echo.

:: Caminho do script
set "SCRIPT=%~dp0app\dashboard.py"

:: Verificar se o arquivo existe
if not exist "%SCRIPT%" (
    color 0C
    echo [ERRO] Arquivo nao encontrado: %SCRIPT%
    echo Verifique se o dashboard.py esta no mesmo diretorio deste arquivo.
    echo.
    pause
    exit /b 1
)

:: Tentar encontrar o Python
set "PYTHON_CMD="

:: 1. Anaconda / Miniconda do usuario (onde o streamlit esta instalado)
for %%p in (
    "%USERPROFILE%\anaconda3\python.exe"
    "%USERPROFILE%\miniconda3\python.exe"
    "%LOCALAPPDATA%\anaconda3\python.exe"
    "C:\ProgramData\anaconda3\python.exe"
) do (
    if exist %%p (
        set "PYTHON_CMD="%%~p""
        goto :found_python
    )
)

:: 2. Python no PATH (ignorando o atalho falso da Microsoft Store em WindowsApps)
for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do (
    set "PYTHON_CMD="%%i""
    goto :found_python
)

:: 2. Python em locais comuns
for %%p in (
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "C:\Python313\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
) do (
    if exist %%p (
        set "PYTHON_CMD=%%~p"
        goto :found_python
    )
)

color 0C
echo [ERRO] Python nao encontrado no sistema.
echo Instale o Python em: https://python.org/downloads
echo.
pause
exit /b 1

:found_python
echo [OK] Python encontrado: %PYTHON_CMD%

:: Verificar se Streamlit esta instalado
%PYTHON_CMD% -c "import streamlit" >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Instalando dependencias...
    %PYTHON_CMD% -m pip install streamlit plotly --quiet
    if %errorlevel% neq 0 (
        color 0C
        echo [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
    echo [OK] Dependencias instaladas.
)

echo [OK] Dependencias verificadas.
echo.
echo Abrindo dashboard no navegador...
echo (a base se atualiza sozinha na abertura: NTN-B + papeis, juntos)
echo Para fechar, pressione Ctrl+C nesta janela.
echo ============================================
echo.

:: Abrir navegador depois de atualizar
start "" http://localhost:8501

%PYTHON_CMD% -m streamlit run "%SCRIPT%" --server.headless=true

if %errorlevel% neq 0 (
    color 0C
    echo.
    echo [ERRO] Falha ao iniciar o dashboard.
    echo Tente rodar manualmente: streamlit run "%SCRIPT%"
    pause
)
