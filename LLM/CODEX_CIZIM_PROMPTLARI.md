# Şeker için ChatGPT çizim promptları

## Nasıl kullanılır
1. ChatGPT'de **yeni bir sohbet** aç. Hepsini aynı sohbette çizdir ki kedi her sayfada aynı kalsın.
2. `şeker` klasöründeki fotoğraflardan **"WhatsApp Image 2026-12-13 at 8.17.25 PM.jpeg"** dosyasını (koşan/yürüyen kediler) sohbete ekle.
3. Önce aşağıdaki **1. mesajı (ANA STİL)** gönder.
4. Sonra **2. mesajdaki sayfaları teker teker** iste: her seferinde bir tanesini kopyalayıp gönder.
5. Her resmi indir ve **verilen dosya adıyla** bu klasöre kaydet: `C:\Users\LİA\Desktop\şeker\yeni_cizimler\`
   (ör. `walk.png`, `sit_down.png` ...). En azından `walk.png` mutlaka olsun, ölçek ona göre ayarlanıyor.
6. Bitince bana "çizimler hazır" de. Ben içeri alırım, ya da şu komut çalıştırılabilir:
   `python tools\import_chatgpt.py`

Bir sayfa kötü çıkarsa aynı mesajı tekrar gönderip "aynı kedi, daha tutarlı, kareler aynı boyutta" diye düzelttir.
Arka plan **düz yeşil (#00FF00)** olmalı. Şeffaf arka plan isteme, ChatGPT onu çoğu zaman bozuyor; yeşili ben temizliyorum.

---

## 1. mesaj: ANA STİL (önce bunu gönder)

```
I am making a desktop pet game. Use the attached image ONLY as the character reference.
From now on, every image you make in this chat is a SPRITE SHEET of this exact same cat.

CHARACTER (keep identical in every frame and every sheet):
- Breed/look: Scottish Fold kitten-adult cat with SIAMESE / seal-point coloring.
- Body: warm cream / light beige fur, soft and fluffy, chubby round body, short legs.
- Points: dark chocolate-brown face mask, dark brown folded ears, dark brown paws/legs, long dark brown tail.
- Ears: small, FOLDED forward and down (Scottish Fold), never pointy.
- Eyes: big round LIGHT SKY-BLUE eyes (#8FD3FF), clear and bright, small dark pupil, one tiny white highlight.
- Nose: small dark brown; short white whiskers.
- Proportions: same head size, same body length, same tail length in every frame.

ART STYLE:
- High-quality modern 2D PIXEL ART, like a polished indie game (Stardew Valley / Celeste quality).
- Crisp hard pixel edges, NO blur, NO anti-aliasing halo, NO glow, NO soft shadow.
- Clean 1-pixel dark brown outline (#42291F) around the whole cat silhouette.
- Soft cel shading inside the body: 3-4 tones of cream, 3 tones of brown.
- Side view, camera at the cat's eye level. The cat faces RIGHT unless I say otherwise.

SHEET RULES (very important):
- Background: ONE flat solid pure green color #00FF00 everywhere. No gradient, no floor,
  no ground line, no shadow under the cat, no text, no numbers, no frame borders, no grid lines.
- Frames are placed in ONE horizontal row, left to right, in animation order.
- Every frame is the same size square cell, the cat is the SAME SCALE in every frame,
  and the cat's feet touch the SAME invisible baseline in every frame.
- Leave clear green space between frames; frames must not touch or overlap.
- Nothing else in the image: no props, no food bowls, no toys, no boxes, no butterflies.
- Animation must be SMOOTH: each frame changes only a little from the previous one.

Reply "ready" and wait for my sheet requests.
```

---

## 2. Sayfa istekleri (her birini ayrı mesaj olarak gönder)

### walk.png — yürüme döngüsü (EN ÖNEMLİSİ)
```
Sheet "walk": a seamless, slow, relaxed WALK CYCLE, 8 frames, facing right.
Classic 4-beat cat walk: legs move in diagonal pairs, back stays level, head bobs very slightly,
tail held low and gently curved, swaying a little. Frame 8 must loop perfectly back into frame 1.
Same scale and baseline in all 8 frames. Flat #00FF00 background.
```

### idle_sit.png — oturarak bekleme (göz kırpma)
```
Sheet "idle_sit": the cat SITTING calmly, body in 3/4 side view facing right, tail wrapped around the front paws.
6 frames of a subtle idle loop: 1 eyes open, 2 eyes open + tiny breath in, 3 eyes half closed,
4 eyes closed (blink), 5 eyes half open, 6 eyes open + ear twitch.
The body must stay in exactly the same place; only eyes, chest and tail tip move slightly.
Same scale and baseline. Flat #00FF00 background.
```

### sit_down.png — ayaktan oturmaya geçiş
```
Sheet "sit_down": smooth transition from STANDING to SITTING, facing right, 6 frames.
1 standing on 4 legs (same pose as walk frame 1), 2 weight shifts backward, 3 hips start lowering,
4 hips almost on the ground, front legs straight, 5 sitting, tail starts wrapping,
6 fully sitting like frame 1 of "idle_sit". Very gradual, no sudden jump between frames.
Same scale and baseline. Flat #00FF00 background.
```
(Ters çevrilmiş hali otomatik olarak "ayağa kalkma" animasyonu olur, ayrıca çizdirmeye gerek yok.)

### lie_down.png — oturmaktan çöreklenmeye geçiş
```
Sheet "lie_down": smooth transition from SITTING to a cozy "LOAF" lying pose, facing right, 6 frames.
1 sitting (like idle_sit frame 1), 2 front paws step forward, 3 chest lowers,
4 belly touches the ground, 5 paws tuck under the chest, 6 full loaf: round bread-like shape,
paws hidden, tail wrapped along the body, eyes half closed.
Same scale and baseline. Flat #00FF00 background.
```

### loaf.png — çörek pozunda nefes
```
Sheet "loaf": the cat in the LOAF lying pose (like lie_down frame 6), facing right, 4 frames of a calm
breathing loop: body rises and falls very slightly, slow blink on frame 3. Body stays in place.
Same scale and baseline. Flat #00FF00 background.
```

### sleep.png — uyuma
```
Sheet "sleep": the cat SLEEPING curled up in a round ball, nose tucked into the tail, eyes closed,
facing right, 4 frames of a slow breathing loop (body swells a tiny bit and back), ears relaxed.
No "Z" letters. Same scale and baseline. Flat #00FF00 background.
```

### groom.png — yalanma
```
Sheet "groom": the cat SITTING and GROOMING, facing right, 6 frames loop:
1 lifts right front paw, 2 licks the paw (small pink tongue), 3 licks again, 4 wipes the paw over the face/ear,
5 wipes again, 6 paw back down. Eyes closed while licking. Body stays in place.
Same scale and baseline. Flat #00FF00 background.
```

### stretch.png — gerinme
```
Sheet "stretch": the cat doing a full-body STRETCH, facing right, 6 frames:
1 standing, 2 front paws slide forward, 3 chest low and rear up high (play-bow stretch), toes spread,
4 holds the stretch with eyes closed, 5 rises back, 6 standing again like frame 1.
Same scale and baseline. Flat #00FF00 background.
```

### yawn.png — esneme
```
Sheet "yawn": the cat SITTING and YAWNING, facing right, 5 frames:
1 sitting eyes open, 2 eyes closing mouth opening a little, 3 BIG yawn mouth wide open with pink tongue,
4 mouth closing, 5 sitting relaxed eyes half open. Body stays in place.
Same scale and baseline. Flat #00FF00 background.
```

### turn.png — yön değiştirme
```
Sheet "turn": the cat STANDING and TURNING AROUND, 5 frames:
1 standing facing right (side view), 2 three-quarter view turning toward the viewer,
3 facing the viewer (front view), 4 three-quarter view turning to the left, 5 standing facing LEFT (side view).
Same scale and baseline. Flat #00FF00 background.
```

### run.png — koşma
```
Sheet "run": a smooth playful RUN / GALLOP cycle, 6 frames, facing right.
Body stretches and gathers, all four paws off the ground in one frame, tail streaming behind.
Frame 6 loops into frame 1. Same scale and baseline. Flat #00FF00 background.
```

### jump.png — zıplama
```
Sheet "jump": the cat JUMPING UP onto a ledge, facing right, 6 frames:
1 crouch ready, 2 push off, 3 rising with front paws reaching up, 4 top of the jump body stretched,
5 front paws landing, 6 landed and crouched.
Same scale. Flat #00FF00 background.
```

### held.png — kucakta tutulma
```
Sheet "held": the cat being HELD UP by the scruff, viewed from the side, relaxed and slightly grumpy,
legs dangling down, tail hanging, 3 frames of gentle swinging (left, center, right).
Same scale. Flat #00FF00 background.
```

### happy.png — sevilince
```
Sheet "happy": the cat SITTING and very HAPPY after being petted, facing right, 4 frames loop:
eyes closed in a happy curve ^ ^, a little head tilt, tail tip curling, maybe a small pink blush.
No hearts, no text. Body stays in place. Same scale and baseline. Flat #00FF00 background.
```

### back_watch.png — sırtı dönük oturup ekranı izleme
```
Sheet "back_watch": the cat SITTING seen FROM BEHIND (back view), looking at something in front of it,
tail curled on the ground beside it, 4 frames loop: ears twitch, head tilts slightly left, then right, tail tip flicks.
Body stays in place. Same scale and baseline as "walk". Flat #00FF00 background.
```

### swat.png — fareye pati atma
```
Sheet "swat": the cat SITTING and SWATTING playfully at something in the air in front of it, facing right, 6 frames:
1 sitting alert, eyes wide, 2 raises right front paw, 3 quick swipe forward (paw extended, motion pose),
4 paw back, 5 second quick swipe, 6 back to sitting. Same scale and baseline as "walk". Flat #00FF00 background.
```

### angry.png — sinirlenme
```
Sheet "angry": the cat getting ANNOYED, facing right, 5 frames:
1 standing with ears flattening, 2 fur slightly puffed, back arched, 3 full arched back puffed tail, mouth open hissing (small fangs),
4 still hissing, 5 calming down, grumpy face. Cartoon style, not scary. Same scale and baseline as "walk". Flat #00FF00 background.
```

### sing.png — şarkı söyleme
```
Sheet "sing": the cat SITTING and SINGING happily, facing right, 6 frames loop:
eyes closed in a happy curve, mouth opening and closing like singing (open "O", wide open, small),
head swaying left and right with the rhythm, one front paw lifted like a conductor on frames 3-4.
No music notes, no text. Same scale and baseline as "walk". Flat #00FF00 background.
```

### roll.png — sırt üstü yuvarlanma
```
Sheet "roll": the cat rolling on its back playfully, facing right, 6 frames:
1 lying on its side, 2 rolling onto its back, 3 belly up, paws in the air, happy face,
4 wiggles, 5 rolling back to the side, 6 lying on its side. Same scale and baseline as "walk". Flat #00FF00 background.
```
