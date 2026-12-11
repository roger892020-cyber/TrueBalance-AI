# 6. Controles de seguridad

Defensa en capas: cada solicitud atraviesa controles que **no dependen del modelo**.

```mermaid
flowchart TB
    REQ["Mensaje, PDF o botón entrante"] --> C1
    C1["1 · Acceso<br/>lista TELEGRAM_USUARIOS_PERMITIDOS ·<br/>solo chat privado · chat = persona"] --> C2
    C2["2 · Entrada<br/>tipo y tamaño · validación estructural de PDF ·<br/>sin descompresión"] --> C3
    C3["3 · Alcance del turno<br/>todo / correos / documento / sistema ·<br/>contenido externo envuelto como datos"] --> C4
    C4["4 · Herramientas fijas<br/>parámetros tipados · sin SQL · sin red libre"] --> C5
    C5["5 · Reglas de negocio en código<br/>precios y totales · P2 fundamento · P1 reutilización ·<br/>destinatario = dueño registrado · sin duplicados"] --> C6
    C6["6 · Aprobación humana<br/>✅ de la misma persona · ejecución única ·<br/>vigencia 24 h · auditoría"] --> C7
    C7["7 · Respuestas verificadas<br/>lo que afirma el modelo se contrasta con la cola"] --> C8
    C8["8 · Datos y credenciales<br/>RLS sin políticas · mínimo privilegio service_role ·<br/>bucket privado · secretos solo en .env · FiltroSecretos ·<br/>QuickBooks solo sandbox"]

    subgraph Evidencia["Evidencia de cada capa"]
        E1["10h real · test_bot_acceso · test_telegram_privacidad"]
        E2["10f real · test_riesgos_residuales (29)"]
        E3["test_inyeccion_alcance · test_seguridad_inyeccion"]
        E5["10c, 10e real · test_fundamento_factura · test_servicios"]
        E6["10d real (a1a843a8) · test_seguridad_aprobaciones"]
        E7["test_respuestas_verificables"]
        E8["33/33 SQL · 10i real (HTTP 400) · test_supabase · test_qbo_revision"]
    end
    C1 -.- E1
    C2 -.- E2
    C3 -.- E3
    C5 -.- E5
    C6 -.- E6
    C7 -.- E7
    C8 -.- E8
```

Estos controles **reducen** el riesgo, pero no lo eliminan. Los riesgos residuales están en [`MATRIZ_RIESGOS.md`](../MATRIZ_RIESGOS.md).
