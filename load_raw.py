#!/usr/bin/env python3
import csv
import io
import os
import pathlib
import sys
import time

try:
    import psycopg
except ImportError:
    print(
        "Error: missing dependency 'psycopg'. Install with: pip install 'psycopg[binary]'",
        file=sys.stderr,
    )
    sys.exit(1)

TABLE_SPECS = [
    ("olist_customers_dataset", 5),
    ("product_category_name_translation", 2),
    ("olist_products_dataset", 9),
    ("olist_sellers_dataset", 4),
    ("olist_geolocation_dataset", 5),
    ("olist_orders_dataset", 8),
    ("olist_order_items_dataset", 7),
    ("olist_order_payments_dataset", 5),
    ("olist_order_reviews_dataset", 7),
]

RAW_TABLES_FQ = [f"raw.{table}" for table, _ in TABLE_SPECS]
FK_DROPS = [
    ("raw.olist_orders_dataset", "fk_orders_customer"),
    ("raw.olist_order_items_dataset", "fk_order_items_order"),
    ("raw.olist_order_items_dataset", "fk_order_items_product"),
    ("raw.olist_order_items_dataset", "fk_order_items_seller"),
    ("raw.olist_order_payments_dataset", "fk_order_payments_order"),
    ("raw.olist_order_reviews_dataset", "fk_order_reviews_order"),
    ("raw.olist_products_dataset", "fk_products_category_translation"),
    ("raw.olist_customers_dataset", "fk_customers_zip_prefix"),
    ("raw.olist_sellers_dataset", "fk_sellers_zip_prefix"),
]

CSV_CANDIDATES = {
    "olist_geolocation_dataset": [
        "olist_geolocation_dataset_dedup.csv",
        "olist_geolocation_dataset_clean.csv",
        "olist_geolocation_dataset.csv",
    ]
}


def parse_sql_steps(sql_text: str) -> list[tuple[str, str]]:
    marker = "-- STEP:"
    steps: list[tuple[str, str]] = []
    current_title = "relationships"
    current_lines: list[str] = []

    for line in sql_text.splitlines(keepends=True):
        if line.startswith(marker):
            sql_chunk = "".join(current_lines).strip()
            if sql_chunk:
                steps.append((current_title, sql_chunk))
            current_title = line[len(marker) :].strip()
            current_lines = []
        else:
            current_lines.append(line)

    sql_chunk = "".join(current_lines).strip()
    if sql_chunk:
        steps.append((current_title, sql_chunk))

    return steps


def load_dotenv(env_path: pathlib.Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_csv_file(script_dir: pathlib.Path, table_name: str) -> pathlib.Path:
    candidates = CSV_CANDIDATES.get(table_name, [f"{table_name}.csv"])
    for name in candidates:
        path = script_dir / name
        if path.exists():
            return path
    raise FileNotFoundError(f"Missing CSV for {table_name}. Tried: {', '.join(candidates)}")


def copy_csv_to_table(
    cur: "psycopg.Cursor",
    table_name: str,
    csv_file: pathlib.Path,
    expected_cols: int,
    batch_size: int = 10000,
) -> tuple[int, int]:
    copy_sql = (
        f"COPY raw.{table_name} FROM STDIN WITH (FORMAT csv, DELIMITER ',', QUOTE '\"')"
    )
    loaded_rows = 0
    skipped_rows = 0
    pending_rows = 0

    with csv_file.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            raise ValueError(f"Empty CSV: {csv_file}")

        with cur.copy(copy_sql) as copy:
            buffer = io.StringIO()
            writer = csv.writer(
                buffer,
                delimiter=",",
                quotechar='"',
                lineterminator="\n",
            )

            for row in reader:
                if len(row) != expected_cols:
                    skipped_rows += 1
                    continue

                writer.writerow(row)
                loaded_rows += 1
                pending_rows += 1

                if pending_rows >= batch_size:
                    copy.write(buffer.getvalue())
                    buffer.seek(0)
                    buffer.truncate(0)
                    pending_rows = 0

            if pending_rows > 0:
                copy.write(buffer.getvalue())

    return loaded_rows, skipped_rows


def main() -> int:
    script_dir = pathlib.Path(__file__).resolve().parent
    load_dotenv(script_dir / ".env")

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("Error: DATABASE_URL is not set.", file=sys.stderr)
        return 1
    validate_fks = os.getenv("VALIDATE_FKS", "0").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    init_sql_path = script_dir / "init_raw.sql"
    relationships_sql_path = script_dir / "create_relationships.sql"

    if not init_sql_path.exists():
        print(f"Error: missing {init_sql_path}", file=sys.stderr)
        return 1
    if not relationships_sql_path.exists():
        print(f"Error: missing {relationships_sql_path}", file=sys.stderr)
        return 1

    csv_map = {}
    try:
        for table_name, _ in TABLE_SPECS:
            csv_map[table_name] = resolve_csv_file(script_dir, table_name)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    init_sql = init_sql_path.read_text(encoding="utf-8")
    relationships_sql = relationships_sql_path.read_text(encoding="utf-8")

    try:
        with psycopg.connect(database_url, autocommit=False) as conn:
            with conn.cursor() as cur:
                cur.execute("SET datestyle TO 'ISO, DMY'")
                cur.execute("SET LOCAL synchronous_commit TO OFF")
                cur.execute(init_sql)

                print("Dropping existing foreign keys before reload...")
                for table_name, constraint_name in FK_DROPS:
                    cur.execute(
                        f"ALTER TABLE {table_name} DROP CONSTRAINT IF EXISTS {constraint_name}"
                    )

                cur.execute(f"TRUNCATE TABLE {', '.join(RAW_TABLES_FQ)} CASCADE")

                for table_name, expected_cols in TABLE_SPECS:
                    csv_file = csv_map[table_name]
                    print(f"Loading {csv_file.name} -> raw.{table_name}")
                    loaded_rows, skipped_rows = copy_csv_to_table(
                        cur=cur,
                        table_name=table_name,
                        csv_file=csv_file,
                        expected_cols=expected_cols,
                    )
                    if skipped_rows:
                        print(
                            f"  -> loaded {loaded_rows} rows, skipped {skipped_rows} malformed rows"
                        )
                    else:
                        print(f"  -> loaded {loaded_rows} rows")
            conn.commit()

            print("Applying relationships (PK/FK/indexes)...")
            with conn.cursor() as cur:
                rel_steps = parse_sql_steps(relationships_sql)
                total_steps = len(rel_steps)
                for idx, (title, sql_chunk) in enumerate(rel_steps, start=1):
                    started = time.perf_counter()
                    print(f"  [{idx}/{total_steps}] {title} ...")
                    cur.execute(sql_chunk)
                    elapsed = time.perf_counter() - started
                    print(f"      done in {elapsed:.1f}s")

                if validate_fks:
                    validations = [
                        ("fk_orders_customer", "raw.olist_orders_dataset"),
                        ("fk_order_items_order", "raw.olist_order_items_dataset"),
                        ("fk_order_items_product", "raw.olist_order_items_dataset"),
                        ("fk_order_items_seller", "raw.olist_order_items_dataset"),
                        ("fk_order_payments_order", "raw.olist_order_payments_dataset"),
                        ("fk_order_reviews_order", "raw.olist_order_reviews_dataset"),
                        ("fk_products_category_translation", "raw.olist_products_dataset"),
                        ("fk_customers_zip_prefix", "raw.olist_customers_dataset"),
                        ("fk_sellers_zip_prefix", "raw.olist_sellers_dataset"),
                    ]

                    print("  [validate] Validating foreign keys ...")
                    for idx, (constraint_name, table_name) in enumerate(validations, start=1):
                        started = time.perf_counter()
                        print(
                            f"    ({idx}/{len(validations)}) {constraint_name} on {table_name} ..."
                        )
                        cur.execute(
                            f"ALTER TABLE {table_name} VALIDATE CONSTRAINT {constraint_name}"
                        )
                        elapsed = time.perf_counter() - started
                        print(f"        done in {elapsed:.1f}s")
                else:
                    print("  [validate] Skipped FK validation (VALIDATE_FKS=0).")
            conn.commit()

    except Exception as exc:
        print(f"Load failed: {exc}", file=sys.stderr)
        return 1

    print("Load completed (data + relationships).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
