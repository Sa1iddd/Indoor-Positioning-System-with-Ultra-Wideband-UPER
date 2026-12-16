"""
================================================================================
ips_receiver.py  —  Penerima UDP + Kalibrasi + Posisi (sisi komputer)
================================================================================
Sesuai dokumen Bab III (3.4.4): tag mengirim jarak ke komputer via WiFi/UDP,
komputer menerapkan kalibrasi, menghitung posisi (bilateration & trilateration),
lalu menyimpan ke CSV untuk evaluasi (MAE/RMSE/SD) pada Bab IV.

Paket UDP dari tag (JSON; R = jarak MENTAH dalam cm):
  {"links":[{"A":1,"R":196.3},{"A":2,"R":...},{"A":3,"R":...}]}

Jalankan:  python ips_receiver.py
Hentikan:  Ctrl+C  (hasil tersimpan di hasil_positioning.csv)
================================================================================
"""
import socket, json, csv, math
from datetime import datetime
import numpy as np

# --- Jaringan ---
UDP_IP, UDP_PORT = "0.0.0.0", 8888      # PORT harus sama dengan PC_PORT di tag

# --- Koordinat anchor (meter) — Subbab 3.5.1 ---
ANCHORS = {1: (0.0, 0.0), 2: (2.0, 0.0), 3: (2.0, 3.0)}
ROOM_X, ROOM_Y = (0.0, 2.0), (0.0, 3.0)

# --- Kalibrasi linear FINAL per anchor (cm):  jarak_benar = (ukur - a) / b ---
CALIB = {1: (1.1597, -12.83), 2: (1.1873, -2.21), 3: (1.2777, -8.13)}

CSV_PATH = "hasil_positioning.csv"

# ------------------------------------------------------------------------------
def calibrate(anchor_id, d_raw_cm):
    """Koreksi kalibrasi linear -> jarak benar dalam METER."""
    b, a = CALIB[anchor_id]
    return ((d_raw_cm - a) / b) / 100.0


def in_room(x, y):
    return ROOM_X[0] <= x <= ROOM_X[1] and ROOM_Y[0] <= y <= ROOM_Y[1]


def bilateration(p1, d1, p2, d2):
    x1, y1 = p1; x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    D = math.hypot(dx, dy)
    if D == 0:
        return None
    a = (d1**2 - d2**2 + D**2) / (2 * D)
    h_sq = d1**2 - a**2
    xm, ym = x1 + a*dx/D, y1 + a*dy/D
    if h_sq < 0:
        return (xm, ym)
    h = math.sqrt(h_sq)
    s1 = (xm + h*(-dy)/D, ym + h*dx/D)
    s2 = (xm - h*(-dy)/D, ym - h*dx/D)
    a_in, b_in = in_room(*s1), in_room(*s2)
    if a_in and not b_in: return s1
    if b_in and not a_in: return s2
    return s1 if s1[1] >= s2[1] else s2


def trilateration(anchors_xy, dists):
    x1, y1 = anchors_xy[0]; d1 = dists[0]
    A, b = [], []
    for (xi, yi), di in zip(anchors_xy[1:], dists[1:]):
        A.append([2*(xi - x1), 2*(yi - y1)])
        b.append(d1**2 - di**2 - x1**2 + xi**2 - y1**2 + yi**2)
    try:
        sol, *_ = np.linalg.lstsq(np.array(A, float), np.array(b, float), rcond=None)
        return (float(sol[0]), float(sol[1]))
    except np.linalg.LinAlgError:
        return None

# ------------------------------------------------------------------------------
def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP, UDP_PORT))
    print(f"[INFO] Mendengarkan UDP di {UDP_IP}:{UDP_PORT} ... (Ctrl+C untuk berhenti)")

    f = open(CSV_PATH, "w", newline="")
    w = csv.writer(f)
    w.writerow(["timestamp", "d1_m", "d2_m", "d3_m",
                "x_bilat", "y_bilat", "x_tri", "y_tri"])
    latest = {}
    try:
        while True:
            data, _ = sock.recvfrom(1024)
            try:
                msg = json.loads(data.decode("utf-8").strip())
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            for link in msg.get("links", []):
                aid = int(link["A"])
                latest[aid] = calibrate(aid, float(link["R"]))   # R = cm mentah
            if 1 not in latest or 2 not in latest:
                continue
            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            bil = bilateration(ANCHORS[1], latest[1], ANCHORS[2], latest[2])
            tri = (trilateration([ANCHORS[1], ANCHORS[2], ANCHORS[3]],
                                 [latest[1], latest[2], latest[3]]) if 3 in latest else None)
            d1 = round(latest.get(1, float('nan')), 3)
            d2 = round(latest.get(2, float('nan')), 3)
            d3 = round(latest.get(3, float('nan')), 3)
            bx = round(bil[0], 3) if bil else ""; by = round(bil[1], 3) if bil else ""
            tx = round(tri[0], 3) if tri else ""; ty = round(tri[1], 3) if tri else ""
            print(f"[{ts}] d=({d1},{d2},{d3})m | BILAT=({bx},{by}) | TRILAT=({tx},{ty})")
            w.writerow([ts, d1, d2, d3, bx, by, tx, ty]); f.flush()
    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan. Hasil tersimpan di", CSV_PATH)
    finally:
        f.close(); sock.close()


if __name__ == "__main__":
    main()