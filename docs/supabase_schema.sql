CREATE TABLE IF NOT EXISTS public.usuarios_arequipa (
    telefono TEXT PRIMARY KEY,
    usuario_id TEXT NOT NULL UNIQUE,
    nombre_completo TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    distrito TEXT NOT NULL,
    sector_referencia TEXT DEFAULT '',
    latitud DOUBLE PRECISION NOT NULL,
    longitud DOUBLE PRECISION NOT NULL,
    tipo_sangre TEXT DEFAULT 'O+',
    alergias_condiciones TEXT DEFAULT 'Ninguna',
    persona_vulnerable_hogar TEXT DEFAULT 'Ninguna',
    contactos_emergencia TEXT DEFAULT '',
    creado_en TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.alertas_archivo (
    alerta_id UUID PRIMARY KEY,
    usuario_id TEXT NOT NULL,
    nombre_usuario TEXT DEFAULT 'Vecino Arequipa',
    distrito TEXT DEFAULT 'Cayma',
    sector_referencia TEXT DEFAULT '',
    latitud DOUBLE PRECISION NOT NULL,
    longitud DOUBLE PRECISION NOT NULL,
    tipo TEXT NOT NULL,
    descripcion TEXT,
    nivel_bateria INTEGER,
    origen_offline_mesh BOOLEAN DEFAULT FALSE,
    tipo_sangre TEXT DEFAULT 'O+',
    alergias_condiciones TEXT DEFAULT 'Ninguna',
    persona_vulnerable_hogar TEXT DEFAULT 'Ninguna',
    contactos_emergencia TEXT DEFAULT '',
    audio_transcripcion TEXT,
    unidad_asignada TEXT,
    estado TEXT DEFAULT 'ACTIVA',
    confianza_ia DOUBLE PRECISION,
    indice_riesgo DOUBLE PRECISION,
    timestamp TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alertas_timestamp ON public.alertas_archivo (timestamp DESC);