@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "REPAK=%~dp0repak.exe"
set "LOCRES=%~dp0Game.locres"
set "AES_KEY=0xE8ACD09150D522C9E09557B658E0F5DB06E4BE459690A80CE47F7A716FA8B2ED"

:: 1. Проверка наличия repak.exe в папке со скриптом
if not exist "%REPAK%" (
    echo ========================================================================
    echo [ОШИБКА] Файл repak.exe не найден в папке со скриптом!
    echo.
    echo Скачайте архив по ссылке ниже и распакуйте repak.exe в эту же папку:
    echo https://github.com/trumank/repak/releases/download/v0.2.3/repak_cli-x86_64-pc-windows-msvc.zip
    echo ========================================================================
    goto end
)

:: 2. Проверка наличия Game.locres и его извлечение из игры при необходимости
if not exist "%LOCRES%" (
    echo ========================================================================
    echo [ВНИМАНИЕ] Базовый файл Game.locres не найден в папке со скриптом.
    echo Укажите путь до корневой папки игры
    echo Например: D:\Steam\steamapps\common\MysteriaOccultShadows
    echo ========================================================================
    set /p "GAME_DIR=Путь до папки игры: "
    call set "GAME_DIR=%%GAME_DIR:"=%%"
    call :extract_locres
    if errorlevel 1 goto end
)

:menu
cls
echo ==========================================
echo   Выберите действие:
echo   1) locres to json
echo   2) json to locres
echo   3) Собрать .pak (repak)
echo ==========================================
set /p choice="Введите номер (1, 2 или 3): "

if "%choice%"=="1" goto to_json
if "%choice%"=="2" goto to_locres
if "%choice%"=="3" goto make_pak

echo.
echo Неверный выбор. Попробуйте снова.
timeout /t 2 >nul
goto menu

:extract_locres
:: Убираем возможный слеш в конце пути, если пользователь ввёл путь со слешем
if "%GAME_DIR:~-1%"=="\" set "GAME_DIR=%GAME_DIR:~0,-1%"
set "PAK_PATH=%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.pak"

if not exist "%PAK_PATH%" (
    echo.
    echo [ОШИБКА] Архив игры не найден по пути:
    echo "%PAK_PATH%"
    exit /b 1
)

echo.
echo Извлечение оригинального Game.locres...
"%REPAK%" --aes-key %AES_KEY% get "%PAK_PATH%" "Mystria/Content/Localization/Game/en/Game.locres" > "%LOCRES%"

if not exist "%LOCRES%" (
    echo [ОШИБКА] Не удалось извлечь Game.locres.
    exit /b 1
)

:: Проверка, что файл не пустой (на случай ошибки чтения внутри .pak)
for %%A in ("%LOCRES%") do if %%~zA==0 (
    del "%LOCRES%" >nul 2>&1
    echo [ОШИБКА] Извлечённый файл оказался пустым. Проверьте AES-ключ или путь.
    exit /b 1
)

echo Готово! Оригинальный Game.locres успешно сохранён рядом со скриптом.
timeout /t 2 >nul
exit /b 0

:to_json
echo.
python "locson.py"
goto ask_pak

:to_locres
echo.
python "jres.py"
goto ask_pak

:ask_pak
echo.
set /p build_pak="Собрать .pak архив сейчас? (y/n): "
if /i "%build_pak%"=="y" goto make_pak
if /i "%build_pak%"=="д" goto make_pak
goto end

:make_pak
echo.
set "STAGE_DIR=%~dp0Mystria-WindowsNoEditor"
set "TARGET_DIR=%STAGE_DIR%\Mystria\Content\Localization\Game\ru"

if not exist "%STAGE_DIR%" (
    echo Ошибка: папка "%STAGE_DIR%" не найдена рядом со скриптом.
    goto end
)

set /p locres_src="Введите путь до готового Game.locres: "
set "locres_src=%locres_src:"=%"

if not exist "%locres_src%" (
    echo Ошибка: файл не найден - "%locres_src%"
    goto end
)

:: Создаём целевую подпапку (если её ещё нет) и копируем туда Game.locres
if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
copy /y "%locres_src%" "%TARGET_DIR%\Game.locres" >nul

echo.
echo Упаковка папки Mystria-WindowsNoEditor в Mystria-WindowsNoEditor_Ru_P.pak...
"%REPAK%" pack "%STAGE_DIR%" "%~dp0Mystria-WindowsNoEditor_Ru_P.pak"

echo.
echo Проверка содержимого архива:
"%REPAK%" list "%~dp0Mystria-WindowsNoEditor_Ru_P.pak"

echo.
echo Готово! Архив сохранён рядом со скриптом.

:end
echo.
pause
