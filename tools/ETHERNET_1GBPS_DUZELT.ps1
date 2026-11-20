# Bilgisayarın Ethernet kartı sunucuya kabloyla 100 Mbps bağlanıyorsa (Cat6 kabloda 1000 Mbps olmalı) bu betik Realtek sürücü ayarlarını düzeltir.
# Kullanım: Başlat > "PowerShell" > sağ tık > "Yönetici olarak çalıştır", sonra:  .\ETHERNET_1GBPS_DUZELT.ps1
# Yaptığı: Green Ethernet, Gigabit Lite ve Energy-Efficient Ethernet'i kapatır (bunlar 1 Gbps'i 100'e düşürebilir), hızı Otomatik bırakır,
# kartı yeniden başlatır ve sonucu gösterir. Geri almak için aynı ayarları "Enabled" yapın.
param([string]$Adapter = "Ethernet")

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "Yönetici olarak çalıştırın (PowerShell'e sağ tık > Yönetici olarak çalıştır)." -ForegroundColor Red; exit 1
}
$a = Get-NetAdapter -Name $Adapter -ErrorAction SilentlyContinue
if (-not $a) { Write-Host "'$Adapter' adlı kart bulunamadı. Get-NetAdapter ile adını bakıp -Adapter ile verin." -ForegroundColor Red; exit 1 }
Write-Host "Önce: $($a.LinkSpeed)" -ForegroundColor Cyan

foreach ($n in "Green Ethernet", "Gigabit Lite", "Energy-Efficient Ethernet", "Advanced EEE") {
    $p = Get-NetAdapterAdvancedProperty -Name $Adapter -DisplayName $n -ErrorAction SilentlyContinue
    if ($p) { Set-NetAdapterAdvancedProperty -Name $Adapter -DisplayName $n -DisplayValue "Disabled"; Write-Host "  $n = Disabled" }
}
Set-NetAdapterAdvancedProperty -Name $Adapter -DisplayName "Speed & Duplex" -DisplayValue "Auto Negotiation" -ErrorAction SilentlyContinue
Restart-NetAdapter -Name $Adapter
Start-Sleep -Seconds 8
$a = Get-NetAdapter -Name $Adapter
Write-Host "Sonra: $($a.LinkSpeed)" -ForegroundColor Green
if ($a.LinkSpeed -like "100 Mbps*") {
    Write-Host "Hâlâ 100 Mbps: sorun büyük olasılıkla kablo ucu (RJ45 sıkma), kablo ya da sunucu tarafındaki port. Kabloyu çıkarıp sıkıca takın ya da başka bir Cat6 kabloyla deneyin." -ForegroundColor Yellow
    Write-Host "İsterseniz sürücüyü de güncelleyin: mevcut Realtek sürücüsü 2018 tarihli." -ForegroundColor Yellow
}
