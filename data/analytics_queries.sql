SELECT sku, product_name, current_stock, reorder_level
FROM stockwise_db.products
WHERE is_active = TRUE
  AND current_stock > 0
  AND current_stock <= reorder_level
ORDER BY sku;

SELECT
    COUNT(*) AS produk_aktif,
    SUM(CASE
        WHEN current_stock > 0 AND current_stock <= reorder_level THEN 1
        ELSE 0
    END) AS stok_rendah,
    SUM(CASE
        WHEN current_stock = 0 THEN 1
        ELSE 0
    END) AS stok_habis
FROM stockwise_db.products
WHERE is_active = TRUE;

SELECT
    c.category_name,
    SUM(p.current_stock * p.unit_cost) AS nilai_inventori
FROM stockwise_db.products AS p
JOIN stockwise_db.categories AS c
    ON c.category_id = p.category_id
GROUP BY c.category_id, c.category_name
ORDER BY nilai_inventori DESC;

SELECT
    DATE_FORMAT(movement_date, '%Y-%m') AS bulan,
    movement_type AS jenis,
    COUNT(*) AS bilangan_rekod,
    SUM(quantity) AS jumlah_unit
FROM stockwise_db.stock_movements
GROUP BY bulan, jenis
ORDER BY bulan, jenis;

SELECT
    DATE_FORMAT(movement_date, '%Y-%m') AS bulan,
    SUM(CASE WHEN movement_type = 'IN' THEN quantity ELSE 0 END) AS unit_masuk,
    SUM(CASE WHEN movement_type = 'OUT' THEN quantity ELSE 0 END) AS unit_keluar
FROM stockwise_db.stock_movements
GROUP BY bulan
ORDER BY bulan;

SELECT
    m.movement_id,
    m.movement_date,
    p.sku,
    p.product_name,
    m.movement_type,
    m.quantity,
    m.reference_no
FROM stockwise_db.stock_movements AS m
JOIN stockwise_db.products AS p
    ON p.product_id = m.product_id
ORDER BY m.movement_date DESC, m.movement_id DESC
LIMIT 5;

SELECT
    COUNT(CASE WHEN is_active = TRUE THEN 1 END) AS produk_aktif,
    COUNT(CASE
        WHEN is_active = TRUE AND current_stock BETWEEN 1 AND reorder_level THEN 1
    END) AS stok_rendah,
    COUNT(CASE
        WHEN is_active = TRUE AND current_stock = 0 THEN 1
    END) AS stok_habis,
    COALESCE(SUM(current_stock * unit_cost), 0) AS nilai_inventori
FROM stockwise_db.products;