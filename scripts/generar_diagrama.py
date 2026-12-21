"""Genera el diagrama de arquitectura del Módulo 2 (PNG).

Uso: python scripts/generar_diagrama.py
Salida: docs/arquitectura.png
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "arquitectura.png"

BLUE = "#244875"
TEXT = "#303b49"
LIGHT = "#e7f0f7"
BORDER = "#c8d2dc"
ACCENT = "#3d4d60"

fig, ax = plt.subplots(figsize=(12.5, 7.6), dpi=150)
ax.set_xlim(0, 25)
ax.set_ylim(0, 16)
ax.axis("off")


def box(x, y, w, h, title, body="", fc=LIGHT):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.35",
                                linewidth=1.2, edgecolor=BORDER, facecolor=fc))
    ax.text(x + w / 2, y + h - 0.55, title, ha="center", va="top",
            fontsize=10, fontweight="bold", color=BLUE)
    if body:
        ax.text(x + w / 2, y + h - 1.75, body, ha="center", va="top",
                fontsize=7.5, color=TEXT, linespacing=1.5)


def arrow(x1, y1, x2, y2, label=None):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=14, linewidth=1.2, color=ACCENT))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.4, label, ha="center", va="center",
                fontsize=7.5, color=ACCENT, style="italic",
                bbox=dict(fc="white", ec="none", pad=0.4))


# fila superior
box(0.8, 11.8, 6.6, 3.0, "GitHub",
    "trabajo-final-unlu\nci.yml / deploy.yml\n(OIDC, sin claves)")
box(9.8, 11.8, 13.6, 3.0, "GCP - unlu-ia-murillo (us-central1)",
    "Artifact Registry  ·  GCS (models + tfstate)\nIAM: WIF + SAs  ·  Budgets\nstate de Terraform en GCS")

# fila inferior
box(9.8, 1.0, 13.6, 8.6, "GKE zonal m2-dev-gke (node pool e2-medium)")
box(10.7, 2.2, 3.9, 5.6, "model",
    "Deployment + HPA\nService :8081\n/predict /healthz\n/metrics /versions")
box(14.9, 2.2, 3.9, 5.6, "postgres",
    "StatefulSet + PVC\nschema (6 tablas)\nmodels / requests\nevaluations")
box(19.1, 2.2, 3.9, 5.6, "jobs",
    "CronJobs ingest/actuals\njobs-exporter :8090\nmonitor (alertas)")

# flechas
arrow(7.4, 13.3, 9.8, 13.3, "OIDC / imágenes")
arrow(16.6, 11.8, 16.6, 9.6, "terraform + helm")
ax.add_patch(FancyArrowPatch((14.6, 5.0), (14.9, 5.0), arrowstyle="-|>",
                             mutation_scale=12, linewidth=1.0, color=ACCENT))

plt.tight_layout(pad=0.4)
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(f"diagrama: {OUT}")
