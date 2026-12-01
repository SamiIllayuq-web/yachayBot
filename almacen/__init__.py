"""Almacen de YACHAYBOT: unico punto de acceso a los datos persistidos.

Este paquete es la frontera del sistema hacia la base de datos. Ni el robot,
ni el panel, ni el agente docente deben escribir SQL: consumen las funciones
publicas de aqui.

PostgreSQL es el almacen unico. No hay copia en SQLite: la base de la v1
se borro en R2 (decision de Giordan) y el historial vive en PostgreSQL.
"""

from almacen.config import (
    DATOS_DIR,
    url_datos,
    url_solo_lectura,
)

__all__ = [
    "DATOS_DIR",
    "url_datos",
    "url_solo_lectura",
]
