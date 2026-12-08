# RSS 9.0 Premium — Dünya ve Gündem

Bu sürüm, izin verilen kaynakların RSS akışlarından yalnızca başlık, kısa RSS açıklaması, kaynak adı ve orijinal haber bağlantısını alır. Haber sayfalarını taramaz, tam metin kopyalamaz ve içerik uydurmaz.

## Kaynak politikası
- Birleşmiş Milletler Cenevre Ofisi'nin RSS sayfası, akışlarının en güncel haberleri başka bir web sitesinde göstermek için kullanılabileceğini belirtiyor.
- BBC Türkçe kapalı kalır. İşletme/kurumsal kullanım için BBC'den ayrıca izin alınmalıdır.
- RSS erişimi tek başına tam metin, görsel veya yeniden yayınlama lisansı anlamına gelmez.
- Kaynak özetleri, kaynak dilinde gösterilir. Bu API'siz sürüm otomatik Türkçe çeviri veya özgün makale yazımı yapmaz.

## Çıktı
`https://immaculate-tr.github.io/rss-9-premium/rss.xml`

## Güncelleme
- GitHub deposunda `main` dalında `config/`, `sources/`, `engine/` veya workflow dosyası değişince otomatik çalışır.
- Ayrıca altı saatte bir zamanlanmış çalışır.
- `Actions` sekmesinden elle de çalıştırılabilir.

## Kurulum
GitHub deposunda aşağıdaki dört dosyanın içeriğini bu paketteki dosyalarla değiştirin:
1. `engine/publisher.py`
2. `config/settings.json`
3. `sources/sources.json`
4. `.github/workflows/publish.yml`

Her dosyayı kendi aynı yolunda tutun. `requirements.txt` dosyasındaki `feedparser==6.0.11` satırını değiştirmeyin.
GitHub Pages > Build and deployment > Source ayarı `GitHub Actions` olmalıdır.
