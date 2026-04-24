#!/usr/bin/env python3
import csv
from pathlib import Path


def dedup_geolocation_csv(
    input_file: str = "olist_geolocation_dataset.csv",
    output_file: str = "olist_geolocation_dataset_dedup.csv",
) -> None:
    src = Path(input_file)
    out = Path(output_file)

    seen = set()
    rows_in = 0
    rows_out = 0
    dup_removed = 0

    with src.open("r", encoding="utf-8", newline="") as f_in, out.open(
        "w", encoding="utf-8", newline=""
    ) as f_out:
        reader = csv.DictReader(f_in)
        writer = csv.DictWriter(f_out, fieldnames=reader.fieldnames)
        writer.writeheader()

        for row in reader:
            rows_in += 1
            key = (
                row["geolocation_zip_code_prefix"],
                row["geolocation_lat"],
                row["geolocation_lng"],
                row["geolocation_city"],
                row["geolocation_state"],
            )
            if key in seen:
                dup_removed += 1
                continue
            seen.add(key)
            writer.writerow(row)
            rows_out += 1

    print(f"input_rows={rows_in}")
    print(f"duplicate_rows_removed={dup_removed}")
    print(f"output_rows={rows_out}")
    print(f"output_file={out}")


if __name__ == "__main__":
    dedup_geolocation_csv()
