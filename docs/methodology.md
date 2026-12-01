# Metode eksperimen

Dataset sensor sama pada ketiga backend (seed 241). Endpoint workload memakai PBKDF2 SHA-256 dengan 12.000/40.000/120.000 iterasi untuk light/medium/heavy. Uniform memakai medium; variable memakai 50% light, 30% medium, 20% heavy. Masing-masing backend memakai 2 worker.

Kapasitas homogeneous: 1/1/1 CPU; heterogeneous: 0,5/1/1,5 CPU. Cores yang terlihat tetap 2/2/2. RR dan LC memakai bobot sama, WRR heterogeneous 1/2/3. Upstream timeout, retry, dan keepalive sama di semua konfigurasi.

Pilot homogen RR uniform 10 detik dari Kali: 200 rps ditawarkan menghasilkan 2001 request, P95 13,21 ms, error 0, dropped 0; 400 rps menghasilkan 3727 request, P95 522,13 ms, dropped 274. Pilot homogen RR variable 225 rps selama 15 detik menghasilkan 3376 request, P95 29,52 ms, error 0, dropped 0. Pilot heterogeneous variable 144 rps selama 12 detik: WRR 143,8 rps/P95 28,7 ms, RR 143,6 rps/P95 30,9 ms, LC 143,8 rps/P95 30,5 ms; semuanya tanpa error atau dropped iterations. Karena itu baseline bersama sementara 160 rps; tingkat 20/50/90%-nya 32/80/144 rps.

Kalibrasi langsung CT 101 pada kuota 0,5 CPU menunjukkan throughput yang lebih rendah dari rasio kuota sederhana: pada 20 rps P95 30,4 ms tanpa dropped, pada 30 rps tercapai 25,5 rps dengan 20 dropped. CT 102 pada 90 rps dan CT 103 pada 135 rps stabil. Ini menunjukkan 1:2:3 adalah rasio kuota yang diwajibkan konfigurasi, belum merupakan rasio throughput empiris yang tepat. Hasil utama perlu memeriksa throttling dan CPU setiap CT, bukan hanya jumlah request.

Skrip eksperimen mengacak 360 kombinasi dengan seed 241, memakai 10 pengulangan, warm-up 15 s, pengukuran 45 s, dan cooldown 15 s. k6 menyimpan throughput, latensi rata-rata/P50/P95/P99, error dan dropped iterations. Prometheus menyimpan seri CPU, throttling, memori, jaringan dan host per run. `scripts/analyze.py` menghitung mean, median, simpangan baku dan interval keyakinan 95% dari run yang benar-benar selesai. Kesimpulan algoritma terbaik menunggu matriks lengkap.
