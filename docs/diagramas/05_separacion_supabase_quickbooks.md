# 5. Separación entre Supabase y QuickBooks Sandbox

Qué adaptador atiende cada dato según `MODO` y la opción de consultas de QuickBooks.

```mermaid
flowchart LR
    subgraph Datos["Datos del dominio"]
        D1["Dueños y mascotas"]
        D2["Documentos PDF"]
        D3["Correos de clientes"]
        D4["Facturas y pagos"]
        D5["Consultas de facturas del sandbox"]
    end

    subgraph Demo["MODO=demo"]
        M1["Memoria (semilla ficticia)"]
    end

    subgraph Hibrido["MODO=supabase (configuración validada)"]
        S1[("Supabase Postgres")]
        S2[("Supabase Storage<br/>bucket privado")]
        C1["Contabilidad de demostración<br/>(memoria)"]
    end

    subgraph Real["MODO=real (no validado)"]
        Q1["QuickBooks Sandbox<br/>escrituras"]
    end

    Q2["QuickBooks Sandbox<br/>solo lectura<br/>QBO_CONSULTAS_HABILITADAS=1"]

    D1 --> S1
    D3 --> S1
    D2 --> S2
    D4 --> C1
    D4 -. "solo MODO=real" .-> Q1
    D5 -. "desactivado en la validación" .-> Q2
    D1 -. "MODO=demo" .-> M1

    classDef off fill:#f4f4f4,stroke:#999,stroke-dasharray: 4 3;
    class Q1,Q2,M1 off;
```

**Garantías verificadas**
- En `MODO=supabase` las facturas salen de la contabilidad de demostración. La prueba 10c dio la factura 2026-001 de USD 165, sin QuickBooks.
- Con `QBO_CONSULTAS_HABILITADAS=0`, una pregunta por QuickBooks recibe «no disponible» y nunca se sustituye por datos de la demostración.
- El adaptador de QuickBooks solo admite el host del sandbox; producción se bloquea antes de enviar. Lo cubren pruebas automatizadas.
- `sembrar.py --solo-supabase` no toca QuickBooks. La carga en QuickBooks exige `--quickbooks-sandbox`, `MODO=real` y una frase de confirmación.
