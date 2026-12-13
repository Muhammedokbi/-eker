"""PC komutları için testler. Gerçek kullanıcı oturumuna girdi göndermez."""

import ctypes as ct
from datetime import datetime
import os
from pathlib import Path
import unittest
from unittest.mock import MagicMock, call, mock_open, patch
from urllib.parse import quote_plus

import pc_kontrol as pc
from pc_kontrol import Command, Result, execute, parse, parse_all


# Aynı komuta karşılık gelen cümleler birlikte tutulur.
EXAMPLES = (
    (Command("list_windows"), (
        "hangi uygulamalar açık", "şuan pc de hangi uygulamalar açık", "açık pencereler",
        "ne açık", "ŞU AN PC'DE HANGİ PROGRAMLAR AÇIK?", "bilgisayarımda neler açık",
    )),
    (Command("web_search", "Kedi"), ("google'da Kedi ara", "googleda Kedi ara", "Kedi'yi googla",
                                    "internette Kedi ara", "Kedi ara", "Kedi’yi google'la", "Google da Kedi ara")),
    (Command("web_search", "Şeker nedir"), ("Şeker nedir araştır",)),
    (Command("web_search", "C++ & Çay"), ("GOOGLE’DA C++ & Çay ARA!",)),
    (Command("youtube", "İzmir"), ("youtube'da İzmir aç", "youtubeda İzmir ara",
                                   "İzmir şarkısını aç", "İzmir sarkisini cal", "Youtube da İzmir aç")),
    (Command("open_url", "https://youtube.com"), ("youtube.com aç", "youtube.com'u aç")),
    (Command("open_url", "https://github.com"), ("github'ı aç", "GitHubı ac")),
    (Command("open_url", "https://www.instagram.com"), ("instagram aç",)),
    (Command("open_url", "https://x.com/AbC?q=1"), ("x.com/AbC?q=1 aç",)),
    (Command("open_url", "http://example.org/Test"), ("http://example.org/Test aç",)),
    (Command("open_app", "not defteri"), ("not defterini aç", "NOT DEFTERİ AÇ", "notepad ac")),
    (Command("open_app", "hesap makinesi"), ("hesap makinesi aç", "hesap makinesini ac")),
    (Command("open_app", "chrome"), ("chrome aç", "Chrome'u ac", "google chrome aç", "chorme aç")),
    (Command("open_app", "spotify"), ("spotify'ı aç", "spotfy aç", "SPOTİFYI AÇ")),
    (Command("open_app", "paint"), ("paint aç",)),
    (Command("open_app", "dosya gezgini"), ("dosya gezgini aç", "dosya gezginini aç")),
    (Command("open_app", "ayarlar"), ("ayarları aç",)),
    (Command("open_app", "gorev yoneticisi"), ("görev yöneticisi aç",)),
    (Command("open_app", "discord"), ("discord aç",)),
    (Command("open_app", "steam"), ("steam aç",)),
    (Command("open_app", "vs code"), ("vs code aç", "vscode ac")),
    (Command("open_app", "ornek program"), ("Örnek Program'ı aç",)),
    (Command("open_folder", "indirilenler"), ("indirilenleri aç", "indirilenler klasörünü aç")),
    (Command("open_folder", "belgeler"), ("belgeler klasörünü aç", "belgelerimi aç", "belgeleri aç")),
    (Command("open_folder", "masaustu"), ("masaüstünü aç", "masa ustu ac")),
    (Command("open_folder", "resimler"), ("resimler", "resimleri aç")),
    (Command("open_folder", "muzik"), ("müzik", "muzik klasorunu ac")),
    (Command("open_folder", "videolar"), ("videolar", "videoları aç")),
    (Command("focus", "chrome"), ("chrome'a geç", "Chromea gec")),
    (Command("focus", "spotify"), ("spotify'ı öne getir", "spotfy'i one getir")),
    (Command("focus", "discord"), ("discord'u göster",)),
    (Command("focus", "sunum"), ("Sunum'a geç", "Sunum penceresini göster", "Sunum'u göster")),
    (Command("minimize", "chrome"), ("chrome'u küçült", "chromeu kucult")),
    (Command("minimize", "*"), ("hepsini küçült", "masaüstünü göster", "tüm pencereleri küçült")),
    (Command("maximize", "spotify"), ("spotify'ı büyüt", "Spotify buyut")),
    (Command("close_window", "chrome"), ("chrome'u kapat", "CHROME’U KAPAT")),
    (Command("close_window", "not defteri"), ("not defterini kapat",)),
    (Command("note", "Çay iç!"), ("not defterine Çay iç! yaz", "txt'ye Çay iç! yaz",
                                   "şunu not al: Çay iç!", "not al Çay iç!")),
    (Command("note", "A  B\nİkinci satır"), ("Not al: A  B\nİkinci satır",)),
    (Command("type_text", "Şeker ♥"), ("şunu yaz: Şeker ♥", "buraya Şeker ♥ yaz")),
    (Command("volume", "up"), ("sesi aç", "sesi arttır", "sesi artır")),
    (Command("volume", "down"), ("sesi kıs", "sesi azalt")),
    (Command("volume", "mute"), ("sesi kapat", "sessize al")),
    (Command("volume", "50"), ("sesi %50 yap", "sesi yüzde 50 yap", "sesi 50% yap")),
    (Command("media", "toggle"), ("müziği durdur", "muzigi devam ettir")),
    (Command("media", "next"), ("sonraki şarkı", "sıradaki şarkı")),
    (Command("media", "previous"), ("önceki şarkı", "onceki sarki")),
    (Command("screenshot"), ("ekran görüntüsü al", "ss al")),
    (Command("system_info", "time"), ("saat kaç", "Saat kac?")),
    (Command("system_info", "date"), ("bugün ayın kaçı", "tarih")),
    (Command("system_info", "battery"), ("pil kaç", "şarj kaç", "sarjim yuzde kac")),
    (Command("system_info", "ram"), ("ram ne kadar dolu", "bellek ne kadar dolu")),
    (Command("system_info", "cpu"), ("işlemci ne kadar kullanılıyor", "cpu kullanımı")),
    (Command("system_info", "disk"), ("disk ne kadar dolu",)),
    (Command("reminder", "5 dakika", "su içmeyi"), ("5 dakika sonra bana su içmeyi hatırlat",)),
    (Command("reminder", "10 sn"), ("10 sn sonra hatırlat",)),
    (Command("reminder", "yarım saat", "çayı"), ("yarım saat sonra çayı hatırlat",)),
    (Command("reminder", "bir saat", "Süt"), ("bir saat sonra Süt hatirlat",)),
    (Command("clipboard", "read"), ("panodakini söyle", "panoda ne var")),
    (Command("clipboard", "write", "Şaşkın!"), ("şunu kopyala: Şaşkın!",)),
    (Command("lock"), ("bilgisayarı kilitle", "PC'yi kilitle")),
    (Command("help"), ("neler yapabilirsin", "komutlar", "yardım")),
)
CHAT = (
    "nasılsın", "seni seviyorum", "neden", "uyu", "şarkı söyle", "karnını göster",
    "buraya gel", "koş", "otur", "gel", "pati ver", "miyavla", "günaydın", "merhaba",
    "ne yapıyorsun?", "sen kimsin", "çok tatlısın", "zıpla", "beni seviyor musun",
    "Şeker", "iyi geceler", "sana bir şey söyleyeceğim", "aç mısın", "uyku", "gözlerini kapat",
    "gözünü aç", "ağzını aç", "patini göster", "",
)


# Bunlar örnek üretme şablonları değil, her biri tek başına girilen iletiler.
REQUESTS = (
    (Command("open_app", "chrome"), (
        "chromeu ac", "chrome u ac", "chrome'u açar mısın?", "chrome açarmısın", "Şeker, chrome aç",
        "chorme'u açsana", "ChromE’u açabilir misin", "chrome'u açın", "chrome açıver",
        "chrome açalım", "chrome açmanı istiyorum", "chrome açman lazım",
        "bi zahmet chrome ac", "benim için chrome u açar mısın acaba?",
        "acaba cromu açar mısın", "hadi Chrome aç lütfen!", "chrom acsana",
        "google chrome'u açsana", "lütfen, chorme acabilir misin?", "chromee acc",
        "gogle chrome aç", "gogle crome u ac",
        "chrome    u   acarmisin", "hemen chrome açıverir misin", "cHROMe açabilir misiniz",
    )),
    (Command("open_app", "spotify"), (
        "spotfy ac", "spotifyi ac", "spotify ı aç", "Spotify’ı açsana",
        "spotfyi açar mısın", "spotify'ı açıver", "acaba spotifyi açabilir misin",
        "spotfiy acalim", "spotify açmanı istiyorum", "lütfen spotıfy açın",
        "hadi bi zahmet spotifyi ac", "spotify uygulamasını açar mısın", "spotfy'i acc",
    )),
    (Command("open_app", "not defteri"), (
        "notdefterini ac", "not defterini açsana", "NOT   DEFTERİNİ  AÇAR MISIN?",
        "not defterı acabilirmisin", "not defetrini aç", "notepadi açsana",
        "not defteri açmanı istiyorum", "hadi notdefteri ac",
    )),
    (Command("open_app", "hesap makinesi"), (
        "hesap makinasını ac", "hesapmakinesi açarmısın", "hesap makinesni ac",
        "hesap makinaSI açsana", "calc ac", "hesap makinesini açıver",
    )),
    (Command("open_app", "dosya gezgini"), (
        "dosya gezginini açsana", "explorer açar mısın", "gezgini ac",
    )),
    (Command("open_app", "gorev yoneticisi"), ("gorev yoneticisini ac", "taskmgr açsana")),
    (Command("open_app", "ayarlar"), ("ayarlari ac", "ayarları açar mısın", "ayarlar acsana")),
    (Command("open_app", "vs code"), ("vscode'u ac", "vs code u aç", "visual studio code açarmısın")),
    (Command("open_app", "edge"), ("edge i ac", "microsoft edge'i açabilir misin")),
    (Command("open_app", "word"), ("wordü aç", "word u acsana", "word'ü açarmısın")),
    (Command("open_app", "excel"), ("Excel'i ac", "excell acarmisin")),
    (Command("open_app", "firefox"), ("firefoxu ac", "mozılla fırefox açar mısın")),
    (Command("open_app", "discord"), ("discor du ac", "dsicord ac", "discordu açabilir misin")),
    (Command("open_app", "telegram"), ("telegramı ac", "telegrm acsana")),
    (Command("open_app", "whatsapp"), ("whatsap ac", "whatsappı açsana")),
    (Command("open_app", "paint"), ("paint'i açıver", "mspaint acarmisin")),
    (Command("open_app", "steam"), ("steam i açsana", "steami acabilir misin")),
    (Command("open_app", "ornek program"), ("Örnek Program'ı açabilir misin?",)),
    (Command("open_url", "https://www.google.com"), (
        "google'ı aç", "google i ac", "googleı acsana", "gogle ac", "googel açarmısın",
        "gugıl aç", "taraciyiz aç", "tarayiciyi ac", "tarayıcıyi aç", "taryıcı aç",
        "tarayıcı aç", "tarayıcıyı açabilir misin?", "googlede tarayıcı aç", "internet aç",
        "googlede taraciyiz aç", "tarayıcıyı açıver", "hadi gogle'ı açsana",
    )),
    (Command("open_url", "https://www.youtube.com"), (
        "youtube'u ac", "youtub aç", "yt aç", "yutub acsana", "youtube u açarmısın",
        "YOUTUBE'U AÇABİLİR MİSİN", "youtbue ac", "youtubeyi açar mısın lütfen",
    )),
    (Command("open_url", "https://github.com"), ("githbu'ı ac", "github ı açsana")),
    (Command("open_url", "https://www.instagram.com"), ("instgram ac", "instagramı açsana")),
    (Command("open_url", "https://www.netflix.com"), ("netflxi ac", "netflix'i açıver")),
    (Command("open_url", "https://chatgpt.com"), ("chatgpt yi açsana",)),
    (Command("open_url", "https://mail.google.com"), ("gmaili acarmisin",)),
    (Command("open_url", "https://ornek.org/Aa?X=4&y=8"), ("ornek.org/Aa?X=4&y=8 açar mısın?",)),
    (Command("open_folder", "indirilenler"), (
        "indirilenleri ac", "indirlenleri açarmısın", "indirilenler klasörünü açıver",
        "indirilenler klasoru acsana", "indirilnler ac", "indirilenlerimi aç",
    )),
    (Command("open_folder", "belgeler"), (
        "belgelerimi ac", "belgeler klasorunu açsana", "belglere ac", "belgeleri açalım",
    )),
    (Command("open_folder", "masaustu"), ("masa ustunu ac", "masaüstü klasörünü açar mısın")),
    (Command("open_folder", "resimler"), ("resimlerimi aç", "resmler klasorunu ac", "resimelri ac")),
    (Command("open_folder", "videolar"), ("videolarımı aç", "videolari acarmisin")),
    (Command("open_folder", "muzik"), ("muzik klasorunu acsana", "müzik klasörü")),
    (Command("list_windows"), (
        "şuan hangi uygulama açık", "su an hangi program acik", "hangi uygulamalar aciklar",
        "su an pcde hangi uygualmalar acik", "şu an bilgisayarımda hangi pencereler açık?",
        "pc de ne acık", "bilgisayarda acik programlari listele", "açık programları söyle",
        "acik uygulamalari gosterirmisin", "açık pencereleri listeler misin", "hangi uygulma acik",
        "hadi açık uygulamaları göster", "neler açık şu an", "acik pencereleri goster",
        "şu anda hangi uygulamalar açık", "şuan hangi programlar çalışıyor",
        "bilgisayarda neler acik", "pc'de açık olan uygulamalar", "açık pencereleri söylesene",
        "şuan hangi uygulamalar acık", "hangi pencereler açıklar?", "su an hangi progarm acik",
    )),
    (Command("focus", "chrome"), ("chrome a geç", "chrome'a geçer misin", "chromeu one getir",
                                    "chrome penceresini göster", "chorme'u öne getirir misin")),
    (Command("focus", "spotify"), ("spotifyı goster", "spotfy'a gecsene", "spotify i öne getir")),
    (Command("focus", "raporum"), ("Raporum'a geçsene", "Raporum penceresini gösterir misin")),
    (Command("minimize", "*"), ("hepsini kucult", "masa ustunu goster", "tüm pencereleri küçültür müsün",
                                  "bütün pencereleri indir", "hepsini küçültsene")),
    (Command("minimize", "chrome"), ("chrome u kucult", "chromeu küçültürmüsün", "chorme küçültsene")),
    (Command("maximize", "spotify"), ("spotfy i buyut", "spotifyı büyütür müsün", "spotifyi buyutsene")),
    (Command("close_window", "chrome"), (
        "chromeu kapa", "chrome kapt", "chrome'u kapatır mısın", "chrome u kapatsana",
        "chrome kapatabilir misin", "chorme kapatırmısın", "chrome penceresini kapat",
    )),
    (Command("close_window", "not defteri"), ("notdefterini kapa", "not defterini kapatıver",
                                               "not defterini kaparmısın")),
    (Command("lock"), ("pc yi kilitle", "pc'yi kilitler misin", "bilgisayarı kilitlesene",
                       "bilgisayarımı kilitle", "pcyi kilitleyebilir misin")),
    (Command("web_search", "muhammed okbi"), (
        "googlede muhammed okbi aratırmısın", "google'da muhammed okbi arat",
        "şeker, googlede muhammed okbi ara",
        "googleda muhammed okbi ara", "google da muhammed okbi arar mısın",
        "googlda muhammed okbi araştır", "goglda muhammed okbi aratsana",
        "googel'da muhammed okbi aratir misin", "gugılda muhammed okbi ara",
        "goglede muhammed okbi ara", "muhammed okbi googla", "muhammed okbi googlela",
        "muhammed okbi'yi googlar mısın", "muhammed okbi araştırır mısın",
        "tarayıcıda muhammed okbi'yi arat", "internette muhammed okbi ara",
        "webde muhammed okbi arat", "muhammed okbi google'da aratır mısın",
        "hadi benim için muhammed okbi ara", "araştır muhammed okbi",
        "tarayicida muhammed okbi yaz", "muhammed okbi'yi arayabilir misin",
    )),
    (Command("web_search", "muhammed okbi kim"), (
        "googlede taraciyiz aç ve muhammed okbi kim yaz",
        "googlede muhammed okbi kim", "google'da muhammed okbi kim?",
        "muhammed okbi kim araştır", "internette muhammed okbi kim",
        "tarayıcıda muhammed okbi kim aratır mısın", "web de muhammed okbi kim",
        "google aç muhammed okbi kim ara", "google'ı aç ve muhammed okbi kim yazsana",
    )),
    (Command("web_search", "İzmir"), ("Google da İzmir'i ara", "tarayıcıda İzmir’i arat",
                                        "İzmir'i aratsana", "googlede İzmir yazar mısın")),
    (Command("web_search", "C++ & ÇİĞ Köfte"), ("gogle'da C++ & ÇİĞ Köfte ara!",)),
    (Command("web_search", "gogle spotfy taraciyiz"), ("googleda gogle spotfy taraciyiz ara",)),
    (Command("web_search", "A  B\nÇĞ"), ("google da A  B\nÇĞ arat",)),
    (Command("web_search", "tom ve jerry"), ("tom ve jerry ara", "googleda tom ve jerry ara")),
    (Command("web_search", "Dünya, Ay ve Güneş"), ("Dünya, Ay ve Güneş araştır",)),
    (Command("web_search", "Yapay zeka nedir"), ("goglda Yapay zeka nedir?", "Yapay zeka nedir googla")),
    (Command("web_search", "kara delik ne demek"), ("google'da kara delik ne demek",)),
    (Command("web_search", "Efes nerede"), ("tarayıcıda Efes nerede?",)),
    (Command("web_search", "Mars hakkında bilgi"), ("internette Mars hakkında bilgi",)),
    (Command("web_search", "Mars nerede"), ("Mars nerede Google'da?", "Chrome'da Mars nerede?")),
    (Command("web_search", "Google nedir"), ("Google nedir?", "Google'da Google nedir?")),
    (Command("web_search", "Tarkan kaç yaşında"), ("google da Tarkan kaç yaşında?",)),
    (Command("youtube", "lofi"), (
        "youtubeda lofi ac", "youtube'da lofi çal", "yt de lofi aç", "yutubda lofi cal",
        "youtubeda lofi arat", "youtube da lofi açar mısın", "youtub da lofi acsana",
        "yt lofi yaz", "yt'de lofi arar mısın?", "youtube aç lofi yaz", "lofi şarkısını çal",
        "lofi sarkisini acabilirmisin", "lofi şarkısı aç", "lofi şarkısını çalar mısın",
    )),
    (Command("youtube", "İzmir Marşı"), ("youtubeda İzmir Marşı'nı aç", "İzmir Marşı şarkısını aç")),
    (Command("youtube", "Şebnem Ferah"), ("yutubda Şebnem Ferah'ı ara",)),
    (Command("youtube", "Tom ve Jerry"), ("yt'de Tom ve Jerry aç",)),
    (Command("youtube", "Tarkan"), ("YouTube'da Tarkan şarkısını çal", "yt'de Tarkan şarkısını aç")),
    (Command("note", "Süt"), ("not al:Süt",)),
    (Command("note", "Yarın gel lütfen"), ("not defterine Yarın gel lütfen yaz",)),
    (Command("note", "5 dk sonra ekran görüntüsü al"), ("not al: 5 dk sonra ekran görüntüsü al",)),
    (Command("note", '"Spotify aç ve sesi kıs"'), ('not al: "Spotify aç ve sesi kıs"',)),
    (Command("type_text", "İzmir"), ("şunu yaz:İzmir",)),
    (Command("note", "Yarın Çay iç!"), (
        "not al: Yarın Çay iç!", "şunu not al Yarın Çay iç!", "not alır mısın: Yarın Çay iç!",
        "not defterine Yarın Çay iç! yaz", "notdefterine Yarın Çay iç! yazsana",
        "txt'ye Yarın Çay iç! yazıver", "txt ye Yarın Çay iç! yazar mısın",
    )),
    (Command("note", "Lütfen spotifyi ac ve bekle."), ("not al: Lütfen spotifyi ac ve bekle.",)),
    (Command("note", "Ekmek, süt ve çay"), ("not al Ekmek, süt ve çay", "not defterine Ekmek, süt ve çay yaz")),
    (Command("note", "ŞU  şeker\nGÖRÜŞÜRÜZ"), ("not al: ŞU  şeker\nGÖRÜŞÜRÜZ",)),
    (Command("note", "taraciyiz açar mısın acaba"), ("not al: taraciyiz açar mısın acaba",)),
    (Command("type_text", "Şeker ♥"), ("sunu yaz Şeker ♥", "şunu yazsana: Şeker ♥",
                                        "buraya Şeker ♥ yazarmısın", "buraya Şeker ♥ yazıver")),
    (Command("type_text", "iyi geceler!"), ("şunu yaz: iyi geceler!", "buraya iyi geceler! yazsana")),
    (Command("clipboard", "write", "Çığ ÖĞÜT"), ("şunu kopyalar mısın: Çığ ÖĞÜT", "sunu kopyala Çığ ÖĞÜT")),
    (Command("clipboard", "read"), ("panodakini oku", "panodakini söyler misin", "panoda ne var?",
                                     "panoyu okur musun", "panoda ne yazıyor")),
    (Command("volume", "up"), ("ses ac", "sesi açsana", "sesi artırır mısın", "sesi arttir",
                               "sesi biraz yükselt", "sesi biraz daha aç", "sesı acarmisin")),
    (Command("volume", "down"), ("ses kis", "sesi kısar mısın", "sesi azaltır mısın",
                                 "sesi biraz kis", "sesi dusur", "sesi kıssana", "sesı kısabilir misin")),
    (Command("volume", "mute"), ("sesi kapa", "sesi kapatsana", "sesi kapatırmısın",
                                 "sessize alır mısın", "sesi sessize al", "sessıze al", "sus bilgisayar")),
    (Command("volume", "35"), ("sesi %35 yap", "sesi 35% yapar mısın", "sesi yüzde 35 yapsana",
                               "ses % 35 yap", "sesi 035 yap")),
    (Command("volume", "0"), ("sesi 0 yapar mısın",)),
    (Command("volume", "100"), ("sesı yüzde 100 yap",)),
    (Command("media", "toggle"), (
        "müziği durdur", "muzigi durdurur musun", "müziği duraklatır mısın", "sarkiyi durdur",
        "muzik oynat", "şarkıyı oynatsana", "muzigi devam et", "müziği devam ettirir misin",
        "muzgi durdur", "şarkıyı duraklat", "muzigi durdr",
    )),
    (Command("media", "next"), ("sonraki sarki", "siradaki şarkı", "sonraki şarkıya geçer misin",
                                "sıradaki sarkiya gec", "sonraki parçaya geç")),
    (Command("media", "previous"), ("onceki sarki", "önceki şarkıya geç", "önceki parçaya geçsene")),
    (Command("screenshot"), ("ss alır mısın", "ss cek", "bi ss al", "ss alsana",
                              "ekran goruntusu cek", "ekran görüntüsünü alır mısın",
                              "ekran goruntusu alabilir misin", "ekranın fotoğrafını çek",
                              "ekran goruntusnu al", "ekran goruntusu ceksene", "screenshot al")),
    (Command("system_info", "battery"), ("şarjım kaç", "sarj yuzde kac", "pilim ne kadar",
                                           "pil yüzde kaç", "şarjı kaç", "pil durumu")),
    (Command("system_info", "time"), ("saat kac oldu", "saati söyler misin", "şuan saat kaç",
                                      "saat kac acaba", "hadi saat kaç söyle")),
    (Command("system_info", "date"), ("bugun tarih ne", "bugün günlerden ne", "bugun ayın kacı",
                                      "tarih ne", "ayın kaçı bugün", "bugün hangi gün")),
    (Command("system_info", "cpu"), ("cpu ne kadar dolu", "islemci kullanimi", "işlemci kullanımı kaç")),
    (Command("system_info", "ram"), ("ram kullanimi", "bellek ne kadar kullanılıyor", "ram durumu",
                                      "bilgisayar kasıyor mu")),
    (Command("system_info", "disk"), ("disk dolulugu", "disk kullanımı", "disk ne kadar dolu?",
                                       "diskte yer var mı", "hafıza doldu mu")),
    (Command("reminder", "5 dk", "su içmeyi"), ("5 dk sonra su içmeyi hatirlat", "5 dk sonra bana su içmeyi hatırlatır mısın")),
    (Command("reminder", "10dk", "Çay"), ("10dk sonra Çay hatırlatsana", "10dk sonra bana Çay hatrlat")),
    (Command("reminder", "yarım saat", "fırını kapat"), ("yarım saat sonra fırını kapat hatırlat",)),
    (Command("reminder", "yirmi beş dakika", "Ara ver"), ("yirmi beş dakika sonra Ara ver hatırlat",)),
    (Command("reminder", "2 saat"), ("2 saat sonra hatirlatirmisin",)),
    (Command("help"), ("neler yapabilirsin?", "ne yapabilirsin", "yardim et", "yardım",
                       "komutların neler", "pc de neler yapabilirsin", "yeteneklerin ne",
                       "bilgisayarda ne yapabilirsin", "komutlarin", "hadi komutları göster")),
)
QUESTIONS = (
    "dünyanın en yüksek dağı hangisi", "muhammed okbi kim", "Atatürk kimdir",
    "kuantum fiziği nedir", "yapay zeka ne demek", "Kapadokya nerede",
    "Tarkan kaç yaşında", "Ada Lovelace hakkında bilgi", "Türkiye'nin başkenti neresi",
    "Ankara nerde", "Ay neden parlak", "gökyüzü neden mavi", "yer çekimi nasıl çalışır",
    "en uzun nehir hangisi", "İstanbul ne zaman fethedildi", "bir yılda kaç gün var",
    "Mars nasıl bir gezegen", "evren kaç yaşında", "fotosentez nedir", "C++ nedir",
    "yarın hava nasıl", "ilk bilgisayarı kim yaptı", "Ay'a ilk kim çıktı", "ışık hızı ne kadar",
    "Mersin nerede", "Aydın nerede", "bugün hava nasıl", "göller nasıl oluşur",
)
MULTI = (
    ("spotify aç ve sesi kıs", [Command("open_app", "spotify"), Command("volume", "down")]),
    ("chrome u ac sonra youtubeda lofi ac", [Command("open_app", "chrome"), Command("youtube", "lofi")]),
    ("not defterini aç ve yarın markete git yaz", [Command("note", "yarın markete git")]),
    ("ss al ve indirilenleri aç", [Command("screenshot"), Command("open_folder", "indirilenler")]),
    ("google'ı aç ve Tom ve Jerry yaz", [Command("web_search", "Tom ve Jerry")]),
    ("tarayıcıyı aç ardından Ağaç Türleri yazar mısın", [Command("web_search", "Ağaç Türleri")]),
    ("google aç X ara", [Command("web_search", "X")]),
    ("google aç ve X'i arat", [Command("web_search", "X")]),
    ("googlede tarayıcı aç ve X yaz", [Command("web_search", "X")]),
    ("tarayiciyi ac daha sonra İzmir hava durumu arat", [Command("web_search", "İzmir hava durumu")]),
    ("Google aç, Türkçe öğren yazsana", [Command("web_search", "Türkçe öğren")]),
    ("google aç ve dünyada kaç ülke var", [Command("web_search", "dünyada kaç ülke var")]),
    ("youtub ac ve lofi yaz", [Command("youtube", "lofi")]),
    ("youtube aç ve X aç", [Command("youtube", "X")]),
    ("yt aç; Duman çal", [Command("youtube", "Duman")]),
    ("youtube aç sonra Tom ve Jerry aç", [Command("youtube", "Tom ve Jerry")]),
    ("youtube'u aç ve Pinhani ara", [Command("youtube", "Pinhani")]),
    ("not defteri aç, Şimdi süt ve ekmek al yaz", [Command("note", "Şimdi süt ve ekmek al")]),
    ("notdefterini ac sonra A  B yazsana", [Command("note", "A  B")]),
    ("chrome aç ve C++ dersleri yaz", [Command("web_search", "C++ dersleri")]),
    ("google aç ve Google nedir yaz", [Command("web_search", "Google nedir")]),
    ("google aç ve gogle spotfy ara", [Command("web_search", "gogle spotfy")]),
    ("yt aç ve Tarkan şarkısını aç", [Command("youtube", "Tarkan")]),
    ("not defteri aç ve google aç yaz", [Command("note", "google aç")]),
    ("not defterini aç ve Lütfen süt al yaz", [Command("note", "Lütfen süt al")]),
    ("chrome aç ve spotify aç", [Command("open_app", "chrome"), Command("open_app", "spotify")]),
    ("spotfy ac bir de sesi biraz ac", [Command("open_app", "spotify"), Command("volume", "up")]),
    ("chrome aç ardından discordu ac", [Command("open_app", "chrome"), Command("open_app", "discord")]),
    ("ss al,belgelerimi ac", [Command("screenshot"), Command("open_folder", "belgeler")]),
    ("sesi kapa; müziği durdur", [Command("volume", "mute"), Command("media", "toggle")]),
    ("ss cek ve pc yi kilitle", [Command("screenshot"), Command("lock")]),
    ("müziği durdur sonra spotifyı kapat", [Command("media", "toggle"), Command("close_window", "spotify")]),
    ("chrome aç ve chrome'u küçült", [Command("open_app", "chrome"), Command("minimize", "chrome")]),
    ("spotifyi buyut daha sonra sesi %35 yap", [Command("maximize", "spotify"), Command("volume", "35")]),
    ("ram kullanimi bir de cpu kullanimi", [Command("system_info", "ram"), Command("system_info", "cpu")]),
    ("saat kaç ve bugün günlerden ne", [Command("system_info", "time"), Command("system_info", "date")]),
    ("ne açık, hepsini küçült", [Command("list_windows"), Command("minimize", "*")]),
    ("ss al, ardından chrome u ac", [Command("screenshot"), Command("open_app", "chrome")]),
    ("not al: Ekmek ve çay sonra ss al", [Command("note", "Ekmek ve çay"), Command("screenshot")]),
    ("5 dk sonra Su hatırlat ve ss al", [Command("reminder", "5 dk", "Su"), Command("screenshot")]),
    ("spotify aç sonra 5 dk sonra hatırlat", [Command("open_app", "spotify"), Command("reminder", "5 dk")]),
    ("tom ve jerry ara ve sesi kıs", [Command("web_search", "tom ve jerry"), Command("volume", "down")]),
    ("chrome ac, spotfy aç ve ss al", [Command("open_app", "chrome"), Command("open_app", "spotify"),
                                      Command("screenshot")]),
    ("google aç ve Çay ara sonra sesi kıs", [Command("web_search", "Çay"), Command("volume", "down")]),
    ("ss al ve youtube aç ve lofi yaz", [Command("screenshot"), Command("youtube", "lofi")]),
    ("yardım; acik pencereler; saati söyle", [Command("help"), Command("list_windows"),
                                            Command("system_info", "time")]),
    ("spotifyı aç, müziği oynat ve sesi %40 yap", [Command("open_app", "spotify"),
                                                   Command("media", "toggle"), Command("volume", "40")]),
    ("googlede X ara ve youtube da Y aç", [Command("web_search", "X"), Command("youtube", "Y")]),
    ("spotify aç ardından hesap makinesini aç", [Command("open_app", "spotify"),
                                                 Command("open_app", "hesap makinesi")]),
    ("şu an ne açık bir de pil kaç", [Command("list_windows"), Command("system_info", "battery")]),
    ("sesi arttır sonra sonraki şarkı", [Command("volume", "up"), Command("media", "next")]),
    ("chrome aç, sonra 5dk sonra çay hatırlat", [Command("open_app", "chrome"), Command("reminder", "5dk", "çay")]),
    ("not defteri aç ve yarın saat 5'te çay iç yaz sonra sesi kapa",
     [Command("note", "yarın saat 5'te çay iç"), Command("volume", "mute")]),
    ("şunu kopyala: Çay, süt ve bal; panoyu oku", [Command("clipboard", "write", "Çay, süt ve bal"),
                                                  Command("clipboard", "read")]),
)
SMALL_TALK = (
    "uyu", "otur", "yat", "gel", "yanıma gel", "koş", "zıpla", "tırman", "şarkı söyle",
    "şarkı söyler misin", "karnını göster", "gerin", "esne", "yalan", "pati ver", "arkanı dön",
    "kelebek getir", "oyun oynayalım", "seni seviyorum", "nasılsın", "neden", "gerçekten mi",
    "sonra", "ne dedin", "benim adım X", "en sevdiğim renk mavi", "iyi geceler", "teşekkürler",
    "merhaba", "evet", "hayır", "pencereye tırman", "adın ne", "neden uykun var", "acıktın mı",
    "beni seviyor musun", "benim adım ne", "en sevdiğim renk ne", "senin adın ne", "ismin ne?",
    "sen kimsin", "kimsin", "nasilsin", "neredesin", "kaç yaşındasın", "sen nerede doğdun",
    "en sevdiğin renk ne", "kaç yaşındayım", "ben kimim", "beni hatırlıyor musun", "yorgun musun",
    "ne istiyorsun", "neden açsın?", "şimdi ne yapıyorsun", "nereden geldin", "ne yedin",
    "mama ister misin", "şarkı söylesene", "hadi bir şarkı söyle", "sarki soyler misin",
    "gozlerini acarmisin", "gözünü kapa", "agzini ac", "pati göster", "patilerini gösterir misin",
    "karnını göstersene", "kaslarını aç", "pencereye zıpla", "biraz uyu", "sonra ne", "peki sonra",
    "hadi yanıma gel", "gel ve otur", "koş sonra zıpla", "şeker iyi misin", "canın ne istiyor",
    "ne demek istedin", "neden ki", "sebebi ne", "ciddi misin", "senin için ne yapabilirim",
    "bugün nasılsın", "nerdesin", "beni tanıyor musun", "beni ne kadar seviyorsun", "seni kim yaptı",
    "ne zaman uyuyacaksın", "niye uyumuyorsun", "aç mısın", "acıktım", "sana bir şey soracağım",
    "sağ ol", "miyav", "görüşürüz", "bana bak", "gel buraya", "acaba uykun mu geldi?",
    "sahibin kim", "annen kim", "doğum günün ne zaman", "renklerin ne", "yaşın kaç",
    "kaç yaşın var", "sevgilin kim", "bana neden öyle bakıyon", "seni kapat", "seni aç",
)


REGRESSIONS = (
    ("hngi uygulamalr acik", [Command("list_windows")]),
    ("whatsappi acip sonra indirilenleri ac",
     [Command("open_app", "whatsapp"), Command("open_folder", "indirilenler")]),
    ("muzigi durdurrmisin", [Command("media", "toggle")]),
    ("gogle ac muhammed okbi kim diye ara", [Command("web_search", "muhammed okbi kim")]),
    ("chromu kapatip discordu acarmisin",
     [Command("close_window", "chrome"), Command("open_app", "discord")]),
    ("yutupta lofi müzik açıp sesi kısar mısın",
     [Command("youtube", "lofi müzik"), Command("volume", "down")]),
)


class NaturalLanguageTests(unittest.TestCase):
    def check_commands(self, text: str, expected: list[Command]) -> None:
        with self.subTest(text=text):
            self.assertEqual(parse_all(text), expected)
            self.assertEqual(parse(text), expected[0] if expected else None)

    def test_requests(self):
        for expected, sentences in REQUESTS:
            for sentence in sentences:
                self.check_commands(sentence, [expected])

    def test_questions(self):
        for question in QUESTIONS:
            self.check_commands(question + "?", [Command("web_search", question, extra="soru")])

    def test_multi(self):
        for text, expected in MULTI:
            self.check_commands(text, expected)

    def test_regressions(self):
        for text, expected in REGRESSIONS:
            self.check_commands(text, expected)

    def test_missing_letters_in_window_questions(self):
        for text in (
            "hagi prgramlar açık", "şu an hang pencerelr açık?", "pcde hngi uygulama ack",
            "aık progrmlar", "bilgisayarda nler açık", "hangi pencerler çalışyor",
            "açık uygulamalr hangleri", "ŞU AN HNGİ PROGRAMLR AÇI?",
        ):
            self.check_commands(text, [Command("list_windows")])

    def test_extra_letters_in_verbs(self):
        for text, expected in (
            ("şarkıyı duurdurur musun", Command("media", "toggle")),
            ("müziği duraklattırmısın", Command("media", "toggle")),
            ("muzigi durdurr musun", Command("media", "toggle")),
            ("şarkıyı oynnaatır mısın", Command("media", "toggle")),
            ("sesi azxaltır mısınız", Command("volume", "down")),
            ("sesi kıssarmısın", Command("volume", "down")),
            ("sesi kııısss", Command("volume", "down")),
            ("firefoxu aççar mısın", Command("open_app", "firefox")),
            ("telegramı kapattabilir misin", Command("close_window", "telegram")),
            ("açık pencereleri listteler misin", Command("list_windows")),
        ):
            self.check_commands(text, [expected])

    def test_search_endings(self):
        for text, expected in (
            ("Kutup yıldızı nerede diye aratır mısın", Command("web_search", "Kutup yıldızı nerede")),
            ("Google'da ÇİĞ  Köfte şeklinde ara", Command("web_search", "ÇİĞ  Köfte")),
            ("C++ dersleri olarak araştır", Command("web_search", "C++ dersleri")),
            ("tarayıcıyı aç ve İzmir'i yazarak ara", Command("web_search", "İzmir")),
            ("yt de Ege türküleri seklinde arat", Command("youtube", "Ege türküleri")),
            ("Hava durumu diye Google'da ara", Command("web_search", "Hava durumu")),
            ("youtube'da Sen Diye Bir Şey ara", Command("youtube", "Sen Diye Bir Şey")),
            ('Google’da "Yazarak" ara', Command("web_search", '"Yazarak"')),
        ):
            self.check_commands(text, [expected])

    def test_linked_verbs(self):
        for text, expected in (
            ("Excel'i açıp da belgeleri aç",
             [Command("open_app", "excel"), Command("open_folder", "belgeler")]),
            ("Steam'i açtıktan sonra sesi azalt",
             [Command("open_app", "steam"), Command("volume", "down")]),
            ("discordu kapattiktan sonra paint aç",
             [Command("close_window", "discord"), Command("open_app", "paint")]),
            ("Google'da Ada Lovelace diye arayıp ss al",
             [Command("web_search", "Ada Lovelace"), Command("screenshot")]),
            ("not defterini açıp Çay ve süt yazıp sesi aç",
             [Command("note", "Çay ve süt"), Command("volume", "up")]),
            ("buraya Günaydın! yazıp da saati söyle",
             [Command("type_text", "Günaydın!"), Command("system_info", "time")]),
            ("müziği durdurup sesi düşürdükten sonra Spotify'ı kapat",
             [Command("media", "toggle"), Command("volume", "down"), Command("close_window", "spotify")]),
            ("Chrome'u küçültüp, ardından Word'e geç",
             [Command("minimize", "chrome"), Command("focus", "word")]),
            ("yt açıp Caz çalıp sesi %20 yap", [Command("youtube", "Caz"), Command("volume", "20")]),
            ("ss aldıktan sonra 3 dk sonra çayı hatırlat",
             [Command("screenshot"), Command("reminder", "3 dk", "çayı")]),
        ):
            self.check_commands(text, expected)

    def test_link_and_typo_guards(self):
        self.check_commands("şunu yaz: Chrome açıp sesi kıs", [Command("type_text", "Chrome açıp sesi kıs")])
        self.check_commands("not defterine Olduğu gibi diye yaz", [Command("note", "Olduğu gibi diye")])
        self.check_commands("müziği durdurma", [])
        self.check_commands("discordu kapatıp", [])

    def test_long_sequence(self):
        self.check_commands(" ve ".join(["ss al"] * 40), [Command("screenshot")] * 40)

    def test_small_talk(self):
        for sentence in SMALL_TALK:
            self.check_commands(sentence, [])

    def test_ambiguous_or_invalid(self):
        for text in ("aç", "arat", "yazsana", "şunu yaz:", "sesi %105 yap", "kapatır mısın",
                     "bi şey aç", "onu kapat", "hepsini kapat", "uygulama aç", "pencereyi kapat",
                     "googlede ara", "youtube'da ara", "pc yi kapat", "chrome'u açma", "spotify kapatma",
                     "şunu kopyala:", "not al:", "0 dk sonra hatırlat", "ekranı kapat"):
            self.check_commands(text, [])

    def test_parse_has_no_io(self):
        for name in ("_start_apps", "_shortcut", "_win", "execute"):
            self.enterContext(patch.object(pc, name, side_effect=AssertionError(name)))
        self.check_commands("Örnek Program aç ve ss al", [Command("open_app", "ornek program"),
                                                         Command("screenshot")])
        self.check_commands("taraciyiz aç ve KEDİ yaz", [Command("web_search", "KEDİ")])


class ParseTests(unittest.TestCase):
    def test_commands(self):
        for expected, sentences in EXAMPLES:
            for sentence in sentences:
                with self.subTest(text=sentence):
                    self.assertEqual(parse(sentence), expected)
                    self.assertEqual(parse_all(sentence), [expected])

    def test_chat(self):
        for sentence in CHAT:
            with self.subTest(text=sentence):
                self.assertIsNone(parse(sentence))
                self.assertEqual(parse_all(sentence), [])

    def test_out_of_scope(self):
        for sentence in ("bilgisayarı kapat", "PC'yi kapat", "bilgisayarı yeniden başlat",
                         "zamanlayıcıyı iptal et", "sesi %101 yap", "0 dakika sonra hatırlat",
                         "file:///C:/abc aç", "javascript:alert(1) aç", "ftp://example.org aç",
                         r"C:\deneme.exe aç", "cmd /c echo merhaba aç", "chrome & calc aç"):
            with self.subTest(text=sentence):
                self.assertIsNone(parse(sentence))
                self.assertEqual(parse_all(sentence), [])


class ReadOnlyTests(unittest.TestCase):
    def test_real_windows_and_info(self):
        for kind, arg in [("list_windows", ""), ("help", "")] + [
            ("system_info", key) for key in ("time", "date", "battery", "ram", "cpu", "disk")
        ]:
            with self.subTest(kind=kind, arg=arg):
                result = execute(Command(kind, arg))
                self.assertIsInstance(result, Result)
                self.assertTrue(result.reply)
                self.assertFalse(result.needs_confirm)
                self.assertNotIn("Patim yetişmedi", result.reply)

    def test_real_reminder(self):
        result = execute(parse("5 dakika sonra bana su içmeyi hatırlat"))
        self.assertIsInstance(result, Result)
        self.assertEqual(result.later, (300.0, "Hatırlatma: su içmek! ♥"))
        self.assertEqual(result.reply, "Tamam, 5 dakika sonra hatırlatırım ♥")

    def test_duration(self):
        for text, seconds in (("10 sn", 10), ("iki dakika", 120), ("beş dk", 300),
                              ("on saniye", 10), ("bir saat", 3600), ("yarım saat", 1800),
                              ("yirmi beş dakika", 1500), ("15dk", 900)):
            with self.subTest(duration=text):
                result = execute(parse(f"{text} sonra hatırlat"))
                self.assertEqual(result.later[0], seconds)
                self.assertTrue(result.later[1])

    def test_unknown(self):
        self.assertIsNone(execute(Command("timer_cancel")).later)
        self.assertIsInstance(execute(Command("unknown")), Result)

    def test_cpu_calculation(self):
        with patch.object(pc, "_cpu_sample", side_effect=[(20, 100), (50, 200)]), \
             patch.object(pc.time, "sleep") as sleep:
            self.assertIn("%70", execute(Command("system_info", "cpu")).reply)
            sleep.assert_called_once_with(0.3)


class LaunchTests(unittest.TestCase):
    @patch.object(pc.webbrowser, "open", return_value=True)
    def test_browse(self, browser):
        for query, base in (("Şeker & Çay", "https://www.google.com/search?q="),
                            ("C++ / Türkçe", "https://www.youtube.com/results?search_query=")):
            kind = "youtube" if "youtube" in base else "web_search"
            execute(Command(kind, query))
            browser.assert_called_with(base + quote_plus(query))
        execute(parse("x.com/AbC aç"))
        browser.assert_called_with("https://x.com/AbC")

    @patch.object(pc.webbrowser, "open")
    def test_invalid_url_at_execution(self, browser):
        for url in ("ftp://example.org", "javascript:alert(1)", "file:///C:/a", "https://",
                    "https://[", "https://a@example.com", "https://a.com\\b", "a.com\nfoo"):
            execute(Command("open_url", url))
        browser.assert_not_called()

    @patch.object(os, "startfile")
    def test_builtin_applications(self, start):
        with patch.object(Path, "is_file", return_value=True):
            for name, exe in (("not defteri", "notepad.exe"), ("hesap makinesi", "calc.exe"),
                              ("paint", "mspaint.exe"), ("gorev yoneticisi", "Taskmgr.exe"),
                              ("dosya gezgini", "explorer.exe")):
                execute(Command("open_app", name))
                path = Path(start.call_args.args[0])
                self.assertTrue(path.is_absolute())
                self.assertEqual(path.name, exe)
            execute(parse("ayarları aç"))
            start.assert_called_with("ms-settings:")

    @patch.object(os, "startfile")
    def test_shortcuts(self, start):
        root = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
        chrome = root / "Google Chrome.lnk"
        custom = root / "Araçlar/Örnek Program.url"
        with patch.object(pc, "_start_apps", return_value={}), \
             patch.object(Path, "rglob", return_value=[chrome, custom, root / "Kedi.bat"]) as scan, \
             patch.object(Path, "is_file", return_value=True), \
             patch.object(Path, "read_bytes", return_value=b"[InternetShortcut]\nURL=https://example.org"):
            execute(parse("Chrome aç"))
            start.assert_called_with(str(chrome))
            self.assertEqual(scan.call_count, 2)
            execute(parse("ornek prgram aç"))
            start.assert_called_with(str(custom))
            result = execute(parse("kedi aç"))
            self.assertIn("bulamadım", result.reply)
            self.assertEqual(start.call_count, 2)

    @patch.object(os, "startfile")
    def test_non_http_shortcut(self, start):
        with patch.object(pc, "_shortcut", return_value=Path("Yerel.url")), \
             patch.object(Path, "read_bytes", return_value=b"[InternetShortcut]\nURL=file:///C:/test.exe"):
            result = execute(parse("Yerel aç"))
            self.assertIn("açamam", result.reply)
            start.assert_not_called()

    @patch.object(os, "startfile")
    def test_redirected_folder(self, start):
        path = Path("C:/OneDrive/Masaüstü")
        with patch.object(pc, "_known_folder", return_value=path) as folder:
            execute(parse("masaüstünü aç"))
            folder.assert_called_once_with("masaustu")
            start.assert_called_once_with(str(path))

    @patch.object(os, "startfile")
    def test_note(self, start):
        root = Path("C:/Belgeler")
        file = root / "Şeker Notları/not_2026-01-04.txt"
        opened = mock_open()
        with patch.object(pc, "_known_folder", return_value=root) as folder, \
             patch.object(pc, "datetime") as clock, patch.object(Path, "mkdir", autospec=True) as mkdir, \
             patch.object(Path, "open", opened):
            clock.now.return_value = datetime(2026, 1, 4, 3, 2, 1)
            result = execute(parse("not al Şeker & Süt!"))
            self.assertEqual(result.reply, "Not aldım ♥")
            folder.assert_called_once_with("belgeler")
            mkdir.assert_called_once_with(file.parent, parents=True, exist_ok=True)
            opened.assert_called_once_with("a", encoding="utf-8")
            opened().write.assert_called_once_with("[03:02:01] Şeker & Süt!\n")
            start.assert_called_once_with(str(pc._system_app("not defteri")), arguments=f'"{file}"')

    @patch.object(os, "startfile")
    def test_screenshot(self, start):
        root = Path("C:/Resimler")
        with patch.object(pc, "_known_folder", return_value=root) as folder, \
             patch.object(pc, "datetime") as clock, patch.object(Path, "mkdir"), \
             patch("PIL.ImageGrab.grab") as grab:
            clock.now.return_value = datetime(2026, 1, 4, 3, 2, 1)
            result = execute(parse("ss al"))
            folder.assert_called_once_with("resimler")
            grab.assert_called_once_with(all_screens=True)
            expected = root / "Şeker/ekran_20260104_030201.png"
            grab.return_value.__enter__.return_value.save.assert_called_once_with(expected)
            self.assertIn(expected.name, result.reply)
            start.assert_not_called()

    @patch.object(os, "startfile", side_effect=OSError)
    def test_error_reply(self, start):
        self.assertIn("miyav", execute(parse("ayarları aç")).reply)
        start.assert_called_once()


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.win = self.enterContext(patch.object(pc, "_win")).return_value
        self.win.enum_proc.side_effect = lambda callback: callback
        self.win.GetWindowLongW.return_value = 0
        self.win.IsIconic.return_value = False
        self.win.GetForegroundWindow.return_value = 10
        self.windows = [pc._Window(10, 100, "chrome", "Haberler"),
                        pc._Window(11, 110, "chrome", "Raporum"),
                        pc._Window(12, 120, "Spotify", "Müzik")]
        self.enterContext(patch.object(pc, "_pid", side_effect=lambda h: 10 * h))
        self.enterContext(patch.object(pc, "_previous", None))

    def test_filter_and_group(self):
        titles = {10: "Başlık", 11: "Sekme", 12: "Müzik", 13: "tk", 14: "",
                  15: "Araç", 16: "Gizli", 17: "Şeker", 18: "Metin"}
        processes = {100: "chrome", 110: "chrome", 120: "Spotify", 170: "pythonw", 180: "notepad"}

        def enum(visit, param):
            return all(visit(hwnd, param) for hwnd in titles)

        def get_text(hwnd, buf, length):
            buf.value = titles[hwnd]
            return len(buf.value)

        self.win.EnumWindows.side_effect = enum
        self.win.GetWindowTextLengthW.side_effect = lambda h: len(titles[h])
        self.win.GetWindowTextW.side_effect = get_text
        self.win.IsWindowVisible.side_effect = lambda h: h != 16
        self.win.GetWindowLongW.side_effect = lambda h, _: 0x80 if h == 15 else 0
        with patch.object(pc, "_process", side_effect=processes.get), patch.object(os, "getpid", return_value=999):
            result = execute(Command("list_windows"))
        self.assertEqual(result.reply, "Şu an açık: Chrome (2 pencere), Spotify, Not Defteri ♥")

    def test_process_handle_released(self):
        self.win.OpenProcess.return_value = 77
        self.win.QueryFullProcessImageNameW.return_value = False
        self.assertEqual(pc._process(10), "")
        self.win.CloseHandle.assert_called_once_with(77)

    def test_confirmation_before_windows_calls(self):
        for text in ("bilgisayarı kilitle", "chrome'u kapat", "not defterini kapat"):
            result = execute(parse(text))
            self.assertTrue(result.needs_confirm)
            self.assertIn("(evet/hayır)", result.reply)
        pc._win.assert_not_called()

    def test_lock_confirmed(self):
        result = execute(parse("bilgisayarı kilitle"), confirmed=True)
        self.win.LockWorkStation.assert_called_once_with()
        self.assertFalse(result.needs_confirm)

    def test_close_only_first_matching_window(self):
        with patch.object(pc, "_windows", return_value=self.windows):
            result = execute(parse("Chrome'u kapat"), confirmed=True)
        self.assertFalse(result.needs_confirm)
        self.win.PostMessageW.assert_called_once_with(10, 0x10, 0, 0)

    def test_missing_window(self):
        with patch.object(pc, "_windows", return_value=self.windows):
            result = execute(parse("discord'u kapat"), confirmed=True)
        self.assertIn("bulamadım", result.reply)
        self.win.PostMessageW.assert_not_called()

    def test_minimize_maximize(self):
        with patch.object(pc, "_windows", return_value=self.windows):
            execute(parse("chrome'u küçült"))
            execute(parse("Spotify'ı büyüt"))
            execute(parse("masaüstünü göster"))
        self.assertEqual(self.win.ShowWindow.call_args_list,
                         [call(10, 6), call(12, 3), call(10, 6), call(11, 6), call(12, 6)])

    def test_focus_title_and_detach(self):
        self.win.IsIconic.return_value = True
        self.win.GetForegroundWindow.side_effect = [1, 1, 11]
        self.win.GetWindowThreadProcessId.return_value = 5
        self.win.GetCurrentThreadId.return_value = 6
        with patch.object(pc, "_windows", return_value=self.windows):
            execute(parse("Raporum'a geç"))
        self.win.ShowWindow.assert_called_once_with(11, 9)
        self.win.SetForegroundWindow.assert_called_with(11)
        self.assertEqual(self.win.AttachThreadInput.call_args_list, [call(6, 5, True), call(6, 5, False)])

    def test_volume_percent(self):
        execute(parse("sesi %50 yap"))
        keys = self.win.keybd_event.call_args_list
        self.assertEqual(keys, [call(0xAE, 0, 1, 0), call(0xAE, 0, 3, 0)] * 50 +
                         [call(0xAF, 0, 1, 0), call(0xAF, 0, 3, 0)] * 25)

    def test_media_and_volume_keys(self):
        for text, vk in (("önceki şarkı", 0xB1), ("sonraki şarkı", 0xB0), ("müziği durdur", 0xB3),
                         ("sesi aç", 0xAF), ("sesi kıs", 0xAE), ("sessize al", 0xAD)):
            self.win.keybd_event.reset_mock()
            execute(parse(text))
            self.assertEqual(self.win.keybd_event.call_args_list, [call(vk, 0, 1, 0), call(vk, 0, 3, 0)])

    def test_unicode_and_delay(self):
        self.win.SendInput.return_value = 6
        with patch.object(pc.threading, "Timer") as timer, patch.object(os, "getpid", return_value=999):
            pc.remember_foreground()
            execute(parse("şunu yaz: Ş🐾"))
            timer.return_value.start.assert_called_once()
            delay, send = timer.call_args.args
            self.assertEqual(delay, 0.4)
            self.win.SendInput.assert_not_called()
            send()
        count, events, size = self.win.SendInput.call_args.args
        self.assertEqual(size, 40 if ct.sizeof(ct.c_void_p) == 8 else 28)
        self.assertEqual(count, 6)
        self.assertEqual([e.data.keyboard.scan for e in events], [350, 350, 0xD83D, 0xD83D, 0xDC3E, 0xDC3E])
        self.assertEqual([e.data.keyboard.flags for e in events], [4, 6] * 3)

    def test_do_not_type_if_focus_changes(self):
        self.win.GetForegroundWindow.side_effect = [10, 10, 12]
        with patch.object(os, "getpid", return_value=999):
            pc.remember_foreground()
            self.assertFalse(pc.type_into_previous_window("Deneme"))
        self.win.SendInput.assert_not_called()

    def test_read_clipboard(self):
        block = ct.create_unicode_buffer("ü" * 201)
        self.win.GlobalLock.return_value = ct.addressof(block)
        self.win.GlobalSize.return_value = ct.sizeof(block)
        result = execute(parse("panoda ne var"))
        self.assertEqual(result.reply, "ü" * 199 + "…")
        self.win.GetClipboardData.assert_called_once_with(13)
        self.win.GlobalUnlock.assert_called_once()
        self.win.CloseClipboard.assert_called_once()

    def test_write_clipboard(self):
        block = ct.create_unicode_buffer(32)
        self.win.GlobalAlloc.return_value = 100
        self.win.GlobalLock.return_value = ct.addressof(block)
        execute(parse("şunu kopyala: Süt ♥"))
        self.assertEqual(block.value, "Süt ♥")
        self.win.SetClipboardData.assert_called_once_with(13, 100)
        self.win.GlobalFree.assert_not_called()
        self.win.CloseClipboard.assert_called_once()

    def test_clipboard_release_on_error(self):
        self.win.GlobalAlloc.return_value = 123
        self.win.GlobalLock.return_value = None
        self.assertIn("miyav", execute(parse("şunu kopyala: Şeker")).reply)
        self.win.GlobalFree.assert_called_once_with(123)
        self.win.EmptyClipboard.assert_not_called()
        self.win.CloseClipboard.assert_called_once()


if __name__ == "__main__":
    unittest.main()


