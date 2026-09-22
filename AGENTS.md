# Prompts por Módulo — Diplomatura Agentes de IA (UNLu)

Contexto compartido a incluir siempre que uses estos prompts con un agente: el proyecto integrador es un sistema de optimización de red eléctrica que se construye módulo a módulo. Cada prompt está pensado para que un agente de planificación (Claude, ChatGPT, o un agente con herramientas) te devuelva un desglose de tareas, cronograma y riesgos — no código directamente.

---

## Prompt Base (pegar antes de cada prompt de módulo)

```
Contexto del proyecto integrador:

Soy ingeniero eléctrico con 5 años de experiencia en modelado de redes de distribución
(pandapower en entorno profesional). Estoy cursando una diplomatura en desarrollo de
agentes de IA en la nube (Universidad de Luján) con 4 módulos secuenciales de orden fijo.

El proyecto integrador conecta los 4 módulos en un solo sistema:
- Módulo 1: Clasificador de banda de precio spot del MEM (CAMMESA) en FastAPI
- Módulo 2: Infraestructura cloud-native (Docker + GCP + Terraform + GKE), incluye
  pandapower containerizado
- Módulo 3: Predictor de generación renovable (LSTM/TFT) con datos satelitales de
  Google AlphaEarth + histórico CAMMESA, explicado con SHAP
- Módulo 4: Servidor MCP que expone pandapower + el predictor del Módulo 3 a un
  agente LLM para consultas operativas de red

Todo el desarrollo se hace en repos personales, con datasets públicos (CAMMESA, Visual
Margo, AlphaEarth, casos IEEE, OpenStreetMap), fuera de horario laboral, sin ninguna
superposición con proyectos de mi empleo actual.

Restricciones reales: trabajo full-time en una consultora de servicios públicos
(finaliza un encargo relacionado con pandapower en 1-2 meses), por lo que la
disponibilidad semanal para el proyecto es limitada y variable.
```

---

## Prompt Módulo 1 — Clasificador de Precio Spot

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo: construir un clasificador de banda de precio spot
del MEM (Bajo / Medio / Alto / Spike) usando datos históricos de CAMMESA, con
features de hora del día, día de semana, demanda histórica, temperatura y radiación
solar (estas dos últimas para reutilizar en el Módulo 3).

Actuá como planificador de proyecto técnico. Necesito que:

1. Desglosés el trabajo en tareas concretas y secuenciales, agrupadas en fases
   (ingesta de datos, feature engineering, entrenamiento, evaluación, despliegue API).
2. Para cada tarea, estimés un rango de horas realista considerando que tengo
   experiencia en ingeniería eléctrica pero no soy data scientist de formación.
3. Identifiqués los 3 riesgos más probables de bloqueo (ej. disponibilidad real de
   datos abiertos de CAMMESA, calidad de series históricas, definición de umbrales
   para las bandas de precio) y una mitigación concreta para cada uno.
4. Sugerías qué dejar simplificado en esta primera entrega si el tiempo aprieta,
   sin comprometer que el clasificador sea un modelo real evaluado con métricas
   honestas (no un placeholder).
5. Marcués explícitamente qué decisiones de esta etapa (nombres de features,
   estructura de la API, formato de los datos) impactan directamente en el
   Módulo 3, para no tener que rehacer trabajo después.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 2 — Infraestructura Cloud-Native

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo: containerizar la API del Módulo 1 con Docker,
desplegarla en GCP con infraestructura como código (Terraform) y GKE con
autoescalado, CI/CD básico y observabilidad de modelos. Además, containerizar
pandapower como segundo servicio (no es el entregable evaluado del módulo, pero
necesito que esté corriendo en la nube antes del Módulo 4).

Actuá como planificador de proyecto técnico e infraestructura. Necesito que:

1. Desglosés el trabajo en dos pistas paralelas: (a) lo que el módulo evalúa
   formalmente sobre la API del Módulo 1, y (b) el trabajo adicional de
   containerizar y desplegar pandapower.
2. Identifiqués qué partes de (b) pueden reutilizar directamente la infraestructura
   de Terraform/GKE de (a), para no duplicar esfuerzo.
3. Marqués los puntos donde suele fallar un despliegue de este tipo por primera vez
   (permisos de GCP, costos de GKE si queda mal configurado el autoescalado, límites
   de red al exponer pandapower como servicio) y cómo detectarlos temprano.
4. Me des un orden de prioridad: si el tiempo no alcanza para las dos pistas, qué
   sacrificar sin afectar la evaluación del módulo.
5. Estimés un presupuesto aproximado de costos de GCP para este módulo si se sigue
   buenas prácticas de apagado de recursos fuera de uso.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 3 — Predictor de Generación Renovable con AlphaEarth

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo: entrenar un modelo de deep learning (LSTM o
Temporal Fusion Transformer) que prediga generación solar/eólica a 24-72hs,
combinando datos satelitales de Google AlphaEarth con el histórico de CAMMESA y
las mismas variables climáticas usadas en el Módulo 1 (temperatura, radiación
solar). Explicabilidad con SHAP. Comparación de desempeño contra el clasificador
del Módulo 1 como baseline.

Actuá como planificador de proyecto técnico especializado en ML aplicado. Necesito
que:

1. Desglosés el trabajo en fases: acceso y preprocesamiento de datos AlphaEarth,
   alineación temporal/espacial con series de CAMMESA, diseño del modelo,
   entrenamiento, interpretabilidad con SHAP, y comparación contra el baseline.
2. Marqués esto como el módulo de mayor riesgo de tiempo del proyecto completo, y
   me des una estimación realista de cuántas iteraciones de entrenamiento son
   razonables esperar antes de llegar a un modelo presentable (no óptimo).
3. Identifiqués específicamente los riesgos de trabajar con datos satelitales por
   primera vez: formato de los datos de AlphaEarth, resolución espacial vs. la
   granularidad que necesito, y volumen de datos vs. recursos de cómputo
   disponibles.
4. Sugerías un plan B de scope reducido: si el tiempo no alcanza para AlphaEarth
   completo, qué versión simplificada (menos variables satelitales, ventana
   temporal más corta) sigue siendo defendible como entrega del módulo.
5. Definás qué artefactos de este módulo (el modelo entrenado, las predicciones,
   los pesos) necesito exportar en un formato que el Módulo 4 pueda consumir
   directamente vía API.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 4 — Servidor MCP / Agente de Optimización de Red

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo (trabajo integrador final): construir un servidor
MCP que exponga (a) el modelo de red pandapower desplegado en el Módulo 2 para
validar restricciones físicas, y (b) el predictor de generación del Módulo 3, a un
agente LLM que pueda responder preguntas operativas del tipo "¿puedo inyectar X MW
en el nodo Y sin violar restricciones térmicas?". Pyomo (optimización de despacho)
queda como extensión opcional, no como requisito de esta entrega.

Actuá como planificador de proyecto técnico especializado en agentes de IA y
sistemas MCP. Necesito que:

1. Desglosés el trabajo en fases: diseño de las tools MCP (qué funciones expone el
   servidor), integración con pandapower y el predictor ya desplegados, diseño de
   prompts/instrucciones del agente, pruebas de casos de uso reales, y demo final.
2. Definás una lista mínima de 4-6 tools MCP concretas que el servidor debería
   exponer, con su input/output esperado, priorizando las que mejor demuestran
   valor B2B (consulta de restricciones, consulta de predicción, simulación de
   escenario).
3. Identifiqués los riesgos de integrar dos servicios ya existentes (Módulo 2 y
   Módulo 3) bajo una interfaz MCP común, en particular problemas de latencia,
   formatos de datos incompatibles entre ambos servicios, y manejo de errores
   cuando el agente pide algo que pandapower no puede resolver (infeasibility).
4. Me des un criterio claro de cuándo incorporar Pyomo como extensión y cuándo
   descartarlo directamente para esta entrega, en función del tiempo restante.
5. Sugerías 2-3 escenarios de demo concretos que muestren el sistema completo
   funcionando de punta a punta (predicción → validación de red → respuesta del
   agente), pensados para una presentación final ante evaluadores.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Nota de uso

Estos prompts están diseñados para pedirle *planificación*, no implementación, al
agente que uses. Una vez que tengas el desglose de tareas de cada módulo, podés
pasarle ese mismo checklist a un agente de codificación (Claude Code, Cursor, etc.)
tarea por tarea, en lugar de pedirle el módulo completo de una sola vez.