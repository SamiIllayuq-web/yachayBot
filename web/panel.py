"""Panel docente de YACHAYBOT: estadisticas, historial y exportacion.

Las rutas leen de PostgreSQL mediante el almacen. Los indicadores calculados
aqui son los mismos que muestra la v1, con una diferencia deliberada: las
filas recientes y la exportacion incluyen el identificador del registro, que
es lo que permite al agente citar [ID n] de forma trazable.
"""

import csv
import io
from datetime import datetime, timedelta

from flask import Response, jsonify, redirect, render_template, request, url_for

from almacen.sesiones import sesion_datos
from almacen.repositorio import RepositorioInteracciones

DIAS_VALIDOS = (0, 7, 30, 90, 365)


def leer_filtros_peticion():
    """Lee los filtros de la peticion: dias y tema. Valores no validos -> 30 dias."""
    try:
        dias = int(request.args.get("dias", "30"))
    except ValueError:
        dias = 30
    if dias not in DIAS_VALIDOS:
        dias = 30
    return dias, request.args.get("tema", "Todos").strip() or "Todos"


def _rango_por_dias(dias: int):
    """Devuelve el limite inferior del filtro temporal, o None para todo el historial."""
    if dias <= 0:
        return None, None
    desde = datetime.now() - timedelta(days=dias)
    return desde.isoformat(timespec="seconds"), None


def obtener_estadisticas(dias=30, tema="Todos") -> dict:
    """Los indicadores del panel, calculados en la base de datos."""
    desde, hasta = _rango_por_dias(dias)

    with sesion_datos() as sesion:
        repositorio = RepositorioInteracciones(sesion)
        resumen = repositorio.resumen(tema=tema, desde=desde, hasta=hasta)
        por_tema = repositorio.conteo_por_tema(tema=tema, desde=desde, hasta=hasta)
        por_idioma = repositorio.conteo_por_idioma(tema=tema, desde=desde, hasta=hasta)
        por_tema_idioma = repositorio.conteo_por_tema_e_idioma(
            tema=tema, desde=desde, hasta=hasta
        )
        por_dia = repositorio.conteo_por_dia(tema=tema, desde=desde, hasta=hasta)
        frecuentes = repositorio.preguntas_frecuentes(
            tema=tema, desde=desde, hasta=hasta
        )
        recientes = repositorio.recientes(tema=tema, desde=desde, hasta=hasta)
        temas_disponibles = repositorio.temas_disponibles()
        # Total sin filtros: sirve para avisar cuando el filtro activo oculta
        # datos. Sin esto, un panel vacio hace pensar que no hay historial.
        total_sin_filtro = repositorio.contar()

    total = resumen["total"]
    max_tema = max((fila["cantidad"] for fila in por_tema), default=1)
    max_dia = max((fila["cantidad"] for fila in por_dia), default=1)

    return {
        **resumen,
        "por_tema": [
            {
                "tema": fila["tema"],
                "cantidad": fila["cantidad"],
                "porcentaje": round(fila["cantidad"] * 100 / total, 1) if total else 0,
                "ancho": round(fila["cantidad"] * 100 / max_tema, 1),
            }
            for fila in por_tema
        ],
        # KPI 1: cuantas preguntas se hicieron en cada idioma.
        "por_idioma": [
            {
                "idioma": fila["idioma"],
                "cantidad": fila["cantidad"],
                "porcentaje": round(fila["cantidad"] * 100 / total, 1) if total else 0,
            }
            for fila in por_idioma
        ],
        # KPI 2: de cada tema, el desglose por idioma.
        "por_tema_idioma": [
            {
                "tema": fila["tema"],
                "cantidad": fila["cantidad"],
                "por_idioma": fila["por_idioma"],
            }
            for fila in por_tema_idioma
        ],
        "frecuentes": frecuentes,
        "recientes": recientes,
        "por_dia": [
            {
                "dia": fila["dia"],
                "cantidad": fila["cantidad"],
                "ancho": round(fila["cantidad"] * 100 / max_dia, 1),
            }
            for fila in reversed(por_dia)
        ],
        "temas_disponibles": temas_disponibles,
        # Cuando el filtro activo deja la vista vacia pero la base si tiene
        # datos, el panel lo dice y ofrece ver todo el historial. Sin esto
        # el docente concluye que no hay registros.
        "filtro_oculta_datos": total == 0 and total_sin_filtro > 0,
        "total_sin_filtro": total_sin_filtro,
    }


def crear_panel(key_loader=None):
    """Crea la aplicacion Flask con el panel y las rutas del agente.

    `key_loader` es el callback que entrega la clave del proveedor de texto
    del agente docente. El servidor lo pasa para que use la clave de Groq.
    """
    from flask import Flask

    from web.agente import registrar_agente

    app = Flask(
        __name__,
        template_folder=str(__import__("pathlib").Path(__file__).resolve().parent.parent / "templates"),
    )

    # Las rutas se registran directamente sobre `app`, igual que en la v1.
    # Un Blueprint antepondria su nombre a los endpoints ("panel.dashboard")
    # y el template reventaria con url_for('dashboard') al renderizar.
    # Flask no admite un blueprint sin nombre, asi que esta es la via.

    @app.get("/")
    def raiz():
        """La raiz abre el panel.

        Quien escribe http://127.0.0.1:8000 en el navegador no sabe que
        la ruta del panel es /dashboard. Sin esto, abrir el servidor
        devuelve un 404.
        """
        return redirect(url_for("dashboard"))

    @app.get("/dashboard")
    def dashboard():
        dias, tema = leer_filtros_peticion()
        estadisticas = obtener_estadisticas(dias, tema)
        opciones_dias = (
            (7, "Ultimos 7 dias"),
            (30, "Ultimos 30 dias"),
            (90, "Ultimos 90 dias"),
            (365, "Ultimo ano"),
            (0, "Todo el historial"),
        )
        return render_template(
            "dashboard.html",
            datos=estadisticas,
            dias=dias,
            tema_seleccionado=tema,
            opciones_dias=opciones_dias,
            exportar_url=url_for("exportar_csv", dias=dias, tema=tema),
        )

    @app.get("/api/estadisticas")
    def api_estadisticas():
        dias, tema = leer_filtros_peticion()
        datos = obtener_estadisticas(dias, tema)
        return jsonify(
            {
                "filtros": {"dias": dias, "tema": tema},
                "total": datos["total"],
                "respondidas": datos["respondidas"],
                "incidencias": datos["incidencias"],
                "porcentaje_exito": datos["porcentaje_exito"],
                "promedio_s": datos["promedio_s"],
                "por_tema": datos["por_tema"],
                "por_idioma": datos["por_idioma"],
                "por_tema_idioma": datos["por_tema_idioma"],
                "preguntas_frecuentes": datos["frecuentes"],
                "por_dia": datos["por_dia"],
            }
        )

    # ------------------------------------------------------------------
    # Base de conocimiento (Unidad III)
    # ------------------------------------------------------------------

    @app.get("/conocimiento")
    def conocimiento():
        """La carpeta del corpus: que documentos hay y como se buscan.

        El docente revisa aqui el material de apoyo antes de que el agente
        lo use. El aviso de "contenido de prueba" se muestra siempre: el
        corpus de la demostracion no es material curricular oficial.
        """
        from conocimiento import servicio

        consulta = request.args.get("q", "").strip()
        area = request.args.get("area", "").strip()
        grado = request.args.get("grado", "").strip()
        usar_tfidf = request.args.get("metodo", "") == "tfidf"

        resultados = []
        if consulta:
            resultados = servicio.buscar_documentos(
                consulta,
                limite=8,
                area=area,
                grado=grado,
                usar_tfidf=usar_tfidf,
            )

        return render_template(
            "conocimiento.html",
            estado=servicio.estado(),
            inventario=servicio.inventario(),
            resultados=resultados,
            consulta=consulta,
            area=area,
            grado=grado,
            areas=servicio.areas(),
            grados=servicio.grados(),
            usar_tfidf=usar_tfidf,
        )

    @app.get("/api/conocimiento")
    def api_conocimiento():
        """El estado del corpus, en JSON."""
        from conocimiento import servicio

        return jsonify(servicio.estado())

    @app.get("/api/conocimiento/buscar")
    def api_conocimiento_buscar():
        """Busqueda semantica sobre el corpus."""
        from conocimiento import servicio

        consulta = request.args.get("q", "").strip()
        area = request.args.get("area", "").strip()
        grado = request.args.get("grado", "").strip()
        usar_tfidf = request.args.get("metodo", "") == "tfidf"

        if not consulta:
            return jsonify(resultados=[], consulta="", total=0)

        resultados = servicio.buscar_documentos(
            consulta,
            limite=8,
            area=area,
            grado=grado,
            usar_tfidf=usar_tfidf,
        )
        return jsonify(
            resultados=resultados,
            consulta=consulta,
            total=len(resultados),
            metodo="tfidf" if usar_tfidf else "embeddings",
        )

    @app.get("/exportar.csv")
    def exportar_csv():
        dias, tema = leer_filtros_peticion()
        desde, hasta = _rango_por_dias(dias)
        with sesion_datos() as sesion:
            repositorio = RepositorioInteracciones(sesion)
            filas = repositorio.exportar(tema=tema, desde=desde, hasta=hasta)

        salida = io.StringIO(newline="")
        escritor = csv.writer(salida, delimiter=";")
        escritor.writerow(
            (
                "ID", "Fecha", "Pregunta anónima", "Tema", "Idioma", "Respuesta",
                "Estado", "Origen", "STT ms", "Respuesta ms", "TTS ms", "Total ms",
            )
        )
        for fila in filas:
            escritor.writerow(
                (
                    fila["id"], fila["fecha"], fila["pregunta"], fila["tema"],
                    fila["idioma"], fila["respuesta"], fila["estado"],
                    fila["origen_respuesta"], fila["ms_stt"], fila["ms_respuesta"],
                    fila["ms_tts"], fila["ms_total"],
                )
            )

        contenido = "\ufeff" + salida.getvalue()
        nombre = f"yachaybot_interacciones_{datetime.now():%Y%m%d_%H%M}.csv"
        return Response(
            contenido,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )

    registrar_agente(app, key_loader or (lambda: ""))

    @app.get("/ping")
    def ping():
        """Comprobacion de estado. Nunca debe caerse: el ESP32 la usa."""
        try:
            with sesion_datos() as sesion:
                total = RepositorioInteracciones(sesion).contar()
        except Exception as error:  # noqa: BLE001
            print(f"[datos] No se pudo contar el historial: {error}")
            total = None
        # El servidor anade sus datos de voz con app.config["PING_EXTRA"].
        respuesta = {
            "estado": "ok",
            "robot": "YACHAYBOT",
            "almacen": "postgresql",
            "interacciones_guardadas": total,
        }
        respuesta.update(app.config.get("PING_EXTRA", {}))
        return respuesta

    return app
