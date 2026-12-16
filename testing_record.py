"""
================================================================================
 rekam_30percobaan.py  —  Perekam Data 30 Percobaan (10 titik, anchor menyilang)
================================================================================
 Untuk firmware BASIC (tag_ping_basic.ino) — membaca baris "Distance: XX cm".
 Pengambilan SEKUENSIAL: satu anchor aktif pada satu waktu (tag statis).

 Struktur pengambilan (sesuai arahan pembimbing):
   - Untuk tiap titik (P1..P10) dan tiap anchor (A1,A2,A3):
       diambil N_PERCOBAAN percobaan, tiap percobaan = SAMPEL_PER_PERCOBAAN sampel.
       Tiap percobaan dirata-ratakan -> 1 nilai jarak per percobaan.
   -> Menghasilkan 30 nilai jarak per anchor per titik (untuk dirata-ratakan
      dan/atau dihitung SD antar-percobaan).

 MODE perekaman:
   "auto"   : rekam mengalir, otomatis dipecah tiap SAMPEL_PER_PERCOBAAN jadi 1 percobaan
              (tercepat; tag & anchor tidak diubah selama satu anchor).
   "manual" : tekan Enter untuk memulai TIAP percobaan (bila ingin menata ulang
              tag tiap percobaan agar percobaan benar-benar independen).

 Output:
   - rekap_30percobaan.csv        (Titik, Anchor, Percobaan, jarak_cm)  [format panjang]
   - ringkasan_per_titik.csv      (rata-rata & SD antar-percobaan per anchor/titik)

 PRASYARAT:  pip install pyserial
 JALANKAN :  python rekam_30percobaan.py
================================================================================
"""
import sys, csv, statistics, time, re, os

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("[ERROR] Modul 'pyserial' belum terpasang.  Jalankan:  pip install pyserial")
    sys.exit(1)

# ----------------------------- PENGATURAN -------------------------------------
PORT       = ""          # kosong -> pilih dari daftar
BAUD       = 115200
N_PERCOBAAN          = 30   # jumlah percobaan per anchor per titik
SAMPEL_PER_PERCOBAAN = 30   # sampel "Distance:" per percobaan (">30" -> naikkan bila mau)
MODE       = "auto"        # "auto" atau "manual"
CAPTURE_TIMEOUT_PERC = 30   # detik; batas menunggu 1 percobaan bila data macet

POINTS  = ["P1","P2","P3","P4","P5","P6","P7","P8","P9","P10"]
ANCHORS = [1, 2, 3]

# Ground truth (meter) — hanya untuk dicantumkan di ringkasan (bukan dipakai hitung)
GT = {
 "P1":(1.0,1.5), "P2":(0.5,0.75), "P3":(1.5,2.25), "P4":(0.0,1.5), "P5":(2.0,1.5),
 "P6":(1.0,3.0), "P7":(1.0,0.0),  "P8":(0.5,2.25), "P9":(1.5,0.75), "P10":(2.0,0.0),
}

CSV_RAW  = "rekap_30percobaan.csv"
CSV_RING = "ringkasan_per_titik.csv"

DIST_RE = re.compile(r"Distance:\s*(-?\d+\.?\d*)")
# ------------------------------------------------------------------------------

# data[point][anchor] = list nilai rata-rata tiap percobaan (panjang N_PERCOBAAN)
data = {p: {a: [] for a in ANCHORS} for p in POINTS}


def pilih_port():
    global PORT
    if PORT:
        return PORT
    ports = list(list_ports.comports())
    if not ports:
        print("[ERROR] Tidak ada port serial terdeteksi. Colok tag via USB dulu.")
        sys.exit(1)
    print("\nPort serial terdeteksi:")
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
        time.sleep(2)
        return ser
    except Exception as e:
        print(f"[ERROR] Gagal membuka {port}: {e}")
        print("        Pastikan Serial Monitor Arduino DITUTUP.")
        sys.exit(1)


def rekam_satu_percobaan(ser, label):
    """Kumpulkan SAMPEL_PER_PERCOBAAN nilai Distance -> kembalikan rata-ratanya."""
    ser.reset_input_buffer()
    vals = []
    t0 = time.time()
    while len(vals) < SAMPEL_PER_PERCOBAAN:
        if time.time() - t0 > CAPTURE_TIMEOUT_PERC:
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
            if 0 < v < 2000:
                vals.append(v)
    if not vals:
        return None, 0
    return statistics.fmean(vals), len(vals)


def rekam_anchor(ser, point, anchor):
    """Rekam N_PERCOBAAN percobaan untuk satu (titik, anchor)."""
    print(f"\n  >>> {point} - Anchor A{anchor} <<<")
    print(f"      Nyalakan HANYA Anchor {anchor}. Tekan RST pada tag. Tunggu 'Distance:' muncul.")
    if MODE == "manual":
        input(f"      [Enter] untuk mulai merekam {N_PERCOBAAN} percobaan (mode manual): ")
    else:
        input(f"      [Enter] untuk mulai merekam {N_PERCOBAAN} percobaan (mode auto): ")

    percobaan_vals = []
    for k in range(1, N_PERCOBAAN + 1):
        if MODE == "manual":
            input(f"      Percobaan {k}/{N_PERCOBAAN}: tata ulang bila perlu, tekan [Enter] ")
        mean_k, n = rekam_satu_percobaan(ser, f"{point}/A{anchor}/perc{k}")
        if mean_k is None:
            print(f"      [!] Percobaan {k}: tidak ada sampel (timeout). Cek anchor & tag.")
            retry = input("          Ulangi percobaan ini? [Enter]=ya / s=lewati: ").strip().lower()
            if retry != "s":
                mean_k, n = rekam_satu_percobaan(ser, f"{point}/A{anchor}/perc{k}")
            if mean_k is None:
                print("          dilewati.")
                continue
        percobaan_vals.append(mean_k)
        bar = "." * (k % 10)
        print(f"      Percobaan {k:2d}/{N_PERCOBAAN}: {mean_k:7.2f} cm (n={n})  {bar}", end="\r")
    print()  # newline
    data[point][anchor] = percobaan_vals
    if percobaan_vals:
        m = statistics.fmean(percobaan_vals)
        sd = statistics.pstdev(percobaan_vals) if len(percobaan_vals) > 1 else 0.0
        print(f"      -> Rata-rata {len(percobaan_vals)} percobaan = {m:.2f} cm | SD antar-percobaan = {sd:.2f} cm")
    simpan()  # simpan tiap selesai satu anchor


def simpan():
    # CSV panjang: Titik, Anchor, Percobaan, jarak_cm
    with open(CSV_RAW, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Titik", "Anchor", "Percobaan", "jarak_cm"])
        for p in POINTS:
            for a in ANCHORS:
                for i, v in enumerate(data[p][a], start=1):
                    w.writerow([p, f"A{a}", i, f"{v:.2f}"])
    # Ringkasan per titik/anchor
    with open(CSV_RING, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Titik", "GT_x", "GT_y", "Anchor", "n_percobaan",
                    "rata2_cm", "SD_antar_percobaan_cm", "min_cm", "max_cm"])
        for p in POINTS:
            for a in ANCHORS:
                vs = data[p][a]
                if vs:
                    m = statistics.fmean(vs)
                    sd = statistics.pstdev(vs) if len(vs) > 1 else 0.0
                    w.writerow([p, GT[p][0], GT[p][1], f"A{a}", len(vs),
                                f"{m:.2f}", f"{sd:.2f}", f"{min(vs):.2f}", f"{max(vs):.2f}"])


def main():
    global POINTS
    print("=" * 74)
    print(" PEREKAM 30 PERCOBAAN — 10 titik uji, anchor menyilang A1(0,0)/A2(2,3)/A3(0,3)")
    print("=" * 74)
    print(f"Mode: {MODE.upper()} | {N_PERCOBAAN} percobaan × {SAMPEL_PER_PERCOBAAN} sampel per anchor per titik")
    print("Firmware: tag_ping_basic.ino (baca 'Distance:'). Satu anchor aktif/waktu.\n")

    sub = input(f"Titik yang diukur (Enter=semua {','.join(POINTS)}, atau mis. P1,P2,P3): ").strip()
    if sub:
        chosen = [x.strip().upper() for x in sub.split(",") if x.strip()]
        POINTS = [p for p in ["P1","P2","P3","P4","P5","P6","P7","P8","P9","P10"] if p in chosen] or POINTS

    port = pilih_port()
    ser = buka_serial(port)
    print(f"[OK] Terhubung ke {port} @ {BAUD}. Serial Monitor Arduino harus DITUTUP.")

    try:
        for p in POINTS:
            print("\n" + "=" * 60)
            print(f" TITIK {p}   (ground truth = {GT[p]} m)")
            print("=" * 60)
            print(f" Letakkan tag pada {p}, tinggi 70 cm, diam.")
            for a in ANCHORS:
                cmd = input(f"\n [{p}] siap ukur Anchor A{a}? [Enter]=ya / s=lewati / q=keluar: ").strip().lower()
                if cmd == "q":
                    raise KeyboardInterrupt
                if cmd == "s":
                    print("   dilewati.")
                    continue
                rekam_anchor(ser, p, a)
    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan pengguna.")
    finally:
        try: ser.close()
        except Exception: pass
        simpan()
        print("\n" + "=" * 60)
        print(" SELESAI")
        print("=" * 60)
        print(f"[OK] Data per percobaan  -> {CSV_RAW}")
        print(f"[OK] Ringkasan per titik -> {CSV_RING}")
        print("\nKirim kedua file CSV ini untuk dihitung posisi + MAE/RMSE/SD + visualisasi baru.")


if __name__ == "__main__":
    main()