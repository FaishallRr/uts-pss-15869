# Laporan Verifikasi Keamanan Modul 8

## Cakupan

Pengujian ini memeriksa autentikasi JWT dan otorisasi Enrollment, Lesson,
Assignment, serta Submission. Pengujian otomatis memakai database test Django
dan memverifikasi status HTTP serta perubahan data.

Jalankan pengujian dengan:

```powershell
docker compose exec app python manage.py test catalog.test_api catalog.test_security_modul8
```

Hasil terakhir: **lulus**. Skenario dalam tabel di bawah diverifikasi melalui
automated tests; pengujian manual Swagger dan screenshot belum dilakukan.

## Skenario terverifikasi

| ID | Skenario | Harapan | Hasil otomatis |
|---|---|---:|---|
| A01 | STUDENT mendaftar untuk dirinya sendiri | 201 | PASS |
| A02 | STUDENT mencoba mendaftarkan mahasiswa lain | 403 | PASS |
| A03 | Pendaftaran duplikat pada Course yang sama | 409 | PASS |
| B01 | Peserta membaca Lesson Course yang diikuti | 200 | PASS |
| B02 | Bukan peserta membaca Lesson | 403 | PASS |
| B03 | Dosen memindahkan Lesson ke Course dosen lain | 403 | PASS |
| C01 | Peserta membaca Assignment Course yang diikuti | 200 | PASS |
| C02 | Bukan peserta membaca Assignment | 403 | PASS |
| C03 | Assignment dengan Submission dipindahkan | 409 | PASS |
| D01 | STUDENT peserta mengirim Submission sendiri tanpa grade | 201 | PASS |
| D02 | STUDENT mengirim grade, termasuk nilai 0 | 403 | PASS |
| D03 | Dosen pengampu memberi grade yang valid | 200 | PASS |
| D04 | STUDENT merevisi Submission setelah dinilai | 403 | PASS |
| D05 | Dosen mencoba mengubah content Submission | 403 | PASS |

## Pemeriksaan tambahan

- Token tidak ada, rusak, atau kedaluwarsa ditolak dengan 401.
- Akses resource milik pengguna lain ditolak.
- Grade di luar 0–100 atau dengan lebih dari dua angka desimal ditolak.
- Hanya ADMIN yang dapat menghapus Submission.
- Daftar Lesson difilter berdasarkan akses sebelum limit diterapkan.

## Catatan untuk bukti manual

Untuk melengkapi bukti praktikum manual, ulangi skenario melalui
`http://localhost:8000/api/docs`, catat status aktual, dan lampirkan screenshot
tanpa password atau JWT. Hasil automated tests di atas bukan screenshot atau
bukti bahwa pengujian Swagger manual telah dilakukan.

Deadline Submission belum ditegakkan, belum ada constraint unik untuk pasangan
Assignment–mahasiswa, dan perlombaan revisi dengan grading belum diuji; hal
tersebut merupakan batasan yang dinyatakan dalam Modul 8.
