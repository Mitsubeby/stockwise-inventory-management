# StockWise

Aplikasi inventori satu gudang untuk kegunaan tempatan. Flask memproses borang dan akses pengguna. MySQL menyimpan baki produk dan sejarah transaksi. Paparan menggunakan Jinja, CSS responsif dan Chart.js.

Dokumentasi penuh untuk pembelajaran, architecture, database dan final demo boleh dibaca di [Dokumentasi Lengkap StockWise](docs/StockWise_Dokumentasi_Lengkap.md).

Hasil semakan ujian dan risiko keselamatan dicatat dalam [Semakan Ujian dan Keselamatan](docs/Semakan_Ujian_dan_Keselamatan.md).

![Dashboard StockWise](docs/screenshots/dashboard.png)

## Jalankan di Windows

1. Pasang Python 3.13 dengan Python Launcher dan MySQL Server 8.4. Jika pemasangan MySQL di lokasi lain, tetapkan `STOCKWISE_MYSQL_BIN` kepada folder yang mengandungi `mysqld.exe`, `mysql.exe` dan `mysqldump.exe`.
2. Klik dua kali **run.cmd** atau jalankan `.\run.cmd` dari PowerShell. Kali pertama, skrip menyediakan persekitaran Python, pakej, database dan akaun demo. Pemasangan pakej baharu memerlukan Internet.
3. Buka [StockWise](http://127.0.0.1:5000/). E-mel dan kata laluan awal bagi tiga peranan dijana pada komputer ini dalam `.stockwise/akses-demo.txt`. Mulakan latihan PR dengan akaun Staff. Jika kata laluan telah ditukar, gunakan kata laluan baharu.
4. Log keluar melalui menu sisi atau butang di bahagian atas pada telefon. Tekan Ctrl+C di terminal pelancar untuk menghentikan web yang dijalankan di terminal itu.

Pelayan demo MySQL terikat ke `127.0.0.1:3384`. Data kekal dalam `.stockwise/mysql` antara sesi. Jalankan semula pelancar selepas komputer dihidupkan. Jika port web digunakan, pilih `.\run.cmd --port 5050`. Untuk pelayan MySQL asal, ikut [panduan MySQL](docs/mysql-setup.md). Semakan telefon boleh dibuat dengan paparan peranti dalam Developer Tools pada komputer yang menjalankan Flask.

## Cuba satu PR dengan dua kelulusan

[Banding vendor](docs/screenshots/banding-vendor.png) · [Perbandingan pada telefon](docs/screenshots/banding-telefon.png) · [Dua PO](docs/screenshots/po-vendor.png) · [Semak WAC](docs/screenshots/semak-grn.png)

Gunakan tiga akaun demo secara bergilir. Log keluar dan masuk semula setiap kali bertukar peranan. Halaman Dashboard menunjukkan bilangan PR yang perlukan tindakan bagi peranan semasa. Setiap borang yang dihantar disimpan dalam database demo.

1. **Staff** buka [Permintaan (PR)](http://127.0.0.1:5000/requests) dan tekan **Cuba contoh 3 produk**. Semak tujuan, anggaran RM700 dan 45 unit. Tekan **Hantar kepada Manager**. Catat nombor PR.
2. **Manager** buka PR yang sama. Semak keperluan, tetapkan had RM700 dan tekan **Lulus PR**. Boleh juga pulangkan PR kepada Staff untuk pindaan atau tolak dengan sebab.
3. **Admin** buka [Quotation](http://127.0.0.1:5000/quotations) dan pilih PR tadi. Tekan **Rangkaian Maju**, **Isi harga contoh** dan **Simpan quotation**. Ulang untuk **Peralatan Sinar**. Setiap sebut harga merangkumi beberapa SKU. Biarkan harga kosong jika vendor tiada tawaran untuk sesuatu SKU.
4. **Admin** cuba **Pilih semua** untuk satu vendor. Kemudian tekan **Pilih termurah setiap SKU** atau pilih sendiri satu vendor bagi setiap baris. Lihat jumlah, bilangan PO dan baki bajet. Hantar untuk kelulusan kedua.
5. **Manager** semak harga, tempoh penghantaran dan pecahan vendor. Tekan **Lulus & jana PO** atau pulangkan cadangan kepada Admin dengan sebab. Jika jumlah melebihi bajet, kenaikan had memerlukan persetujuan khusus dan sebab. Kedua-dua keputusan boleh dibuat oleh Manager yang sama. Pemohon dan pencadang tidak boleh meluluskan permintaan sendiri.
6. Buka [Pesanan (PO)](http://127.0.0.1:5000/orders). Setiap vendor mendapat satu PO yang boleh dicetak atau disimpan sebagai PDF. Penghantaran dokumen kepada vendor dilakukan secara berasingan.
7. **Staff atau Admin** buka [Stok masuk](http://127.0.0.1:5000/stok-masuk), pilih PO Rangkaian Maju dan tekan **Terima stok**. Masukkan nombor invois, tarikh, kuantiti sebenar dan harga invois seunit. Cuba 20 kabel dan 5 pek kertas. Tekan **Semak WAC** kemudian **Sahkan stok masuk**. Satu nota penerimaan (GRN) merangkumi kedua-dua produk. Baki PO ialah 10 kabel. Bagi penghantaran seterusnya, hanya baris berbaki akan muncul.
8. Terima baki 10 kabel dan 10 tetikus melalui PO masing-masing. PR selesai apabila semua PO penuh. Semak **Sejarah tindakan** di PR atau cari nombor PR, PO, GRN, invois dan sebut harga di **Transaksi**. Eksport CSV di **Laporan** turut mengandungi rujukan ini.

| SKU | Unit | Rangkaian Maju | Peralatan Sinar | Pilihan termurah |
|---|---:|---:|---:|---|
| NET-001 | 30 | RM11.80 | RM12.50 | Rangkaian Maju · RM354 |
| IT-001 | 10 | RM22.00 | RM20.00 | Peralatan Sinar · RM200 |
| OFF-001 | 5 | RM15.00 | RM16.00 | Rangkaian Maju · RM75 |
| **Jumlah** | **45** | **RM649** | **RM655** | **RM629** |

Pilihan termurah menghasilkan dua PO bernilai RM429 dan RM200. Ini menjimatkan RM20 berbanding tawaran lengkap termurah daripada satu vendor. Jika harga seunit sama, cadangan mengutamakan penghantaran lebih cepat. Harga yang dipilih dikunci pada PO. Kos sebenar stok menggunakan invois. Jika jumlah invois termasuk baki pesanan semua vendor melebihi had PR, Manager perlu meluluskan tambahan bajet dan memberi sebab pada halaman PR dahulu.

**Import pukal** boleh dibuat semasa mengisi PR dan quotation. Tampal dua lajur dari Excel atau buka fail CSV atau TSV. Guna SKU dan kuantiti untuk PR, SKU dan harga seunit untuk quotation. Contohnya `NET-001,30` atau `NET-001,11.80`. Tekan **Isi baris sepadan** dan semak nilai sebelum menghantar. SKU yang tidak dikenali, SKU berulang dan nilai tidak sah menghentikan import. Baris lain yang sudah diisi dikekalkan.

Pembelian baharu perlu melalui PR dan kedua-dua kelulusan. **Arkib quotation** menyimpan pesanan satu produk terdahulu. Hanya pesanan lama yang sudah disahkan dan masih berbaki boleh diterima melalui laluan lama.

### Bagaimana kos dikira

WAC ialah kos purata berwajaran seunit. StockWise mengira semula kos setiap kali penerimaan disahkan, mengikut urutan rekod disimpan. Tarikh terima disimpan sebagai rujukan. Stok keluar mengurangkan kuantiti dan mengekalkan WAC. Jika stok asal sifar, WAC baharu sama dengan harga invois seunit.

| Contoh NET-001 | Unit dalam stok | Nilai stok | WAC seunit |
|---|---:|---:|---:|
| Baki awal | 50 | RM625.00 | RM12.5000 |
| Terima 20 unit pada RM11.80 | 70 | RM861.00 | RM12.3000 |
| Terima 10 unit lagi pada RM11.80 | 80 | RM979.00 | RM12.2375 |

Contohnya, (RM861.00 + RM118.00) ÷ 80 menghasilkan RM12.2375. MySQL menyimpan 16 tempat perpuluhan untuk pengiraan seterusnya. Website memaparkan kos ini sebagai RM12.24. Jika stok atau kos berubah sejak semakan, semak semula sebelum pengesahan.

## Akses pengguna

### Kiraan dan pelarasan stok

Staff membuka **Kiraan stok**, mengira barang fizikal dan memasukkan kuantiti bagi satu atau beberapa produk. Sifar bermaksud produk telah dikira dan tiada unit. Produk yang tidak diisi tidak disertakan. Sebab diperlukan bagi setiap perbezaan.

Manager melihat permohonan pada dashboard dan boleh luluskan, pulangkan untuk kira semula, atau tolak. Ketika kelulusan, sistem mengunci produk dan menyemak sama ada terdapat pergerakan sejak borang dibuka. Jika ada, Manager perlu pulangkan permohonan kepada Staff untuk kira semula. Semua pelarasan disimpan bersama dan boleh dicari melalui nombor ADJ dalam Transaksi.

Pelarasan menggunakan WAC sedia ada. Jika lebihan ditemui dan WAC ialah sifar, Manager perlu mengesahkan kos seunit. Kos tersebut menjadi WAC bagi keseluruhan baki selepas pelarasan. Semak sumber kos sebelum meluluskan.

| Fungsi | Admin | Staff | Manager |
|---|---|---|---|
| Dashboard, produk aktif dan sejarah | Ya | Ya | Ya |
| Banding tawaran vendor | Ya | — | Ya |
| Hantar PR dan pinda PR yang dipulangkan | — | Ya | — |
| Semak dan luluskan PR, vendor dan had bajet | — | — | Ya |
| Rekod quotation dan cadangkan vendor | Ya | — | — |
| Semak pesanan disahkan dan penerimaan | Ya | Ya | Ya |
| Stok masuk dan keluar | Ya | Ya | — |
| Hantar kiraan fizikal | — | Ya | — |
| Semak dan luluskan pelarasan stok | — | — | Ya |
| Urus produk, pembekal dan akaun | Ya | — | — |
| Laporan dan CSV | Ya | — | Ya |

Tarikh pada dashboard dan laporan meliputi hari mula hingga akhir mengikut waktu Malaysia. Baki dan nilai inventori mengikut keadaan semasa. Graf menunjukkan sehingga enam bulan yang mempunyai rekod bagi pilihan tersebut. Nilai inventori ialah jumlah baki didarab kos seunit. Produk aktif dengan baki positif sehingga paras pesanan dikira rendah. Stok sifar dikira habis.

## Struktur dan integriti

- `app.py` mengurus login, session, CSRF, produk dan semakan pengguna aktif bagi setiap permintaan. `catalog.py` mengurus borang Admin. `common.py` menyediakan kawalan peranan dan validasi.
- `purchasing.py` mengurus PR, perbandingan vendor, dua kelulusan dan penjanaan PO. `procurement.py` mengekalkan arkib lama.
- `receiving.py` mengurus GRN. Semakan WAC terikat pada pengguna, invois, baki, versi PR dan PO. Jika sesuatu berubah atau semakan melebihi 30 minit, semak semula angka terkini. Flask mengesahkan peranan untuk setiap tindakan. Cuba buka `/requests/new` sebagai Admin atau `/stok-masuk` sebagai Manager. Kedua-dua permintaan perlu ditolak dengan kod 403.
- `adjustments.py` mengurus kiraan fizikal berbilang produk dan satu keputusan Manager, termasuk semakan pergerakan stok sebelum pelarasan.
- `db.py` menyediakan satu sambungan bagi setiap permintaan. `inventory.py` mengira WAC, menyemak semula penerimaan dan mengunci baris pesanan dan produk semasa menyimpan. Setiap penerimaan mempunyai kunci unik untuk mengelakkan penghantaran borang yang sama berulang kali.
- `reports.py` menyediakan ringkasan, penapis sejarah dan tiga eksport CSV. `templates/` serta `static/` mengandungi paparan, font dan pustaka tempatan.
- `data/schema.sql` membina 20 jadual InnoDB. `data/seed_data.sql` menggunakan salinan data contoh daripada `data/products.json`. Ia memasukkan 4 kategori, 16 produk dan 13 rekod pembukaan dengan jumlah 291 unit. Rujukan pembukaan unik mengikut produk. Akaun audit pembukaan dinyahaktifkan. `data/analytics_queries.sql` mengandungi latihan Workbench.

```mermaid
erDiagram
    categories ||--o{ products : mengelaskan
    users ||--o{ user_sessions : mempunyai
    products ||--o{ stock_movements : mempunyai
    users ||--o{ stock_movements : merekod
    suppliers o|--o{ stock_movements : membekal
    products ||--o{ quotations : dipesan
    users ||--o{ purchase_requests : memohon
    purchase_requests ||--|{ request_items : mengandungi
    products ||--o{ request_items : dimohon
    purchase_requests ||--o{ vendor_quotes : dibandingkan
    suppliers ||--o{ vendor_quotes : menyediakan
    vendor_quotes ||--|{ vendor_prices : menawarkan
    request_items ||--o{ vendor_prices : dinilai
    vendor_quotes ||--o| purchase_orders : dipilih
    purchase_orders ||--|{ order_items : menyenaraikan
    purchase_orders ||--o{ goods_receipts : diterima
    goods_receipts ||--|{ receipt_movements : merekod
    receipt_movements o|--|| stock_movements : merujuk
    purchase_requests ||--|{ purchase_events : diaudit
    users ||--o{ stock_counts : mengira
    stock_counts ||--|{ stock_count_items : mengandungi
    products ||--o{ stock_count_items : dikira
    stock_movements o|--o| stock_count_items : pelarasan
    stock_counts ||--o{ stock_count_events : diaudit
    users ||--o{ quotations : menyediakan
    quotations ||--o{ quotation_offers : mengandungi
    suppliers ||--o{ quotation_offers : menawarkan
    quotation_offers o|--o{ stock_movements : diterima
```

## Ujian dan pemulihan

Selepas persediaan demo, jalankan arahan ini dalam PowerShell.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe backup.py
```

Ujian menggunakan skema sementara pada instance demo. Liputannya termasuk login, logout, CSRF, pengguna tidak aktif, akses peranan, pindaan PR, dua kelulusan, perbandingan tawaran, pecahan vendor, had bajet, arkib lama, penerimaan separa, perubahan harga, WAC, permintaan berulang, operasi serentak, rollback, katalog dan eksport.

Skrip backup menghasilkan fail SQL dalam `.stockwise/backups`, mengimportnya ke skema sementara dan membandingkan baki setiap produk dengan jumlah IN tolak OUT. Ia juga memadankan kuantiti diterima bagi setiap baris PO dengan rekod GRN. Backup baharu membatalkan session semasa pemulihan. Untuk pemulihan manual, import fail ke skema kosong menggunakan akaun pentadbir, kemudian sahkan rekod dan baki sebelum memilih database yang dipulihkan. Fail backup mengandungi maklumat akaun dan perlu disimpan secara peribadi.

## Skop keselamatan

Demo ini untuk localhost. Simpan fail `.env`, folder `.stockwise` serta skrip akaun peribadi di luar Git. Sebelum deployment awam, sediakan pelayan WSGI pengeluaran dengan HTTPS, kukuhkan tetapan cookie dan had cubaan login, semak hak fail serta kemas kini, dan buat semakan manusia serta ujian keselamatan mengikut AGENTS.md.

## Paparan

[Produk](docs/screenshots/products.png) · [Stok keluar pada telefon](docs/screenshots/phone.png) · [Log masuk](docs/screenshots/login.png)

Foto [gudang](static/gudang.png) dihasilkan dengan alat ImageGen terbina dalam menggunakan arahan berikut.

> Editorial architecture photograph, portrait 4:5 vertical, an immaculate working Malaysian warehouse aisle, subtle lived-in detail, shot from eye level facing the long central aisle with one distant worker from behind wearing a safety vest. Tall dark cobalt blue steel racks, bright orange crossbeams, tan cardboard cartons stacked in repeating patterns, soft clerestory skylight, polished concrete and floor line leading to a luminous central vanishing point. Rich natural warm film, tactile grain, deep navy shadows, graphic photographic composition, premium logistics magazine cover. Full bleed photograph only, no typography, logos, watermark, illustration or overlay.

Lesen Chart.js, Lucide dan DM Sans disertakan dalam `static/vendor`.
