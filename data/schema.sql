CREATE TABLE IF NOT EXISTS categories (
    category_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
    product_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    category_id INT UNSIGNED NOT NULL,
    sku VARCHAR(30) NOT NULL UNIQUE,
    product_name VARCHAR(150) NOT NULL,
    unit_cost DECIMAL(26,16) NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
    current_stock INT UNSIGNED NOT NULL DEFAULT 0,
    reorder_level INT UNSIGNED NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    email VARCHAR(254),
    address VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
    user_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('ADMIN','STAFF','MANAGER') NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_sessions (
    session_id CHAR(64) PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id),
    INDEX by_user_expiry (user_id,expires_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS quotations (
    quote_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    product_id INT UNSIGNED NOT NULL,
    quantity INT UNSIGNED NOT NULL CHECK (quantity > 0),
    received_qty INT UNSIGNED NOT NULL DEFAULT 0,
    CHECK (received_qty <= quantity),
    status ENUM('DRAFT','SELECTED','PENDING','PARTIAL','COMPLETED','CANCELLED') NOT NULL DEFAULT 'DRAFT',
    selected_supplier_id INT UNSIGNED,
    created_by INT UNSIGNED NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revision INT UNSIGNED NOT NULL DEFAULT 1,
    request_key CHAR(32) NOT NULL UNIQUE,
    FOREIGN KEY (product_id) REFERENCES products(product_id),
    FOREIGN KEY (selected_supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (created_by) REFERENCES users(user_id),
    INDEX by_status (status, quote_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS quotation_offers (
    quote_id INT UNSIGNED NOT NULL,
    supplier_id INT UNSIGNED NOT NULL,
    quotation_no VARCHAR(50) NOT NULL,
    price DECIMAL(12,2) NOT NULL CHECK (price > 0),
    delivery_days INT UNSIGNED NOT NULL,
    PRIMARY KEY (quote_id, supplier_id),
    FOREIGN KEY (quote_id) REFERENCES quotations(quote_id),
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    product_id INT UNSIGNED NOT NULL,
    user_id INT UNSIGNED NOT NULL,
    supplier_id INT UNSIGNED,
    movement_type ENUM('IN','OUT') NOT NULL,
    quantity INT UNSIGNED NOT NULL CHECK (quantity > 0),
    movement_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference_no VARCHAR(50),
    remarks VARCHAR(255),
    request_key CHAR(32) UNIQUE,
    quote_id INT UNSIGNED,
    invoice_no VARCHAR(50),
    received_on DATE,
    purchase_unit_cost DECIMAL(12,2),
    wac_before DECIMAL(26,16),
    wac_after DECIMAL(26,16),
    balance_after INT UNSIGNED,
    FOREIGN KEY (quote_id,supplier_id) REFERENCES quotation_offers(quote_id,supplier_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE RESTRICT,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE RESTRICT,
    INDEX by_product_date (product_id,movement_date),
    INDEX by_type_date (movement_date,movement_type)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_requests (
    pr_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    requested_by INT UNSIGNED NOT NULL,
    purpose VARCHAR(255) NOT NULL,
    estimate DECIMAL(12,2) NOT NULL CHECK (estimate > 0),
    budget DECIMAL(12,2),
    stage ENUM('SUBMITTED','RETURNED','QUOTING','REVIEW','ORDERED','PARTIAL','COMPLETED','REJECTED') NOT NULL,
    first_approver INT UNSIGNED,
    proposed_by INT UNSIGNED,
    final_approver INT UNSIGNED,
    revision INT UNSIGNED NOT NULL DEFAULT 1,
    request_key CHAR(32) NOT NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (requested_by) REFERENCES users(user_id),
    FOREIGN KEY (first_approver) REFERENCES users(user_id),
    FOREIGN KEY (proposed_by) REFERENCES users(user_id),
    FOREIGN KEY (final_approver) REFERENCES users(user_id),
    INDEX by_stage (stage, pr_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS request_items (
    pr_id INT UNSIGNED NOT NULL,
    product_id INT UNSIGNED NOT NULL,
    quantity INT UNSIGNED NOT NULL CHECK (quantity > 0),
    selected_supplier_id INT UNSIGNED,
    PRIMARY KEY (pr_id,product_id),
    FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id),
    FOREIGN KEY (selected_supplier_id) REFERENCES suppliers(supplier_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS vendor_quotes (
    pr_id INT UNSIGNED NOT NULL,
    supplier_id INT UNSIGNED NOT NULL,
    quotation_no VARCHAR(50) NOT NULL,
    delivery_days INT UNSIGNED NOT NULL,
    recorded_by INT UNSIGNED NOT NULL,
    PRIMARY KEY (pr_id,supplier_id),
    FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (recorded_by) REFERENCES users(user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS vendor_prices (
    pr_id INT UNSIGNED NOT NULL,
    supplier_id INT UNSIGNED NOT NULL,
    product_id INT UNSIGNED NOT NULL,
    price DECIMAL(12,2) NOT NULL CHECK (price > 0),
    PRIMARY KEY (pr_id,supplier_id,product_id),
    FOREIGN KEY (pr_id,supplier_id) REFERENCES vendor_quotes(pr_id,supplier_id),
    FOREIGN KEY (pr_id,product_id) REFERENCES request_items(pr_id,product_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    pr_id INT UNSIGNED NOT NULL,
    supplier_id INT UNSIGNED NOT NULL,
    supplier_name VARCHAR(150) NOT NULL,
    issued_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (pr_id,supplier_id),
    FOREIGN KEY (pr_id,supplier_id) REFERENCES vendor_quotes(pr_id,supplier_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
    po_id INT UNSIGNED NOT NULL,
    product_id INT UNSIGNED NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    quantity INT UNSIGNED NOT NULL CHECK (quantity > 0),
    received_qty INT UNSIGNED NOT NULL DEFAULT 0,
    CHECK (received_qty <= quantity),
    price DECIMAL(12,2) NOT NULL CHECK (price > 0),
    PRIMARY KEY (po_id,product_id),
    FOREIGN KEY (po_id) REFERENCES purchase_orders(po_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS goods_receipts (
    grn_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    po_id INT UNSIGNED NOT NULL,
    received_by INT UNSIGNED NOT NULL,
    invoice_no VARCHAR(50) NOT NULL,
    received_on DATE NOT NULL,
    recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    remarks VARCHAR(255),
    request_key CHAR(32) NOT NULL UNIQUE,
    FOREIGN KEY (po_id) REFERENCES purchase_orders(po_id),
    FOREIGN KEY (received_by) REFERENCES users(user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS receipt_movements (
    grn_id INT UNSIGNED NOT NULL,
    movement_id INT UNSIGNED NOT NULL UNIQUE,
    PRIMARY KEY (grn_id,movement_id),
    FOREIGN KEY (grn_id) REFERENCES goods_receipts(grn_id),
    FOREIGN KEY (movement_id) REFERENCES stock_movements(movement_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_events (
    event_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    pr_id INT UNSIGNED NOT NULL,
    actor_id INT UNSIGNED NOT NULL,
    actor_role VARCHAR(16) NOT NULL,
    action VARCHAR(80) NOT NULL,
    note TEXT NOT NULL,
    occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pr_id) REFERENCES purchase_requests(pr_id),
    FOREIGN KEY (actor_id) REFERENCES users(user_id),
    INDEX by_request (pr_id, event_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stock_counts (
    count_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    requested_by INT UNSIGNED NOT NULL,
    status ENUM('SUBMITTED','RETURNED','APPROVED','REJECTED','MATCHED') NOT NULL,
    revision INT UNSIGNED NOT NULL DEFAULT 1,
    request_key CHAR(32) NOT NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (requested_by) REFERENCES users(user_id),
    INDEX by_status (status, count_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stock_count_items (
    count_id INT UNSIGNED NOT NULL,
    product_id INT UNSIGNED NOT NULL,
    system_qty INT UNSIGNED NOT NULL,
    counted_qty INT UNSIGNED NOT NULL,
    last_movement INT UNSIGNED NOT NULL DEFAULT 0,
    reason VARCHAR(255) NOT NULL,
    movement_id INT UNSIGNED UNIQUE,
    PRIMARY KEY (count_id,product_id),
    FOREIGN KEY (count_id) REFERENCES stock_counts(count_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id),
    FOREIGN KEY (movement_id) REFERENCES stock_movements(movement_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stock_count_events (
    event_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    count_id INT UNSIGNED NOT NULL,
    actor_id INT UNSIGNED NOT NULL,
    action VARCHAR(80) NOT NULL,
    note TEXT NOT NULL,
    occurred_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (count_id) REFERENCES stock_counts(count_id),
    FOREIGN KEY (actor_id) REFERENCES users(user_id),
    INDEX by_count (count_id,event_id)
) ENGINE=InnoDB;
