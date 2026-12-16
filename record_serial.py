"""
================================================================================
 rekam_serial.py  —  Perekam Serial untuk Pengambilan Data Fase 2 (Sekuensial)
================================================================================
 Membaca baris "Distance: XX.XX cm" dari tag (tag_ping_basic.ino), menangkap
 sejumlah sampel per (titik, anchor), lalu menghitung rata-rata + SD otomatis.
 Anda cukup: pindahkan tag ke titik, nyalakan SATU anchor, tekan Enter.

 Output:
   - hasil_fase2_rekam.csv        (semua pengukuran + statistik + nilai mentah)
   - blok MEASURED siap tempel    (dicetak & disimpan ke measured_siap_tempel.txt)
     -> tinggal salin ke analisis_posisi.py

 PRASYARAT:  pip install pyserial
 JALANKAN :  python rekam_serial.py
================================================================================
"""
import sys, csv, statistics, time, re

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("[ERROR] Modul 'pyserial' belum terpasang.")
    print("        Jalankan dulu:  pip install pyserial")
    sys.exit(1)

# ----------------------------- PENGATURAN -------------------------------------
PORT       = ""          # kosongkan -> program akan menampilkan daftar & menanya
BAUD       = 115200
N_SAMPLES  = 30          # jumlah sampel per pengukuran (sesuai laporan: min 30)
CAPTURE_TIMEOUT = 40     # detik; batas menunggu bila data tak kunjung cukup

POINTS  = ["P1", "P2", "P3", "P4", "P5", "P6"]
ANCHORS = [1, 2, 3]

CSV_PATH      = "hasil_fase2_rekam.csv"
MEASURED_PATH = "measured_siap_tempel.txt"

DIST_RE = re.compile(r"Distance:\s*(-?\d+\.?\d*)")   # parser "Distance: 45.98 cm"
# ------------------------------------------------------------------------------

results = {p: {a: None for a in ANCHORS} for p in POINTS}   # rata-rata terpilih
raw_store = {p: {a: [] for a in ANCHORS} for p in POINTS}   # nilai mentah


def pilih_port():
    global PORT
    if PORT:
        return PORT
    ports = list(list_ports.comports())
    if not ports:
        print("[ERROR] Tidak ada port serial terdeteksi. Colok tag via USB dulu.")
        sys.exit(1)
    print("\nPort serial yang terdeteksi:")
    for i, p in enumerate(ports):
        print(f"  [{i}] {p.device}  - {p.description}")
    while True:
        s = input("Pilih nomor port (atau ketik nama, mis. COM5): ").strip()
        if s.isdigit() and int(s) < len(ports):
            return ports[int(s)].device
        if s:
            return s


def buka_serial(port):
    try:
        ser = serial.Serial(port, BAUD, timeout=1)
        time.sleep(2)   # beri waktu koneksi stabil
        return ser
    except Exception as e:
        print(f"[ERROR] Gagal membuka {port}: {e}")
        print("        Pastikan Serial Monitor Arduino DITUTUP (port dipakai satu program saja).")
        sys.exit(1)


def rekam_satu(ser, label):
    """Tangkap N_SAMPLES nilai Distance. Kembalikan list float."""
    ser.reset_input_buffer()
    vals = []
    t0 = time.time()
    print(f"    merekam {N_SAMPLES} sampel untuk {label} ...", end="", flush=True)
    while len(vals) < N_SAMPLES:
        if time.time() - t0 > CAPTURE_TIMEOUT:
            print(f"\n    [!] timeout: baru {len(vals)} sampel. "
                  f"Pastikan anchor yang benar menyala & tag mencetak Distance.")
            break
        try:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
        except Exception:
            continue
        m = DIST_RE.search(line)
        if m:
            try:
                v = float(m.group(1))
            except ValueError:
                continue
            if 0 < v < 2000:          # buang nilai tak masuk akal
                vals.append(v)
                if len(vals) % 5 == 0:
                    print(".", end="", flush=True)
    print(" selesai.")
    return vals


def stats(vals):
    n = len(vals)
    if n == 0:
        return None
    mean = statistics.fmean(vals)
    med  = statistics.median(vals)
    sd   = statistics.pstdev(vals) if n > 1 else 0.0
    return dict(n=n, mean=mean, median=med, sd=sd, mn=min(vals), mx=max(vals))


def simpan_csv():
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Titik", "Anchor", "n", "rata2_cm", "median_cm", "SD_cm",
                    "min_cm", "max_cm", "nilai_mentah_cm"])
        for p in POINTS:
            for a in ANCHORS:
                vals = raw_store[p][a]
                st = stats(vals)
                if st:
                    w.writerow([p, f"A{a}", st["n"], f"{st['mean']:.2f}",
                                f"{st['median']:.2f}", f"{st['sd']:.2f}",
                                f"{st['mn']:.2f}", f"{st['mx']:.2f}",
                                " ".join(f"{v:.2f}" for v in vals)])


def simpan_measured():
    lines = ["MEASURED = {"]
    for p in POINTS:
        row = results[p]
        def fmt(a):
            return f"{row[a]:.2f}" if row[a] is not None else "None"
        lines.append(f'    "{p}": {{1: {fmt(1)}, 2: {fmt(2)}, 3: {fmt(3)}}},')
    lines.append("}")
    blob = "\n".join(lines)
    with open(MEASURED_PATH, "w", encoding="utf-8") as f:
        f.write(blob + "\n")
    return blob


def main():
    global POINTS
    print("=" * 68)
    print(" PEREKAM SERIAL FASE 2  —  pengambilan data sekuensial")
    print("=" * 68)
    print("Alur: pindah tag ke titik -> nyalakan SATU anchor -> tekan Enter.")
    print("Perintah tiap langkah:  [Enter]=rekam  s=lewati  u=ulangi terakhir  q=keluar\n")

    # Pilih subset titik (mis. mepet waktu -> P1,P4,P6)
    sub = input(f"Titik yang diukur (Enter=semua {','.join(POINTS)}, atau mis. P1,P4,P6): ").strip()
    if sub:
        chosen = [x.strip().upper() for x in sub.split(",") if x.strip()]
        POINTS = [p for p in ["P1","P2","P3","P4","P5","P6"] if p in chosen] or POINTS

    port = pilih_port()
    ser = buka_serial(port)
    print(f"[OK] Terhubung ke {port} @ {BAUD}. Pastikan Serial Monitor Arduino DITUTUP.\n")

    last = None
    for p in POINTS:
        print(f"\n===== TITIK {p} =====")
        for a in ANCHORS:
            while True:
                cmd = input(f"  {p} - Anchor A{a}: nyalakan HANYA A{a}, "
                            f"lalu [Enter] rekam / s lewati / q keluar: ").strip().lower()
                if cmd == "q":
                    finish(ser); return
                if cmd == "s":
                    print("    dilewati.")
                    last = (p, a)
                    break
                # rekam
                vals = rekam_satu(ser, f"{p}/A{a}")
                st = stats(vals)
                if not st:
                    print("    [!] Tidak ada sampel. Cek anchor & tag. Coba lagi (Enter) / s lewati.")
                    continue
                print(f"    -> n={st['n']}  rata2={st['mean']:.2f} cm  "
                      f"median={st['median']:.2f}  SD={st['sd']:.2f}  "
                      f"[min {st['mn']:.1f} / max {st['mx']:.1f}]")
                acc = input("    Terima hasil ini? [Enter]=ya  r=rekam ulang  s=lewati: ").strip().lower()
                if acc == "r":
                    continue
                if acc == "s":
                    print("    dilewati (tidak disimpan).")
                    break
                raw_store[p][a] = vals
                results[p][a] = st["mean"]
                last = (p, a)
                simpan_csv()               # simpan tiap langkah (aman bila berhenti)
                simpan_measured()
                break

    finish(ser)


def finish(ser):
    try:
        ser.close()
    except Exception:
        pass
    simpan_csv()
    blob = simpan_measured()
    print("\n" + "=" * 68)
    print(" REKAP SELESAI")
    print("=" * 68)
    print(f"[OK] Data & statistik -> {CSV_PATH}")
    print(f"[OK] Blok MEASURED    -> {MEASURED_PATH}")
    print("\nSalin blok berikut ke analisis_posisi.py (ganti dict MEASURED):\n")
    print(blob)
    print("\nLalu jalankan:  python analisis_posisi.py")


if __name__ == "__main__":
    main()