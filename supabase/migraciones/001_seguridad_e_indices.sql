-- Migración 001 — Fase Supabase (2026-12-10). Copia del equipo; NO aplicada todavía en ningún Supabase real.
--
-- Orden en Supabase → SQL Editor (pegar cada archivo completo → Run):
--   1) supabase/esquema.sql
--   2) (solo si PERSISTENCIA=supabase; hoy NO) supabase/esquema_persistencia.sql
--   3) esta migración                                  ← OBLIGATORIA: da los permisos que necesita el bot
--   4) supabase/verificar_seguridad.sql                ← solo lectura: todas las filas deben salir ✅
-- Si más adelante se ejecuta esquema_persistencia.sql, hay que volver a ejecutar 3) y 4).
--
-- Es IDEMPOTENTE (se puede correr varias veces con el mismo resultado) y NO DESTRUCTIVA: no hay DROP, DELETE,
-- TRUNCATE ni cambios de tipo. No toca filas. Solo agrega índices y restricciones, fija los permisos y endurece el
-- bucket privado.
--
-- Por qué hacen falta permisos explícitos: el proyecto tiene DESACTIVADA la «concesión automática de permisos a
-- tablas nuevas», así que las tablas de esquema.sql nacen sin permisos para los roles de la API, ni siquiera para
-- service_role. Sin esta migración, el bot recibiría «42501: permission denied».

-- ── 1. Índices para las consultas que hace la aplicación ──────────────────────────────────────────────────────────
create index if not exists mascotas_dueno on mascotas (dueno_id);
create index if not exists documentos_mascota on documentos (mascota_id, tipo, fecha);
create index if not exists correos_estado on correos (estado, recibido);

-- ── 2. Restricciones (se agregan solo si no existen; NOT VALID no revisa filas viejas, sí las nuevas) ──────────────
do $$
begin
  -- La clave en Storage siempre es «mascota-<id>/<tipo>/<AAAA-MM-DD><sufijo>.pdf» (la valida también el código).
  if not exists (select 1 from pg_constraint where conname = 'documentos_archivo_formato') then
    alter table documentos add constraint documentos_archivo_formato
      check (archivo ~ '^mascota-[0-9]+/(informe_medico|factura)/[0-9]{4}-[0-9]{2}-[0-9]{2}[A-Za-z0-9-]*\.pdf$') not valid;
  end if;
  -- Un documento no puede estar en la carpeta de otra mascota.
  if not exists (select 1 from pg_constraint where conname = 'documentos_archivo_de_su_mascota') then
    alter table documentos add constraint documentos_archivo_de_su_mascota
      check (archivo like 'mascota-' || mascota_id::text || '/%') not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'mascotas_nombre_no_vacio') then
    alter table mascotas add constraint mascotas_nombre_no_vacio check (length(btrim(nombre)) > 0) not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'duenos_email_formato') then
    alter table duenos add constraint duenos_email_formato check (email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$') not valid;
  end if;
end $$;

-- ── 3. Permisos: mínimo privilegio ────────────────────────────────────────────────────────────────────────────────
-- anon y authenticated (claves públicas): NINGÚN permiso, ni en tablas ni en secuencias. No se crean políticas RLS.
-- service_role (la clave de SERVIDOR del bot: «sb_secret_…» o la JWT service_role): SOLO lo que usa el código.
--   Tabla        Permisos               Quién lo usa
--   duenos       SELECT                 bot: buscar dueños y comprobar la identidad al arrancar; supabase_verificar.py
--                INSERT, UPDATE         sembrar.py --solo-supabase (upsert = INSERT … ON CONFLICT DO UPDATE)
--   mascotas     SELECT                 bot: buscar mascotas (con su dueño)
--                INSERT, UPDATE         sembrar.py --solo-supabase (upsert)
--   documentos   SELECT, INSERT         bot: listar y registrar PDF aprobados; sembrar.py. Nunca se edita ni se borra
--   correos      SELECT, UPDATE         bot: leer el buzón y cambiar el estado tras la aprobación
--                INSERT                 sembrar.py --solo-supabase (upsert, que además usa UPDATE)
--   propuestas   SELECT, INSERT, UPDATE solo PERSISTENCIA=supabase (cola de aprobaciones)
--   auditoria    SELECT, INSERT         solo PERSISTENCIA=supabase (registro solo de añadir)
--   secuencias documentos_id_seq y auditoria_n_seq: USAGE (para generar el id del INSERT).
-- SELECT también hace falta porque supabase-py pide la fila escrita de vuelta (return=representation).
-- Ningún rol de la API recibe DELETE, TRUNCATE, REFERENCES ni TRIGGER.
-- service_role ignora RLS (BYPASSRLS), así que no necesita políticas; anon y authenticated quedan sin acceso.
-- Se hace «revoke all» y luego «grant» dentro del mismo bloque (atómico): el resultado final es siempre exactamente
-- esta lista, aunque el proyecto hubiera concedido otros permisos antes.
grant usage on schema public to service_role;

do $$
declare
  t record;
  s text;
begin
  for t in select * from (values
      ('duenos',     'select, insert, update'),
      ('mascotas',   'select, insert, update'),
      ('documentos', 'select, insert'),
      ('correos',    'select, insert, update'),
      ('propuestas', 'select, insert, update'),
      ('auditoria',  'select, insert')) as v(tabla, permisos)
  loop
    if to_regclass('public.' || t.tabla) is not null then
      execute format('alter table public.%I enable row level security', t.tabla);
      execute format('revoke all on table public.%I from anon, authenticated, service_role', t.tabla);
      execute format('grant %s on table public.%I to service_role', t.permisos, t.tabla);
    end if;
  end loop;
  foreach s in array array['documentos_id_seq', 'auditoria_n_seq'] loop
    if to_regclass('public.' || s) is not null then
      execute format('revoke all on sequence public.%I from anon, authenticated, service_role', s);
      execute format('grant usage on sequence public.%I to service_role', s);
    end if;
  end loop;
end $$;

-- ── 4. Bucket de documentos: privado, solo PDF y 10 MB como máximo (igual que PDF_MAX_MB=10) ─────────────────────
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('documentos', 'documentos', false, 10485760, array['application/pdf'])
on conflict (id) do nothing;
update storage.buckets
   set public = false, file_size_limit = 10485760, allowed_mime_types = array['application/pdf']
 where id = 'documentos';
-- No se crean políticas en storage.objects: sin políticas, anon y authenticated no pueden leer ni subir archivos.
-- Storage reconoce la clave de servidor (service_role) y no aplica RLS para ella; sus permisos en el esquema storage
-- los administra Supabase y no dependen de la opción de concesión automática (que solo afecta a tablas nuevas).

-- ── 5. Comprobación: ejecuta ahora supabase/verificar_seguridad.sql (solo lectura) ────────────────────────────────
