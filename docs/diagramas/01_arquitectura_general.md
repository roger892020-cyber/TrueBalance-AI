# 1. Arquitectura general

Vista de componentes de TrueBalance AI en la configuración validada (`MODO=supabase`, `PERSISTENCIA=sqlite`, `ENVIAR_CORREOS=0`, `QBO_CONSULTAS_HABILITADAS=0`).

```mermaid
flowchart TB
    subgraph Usuario["Personal de la clínica"]
        DRA["Dra. / personal autorizado<br/>(chat privado de Telegram)"]
    end

    subgraph Canal["Canal"]
        TG["Telegram Bot API<br/>(polling)"]
    end

    subgraph App["Proceso local: python -m vetagent.bot"]
        BOT["bot.py<br/>control de acceso · validación de PDF"]
        TURNO["estado_turno.py<br/>alcance del turno · respuestas verificadas"]
        AGENTE["agente.py<br/>LangChain create_agent"]
        HERR["herramientas.py<br/>consultas y propuestas"]
        SERV["servicios.py<br/>reglas de negocio · precios · totales"]
        COLA["aprobaciones.py<br/>cola ✅/❌ · auditoría"]
        PERS[("SQLite local<br/>datos/estado.sqlite3")]
    end

    subgraph Externos["Servicios externos"]
        GEM["Google Gemini<br/>3.5 Flash Lite"]
        SB[("Supabase<br/>Postgres + Storage privado")]
        QBO["QuickBooks Online Sandbox<br/>(consultas desactivadas)"]
    end

    subgraph Local["Adaptadores locales"]
        CONT["Contabilidad de demostración<br/>(memoria)"]
        CORREO["Cartero a archivo<br/>salida_correos/"]
    end

    DRA <--> TG
    TG <--> BOT
    BOT --> TURNO --> AGENTE
    AGENTE <-->|"razonamiento"| GEM
    AGENTE -->|"solo herramientas fijas"| HERR
    HERR --> SERV
    HERR -->|"proponer_*"| COLA
    COLA --> PERS
    COLA -->|"tras ✅"| SERV
    SERV -->|"dueños · mascotas · documentos · correos"| SB
    SERV -->|"facturas · pagos"| CONT
    SERV -->|"envíos"| CORREO
    HERR -.->|"solo lectura, opcional"| QBO

    classDef ext fill:#eef3fb,stroke:#4a6fa5;
    classDef off fill:#f4f4f4,stroke:#999,stroke-dasharray: 4 3;
    class GEM,SB ext;
    class QBO off;
```

**Lectura del diagrama**
- El modelo solo se comunica con el código a través de herramientas con parámetros tipados; no tiene acceso a SQL ni a la red.
- Toda escritura pasa por la cola de aprobaciones y se ejecuta después del ✅ humano.
- QuickBooks aparece con línea discontinua: la integración de consultas existe, pero estaba desactivada en la configuración validada.
