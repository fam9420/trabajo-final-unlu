"""Orden canónico de features del detector G + G2b (debe coincidir con el bundle)."""

FEATURE_ORDER = [
    "spikes_ayer",
    "spikes_tarde_ayer",
    "spikes_7d",
    "cm_max_ayer_rel",
    "cm_tarde_ayer_rel",
    "dem_prev_max",
    "temp_gba_max_ayer",
    "temp_cba_max_ayer",
    "temp_ros_max_ayer",
    "pico_ayer",
    "resto_ayer",
    "dow",
    "mes",
    "feriado",
    "es_fin_de_semana",
]
