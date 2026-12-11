# Checklist de entrega final — TrueBalance AI

**Revisión de solo lectura del repositorio:** 2026-12-10, sobre la rama `main` con el último commit `7449b7b`. No se ejecutó ningún commit ni push.

## 1. Resultado de la revisión del repositorio

| Aspecto | Resultado | Estado |
|---|---|---|
| Rama y remotos | `main` sigue a `equipo/main` (`roger892020-cyber/TrueBalance-AI`). `origin` (repositorio de Fabián) tiene el push **deshabilitado** (`SIN_PUSH_copia_de_trabajo`) | ✔ |
| Cambios sin commit | 17 archivos modificados (+624/−107 líneas) y archivos nuevos de código, pruebas, SQL y documentación (§2) | Listo para revisar |
| Código funcional | Sin cambios desde la última ejecución de la suite (625 passed in 35.28 s). En el cierre documental **no se modificó código** | ✔ |
| Archivos ignorados | `.env`, `.qbo_tokens.json`, `datos/` (incluye `estado.sqlite3` y `validacion/*.json`), `.pytest_cache/`, `__pycache__/`, `src/vetagent.egg-info/`, `evals/resultados/simulado-*` | ✔ Correctamente excluidos |
| Secretos | Los valores reales de `.env` (claves, token, URL de Supabase e ID de Telegram) **no aparecen** en ningún archivo publicable ni en el historial de git. El escaneo por patrones solo encontró el nombre de una función de prueba (`tests/test_supabase.py:436`), además de los 3 falsos positivos ya clasificados | ✔ |
| Identificadores de Telegram | Ningún `chat_id` ni ID real en los archivos publicables. Las evidencias nuevas los omiten | ✔ |
| Dependencias | Las versiones instaladas coinciden con `requirements.txt` (Python 3.13.5). No se agregaron dependencias en la fase | ✔ |
| Reproducibilidad | `pip install -r requirements.txt` + `pip install -e .` + `python -m pytest -q`, sin red ni claves | ✔ |
| README | Actualizado con el estado final, los documentos de entrega y las advertencias de siembra | ✔ |
| Documentación obsoleta | 10 documentos marcados como **históricos** o **sustituidos**, y `SEGURIDAD_FINAL.md` con un aviso de actualización; no se borró ninguno | ✔ |
| Archivos temporales | No hay temporales en el árbol publicable. `__pycache__/` y `.pytest_cache/` están ignorados | ✔ |
| Rutas locales | Las rutas personales de Windows de 13 archivos de documentación y evidencia se reemplazaron por `<proyecto>`, `<entorno-virtual>`, `<python>` y `<temp>` (2026-12-10). No queda el usuario local en ningún archivo publicable | ✔ |
| Finales de línea | Git avisa de LF → CRLF en algunos archivos. No afecta | ℹ |
| Diagramas Mermaid | No se renderizaron localmente porque no hay Node.js | ⚠ Comprobar en GitHub |

## 2. Archivos que deben incluirse en GitHub

**Código y configuración**

| Ruta | Motivo |
|---|---|
| `src/vetagent/**/*.py` (incluido el nuevo `validacion_pdf.py`) | Código del agente |
| `scripts/*.py` (incluidos los nuevos `supabase_documentos.py` y `supabase_verificar.py`) | Utilidades; las de Supabase son de solo lectura, salvo `sembrar.py`, que tiene confirmación |
| `supabase/esquema.sql`, `esquema_persistencia.sql`, `migraciones/001_seguridad_e_indices.sql`, `verificar_seguridad.sql` | Esquema y verificación de seguridad |
| `tests/**/*.py` (incluidos `supabase_falso.py` y los 6 módulos nuevos) | 625 pruebas |
| `evals/*.py`, `evals/*.json`, `evals/README_EVALUACION.md` | Evaluación |
| `evals/resultados/resultados-20261209-*` | Evidencia de Gemini real (ya permitida en `.gitignore`) |
| `.env.example`, `.gitignore`, `requirements.txt`, `pyproject.toml`, `README.md` | Instalación |
| `pruebas_validacion_final/archivos_ficticios/` (3 archivos) | Archivos ficticios para la validación y la demostración |

**Documentación de entrega (nueva o actualizada)**

| Ruta | Estado |
|---|---|
| `docs/INFORME_VALIDACION_FUNCIONAL_TRUEBALANCE.md` | Actualizado (definitivo) |
| `docs/ARQUITECTURA.md` | Nuevo |
| `docs/diagramas/` (README + 7 diagramas) | Nuevo |
| `docs/MANUAL_USUARIO.md` | Nuevo |
| `docs/GUIA_CONFIGURACION_INTEGRACIONES.md` | Nuevo |
| `docs/MATRIZ_RIESGOS.md` | Nuevo |
| `docs/REGISTRO_PRUEBAS_FUNCIONALES.md` | Nuevo |
| `docs/GUION_DEMOSTRACION_FINAL.md` | Nuevo |
| `docs/PRESENTACION_FINAL_TRUEBALANCE.md` | Nuevo |
| `docs/CHECKLIST_ENTREGA_FINAL.md` | Nuevo (este archivo) |
| `docs/evidencias/INDICE_EVIDENCIAS.md` y `docs/evidencias/capturas/README.md` | Nuevos |
| `docs/evidencias/integracion/f10_sesion_real_20261210.txt` | Nuevo (evidencia anonimizada) |
| `docs/evidencias/integracion/f10_pruebas_automatizadas_20261210.txt` y `f10i_bucket_privado_y_telefono_20261210.txt` | Nuevos (fase anterior) |
| `docs/INFORME_INTEGRACION_SUPABASE.md`, `docs/GUIA_VALIDACION_FINAL.md` | Nuevos en git (fase anterior) |
| `docs/ESTADO_INTEGRACIONES.md`, `GUIA_INSTALACION_EQUIPO.md`, `GUIA_PRUEBAS_EQUIPO.md`, `SEGURIDAD_FINAL.md` y los documentos con aviso de histórico | Actualizados |

## 3. Archivos que deben permanecer solo en el equipo local

| Ruta | Motivo |
|---|---|
| `.env` | Credenciales (Gemini, Telegram, Supabase, QuickBooks) |
| `.qbo_tokens.json` | Tokens OAuth de QuickBooks |
| `datos/estado.sqlite3` | Cola y auditoría con `chat_id` reales y PDF recibidos |
| `datos/validacion/*.json` | Fotos de la validación; ya resumidas en la evidencia anonimizada |
| `salida_correos/`, `documentos_recibidos/` | Salidas locales de la aplicación |
| `evals/resultados/simulado-*` | Resultados regenerables |
| `.venv/` o el entorno virtual, `__pycache__/`, `.pytest_cache/`, `*.egg-info/` | Artefactos locales |
| Registros de consola del bot | Contienen IDs de Telegram en los avisos de acceso denegado |
| Capturas **sin** recortar | Pueden mostrar la URL del proyecto, el realm o IDs |

Todo lo anterior ya está cubierto por `.gitignore`, salvo los registros de consola y las capturas, que dependen de dónde las guardes.

## 4. Verificación antes del commit (solo lectura)

```powershell
# 1. Ningún archivo sensible preparado para el commit
git status --short
git check-ignore -v .env .qbo_tokens.json datos/estado.sqlite3

# 2. Patrones de secretos: solo lista archivos, nunca imprime valores.
#    Esperado: solo tests/test_supabase.py (el nombre de una función de prueba).
git ls-files -co --exclude-standard | ForEach-Object { if (Select-String -Path $_ -Pattern 'sb_secret_[A-Za-z0-9_-]{10,}|AIza[0-9A-Za-z_-]{30,}|[0-9]{8,10}:AA[0-9A-Za-z_-]{30,}|eyJhbGciOi[0-9A-Za-z_-]{20,}' -Quiet) { $_ } }

# 3. Suite: solo hace falta si cambió código después del 2026-12-10
python -m pytest -q
```

## 5. Comandos recomendados para el commit y el push (no ejecutados)

> Ejecútalos solo cuando el equipo lo decida. El push va al repositorio del equipo (`equipo`), **nunca** al de Fabián (`origin`).

```powershell
# Preparar solo lo publicable (rutas explícitas; .gitignore excluye lo sensible)
git add README.md .env.example requirements.txt pyproject.toml
git add src/ scripts/ supabase/ tests/ evals/
git add pruebas_validacion_final/
git add docs/

# Revisar lo que se va a confirmar: no debe aparecer .env, datos/, .qbo_tokens.json ni *.sqlite3
git status --short
git diff --cached --stat

# Commit
git commit -m @'
TrueBalance AI: integracion Supabase validada, validacion de PDF y documentacion final

- MODO=supabase validado en entorno real: 33/33 comprobaciones SQL y 9/9 pruebas funcionales (10a-10i)
- Correcciones H1-H6: permisos service_role, sembrar.py seguro, telefono del dueno,
  destino de siembra confirmado, PDF sin sobrescritura y validacion estructural de PDF
- 625 pruebas automatizadas
- Informe tecnico definitivo, arquitectura, diagramas, manual de usuario, matriz de riesgos,
  registro de pruebas, guion de demostracion y presentacion

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
'@

# Push al repositorio del equipo
git push equipo main
```

**Antes del push:**
- confirmar con Fabián y Sara que están de acuerdo con publicar;
- rutas personales ya anonimizadas (§1).

## 6. Actividades pendientes antes de la sustentación

| ✔ | Actividad | Responsable |
|---|---|---|
| ☐ | Incorporar las capturas reservadas en `docs/evidencias/capturas/`, recortadas | Roger |
| ☐ | Exportar los diagramas a PNG (mermaid.live) para las diapositivas y comprobar que se vean bien en GitHub | Equipo |
| ☐ | Adaptar `PRESENTACION_FINAL_TRUEBALANCE.md` a los requisitos oficiales del profesor | Equipo |
| ☐ | Ensayar `GUION_DEMOSTRACION_FINAL.md` completo una vez, sin aprobar guardados de documentos | Expositor |
| ☐ | Grabar un video de respaldo de la demostración (opcional) | Equipo |
| ☐ | Revisión de los cambios por Fabián | Fabián |
| ☐ | Commit y push al repositorio del equipo (§5) | Roger, con el acuerdo del equipo |
| ☐ | Comprobar la cuota de Gemini el día de la sustentación | Expositor |
| ☐ | Tras la entrega: rotar la clave secreta de Supabase, el token del bot y las claves de QuickBooks Sandbox; pausar el proyecto de desarrollo si ya no se usa | Cada integrante |
