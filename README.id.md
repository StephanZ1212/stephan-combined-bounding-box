# Combined Bounding Box

Addon Blender untuk membaca dan mengubah ukuran **bounding box dari objek mesh yang dipilih** secara real-time, lengkap dengan overlay di viewport yang menampilkan kotak dan dimensi X/Y/Z.

- Blender **5.2+**, Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > tab **Item** > **Combined Bounding Box** (tepat di bawah panel *Transform*)

## Perilaku box

| Seleksi | Box yang diedit | Dimensi | Box tambahan |
|---|---|---|---|
| **Satu mesh** (*Follow Object Rotation* aktif, default) | **Box lokal** objek; ikut berotasi bersama objek | Ukuran sepanjang sumbu objek itu sendiri | tidak ada |
| **Satu mesh** (*Follow Object Rotation* mati) | **Box global** objek itu, sejajar sumbu world | Ukuran sepanjang X/Y/Z world | Box lokal objek yang tipis (hanya penanda) |
| **Beberapa mesh** | **Box global**, sejajar sumbu world | Ukuran sepanjang X/Y/Z world | **Box lokal tipis per objek** (ikut rotasi masing-masing). Hanya penanda, tidak bisa diedit |

Bounds dihitung dari geometri **hasil evaluasi**, jadi modifier dan Geometry Nodes ikut dihitung.

## Fitur

- Box dan dimensi selalu live, tanpa tombol refresh. Animasi keyframe, playback, dan scrubbing ikut memperbarui box secara real-time.
- **Dimensions X/Y/Z** bisa diedit: ketik atau drag langsung mengubah ukuran seleksi.
- **Resize Mode**: *Independent* (default) atau *Proportional*.
- **Resize Pivot**: *Active Object Origin* (default), Median Point, 3D Cursor, World Origin.
- **Overlay viewport**: box oranye yang diedit + label `X / Y / Z`, ikut toggle *Show Overlays*.
- Posisi relatif antar objek terjaga, scale tidak di-apply, objek yang tidak dipilih tidak berubah.
- Undo `Ctrl+Z` berfungsi (satu drag = satu langkah undo).

## Instalasi

```
python build_zip.py
```

Lalu di Blender: *Edit > Preferences > Add-ons > Install from Disk...* dan pilih `dist/combined_bounding_box_v0.0.2.zip`.

## Batasan

Lihat bagian *Known limitations* di [README.md](README.md): objek dengan constraint aktif ditolak dengan peringatan, dan pada multi seleksi scale non-uniform pada objek yang dirotasi sembarang sudut hanya perkiraan (seleksi tunggal selalu akurat).
