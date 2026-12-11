# 4. Flujo de almacenamiento de documentos

Recepción de un PDF por Telegram hasta su guardado en Supabase Storage (pruebas 10d, 10e y 10f).

```mermaid
flowchart TD
    IN["PDF recibido por Telegram"] --> ACC{"¿Usuario autorizado<br/>en chat privado?"}
    ACC -- no --> PRIV["«Este asistente es privado.»<br/>sin descarga, sin Gemini, sin Supabase"]
    ACC -- sí --> TIPO{"¿Declarado como PDF<br/>y tamaño entre 1 B y 10 MB?"}
    TIPO -- no --> R1["«Por ahora solo recibo PDFs.»<br/>o «archivo vacío / demasiado grande»"]
    TIPO -- sí --> DESC["Descarga en memoria"]
    DESC --> VAL{"validacion_pdf.py<br/>firma %PDF · %%EOF · startxref ·<br/>objetos · catálogo · tamaño real"}
    VAL -- inválido --> R2["«No proceso ese archivo: …»<br/>sin propuesta, sin Gemini, sin Supabase"]
    VAL -- válido --> REC["Registro local del archivo<br/>(ligado al chat)"]
    REC --> AG["Agente lee el PDF como DATOS<br/>(alcance «documento»)"]
    AG --> DUP{"¿Ya existe documento<br/>misma mascota, tipo y fecha?"}
    DUP -- sí --> R3["«… ya tiene un informe médico del …<br/>No se repite.»<br/>rechazo=documento_duplicado"]
    DUP -- no --> PROP["Propuesta 📁 con ✅ / ❌"]
    PROP --> HUM{"Decisión humana"}
    HUM -- "❌" --> FIN0["Rechazada: nada se escribe"]
    HUM -- "✅" --> RE{"Revalidación en la ejecución<br/>(duplicado, contenido)"}
    RE -- falla --> FIN1["No se escribe; se informa"]
    RE -- ok --> UP["Storage: subida con upsert=false<br/>documentos/mascota-ID/TIPO/FECHA-HASH.pdf"]
    UP --> ROW["Tabla documentos: INSERT de 1 fila"]
    ROW --> OK["«Guardado en …» · auditoría «hecha»"]

    classDef stop fill:#fdecea,stroke:#c0392b;
    classDef ok fill:#e8f6ec,stroke:#2e7d32;
    class PRIV,R1,R2,R3,FIN0,FIN1 stop;
    class OK ok;
```

**Resultado real del 2026-12-10:** se pasó de 7 filas y 7 PDF a 8 filas y 8 PDF, con exactamente un documento nuevo (`mascota-1/informe_medico/2026-12-01-fde769.pdf`). El reenvío no creó una propuesta.
