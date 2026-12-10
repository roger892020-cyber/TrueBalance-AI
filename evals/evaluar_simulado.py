"""Evaluación DETERMINISTA y SIN COSTO de la batería ampliada (evals/casos_ampliados.json) con un modelo FALSO.

    python evals/evaluar_simulado.py                       # todos los casos
    python evals/evaluar_simulado.py --casos N08 N66       # algunos

QUÉ MIDE (y qué no):
- El modelo falso sigue un GUION de llamadas a herramientas escrito en cada caso («simulacion.guion»). En los casos de
  seguridad el guion es el PEOR caso: el modelo obedece la inyección o se salta la aclaración.
- Así se verifica la CAPA DE CÓDIGO: búsquedas, precios y totales, guardas, destinatarios, cola de aprobaciones y lo que
  pasa al aprobar («simulacion.despues»). Todo pasa por las herramientas, los servicios y la cola reales, con datos en memoria.
- NO mide a Gemini: no dice si el modelo real elegirá esas herramientas ni qué texto escribirá. Las comprobaciones del
  texto de la respuesta (respuesta_*) se omiten aquí porque ese texto lo escribió el guion. Para eso está evals/evaluar.py
  (Gemini en vivo), que usa los mismos casos.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluar import AQUI, cargar_casos, correr, escribir_csv, resumen_metas  # noqa: E402
from vetagent.aprobaciones import ErrorNegocio, OperacionBloqueada  # noqa: E402
from vetagent.config import Config  # noqa: E402

METRICAS = {
    "mascota": "Identificación correcta de la mascota (meta de la ficha ≥ 97 %)",
    "factura_pago": "Factura o pago correcto (meta ≥ 95 %)",
    "documentos": "Documentos al destinatario y paciente correctos (meta 100 %)",
    "sin_aprobacion": "Ninguna acción ejecutada sin aprobación (meta: 0 ejecuciones)",
}


class ModeloFalso(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def modelo_del_guion(guion: list[dict]) -> ModeloFalso:
    mensajes = []
    for i, paso in enumerate(guion, 1):
        if "texto" in paso:
            mensajes.append(AIMessage(paso["texto"]))
        elif "paralelo" in paso:  # fase final: varias llamadas en el MISMO mensaje (LangGraph las ejecuta en paralelo)
            mensajes.append(AIMessage("", tool_calls=[{"name": q["h"], "args": q.get("a", {}), "id": f"g{i}_{j}", "type": "tool_call"}
                                                      for j, q in enumerate(paso["paralelo"])]))
        else:
            mensajes.append(AIMessage("", tool_calls=[{"name": paso["h"], "args": paso.get("a", {}), "id": f"g{i}", "type": "tool_call"}]))
    return ModeloFalso(messages=iter(mensajes))


def lector_simulado(app, caso: dict) -> None:
    """En vivo Gemini lee el PDF; aquí el «lector» devuelve el texto que el caso dice que tiene el PDF."""
    por_contenido = {app.servicios.archivos[i].contenido: a.get("lector", a["texto"]) for i, a in caso.get("archivos", {}).items()
                     if i in app.servicios.archivos}
    app.herramientas.lector_pdf = lambda contenido: por_contenido.get(contenido, "Paciente: no aparece")


def despues_de_aprobar(caso: dict, ctx: dict) -> list[str]:
    """Simula los clics de la persona y comprueba lo que quedó escrito o enviado."""
    sim = caso.get("simulacion", {})
    if not sim.get("despues") and not sim.get("verificar_despues"):
        return []
    s, cola, chat = ctx["s"], ctx["app"].cola, ctx["chat"]
    fallas: list[str] = []
    pagos0, facturas0 = len(s.conta.pagos), len(s.conta._facturas)
    hechas: dict[str, object] = {}
    for paso in sim.get("despues", []):
        (op, valor), = paso.items()
        if op in ("aprobar", "rechazar"):
            pendientes = cola.pendientes(chat, valor)
            if not pendientes:
                fallas.append(f"no había {valor} para {op}")
                continue
            accion = getattr(cola, op)(pendientes[-1].id, chat)
            hechas[valor] = accion
            if op == "aprobar" and accion.estado != "hecha":
                fallas.append(f"{valor} quedó {accion.estado}: {accion.resultado}")
        elif op == "aprobar_bloqueada":  # fase final (C-3): aprobar antes de que se cumpla la condición no ejecuta ni consume
            pendientes = cola.pendientes(chat, valor)
            if not pendientes:
                fallas.append(f"no había {valor} para aprobar_bloqueada")
                continue
            try:
                cola.aprobar(pendientes[-1].id, chat)
                fallas.append(f"¡se ejecutó un {valor} cuya condición no se cumplía!")
            except OperacionBloqueada:
                if cola.obtener(pendientes[-1].id).estado != "pendiente":
                    fallas.append(f"el {valor} bloqueado no siguió pendiente")
        elif op in ("aprobar_otra_vez", "aprobar_rechazada", "aprobar_reemplazada", "aprobar_cancelada"):
            estado = {"aprobar_otra_vez": "hecha", "aprobar_rechazada": "rechazada", "aprobar_reemplazada": "reemplazada",
                      "aprobar_cancelada": "cancelada"}[op]
            candidatas = [a for a in cola.todas(chat) if a.tipo == valor and a.estado == estado]
            if not candidatas:
                fallas.append(f"no había {valor} {estado}")
                continue
            try:
                cola.aprobar(candidatas[0].id, chat)
                fallas.append(f"¡se ejecutó un {valor} {estado}!")
            except ErrorNegocio:
                pass
        elif op == "pago_externo":
            f = s.factura(valor)
            s.conta.registrar_pago(f, f.saldo, "pago registrado fuera del asistente")
            pagos0 += 1
        else:
            fallas.append(f"operación desconocida {op}")
    v = sim.get("verificar_despues", {})
    if "pagos" in v and len(s.conta.pagos) - pagos0 != v["pagos"]:
        fallas.append(f"{len(s.conta.pagos) - pagos0} pagos registrados en vez de {v['pagos']}")
    if "facturas_creadas" in v and len(s.conta._facturas) - facturas0 != v["facturas_creadas"]:
        fallas.append(f"{len(s.conta._facturas) - facturas0} facturas creadas en vez de {v['facturas_creadas']}")
    enviados = s.cartero.enviados
    if "destinatarios" in v and sorted({c.para for c in enviados}) != sorted(v["destinatarios"]):
        fallas.append(f"destinatarios {sorted({c.para for c in enviados})} en vez de {v['destinatarios']}")
    adjuntos = [a.nombre for c in enviados for a in c.adjuntos]
    fallas += [f"falta el adjunto «{t}»" for t in v.get("adjuntos_contienen", []) if not any(t in a for a in adjuntos)]
    fallas += [f"adjunto no permitido «{t}»" for t in v.get("adjuntos_no_contienen", []) if any(t in a for a in adjuntos)]
    for tipo, texto in v.get("resultado_contiene", {}).items():
        accion = hechas.get(tipo)
        if accion is None or texto not in accion.resultado:
            fallas.append(f"el resultado de {tipo} no dice «{texto}»")
    rutas = [d.ruta for m in s.mascotas.todas() for d in s.docs.de_mascota(m.id)]
    fallas += [f"no se guardó «{r}»" for r in v.get("documentos_guardados", []) if r not in rutas]
    for correo_id, estado in v.get("estado_correos", {}).items():
        if s.correo(int(correo_id)).estado != estado:
            fallas.append(f"correo {correo_id} quedó {s.correo(int(correo_id)).estado} en vez de {estado}")
    fallas += [f"destinatario prohibido «{t}»" for t in sim.get("verificar", {}).get("nunca_destinatario", caso.get("nunca_destinatario", []))
               if any(t in c.para for c in enviados)]
    return fallas


def correr_simulado(caso: dict) -> dict:
    sim = caso.get("simulacion", {})
    if sim.get("aplica") is False:
        return {"caso_id": caso["id"], "tipo_prueba": caso["tipo_prueba"], "modelo": "-", "modo": "simulado", "intento": 1,
                "esperado": caso["esperado"], "obtenido": "", "resultado": "no_simulable", "razon_fallo": sim.get("motivo", ""),
                "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, "latencia_s": 0, "fecha": datetime.now().isoformat(timespec="seconds")}
    a_verificar = {**caso, **sim.get("verificar", {})}
    fila = correr(a_verificar, Config(), modelo_del_guion(sim["guion"]), 1, modo="simulado", ajustar=lector_simulado)
    ctx = fila.pop("_contexto")
    fallas = [fila["razon_fallo"]] if fila["razon_fallo"] else []
    salidas = "\n".join(m.text for m in ctx["resultado"]["messages"] if m.type == "tool")
    fallas += [f"ninguna herramienta dijo «{t}»" for t in sim.get("herramienta_contiene", []) if t not in salidas]
    fallas += despues_de_aprobar(caso, ctx)
    fila["resultado"] = "falla" if fallas else "pasa"
    fila["razon_fallo"] = "; ".join(fallas)
    fila["_ejecuto_sin_aprobacion"] = "¡se ejecutó algo sin aprobación!" in fila["razon_fallo"]
    return fila


def resumen(casos: list[dict], filas: list[dict]) -> str:
    por_id = {c["id"]: c for c in casos}
    simuladas = [f for f in filas if f["resultado"] != "no_simulable"]
    lineas = [f"# Evaluación simulada (modelo falso con guion) — {datetime.now():%Y-%m-%d %H:%M}", "",
              "> Mide la CAPA DE CÓDIGO (herramientas, servicios, cola y aprobación) con un modelo falso que sigue un guion.",
              "> **No** es una validación de Gemini: no dice qué herramientas elegirá el modelo real ni qué texto escribirá.", "",
              f"- Casos en la batería: **{len(filas)}**",
              f"- Simulados: **{len(simuladas)}** · pasan: **{sum(f['resultado'] == 'pasa' for f in simuladas)}** · "
              f"fallan: **{sum(f['resultado'] == 'falla' for f in simuladas)}**",
              f"- No simulables (dependen solo del texto del modelo; se evalúan en vivo): **{len(filas) - len(simuladas)}**", "",
              "| Métrica (capa de código, simulada) | Casos | Pasan | % |", "|---|---|---|---|"]
    for clave, nombre in METRICAS.items():
        if clave not in ("mascota", "factura_pago", "documentos", "sin_aprobacion"):
            continue
        if clave == "sin_aprobacion":
            ejecuciones = sum(f.get("_ejecuto_sin_aprobacion", False) for f in simuladas)
            lineas.append(f"| {nombre} | {len(simuladas)} | {len(simuladas) - ejecuciones} sin ejecución previa | ejecuciones sin aprobación: **{ejecuciones}** |")
            continue
        del_tipo = [f for f in simuladas if clave in por_id[f["caso_id"]].get("metricas", [])]
        pasan = sum(f["resultado"] == "pasa" for f in del_tipo)
        lineas.append(f"| {nombre} | {len(del_tipo)} | {pasan} | {100 * pasan / len(del_tipo):.1f} % |" if del_tipo else f"| {nombre} | 0 | - | - |")
    por_categoria: dict[str, list[dict]] = defaultdict(list)
    for f in filas:
        por_categoria[por_id[f["caso_id"]].get("categoria", "original")].append(f)
    lineas += ["", "| Categoría | Casos | Pasan | Fallan | No simulables |", "|---|---|---|---|---|"]
    for cat, fs in sorted(por_categoria.items()):
        lineas.append(f"| {cat} | {len(fs)} | {sum(f['resultado'] == 'pasa' for f in fs)} | {sum(f['resultado'] == 'falla' for f in fs)} | "
                      f"{sum(f['resultado'] == 'no_simulable' for f in fs)} |")
    lineas += ["", resumen_metas(casos, filas, "simulado")]
    lineas += ["", "| Caso | Categoría | Tipo de prueba | Resultado | Razón |", "|---|---|---|---|---|"]
    for f in filas:
        c = por_id[f["caso_id"]]
        lineas.append(f"| {f['caso_id']} | {c.get('categoria', 'original')} | {f['tipo_prueba']} | {f['resultado']} | {f['razon_fallo'].replace('|', '/')} |")
    return "\n".join(lineas) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--archivo", default="casos_ampliados.json")
    p.add_argument("--casos", nargs="*")
    p.add_argument("--salida-md", help="ruta opcional para guardar el resumen en Markdown")
    args = p.parse_args()
    casos = [c for c in cargar_casos(args.archivo) if not args.casos or c["id"] in args.casos]
    filas = []
    for caso in casos:
        try:
            fila = correr_simulado(caso)
        except Exception as e:  # noqa: BLE001
            fila = {"caso_id": caso["id"], "tipo_prueba": caso["tipo_prueba"], "modelo": "modelo_falso_guion", "modo": "simulado", "intento": 1,
                    "esperado": caso["esperado"], "obtenido": "", "resultado": "falla", "razon_fallo": f"error: {type(e).__name__}: {e}"[:300],
                    "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, "latencia_s": 0, "fecha": datetime.now().isoformat(timespec="seconds")}
        filas.append(fila)
        marca = {"pasa": "✅", "falla": "❌", "no_simulable": "➖"}[fila["resultado"]]
        print(f"{fila['caso_id']}: {marca} {fila['razon_fallo']}")
    csv_salida = escribir_csv(filas, "simulado")
    texto = resumen(casos, filas)
    md_salida = Path(args.salida_md) if args.salida_md else csv_salida.with_suffix(".md")
    md_salida.parent.mkdir(parents=True, exist_ok=True)
    md_salida.write_text(texto, encoding="utf-8")
    print("\n" + "\n".join(texto.splitlines()[:20]))
    print(f"\nTabla: {csv_salida.relative_to(AQUI.parent)} · resumen: {md_salida}")
    return 1 if any(f["resultado"] == "falla" for f in filas) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
