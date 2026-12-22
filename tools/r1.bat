@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "REPAK=%~dp0repak.exe"
set "LOCRES=%~dp0Game.locres"
set "PATH_CFG=%~dp0game_path.txt"
set "AES_KEY=0xE8ACD09150D522C9E09557B658E0F5DB06E4BE459690A80CE47F7A716FA8B2ED"

:: 1. Проверка наличия repak.exe
if not exist "%REPAK%" (
    echo ========================================================================
    echo [ОШИБКА] Файл repak.exe не найден в папке со скриптом!
    echo.
    echo Скачайте архив по ссылке ниже и распакуйте repak.exe в эту же папку:
    echo https://github.com
    echo ========================================================================
    goto end
)

:: 2. Загрузка сохранённого пути к игре (если есть)
if exist "%PATH_CFG%" (
    set /p GAME_DIR=<"%PATH_CFG%"
)

:: 3. Проверка наличия базового Game.locres
if not exist "%LOCRES%" (
    echo ========================================================================
    echo [ВНИМАНИЕ] Базовый файл Game.locres не найден в папке со скриптом.
    echo ========================================================================
    call :ask_game_dir
    if errorlevel 1 goto end
    call :extract_locres
    if errorlevel 1 goto end
)

:menu
cls
echo ==========================================
echo   Выберите действие:
echo   1) locres to json
echo   2) json to locres
echo   3) Собрать .pak с переводом (repak)
echo   4) Собрать .pak со шрифтом (FontSwap)
echo ==========================================
set /p choice="Введите номер (1-4): "

if "%choice%"=="1" goto to_json
if "%choice%"=="2" goto to_locres
if "%choice%"=="3" goto make_pak
if "%choice%"=="4" goto make_font

echo.
echo Неверный выбор. Попробуйте снова.
timeout /t 2 >nul
goto menu

:ask_game_dir
echo Укажите путь до корневой папки игры (нужно для извлечения ресурсов и .sig)
echo Например: D:\Steam\steamapps\common\MysteriaOccultShadows
set /p "GAME_DIR=Путь до папки игры: "
call set "GAME_DIR=%%GAME_DIR:"=%%"
if "%GAME_DIR:~-1%"=="\" set "GAME_DIR=%GAME_DIR:~0,-1%"

if not exist "%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.pak" (
    echo.
    echo [ОШИБКА] Архив игры не найден по пути:
    echo "%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.pak"
    set "GAME_DIR="
    exit /b 1
)
>"%PATH_CFG%" echo %GAME_DIR%
exit /b 0

:extract_locres
set "PAK_PATH=%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.pak"
echo.
echo Извлечение оригинального Game.locres...
"%REPAK%" --aes-key %AES_KEY% get "%PAK_PATH%" "Mystria/Content/Localization/Game/en/Game.locres" > "%LOCRES%"

if not exist "%LOCRES%" (
    echo [ОШИБКА] Не удалось извлечь Game.locres.
    exit /b 1
)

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
set /p build_pak="Собрать .pak архив с переводом сейчас? (y/n): "
if /i "%build_pak%"=="y" goto make_pak
if /i "%build_pak%"=="д" goto make_pak
goto end

:make_pak
echo.
:: Если путь к игре ещё не задан или невалиден — запрашиваем его, чтобы скопировать .sig
if not defined GAME_DIR (
    call :ask_game_dir
    if errorlevel 1 goto end
)
if not exist "%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.sig" (
    call :ask_game_dir
    if errorlevel 1 goto end
)

set "STAGE_DIR=%~dp0Mystria-WindowsNoEditor"
set "TARGET_DIR=%STAGE_DIR%\Mystria\Content\Localization\Game\ru"

set /p locres_src="Введите путь до готового Game.locres: "
set "locres_src=%locres_src:"=%"

if not exist "%locres_src%" (
    echo Ошибка: файл не найден - "%locres_src%"
    goto end
)

:: Автоматически создаём папку Mystria-WindowsNoEditor и все подпапки, если их нет
if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
copy /y "%locres_src%" "%TARGET_DIR%\Game.locres" >nul

echo.
echo Упаковка в Mystria-WindowsNoEditor_Ru_P.pak...
"%REPAK%" pack "%STAGE_DIR%" "%~dp0Mystria-WindowsNoEditor_Ru_P.pak"

:: Копируем оригинальный .sig рядом с собранным .pak
copy /y "%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.sig" "%~dp0Mystria-WindowsNoEditor_Ru_P.sig" >nul
if exist "%~dp0Mystria-WindowsNoEditor_Ru_P.sig" (
    echo Файл подписи Mystria-WindowsNoEditor_Ru_P.sig успешно создан рядом со скриптом.
) else (
    echo [ВНИМАНИЕ] Не удалось скопировать файл подписи .sig!
)

echo.
echo Проверка содержимого архива:
"%REPAK%" list "%~dp0Mystria-WindowsNoEditor_Ru_P.pak"

echo.
echo Готово! Архив и .sig сохранены рядом со скриптом.
goto end

:make_font
echo.
if not defined GAME_DIR (
    call :ask_game_dir
    if errorlevel 1 goto end
)
if not exist "%GAME_DIR%\Mystria\Content\Paks\Mystria-WindowsNoEditor.pak" (
    call :ask_game_dir
    if errorlevel 1 goto end
)

echo Укажите пути к файлам шрифта (.ttf или .otf).
echo Для дополнительных начертаний можно просто нажать Enter.
echo.
set /p "F_REG=Обязательно - Regular шрифт: "
set "F_REG=%F_REG:"=%"
if "%F_REG%"=="" (
    echo [ОШИБКА] Regular шрифт обязателен.
    goto end
)

set "F_BOLD="
set /p "F_BOLD=Опционально - Bold шрифт: "
set "F_BOLD=%F_BOLD:"=%"

set "F_MED="
set /p "F_MED=Опционально - Medium шрифт: "
set "F_MED=%F_MED:"=%"

set "F_HEAVY="
set /p "F_HEAVY=Опционально - Heavy/ExtraBold шрифт: "
set "F_HEAVY=%F_HEAVY:"=%"

set "FONT_ARGS="%F_REG%""
if not "%F_BOLD%"=="" set "FONT_ARGS=%FONT_ARGS% --bold "%F_BOLD%""
if not "%F_MED%"=="" set "FONT_ARGS=%FONT_ARGS% --medium "%F_MED%""
if not "%F_HEAVY%"=="" set "FONT_ARGS=%FONT_ARGS% --heavy "%F_HEAVY%""

echo.
python "make_font_mod.py" %FONT_ARGS% --paks "%GAME_DIR%\Mystria\Content\Paks" --out "%~dp0."

:end
echo.
pause
