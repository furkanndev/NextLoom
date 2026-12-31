"""NextLoom - uyarilar icin "nasil duzeltilir" adimlari.

Her uyari (features.alerts_compute) bir anahtar tasir; burada o anahtarin kisa, sirali adimlari durur.
Adimlar yalnizca yol gosterir: panel kendiliginden hicbir sey degistirmez.
"""

T = tuple[str, str]   # (Turkce, English)

FIXES: dict[str, list[T]] = {
    "disk": [
        ("Sistem > Disk kullanımı kartında en çok yer tutan klasörlere bakın.", "Open System > Disk usage and look at the largest folders."),
        ("Servisler sayfasındaki Docker disk kullanımı kartından kullanılmayan imajları ve derleme önbelleğini temizleyin.", "Use the Docker disk usage card on Services to prune unused images and the build cache."),
        ("Eski yedekleri Yedekler sayfasından silin ya da yedekleri başka bir diske taşıyın.", "Delete old backups on the Backups page or move backups to another disk."),
        ("İndirilenler klasöründe biten torrentleri ve büyük dosyaları Dosyalar'dan temizleyin.", "Clean finished torrents and large files from Downloads in Files."),
    ],
    "temp": [
        ("Sistem sayfasında hangi işlemin CPU'yu yorduğuna bakın; gerekiyorsa o servisi durdurun.", "Check on System which process is loading the CPU; stop that service if needed."),
        ("Cihazın havalandırma deliklerinin açık olduğundan ve fanın döndüğünden emin olun.", "Make sure the vents are clear and the fan spins."),
        ("Ayarlar > Güç bölümünden CPU güç profilini 'tasarruf' yapın.", "Set the CPU power profile to 'powersave' in Settings > Power."),
    ],
    "swap": [
        ("Sistem > İşlemler'de en çok bellek kullanan servisi bulun.", "Find the service using the most memory in System > Processes."),
        ("Az kullandığınız ağır servisleri (Immich, Open WebUI gibi) durdurun.", "Stop heavy services you rarely use (such as Immich or Open WebUI)."),
        ("Sorun sürerse sunucuya RAM eklemeyi düşünün.", "If it keeps happening, consider adding RAM."),
    ],
    "mem": [
        ("Kara Kutu'da (Sistem sayfası) belleği dolduran işlemin adı yazar; ona bakın.", "The Black Box on the System page names the process that filled memory."),
        ("O servisi yeniden başlatın; bellek sızıntısı varsa geçici olarak düzelir.", "Restart that service; a memory leak clears for a while."),
        ("Kullanmadığınız servisleri durdurun.", "Stop services you are not using."),
    ],
    "service_down": [
        ("Servisler sayfasında kartın menüsünden Günlük (log) bölümünü açın ve son hatayı okuyun.", "Open the card's logs on Services and read the last error."),
        ("Kartın menüsünden Yeniden başlat'a basın.", "Use Restart in the card's menu."),
        ("Bir güncellemeden sonra bozulduysa menüdeki 'Önceki sürüme dön' ile geri alın.", "If it broke after an update, use 'Roll back' in the menu."),
        ("Disk doluysa servis açılamaz; önce disk uyarısını giderin.", "A full disk stops services from starting; fix the disk alert first."),
    ],
    "vaultwarden_signups": [
        ("Vaultwarden'da kendi hesabınızı açtığınızdan emin olun.", "Make sure you created your own Vaultwarden account."),
        ("Servisler > Vaultwarden kartının menüsünden 'Üyeliği kapat'ı seçin.", "Choose 'Close sign-ups' in the Vaultwarden card's menu on Services."),
    ],
    "monitor_down": [
        ("Çalışma Durumu sayfasında hedefin adresini kontrol edin.", "Check the target address on the Uptime page."),
        ("Hedef bu sunucudaysa ilgili servisin çalıştığını Servisler sayfasından doğrulayın.", "If the target is on this server, confirm its service runs on Services."),
        ("Router ya da internet ise modemi yeniden başlatın; Ağ sayfasındaki bağlantı teşhisine bakın.", "For the router or internet, restart the modem and check the link diagnosis on Network."),
    ],
    "no_backup": [
        ("Yedekler sayfasında 'Şimdi yedekle'ye basın.", "Press 'Back up now' on the Backups page."),
        ("Otomatik yedeği açın ki bu uyarı bir daha çıkmasın.", "Turn on automatic backups so this does not come back."),
    ],
    "old_backup": [
        ("Yedekler sayfasında otomatik yedeğin açık olduğunu kontrol edin.", "Check that automatic backups are on in Backups."),
        ("Son yedeğin neden alınmadığını Etkinlik sayfasında 'yedek' araması ile görün.", "Search 'yedek' on the Activity page to see why no backup ran."),
        ("Elle bir yedek alın.", "Take a manual backup."),
    ],
    "backup_failed": [
        ("Hata metnini okuyun: çoğu zaman disk dolu ya da yedek diski takılı değildir.", "Read the error: usually the disk is full or the backup drive is not mounted."),
        ("Yedek diskinin takılı olduğunu Sistem > Diskler'den kontrol edin.", "Check that the backup drive is mounted in System > Disks."),
        ("Sorunu giderince yedeği elle yeniden başlatın.", "Run the backup again by hand after fixing it."),
    ],
    "backup_warnings": [
        ("Uyarıda adı geçen klasör ya da uygulamanın erişilebilir olduğunu kontrol edin.", "Check that the folder or app named in the warning is reachable."),
        ("Bir sonraki yedekte uyarı tekrar çıkıyorsa Yardım > Yedekler bölümüne bakın.", "If it repeats on the next backup, see Help > Backups."),
    ],
    "remote_backup": [
        ("Uzak sunucunun açık ve ağda olduğunu kontrol edin.", "Check the remote server is on and reachable."),
        ("Yedekler > Uzak yedek kartında 'Bağlantıyı sına'ya basın.", "Use 'Test connection' on the Remote backup card."),
        ("SSH anahtarı değiştiyse kartta anahtarı yeniden ekleyin.", "If the SSH key changed, add it again on the card."),
    ],
    "security_updates": [
        ("Güncellemeler sayfasından bekleyen güncellemeleri kurun.", "Install the pending updates on the Updates page."),
        ("Ayarlar'dan otomatik güvenlik güncellemelerini açabilirsiniz.", "You can turn on automatic security updates in Settings."),
    ],
    "reboot": [
        ("Kimse kullanmıyorken sunucuyu yeniden başlatın (sağ üstteki güç düğmesi).", "Reboot the server when nobody is using it (power button at the top right)."),
        ("Ayarlar > Otomatik yeniden başlatma ile bunu gece saatine bırakabilirsiniz.", "Settings > Auto reboot can do this at night for you."),
    ],
    "disk_forecast": [
        ("Disk kullanımı kartında son günlerde hangi klasörün büyüdüğüne bakın.", "See on the Disk usage card which folder grew lately."),
        ("Genellikle indirmeler, fotoğraf yedekleri ya da konteyner günlükleri büyür; gereksizleri silin.", "Downloads, photo backups or container logs usually grow; delete what you do not need."),
        ("Daha büyük ya da ek bir disk takmayı planlayın.", "Plan a bigger or extra disk."),
    ],
    "new_port": [
        ("Etkinlik > Sunucudaki değişiklikler'de portu hangi işlemin açtığına bakın.", "On Activity > Server changes, see which process opened the port."),
        ("Bu işlemi siz kurduysanız sorun yok; uyarıyı \"Gördüm\" ile kapatın.", "If you set it up yourself, all is fine; close the alert with \"Seen\"."),
        ("Tanımıyorsanız Güvenlik sayfasından güvenlik duvarına bakın ve o servisi durdurun.", "If you do not recognise it, check the firewall on the Security page and stop that service."),
        ("Docker'ın yayınladığı portlar güvenlik duvarını atlar; konteynerin port ayarını 127.0.0.1'e bağlayın.", "Ports published by Docker bypass the firewall; bind the container's port to 127.0.0.1."),
    ],
    "new_admin": [
        ("Bu kullanıcıyı siz eklemediyseniz sunucuya biri girmiş olabilir.", "If you did not add this user, someone may have got into the server."),
        ("Güvenlik sayfasında son SSH girişlerine ve yetkili SSH anahtarlarına bakın.", "Check recent SSH logins and authorized SSH keys on the Security page."),
        ("Terminalden kaldırın: sudo deluser KULLANICI sudo", "Remove it from the terminal: sudo deluser USER sudo"),
        ("Panel ve Linux parolanızı değiştirin.", "Change your panel and Linux passwords."),
    ],
    "new_user": [
        ("Bazı paketler kendi kullanıcısını açar; adını tanıyorsanız sorun yok.", "Some packages create their own user; if you recognise the name, all is fine."),
        ("Tanımıyorsanız Güvenlik sayfasında son SSH girişlerine bakın.", "If you do not, check recent SSH logins on the Security page."),
        ("Gerekmiyorsa terminalden silin: sudo deluser KULLANICI", "If it is not needed, delete it from the terminal: sudo deluser USER"),
    ],
    "network_many": [
        ("Sunucunun internete çıkıp çıkmadığına Ağ sayfasından bakın (hız testi, bağlantı durumu).", "Check on the Network page whether the server reaches the internet (speed test, link state)."),
        ("Modemi ve sunucunun Wi-Fi ya da kablo bağlantısını denetleyin.", "Check the modem and the server's Wi-Fi or cable link."),
        ("İzlemeler başka bir yere (ör. internetteki bir siteye) bakıyorsa sorun o tarafta da olabilir.", "If the monitors check something elsewhere (such as a website), the problem may be on that side."),
    ],
    "firewall_off": [
        ("Güvenlik sayfasından güvenlik duvarını yeniden açın.", "Turn the firewall back on from the Security page."),
        ("Kapatan siz değilseniz son SSH girişlerine ve Etkinlik kayıtlarına bakın.", "If it was not you, check recent SSH logins and the Activity log."),
    ],
}


def steps(key: str | None) -> list[T]:
    return FIXES.get(key or "", [])
