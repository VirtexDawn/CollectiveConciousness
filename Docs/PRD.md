# Product Requirements Document (PRD)

- **Produk:** CollectiveConciousness
- **Status:** Baseline produk berdasarkan implementasi repository saat ini
- **Versi dokumen:** 1.0
- **Bahasa:** Indonesia

Dokumen ini mencatat tujuan produk dan perilaku yang dapat ditelusuri ke implementasi saat ini. Ini bukan dokumen lore atau worldbuilding. Fitur yang belum terbukti ada di aplikasi ditandai sebagai belum ditetapkan, bukan diasumsikan sebagai komitmen produk.

Lihat [ERD](./ERD.md) untuk model data dan batas antara relasi SQL, referensi JSON, dan konten berbasis file.

## 1. Ringkasan produk

CollectiveConciousness adalah game desktop single-player bergenre tactical card RPG 2.5D. Pemain memilih kampanye dan stage, mengatur party serta senjata melalui save slot, lalu menjalani encounter berbasis giliran. Aplikasi juga menyediakan almanac unit, profil/save manager, pengaturan audio/grafis, serta renderer 2.5D dengan jalur GPU dan fallback software.

Konten gameplay dan aset diambil dari file JSON dan direktori aset. SQLite menyimpan katalog permainan, pengaturan, metadata aset, dan data save. Pertarungan berlangsung dalam state runtime; tidak ditemukan penyimpanan sesi pertarungan yang dapat dilanjutkan.

## 2. Masalah dan nilai yang diberikan

Pemain membutuhkan satu aplikasi lokal untuk:

- Menjelajahi kampanye dan memilih stage.
- Menentukan komposisi party dan senjata sebelum pertarungan.
- Memainkan pertarungan taktis yang menggabungkan pemilihan kemampuan, penargetan, ekonomi energi, dan puzzle aksi.
- Menyimpan progres dan pengaturan secara lokal.
- Melihat katalog unit, profil, dan ringkasan progres yang terkait dengan save aktif.

## 3. Sasaran dan indikator penerimaan

### Sasaran produk

1. Alur dari menu utama ke pemilihan stage, loadout, gameplay, lalu kembali ke menu berjalan tanpa kehilangan data save.
2. Setiap save slot mengisolasi party, senjata, progres, mata uang, dan statistiknya.
3. Pertarungan menghormati aturan target, biaya kemampuan, efek kemampuan, giliran, dan hasil puzzle.
4. Pengaturan utama dapat disimpan dan digunakan oleh sistem audio, tampilan, atau renderer terkait.
5. Katalog konten dapat dimuat dari seeder dan aset tanpa menduplikasi konten yang sudah tersimpan.

### Kriteria penerimaan level produk

- Pemain dapat membuka kampanye dan stage yang tersedia dari file konten.
- Pemain dapat mengelola save slot (buat, pilih, ganti nama, hapus sesuai batas dan aturan minimum), dan data setiap slot tetap terpisah.
- Party aktif berisi 1–6 Hero yang dikenal katalog; satu Hero tidak terduplikasi dalam party.
- Setiap Hero dapat memakai hingga 3 senjata; senjata yang sama tidak dapat dimiliki oleh lebih dari satu karakter dalam satu save.
- Pertarungan dapat menyelesaikan fase pemain dan musuh, aksi ofensif maupun support, serta menampilkan umpan balik.
- Pengaturan yang tersedia tetap tersimpan setelah aplikasi dijalankan ulang.
- Jika perangkat tidak menggunakan jalur GPU yang didukung, game tetap memiliki jalur renderer software.

Kriteria tersebut menggambarkan kontrak perilaku yang diharapkan dari implementasi; cakupan otomatisasi test saat ini belum membuktikan setiap kriteria.

## 4. Pengguna dan konteks penggunaan

### Pengguna utama

- **Pemain:** menggunakan menu, save slot, loadout, almanac, pengaturan, dan gameplay.
- **Pengelola konten/developer:** menambah atau memperbarui katalog unit, senjata, trait, peta, kampanye, audio, dan aset melalui file seeder/konten.

Tidak ditemukan sistem akun, autentikasi, multiplayer, layanan backend, atau peran pengguna berbasis izin. Asumsi baseline adalah satu pemain pada instalasi lokal; cloud sync dan penggunaan lintas perangkat belum ditetapkan.

## 5. Ruang lingkup

### Termasuk dalam baseline

- Aplikasi game desktop menggunakan Python, Pygame CE, dan komponen rendering ModernGL/software.
- Menu utama dengan tab Campaigns, Inventory, Almanac, Profile, dan Settings.
- Daftar kampanye dan stage berbasis berkas JSON; stage dapat merujuk ke schema, thumbnail, dan peta TMX.
- Save lokal sampai 10 slot, termasuk pemilihan slot aktif, pembuatan, penggantian nama, dan penghapusan selama bukan satu-satunya slot.
- Party Hero per slot (minimum 1, maksimum 6), loadout senjata per karakter (maksimum 3), dan aturan kepemilikan senjata eksklusif dalam slot.
- Almanac untuk melihat daftar dan detail unit.
- Pertarungan turn-based: pemilihan kemampuan dan target, energi/biaya, antrean aksi, AI musuh, efek status, damage/heal/guard, log/umpan balik, serta action puzzle.
- Pengaturan audio, visualizer musik, trainer mode, kualitas shader, dan fullscreen sesuai opsi yang tersedia.
- Katalog database untuk Units, Weapons, Traits, Player, Settings, Music, SFX, Portraits, Maps, dan SeederLog.

### Tidak termasuk atau belum ditetapkan

- Lore, narasi, karakterisasi cerita, atau worldbuilding.
- Akun, backend, multiplayer, cloud save, telemetri, dan layanan live operations.
- Monetisasi, toko, pembelian, dan ekonomi online.
- Sistem riset berbasis pohon/proses unlock; menu bernama Almanac/Research saat ini berfungsi sebagai katalog dan inspector unit.
- Sistem armor yang dapat dikelola pengguna: template save memiliki `Progression.Armor`, tetapi alur fungsionalnya belum terverifikasi.
- Progression/unlock stage yang lengkap: save memuat `Progression.Campaign`, tetapi aturan penyelesaian stage dan pembukaan konten belum terverifikasi sebagai alur end-to-end.
- Save/resume state pertarungan, konfigurasi controller, remapping key, dan target platform/release resmi.

## 6. Alur pengguna utama

### A. Memulai atau memilih profil

1. Aplikasi menginisialisasi database dan seeder, memastikan setidaknya satu save slot tersedia, lalu membuka menu.
2. Pemain membuka Profile untuk melihat slot yang tersedia dan slot aktif.
3. Pemain dapat membuat slot baru, memilih slot, mengganti namanya, atau menghapus slot lain bila masih ada slot tersisa.
4. Perubahan data save disiarkan ke halaman yang berlangganan agar ringkasan UI mengikuti slot aktif.

### B. Menyiapkan dan memainkan encounter

1. Pemain memilih Campaign dan stage dari lobby.
2. Pemain membuka Inventory/Loadout dan memilih 1–6 Hero untuk party pada save aktif.
3. Pemain mengatur senjata karakter; tiap karakter dibatasi 3 senjata dan senjata tidak boleh dipakai bersama karakter lain dalam save tersebut.
4. Pemain memulai stage. Dunia, unit, formasi, map, dan kemampuan dirakit dari katalog serta data stage.
5. Pada fase pemain, pemain memilih kemampuan dan target yang valid, lalu mengonfirmasi aksi sesuai energi serta batas giliran.
6. Puzzle aksi yang relevan menghasilkan grade yang memengaruhi hasil kemampuan. Fase musuh dan efek status diproses oleh sistem pertarungan.
7. HUD menampilkan fase, status unit, dan umpan balik; hasil pertarungan kembali ke menu. Persistensi reward/hasil stage tidak dijabarkan sebagai kontrak end-to-end dalam baseline ini.

### C. Meninjau konten dan pengaturan

- Almanac menampilkan grid unit dan dossier/detail unit.
- Settings menyediakan pengaturan audio dan opsi visual/game sesuai implementasi.
- Katalog musik, SFX, portrait, unit, trait, senjata, serta map dimuat atau disinkronkan dari file/asset ke database.

## 7. Persyaratan fungsional

| ID | Area | Persyaratan |
|---|---|---|
| FR-01 | Aplikasi | Aplikasi menyediakan navigasi utama untuk Campaigns, Inventory, Almanac, Profile, dan Settings. |
| FR-02 | Kampanye | Lobby membaca metadata kampanye/stage dari file JSON, mengurutkan berdasarkan ID, dan menampilkan stage beserta kesulitan serta thumbnail/map bila tersedia. |
| FR-03 | Save slot | Sistem mendukung maksimum 10 slot, mempertahankan setidaknya satu slot, mendukung pembuatan/pemilihan/penggantian nama/penghapusan, dan menyimpan indeks slot aktif. |
| FR-04 | Isolasi progres | Party, senjata, mata uang, progres, dan statistik dibaca/ditulis dalam konteks save slot yang dipilih. |
| FR-05 | Party | Sistem hanya menerima Hero yang terdaftar, menghapus duplikat, mewajibkan setidaknya satu Hero, dan membatasi party hingga enam Hero. |
| FR-06 | Senjata | Sistem memvalidasi senjata terhadap katalog, membatasi hingga tiga senjata per unit, dan menegakkan kepemilikan senjata eksklusif di dalam save. |
| FR-07 | Almanac | Pemain dapat melihat daftar unit dan informasi detail yang tersedia dari katalog; perubahan save dapat menyegarkan tampilan terkait. |
| FR-08 | Combat | Sistem mendukung fase pemain/musuh, kemampuan berbiaya energi, validasi target, urutan aksi, dan resolusi efek kemampuan. |
| FR-09 | Efek combat | Sistem dapat memberikan damage, healing, guard, status DOT/HOT/stun, serta menampilkan log/umpan balik combat. |
| FR-10 | Action puzzle | Puzzle yang dirujuk kemampuan menghasilkan grade/hasil; grade memengaruhi damage dan penetrasi menurut aturan runtime. |
| FR-11 | Stage/world | Sistem membangun arena, aktor, objek, trigger, dan map dari data world/map yang tersedia, termasuk dukungan patch map. |
| FR-12 | Settings | Sistem menyimpan dan membaca nilai audio, visualizer, trainer mode, kualitas shader, dan fullscreen yang tersedia. |
| FR-13 | Asset/katalog | Seeder memperbarui domain konten ketika input berubah; metadata portrait/audio/map tersedia untuk pembacaan aplikasi. |
| FR-14 | Rendering | Aplikasi menyediakan renderer GPU dan software fallback untuk menjaga jalur render alternatif. |

### Aturan validasi yang diketahui

- Maksimum save slot: **10**.
- Party aktif: **1–6 Hero**; bila data party tidak valid, pembacaan dapat menormalkan party/fallback ke Hero yang tersedia.
- Maksimum senjata terpasang per karakter: **3**.
- Senjata tidak dapat digunakan oleh dua karakter yang berbeda pada save yang sama; saat memuat data lama yang bentrok, pemilik pertama berdasarkan urutan katalog tetap memegangnya.
- Mata uang yang dikenal: `Cash`, `Diamond`, `Blueprint`; nilai yang diubah melalui API save dibatasi agar tidak negatif.
- Efek status combat yang didukung mencakup `dot`, `hot`, dan `stun`; efek harus berdurasi positif.

## 8. Persyaratan non-fungsional

### Data dan keandalan

- Database lokal menggunakan SQLite dengan foreign key pragma aktif, WAL, dan skema dikelola oleh Peewee.
- Operasi JSON manager menggunakan cache berbasis perubahan file serta penulisan atomik (`tmp` lalu replace) untuk mengurangi risiko file parsial.
- Inisialisasi database/seeder harus menjaga konten serta progres pemain yang sudah ada saat memperbarui data katalog.
- Cache runtime perlu diinvalisasi setelah perubahan save agar halaman dan loadout tidak menampilkan state lama.
- Backup, restore, migrasi lintas versi save, dan penanganan korupsi database belum ditentukan sebagai kebutuhan produk formal.

### Performa dan kompatibilitas

- Render loop menyediakan target FPS dan opsi VSync dari argumen CLI; batas/default platform release belum ditetapkan.
- Kualitas grafis memiliki preset Auto/Low/Medium/High dan software fallback.
- Ukuran minimum window, spesifikasi hardware minimum, target FPS wajib, serta matriks OS yang didukung belum ditetapkan.

### Aksesibilitas dan keamanan pengguna

- Aplikasi menampilkan peringatan fotosensitivitas sebelum urutan intro.
- Persyaratan aksesibilitas lain (remapping input, ukuran teks, kontras, subtitle) belum ditetapkan.
- Karena game berjalan lokal tanpa akun/server dalam cakupan yang terlihat, autentikasi dan perlindungan data jaringan bukan bagian baseline ini.

## 9. Data dan batas persistensi

- Katalog konten berada di tabel SQLite dan berasal dari file seeder/indeks aset.
- Save slot berada sebagai satu JSON object pada row `Player` dengan `sub_domain = SaveSlot`; struktur JSON-nya mencakup identitas slot, progres, mata uang, dan statistik.
- Indeks save aktif berada di `Settings` pada pasangan `System / active_save_slot`.
- Pengaturan aplikasi lainnya disimpan sebagai pasangan domain/key pada `Settings`.
- Metadata kampanye berasal dari direktori konten Campaign; data map umum disimpan pada tabel `Maps`, sedangkan state combat dan actor runtime berada di memori.
- Hubungan katalog dan progres (misalnya unit-ke-senjata, party-ke-unit, portrait-ke-unit) saat ini adalah referensi logis, bukan foreign key SQL.

Detail kolom dan relasi ada di [ERD](./ERD.md).

## 10. Skenario uji penerimaan prioritas

1. **Save isolation:** buat dua slot, ubah party/mata uang pada slot pertama, pindah ke slot kedua, dan pastikan nilainya tidak tercampur.
2. **Party bounds:** tolak party kosong dan party berisi lebih dari enam Hero; pastikan duplikat dan identifier yang tidak dikenal tidak tersimpan.
3. **Weapon ownership:** batasi tiga senjata per unit dan pastikan satu AbilityID tidak dapat dilengkapi pada dua unit dalam slot yang sama.
4. **Slot lifecycle:** pastikan slot kesebelas tidak dibuat, satu-satunya slot tidak dapat dihapus, dan slot aktif tersimpan setelah restart.
5. **Combat rules:** uji target valid/invalid, energi, efek damage/heal/guard/status, giliran, puzzle grade, dan AI musuh.
6. **Settings persistence:** ubah nilai audio/visual, restart, dan pastikan nilai diterapkan kembali.
7. **Content seeding:** jalankan setup berulang dan pastikan data katalog tidak menjadi duplikat atau menghapus save pengguna.
8. **Renderer fallback:** verifikasi render software saat konteks GPU tidak tersedia atau tidak dipilih.

## 11. Risiko, batasan, dan keputusan terbuka

- Data save disimpan dalam JSON pada satu kolom; validasi schema dan migrasi format perlu diperjelas seiring penambahan fitur.
- Referensi konten tidak memakai foreign key SQL, sehingga penghapusan/rename ID konten dapat meninggalkan referensi save yang tidak valid.
- Jalur seeding dan campaign memakai file sebagai sumber utama, sementara beberapa katalog dipindahkan ke SQLite; aturan prioritas dan error recovery lintas sumber perlu ditetapkan.
- Semantik penyelesaian stage, reward, unlock campaign, dan update statistik pasca-pertarungan belum dipastikan sebagai alur end-to-end.
- Sinkronisasi save cadangan dan pemulihan setelah kegagalan belum menjadi fitur yang terdokumentasi.

Keputusan produk yang masih diperlukan sebelum menyatakan spesifikasi final: platform resmi, target performa/hardware, aturan progres campaign/reward, semantik armor, kebijakan backup/migrasi save, kebutuhan aksesibilitas, serta apakah dukungan cloud atau multiplayer direncanakan.

## 12. Referensi implementasi

- Struktur menu: `Factories/Menu/MenuConfig.py`, `Factories/PageManager.py`
- Save slot dan model data: `Database/Models.py`, `Database/SaveSlots.py`, `Database/Seeder/Player/SaveTemplate.json`
- Party/loadout: `Database/LoadoutEngine.py`, `Factories/Loadout/`
- Kampanye: `Campaign/Reader.py`, direktori `Campaign/`
- Combat/puzzle: `GameFactories/GameMechanic/`, `GameFactories/ActionPuzzle/`
- Database dan konten: `Database/Seeder.py`, `Database/StorageIO.py`, `Database/MapSeeder.py`
