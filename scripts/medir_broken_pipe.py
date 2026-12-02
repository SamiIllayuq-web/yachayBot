"""Verificador del bug de BrokenPipeError en /talk.

QUE PRUEBA
----------
El servidor arrancado con `&` en una terminal cuyo lector se va deja el
stdout apuntando a un pipe SIN extremo de lectura. A partir de ahi,
cualquier `print()` al stdout lanza `BrokenPipeError` de inmediato y tumba
la ruta: `/talk` devuelve HTTP 200 con **0 bytes de audio** y el robot
queda mudo sin que nada diga por que.

MEDIDO (2026-12-01): sin el fix 0 bytes | con el fix 75 046 bytes.

COMO FUNCIONA
-------------
El script es AUTOCONTENIDO: pide el `server.py` actual y genera DOS
versiones en un directorio temporal:

- SIN fix: se deshace el arreglo (los `registrar_log` del camino de
  /talk vuelven a ser `print`).
- CON fix: el `server.py` tal cual.

Arranca cada version con stdout sin lector y hace un `POST /talk`. El
veredicto es el par de bytes de audio. Como el fix ya esta en el codigo,
el script NO busca "arreglar" el archivo: lo INVIERTE para volver a ver
el defecto. Asi el script sirve de verificador permanente: si alguien
deshace el fix en `server.py`, la version "CON fix" tambien falla y el
script lo dice.

Detalle que hace que el bug se vea: se pone `PYTHONUNBUFFERED=1`. Python
bufferiza stdout (8 KB) cuando no es terminal, asi que sin esto el
`print()` se queda en el buffer de Python, nunca llega al kernel y el
fallo NO se reproduce (el test pasaria sin fix y sin el).

LA BASE DE DATOS
-----------------
El servidor arranca con `YACHAYBOT_DB_URL` apuntando a `yachaybot_test`,
NUNCA a `yachaybot` (produccion). Cada `POST /talk` inserta una fila, y
en la base de produccion esas filas serian basura de una prueba.

Uso:
    .venv/bin/python scripts/medir_broken_pipe.py
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np
import requests

RAIZ = Path(__file__).resolve().parent.parent
VOZ = RAIZ / "voces" / "es_MX-ald-medium.onnx"
PREGUNTA = "Cuantos numeros hay del uno al diez"

# `registrar_log` del camino de /talk -> `print`. Es la INVERSA del arreglo,
# para poder volver a ver el defecto con el codigo ya arreglado.
LOG_A_PRINT = [
    ('registrar_log(f"[modelo] {proveedor}/{modelo}")',
     'print(f"[modelo] {proveedor}/{modelo}")'),
    ('registrar_log(\n                f"[modelo] {proveedor}/{modelo} devolvio texto vacio; probando respaldo..."\n            )',
     'print(f"[modelo] {proveedor}/{modelo} devolvio texto vacio; probando respaldo...")'),
    ('registrar_log(\n                f"[modelo] {proveedor}/{modelo} no disponible; probando respaldo..."\n            )',
     'print(f"[modelo] {proveedor}/{modelo} no disponible; probando respaldo...")'),
    ('registrar_log(f"Falta la voz {nombre}. Descargando una sola vez...")',
     'print(f"Falta la voz {nombre}. Descargando una sola vez...")'),
    ('registrar_log(f"Piper en memoria fallo ({error}). Se usara el modo compatible.")',
     'print(f"Piper en memoria fallo ({error}). Se usara el modo compatible.")'),
]

CODIGO_SERVIDOR = """
import os, sys
sys.path.insert(0, {raiz!r})
os.environ["YACHAYBOT_DB_URL"] = {db!r}
import server
from werkzeug.serving import make_server
srv = make_server("127.0.0.1", {puerto}, server.app, threaded=True)
srv.serve_forever()
"""


def version_sin_fix(origen: Path, destino: Path) -> int:
    """Escribe `destino` con el arreglo DESHECHO.

    Devuelve cuantos cambios hizo (0 = el archivo ya no tiene el arreglo,
    o sea que el arreglo cambio de forma y este script hay que actualizar).
    """
    texto = origen.read_text()
    cambios = 0
    for arreglado, roto in LOG_A_PRINT:
        if arreglado in texto:
            texto = texto.replace(arreglado, roto)
            cambios += 1
    destino.write_text(texto)
    return cambios


def audio_de_prueba() -> bytes:
    """PCM 16 kHz mono con una pregunta en español (el formato del ESP32)."""
    temporal = Path(tempfile.gettempdir()) / "medir_bp_prueba.wav"
    subprocess.run(
        [sys.executable, "-m", "piper", "-m", str(VOZ), "-f", str(temporal)],
        input=PREGUNTA.encode("utf-8"), check=True, capture_output=True,
    )
    with wave.open(str(temporal)) as audio:
        muestras = np.frombuffer(audio.readframes(audio.getnframes()), dtype=np.int16)
        if audio.getframerate() != 16000:
            indices = (np.arange(int(len(muestras) * 16000 / audio.getframerate()))).astype(int)
            muestras = muestras[indices]
    return muestras.astype(np.int16).tobytes()


def probar(raiz_servidor: Path, puerto: int, db: str) -> dict:
    """Arranca el servidor con stdout SIN lector y hace un POST /talk.

    Se usa `werkzeug.serving.make_server` y NO `app.run()` a proposito: el
    banner de Flask hace `print()` y CRASHEA al arrancar con stdout roto,
    lo que enmascararia el bug que se quiere medir.
    """
    leer, escribir = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(leer)
        os.dup2(escribir, 1)
        os.dup2(escribir, 2)
        os.close(escribir)
        os.environ["PYTHONUNBUFFERED"] = "1"
        codigo = CODIGO_SERVIDOR.format(
            raiz=str(raiz_servidor), puerto=puerto, db=db
        )
        os.execv(sys.executable, [sys.executable, "-c", codigo])
        os._exit(1)

    os.close(escribir)
    os.close(leer)  # el lector se va: NO hay nadie leyendo el stdout
    time.sleep(7)
    try:
        r = requests.post(
            f"http://127.0.0.1:{puerto}/talk",
            data=audio_de_prueba(),
            headers={"Content-Type": "application/octet-stream"},
            timeout=240,
        )
        resultado = {"http": r.status_code, "bytes": len(r.content)}
    except Exception as error:
        resultado = {"http": 0, "bytes": 0, "error": f"{type(error).__name__}: {error}"}
    finally:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
        try:
            os.waitpid(pid, 0)
        except OSError:
            pass
    return resultado


def main() -> int:
    origen = RAIZ / "server.py"
    temporal = Path(tempfile.mkdtemp(prefix="yachaybot_bp_"))
    # La base de PRUEBA: cada POST /talk inserta una fila y en `yachaybot`
    # (produccion) esas filas serian basura.
    db = os.environ.get(
        "YACHAYBOT_DB_URL_TEST",
        "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
    )
    try:
        # Cada version corre en su propia carpeta con un symlink al resto
        # del proyecto, para que `import server` encuentre el modulo real.
        sin_fix = temporal / "sin_fix"
        con_fix = temporal / "con_fix"
        for carpeta in (sin_fix, con_fix):
            carpeta.mkdir()
            (carpeta / "server.py").write_text(origen.read_text())
            for elemento in ("almacen", "robot", "web", "voz", "conocimiento",
                             "voces", "datos"):
                origen_elemento = RAIZ / elemento
                if origen_elemento.exists():
                    (carpeta / elemento).symlink_to(origen_elemento)
            # Sin la clave, el STT remoto da 401 y el verificador mediria
            # un fallo de credenciales, no el bug del stdout.
            if (RAIZ / "clave.txt").exists():
                (carpeta / "clave.txt").symlink_to(RAIZ / "clave.txt")

        cambios = version_sin_fix(origen, sin_fix / "server.py")
        print(f"Arreglo deshecho para la prueba: {cambios} cambios")
        if cambios == 0:
            print("AVISO: no se encontro el arreglo que este script deshace.")
            print("       Si el fix cambio de forma, actualiza LOG_A_PRINT.")

        print("== SIN el fix (print sueltos) ==")
        roto = probar(sin_fix, 8121, db)
        print(f"   HTTP {roto['http']} | audio {roto['bytes']} bytes {roto.get('error','')}")

        print("== CON el fix (registrar_log) ==")
        arreglado = probar(con_fix, 8122, db)
        print(f"   HTTP {arreglado['http']} | audio {arreglado['bytes']} bytes {arreglado.get('error','')}")

        print()
        print(f"VEREDICTO: sin fix = {roto['bytes']} bytes | con fix = {arreglado['bytes']} bytes")
        if roto["bytes"] == 0 and arreglado["bytes"] > 0:
            print("OK: el fix esta aplicado y funciona (el bug se reproduce al deshacerlo).")
            return 0
        if arreglado["bytes"] == 0:
            print("FALLA: con el fix tampoco hay audio.")
            print("   Si el log dice 401, es la credencial del STT, no el stdout.")
            return 1
        print("NO se reproduce: puede que el stdout ya no se rompa, o que la")
        print("pregunta no llega al modelo. Revisa datos/servidor.log.")
        return 1
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
