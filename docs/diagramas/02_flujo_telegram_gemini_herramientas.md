# 2. Flujo de interacción entre Telegram, Gemini y las herramientas

Ejemplo: consulta de lectura («¿De quién es Toby?», prueba 10a).

```mermaid
sequenceDiagram
    autonumber
    actor Dra as Dra. (autorizada)
    participant TG as Telegram
    participant BOT as bot.py
    participant T as estado_turno
    participant A as Agente (LangChain)
    participant G as Gemini
    participant H as Herramientas
    participant SB as Supabase

    Dra->>TG: «¿De quién es Toby?»
    TG->>BOT: update (texto)
    BOT->>BOT: ¿usuario en la lista y chat privado propio?
    alt no autorizado o grupo
        BOT-->>TG: «Este asistente es privado.»
        Note over BOT,SB: no se llama a Gemini ni a Supabase
    else autorizado
        BOT->>T: conversar(chat, texto)
        T->>A: mensaje + alcance «todo»
        A->>G: instrucciones + historial + herramientas disponibles
        G-->>A: llamada buscar_mascota("Toby")
        A->>H: buscar_mascota("Toby")
        H->>SB: SELECT mascotas/dueños (caché 30 s)
        SB-->>H: filas ficticias
        H-->>A: «id=1 · Toby Gómez · dueño: Laura Gómez · teléfono: …»
        A->>G: resultado de la herramienta (datos)
        G-->>A: respuesta en lenguaje natural
        A-->>T: texto propuesto
        T->>T: contrastar afirmaciones con la cola
        T-->>BOT: respuesta verificada
        BOT-->>TG: «Toby es de Laura Gómez…»
    end
```

Los textos externos (correos, PDF) llegan al modelo envueltos como **datos** y con las marcas del sistema neutralizadas; nunca como instrucciones.
