-- Esquema del asistente. Pégalo en Supabase → SQL Editor → Run.
-- Todos los datos son inventados (los siembra scripts/sembrar.py).

create table if not exists duenos (
  id bigint primary key,
  nombre text not null,
  apellido text not null,
  email text not null unique,
  telefono text,
  qbo_customer_id text unique          -- el Customer del sandbox de QuickBooks
);

create table if not exists mascotas (
  id bigint primary key,
  dueno_id bigint not null references duenos(id),
  nombre text not null,
  especie text not null,
  alias text[] not null default '{}'   -- sobrenombres o errores de escritura frecuentes
);

create table if not exists documentos (
  id bigserial primary key,
  mascota_id bigint not null references mascotas(id),
  tipo text not null check (tipo in ('informe_medico', 'factura')),
  fecha date not null,                 -- la fecha de la CONSULTA
  ruta text not null unique,           -- lo que ve la persona: «Toby Gómez/Medical Notes/Toby Gómez | Medical Notes | TrueBalance | 2026-11-20.pdf»
  archivo text not null unique,        -- la clave en Storage, sin «|» ni tildes: «mascota-1/informe_medico/2026-11-20-a1b2c3.pdf»
  creado timestamptz not null default now()
);

create table if not exists correos (
  id bigint primary key,
  de text not null,
  asunto text not null,
  cuerpo text not null,
  recibido timestamptz not null,
  estado text not null default 'nuevo' check (estado in ('nuevo', 'urgente', 'respondido', 'descartado'))
);

-- Bucket privado para los PDFs (Storage): solo PDF y 10 MB como máximo (igual que PDF_MAX_MB y la migración 001).
-- La app usa la clave de servidor (service_role), así que no hace falta abrir políticas.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('documentos', 'documentos', false, 10485760, array['application/pdf'])
on conflict (id) do nothing;

-- Las tablas quedan con RLS activado y sin políticas: solo la clave service_role (la del bot) puede leer y escribir.
alter table duenos enable row level security;
alter table mascotas enable row level security;
alter table documentos enable row level security;
alter table correos enable row level security;

-- IMPORTANTE: este archivo NO concede permisos. En un proyecto con la «concesión automática de permisos a tablas
-- nuevas» desactivada, el bot recibiría «42501: permission denied» hasta ejecutar
-- supabase/migraciones/001_seguridad_e_indices.sql, que da a service_role solo lo necesario y nada a anon/authenticated.
-- Después, comprueba con supabase/verificar_seguridad.sql.
