"""CLI: construye el dataset M1 procesado (task 2.1/2.2).

python -m module1.src.features.build_features
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from module1.src.features.dataset import TARGET, construir

OUT = Path("data/processed")
CFG = Path("module1/config")


def main() -> None:
    df, features = construir()
    OUT.mkdir(parents=True, exist_ok=True)
    out_file = OUT / "m1_dataset.parquet"
    df.to_parquet(out_file, index=False)

    CFG.mkdir(parents=True, exist_ok=True)
    (CFG / "features.json").write_text(
        json.dumps({"target": TARGET, "features": features, "granularidad": "1h",
                    "zona": "MERCADO (nacional)", "reanalysis": "Open-Meteo ERA5",
                    "nota": "gen. por tecnologia rezagada pendiente parser xls/wri"},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    print(f"dataset: {out_file} | rows={len(df)} rango={df.timestamp.min()} -> {df.timestamp.max()}")
    print(f"features ({len(features)}):", ", ".join(features))
    t = df[TARGET]
    print(f"target: min={t.min():.0f} med={t.median():.0f} max={t.max():.0f}")
    print("dias cubiertos:", df.timestamp.dt.date.nunique())


if __name__ == "__main__":
    main()
