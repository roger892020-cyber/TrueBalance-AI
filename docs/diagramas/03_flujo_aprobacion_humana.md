# 3. Flujo de aprobación humana

Ciclo de vida de una propuesta en la cola (`aprobaciones.py`, campo `Accion.estado`). La auditoría registra cada transición como evento: `propuesta`, `aprobada`, `hecha`, `rechazada`, `vencida`, `cancelada`, `reemplazada`, `desconocido` y `conciliada`.

```mermaid
stateDiagram-v2
    [*] --> pendiente: proponer_* validada por el código (evento «propuesta»)
    pendiente --> rechazada: ❌ de la misma persona
    pendiente --> vencida: ✅ después de la vigencia (24 h por defecto)
    pendiente --> reemplazada: nueva propuesta sobre el mismo recurso
    pendiente --> cancelada: se rechazó o falló la propuesta de la que dependía
    pendiente --> ejecutando: ✅ de la misma persona en su chat (compare-and-set atómico)
    ejecutando --> pendiente: condición aún no cumplida (bloqueada, nada escrito)
    ejecutando --> hecha: el servicio confirma
    ejecutando --> fallo: verificado que no se escribió nada
    ejecutando --> desconocido: se cortó la comunicación durante la escritura
    desconocido --> hecha: conciliación manual (/pendientes)
    desconocido --> no_ejecutada: conciliación manual (/pendientes)
    rechazada --> [*]
    vencida --> [*]
    reemplazada --> [*]
    cancelada --> [*]
    hecha --> [*]
    fallo --> [*]
    no_ejecutada --> [*]
```

```mermaid
sequenceDiagram
    autonumber
    actor Dra as Dra.
    participant BOT as bot.py
    participant A as Agente + Gemini
    participant C as Cola de aprobaciones
    participant S as Servicios
    participant X as Supabase / contabilidad demo

    Dra->>BOT: pedido (p. ej., guardar un PDF)
    BOT->>A: turno
    A->>C: proponer_guardar_documento(...)
    C->>C: valida, asigna id (8 hex), audita «propuesta»
    C-->>BOT: resumen + botones ✅ / ❌
    BOT-->>Dra: propuesta visible
    Note over C,X: Nada se escribe todavía
    Dra->>BOT: pulsa ✅ (callback ok:ID)
    BOT->>C: aprobar(id, chat, persona)
    C->>C: misma persona y mismo chat · estado pendiente
    C->>S: ejecutar (sin pasar por el modelo)
    S->>X: escritura única
    X-->>S: confirmación
    S-->>C: resultado
    C->>C: audita «aprobada» y «hecha»
    C-->>BOT: resultado del código
    BOT-->>Dra: «Guardado en …»
```

Evidencia real: propuesta `a1a843a8` (prueba 10d). Se registró como propuesta a las 19:25:38, como aprobada a las 19:28:16 y como hecha a las 19:28:20 ([`f10_sesion_real_20261210.txt`](../evidencias/integracion/f10_sesion_real_20261210.txt)).
