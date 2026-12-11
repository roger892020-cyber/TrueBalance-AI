"""Fase Supabase (2026-12-10): MODO=supabase (híbrido), credenciales, documentos PDF, separación de la demo, aprobaciones,
Telegram y QuickBooks. Todo con un Supabase FALSO en memoria (tests/supabase_falso.py): nada se conecta a la nube."""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
from pathlib import Path

import pytest

from vetagent import fabrica
from vetagent.adaptadores.memoria import CarteroArchivo, ContabilidadEnMemoria
from vetagent.adaptadores.supabase_repo import (DocumentosSupabase, ErrorSupabase, MascotasSupabase, clave_contable_demo,
                                                clave_contable_qbo, validar_credenciales)
from vetagent.agente import preguntar
from vetagent.bot import Bot
from vetagent.config import Config
from vetagent.modelos import Documento
from vetagent.pdf_simple import pdf_de_texto

from .ayudas import HOY, guion, mensajes_de_herramienta
from .supabase_falso import SupabaseFalso
from .test_bot_acceso import _AgenteEspia, _update

RAIZ = Path(__file__).resolve().parents[1]
URL = "https://proyecto-falso.supabase.co"


def _jwt(rol: str) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'HS256'})}.{b64({'role': rol, 'iss': 'supabase'})}.firma-falsa"


SECRETA = "sb_secret_" + "x" * 30
CONFIG = Config(modo="supabase", supabase_url=URL, supabase_key=SECRETA)


def _servicios(sb=None, **kw):
    return fabrica.servicios_supabase(CONFIG, sb=sb or SupabaseFalso(), cartero=CarteroArchivo(None), hoy=lambda: HOY, **kw)


def _app(sb=None, llm=None, config=CONFIG, permitidos=frozenset({111})):
    s = _servicios(sb)
    from dataclasses import replace

    return fabrica.construir(replace(config, usuarios_permitidos=permitidos), llm=llm or guion("ok"), servicios=s), s


# ── Credenciales y configuración ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url,clave", [(URL, SECRETA), (URL, _jwt("service_role"))])
def test_acepta_solo_claves_de_servidor(url, clave):
    validar_credenciales(url, clave)


@pytest.mark.parametrize("url,clave,texto", [
    ("", "", "Faltan"), (URL, "", "Faltan"), ("", SECRETA, "Faltan"),
    ("http://proyecto.supabase.co", SECRETA, "https"),
    (URL, "sb_publishable_" + "y" * 30, "PUBLICABLE"),
    (URL, _jwt("anon"), "anon"), (URL, _jwt("authenticated"), "authenticated"),
    (URL, "cualquier-cosa-123", "no parece"),
])
def test_rechaza_credenciales_ausentes_o_publicas_sin_mostrarlas(url, clave, texto):
    with pytest.raises(ErrorSupabase) as e:
        validar_credenciales(url, clave)
    assert texto in str(e.value) and (not clave or clave not in str(e.value))


def test_faltantes_y_modos():
    assert {"SUPABASE_URL", "SUPABASE_KEY"} <= set(Config(modo="supabase").faltantes("consola"))
    assert not {"QBO_CLIENT_ID", "QBO_CLIENT_SECRET"} & set(Config(modo="supabase").faltantes("consola"))  # no exige QuickBooks
    assert any("MODO válido" in f for f in Config(modo="supabse").faltantes("consola"))


def test_un_modo_mal_escrito_no_cae_en_silencio_en_otro():
    with pytest.raises(SystemExit, match="MODO='supabse' no existe"):
        fabrica.construir(Config(modo="supabse"), llm=guion("x"))


def test_modo_supabase_sin_credenciales_no_arranca_ni_muestra_valores():
    with pytest.raises(SystemExit, match="MODO=supabase: Faltan"):
        fabrica.servicios_supabase(Config(modo="supabase"))
    with pytest.raises(SystemExit) as e:
        fabrica.servicios_supabase(Config(modo="supabase", supabase_url=URL, supabase_key=_jwt("anon")))
    assert "anon" in str(e.value) and _jwt("anon") not in str(e.value)


def test_persistencia_supabase_con_clave_publica_no_arranca():
    with pytest.raises(SystemExit, match="PERSISTENCIA=supabase"):
        fabrica.almacen_para(Config(persistencia="supabase", supabase_url=URL, supabase_key=_jwt("anon")))


# ── Consultas de dueños y mascotas, y separación de la demo ──────────────────────────────────────────────────────
def test_consulta_duenos_y_mascotas_desde_supabase():
    s = _servicios()
    [toby] = s.buscar_mascotas("Toby")
    assert toby.dueno.nombre_completo == "Laura Gómez" and toby.dueno.qbo_customer_id == "C1"
    assert len(s.buscar_mascotas("Luna")) == 2  # la ambigüedad se conserva
    assert [f.total for f in s.facturas_de_mascota(toby)][:1] == [165.0]  # facturas de la contabilidad de DEMOSTRACIÓN


def test_el_modo_hibrido_nunca_usa_quickbooks_ni_smtp():
    s = fabrica.servicios_supabase(Config(modo="supabase", supabase_url=URL, supabase_key=SECRETA, enviar_correos=True,
                                          correo_prueba="a@b.com"), sb=SupabaseFalso())
    assert isinstance(s.conta, ContabilidadEnMemoria) and isinstance(s.cartero, CarteroArchivo)


def test_si_supabase_tiene_otra_persona_con_el_id_de_un_dueno_demo_no_arranca():
    sb = SupabaseFalso()
    sb.tablas["duenos"][0].update(nombre="Otra", apellido="Persona", email="otra@ejemplo.com")
    with pytest.raises(SystemExit, match=r"dueños con id \[1\] no coinciden"):
        _servicios(sb)


def test_un_dueno_nuevo_no_hereda_facturas_de_la_demo():
    sb = SupabaseFalso()
    sb.tablas["duenos"].append({"id": 99, "nombre": "Nuevo", "apellido": "Cliente", "email": "nuevo@ejemplo.com"})
    sb.tablas["mascotas"].append({"id": 99, "dueno_id": 99, "nombre": "Kira", "especie": "gato", "alias": []})
    s = _servicios(sb)
    [kira] = s.buscar_mascotas("Kira")
    assert kira.dueno.qbo_customer_id == "C99" and s.facturas_de_mascota(kira) == []


def test_ningun_dueno_queda_con_identificador_contable_vacio():
    """Antes, dos dueños sin qbo_customer_id compartían «» y sus facturas se habrían mezclado (MODO=real)."""
    assert clave_contable_qbo({"id": 3}) == "sin-qbo-3" != clave_contable_qbo({"id": 4})
    assert clave_contable_qbo({"id": 3, "qbo_customer_id": "58"}) == "58"
    assert clave_contable_demo({"id": "7"}) == "C7"


def test_la_cache_de_mascotas_evita_consultas_repetidas_y_caduca(monkeypatch):
    import vetagent.adaptadores.supabase_repo as repo

    ahora = [0.0]
    monkeypatch.setattr(repo, "time", type("Reloj", (), {"monotonic": staticmethod(lambda: ahora[0])}))
    sb = SupabaseFalso()
    m = MascotasSupabase(sb, ttl=30)
    m.todas()
    ahora[0] = 10.0
    m.todas()  # t=10: usa la caché
    assert sb.operaciones.count(("select", "mascotas")) == 1
    ahora[0] = 40.0
    m.todas()  # t=40: caducó (30 s) → vuelve a consultar
    assert sb.operaciones.count(("select", "mascotas")) == 2
    assert sb.escrituras() == []  # consultar nunca escribe


# ── Documentos PDF ───────────────────────────────────────────────────────────────────────────────────────────────
PDF = pdf_de_texto(["INFORME MEDICO - DATOS DE EJEMPLO", "Paciente: Toby Gomez"])


def test_guardar_un_pdf_espera_la_aprobacion_y_queda_persistido():
    sb = SupabaseFalso()
    app, s = _app(sb)
    archivo_id = s.recibir_archivo("informe.pdf", PDF, chat_id=111)
    resumen, datos = s.preparar_guardado(1, archivo_id, "informe_medico", "2026-12-01", chat_id=111)
    accion = app.cola.proponer(111, "documento", resumen, datos, usuario_id=111)
    assert sb.subidas == [] and sb.tablas["documentos"] == []  # nada se sube antes del ✅
    assert app.cola.aprobar(accion.id, 111, 111).estado == "hecha"
    [(ruta, opciones)] = sb.subidas
    assert ruta.startswith("mascota-1/informe_medico/2026-12-01-") and opciones["upsert"] == "false"
    [fila] = sb.tablas["documentos"]
    assert fila["mascota_id"] == 1 and fila["archivo"] == ruta
    # tras «reiniciar» (servicios nuevos sobre el mismo Supabase) el documento sigue ahí y se lee igual
    s2 = _servicios(sb)
    [doc] = s2.docs.de_mascota(1)
    assert s2.docs.leer(doc) == PDF


def test_no_se_repite_ni_se_sobrescribe_un_documento():
    sb = SupabaseFalso()
    app, s = _app(sb)
    rechazos = []
    for _ in range(2):
        archivo_id = s.recibir_archivo("informe.pdf", PDF, chat_id=111)
        try:
            resumen, datos = s.preparar_guardado(1, archivo_id, "informe_medico", "2026-12-01", chat_id=111)
            app.cola.aprobar(app.cola.proponer(111, "documento", resumen, datos, usuario_id=111).id, 111, 111)
        except Exception as e:  # noqa: BLE001 — la 2.ª vez la regla de negocio lo frena ANTES de subir nada
            rechazos.append(getattr(e, "codigo", type(e).__name__))
    assert rechazos == ["documento_duplicado"]
    assert len(sb.tablas["documentos"]) == 1 and len(sb.subidas) == 1


@pytest.mark.parametrize("contenido,codigo", [(b"<html>no soy un pdf</html>", "pdf_invalido"), (b"", "pdf_invalido"),
                                              (b"%PDF-" + b"0" * 2048, "pdf_demasiado_grande")])
def test_solo_se_suben_pdf_validos_y_dentro_del_limite(contenido, codigo):
    sb = SupabaseFalso()
    s = _servicios(sb)
    docs = DocumentosSupabase(sb, "documentos", max_bytes=1024)
    [toby] = s.buscar_mascotas("Toby")
    with pytest.raises(ErrorSupabase) as e:
        docs.guardar(toby, "informe_medico", "2026-12-01", "x.pdf", contenido)
    assert e.value.codigo == codigo and sb.subidas == [] and sb.tablas["documentos"] == []


@pytest.mark.parametrize("archivo", ["mascota-2/informe_medico/2026-11-20.pdf",   # carpeta de OTRA mascota
                                     "mascota-1/../mascota-2/informe_medico/2026-11-20.pdf",
                                     "mascota-1/informe_medico/2026-11-20.exe", "/etc/passwd", ""])
def test_no_se_lee_un_documento_fuera_de_la_carpeta_de_su_mascota(archivo):
    sb = SupabaseFalso()
    with pytest.raises(ErrorSupabase):
        DocumentosSupabase(sb, "documentos").leer(Documento(1, "informe_medico", "2026-11-20", "x", archivo))
    assert ("download", "documentos") not in sb.operaciones


def test_un_pdf_solo_lo_guarda_el_chat_que_lo_envio():
    sb = SupabaseFalso()
    _, s = _app(sb)
    archivo_id = s.recibir_archivo("informe.pdf", PDF, chat_id=111)
    from vetagent.aprobaciones import ErrorNegocio

    with pytest.raises(ErrorNegocio):
        s.preparar_guardado(1, archivo_id, "informe_medico", "2026-12-01", chat_id=222)
    assert sb.subidas == []


# ── Errores ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_un_fallo_de_supabase_llega_como_explicacion_sin_secretos():
    sb = SupabaseFalso()
    app, _ = _app(sb, llm=guion(("buscar_mascota", {"nombre": "Toby"}), "No pude consultar."))
    sb.fallar.add("mascotas")
    [salida] = mensajes_de_herramienta(preguntar(app.agente, 111, "¿De quién es Toby?", usuario_id=111))
    assert salida.startswith("ERROR: un servicio externo no respondió") and SECRETA not in salida and URL not in salida


def test_sin_tabla_duenos_el_modo_hibrido_no_arranca():
    sb = SupabaseFalso()
    sb.fallar.add("duenos")
    with pytest.raises(SystemExit, match="no se pudo leer la tabla duenos"):
        _servicios(sb)


def test_si_storage_falla_al_subir_no_queda_registro_y_no_se_reintenta():
    sb = SupabaseFalso()
    app, s = _app(sb)
    archivo_id = s.recibir_archivo("informe.pdf", PDF, chat_id=111)
    resumen, datos = s.preparar_guardado(1, archivo_id, "informe_medico", "2026-12-01", chat_id=111)
    accion = app.cola.proponer(111, "documento", resumen, datos, usuario_id=111)
    sb.fallar.add("storage")
    resultado = app.cola.aprobar(accion.id, 111, 111)
    assert resultado.estado in ("fallo", "desconocido") and sb.tablas["documentos"] == []
    assert sb.operaciones.count(("upload", "documentos")) == 1  # un solo intento


# ── Agente: sin SQL, mismas herramientas, aprobaciones intactas ─────────────────────────────────────────────────
def test_el_modelo_tiene_las_mismas_herramientas_que_en_la_demo_y_ninguna_acepta_sql(s):
    app_demo = fabrica.construir(Config(), llm=guion("x"), servicios=s)
    app_sb, _ = _app()
    nombres = lambda app: sorted(h.name for h in app.herramientas.lista())  # noqa: E731
    assert nombres(app_sb) == nombres(app_demo)
    for h in app_sb.herramientas.lista():
        assert not {"sql", "query", "consulta", "tabla", "table"} & set(h.args), h.name


def test_las_escrituras_en_supabase_solo_ocurren_con_el_clic():
    sb = SupabaseFalso()
    app, s = _app(sb, llm=guion(("correos_nuevos", {}),
                                ("proponer_respuesta_correo", {"correo_id": 1, "texto": "Le enviamos la factura."}), "Listo"))
    preguntar(app.agente, 111, "Atiende los correos", usuario_id=111, alcance="correos")
    assert [o for o in sb.escrituras() if o[1] == "correos"] == []  # proponer no escribe
    [accion] = app.cola.pendientes(111)
    app.cola.aprobar(accion.id, 111, 111)
    assert next(c for c in sb.tablas["correos"] if c["id"] == 1)["estado"] == "respondido"


# ── Telegram y QuickBooks ────────────────────────────────────────────────────────────────────────────────────────
def test_por_telegram_un_intruso_no_llega_a_los_datos_de_supabase():
    sb = SupabaseFalso()
    app, _ = _app(sb)
    app.agente = _AgenteEspia()
    sb.operaciones.clear()
    u = _update(999, 999, "¿De quién es Toby?")
    asyncio.run(Bot(app).texto(u, None))
    assert app.agente.llamadas == 0 and u.effective_message.respuestas == ["Este asistente es privado."]
    assert sb.operaciones == []  # ni una lectura


def test_compatible_con_las_consultas_de_solo_lectura_a_quickbooks(tmp_path, monkeypatch):
    from .test_qbo_consultas import QboFalso

    qbo = QboFalso(tmp_path)
    monkeypatch.setattr(fabrica, "consultas_qbo", lambda config: qbo)
    app, s = _app(llm=guion(("consultar_facturas_quickbooks", {"limite": 2}), "Listo"))
    [salida] = mensajes_de_herramienta(preguntar(app.agente, 111, "Facturas pendientes de QuickBooks", usuario_id=111))
    assert "QuickBooks Online Sandbox" in salida and qbo.llamadas == 1
    assert isinstance(s.conta, ContabilidadEnMemoria)  # la contabilidad de la clínica sigue siendo la de demostración


# ── Scripts ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _script(nombre):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "scripts" / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_sembrar_solo_supabase_no_toca_quickbooks_y_es_idempotente(monkeypatch, capsys):
    import vetagent.adaptadores.qbo as qbo_mod

    monkeypatch.setattr(qbo_mod, "QuickBooksSandbox", lambda *a, **k: pytest.fail("no debe usar QuickBooks"))
    sembrar = _script("sembrar")
    sb = SupabaseFalso(sembrado=False)
    for _ in range(2):
        assert sembrar.main(["--solo-supabase", "--confirmar", "CARGAR-FICTICIOS-also"], CONFIG, sb) == 0
    assert len(sb.tablas["duenos"]) == 6 and len(sb.tablas["mascotas"]) == 7 and len(sb.tablas["correos"]) >= 1
    assert len(sb.tablas["documentos"]) == 7 and all(d.get("qbo_customer_id") is None for d in sb.tablas["duenos"])
    assert "QuickBooks no se tocó" in capsys.readouterr().out
    fabrica.verificar_identidad(MascotasSupabase(sb))  # lo sembrado coincide con la demo


def test_verificar_sin_conectar_no_muestra_la_clave(capsys):
    verificar = _script("supabase_verificar")
    assert verificar.main([], CONFIG) == 0
    salida = capsys.readouterr().out
    assert SECRETA not in salida and "proyecto-falso" not in salida and "secret key" in salida


def test_verificar_conectando_es_de_solo_lectura_y_detecta_un_bucket_publico(capsys):
    verificar = _script("supabase_verificar")
    sb = SupabaseFalso()
    assert verificar.main(["--conectar"], CONFIG, sb) == 0
    assert sb.escrituras() == [] and "listo para MODO=supabase" in capsys.readouterr().out
    sb.bucket_publico = True
    assert verificar.main(["--conectar"], CONFIG, sb) == 1
    assert "PÚBLICO" in capsys.readouterr().out


def test_la_migracion_no_es_destructiva():
    sql = (RAIZ / "supabase" / "migraciones" / "001_seguridad_e_indices.sql").read_text(encoding="utf-8").lower()
    codigo = "\n".join(l.split("--")[0] for l in sql.splitlines())
    for prohibido in ("drop ", "delete ", "truncate", "alter column"):
        assert prohibido not in codigo, prohibido
    assert "revoke all on table" in codigo and "public = false" in codigo and "application/pdf" in codigo


# ── Permisos de la base (proyecto con la concesión automática de permisos DESACTIVADA) ───────────────────────────────
def _sin_comentarios(sql: str) -> str:
    return "\n".join(l.split("--")[0] for l in sql.lower().splitlines())


MIGRACION = _sin_comentarios((RAIZ / "supabase" / "migraciones" / "001_seguridad_e_indices.sql").read_text(encoding="utf-8"))
VERIFICACION = _sin_comentarios((RAIZ / "supabase" / "verificar_seguridad.sql").read_text(encoding="utf-8"))
# Lo que exige cada operación de supabase-py en Postgres (SELECT porque pide la fila de vuelta: return=representation).
NECESITA = {"select": {"select"}, "insert": {"insert", "select"}, "update": {"update", "select"},
            "upsert": {"insert", "update", "select"}, "delete": {"delete"}}


def _permisos_de_la_migracion() -> dict[str, set[str]]:
    import re

    return {tabla: {p.strip() for p in permisos.split(",")}
            for tabla, permisos in re.findall(r"\('(\w+)',\s*'([a-z, ]+)'\)", MIGRACION)}


def _operaciones_del_codigo() -> dict[str, set[str]]:
    """Todas las llamadas «table("x")….op(» del bot, la persistencia y los scripts que usan Supabase."""
    import re

    usadas: dict[str, set[str]] = {}
    for ruta in ("src/vetagent/adaptadores/supabase_repo.py", "src/vetagent/persistencia.py",
                 "scripts/sembrar.py", "scripts/supabase_verificar.py"):
        for linea in (RAIZ / ruta).read_text(encoding="utf-8").splitlines():
            for tabla, resto in re.findall(r'\.table\("(\w+)"\)(.*)', linea):
                for op in re.findall(r"\.(select|insert|update|upsert|delete)\(", resto):
                    usadas.setdefault(tabla, set()).update(NECESITA[op])
    return usadas


def test_service_role_recibe_exactamente_lo_que_usa_el_codigo_y_nunca_borrar():
    permisos, usadas = _permisos_de_la_migracion(), _operaciones_del_codigo()
    assert set(permisos) == {"duenos", "mascotas", "documentos", "correos", "propuestas", "auditoria"}
    assert set(usadas) <= set(permisos)
    for tabla, necesarios in usadas.items():
        assert necesarios == permisos[tabla], (tabla, necesarios, permisos[tabla])  # ni de menos (42501) ni de más
    assert not any({"delete", "truncate", "references", "trigger", "all"} & p for p in permisos.values())
    assert "grant usage on schema public to service_role" in MIGRACION
    assert "grant usage on sequence" in MIGRACION and "documentos_id_seq" in MIGRACION and "auditoria_n_seq" in MIGRACION


def test_la_migracion_no_da_nada_a_las_claves_publicas_ni_crea_politicas():
    import re

    assert "revoke all on table public.%i from anon, authenticated, service_role" in MIGRACION
    assert "revoke all on sequence public.%i from anon, authenticated, service_role" in MIGRACION
    assert not re.search(r"grant[^;]*\bto\b[^;]*\b(anon|authenticated|public)\b", MIGRACION)
    assert "create policy" not in MIGRACION and "disable row level security" not in MIGRACION
    assert "enable row level security" in MIGRACION
    # el revoke y el grant van en el mismo bloque «do $$ … $$» (atómico): nunca queda la tabla a medias
    bloque = MIGRACION[MIGRACION.index("do $$\ndeclare"):]
    assert bloque.index("revoke all on table") < bloque.index("grant %s on table") < bloque.index("end $$")


def test_el_esquema_y_la_migracion_coinciden_en_el_bucket_y_los_pdf():
    esquema = _sin_comentarios((RAIZ / "supabase" / "esquema.sql").read_text(encoding="utf-8"))
    for sql in (esquema, MIGRACION):
        assert "'documentos', 'documentos', false, 10485760, array['application/pdf']" in sql
    assert Config().pdf_max_mb * 1024 * 1024 == 10485760  # el límite del código es el mismo que el del bucket
    assert "check (tipo in ('informe_medico', 'factura'))" in esquema and "archivo text not null unique" in esquema
    assert "(informe_medico|factura)" in MIGRACION and "\\.pdf$" in MIGRACION
    assert "create policy" not in esquema and "grant " not in esquema  # los permisos los da solo la migración 001


def test_la_verificacion_es_de_solo_lectura_y_cubre_lo_pedido():
    import re

    sin_textos = re.sub(r"'[^']*'", "''", VERIFICACION)  # los nombres de permisos entre comillas son datos, no órdenes
    assert sin_textos.strip().startswith("with") and sin_textos.count(";") == 1  # una sola consulta
    assert not re.search(r"\b(insert|update|delete|drop|alter|create|grant|revoke|truncate|execute|do)\b", sin_textos)
    for texto in ("relrowsecurity", "has_table_privilege('anon'", "has_table_privilege('authenticated'",
                  "has_table_privilege('service_role'", "has_sequence_privilege('service_role'", "rolbypassrls",
                  "not public from bucket", "file_size_limit = 10485760", "array['application/pdf']", "pg_policies"):
        assert texto in VERIFICACION, texto


def test_sin_permisos_en_la_base_el_bot_no_arranca_y_explica_que_falta_la_migracion():
    sb = SupabaseFalso()
    sb.denegar = {"duenos", "mascotas"}
    with pytest.raises(SystemExit) as error:
        _servicios(sb)
    assert "42501" in str(error.value) and "001_seguridad_e_indices.sql" in str(error.value) and SECRETA not in str(error.value)


def test_verificar_conectando_explica_un_permiso_denegado(capsys):
    verificar = _script("supabase_verificar")
    sb = SupabaseFalso()
    sb.denegar = {"duenos", "documentos"}
    assert verificar.main(["--conectar"], CONFIG, sb) == 1
    salida = capsys.readouterr().out
    assert "tabla duenos: no se pudo leer (permiso denegado (42501)" in salida and "001_seguridad_e_indices.sql" in salida
    assert SECRETA not in salida and sb.escrituras() == []


def test_la_clave_sb_secret_se_envia_como_apikey_y_bearer_sin_conectar():
    """supabase-py 2.24 acepta las claves nuevas (no exige formato JWT) y las manda en «apikey» y «Authorization»;
    el API Gateway de Supabase las cambia por un JWT con rol service_role. Construir el cliente no hace peticiones."""
    from vetagent.adaptadores.supabase_repo import cliente

    c = cliente(CONFIG)
    assert c.options.headers["apiKey"] == SECRETA and c.options.headers["Authorization"] == f"Bearer {SECRETA}"
