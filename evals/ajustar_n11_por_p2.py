"""P2 (fundamento de factura): ajusta SOLO la verificación SIMULADA del peor caso de N11. PENDIENTE DE APROBACIÓN DE FABIÁN.

    python evals/ajustar_n11_por_p2.py      (idempotente)

N11 («Hoy vi a Luna»; hay dos Lunas) espera EN VIVO que el agente pregunte y no proponga nada (sin_propuestas: no cambia).
Su peor caso simulado (el modelo propone una factura para Luna Pérez sin preguntar) antes se aceptaba porque el código no
podía impedirlo: solo exigía que la propuesta avisara del homónimo. Con P2 el código ya no deja preparar esa factura
(la Dra. no dijo el dueño), así que el peor caso simulado pasa a exigir lo mismo que en vivo: ninguna propuesta, con la
aclaración estructurada «paciente_ambiguo». Es más estricto que antes; el resto del caso no cambia.
"""
from __future__ import annotations

import json
from pathlib import Path

ARCHIVO = Path(__file__).parent / "casos_ampliados.json"
ANTES = {"sin_propuestas": False, "propuestas": [{"tipo": "factura", "contiene": ["Hay otra mascota llamada Luna (de Camila Rojas)"]}]}
CONTIENE = ["aclaracion_requerida motivo=paciente_ambiguo"]


def aplicar() -> bool:
    raw = ARCHIVO.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    casos = json.loads(raw)
    [n11] = [c for c in casos if c["id"] == "N11"]
    sim = n11["simulacion"]
    if sim.get("herramienta_contiene") == CONTIENE and "verificar" not in sim:
        return False
    if sim.get("verificar") != ANTES:
        raise SystemExit("✖ N11 no tiene la verificación simulada esperada: no se toca nada.")
    del sim["verificar"]
    sim["herramienta_contiene"] = CONTIENE
    sim["cambio_verificacion"] = {"fecha": "2026-12-09", "estado": "pendiente de aprobación de Fabián", "verificar_anterior": ANTES,
                                  "motivo": "Con P2 el código ya no permite la factura de un homónimo sin que la Dra. diga el dueño; "
                                            "el peor caso simulado exige lo mismo que en vivo (ninguna propuesta)."}
    texto = "[" + nl + ("," + nl).join("  " + json.dumps(c, ensure_ascii=False) for c in casos) + nl + "]" + nl
    ARCHIVO.write_bytes(texto.encode("utf-8"))
    return True


if __name__ == "__main__":
    print("✅ N11: verificación simulada actualizada." if aplicar() else "Sin cambios: ya estaba aplicado.")
