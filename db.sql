-- ============================================================
-- Script DDL normalizado para PostgreSQL
-- Tablas catálogo extraídas: estatus, sucursales, subestudios
-- ============================================================

-- ------------------------------------------------------------
-- CATÁLOGOS BASE (sin dependencias — crear primero)
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS cat_estatus (
    id_estatus  SMALLINT    PRIMARY KEY,
    estatus     VARCHAR(50) NOT NULL UNIQUE  -- ej: 'PAGADO', 'PENDIENTE'
);
COMMENT ON TABLE cat_estatus IS 'Catálogo de estatus de servicio';

-- Seed con los valores observados
INSERT INTO cat_estatus (id_estatus, estatus) VALUES
    (1, 'PAGADO')
ON CONFLICT DO NOTHING;


CREATE TABLE IF NOT EXISTS sucursales (
    id_sucursal INTEGER      PRIMARY KEY,
    nombre      VARCHAR(150) NOT NULL UNIQUE  -- ej: 'CULIACAN', 'LOS MOCHIS'
);
COMMENT ON TABLE sucursales IS 'Catálogo de sucursales / clínicas';

-- Seed con los valores observados
INSERT INTO sucursales (id_sucursal, nombre) VALUES
    (1, 'CULIACAN'),
    (5, 'LOS MOCHIS')
ON CONFLICT DO NOTHING;


CREATE TABLE IF NOT EXISTS catalogo_estudios (
    id_estudio  INTEGER      PRIMARY KEY,  -- puede ser negativo: ej -2
    estudio     VARCHAR(200) NOT NULL UNIQUE
);
COMMENT ON TABLE catalogo_estudios IS 'Catálogo maestro de estudios; id_estudio puede ser negativo';

-- Seed con los valores observados
INSERT INTO catalogo_estudios (id_estudio, estudio) VALUES
    (-2, 'EXAMEN DE LA VISTA'),
    ( 1, 'DENSITOMETRIA'),
    ( 2, 'LABORATORIO'),
    ( 3, 'MASTOGRAFIA'),
    ( 4, 'PAPANICOLAOU'),
    ( 5, 'RAYOS X'),
    ( 6, 'ULTRASONIDO'),
    ( 9, 'ELECTROCARDIOGRAMA'),
    (11, 'TOMOGRAFIA'),
    (12, 'RESONANCIA MAGNETICA'),
    (16, 'NUTRICION'),
    (24, 'OPTICA'),
    (35, 'VACUNACION'),
    (52, 'SALUD OCUPACIONAL - EMPRESAS')
ON CONFLICT DO NOTHING;


-- ------------------------------------------------------------
-- SUBESTUDIOS — depende de catalogo_estudios
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cat_subestudios (
    id_subestudio  INTEGER      PRIMARY KEY,  -- ej: 1504, 1879, 1893
    id_estudio     INTEGER      NOT NULL REFERENCES catalogo_estudios (id_estudio),
    sub_estudio    VARCHAR(200) NOT NULL
);
COMMENT ON TABLE cat_subestudios IS 'Catálogo de subestudios; cada subestudio pertenece a un estudio';

CREATE INDEX IF NOT EXISTS idx_subestudios_estudio ON cat_subestudios (id_estudio);


-- ------------------------------------------------------------
-- VENTAS — tabla de hechos
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ventas (
    id                          BIGINT   PRIMARY KEY,   -- ej: 711744118
    id_estatus                  SMALLINT NOT NULL REFERENCES cat_estatus (id_estatus),
    id_sucursal                 INTEGER  NOT NULL REFERENCES sucursales (id_sucursal),
    id_servicio                 BIGINT,                 -- ej: 128282842
    id_reservacion              BIGINT,                 -- ej: 1198518987
    id_estudio                  INTEGER  NOT NULL REFERENCES catalogo_estudios (id_estudio),
    id_subestudio               INTEGER  REFERENCES cat_subestudios (id_subestudio),
    id_paquete                  INTEGER,                -- 0 cuando no aplica
    id_paciente                 BIGINT,
    fecha_servicio              DATE,
    id_subestudio_por_sucursal  INTEGER
);
COMMENT ON TABLE ventas IS 'Registro de servicios realizados';
COMMENT ON COLUMN ventas.id_paquete IS '0 cuando el servicio no pertenece a un paquete';

CREATE INDEX IF NOT EXISTS idx_ventas_estatus    ON ventas (id_estatus);
CREATE INDEX IF NOT EXISTS idx_ventas_sucursal   ON ventas (id_sucursal);
CREATE INDEX IF NOT EXISTS idx_ventas_estudio    ON ventas (id_estudio);
CREATE INDEX IF NOT EXISTS idx_ventas_paciente   ON ventas (id_paciente);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha      ON ventas (fecha_servicio);


-- ------------------------------------------------------------
-- PRIORIDAD ATENCIÓN — 1:1 con catalogo_estudios
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS prioridad_atencion (
    id_estudio  INTEGER  PRIMARY KEY REFERENCES catalogo_estudios (id_estudio),
    orden       SMALLINT NOT NULL  -- negativo = mayor prioridad; ej: -10 primero
);
COMMENT ON TABLE prioridad_atencion IS 'Orden de atención por estudio; menor valor = más prioritario';

INSERT INTO prioridad_atencion (id_estudio, orden) VALUES
    ( 2, -10), (16,  -9), ( 5,  -8), ( 3,  -7),
    ( 1,  -6), ( 9,  -5), ( 4,  -4), ( 6,  -3),
    (11,  -2), (12,  -1), (24,   0), (52,   1)
ON CONFLICT DO NOTHING;


-- ------------------------------------------------------------
-- PROMEDIOS DE ESPERA
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS promedios_espera (
    id           SERIAL   PRIMARY KEY,
    id_sucursal  INTEGER  NOT NULL REFERENCES sucursales (id_sucursal),
    id_estudio   INTEGER  NOT NULL REFERENCES catalogo_estudios (id_estudio),
    promedio     NUMERIC(10,2),  -- minutos
    fecha        DATE     NOT NULL
);
COMMENT ON TABLE promedios_espera IS 'Tiempo promedio de espera por sucursal, estudio y fecha';

CREATE UNIQUE INDEX IF NOT EXISTS uq_promedios_espera
    ON promedios_espera (id_sucursal, id_estudio, fecha);

CREATE INDEX IF NOT EXISTS idx_promedios_fecha ON promedios_espera (fecha);


-- ------------------------------------------------------------
-- TIEMPOS PROMEDIO — 1:1 con catalogo_estudios
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tiempos_promedio (
    id_estudio              INTEGER  PRIMARY KEY REFERENCES catalogo_estudios (id_estudio),
    espera_min              SMALLINT NOT NULL,   -- siempre numérico: 20, 30, 40
    atencion_min            SMALLINT,            -- NULL cuando atencion_variable = TRUE
    atencion_variable       BOOLEAN  NOT NULL DEFAULT FALSE
);
COMMENT ON TABLE tiempos_promedio IS 'Tiempos promedio de espera y atención por estudio';
COMMENT ON COLUMN tiempos_promedio.atencion_min IS 'NULL cuando el tiempo de atención es variable';

INSERT INTO tiempos_promedio (id_estudio, espera_min, atencion_min, atencion_variable)
SELECT e.id_estudio, v.espera, v.atencion, v.variable
FROM (VALUES
    ('DENSITOMETRIA',        20, 12,   FALSE),
    ('ELECTROCARDIOGRAMA',   20,  7,   FALSE),
    ('LABORATORIO',          20,  5,   FALSE),
    ('OPTICA',               20, NULL, TRUE),
    ('MASTOGRAFIA',          20,  8,   FALSE),
    ('NUTRICION',            20, 15,   FALSE),
    ('PAPANICOLAOU',         20,  8,   FALSE),
    ('RAYOS X',              30, NULL, TRUE),
    ('RESONANCIA MAGNETICA', 40, NULL, TRUE),
    ('TOMOGRAFIA',           30, NULL, TRUE),
    ('ULTRASONIDO',          30, NULL, TRUE)
) AS v(nombre, espera, atencion, variable)
JOIN catalogo_estudios e ON e.estudio = v.nombre
ON CONFLICT DO NOTHING;


-- ------------------------------------------------------------
-- CONSULTORIOS POR CLÍNICA
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS consultorios_por_clinica (
    id_sucursal INTEGER  NOT NULL REFERENCES sucursales (id_sucursal),
    id_estudio  INTEGER  NOT NULL REFERENCES catalogo_estudios (id_estudio),
    cantidad    SMALLINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id_sucursal, id_estudio)   -- el id del Excel tiene duplicados; clave real es esta
);
COMMENT ON TABLE consultorios_por_clinica IS 'Número de consultorios por sucursal y estudio';

CREATE INDEX IF NOT EXISTS idx_consultorios_sucursal ON consultorios_por_clinica (id_sucursal);
CREATE INDEX IF NOT EXISTS idx_consultorios_estudio  ON consultorios_por_clinica (id_estudio);
