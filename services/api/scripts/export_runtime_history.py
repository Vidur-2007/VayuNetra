"""Write data/history/era5_points.csv.gz: a pyarrow-free copy of the one parquet file the API reads at runtime
(engines/deweather.py). The Vercel deployment leaves pyarrow out (171 MB on Linux; the 500 MB Python function limit),
so deweather falls back to this file. Re-run after rebuilding era5_points.parquet:

    python services/api/scripts/export_runtime_history.py
"""
from pathlib import Path

import pandas as pd

HISTORY = Path(__file__).resolve().parents[3] / "data" / "history"


def main() -> None:
    src = HISTORY / "era5_points.parquet"
    dst = HISTORY / "era5_points.csv.gz"
    w = pd.read_parquet(src)
    out = w.assign(hour=w["hour"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"))
    out.to_csv(dst, index=False, compression={"method": "gzip", "mtime": 0})
    back = pd.read_csv(dst, parse_dates=["hour"])
    back["hour"] = back["hour"].astype("datetime64[ns, UTC]")      # as engines/deweather.read_era5_points
    pd.testing.assert_frame_equal(back, w.assign(hour=w["hour"].astype("datetime64[ns, UTC]")), check_dtype=True)
    print(f"{dst.name}: {len(w)} rows, {dst.stat().st_size / 1e6:.1f} MB (identical to the parquet on read-back)")


if __name__ == "__main__":
    main()
