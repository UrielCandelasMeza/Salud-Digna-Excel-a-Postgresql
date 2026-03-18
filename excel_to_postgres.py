"""
excel_to_postgres.py
--------------------
Carga todas las hojas del Excel a PostgreSQL respetando el esquema normalizado.

Requisitos:
    pip install pandas openpyxl psycopg2-binary sqlalchemy

Uso:
    python excel_to_postgres.py

Variables de entorno opcionales (o edita DB_CONFIG directamente):
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS, EXCEL_PATH
"""

import os
import sys
import logging
import pandas as pd
from sqlalchemy import create_engine, text

# ─── Configuración ────────────────────────────────────────────────────────────

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     os.getenv("DB_PORT", "5432"),
    "dbname":   os.getenv("DB_NAME", "nombrebd"),
    "user":     os.getenv("DB_USER", "postgres"), 
    "password": os.getenv("DB_PASS", "postgres"),
}

EXCEL_PATH = os.getenv(
    "EXCEL_PATH",
    "./Recursos Hackthon 2026.xlsx"
)

CHUNKSIZE = 5_000   # filas por lote para ventas (tabla grande)

# ─── Logger ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ─── Conexión ─────────────────────────────────────────────────────────────────

def get_engine():
    url = (
        f"postgresql+psycopg2://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}"
    )
    return create_engine(url, future=True)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def read_sheet(path: str, sheet: str, **kwargs) -> pd.DataFrame:
    log.info("Leyendo hoja '%s'…", sheet)
    df = pd.read_excel(path, sheet_name=sheet, **kwargs)
    log.info("  → %d filas, %d columnas", len(df), len(df.columns))
    return df


def upsert_df(engine, df: pd.DataFrame, table: str, conflict_col: str, chunksize: int = 1000):
    """
    Inserta filas ignorando duplicados por conflict_col (ON CONFLICT DO NOTHING).
    Útil para catálogos que ya tienen seed data en el DDL.
    """
    if df.empty:
        log.warning("  DataFrame vacío, se omite '%s'", table)
        return

    cols = ", ".join(df.columns)
    placeholders = ", ".join([f":{c}" for c in df.columns])
    sql = text(
        f"INSERT INTO {table} ({cols}) VALUES ({placeholders}) "
        f"ON CONFLICT ({conflict_col}) DO NOTHING"
    )

    records = df.to_dict(orient="records")
    inserted = 0
    with engine.begin() as conn:
        for i in range(0, len(records), chunksize):
            batch = records[i : i + chunksize]
            conn.execute(sql, batch)
            inserted += len(batch)
            log.info("  %s: %d/%d filas procesadas", table, min(inserted, len(records)), len(records))

    log.info("  ✓ '%s' completado", table)


def load_table(engine, df: pd.DataFrame, table: str, chunksize: int = 1000):
    """
    Trunca la tabla e inserta todos los registros en lotes.
    Para tablas operativas sin duplicados esperados.
    """
    if df.empty:
        log.warning("  DataFrame vacío, se omite '%s'", table)
        return

    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table} RESTART IDENTITY CASCADE"))
    log.info("  Tabla '%s' truncada", table)

    df.to_sql(table, engine, if_exists="append", index=False, chunksize=chunksize, method="multi")
    log.info("  ✓ '%s': %d filas insertadas", table, len(df))


def upsert_df_composite(engine, df: pd.DataFrame, table: str, conflict_cols: list, chunksize: int = 1000):
    """
    Inserta ignorando duplicados sobre una clave compuesta (ON CONFLICT DO NOTHING).
    Útil cuando el índice único es de múltiples columnas.
    """
    if df.empty:
        log.warning("  DataFrame vacío, se omite '%s'", table)
        return

    # Deduplicar en Python antes de enviar a la BD
    before = len(df)
    df = df.drop_duplicates(subset=conflict_cols)
    after = len(df)
    if before != after:
        log.warning("  %s: %d filas duplicadas eliminadas antes de insertar", table, before - after)

    cols         = ", ".join(df.columns)
    placeholders = ", ".join([f":{c}" for c in df.columns])
    conflict     = ", ".join(conflict_cols)
    sql = text(
        f"INSERT INTO {table} ({cols}) VALUES ({placeholders}) "
        f"ON CONFLICT ({conflict}) DO NOTHING"
    )

    records  = df.to_dict(orient="records")
    inserted = 0
    with engine.begin() as conn:
        for i in range(0, len(records), chunksize):
            batch = records[i : i + chunksize]
            conn.execute(sql, batch)
            inserted += len(batch)
            log.info("  %s: %d/%d filas procesadas", table, min(inserted, len(records)), len(records))

    log.info("  ✓ '%s' completado", table)


# ─── Transformaciones por hoja ─────────────────────────────────────────────────

def prep_ventas(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns={
        "Id":                      "id",
        "IdEstatus":               "id_estatus",
        "Estatus":                 "estatus",          # solo para cat_estatus
        "IdSucursal":              "id_sucursal",
        "Sucursal":                "sucursal",         # solo para sucursales
        "IdServicio":              "id_servicio",
        "IdReservacion":           "id_reservacion",
        "IdEstudio":               "id_estudio",
        "Estudio":                 "estudio",          # solo para catalogo_estudios
        "IdSubestudio":            "id_subestudio",
        "SubEstudio":              "sub_estudio",      # solo para cat_subestudios
        "IdPaquete":               "id_paquete",
        "IdPaciente":              "id_paciente",
        "FechaServicio":           "fecha_servicio",
        "IdSubEstudioPorSucursal": "id_subestudio_por_sucursal",
    })
    df["fecha_servicio"] = pd.to_datetime(df["fecha_servicio"]).dt.date
    return df


def prep_prioridad(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={
        "IdEstudio": "id_estudio",
        "Estudio":   "estudio",
        "Orden":     "orden",
    })[["id_estudio", "orden"]]


def prep_catalogo(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={
        "IdEstudio": "id_estudio",
        "Estudio":   "estudio",
    })


def extract_catalogo_completo(
    catalogo_raw: pd.DataFrame,
    ventas_raw: pd.DataFrame,
    consultorios_raw: pd.DataFrame,
    promedios_raw: pd.DataFrame,
) -> pd.DataFrame:
    """
    Construye el catálogo maestro uniendo la hoja oficial con cualquier
    id_estudio que aparezca en otras hojas y no esté en el catálogo.
    La hoja oficial tiene precedencia para el nombre.
    """
    base = catalogo_raw.rename(columns={"IdEstudio": "id_estudio", "Estudio": "estudio"})

    from_ventas = (
        ventas_raw[["IdEstudio", "Estudio"]]
        .drop_duplicates(subset=["IdEstudio"])
        .rename(columns={"IdEstudio": "id_estudio", "Estudio": "estudio"})
    )
    from_consultorios = (
        consultorios_raw[["IdEstudio", "Estudio"]]
        .drop_duplicates(subset=["IdEstudio"])
        .rename(columns={"IdEstudio": "id_estudio", "Estudio": "estudio"})
    )
    from_promedios = (
        promedios_raw[["IdEstudio"]]
        .drop_duplicates()
        .rename(columns={"IdEstudio": "id_estudio"})
        .assign(estudio=lambda df: "ESTUDIO_" + df["id_estudio"].astype(str))
    )

    combined = (
        pd.concat([base, from_ventas, from_consultorios, from_promedios])
        .drop_duplicates(subset=["id_estudio"])
        .sort_values("id_estudio")
        .reset_index(drop=True)
    )

    extras = set(combined["id_estudio"]) - set(base["id_estudio"])
    if extras:
        log.info("  catalogo_estudios: %d estudios extra desde otras hojas: %s",
                 len(extras), sorted(extras))

    return combined


def prep_promedios(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns={
        "IdSucursal": "id_sucursal",
        "IdEstudio":  "id_estudio",
        "Promedio":   "promedio",
        "Fecha":      "fecha",
    })
    df["fecha"] = pd.to_datetime(df["fecha"]).dt.date
    return df


def normalizar(s: str) -> str:
    """Quita acentos y pasa a mayúsculas para comparar nombres de estudios."""
    import unicodedata
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().upper().strip()


def prep_tiempos(df: pd.DataFrame, catalogo: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns={
        "ESTUDIO":                           "estudio",
        "Tiempo promedio de espera (min)":   "espera_min",
        "Tiempo promedio de atención (min)": "atencion_raw",
    })

    # Normalizar nombres para el merge (evita fallos por acentos)
    catalogo_norm = catalogo.copy()
    catalogo_norm["estudio_key"] = catalogo_norm["estudio"].apply(normalizar)
    df["estudio_key"] = df["estudio"].apply(normalizar)

    df = df.merge(
        catalogo_norm[["id_estudio", "estudio_key"]],
        on="estudio_key",
        how="left"
    ).drop(columns=["estudio_key"])

    missing = df[df["id_estudio"].isna()]["estudio"].tolist()
    if missing:
        log.warning("  Estudios sin id en catálogo: %s", missing)

    # atencion_raw puede ser int o "Variable" (string)
    df["atencion_variable"] = df["atencion_raw"].apply(
        lambda x: isinstance(x, str) and x.strip().lower() == "variable"
    )
    df["atencion_min"] = pd.to_numeric(df["atencion_raw"], errors="coerce").astype("Int64")

    return df[["id_estudio", "espera_min", "atencion_min", "atencion_variable"]].dropna(subset=["id_estudio"])


def prep_consultorios(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns={
        "Id":                   "id",
        "IdSucursal":           "id_sucursal",
        "Sucursal":             "sucursal",
        "IdEstudio":            "id_estudio",
        "Estudio":              "estudio",
        "CantidadConsultorios": "cantidad",
    })
    # Conservar solo columnas de la tabla; id_sucursal+id_estudio es la clave real
    return df[["id_sucursal", "id_estudio", "cantidad"]]


# ─── Catálogos derivados de Ventas / Consultorios ─────────────────────────────

def extract_cat_estatus(ventas_raw: pd.DataFrame) -> pd.DataFrame:
    return (
        ventas_raw[["IdEstatus", "Estatus"]]
        .drop_duplicates()
        .rename(columns={"IdEstatus": "id_estatus", "Estatus": "estatus"})
        .sort_values("id_estatus")
    )


def extract_sucursales(ventas_raw: pd.DataFrame, consultorios_raw: pd.DataFrame) -> pd.DataFrame:
    v = ventas_raw[["IdSucursal", "Sucursal"]].rename(columns={"IdSucursal": "id_sucursal", "Sucursal": "nombre"})
    c = consultorios_raw[["IdSucursal", "Sucursal"]].rename(columns={"IdSucursal": "id_sucursal", "Sucursal": "nombre"})
    return (
        pd.concat([v, c])
        .drop_duplicates(subset=["id_sucursal"])
        .sort_values("id_sucursal")
    )


def extract_subestudios(ventas_raw: pd.DataFrame) -> pd.DataFrame:
    return (
        ventas_raw[["IdSubestudio", "IdEstudio", "SubEstudio"]]
        .drop_duplicates(subset=["IdSubestudio"])
        .rename(columns={
            "IdSubestudio": "id_subestudio",
            "IdEstudio":    "id_estudio",
            "SubEstudio":   "sub_estudio",
        })
        .sort_values("id_subestudio")
    )


# ─── Pipeline principal ───────────────────────────────────────────────────────

def main():
    if not os.path.exists(EXCEL_PATH):
        log.error("No se encontró el archivo: %s", EXCEL_PATH)
        sys.exit(1)

    engine = get_engine()
    log.info("Conectado a PostgreSQL en %s/%s", DB_CONFIG["host"], DB_CONFIG["dbname"])

    # ── 1. Leer hojas raw ────────────────────────────────────────────────────
    ventas_raw        = read_sheet(EXCEL_PATH, "Ventas")
    prioridad_raw     = read_sheet(EXCEL_PATH, "Prioridad Atencion")
    catalogo_raw      = read_sheet(EXCEL_PATH, "Catálogo de estudios")
    promedios_raw     = read_sheet(EXCEL_PATH, "Promedios Espera")
    tiempos_raw       = read_sheet(EXCEL_PATH, "Tiempos promedio")
    consultorios_raw  = read_sheet(EXCEL_PATH, "Consultorios x Clinica")

    # ── 2. Preparar DataFrames ────────────────────────────────────────────────
    log.info("Transformando datos…")
    cat_estatus_df    = extract_cat_estatus(ventas_raw)
    sucursales_df     = extract_sucursales(ventas_raw, consultorios_raw)
    catalogo_df       = extract_catalogo_completo(catalogo_raw, ventas_raw, consultorios_raw, promedios_raw)
    subestudios_df    = extract_subestudios(ventas_raw)
    prioridad_df      = prep_prioridad(prioridad_raw)
    promedios_df      = prep_promedios(promedios_raw)
    tiempos_df        = prep_tiempos(tiempos_raw, catalogo_df)
    consultorios_df   = prep_consultorios(consultorios_raw)
    ventas_df         = prep_ventas(ventas_raw)[[          # solo columnas de la tabla
        "id", "id_estatus", "id_sucursal", "id_servicio",
        "id_reservacion", "id_estudio", "id_subestudio",
        "id_paquete", "id_paciente", "fecha_servicio",
        "id_subestudio_por_sucursal",
    ]]

    # ── 3. Cargar en orden (respetar FKs) ────────────────────────────────────
    log.info("=== Cargando catálogos base ===")
    upsert_df(engine, cat_estatus_df,   "cat_estatus",        "id_estatus")
    upsert_df(engine, sucursales_df,    "sucursales",          "id_sucursal")
    upsert_df(engine, catalogo_df,      "catalogo_estudios",   "id_estudio")

    log.info("=== Cargando catálogos dependientes ===")
    upsert_df(engine, subestudios_df,   "cat_subestudios",     "id_subestudio")
    upsert_df(engine, prioridad_df,     "prioridad_atencion",  "id_estudio")
    upsert_df(engine, tiempos_df,       "tiempos_promedio",    "id_estudio")

    log.info("=== Cargando tablas operativas ===")
    load_table(engine, promedios_df, "promedios_espera", chunksize=2_000)

    # Consultorios puede tener (id_sucursal, id_estudio) duplicados en el Excel
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE consultorios_por_clinica RESTART IDENTITY CASCADE"))
    log.info("  Tabla 'consultorios_por_clinica' truncada")
    upsert_df_composite(engine, consultorios_df, "consultorios_por_clinica",
                        conflict_cols=["id_sucursal", "id_estudio"])

    log.info("=== Cargando ventas (tabla grande) ===")
    # Ventas se carga en chunks sin truncar por si se quiere hacer incremental
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE ventas RESTART IDENTITY"))
    log.info("  Tabla 'ventas' truncada")

    total = len(ventas_df)
    for i in range(0, total, CHUNKSIZE):
        chunk = ventas_df.iloc[i : i + CHUNKSIZE]
        chunk.to_sql("ventas", engine, if_exists="append", index=False,
                     chunksize=CHUNKSIZE, method="multi")
        log.info("  ventas: %d/%d filas", min(i + CHUNKSIZE, total), total)

    log.info("✓ Carga completa")


if __name__ == "__main__":
    main()
