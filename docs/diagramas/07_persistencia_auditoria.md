# 7. Persistencia y auditoría

Dónde vive cada dato en la configuración validada (`PERSISTENCIA=sqlite`, `MODO=supabase`).

```mermaid
erDiagram
    PROPUESTAS {
        text id PK "8 hex, p. ej. a1a843a8"
        int chat_id "ligada al chat"
        int usuario_id "ligada a la persona"
        text tipo "factura, pago, envio, documento, ..."
        text estado "pendiente ... hecha"
        text operacion_id UK "idempotencia"
        text creada
        text actualizada
    }
    AUDITORIA {
        int n PK
        text fecha
        text evento "propuesta, aprobada, hecha, rechazada, ..."
        text accion_id FK
        text tipo
        text extra "sin datos personales"
    }
    ARCHIVOS_RECIBIDOS {
        text id PK
        int chat_id
        text nombre
        blob contenido "PDF ya validado"
    }
    PROPUESTAS ||--o{ AUDITORIA : "registra"

    DUENOS {
        bigint id PK
        text nombre
        text apellido
        text email UK
        text telefono
        text qbo_customer_id UK
    }
    MASCOTAS {
        bigint id PK
        bigint dueno_id FK
        text nombre
        text especie
        text_array alias
    }
    DOCUMENTOS {
        bigserial id PK
        bigint mascota_id FK
        text tipo "informe_medico o factura"
        date fecha "fecha de la consulta"
        text ruta UK "ruta visible"
        text archivo UK "clave en Storage"
        timestamptz creado
    }
    CORREOS {
        bigint id PK
        text de
        text asunto
        text cuerpo
        timestamptz recibido
        text estado "nuevo, urgente, respondido, descartado"
    }
    DUENOS ||--o{ MASCOTAS : "tiene"
    MASCOTAS ||--o{ DOCUMENTOS : "tiene"
```

| Almacén | Contenido | Dónde | ¿Se publica? |
|---|---|---|---|
| SQLite local (`datos/estado.sqlite3`) | `propuestas`, `auditoria`, `archivos_recibidos` | Equipo de cada integrante | **No** (está en `.gitignore`) |
| Supabase Postgres | `duenos`, `mascotas`, `documentos`, `correos` (ficticios) | Proyecto de desarrollo de cada integrante | No aplica (servicio externo) |
| Supabase Storage | PDF en `documentos/mascota-<id>/<tipo>/…` | Bucket privado, 10 MB, solo PDF | No aplica |
| Contabilidad de demostración | Facturas y pagos | Memoria del proceso | Se reinicia con el bot |

- La auditoría registra eventos y tipos, **nunca** contenido de mensajes ni datos de clientes.
- El reinicio de la prueba 10g demostró que los documentos persisten en Supabase. Las propuestas y la auditoría persisten en SQLite: `test_persistencia.py` y la auditoría del 2026-12-09 y del 2026-12-10.
