# RSS 9.0 Premium

GitHub Actions + GitHub Pages ile tek kalıcı yayın çıktısı `rss.xml` olan, Blogger uyumlu RSS yayın altyapısı.

## Önemli telif ve doğruluk ilkeleri
- `sources/sources.json` başlangıçta boş/kapalıdır. BBC Türkçe otomatik olarak etkinleştirilmez.
- Bir kaynağın RSS'ine erişebilmek, içeriğini yeniden yayınlama izni anlamına gelmez.
- Kaynak için `redistribution_allowed: true` ve `full_text_allowed: true` yalnızca yazılı izin/lisans doğrulandıktan sonra ayarlanmalıdır.
- Motor, kaynakta bulunmayan bilgileri uydurmaz ve haber metnini otomatik olarak eş anlamlılarla değiştirip "özgün" diye sunmaz.
- İzinli kaynakta tam metin 700 kelimenin altındaysa kayıt yayınlanmaz. 700 kelimeye ulaşmak için dolgu metin eklenmez.
- Üretken yapay zekâ API'si veya harici ücretli API kullanılmaz.

## Çıktı
Pages dağıtımında yalnızca `rss.xml` yayınlanır. Kaynak kodu GitHub deposunda kalır; Pages artifact'ine kopyalanmaz. `rss.xml` önceki yayınla birleştirilir; kalıcı JSON/veritabanı oluşturulmaz.

## Kurulum
1. Yeni GitHub deposu oluştur: `rss-9-premium`.
2. Bu paketteki dosyaları deponun köküne yükle.
3. GitHub > Settings > Pages > Build and deployment bölümünde **GitHub Actions** seç.
4. Actions sekmesinde `RSS 9.0 Premium Publisher` iş akışını çalıştır.
5. Kaynakların kullanım ve yeniden yayınlama izinlerini doğrulamadan kaynakları etkinleştirme.

## Kaynak ekleme
`sources/sources.json` içindeki örnek şemaya göre yalnızca açıkça izinli kaynak eklenebilir. BBC Türkçe varsayılan olarak kapalıdır.

## Zamanlama
İş akışı 6 saatte bir çalışır. GitHub Actions zamanlamaları yoğunluk nedeniyle gecikebilir; kesin zaman garantisi değildir.

## Sınırlar
Bu sürüm bir RSS toplayıcı/yayınlayıcı ve kalite kapısıdır; kendi başına insan editör kalitesinde yeni makale yazan bir yapay zekâ değildir. 700+ kelimelik özgün makale üretimi için izinli kaynak materyali ve ayrı bir editoryal üretim motoru gerekir. Ücretsiz ve API'siz sürüm, doğrulanmamış içerik uydurmak yerine uygun olmayan kaydı reddeder.
