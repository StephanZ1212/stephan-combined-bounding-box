# Combined Bounding Box

Addon Blender untuk membaca dan mengubah ukuran **bounding box dari objek mesh yang dipilih** secara real-time, termasuk saat scrubbing timeline dan playback animasi keyframe, lengkap dengan overlay di viewport yang menampilkan kotak dan dimensi X/Y/Z.

- Blender **5.2+**, Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > tab **Item** > **Combined Bounding Box** (tepat di bawah panel *Transform*)

## Perilaku box

| Seleksi | Box yang diedit | Dimensi | Box tambahan |
|---|---|---|---|
| **Satu mesh**, *Follow Object Rotation* aktif (default) | **Box lokal** objek; ikut berotasi | Sepanjang sumbu objek itu sendiri | tidak ada |
| **Satu mesh**, *Follow Object Rotation* mati | Box objek yang **sejajar sumbu world** | Sepanjang X/Y/Z world | tidak ada |
| **Beberapa mesh** (default) | **Box global**, sejajar sumbu world | Sepanjang X/Y/Z world | **Box penanda** tipis per objek yang selalu ikut rotasi objeknya (tanpa label). Hanya tampilan |
| **Beberapa mesh**, *Follow Active Selection Rotation* aktif | Box global yang sejajar dengan objek **aktif / terakhir dipilih** | Sepanjang sumbu objek itu | penanda yang sama |

Bounds dihitung dari geometri **hasil evaluasi**: modifier, Geometry Nodes, dan animasi ikut dihitung.

## Panel

- **Header seleksi**: `Selected: 1 Mesh (Nama)`, `Selected: N Meshes`, atau `No Mesh Object Selected`.
- **Viewport Overlay**: *Show Bounding Box & Dimensions*, dan *Follow Object Rotation* (seleksi tunggal).
- **Dimensions** / **Global Dimensions**: X/Y/Z yang bisa diedit, beserta keterangan sumbu yang dipakai.
- **Resize Mode** (kotak sendiri): tombol *Proportional* dan *Independent* berdampingan (default Independent).
- **Resize Pivot** (kotak terpisah): *Active Object Origin* (default), Median Point, 3D Cursor, World Origin.
- **Advanced** (tertutup secara default; tampil selama minimal satu mesh terseleksi). Untuk satu mesh isinya *Viewport Decimals*; untuk 2+ mesh ada juga opsi di bawah ini:
  - *Follow Active Selection Rotation* (default mati).
  - *Tight Mesh Bounds* (default **aktif**, tepat di bawahnya): box global dihitung dari vertex mesh yang sebenarnya (batas terluar) sepanjang sumbu box. Mesh yang punya rotasi lokal hanya menyumbang ukuran aslinya, bukan box lokalnya yang ikut berputar, jadi hasilnya benar-benar batas terluar mesh pada sumbu world (atau sumbu objek acuan). Mati: box dibangun dari sudut box lokal tiap objek (perilaku lama, sedikit lebih besar untuk mesh non-kotak yang diputar).
  - *Viewport Decimals* (default 3, 0 sampai 6, tepat di bawahnya): jumlah desimal maksimum pada label dimensi X/Y/Z di viewport; nol di belakang dibuang seperti field Blender sendiri (mis. `1070.2 mm`). Berlaku untuk semua seleksi dan juga tersedia di Advanced saat satu mesh terseleksi.
  - *Selected Objects*: satu baris lipat per objek (`Objek (Mesh data)`). Buka baris untuk mengedit X/Y/Z objek itu saja. Hanya objek itu yang berubah ukuran (sepanjang sumbunya sendiri, di sekitar origin-nya, sesuai Mode); child-nya dan objek terpilih lain tidak bergeser, dan box global ikut diperbarui.

## Satuan

Field dan label overlay mengikuti *Scene > Units*: semua cm jika Length unit Centimeters, semua m jika Meters, dst. (Adaptive: Blender yang memilih).

## Instalasi

```
python build_zip.py
```

Lalu di Blender: *Edit > Preferences > Add-ons > Install from Disk...* dan pilih `dist/combined_bounding_box_v0.2.3.zip`.

## Batasan

Lihat bagian *Known limitations* di [README.md](README.md): objek dengan constraint aktif ditolak dengan peringatan; pada multi seleksi scale non-uniform pada objek yang rotasinya berbeda dari sumbu box hanya perkiraan (seleksi tunggal dan edit per-objek selalu akurat); status baris Advanced yang terbuka tidak disimpan di file .blend.
