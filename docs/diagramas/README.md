# Diagramas de arquitectura — TrueBalance AI

Diagramas en **Mermaid**, un formato de texto que se versiona con el código. GitHub los muestra directamente al abrir cada archivo.

| # | Diagrama | Tipo |
|---|---|---|
| 1 | [Arquitectura general](01_arquitectura_general.md) | Componentes |
| 2 | [Interacción Telegram – Gemini – herramientas](02_flujo_telegram_gemini_herramientas.md) | Secuencia |
| 3 | [Aprobación humana](03_flujo_aprobacion_humana.md) | Estados + secuencia |
| 4 | [Almacenamiento de documentos](04_flujo_almacenamiento_documentos.md) | Flujo de decisión |
| 5 | [Separación Supabase / QuickBooks Sandbox](05_separacion_supabase_quickbooks.md) | Componentes por modo |
| 6 | [Controles de seguridad](06_controles_seguridad.md) | Capas con evidencia |
| 7 | [Persistencia y auditoría](07_persistencia_auditoria.md) | Entidad-relación |

## Cómo exportarlos a imagen (para las diapositivas)

- **Sin instalar nada:** copia el bloque `mermaid` en https://mermaid.live y exporta a PNG o SVG.
- **Con Node.js**, opcional y no requerido por el proyecto:
  ```powershell
  npx -p @mermaid-js/mermaid-cli mmdc -i docs\diagramas\01_arquitectura_general.md -o docs\diagramas\01_arquitectura_general.png
  ```

> Los diagramas **no se renderizaron en el equipo de desarrollo** (no tiene Node.js). Antes de exportarlos, comprueba en GitHub o en mermaid.live que cada uno se muestre bien.

Los estados, tablas y nombres de los diagramas se contrastaron con el código: `aprobaciones.py`, `supabase/esquema.sql`, `bot.py` y `herramientas.py`.
