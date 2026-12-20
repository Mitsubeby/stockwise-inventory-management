# StockWise MySQL

## Versi demo lengkap

Jalankan `run.cmd`. Pelayan MySQL demo mendengar pada `127.0.0.1:3384` dengan schema `stockwise_db`. Dalam MySQL Workbench, cipta sambungan TCP/IP dengan alamat dan port ini. Gunakan akaun aplikasi dalam `.stockwise/local.env` untuk semakan data. Akaun demo di `.stockwise/akses-demo.txt` digunakan untuk login website.

Pemasangan baharu menggunakan `data/schema.sql`, `data/permissions.sql` dan `data/seed_data.sql`. Pelancar menaik taraf demo sedia ada dengan `schema.sql`, `upgrade.sql` dan `permissions.sql` sekali sahaja. Baki dan kos sedia ada menjadi asas WAC. Invois dan WAC lama yang tiada rekod asal kekal NULL.

## Jejak dari permintaan ke inventori

1. `purchase_requests` menyimpan pemohon, tujuan, bajet, pelulus PR, pencadang vendor dan pelulus akhir. `request_items` menyimpan kuantiti setiap produk. `purchase_events` menyimpan tindakan, pelaku, peranan dan masa.
2. `vendor_quotes` menyimpan satu sebut harga setiap vendor bagi satu PR. `vendor_prices` menyimpan harga bagi setiap produk yang ditawarkan. Admin memilih satu vendor bagi setiap SKU pada `request_items`.
3. Selepas kelulusan kedua, `purchase_orders` dan `order_items` menyimpan satu PO bagi setiap vendor terpilih. Harga dan kuantiti pesanan disalin semasa kelulusan.
4. `goods_receipts` menyimpan satu nota penerimaan bagi setiap penghantaran yang disahkan. `receipt_movements` mengaitkannya dengan satu rekod `stock_movements` bagi setiap SKU yang sampai. `products` menyimpan baki dan WAC terkini. Kunci unik `request_key` mengelakkan borang yang sama disimpan dua kali.
5. `quotations` dan `quotation_offers` mengekalkan pesanan satu produk sebelum pengenalan PR. Rekod stok pembukaan, transaksi lama dan stok keluar tiada ID GRN.

Untuk menyemak perubahan NET-001 dalam Workbench, jalankan query ini. Keputusan menunjukkan WAC dengan empat tempat perpuluhan untuk latihan, manakala paparan web menggunakan dua.

```sql
SELECT m.movement_id, m.movement_type, po.pr_id, po.po_id, g.grn_id, m.quote_id,
       m.invoice_no, m.quantity,
       m.purchase_unit_cost, ROUND(m.wac_before, 4) AS wac_awal,
       ROUND(m.wac_after, 4) AS wac_baharu, m.balance_after
FROM stockwise_db.stock_movements m
JOIN stockwise_db.products p ON p.product_id = m.product_id
LEFT JOIN stockwise_db.receipt_movements x ON x.movement_id = m.movement_id
LEFT JOIN stockwise_db.goods_receipts g ON g.grn_id = x.grn_id
LEFT JOIN stockwise_db.purchase_orders po ON po.po_id = g.po_id
WHERE p.sku = 'NET-001'
ORDER BY m.movement_id;
```

## Sambungan asal pada port 3306

Akaun asal mempunyai akses baca terhad. Sebelum menggunakan sambungan itu untuk versi lengkap, buat backup dan semak skema dalam Workbench. Dengan akaun pentadbir MySQL, pilih `stockwise_db` sebagai skema aktif dan jalankan `data/schema.sql`, `data/upgrade.sql` kemudian `data/permissions.sql` mengikut urutan. Pastikan ada pengguna ADMIN aktif yang dibenarkan mengurus produk, pembekal dan pengguna. Kemudian jalankan `run.cmd --original --port 5050` untuk menggunakan `.env`. Mod ini menggunakan rekod dan akaun asal.

## Catatan pembelajaran terdahulu

Pangkalan data pembangunan ialah `stockwise_db` pada MySQL 8.4. Lima jadual InnoDB telah dicipta dan disemak dalam Workbench: `categories`, `products`, `suppliers`, `users` dan `stock_movements`.

Untuk halaman `/products`, baca `sku`, `product_name`, `unit_cost`, `current_stock` dan `reorder_level` daripada `products`. Dapatkan `category_name` dengan menyambungkan `products.category_id` kepada `categories.category_id`. SKU dan nama kategori masing-masing unik. Produk baharu bermula dengan baki sifar.

`data/products.json` digunakan sebagai sumber seed bagi 4 kategori dan 16 produk. Kuantiti positif daripada JSON menjadi movement `IN` dengan rujukan `OPENING-V1:<SKU>`. Akaun audit `seed@stockwise.invalid` dinyahaktifkan dan skrip mencari ID pengguna melalui e-mel. Pembekal pembukaan ialah `NULL` kerana sumber JSON tiada maklumat pembekal.

Prosedur `seed_opening_stock_v1` menyemak rujukan pembukaan sedia ada sebelum menambah movement. Ia menggunakan kunci bernama untuk menyusun larian seed serentak dan menyimpan movement serta kemas kini baki dalam satu transaksi.

Disahkan dalam Workbench selepas dua panggilan prosedur: 13 movement pembukaan, 291 unit pembukaan dan 291 unit dalam baki produk. Semakan JOIN bagi semua 16 SKU mengesahkan ketiga-tiga nilai kuantiti sepadan bagi setiap produk. Tiga SKU dengan baki sifar tiada movement pembukaan.

Route `/products` dalam `app.py` kini membaca MySQL melalui `mysql-connector-python` dan memuatkan konfigurasi tempatan daripada `.env` melalui `python-dotenv`. Akaun `stockwise_app` mempunyai akses SELECT kepada `products` dan `categories`. Selepas Flask dimulakan semula, halaman memaparkan 16 produk dan mengembalikan HTTP 200.

## Serahan untuk chat website sebelum naik taraf

- `/products` sudah memaparkan SKU, nama, kategori dan baki. Kategori datang daripada JOIN `products.category_id = categories.category_id`. Produk aktif dengan baki sifar masih dipaparkan.
- `/dashboard` sudah membaca dua query dalam `app.py` dan hantar hasilnya ke `templates/dashboard.html`. Simpan perubahan UI dalam fail bernama tepat `dashboard.html`. Salinan `dashbaord.html` masih ada dan tidak digunakan oleh route.
- `kpi` ialah satu baris dengan `produk_aktif` (16), `stok_rendah` (4), `stok_habis` (3) dan `nilai_inventori` (RM5,999.80). Tiga kiraan produk menapis produk aktif. Stok rendah bermaksud baki positif yang tidak melebihi paras pesanan semula. Nilai inventori menjumlahkan baki kali kos unit untuk semua produk. Format RM dibuat dalam template.
- `nilai_kategori` ialah senarai baris dengan `category_name` dan `nilai_inventori`, disusun ikut nilai menurun. Nilai yang disahkan ialah Networking RM1,997.00, Safety RM1,525.60, IT equipment RM1,396.40 dan Office RM1,080.80. Pengguna sudah semak empat kad dan senarai kategori dalam browser.
- Query pergerakan bulanan dan transaksi terkini sudah diuji dalam Workbench. Ringkasan bulan `2026-12` menunjukkan 291 unit masuk dan 0 unit keluar. Untuk transaksi terkini, JOIN produk dan susun ikut `movement_date DESC, movement_id DESC`. Kedua-dua bahagian ini masih belum disambung ke dashboard. Sebelum Flask boleh membacanya, tambah akses SELECT pada `stock_movements` untuk akaun aplikasi.
- Fail SQL yang disimpan kini berada di `data/seed_data.sql` dan `data/analytics_queries.sql`.

## Checkpoint login Flask — 12 Disember 2026

Ujian manual mengesahkan login akaun aktif dengan kata laluan betul berjaya (200). Kata laluan salah dan akaun tidak aktif dengan kata laluan betul masing-masing ditolak (401). Akaun ujian diaktifkan semula. Selepas login, /siapa-saya membaca user_id daripada session pada permintaan seterusnya (200). Selepas POST /logout, /siapa-saya memaparkan “Belum log masuk” (401). Kawalan akses Admin/Staff untuk stok keluar ialah checkpoint berasingan.
