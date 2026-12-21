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
LIGHT = "#e7f0f7"
BORDER = "#c8d2dc"
ACCENT = "#3d4d60"

fig, ax = plt.subplots(figsize=(11, 7), dpi=150)
ax.set_xlim(0, 22)
ax.set_ylim(0, 14)
ax.axis("off")


def box(x, y, w, h, title, lines, fc=LIGHT, title_color=BLUE):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3",
                                linewidth=1.2, edgecolor=BORDER, facecolor=fc))
    ax.text(x + w / 2, y + h - 0.75, title, ha="center", va="top",
            fontsize=9.5, fontweight="bold", color=title_color)
    ax.text(x + w / 2, y + h - 1.9, lines, ha="center", va="top",
            fontsize=7.5, color="#303b49")


def arrow(x1, y1, x2, y2, label=None, color=ACCENT):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=12, linewidth=1.1, color=color))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.25, label, ha="center",
                fontsize=7, color=color, style="italic")


# GitHub
box(0.5, 11.5, 6.5, 2.2, "GitHub", "fam9420/trabajo-final-unlu\nci.yml (test/build/publish OIDC)\ndeploy.yml (terraform + helm)")
# GCP services
box(9, 9.5, 6.5, 4.5, "GCP - unlu-ia-murillo (us-central1)", "Artifact Registry trabajo-final\nGCS unlu-ia-murillo-m2-models (versionado)\nGCS unlu-ia-murillo-tfstate (state)\nIAM WIF + ci-artifact-writer + gh-deployer\nBudgets: alerta-unlu + M2 monthly budget")
# GKE
box(9, 1.5, 11.5, 6.5, "GKE zonal m2-dev-gke (node pool e2-medium)", "model: Deployment + Service :8081 + HPA (2..8)\npostgres: StatefulSet + PVC (schema del ciclo de vida)\njobs: CronJobs ingest/actuals + jobs-exporter (:8090)\nobservabilidad: ServiceMonitor + PrometheusRule\nTraining: local (export_detector) - bundle horneado")

# arrows
arrow(7.0, 12.4, 9.0, 12.4, "OIDC")
arrow(7.0, 11.6, 9.0, 11.3, "images")
arrow(12.25, 9.5, 12.25, 8.0, "helm")
arrow(16.5, 8.0, 16.5, 9.5, None)  # placeholder, no arrow
arrow(12.5, 8.0, 14.5, 8.0, None)

# model -> postgres
arrow(14.0, 4.0, 14.0, 3.0, None)

plt.tight_layout(pad=0.5)
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(f"diagrama: {OUT}")
