"""Genera el informe PDF del Módulo 2 con el estilo de la plantilla de laboratorio.

Cover + una página por entregable, con las evidencias de docs/evidencias/.

Uso: python scripts/generar_informe_m2.py
Salida: Informe_Modulo_2_Agustin_Murillo.pdf (raíz del repo)
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "Informe_Modulo_2_Agustin_Murillo.pdf"
EV = ROOT / "docs" / "evidencias"

BLUE = colors.HexColor("#244875")
SUBTITLE = colors.HexColor("#3d4d60")
TEXT = colors.HexColor("#303b49")
LIGHT = colors.HexColor("#e7f0f7")
GRID = colors.HexColor("#c8d2dc")

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="CoverLab", parent=styles["Title"], fontName="Helvetica-Bold",
                          fontSize=27, leading=33, textColor=BLUE, alignment=TA_CENTER, spaceAfter=22))
styles.add(ParagraphStyle(name="SubLab", parent=styles["Title"], fontName="Helvetica",
                          fontSize=16, leading=22, textColor=SUBTITLE, alignment=TA_CENTER, spaceAfter=28))
styles.add(ParagraphStyle(name="SectionLab", parent=styles["Heading2"], fontName="Helvetica-Bold",
                          fontSize=16, leading=20, textColor=BLUE, spaceAfter=8))
styles.add(ParagraphStyle(name="BodyLab", parent=styles["BodyText"], fontName="Helvetica",
                          fontSize=9.2, leading=12.4, textColor=TEXT, spaceAfter=7))
styles.add(ParagraphStyle(name="SmallLab", parent=styles["BodyText"], fontName="Helvetica",
                          fontSize=7.8, leading=9.6, textColor=TEXT, spaceAfter=4))
styles.add(ParagraphStyle(name="CaptionLab", parent=styles["BodyText"], fontName="Helvetica",
                          fontSize=8, leading=10, textColor=colors.HexColor("#657586"), alignment=TA_CENTER))


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(GRID)
    canvas.line(1.5 * cm, 1.45 * cm, A4[0] - 1.5 * cm, 1.45 * cm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#657586"))
    canvas.drawString(1.5 * cm, 0.85 * cm, "Modulo 2 - Infraestructura Tecnologica para IA - Agustin Murillo")
    canvas.drawRightString(A4[0] - 1.5 * cm, 0.85 * cm, f"Pagina {doc.page}")
    canvas.restoreState()


def image(filename, max_height=10 * cm, max_width=17 * cm):
    item = Image(str(EV / filename))
    scale = min(max_width / item.imageWidth, max_height / item.imageHeight, 1)
    item.drawWidth = item.imageWidth * scale
    item.drawHeight = item.imageHeight * scale
    item.hAlign = "CENTER"
    return item


def image_file(path, max_height=10 * cm, max_width=17 * cm):
    item = Image(str(ROOT / path))
    scale = min(max_width / item.imageWidth, max_height / item.imageHeight, 1)
    item.drawWidth = item.imageWidth * scale
    item.drawHeight = item.imageHeight * scale
    item.hAlign = "CENTER"
    return item


def framed(flowables, width=17.5 * cm):
    t = Table([[flowables]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.75, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def page(number, title, description, evidence, caption):
    return [
        Paragraph(f"Entregable {number} | {title}", styles["SectionLab"]),
        Paragraph(description, styles["BodyLab"]),
        Spacer(1, 0.15 * cm),
        framed(evidence),
        Paragraph(f"Evidencia: {caption}", styles["CaptionLab"]),
        PageBreak(),
    ]


story = [
    Spacer(1, 2.0 * cm),
    Paragraph("Trabajo Final - Infraestructura", styles["CoverLab"]),
    Paragraph("Despliegue de un detector de spikes del costo marginal del MEM en GKE", styles["SubLab"]),
    Table([
        [Paragraph("<b>Estudiante</b>", styles["BodyLab"]), Paragraph("Agustin Murillo", styles["BodyLab"])],
        [Paragraph("<b>Proyecto</b>", styles["BodyLab"]), Paragraph("trabajo-final-unlu - detector de spikes del costo marginal (FastAPI + GKE)", styles["BodyLab"])],
        [Paragraph("<b>Repositorio</b>", styles["BodyLab"]), Paragraph("github.com/fam9420/trabajo-final-unlu", styles["BodyLab"])],
        [Paragraph("<b>Entorno</b>", styles["BodyLab"]), Paragraph("Proyecto unlu-ia-murillo, region us-central1 (zona us-central1-a)", styles["BodyLab"])],
        [Paragraph("<b>Modelo</b>", styles["BodyLab"]), Paragraph("Detector G+G2b (RandomForest + Regresion Logistica), 15 features, bundle 6.95 MB", styles["BodyLab"])],
        [Paragraph("<b>Curso</b>", styles["BodyLab"]), Paragraph("Diplomatura de Posgrado en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)", styles["BodyLab"])],
    ], colWidths=[4.2 * cm, 12.8 * cm], style=TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ])),
    Spacer(1, 0.35 * cm),
    Paragraph("El objetivo fue desplegar en Google Cloud el detector de spikes del costo marginal del MEM "
              "(entrenado en el Modulo 1) como un servicio FastAPI sobre GKE, con infraestructura como codigo, "
              "CI/CD con OIDC, ciclo de vida versionado en GCS + Postgres, alertas y pruebas de carga. "
              "El sistema queda como plataforma base reutilizable para el Modulo 4.", styles["BodyLab"]),
    PageBreak(),
]

story += [
    Paragraph("Contexto", styles["SectionLab"]),
    Paragraph("El Mercado Electrico Mayorista argentino publica hora a hora el costo marginal operativo: "
              "el costo de producir un MWh adicional, fijado por la unidad marginal despachada. Es una señal "
              "que mueve decisiones reales de despacho, generacion y comercializacion, aunque no determina la "
              "tarifa del usuario residencial (que es plana). En el Modulo 1 se entreno un detector de spikes: "
              "dias con horas de costo inusualmente alto respecto de su propio regimen reciente.", styles["BodyLab"]),
    Paragraph("Este Modulo 2 lleva ese detector a produccion en Google Cloud, montando la plataforma "
              "reutilizable del proyecto integrador: infraestructura como codigo, contenedores, Kubernetes, "
              "CI/CD con OIDC, ciclo de vida versionado del modelo y una base de datos. El Modulo 4 reutilizara "
              "esta misma plataforma para el agente conversacional (LLM + MCP).", styles["BodyLab"]),
    Paragraph("Fuentes: CAMMESA (costo marginal operado y demanda del SADI) y Open-Meteo (temperatura de GBA, "
              "Cordoba y Rosario), ambas publicas.", styles["BodyLab"]),
    Paragraph("Que se desplego. El servicio responde una pregunta concreta para cada dia: cual es la probabilidad "
              "de que manana haya un pico de precio, y en que franja del dia (pico de 18 a 23 h o resto de 5 a "
              "18 h)? Son tres modelos chicos de scikit-learn (dos Random Forest y una regresion logistica) que "
              "combinan 15 datos conocidos a la hora de pronosticar: el precio y la demanda de los dias previos, "
              "la temperatura de las tres zonas, el calendario y cuantos picos hubo en los ultimos dias.",
              styles["BodyLab"]),
    Paragraph("Entrenamiento local. El modelo se entreno en la computadora local (no en la nube) sobre unos 7 "
              "anios de historia del MEM (2019-2026, unas 61.000 horas), en unos 18 segundos, y el resultado es "
              "un unico archivo de 6,95 MB. Ese archivo se incluye dentro de la imagen del servicio al "
              "construirla, y el contenedor lo carga al arrancar: la nube solo lo sirve, no lo reentrena. Los "
              "umbrales de decision se fijaron una sola vez con datos de validacion, antes de mirar el periodo "
              "de prueba.", styles["BodyLab"]),
    Paragraph("La validacion es cronologica (nunca mezcla aleatoria de fechas), contra un baseline de "
              "persistencia, con un hold-out honesto de invierno 2026 preregistrado que el detector supera en "
              "PR-AUC (docs/decisiones-m1.md).", styles["BodyLab"]),
    PageBreak(),
]

story += [
    Paragraph("Arquitectura", styles["SectionLab"]),
    Paragraph("Componentes del sistema y sus relaciones: GitHub dispara CI/CD con OIDC; Terraform levanta "
              "la red, GKE y Artifact Registry; Helm despliega el servicio, la base y los jobs; el modelo se "
              "versiona en GCS y se registra en Postgres.", styles["BodyLab"]),
    Spacer(1, 0.15 * cm),
    framed([image_file("docs/arquitectura.png", 13 * cm)]),
    Paragraph("Evidencia: diagrama de arquitectura del Modulo 2.", styles["CaptionLab"]),
    PageBreak(),
]

story += page(
    "1.1",
    "Pipeline CI/CD con OIDC",
    "ci.yml ejecuta los tests del modelo, construye las imagenes model y jobs, verifica /healthz y publica "
    "en Artifact Registry autenticando por Workload Identity Federation (sin claves de larga duracion). "
    "Los tags son el SHA del commit (nunca latest).",
    image("01-ci-cicd.png", 8.5 * cm),
    "Workflow ci en verde: test, build, build-jobs, publish y publish-jobs.",
)

story += page(
    "2.1",
    "Terraform aplica la infraestructura",
    "deploy.yml aplica el entorno dev (red, GKE zonal y Artifact Registry) con state remoto en GCS, y deja el "
    "cluster m2-dev-gke con node pool e2-medium (autoscaling 1..3) para no quemar presupuesto.",
    [image("02-deploy-cd.png", 7.5 * cm), Spacer(1, 0.25 * cm), image("05-gke-cluster.png", 6.5 * cm)],
    "Workflow deploy en verde y cluster m2-dev-gke con node pool e2-medium.",
)

story += page(
    "3.1",
    "Helm despliega y prueba el servicio",
    "Helm instala postgres (StatefulSet + PVC), model (Deployment + Service + HPA) y jobs (CronJobs + exporter). "
    "El endpoint /predict responde con la version detector-G2b-2026-06-30 y /healthz en 200.",
    [image("07-pods-hpa.png", 7.0 * cm), Spacer(1, 0.25 * cm),
     image("08-endpoint-predict-b.png", 5.5 * cm)],
    "Pods/HPA en Running y respuesta de /healthz y /predict.",
)

story += page(
    "4.1",
    "Imagenes en Artifact Registry",
    "Las imagenes model y jobs quedan publicadas en el repositorio trabajo-final, identificadas por el SHA del "
    "commit. El bundle del detector se hornea en la imagen durante el build.",
    image("04-artifact-registry.png", 8.0 * cm),
    "Artifact Registry: repositorio trabajo-final con las imagenes model y jobs.",
)

story += page(
    "5.1",
    "Ciclo de vida versionado",
    "schema.sql crea las tablas del ciclo de vida y versionar sube el bundle a GCS (model.joblib + metadata.json) "
    "y registra la version en Postgres con una regla de promocion por PR-AUC estricto.",
    [image("09-versionado-gcs.png", 6.5 * cm), Spacer(1, 0.25 * cm), image("10-postgres-versiones.png", 6.5 * cm)],
    "Versiones en GCS y registro en Postgres con active=true.",
)

story += page(
    "6.1",
    "Seguridad y presupuesto",
    "La autenticacion de CI/CD usa Workload Identity Federation con dos service accounts (ci-artifact-writer y "
    "gh-deployer). Se conserva el budget de cuenta alerta-unlu (100 USD) y se agrega M2 monthly budget (30 USD) "
    "por IaC, con umbrales al 50/90/100 por ciento.",
    [image("03-variables-oidc.png", 7.0 * cm), Spacer(1, 0.25 * cm), image("06-budgets.png", 5.5 * cm)],
    "Variables de repositorio (OIDC) y budgets activos en Billing.",
)

story += page(
    "7.1",
    "Pruebas de carga",
    "Matriz de k6 como Job dentro del cluster: replicas 1/3/5 por carga 1/2/5/10 VUs, con 0 por ciento de errores "
    "en las 12 celdas. La latencia base es de ~150 ms por request; una replica satura (~3 rps) mientras 3-5 "
    "replicas agregan capacidad (~13-15 rps). El HPA aporta bajo carga concurrente, no en la operacion normal "
    "(24 predicciones por dia). Detalle en docs/fase5-resultados.md.",
    image("11-loadtest-hpa.png", 8.5 * cm),
    "Tabla de resultados de carga (docs/fase5-resultados.md) junto al HPA.",
)

story += page(
    "8.1",
    "Cleanup y cierre",
    "Al terminar se pausa el cluster con enable_gke=false; se conservan red, Artifact Registry, buckets GCS, "
    "WIF y budgets. No quedan clusters activos ni nodos facturando.",
    image("12-cleanup-pausa.png", 5.0 * cm),
    "gcloud container clusters list vacio tras pausar el cluster.",
)

doc = SimpleDocTemplate(
    str(OUTPUT),
    pagesize=A4,
    rightMargin=1.5 * cm,
    leftMargin=1.5 * cm,
    topMargin=1.35 * cm,
    bottomMargin=1.8 * cm,
    title="Modulo 2 - Infraestructura Tecnologica para IA - Agustin Murillo",
    author="Agustin Murillo",
)
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(OUTPUT)
