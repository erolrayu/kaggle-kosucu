"""Kaggle makinesinde kosan sarici: paketi SHA ile dogrular, komutu sure sinirinda kosar, ciktiyi kaydeder.
kaggle_kos.py @@AYAR@@ yerine JSON koyar. Yerel test icin BULUT_GIRDI / BULUT_CALISMA / BULUT_KOD ezilebilir."""
import glob, hashlib, json, os, shutil, signal, subprocess, sys, tarfile, threading, time

AYAR = json.loads(r'''@@AYAR@@''')
GIRDI = os.environ.get("BULUT_GIRDI", "/kaggle/input")
CALISMA = os.environ.get("BULUT_CALISMA", "/kaggle/working")
KOD = os.environ.get("BULUT_KOD", "/tmp/is")


def donanim():
    d = {"cekirdek": os.cpu_count(), "python": sys.version.split()[0]}
    try:
        d["kullanilabilir_cekirdek"] = len(os.sched_getaffinity(0))
        d["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
        d["cpu"] = next((s.split(":")[1].strip() for s in open("/proc/cpuinfo") if s.startswith("model name")), "?")
    except (AttributeError, OSError, ValueError):
        pass
    return d


def oldur(p):
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        os.killpg(p.pid, signal.SIGKILL)


def ana():
    t0 = time.time()
    cikti = os.path.join(CALISMA, "cikti")
    oz = {"kosu": AYAR["kosu"], "sha": AYAR["sha"], "donanim": donanim(), "durum": "HATA", "kod": None}
    print("DONANIM", json.dumps(oz["donanim"]), flush=True)
    try:
        n = oz["donanim"].get("kullanilabilir_cekirdek") or os.cpu_count()
        if n < AYAR.get("en_az_cekirdek", 1):   # 2026-12-24: TPU istendi, Kaggle sessizce 4 cekirdekli makine verdi
            raise RuntimeError(f"YANLIS MAKINE: {n} cekirdek geldi, en az {AYAR['en_az_cekirdek']} bekleniyordu")
        yol = glob.glob(os.path.join(GIRDI, "**", "paket.bin"), recursive=True)
        if len(yol) != 1:
            raise RuntimeError(f"paket.bin sayisi {len(yol)} (1 olmali)")
        sha = hashlib.sha256(open(yol[0], "rb").read()).hexdigest()
        if sha != AYAR["sha"]:
            raise RuntimeError(f"SHA uyusmuyor: {sha[:12]} != {AYAR['sha'][:12]} (eski paket surumu?)")
        os.makedirs(KOD, exist_ok=True)
        with tarfile.open(yol[0], "r:gz") as t:
            t.extractall(KOD, filter="data")
        os.makedirs(cikti, exist_ok=True)
        onceki = os.path.join(KOD, "_onceki_cikti")
        if os.path.isdir(onceki):
            shutil.copytree(onceki, cikti, dirs_exist_ok=True)
            print("DEVAM onceki cikti yuklendi", flush=True)
        if AYAR["pip"]:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", *AYAR["pip"]], check=True)
        env = dict(os.environ, CIKTI=cikti, IS_SAYISI=str(n), PYTHONUNBUFFERED="1", PYTHONUTF8="1",
                   OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
        p = subprocess.Popen(AYAR["komut"], shell=True, cwd=KOD, env=env, start_new_session=os.name != "nt")
        dur = threading.Event()

        def nabiz():
            while not dur.wait(AYAR["nabiz_sn"]):
                f = [x for x in glob.glob(os.path.join(cikti, "**"), recursive=True) if os.path.isfile(x)]
                print(f"NABIZ {time.time() - t0:.0f}s dosya={len(f)} bayt={sum(map(os.path.getsize, f))}", flush=True)
        threading.Thread(target=nabiz, daemon=True).start()
        try:
            oz["kod"] = p.wait(timeout=AYAR["sure_sn"])
            oz["durum"] = "BITTI" if oz["kod"] == 0 else "HATA"
        except subprocess.TimeoutExpired:
            oldur(p)
            p.wait()
            oz["durum"] = "SURE_DOLDU"
        dur.set()
    except Exception as e:  # noqa: BLE001 - hata ozete yazilir, kosu yine de ciktiyi kaydeder
        oz["hata"] = f"{type(e).__name__}: {e}"
    oz["sure_sn"] = round(time.time() - t0, 1)
    os.makedirs(CALISMA, exist_ok=True)
    with open(os.path.join(CALISMA, "bulut_ozet.json"), "w") as f:
        json.dump(oz, f)
    print("OZET", json.dumps(oz), flush=True)


ana()
