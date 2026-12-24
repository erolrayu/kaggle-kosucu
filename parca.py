"""pytest testlerini N parcaya boler ve bir parcayi kosar: python parca.py --parca 0 --toplam 20 --cikti cikti"""
import argparse, json, os, subprocess, sys, zlib


def sec(testler, parca, toplam):
    return [t for t in testler if zlib.crc32(t.encode()) % toplam == parca]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--parca", type=int, required=True)
    p.add_argument("--toplam", type=int, required=True)
    p.add_argument("--cikti", default="cikti")
    a = p.parse_args()
    if not 0 <= a.parca < a.toplam:
        sys.exit("parca araligi hatali")
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout + r.stderr)
    hepsi = [s for s in r.stdout.splitlines() if "::" in s]
    sec_ = sec(hepsi, a.parca, a.toplam)
    kod = subprocess.run([sys.executable, "-m", "pytest", "-q", *sec_]).returncode if sec_ else 0
    os.makedirs(a.cikti, exist_ok=True)
    with open(os.path.join(a.cikti, f"parca_{a.parca}.json"), "w") as f:
        json.dump({"toplam_test": len(hepsi), "kosulan": sec_, "kod": kod, "cekirdek": os.cpu_count()}, f)
    print(f"parca {a.parca}/{a.toplam}: {len(sec_)}/{len(hepsi)} test, kod {kod}, cekirdek {os.cpu_count()}")
    sys.exit(kod)
