# CollectiveConsciousness

![Status](https://img.shields.io/badge/status-pre--alpha-orange?style=flat-square)
![Stage](https://img.shields.io/badge/build-Test-blue?style=flat-square)

> [!WARNING]
> **Build Pra-Alfa:** Proyek ini masih dalam tahap awal pengembangan aktif. Mekanika, antarmuka, dan struktur penyimpanan masih bersifat eksperimental dan dapat berubah sewaktu-waktu.

---

## Loadout dan Party Tempur

Gunakan tab **PARTY** di menu Loadout untuk memilih Hero dari database yang akan bertarung.

* **Ukuran Party:** Setiap slot penyimpanan menyimpan party-nya sendiri. Party harus berisi setidaknya **1 Hero** dan dapat menampung hingga **6 Hero**.
* **Pengaturan Party Tempur:** Pertarungan menggunakan pilihan party buatanmu, bukan skuad pemain bawaan dari encounter.
* **Eksklusivitas Senjata:** Setiap senjata hanya dapat digunakan oleh satu karakter. Jika data penyimpanan lama menetapkan senjata yang sama kepada beberapa karakter, karakter pertama berdasarkan urutan di database akan tetap memilikinya. Duplikat berikutnya akan dilepas saat Loadout membaca data penyimpanan.

## Roadmap

CollectiveConsciousness masih terus dikembangkan. Beberapa hal yang ingin dieksplorasi berikutnya:

- **Spritesheet karakter:** Mengganti portrait statis dengan spritesheet agar karakter dapat tampil dengan animasi dan pose yang lebih hidup selama permainan.
- **SFX senjata:** Menambahkan efek suara yang khas untuk tiap senjata agar aksi dan perbedaan role terasa lebih jelas.
- **Dialog dan cerita:** Mengembangkan dialog karakter serta cerita campaign untuk memberi konteks pada misi dan membuat dunia game terasa lebih utuh.

Roadmap ini merupakan gambaran arah pengembangan, bukan jadwal atau janji rilis. Urutan dan cakupannya dapat berubah seiring perkembangan proyek.

## Fork dan Kontribusi

Ingin mencoba ide sendiri, menyesuaikan game, atau melanjutkan pengembangannya? Silakan fork repositori ini—fork sangat disambut dan merupakan cara yang disarankan untuk membuat perubahan sendiri. Kamu bebas mengeksplorasi proyek ini di fork-mu. Jika ingin membagikan perubahan kembali, pull request dan masukan juga terbuka.

Sebelum mendistribusikan atau menggunakan ulang proyek maupun asetnya, periksa lisensi dan ketentuan yang berlaku.

## Persiapan

### Persyaratan

- **Python 3.13 atau lebih baru** — sesuai dengan persyaratan `requires-python` di `pyproject.toml`.
- **uv** — untuk membuat environment dan memasang dependensi dari `uv.lock`.
- **Terminal dan koneksi internet** untuk memasang dependensi pertama kali.
- **Komputer desktop dengan dukungan grafis dan audio** untuk menjalankan game.

Dependensi Python aplikasi (termasuk Pygame CE, Pygame GUI, ModernGL, NumPy, OpenCV, dan SoundDevice) dikelola oleh `uv`; kamu tidak perlu memasangnya satu per satu.

### Instalasi uv

Di Windows, instal uv melalui salah satu cara berikut:

```powershell
winget install --id astral-sh.uv -e
```

Atau gunakan installer resmi uv di PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Setelah instalasi, buka terminal baru dan pastikan `uv` tersedia:

```powershell
uv --version
```

### Menyiapkan Proyek

Clone repositori, lalu jalankan perintah berikut dari folder proyek:

```powershell
uv sync --locked
```

Perintah ini membuat virtual environment di `.venv` (jika belum ada) dan memasang versi dependensi yang tercatat di `uv.lock`. Karena itu, membuat atau mengaktifkan virtual environment secara manual **tidak wajib**; perintah `uv run` berikutnya akan menggunakan environment proyek tersebut.

Jika ingin mengaktifkannya secara manual di PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Untuk menonaktifkan environment:

```powershell
deactivate
```

### Menjalankan aplikasi

Jalankan dari folder proyek:

```powershell
uv run python src/main.py
```

Di Windows, kamu juga dapat menjalankan `run.bat` melalui File Explorer atau terminal.

Untuk memeriksa integritas database tanpa membuka game:

```powershell
uv run python src/main.py --test-db
```

### Pemecahan Masalah

- Pastikan perintah `python --version` menunjukkan Python 3.13 atau lebih baru dan `uv --version` berhasil dijalankan.
- Jika baru menginstal uv, buka terminal baru agar perubahan pada `PATH` dapat diterapkan.
- Jika dependensi belum terpasang atau environment perlu disinkronkan ulang, jalankan `uv sync --locked` dari folder proyek.
- Jangan menghapus atau mengubah `uv.lock` saat menyiapkan proyek; file tersebut menjaga agar versi dependensi tetap konsisten.
