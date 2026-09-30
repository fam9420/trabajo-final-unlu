# Prompts por Módulo — Diplomatura en Desarrollo de Soluciones de IA Generativa en la Nube (UNLu)

Versión ajustada a los 4 programas oficiales y a un presupuesto real de ~20 horas de proyecto por módulo. Cada prompt está pensado para que un agente de planificación te devuelva un desglose de tareas, riesgos y recortes — no código.

**Decisión de alcance (opción A):** la red eléctrica del proyecto es un subsistema regional real del SADI: regiones Centro + Cuyo, con 500 kV y 220 kV completos y 132 kV solo donde se conectan los parques solares elegidos. Se incluye Cuyo para que la cadena completa sea verificable: los parques del Módulo 3 son parques reales conectados en nodos reales del modelo, y los diagnósticos del agente se pueden contrastar con la planilla de nodos saturados de CAMMESA. El subsistema se convierte desde la base PSS/E pública de CAMMESA y trabajado sobre escenarios estáticos (pico, resto, valle). La reproducción hora por hora de la operación real (tabla de correspondencia CAMMESA ↔ modelo) queda fuera de la diplomatura, como proyecto posterior.

**Paso previo, antes de empezar el Módulo 2:** descargar la base PSS/E y los unifilares, revisar las condiciones de uso y hacer una prueba de conversión a pandapower en un par de sesiones. Si convierte razonablemente bien, se sigue con el subsistema regional. Si se complica, el plan B del Módulo 4 es una red de prueba IEEE.

---

## Prompt Base (pegar antes de cada prompt de módulo)

```
Contexto del proyecto integrador:

Soy ingeniero eléctrico con 5 años de experiencia en modelado de redes eléctricas
(pandapower en entorno profesional). Estoy cursando la Diplomatura de Posgrado en
Desarrollo de Soluciones de Inteligencia Artificial Generativa en la Nube
(Universidad Nacional de Luján), con 4 cursos secuenciales de orden fijo:

1. Introducción a la Inteligencia Artificial (fundamentos ML, redes neuronales
   básicas, ética)
2. Infraestructura Tecnológica para IA (cloud, IaC con Terraform, CI/CD, Docker +
   Kubernetes, MLOps)
3. Aprendizaje Profundo y Redes Neuronales (CNN, RNN/LSTM, transfer learning,
   interpretabilidad)
4. Inteligencia Artificial Generativa (LLMs, modelos de difusión, FastAPI + Docker +
   Kubernetes, protocolo MCP)

Hago todos los trabajos en forma individual. Cada módulo tiene aproximadamente
16-20 horas de cursada y 20 horas de trabajo de proyecto: el plan tiene que entrar
en ese presupuesto, así que priorizá un entregable sólido y acotado sobre uno
ambicioso e incompleto.

Mi proyecto integrador conecta los 4 módulos en un sistema sobre la red eléctrica
argentina:
- Módulo 1: Clasificador de banda del costo marginal horario del MEM (CAMMESA),
  con datos a nivel sistema nacional y features estándar de pronóstico de precios
  (costo marginal rezagado, demanda, generación por tecnología rezagada,
  calendario, temperatura de las principales zonas de demanda). Comparación de un
  baseline ingenuo, regresión logística y Random Forest.
- Módulo 2: Despliegue del clasificador del Módulo 1 con Terraform, Docker,
  Kubernetes y CI/CD. En paralelo, conversión a pandapower del subsistema
  Centro + Cuyo del SADI desde la base PSS/E de CAMMESA, validada contra el caso
  original.
- Módulo 3: Predictor de generación de 5 a 10 parques solares de Cuyo conectados
  al subsistema, elegidos por calidad de datos, con LSTM o
  arquitectura con atención, usando datos meteorológicos horarios de Open-Meteo
  como insumo principal y la generación por central de CAMMESA como objetivo.
- Módulo 4: Agente conversacional (LLM) que, mediante un servidor MCP, consulta el
  subsistema Centro + Cuyo en pandapower y el predictor del Módulo 3 para
  responder preguntas como "¿puedo inyectar X MW más en esta estación en el
  escenario de pico sin violar restricciones?" o "¿qué margen de evacuación tiene
  la generación solar de esta zona?", generando explicaciones en lenguaje natural
  que se pueden contrastar con la planilla de nodos saturados de CAMMESA.

Fuentes de datos, todas públicas: CAMMESA (base del SADI en formato PSS/E,
unifilares por tensión, GeoSADI, costos marginales, demanda y generación
horarias, planilla de nodos y zonas con saturación de transporte), capa de
estaciones transformadoras de la IDE de la Secretaría de Energía, datos
meteorológicos de Open-Meteo (API gratuita de uso no comercial, adecuada para el
fin educativo del proyecto).
```

---

## Prompt Módulo 1 — Clasificador de Banda del Costo Marginal

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo (línea temática: clasificación supervisada, según
el programa oficial "Introducción a la Inteligencia Artificial"): construir un
clasificador de banda del costo marginal operativo horario del MEM (Bajo / Medio /
Alto, y Spike solo si el histórico tiene casos suficientes) con datos de CAMMESA.
Uso el costo marginal operativo y no el precio sancionado, porque refleja la
unidad marginal despachada y no los topes regulatorios.

Alcance de los datos: nivel sistema nacional. El costo marginal del MEM se forma
para todo el SADI, así que demanda y generación se toman a nivel sistema aunque el
resto del proyecto trabaje sobre las regiones Centro y Cuyo.

Features del entregable, alineadas con la práctica estándar de pronóstico de
precios eléctricos (Weron 2014; benchmark de Lago et al. 2021, epftoolbox):
- Costo marginal rezagado: misma hora del día anterior (t-24) y de la semana
  anterior (t-168). Suele ser el predictor más fuerte.
- Demanda del sistema (rezagada o pronosticada/programada).
- Generación por tecnología rezagada (térmica, hidráulica, nuclear, eólica,
  solar). La hidráulica rezagada funciona además como proxy de hidraulicidad.
- Calendario: hora, día de semana, feriados, mes.
- Temperatura de las principales zonas de demanda (Gran Buenos Aires como mínimo,
  más Córdoba y Rosario, o un promedio ponderado por demanda), de Open-Meteo.

Drivers que quedan fuera del entregable y se documentan como trabajo futuro:
niveles y caudales de embalses, disponibilidad de gas y uso de combustibles
líquidos o GNL, intercambios internacionales, cambios regulatorios. También se
menciona que la industria usa principalmente modelos fundamentales (simulación de
despacho hidrotérmico), y que este trabajo es un enfoque estadístico
complementario.

Reglas de diseño:
- Sin fuga de información: solo se usan datos disponibles al momento de predecir.
  La generación y la demanda de la misma hora no se usan como feature; van
  rezagadas o como valores programados (predespacho).
- Validación cronológica, nunca mezcla aleatoria de fechas.
- Si el histórico abarca regímenes regulatorios distintos, acotar el período o
  marcarlo explícitamente.

Modelos a comparar:
- Baseline ingenuo: predice para cada hora la banda observada a la misma hora del
  día anterior. Es el piso que cualquier modelo tiene que superar.
- Regresión logística: baseline lineal e interpretable, incluido en el programa.
- Random Forest: modelo principal, para capturar interacciones no lineales.

El entregable no requiere servir el modelo como API: el foco de la evaluación es
la coherencia metodológica, la calidad del modelo, la pertinencia de las métricas
y la reflexión crítica sobre alcances, limitaciones e implicancias éticas.

Actuá como planificador de proyecto técnico. Necesito que:

1. Desglosés el trabajo en tareas concretas y secuenciales (obtención de datos,
   preparación y construcción de rezagos, entrenamiento, evaluación, reflexión
   ética) que entren en ~20 horas de proyecto.
2. Verifiqués qué reportes públicos de CAMMESA contienen costo marginal, demanda y
   generación por tecnología con resolución horaria, y cómo unificarlos.
3. Identifiqués los 3 riesgos más probables (disponibilidad y formato de datos,
   definición de umbrales de las bandas, desbalance de clases) con una
   mitigación concreta para cada uno.
4. Definás las métricas por clase y cómo presentar la comparación entre el
   baseline ingenuo, la regresión logística y Random Forest, de forma que quede
   claro cuánto aporta cada paso de complejidad.
5. Marqués qué decisiones de esta etapa impactan en el Módulo 3 (nombres de
   centrales, formato temporal, uso de Open-Meteo), para no rehacer trabajo.
6. Propongás un esquema de reflexión ética y de limitaciones específico al
   dominio: a quién afecta un error de predicción, sesgo por años hidrológicos
   distintos, drivers omitidos, cambios regulatorios, diferencia con los modelos
   fundamentales que usa la industria.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 2 — Infraestructura Cloud-Native + Red Regional del SADI

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo (según el programa oficial "Infraestructura
Tecnológica para IA"): desplegar el clasificador del Módulo 1 con Infraestructura
como Código (Terraform u OpenTofu), Docker, Kubernetes (GKE u otro servicio
administrado) y un pipeline CI/CD (GitHub Actions). El programa lo estructura en
TPs incrementales: TP1 cloud + IaC, TP2 Docker + Kubernetes, TP3 CI/CD, TP Final
integrador en escenario híbrido o multicloud.

Pista paralela, no evaluada por este módulo pero bloqueante para el Módulo 4:
convertir a pandapower el subsistema Centro + Cuyo del SADI (500 kV y 220 kV
completos; 132 kV solo en las zonas donde se conectan los parques solares del
Módulo 3) desde la "Base de Datos para Estudios
Eléctricos en el SADI (Formato PSS/E)" de CAMMESA. pandapower no importa PSS/E de
forma nativa; la ruta prevista es PSS/E → GridCal → MATPOWER → pandapower, o la
que resulte más confiable en la prueba previa. El subsistema se trabaja sobre los
escenarios estáticos de la base (pico, resto, valle). No se construye la
reproducción horaria con datos operativos de CAMMESA.

Actuá como planificador de proyecto técnico e infraestructura. Necesito que:

1. Desglosés el trabajo en dos pistas: (a) los TPs oficiales sobre el
   clasificador, que tienen prioridad y deben entrar en las ~20 horas del módulo,
   y (b) la conversión del subsistema regional, planificada como trabajo adicional
   acotado.
2. Para la pista (b), definás cómo recortar el subsistema: qué barras y ramas
   conservar en Centro y Cuyo, cómo representar el resto del SADI (NOA, Litoral,
   GBA, Comahue) en la frontera mediante equivalentes o inyecciones fijas tomadas
   del caso base, y cómo verificar que el recorte no distorsiona los flujos
   internos, en particular en los corredores entre Cuyo y Centro.
   Coordiná con el Módulo 3: los nodos de 132 kV a conservar dependen de qué
   parques se elijan, así que la lista de parques candidatos tiene que estar
   definida antes de cerrar el recorte.
3. Definás un protocolo de validación mínimo: comparar tensiones y flujos del
   subsistema convertido contra el caso PSS/E original, con tolerancias
   razonables, y qué elementos suelen perderse en la conversión (transformadores
   de tres devanados, compensadores, límites térmicos). Los unifilares por tensión
   de CAMMESA son la referencia para revisar la topología.
4. Incluyas la revisión de las condiciones de uso de la base PSS/E para definir
   si se presenta como fuente abierta o como fuente pública con atribución.
5. Identifiqués qué partes de la infraestructura de (a) reutiliza (b) para
   exponer pandapower como servicio sin duplicar trabajo.
6. Marqués los puntos donde suele fallar un primer despliegue (permisos cloud,
   costos de Kubernetes con autoescalado mal configurado) y un presupuesto
   aproximado de costos con apagado de recursos fuera de uso.
7. Definás el criterio de corte: si al terminar el módulo la conversión no está
   validada, cuánto tiempo más se le da antes de pasar al plan B (red IEEE) para
   el Módulo 4.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 3 — Predictor de Generación Renovable

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo (según el programa oficial "Aprendizaje Profundo y
Redes Neuronales"): entrenar un modelo de deep learning (LSTM, o una arquitectura
con atención) que prediga la generación horaria a 24-72 hs de 5 a 10 parques
solares de Cuyo conectados al subsistema Centro + Cuyo del Módulo 2. Trabajar con
una sola tecnología simplifica el modelo y el análisis de errores, y usar parques
reales del subsistema permite que el Módulo 4 los vincule con nodos reales del
modelo de red.

Insumo principal: datos meteorológicos horarios de Open-Meteo (irradiancia,
nubosidad, temperatura, viento). Variable
objetivo: generación horaria por central publicada por CAMMESA. Los embeddings de
AlphaEarth son opcionales, solo como características estáticas de cada sitio si
el tiempo alcanza.

Punto metodológico clave: si se entrena con datos meteorológicos históricos
observados (reanálisis) y luego se predice con pronósticos, el modelo recibe en
operación datos con más error que en entrenamiento y rinde peor que en la
evaluación. Preferir la API de pronósticos históricos archivados de Open-Meteo
para entrenar con lo que realmente se pronosticaba; si no alcanza el tiempo o la
cobertura histórica, usar reanálisis y documentarlo como limitación.

El programa pide justificar la arquitectura, las técnicas de entrenamiento
(regularización, transfer learning si aplica, optimización de hiperparámetros),
métricas apropiadas, interpretación del modelo y reflexión sobre fortalezas y
limitaciones.

Actuá como planificador de proyecto técnico especializado en ML aplicado.
Necesito que:

1. Desglosés el trabajo en fases que entren en ~20 horas: selección de parques,
   obtención de datos de Open-Meteo (pronósticos archivados o reanálisis) y
   alineación con la generación de CAMMESA,
   baseline simple (persistencia o modelo lineal), diseño y entrenamiento del
   modelo, interpretación, reflexión.
2. Propongás el criterio de selección de los parques solares de Cuyo
   (antigüedad del histórico, completitud de datos, potencia instalada,
   ubicación en distintos nodos del subsistema) y verifiqués la cobertura
   temporal real de los pronósticos archivados de Open-Meteo para definir el
   período de entrenamiento. La lista de parques candidatos tiene que estar
   definida temprano, porque condiciona qué nodos de 132 kV conserva el recorte
   de red del Módulo 2.
3. Definás cómo tratar los problemas típicos de estos datos: curtailment o
   restricciones de despacho que bajan la generación sin causa meteorológica,
   indisponibilidades, horas nocturnas. Proponé además cómo identificar y
   registrar los episodios de generación recortada (generación real claramente
   por debajo de la esperada con buen recurso solar), porque son evidencia de
   congestión que el Módulo 4 puede usar para validar sus diagnósticos.
4. Definás baselines y métricas (por ejemplo persistencia y error normalizado
   por potencia instalada) para que la mejora del modelo profundo sea medible.
5. Sugerías un plan B de alcance reducido (un solo parque, horizonte más corto)
   que siga siendo defendible.
6. Definás el formato de salida de las predicciones para que el Módulo 4 las
   consuma vía una tool MCP.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Prompt Módulo 4 — Agente Generativo con MCP sobre la Red Regional

```
[Pegar el Prompt Base arriba]

Tarea específica de este módulo (según el programa oficial "Inteligencia
Artificial Generativa", Unidad 5: FastAPI, Docker + Kubernetes y protocolo MCP):
construir un agente conversacional basado en un LLM (local vía Ollama/llama.cpp o
por API) que, mediante un servidor MCP, consulte el subsistema Centro + Cuyo en
pandapower (Módulo 2) y el predictor de generación de los parques solares de Cuyo
(Módulo 3), y responda en lenguaje natural preguntas como "¿puedo inyectar X MW
más en esta estación en el escenario de pico sin violar restricciones térmicas o
de tensión?" o "¿qué margen de evacuación tiene la generación solar de esta
zona?". Los
escenarios son los estáticos de la base PSS/E (pico, resto, valle). Si la
conversión del SADI no quedó validada, el plan B es una red de prueba IEEE con
la misma arquitectura.

El componente generativo del trabajo es el LLM produciendo explicaciones
condicionadas por los resultados de las tools: el programa exige implementar y
evaluar el modelo generativo, no solo integrar herramientas. Evaluación con
LLM-as-judge y/o rúbrica humana. Despliegue containerizado con FastAPI.

Actuá como planificador de proyecto técnico especializado en agentes de IA
generativa. Necesito que:

1. Desglosés el trabajo en fases que entren en ~20 horas: elección y
   justificación del LLM, diseño de las tools MCP, instrucciones del agente,
   evaluación, pruebas, containerización y despliegue.
2. Definás 4 a 6 tools MCP con su input/output, incluyendo: búsqueda de
   estaciones por nombre, provincia o tensión (los nombres de barra de PSS/E son
   poco legibles; usar los nombres de los unifilares y la capa georreferenciada),
   consulta del estado de la red en un escenario, simulación de una inyección
   adicional, y consulta de la predicción de generación.
3. Propongás el esquema de evaluación de la calidad generativa: criterios del
   LLM-as-judge o rúbrica humana, set de preguntas de prueba y cómo documentarlo.
   Incluí dos referencias externas para validar los diagnósticos: la planilla de
   nodos y zonas con saturación de CAMMESA (comparar con la clasificación oficial
   en las estaciones del subsistema) y los episodios de generación solar
   recortada identificados en el Módulo 3 (verificar si el agente señala poco
   margen en las zonas donde efectivamente hubo recortes).
4. Identifiqués los riesgos de integración (latencia de un flujo de carga por
   consulta, no convergencia, formatos entre servicios) y el riesgo de
   sobreconfianza: las respuestas deben aclarar que son estudios estáticos sobre
   un caso base público, no un estudio de acceso válido ante CAMMESA o el ENRE.
5. Sugerías 2 o 3 escenarios de demo de punta a punta (predicción → simulación
   de red → explicación del agente) para la presentación final.

Entregame el resultado como un plan de proyecto con checklist, no como código.
```

---

## Nota de uso

Estos prompts piden *planificación*, no implementación. Con el checklist de cada módulo podés trabajar tarea por tarea con un agente de codificación (Claude Code, Cursor, etc.), en lugar de pedirle el módulo completo de una sola vez.
