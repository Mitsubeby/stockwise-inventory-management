# StockWise

## Belajar sambil membina

- Bimbing dalam BM santai, satu langkah kecil pada satu masa. Bila sesuatu ciri melibatkan keselamatan, terangkan satu konsep yang berkaitan, tunjuk aplikasinya dalam StockWise dan beri cara semak hasilnya.
- Untuk borang stok keluar, gunakan contoh autentikasi (siapa yang log masuk) dan autorisasi (siapa yang dibenarkan merekod stok keluar). Semak peranan pada server dan uji bahawa peranan tanpa akses ditolak.

## Keselamatan aplikasi

- Gunakan query berparameter untuk input pengguna dalam SQL. Untuk XSS, kekalkan autoescape Jinja dan paparkan input sebagai teks. Untuk CSRF, lindungi borang dan permintaan yang mengubah data.
- Hadkan akses kepada maklumat peribadi dan lindungi kelayakan seperti kata laluan, kunci API dan konfigurasi rahsia. Simpan rahsia melalui konfigurasi persekitaran, gunakan akses minimum dan elakkan mendedahkannya dalam Git, log atau paparan.
- Sebelum deploy ke production, semak HTTPS, permissions fail, kemas kini perisian dan konfigurasi server. Sediakan backup dan sahkan data boleh dipulihkan.
- Sebelum deploy ke production, buat semakan kod defensif berpandukan OWASP, rekod penemuan dan tahap risiko, baiki isu yang ditemui dan sahkan pembaikan dengan ujian. Sertakan semakan manusia dan ujian sebenar sebagai sebahagian daripada pengesahan.
