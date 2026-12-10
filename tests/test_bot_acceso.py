"""Control de acceso en Telegram, con objetos falsos (no se conecta a Telegram ni envía nada)."""
import asyncio
from types import SimpleNamespace

from vetagent.bot import Bot
from vetagent.config import Config
from vetagent.fabrica import construir

from .ayudas import guion

PERMITIDO, INTRUSO = 111, 999


class _Chat:
    def __init__(self, id_, tipo="private"):
        # Fase final: un chat real de Telegram siempre tiene tipo (private | group | supergroup | channel). El bot ahora lo exige.
        self.id, self.enviados, self.type = id_, [], tipo

    async def send_message(self, texto, **kwargs):
        self.enviados.append(texto)

    async def send_action(self, *args):
        pass


class _Mensaje:
    def __init__(self, texto=""):
        self.text, self.respuestas, self.caption = texto, [], None

    async def reply_text(self, texto, **kwargs):
        self.respuestas.append(texto)


class _Consulta:
    def __init__(self, data):
        self.data, self.editado = data, None

    async def answer(self):
        pass

    async def edit_message_reply_markup(self, *args):
        pass

    async def edit_message_text(self, texto):
        self.editado = texto


class _AgenteEspia:
    def __init__(self):
        self.llamadas = 0

    def invoke(self, *args, **kwargs):
        self.llamadas += 1
        from langchain_core.messages import AIMessage

        return {"messages": [AIMessage("ok")]}


def _update(usuario, chat, texto="", data=None):
    return SimpleNamespace(effective_user=SimpleNamespace(id=usuario), effective_chat=_Chat(chat),
                           effective_message=_Mensaje(texto), callback_query=_Consulta(data) if data else None)


def _bot(s, permitidos=frozenset({PERMITIDO})):
    app = construir(Config(usuarios_permitidos=permitidos), llm=guion("nada"), servicios=s)
    app.agente = _AgenteEspia()
    return Bot(app)


def test_un_usuario_no_autorizado_no_llega_al_agente(s):
    bot = _bot(s)
    u = _update(INTRUSO, INTRUSO, "Luna pagó")
    asyncio.run(bot.texto(u, None))
    assert bot.app.agente.llamadas == 0 and u.effective_message.respuestas == ["Este asistente es privado."]


def test_sin_lista_de_permitidos_nadie_es_atendido(s):
    bot = _bot(s, permitidos=frozenset())
    u = _update(PERMITIDO, PERMITIDO, "Hola")
    asyncio.run(bot.texto(u, None))
    assert bot.app.agente.llamadas == 0 and "Tu ID de Telegram" in u.effective_message.respuestas[0]


def test_un_intruso_no_puede_aprobar_aunque_conozca_el_id(s):
    bot = _bot(s)
    resumen, datos = s.preparar_pago(4, "efectivo")
    accion = bot.app.cola.proponer(PERMITIDO, "pago", resumen, datos)
    asyncio.run(bot.boton(_update(INTRUSO, PERMITIDO, data=f"ok:{accion.id}"), None))  # incluso dentro del mismo chat (grupo)
    assert accion.estado == "pendiente" and s.conta.pagos == []


def test_un_usuario_autorizado_no_aprueba_propuestas_de_otro_chat(s):
    bot = _bot(s, permitidos=frozenset({PERMITIDO, 222}))
    resumen, datos = s.preparar_pago(4, "efectivo")
    accion = bot.app.cola.proponer(PERMITIDO, "pago", resumen, datos)
    u = _update(222, 222, data=f"ok:{accion.id}")
    asyncio.run(bot.boton(u, None))
    assert accion.estado == "pendiente" and s.conta.pagos == []
    assert "no existe" in u.effective_chat.enviados[0]


def test_el_usuario_autorizado_en_su_chat_si_aprueba(s):
    bot = _bot(s)
    resumen, datos = s.preparar_pago(4, "efectivo")
    accion = bot.app.cola.proponer(PERMITIDO, "pago", resumen, datos)
    u = _update(PERMITIDO, PERMITIDO, data=f"ok:{accion.id}")
    asyncio.run(bot.boton(u, None))
    assert accion.estado == "hecha" and len(s.conta.pagos) == 1
    assert "✅ Hecho" in u.callback_query.editado
