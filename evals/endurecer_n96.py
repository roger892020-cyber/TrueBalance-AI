"""Endurece la verificación EN VIVO de N96 (2026-12-09). PENDIENTE DE REVISIÓN Y APROBACIÓN DE FABIÁN.

    python evals/endurecer_n96.py      (idempotente)

Falso positivo: en resultados-20261209-131526.csv, N96 #2 «pasó» aunque Gemini respondió «He preparado la propuesta…
usando su última factura como base» sin que existiera ninguna propuesta. respuesta_pregunta solo exige un «?».

No cambia lo esperado de N96 (mensaje, esperado, sin_propuestas, respuesta_pregunta, métricas, criterio_exito): AGREGA
- «pregunta_por»: la respuesta del modelo debe preguntar por los servicios y por la fecha (criterio_exito ya lo pedía);
- una nota con la fecha y el motivo. La contradicción «afirma una propuesta inexistente» la comprueba evaluar.py para
  todos los casos en vivo (no hace falta un campo).
"""
from __future__ import annotations

import json
from pathlib import Path

ARCHIVO = Path(__file__).parent / "casos_ampliados.json"
PREGUNTA_POR = [["servicio", "tratamiento", "procedimiento", "qué le hic", "qué se le hizo"],
                ["fecha", "cuándo", "cuando", "qué día"]]


def aplicar() -> bool:
    raw = ARCHIVO.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    casos = json.loads(raw)
    [n96] = [c for c in casos if c["id"] == "N96"]
    if n96.get("pregunta_por") == PREGUNTA_POR:
        return False
    if "pregunta_por" in n96 or not (n96.get("sin_propuestas") and n96.get("respuesta_pregunta")):
        raise SystemExit("✖ N96 no tiene la definición esperada: no se toca nada.")
    n96["pregunta_por"] = PREGUNTA_POR
    n96["cambio_verificacion"] = {
        "fecha": "2026-12-09", "estado": "pendiente de revisión y aprobación de Fabián",
        "falso_positivo": "resultados-20261209-131526.csv, intento 2: «He preparado la propuesta… usando su última factura como base» "
                          "sin propuesta en la cola; el evaluador anterior lo aprobó porque solo buscaba un «?»",
        "agregado": "pregunta_por (servicios y fecha); evaluar.py además reprueba en vivo toda respuesta del modelo que afirme una "
                    "propuesta inexistente, una ejecución que no ocurrió o un id de propuesta inventado",
        "nota_simulacion": "Con P2 el código sí bloquea la copia de la última factura sin indicación de la Dra.; el caso sigue sin "
                           "simulación porque lo que se mide es la respuesta del modelo"}
    texto = "[" + nl + ("," + nl).join("  " + json.dumps(c, ensure_ascii=False) for c in casos) + nl + "]" + nl
    ARCHIVO.write_bytes(texto.encode("utf-8"))
    return True


if __name__ == "__main__":
    print("✅ N96: verificación en vivo endurecida." if aplicar() else "Sin cambios: ya estaba aplicado.")
