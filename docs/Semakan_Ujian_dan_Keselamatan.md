# StockWise — Semakan ujian dan keselamatan

Tarikh semakan 20 Disember 2026. Skop ialah kod aplikasi StockWise, aliran demo pada komputer dan Wi-Fi tempatan, ujian integrasi serta pakej Python yang dipasang dalam persekitaran projek. Keadaan keselamatan boleh berubah apabila kod, pakej atau persekitaran berubah.

Semakan ini menggunakan OWASP Top 10:2025 sebagai panduan untuk kawalan akses, konfigurasi, suntikan, integriti data dan komponen. Rujukan utama termasuk [OWASP Top 10 2025](https://top10.owasp.org/2025/0x00_2025-Introduction/) dan [Broken Access Control](https://top10.owasp.org/2025/A01_2025-Broken_Access_Control/).

## Hasil ujian

| Semakan | Hasil |
|---|---|
| Ujian integrasi | 24 ujian lulus pada skema MySQL sementara. |
| Stok, WAC dan PO | Ujian penerimaan separa, pecahan vendor, bajet, transaksi serentak dan rollback lulus. |
| Stock Adjustment | Ujian multi-item, perubahan stok sebelum kelulusan dan WAC sifar lulus. |
| Akses peranan | Ujian penolakan peranan, pemilikan PR dan perubahan peranan lulus. |
| Login, logout dan session | Ujian CSRF, session tamat, salinan session selepas logout dan penyahaktifan akaun lulus. |
| Input | Ujian login dengan input menyerupai SQL injection ditolak. Paparan teks melalui Jinja diuji pada nama produk. |
| Pakej Python | Semakan OSV terhadap 12 pakej terpasang selepas naik taraf pip tidak menemui padanan advisory. Semakan ini bergantung pada data OSV pada masa larian. |
| Backup | Backup dipulihkan dalam skema sementara dan semakan baki serta penerimaan PO berjaya. |
| Session dalam backup | Pemulihan daripada backup semasa satu session aktif menghasilkan sifar session dalam salinan, sementara session asal kekal sah. |
| Akses sebenar | Login, dashboard, halaman Kiraan stok dan logout disahkan pada alamat localhost dan alamat Wi-Fi menggunakan akaun demo. |

Ujian automatik dijalankan dengan `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. Ujian mencipta skema sementara. Semakan akses sebenar tidak merekod transaksi stok baharu.

## Penemuan dan tindakan

Tahap risiko di bawah ialah penilaian untuk konteks demo tempatan dan juga menyatakan kesannya jika pendedahan diperluas.

### S1 — Session yang disalin boleh digunakan selepas logout

**Risiko asal tinggi jika cookie dicuri. Status diperbaiki dan diuji.**

Sebelum pembaikan, logout membersihkan cookie browser, tetapi server tiada rekod yang membatalkan session tersebut. Cookie salinan boleh terus digunakan sehingga luput atau keadaan akaun berubah.

Session sekarang mempunyai rekod server dalam jadual `user_sessions`. Logout memadam rekod session semasa. Penyahaktifan akaun dan pertukaran kata laluan membuang session pengguna tersebut. Session mempunyai had masa lapan jam dan akaun aktif serta peranan masih diperiksa pada permintaan seterusnya.

Ujian menggunakan salinan cookie mengesahkan akses ditolak selepas logout. Ujian tambahan mengesahkan cookie akaun yang dinyahaktifkan kekal ditolak selepas akaun diaktifkan semula. Session lama sebelum naik taraf memerlukan login semula.

Backup baharu menyertakan arahan untuk memadam session apabila backup diimport, supaya pemulihan tidak mengaktifkan semula session lama. Backup yang dibuat sebelum perubahan ini tidak mempunyai perlindungan tersebut dan perlu dikendalikan dengan teliti.

### S2 — Versi pip 25.2 mempunyai advisory

**Risiko sederhana bagi pemasangan pakej daripada sumber tidak dipercayai. Status alat dalam persekitaran semasa diperbaiki dan disemak semula.**

OSV mengembalikan beberapa advisory untuk `pip 25.2`, termasuk [GHSA-4xh5-x5gv-qwph](https://osv.dev/vulnerability/GHSA-4xh5-x5gv-qwph) dan [GHSA-qwm4-qh6w-59xr](https://osv.dev/vulnerability/GHSA-qwm4-qh6w-59xr). Advisory itu berkaitan dengan operasi pemasangan pakej dalam keadaan tertentu. Ia tidak membuktikan sistem telah diserang.

Pip dalam `.venv` dinaik taraf kepada `26.3.1`. Semakan OSV terhadap pakej Python terpasang dijalankan semula dan tidak mengembalikan padanan. `pip check` melaporkan kebergantungan yang dipasang konsisten. Pelancar kini menaik taraf pip apabila mencipta persekitaran baharu. Versi dan advisory perlu disemak semula pada masa depan.

### S3 — Akses telefon menggunakan HTTP pada Wi-Fi

**Risiko tinggi pada rangkaian yang tidak dipercayai. Status masih terbuka.**

Server demo turut mendengar pada alamat Wi-Fi komputer. HTTP tidak menyulitkan trafik dan cookie session untuk akses HTTP tidak mempunyai atribut Secure. Rangkaian Wi-Fi semasa ditandakan Public oleh Windows. Peraturan firewall terdahulu mengehadkan alamat dan port, tetapi peranti dalam subnet yang dibenarkan masih perlu dianggap sebahagian daripada permukaan akses.

Gunakan akaun dan data demo pada rangkaian yang dipercayai. Untuk penggunaan sebenar atau akses awam, sediakan HTTPS, tetapkan Secure cookie dan semak konfigurasi rangkaian serta server. Akses telefon dikekalkan kerana ia telah diminta dan sedang digunakan untuk demo. Akses boleh dimatikan apabila tidak diperlukan.

### S4 — Login belum mempunyai had cubaan

**Risiko sederhana untuk localhost, meningkat apabila aplikasi terdedah pada rangkaian. Status masih terbuka.**

Kod login menyemak kata laluan dan mengembalikan mesej kegagalan umum. Semakan tidak menemui mekanisme had cubaan login, alert atau pemantauan keselamatan khusus untuk cubaan berulang.

Sebelum digunakan oleh pengguna sebenar, reka dan uji kawalan cubaan yang sesuai, dengan mengambil kira beberapa pengguna di rangkaian yang sama dan pemulihan akses. Jangan anggap kawalan ini telah dilaksanakan.

### S5 — Pengesahan manusia dan ujian keselamatan menyeluruh

**Risiko bergantung pada persekitaran deployment. Status masih terbuka.**

Semakan ini meliputi bahagian kod dan ujian yang dinyatakan. Ia tidak menggantikan semakan manusia bebas, penetration test, penilaian menyeluruh komponen JavaScript, semakan konfigurasi production atau pengesahan menyeluruh terhadap setiap kategori OWASP.

## Kawalan yang diperiksa

- Peranan diperiksa di Flask untuk operasi sensitif. Ujian Manager membuka stok keluar mendapat penolakan. Staff hanya boleh membuka PR sendiri.
- Borang yang mengubah data menggunakan perlindungan CSRF. Ujian token hilang menghasilkan penolakan.
- Query input pengguna pada laluan yang diperiksa menggunakan parameter. Jinja autoescape mengekalkan input sebagai teks pada paparan yang diuji.
- Baki dan movement disimpan dalam transaksi. Ujian konflik dan kegagalan semasa penulisan memeriksa rollback.
- Fail `.env` dan folder `.stockwise`, termasuk akaun demo dan backup, dipadankan oleh `.gitignore`. Semakan GitHub penuh termasuk fail lain masih perlu dilakukan sebelum commit atau penerbitan.
- Server Flask demo pada localhost dan Wi-Fi serta MySQL pada localhost dikenal pasti. Tiada penilaian menyeluruh firewall atau peranti lain di rangkaian dibuat.
- Password hash disimpan pada akaun pengguna. Semakan ini tidak mengesahkan semua keperluan pengurusan identiti untuk production.

## Backup dan perubahan data

Backup sebelum migrasi session disahkan melalui pemulihan dalam skema sementara. Selepas naik taraf, backup baharu juga dipulihkan dan disemak. Sebelum dan selepas migrasi, demo mempunyai 16 produk dengan jumlah 591 unit, 25 movement, satu PR dan satu rekod kiraan. Angka ini ialah snapshot ketika semakan dan boleh berubah apabila demo digunakan.

Migrasi menambah jadual `user_sessions` dan akses aplikasi yang diperlukan. Tiada commit atau penerbitan GitHub dilakukan dalam semakan ini.

## Sebelum production

HTTPS dan konfigurasi cookie, kawalan cubaan login, konfigurasi server, perisian dan hak fail, pengendalian rahsia, pemantauan, pemulihan backup, semakan manusia serta ujian keselamatan sebenar perlu diselesaikan dan disahkan. Keputusan demo dan ujian automatik tidak menjamin aplikasi selamat untuk deployment awam.
