# Matriz de riesgos — TrueBalance AI

**Fecha de corte:** 2026-12-10. **Escala:** probabilidad e impacto de 1 (bajo) a 3 (alto); nivel = P × I (1–2 bajo, 3–4 medio, 6–9 alto). La valoración es del equipo de desarrollo en el contexto académico, con datos ficticios. Con datos reales los niveles subirían.

Los identificadores L-x y R-x remiten a [`SEGURIDAD_FINAL.md`](SEGURIDAD_FINAL.md); H-x, a los hallazgos del [informe técnico](INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md) §16.

## 1. Riesgos residuales (abiertos)

| Id | Riesgo | Causa | P | I | Nivel | Mitigación actual | Acción recomendada | Responsable |
|---|---|---|---|---|---|---|---|---|
| RS-1 (L-8) | Exposición de la clave de servidor de Supabase | La clave `service_role` omite RLS y da acceso total al proyecto | 1 | 3 | **Medio** | Solo en `.env` (ignorado) y en el proceso; nunca llega al modelo ni a Telegram; proyecto de desarrollo con datos ficticios; un proyecto por integrante | Rotar la clave tras la entrega; en el futuro, roles con políticas RLS o un servicio intermedio | Cada integrante |
| RS-2 (R-4) | Factura con fundamento aparente | El detector P2 es heurístico (palabras clave) | 2 | 2 | **Medio** | Aviso P1, aprobación humana y bloqueo de reutilizar el fundamento | Detector estructurado (formulario de atención) | Equipo |
| RS-3 | El modelo no pide aclaración | No determinismo de Gemini (N96: 1/3) | 3 | 1 | **Medio** | P2 en el código bloquea la propuesta; responde el código | Evaluar la batería completa; ajustar las instrucciones | Equipo |
| RS-4 (L-7) | Inyección diferida | La memoria conserva contenido externo de turnos anteriores | 2 | 2 | **Medio** | Delimitación, alcance por turno y aprobación humana | Limpiar el contenido externo de la memoria tras el turno | Equipo |
| RS-5 (R-8, R-9) | Afirmación falsa no detectada | La detección de afirmaciones es heurística y no compara el tipo de operación | 2 | 1 | Bajo | Las propuestas y los botones salen de la cola, no del modelo | Comparar el tipo afirmado con la cola | Equipo |
| RS-6 (L-6) | Respuesta con contenido médico | El filtro médico es una lista de palabras | 2 | 2 | **Medio** | La Dra. aprueba cada respuesta; los correos urgentes no se responden | Clasificador dedicado | Equipo |
| RS-7 (R-3) | Abuso de cuota de Gemini | Sin límite de mensajes por minuto | 1 | 2 | Bajo | Solo atiende a personas autorizadas en chats privados | Límite por usuario | Equipo |
| RS-8 (R-6) | Reutilización de fundamento tras reiniciar | El registro «fundamento ya usado» está en memoria | 1 | 2 | Bajo | Cada propuesta se ejecuta una sola vez (cola persistida) | Persistir el registro | Equipo |
| RS-9 | PDF malicioso con estructura válida | La validación es estructural, no semántica | 1 | 2 | Bajo | Contenido tratado como datos; guardar exige ✅; bucket privado | Análisis antivirus si se usan datos reales | Equipo |
| RS-10 | Retraso en ver cambios | Caché de 30 s en dueños y mascotas | 2 | 1 | Bajo | Comportamiento documentado (10b) | Invalidación explícita si se requiere | Equipo |
| RS-11 (R-2) | Pago tras leer un correo en el alcance «todo» | Decisión de diseño: se permite con aviso | 1 | 2 | Bajo | Aviso visible y aprobación; `/correos` aplica el alcance estricto | Revisar la política con Fabián | Fabián / equipo |
| RS-12 | Evidencia incompleta | Parte del escenario 10 se basa en reportes sin captura | 2 | 1 | Bajo | Registro con el tipo de evidencia y espacios reservados | Incorporar las capturas antes de la sustentación | Roger |
| RS-13 | Rutas locales en documentos publicados | Documentos históricos con `C:\Users\…` | 3 | 1 | **Medio** (bajo impacto) | No contienen secretos | Opcional: reemplazar por rutas relativas | Roger |

## 2. Componentes no validados (riesgo de afirmación incorrecta)

| Componente | Estado | Riesgo si se presenta como validado | Control |
|---|---|---|---|
| Escrituras en QuickBooks Sandbox | [I] | Afirmar una integración contable no probada | Documentado como pendiente; la siembra exige confirmación y `MODO=real` |
| SMTP | [I] | Afirmar el envío real de correos | `ENVIAR_CORREOS=0` |
| Notas de voz | [I] | Afirmar la transcripción con Gemini real | Documentado como pendiente |
| `PERSISTENCIA=supabase` | [A] | Afirmar persistencia remota de la cola | Se usa `sqlite` |
| Batería de 96 casos con Gemini | Preparada | Presentar métricas simuladas como del modelo | Métricas separadas A, B y C; advertencia en el informe |

## 3. Riesgos mitigados en la fase final

| Id | Riesgo original | Nivel antes | Corrección | Nivel residual | Evidencia |
|---|---|---|---|---|---|
| H2 | `sembrar.py --help` escribía en QuickBooks Sandbox y Supabase | **Alto** | `argparse` estricto, confirmación, `MODO=real` y host del sandbox | Bajo | 35 pruebas |
| H4 | Siembra en un destino no validado | Medio | `MODO=supabase`, destino enmascarado, frase ligada al proyecto y comprobación previa | Bajo | 20 pruebas |
| H1 | Permisos ausentes para `service_role` | Medio | Migración 001 con permisos mínimos | Bajo | 33/33 SQL, 7 pruebas |
| H5 | Sobrescritura de PDF de la siembra | Bajo | `upsert=false` y conflicto explícito | Muy bajo | 10 pruebas |
| H6 | PDF aceptados por el tipo declarado | Bajo | Validación estructural al recibirlo | Muy bajo | 10f real, 29 pruebas |
| H3 | Teléfono no disponible para el modelo | Bajo (funcional) | Campo saneado en las herramientas | — | 10b real, 14 pruebas |

**Nota:** un nivel residual bajo **no** significa ausencia de vulnerabilidades. Los controles se verificaron con pruebas internas; no hubo una auditoría independiente.
