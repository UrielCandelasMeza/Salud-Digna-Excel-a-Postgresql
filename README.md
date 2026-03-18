# Carga de datos Excel → PostgreSQL

Pipeline para migrar las hojas del archivo Excel a una base de datos PostgreSQL normalizada.

---

## Requisitos

- Python 3.10+
- PostgreSQL 13+
- El archivo `.xlsx` con las hojas de datos

---

## 1. Crear la base de datos

Conéctate a PostgreSQL y crea la base de datos si aún no existe:

```bash
psql -U postgres
```

```sql
CREATE DATABASE salud_digna_datos;
\q
```

---

## 2. Crear las tablas

Ejecuta el script DDL para crear todas las tablas normalizadas:

```bash
psql -U postgres -d salud_digna_datos -v ON_ERROR_STOP=1 -f create_tables_normalizado.sql
```

Deberías ver una salida como:

```
CREATE TABLE
CREATE TABLE
CREATE TABLE
...
INSERT 0 12
```

Para verificar que las tablas se crearon correctamente:

```bash
psql -U postgres -d salud_digna_datos -c "\dt"
```

---

## 3. Configurar el entorno virtual de Python

### Crear el venv

```bash
python3 -m venv venv
```

### Activar el venv

**Linux / macOS:**

```bash
source venv/bin/activate
```

**Windows:**

```bash
venv\Scripts\activate
```

Sabrás que está activo porque el prompt cambia a:

```
(venv) $
```

### Instalar dependencias

```bash
pip install pandas openpyxl psycopg2-binary sqlalchemy
```

---

## 4. Configurar el script

Abre `excel_to_postgres.py` y edita las siguientes líneas al inicio del archivo:

```python
DB_CONFIG = {
    "host":     "localhost",           # host de PostgreSQL
    "port":     "5432",                # puerto (5432 por defecto)
    "dbname":   "salud_digna_datos",   # nombre de la base de datos
    "user":     "postgres",            # tu usuario
    "password": "tu_password",         # tu contraseña
}

EXCEL_PATH = "/ruta/completa/a/tu_archivo.xlsx"
```

También puedes configurarlo con variables de entorno sin tocar el código:

```bash
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=salud_digna_datos
export DB_USER=postgres
export DB_PASS=tu_password
export EXCEL_PATH=/ruta/completa/a/tu_archivo.xlsx
```

---

## 5. Ejecutar la carga

Con el venv activo:

```bash
python excel_to_postgres.py
```

La carga completa toma entre 5 y 10 minutos dependiendo del equipo (el archivo tiene ~1 millón de filas en Ventas). Verás el progreso en consola:

```
20:46:34  INFO     Conectado a PostgreSQL en localhost/salud_digna_datos
20:46:34  INFO     Leyendo hoja 'Ventas'…
20:49:02  INFO       → 1048575 filas, 15 columnas
...
20:49:03  INFO     ✓ 'cat_estatus' completado
20:49:03  INFO     ✓ 'sucursales' completado
...
21:00:00  INFO     ✓ Carga completa
```

### Desactivar el venv al terminar

```bash
deactivate
```

---

## 6. Verificar la carga

Conéctate y revisa los conteos:

```bash
psql -U postgres -d salud_digna_datos
```

```sql
SELECT 'ventas'                  AS tabla, COUNT(*) FROM ventas
UNION ALL
SELECT 'cat_estatus',                      COUNT(*) FROM cat_estatus
UNION ALL
SELECT 'sucursales',                       COUNT(*) FROM sucursales
UNION ALL
SELECT 'catalogo_estudios',                COUNT(*) FROM catalogo_estudios
UNION ALL
SELECT 'cat_subestudios',                  COUNT(*) FROM cat_subestudios
UNION ALL
SELECT 'prioridad_atencion',               COUNT(*) FROM prioridad_atencion
UNION ALL
SELECT 'promedios_espera',                 COUNT(*) FROM promedios_espera
UNION ALL
SELECT 'tiempos_promedio',                 COUNT(*) FROM tiempos_promedio
UNION ALL
SELECT 'consultorios_por_clinica',         COUNT(*) FROM consultorios_por_clinica
ORDER BY tabla;
```

Resultado esperado aproximado:

| tabla                    | count   |
| ------------------------ | ------- |
| cat_estatus              | 11      |
| cat_subestudios          | 792     |
| catalogo_estudios        | 16+     |
| consultorios_por_clinica | ~2 000  |
| prioridad_atencion       | 12      |
| promedios_espera         | 1 817   |
| sucursales               | 287     |
| tiempos_promedio         | 10      |
| ventas                   | 1048575 |

---

## Estructura de archivos

```
.
├── create_tables_normalizado.sql   # DDL: crea todas las tablas
├── excel_to_postgres.py            # Script de carga
├── venv/                           # Entorno virtual (no subir a git)
└── README.md                       # Este archivo
```

---

## Notas

- El script es **re-ejecutable**: los catálogos usan `ON CONFLICT DO NOTHING` y las tablas operativas se truncan antes de recargar.
- Si necesitas volver a correr solo el script Python (sin recrear tablas), asegúrate de **no** volver a ejecutar el SQL o de ejecutarlo con `IF NOT EXISTS` (ya lo incluye).
- El archivo `.xlsx` **no debe estar abierto** en Excel al momento de ejecutar el script.
