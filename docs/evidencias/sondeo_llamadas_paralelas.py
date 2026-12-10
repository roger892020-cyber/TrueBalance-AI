from datetime import date
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.agente import preguntar
from vetagent.config import Config
from vetagent.fabrica import construir, servicios_demo
class F(GenericFakeChatModel):
    def bind_tools(self, tools, **kw): return self
fallos = 0
for i in range(30):
    s = servicios_demo(Config(), cartero=CarteroArchivo(None), hoy=lambda: date(2026,12,4))
    guion = iter([AIMessage("", tool_calls=[{"name": "proponer_pago", "args": {"mascota_id": 2, "metodo": "transferencia"}, "id": "a", "type": "tool_call"},
                                            {"name": "proponer_envio_documentos", "args": {"factura_id": "103"}, "id": "b", "type": "tool_call"}]), AIMessage("listo")])
    app = construir(Config(), llm=F(messages=guion), servicios=s)
    r = preguntar(app.agente, 1, "Luna Pérez pagó")
    if any(m.type == "tool" and m.text.startswith("ERROR") for m in r["messages"]): fallos += 1
print(f"pago+envío en el MISMO mensaje (llamadas paralelas): envío rechazado en {fallos}/30 corridas")
