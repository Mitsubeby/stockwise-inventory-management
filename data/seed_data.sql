USE stockwise_db;

INSERT INTO users (name,email,password_hash,role,is_active)
VALUES ('Stok pembukaan','seed@stockwise.invalid','!','ADMIN',FALSE)
ON DUPLICATE KEY UPDATE email = users.email;

SET @products_json = '[
  {"sku": "NET-001", "product_name": "Kabel rangkaian Cat6", "category_name": "Networking", "unit_cost": "12.50", "current_stock": 50, "reorder_level": 15},
  {"sku": "NET-002", "product_name": "Router Wi-Fi", "category_name": "Networking", "unit_cost": "165.00", "current_stock": 4, "reorder_level": 5},
  {"sku": "NET-003", "product_name": "Switch rangkaian 8 port", "category_name": "Networking", "unit_cost": "89.00", "current_stock": 8, "reorder_level": 5},
  {"sku": "NET-004", "product_name": "Penyambung RJ45 (pek 10)", "category_name": "Networking", "unit_cost": "8.50", "current_stock": 0, "reorder_level": 10},
  {"sku": "IT-001", "product_name": "Tetikus USB", "category_name": "IT equipment", "unit_cost": "22.90", "current_stock": 32, "reorder_level": 10},
  {"sku": "IT-002", "product_name": "Papan kekunci USB", "category_name": "IT equipment", "unit_cost": "39.90", "current_stock": 14, "reorder_level": 8},
  {"sku": "IT-003", "product_name": "Kabel HDMI 2 meter", "category_name": "IT equipment", "unit_cost": "17.50", "current_stock": 6, "reorder_level": 6},
  {"sku": "IT-004", "product_name": "Hab USB-C", "category_name": "IT equipment", "unit_cost": "75.00", "current_stock": 0, "reorder_level": 4},
  {"sku": "SAF-001", "product_name": "Topi keselamatan", "category_name": "Safety", "unit_cost": "29.00", "current_stock": 25, "reorder_level": 8},
  {"sku": "SAF-002", "product_name": "Vest pantul cahaya", "category_name": "Safety", "unit_cost": "15.00", "current_stock": 35, "reorder_level": 10},
  {"sku": "SAF-003", "product_name": "Sarung tangan kerja", "category_name": "Safety", "unit_cost": "9.80", "current_stock": 7, "reorder_level": 12},
  {"sku": "SAF-004", "product_name": "Cermin mata keselamatan", "category_name": "Safety", "unit_cost": "11.50", "current_stock": 18, "reorder_level": 8},
  {"sku": "OFF-001", "product_name": "Kertas A4 (500 helai)", "category_name": "Office", "unit_cost": "14.90", "current_stock": 60, "reorder_level": 20},
  {"sku": "OFF-002", "product_name": "Fail dokumen", "category_name": "Office", "unit_cost": "5.60", "current_stock": 28, "reorder_level": 10},
  {"sku": "OFF-003", "product_name": "Label inventori (100 keping)", "category_name": "Office", "unit_cost": "7.50", "current_stock": 4, "reorder_level": 5},
  {"sku": "OFF-004", "product_name": "Pen marker kekal", "category_name": "Office", "unit_cost": "3.80", "current_stock": 0, "reorder_level": 10}
]
';

SELECT
    COUNT(*) AS jumlah_produk,
    COUNT(DISTINCT sku) AS sku_unik,
    COUNT(DISTINCT category_name) AS jumlah_kategori,
    SUM(opening_qty > 0) AS jumlah_movement_pembukaan,
    SUM(opening_qty) AS jumlah_unit_pembukaan
FROM JSON_TABLE(
    @products_json,
    '$[*]' COLUMNS (
        sku VARCHAR(30) PATH '$.sku',
        category_name VARCHAR(100) PATH '$.category_name',
        opening_qty INT PATH '$.current_stock'
    )
) AS p;

USE stockwise_db;

INSERT INTO categories (category_name)
SELECT DISTINCT src.category_name
FROM JSON_TABLE(
    @products_json,
    '$[*]' COLUMNS (
        category_name VARCHAR(100) PATH '$.category_name'
    )
) AS src
ON DUPLICATE KEY UPDATE category_name = categories.category_name;

INSERT INTO products (category_id, sku, product_name, unit_cost, reorder_level)
SELECT c.category_id, src.sku, src.product_name, src.unit_cost, src.reorder_level
FROM JSON_TABLE(
    @products_json,
    '$[*]' COLUMNS (
        sku VARCHAR(30) PATH '$.sku',
        product_name VARCHAR(150) PATH '$.product_name',
        category_name VARCHAR(100) PATH '$.category_name',
        unit_cost DECIMAL(12,2) PATH '$.unit_cost',
        reorder_level INT UNSIGNED PATH '$.reorder_level'
    )
) AS src
JOIN categories AS c ON c.category_name = src.category_name
ON DUPLICATE KEY UPDATE sku = products.sku;

SELECT
    (SELECT COUNT(*) FROM categories) AS jumlah_kategori,
    COUNT(*) AS jumlah_produk,
    SUM(current_stock) AS jumlah_baki
FROM products;

USE stockwise_db;

DROP PROCEDURE IF EXISTS seed_opening_stock_v1;

DELIMITER $$

CREATE PROCEDURE seed_opening_stock_v1()
BEGIN
    DECLARE v_user_id INT UNSIGNED;
    DECLARE v_lock INT DEFAULT 0;
    DECLARE v_inserted INT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        DROP TEMPORARY TABLE IF EXISTS pending_opening_v1;
        IF v_lock = 1 THEN
            DO RELEASE_LOCK('stockwise_db.seed_opening_stock_v1');
        END IF;
        RESIGNAL;
    END;

    IF @products_json IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Jalankan semula SET @products_json dalam tab ini';
    END IF;

    SELECT GET_LOCK('stockwise_db.seed_opening_stock_v1', 10) INTO v_lock;
    IF COALESCE(v_lock, 0) <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Gagal mendapatkan kunci seed';
    END IF;

    START TRANSACTION;

    SET v_user_id = (
        SELECT user_id
        FROM users
        WHERE email = 'seed@stockwise.invalid' AND is_active = FALSE
    );

    IF v_user_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Akaun audit StockWise Seed tidak dijumpai';
    END IF;

    CREATE TEMPORARY TABLE pending_opening_v1 (
        product_id INT UNSIGNED PRIMARY KEY,
        quantity INT UNSIGNED NOT NULL,
        reference_no VARCHAR(50) NOT NULL
    ) ENGINE=InnoDB;

    INSERT INTO pending_opening_v1 (product_id, quantity, reference_no)
    SELECT p.product_id, src.opening_qty, CONCAT('OPENING-V1:', src.sku)
    FROM JSON_TABLE(
        @products_json,
        '$[*]' COLUMNS (
            sku VARCHAR(30) PATH '$.sku',
            opening_qty INT PATH '$.current_stock'
        )
    ) AS src
    JOIN products AS p ON p.sku = src.sku
    WHERE src.opening_qty > 0
      AND NOT EXISTS (
          SELECT 1
          FROM stock_movements AS m
          WHERE m.product_id = p.product_id
            AND m.movement_type = 'IN'
            AND m.reference_no = CONCAT('OPENING-V1:', src.sku)
      );

    UPDATE products AS p
    JOIN pending_opening_v1 AS pending ON pending.product_id = p.product_id
    SET p.current_stock = p.current_stock + pending.quantity;

    INSERT INTO stock_movements
        (product_id, user_id, movement_type, quantity, reference_no)
    SELECT product_id, v_user_id, 'IN', quantity, reference_no
    FROM pending_opening_v1;

    SET v_inserted = ROW_COUNT();

    COMMIT;
    DROP TEMPORARY TABLE pending_opening_v1;
    DO RELEASE_LOCK('stockwise_db.seed_opening_stock_v1');

    SELECT v_inserted AS movement_baharu;
END$$

DELIMITER ;

CALL seed_opening_stock_v1();
CALL seed_opening_stock_v1();

SELECT
    COUNT(*) AS jumlah_movement_pembukaan,
    SUM(quantity) AS jumlah_unit_pembukaan,
    (SELECT SUM(current_stock) FROM products) AS jumlah_baki
FROM stock_movements
WHERE movement_type = 'IN'
  AND reference_no LIKE 'OPENING-V1:%';

SELECT
    p.sku,
    c.category_name,
    src.opening_qty AS kuantiti_json,
    COUNT(m.movement_id) AS bilangan_movement,
    COALESCE(SUM(m.quantity), 0) AS kuantiti_direkod,
    p.current_stock AS baki_mysql
FROM JSON_TABLE(
    @products_json,
    '$[*]' COLUMNS (
        sku VARCHAR(30) PATH '$.sku',
        opening_qty INT PATH '$.current_stock'
    )
) AS src
JOIN products AS p ON p.sku = src.sku
JOIN categories AS c ON c.category_id = p.category_id
LEFT JOIN stock_movements AS m
    ON m.product_id = p.product_id
    AND m.movement_type = 'IN'
    AND m.reference_no = CONCAT('OPENING-V1:', p.sku)
GROUP BY p.sku, c.category_name, src.opening_qty, p.current_stock
ORDER BY p.sku;

SELECT
    p.sku,
    p.product_name,
    c.category_name,
    p.unit_cost,
    p.current_stock,
    p.reorder_level
FROM stockwise_db.products AS p
JOIN stockwise_db.categories AS c
    ON c.category_id = p.category_id
WHERE p.is_active = TRUE
ORDER BY p.product_id;
