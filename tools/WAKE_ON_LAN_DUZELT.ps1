Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "   ASUS ROG / REALTEK WAKE-ON-LAN ONARIM ARACI" -ForegroundColor Yellow
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""

$regPath = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}\0001"

Write-Host "[1/3] Realtek S5 Kapatmada Wake-on-LAN (S5WakeOnLan = 1) aktif ediliyor..." -ForegroundColor Green
Set-ItemProperty -Path $regPath -Name "S5WakeOnLan" -Value "1" -Force
Set-ItemProperty -Path $regPath -Name "*WakeOnMagicPacket" -Value "1" -Force

Write-Host "[2/3] Windows Hizli Baslatma (Fast Startup = 0) kapatiliyor..." -ForegroundColor Green
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power" -Name "HiberbootEnabled" -Value 0 -Force

Write-Host "[3/3] Ethernet ayarlari yeniden yukleniyor..." -ForegroundColor Green
Restart-NetAdapter -Name "Ethernet" -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "   TEBRIKLER! REALTEK S5 WAKE-ON-LAN AKTIF EDILDI!" -ForegroundColor Green
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "S5WakeOnLan degeri basariyla 1 yapildi."
Start-Sleep -Seconds 4

