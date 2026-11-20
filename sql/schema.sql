
--SQL only
CREATE TABLE IF NOT EXISTS shops (
    store_id TEXT PRIMARY KEY,
    store_name TEXT NOT NULL,
    country TEXT NOT NULL,
    region TEXT,
    city TEXT
);

-- Shared and rest of SQL
CREATE TABLE IF NOT EXISTS purchases (
    transaction_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    store_id TEXT NOT NULL REFERENCES shops(store_id),
    order_date DATE NOT NULL,
    order_time TIME,
    order_status TEXT NOT NULL,
    sales_channel TEXT,
    product_category TEXT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    sales_amount NUMERIC(12,2) NOT NULL,
    unit_price NUMERIC(12,2) NOT NULL CHECK (unit_price >=0),
    discount_percentage NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (discount_percentage BETWEEN 0 AND 100),
    cost_amount NUMERIC(12,2) NOT NULL CHECK (cost_amount >= 0),
    profit NUMERIC(12,2) NOT NULL,
    payment_method TEXT,
    sales_representative TEXT,
    promotion_code TEXT,
    inventory_level INTEGER,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);


-- cv file columns and where stored
CREATE TABLE IF NOT EXISTS data_table (
    column_name TEXT PRIMARY KEY,
    description TEXT,
    data_type TEXT,
    example_value TEXT,
    business_meaning TEXT,
    storage TEXT NOT NULL CHECK (storage IN ('sql', 'both')),
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);