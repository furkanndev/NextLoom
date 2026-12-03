@echo off
chcp 65001 >nul
title NEXTLOOM // YENİ BİLGİSAYAR OTOMATİK EŞLEŞTİRME VE BAĞLANTI ARACI
color 0E

set SERVER_NAME=
set SERVER_IP=
set SERVER_USER=

if exist "%~dp0panel_config.json" (
    for /f "usebackq delims=" %%A in (`powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 '%~dp0panel_config.json' | ConvertFrom-Json).server_name" 2^>nul`) do if not "%%A"=="" set SERVER_NAME=%%A
    for /f "usebackq delims=" %%A in (`powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 '%~dp0panel_config.json' | ConvertFrom-Json).server_ip" 2^>nul`) do if not "%%A"=="" set SERVER_IP=%%A
    for /f "usebackq delims=" %%A in (`powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 '%~dp0panel_config.json' | ConvertFrom-Json).server_user" 2^>nul`) do if not "%%A"=="" set SERVER_USER=%%A
)

if "%SERVER_IP%"=="" set /p SERVER_IP=Sunucu IP adresi (orn. 192.168.1.20): 
if "%SERVER_USER%"=="" set /p SERVER_USER=Sunucudaki Linux kullanici adi: 
if "%SERVER_NAME%"=="" set SERVER_NAME=%SERVER_IP%

echo ======================================================================
echo    %SERVER_NAME% // YENİ BİLGİSAYAR OTOMATİK EŞLEŞTİRME VE KURULUM
echo ======================================================================
echo.
echo Bu araç, format atılmış veya yeni kurulmuş Windows bilgisayarınızı
echo %SERVER_NAME% (%SERVER_USER%@%SERVER_IP%) sunucusuna tek tıkla şifresiz bağlar.
echo.
echo [1/3] SSH Anahtar Çifti Kontrol Ediliyor...

if not exist "%USERPROFILE%\.ssh" mkdir "%USERPROFILE%\.ssh"
if not exist "%USERPROFILE%\.ssh\id_ed25519" (
    echo       - Yeni ED25519 anahtarı üretiliyor...
    ssh-keygen -t ed25519 -N "" -f "%USERPROFILE%\.ssh\id_ed25519" -q
    if %ERRORLEVEL% neq 0 (
        echo [HATA] ssh-keygen başarısız oldu. OpenSSH Client kurulu olduğundan emin olun.
        pause
        exit /b 1
    )
) else (
    echo       - Mevcut SSH anahtarı bulundu.
)

echo.
echo [2/3] %SERVER_NAME% Sunucusuna Anahtar Aktarılıyor...
echo       (Lütfen sorulduğunda sunucu Linux kullanıcı şifrenizi girin)
echo.

type "%USERPROFILE%\.ssh\id_ed25519.pub" | ssh -o StrictHostKeyChecking=accept-new %SERVER_USER%@%SERVER_IP% "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
if %ERRORLEVEL% neq 0 (
    echo.
    echo [UYARI] Bağlantı başarısız. Sunucu yeniden kurulduysa 'REMOTE HOST IDENTIFICATION HAS CHANGED' hatası olabilir.
    set /p FIX_KEY=Eski sunucu anahtarı temizlenip (ssh-keygen -R %SERVER_IP%) tekrar denensin mi? (E/H): 
    if /i "%FIX_KEY%"=="E" (
        ssh-keygen -R %SERVER_IP%
        type "%USERPROFILE%\.ssh\id_ed25519.pub" | ssh -o StrictHostKeyChecking=accept-new %SERVER_USER%@%SERVER_IP% "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
    )
)

echo.
echo [3/3] Şifresiz Bağlantı Doğrulanıyor...

ssh -o BatchMode=yes -o ConnectTimeout=4 %SERVER_USER%@%SERVER_IP% "echo [OK] %SERVER_NAME% Baglantisi Kuruldu! Sistem Uptime: && uptime -p"

if %ERRORLEVEL% equ 0 (
    echo.
    echo ======================================================================
    echo    TEBRİKLER! BAĞLANTI BAŞARIYLA TAMAMLANDI!
    echo ======================================================================
    echo NextLoom başlatılıyor...
    echo.
    timeout /t 2 >nul
    if exist "%~dp0..\dist\NextLoom.exe" (
        start "" "%~dp0..\dist\NextLoom.exe"
    ) else (
        start "" "https://%SERVER_IP%:18000"
    )
) else (
    echo.
    echo [HATA] %SERVER_NAME% (%SERVER_IP%) ile bağlantı kurulamadı.
    echo Lütfen sunucunun açık ve aynı Wi-Fi/ağda olduğundan emin olun.
    pause
)
