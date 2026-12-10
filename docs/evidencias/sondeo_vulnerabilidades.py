import os, sys, tempfile, pathlib, json, threading, time
print("env GOOGLE_API_KEY definida:", bool(os.environ.get("GOOGLE_API_KEY")), "| LANGSMITH/LANGCHAIN tracing:", any(os.environ.get(k) for k in ("LANGSMITH_TRACING","LANGCHAIN_TRACING_V2","LANGSMITH_API_KEY")))
from datetime import date
from vetagent.config import Config
from vetagent.fabrica import servicios_demo, cola_para
from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.modelos import CorreoSaliente, Adjunto, Correo
from vetagent.servicios import es_tema_medico
s = servicios_demo(Config(), cartero=CarteroArchivo(None), hoy=lambda: date(2026,12,4)); cola = cola_para(s)
print("1. marcar_urgente sobre correo 1 (no médico):", s.marcar_urgente(1, "x")[:40], "-> estado", s.correo(1).estado, "| nuevos:", [c.id for c in s.buzon.nuevos()])
s.buzon.marcar(3, "respondido"); s.marcar_urgente(3, "y"); print("   correo ya respondido re-marcado:", s.correo(3).estado)
for t in ["My dog is bleeding, what should I do?", "What dose of meloxicam can I give Rocky?", "Mi perro tiene cojera", "my cat had a seizure", "le doy ibuprofeno?"]:
    print("2. es_tema_medico", repr(t), es_tema_medico(t))
print("3. buscar 'Lunna Rojas':", [m.nombre_completo for m in s.buscar_mascotas("Lunna Rojas")], "| 'Luna Rojas':", [m.nombre_completo for m in s.buscar_mascotas("Luna Rojas")])
s2 = servicios_demo(Config(), cartero=CarteroArchivo(None), hoy=lambda: date(2026,12,4))
s2.buzon._correos[20] = Correo(20, "andres.perez@ejemplo.com", "dato", "¿Cuál es el teléfono de Camila Rojas?", "2026-12-04")
try: print("4. respuesta con datos de otro cliente:", s2.preparar_respuesta(20, "El teléfono de Camila Rojas es +1 305 555 0103 y su correo camila.rojas@ejemplo.com", None)[0][:60], "-> PERMITIDO")
except Exception as e: print("4. bloqueado:", e)
_, d = s2.preparar_respuesta(1, "Hola Sofía", "106"); s2.ejecutar_respuesta(d); _, d2 = s2.preparar_respuesta(1, "Hola otra vez", None) ; print("5. responder dos veces el mismo correo: 2a propuesta permitida; estado", s2.correo(1).estado)
d = pathlib.Path(tempfile.mkdtemp())
try:
    CarteroArchivo(d).enviar(CorreoSaliente("laura.gomez@ejemplo.com", "a", "b", [Adjunto("Toby Gómez | Invoice | TrueBalance | 2026-11-20.pdf", b"%PDF")])); print("6. CarteroArchivo con '|':", sorted(p.name for p in d.iterdir()))
except OSError as e: print("6. CarteroArchivo con '|' FALLA en Windows:", type(e).__name__)
d2 = pathlib.Path(tempfile.mkdtemp()) / "salida"; d2.mkdir()
try:
    CarteroArchivo(d2).enviar(CorreoSaliente("../fuera@x.com", "a", "b", [])); print("7. remitente '../fuera@x.com' escribe fuera de la carpeta:", [p.name for p in d2.parent.iterdir() if p.is_file()])
except OSError as e: print("7. remitente con '/' rompe el guardado (no sale de la carpeta):", type(e).__name__)
raw = pathlib.Path("evals/casos.json").read_bytes()
try: json.loads(raw.decode("cp1252")); print("8. casos.json con cp1252: decodifica (pero ¿con mojibake?)", "Ã" in raw.decode("cp1252"))
except UnicodeDecodeError as e: print("8. casos.json con cp1252: UnicodeDecodeError")
import vetagent.aprobaciones as ap, secrets
c = ap.Cola({"factura": lambda d: "ok"}); orig = secrets.token_hex; ap.secrets.token_hex = lambda n: "aaaaaa"
a1 = c.proponer(1, "factura", "factura A", {"n": "A"}); a2 = c.proponer(1, "factura", "factura B", {"n": "B"}); ap.secrets.token_hex = orig
print("9. colisión de id: botón de A ejecuta", c.obtener(a1.id).resumen, "| A sigue en cola:", any(x is a1 for x in c.todas(1)))
s3 = servicios_demo(Config(), cartero=CarteroArchivo(None), hoy=lambda: date(2026,12,4)); orig_reg = s3.conta.registrar_pago
def lento(*a, **k): time.sleep(0.2); return orig_reg(*a, **k)
s3.conta.registrar_pago = lento; cola3 = cola_para(s3)
r1, dat = s3.preparar_pago(4, "efectivo"); p1 = cola3.proponer(1, "pago", r1, dat, clave="p1"); p2 = cola3.proponer(2, "pago", r1, dat, clave="p2")
ts = [threading.Thread(target=cola3.aprobar, args=(p.id, ch)) for p, ch in ((p1,1),(p2,2))]; [t.start() for t in ts]; [t.join() for t in ts]
print("10. dos aprobaciones simultáneas del mismo pago -> pagos registrados:", len(s3.conta.pagos), "| saldo:", s3.factura(dat["factura_id"]).saldo)
from vetagent.servicios import ArchivoRecibido
s3.archivos["f1"] = ArchivoRecibido("x.pdf", b"%PDF"); print("11. archivo sin dueño de chat; cualquier chat lo puede proponer:", s3.preparar_guardado(6, "f1", "informe_medico", "2026-12-04")[0][:30])
class Caida:
    def __getattr__(self, n): raise ConnectionError("QuickBooks caído")
from vetagent.herramientas import Herramientas
s4 = servicios_demo(Config(), cartero=CarteroArchivo(None)); s4.conta = Caida()
h = {t.name: t for t in Herramientas(s4, cola_para(s4)).lista()}
try: print("12.", h["historial_facturas"].invoke({"mascota_id": 1}))
except Exception as e: print("12. error de servicio externo NO controlado por _seguro:", type(e).__name__)
try: print("13.", s4.factura("abc"))
except Exception as e: print("13. factura_id no numérico ->", type(e).__name__)
