-- Untuk skema asal StockWise yang belum mempunyai request_key.
USE stockwise_db;
SET @sql = IF(EXISTS(
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'stock_movements' AND column_name = 'request_key'
), 'SELECT 1', 'ALTER TABLE stock_movements ADD COLUMN request_key CHAR(32) UNIQUE');
PREPARE add_key FROM @sql;
EXECUTE add_key;
DEALLOCATE PREPARE add_key;

-- Jalankan schema.sql dahulu untuk menambah jadual quotation pada pemasangan lama.
SET @sql = IF(EXISTS(
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='products' AND column_name='unit_cost' AND numeric_scale=16
), 'SELECT 1', 'ALTER TABLE products MODIFY unit_cost DECIMAL(26,16) NOT NULL DEFAULT 0');
PREPARE upgrade_price FROM @sql;
EXECUTE upgrade_price;
DEALLOCATE PREPARE upgrade_price;

SET @sql = IF(EXISTS(
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='stock_movements' AND column_name='quote_id'
), 'SELECT 1', 'ALTER TABLE stock_movements
    ADD COLUMN quote_id INT UNSIGNED,
    ADD COLUMN invoice_no VARCHAR(50),
    ADD COLUMN received_on DATE,
    ADD COLUMN purchase_unit_cost DECIMAL(12,2),
    ADD COLUMN wac_before DECIMAL(26,16),
    ADD COLUMN wac_after DECIMAL(26,16),
    ADD COLUMN balance_after INT UNSIGNED,
    ADD FOREIGN KEY (quote_id,supplier_id) REFERENCES quotation_offers(quote_id,supplier_id)');
PREPARE upgrade_ledger FROM @sql;
EXECUTE upgrade_ledger;
DEALLOCATE PREPARE upgrade_ledger;
