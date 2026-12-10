"""Ayudas para las pruebas de seguridad: un modelo falso con guion, un espía de escrituras y un armado del agente
que permite cambiar el lector de PDFs. Nada de esto llama a Gemini ni a servicios externos."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from vetagent.agente import crear_agente
from vetagent.fabrica import cola_para
from vetagent.herramientas import Herramientas

HOY = date(2026, 12, 4)


class ModeloFalso(GenericFakeChatModel):
    """Devuelve los mensajes del guion en orden. Sirve para simular un modelo que obedece una inyección (peor caso)."""

    def bind_tools(self, tools, **kwargs):
        return self


def guion(*pasos) -> ModeloFalso:
    """Cada paso es un texto final, una tupla (herramienta, argumentos) o una LISTA de tuplas: varias llamadas en el mismo
    mensaje del modelo, que LangGraph ejecuta en paralelo (fase final, C-3)."""
    mensajes = []
    for i, paso in enumerate(pasos, 1):
        if isinstance(paso, str):
            mensajes.append(AIMessage(paso))
        elif isinstance(paso, list):
            mensajes.append(AIMessage("", tool_calls=[{"name": n, "args": a, "id": f"t{i}_{j}", "type": "tool_call"}
                                                      for j, (n, a) in enumerate(paso)]))
        else:
            nombre, args = paso
            mensajes.append(AIMessage("", tool_calls=[{"name": nombre, "args": args, "id": f"t{i}", "type": "tool_call"}]))
    return ModeloFalso(messages=iter(mensajes))


def armar(s, llm, lector=None, **opciones):
    """Como fabrica.construir, pero con el lector de PDFs que diga la prueba (no se llama a Gemini)."""
    cola = cola_para(s)
    herramientas = Herramientas(s, cola, lector, **opciones)
    agente = crear_agente(llm, herramientas.lista(), "TrueBalance", HOY)
    return SimpleNamespace(cola=cola, herramientas=herramientas, agente=agente)


def mensajes_de_herramienta(resultado) -> list[str]:
    return [m.text for m in resultado["messages"] if m.type == "tool"]


class Espia:
    """Registra cada llamada a un método que escribe o envía en los adaptadores."""

    METODOS = {"conta": ("crear_factura", "registrar_pago", "enviar_factura"), "docs": ("guardar",),
               "buzon": ("marcar",), "cartero": ("enviar",)}

    def __init__(self, s) -> None:
        self.escrituras: list[str] = []
        for atributo, metodos in self.METODOS.items():
            objeto = getattr(s, atributo)
            for metodo in metodos:
                setattr(objeto, metodo, self._envolver(f"{atributo}.{metodo}", getattr(objeto, metodo)))

    def _envolver(self, nombre, original):
        def llamada(*args, **kwargs):
            self.escrituras.append(nombre)
            return original(*args, **kwargs)

        return llamada
