"""Persistencia de la cola de aprobaciones, la auditoría y los PDF recibidos (fase final, copia de trabajo del grupo).

Por qué: con todo en RAM, un reinicio del bot perdía las propuestas pendientes (límite L-2) y, peor, no dejaba rastro de una
ejecución que se cortó a mitad de camino. Aquí:

- AlmacenSQLite: un archivo local (biblioteca estándar, sin dependencias nuevas). Es lo recomendado para la demo.
  El paso «pendiente → ejecutando» es un UPDATE condicionado (compare-and-set) dentro de una transacción: dos clics, dos
  hilos o dos procesos nunca ejecutan la misma propuesta.
- AlmacenSupabase: el mismo contrato sobre las tablas de supabase/esquema.sql. El compare-and-set usa un UPDATE con filtro
  de estado (atómico por fila en Postgres). PREPARADO Y PROBADO SOLO CON UN CLIENTE FALSO: no se conectó a Supabase.
- ArchivosPersistentes: los PDF recibidos por el chat (antes un dict en RAM), con el chat que los envió.

Qué NO se persiste: la memoria de conversación del modelo (InMemorySaver). Persistirla exige el paquete
langgraph-checkpoint-sqlite (dependencia nueva: requiere autorización). Tras un reinicio el agente «olvida» la charla, pero
las propuestas pendientes siguen ahí (/pendientes) y lo que quedó a medio ejecutar pasa a «desconocido».

Datos personales: la auditoría solo guarda ids, tipo, chat y hora. El resumen y los datos de una propuesta sí llevan nombres
y montos, porque hacen falta para mostrarla y ejecutarla; el archivo vive en datos/ (fuera de git) y no lleva secretos.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import MutableMapping
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .aprobaciones import Accion

_COLUMNAS = ("id", "chat_id", "usuario_id", "tipo", "resumen", "datos", "clave", "estado", "resultado", "mostrada",
             "creada", "actualizada", "operacion_id", "depende_de")


def _a_fila(a: Accion) -> dict:
    return {"id": a.id, "chat_id": a.chat_id, "usuario_id": a.usuario_id, "tipo": a.tipo, "resumen": a.resumen,
            "datos": json.dumps(a.datos, ensure_ascii=False), "clave": a.clave, "estado": a.estado, "resultado": a.resultado,
            "mostrada": bool(a.mostrada), "creada": a.creada.isoformat(), "actualizada": a.actualizada.isoformat(),
            "operacion_id": a.operacion_id, "depende_de": a.depende_de}


def _de_fila(f) -> Accion:
    f = dict(f)
    datos = f["datos"] if isinstance(f["datos"], dict) else json.loads(f["datos"] or "{}")
    return Accion(id=f["id"], chat_id=int(f["chat_id"]), tipo=f["tipo"], resumen=f["resumen"], datos=datos, clave=f["clave"] or "",
                  estado=f["estado"], resultado=f["resultado"] or "", mostrada=bool(f["mostrada"]),
                  creada=datetime.fromisoformat(str(f["creada"])), usuario_id=f.get("usuario_id"),
                  operacion_id=f["operacion_id"], depende_de=f.get("depende_de") or "",
                  actualizada=datetime.fromisoformat(str(f["actualizada"])))


class AlmacenSQLite:
    """Propuestas, auditoría y PDF recibidos en un archivo SQLite. Seguro entre hilos (y entre procesos para el CAS)."""

    def __init__(self, ruta: Path | str) -> None:
        self.ruta = Path(ruta)
        if str(ruta) != ":memory:":
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(ruta), check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._candado = threading.Lock()
        with self._candado:
            if str(ruta) != ":memory:":
                self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript("""
                create table if not exists propuestas (
                  id text primary key, chat_id integer not null, usuario_id integer, tipo text not null, resumen text not null,
                  datos text not null, clave text not null default '', estado text not null, resultado text not null default '',
                  mostrada integer not null default 0, creada text not null, actualizada text not null,
                  operacion_id text not null unique, depende_de text not null default '');
                create index if not exists propuestas_chat on propuestas(chat_id, estado);
                create index if not exists propuestas_clave on propuestas(clave, estado);
                create table if not exists auditoria (
                  n integer primary key autoincrement, fecha text not null, evento text not null, accion_id text, tipo text,
                  chat_id integer, extra text not null default '{}');
                create table if not exists archivos_recibidos (
                  id text primary key, chat_id integer, nombre text not null, contenido blob not null, creado text not null);
            """)

    # ── Propuestas ────────────────────────────────────────────────────
    def insertar(self, accion: Accion) -> bool:
        fila = _a_fila(accion)
        with self._candado:
            try:
                self._db.execute(f"insert into propuestas ({', '.join(_COLUMNAS)}) values ({', '.join('?' * len(_COLUMNAS))})",
                                 [fila[c] for c in _COLUMNAS])
                return True
            except sqlite3.IntegrityError:
                return False

    def obtener(self, accion_id: str) -> Accion | None:
        with self._candado:
            f = self._db.execute("select * from propuestas where id = ?", (accion_id,)).fetchone()
        return _de_fila(f) if f else None

    def listar(self, chat_id: int | None = None) -> list[Accion]:
        with self._candado:
            if chat_id is None:
                filas = self._db.execute("select * from propuestas order by creada").fetchall()
            else:
                filas = self._db.execute("select * from propuestas where chat_id = ? order by creada", (chat_id,)).fetchall()
        return [_de_fila(f) for f in filas]

    def guardar(self, accion: Accion) -> None:
        fila = _a_fila(accion)
        fila["actualizada"] = datetime.now().isoformat()
        cambios = [c for c in _COLUMNAS if c != "id"]
        with self._candado:
            self._db.execute(f"update propuestas set {', '.join(f'{c} = ?' for c in cambios)} where id = ?",
                             [fila[c] for c in cambios] + [accion.id])

    def cambiar_estado(self, accion_id: str, desde: tuple[str, ...], hacia: str, **campos) -> Accion | None:
        """Compare-and-set: solo cambia si el estado actual es uno de «desde». Devuelve la acción actualizada o None."""
        permitidos = {"resultado", "mostrada"}
        extra = {k: v for k, v in campos.items() if k in permitidos}
        asignaciones = ["estado = ?", "actualizada = ?"] + [f"{k} = ?" for k in extra]
        valores = [hacia, datetime.now().isoformat(), *extra.values(), accion_id, *desde]
        with self._candado:
            self._db.execute("begin immediate")
            try:
                cur = self._db.execute(f"update propuestas set {', '.join(asignaciones)} where id = ? "
                                       f"and estado in ({', '.join('?' * len(desde))})", valores)
                self._db.execute("commit")
            except Exception:
                self._db.execute("rollback")
                raise
            if cur.rowcount != 1:
                return None
            f = self._db.execute("select * from propuestas where id = ?", (accion_id,)).fetchone()
        return _de_fila(f)

    # ── Auditoría ─────────────────────────────────────────────────────
    def auditar(self, entrada: dict) -> None:
        base = {k: entrada.get(k) for k in ("fecha", "evento", "accion_id", "tipo", "chat_id")}
        extra = {k: v for k, v in entrada.items() if k not in base}
        with self._candado:
            self._db.execute("insert into auditoria (fecha, evento, accion_id, tipo, chat_id, extra) values (?, ?, ?, ?, ?, ?)",
                             (base["fecha"], base["evento"], base["accion_id"], base["tipo"], base["chat_id"],
                              json.dumps(extra, ensure_ascii=False, default=str)))

    def auditoria(self) -> list[dict]:
        with self._candado:
            filas = self._db.execute("select * from auditoria order by n").fetchall()
        return [{"fecha": f["fecha"], "evento": f["evento"], "accion_id": f["accion_id"], "tipo": f["tipo"],
                 "chat_id": f["chat_id"], **json.loads(f["extra"] or "{}")} for f in filas]

    # ── PDF recibidos ─────────────────────────────────────────────────
    def archivo_guardar(self, archivo_id: str, nombre: str, contenido: bytes, chat_id: int | None) -> None:
        with self._candado:
            self._db.execute("insert or replace into archivos_recibidos (id, chat_id, nombre, contenido, creado) values (?, ?, ?, ?, ?)",
                             (archivo_id, chat_id, nombre, sqlite3.Binary(contenido), datetime.now().isoformat()))

    def archivo_obtener(self, archivo_id: str):
        with self._candado:
            return self._db.execute("select * from archivos_recibidos where id = ?", (archivo_id,)).fetchone()

    def archivo_borrar(self, archivo_id: str) -> None:
        with self._candado:
            self._db.execute("delete from archivos_recibidos where id = ?", (archivo_id,))

    def archivo_ids(self) -> list[str]:
        with self._candado:
            return [f["id"] for f in self._db.execute("select id from archivos_recibidos order by creado").fetchall()]

    def cerrar(self) -> None:
        with self._candado:
            self._db.close()


class ArchivosPersistentes(MutableMapping):
    """Reemplaza el dict `Servicios.archivos` (id → ArchivoRecibido) por uno que sobrevive a un reinicio."""

    def __init__(self, almacen: AlmacenSQLite) -> None:
        self._almacen = almacen

    def __getitem__(self, archivo_id: str):
        from .servicios import ArchivoRecibido

        f = self._almacen.archivo_obtener(str(archivo_id))
        if f is None:
            raise KeyError(archivo_id)
        return ArchivoRecibido(f["nombre"], bytes(f["contenido"]), f["chat_id"])

    def __setitem__(self, archivo_id: str, archivo) -> None:
        self._almacen.archivo_guardar(str(archivo_id), archivo.nombre, archivo.contenido, archivo.chat_id)

    def __delitem__(self, archivo_id: str) -> None:
        if self._almacen.archivo_obtener(str(archivo_id)) is None:
            raise KeyError(archivo_id)
        self._almacen.archivo_borrar(str(archivo_id))

    def __iter__(self) -> Iterator[str]:
        return iter(self._almacen.archivo_ids())

    def __len__(self) -> int:
        return len(self._almacen.archivo_ids())


class AlmacenSupabase:
    """El mismo contrato sobre Supabase (tablas propuestas y auditoria de supabase/esquema.sql).

    PREPARADO, NO VALIDADO CON UN SUPABASE REAL. El compare-and-set es un UPDATE … WHERE id = ? AND estado IN (…):
    Postgres lo aplica de forma atómica por fila, y la respuesta trae la fila solo si cambió.
    """

    def __init__(self, sb) -> None:
        self.sb = sb

    def insertar(self, accion: Accion) -> bool:
        if self.sb.table("propuestas").select("id").eq("id", accion.id).execute().data:
            return False
        fila = _a_fila(accion)
        fila["datos"] = accion.datos  # jsonb
        try:
            self.sb.table("propuestas").insert(fila).execute()
        except Exception as e:  # noqa: BLE001 — una clave primaria repetida (carrera) se trata como «ya existe»
            if "duplicate" in str(e).lower() or "23505" in str(e):
                return False
            raise
        return True

    def obtener(self, accion_id: str) -> Accion | None:
        filas = self.sb.table("propuestas").select("*").eq("id", accion_id).execute().data
        return _de_fila(filas[0]) if filas else None

    def listar(self, chat_id: int | None = None) -> list[Accion]:
        consulta = self.sb.table("propuestas").select("*")
        if chat_id is not None:
            consulta = consulta.eq("chat_id", chat_id)
        return [_de_fila(f) for f in consulta.order("creada").execute().data]

    def guardar(self, accion: Accion) -> None:
        fila = _a_fila(accion)
        fila["datos"] = accion.datos
        fila["actualizada"] = datetime.now().isoformat()
        fila.pop("id")
        self.sb.table("propuestas").update(fila).eq("id", accion.id).execute()

    def cambiar_estado(self, accion_id: str, desde: tuple[str, ...], hacia: str, **campos) -> Accion | None:
        cambios = {"estado": hacia, "actualizada": datetime.now().isoformat(),
                   **{k: v for k, v in campos.items() if k in ("resultado", "mostrada")}}
        filas = self.sb.table("propuestas").update(cambios).eq("id", accion_id).in_("estado", list(desde)).execute().data
        return _de_fila(filas[0]) if filas else None

    def auditar(self, entrada: dict) -> None:
        base = {k: entrada.get(k) for k in ("fecha", "evento", "accion_id", "tipo", "chat_id")}
        base["extra"] = {k: v for k, v in entrada.items() if k not in base}
        self.sb.table("auditoria").insert(base).execute()

    def auditoria(self) -> list[dict]:
        filas = self.sb.table("auditoria").select("*").order("n").execute().data
        return [{k: f.get(k) for k in ("fecha", "evento", "accion_id", "tipo", "chat_id")} | (f.get("extra") or {}) for f in filas]
