# Combined Bounding Box

Addon Blender untuk membaca dan mengubah ukuran **combined bounding box** dari semua objek mesh yang dipilih secara real-time, lengkap dengan overlay di viewport yang menampilkan kotak dan dimensi X/Y/Z.

- Blender **5.2+**, Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > tab **Item** > **Combined Bounding Box** (tepat di bawah panel *Transform*)

## Fitur

- Dimensi gabungan (AABB sejajar sumbu world) selalu live, tanpa tombol refresh.
- Bounds dihitung dari geometri **hasil evaluasi**, jadi modifier dan Geometry Nodes ikut dihitung.
- **Dimensions X/Y/Z** bisa diedit: ketik atau drag langsung mengubah ukuran seleksi.
- **Resize Mode**: *Proportional* atau *Independent*.
- **Resize Pivot**: Median Point, 3D Cursor, Active Object Origin, World Origin.
- **Overlay viewport**: wireframe kotak + label `X / Y / Z`, ikut toggle *Show Overlays*.
- Posisi relatif antar objek terjaga, scale tidak di-apply, objek yang tidak dipilih tidak berubah.
- Undo `Ctrl+Z` berfungsi (satu drag = satu langkah undo).

## Instalasi

```
python build_zip.py
```

Lalu di Blender: *Edit > Preferences > Add-ons > Install from Disk...* dan pilih `dist/combined_bounding_box_v0.0.1.zip`.

## Batasan

Lihat bagian *Known limitations* di [README.md](README.md): objek dengan constraint aktif ditolak dengan peringatan, dan scale non-uniform pada objek yang dirotasi sembarang sudut hanya perkiraan.
