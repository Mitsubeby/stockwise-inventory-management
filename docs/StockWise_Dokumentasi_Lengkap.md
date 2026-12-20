# StockWise — Dokumentasi Projek

**Sistem pengurusan inventori dan analisis operasi untuk satu gudang**

Dokumen ini menerangkan versi StockWise yang ada dalam folder projek, termasuk fungsi pembelian dan Stock Adjustment yang ditambah selepas pelan asal. Ia disediakan sebagai bahan pembelajaran, rujukan teknikal dan panduan untuk final demo. Contoh angka dalam dokumen ialah data rekaan. Tarikh dan baki dalam aplikasi bergantung pada rekod demo semasa.

## Kandungan

1. Latar belakang dan objektif
2. Skop sistem dan istilah
3. Teknologi dan architecture
4. Peranan pengguna
5. Modul dan aliran kerja
6. Pengiraan WAC dan pelarasan stok
7. Reka bentuk database dan ERD
8. Bagaimana kod dan database bekerjasama
9. Keselamatan aplikasi
10. Persediaan dan penggunaan
11. Pelan pengujian
12. Skrip final demo
13. Backup, pemulihan dan perkara terbuka
14. Glosari dan latihan

## 1. Latar belakang dan objektif

StockWise ialah aplikasi web untuk menyimpan rekod inventori satu gudang. Sistem merekod produk, pembekal, pergerakan stok dan aktiviti pembelian. Dashboard membantu pengguna melihat baki stok, produk rendah dan nilai inventori.

Apabila rekod inventori disimpan dalam spreadsheet berasingan, perubahan mungkin sukar dijejak dan jumlah stok boleh tersilap. StockWise menyediakan satu database untuk menyimpan pergerakan dan baki semasa, dengan akaun serta kawalan peranan bagi pengguna.

Objektif projek ialah:

- Mendigitalkan pengurusan produk dan pembekal.
- Merekod stok masuk, stok keluar dan pelarasan yang diluluskan.
- Menyimpan baki serta sejarah transaksi untuk semakan.
- Menyediakan dashboard, laporan dan eksport CSV.
- Menyokong permintaan pembelian, perbandingan vendor dan kelulusan.
- Mempelajari Python, Flask, MySQL, HTML, CSS, JavaScript dan asas keselamatan aplikasi.

## 2. Skop sistem dan istilah

Sistem ini dibina untuk satu gudang dan menggunakan data demo. Pelan asal menumpukan inventori asas, dashboard dan laporan. Versi semasa turut mempunyai pembelian dengan dua kelulusan, PO, WAC dan Stock Adjustment.

| Istilah | Maksud dalam StockWise |
|---|---|
| SKU | Kod unik sesuatu produk, seperti NET-001. |
| Supplier atau vendor | Pembekal barang. |
| PR — Purchase Request | Permintaan membeli satu atau beberapa produk. |
| Quotation | Sebut harga yang vendor tawarkan bagi produk dalam PR. |
| PO — Purchase Order | Pesanan pembelian yang dijana selepas kelulusan kedua. |
| GRN — Goods Received Note | Rekod penerimaan satu penghantaran bagi satu PO. |
| WAC — Weighted Average Cost | Kos purata berwajaran seunit dalam inventori. |
| ADJ — Stock Adjustment | Rujukan kiraan fizikal dan pelarasan stok. |
| Audit trail | Sejarah yang menunjukkan tindakan, pengguna dan masa. |

Ciri seperti barcode, beberapa gudang, forecasting dan penghantaran PO terus kepada vendor belum menjadi sebahagian daripada aliran semasa. PO boleh dicetak atau disimpan melalui pilihan PDF browser.

## 3. Teknologi dan architecture

| Komponen | Peranan |
|---|---|
| HTML dan Jinja | Membina halaman menggunakan data daripada Flask. |
| CSS dan JavaScript | Susun atur responsif, interaksi borang dan penapis. |
| Python dan Flask | Route, pengesahan, peraturan perniagaan dan sambungan database. |
| MySQL InnoDB | Menyimpan data, hubungan jadual dan transaksi. |
| mysql-connector-python | Menyambungkan Flask kepada MySQL. |
| Chart.js | Memaparkan graf di dashboard. |
| MySQL Workbench | Alat pilihan untuk memeriksa database dan belajar SQL. |

```mermaid
flowchart LR
    A["Browser komputer atau telefon"] -->|"HTTP request"| B["Flask routes dan business logic"]
    B -->|"Parameterized SQL"| C[("MySQL InnoDB")]
    C --> B
    B -->|"HTML melalui Jinja"| A
```

Browser menghantar permintaan kepada Flask. Flask membaca session, menyemak pengguna dan akses, menjalankan logik serta query MySQL, kemudian menghantar halaman untuk dipaparkan. Browser tidak bersambung terus kepada MySQL.

### Fail utama

| Fail atau folder | Tanggungjawab |
|---|---|
| `app.py` | Konfigurasi Flask, login, session, route produk dan pengendalian ralat. |
| `common.py` | Validasi, peranan, tarikh dan pagination. |
| `db.py` | Sambungan MySQL dan fungsi membaca serta menulis query. |
| `catalog.py` | Pengurusan produk, pembekal dan pengguna. |
| `inventory.py` | Stok keluar, fungsi pergerakan stok dan pengiraan kos. |
| `purchasing.py` | PR, quotation, perbandingan vendor, kelulusan dan PO. |
| `receiving.py` | Semakan dan penyimpanan penerimaan PO serta GRN. |
| `adjustments.py` | Kiraan fizikal, keputusan Manager dan pelarasan. |
| `procurement.py` | Arkib quotation satu produk daripada versi terdahulu. |
| `reports.py` | Dashboard, transaksi, laporan dan CSV. |
| `templates/`, `static/` | Halaman, gaya, JavaScript dan aset tempatan. |
| `data/` | Skema, akses, seed dan contoh query SQL. |
| `tests/` | Ujian integrasi menggunakan database sementara. |
| `run.py`, `run.cmd` | Persediaan dan pelancaran demo Windows. |
| `backup.py` | Backup demo dan semakan pemulihan dalam skema sementara. |

## 4. Peranan pengguna

| Fungsi | Admin | Staff | Manager |
|---|---|---|---|
| Login, dashboard, produk aktif dan sejarah | Ya | Ya | Ya |
| Urus produk, pembekal dan pengguna | Ya | — | — |
| Hantar PR dan pinda PR sendiri yang dipulangkan | — | Ya | — |
| Lulus, pulang atau tolak PR dan pilihan vendor | — | — | Ya |
| Rekod quotation dan cadangkan vendor | Ya | — | — |
| Lihat PO | Ya | Ya | Ya |
| Terima stok dan rekod stok keluar | Ya | Ya | — |
| Hantar kiraan fizikal dan kira semula sendiri | — | Ya | — |
| Lihat kiraan | Ya | Kiraan sendiri | Ya |
| Lulus, pulang atau tolak kiraan dengan perbezaan | — | — | Ya |
| Laporan dan eksport CSV | Ya | — | Ya |

Akaun Manager yang sama boleh membuat kedua-dua kelulusan PR. Identiti pemohon dan pencadang disemak supaya mereka tidak meluluskan tindakan sendiri walaupun peranan akaun berubah. Bagi Stock Adjustment, pemohon tidak boleh meluluskan kiraannya sendiri.

## 5. Modul dan aliran kerja

### 5.1 Dashboard

Dashboard memaparkan bilangan produk aktif, stok rendah, stok habis, nilai inventori semasa, graf pergerakan bulanan, nilai kategori dan transaksi terkini. Penapis tarikh berkaitan dengan pergerakan. Baki dan nilai inventori ialah keadaan semasa.

Produk rendah ialah produk aktif yang mempunyai baki lebih daripada sifar dan tidak melebihi paras pesanan. Produk aktif dengan baki sifar dikira habis. Notis tugas muncul mengikut peranan untuk PR atau kiraan yang memerlukan perhatian.

### 5.2 Produk dan pembekal

Admin boleh menambah, mengubah dan menyahaktifkan produk atau pembekal. SKU mesti unik. Produk baharu bermula dengan stok dan kos sifar. Baki berubah melalui pergerakan stok atau pelarasan yang diluluskan.

Halaman produk menyokong carian, penapis dan halaman keputusan. Setiap halaman memaparkan sehingga 10 rekod.

### 5.3 PR hingga PO

```mermaid
flowchart TD
    A["Staff hantar PR berbilang produk"] --> B["Manager semak PR dan bajet"]
    B -->|"Lulus"| C["Admin rekod quotation setiap vendor"]
    B -->|"Pulang"| A
    B -->|"Tolak"| X["PR ditolak"]
    C --> D["Admin pilih vendor bagi setiap SKU"]
    D --> E["Manager semak pilihan vendor"]
    E -->|"Pulang"| C
    E -->|"Lulus"| F["Satu PO dijana bagi setiap vendor"]
    E -->|"Tolak"| X
    F --> G["Staff atau Admin terima barang"]
```

1. Staff memasukkan tujuan, anggaran kos dan kuantiti bagi produk yang diperlukan.
2. Manager menyemak PR. Kelulusan pertama menetapkan had bajet. Manager boleh pulangkan atau menolak dengan sebab.
3. Admin merekod satu quotation bagi setiap vendor yang dipilih. Satu quotation boleh mengandungi beberapa SKU. Harga kosong bermaksud vendor tidak menawarkan produk tersebut.
4. Admin membandingkan harga dan hari penghantaran, kemudian memilih satu vendor untuk setiap SKU. Pilihan boleh melibatkan satu vendor atau beberapa vendor.
5. Manager membuat kelulusan kedua. Jika cadangan melebihi bajet, Manager perlu menyatakan persetujuan kepada kenaikan dan sebab.
6. Sistem menjana satu PO bagi setiap vendor terpilih. Harga dan kuantiti pada PO ialah salinan ketika kelulusan.

Contoh perbandingan untuk PR tiga produk:

| SKU | Unit | Rangkaian Maju | Peralatan Sinar | Pilihan |
|---|---:|---:|---:|---|
| NET-001 | 30 | RM11.80 | RM12.50 | Rangkaian Maju |
| IT-001 | 10 | RM22.00 | RM20.00 | Peralatan Sinar |
| OFF-001 | 5 | RM15.00 | RM16.00 | Rangkaian Maju |
| Jumlah | 45 | RM649.00 | RM655.00 | RM629.00 |

Dalam contoh ini, split vendor menghasilkan dua PO bernilai RM429 dan RM200. Bezanya RM20 berbanding tawaran lengkap termurah daripada satu vendor. Butang pilihan termurah memilih harga terendah bagi setiap SKU dan menggunakan tempoh penghantaran sebagai pemutus seri.

### 5.4 Penerimaan barang

Staff atau Admin membuka PO yang masih berbaki dan memasukkan nombor invois, tarikh, kuantiti diterima dan harga invois. Satu GRN boleh merangkumi beberapa produk daripada PO yang sama.

Sistem memaparkan semakan WAC sebelum pengesahan. Penerimaan separa dibenarkan dan baki PO kekal untuk penghantaran seterusnya. Pengesahan terikat pada pengguna, butiran penerimaan dan keadaan semasa. Jika semakan berubah atau tamat tempoh, sistem meminta semakan semula.

Jika nilai invois bersama baki pesanan semua vendor melebihi had PR, Manager boleh menyemak tambahan bajet pada PR dengan memberikan sebab. Stok dan kos dikemas kini bersama dalam satu transaksi database selepas pengesahan.

### 5.5 Stok keluar

Staff atau Admin memilih produk, memasukkan kuantiti dan tujuan, kemudian menyimpan transaksi. Flask menyemak peranan serta baki terkini. Pengeluaran yang melebihi baki ditolak.

Contoh, jika baki 50 unit dan 5 unit dikeluarkan, baki menjadi 45. WAC seunit kekal. Transaksi merekod siapa yang melakukan pengeluaran dan tujuannya.

### 5.6 Kiraan dan Stock Adjustment

```mermaid
flowchart TD
    A["Staff buka borang dan kira produk fizikal"] --> B["Masukkan kiraan dan sebab perbezaan"]
    B --> C{"Semua sepadan?"}
    C -->|"Ya"| D["Kiraan sepadan direkod"]
    C -->|"Ada beza"| E["Manager semak"]
    E -->|"Pulang"| A
    E -->|"Tolak"| F["Permohonan ditolak"]
    E -->|"Lulus"| G{"Stok atau pergerakan berubah?"}
    G -->|"Ya"| H["Manager pulangkan untuk kira semula"]
    G -->|"Tidak"| I["Simpan pelarasan dan audit bersama"]
```

Staff boleh memasukkan beberapa produk dalam satu kiraan. Ruang kosong bermaksud produk tidak disertakan. Nilai sifar bermaksud produk telah dikira dan tiada unit. Sebab diperlukan bagi setiap produk yang mempunyai perbezaan.

Manager membuat satu keputusan untuk keseluruhan permohonan. Sistem memeriksa baki dan pergerakan terkini sebelum kelulusan. Jika berlaku pergerakan sejak borang dibuka, termasuk baki yang berubah kemudian kembali kepada nilai asal, kelulusan ditahan sehingga kiraan disemak semula.

Setiap beza yang diluluskan menjadi pergerakan IN atau OUT dengan rujukan ADJ. Semua baris yang diluluskan disimpan dalam satu transaksi. Sejarah kiraan dan keputusan menyimpan identiti pengguna.

### 5.7 Transaksi dan laporan

Halaman Transaksi menyokong carian SKU, produk, invois, sebut harga serta rujukan PR, PO, GRN dan ADJ. Penapis termasuk produk, jenis pergerakan, pengguna, pembekal, kategori dan tarikh. Halaman keputusan memaparkan sehingga 10 rekod.

Admin dan Manager boleh melihat laporan serta mengeksport CSV bulanan, stok rendah dan transaksi. Paparan vendor dan harga invois bergantung pada rekod yang wujud.

## 6. Pengiraan WAC dan pelarasan

WAC bagi penerimaan dikira apabila stok masuk disahkan.

```text
WAC baharu =
  (stok lama × WAC lama + kuantiti diterima × harga invois)
  ÷ (stok lama + kuantiti diterima)
```

Contoh NET-001:

| Keadaan | Kuantiti | Nilai stok | WAC seunit |
|---|---:|---:|---:|
| Sebelum penerimaan | 50 | RM625.00 | RM12.5000 |
| Terima 20 unit pada RM11.80 | 70 | RM861.00 | RM12.3000 |
| Terima 10 unit lagi pada RM11.80 | 80 | RM979.00 | RM12.2375 |

Website memaparkan dua tempat perpuluhan. Database menyimpan ketepatan tambahan untuk pengiraan seterusnya. Stok keluar dan pelarasan biasa mengekalkan WAC seunit.

Jika terdapat lebihan stok dan WAC semasa sifar, Manager memasukkan kos yang sudah disemak. Nilai itu menjadi WAC untuk keseluruhan baki produk selepas pelarasan. Harga dan asal kos perlu disemak sebelum kelulusan kerana ia mempengaruhi nilai inventori.

Penerimaan diproses mengikut urutan disahkan. Tarikh penerimaan terdahulu ialah rujukan dan tidak mengira semula semua pergerakan lama secara retrospektif.

## 7. Reka bentuk database

Skema semasa mengandungi 20 jadual.

| Kumpulan | Jadual | Fungsi |
|---|---|---|
| Inventori | `categories` | Kategori produk. |
| Inventori | `products` | SKU, nama, kategori, baki, WAC dan paras pesanan. |
| Inventori | `suppliers` | Maklumat pembekal. |
| Inventori | `users` | Akaun, password hash, peranan dan status aktif. |
| Inventori | `user_sessions` | Session aktif dan masa tamat, untuk membatalkan akses selepas logout. |
| Inventori | `stock_movements` | Pergerakan IN dan OUT serta sejarah kos. |
| Arkib lama | `quotations`, `quotation_offers` | Pesanan dan tawaran satu produk daripada versi lama. |
| Pembelian | `purchase_requests`, `request_items` | PR, kelulusan, bajet dan produk dimohon. |
| Pembelian | `vendor_quotes`, `vendor_prices` | Quotation dan harga setiap SKU bagi vendor. |
| Pembelian | `purchase_orders`, `order_items` | PO mengikut vendor dan baris produknya. |
| Pembelian | `goods_receipts`, `receipt_movements` | GRN dan kaitan kepada transaksi stok. |
| Pembelian | `purchase_events` | Sejarah tindakan PR. |
| Kiraan | `stock_counts`, `stock_count_items` | Kiraan, baki rujukan dan produk yang dikira. |
| Kiraan | `stock_count_events` | Sejarah kiraan dan keputusan Manager. |

### ERD ringkas

```mermaid
erDiagram
    categories ||--o{ products : mengelaskan
    users ||--o{ user_sessions : mempunyai
    products ||--o{ stock_movements : mempunyai
    users ||--o{ stock_movements : merekod
    suppliers o|--o{ stock_movements : membekal
    users ||--o{ purchase_requests : memohon
    purchase_requests ||--|{ request_items : mengandungi
    products ||--o{ request_items : dimohon
    purchase_requests ||--o{ vendor_quotes : mempunyai
    suppliers ||--o{ vendor_quotes : menawarkan
    vendor_quotes ||--|{ vendor_prices : menyenaraikan
    request_items ||--o{ vendor_prices : dinilai
    vendor_quotes ||--o| purchase_orders : dipilih
    purchase_orders ||--|{ order_items : mengandungi
    products ||--o{ order_items : dipesan
    purchase_orders ||--o{ goods_receipts : diterima
    goods_receipts ||--|{ receipt_movements : menghubungkan
    stock_movements ||--o| receipt_movements : dicatat
    purchase_requests ||--o{ purchase_events : diaudit
    users ||--o{ stock_counts : mengira
    stock_counts ||--|{ stock_count_items : mengandungi
    products ||--o{ stock_count_items : dikira
    stock_movements o|--o| stock_count_items : pelarasan
    stock_counts ||--o{ stock_count_events : diaudit
    products ||--o{ quotations : arkib
    quotations ||--o{ quotation_offers : mempunyai
    suppliers ||--o{ quotation_offers : menawarkan
```

Primary key mengenal pasti satu rekod. Foreign key menghubungkan rekod dengan jadual lain. Unique constraint mengelakkan nilai tertentu berulang, seperti SKU. `request_key` membantu mengelakkan borang yang sama disimpan dua kali.

Stok dan rekod pergerakan disimpan menggunakan transaksi MySQL. Jika operasi gagal sebelum commit, rollback membatalkan perubahan dalam transaksi itu.

## 8. Aliran kod menggunakan NET-001

Katakan pengguna membuka `/products`.

1. Browser menghantar permintaan ke Flask.
2. Flask membaca session, mencari pengguna aktif dan menyemak identiti.
3. Route `products()` dalam `app.py` membina penapis dan menjalankan query berparameter.
4. Query membaca `products` dan menggunakan JOIN untuk mendapatkan nama kategori daripada `categories`.
5. Flask menghantar senarai hasil kepada `templates/products.html`.
6. Jinja membina baris HTML dan browser memaparkan SKU NET-001, nama, WAC serta baki.

Untuk stok keluar, `inventory.py` mengunci produk, menyemak baki lalu menyimpan movement dan baki baharu sebelum commit. Untuk stok masuk daripada PO, `receiving.py` mengesahkan semula penghantaran dan menggunakan fungsi pergerakan stok.

### Contoh SQL untuk belajar

Query ini boleh dibaca dan dicuba pada database demo melalui Workbench.

```sql
SELECT p.sku, p.product_name, c.category_name,
       p.current_stock, p.reorder_level, p.unit_cost
FROM products AS p
JOIN categories AS c ON c.category_id = p.category_id
WHERE p.sku = 'NET-001';
```

Query berikut menunjukkan pergerakan dan baki selepas transaksi apabila data tersebut direkodkan.

```sql
SELECT m.movement_id, m.movement_date, m.movement_type,
       m.quantity, m.reference_no, m.balance_after
FROM stock_movements AS m
JOIN products AS p ON p.product_id = m.product_id
WHERE p.sku = 'NET-001'
ORDER BY m.movement_id;
```

## 9. Keselamatan aplikasi

Authentication menjawab siapa pengguna. Authorization menjawab apa yang pengguna itu dibenarkan buat.

Selepas login berjaya, Flask menyimpan `user_id`, tag dan token session dalam cookie yang ditandatangani. Server menyimpan cap token dan masa tamat dalam `user_sessions`. Pada permintaan berikutnya, Flask menyemak session, akaun aktif dan peranan dalam database. Logout membatalkan session itu di server. Kata laluan disimpan sebagai hash. Menukar kata laluan menyebabkan tag session lama tidak lagi sepadan.

Antara kawalan yang dilaksanakan dalam kod:

- Semakan peranan di server untuk tindakan seperti stok keluar, keputusan Manager dan pengurusan akaun.
- Query berparameter untuk input pengguna.
- CSRF token bagi permintaan yang mengubah data.
- Jinja autoescape untuk output teks, serta validasi input.
- Konfigurasi rahsia dalam fail persekitaran yang dikecualikan daripada Git.
- Akaun aplikasi MySQL dengan hak mengikut jadual, bukannya akaun root untuk operasi harian.
- Semakan versi rekod, kunci unik, transaksi dan row lock untuk mengurangkan konflik.

Cara semak authorization dengan selamat menggunakan data demo:

1. Login sebagai **Manager** dan cuba buka `/stok-keluar`. Server sepatutnya memaparkan 403 kerana peranan itu tiada akses.
2. Login sebagai **Staff** dan buka borang stok keluar. Pengguna boleh merekod pengeluaran dalam had baki.
3. Login sebagai **Admin** dan buka halaman pengurusan pengguna. Semak bahawa borang menerima input yang sah dan tidak memaparkan password hash.

Ini ialah senarai kawalan dan cara semak, bukan laporan audit keselamatan menyeluruh. Sebelum deployment production, semakan defensif berasaskan OWASP, pembaikan, ujian sebenar dan semakan manusia masih diperlukan. HTTPS, tetapan server, hak fail, kemas kini dan pemulihan backup juga perlu disemak.

## 10. Persediaan dan penggunaan

### Jalankan demo Windows

1. Pastikan Python 3.13 dan MySQL Server 8.4 tersedia. Jika lokasi MySQL berlainan, konfigurasi `STOCKWISE_MYSQL_BIN` perlu menunjuk ke folder bin MySQL.
2. Buka folder projek dan double-click `run.cmd`.
3. Buka `http://127.0.0.1:5000/` pada komputer yang menjalankan aplikasi.
4. Akaun dan kata laluan demo awal dijana dalam `.stockwise/akses-demo.txt`. Jika kata laluan sudah ditukar, gunakan kata laluan terkini.
5. Log masuk dengan peranan yang sesuai. Data demo disimpan pada komputer dan kekal antara sesi.

MySQL demo menggunakan port 3384 dan data di `.stockwise/mysql`. Pelancar biasa membuka Flask pada localhost. Akses telefon melalui Wi-Fi yang pernah disediakan dalam sesi pembangunan menggunakan proses LAN dan tetapan firewall berasingan. IP boleh berubah dan akses tersebut perlu disemak semula selepas restart atau pertukaran rangkaian. Akses demo melalui HTTP pada Wi-Fi tidak menyulitkan trafik, jadi gunakan rangkaian yang dipercayai serta akaun demo.

Untuk menjalankan aplikasi demo pada port lain:

```powershell
.\run.cmd --port 5050
```

Fail `.env`, `.stockwise`, kata laluan dan backup perlu disimpan secara peribadi. Konfigurasi demo adalah untuk pembangunan tempatan. Panduan sambungan MySQL asal terdapat dalam `docs/mysql-setup.md`.

## 11. Pelan pengujian

Jalankan ujian integrasi selepas demo disediakan:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Ujian membuat database sementara tersendiri pada instance demo dan membersihkannya selepas selesai. Semakan akhir pada 20 Disember 2026 melaporkan 24 ujian lulus, termasuk semakan session dan akses. Status itu merujuk larian tersebut dan perlu dijalankan semula jika kod berubah.

| Senario | Hasil yang dijangka |
|---|---|
| Login betul dan salah | Akaun aktif boleh masuk; login salah ditolak. |
| Akses Manager ke stok keluar | Server menolak dengan 403. |
| Stok keluar melebihi baki | Ditolak dan baki kekal. |
| Dua stok keluar serentak | Baki tidak menjadi negatif. |
| PR dan vendor | Dua keputusan Manager diperlukan sebelum PO pembelian baharu. |
| Split vendor | Satu PO dijana bagi setiap vendor terpilih. |
| Penerimaan separa | GRN disimpan, baki PO kekal dan WAC dikira. |
| Harga melebihi bajet | Penerimaan ditahan sehingga had yang sesuai diluluskan. |
| Kiraan multi-item | Satu keputusan Manager mengemas kini semua beza bersama. |
| Stok bergerak sebelum kelulusan kiraan | Kelulusan ditahan dan kiraan perlu disemak semula. |
| Kiraan sepadan | Rekod kiraan disimpan tanpa movement pelarasan. |
| Ralat ketika transaksi database | Perubahan separa dibatalkan melalui rollback. |

Pengguna telah mencuba Stock Adjustment secara manual dan melaporkan stok berubah serta transaksi ADJ dipaparkan. Pengguna juga melaporkan flow apabila stok berubah sebelum kelulusan berfungsi. Butiran hasil manual tidak direkod sebagai laporan ujian formal.

## 12. Skrip final demo

Gunakan akaun dan data demo. Rekod yang dibuat semasa demo mengubah database demo, jadi semak baki sebenar sebelum menggunakan angka contoh.

1. **Pembukaan.** Terangkan masalah inventori dan tunjuk Dashboard, produk rendah serta pergerakan bulanan.
2. **Staff.** Login dan hantar PR tiga produk melalui contoh yang disediakan. Catat nombor PR.
3. **Manager.** Semak dan luluskan PR serta bajet.
4. **Admin.** Masukkan quotation Rangkaian Maju dan Peralatan Sinar. Tunjuk satu pilihan vendor dan pilihan split, kemudian hantar cadangan.
5. **Manager.** Semak dan luluskan pilihan. Tunjuk dua PO yang dijana.
6. **Staff.** Terima sebahagian barang pada satu PO. Tunjuk invois, kiraan WAC, GRN dan baki PO. Terima baki kemudian jika masa mengizinkan.
7. **Staff.** Rekod satu stok keluar dan buka Transaksi untuk menunjukkan pengguna, kuantiti serta baki.
8. **Staff dan Manager.** Tunjuk kiraan fizikal, sebab perbezaan, kelulusan dan rujukan ADJ.
9. **Penutup.** Tunjuk laporan atau CSV dan terangkan Browser → Flask → MySQL serta semakan peranan.

Untuk demo keadaan stok berubah, buat satu kiraan yang berbeza, rekod stok keluar bagi SKU tersebut sebelum kelulusan, kemudian tunjuk mesej Manager dan tindakan pulangkan untuk kira semula.

## 13. Backup, pemulihan dan perkara terbuka

Jalankan backup demo dengan arahan:

```powershell
.\.venv\Scripts\python.exe backup.py
```

Skrip menyimpan fail SQL dalam `.stockwise/backups`, mengimportnya ke skema sementara dan menyemak baki dengan sejarah pergerakan. Ia turut menyemak kuantiti penerimaan PO. Backup baharu membatalkan session apabila dipulihkan supaya session lama tidak aktif semula. Backup terdahulu mungkin belum mempunyai arahan ini. Fail backup mengandungi data akaun dan perlu dilindungi.

Untuk pemulihan sebenar, gunakan salinan backup yang dipilih dengan akaun pentadbir MySQL dan import ke skema kosong. Sahkan hubungan, baki dan transaksi pada salinan itu sebelum menggunakannya. Jangan menimpa database yang masih diperlukan tanpa backup dan keputusan yang jelas.

Perkara yang perlu dilengkapkan sebelum penyerahan akhir:

- Semak semula dokumentasi dan jalankan ujian pada versi kod yang akan dipersembahkan.
- Buat security review yang direkod dengan tahap risiko, pembaikan dan pengesahan manusia jika disasarkan untuk production.
- Latih peranan dan sediakan data demo serta akaun yang boleh diakses semasa presentation.
- Semak repository dan rahsia sebelum menyediakan GitHub. Semasa dokumentasi ini disediakan, fail projek masih belum mempunyai commit pertama.
- Tentukan penambahbaikan yang berada di luar skop final demo secara berasingan.

## 14. Glosari dan latihan

| Istilah | Penerangan ringkas |
|---|---|
| Route | Laluan URL yang dikendalikan oleh Flask. |
| Session | Data yang membantu aplikasi mengenal pengguna antara permintaan. |
| Cookie | Data kecil yang disimpan oleh browser dan dihantar kepada server. |
| Parameterized query | Cara menghantar nilai input secara berasingan daripada struktur SQL. |
| CSRF | Risiko permintaan perubahan dibuat melalui sesi pengguna tanpa niatnya. |
| XSS | Risiko input dipaparkan sebagai kod yang berjalan dalam browser. |
| Commit | Mengesahkan perubahan transaksi database. |
| Rollback | Membatalkan perubahan transaksi yang belum disahkan. |
| Row lock | Kunci pada rekod supaya perubahan serentak dapat diurus. |
| Seed data | Data contoh untuk mengisi database awal. |
| Pagination | Membahagikan hasil kepada beberapa halaman. |

Latihan pembelajaran:

1. Cari fungsi `products()` dalam `app.py` dan kenal pasti bahagian JOIN serta `render_template`.
2. Ikuti satu rekod NET-001 daripada `products` ke halaman Produk.
3. Terangkan mengapa stok keluar perlu menyemak peranan dan baki pada server.
4. Guna contoh WAC dalam bahagian 6 untuk mengira semula RM12.30.
5. Buka `adjustments.py` dan cari semakan pergerakan sebelum Manager meluluskan kiraan.
6. Bandingkan stok semasa dengan jumlah movement IN dan OUT menggunakan database demo.
