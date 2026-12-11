-- Fase final (copia de trabajo del grupo; PROPUESTA DE INTEGRACIÓN para Fabián, NO aplicada en ningún Supabase real).
-- Persistencia de la cola de aprobaciones y de la auditoría. Se pega DESPUÉS de supabase/esquema.sql.
-- La usa vetagent.persistencia.AlmacenSupabase cuando PERSISTENCIA=supabase.

create table if not exists propuestas (
  id text primary key check (id ~ '^[0-9a-f]{6,16}$'),
  chat_id bigint not null,
  usuario_id bigint,                         -- la persona de Telegram que la pidió: solo ella la aprueba
  tipo text not null check (tipo in ('factura', 'pago', 'envio', 'respuesta', 'documento', 'urgente')),
  resumen text not null,                     -- lo que ve la Dra. (lleva nombres y montos: hace falta para aprobar)
  datos jsonb not null,                      -- lo que se ejecuta al aprobar (ids internos; nunca lo escribe el modelo)
  clave text not null default '',            -- el recurso («pago:103»): bloquea duplicados y reemplaza propuestas
  estado text not null check (estado in ('pendiente', 'ejecutando', 'hecha', 'fallo', 'desconocido', 'rechazada',
                                          'reemplazada', 'cancelada', 'vencida', 'no_ejecutada')),
  resultado text not null default '',
  mostrada boolean not null default false,
  creada timestamptz not null,
  actualizada timestamptz not null,
  operacion_id text not null unique,         -- id de idempotencia que se manda a QuickBooks (requestid)
  depende_de text not null default ''        -- C-3: el envío depende de «pago:<factura>»
);
create index if not exists propuestas_chat on propuestas (chat_id, estado);
create index if not exists propuestas_clave on propuestas (clave, estado);

-- Solo ids, tipo, chat y hora: nunca el resumen ni los datos (sin datos personales ni secretos).
create table if not exists auditoria (
  n bigserial primary key,
  fecha text not null,
  evento text not null,
  accion_id text,
  tipo text,
  chat_id bigint,
  extra jsonb not null default '{}'
);

-- La aprobación es un UPDATE condicionado (compare-and-set), atómico por fila en Postgres:
--   update propuestas set estado = 'ejecutando' where id = $1 and estado = 'pendiente' returning *;
-- Si no devuelve filas, otro clic ganó y no se ejecuta nada.

alter table propuestas enable row level security;
alter table auditoria enable row level security;
-- Sin políticas: solo la clave service_role del bot puede leer y escribir (igual que el resto del esquema, límite L-8).
-- Los permisos (service_role: propuestas SELECT/INSERT/UPDATE, auditoria SELECT/INSERT) los da la migración 001:
-- si este archivo se ejecuta después de ella, vuelve a ejecutar supabase/migraciones/001_seguridad_e_indices.sql.

-- PDF recibidos pendientes de guardar: con PERSISTENCIA=supabase siguen en memoria (limitación documentada en
-- docs/ESTADO_FINAL_DESARROLLO.md). Con PERSISTENCIA=sqlite sí se persisten.
