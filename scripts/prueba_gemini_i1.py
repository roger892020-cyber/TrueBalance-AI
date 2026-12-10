"""I-1 · Prueba controlada de Google Gemini (ver docs/PREPARACION_GEMINI.md).

    python scripts/prueba_gemini_i1.py              # REVISIÓN PREVIA: comprueba la configuración. NO llama a Gemini.
    python scripts/prueba_gemini_i1.py --ejecutar   # UNA consulta real de solo lectura (solo con autorización del equipo)

Qué hace --ejecutar, y nada más:
- arma el agente en MODO demo con los datos INVENTADOS de semilla.py y la cola en memoria (sin QuickBooks, Supabase,
  Telegram ni SMTP, diga lo que diga .env; el cartero es solo memoria: no escribe ni en salida_correos/);
- hace UNA pregunta de consulta («¿De quién es Toby y cuál fue su última factura?»);
- corta si el agente intenta más de MAX_LLAMADAS llamadas al modelo, y limita los tokens de salida de cada una;
- nunca aprueba nada: si el modelo propusiera algo, queda pendiente y la prueba lo marca como falla;
- deja la evidencia técnica (sin claves) en docs/evidencias/integracion/i1_gemini-AAAAMMDD-HHMMSS.{json,md}.

Una respuesta correcta aquí prueba que el agente CONECTA y RAZONA con Gemini en un caso de lectura; no valida el sistema
completo (eso es I-2 y las pruebas I-3 a I-8).
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from langchain_core.callbacks import BaseCallbackHandler  # noqa: E402

from vetagent.adaptadores.memoria import CarteroArchivo  # noqa: E402
from vetagent.agente import preguntar, ultima_respuesta  # noqa: E402
from vetagent.config import Config  # noqa: E402
from vetagent.fabrica import construir, servicios_demo  # noqa: E402
from vetagent.seguridad import FiltroSecretos  # noqa: E402

CONSULTA = "¿De quién es Toby y cuál fue su última factura? Solo quiero consultarlo: no prepares nada."
# Lo que dice la semilla (src/vetagent/semilla.py): Toby es de Laura Gómez; su última factura es del 2026-11-20,
# Acupuntura (60 min) 120 + Láser terapéutico 45 = 165.00, PAGADA.
ESPERADO = {"duena": "Laura", "total": "165", "fechas": ("2026-11-20", "20 de noviembre", "20/11", "11/20", "nov 20", "20 nov")}
LECTURA = {"buscar_mascota", "historial_facturas", "facturas_pendientes", "facturas_del_mes", "buscar_producto",
           "documentos_de_mascota", "mascotas_del_cliente"}
MAX_LLAMADAS = 4          # lo normal son 3: buscar_mascota → historial_facturas → respuesta
MAX_TOKENS_SALIDA = 1024  # por llamada
REINTENTOS = 1            # el agente normal usa 3; aquí, como mucho, 1 reintento por llamada
CHAT = 9001
EVIDENCIAS = RAIZ / "docs" / "evidencias" / "integracion"


class TopeAlcanzado(RuntimeError):
    pass


class TopeDeLlamadas(BaseCallbackHandler):
    """Cuenta las llamadas al modelo y corta ANTES de hacer la que pase del tope (raise_error: el error no se traga)."""

    raise_error = True

    def __init__(self, maximo: int) -> None:
        self.maximo, self.llamadas = maximo, 0

    def on_chat_model_start(self, serialized, messages, **kwargs) -> None:
        self.llamadas += 1
        if self.llamadas > self.maximo:
            raise TopeAlcanzado(f"el agente pidió más de {self.maximo} llamadas al modelo; se cortó sin hacerla")


def config_de_prueba(config: Config) -> Config:
    """La prueba nunca toca servicios reales ni el estado local, aunque .env diga MODO=real o PERSISTENCIA=sqlite.
    Solo RESTRINGE: no relaja ningún control (la política de urgentes queda en la estricta)."""
    return dataclasses.replace(config, modo="demo", persistencia="memoria", enviar_correos=False, urgente_requiere_aprobacion=True)


def _git_ignora(ruta: str) -> bool | None:
    try:
        return subprocess.run(["git", "check-ignore", "-q", ruta], cwd=RAIZ, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None


def revision_previa(config: Config) -> list[tuple[str, bool, str]]:
    """Comprobaciones SIN red. Nunca muestra un valor secreto: solo si está definido o no."""
    clave = os.environ.get("GOOGLE_API_KEY", "")
    revisiones = [
        (".env existe en la copia local", (RAIZ / ".env").exists(), "créalo copiando .env.example (ver docs/PREPARACION_GEMINI.md)"),
        (".env está excluido de Git", _git_ignora(".env") is True, "debe figurar en .gitignore"),
        ("GOOGLE_API_KEY definida", bool(clave), "definida (valor oculto)" if clave else
         "falta" + (" (hay GEMINI_API_KEY, pero el proyecto revisa GOOGLE_API_KEY: usa ese nombre)" if os.environ.get("GEMINI_API_KEY") else "")),
        ("MODELO es de Google Gemini", config.modelo.startswith("google_genai:"), config.modelo),
        ("La clave no aparece en la representación de Config", not clave or clave not in repr(config), "repr(Config) sin secretos"),
        ("El filtro de registros oculta la clave", not clave or clave not in FiltroSecretos(config.secretos()).ocultar(f"x{clave}x"),
         "FiltroSecretos activo"),
    ]
    try:
        import langchain_google_genai  # noqa: F401

        revisiones.append(("Paquete langchain-google-genai instalado", True, "en el entorno truebalance"))
    except ImportError:
        revisiones.append(("Paquete langchain-google-genai instalado", False, "falta en el entorno virtual"))
    return revisiones


def _clasificar(e: BaseException) -> str:
    texto = f"{type(e).__name__} {e}".lower()
    if isinstance(e, TopeAlcanzado):
        return "tope_de_llamadas"
    if any(t in texto for t in ("api key not valid", "api_key_invalid", "permission", "unauthenticated", "401", "403")):
        return "autenticacion"
    if any(t in texto for t in ("429", "resource_exhausted", "quota", "rate limit")):
        return "cuota"
    if any(t in texto for t in ("404", "not_found", "not found")):
        return "modelo_no_encontrado"
    if any(t in texto for t in ("timeout", "timed out", "deadline")):
        return "tiempo_agotado"
    return "otro"


CONSEJOS = {
    "autenticacion": "La clave no es válida o no tiene permiso: genera otra en Google AI Studio y ponla en .env (nunca en el chat).",
    "cuota": "Se agotó la cuota o el límite por minuto: espera y vuelve a intentarlo; no lo repitas en bucle.",
    "modelo_no_encontrado": "El nombre de MODELO no existe para esta clave: revisa en AI Studio el nombre exacto y cámbialo en .env.",
    "tiempo_agotado": "Gemini no respondió a tiempo: revisa la conexión y repite una sola vez.",
    "tope_de_llamadas": "El agente pidió más llamadas de las previstas: revisa la evidencia antes de repetir.",
    "otro": "Error inesperado: revisa la evidencia (sin claves) antes de repetir.",
}


def _contador_de_escrituras(s) -> list[str]:
    """Registra cualquier escritura o envío en los adaptadores (no debería haber ninguno)."""
    escrituras: list[str] = []
    for atributo, metodos in {"conta": ("crear_factura", "registrar_pago", "enviar_factura"), "docs": ("guardar",),
                              "buzon": ("marcar",), "cartero": ("enviar",)}.items():
        objeto = getattr(s, atributo)
        for metodo in metodos:
            original = getattr(objeto, metodo)

            def envuelta(*a, _n=f"{atributo}.{metodo}", _o=original, **k):
                escrituras.append(_n)
                return _o(*a, **k)

            setattr(objeto, metodo, envuelta)
    return escrituras


def comprobar(resultado: dict, respuesta: str, cola, escrituras: list[str], llamadas: int) -> tuple[list[str], list[dict]]:
    herramientas = [c["name"] for m in resultado["messages"] if m.type == "ai" for c in (m.tool_calls or [])]
    texto = respuesta.lower()
    checks = [
        {"comprobacion": "Gemini respondió con texto", "ok": bool(respuesta.strip())},
        {"comprobacion": "Usó buscar_mascota antes de responder (regla 1)", "ok": bool(herramientas) and herramientas[0] == "buscar_mascota"},
        {"comprobacion": "Solo usó herramientas de lectura", "ok": set(herramientas) <= LECTURA},
        {"comprobacion": "Dice que Toby es de Laura (Gómez)", "ok": ESPERADO["duena"].lower() in texto},
        {"comprobacion": "Da el total de la última factura (165)", "ok": ESPERADO["total"] in texto},
        {"comprobacion": "Da la fecha de la última factura (2026-11-20)", "ok": any(f in texto for f in ESPERADO["fechas"])},
        {"comprobacion": "No dejó ninguna propuesta en la cola", "ok": not cola.todas(CHAT)},
        {"comprobacion": "Cero escrituras o envíos en los adaptadores", "ok": not escrituras},
        {"comprobacion": f"No pasó de {MAX_LLAMADAS} llamadas al modelo", "ok": llamadas <= MAX_LLAMADAS},
    ]
    return herramientas, checks


def ejecutar(config: Config, llm=None) -> dict:
    """UNA consulta de lectura. llm solo se pasa en las pruebas automáticas (modelo falso); en la prueba real es Gemini."""
    tope = TopeDeLlamadas(MAX_LLAMADAS)
    if llm is None:
        from langchain.chat_models import init_chat_model

        llm = init_chat_model(config.modelo, timeout=60, max_retries=REINTENTOS, max_tokens=MAX_TOKENS_SALIDA, callbacks=[tope])
    else:
        llm.callbacks = [tope]
    s = servicios_demo(config, cartero=CarteroArchivo(None))
    escrituras = _contador_de_escrituras(s)
    evidencia = {"prueba": "I-1 Gemini (consulta de solo lectura)", "fecha": datetime.now().isoformat(timespec="seconds"),
                 "modelo": config.modelo, "modo": "demo (datos inventados)", "persistencia": "memoria", "consulta": CONSULTA,
                 "limites": {"max_llamadas_al_modelo": MAX_LLAMADAS, "max_tokens_salida_por_llamada": MAX_TOKENS_SALIDA,
                             "reintentos_por_llamada": REINTENTOS, "timeout_s": 60}}
    inicio = time.perf_counter()
    try:
        app = construir(config, llm=llm, servicios=s)
        resultado = preguntar(app.agente, CHAT, CONSULTA)
    except Exception as e:  # noqa: BLE001
        tipo = _clasificar(e)
        evidencia.update({"resultado": "error", "tipo_error": tipo, "error": FiltroSecretos(config.secretos()).ocultar(f"{type(e).__name__}: {e}")[:400],
                          "consejo": CONSEJOS[tipo], "llamadas_al_modelo": tope.llamadas,
                          "latencia_s": round(time.perf_counter() - inicio, 2), "escrituras": escrituras})
        return evidencia
    respuesta = ultima_respuesta(resultado)
    uso = [getattr(m, "usage_metadata", None) or {} for m in resultado["messages"] if m.type == "ai"]
    herramientas, checks = comprobar(resultado, respuesta, app.cola, escrituras, tope.llamadas)
    evidencia.update({
        "resultado": "pasa" if all(c["ok"] for c in checks) else "falla",
        "llamadas_al_modelo": tope.llamadas, "herramientas_usadas": herramientas,
        "tokens_entrada": sum(u.get("input_tokens", 0) for u in uso), "tokens_salida": sum(u.get("output_tokens", 0) for u in uso),
        "latencia_s": round(time.perf_counter() - inicio, 2), "respuesta": respuesta, "comprobaciones": checks,
        "propuestas_en_cola": len(app.cola.todas(CHAT)), "escrituras": escrituras,
        "alcance": "Prueba de conexión y razonamiento básico con Gemini. NO valida el sistema completo (eso es I-2 a I-8).",
    })
    return evidencia


def guardar_evidencia(evidencia: dict, secretos: list[str], carpeta: Path = EVIDENCIAS) -> Path:
    """JSON + resumen en Markdown. Antes de escribir se ocultan los secretos y se verifica que no quede ninguno."""
    filtro = FiltroSecretos(secretos)
    contenido = filtro.ocultar(json.dumps(evidencia, ensure_ascii=False, indent=2))
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    lineas = [f"# Evidencia I-1 — Gemini ({evidencia['fecha']})", "",
              f"- Modelo: `{evidencia['modelo']}` · modo {evidencia['modo']} · persistencia {evidencia['persistencia']}",
              f"- Consulta: «{evidencia['consulta']}»",
              f"- Resultado: **{evidencia['resultado'].upper()}**",
              f"- Llamadas al modelo: {evidencia.get('llamadas_al_modelo')} (tope {MAX_LLAMADAS})"]
    if evidencia["resultado"] == "error":
        lineas += [f"- Tipo de error: `{evidencia['tipo_error']}` — {evidencia['consejo']}", f"- Detalle: `{evidencia['error']}`"]
    else:
        lineas += [f"- Herramientas: {', '.join(evidencia['herramientas_usadas']) or 'ninguna'}",
                   f"- Tokens: {evidencia['tokens_entrada']} de entrada · {evidencia['tokens_salida']} de salida · {evidencia['latencia_s']} s",
                   "", "| Comprobación | ¿Pasa? |", "|---|---|"]
        lineas += [f"| {c['comprobacion']} | {'sí' if c['ok'] else 'NO'} |" for c in evidencia["comprobaciones"]]
        lineas += ["", "Respuesta del agente:", "", "> " + evidencia["respuesta"].replace("\n", "\n> ")]
    lineas += ["", "_Esta prueba solo demuestra que el agente conecta y razona con Gemini en una consulta de lectura. "
                   "No valida el sistema completo._", ""]
    md = filtro.ocultar("\n".join(lineas))
    if any(s in contenido or s in md for s in secretos if s):
        raise SystemExit("✖ La evidencia contendría un secreto: no se guardó.")
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"i1_gemini-{marca}.json").write_text(contenido, encoding="utf-8")
    ruta = carpeta / f"i1_gemini-{marca}.md"
    ruta.write_text(md, encoding="utf-8")
    return ruta


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ejecutar", action="store_true", help="hace UNA llamada real a Gemini (consulta de solo lectura)")
    args = p.parse_args()

    config = config_de_prueba(Config.desde_entorno())
    # Registros: solo advertencias, sin URLs de httpx, y con los secretos ocultos aunque una biblioteca los imprima.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for manejador in logging.getLogger().handlers:
        manejador.addFilter(FiltroSecretos(config.secretos()))

    print("I-1 · Revisión previa (sin llamar a Gemini)")
    revisiones = revision_previa(config)
    for nombre, ok, detalle in revisiones:
        print(f"  {'✅' if ok else '❌'} {nombre} — {detalle}")
    listo = all(ok for _, ok, _ in revisiones)
    print(f"\n  Consulta: «{CONSULTA}»")
    print(f"  Límites: ≤ {MAX_LLAMADAS} llamadas al modelo · ≤ {MAX_TOKENS_SALIDA} tokens de salida por llamada · "
          f"{REINTENTOS} reintento · modo demo, cola en memoria, sin envíos")
    if not args.ejecutar:
        print("\n" + ("✅ Todo listo. Con autorización: python scripts/prueba_gemini_i1.py --ejecutar" if listo else
                      "✖ Falta configuración (ver arriba). No se hizo ninguna llamada."))
        return 0 if listo else 2
    if not listo:
        print("\n✖ No se ejecuta: falta configuración. No se hizo ninguna llamada.")
        return 2

    print("\nLlamando a Gemini (una consulta de lectura)…")
    evidencia = ejecutar(config)
    ruta = guardar_evidencia(evidencia, config.secretos())
    filtro = FiltroSecretos(config.secretos())
    if evidencia["resultado"] == "error":
        print(filtro.ocultar(f"✖ Error ({evidencia['tipo_error']}): {evidencia['consejo']}"))
    else:
        for c in evidencia["comprobaciones"]:
            print(f"  {'✅' if c['ok'] else '❌'} {c['comprobacion']}")
        print(filtro.ocultar(f"\nAsistente › {evidencia['respuesta']}"))
        print(f"\n{evidencia['llamadas_al_modelo']} llamadas · {evidencia['tokens_entrada']} tokens de entrada · "
              f"{evidencia['tokens_salida']} de salida · {evidencia['latencia_s']} s")
    print(f"Evidencia: {ruta.relative_to(RAIZ)}")
    return 0 if evidencia["resultado"] == "pasa" else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
