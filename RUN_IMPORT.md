# Run Import Olist -> Postgres

## 1) Optional: deduplicate geolocation file
If you want to use a deduplicated geolocation source first:

```bash
python3 clean.py
```

This creates `olist_geolocation_dataset_dedup.csv`.

## 2) Start Postgres container

```bash
docker compose up -d postgres
```

## 3) Install python dependency (local run)

```bash
python3 -m pip install -r requirements.txt
```

## 4) Load all CSV + apply PK/FK/indexes

```bash
python3 load_raw.py
```

The loader will prefer geolocation file in this order:
1. `olist_geolocation_dataset_dedup.csv`
2. `olist_geolocation_dataset_clean.csv`
3. `olist_geolocation_dataset.csv`

## 5) Validate row counts quickly

```bash
docker exec ecommerce-pg psql -U postgres -d ecommerce -c "\
SELECT 'customers' t, count(*) FROM raw.olist_customers_dataset UNION ALL\
SELECT 'orders', count(*) FROM raw.olist_orders_dataset UNION ALL\
SELECT 'order_items', count(*) FROM raw.olist_order_items_dataset UNION ALL\
SELECT 'payments', count(*) FROM raw.olist_order_payments_dataset UNION ALL\
SELECT 'reviews', count(*) FROM raw.olist_order_reviews_dataset UNION ALL\
SELECT 'products', count(*) FROM raw.olist_products_dataset UNION ALL\
SELECT 'sellers', count(*) FROM raw.olist_sellers_dataset UNION ALL\
SELECT 'geolocation', count(*) FROM raw.olist_geolocation_dataset UNION ALL\
SELECT 'geolocation_zip_dim', count(*) FROM raw.olist_geolocation_zip_prefix_dataset;"
```
