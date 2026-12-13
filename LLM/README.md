# Şeker — yapay zekâ (LLM) için proje rehberi

Bu klasör, projede çalışacak bir yapay zekâ asistanının (Claude, Codex, ChatGPT…) hızlıca bağlam edinmesi için var.

## Proje nedir?
Windows masaüstünde dolaşan, her zaman üstte duran, tıklanabilen ve sürüklenebilen bir masaüstü kedisi (Şeker).
Tek dosyalık Python/Tkinter uygulaması: `seker.pyw`.

## Dosya haritası
| Yol | Ne işe yarar |
|---|---|
| `seker.pyw` | Uygulamanın tamamı (çizim, davranış, fizik, menü, medya okuma, kelebek) |
| `sprites/base/` | Kedinin kullandığı kareler (`{anim}_{k}.png`) + `sprites.json` (w, h, cx) |
| `yeni_cizimler/*.png` | Codex'e çizdirilen sprite sayfaları (düz #00FF00 yeşil zemin, 272 px hücre) |
| `LLM/CODEX_CIZIM_PROMPTLARI.md` | Codex/ChatGPT'ye çizim yaptırmak için ana stil + sayfa sayfa promptlar |
| `tools/extract_sprites.py` | Orijinal WhatsApp fotoğraflarından parça kesme (eski yöntem) |
| `tools/build_sprites.py` | Fotoğraf parçalarından `sprites/base` üretir (eski yöntem; base'i siler!) |
| `tools/import_chatgpt.py` | `yeni_cizimler/` sayfalarını keser, renklerini walk'a eşitler, ölçekler, `sprites/base`'e yazar |
| `ayarlar.json` | Kullanıcı ayarları (boyut, kedi sayısı, "benle uğraşmasın", oyun modu) |

## Çizim akışı
1. `LLM/CODEX_CIZIM_PROMPTLARI.md` içindeki ANA STİL + sayfa promptu Codex'e verilir.
2. Çıkan PNG `yeni_cizimler/<sayfa>.png` olarak kaydedilir (adlar `tools/import_chatgpt.py` içindeki `SHEETS`).
3. `python tools/import_chatgpt.py` çalıştırılır, sonra kedi yeniden başlatılır.
   - `build_sprites.py` çalıştırılırsa importer mutlaka tekrar çalıştırılmalı.

## Davranış kuralları (kullanıcının istekleri)
- Kedi çoğunlukla dinlenir (hareket oranı ~%10); ani kalkma yok, geçişler eriyerek.
- Fotoğraftan kesilmiş pozlar, kutu, mama, oyuncak gibi eşyalar kullanılmaz; sadece çizim kareleri.
- Gözler açık mavi. Bütün sayfalar aynı renk tonunda (importer eşitler).
- Kızma/küsme yok; çok tıklanınca sırt üstü sevgi ister. Fareyle başı/karnı sevilebilir.
- Menüdeki ("Ne yapsın?") her hareketi kedi kendi kendine de yapar (`Cat.actions()` + `free_will()`).
- Şarkı çalarken ara sıra tek balonda "♪ Şarkı — Sanatçı" + o anki söz (lrclib.net) gösterir.
- Tam ekran oyun ya da "Oyun modu" açıkken köşeye gidip uyur, balon çıkarmaz.
- "Benle uğraşmasın" açıkken fareye pati atmaz, avlanmaz, yanına gelmez.

## Windows .exe derleme
Kullanıcı açıkça **"derle"** demeden derleme/GitHub'a gönderme yapılmaz.
```
pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name Seker --icon seker.ico --add-data "sprites/base;sprites/base" --exclude-module scipy seker.pyw
```
Çıktı `dist/Seker.exe`; ayarlar exe'nin yanında `ayarlar.json` olarak tutulur.
