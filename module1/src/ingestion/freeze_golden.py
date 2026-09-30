"""Congela un doc real de costoMarginal como golden file para tests (1 GET)."""
import json
from datetime import date
from pathlib import Path

from module1.src.ingestion.cammesa import CammesaClient

GOLDEN = Path("module1/tests/golden")


def main() -> None:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    client = CammesaClient()
    docs = client.get(
        "/pub-svc/public/especial/costoMarginal",
        params={
            "fechadesde": "2025-09-01T00:00:00.000-03:00",
            "fechahasta": "2025-09-03T23:59:59.000-03:00",
        },
    )
    docs = docs if isinstance(docs, list) else [docs]
    path = GOLDEN / "costo_marginal_2025-09-01_03.json"
    path.write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"golden guardado: {path} ({path.stat().st_size} bytes, {len(docs)} docs)")


if __name__ == "__main__":
    main()
