"""Comprueba que el servidor arranca y expone sus rutas contra la BD real."""
import server

app = server.app if hasattr(server, "app") else server.crear_app()
print("app:", app)
reglas = sorted({r.endpoint for r in app.url_map.iter_rules()})
print(f"rutas registradas: {len(reglas)}")
for nombre in reglas:
    print("  ", nombre)

cliente = app.test_client()
for ruta in ("/ping", "/dashboard?dias=0", "/conocimiento", "/"):
    try:
        r = cliente.get(ruta)
        print(f"GET {ruta:28} -> {r.status_code}")
    except Exception as exc:  # noqa: BLE001
        print(f"GET {ruta:28} -> EXCEPCION {type(exc).__name__}: {exc}")
