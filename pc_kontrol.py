"""Şeker'in Türkçe PC komutları. Ayrıştırma, Windows'a erişmeden çalışır."""

from __future__ import annotations

from configparser import ConfigParser
import ctypes as ct
from ctypes import wintypes as wt
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
import difflib
from functools import cache, lru_cache
import os
from pathlib import Path
import re
import shutil
import threading
import time
from urllib.parse import quote_plus, urlsplit
from uuid import UUID
import webbrowser


@dataclass
class Command:
    kind: str
    arg: str = ""
    extra: str = ""


@dataclass
class Result:
    reply: str
    action: str | None = None
    needs_confirm: bool = False
    later: tuple[float, str] | None = None


_LETTERS = str.maketrans("İıŞşĞğÇçÖöÜü’‘ʼ`", "iissggccoouu''''")


def _fold(text: str) -> str:
    """Eşleşme konumları özgün metindeki konumlarla aynı kalır."""
    return text.translate(_LETTERS).lower()


_APPS = {
    "not defteri": ("Not Defteri", "notepad"),
    "hesap makinesi": ("Hesap Makinesi", "calc", "calculator", "calculatorapp"),
    "paint": ("Paint", "mspaint"),
    "dosya gezgini": ("Dosya Gezgini", "explorer"),
    "ayarlar": ("Ayarlar", "systemsettings"),
    "gorev yoneticisi": ("Görev Yöneticisi", "taskmgr"),
    "chrome": ("Chrome", "chrome"),
    "edge": ("Edge", "msedge"),
    "firefox": ("Firefox", "firefox"),
    "vs code": ("VS Code", "code"),
    "discord": ("Discord", "discord"),
    "spotify": ("Spotify", "spotify"),
    "steam": ("Steam", "steam"),
    "whatsapp": ("WhatsApp", "whatsapp", "whatsapp.root"),
    "telegram": ("Telegram", "telegram"),
    "word": ("Word", "winword"),
    "excel": ("Excel", "excel"),
    "powerpoint": ("PowerPoint", "powerpnt"),
    "teams": ("Teams", "ms-teams"),
    "outlook": ("Outlook", "outlook"),
    "opera": ("Opera", "opera"),
    "zen": ("Zen Tarayıcı", "zen"),
    "claude": ("Claude", "claude"),
    "chatgpt": ("ChatGPT", "chatgpt", "codex"),
    "medal": ("Medal", "medal"),
    "obs": ("OBS", "obs64", "obs"),
    "vlc": ("VLC", "vlc"),
    "brave": ("Brave", "brave"),
}
_PROCESSES = {exe: key for key, (_, *exes) in _APPS.items() for exe in exes}
_ALIASES = {
    **{key: key for key in _APPS}, **_PROCESSES,
    "google chrome": "chrome", "microsoft edge": "edge", "mozilla firefox": "firefox",
    "visual studio code": "vs code", "vscode": "vs code", "telegram desktop": "telegram",
    "hesap makinasi": "hesap makinesi", "gezgin": "dosya gezgini",
}
_SITES = {
    "youtube": "www.youtube.com", "github": "github.com", "instagram": "www.instagram.com",
    "google": "www.google.com", "twitter": "x.com", "facebook": "www.facebook.com",
    "reddit": "www.reddit.com", "gmail": "mail.google.com", "twitch": "www.twitch.tv",
    "wikipedia": "tr.wikipedia.org", "chatgpt": "chatgpt.com", "netflix": "www.netflix.com",
}
# Windows KNOWNFOLDERID değerleri. Yerelleştirilmiş klasör adlarına bağlı değiliz.
_FOLDERS = {
    "indirilenler": "374DE290-123F-4565-9164-39C4925E467B",
    "belgeler": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "masaustu": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "resimler": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "muzik": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videolar": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}


def _http_url(value: str) -> str | None:
    """Sadece alan adı içeren HTTP(S) adreslerine izin ver."""
    if re.search(r'[\s\x00-\x1f\x7f\\<>"]', value) or value.startswith(("/", "-")):
        return None
    url = value if "://" in value else "https://" + value
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or parts.username is not None:
            return None
        host = (parts.hostname or "").encode("idna").decode("ascii")
        if parts.port == 0 or parts.netloc.endswith(":"):
            return None
    except ValueError:
        return None
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        return None
    if host.split(".")[-1] in {"exe", "lnk", "bat", "cmd", "ps1", "vbs", "url", "msi"}:
        return None
    return url


_NUMBERS = {
    "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7,
    "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30, "kirk": 40,
    "elli": 50, "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90,
    "yarim": 0.5,
}
_UNITS = {"sn": 1, "saniye": 1, "dk": 60, "dakika": 60, "saat": 3600, "sa": 3600}


def _seconds(duration: str) -> float:
    match = re.fullmatch(r"(\d{1,9}|[a-z]+(?:\s+[a-z]+)?)\s*(saniye|sn|dakika|dk|saat|sa)", _fold(duration))
    if not match:
        return 0
    number, unit = match.groups()
    if number.isdecimal():
        count = int(number)
    elif " " in number:
        tens, ones = (_NUMBERS.get(w, 0) for w in number.split())
        if tens < 10 or not 1 <= ones <= 9:
            return 0
        count = tens + ones
    else:
        count = _NUMBERS.get(number, 0)
    return float(count * _UNITS[unit])


# Ek ayırma ve yaklaşık eşleştirme yalnızca tanımaya yarar.
# Bir komutun serbest metin alanları daima özgün metinden alınır.
_CASES = frozenset("yi yu ya ye ni nu na ne imi umu i u a e da de ta te dan den".split())
_LOCATIVE = frozenset(("da", "de", "ta", "te", "dan", "den"))
_BROWSERS = ("chrome", "firefox", "edge", "opera", "brave")
_DESTINATIONS = {
    "google": "google", "gogle": "google", "gugil": "google", "gugul": "google",
    "tarayici": "google", "tarayiciyi": "google", "browser": "google",
    "internet": "google", "web": "google", "youtube": "youtube",
    "yutub": "youtube", "yt": "youtube",
}
_TARGETS = {
    **{name: ("open_app", app) for name, app in _ALIASES.items()},
    **{name: ("open_folder", name) for name in _FOLDERS},
    **{name: ("open_url", site) for name, site in _SITES.items()},
    **{name: ("open_url", _SITES[site]) for name, site in _DESTINATIONS.items()},
    "masa ustu": ("open_folder", "masaustu"),
    "notdefteri": ("open_app", "not defteri"),
    "hesapmakinesi": ("open_app", "hesap makinesi"),
}
_NOUNS = {
    "uygulama": "window", "program": "window", "pencere": "window",
    "uygulamalar": "window", "programlar": "window", "pencereler": "window",
    "acik": "acik", "aciklar": "acik", "acikta": "acik",
    "ekran": "ekran", "ekranin": "ekran", "goruntusu": "goruntusu",
    "fotografi": "goruntusu", "screenshot": "ss", "ss": "ss",
    "ses": "ses", "sesi": "ses", "sessize": "sessize",
    "muzik": "muzik", "muzigi": "muzik", "sarki": "sarki", "sarkiyi": "sarki",
    "sarkisi": "sarkisi", "sarkisini": "sarkisi", "parca": "sarki",
    "sonraki": "sonraki", "siradaki": "sonraki", "onceki": "onceki",
    "bilgisayar": "pc", "bilgisayarim": "pc", "pc": "pc",
    "panodakini": "panodakini", "panoyu": "panodakini",
    "islemci": "islemci", "bellek": "bellek", "kullanimi": "kullanimi",
    "yardim": "yardim", "komutlar": "komutlar", "yapabilirsin": "yapabilirsin",
    "disk": "disk", "sarj": "sarj", "pil": "pil",
}
# Sözlükleri ayrı tutmak "ses" gibi kısa sözcükleri uygulama adıyla
# karıştırmayı ve metnin her sözcüğünde tüm adları taramayı önler.
_LEXICONS: dict[str, Mapping[str, object]] = {
    "site": _DESTINATIONS, "target": _TARGETS, "noun": _NOUNS,
    "note": {"not defteri": "note", "notdefteri": "note", "notepad": "note",
             "txt": "note"},
}


def _distance(a: str, b: str, limit: int) -> int:
    """Sınırlı Damerau-Levenshtein (OSA), komşu harf takası tek hata."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    older, prev = [], list(range(len(b) + 1))
    for i, char in enumerate(a, 1):
        row = [i]
        for j, other in enumerate(b, 1):
            cost = min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (char != other))
            if i > 1 and j > 1 and char == b[j - 2] and other == a[i - 2]:
                cost = min(cost, older[j - 2] + 1)
            row.append(cost)
        if min(row) > limit:
            return limit + 1
        older, prev = prev, row
    return prev[-1]


def _typos(word: str, name: str) -> int | None:
    """Kısa sözcüklerde daha sıkı eşik. Farklı sözcük sayısını kabul etme."""
    if word == name:
        return 0
    if word.count(" ") != name.count(" "):
        return None
    if " " in word:
        total = 0
        for part, token in zip(word.split(), name.split()):
            cost = _typos(part, token)
            if cost is None:
                return None
            total += cost
        return total
    size = min(len(word), len(name))
    longest = max(len(word), len(name))
    limit = 1 if size <= 4 else 2 if longest <= 8 else 3
    if size < 3 or abs(len(word) - len(name)) > limit:
        return None
    # Ucuz alt sınır. Uzunluğu yakın olsa da ilgisiz adayları ele.
    if len(set(name).difference(word)) > limit or len(set(word).difference(name)) > limit:
        return None
    distance = _distance(word, name, limit)
    return distance if distance <= limit else None


def _base(name: str) -> str:
    stem, sep, suffix = name.rstrip("'").rpartition("'")
    if sep and suffix.strip() in _CASES:
        return stem
    stem, _, suffix = name.rpartition(" ")
    return stem if stem and suffix in _CASES else name


@lru_cache(maxsize=2048)
def _lookup(name: str, lexicon: str, fuzzy: bool = True) -> tuple[str, int] | None:
    """Önce kesin adı, sonra ekli adı ve tek anlamlı en yakın adı ara."""
    choices = _LEXICONS[lexicon]
    name = _base(name)
    if name in choices:
        return name, 0
    if len(name) > 40 or not name.replace(" ", "").isalnum():
        return None
    stems = [name]
    suffix_sizes = () if lexicon == "verb" else (3, 2, 1)
    for length in suffix_sizes:
        if len(name) > length and name[-length:] in _CASES:
            stem = name[:-length]
            if stem in choices:
                return stem, 0
            if len(stem) >= 4:
                stems.append(stem)
    if lexicon == "target" and " " in name:
        # Bir harf erken basılmış boşluk, örneğin "discor du".
        joined = _lookup(name.replace(" ", ""), lexicon, fuzzy=False)
        if joined:
            return joined
    if not fuzzy or len(name) < 4:
        return None
    best, cost, tied = "", 4, False
    for key in choices:
        for stem in stems:
            if abs(len(key) - len(stem)) > 3:
                continue
            errors = _typos(stem, key)
            if errors is None or errors > 3:
                continue
            # Kısa okunuşları ikinci kez fazla gevşetme ("bugün" ≈ "gugul").
            if errors > 1 and key in {"gugil", "gugul", "gogle", "yutub"}:
                continue
            if errors < cost:
                best, cost, tied = key, errors, False
            elif errors == cost and choices[best] != choices[key]:
                tied = True
    return (best, cost) if best and not tied else None


# Kök ve geniş zaman. Diğer biçimleri bir kez türet, metin üzerinde
# yalnızca baştaki veya sondaki fiilin kaç sözcük tuttuğunu ara.
_PRESENT = {
    "ac": "acar", "kapat": "kapatir", "kapa": "kapar", "ara": "arar", "arat": "aratir",
    "arastir": "arastirir", "googla": "googlar", "googlela": "googlelar",
    "yaz": "yazar", "gec": "gecer", "goster": "gosterir", "getir": "getirir",
    "kucult": "kucultur", "buyut": "buyutur", "al": "alir", "cek": "ceker",
    "kilitle": "kilitler", "hatirlat": "hatirlatir", "soyle": "soyler",
    "oku": "okur", "kopyala": "kopyalar", "oynat": "oynatir",
    "durdur": "durdurur", "duraklat": "duraklatir", "cal": "calar",
    "kis": "kisar", "arttir": "arttirir", "artir": "artirir", "azalt": "azaltir",
    "dusur": "dusurur", "yukselt": "yukseltir", "listele": "listeler",
    "yap": "yapar", "et": "eder", "ettir": "ettirir", "indir": "indirir",
}
_ACTIONS = {"arat": "ara", "arastir": "ara", "googla": "ara", "googlela": "ara",
            "arttir": "artir", "kapa": "kapat", "kapt": "kapat", "ack": "ac",
            "acc": "ac", "acs": "ac", "yza": "yaz", "arra": "ara"}
_VERBS = {root: _ACTIONS.get(root, root) for root in _PRESENT}
_LEXICONS["verb"] = _VERBS
_PARTICLES = ("misin", "musun", "misiniz", "musunuz")


def _verb_forms() -> tuple[dict[str, str], dict[str, str]]:
    forms = dict(_ACTIONS)
    links = {}
    for root, present in _PRESENT.items():
        action = _VERBS[root]
        vowel = next(c for c in reversed(root) if c in "aeiou")
        # _fold sonrasında ı/i ve u/ü ayrımını kökten geri al.
        back = vowel in "au" or root in {"kis", "artir", "arttir", "arastir"}
        low = "a" if back and root not in {"buyut", "kucult", "dusur"} else "e"
        high = "u" if vowel in "ou" else "i"
        stem = root + ("y" if root[-1] in "aeiou" else "")
        if root == "et":
            stem = "ed"
        # Zarf-fiilleri tek başına emir sayma. İkinci biçim "sonra" gerektirir.
        links[stem + high + "p"] = action
        consonant = "t" if root[-1] in "fstkchp" else "d"
        links[root + consonant + high + "kt" + low + "n"] = action
        for ending in ("", "sana", "sene", "iver", "uver", "iverin", "uverin"):
            forms[root + ending] = action
        for ending in (high + "n", high + "n" + high + "z", low + "l" + high + "m",
                       high + "ver", high + "verir"):
            forms[stem + ending] = action
        for request in (present, stem + low + "bilir", stem + high + "verir"):
            for particle in _PARTICLES:
                forms[request + particle] = action
                forms[request + " " + particle] = action
        for ending in ("n lazim", "n gerek", "n" + high + " istiyorum"):
            forms[root + "m" + low + ending] = action
    return forms, links


_FORMS, _LINKS = _verb_forms()
_REPEATS = re.compile(r"([a-z])\1+")
_Words = tuple[str, ...]


def _request_typo(words: _Words) -> tuple[str, int]:
    """Soru ekini sabit tut, yalnız fiildeki fazladan harfleri dene."""
    for particle in _PARTICLES:
        if not words[-1].endswith(particle):
            continue
        width = 2 if words[-1] == particle else 1
        if len(words) < width:
            break
        word = words[-2] if width == 2 else words[-1][:-len(particle)]
        if not 4 <= len(word) <= 32 or not word.isalpha():
            break
        variants = {word[:i] + word[i + 1:] for i in range(len(word))}
        variants.add(_REPEATS.sub(r"\1", word))
        actions = {_FORMS[v + " " + particle] for v in variants if v + " " + particle in _FORMS}
        if not actions:
            actions = {_VERBS[v] for v in variants if v in _VERBS and len(v) >= 4}
        if len(actions) == 1:
            return actions.pop(), width
    return "", 0


def _verb(words: _Words, *, prefix: bool = False) -> tuple[str, int]:
    """Kanonik fiil ve tükettiği sözcük sayısı."""
    for width in range(min(3, len(words)), 0, -1):
        chunk = words[:width] if prefix else words[-width:]
        key = " ".join(chunk).replace("google'la", "googlela")
        if key in _FORMS:
            return _FORMS[key], width
    if not words or prefix:
        return "", 0
    word = words[-1]
    if word.endswith(_PARTICLES):
        return _request_typo(words)
    if word in _LINKS:
        return "", 0
    # Olumsuz, geçmiş zaman ve sıfatı emir sanma.
    if word.endswith(("ma", "me", "dim", "tim", "sin", "mis", "yor", "di", "ti", "mak", "mek")):
        return "", 0
    if action := _FORMS.get(_REPEATS.sub(r"\1", word)):
        return action, 1
    if word not in {"acik", "saat", "sarki", "bana", "sonra", "yardim", "buyuk", "google"}:
        match = _lookup(word, "verb")
        if match and 0 < match[1] <= (1 if len(word) < 7 else 2) and word[0] == match[0][0]:
            return _VERBS[match[0]], 1
    return "", 0


_FILLERS = (("bi", "zahmet"), ("bir", "zahmet"), ("benim", "icin"),
            ("lutfen",), ("lutfn",), ("hadi",), ("hemen",), ("acaba",), ("bana",))
_WORD = re.compile(r"[^\s:]+")


@dataclass(frozen=True)
class _Clause:
    raw: str
    words: _Words
    spans: tuple[tuple[int, int], ...]

    @classmethod
    def read(cls, raw: str, context: str, link: str) -> _Clause:
        spans = tuple(m.span() for m in _WORD.finditer(raw))
        words = tuple(_fold(raw[a:b]).strip(".,;:!?") for a, b in spans)
        if context == "note" and (link or _verb(words[:_trim_end(words)])[0]) == "yaz":
            return cls(raw, words, spans)
        # Hitap virgülsüzse "Şeker nedir?" gibi bir sorunun öznesi olabilir.
        begin = 0
        if len(words) > 1 and words[0] in {"seker", "selam", "merhaba"}:
            if raw[spans[0][1] - 1] == ",":
                begin = 1
        while begin < len(words):
            skip = next((len(f) for f in _FILLERS if words[begin:begin + len(f)] == f), 0)
            if not skip and words[begin]:
                break
            begin += skip or 1
        return cls(raw, words[begin:], spans[begin:])

    def text(self, start: int, end: int) -> str:
        """İç boşlukları, büyük harfleri ve noktalama işaretlerini koru."""
        if start >= end:
            return ""
        return self.raw[self.spans[start][0]:self.spans[end - 1][1]].strip()


def _trim_end(words: _Words) -> int:
    end = len(words)
    while end:
        skip = next((len(f) for f in _FILLERS if end >= len(f) and words[end - len(f):end] == f), 0)
        if not skip and words[end - 1]:
            break
        end -= skip or 1
    return end


@dataclass(frozen=True)
class _Match:
    command: Command
    score: int
    merged: bool = False


# Tam kalıp veya açık hedef + fiil, yalın bir sorudan daha güçlüdür.
# Bilinmeyen uygulama adı yalnızca tek başına geçerli bir emirle yeterli.
_THRESHOLD = 6


def _best(candidates: list[_Match]) -> _Match | None:
    if not candidates:
        return None
    winner = max(candidates, key=lambda item: item.score)
    if winner.score < _THRESHOLD:
        return None
    if any(c.score == winner.score and c.command != winner.command for c in candidates):
        return None
    return winner


_INFO = {
    "time": ("saat", "saat kac", "saati", "saat kac oldu"),
    "date": ("ayin kaci", "tarih", "tarih ne", "gunlerden ne", "hangi gun",
             "ayin kaci bugun", "tarihi"),
    "battery": ("pil", "sarj", "pil durumu", "sarj durumu"),
    "ram": ("ram", "bellek"), "cpu": ("cpu", "islemci"),
    "disk": ("disk", "disk yer var mi", "hafiza doldu mu"),
}
_INFO_KEYS = {text: key for key, phrases in _INFO.items() for text in phrases}
_STATUS_WORDS = {word for phrase in _INFO_KEYS for word in phrase.split()} | {
    "panoda", "komutlarin", "neler", "hangi", "kadar", "dolu", "yuzde",
}
_WINDOW_OMISSIONS = {
    word[:i] + word[i + 1:]: word
    for word in ("hangi", "hangileri", "neler", "acik", "calisiyor", "listesi", "olan")
    for i in range(len(word))
}
_WINDOW_VERBS = {"gec": "focus", "goster": "focus", "kucult": "minimize",
                 "buyut": "maximize", "kapat": "close_window"}
_VOLUME = {"ac": "up", "artir": "up", "yukselt": "up", "kis": "down",
           "azalt": "down", "dusur": "down", "kapat": "mute"}


def _noun(word: str, fuzzy: bool = True) -> str:
    if word in _PERSONAL or word in _STATUS_WORDS:
        return word
    match = _lookup(word, "noun", fuzzy)
    return _NOUNS[match[0]] if match else word


def _status(body: _Words, verb: str) -> Command | None:
    """Sistem ve pencere soruları. Yalnızca burada zaman/yer zarfını at."""
    if not body or len(body) > 12 or verb not in {"", "listele", "goster", "soyle", "oku"}:
        return None
    terms = " ".join(body).replace("su an", "suan").split()
    words = tuple(_noun(w, fuzzy=len(body) > 1 or bool(verb)) for w in terms
                  if w not in {"suan", "suanda", "simdi", "da", "de"})
    if words == ("pc", "kasiyor", "mu"):
        return Command("system_info", "ram")
    if words[:1] == ("pc",):
        words = words[1:]
    window = " ".join(_WINDOW_OMISSIONS.get(w, w) for w in words)
    if window in {"hangi window acik", "acik window", "window acik", "neler acik",
                  "ne acik", "acik olan window", "hangi window calisiyor",
                  "acik window neler", "acik window hangileri", "hangi window var",
                  "window listesi", "acik window var mi"} or (window == "window" and verb == "listele"):
        return Command("list_windows")
    key = " ".join(words)
    if key in {"panoda ne var", "panoda ne", "panoda ne yaziyor"} or (
            key == "panodakini" and verb in {"soyle", "oku", "goster"}):
        return Command("clipboard", "read")
    if key in {"neler yapabilirsin", "ne yapabilirsin", "komutlar", "komutlarin",
               "komutlarin neler", "yeteneklerin ne", "yardim"}:
        return Command("help")
    key = key.removeprefix("bugun ")
    if key in _INFO_KEYS:
        return Command("system_info", _INFO_KEYS[key])
    subject, _, question = key.partition(" ")
    if subject in {"pil", "pili", "pilim", "sarj", "sarjim", "sarji"} and (
            question.removeprefix("yuzde ") in {"kac", "ne kadar", "durumu", "ne durumda"}):
        return Command("system_info", "battery")
    if subject in {"ram", "bellek", "cpu", "islemci", "disk"} and question in {
            "ne kadar dolu", "ne kadar kullaniliyor", "kullanimi", "kullanimi kac",
            "dolulugu", "durumu", "yuzde kac", "ne kadar"}:
        return Command("system_info", _INFO_KEYS[subject])
    return None


def _controls(body: _Words, verb: str) -> Command | None:
    """Eylemin gerektirdiği nesne ve varsa sayısal aralık birlikte doğrulanır."""
    if not body or len(body) > 6:
        return None
    key = " ".join(body)
    if not verb and key == "sus bilgisayar":
        return Command("volume", "mute")
    if verb == "kilitle" and _base(key) in {
            "pc", "pcyi", "pcmi", "bilgisayar", "bilgisayari", "bilgisayarimi"}:
        return Command("lock")
    if verb == "et" and key == "yardim":
        return Command("help")
    if (verb in {"kucult", "indir"} and key in {
            "hepsini", "tum pencereleri", "butun pencereleri", "pencereleri", "tumunu"}) or (
            verb == "goster" and key.replace("masa ustu", "masaustu").replace("'", "") == "masaustunu"):
        return Command("minimize", "*")
    if verb in {"al", "cek"}:
        nouns = tuple(_noun(w) for w in body if w not in {"bi", "bir"})
        if nouns in {("ss",), ("ekran", "goruntusu"), ("ekrangoruntusu",)}:
            return Command("screenshot")
        if nouns in {("ses", "sessize"), ("sessize",)} and verb == "al":
            return Command("volume", "mute")
    if (verb in _VOLUME or verb == "yap") and _noun(body[0]) == "ses":
        amount = " ".join(w for w in body[1:] if w not in {"bi", "biraz", "daha", "az"})
        if not amount and verb in _VOLUME:
            return Command("volume", _VOLUME[verb])
        if verb == "yap" and (m := re.fullmatch(r"(?:%\s*|yuzde )?(\d{1,3})%?", amount)):
            if int(m[1]) <= 100:
                return Command("volume", str(int(m[1])))
    if verb in {"durdur", "duraklat", "oynat", "et", "ettir"}:
        tail = ("devam",) if verb in {"et", "ettir"} else ()
        if body[1:] == tail and _noun(body[0]) in {"muzik", "sarki"}:
            return Command("media", "toggle")
    if len(body) == 2 and verb in {"", "gec", "ac", "cal"} and _noun(body[1]) == "sarki":
        direction = {"sonraki": "next", "onceki": "previous"}.get(_noun(body[0]))
        if direction:
            return Command("media", direction)
    return None


def _reminder_request(line: _Clause, body: _Words) -> Command | None:
    if "sonra" not in body:
        return None
    index = body.index("sonra")
    duration = line.text(0, index)
    if not _seconds(duration):
        return None
    start = index + 1 + (body[index + 1:index + 2] == ("bana",))
    return Command("reminder", duration, line.text(start, len(body)))


def _literal(line: _Clause) -> Command | None:
    """Öndeki yazma emrinden sonraki metin, dolgu sözcükleri dahil, veridir."""
    words = line.words
    if not words:
        return None
    start = int(words[0] == "sunu")
    note = words[start:start + 1] == ("not",)
    start += note
    if not start:
        return None
    verb, width = _verb(words[start:], prefix=True)
    if (note and verb != "al") or (not note and verb not in {"yaz", "kopyala"}):
        return None
    value = line.raw[line.spans[start + width - 1][1]:].lstrip().removeprefix(":").strip()
    if not value:
        return None
    if verb == "kopyala":
        return Command("clipboard", "write", value)
    return Command("note" if note else "type_text", value)


_PERSONAL = frozenset("""
    sen senin seni sana sende senden ben benim beni bende biz bizim bana
    adin adim ismin ismim adini uykun karnin keyfin canin rengin yasindasin
    sevdigin sevdigim kendini dedin dedim dedik soyledin yapiyorsun
    misin musun misiniz musunuz aciktin nasilsin kimsin yasin yasim
    sahibin sahibinin annen baban sevgilin gunun renklerin hobilerin
    patin patilerin kuyrugun maman oyuncagin unvanin cinsin favorin
""".split())
_QUESTION_ENDS = (
    " kim", " kimdir", " kimler", " kimdi", " kimin", " nedir", " neydi", " ne",
    " ne demek", " nerede", " nerde", " neresidir", " nerededir", " nereli",
    " kac yasinda", " kac yasindadir", " kac", " hangisi", " hangisidir",
    " nelerdir", " ne zaman", " nasil", " hakkinda bilgi", " hakkinda bilgi ver",
    " ne kadar", " baskenti neresi", " neresi", " hangi ulkede",
)


def _question(words: _Words) -> bool:
    """Açık bilgi sorusunu hitap, kişisel hafıza ve kısa takiplerden ayır."""
    if len(words) < 2 or _PERSONAL.intersection(words):
        return False
    # "Mersin nerede?" ile "Nerelisin?" farklı. Kişi ekini yüklemde ara.
    if words[-1].endswith(("sin", "sun", "siniz", "sunuz", "iyon", "din", "dun", "tin", "tun")):
        return False
    if words[0] in {"ne", "neden", "niye", "nasil", "peki", "simdi", "sonra", "sebebi",
                    "bugun", "gercekten", "keyifler", "hayat", "durum", "ya"} and len(words) == 2:
        return False
    key = " ".join(words)
    if key.endswith(_QUESTION_ENDS):
        return True
    if len(words) >= 3 and any(w in {"neden", "nicin", "nasil", "hangi", "kac", "nerede",
                                     "kim", "niye"} for w in words):
        return True
    return "ne zaman " in key or "ne kadar " in key


_QUERY_ENDINGS = {"diye", "seklinde", "olarak", "yazarak"}


def _query(line: _Clause, start: int, end: int) -> str:
    query = line.text(start, end).rstrip(" .!?;,:")
    ending = re.search(r"'[yn]?[iu]$", _fold(query))
    return query[:ending.start()] if ending else query


def _site_marker(words: _Words) -> bool:
    """Yer eki site adını sorgu sözcüğünden ayırır ('Google nedir' / 'Google'da')."""
    return (len(words) > 1 and words[1] in _LOCATIVE) or words[0].endswith(tuple(_LOCATIVE))


def _destination(words: _Words) -> tuple[str, int]:
    if not words:
        return "", 0
    match = _lookup(words[0], "site")
    if match:
        site = _DESTINATIONS[match[0]]
    elif _site_marker(words) and (browser := _lookup(words[0], "target", fuzzy=False)):
        if browser[0] not in _BROWSERS:
            return "", 0
        site = "google"
    else:
        return "", 0
    width = 1
    if len(words) > 1 and words[1] in _LOCATIVE | {"i", "yi", "u", "yu", "uzerinden"}:
        width += 1
    return ("youtube" if site == "youtube" else "web_search"), width


def _note_width(words: _Words) -> int:
    for width in (2, 1):
        if len(words) >= width and _lookup(" ".join(words[:width]), "note"):
            return width + (len(words) > width and words[width] in {"ye", "e", "ne"})
    return 0


def _continuation(context: str, verb: str, question: bool) -> bool:
    if not context:
        return False
    if verb == "yaz":
        return True
    if context == "note":
        return False
    return verb == "ara" or question or (context == "youtube" and verb in {"ac", "cal"})


def _content(line: _Clause, body: _Words, verb: str, context: str) -> _Match | None:
    """Önce niyeti ve sınırları belirle, en son özgün metni çıkar."""
    if not body or verb not in {"ac", "cal", "ara", "yaz", ""}:
        return None
    end = len(body)
    if verb == "yaz" and context == "note":
        return _Match(Command("note", line.text(0, end)), 13, merged=True)
    if verb == "yaz" and body[0] == "buraya":
        if value := line.text(1, end):
            return _Match(Command("type_text", value), 13)
        return None

    question = not verb and _question(body)
    kind, start = _destination(body)
    merged = _continuation(context, verb, question)
    if merged and (not kind or not _site_marker(body)):
        # "Google aç ve Google nedir yaz" ikinci Google'ı sorguda tutar.
        kind, start = context, 0
    elif merged:
        merged = context == kind
    elif verb == "yaz" and (width := _note_width(body)):
        kind, start = "note", width
    elif kind and question and not _site_marker(body) and not _question(body[start:]):
        start = 0

    if verb in {"ac", "cal"} and end > start + 1 and _noun(body[-1]) == "sarkisi":
        if title := _query(line, start, end - 1):
            return _Match(Command("youtube", title), 12, merged=context == "youtube")
    if not kind and (verb == "ara" or not verb):
        # "İstanbul'u google'da ara", "İstanbul nerede google'da?"
        for width in (2, 1):
            site, used = _destination(body[-width:])
            if site and used == width and end > width and _site_marker(body[-width:]):
                kind, end = site, end - width
                break

    explicit = body[0] in {"arastir", "googla", "googlela"}
    if explicit and not merged:
        kind, start = "web_search", 1
    if start and start < end:
        # "googlede tarayıcı aç" hedefi iki kez söyler. Tek başına
        # açma emrini uygulama/site eşleştiricisine bırak.
        other, width = _destination(body[start:])
        if other and start + width == end and verb == "ac":
            return None
        if other and _verb(body[start + width:], prefix=True)[0] == "ac":
            kind, start = other, start + width
        opening, width = _verb(body[start:], prefix=True)
        if opening == "ac" and start + width < end:
            start += width
    if start >= end:
        return None
    if kind == "note":
        return _Match(Command("note", line.text(start, end)), 12)
    if not verb and not explicit and not (question or _question(body[start:end])):
        return None
    if verb == "cal" and kind != "youtube":
        return None
    if verb in {"ac", "yaz"} and not kind:
        return None
    while end > start + 1 and body[end - 1] in _QUERY_ENDINGS:
        end -= 1
    query = _query(line, start, end)
    if not query:
        return None
    if kind:
        return _Match(Command(kind, query), 11, merged)
    if verb == "ara":
        return _Match(Command("web_search", query), 10)
    return _Match(Command("web_search", query, "soru"), 7)


_NON_TARGETS = frozenset("""
    gozunu gozlerini agzini karnini patini patilerini kuyrugunu kanatlarini kollarini
    kaslarini kendini kulaklarini gozlerin cok biraz sarki sarkiyi muzigi
    sistem sistemi windows ekrani pc pcyi pcmi bilgisayar bilgisayari bilgisayarimi
    beni bana seni sen benim kapali acik hepsini tumunu
""".split())


def _target(line: _Clause, body: _Words, verb: str) -> _Match | None:
    """Uygulama, site, klasör veya pencere. Başlat menüsü yalnızca execute işidir."""
    if verb == "getir" and body[-1:] == ("one",):
        body, verb = body[:-1], "gec"
    if not body or (verb not in {"", "ac"} and verb not in _WINDOW_VERBS):
        return None
    folder = body[-1] in {"klasoru", "klasorunu", "klasor"}
    window = body[-1] in {"penceresi", "penceresini", "penceresine"}
    if folder or window or body[-1] in {"uygulamasini", "programini", "sitesini"}:
        body = body[:-1]
    if not body:
        return None
    name = " ".join(body)
    if not verb:
        match = _lookup(name, "target", fuzzy=False)
        if match and _TARGETS[match[0]][0] == "open_folder":
            return _Match(Command("open_folder", _TARGETS[match[0]][1]), 8)
        return None
    raw = line.text(0, len(body))
    if verb == "ac" and "." in raw:
        url = _http_url(_query(line, 0, len(body)))
        return _Match(Command("open_url", url), 12) if url else None
    if re.search(r'[.:/\\|&<>*?"%;,]', raw) or _base(name) in _NON_TARGETS:
        return None
    if name in {"uygulama", "program", "pencere", "site", "uygulamayi", "pencereyi"}:
        return None
    if any(w in _NON_TARGETS or w in {"ve", "sonra", "ardindan"} for w in body):
        return None
    match = _lookup(name, "target")
    if verb == "ac":
        site, used = _destination(body)
        if site == "web_search" and used < len(body):
            browser = _lookup(" ".join(body[used:]), "target")
            if browser and browser[0] in _BROWSERS:
                return _Match(Command("open_app", browser[0]), 12)
        if match:
            kind, arg = _TARGETS[match[0]]
            if kind == "open_url":
                arg = "https://" + arg
            return _Match(Command(kind, arg), 12 - match[1])
        if site and used < len(body):
            other, width = _destination(body[used:])
            if other and used + width == len(body):
                dest = "youtube" if other == "youtube" else "google"
                return _Match(Command("open_url", "https://" + _SITES[dest]), 12)
    else:
        if match:
            key, errors = match
            kind, arg = _TARGETS[key]
            if kind == "open_app" or key in _ALIASES:
                return _Match(Command(_WINDOW_VERBS[verb], _ALIASES.get(key, arg)), 12 - errors)
        if verb == "goster" and not (window or "'" in name):
            return None
    # Bilinmeyen, kullanıcının kurduğu bir uygulama ya da pencere başlığı.
    # Bir cümleyi yanlışlıkla ad sayma.
    if folder or len(body) > 5 or not re.fullmatch(r"[\w '+()-]+", name):
        return None
    if any(w in _FORMS or w in _LINKS or w in {"ne", "kim", "hangi", "icin", "neden", "mi"} for w in body):
        return None
    # Adı belirtilmeyen istekler ("bir şey aç", "onu kapat") eşik altında kalır.
    indefinite = {"bir", "bi", "sey", "onu", "sunu", "bunu", "birini"}.intersection(body)
    score = 4 if indefinite else 6
    return _Match(Command(_WINDOW_VERBS.get(verb, "open_app"), _base(name)), score)


def _classify(raw: str, context: str = "", link: str = "") -> _Match | None:
    line = _Clause.read(raw, context, link)
    words = line.words[:_trim_end(line.words)]
    if not words:
        return None
    candidates: list[_Match] = []
    if literal := _literal(line):
        # Yazılacak kısmın sonundaki bir fiil ikinci bir emir değildir.
        return None if link else _Match(literal, 15)
    verb, width = (link, 1) if link else _verb(words)
    body = words[:len(words) - width]
    if verb and verb != "yaz":
        body = body[:_trim_end(body)]
    if verb == "hatirlat" and (request := _reminder_request(line, body)):
        candidates.append(_Match(request, 14))
    if status := _status(body, verb):
        candidates.append(_Match(status, 14))
    elif verb == "ac" and _WINDOW_OMISSIONS.get(words[-1]) == "acik":
        # Eksik yazılan "açık" aynı zamanda "aç" fiiline benzeyebilir.
        if status := _status(words, ""):
            candidates.append(_Match(status, 14))
    if command := _controls(body, verb):
        candidates.append(_Match(command, 14))
    if content := _content(line, body, verb, context):
        candidates.append(content)
    if target := _target(line, body, verb):
        candidates.append(target)
    return _best(candidates)


_CONTEXTS = {
    ("open_url", "https://" + _SITES["google"]): "web_search",
    ("open_url", "https://" + _SITES["youtube"]): "youtube",
    ("open_app", "not defteri"): "note",
    **{("open_app", app): "web_search" for app in _BROWSERS},
}
_BOUNDARY = re.compile(
    r'"[^"]*"|“[^”]*”|https?://\S+|'
    r"\b(?P<link>[a-z]+(?:[iu]p|[dt][iu]kt[ae]n(?=\s+sonra\b)))\b(?:\s+d[ae]\b)?|"
    r"(?P<cut>[,;]+|\b(?:daha\s+sonra|bir\s+de|ve|sonra|ardindan)\b)"
)


def _boundaries(text: str) -> list[tuple[int, int, str]]:
    """Tırnak ve adres içini atla, ' , ardından ' gibi ayraçları birleştir."""
    cuts: list[tuple[int, int, str]] = []
    folded = _fold(text)
    for match in _BOUNDARY.finditer(folded):
        if not match.lastgroup:
            continue
        start, end = match.span()
        if match[0] == "sonra" and re.search(r"(?:\b|\d)(?:sn|dk|sa|saniye|dakika|saat)\s+$",
                                              folded[max(0, start - 16):start]):
            continue
        link = ""
        if match["link"]:
            link = _LINKS.get(match["link"], "")
            if not link:
                continue
            # Fiil sol parçanın içinde kalsın. Geri dönüşte özgün metin gerekir.
            start = match.end("link")
        elif cuts and not text[cuts[-1][1]:start].strip():
            start, _, link = cuts.pop()
        cuts.append((start, end, link))
    return cuts


def parse_all(text: str) -> list[Command]:
    """İki taraf da tamamlanmış bir istekse ayır, değilse sınırı geri al."""
    cuts = _boundaries(text)
    if not cuts:
        match = _classify(text)
        return [match.command] if match else []

    cuts.append((len(text), len(text), ""))
    # Her adım (ilk parça, son parça, sonuç). Sonraki cümlecik anlamlı
    # değilse önceki emri bir sonraki sınıra kadar genişletmeyi dene.
    path: list[tuple[int, int, _Match]] = []
    failed: set[tuple[int, str]] = set()
    # Uzun, virgüllü notlarda bütün alt dizileri denemek yerine belirsiz
    # metni tek parça tut. Tamamlanmış komutların sayısı sınırlı değildir.
    remaining = max(128, 4 * len(cuts))
    first = last = 0
    while first < len(cuts):
        start = cuts[first - 1][1] if first else 0
        previous = path[-1][2].command if path else None
        context = _CONTEXTS.get((previous.kind, previous.arg), "") if previous else ""
        for pos in range(last, len(cuts)):
            remaining -= pos - first
            if remaining < 0:
                whole = _classify(text)
                return [whole.command] if whole else []
            stop, _, link = cuts[pos]
            match = _classify(text[start:stop], context, link)
            if not match:
                continue
            cmd = match.command
            if (pos + 1, _CONTEXTS.get((cmd.kind, cmd.arg), "")) in failed:
                continue
            path.append((first, pos, match))
            first = last = pos + 1
            break
        else:
            if not path:
                return []
            failed.add((first, context))
            first, pos, _ = path.pop()
            last = pos + 1

    commands: list[Command] = []
    for _, _, match in path:
        if match.merged:
            commands.pop()
        commands.append(match.command)
    return commands


def parse(text: str) -> Command | None:
    """Geriye uyumlu arayüz. Yalnızca ilk komutu döndür."""
    commands = parse_all(text)
    return commands[0] if commands else None


# Win32 türleri. Özellikle HWND, HANDLE ve ULONG_PTR 64 bit Windows'ta
# ctypes'ın varsayılan int dönüş türüne sığmaz.
class _Power(ct.Structure):
    _fields_ = [("ac", wt.BYTE), ("flags", wt.BYTE), ("percent", wt.BYTE),
                ("saver", wt.BYTE), ("remaining", wt.DWORD), ("full", wt.DWORD)]


class _Memory(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("load", wt.DWORD)] + [
        (name, ct.c_ulonglong) for name in
        ("total", "available", "page", "free_page", "virtual", "free_virtual", "extended")
    ]


class _Keyboard(ct.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ct.c_size_t)]


class _Mouse(ct.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG), ("data", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ct.c_size_t)]


class _InputData(ct.Union):
    _fields_ = [("keyboard", _Keyboard), ("mouse", _Mouse)]


class _Input(ct.Structure):
    _fields_ = [("type", wt.DWORD), ("data", _InputData)]


class _Win:
    """DLL'leri yalnızca ilk Windows isteğinde, açık tür imzalarıyla yükle."""

    def __init__(self) -> None:
        user = ct.WinDLL("user32", use_last_error=True)
        kernel = ct.WinDLL("kernel32")
        shell = ct.WinDLL("shell32")
        ole = ct.WinDLL("ole32")
        hwnd, handle, ptr = wt.HWND, wt.HANDLE, ct.c_void_p
        dword, uint, boolean = wt.DWORD, wt.UINT, wt.BOOL
        self.enum_proc = ct.WINFUNCTYPE(boolean, hwnd, wt.LPARAM)

        def bind(dll: ct.WinDLL, name: str, result: type | None, *args: type) -> None:
            func = getattr(dll, name)
            func.restype = result
            func.argtypes = args
            setattr(self, name, func)

        bind(user, "EnumWindows", boolean, self.enum_proc, wt.LPARAM)
        bind(user, "GetWindowThreadProcessId", dword, hwnd, ct.POINTER(dword))
        bind(user, "GetWindowTextLengthW", ct.c_int, hwnd)
        bind(user, "GetWindowTextW", ct.c_int, hwnd, wt.LPWSTR, ct.c_int)
        bind(user, "GetWindowLongW", wt.LONG, hwnd, ct.c_int)
        bind(user, "GetForegroundWindow", hwnd)
        for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
            bind(user, name, boolean, hwnd)
        bind(user, "ShowWindow", boolean, hwnd, ct.c_int)
        bind(user, "AttachThreadInput", boolean, dword, dword, boolean)
        bind(user, "PostMessageW", boolean, hwnd, uint, wt.WPARAM, wt.LPARAM)
        bind(user, "SendInput", uint, uint, ct.POINTER(_Input), ct.c_int)
        bind(user, "keybd_event", None, ct.c_ubyte, ct.c_ubyte, dword, ct.c_size_t)
        bind(user, "LockWorkStation", boolean)
        bind(user, "OpenClipboard", boolean, hwnd)
        bind(user, "CloseClipboard", boolean)
        bind(user, "EmptyClipboard", boolean)
        bind(user, "GetClipboardData", handle, uint)
        bind(user, "SetClipboardData", handle, uint, handle)
        bind(user, "GetDesktopWindow", hwnd)
        bind(kernel, "GlobalAlloc", handle, uint, ct.c_size_t)
        bind(kernel, "GlobalFree", handle, handle)
        bind(kernel, "GlobalLock", ptr, handle)
        bind(kernel, "GlobalUnlock", boolean, handle)
        bind(kernel, "GlobalSize", ct.c_size_t, handle)
        bind(kernel, "GetCurrentThreadId", dword)
        bind(kernel, "OpenProcess", handle, dword, boolean, dword)
        bind(kernel, "CloseHandle", boolean, handle)
        bind(kernel, "QueryFullProcessImageNameW", boolean, handle, dword, wt.LPWSTR, ct.POINTER(dword))
        bind(kernel, "GetSystemPowerStatus", boolean, ct.POINTER(_Power))
        bind(kernel, "GlobalMemoryStatusEx", boolean, ct.POINTER(_Memory))
        bind(kernel, "GetSystemTimes", boolean, *([ct.POINTER(wt.FILETIME)] * 3))
        bind(shell, "SHGetKnownFolderPath", wt.LONG, ptr, dword, handle, ct.POINTER(wt.LPWSTR))
        bind(ole, "CoTaskMemFree", None, ptr)
        try:
            dwm = ct.WinDLL("dwmapi")
            bind(dwm, "DwmGetWindowAttribute", wt.LONG, hwnd, dword, ptr, dword)
        except OSError:
            self.DwmGetWindowAttribute = None


def _cloaked(hwnd: int) -> bool:
    """Arka planda gizli tutulan (görünmeyen) Mağaza/sistem pencereleri."""
    api = _win()
    if not api.DwmGetWindowAttribute:
        return False
    value = wt.DWORD()
    return api.DwmGetWindowAttribute(hwnd, 14, ct.byref(value), ct.sizeof(value)) == 0 and bool(value.value)


@cache
def _win() -> _Win:
    return _Win()


def _known_folder(key: str) -> Path:
    api = _win()
    guid = (ct.c_ubyte * 16).from_buffer_copy(UUID(_FOLDERS[key]).bytes_le)
    path = wt.LPWSTR()
    try:
        status = api.SHGetKnownFolderPath(guid, 0, None, ct.byref(path))
        if status or not path.value:
            raise OSError("Klasöre erişilemedi")
        return Path(path.value)
    finally:
        if path:
            api.CoTaskMemFree(path)


@dataclass(frozen=True)
class _Window:
    hwnd: int
    pid: int
    process: str
    title: str

    @property
    def label(self) -> str:
        key = _PROCESSES.get(_fold(self.process))
        if key:
            return _APPS[key][0]
        if _fold(self.process) in {"applicationframehost", ""}:   # Mağaza uygulamaları: başlığı kullan
            return self.title
        return self.process[:1].upper() + self.process[1:]


def _pid(hwnd: int) -> int:
    pid = wt.DWORD()
    _win().GetWindowThreadProcessId(hwnd, ct.byref(pid))
    return pid.value


def _process(pid: int) -> str:
    api = _win()
    handle = api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wt.DWORD(32768)
        path = ct.create_unicode_buffer(size.value)
        if api.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size)):
            return Path(path.value).stem
        return ""
    finally:
        api.CloseHandle(handle)


def _windows() -> list[_Window]:
    """Z sırasını koru. Sayım sırasında kapanan pencereleri atla."""
    api = _win()
    windows: list[_Window] = []
    processes: dict[int, str] = {}

    @api.enum_proc
    def visit(hwnd: int, _: int) -> bool:
        try:
            if not api.IsWindowVisible(hwnd) or api.GetWindowLongW(hwnd, -20) & 0x80:
                return True  # GWL_EXSTYLE / WS_EX_TOOLWINDOW
            if _cloaked(hwnd):
                return True
            pid = _pid(hwnd)
            if not pid or pid == os.getpid():
                return True
            length = api.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ct.create_unicode_buffer(length + 1)
            api.GetWindowTextW(hwnd, buf, len(buf))
            title = buf.value.strip()
            if not title or _fold(title) in {"tk", "program manager"}:
                return True
            if pid not in processes:
                processes[pid] = _process(pid)
            process = processes[pid]
            if _fold(process) not in {"python", "pythonw", "textinputhost", "shellexperiencehost",
                                      "searchhost", "startmenuexperiencehost", "lockapp"}:
                windows.append(_Window(hwnd, pid, process, title))
        except Exception:
            # ctypes geri çağrısından dışarı istisna kaçmamalı.
            pass
        return True

    ct.set_last_error(0)
    if not api.EnumWindows(visit, 0) and ct.get_last_error():
        raise OSError("Pencereler okunamadı")
    return windows


def _list_windows() -> Result:
    counts = Counter(window.label for window in _windows())
    if not counts:
        return Result("Açık bir pencere göremedim miyav.")
    names = [f"{name} ({n} pencere)" if n > 1 else name for name, n in counts.items()]
    return Result("Şu an açık: " + ", ".join(names) + " ♥")


def _foreground(hwnd: int) -> bool:
    """Önce normal yolla dene, gerekiyorsa giriş kuyruklarını geçici bağla."""
    api = _win()
    if api.IsIconic(hwnd):
        api.ShowWindow(hwnd, 9)  # SW_RESTORE
    if api.GetForegroundWindow() == hwnd:
        return True
    api.SetForegroundWindow(hwnd)
    current = api.GetForegroundWindow()
    if current == hwnd:
        return True
    owner = api.GetWindowThreadProcessId(current, None) if current else 0
    thread = api.GetCurrentThreadId()
    if not owner or owner == thread or not api.AttachThreadInput(thread, owner, True):
        return False
    try:
        api.SetForegroundWindow(hwnd)
        return api.GetForegroundWindow() == hwnd
    finally:
        api.AttachThreadInput(thread, owner, False)


def _find_window(windows: list[_Window], target: str) -> _Window | None:
    name = _fold(target).strip()
    if not name or name == "*":
        return None
    for w in windows:
        if name in {_fold(w.label), _fold(w.process), _PROCESSES.get(_fold(w.process))}:
            return w
    for w in windows:
        if name == _fold(w.title):
            return w
    pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
    return next((w for w in windows if re.search(pattern, _fold(w.title))), None)


def _window_action(cmd: Command) -> Result:
    api = _win()
    windows = _windows()
    if cmd.kind == "minimize" and cmd.arg == "*":
        for w in windows:
            if _pid(w.hwnd) == w.pid and not api.IsIconic(w.hwnd):
                api.ShowWindow(w.hwnd, 6)  # SW_MINIMIZE
        return Result("Masaüstünü gösterdim ♥", "Otursun")
    w = _find_window(windows, cmd.arg)
    if w is None or _pid(w.hwnd) != w.pid:
        return Result("O pencereyi bulamadım miyav.")
    if cmd.kind == "focus":
        if not _foreground(w.hwnd):
            return Result("Pencereyi öne getiremedim miyav.")
        return Result("Öne getirdim ♥", "Pati atsın")
    if cmd.kind == "close_window":
        if not api.PostMessageW(w.hwnd, 0x0010, 0, 0):  # WM_CLOSE
            return Result("Kapatma isteğini iletemedim miyav.")
        return Result("Kapatmasını istedim miyav.")
    if cmd.kind == "minimize":
        api.ShowWindow(w.hwnd, 6)
        return Result("Küçülttüm ♥")
    api.ShowWindow(w.hwnd, 3)  # SW_MAXIMIZE
    return Result("Büyüttüm ♥")


_previous: tuple[int, int] | None = None


def remember_foreground() -> None:
    """Sohbet kutusu açılmadan hemen önce çağrılır. Eski hedefi geçersiz kılar."""
    global _previous
    _previous = None
    try:
        hwnd = _win().GetForegroundWindow()
        pid = _pid(hwnd) if hwnd else 0
        if pid and pid != os.getpid():
            _previous = (hwnd, pid)
    except Exception:
        return


def type_into_previous_window(text: str) -> bool:
    """Hedef değiştiyse tuş gönderme. Unicode çiftlerini aynı partide ilet."""
    target = _previous
    if not target or not text:
        return False
    try:
        hwnd, pid = target
        api = _win()
        if _pid(hwnd) != pid or not _foreground(hwnd):
            return False
        # Kontrol tuşu veya Enter üretmeden, sadece metin yaz.
        data = re.sub(r"[\x00-\x1f\x7f]", " ", text).encode("utf-16-le")
        units = (ct.c_uint16 * (len(data) // 2)).from_buffer_copy(data)
        events = (_Input * (2 * len(units)))()
        for i, unit in enumerate(units):
            for offset, flags in enumerate((4, 6)):  # UNICODE, UNICODE | KEYUP
                event = events[2 * i + offset]
                event.type = 1  # INPUT_KEYBOARD
                event.data.keyboard = _Keyboard(0, unit, flags, 0, 0)
        if target is not _previous or api.GetForegroundWindow() != hwnd or _pid(hwnd) != pid:
            return False
        return api.SendInput(len(events), events, ct.sizeof(_Input)) == len(events)
    except Exception:
        return False


def _queue_text(text: str) -> Result:
    target = _previous
    if not target or not text:
        return Result("Yazacağım pencereyi bulamadım miyav.")

    def send() -> None:
        if target is _previous:
            type_into_previous_window(text)

    timer = threading.Timer(0.4, send)
    timer.daemon = True
    timer.start()
    return Result("Önceki pencereye yazmayı deneyeceğim ♥", "Pati atsın")


_CF_UNICODETEXT = 13


def _read_clipboard(api: _Win) -> Result:
    handle = api.GetClipboardData(_CF_UNICODETEXT)
    if not handle:
        return Result("Panoda yazı bulamadım miyav.")
    ptr = api.GlobalLock(handle)
    if not ptr:
        raise OSError("Pano kilitli")
    try:
        # Bellek bloğunun dışına çıkma, UTF-16 çiftlerini bölme.
        data = ct.string_at(ptr, min(api.GlobalSize(handle), 804))
        text = data.decode("utf-16-le", errors="replace").partition("\0")[0]
    finally:
        api.GlobalUnlock(handle)
    if len(text) > 200:
        text = text[:199] + "…"
    return Result(text or "Pano boş miyav.")


def _write_clipboard(api: _Win, text: str) -> Result:
    data = (text + "\0").encode("utf-16-le")
    handle = api.GlobalAlloc(2, len(data))  # GMEM_MOVEABLE
    if not handle:
        raise OSError("Bellek ayrılamadı")
    try:
        ptr = api.GlobalLock(handle)
        if not ptr:
            raise OSError("Belleğe erişilemedi")
        try:
            ct.memmove(ptr, data, len(data))
        finally:
            api.GlobalUnlock(handle)
        if not api.EmptyClipboard() or not api.SetClipboardData(_CF_UNICODETEXT, handle):
            raise OSError("Panoya yazılamadı")
        handle = None  # Başarıdan sonra bellek Windows'a aittir.
        return Result("Kopyaladım ♥", "Pati atsın")
    finally:
        if handle:
            api.GlobalFree(handle)


def _clipboard(cmd: Command) -> Result:
    api = _win()
    if not api.OpenClipboard(api.GetDesktopWindow()):
        return Result("Pano şu an meşgul miyav.")
    try:
        if cmd.arg == "write" and cmd.extra:
            return _write_clipboard(api, cmd.extra)
        return _read_clipboard(api)
    finally:
        api.CloseClipboard()


def _press(vk: int, count: int = 1) -> None:
    api = _win()
    for _ in range(count):
        api.keybd_event(vk, 0, 1, 0)  # KEYEVENTF_EXTENDEDKEY
        api.keybd_event(vk, 0, 3, 0)  # EXTENDEDKEY | KEYUP


def _audio(cmd: Command) -> Result:
    if cmd.kind == "media":
        _press({"next": 0xB0, "previous": 0xB1, "toggle": 0xB3}[cmd.arg])
        return Result("Oynatıcıya haber verdim ♥", "Pati atsın")
    if cmd.arg.isdecimal() and 0 <= int(cmd.arg) <= 100:
        percent = int(cmd.arg)
        _press(0xAE, 50)
        _press(0xAF, (percent + 1) // 2)
        return Result(f"Sesi yaklaşık %{percent} yaptım miyav.")
    _press({"up": 0xAF, "down": 0xAE, "mute": 0xAD}[cmd.arg])
    return Result("Ses tuşuna bastım ♥", "Pati atsın")


# Başlat menüsü dışındaki yollar yalnızca sabit Windows bileşenlerinden üretilir.
_SYSTEM_APPS = {
    "not defteri": "notepad.exe", "hesap makinesi": "calc.exe",
    "paint": "mspaint.exe", "gorev yoneticisi": "Taskmgr.exe",
}


def _system_app(key: str) -> Path:
    return Path(os.environ["SystemRoot"]) / "System32" / _SYSTEM_APPS[key]


def _shortcut(name: str) -> Path | None:
    """Yalnızca iki Başlat menüsünde gerçekten bulunan kısayolları seç."""
    paths: dict[str, Path] = {}
    for variable in ("APPDATA", "PROGRAMDATA"):
        if root := os.environ.get(variable):
            folder = Path(root) / "Microsoft/Windows/Start Menu/Programs"
            for path in folder.rglob("*"):
                if path.suffix.lower() not in {".lnk", ".url"} or not path.is_file():
                    continue
                key = _fold(path.stem)
                if key.startswith(("uninstall ", "remove ")) or "kaldir" in key:
                    continue
                paths.setdefault(_ALIASES.get(key, key), path)
    if name in paths:
        return paths[name]
    matches = difflib.get_close_matches(name, paths, n=1, cutoff=0.82)
    return paths[matches[0]] if matches else None


@cache
def _start_apps() -> dict[str, str]:
    """Başlat menüsündeki tüm uygulamalar (Mağaza uygulamaları dahil): ad → AppID."""
    import json
    import subprocess
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
              "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                             capture_output=True, timeout=15, creationflags=0x08000000).stdout
        items = json.loads(out.decode("utf-8-sig") or "[]")
    except Exception:
        return {}
    if isinstance(items, dict):
        items = [items]
    apps: dict[str, str] = {}
    for it in items:
        name, app_id = _fold(str(it.get("Name", ""))), str(it.get("AppID", ""))
        if name and app_id and not name.startswith(("uninstall", "remove")) and "kaldir" not in name:
            apps.setdefault(_ALIASES.get(name, name), app_id)
    return apps


def _store_app(name: str) -> str | None:
    apps = _start_apps()
    if name in apps:
        return apps[name]
    matches = difflib.get_close_matches(name, apps, n=1, cutoff=0.82)
    if matches:
        return apps[matches[0]]
    starts = [k for k in apps if k.startswith(name + " ")]
    return apps[min(starts, key=len)] if starts else None


def _web_shortcut(path: Path) -> bool:
    """İnternet kısayollarındaki dosya ve özel protokol hedeflerini reddet."""
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    config = ConfigParser(interpolation=None)
    config.read_string(data.decode(encoding))
    url = config.get("InternetShortcut", "URL", fallback="")
    return url.lower().startswith(("https://", "http://")) and _http_url(url) is not None


def _open_app(name: str) -> Result:
    if name == "ayarlar":
        os.startfile("ms-settings:")
    elif name == "dosya gezgini":
        os.startfile(str(Path(os.environ["SystemRoot"]) / "explorer.exe"))
    else:
        path = _system_app(name) if name in _SYSTEM_APPS else None
        if not path or not path.is_file():
            path = _shortcut(name)
        if not path:
            app_id = _store_app(name)
            if not app_id:
                return Result("O uygulamayı bilgisayarda bulamadım miyav.")
            os.startfile("shell:AppsFolder\\" + app_id)
            return Result("Açıyorum ♥", "Pati atsın")
        if path.suffix.lower() == ".url" and not _web_shortcut(path):
            return Result("Bu kısayolu açamam miyav.")
        os.startfile(str(path))
    return Result("Açıyorum ♥", "Pati atsın")


def _note(text: str) -> Result:
    now = datetime.now()
    folder = _known_folder("belgeler") / "Şeker Notları"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"not_{now:%Y-%m-%d}.txt"
    with file.open("a", encoding="utf-8") as out:
        out.write(f"[{now:%H:%M:%S}] {text}\n")
    try:
        # Tek bağımsız değişken, Windows'un bildirdiği klasördeki sabit dosya adı.
        os.startfile(str(_system_app("not defteri")), arguments=f'"{file}"')
    except OSError:
        return Result("Not aldım ama Not Defteri’ni açamadım miyav.")
    return Result("Not aldım ♥", "Mutlu olsun")


def _screenshot() -> Result:
    from PIL import ImageGrab

    folder = _known_folder("resimler") / "Şeker"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"ekran_{datetime.now():%Y%m%d_%H%M%S}.png"
    with ImageGrab.grab(all_screens=True) as screen:
        screen.save(file)
    return Result(f"Resimler’deki Şeker klasörüne kaydettim: {file.name} ♥", "Pati atsın")


def _browse(cmd: Command) -> Result:
    if cmd.kind == "web_search":
        url = "https://www.google.com/search?q=" + quote_plus(cmd.arg)
    elif cmd.kind == "youtube":
        url = "https://www.youtube.com/results?search_query=" + quote_plus(cmd.arg)
    else:
        url = _http_url(cmd.arg)
    if not url or not webbrowser.open(url):
        return Result("Sayfayı açamadım miyav.")
    return Result("Tarayıcıda açtım ♥", "Pati atsın")


_MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
           "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def _cpu_sample() -> tuple[int, int]:
    idle, kernel, user = wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
    if not _win().GetSystemTimes(ct.byref(idle), ct.byref(kernel), ct.byref(user)):
        raise OSError("İşlemci süreleri okunamadı")

    def ticks(t: wt.FILETIME) -> int:
        return (t.dwHighDateTime << 32) | t.dwLowDateTime

    return ticks(idle), ticks(kernel) + ticks(user)


def _system_info(key: str) -> Result:
    now = datetime.now()
    if key == "time":
        return Result(f"Saat {now:%H:%M} miyav.")
    if key == "date":
        return Result(f"Bugün {now.day} {_MONTHS[now.month - 1]} {now.year} {_DAYS[now.weekday()]} ♥")
    if key == "battery":
        power = _Power()
        if not _win().GetSystemPowerStatus(ct.byref(power)) or power.percent > 100 or power.flags & 128:
            return Result("Pil seviyesini göremedim miyav.")
        state = ", şarj oluyor" if power.flags & 8 else ""
        return Result(f"Pil %{power.percent}{state} ♥")
    if key == "ram":
        memory = _Memory()
        memory.length = ct.sizeof(memory)
        if not _win().GlobalMemoryStatusEx(ct.byref(memory)):
            raise OSError("Bellek okunamadı")
        return Result(f"Belleğin %{memory.load} kadarı dolu miyav.")
    if key == "cpu":
        idle, total = _cpu_sample()
        time.sleep(0.3)
        idle2, total2 = _cpu_sample()
        if total2 <= total:
            return Result("İşlemciyi ölçemedim miyav.")
        load = 100 * (1 - (idle2 - idle) / (total2 - total))
        return Result(f"İşlemci kullanımı %{max(0, min(100, load)):.0f} miyav.")
    if key == "disk":
        disk = shutil.disk_usage("C:\\")
        return Result(f"C diski %{100 * disk.used / disk.total:.0f} dolu miyav.")
    return Result("Neyi ölçeyim miyav?")


def _reminder(cmd: Command) -> Result:
    seconds = _seconds(cmd.arg)
    if not seconds:
        return Result("Süreyi anlayamadım miyav.")
    message = cmd.extra.strip().rstrip("!.")
    message = re.sub(r"meyi$", "mek", message, flags=re.I)
    message = re.sub(r"mayı$", "mak", message, flags=re.I)
    later = f"Hatırlatma: {message}! ♥" if message else "Hatırlatma zamanı geldi! ♥"
    return Result(f"Tamam, {cmd.arg} sonra hatırlatırım ♥", "Mutlu olsun", later=(seconds, later))


def execute(cmd: Command, confirmed: bool = False) -> Result:
    """Bir komut uygula. Onay için aynı komut confirmed=True ile yinelenir."""
    try:
        kind = cmd.kind
        if kind == "lock":
            if confirmed is not True:
                return Result("Bilgisayarı kilitleyeyim mi? (evet/hayır)", needs_confirm=True)
            if not _win().LockWorkStation():
                return Result("Bilgisayarı kilitleyemedim miyav.")
            return Result("Kilitleme isteğini ilettim ♥", "Otursun")
        if kind == "close_window" and confirmed is not True:
            label = _APPS[cmd.arg][0] if cmd.arg in _APPS else cmd.arg
            return Result(f"{label} penceresini kapatayım mı? (evet/hayır)", needs_confirm=True)
        if kind in {"focus", "minimize", "maximize", "close_window"}:
            return _window_action(cmd)
        if kind == "list_windows":
            return _list_windows()
        if kind in {"web_search", "youtube", "open_url"}:
            return _browse(cmd)
        if kind == "open_app":
            return _open_app(cmd.arg)
        if kind == "open_folder":
            os.startfile(str(_known_folder(cmd.arg)))
            return Result("Klasörü açtım ♥", "Pati atsın")
        if kind == "note":
            return _note(cmd.arg)
        if kind == "type_text":
            return _queue_text(cmd.arg)
        if kind in {"media", "volume"}:
            return _audio(cmd)
        if kind == "screenshot":
            return _screenshot()
        if kind == "system_info":
            return _system_info(cmd.arg)
        if kind == "reminder":
            return _reminder(cmd)
        if kind == "clipboard":
            return _clipboard(cmd)
        if kind == "help":
            return Result("Uygulama, klasör ve site açarım, pencereleri yönetirim, Google ve YouTube’da ararım. "
                          "Not alır, yazı yazar, panoyu okur, hatırlatır ve ekran görüntüsü alırım. "
                          "Sesi ve müziği kontrol eder, sistem bilgilerini söyler, onayınla bilgisayarı kilitlerim ♥")
        return Result("Bu komutu tanımıyorum miyav.")
    except Exception:
        return Result("Patim yetişmedi, bu işlemi yapamadım miyav.")



