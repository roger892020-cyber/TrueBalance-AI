# Presentación final — TrueBalance AI (propuesta de diapositivas)

**Duración sugerida:** 20 minutos, con 15 diapositivas y una demostración en vivo de unos 8 minutos.
**Fuentes de las cifras:** [`INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md`](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md). Cada cifra de estas diapositivas está respaldada allí.

> **Pendiente:** adaptar el formato, la duración y las secciones a los requisitos oficiales del profesor cuando estén disponibles. Si exigen una plantilla institucional, el contenido se traslada sin cambios.

---

## 1. Portada

- **Contenido:**
  - TrueBalance AI: asistente administrativo veterinario con agente de IA y aprobación humana;
  - curso *Agentes de IA (aplicado)*, Universidad Nacional de Colombia;
  - Fabián Alarcón · Sara Flórez Hurtado · Roger Steven Ramírez R.;
  - fecha de la sustentación.
- **Recurso visual:** logotipo o icono sencillo (huella + escudo ✅). Fondo limpio.
- **Notas para el expositor:** presentar al equipo en 15 segundos. Anticipar la idea central: «un agente útil que no puede actuar solo».

## 2. Contexto y problema

- **Contenido:**
  - las clínicas pequeñas pierden horas en tareas repetitivas: buscar dueños, facturar, cobrar, archivar informes y responder correos;
  - los errores tienen consecuencias reales: cobrar de más, enviar un informe al cliente equivocado o duplicar documentos;
  - un agente de IA ayuda, pero puede alucinar, obedecer instrucciones maliciosas o actuar sin permiso.
- **Recurso visual:** dos columnas, «tareas administrativas» frente a «riesgos de un agente».
- **Notas para el expositor:** el problema no es solo automatizar, sino automatizar **con control**. Formular la pregunta de diseño del informe §2.

## 3. Justificación

- **Contenido:**
  - los modelos de lenguaje ya entienden pedidos informales («hoy vi a Toby…»);
  - la responsabilidad legal y económica sigue siendo de la persona;
  - de ahí la necesidad de un diseño donde el modelo **asiste** y la persona **decide**;
  - valor académico: aplicar agentes con herramientas, *human-in-the-loop* y evaluación rigurosa.
- **Recurso visual:** frase destacada: «El modelo propone, la persona aprueba, el código ejecuta».
- **Notas para el expositor:** esta frase se repetirá en toda la presentación; es la tesis del proyecto.

## 4. Objetivos

- **Contenido:**
  - **general:** agente con herramientas para tareas administrativas, con aprobación humana obligatoria;
  - **específicos:**
    1. consultas en lenguaje natural;
    2. propuestas sin ejecución automática;
    3. integraciones reales sin exponer credenciales;
    4. resistencia a la inyección;
    5. evaluación con evidencias que distingan lo real de lo simulado.
- **Recurso visual:** lista con iconos; al final de la presentación se marcan con ✔.
- **Notas para el expositor:** anunciar que en la diapositiva 12 se mostrará cómo se cumplió cada uno.

## 5. Solución propuesta

- **Contenido:**
  - asistente en Telegram (texto, PDF y audio) con un agente de LangChain y Gemini 3.5 Flash Lite;
  - herramientas de **consulta** y de **propuesta**;
  - cola de aprobaciones con botones ✅/❌;
  - Supabase para los datos y documentos; contabilidad de demostración; QuickBooks Sandbox solo para consultas.
- **Recurso visual:** captura del chat con una propuesta y sus botones. Tomarla de las capturas reales del equipo; **no simularla**.
- **Notas para el expositor:** describir el recorrido de un pedido en una frase. No entrar todavía en detalles técnicos.

## 6. Arquitectura

- **Contenido:** capas en orden: Telegram, control de acceso, agente con Gemini, herramientas, cola de aprobaciones, servicios y, por último, Supabase, la contabilidad de demostración y QuickBooks.
- **Recurso visual:** [diagrama 1 — arquitectura general](diagramas/01_arquitectura_general.md), exportado a PNG.
- **Notas para el expositor:**
  - el modelo solo toca herramientas tipadas: no tiene SQL ni red libre;
  - toda escritura pasa por la cola;
  - mencionar los modos: `demo`, `supabase` (validado) y `real` (no validado).

## 7. Funcionamiento del agente

- **Contenido:**
  - `create_agent` con memoria por chat y alcance por turno;
  - P2: una factura solo se propone si la Dra. declaró la atención;
  - P1: aviso si se reutiliza una factura;
  - respuestas verificadas contra la cola;
  - contenido externo tratado como datos.
- **Recurso visual:** [diagrama 2 — secuencia Telegram, Gemini y herramientas](diagramas/02_flujo_telegram_gemini_herramientas.md).
- **Notas para el expositor:** contar el caso N96. Con Gemini real, el modelo intentó copiar una factura sin fundamento en 2 de 3 intentos y P2, en el código, lo bloqueó. Es la mejor prueba de por qué los controles van en el código.

## 8. Herramientas e integraciones

- **Contenido:**
  - 10 herramientas de consulta y 6 de propuesta o alerta;
  - tabla de integraciones:
    - Gemini ✅, Telegram ✅, Supabase ✅ y QuickBooks Sandbox en consultas ✅;
    - QuickBooks Sandbox en escrituras ⏳, SMTP ⏳ y audio ⏳.
- **Recurso visual:** tabla de semáforo de [`ESTADO_INTEGRACIONES.md`](ESTADO_INTEGRACIONES.md) y [diagrama 5 — separación Supabase / QuickBooks](diagramas/05_separacion_supabase_quickbooks.md).
- **Notas para el expositor:** ser explícitos con lo no validado. Que no haya herramienta para aprobar ni para borrar es una decisión deliberada.

## 9. Seguridad y aprobación humana

- **Contenido:**
  - aprobación por ✅ ligada a la persona y al chat, con ejecución única, vigencia de 24 h y auditoría;
  - acceso solo en chats privados autorizados;
  - validación estructural de PDF;
  - RLS y mínimo privilegio (33/33);
  - bucket privado (14 × HTTP 400);
  - secretos solo en `.env`.
- **Recurso visual:** [diagrama 3 — aprobación humana](diagramas/03_flujo_aprobacion_humana.md) y [diagrama 6 — controles por capas](diagramas/06_controles_seguridad.md).
- **Notas para el expositor:**
  - mencionar el hallazgo H2 (`sembrar.py --help` escribía en servicios): se detectó, se corrigió y quedó cubierto con 35 pruebas;
  - demuestra un proceso de seguridad real, no solo controles teóricos.

## 10. Demostración funcional

- **Contenido:** demostración en vivo según [`GUION_DEMOSTRACION_FINAL.md`](GUION_DEMOSTRACION_FINAL.md):
  1. consulta;
  2. factura;
  3. operación injustificada bloqueada;
  4. propuesta con ✅;
  5. usuario no autorizado;
  6. PDF disfrazado;
  7. duplicado;
  8. documentos en Supabase;
  9. auditoría.
- **Recurso visual:** pantalla compartida con Telegram y la terminal. Tener a mano un video de respaldo, si el equipo lo graba.
- **Notas para el expositor:**
  - tener `python scripts\demo_sin_servicios.py` listo como respaldo;
  - no mostrar `.env` ni la URL del proyecto;
  - no aprobar ningún guardado de documentos.

## 11. Metodología de evaluación

- **Contenido:** cinco tipos de evidencia:
  - [A] automatizada con *mocks*;
  - [M] manual real;
  - [V] verificación directa de solo lectura;
  - [U] reportada por el equipo;
  - [I] implementada sin validar.
  
  Además, regresión por hallazgo y métricas separadas del modelo (A), el sistema (B) y la Dra. (C).
- **Recurso visual:** tabla de la leyenda de tipos del informe.
- **Notas para el expositor:** subrayar que **nunca** se presentó una prueba simulada como real. Las aprobaciones de las pruebas reales las pulsó una persona.

## 12. Resultados obtenidos

- **Contenido:**
  - **625/625** pruebas automatizadas (35.28 s);
  - **33/33** comprobaciones SQL;
  - **9/9** pruebas funcionales reales (10a–10i);
  - 10d: de 7 a 8 documentos, exactamente uno nuevo, tras el ✅;
  - 10i: 14 solicitudes sin autenticación, ningún PDF entregado;
  - Gemini real: **0 operaciones sin aprobación**;
  - 6 hallazgos corregidos con 115 pruebas de regresión.
- **Recurso visual:** cifras grandes (KPI) y la tabla 10a–10i con su tipo de evidencia.
- **Notas para el expositor:**
  - 10h se basa en la confirmación del usuario, no en un registro; decirlo con naturalidad;
  - volver a los objetivos de la diapositiva 4 y marcarlos.

## 13. Limitaciones y riesgos

- **Contenido:**
  - **no validado:** escrituras en QuickBooks, SMTP, audio, `PERSISTENCIA=supabase` y la batería completa de 96 casos;
  - **riesgos residuales:** clave de servidor, detecciones heurísticas y no determinismo de Gemini;
  - **alcance:** entorno de desarrollo, datos ficticios y un solo operador.
- **Recurso visual:** extracto de la [matriz de riesgos](MATRIZ_RIESGOS.md), con nivel y mitigación.
- **Notas para el expositor:** decir explícitamente que **no** se afirma que el sistema esté libre de vulnerabilidades. Mostrar madurez: los riesgos están identificados y contenidos.

## 14. Conclusiones

- **Contenido:**
  1. Un agente puede hacer trabajo administrativo útil sin poder actuar solo.
  2. Los controles efectivos están en el código, no en el prompt; N96 lo demostró.
  3. Supabase funciona como persistencia real con mínimo privilegio.
  4. La evaluación honesta, que separa lo real de lo simulado, es parte del resultado.
- **Recurso visual:** cuatro bloques con icono.
- **Notas para el expositor:** cerrar con la frase de la tesis.

## 15. Trabajo futuro

- **Contenido:**
  - batería completa de 96 casos con Gemini;
  - validación de SMTP y audio;
  - escrituras en QuickBooks Sandbox con idempotencia;
  - roles RLS en lugar de la clave de servidor;
  - límite de mensajes por minuto;
  - auditoría de seguridad independiente antes de usar datos reales.
- **Recurso visual:** hoja de ruta en tres etapas: corto, mediano y largo plazo.
- **Notas para el expositor:** agradecer y abrir las preguntas. Tener a mano el informe técnico y la matriz de riesgos para responder.

---

## Preguntas probables y respuestas breves

| Pregunta | Respuesta |
|---|---|
| ¿Qué pasa si Gemini se equivoca? | Propone algo incorrecto, pero no se ejecuta sin ✅; P2 y las validaciones del código bloquean los casos conocidos |
| ¿Puede un PDF malicioso dar órdenes? | Se trata como datos y su turno no puede crear facturas ni pagos; guardarlo exige ✅ |
| ¿Por qué no QuickBooks para facturar? | Para validar Supabase sin escribir en un sistema contable; las escrituras están implementadas, pero no validadas |
| ¿Cómo saben que el bucket es privado? | 14 solicitudes sin autenticación con HTTP 400, más la comprobación SQL de `public = false` |
| ¿Las 625 pruebas usan Gemini? | No: usan un modelo simulado. Gemini real se evaluó aparte (I-1, N73 y N96, escenario 10) |
