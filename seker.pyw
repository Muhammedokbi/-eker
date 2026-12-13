"""Şeker: masaüstünde yaşayan sakin bir kedi.

Çoğu zaman oturur, tımar olur, çöreklenir, uyur; arada bir yavaşça yürür.
Sol tık: sev  |  Üstünde fareyi gezdir: okşa (mırlar)
Sürükle: kucağa al (fırlatılabilir)  |  Çift tık: kısa bir koşu
Sağ tık: menü (uyut, uyandır, yürüt, pencereye zıpla, boyut, başlangıçta aç...)
"""
import base64
import collections
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import queue
import random
import re
try:
    import pc_kontrol                  # bilgisayar komutları (uygulama aç, Google'da ara, pencereler…)
except Exception:
    pc_kontrol = None
import subprocess
import sys
import threading
import time
import tkinter as tk

import numpy as np
from PIL import Image, ImageFilter, ImageTk

FROZEN = getattr(sys, "frozen", False)                # Windows .exe olarak paketlendiyse
HERE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
DATA = os.path.dirname(sys.executable) if FROZEN else HERE      # ayarlar exe'nin yanında durur
BASE = os.path.join(HERE, "sprites", "base")
SETTINGS = os.path.join(DATA, "ayarlar.json")
KEY = "#010203"                               # ekranda şeffaf olan renk
TICK = 20                                     # ms (50 fps)
EDGE = np.array([92, 62, 48], np.float32)     # yarı saydam kenarların karıştığı renk
OUTLINE = np.array([66, 44, 34], np.float32)  # 1 px dış çizgi
GRAV = 0.85
FADE_MS = 280                                 # pozlar arası yumuşak geçiş süresi
POSTURE_FADE_MS = 700                         # yatma/oturma/kalkma gibi duruş değişimlerinde daha yavaş
POSTURE = {"sleep": 0, "sleep2": 0, "loaf": 0,
           "sit": 1, "sit_side": 1, "lick": 1, "yawn": 1, "happy": 1,
           "crouch": 2, "stretch": 2, "stand": 3, "walk": 3, "run": 3, "hiss": 3,
           "sit_down": 2, "stand_up": 2, "lie_down": 1, "sit_up": 1, "turn": 3,
           "sit_back": 1, "paw_up": 1, "stand_paws": 2, "roll": 0, "play_bow": 2, "scratch_ear": 1,
           "shake": 3, "stalk": 2, "tongue": 1, "sing": 1, "sleep_back": 0}
TURN_MS = 220                                 # dönüş süresi
# Codex'in çizdiği çok kareli animasyonlar için kare süreleri (ms) ve tek sefer oynayanlar
ANIM_FMS = {"sleep": 850, "lick": 170, "stretch": 230, "yawn": 260, "hiss": 150,
            "paw_up": 110, "sit_back": 650, "sing": 280, "roll": 260, "happy": 260, "hold": 400,
            "stand": 650, "scratch_ear": 140}
ONCE = {"stretch", "yawn", "hiss", "paw_up", "roll"}
SIZES = {"Küçük": 0.6, "Orta": 0.8, "Büyük": 1.0, "Kocaman": 1.3}
LLM_DIR = os.path.join(DATA, "LLM")                    # yerel dil modeli (Bilge 9B vb.) buraya konur
STARTUP_LNK = os.path.join(os.environ.get("APPDATA", ""),
                           r"Microsoft\Windows\Start Menu\Programs\Startup", "Şeker kedi.lnk")

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

# ---------------------------------------------------------------- Windows yardımcıları
user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, wt.LPARAM]
for _fn in ("IsWindowVisible", "IsIconic", "GetWindowTextLengthW"):
    getattr(user32, _fn).argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
SKIP_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
                "Windows.UI.Core.CoreWindow", "TkTopLevel"}


def work_area():
    r = wt.RECT()
    if user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0) and r.right > r.left:
        return r.left, r.top, r.right, r.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1) - 40


def list_windows():
    """Görünen üst düzey pencereler, en üstteki önce: (hwnd, sol, üst, sağ, alt)."""
    me = os.getpid()
    out = []

    def cb(h, _):
        try:
            if not user32.IsWindowVisible(h) or user32.IsIconic(h):
                return True
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value == me or user32.GetWindowLongW(h, -20) & 0x80:
                return True
            cloaked = ctypes.c_int(0)
            dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
            if cloaked.value or user32.GetWindowTextLengthW(h) == 0:
                return True
            cls = ctypes.create_unicode_buffer(80)
            user32.GetClassNameW(h, cls, 80)
            if cls.value in SKIP_CLASSES:
                return True
            r = wt.RECT()
            if dwmapi.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
                user32.GetWindowRect(h, ctypes.byref(r))
            if r.right - r.left >= 160 and r.bottom - r.top >= 90:
                out.append((h, r.left, r.top, r.right, r.bottom))
        except Exception:
            pass
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return out


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(s):
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def set_startup(on):
    if on:
        q = lambda s: s.replace("'", "''")
        if FROZEN:
            target, args = sys.executable, ""
        else:
            target = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(target):
                target = sys.executable
            args = '"' + os.path.abspath(__file__) + '"'
        script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(STARTUP_LNK)}');"
                  f"$s.TargetPath='{q(target)}';$s.Arguments='{q(args)}';"
                  f"$s.WorkingDirectory='{q(DATA)}';$s.Save()")
        enc = base64.b64encode(script.encode("utf-16-le")).decode()
        subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", enc],
                       creationflags=0x08000000, timeout=20)
    elif os.path.exists(STARTUP_LNK):
        os.remove(STARTUP_LNK)


MEDIA_PS = r"""
$ErrorActionPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Await($op,$t){$task=$asTask.MakeGenericMethod($t).Invoke($null,@($op));[void]$task.Wait(5000);$task.Result}
$mgr=Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
while($true){
  if(-not (Get-Process -Id PARENT_PID -ErrorAction SilentlyContinue)){exit}
  $out='none'
  $sess=$null
  foreach($s in $mgr.GetSessions()){ if($s.GetPlaybackInfo().PlaybackStatus -eq 'Playing'){ $sess=$s; break } }
  if(-not $sess){ $sess=$mgr.GetCurrentSession() }
  if($sess){
    $pr=Await ($sess.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
    $st=$sess.GetPlaybackInfo().PlaybackStatus
    $tl=$sess.GetTimelineProperties()
    $pos=[int]($tl.Position.TotalMilliseconds); $at=$tl.LastUpdatedTime.ToUnixTimeMilliseconds(); $dur=[int]($tl.EndTime.TotalMilliseconds)
    $out="$st`t$($pr.Title)`t$($pr.Artist)`t$($sess.SourceAppUserModelId)`t$pos`t$at`t$dur"
  }
  [Console]::Out.WriteLine($out);[Console]::Out.Flush()
  Start-Sleep -Seconds 2
}
"""


def app_name(app_id, artist=""):
    """Medya oturumunun hangi uygulamadan geldiğini okunur bir ada çevirir."""
    a = app_id.lower()
    for key, name in (("spotify", "Spotify"), ("youtube music", "YouTube Music"), ("ytmusic", "YouTube Music"),
                      ("music.youtube", "YouTube Music"), ("youtube", "YouTube"), ("chrome", "Chrome"),
                      ("msedge", "Edge"), ("opera", "Opera"), ("firefox", "Firefox"), ("brave", "Brave"),
                      ("zunemusic", "Medya Oynatıcı"), ("vlc", "VLC"), ("applemusic", "Apple Music"),
                      ("deezer", "Deezer"), ("soundcloud", "SoundCloud")):
        if key in a:
            return name
    return app_id.split("!")[0].split("\\")[-1].replace(".exe", "") if app_id else ""


def clean_song(title, artist):
    """YouTube başlıklarındaki '(Official Video)', 'Sanatçı - Şarkı', '- Topic' gibi ekleri temizler."""
    import re
    t = re.sub(r"[\(\[].*?[\)\]]", "", title)
    t = re.sub(r"(?i)\b(official|video|audio|lyrics?|clip|hd|4k|mv|remastered.*)\b", "", t)
    a = re.sub(r"(?i)\s*-\s*topic$|vevo$|\s+official$", "", artist or "").strip()
    if " - " in t:                                   # "Sanatçı - Şarkı" biçimli YouTube başlığı
        left, right = t.split(" - ", 1)
        a, t = (a or left.strip()), right
    t = re.sub(r"\s+", " ", t).strip(" -|")
    return (t or title.strip()), a


class MediaWatcher:
    """Windows'ta çalan şarkıyı (Spotify, YouTube, vb.) arka planda okur."""

    def __init__(self):
        self.playing = False
        self.title = ""
        self.artist = ""
        self.source = ""
        self.pos_ms, self.pos_at, self.dur_ms = 0, 0.0, 0
        self.lyrics = []            # [(saniye, satır), ...] çalan saniyeye göre şarkı sözleri
        self.lyrics_for = None
        self.changed_at = 0.0
        self.proc = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            script = MEDIA_PS.replace("PARENT_PID", str(os.getpid()))
            enc = base64.b64encode(script.encode("utf-16-le")).decode()
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            for raw in self.proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                parts = line.split("\t")
                if len(parts) >= 2 and parts[0] in ("Playing", "4"):
                    title, artist = parts[1].strip(), (parts[2].strip() if len(parts) > 2 else "")
                    if title != self.title:
                        self.changed_at = time.time()
                    self.playing, self.title, self.artist = bool(title), title, artist
                    self.source = app_name(parts[3].strip() if len(parts) > 3 else "", artist)
                    if len(parts) >= 7:
                        try:
                            self.pos_ms, self.pos_at, self.dur_ms = int(parts[4]), int(parts[5]) / 1000.0, int(parts[6])
                        except ValueError:
                            pass
                    if (title, artist) != self.lyrics_for:
                        self.lyrics_for = (title, artist)
                        self.lyrics = []
                        threading.Thread(target=self._fetch_lyrics, args=(title, artist, self.dur_ms),
                                         daemon=True).start()
                else:
                    self.playing = False
        except Exception:
            self.playing = False

    def position(self):
        """Şarkının şu anki saniyesi (oynuyorsa son okumadan beri geçen süre eklenir)."""
        p = self.pos_ms / 1000.0
        if self.playing and self.pos_at > 0:
            p += max(0.0, min(5.0, time.time() - self.pos_at))
        return p

    def line_now(self):
        """Şarkının şu an söylenen satırı (yoksa boş)."""
        if not self.lyrics:
            return ""
        p = self.position() + 0.3
        cur = ""
        for t, text in self.lyrics:
            if t > p:
                break
            cur = text
        return cur

    def _fetch_lyrics(self, title, artist, dur_ms):
        """lrclib.net'ten zamanlı şarkı sözlerini indirir (YouTube başlıklarını temizleyerek)."""
        import re
        import urllib.parse
        import urllib.request
        t, a = clean_song(title, artist)
        queries = []
        if a:
            queries.append("https://lrclib.net/api/get?" + urllib.parse.urlencode({"track_name": t, "artist_name": a}))
        queries.append("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": (a + " " + t).strip()}))
        for url in queries:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "seker-masaustu-kedisi/1.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    data = json.loads(r.read().decode("utf-8"))
            except Exception:
                continue
            items = data if isinstance(data, list) else [data]
            if dur_ms and isinstance(data, list):        # süresi en yakın olanı seç
                items.sort(key=lambda d: abs((d.get("duration") or 0) - dur_ms / 1000))
            for d in items:
                sync = d.get("syncedLyrics")
                if not sync:
                    continue
                lines = []
                for ln in sync.splitlines():
                    m_ = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", ln)
                    if m_:
                        lines.append((int(m_.group(1)) * 60 + float(m_.group(2)), m_.group(3).strip()))
                if lines and self.lyrics_for == (title, artist):
                    self.lyrics = lines
                    return

    def stop(self):
        try:
            if self.proc:
                self.proc.kill()
        except Exception:
            pass


# ---------------------------------------------------------------- Bilge (LLM klasöründeki model)
class BilgeBrain:
    """LLM klasöründeki Bilge-embedding modeliyle yazılanın anlamını çözer:
    LLM/niyetler.json'daki örnek cümlelerle karşılaştırır, en yakın niyetin
    hareketini yaptırır ve o niyetin kedi cevaplarından birini söyler. Ollama kullanmaz."""
    QUERY = "Yönerge: Anlamsal olarak benzer metni getirin\nSorgu: "
    FALLBACK = ["Mrr? Tam anlayamadım ama seni dinliyorum ♥", "Miyav? Bir daha söyler misin ♥",
                "Hmm… kedi dilinde bunun karşılığı yok galiba ♥"]
    MIN_SIM = 0.75                  # bunun altı "anlamadım" (testte doğru eşleşmeler ≥0.84, konu dışı 0.63)
    IDLE_UNLOAD_S = 15 * 60

    def __init__(self, post):
        self.post = post
        self.busy = False
        self.model = self.tok = None
        self.intents, self.ex_vecs, self.ex_owner = [], None, []
        self.mean_pool = True
        self.last_used = 0.0
        self.lock = threading.Lock()
        self.last_intent = None
        self.pending = None         # onay bekleyen PC komutu (pencere kapatma, kilitleme)
        self.last = None            # kedinin son cevabı: {"m": ..., "neden": ..., "sonra": ...}
        self.mem = load_memory()    # LLM/hafiza.json: ad, bilgiler

    def _load(self):
        if self.model is not None:
            return
        if not os.path.exists(os.path.join(LLM_DIR, "config.json")):
            raise RuntimeError("LLM klasöründe model yok (config.json bulunamadı).")
        self.post("status", "Bilge yükleniyor…")
        if FROZEN:
            add_system_site_packages()
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as e:
            try:
                import traceback
                with open(os.path.join(DATA, "bilge_hata.log"), "w", encoding="utf-8") as f:
                    f.write("".join(traceback.format_exception(e)) + "\n" + "\n".join(sys.path))
            except Exception:
                pass
            raise RuntimeError("Bilge için PyTorch ve transformers gerekli (pip install torch transformers). "
                               f"Ayrıntı: {e}")
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(LLM_DIR)
        self.model = AutoModel.from_pretrained(LLM_DIR, trust_remote_code=True, dtype=torch.bfloat16).eval()
        try:
            with open(os.path.join(LLM_DIR, "1_Pooling", "config.json"), encoding="utf-8") as f:
                self.mean_pool = bool(json.load(f).get("pooling_mode_mean_tokens", True))
        except Exception:
            self.mean_pool = True
        npath = os.path.join(LLM_DIR, "niyetler.json")
        with open(npath, encoding="utf-8") as f:
            self.intents = json.load(f)
        texts, owner = [], []
        for i, it in enumerate(self.intents):
            for ex in it.get("ornekler", []):
                texts.append(ex)
                owner.append(i)
        cache = os.path.join(LLM_DIR, ".niyet_vektorleri.pt")
        key = (os.path.getmtime(npath), os.path.getsize(os.path.join(LLM_DIR, "model.safetensors"))
               if os.path.exists(os.path.join(LLM_DIR, "model.safetensors")) else 0, len(texts))
        vecs = None
        if os.path.exists(cache):                       # örnek cümleler değişmediyse hazır vektörler
            try:
                d = torch.load(cache)
                if tuple(d.get("key", ())) == key:
                    vecs = d["vecs"]
            except Exception:
                vecs = None
        if vecs is None:
            self.post("status", "Bilge örnek cümleleri öğreniyor (ilk sefer)…")
            vecs = self._embed(texts, query=True)
            try:
                torch.save({"key": list(key), "vecs": vecs}, cache)
            except Exception:
                pass
        self.ex_vecs = vecs
        self.ex_owner = owner

    @staticmethod
    def _log(e):
        try:
            import traceback
            with open(os.path.join(DATA, "bilge_hata.log"), "w", encoding="utf-8") as f:
                f.write("".join(traceback.format_exception(e)))
        except Exception:
            pass

    def preload(self):
        """Sohbet kutusu açılınca modeli arka planda hazırlar."""
        def run():
            try:
                with self.lock:
                    self._load()
                    self.last_used = time.time()
                self.post("status", "")
            except Exception as e:
                self._log(e)
                self.post("error", str(e))
        if self.model is None and not self.busy:
            threading.Thread(target=run, daemon=True).start()

    def _embed(self, texts, query=True):
        torch = self.torch
        out = []
        for i in range(0, len(texts), 16):
            chunk = [(self.QUERY if query else "") + t for t in texts[i:i + 16]]
            b = self.tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=256)
            b.pop("token_type_ids", None)
            with torch.no_grad():
                h = self.model(**b).last_hidden_state.float()
            m = b["attention_mask"].unsqueeze(-1).float()
            if self.mean_pool:
                v = (h * m).sum(1) / m.sum(1)
            else:
                v = h[torch.arange(h.size(0)), b["attention_mask"].sum(1) - 1]
            out.append(torch.nn.functional.normalize(v, dim=-1))
        return torch.cat(out)

    def understand(self, text):
        """En yakın niyet ve benzerlik puanı."""
        with self.lock:
            self._load()
            self.last_used = time.time()
            q = self._embed([text])[0]
            sims = (self.ex_vecs @ q).tolist()
        best = {}
        for sim, i in zip(sims, self.ex_owner):
            best[i] = max(best.get(i, -1.0), sim)
        i = max(best, key=best.get)
        return self.intents[i], best[i]

    def ask(self, history):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._ask, args=(history[-1]["content"],), daemon=True).start()

    # --- hafıza: adını ve anlatılanları aklında tutar
    NAME_SET = re.compile(r"(?:benim\s+)?(?:ad[ıi]m|ismim)\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)", re.I)
    FACT_SET = re.compile(r"(?:benim\s+)?(?:en\s+)?sevdi[ğg]im\s+(\w+)\s+(\w+)", re.I)
    QWORDS = {"ne", "neydi", "nedir", "hangisi", "kim", "mi", "mı"}

    def _memory_reply(self, text):
        t = text.strip().rstrip("?.! ")
        m = self.NAME_SET.search(t)
        if m and m.group(1).lower() not in self.QWORDS:
            name = m.group(1).capitalize()
            self.mem["ad"] = name
            save_memory(self.mem)
            return {"m": f"Memnun oldum {name}! Adını aklımda tutuyorum ♥",
                    "neden": "Çünkü sevdiğim insanların adını unutmam ♥"}, "Mutlu olsun"
        m = self.FACT_SET.search(t)
        if m:
            what, val = m.group(1).lower(), m.group(2)
            if val.lower() in self.QWORDS:
                known = self.mem.get("bilgiler", {}).get(what)
                if known:
                    return {"m": f"En sevdiğin {what} {known}! Unutur muyum hiç ♥"}, "Mutlu olsun"
                return {"m": f"Bunu daha söylemedin ki! Söylersen aklımda tutarım ♥"}, None
            self.mem.setdefault("bilgiler", {})[what] = val
            save_memory(self.mem)
            return {"m": f"Not ettim: en sevdiğin {what} {val} ♥ Unutmam!",
                    "neden": "Çünkü seni tanımak istiyorum ♥"}, "Mutlu olsun"
        return None, None

    def _fmt(self, r):
        r = {"m": r} if isinstance(r, str) else dict(r)
        ad = self.mem.get("ad")
        for k in r:
            r[k] = r[k].replace("{ad}", (" " + ad) if ad else "")
        return r

    def _special(self, kind):
        last = self.last
        if kind == "adim_ne":
            ad = self.mem.get("ad")
            return {"m": f"Sen {ad}'sın, hiç unutur muyum ♥" if ad else
                    "Daha söylemedin ki! \"Benim adım …\" diye yazarsan aklımda tutarım ♥"}
        if not last:
            return {"m": "Hmm, neyi soruyorsun? Daha yeni konuşmaya başladık ♥"}
        if kind == "tekrar":
            return {"m": "Az önce \"" + last["m"] + "\" demiştim ♥"}
        if last.get(kind):
            asked = last.setdefault("_sorulan", [])
            if kind in asked:                            # aynı soru tekrar gelirse
                return {"m": "Dedim ya: " + last[kind][0].lower() + last[kind][1:]}
            asked.append(kind)
            return {"m": last[kind]}
        short = last["m"] if len(last["m"]) <= 40 else last["m"][:38] + "…"
        generic = {
            "neden": f"\"{short}\" dedim çünkü… kediyim işte, biz böyle hissederiz ♥",
            "gercekten": "Gerçekten! Kediler yalan söylemez, miyav ♥",
            "sonra": "Sonrası mı? Biraz mırlarım, biraz uyurum, sonra yine seninle konuşurum ♥",
        }
        return {"m": generic.get(kind, random.choice(self.FALLBACK))}

    YES = re.compile(r"^(evet|olur|tamam|kapat|yap|tabi|tabii|aynen|e)\b", re.I)

    def _pc(self, text):
        """Bilgisayar komut(lar)ı ise sırayla uygular; (cevap, hareket) döner, değilse (None, None)."""
        if pc_kontrol is None:
            return None, None
        if self.pending is not None:
            cmd, self.pending = self.pending, None
            rest, self.pending_rest = getattr(self, "pending_rest", []), []
            if self.YES.match(text.strip()):
                results = [pc_kontrol.execute(cmd, confirmed=True)]
            else:
                results = [pc_kontrol.Result("Peki, dokunmuyorum miyav ♥")]
            for c in rest:                            # zincirin kalanı ("…kapatıp discordu aç")
                time.sleep(0.8)
                results.append(pc_kontrol.execute(c))
        else:
            if hasattr(pc_kontrol, "parse_all"):
                cmds = pc_kontrol.parse_all(text)
            else:
                cmd = pc_kontrol.parse(text)
                cmds = [cmd] if cmd else []
            if not cmds:
                return None, None
            results = []
            for i, cmd in enumerate(cmds):
                if i:
                    time.sleep(0.8)               # önceki pencere açılsın
                res = pc_kontrol.execute(cmd)
                if cmd.kind == "web_search" and cmd.extra == "soru" and not res.needs_confirm:
                    res.reply = "Bunu bilmiyorum ama Google'da aradım, bak ♥"
                results.append(res)
                if res.needs_confirm:
                    self.pending, self.pending_rest = cmd, cmds[i + 1:]
                    break
        action = None
        for res in results:
            if res.later:
                self.post("later", res.later)
            action = res.action or action
        seen, parts = set(), []
        for res in results:
            if res.reply not in seen:
                seen.add(res.reply)
                parts.append(res.reply)
        return {"m": " ".join(parts)}, action

    FOLLOW = {
        "neden": re.compile(r"\b(neden|niye|niçin|nicin|sebebi|sebep|nedeni|niye ki|nasıl yani)\b", re.I),
        "gercekten": re.compile(r"\b(gerçekten|gercekten|ciddi misin|emin misin|sahi|şaka mı|yalan)\b", re.I),
        "sonra": re.compile(r"^(sonra|peki sonra|başka|devam|daha fazla)\b", re.I),
    }

    @staticmethod
    def _stems(t):
        return {w[:4] for w in re.findall(r"\w+", t.lower()) if len(w) >= 4}

    def _follow_up(self, text):
        """Son cevaba dönük soru mu? ("neden uykun var", "uykun geldiğini söyledin neden")"""
        if not self.last:
            return None
        words = re.findall(r"\w+", text.lower())
        for kind, rx in self.FOLLOW.items():
            if not rx.search(text):
                continue
            topic = " ".join(v for v in self.last.values() if isinstance(v, str))
            related = self._stems(text) & self._stems(topic)
            if len(words) <= 2 or related:
                return self._special(kind)
            # Aynı konuyu mu soruyor? ("acıktın mı" → "niye hep açsın") Bilge'ye sor.
            intent, sim = self.understand(rx.sub(" ", text))
            if self.last_intent and intent.get("ad") == self.last_intent and sim >= 0.6:
                return self._special(kind)
        return None

    def _ask(self, text):
        try:
            first = self.model is None
            reply, action = self._pc(text)
            if reply is not None:
                self.last, self.last_intent = reply, None
            if reply is None:
                reply, action = self._follow_up(text), None       # konu değişmez, self.last kalır
            if reply is None:
                reply, action = self._memory_reply(text)
                if reply is not None:
                    self.last, self.last_intent = reply, None
            if reply is None:
                intent, sim = self.understand(text)
                if first:
                    self.post("status", "")
                if sim >= self.MIN_SIM and intent.get("pc") and pc_kontrol is not None:
                    res = pc_kontrol.execute(pc_kontrol.Command(intent["pc"], intent.get("pc_arg", "")))
                    if res.needs_confirm:
                        self.pending = pc_kontrol.Command(intent["pc"], intent.get("pc_arg", ""))
                    if res.later:
                        self.post("later", res.later)
                    reply, action = {"m": res.reply}, res.action
                    self.last = reply
                elif sim >= self.MIN_SIM and intent.get("ozel"):
                    reply, action = self._special(intent["ozel"]), None     # son konuşmaya göre cevap
                elif sim >= self.MIN_SIM:
                    reply = self._fmt(random.choice(intent.get("cevaplar") or self.FALLBACK))
                    action = intent.get("eylem")
                    self.last, self.last_intent = reply, intent.get("ad")
                else:
                    reply, action = {"m": random.choice(self.FALLBACK)}, None
            for w in reply["m"].split(" "):             # yazıyormuş gibi kelime kelime
                self.post("token", w + " ")
                time.sleep(0.06)
            self.post("done", None)
            if action:
                self.post("action", action)
        except Exception as e:
            self.post("error", str(e))
        finally:
            self.busy = False

    def maybe_unload(self):
        """Uzun süre sohbet edilmezse modeli bellekten çıkarır (yaklaşık 2,5 GB)."""
        if self.model is not None and not self.busy and time.time() - self.last_used > self.IDLE_UNLOAD_S:
            with self.lock:
                self.model = self.tok = None
                self.ex_vecs = None
            import gc
            gc.collect()

    def stop(self):
        pass


def add_system_site_packages():
    """Exe'de PyTorch gömülü değil (çok büyük); bilgisayarda aynı sürüm Python kuruluysa onun paketlerini kullan."""
    tag = f"Python{sys.version_info.major}{sys.version_info.minor}"
    roots = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", tag),
             os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), tag),
             os.path.join("C:\\", tag)]
    for root in roots:
        sp = os.path.join(root, "Lib", "site-packages")
        if os.path.isdir(os.path.join(sp, "torch")) and sp not in sys.path:
            # PyTorch'un kullandığı ama exe'de olmayan standart kütüphane modülleri için Lib ve DLLs de eklenir
            for extra in (sp, os.path.join(root, "Lib"), os.path.join(root, "DLLs")):
                if os.path.isdir(extra) and extra not in sys.path:
                    sys.path.append(extra)
            # exe'ye kısmen gömülmüş standart paketler (ctypes, unittest…) eksik alt modülleri sistemden bulsun
            lib = os.path.join(root, "Lib")
            for name, mod in list(sys.modules.items()):
                pth = getattr(mod, "__path__", None)
                cand = os.path.join(lib, *name.split("."))
                if pth is not None and "." not in name and os.path.isdir(cand):
                    try:
                        if cand not in list(pth):
                            pth.append(cand)
                    except Exception:
                        pass
            if hasattr(os, "add_dll_directory"):     # python3.dll, python3t.dll ve torch DLL'leri
                for dll in (root, os.path.join(root, "abi3t-compat"), os.path.join(sp, "torch", "lib")):
                    if os.path.isdir(dll):
                        os.add_dll_directory(dll)
            return True
    return False


MEMORY_FILE = os.path.join(LLM_DIR, "hafiza.json")


def load_memory():
    try:
        with open(MEMORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_memory(mem):
    try:
        os.makedirs(LLM_DIR, exist_ok=True)
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(mem, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


class Hotkey:
    """Ctrl+Ş kısayolunu her yerde dinler (Windows RegisterHotKey)."""
    WM_HOTKEY, MOD_CONTROL, MOD_NOREPEAT = 0x0312, 0x2, 0x4000

    def __init__(self, post):
        self.post = post
        self.ok = False
        self.tid = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        vk = user32.VkKeyScanW(ord("ş"))
        vk = vk & 0xFF if vk not in (-1, 0xFFFF) else 0xBA        # Türkçe Q klavyede Ş = OEM_1
        self.ok = bool(user32.RegisterHotKey(None, 1, self.MOD_CONTROL | self.MOD_NOREPEAT, vk))
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY:
                self.post("hotkey", None)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)   # WM_QUIT


class ChatBox:
    """Kedinin üstünde açılan sohbet kutusu: üstte cevaplar, altta yazma yeri."""
    BG, INK, LINE, SOFT = "#fffaf3", "#5c3e30", "#5c3e30", "#a58a7a"

    def __init__(self, app, cat):
        self.app, self.cat = app, cat
        size = app.art.size
        self.fs = 9 if size < 0.75 else (10 if size < 1.1 else 11)
        self.w = int(max(250, min(460, app.art.W * 1.35)))
        self.lines = 6 if size < 0.75 else (8 if size < 1.1 else 10)
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=self.LINE)
        inner = tk.Frame(self.win, bg=self.BG, padx=8, pady=6)
        inner.pack(padx=2, pady=2, fill="both", expand=True)
        top = tk.Frame(inner, bg=self.BG)
        top.pack(fill="x")
        tk.Label(top, text="♥ Şeker ile sohbet", bg=self.BG, fg=self.INK,
                 font=("Segoe UI", self.fs, "bold")).pack(side="left")
        close = tk.Label(top, text="✕", bg=self.BG, fg=self.SOFT, font=("Segoe UI", self.fs, "bold"), cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.app.toggle_chat())
        self.out = tk.Text(inner, height=self.lines, wrap="word", bg=self.BG, fg=self.INK, bd=0,
                           highlightthickness=0, font=("Segoe UI", self.fs), cursor="arrow")
        self.out.pack(fill="both", expand=True, pady=(4, 6))
        self.out.tag_config("me", foreground="#2f6f9f", font=("Segoe UI", self.fs, "bold"))
        self.out.tag_config("cat", foreground=self.INK, font=("Segoe UI", self.fs, "bold"))
        self.out.tag_config("info", foreground=self.SOFT, font=("Segoe UI", self.fs - 1, "italic"))
        box = tk.Frame(inner, bg=self.LINE)
        box.pack(fill="x")
        self.entry = tk.Entry(box, bg="white", fg=self.INK, bd=0, insertbackground=self.INK,
                              font=("Segoe UI", self.fs), relief="flat")
        self.entry.pack(fill="x", padx=1, pady=1, ipady=4)
        self.entry.bind("<Return>", self.send)
        self.entry.bind("<Escape>", lambda e: self.app.toggle_chat())
        self.out.config(state="disabled")
        self.history = []
        self.streaming = False
        self.reply = ""
        if app.chat_log:
            for role, text in app.chat_log[-8:]:
                self.write(("Sen: " if role == "user" else "Şeker: "), "me" if role == "user" else "cat")
                self.write(text + "\n")
            self.history = [{"role": r, "content": t} for r, t in app.chat_log]
        else:
            self.write("Miyav! Bir şey yaz, Enter ile gönder. Esc ya da Ctrl+Ş kapatır.\n", "info")
        self.place()
        self.win.after(60, self.focus)

    def focus(self):
        try:
            self.win.focus_force()
            self.entry.focus_set()
        except tk.TclError:
            pass

    def write(self, text, tag=None):
        self.out.config(state="normal")
        self.out.insert("end", text, tag)
        self.out.see("end")
        self.out.config(state="disabled")

    def send(self, e=None):
        text = self.entry.get().strip()
        if not text or self.streaming:
            return
        self.entry.delete(0, "end")
        self.write("Sen: ", "me")
        self.write(text + "\n")
        self.history.append({"role": "user", "content": text})
        self.app.chat_log.append(("user", text))
        self.app.save_chat()
        self.write("Şeker: ", "cat")
        self.streaming, self.reply = True, ""
        self.cat.talk(True)
        self.app.llm.ask(self.history)

    def on_event(self, kind, val):
        if kind == "status":
            if val:
                self.write("(" + val + ")\n", "info")
        elif kind == "token":
            self.reply += val
            self.write(val)
        elif kind == "action":
            pass
        elif kind in ("done", "error"):
            if kind == "error":
                self.write("(" + val + ")", "info")
            elif self.reply.strip():
                self.history.append({"role": "assistant", "content": self.reply.strip()})
                self.app.chat_log.append(("assistant", self.reply.strip()))
                self.app.save_chat()
            self.write("\n")
            self.streaming = False
            self.cat.talk(False)

    def place(self):
        try:
            self.win.update_idletasks()
            h = self.win.winfo_reqheight()
        except tk.TclError:
            return
        l, t, r, b = self.app.area()
        art = self.app.art
        x = int(min(max(self.cat.x - self.w / 2, l + 4), r - self.w - 4))
        y = int(self.cat.y - art.height(self.cat.anim) - h - 14)
        if y < t + 4:
            y = int(min(self.cat.y + 6, b - h - 4))
        g = "%dx%d+%d+%d" % (self.w, h, x, y)
        if g != getattr(self, "_g", None):
            self._g = g
            self.win.geometry(g)

    def destroy(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_ms():
    """Kullanıcı en son ne zaman fareye/klavyeye dokundu (ms)."""
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(li)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0
    return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF


class Butterfly:
    """Ekranda kanat çırpan küçük mavi kelebek; kedi görünce kovalar."""
    WING = "#96d4fa"
    WING2 = "#5fb2e8"
    DARK = "#422c22"

    def __init__(self, app):
        self.app = app
        l, t, r, b = app.area()
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=KEY)
        self.win.attributes("-transparentcolor", KEY)
        self.cv = tk.Canvas(self.win, width=56, height=46, bg=KEY, highlightthickness=0, bd=0, cursor="hand2")
        self.cv.pack()
        self.cv.bind("<ButtonPress-1>", lambda e: self.flee())
        side = random.choice((-1, 1))
        self.x = l - 30 if side > 0 else r + 30
        self.y = b - R(160, 320)
        self.vx = self.vy = 0.0
        self.t = 0
        self.life = R(35000, 55000)
        self.leaving = False
        self.flee_ms = 0
        self.pick_target()
        self.alive = True

    def pick_target(self):
        l, t, r, b = self.app.area()
        self.tx, self.ty = R(l + 80, r - 80), b - R(70, 300)
        self.retarget = R(2500, 5000)

    def flee(self):
        l, t, r, b = self.app.area()
        self.flee_ms = 1600
        self.tx = self.x + random.choice((-1, 1)) * R(150, 300)
        self.ty = self.y - R(120, 220)

    def leave(self):
        l, t, r, b = self.app.area()
        self.leaving = True
        self.tx, self.ty = self.x + random.choice((-1, 1)) * 400, t - 200

    def update(self, dt):
        if not self.alive:
            return
        self.t += dt
        self.life -= dt
        if self.life <= 0 and not self.leaving:
            self.leave()
        self.retarget -= dt
        if self.retarget <= 0 and not self.leaving and self.flee_ms <= 0:
            self.pick_target()
        if self.flee_ms > 0:
            self.flee_ms -= dt
        acc = 0.006 if self.flee_ms > 0 or self.leaving else 0.0025
        self.vx = (self.vx + (self.tx - self.x) * acc) * 0.94
        self.vy = (self.vy + (self.ty - self.y) * acc) * 0.94
        lim = 9 if self.flee_ms > 0 else 4.5
        sp = math.hypot(self.vx, self.vy)
        if sp > lim:
            self.vx, self.vy = self.vx * lim / sp, self.vy * lim / sp
        self.x += self.vx
        self.y += self.vy + math.sin(self.t / 180) * 1.3       # kanat çırptıkça hafif iner çıkar
        l, t, r, b = self.app.area()
        if self.leaving and (self.y < t - 60 or self.x < l - 80 or self.x > r + 80):
            self.destroy()
            return
        self.draw()

    def draw(self):
        cv = self.cv
        cv.delete("all")
        f = 0.2 + 0.8 * abs(math.cos(self.t / 75))              # kanat açıklığı
        cx, cy = 28, 24
        lean = max(-0.3, min(0.3, self.vx * 0.05))
        for s_ in (-1, 1):
            up = [cx, cy - 2, cx + s_ * 22 * f, cy - 16, cx + s_ * 25 * f, cy - 5, cx + s_ * 6 * f, cy + 1]
            lo = [cx, cy, cx + s_ * 17 * f, cy + 4, cx + s_ * 13 * f, cy + 14, cx + s_ * 3 * f, cy + 7]
            cv.create_polygon(up, fill=self.WING, outline=self.DARK, width=1.5, smooth=True)
            cv.create_polygon(lo, fill=self.WING2, outline=self.DARK, width=1.5, smooth=True)
        cv.create_line(cx + lean * 6, cy - 9, cx - lean * 6, cy + 10, fill=self.DARK, width=3, capstyle="round")
        cv.create_line(cx, cy - 8, cx - 5, cy - 16, fill=self.DARK, width=1)
        cv.create_line(cx, cy - 8, cx + 5, cy - 16, fill=self.DARK, width=1)
        self.win.geometry("56x46+%d+%d" % (int(self.x - 28), int(self.y - 24)))

    def destroy(self):
        self.alive = False
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.app.butterfly is self:
            self.app.butterfly = None


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


user32.GetForegroundWindow.restype = wt.HWND
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HANDLE
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]


def fullscreen_rect():
    """Öndeki pencere bir oyun/tam ekran uygulamaysa monitör dikdörtgenini döndürür."""
    h = user32.GetForegroundWindow()
    if not h:
        return None
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value == os.getpid():
        return "self"
    cls = ctypes.create_unicode_buffer(80)
    user32.GetClassNameW(h, cls, 80)
    if cls.value in SKIP_CLASSES:
        return None
    r = wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(user32.MonitorFromWindow(h, 2), ctypes.byref(mi)):
        return None
    m = mi.rcMonitor
    if r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom:
        return (m.left, m.top, m.right, m.bottom)
    return None


def ease(p):
    return p * p * (3 - 2 * p)


# ---------------------------------------------------------------- çizim
class Art:
    """Kareleri ölçekler, nefes/esneme için hafifçe deforme eder, iki pozu
    yumuşakça harmanlar, kenarları temizleyip 1 px dış çizgi ekler. Önbellekli."""

    def __init__(self, size):
        with open(os.path.join(BASE, "sprites.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        self.src = {}
        for anim, frames in self.meta.items():
            for k in range(len(frames)):
                self.src[(anim, k)] = Image.open(os.path.join(BASE, f"{anim}_{k}.png")).convert("RGBA")
        self.cache = collections.OrderedDict()
        self.set_size(size)

    def set_size(self, size):
        self.size = size
        self.cache.clear()
        mw = max(fr["w"] for v in self.meta.values() for fr in v)
        mh = max(fr["h"] for v in self.meta.values() for fr in v)
        self.W = int(mw * size * 1.1) + 30
        self.H = int(mh * size * 1.1) + 85

    def nframes(self, anim):
        return len(self.meta.get(anim, ()))

    def height(self, anim, k=0):
        return self.meta[anim][k % self.nframes(anim)]["h"] * self.size

    def _scaled(self, anim, k, sx, sy):
        k %= self.nframes(anim)
        im = self.src[(anim, k)]
        fr = self.meta[anim][k]
        w = max(1, round(im.width * self.size * sx))
        h = max(1, round(im.height * self.size * sy))
        r = im.resize((w, h), Image.LANCZOS)
        if self.size * max(sx, sy) >= 0.55:
            rgb = r.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.1, percent=60, threshold=2))
            r = Image.merge("RGBA", (*rgb.split(), r.getchannel("A")))
        a = np.asarray(r).astype(np.float32) / 255.0
        a[..., :3] *= a[..., 3:4]
        return a, fr["cx"] * w / im.width

    @staticmethod
    def matte(a):
        a = np.pad(a, ((1, 1), (1, 1), (0, 0)))
        al = a[..., 3:4]
        rgb = a[..., :3] * 255.0 + EDGE * (1.0 - al)
        solid = al[..., 0] > 0.45
        grow = solid.copy()
        grow[1:, :] |= solid[:-1, :]
        grow[:-1, :] |= solid[1:, :]
        grow[:, 1:] |= solid[:, :-1]
        grow[:, :-1] |= solid[:, 1:]
        rgb[grow & ~solid] = OUTLINE
        out = np.dstack([np.clip(rgb, 0, 255), grow.astype(np.float32) * 255.0]).astype(np.uint8)
        return Image.fromarray(out, "RGBA")

    def render(self, anim, k, facing, sx=1.0, sy=1.0, blend=None, rot=0):
        """blend = (anim2, k2, ağırlık2): iki pozu üst üste eriterek geçiş yapar. rot: 90/-90 tırmanma."""
        key = (anim, k % self.nframes(anim), facing, round(sx, 3), round(sy, 3), blend, rot)
        hit = self.cache.get(key)
        if hit:
            self.cache.move_to_end(key)
            return hit
        a, cx = self._scaled(anim, k, sx, sy)
        if blend:
            b, bcx = self._scaled(blend[0], blend[1], sx, sy)
            w2 = blend[2]
            left = max(cx, bcx)
            right = max(a.shape[1] - cx, b.shape[1] - bcx)
            W = int(math.ceil(left + right)) + 1
            H = max(a.shape[0], b.shape[0])
            c = np.zeros((H, W, 4), np.float32)
            for img, icx, wgt in ((a, cx, 1 - w2), (b, bcx, w2)):
                ox = int(round(left - icx))
                c[H - img.shape[0]:, ox:ox + img.shape[1]] += img * wgt
            a, cx = c, left
        img = self.matte(a)
        cx += 1
        if facing < 0:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
            cx = img.width - 1 - cx
        if rot:
            img = img.rotate(rot, expand=True)
            cx = img.width if facing > 0 else 0
        res = (ImageTk.PhotoImage(img), img.width, img.height, cx)
        self.cache[key] = res
        if len(self.cache) > 700:
            self.cache.popitem(last=False)
        return res


# ---------------------------------------------------------------- kedi
def S(anim, ms, **kw):
    d = {"anim": anim, "ms": ms, "fms": 10 ** 9, "move": 0.0, "breath": 0.0}
    d.update(kw)
    return d


R = random.uniform


class Cat:
    def __init__(self, app, x=None):
        self.app = app
        art = app.art
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.config(bg=KEY)
        self.win.attributes("-transparentcolor", KEY)
        self.cv = tk.Canvas(self.win, width=art.W, height=art.H, bg=KEY,
                            highlightthickness=0, bd=0, cursor="hand2")
        self.cv.pack()
        self.sprite = self.cv.create_image(0, 0, anchor="nw")
        self.bub_rect = self.cv.create_rectangle(0, 0, 0, 0, fill="#fffaf3", outline="#5c3e30",
                                                 width=1, state="hidden")
        self.bub_text = self.cv.create_text(0, 0, text="", fill="#5c3e30",
                                            font=("Segoe UI", 9, "bold"), state="hidden")
        self.bub_ms = 0

        l, t, r, b = app.area()
        self.x = float(x if x is not None else random.randint(l + 200, r - 200))
        self.y = float(b)
        self.vx = self.vy = 0.0
        self.mode = "ground"        # ground / air / held
        self.surf = None            # üstünde durduğu pencere (None = zemin)
        self.surf_l = 0
        self.fall_from = self.y
        self.facing = random.choice((-1, 1))
        self.turn = None            # (eski_yön, kalan_ms)
        self.speed = 0.0            # yürürken yumuşak hızlanma/yavaşlama

        self.script = []
        self.step = None
        self.step_t = 0
        self.anim, self.k, self.frame_t = "sit", 0, 0
        self.shown = None
        self.fade = None            # (önceki_anim, önceki_k, kalan_ms)
        self.squash = 0
        self.t = random.randint(0, 5000)
        self.drag = None
        self.pet, self.pet_t, self.last_motion = 0.0, 0, None
        self.cursor_seen = None
        self.cursor_still = 0
        self.clicks = []
        self.sulk_until = 0
        self.idle = []              # oturur/yatarken küçük canlı hareketler: [(kare, ms), ...]
        self.idle_t = 0
        self.last_turn = -10 ** 9
        self.last_chase = -10 ** 9
        self.climb = None
        self.last_click = -10 ** 9
        self.last_song = -10 ** 9
        self.last_swat = -10 ** 9
        self.geom = None

        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<B1-Motion>", self.on_drag)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.cv.bind("<Double-Button-1>", self.on_double)
        self.cv.bind("<Button-3>", self.on_menu)
        self.cv.bind("<Motion>", self.on_hover)

        self.play([S("loaf", 1500, breath=0.012), S("stretch", 1800), S("sit", R(4000, 8000), breath=0.01)])

    # ------------------------------------------------ senaryo
    def play(self, steps, say=None):
        self.script = list(steps)
        self.next_step()
        if say:
            self.say(say)

    def next_step(self):
        if not self.script:
            self.script = self.choose()
        prev = self.step
        self.step = self.script.pop(0)
        an = self.step["anim"]
        n = self.app.art.nframes(an)
        if n >= 3 and an in ANIM_FMS and not self.step.get("tick") and not self.step.get("seq"):   # Codex'in akıcı kareleri
            self.step["fms"] = ANIM_FMS[an]
            if an in ONCE:
                self.step["once"] = True
                if not self.step.get("until"):
                    self.step["ms"] = max(self.step["ms"], n * ANIM_FMS[an] + 250)
        elif self.step["fms"] >= 10 ** 9 and n > 1 and an in ("sleep", "stand"):
            self.step["fms"] = 700
        self.step_t = 0
        if prev and (prev.get("sleep")) and not self.step.get("sleep"):
            self.hide_bubble()
        self.set_anim(self.step["anim"])
        if self.step.get("face") and self.step["face"] != self.facing:
            self.turn_to(self.step["face"])
        if self.step.get("say"):
            self.say(self.step["say"], self.step.get("say_ms", 1800))
        if self.step.get("enter"):
            self.step["enter"]()

    def set_anim(self, anim, k=0):
        if anim != self.anim and self.shown:
            a0, a1 = POSTURE.get(self.shown[0]), POSTURE.get(anim)
            slow = a0 is not None and a1 is not None and a0 != a1
            total = POSTURE_FADE_MS if slow else FADE_MS
            rise = (a1 - a0) if slow else 0               # >0 kalkıyor, <0 yatıyor
            self.fade = (self.shown[0], self.shown[1], total, total, rise)
        self.anim, self.k, self.frame_t = anim, k, 0

    def turn_to(self, facing):
        if facing != self.facing:
            drawn = self.app.art.nframes("turn") >= 5 and POSTURE.get(self.anim, 1) >= 2
            ms = 450 if drawn else TURN_MS
            self.turn = (self.facing, ms, ms, drawn)
            self.facing = facing

    def rest(self):
        """Şu anki duruşa göre sıradaki sakin davranış. Kedi çoğunlukla dinlenir."""
        a = self.anim
        if a in ("sleep", "sleep2"):
            return [S("loaf", R(2500, 4500), breath=0.014), S("yawn", 1600)] + self.tr("sit_up") + \
                [S("sit", R(6000, 12000), breath=0.01)]
        if a == "loaf":
            p = random.random()
            if p < 0.15 and self.app.art.nframes("sleep_back") >= 2:
                return self.back_sleep_plan()
            if p < 0.45:
                return [S("sleep" if self.app.art.nframes("sleep") >= 3 else random.choice(("sleep", "sleep2")),
                          R(30000, 70000),
                          breath=0.022, sleep=True, say="z z", say_ms=10 ** 9)]
            if p < 0.85:
                return [S("loaf", R(8000, 16000), breath=0.014)]
            return [S("sit", R(6000, 12000), breath=0.01)]
        # oturma ve diğerleri
        p = random.random()
        q = random.random()
        if q < 0.05:
            return [S("yawn", 1600), S("sit", R(5000, 9000), breath=0.01)]
        if q < 0.08:
            return [S("happy", 2200, breath=0.012), S("sit", R(5000, 9000), breath=0.01)]
        if q < 0.11:
            return self.tr("lie_down") + self.belly_plan(R(2500, 4000), rubbed=False)
        if q < 0.13:
            return [S("stretch", 1800)] + self.tr("stand_up") + [S("stand", 500), S("run", 1300, fms=85, move=5.5),
                    S("stand", 700)] + self.tr("sit_down") + [S("sit", R(6000, 10000), breath=0.01)]
        if q < 0.18:
            return [S("sit_back", R(6000, 12000), breath=0.01), S("sit", R(4000, 8000), breath=0.01)]
        if p < 0.22:
            return [S("sit", R(6000, 14000), breath=0.01)]
        if p < 0.46:
            return [S("lick", R(4000, 7000), fms=650, breath=0.006), S("sit", R(4000, 8000), breath=0.01)]
        if p < 0.62:
            if "lie_down" in self.app.art.meta:
                return self.tr("lie_down") + [S("loaf", R(10000, 22000), breath=0.014)]
            return [S("loaf", R(10000, 22000), breath=0.014)]
        return self.walk_plan()

    def tr(self, name, per=120):
        """ChatGPT'den gelen geçiş animasyonu varsa onu tek sefer oynatır (yoksa boş)."""
        if name in self.app.art.meta:
            n = self.app.art.nframes(name)
            return [S(name, n * per, fms=per, once=True)]
        return []

    def walk_fms(self):
        return 110 if self.app.art.nframes("walk") >= 6 else 260

    def walk_plan(self):
        if random.random() < 0.5:
            self.turn_to(-self.facing)
        up = self.tr("stand_up") + [S("stand", 900)]
        if POSTURE.get(self.anim, 1) == 0:               # yatıyorsa önce doğrulur
            up = (self.tr("sit_up") or [S("sit", 1200, breath=0.01)]) + up
        plan = up + [S("walk", R(4000, 9000), fms=self.walk_fms(), move=1.15),
                     S("stand", 1000)] + self.tr("sit_down") + [S("sit", R(8000, 16000), breath=0.01)]
        if random.random() < 0.15:
            plan = [S("stretch", 1800)] + plan
        return plan

    def choose(self):
        if self.app.game_on():
            return self.watch_plan()
        bf = self.app.butterfly
        if bf and bf.alive and not bf.leaving and self.surf is None and self.t - self.last_chase > 12000 \
                and random.random() < 0.6:
            return self.chase_plan()
        m = self.app.media
        if m and m.playing and self.t - self.last_song > 180000 and random.random() < 0.3:
            return self.sing_plan()
        r = random.random()
        if r < 0.03:
            steps = self.plan_jump()
            if steps:
                return steps
        if r < 0.055:
            steps = self.plan_climb()
            if steps:
                return steps
        if 0.07 < r < 0.1 and not self.app.calm_var.get():
            steps = self.come_plan()
            if steps:
                return steps
        if r < 0.5 and self.anim not in ("sleep", "sleep_back"):   # kendi kafasına göre bir şey yapar
            steps = self.free_will()
            if steps:
                return steps
        if r < 0.045:
            return self.tr("stand_up") + [S("stand", 800), S("run", R(1000, 1800), fms=85, move=5.5),
                    S("stand", 600), S("sit", R(6000, 12000), breath=0.01)]
        return self.rest()

    # ------------------------------------------------ şarkı söyleme
    def sing_plan(self, forced=False):
        """Çalan şarkıya eşlik eder: tek balonda şarkının adı, söyleyeni ve o an söylenen söz."""
        self.last_song = self.t
        m = self.app.media
        if not (m and m.playing and m.title):
            return [S("sit", 1500, say="Şu an çalan şarkı yok", say_ms=2200), S("sit", R(5000, 9000), breath=0.01)]
        drawn = self.app.art.nframes("sing") >= 4             # Codex'in şarkı kareleri varsa
        cut = lambda x, n: x if len(x) <= n else x[:n - 1] + "…"

        def text():
            t_, a_ = clean_song(m.title, m.artist)
            head = "♪ " + cut(t_, 26) + (" — " + cut(a_, 18) if a_ else "")
            line = m.line_now()
            return head + ("\n" + line if line else "")

        def sing(dt):
            beat = self.step_t // 520
            if drawn:
                self.k = (self.step_t // 280) % self.app.art.nframes("sing")
            elif beat != (self.step_t - dt) // 520:
                self.set_anim("yawn" if beat % 2 else "happy")
            if self.step_t % 200 < dt:                          # söz değiştikçe aynı balon güncellenir
                tx = text()
                if tx != self.cv.itemcget(self.bub_text, "text") or not self.bub_ms:
                    self.say(tx, 10 ** 6)
                else:
                    self.bub_ms = 10 ** 6
            if not m.playing:
                self.step_t = max(self.step_t, self.step["ms"])
            return False

        return [S("sit", 700, breath=0.01),
                S("sing" if drawn else "happy", R(15000, 25000) if m.lyrics else R(7000, 10000),
                  tick=sing, sway=True, enter=lambda: self.say(text(), 10 ** 6)),
                S("sit", R(6000, 10000), breath=0.01, enter=self.hide_bubble)]

    # ------------------------------------------------ oyun / tam ekran
    def watch_plan(self):
        """Oyun açıkken köşeye çekilir; yatar, izler, ara sıra sırtını dönüp ekrana bakar."""
        l, t, r, b = self.app.area()
        corner = r - 70 * self.app.art.size - 20 * self.app.cats.index(self) * 4
        if abs(self.x - corner) > 25:
            face = 1 if corner > self.x else -1
            up = [] if POSTURE.get(self.anim, 1) >= 2 else [S("stand", 800)]
            return up + [S("walk", 10 ** 6, fms=self.walk_fms(), move=2.2, face=face,
                           until=lambda: abs(self.x - corner) < 14 or not self.app.game_on()),
                         S("stand", 700)]
        self.hide_bubble()
        p = random.random()
        if p < 0.45 and self.app.art.nframes("sleep_back") >= 2:      # sırtını dönüp kıvrılarak uyur
            return [S("sleep_back", R(40000, 90000), fms=900, breath=0.022, sleep=True)]
        if p < 0.85:
            return [S("loaf", 1500, breath=0.014), S("sleep", R(40000, 90000), breath=0.022, sleep=True)]
        if p < 0.93:
            return [S("loaf", R(15000, 30000), breath=0.014)]
        return [S("sit_back", R(15000, 30000), breath=0.01)]      # sırtı dönük oyunu izler

    # ------------------------------------------------ kelebek
    def chase_plan(self):
        """Kelebeği görür, peşinden koşar, yakınına gelince üstüne zıplar."""
        self.last_chase = self.t
        app = self.app

        def bf():
            b_ = app.butterfly
            return b_ if b_ and b_.alive and not b_.leaving else None

        def steer(dt):
            b_ = bf()
            if b_ and not self.turn:
                d = b_.x - self.x
                if abs(d) > 50 and (d > 0) != (self.facing > 0):
                    self.turn_to(1 if d > 0 else -1)
            return False

        def near():
            b_ = bf()
            return not b_ or abs(b_.x - self.x) < 100

        def pounce():
            b_ = bf()
            if not b_:
                return
            l, t, r, b = app.area()
            peak = max(30, min(170, self.y - b_.y - app.art.height("walk") * 0.5))
            self.launch(b_.x, self.y, peak=peak)
            b_.flee()

        b0 = bf()
        face = 1 if (b0 and b0.x > self.x) else -1
        up = self.tr("stand_up") if POSTURE.get(self.anim, 1) < 3 else []
        return [S("sit", 900, face=face, say="!")] + up + [
            S("run", 7000, fms=85, move=4.2, tick=steer, until=near),
            S("stand", 380, squat=True),
            S("leap", 10 ** 6, enter=pounce, until=self.landed),
            S("paw_up", 900, say=random.choice(["Kaçtı!", "Az kalsın!", "Hap!"])),
            S("sit", R(5000, 9000), breath=0.01)]

    # ------------------------------------------------ tırmanma
    def plan_climb(self):
        """Yakındaki bir pencerenin yan kenarına tırmanıp tepesine çıkar."""
        if self.surf is not None or self.mode != "ground":
            return None
        app = self.app
        l, t, r, b = app.area()
        best = None
        for (h, wl, wt_, wr, wb) in app.wins:
            if not (t + 60 < wt_ < b - 110) or wr - wl < 220 or b - wt_ > 700 or wb < b - 40:
                continue
            for ex, face in ((wl - 1, 1), (wr + 1, -1)):
                if not (l + 40 < ex < r - 40) or abs(self.x - ex) > 800:
                    continue
                if not app.visible_edge(h, ex + face * 45, wt_):
                    continue
                score = abs(self.x - ex) + R(0, 200)
                if best is None or score < best[0]:
                    best = (score, h, ex, face)
        if not best:
            return None
        _, h, ex, face = best
        wface = 1 if ex > self.x else -1

        def start():
            rect = app.win_rect(h)
            if not rect:
                return
            self.mode = "climb"
            self.climb = (h, face)
            self.facing, self.turn = face, None
            self.x = rect[1] - 1 if face > 0 else rect[3] + 1
            self.speed = 0.0
            self.surf = None

        up = self.tr("stand_up") if POSTURE.get(self.anim, 1) < 3 else []
        return up + [S("walk", 12000, fms=self.walk_fms(), move=1.6, face=wface, until=lambda: abs(self.x - ex) < 8),
                     S("stand", 450, face=face, squat=True),
                     S("walk", 10 ** 6, fms=120, enter=start, until=lambda: self.mode == "ground"),
                     S("stand", 600)] + self.tr("sit_down") + [S("sit", R(8000, 15000), breath=0.01)]

    def climb_cmd(self):
        steps = self.plan_climb()
        if steps:
            self.play(steps)
        else:
            self.say("Tırmanacak pencere yok", 1800)

    # ------------------------------------------------ seninle ilgilenme
    def come_plan(self, greet=False):
        """Farenin olduğu yere gelip yanına oturur."""
        if self.surf is not None:
            return None
        try:
            px, py = self.win.winfo_pointerxy()
        except tk.TclError:
            return None
        l, t, r, b = self.app.area()
        if not (l < px < r and t < py < b + 60) or abs(px - self.x) < 120:
            return None
        face = 1 if px > self.x else -1
        tx = px - face * 70
        up = self.tr("stand_up") if POSTURE.get(self.anim, 1) < 3 else []
        go = S("run", 6000, fms=85, move=4.0, face=face, until=lambda: abs(self.x - tx) < 30) if greet else \
            S("walk", 9000, fms=self.walk_fms(), move=1.6, face=face, until=lambda: abs(self.x - tx) < 20)
        hello = random.choice(["Hoş geldin! ♥", "Neredeydin? ♥", "Miyav! ♥"]) if greet else \
            random.choice(["miyav?", "Ne yapıyorsun?", "Buradayım ♥", "mrr?"])
        return up + [go, S("stand", 400)] + self.tr("sit_down") + \
            [S("happy", 1800, breath=0.015, say=hello), S("sit", R(6000, 12000), breath=0.01)]

    # ------------------------------------------------ fareyle oyun
    def swat_plan(self, px):
        self.last_swat = self.t
        face = 1 if px > self.x else -1
        return [S("paw_up", 900, face=face, say=random.choice(["!", "Hap!", None])),
                S("sit", R(5000, 9000), breath=0.01)]

    def hunt_plan(self, px):
        """Fare zeminde durursa pusu kurar, sinsice yaklaşır ve üstüne atlar."""
        self.last_swat = self.t
        face = 1 if px > self.x else -1

        def pounce():
            self.launch(px, self.y, peak=45)

        return self.tr("stand_up") + [S("stand", 500, face=face, squat=True),
                S("walk", 5000, fms=200, move=0.7, until=lambda: abs(self.x - px) < 90),
                S("stand", 500, say="...", squat=True),
                S("leap", 10 ** 6, enter=pounce, until=self.landed),
                S("paw_up", 600, say="Yakaladım!"), S("sit", R(5000, 9000), breath=0.01)]

    # ------------------------------------------------ zıplama
    def launch(self, tx, ty, peak=60):
        dy = ty - self.y
        top = min(0.0, dy) - peak
        vy0 = -math.sqrt(2 * GRAV * -top)
        disc = vy0 * vy0 + 2 * GRAV * dy
        t = (-vy0 + math.sqrt(max(disc, 0))) / GRAV
        self.vx = (tx - self.x) / max(t, 1)
        self.vy = vy0
        self.mode = "air"
        self.surf = None
        self.fall_from = self.y

    def landed(self):
        return self.mode == "ground"

    def plan_jump(self):
        l, t, r, b = self.app.area()
        best = None
        for (h, wl, wt_, wr, wb) in self.app.wins:
            if wt_ < t + 40 or h == self.surf:
                continue
            if not (60 < self.y - wt_ < 480):
                continue
            tx = min(max(self.x + self.facing * 110, wl + 60), wr - 60)
            if abs(tx - self.x) > 400 or not self.app.visible_edge(h, tx, wt_):
                continue
            score = abs(tx - self.x) + R(0, 150)
            if best is None or score < best[0]:
                best = (score, tx, wt_)
        if not best:
            return None
        _, tx, ty = best
        face = 1 if tx >= self.x else -1
        return self.tr("stand_up") + [S("stand", 650, face=face, squat=True),
                S("leap", 10 ** 6, enter=lambda: self.launch(tx, ty), until=self.landed),
                S("sit", R(8000, 15000), breath=0.01)]

    # ------------------------------------------------ konuşma balonu
    def say(self, text, ms=1800):
        if not text:
            return
        self.cv.itemconfig(self.bub_text, text=text, state="normal", width=self.app.art.W - 18, justify="center")
        self.cv.itemconfig(self.bub_rect, state="normal")
        self.bub_ms = ms

    def hide_bubble(self):
        self.cv.itemconfig(self.bub_text, state="hidden")
        self.cv.itemconfig(self.bub_rect, state="hidden")
        self.bub_ms = 0

    # ------------------------------------------------ fare
    def on_press(self, e):
        self.drag = {"sx": e.x_root, "sy": e.y_root, "moved": False, "hist": []}

    def on_drag(self, e):
        d = self.drag
        if not d:
            return
        if not d["moved"] and abs(e.x_root - d["sx"]) + abs(e.y_root - d["sy"]) > 6:
            d["moved"] = True
            self.mode = "held"
            self.surf = None
            self.script = []
            self.step = S("hold", 10 ** 9)
            self.step_t = 0
            self.set_anim("hold")
            self.hide_bubble()
        if d["moved"]:
            d["hist"] = (d["hist"] + [(self.t, e.x_root, e.y_root)])[-6:]
            self.x = e.x_root
            self.y = e.y_root + self.app.art.height("hold") - 14 * self.app.art.size
            self.draw()

    def on_release(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        if d["moved"]:
            vx = vy = 0.0
            h = d["hist"]
            if len(h) >= 2 and h[-1][0] > h[0][0]:
                n = max(1, (h[-1][0] - h[0][0]) / TICK)
                vx = max(-22, min(22, (h[-1][1] - h[0][1]) / n))
                vy = max(-22, min(22, (h[-1][2] - h[0][2]) / n))
            self.vx, self.vy = vx, vy
            self.go_air()
        else:
            self.click()

    def click(self):
        now = self.t
        self.last_click = now
        self.clicks = [c for c in self.clicks if now - c < 3500] + [now]
        n = len(self.clicks)
        if self.step and self.step.get("belly"):           # sırt üstünde tıklanırsa keyiflenir
            self.say(random.choice(["prrr ♥", "♥", "mrrr ♥"]), 1400)
            return
        if self.step and self.step.get("sleep"):
            self.play([S("loaf", 1200, breath=0.014), S("yawn", 1500), S("sit", R(5000, 9000), breath=0.01)])
        elif n >= 3:
            self.clicks = []
            self.play(self.tr("lie_down") + self.belly_plan(R(3000, 4500), rubbed=False), say="♥ ♥")
        else:
            self.play([S("happy", 2000, breath=0.015), S("sit", R(6000, 12000), breath=0.01)], say="♥")

    def on_double(self, e=None):
        pass                                                  # hızlı tıklamalar zaten click() ile sayılır

    def on_hover(self, e):
        if self.drag or self.mode != "ground":
            return
        if self.last_motion:
            self.pet += abs(e.x_root - self.last_motion[0]) + abs(e.y_root - self.last_motion[1])
        self.last_motion = (e.x_root, e.y_root)
        self.pet_t = 1200
        st = self.step or {}
        if st.get("belly"):                                 # zaten sırt üstü: kaşındıkça mırlar
            if self.pet > 400:
                self.pet = 0
                self.say(random.choice(["prrr ♥", "♥", "mrrr", "♥ ♥"]), 1500)
            return
        if self.pet < 260 or st.get("move") or self.anim == "leap":
            return
        self.pet = 0
        art = self.app.art
        h = art.height(self.anim)
        top = (art.H - 4) - h                               # kedinin pencere içindeki tepe noktası
        head = getattr(e, "y", top) < top + h * 0.45
        if head and not st.get("purr"):                     # başı okşanınca gözlerini kapatıp mırlar
            self.play([S("happy", R(3000, 4500), breath=0.02, purr=True), S("sit", R(5000, 9000), breath=0.01)],
                      say="prrr ♥")
        elif not head:                                      # karnına gelince sırt üstü yuvarlanır
            self.play(self.belly_plan(R(2500, 4000), rubbed=True), say="♥")

    def back_sleep_plan(self):
        """Sırtını dönüp kıvrılarak uyur (çizim varsa), yoksa arkası dönük oturup uyuklar."""
        if self.app.art.nframes("sleep_back") >= 2:
            return [S("sit_back", 1500, breath=0.01),
                    S("sleep_back", R(40000, 80000), fms=900, breath=0.022, sleep=True, say="z z", say_ms=10 ** 9)]
        return [S("sit_back", R(30000, 50000), breath=0.02, sleep=True, say="z z", say_ms=10 ** 9)]

    def belly_plan(self, ms, rubbed=True):
        """Sırt üstü yuvarlanır, kaşındıkça orada kalıp patileriyle oynar, sonra doğrulur."""
        if self.app.art.nframes("roll") < 6:
            return [S("loaf", R(6000, 10000), breath=0.022, purr=True), S("sit", R(5000, 9000), breath=0.01)]
        start = self.t

        def still_rubbed():
            return self.t - start > ms and (not rubbed or self.pet_t <= 0)

        return [S("roll", 420, seq=(0, 1, 2), fms=140, once=True, belly=True),
                S("roll", 10 ** 6, seq=(2, 3), fms=480, belly=True, breath=0.02, purr=True,
                  until=still_rubbed, say="prrr ♥"),
                S("roll", 420, seq=(3, 4, 5), fms=140, once=True, belly=True),
                S("loaf", R(3000, 6000), breath=0.014), S("sit", R(5000, 9000), breath=0.01)]

    def on_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="Sev ♥", command=lambda: self.on_release_click())
        m.add_command(label="Sohbet et (Ctrl+Ş)", command=lambda: self.app.toggle_chat(self))
        m.add_command(label="Uyut", command=lambda: self.play(
            [S("loaf", 2500, breath=0.014),
             S("sleep", R(60000, 120000), breath=0.022, sleep=True, say="z z", say_ms=10 ** 9)]))
        m.add_command(label="Uyandır", command=lambda: self.play(
            [S("yawn", 1500), S("stretch", 1800), S("sit", R(5000, 9000), breath=0.01)]))
        do = tk.Menu(m, tearoff=0)
        for label, fn, _w in self.actions():
            do.add_command(label=label, command=lambda fn=fn, label=label: self.play(
                fn() or [S("sit", 1200, say="Uygun pencere yok" if "Pencere" in label else "Buradayım ♥"),
                         S("sit", R(5000, 9000), breath=0.01)]))
        do.add_command(label="Kelebek getir", command=self.app.spawn_butterfly)
        m.add_cascade(label="Ne yapsın?", menu=do)
        m.add_separator()
        size_menu = tk.Menu(m, tearoff=0)
        for name, val in SIZES.items():
            size_menu.add_radiobutton(label=name, value=val, variable=self.app.size_var,
                                      command=self.app.apply_size)
        m.add_cascade(label="Boyut", menu=size_menu)
        m.add_checkbutton(label="Benle uğraşmasın", variable=self.app.calm_var, command=self.app.toggle_calm)
        m.add_checkbutton(label="Oyun modu (köşede uyusun)", variable=self.app.game_var,
                          command=self.app.toggle_game)
        m.add_command(label="Bir kedi daha", command=lambda: self.app.add_cat(self.x + 90 * self.facing))
        m.add_checkbutton(label="Bilgisayar açılınca başlat", variable=self.app.startup_var,
                          command=self.app.toggle_startup)
        m.add_separator()
        m.add_command(label="Bu kediyi kapat", command=self.close)
        m.add_command(label="Hepsini kapat", command=self.app.quit)
        m.tk_popup(e.x_root, e.y_root)

    def talk(self, on):
        """Sohbet açıkken yerinde oturur; cevap gelirken ağzını oynatır."""
        if self.mode != "ground":
            return
        if on:
            anim = "sing" if self.app.art.nframes("sing") >= 4 else "happy"
            self.play([S(anim, 10 ** 9, fms=260, chat=True)])
        else:
            self.play([S("sit", 10 ** 9, breath=0.01, chat=True)])

    def actions(self):
        """Menüdeki her hareket: (ad, plan üreten fonksiyon, kendi kendine seçilme ağırlığı)."""
        sit = lambda: [S("sit", R(6000, 12000), breath=0.01)]
        music = bool(self.app.media and self.app.media.playing and self.app.media.title)
        calm = self.app.calm_var.get()
        return [
            ("Otursun", lambda: self.tr("sit_down") + sit() if POSTURE.get(self.anim, 1) >= 2
             else self.tr("sit_up") + sit() if POSTURE.get(self.anim, 1) == 0 else sit(), 0),
            ("Yatsın", lambda: self.tr("lie_down") + [S("loaf", R(15000, 25000), breath=0.014)], 1.0),
            ("Sırtını dönüp uyusun", lambda: self.back_sleep_plan(), 0.7),
            ("Karnını göstersin", lambda: self.belly_plan(R(3000, 5000), rubbed=False), 1.0),
            ("Gerinsin", lambda: [S("stretch", 1800)] + sit(), 1.0),
            ("Esnesin", lambda: [S("yawn", 1600)] + sit(), 1.0),
            ("Yalansın", lambda: [S("lick", R(4000, 6000), breath=0.006)] + sit(), 1.4),
            ("Pati atsın", lambda: [S("paw_up", 1000, say=random.choice(["Hap!", None]))] + sit(), 0.8),
            ("Mutlu olsun", lambda: [S("happy", 2500, breath=0.015, say="♥")] + sit(), 1.0),
            ("Arkasını dönsün", lambda: [S("sit_back", R(8000, 14000), breath=0.01)] + sit(), 0.9),
            ("Şarkı söylesin", lambda: self.sing_plan(forced=True), 1.2 if music and self.t - self.last_song > 90000 else 0),
            ("Biraz yürüsün", lambda: self.walk_plan(), 1.5),
            ("Koşsun", lambda: self.tr("stand_up") + [S("stand", 400), S("run", R(1500, 2500), fms=85, move=5.5),
                                                      S("stand", 600)] + self.tr("sit_down") + sit(), 0.6),
            ("Pencereye zıplasın", lambda: self.plan_jump(), 0.7),
            ("Pencereye tırmansın", lambda: self.plan_climb(), 0.7),
            ("Yanıma gelsin", lambda: self.come_plan(), 0 if calm else 0.5),
        ]

    def free_will(self):
        """Menüdeki hareketlerden canı ne isterse onu kendi kendine yapar."""
        acts = [(fn, w) for _l, fn, w in self.actions() if w > 0]
        for _ in range(3):
            pick = random.uniform(0, sum(w for _f, w in acts))
            for fn, w in acts:
                pick -= w
                if pick <= 0:
                    steps = fn()
                    if steps:
                        return steps
                    break
        return None

    def on_release_click(self):
        self.click()

    def jump_cmd(self):
        steps = self.plan_jump()
        if steps:
            self.play(steps)
        else:
            self.say("Zıplanacak pencere yok", 1800)

    def close(self):
        self.win.destroy()
        if self in self.app.cats:
            self.app.cats.remove(self)
            self.app.settings["cats"] = max(1, len(self.app.cats))
            save_settings(self.app.settings)
        if not self.app.cats:
            self.app.quit()

    # ------------------------------------------------ fizik
    def physics(self, dt):
        app = self.app
        l, t, r, b = app.area()
        if self.mode == "air":
            prev = self.y
            self.vy = min(self.vy + GRAV, 30)
            self.x += self.vx
            self.y += self.vy
            if self.x < l + 30 or self.x > r - 30:
                self.vx = -self.vx * 0.4
                self.x = min(max(self.x, l + 30), r - 30)
            if self.vy > 0:
                land = (b, None) if self.y >= b else None
                for (h, wl, wt_, wr, wb) in app.wins:
                    if prev <= wt_ <= self.y and wl + 15 < self.x < wr - 15 and wt_ > t + 30 \
                            and app.visible_edge(h, self.x, wt_):
                        if land is None or wt_ < land[0]:
                            land = (wt_, h)
                if land:
                    self.y, self.surf = land
                    if self.surf:
                        self.surf_l = app.win_rect(self.surf)[1]
                    height = self.y - self.fall_from
                    self.mode = "ground"
                    self.vx = self.vy = 0.0
                    self.squash = 180
                    if height > 40:
                        self.script = [S("stand", 350, squat=True)] + self.script
            return
        if self.mode == "climb":
            h, face = self.climb
            rect = app.win_rect(h)
            if not rect or rect[2] <= t + 30:
                self.mode = "ground"
                self.vx, self.vy = -1.5 * face, 0.0
                self.go_air()
                return
            _, wl, wt_, wr, wb = rect
            self.x = wl - 1 if face > 0 else wr + 1          # pencere kayarsa onunla gider
            self.y -= 1.5 * app.art.size / 0.8
            if self.y <= wt_ + 2:                             # tepeye vardı: üstüne çıkar
                self.mode = "ground"
                self.climb = None
                self.surf, self.surf_l = h, wl
                self.y = wt_
                self.x += face * 45 * app.art.size
                self.squash = 180
            return
        if self.mode != "ground":
            return
        if self.surf is not None:
            rect = app.win_rect(self.surf)
            if not rect or rect[2] <= t + 30 or not app.visible_edge(self.surf, self.x, rect[2]):
                self.drop()
                return
            _, wl, wt_, wr, wb = rect
            self.x += wl - self.surf_l          # pencere taşınırsa onunla gider
            self.surf_l = wl
            self.y = wt_
            if not (wl - 5 < self.x < wr + 5):
                self.drop()
                return
            lo, hi = wl + 30, wr - 30
        else:
            self.y = b
            lo, hi = l + 60 * app.art.size, r - 60 * app.art.size
        st = self.step or {}
        target = st.get("move", 0.0)
        # yumuşak hızlanma ve adım sonunda yavaşlama
        if target and st["ms"] - self.step_t < 450:
            target *= max(0.0, (st["ms"] - self.step_t) / 450)
        self.speed += (target - self.speed) * (0.08 if target else 0.3)
        if abs(self.speed) < 0.02:
            self.speed = 0.0
        if self.speed and not self.turn:
            self.x += self.speed * self.facing * app.art.size / 0.8
            if self.x < lo or self.x > hi:
                if self.surf is not None and random.random() < 0.2 and (self.x < lo - 20 or self.x > hi + 20):
                    self.drop()
                    return
                self.x = min(max(self.x, lo), hi)
                self.speed = 0.0
                self.turn_to(1 if self.x <= lo else -1)

    def go_air(self, after=None):
        self.mode = "air"
        self.surf = None
        self.fall_from = self.y
        self.script = after if after is not None else [S("sit", R(5000, 9000), breath=0.01)]
        self.step = S("leap", 10 ** 6, until=self.landed)
        self.step_t = 0
        self.set_anim("leap")

    def drop(self):
        self.vy = 0
        self.vx = 1.5 * self.facing
        self.go_air()

    # ------------------------------------------------ döngü
    def update(self, dt):
        self.t += dt
        if self.mode != "held":
            self.physics(dt)
        st = self.step
        self.step_t += dt
        self.frame_t += dt
        if st and st.get("seq"):
            seq, fms = st["seq"], st["fms"]
            i = int(self.step_t // fms)
            i = min(i, len(seq) - 1) if st.get("once") else i % len(seq)
            if seq[i] != self.k:
                if fms >= 200 and self.shown:
                    d = int(min(FADE_MS, fms * 0.6))
                    self.fade = (self.shown[0], self.shown[1], d, d, 0)
                self.k = seq[i]
        elif st and self.frame_t >= st.get("fms", 10 ** 9):
            self.frame_t = 0
            if st.get("once"):
                self.k = min(self.k + 1, self.app.art.nframes(self.anim) - 1)
            else:
                self.k += 1
            if st["fms"] >= 200 and self.shown:            # kareler arasında yumuşak erime
                d = int(min(FADE_MS, st["fms"] * 0.6))
                self.fade = (self.shown[0], self.shown[1], d, d, 0)
        if self.fade:
            a, k, ms, tot, rise = self.fade
            self.fade = (a, k, ms - dt, tot, rise) if ms > dt else None
        if self.turn:
            f, ms, tot, drawn = self.turn
            self.turn = (f, ms - dt, tot, drawn) if ms > dt else None
        if self.squash:
            self.squash = max(0, self.squash - dt)
        if self.bub_ms:
            self.bub_ms -= dt
            if self.bub_ms <= 0:
                self.hide_bubble()
        if self.pet_t:
            self.pet_t -= dt
            if self.pet_t <= 0:
                self.pet, self.last_motion, self.pet_t = 0, None, 0
        if self.t % 500 < dt and self.mode == "ground":
            self.look_at_cursor()
        art = self.app.art
        if self.anim in ("sit", "loaf") and art.nframes(self.anim) >= 4 and not st.get("seq") \
                and st.get("fms", 10 ** 9) >= 10 ** 9:
            self.idle_tick(dt)
        elif self.mode == "air" and self.anim == "leap" and art.nframes("leap") >= 5:
            self.k = 2 if self.vy < -4 else (3 if self.vy < 4 else 4)
        if st and self.mode != "held":
            if st.get("tick"):
                st["tick"](dt)
            done = (st.get("until") and st["until"]()) or self.step_t >= st["ms"]
            if done and self.mode == "ground":
                self.next_step()
        self.draw()

    def idle_tick(self, dt):
        """Otururken/yatarken donuk durmaz: göz kırpar, etrafa bakar, uyuklar."""
        self.idle_t -= dt
        if self.idle_t > 0:
            return
        if not self.idle:
            r = random.random()
            if self.anim == "sit":           # 0 düz, 1 yukarı-yana, 2 yarı kapalı, 3 kapalı, 4 yukarı, 5 düz
                if r < 0.45:
                    self.idle = [(2, 70), (3, 110), (2, 70), (0, R(1800, 3500))]
                elif r < 0.65:
                    self.idle = [(1, R(1500, 3000)), (0, R(1500, 3000))]
                elif r < 0.85:
                    self.idle = [(4, R(1200, 2500)), (5, R(1500, 3000))]
                else:
                    self.idle = [(2, 400), (3, R(1500, 2500)), (2, 300), (0, R(1500, 3000))]
            else:                            # loaf: 0 açık, 1 yarı, 2 kapalı, 3 yarı-bakış
                if r < 0.5:
                    self.idle = [(1, 120), (2, 160), (1, 120), (0, R(2500, 5000))]
                elif r < 0.8:
                    self.idle = [(1, 500), (2, R(2000, 4000)), (1, 400), (0, R(2000, 4000))]
                else:
                    self.idle = [(3, R(1500, 3000)), (0, R(2000, 4000))]
        k, ms = self.idle.pop(0)
        k = min(k, self.app.art.nframes(self.anim) - 1)
        if k != self.k and ms > 250 and self.shown:       # uzun bakışlar erir, göz kırpma hızlı
            self.fade = (self.shown[0], self.shown[1], 220, 220, 0)
        self.k = k
        self.idle_t = ms

    def look_at_cursor(self):
        """Otururken fare hareket ederse yavaşça ona doğru döner."""
        st = self.step or {}
        if st.get("move") or st.get("sleep") or st.get("chat") or self.anim not in ("sit", "sit_side", "loaf", "stand"):
            return
        try:
            px, py = self.win.winfo_pointerxy()
        except tk.TclError:
            return
        moved = self.cursor_seen and abs(px - self.cursor_seen[0]) + abs(py - self.cursor_seen[1]) > 40
        self.cursor_still = 0 if (moved or not self.cursor_seen) else self.cursor_still + 500
        self.cursor_seen = (px, py)
        bf = self.app.butterfly
        if bf and bf.alive and self.t - self.last_turn > 2500 and abs(bf.x - self.x) > 60 \
                and (bf.x > self.x) != (self.facing > 0):
            self.last_turn = self.t                          # kelebeği gözüyle takip eder
            self.turn_to(1 if bf.x > self.x else -1)
            return
        if self.app.game_on() or self.app.calm_var.get() or self.app.chat or self.pet_t > 0 \
                or self.t - self.last_click < 3000:
            return
        dx, dy = px - self.x, py - self.y
        head = self.app.art.height(self.anim)
        cool = self.t - self.last_swat > 6000
        # fare kafasının hemen yanında oynuyorsa pati atar
        if cool and moved and abs(dx) < 120 and -head - 70 < dy < -head * 0.2 and random.random() < 0.3:
            self.play(self.swat_plan(px))
            return
        # fare zeminde, önünde bir süre durursa avlanır
        if cool and self.cursor_still >= 1500 and 90 < abs(dx) < 380 and -60 < dy < 15 \
                and self.surf is None and random.random() < 0.35:
            self.play(self.hunt_plan(px))
            return
        if moved and 120 < abs(dx) < 700 and self.t - self.last_turn > 4000 and self.t - self.last_click > 3000 \
                and random.random() < 0.5:
            self.last_turn = self.t
            self.turn_to(1 if dx > 0 else -1)

    def draw(self):
        art = self.app.art
        st = self.step or {}
        sx = sy = 1.0
        dy = 0.0
        br = st.get("breath", 0)
        if br:
            ph = math.sin(self.t / 1000 * math.tau / (3.6 if st.get("sleep") else 2.8))
            sy += br * ph
            sx -= br * 0.35 * ph
        if self.anim == "walk" and self.speed:
            ph = (self.frame_t / max(1, st.get("fms", 260)))
            dy = -math.sin(ph * math.pi) * 1.6 * art.size * min(1, self.speed)
        elif self.anim == "run":
            dy = -abs(math.sin(self.t / 85 * math.pi / 2)) * 3 * art.size
        elif self.mode == "held":
            sx += 0.025 * math.sin(self.t / 220)
        elif self.mode == "air":                         # havada çizgi film gibi uzar
            st_ = min(0.12, abs(self.vy) * 0.007)
            sy += st_
            sx -= st_ * 0.6
        if st.get("squat"):                              # zıplamadan önce çizimi sıkıştırarak çömelir
            q = min(1.0, self.step_t / 300)
            sy *= 1 - 0.13 * q
            sx *= 1 + 0.05 * q
        if st.get("sway"):                               # şarkı söylerken ritimle sallanır
            sx += 0.03 * math.sin(self.t / 520 * math.pi)
            dy -= abs(math.sin(self.t / 520 * math.pi)) * 2 * art.size
        if self.squash:
            q = ease(self.squash / 180)
            sy -= 0.12 * q
            sx += 0.07 * q
        facing = self.facing
        anim, k = self.anim, self.k
        if self.turn:
            f0, ms, tot, drawn = self.turn
            p = 1 - ms / tot
            if drawn:                                   # Codex'in dönüş kareleri: yandan → önden → öbür yan
                anim, k = "turn", min(art.nframes("turn") - 1, int(p * art.nframes("turn")))
                facing = f0
            else:                                       # yatayda daralıp öbür yöne açılır
                sx *= max(0.12, abs(math.cos(p * math.pi)))
                if p < 0.5:
                    facing = f0
        sx = round(sx / 0.008) * 0.008
        sy = round(sy / 0.006) * 0.006
        blend = None
        if self.fade:
            pa, pk, ms, tot, rise = self.fade
            pk %= art.nframes(pa)
            q = ms / tot
            if (pa, pk) != (self.anim, self.k % art.nframes(self.anim)):
                w = round(ease(q) / 0.1) * 0.1                  # 10 kademeli erime
                if w > 0.01:
                    blend = (pa, pk, round(min(w, 0.9), 2))
            if rise > 0:                                         # kalkarken alttan yükselir
                sy *= 1 - 0.1 * ease(q)
            elif rise < 0:                                       # yatarken yavaşça çöker
                sy *= 1 + 0.04 * ease(q)
                sx *= 1 - 0.03 * ease(q)
            sx = round(sx / 0.008) * 0.008
            sy = round(sy / 0.006) * 0.006
        if anim == "turn":
            blend = None
        rot = 0
        if self.mode == "climb":                         # pencere kenarında dikine yürür
            anim, k, facing, blend, dy = "walk", self.k, self.facing, None, 0
            rot = 90 if facing > 0 else -90
        img, w, h, cx = art.render(anim, k, facing, sx, sy, blend, rot)
        self.shown = (self.anim, self.k % art.nframes(self.anim))
        self.cv.itemconfig(self.sprite, image=img)
        base = art.H - 4
        self.cv.coords(self.sprite, art.W / 2 - cx, base - h + dy)
        if self.bub_ms:
            bx = art.W / 2 + 22 * self.facing
            by = base - h - 12
            self.cv.coords(self.bub_text, bx, by)
            x0, y0, x1, y1 = self.cv.bbox(self.bub_text)
            sx_ = min(0, art.W - 4 - (x1 + 6)) or max(0, 4 - (x0 - 6))   # tuvalin dışına taşmasın
            sy_ = max(0, 4 - (y0 - 2))
            if sx_ or sy_:
                self.cv.coords(self.bub_text, bx + sx_, by + sy_)
                x0, y0, x1, y1 = self.cv.bbox(self.bub_text)
            self.cv.coords(self.bub_rect, x0 - 6, y0 - 2, x1 + 6, y1 + 2)
        g = (art.W, art.H, int(self.x - art.W / 2), int(self.y - base + 3))
        if g != self.geom:
            self.geom = g
            self.win.geometry("%dx%d+%d+%d" % g)

    def resize(self):
        self.cv.config(width=self.app.art.W, height=self.app.art.H)
        self.geom = None


# ---------------------------------------------------------------- uygulama
class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.settings = load_settings()
        size = self.settings.get("size", SIZES["Orta"])
        self.art = Art(size)
        self.size_var = tk.DoubleVar(self.root, value=size)
        self.startup_var = tk.BooleanVar(self.root, value=os.path.exists(STARTUP_LNK))
        self._area, self._area_t = None, 0
        self.wins, self._wins_t = [], 0
        self.fullscreen = None
        self._fs_t = 0
        self.calm_var = tk.BooleanVar(self.root, value=bool(self.settings.get("calm", False)))
        self.game_var = tk.BooleanVar(self.root, value=bool(self.settings.get("game", False)))
        self.butterfly = None
        self._bf_t = R(60000, 150000)              # ilk kelebek 1-2.5 dk sonra
        self._was_idle = False
        self._idle_t = 0
        self.media = MediaWatcher()
        self.ui_q = queue.Queue()
        self.llm = BilgeBrain(lambda k, v: self.ui_q.put(("llm", k, v)))
        self.hotkey = Hotkey(lambda k, v: self.ui_q.put(("hotkey", k, v)))
        self.chat = None
        self.chat_log = [tuple(x) for x in load_memory().get("gecmis", [])][-40:]
        self.cats = []
        for _ in range(max(1, int(self.settings.get("cats", 1)))):
            self.add_cat()
        self.loop()

    def area(self):
        if self.fullscreen:                       # oyunda görev çubuğu yok: zemin ekranın altı
            return self.fullscreen
        if self._area is None or self._area_t <= 0:
            self._area, self._area_t = work_area(), 2000
        return self._area

    def toggle_chat(self, cat=None):
        if self.chat:
            self.chat.destroy()
            self.chat = None
            c = self.chat_cat
            if c in self.cats and c.mode == "ground":
                c.play([S("sit", R(4000, 8000), breath=0.01)])
            return
        if not self.cats:
            return
        c = cat or self.cats[0]
        self.chat_cat = c
        if pc_kontrol is not None:
            pc_kontrol.remember_foreground()      # "şunu yaz: …" bu pencereye yazar
        c.hide_bubble()
        if c.mode == "ground":
            c.play((self.tr_sit(c)) + [S("sit", 10 ** 9, breath=0.01, chat=True)], say="Miyav? ♥")
        self.chat = ChatBox(self, c)
        self.llm.preload()

    @staticmethod
    def tr_sit(c):
        p = POSTURE.get(c.anim, 1)
        return c.tr("sit_down") if p >= 2 else (c.tr("sit_up") if p == 0 else [])

    def remind(self, msg):
        """Hatırlatıcı zamanı geldi: kedi söyler, sohbet açıksa oraya da yazar."""
        if self.chat:
            self.chat.write("Şeker: ", "cat")
            self.chat.write(msg + "\n")
        c = getattr(self, "chat_cat", None) or (self.cats[0] if self.cats else None)
        if c in self.cats and c.mode == "ground":
            c.play([S("happy", 1500, say=msg, say_ms=9000), S("sit", 8000, breath=0.01)])

    def save_chat(self):
        mem = self.llm.mem
        mem["gecmis"] = [list(x) for x in self.chat_log[-40:]]
        save_memory(mem)

    def do_action(self, label):
        """Bilge'nin anladığı komutu kediye yaptırır (sohbet kutusu açık kalır)."""
        c = getattr(self, "chat_cat", None) or (self.cats[0] if self.cats else None)
        if c is None or c not in self.cats:
            return
        if label == "Kelebek getir":
            self.spawn_butterfly()
            return
        if label == "Rahat bıraksın":
            self.calm_var.set(True)
            self.toggle_calm()
            return
        if label == "Oyun modu":
            self.game_var.set(True)
            self.toggle_game()
            return
        if label == "Uyusun":
            steps = [S("loaf", 2000, breath=0.014), S("sleep", R(60000, 120000), breath=0.022, sleep=True)]
        else:
            fn = {l: f for l, f, _w in c.actions()}.get(label)
            steps = fn() if fn else None
        if steps and c.mode == "ground":
            c.play(steps)

    def drain(self):
        while True:
            try:
                src, kind, val = self.ui_q.get_nowait()
            except queue.Empty:
                break
            if src == "hotkey":
                self.toggle_chat()
            elif src == "llm" and kind == "later":
                sec, msg = val
                self.root.after(int(sec * 1000), lambda m=msg: self.remind(m))
            elif src == "llm" and kind == "action":
                self.do_action(val)
            elif src == "llm" and self.chat:
                self.chat.on_event(kind, val)

    def game_on(self):
        return bool(self.fullscreen) or self.game_var.get()

    def toggle_calm(self):
        self.settings["calm"] = self.calm_var.get()
        save_settings(self.settings)
        for c in self.cats:
            if self.calm_var.get():
                c.say("Tamam, rahat bırakıyorum", 1800)

    def toggle_game(self):
        self.settings["game"] = self.game_var.get()
        save_settings(self.settings)
        if self.butterfly and self.game_var.get():
            self.butterfly.leave()
        for c in self.cats:
            if c.mode == "ground":
                c.surf = None if self.game_var.get() else c.surf
                c.play(c.watch_plan() if self.game_on() else
                       [S("yawn", 1500), S("stretch", 1800), S("sit", R(5000, 9000), breath=0.01)])

    def spawn_butterfly(self):
        if self.butterfly and self.butterfly.alive:
            return
        self.butterfly = Butterfly(self)

    def check_fullscreen(self):
        try:
            fs = fullscreen_rect()
        except Exception:
            fs = None
        if fs == "self":
            return
        if fs != self.fullscreen:
            was = self.game_on()
            self.fullscreen = fs
            if was == self.game_on():
                return
            if fs and self.butterfly:
                self.butterfly.leave()
            for c in self.cats:
                if c.mode == "ground":
                    c.surf = None
                    c.play(c.watch_plan() if self.game_on() else [S("stand", 600), S("sit", R(5000, 9000), breath=0.01)])

    def win_rect(self, h):
        for w in self.wins:
            if w[0] == h:
                return w
        return None

    def visible_edge(self, h, x, y):
        """Pencerenin üst kenarı x noktasında başka bir pencerenin altında kalıyor mu?"""
        for w in self.wins:
            if w[0] == h:
                return True
            if w[1] <= x <= w[3] and w[2] <= y + 4 <= w[4]:
                return False
        return False

    def add_cat(self, x=None):
        self.cats.append(Cat(self, x))
        self.settings["cats"] = len(self.cats)
        save_settings(self.settings)

    def apply_size(self):
        self.art.set_size(float(self.size_var.get()))
        for c in self.cats:
            c.resize()
        self.settings["size"] = self.art.size
        save_settings(self.settings)

    def toggle_startup(self):
        try:
            set_startup(self.startup_var.get())
        except Exception:
            pass
        self.startup_var.set(os.path.exists(STARTUP_LNK))

    def loop(self):
        self._area_t -= TICK
        self._wins_t -= TICK
        if self._wins_t <= 0:
            try:
                self.wins = list_windows()
            except Exception:
                self.wins = []
            self._wins_t = 150
        self._fs_t -= TICK
        if self._fs_t <= 0:
            self._fs_t = 1000
            self.check_fullscreen()
        for c in list(self.cats):
            try:
                c.update(TICK)
            except tk.TclError:
                pass
        # kelebek ara sıra gelir
        if self.butterfly:
            try:
                self.butterfly.update(TICK)
            except tk.TclError:
                self.butterfly = None
        elif not self.game_on():
            self._bf_t -= TICK
            if self._bf_t <= 0:
                self._bf_t = R(240000, 480000)
                self.spawn_butterfly()
        # uzun süre yoktun, geri gelince karşılar
        self._idle_t -= TICK
        if self._idle_t <= 0:
            self._idle_t = 1000
            try:
                idle = idle_ms()
            except Exception:
                idle = 0
            if self._was_idle and idle < 1500 and not self.calm_var.get() and not self.game_on() and self.cats:
                c = self.cats[0]
                if c.mode == "ground":
                    steps = c.come_plan(greet=True)
                    c.play(steps or [S("happy", 2000, breath=0.015, say="Hoş geldin! ♥"),
                                     S("sit", R(6000, 10000), breath=0.01)])
            self._was_idle = idle > 120000
        self.drain()
        if random.random() < 0.002:
            self.llm.maybe_unload()
        if self.chat:
            if self.chat_cat not in self.cats:
                self.chat.destroy()
                self.chat = None
            else:
                self.chat.place()
        if random.random() < 0.02:
            for c in self.cats:
                c.win.attributes("-topmost", True)
        self.root.after(TICK, self.loop)

    def quit(self):
        self.media.stop()
        self.llm.stop()
        self.hotkey.stop()
        self.settings["cats"] = max(1, len(self.cats))
        save_settings(self.settings)
        self.root.destroy()


if __name__ == "__main__":
    App().root.mainloop()
