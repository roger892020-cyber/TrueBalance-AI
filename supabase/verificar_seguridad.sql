-- Verificación de seguridad de Supabase — SOLO LECTURA (no crea, cambia ni borra nada).
-- Ejecútala en Supabase → SQL Editor después de supabase/migraciones/001_seguridad_e_indices.sql.
-- Devuelve una fila por comprobación; los fallos (❌) salen primero. Todo debe estar en ✅.
-- Las tablas de PERSISTENCIA=supabase (propuestas, auditoria) solo se comprueban si existen.

with tablas(tabla, necesarios) as (
  values ('duenos',     array['SELECT', 'INSERT', 'UPDATE']),
         ('mascotas',   array['SELECT', 'INSERT', 'UPDATE']),
         ('documentos', array['SELECT', 'INSERT']),
         ('correos',    array['SELECT', 'INSERT', 'UPDATE']),
         ('propuestas', array['SELECT', 'INSERT', 'UPDATE']),
         ('auditoria',  array['SELECT', 'INSERT'])
),
existentes as (
  select t.tabla, t.necesarios, to_regclass('public.' || t.tabla) as rel
    from tablas t
   where to_regclass('public.' || t.tabla) is not null
),
secuencias as (
  select s.secuencia, to_regclass('public.' || s.secuencia) as rel
    from (values ('documentos_id_seq'), ('auditoria_n_seq')) as s(secuencia)
   where to_regclass('public.' || s.secuencia) is not null
),
bucket as (
  select * from storage.buckets where id = 'documentos'
),
comprobaciones(objeto, comprobacion, ok) as (
  select 'tablas base', 'existen duenos, mascotas, documentos y correos',
         (select count(*) = 4 from existentes where tabla in ('duenos', 'mascotas', 'documentos', 'correos'))
  union all
  select e.tabla, 'RLS activado', c.relrowsecurity
    from existentes e join pg_class c on c.oid = e.rel
  union all
  select tabla, 'sin políticas RLS (nada abierto al público)',
         not exists (select 1 from pg_policies p where p.schemaname = 'public' and p.tablename = existentes.tabla)
    from existentes
  union all
  select tabla, 'anon: sin ningún permiso (tampoco lectura)',
         not has_table_privilege('anon', rel, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
    from existentes
  union all
  select tabla, 'authenticated: sin ningún permiso (tampoco lectura)',
         not has_table_privilege('authenticated', rel, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
    from existentes
  union all
  select tabla, 'service_role tiene ' || array_to_string(necesarios, ', '),
         (select bool_and(has_table_privilege('service_role', rel, p)) from unnest(necesarios) as p)
    from existentes
  union all
  select tabla, 'service_role NO tiene DELETE, TRUNCATE, REFERENCES ni TRIGGER',
         not has_table_privilege('service_role', rel, 'DELETE, TRUNCATE, REFERENCES, TRIGGER')
    from existentes
  union all
  select secuencia, 'service_role tiene USAGE (genera ids)', has_sequence_privilege('service_role', rel, 'USAGE')
    from secuencias
  union all
  select secuencia, 'anon y authenticated sin permisos',
         not has_sequence_privilege('anon', rel, 'USAGE, SELECT, UPDATE')
         and not has_sequence_privilege('authenticated', rel, 'USAGE, SELECT, UPDATE')
    from secuencias
  union all
  select 'rol service_role', 'ignora RLS (BYPASSRLS), por eso no necesita políticas',
         coalesce((select rolbypassrls from pg_roles where rolname = 'service_role'), false)
  union all
  select 'bucket documentos', 'existe', exists (select 1 from bucket)
  union all
  select 'bucket documentos', 'privado (public = false)', coalesce((select not public from bucket), false)
  union all
  select 'bucket documentos', 'límite de 10 MB (10485760 bytes)',
         coalesce((select file_size_limit = 10485760 from bucket), false)
  union all
  select 'bucket documentos', 'solo application/pdf',
         coalesce((select allowed_mime_types = array['application/pdf'] from bucket), false)
  union all
  select 'storage.objects', 'sin políticas para anon, authenticated ni public',
         not exists (select 1 from pg_policies p
                      where p.schemaname = 'storage' and p.tablename = 'objects'
                        and p.roles && array['anon', 'authenticated', 'public']::name[])
)
select objeto, comprobacion, case when ok then '✅' else '❌' end as resultado
  from comprobaciones
 order by coalesce(ok, false), objeto, comprobacion;
