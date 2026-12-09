# Entity Relationship Diagram (ERD)

- **Produk:** CollectiveConciousness
- **Status:** Skema aktual yang teramati pada source code
- **Versi dokumen:** 1.0

Dokumen ini membedakan struktur relasional SQLite dari struktur JSON dan konten berbasis file. Garis relasi konseptual di bagian kedua **bukan foreign key SQL**. Tidak ditemukan `ForeignKeyField` pada model aplikasi.

## 1. Cakupan dan sumber kebenaran

- Model SQLite didefinisikan di `src/collectiveconciousness/Database/Models.py` melalui Peewee.
- SQLite menggunakan satu koneksi database lokal yang dikonfigurasi di `Database/Config.py`.
- Kolom `attributes`, `files`, dan `value` yang berisi JSON tetap merupakan kolom `TEXT`, bukan kolom JSON bertipe khusus.
- Primary key `id` pada setiap model adalah auto field bawaan Peewee.
- Tidak ada foreign key SQL eksplisit antartabel. Beberapa keunikan dan index dijelaskan pada tabel di bawah.
- Kampanye adalah kumpulan file JSON/thumbnail/TMX; kampanye tidak didefinisikan sebagai tabel model SQL.
- State combat adalah object runtime dan tidak memiliki tabel persistensi.

## 2. ERD tabel SQLite

```mermaid
erDiagram
    UNITS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name UK
        INTEGER unit_id "nullable; indexed"
        TEXT attributes "JSON object"
    }

    WEAPONS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name
        INTEGER ability_id "nullable; indexed"
        TEXT attributes "JSON object"
    }

    TRAITS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name UK
        INTEGER trait_id "nullable; indexed"
        TEXT description
        TEXT attributes "JSON object"
    }

    PLAYER {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR name
        TEXT attributes "JSON object"
    }

    SETTINGS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key
        TEXT value "nullable; often JSON-encoded"
    }

    MUSIC {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name UK
        VARCHAR title
        VARCHAR source
        VARCHAR url
        TEXT attributes "JSON object"
    }

    SFX {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name UK
        VARCHAR url
        TEXT attributes "JSON object"
    }

    PORTRAITS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name UK
        VARCHAR name UK
        VARCHAR unit_name
        INTEGER unit_id "nullable; indexed"
        VARCHAR folder_path
        VARCHAR primary_file
        TEXT files "JSON array"
        VARCHAR dir_signature
        TEXT attributes "JSON object"
    }

    MAPS {
        INTEGER id PK
        VARCHAR sub_domain
        VARCHAR key_name
        VARCHAR name UK
        INTEGER map_id "nullable; indexed"
        TEXT attributes "JSON object"
    }

    SEEDER_LOG {
        INTEGER id PK
        VARCHAR domain_name UK
        VARCHAR content_hash
    }
```

Diagram sengaja tidak menampilkan garis antartabel: skema aktual tidak mendefinisikan relasi foreign key. Tanda `UK` di diagram menunjukkan keunikan kolom tunggal; unique composite index dijabarkan di tabel berikut.

## 3. Definisi entitas SQL

Semua entitas memiliki `id INTEGER PRIMARY KEY` yang dibuat otomatis oleh Peewee.

| Entitas | Kolom selain `id` | Index/constraint penting | Kegunaan |
|---|---|---|---|
| `Units` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `unit_id INTEGER NULL`; `attributes TEXT DEFAULT '{}'` | `name` unique dan indexed; `sub_domain`, `key_name`, `unit_id` indexed | Katalog Hero/unit lain; atribut tambahan dan statistik disimpan sebagai JSON. |
| `Weapons` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `ability_id INTEGER NULL`; `attributes TEXT DEFAULT '{}'` | Unique composite (`sub_domain`, `name`); kolom `sub_domain`, `key_name`, `name`, `ability_id` indexed | Katalog senjata/ability; data ability disimpan di `attributes`. |
| `Traits` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `trait_id INTEGER NULL`; `description TEXT DEFAULT ''`; `attributes TEXT DEFAULT '{}'` | `name` unique dan indexed; `sub_domain`, `key_name`, `trait_id` indexed | Katalog trait dan atributnya. |
| `Player` | `sub_domain VARCHAR(255)`; `name VARCHAR(255)`; `attributes TEXT DEFAULT '{}'` | Unique composite (`sub_domain`, `name`); kedua kolom indexed | Penyimpanan generik data pemain. Save slot disimpan sebagai row dengan `sub_domain = SaveSlot`. |
| `Settings` | `sub_domain VARCHAR(255)`; `key VARCHAR(255)`; `value TEXT NULL` | Unique composite (`sub_domain`, `key`); kedua kolom indexed | Pengaturan aplikasi dan indeks slot aktif. Nilai dapat berupa JSON-encoded scalar/object. |
| `Music` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `title VARCHAR(255) DEFAULT ''`; `source VARCHAR(255) DEFAULT ''`; `url VARCHAR(255) DEFAULT ''`; `attributes TEXT DEFAULT '{}'` | `name` unique/indexed; `sub_domain`, `key_name`, `title` indexed | Metadata katalog musik dan referensi sumber audio. |
| `SFX` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `url VARCHAR(255) DEFAULT ''`; `attributes TEXT DEFAULT '{}'` | `name` unique/indexed; `sub_domain`, `key_name` indexed | Metadata katalog sound effect dan referensi file. |
| `Portraits` | `sub_domain VARCHAR(255) DEFAULT Portrait`; `key_name VARCHAR(255)`; `name VARCHAR(255)`; `unit_name VARCHAR(255) DEFAULT ''`; `unit_id INTEGER NULL`; `folder_path VARCHAR(255) DEFAULT ''`; `primary_file VARCHAR(255) DEFAULT ''`; `files TEXT DEFAULT '[]'`; `dir_signature VARCHAR(255) DEFAULT ''`; `attributes TEXT DEFAULT '{}'` | `key_name` dan `name` unique/indexed; `sub_domain`, `unit_name`, `unit_id` indexed | Indeks file portrait dan pemetaan opsional ke unit. |
| `Maps` | `sub_domain VARCHAR(255)`; `key_name VARCHAR(255) DEFAULT ''`; `name VARCHAR(255)`; `map_id INTEGER NULL`; `attributes TEXT DEFAULT '{}'` | `name` unique/indexed; `sub_domain`, `key_name`, `map_id` indexed | Data map yang di-seed dari direktori map ke JSON `attributes`. |
| `SeederLog` | `domain_name VARCHAR(255)`; `content_hash VARCHAR(255) DEFAULT ''` | `domain_name` unique | Menyimpan hash input untuk sinkronisasi seeder dan signature skema. |

> Index kolom dibuat oleh model Peewee; proses migrasi juga membuat unique composite index untuk `Settings(sub_domain, key)`, `Player(sub_domain, name)`, dan `Weapons(sub_domain, name)`.

## 4. Bentuk data JSON yang dipersistenkan

### 4.1 Save slot pada `Player`

Row save slot memakai:

- `Player.sub_domain = "SaveSlot"`
- `Player.name = "SaveSlot_<n>"`, dengan `<n>` dalam rentang 1–10
- `Player.attributes = JSON object` berikut (template awal):

```json
{
  "Name": "Save Slot <n>",
  "DateOfCreation": "DD/MM/YYYY",
  "Progression": {
    "Weapons": {},
    "Party": [],
    "Armor": [],
    "Almanac": [],
    "Campaign": [0]
  },
  "Currencies": {
    "Cash": 0,
    "Diamond": 0,
    "Blueprint": 0
  },
  "Statistics": {
    "TotalKill": 0,
    "TotalDeath": 0,
    "TotalDefeat": 0,
    "TotalWin": 0
  }
}
```

Makna dan bentuk nilai yang diketahui:

| Path JSON | Bentuk | Fungsi / catatan |
|---|---|---|
| `Name` | string | Nama tampilan slot, dapat diganti nama. |
| `DateOfCreation` | string tanggal | Tanggal pembuatan untuk tampilan profil. |
| `Progression.Party` | array string key unit | Party Hero per save; dibatasi menjadi 1–6 Hero pada API loadout. |
| `Progression.Weapons` | object `{unit_key: [ability_id, ...]}` | Senjata terpasang per unit; maksimum 3 per unit dan ownership unik di dalam slot. |
| `Progression.Armor` | array | Ada di template; alur penggunaan belum terkonfirmasi. |
| `Progression.Almanac` | array ID unit | ID unit yang dicatat dalam almanac. |
| `Progression.Campaign` | array ID | Daftar ID progres campaign yang tersedia di template; aturan perubahan/arti penyelesaian belum terkonfirmasi. |
| `Currencies` | object integer | `Cash`, `Diamond`, dan `Blueprint`; operasi API membatasi nilai agar tidak negatif. |
| `Statistics` | object integer | Counter `TotalKill`, `TotalDeath`, `TotalDefeat`, dan `TotalWin`; mekanisme update pasca-pertarungan belum diverifikasi. |

Properti internal cache seperti `_slot_index` dan `_slot_key` bukan bagian payload JSON yang dipersistenkan.

### 4.2 Pengaturan pada `Settings`

Kunci settings unik secara pasangan `(sub_domain, key)`. Contoh yang digunakan:

| `sub_domain` | `key` | Nilai / tujuan |
|---|---|---|
| `System` | `active_save_slot` | Nomor save slot aktif; nilai diserialisasi sebagai JSON. |
| `Sound` | `Music` | Volume musik. |
| `Sound` | `SFX` | Volume SFX. |
| `Sound` | `Visualizer` | Status visualizer musik. |
| `Game` | `TrainerMode` | Status trainer mode. |
| `Game` | `ShaderQuality` | Kualitas shader. |
| `Game` | `Fullscreen` | Status fullscreen. |

Daftar tersebut adalah key yang terlihat pada implementasi saat ini, bukan pembatasan enum untuk tabel.

### 4.3 JSON katalog dan map

- `Units.attributes` dapat berisi data `Information` dan `Stats`, termasuk ability/passive yang mengacu ke ID katalog.
- `Weapons.attributes` berisi metadata ability dan statistik; `ability_id` digunakan runtime untuk resolusi kemampuan.
- `Traits.attributes` berisi informasi/statistik trait; `trait_id` menjadi referensi konten.
- `Maps.attributes` menyimpan payload map, termasuk bagian `Information`, `Stage`, `Triggers`, `NPCs`, atau data map lain.
- `Portraits.files` adalah JSON array path/file; `Portraits.attributes` menyimpan metadata tambahan.
- `Music` dan `SFX` memakai URL/path serta `attributes` untuk metadata tambahan.

Nama key di dalam JSON berasal dari file konten dan dapat berkembang. Relasi ID/key dari JSON ke row katalog divalidasi di kode aplikasi; database tidak menegakkannya dengan FK.

## 5. Relasi konseptual (bukan foreign key)

```mermaid
flowchart LR
    UNIT["Units row"]
    WEAPON["Weapons row"]
    TRAIT["Traits row"]
    PORTRAIT["Portraits row"]
    MAP["Maps row"]
    PLAYER["Player row: SaveSlot"]
    SETTINGS["Settings row"]
    CAMPAIGN["Campaign JSON files"]
    STAGE["Stage schema JSON / TMX"]
    AUDIO["Music / SFX rows"]

    UNIT -. "attributes: ability IDs" .-> WEAPON
    UNIT -. "attributes: trait IDs" .-> TRAIT
    PORTRAIT -. "unit_id / unit_name" .-> UNIT
    PLAYER -. "Progression.Party: unit keys" .-> UNIT
    PLAYER -. "Progression.Weapons: ability IDs" .-> WEAPON
    PLAYER -. "Progression.Almanac: unit IDs" .-> UNIT
    PLAYER -. "Progression.Campaign: IDs" .-> CAMPAIGN
    SETTINGS -. "System.active_save_slot selects Player SaveSlot" .-> PLAYER
    CAMPAIGN -. "SchemaName / stage IDs" .-> STAGE
    MAP -. "map data consumed by" .-> WORLD["World builder / renderer"]
    STAGE -. "stage data consumed by" .-> WORLD
    AUDIO -. "url/source references asset files" .-> ASSET["Files under Assets"]
```

Semua garis putus-putus di atas adalah referensi logis yang dibaca oleh aplikasi, bukan constraint database. Data tidak dijamin tetap valid jika key atau ID konten diganti tanpa memigrasikan JSON yang merujuk kepadanya.

## 6. Model konten file di luar SQLite

### Kampanye dan stage

Kampanye berada di `Campaign/<campaign>/index.json`, yang menyimpan nama/ID kampanye dan urutan ID subcampaign. File subcampaign memuat ID, nama, kesulitan, dan `SchemaName`; pembaca mencari schema JSON di `Schema/<SchemaName>.json` serta aset thumbnail dan TMX bila tersedia. Relasi antarfile ditentukan oleh ID/nama/path di JSON, bukan tabel kampanye SQL.

### Seeder dan aset

Seeder membaca domain seperti Units, Weapons, Traits, Player template, Settings, Maps, Music, dan SFX. `SeederLog` mencatat hash domain/input. Pemindaian portrait membangun/menyegarkan entri `Portraits`. Konten sumber file dan salinan katalog SQLite adalah dua lapisan berbeda; SQLite bukan satu-satunya sumber untuk seluruh data game.

## 7. Batas konsistensi dan catatan implementasi

1. **Tidak ada FK:** penghapusan atau pengubahan ID katalog tidak otomatis membersihkan referensi di save atau JSON konten.
2. **Save sebagai satu agregat JSON:** mengubah bagian save memperbarui JSON pada row `Player`; tidak ada tabel normalisasi terpisah untuk party, weapon ownership, currencies, atau statistics.
3. **Keunikan save:** unique key database adalah pasangan `(sub_domain, name)`, sementara batas maksimum 10 dan format `SaveSlot_n` ditetapkan oleh kode aplikasi.
4. **ID kemampuan:** daftar ability pada unit dan senjata yang dilengkapi menggunakan ID yang secara logis dicocokkan dengan `Weapons.ability_id`.
5. **Kampanye vs map:** stage kampanye berbasis berkas (schema/TMX), sementara map domain umum dapat di-seed ke tabel `Maps`; keduanya tidak boleh diasumsikan satu tabel atau satu lifecycle.
6. **State runtime:** actor, antrean aksi, efek status, dan puzzle berlangsung di memori. Save pertarungan belum dimodelkan.
7. **Riwayat dan audit:** `SeederLog` adalah pencatatan sinkronisasi konten, bukan riwayat perubahan save pengguna.
