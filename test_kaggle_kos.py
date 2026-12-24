import hashlib, json, os, subprocess, sys
import pytest
import kaggle_kos as K


def uzak(tmp, klasor, komut, sure=30, boz=False, onceki=None, en_az=1):
    veri, _ = K.paketle(str(klasor), onceki and str(onceki))
    g = tmp / "girdi" / "x"; g.mkdir(parents=True)
    (g / "paket.bin").write_bytes(veri + (b"x" if boz else b""))
    d = {"kosu": "k1", "sha": hashlib.sha256(veri).hexdigest(), "komut": komut, "pip": [], "sure_sn": sure, "nabiz_sn": 1, "en_az_cekirdek": en_az}
    (tmp / "is.py").write_text(K.sarici(d), encoding="utf-8")
    env = dict(os.environ, BULUT_GIRDI=str(tmp / "girdi"), BULUT_CALISMA=str(tmp / "w"), BULUT_KOD=str(tmp / "kod"))
    r = subprocess.run([sys.executable, str(tmp / "is.py")], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return K.dogrula(str(tmp / "w"), d), d, r.stdout


@pytest.fixture
def kl(tmp_path):
    k = tmp_path / "proje"; k.mkdir()
    (k / "a.py").write_text("import os,sys,time\nc=os.environ['CIKTI']\ny=c+'/s.txt'\n"
                            "n=int(open(y).read()) if os.path.exists(y) else 0\nopen(y,'w').write(str(n+1))\n"
                            "time.sleep(float(sys.argv[1]))\nsys.exit(int(sys.argv[2]))\n")
    return k


def test_basari(tmp_path, kl):
    o, _, _ = uzak(tmp_path, kl, "python a.py 0 0")
    assert o["durum"] == "BITTI" and (tmp_path / "w/cikti/s.txt").read_text() == "1"

def test_hata_kodu_basari_sayilmaz(tmp_path, kl):
    o, _, _ = uzak(tmp_path, kl, "python a.py 0 7")
    assert (o["durum"], o["kod"]) == ("HATA", 7)

def test_sure_dolunca_cikti_korunur(tmp_path, kl):
    o, _, s = uzak(tmp_path, kl, "python a.py 40 0", sure=4)
    assert o["durum"] == "SURE_DOLDU" and o["sure_sn"] < 20
    assert (tmp_path / "w/cikti/s.txt").read_text() == "1" and "NABIZ" in s

def test_devam(tmp_path, kl):
    on = tmp_path / "on"; on.mkdir(); (on / "s.txt").write_text("5")
    uzak(tmp_path, kl, "python a.py 0 0", onceki=on)
    assert (tmp_path / "w/cikti/s.txt").read_text() == "6"

def test_bozuk_paket(tmp_path, kl):
    o, _, _ = uzak(tmp_path, kl, "python a.py 0 0", boz=True)
    assert o["durum"] == "HATA" and "SHA" in o["hata"] and not (tmp_path / "w/cikti").exists()

def test_yanlis_makine_isi_baslatmaz(tmp_path, kl):
    o, _, _ = uzak(tmp_path, kl, "python a.py 0 0", en_az=100000)
    assert o["durum"] == "HATA" and "YANLIS MAKINE" in o["hata"] and not (tmp_path / "w/cikti").exists()

@pytest.mark.parametrize("kod,cevap,cikis", [(1, "Maximum batch TPU session count of 1 reached", 4),
                                             (0, "Maximum batch TPU session count of 1 reached", 4),
                                             (0, "Kernel push error: x", "push"), (0, "Kernel version 1 successfully pushed.", None)])
def test_push_sonucu(tmp_path, kl, monkeypatch, kod, cevap, cikis):
    monkeypatch.setattr(K, "KOK", str(tmp_path)); monkeypatch.setattr(K, "kullanici", lambda: "u")
    monkeypatch.setattr(K, "sarici", lambda a: "x")
    s = iter([(None, 0), ("ready", 1)]); monkeypatch.setattr(K, "surum", lambda r: next(s))
    monkeypatch.setattr(K, "kg", lambda *a, **k: (kod, cevap) if a[1:2] == ("push",) else (1, "Cannot access kernel 'u/x'"))
    monkeypatch.setattr(sys, "argv", ["x"])
    a = type("A", (), dict(ad="deneme", klasor=str(kl), komut="k", makine="tpu", sure_sa=1, pip=[], devam=False))
    if cikis is None:
        K.kos(a); assert K.oku("deneme")[1]["kernel"] == "u/deneme"
        return
    with pytest.raises(SystemExit) as e:
        K.kos(a)
    assert e.value.code == 4 if cikis == 4 else cikis in str(e.value.code)
    with pytest.raises(SystemExit, match="gonderilmis kosu yok"):
        K.oku("deneme")

def test_paket_belirlenimci(kl):
    s = K.paketle(str(kl))[0]
    os.utime(kl / "a.py", (1, 1))
    assert K.paketle(str(kl))[0] == s
    (kl / "a.py").write_text("baska")
    assert K.paketle(str(kl))[0] != s

@pytest.mark.parametrize("cevap,gecer", [("KernelWorkerStatus.QUEUED", 0), ("KernelWorkerStatus.RUNNING", 0), ("Connection error", 0),
                                         ("KernelWorkerStatus.COMPLETE", 1), ("KernelWorkerStatus.ERROR", 1), ("Cannot access kernel 'u/x'", 1)])
def test_ayni_adli_is_surerken_yuklenmez(tmp_path, kl, monkeypatch, cevap, gecer):
    monkeypatch.setattr(K, "KOK", str(tmp_path)); monkeypatch.setattr(K, "kullanici", lambda: "u")
    c = []
    def kg(*a, **k):
        c.append(a[:2])
        if a[:2] == ("kernels", "status"):
            return 0, cevap
        raise SystemExit("yukleme")
    monkeypatch.setattr(K, "kg", kg)
    a = type("A", (), dict(ad="deneme", klasor=str(kl), komut="k", makine="cpu", sure_sa=1, pip=[], devam=False))
    with pytest.raises(SystemExit):
        K.kos(a)
    assert (len(c) > 1) == bool(gecer)

@pytest.mark.parametrize("kod,cevap,beklenen", [
    (0, 'uyari\n{\n "status": "READY",\n "current_version_number": "3"\n}', ("ready", 3)), (0, '{"status": "pending"}', ("pending", 0)),
    (0, '{}', ("", 0)), (0, "bozuk", (None, 0)), (1, '{"status": "ready", "current_version_number": 3}', (None, 0))])
def test_surum(monkeypatch, kod, cevap, beklenen):
    def kg(*a, **k):
        assert a == ("datasets", "status", "u/x", "--format", "json") and k == {"hata_olur": True}
        return kod, cevap
    monkeypatch.setattr(K, "kg", kg)
    assert K.surum("u/x") == beklenen

def test_eski_kosu_reddedilir(tmp_path, kl):
    _, d, _ = uzak(tmp_path, kl, "python a.py 0 0")
    with pytest.raises(SystemExit, match="ESKI"):
        K.dogrula(str(tmp_path / "w"), {**d, "kosu": "k2"})

@pytest.mark.parametrize("ad", [".env", "api_key.txt", "x.pem", "kasa_2024.csv", "btc_holdout.parquet", "canli/emir.py", "SECRET.json"])
def test_yasak_ad(tmp_path, kl, ad):
    y = kl / ad; y.parent.mkdir(exist_ok=True); y.write_text("x")
    with pytest.raises(SystemExit, match="RED"):
        K.paketle(str(kl))

def test_yasak_icerik(kl):
    (kl / "b.py").write_text("API_KEY = '" + "A1b2" * 10 + "'")
    with pytest.raises(SystemExit, match="icerik"):
        K.paketle(str(kl))

def test_yasak_klasor(tmp_path):
    k = tmp_path / "canli_bot"; k.mkdir(); (k / "a.py").write_text("x")
    with pytest.raises(SystemExit, match="RED"):
        K.paketle(str(k))

@pytest.mark.parametrize("ad", ["kasap.py", "strateji.py", "tokenizer.py", "monkey.py"])
def test_masum_ad_gecer(kl, ad):
    (kl / ad).write_text("x")
    assert K.paketle(str(kl))[1] == 2
