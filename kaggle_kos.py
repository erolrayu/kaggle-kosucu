"""Bir klasoru Kaggle'da OZEL (private) is olarak kosar. Ayrinti ve kurallar: BENIOKU.md

  kos    --ad X --klasor K --komut "python is.py" [--makine tpu|cpu|t4] [--sure-sa 8] [--pip a==1 ...] [--devam]
  durum  --ad X      (durum + son log satirlari; ilerlemeyi NABIZ sayisiyla karsilastir)
  cek    --ad X      (ciktiyi isler/X/sonuc altina indirir, kosu kimligini dogrular)
  kota
Uzak komut ciktisini $CIKTI klasorune yazar, isci sayisini $IS_SAYISI'ndan okur.
"""
import argparse, gzip, hashlib, io, json, os, re, subprocess, sys, tarfile, time, uuid

KOK = os.path.dirname(os.path.abspath(__file__))
KAGGLE = os.path.join(os.path.expanduser("~"), ".venvs", "kaggle", "Scripts", "kaggle.exe")
MAKINE = {"tpu": ("TpuV5E8", 8.5), "cpu": (None, 11.5), "t4": ("NvidiaTeslaT4", 11.5)}   # ad, en fazla saat
YASAK_YOL = re.compile(r"(^|[\\/_.\-])(\.env|canli_bot|canli|holdout|kasa|secrets?|credentials?|token|api_?key|anahtar)"
                       r"([\\/_.\-]|$)|\.(pem|key|pfx)$", re.I)
YASAK_ICERIK = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY|(?:api|secret)[_-]?key\s*[=:]\s*['\"][A-Za-z0-9]{24,}", re.I)
ATLA = {"__pycache__", ".git", ".pytest_cache", ".venv"}


def sade(t):
    """Zaman/kullanici/izin bilgisini siler: ayni icerik her zaman ayni SHA'yi verir."""
    t.mtime, t.uid, t.gid, t.uname, t.gname, t.mode = 0, 0, 0, "", "", 0o644
    return t


def paketle(klasor, onceki=None):
    klasor = os.path.abspath(klasor)
    if YASAK_YOL.search(klasor):
        raise SystemExit(f"RED: yasak klasor {klasor}")
    buf, red, adet = io.BytesIO(), [], 0
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0) as z, tarfile.open(fileobj=z, mode="w") as t:
        for kaynak, on in ((klasor, ""), (onceki, "_onceki_cikti")):
            if not kaynak:
                continue
            for d, alt, dosyalar in os.walk(kaynak):
                alt[:] = sorted(a for a in alt if a not in ATLA)
                for ad in sorted(dosyalar):
                    y = os.path.join(d, ad)
                    g = os.path.relpath(y, kaynak)
                    if YASAK_YOL.search(g) or os.path.islink(y):
                        red.append(g)
                        continue
                    with open(y, "rb") as f:
                        if YASAK_ICERIK.search(f.read()):
                            red.append(g + " (icerik)")
                            continue
                    t.add(y, arcname=os.path.join(on, g).replace("\\", "/"), filter=sade)
                    adet += 1
    if red:
        raise SystemExit("RED: gonderilemeyen dosyalar, klasorden cikar:\n  " + "\n  ".join(red))
    if not adet:
        raise SystemExit("RED: klasor bos")
    return buf.getvalue(), adet


def sarici(ayar):
    with open(os.path.join(KOK, "uzak_sarici.py"), encoding="utf-8") as f:
        s = f.read()
    j = json.dumps(ayar)
    if "'''" in j:
        raise SystemExit("RED: komutta ''' olamaz")
    return s.replace("@@AYAR@@", j)


def kg(*a, hata_olur=False, sure=600):
    r = subprocess.run([KAGGLE, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=sure)
    o = (r.stdout + r.stderr).strip()
    if r.returncode and not hata_olur:
        raise SystemExit(f"kaggle {' '.join(a[:2])} hata {r.returncode}: {o[-600:]}")
    return r.returncode, o


def kullanici():
    m = re.search(r"username:\s*(\S+)", kg("config", "view")[1])
    if not m or m.group(1) == "None":
        raise SystemExit("Giris yok: once `kaggle auth login`")
    return m.group(1)


def surum(ref):
    k, o = kg("datasets", "status", ref, "--format", "json", hata_olur=True)
    m = re.search(r"\{.*\}", o, re.S)
    if k or not m:
        return None, 0
    j = json.loads(m.group(0))
    return str(j.get("status", "")).lower(), int(j.get("current_version_number") or 0)


def yaz(y, v):
    with open(y, "w", encoding="utf-8") as f:
        f.write(v if isinstance(v, str) else json.dumps(v, indent=1))


def is_yolu(ad):
    if not re.fullmatch(r"[a-z0-9][a-z0-9\-]{3,35}", ad):
        raise SystemExit("ad: 4-36 karakter, kucuk harf/rakam/tire")
    return os.path.join(KOK, "isler", ad)


def bosta_mi(kernel):
    """Ayni adli is suruyorsa paketi yuklemeden dur: yeni surum, siradaki isin bagladigi paketi degistirebilir."""
    o = kg("kernels", "status", kernel, hata_olur=True)[1]
    if re.search(r"Status\.(RUNNING|QUEUED|NEW_SCRIPT)", o, re.I):
        print(f"AYNI ADLI IS SURUYOR, hicbir sey yuklenmedi: {o}")
        sys.exit(4)
    if not re.search(r"Status\.(COMPLETE|ERROR|CANCEL)|Cannot access kernel", o, re.I):
        raise SystemExit(f"is durumu anlasilamadi, hicbir sey yuklenmedi: {o[-300:]}")


def kos(a):
    y = is_yolu(a.ad)
    hiz, tavan = MAKINE[a.makine]
    sure = a.sure_sa or tavan
    if not 0 < sure <= tavan:
        raise SystemExit(f"--sure-sa en fazla {tavan} ({a.makine})")
    onceki = os.path.join(y, "sonuc", "cikti") if a.devam else None
    if onceki and not os.path.isdir(onceki):
        raise SystemExit("--devam: once `cek` ile onceki ciktiyi indir")
    veri, adet = paketle(a.klasor, onceki)
    ayar = {"kosu": uuid.uuid4().hex, "sha": hashlib.sha256(veri).hexdigest(), "komut": a.komut, "pip": a.pip,
            "sure_sn": int(sure * 3600), "nabiz_sn": 60, "en_az_cekirdek": 24 if a.makine == "tpu" else 1}
    u = kullanici()
    bosta_mi(f"{u}/{a.ad}")
    if a.makine != "cpu":
        print(kg("quota")[1])
    dv, dk = os.path.join(y, "veri"), os.path.join(y, "kernel")
    os.makedirs(dv, exist_ok=True)
    os.makedirs(dk, exist_ok=True)
    with open(os.path.join(dv, "paket.bin"), "wb") as f:
        f.write(veri)
    ref = f"{u}/{a.ad}-paket"
    yaz(os.path.join(dv, "dataset-metadata.json"), {"title": f"{a.ad}-paket", "id": ref, "licenses": [{"name": "other"}]})
    onc = surum(ref)[1]
    print(f"paket {adet} dosya, {len(veri) / 1e6:.2f} MB, sha {ayar['sha'][:12]} -> {ref} (ozel)")
    if onc:
        kg("datasets", "version", "-p", dv, "-m", ayar["sha"][:12], "-t", sure=3600)
    else:
        kg("datasets", "create", "-p", dv, "-t", sure=3600)
    for _ in range(60):
        d, v = surum(ref)
        if d and "ready" in d and v > onc:
            break
        time.sleep(5)
    else:
        raise SystemExit("veri paketi 5 dk icinde hazir olmadi")
    yaz(os.path.join(dk, "is.py"), sarici(ayar))
    yaz(os.path.join(dk, "kernel-metadata.json"),
        {"id": f"{u}/{a.ad}", "title": a.ad, "code_file": "is.py", "language": "python", "kernel_type": "script",
         "is_private": True, "enable_gpu": a.makine == "t4", "enable_internet": bool(a.pip),
         "dataset_sources": [ref], "competition_sources": [], "kernel_sources": [], "model_sources": []})
    kod, o = kg("kernels", "push", "-p", dk, *(["--accelerator", hiz] if hiz else []), hata_olur=True)
    print(o)
    if "session count" in o.lower():
        print("YER DOLU: hesabin ayni turdeki isi bitince ayni komutu tekrar kos")
        sys.exit(4)
    if kod or "successfully pushed" not in o.lower():
        raise SystemExit(f"push basarisiz (kod {kod})")
    yaz(os.path.join(y, "durum.json"), {"kernel": f"{u}/{a.ad}", "makine": a.makine, "t": time.time(), **ayar})


def oku(ad):
    y = is_yolu(ad)
    if not os.path.exists(os.path.join(y, "durum.json")):
        raise SystemExit(f"{ad}: gonderilmis kosu yok (push reddedildiyse is Kaggle'da baslamadi)")
    with open(os.path.join(y, "durum.json"), encoding="utf-8") as f:
        return y, json.load(f)


def canli_log(kernel, sure=25):
    """Calisan isin gunlugu yalniz `logs -f` akisinda var; akisi `sure` sn dinleyip agaci oldurur."""
    p = subprocess.Popen([KAGGLE, "kernels", "logs", kernel, "-f"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUNBUFFERED="1"))
    try:
        return p.communicate(timeout=sure)[0] or ""
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        return p.communicate(timeout=30)[0] or ""


def durum(a):
    _, d = oku(a.ad)
    print(kg("kernels", "status", d["kernel"], hata_olur=True)[1])
    print("\n".join(canli_log(d["kernel"]).splitlines()[-6:]))


def dogrula(sonuc, d):
    y = os.path.join(sonuc, "bulut_ozet.json")
    if not os.path.exists(y):
        raise SystemExit("bulut_ozet.json yok: is bitmemis ya da Kaggle isi kesmis")
    with open(y, encoding="utf-8") as f:
        o = json.load(f)
    if o["kosu"] != d["kosu"] or o["sha"] != d["sha"]:
        raise SystemExit("ESKI kosunun ciktisi geldi; yeni kosu bitmemis")
    return o


def cek(a):
    y, d = oku(a.ad)
    s = os.path.join(y, "sonuc")
    os.makedirs(s, exist_ok=True)
    kg("kernels", "output", d["kernel"], "-p", s, "-o", "--page-size", "200", sure=3600)
    o = dogrula(s, d)
    print(json.dumps(o, indent=1))
    if o["durum"] == "SURE_DOLDU":
        print("Sure doldu: ayni komutu --devam ile tekrar kos")
    sys.exit({"BITTI": 0, "SURE_DOLDU": 3}.get(o["durum"], 1))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = p.add_subparsers(dest="is_", required=True)
    k = alt.add_parser("kos")
    k.add_argument("--klasor", required=True)
    k.add_argument("--komut", required=True)
    k.add_argument("--makine", choices=MAKINE, default="cpu")
    k.add_argument("--sure-sa", type=float)
    k.add_argument("--pip", nargs="*", default=[])
    k.add_argument("--devam", action="store_true")
    for x in (k, alt.add_parser("durum"), alt.add_parser("cek")):
        x.add_argument("--ad", required=True)
    alt.add_parser("kota")
    a = p.parse_args()
    {"kos": kos, "durum": durum, "cek": cek, "kota": lambda _: print(kg("quota")[1])}[a.is_](a)
