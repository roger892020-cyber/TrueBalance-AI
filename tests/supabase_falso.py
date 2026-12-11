"""Un Supabase falso en memoria para las pruebas (tablas + Storage). Imita lo que usa la aplicación de supabase-py:
table().select/insert/update/upsert().eq/in_/order().execute() y storage.from_(bucket).upload/download, get_bucket.
Registra cada operación para poder comprobar, por ejemplo, que algo fue de SOLO lectura. Nunca se conecta a nada."""
from __future__ import annotations

from types import SimpleNamespace

from vetagent import semilla

CLAVES = {"duenos": "id", "mascotas": "id", "documentos": "id", "correos": "id", "propuestas": "id", "auditoria": "n"}


class ErrorFalso(RuntimeError):
    def __init__(self, mensaje: str, code: str | None = None) -> None:
        super().__init__(mensaje)
        self.code = code  # como postgrest.APIError: «42501» = permiso denegado


class _Consulta:
    def __init__(self, sb: "SupabaseFalso", tabla: str) -> None:
        self.sb, self.tabla = sb, tabla
        self.op, self.columnas, self.valores, self.filtros, self.orden = "select", "*", None, [], None

    # constructores
    def select(self, columnas="*"):
        self.op, self.columnas = "select", columnas
        return self

    def insert(self, valores):
        self.op, self.valores = "insert", valores
        return self

    def update(self, valores):
        self.op, self.valores = "update", valores
        return self

    def upsert(self, valores):
        self.op, self.valores = "upsert", valores
        return self

    def eq(self, columna, valor):
        self.filtros.append(lambda f: f.get(columna) == valor)
        return self

    def in_(self, columna, valores):
        self.filtros.append(lambda f: f.get(columna) in valores)
        return self

    def order(self, columna, desc=False):
        self.orden = (columna, desc)
        return self

    def execute(self):
        sb = self.sb
        sb.operaciones.append((self.op, self.tabla))
        if self.tabla in sb.fallar:
            raise ErrorFalso("fallo simulado de Supabase")
        if self.tabla in sb.denegar:  # tabla sin GRANT para el rol de la clave (proyecto sin concesión automática)
            raise ErrorFalso(f"permission denied for table {self.tabla}", code="42501")
        if self.tabla not in sb.tablas:
            raise ErrorFalso(f"relation {self.tabla} does not exist")
        filas = sb.tablas[self.tabla]
        clave = CLAVES.get(self.tabla, "id")
        if self.op in ("insert", "upsert"):
            nuevas = self.valores if isinstance(self.valores, list) else [self.valores]
            hechas = []
            for v in nuevas:
                v = dict(v)
                existente = next((f for f in filas if clave in v and f.get(clave) == v[clave]), None)
                if existente is not None and self.op == "upsert":
                    existente.update(v)
                    hechas.append(dict(existente))
                    continue
                if existente is not None or any(f.get(u) == v.get(u) for f in filas for u in sb.unicas.get(self.tabla, ()) if u in v):
                    raise ErrorFalso("duplicate key value violates unique constraint")
                if clave not in v:
                    sb.secuencia += 1
                    v[clave] = sb.secuencia
                filas.append(v)
                hechas.append(dict(v))
            return SimpleNamespace(data=hechas)
        elegidas = [f for f in filas if all(p(f) for p in self.filtros)]
        if self.op == "update":
            for f in elegidas:
                f.update(self.valores)
            return SimpleNamespace(data=[dict(f) for f in elegidas])
        if self.orden:
            elegidas = sorted(elegidas, key=lambda f: str(f.get(self.orden[0])), reverse=self.orden[1])
        salida = [dict(f) for f in elegidas]
        if "duenos(*)" in self.columnas:  # join mascotas → duenos
            por_id = {d["id"]: d for d in sb.tablas["duenos"]}
            for f in salida:
                f["duenos"] = dict(por_id[f["dueno_id"]])
        return SimpleNamespace(data=salida)


class _Bucket:
    def __init__(self, sb: "SupabaseFalso", nombre: str) -> None:
        self.sb, self.nombre = sb, nombre

    def upload(self, ruta, contenido, opciones=None):
        self.sb.operaciones.append(("upload", self.nombre))
        if "storage" in self.sb.fallar:
            raise ErrorFalso("fallo simulado de Storage")
        archivos = self.sb.archivos.setdefault(self.nombre, {})
        if ruta in archivos and str((opciones or {}).get("upsert", "false")).lower() != "true":
            raise ErrorFalso("The resource already exists")
        archivos[ruta] = bytes(contenido)
        self.sb.subidas.append((ruta, dict(opciones or {})))
        return SimpleNamespace(path=ruta)

    def list(self, path=None, options=None):  # como storage3: los objetos directos de una «carpeta»
        self.sb.operaciones.append(("list", self.nombre))
        prefijo = (path or "").rstrip("/") + "/"
        return [{"name": k[len(prefijo):], "metadata": {"size": len(v)}}
                for k, v in sorted(self.sb.archivos.get(self.nombre, {}).items())
                if k.startswith(prefijo) and "/" not in k[len(prefijo):]]

    def download(self, ruta):
        self.sb.operaciones.append(("download", self.nombre))
        try:
            return self.sb.archivos[self.nombre][ruta]
        except KeyError:
            raise ErrorFalso("Object not found") from None


class _Storage:
    def __init__(self, sb: "SupabaseFalso") -> None:
        self.sb = sb

    def from_(self, nombre):
        return _Bucket(self.sb, nombre)

    def get_bucket(self, nombre):
        self.sb.operaciones.append(("get_bucket", nombre))
        return SimpleNamespace(id=nombre, public=self.sb.bucket_publico, allowed_mime_types=["application/pdf"],
                               file_size_limit=10485760)


class SupabaseFalso:
    def __init__(self, sembrado: bool = True) -> None:
        self.tablas: dict[str, list[dict]] = {t: [] for t in CLAVES}
        self.unicas = {"documentos": ("ruta", "archivo"), "duenos": ("email",)}
        self.archivos: dict[str, dict[str, bytes]] = {}
        self.subidas: list[tuple[str, dict]] = []
        self.operaciones: list[tuple[str, str]] = []
        self.fallar: set[str] = set()
        self.denegar: set[str] = set()
        self.secuencia = 1000
        self.bucket_publico = False
        self.storage = _Storage(self)
        if sembrado:  # los mismos datos inventados que sembraría scripts/sembrar.py --solo-supabase
            self.tablas["duenos"] = [dict(d) for d in semilla.DUENOS]
            self.tablas["mascotas"] = [dict(m) for m in semilla.MASCOTAS]
            self.tablas["correos"] = [{**c, "estado": "nuevo"} for c in semilla.CORREOS]

    def table(self, nombre):
        return _Consulta(self, nombre)

    def escrituras(self) -> list[tuple[str, str]]:
        return [o for o in self.operaciones if o[0] in ("insert", "update", "upsert", "upload")]
