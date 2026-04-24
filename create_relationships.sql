-- STEP: 01 Cleanup data and create primary keys
-- Build PK/FK/indexes aligned with Olist ERD.

DO $$
BEGIN
  -- Remove null PK rows first.
  DELETE FROM raw.olist_customers_dataset WHERE customer_id IS NULL;
  DELETE FROM raw.olist_orders_dataset WHERE order_id IS NULL;
  DELETE FROM raw.olist_products_dataset WHERE product_id IS NULL;
  DELETE FROM raw.olist_sellers_dataset WHERE seller_id IS NULL;
  DELETE FROM raw.olist_order_items_dataset WHERE order_id IS NULL OR order_item_id IS NULL;
  DELETE FROM raw.olist_order_payments_dataset WHERE order_id IS NULL OR payment_sequential IS NULL;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_customers_dataset') THEN
    ALTER TABLE raw.olist_customers_dataset
      ADD CONSTRAINT pk_olist_customers_dataset PRIMARY KEY (customer_id);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_orders_dataset') THEN
    ALTER TABLE raw.olist_orders_dataset
      ADD CONSTRAINT pk_olist_orders_dataset PRIMARY KEY (order_id);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_products_dataset') THEN
    ALTER TABLE raw.olist_products_dataset
      ADD CONSTRAINT pk_olist_products_dataset PRIMARY KEY (product_id);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_sellers_dataset') THEN
    ALTER TABLE raw.olist_sellers_dataset
      ADD CONSTRAINT pk_olist_sellers_dataset PRIMARY KEY (seller_id);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_order_items_dataset') THEN
    ALTER TABLE raw.olist_order_items_dataset
      ADD CONSTRAINT pk_olist_order_items_dataset PRIMARY KEY (order_id, order_item_id);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_olist_order_payments_dataset') THEN
    ALTER TABLE raw.olist_order_payments_dataset
      ADD CONSTRAINT pk_olist_order_payments_dataset PRIMARY KEY (order_id, payment_sequential);
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_product_category_name_translation') THEN
    DELETE FROM raw.product_category_name_translation a
    USING raw.product_category_name_translation b
    WHERE a.ctid < b.ctid
      AND a.product_category_name IS NOT DISTINCT FROM b.product_category_name;

    ALTER TABLE raw.product_category_name_translation
      ADD CONSTRAINT pk_product_category_name_translation PRIMARY KEY (product_category_name);
  END IF;
END $$;

-- STEP: 02 Build geolocation zip-prefix dimension
-- Build a zip-prefix dimension so customers/sellers can reference geolocation by zip.
DROP TABLE IF EXISTS raw.olist_geolocation_zip_prefix_dataset;

CREATE TABLE raw.olist_geolocation_zip_prefix_dataset AS
SELECT DISTINCT ON (g.geolocation_zip_code_prefix)
  g.geolocation_zip_code_prefix,
  g.geolocation_lat,
  g.geolocation_lng,
  g.geolocation_city,
  g.geolocation_state
FROM raw.olist_geolocation_dataset g
WHERE g.geolocation_zip_code_prefix IS NOT NULL
ORDER BY g.geolocation_zip_code_prefix, g.geolocation_city, g.geolocation_state;

ALTER TABLE raw.olist_geolocation_zip_prefix_dataset
  ADD CONSTRAINT pk_olist_geolocation_zip_prefix_dataset
  PRIMARY KEY (geolocation_zip_code_prefix);

-- Ensure all zip prefixes in customers/sellers exist in zip dimension before FK.
INSERT INTO raw.olist_geolocation_zip_prefix_dataset (geolocation_zip_code_prefix)
SELECT DISTINCT c.customer_zip_code_prefix
FROM raw.olist_customers_dataset c
WHERE c.customer_zip_code_prefix IS NOT NULL
ON CONFLICT (geolocation_zip_code_prefix) DO NOTHING;

INSERT INTO raw.olist_geolocation_zip_prefix_dataset (geolocation_zip_code_prefix)
SELECT DISTINCT s.seller_zip_code_prefix
FROM raw.olist_sellers_dataset s
WHERE s.seller_zip_code_prefix IS NOT NULL
ON CONFLICT (geolocation_zip_code_prefix) DO NOTHING;

-- STEP: 03 Backfill missing category mappings
-- Backfill missing category mappings to satisfy FK products -> translation.
INSERT INTO raw.product_category_name_translation (
  product_category_name,
  product_category_name_english
)
SELECT DISTINCT p.product_category_name, p.product_category_name
FROM raw.olist_products_dataset p
WHERE p.product_category_name IS NOT NULL
ON CONFLICT (product_category_name) DO NOTHING;

-- STEP: 04 Create join indexes
-- Indexes for joins.
CREATE INDEX IF NOT EXISTS idx_orders_customer_id
  ON raw.olist_orders_dataset (customer_id);
CREATE INDEX IF NOT EXISTS idx_order_items_order_id
  ON raw.olist_order_items_dataset (order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product_id
  ON raw.olist_order_items_dataset (product_id);
CREATE INDEX IF NOT EXISTS idx_order_items_seller_id
  ON raw.olist_order_items_dataset (seller_id);
CREATE INDEX IF NOT EXISTS idx_order_reviews_order_id
  ON raw.olist_order_reviews_dataset (order_id);
CREATE INDEX IF NOT EXISTS idx_order_payments_order_id
  ON raw.olist_order_payments_dataset (order_id);
CREATE INDEX IF NOT EXISTS idx_customers_zip_code_prefix
  ON raw.olist_customers_dataset (customer_zip_code_prefix);
CREATE INDEX IF NOT EXISTS idx_sellers_zip_code_prefix
  ON raw.olist_sellers_dataset (seller_zip_code_prefix);
CREATE INDEX IF NOT EXISTS idx_products_category_name
  ON raw.olist_products_dataset (product_category_name);

-- STEP: 05 Recreate foreign keys (NOT VALID)
-- Drop old constraints if existed.
ALTER TABLE raw.olist_orders_dataset DROP CONSTRAINT IF EXISTS fk_orders_customer;
ALTER TABLE raw.olist_order_items_dataset DROP CONSTRAINT IF EXISTS fk_order_items_order;
ALTER TABLE raw.olist_order_items_dataset DROP CONSTRAINT IF EXISTS fk_order_items_product;
ALTER TABLE raw.olist_order_items_dataset DROP CONSTRAINT IF EXISTS fk_order_items_seller;
ALTER TABLE raw.olist_order_payments_dataset DROP CONSTRAINT IF EXISTS fk_order_payments_order;
ALTER TABLE raw.olist_order_reviews_dataset DROP CONSTRAINT IF EXISTS fk_order_reviews_order;
ALTER TABLE raw.olist_products_dataset DROP CONSTRAINT IF EXISTS fk_products_category_translation;
ALTER TABLE raw.olist_customers_dataset DROP CONSTRAINT IF EXISTS fk_customers_zip_prefix;
ALTER TABLE raw.olist_sellers_dataset DROP CONSTRAINT IF EXISTS fk_sellers_zip_prefix;

-- Foreign keys (matching diagram).
ALTER TABLE raw.olist_orders_dataset
  ADD CONSTRAINT fk_orders_customer
  FOREIGN KEY (customer_id)
  REFERENCES raw.olist_customers_dataset (customer_id)
  NOT VALID;

ALTER TABLE raw.olist_order_items_dataset
  ADD CONSTRAINT fk_order_items_order
  FOREIGN KEY (order_id)
  REFERENCES raw.olist_orders_dataset (order_id)
  NOT VALID;

ALTER TABLE raw.olist_order_items_dataset
  ADD CONSTRAINT fk_order_items_product
  FOREIGN KEY (product_id)
  REFERENCES raw.olist_products_dataset (product_id)
  NOT VALID;

ALTER TABLE raw.olist_order_items_dataset
  ADD CONSTRAINT fk_order_items_seller
  FOREIGN KEY (seller_id)
  REFERENCES raw.olist_sellers_dataset (seller_id)
  NOT VALID;

ALTER TABLE raw.olist_order_payments_dataset
  ADD CONSTRAINT fk_order_payments_order
  FOREIGN KEY (order_id)
  REFERENCES raw.olist_orders_dataset (order_id)
  NOT VALID;

ALTER TABLE raw.olist_order_reviews_dataset
  ADD CONSTRAINT fk_order_reviews_order
  FOREIGN KEY (order_id)
  REFERENCES raw.olist_orders_dataset (order_id)
  NOT VALID;

ALTER TABLE raw.olist_products_dataset
  ADD CONSTRAINT fk_products_category_translation
  FOREIGN KEY (product_category_name)
  REFERENCES raw.product_category_name_translation (product_category_name)
  NOT VALID;

ALTER TABLE raw.olist_customers_dataset
  ADD CONSTRAINT fk_customers_zip_prefix
  FOREIGN KEY (customer_zip_code_prefix)
  REFERENCES raw.olist_geolocation_zip_prefix_dataset (geolocation_zip_code_prefix)
  NOT VALID;

ALTER TABLE raw.olist_sellers_dataset
  ADD CONSTRAINT fk_sellers_zip_prefix
  FOREIGN KEY (seller_zip_code_prefix)
  REFERENCES raw.olist_geolocation_zip_prefix_dataset (geolocation_zip_code_prefix)
  NOT VALID;
