# Run Import Olist -> Postgres

## 1) deduplicate geolocation file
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

## 5) Build analytics table for city/category dashboard

```bash
python3 build_analytic.py
```

## 6) Build customer policy aggregate table

```bash
python3 build_customer_policy.py
```

## 7) Build free ship city aggregate table

```bash
python3 build_free_ship.py
```

## 8) Run dashboard

```bash
streamlit run app_streamlit.py
```
