@echo off
chcp 65001 >nul
rem Запуск контейнеров загрузки данных (Windows). Нужен только Docker.
rem Qdrant и Embedding Service берутся из базового набора: ..\start.bat
cd /d "%~dp0"

docker info >nul 2>&1
if errorlevel 1 (
    echo Docker не запущен. Запустите Docker Desktop и повторите.
    exit /b 1
)

rem Вход парсера: CONFIG_ROOT из окружения или INIT\.env (абсолютный путь или относительно INIT);
rem иначе ..\projects (общая с MCP-сервером); нет папки или доступа к ней - parser\in_conf.
rem Результат - parser\out_conf. CONFIG_ROOT читает docker-compose.yml.
rem set "X=..." - без кавычек и пробелов в значении, иначе compose получит неверный путь.
if not defined CONFIG_ROOT if exist ".env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="CONFIG_ROOT" set "CONFIG_ROOT=%%b"
)
if defined CONFIG_ROOT (
    set "CONFIG_ROOT_WIN=%CONFIG_ROOT:/=\%"
    goto config_root_done
)
if exist "..\projects\*" (
    set "CONFIG_ROOT=../projects"
    set "CONFIG_ROOT_WIN=..\projects"
) else (
    if not exist "parser\in_conf" mkdir "parser\in_conf"
    set "CONFIG_ROOT=./parser/in_conf"
    set "CONFIG_ROOT_WIN=parser\in_conf"
)
:config_root_done
if not exist "%CONFIG_ROOT_WIN%\*" echo Внимание: папка выгрузок %CONFIG_ROOT_WIN% не найдена ^(CONFIG_ROOT^).
if not exist "parser\out_conf" mkdir "parser\out_conf"

set QDRANT_RUNNING=
for /f "delims=" %%i in ('docker inspect -f "{{.State.Running}}" qdrant-1c 2^>nul') do set QDRANT_RUNNING=%%i
set EMBEDDING_RUNNING=
for /f "delims=" %%i in ('docker inspect -f "{{.State.Running}}" embedding-service 2^>nul') do set EMBEDDING_RUNNING=%%i

set BASE_OK=1
if not "%QDRANT_RUNNING%"=="true" set BASE_OK=0
if not "%EMBEDDING_RUNNING%"=="true" set BASE_OK=0

if "%BASE_OK%"=="0" (
    echo Базовый набор ^(qdrant-1c, embedding-service^) не запущен - запускается только Parser.
    echo Для Loader и Syntax Loader сначала выполните: ..\start.bat
    echo.
    docker compose up --build -d --remove-orphans parser
    if errorlevel 1 exit /b 1
    echo.
    echo - Parser: http://localhost:8504   ^(вход: %CONFIG_ROOT_WIN%\^<Имя^> ^(папка с Configuration.xml^), результат: parser\out_conf^)
    exit /b 0
)

docker compose up --build -d --remove-orphans

if errorlevel 1 exit /b 1

rem Сообщаем, на чём считаются эмбеддинги (образ embedding-service выбирает ..\start.bat)
set EMBEDDING_IMAGE=
for /f "delims=" %%i in ('docker inspect -f "{{.Config.Image}}" embedding-service 2^>nul') do set EMBEDDING_IMAGE=%%i

echo.
echo Сервисы загрузки запущены:
echo - Parser:                        http://localhost:8504
echo - Loader:                        http://localhost:8501
echo - Syntax Loader:                 http://localhost:8502
echo - Embedding Service ^(базовый^):   http://localhost:5000  ^(образ %EMBEDDING_IMAGE%^)
echo - Qdrant ^(базовый^):              http://localhost:6333/dashboard
echo.
echo Порядок работы:
echo 1. Распакуйте выгрузку конфигурации в %CONFIG_ROOT_WIN%\^<Имя^> ^(папка с Configuration.xml^)
echo 2. Parser ^(8504^) - разбор и объединение с расширениями, результат в parser\out_conf
echo 3. Loader ^(8501^) - загрузка parser\out_conf\parsed_^<имя^>\merged.zip в Qdrant
echo 4. Syntax Loader ^(8502^) - загрузка синтакс-помощника ^(syntax_loader\structure.json^)
echo 5. После загрузки: stop.bat - базовый набор продолжает работать с данными в Qdrant
