# Datos de entrenamiento del detector (snapshot)

`model/train.py` busca, en este orden:

1. `../artifacts/spike_detector.joblib` — bundle real producido por el pipeline del
   M1 (`python -m module1.src.train.export_detector`). Si existe, se usa tal cual.
   **Es el camino normal**: el bundle se hornea en la imagen (ver Dockerfile).
2. `spike_train.csv` — snapshot con columnas de features (ver `model/features.py`)
   más `y_total, y_pico, y_resto`.
3. Dataset sintético determinista — solo para que el build y los tests de CI
   funcionen sin datos (fallback, `model_version` = `dev-synthetic-fallback`).

El bundle real se generó con las features de G + G2b (sin valle) del M1:

- 9 numéricas: `spikes_ayer, spikes_tarde_ayer, spikes_7d, cm_max_ayer_rel,
  cm_tarde_ayer_rel, dem_prev_max, temp_gba_max_ayer, temp_cba_max_ayer, temp_ros_max_ayer`
- 2 de bloque: `pico_ayer, resto_ayer`
- 4 de calendario: `dow, mes, feriado, es_fin_de_semana`

Umbrales OOF congelados (regla P>=0.40): total 0.227 (RF), pico 0.3173 (RF),
resto 0.4271 (logit). Metadatos en `artifacts/spike_detector.metadata.json`.
