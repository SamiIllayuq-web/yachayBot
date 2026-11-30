--
-- PostgreSQL database dump
--

\restrict dCegzaTFS3XcLOIN0roQ4346gt1LrdtDK5tEfEA256lf9IUx4QB41Aqp9JXW0WM

-- Dumped from database version 18.7
-- Dumped by pg_dump version 18.7

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO postgres;

--
-- Name: interacciones; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.interacciones (
    id integer NOT NULL,
    fecha timestamp without time zone NOT NULL,
    duracion_audio_s double precision,
    pregunta text NOT NULL,
    pregunta_normalizada text NOT NULL,
    respuesta text,
    origen_respuesta character varying(64),
    tema character varying(64) NOT NULL,
    idioma character varying(64) NOT NULL,
    estado character varying(64) NOT NULL,
    ms_subida integer,
    ms_stt integer,
    ms_respuesta integer,
    ms_tts integer,
    ms_total integer,
    audio_guardado boolean NOT NULL,
    archivo_audio text,
    detalle_error text
);


ALTER TABLE public.interacciones OWNER TO postgres;

--
-- Name: interacciones_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.interacciones_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.interacciones_id_seq OWNER TO postgres;

--
-- Name: interacciones_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.interacciones_id_seq OWNED BY public.interacciones.id;


--
-- Name: metadatos; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.metadatos (
    clave character varying(128) NOT NULL,
    valor text
);


ALTER TABLE public.metadatos OWNER TO postgres;

--
-- Name: interacciones id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.interacciones ALTER COLUMN id SET DEFAULT nextval('public.interacciones_id_seq'::regclass);


--
-- Data for Name: alembic_version; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.alembic_version (version_num) FROM stdin;
39078271ceec
\.


--
-- Data for Name: interacciones; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.interacciones (id, fecha, duracion_audio_s, pregunta, pregunta_normalizada, respuesta, origen_respuesta, tema, idioma, estado, ms_subida, ms_stt, ms_respuesta, ms_tts, ms_total, audio_guardado, archivo_audio, detalle_error) FROM stdin;
1	2026-08-18 03:27:02	3.14	dime la hora	dime la hora	Son las 3 y 27 minutos de la manana.	local	Otros	Español	Respondida	6774	0	0	167	6945	f	\N	
2	2026-08-18 03:27:42	2.53	Dime cómo se suman las fracciones.	dime como se suman las fracciones	Para sumar fracciones, pon el mismo denominador (como dividir una chacra en 8 partes iguales) y suma los numeradores; por ejemplo, 1/8 + 3/8 = 4/8, que es 1/2.	llm	Matemática	Español	Respondida	3025	610	647	647	4932	f	\N	
3	2026-08-18 03:30:47	2.66	que es la comunicación.	que es la comunicacion	La comunicación es el intercambio de ideas o información, como cuando el campesino avisa al vecino que la lluvia llegó y todos preparan la tierra. Es compartir mensajes para entenderse.	llm	Comunicación	Español	Respondida	220	474	467	526	1690	f	\N	
4	2026-08-18 03:34:41	1.7	¿Por qué se hace de noche?	por que se hace de noche	Porque la Tierra gira como una rueda; al girar, la parte donde vivimos se aleja del sol, como cuando la sombra de la montaña cubre la chacra al atardecer, y entonces llega la noche.	llm	Otros	Español	Respondida	1277	381	527	497	2685	f	\N	
5	2026-08-18 03:37:34	3.23	Dame una definición de matemática.	dame una definicion de matematica	La matemática es el estudio de los números, formas y patrones que usamos para contar, medir y resolver problemas, como calcular cuántos papas caben en una bolsa. Es pensar con lógica y precisión.	llm	Matemática	Español	Respondida	2006	519	462	598	3588	f	\N	
6	2026-08-18 03:38:27	2.14	Dime por qué estoy despierto.	dime por que estoy despierto	¿Podrías repetir tu pregunta en una sola oración corta?	llm	Otros	Español	Respondida	1595	478	388	145	2608	f	\N	
7	2026-08-18 03:39:28	4.7	Dame una definición de las operaciones combinadas.	dame una definicion de las operaciones combinadas	Las operaciones combinadas son usar varios signos (suma, resta, multiplicación, división) en un mismo cálculo, siguiendo el orden correcto, como al mezclar maíz y frijoles antes de cocinarlos. Primero se hacen multiplicaciones y divisiones, luego sumas y restas.	llm	Otros	Español	Respondida	1525	558	1259	757	4103	f	\N	
8	2026-08-18 09:35:29	5	no es coherencia lo que hace, no prueba lo que has dicho, es un problema, o sea, por eso todo lo que hablamos	no es coherencia lo que hace no prueba lo que has dicho es un problema o sea por eso todo lo que hablamos	Por favor, escribe tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	634	724	407	802	2604	f	\N	
9	2026-08-18 09:37:27	5	Dime una definición de matemática.	dime una definicion de matematica	La matemática es la ciencia que estudia los números, las formas y los patrones, ayudándonos a contar, medir y resolver problemas en la vida diaria, como repartir alimentos en la chacra.	llm	Matemática	Español	Respondida	1125	811	512	2519	4971	f	\N	
10	2026-08-18 09:39:53	5	para incorporar a zonas rurales donde no llegan muchas veces, y para quedar	para incorporar a zonas rurales donde no llegan muchas veces y para quedar	Por favor, formula tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	1302	765	512	1684	4267	f	\N	
11	2026-08-18 09:40:38	5	cual es la raiz de tres	cual es la raiz de tres	La raíz cuadrada de tres es aproximadamente 1,732, un número que puedes usar para medir áreas de parcelas en la sierra.	llm	Otros	Español	Respondida	2093	0	621	562	3278	f	\N	
12	2026-08-18 09:41:34	5	y maina ya que chkankin	y maina ya que chkankin	Por favor, escribe tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	4387	0	512	247	5149	f	\N	
13	2026-08-18 09:42:33	5	¿Qué?	que	¿Podrías escribir tu pregunta en una sola oración corta, por favor?	llm	Otros	Español	Respondida	5522	618	503	1721	8370	f	\N	
14	2026-08-18 09:43:03	5	respondeme en quechua	respondeme en quechua	Por favor, escribe tu pregunta en una sola oración corta en español.	llm	Lenguas y quechua	Quechua solicitado	Respondida	3901	0	686	279	4870	f	\N	
15	2026-08-18 10:02:10	5	de entender algunas cosas	de entender algunas cosas	Por favor, escribe tu pregunta en una sola oración corta para poder ayudarte.	llm	Otros	Español	Respondida	4296	1104	1026	368	6799	f	\N	
16	2026-08-18 10:03:45	5	vos no identificado dices vas comprar los tres juntos si	vos no identificado dices vas comprar los tres juntos si	Podrías formular tu pregunta en una sola oración corta, por favor.	llm	Otros	Español	Respondida	12805	0	397	281	13486	f	\N	
17	2026-08-18 10:05:43	5	Yo me he chupado de nadie, pero si amanecí tomando pero... Ahí si no te quejas, ahí si no te quejas.	yo me he chupado de nadie pero si amaneci tomando pero ahi si no te quejas ahi si no te quejas	Por favor, escribe tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	1952	903	507	924	4291	f	\N	
18	2026-08-18 10:06:05	5	ahora si dile como estas	ahora si dile como estas	¡Hola! Estoy bien, gracias. ¿En qué puedo ayudarte hoy?	llm	Otros	Español	Respondida	962	0	464	922	2350	f	\N	
19	2026-08-18 10:06:57	5	sobre los principios de la mecánica cuántica	sobre los principios de la mecanica cuantica	La mecánica cuántica estudia cómo se comportan partículas muy pequeñas, como los átomos, que pueden estar en varios lugares a la vez, como una semilla que parece estar en dos surcos del campo. En la sierra, esto explica por qué la luz del sol puede pasar a través de la niebla y aparecer en diferentes direcciones.	llm	Otros	Español	Respondida	932	695	611	1187	3432	f	\N	
20	2026-08-18 11:18:35	1.31	¿Qué te ve que te compito?	que te ve que te compito	Por favor, repite tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	175	550	329	987	2045	f	\N	
21	2026-08-18 11:21:00	3.04	y matar su tiki	y matar su tiki	Podrías reformular tu pregunta en una sola oración corta, por favor.	llm	Otros	Español	Respondida	714	568	416	1113	2816	f	\N	
22	2026-08-18 11:23:26	1.98	¿Cuánto es? 5 más 5.	cuanto es 5 mas 5	Cinco más cinco es diez.	llm	Otros	Español	Respondida	584	531	392	90	1601	f	\N	
23	2026-08-18 11:23:48	4.99	¿Cuál es la fórmula elevada a la X menos 2?	cual es la formula elevada a la x menos 2	Por favor, formula tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	1119	502	408	200	2241	f	\N	
24	2026-08-18 11:24:21	5	Mi compañero es gay, dale un consejo.	mi companero es gay dale un consejo	Respeta su identidad, escúchalo sin juzgar y apóyalo como amigo; la amistad se basa en la confianza y el cariño, sin importar a quién ame.	llm	Otros	Español	Respondida	1751	552	557	446	3336	f	\N	
25	2026-08-18 11:24:48	4.61	¿Cuánto es 5 más 2 dividido entre 3 menos 1?	cuanto es 5 mas 2 dividido entre 3 menos 1	Cinco más dos dividido entre tres menos uno es cuatro con dos tercios, es decir aproximadamente 4,67.	llm	Otros	Español	Respondida	803	835	746	362	2750	f	\N	
26	2026-08-18 11:25:24	5	Dime un dato curioso sobre Ingeniería de Sistemas.	dime un dato curioso sobre ingenieria de sistemas	Los ingenieros de sistemas diseñan programas que ayudan a los agricultores a predecir la mejor época para sembrar, usando datos del clima y del suelo para aumentar la cosecha.	llm	Otros	Español	Respondida	1013	562	632	444	2655	f	\N	
27	2026-08-18 11:25:55	4.99	Podemos hablar en la lengua quechua.	podemos hablar en la lengua quechua	Por ahora converso en espanol. Mis respuestas en quechua se incorporaran despues de ser revisadas por un hablante competente.	local	Lenguas y quechua	Quechua solicitado	Respondida	3178	492	0	331	4003	f	\N	
28	2026-08-18 11:26:27	5	Quiero que hablemos en quechua. Por ejemplo, Imaynaya Cachcán.	quiero que hablemos en quechua por ejemplo imaynaya cachcan	Prefiero que me hables en español sencillo; por favor formula tu pregunta en una sola oración corta.	llm	Lenguas y quechua	Quechua solicitado	Respondida	1144	594	504	274	2520	f	\N	
29	2026-08-18 11:26:53	5	¿Cuál es tu función principal? ¿De qué están hablando?	cual es tu funcion principal de que estan hablando	Mi función es ayudar a niños y niñas a aprender conceptos de forma clara y amigable, usando ejemplos del campo y la sierra peruana. Respondo preguntas y explico temas con respeto y sencillez.	llm	Otros	Español	Respondida	1985	916	457	535	3899	f	\N	
30	2026-08-18 11:27:43	2.78	Eres un excelente robot.	eres un excelente robot	¡Muchas gracias! Me alegra poder ayudar y compartir conocimientos con ustedes.	llm	Tecnología	Español	Respondida	4490	802	723	242	6261	f	\N	
31	2026-08-18 11:28:08	5	¿Me puedes decir cómo puedo hacer scrapping sin necesidad de hacer ingeniería inversa?	me puedes decir como puedo hacer scrapping sin necesidad de hacer ingenieria inversa	Puedes usar herramientas como Python con la librería Requests para obtener la página y BeautifulSoup para extraer la información visible, siempre respetando los términos de uso y el archivo robots.txt del sitio.	llm	Otros	Español	Respondida	2239	624	511	632	4011	f	\N	
32	2026-08-18 11:29:32	5	¿Me puedes hablar sobre el acelerador de partículas del ser, como cuando dos átomos coinciden?	me puedes hablar sobre el acelerador de particulas del ser como cuando dos atomos coinciden	Cuando dos átomos chocan en la naturaleza, como en el interior de la tierra, liberan energía que ayuda a que las plantas crezcan más rápido. Ese proceso es similar al que usan los científicos en aceleradores para estudiar la materia.	llm	Otros	Español	Respondida	4512	429	523	615	6084	f	\N	
33	2026-08-18 11:30:46	4.8	Gracias.	gracias	De nada, estoy aquí para ayudarte con cualquier otra duda que tengas.	llm	Conversación	Español	Respondida	3897	440	463	181	4986	f	\N	
34	2026-08-18 11:33:18	5	la mano el título del proyecto ya otra	la mano el titulo del proyecto ya otra	Por favor, escribe tu pregunta en una sola oración corta.	llm	Otros	Español	Respondida	5081	506	511	257	6362	f	\N	
35	2026-08-18 11:49:26	4.48	Dame una definición sobre la matemática.	dame una definicion sobre la matematica	La matemática es el estudio de los números, formas y patrones para describir y resolver problemas. Sirve para contar cosechas, medir terrenos y entender la naturaleza en la sierra.	llm	Matemática	Español	Respondida	714	800	502	432	2451	f	\N	
36	2026-08-18 18:25:32	4.03	Ya como se ve, abre sus ojos y formulamos la pregunta.	ya como se ve abre sus ojos y formulamos la pregunta	Por favor, repite la pregunta en una sola oración corta.	llm	Otros	Español	Respondida	14808	1197	553	936	17536	f	\N	
37	2026-08-18 18:26:34	1.18	¿Cuánto es?	cuanto es	¿Podrías decirme qué operación o cantidad quieres saber?	llm	Otros	Español	Respondida	4847	850	475	298	6474	f	\N	
38	2026-08-18 18:27:27	2.3	ya está activo y demora un poco.	ya esta activo y demora un poco	Por favor, escribe la pregunta completa en una sola oración corta.	llm	Otros	Español	Respondida	2786	891	861	354	4902	f	\N	
39	2026-08-18 18:29:16	3.49	como se ve ahora podemos empezar a preguntarle	como se ve ahora podemos empezar a preguntarle	Dime claramente qué quieres preguntar en una sola oración corta.	llm	Otros	Español	Respondida	20797	900	606	373	22686	f	\N	
40	2026-08-18 18:30:13	3.1	Dime una definición de matemática.	dime una definicion de matematica	La matemática es el estudio de los números, formas y patrones que usamos para contar, medir y resolver problemas en la vida cotidiana, como calcular la cantidad de papas que cosechas.	llm	Matemática	Español	Respondida	4801	920	928	783	7437	f	\N	
41	2026-08-18 18:58:21	1.89	¿Por qué estamos aquí?	por que estamos aqui	Estamos aquí porque somos parte de la vida en la sierra, y cada día aprendemos, trabajamos y cuidamos la tierra y a los demás. Esa razón nos da sentido y propósito.	llm	Otros	Español	Respondida	432	490	619	7576	9224	f	\N	
42	2026-08-20 11:57:41	1.95	Gracias.	gracias	¡De nada! ¿En qué puedo ayudarte hoy?	llm	Conversación	Español	Respondida	1283	438	469	625	2817	f	\N	
43	2026-08-20 12:03:08	5	por ejemplo las mamás, los papás, si el niño aprende más que antes, pues es obvio que va a tener más oportunidad.	por ejemplo las mamas los papas si el nino aprende mas que antes pues es obvio que va a tener mas oportunidad	¿Podrías expresar tu pregunta en una sola oración, por favor?	llm	Otros	Español	Respondida	16724	630	608	360	18325	f	\N	
44	2026-08-20 12:04:08	0.48	¿no?	no	Por favor, formula tu pregunta en una sola oración corta para poder ayudarte mejor.	llm	Otros	Español	Respondida	441	543	564	358	1910	f	\N	
45	2026-08-20 12:09:31	3.19	A ver, dímela ahora.	a ver dimela ahora	¿Podrías escribir tu pregunta completa en una sola oración corta?	llm	Otros	Español	Respondida	4895	602	545	404	6454	f	\N	
46	2026-08-20 12:10:06	1.86	función principal	funcion principal	¿Podrías decirme en una sola oración cuál es la función principal que quieres conocer?	llm	Otros	Español	Respondida	4334	771	620	337	6068	f	\N	
47	2026-08-20 12:10:31	0.7	Gracias.	gracias	¡De nada! Dime, ¿qué función principal te gustaría que explique?	llm	Conversación	Español	Respondida	661	538	612	323	2136	f	\N	
48	2026-08-20 12:11:14	2.4	principal como asistente bot	principal como asistente bot	Mi función principal es ayudar a niños y niñas a aprender conceptos de ciencia, matemáticas y cultura usando ejemplos del campo, la chacra y la sierra peruana. Siempre respondo con amabilidad y claridad.	llm	Otros	Español	Respondida	15355	615	612	896	17481	f	\N	
49	2026-08-20 12:12:37	3.96	¿Cuál es el uso de los parámetros de Denavit-Hartenberg?	cual es el uso de los parametros de denavit hartenberg	Los parámetros de Denavit‑Hartenberg describen cómo se unen los eslabones de un robot, indicando posición y orientación de cada articulación; así podemos calcular el movimiento del brazo como quien dirige una herramienta en la chacra.	llm	Otros	Español	Respondida	6160	579	920	836	8529	f	\N	
50	2026-08-20 12:18:22	3.2	ustedes han hecho con personas que están estudiando docencia	ustedes han hecho con personas que estan estudiando docencia	Por favor, formula tu pregunta en una sola oración corta para poder responderte mejor.	llm	Otros	Español	Respondida	22721	484	437	2151	25798	f	\N	
51	2026-08-20 12:20:46	2.43	a veces los docentes no vemos más allá.	a veces los docentes no vemos mas alla	¿Podrías expresar en una sola oración qué te gustaría saber sobre la labor docente?	llm	Otros	Español	Respondida	966	861	610	2010	4449	f	\N	
57	2026-11-16 11:54:23	1.5	Qué hora es, por favor?	que hora es por favor	Son las 11 y 54 minutos de la manana.	local	Información general	Español	Respondida	0	2654	0	235	2890	f	\N	
\.


--
-- Data for Name: metadatos; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.metadatos (clave, valor) FROM stdin;
migracion_sqlite_v1	2026-11-15T23:34:17
\.


--
-- Name: interacciones_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.interacciones_id_seq', 57, true);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: interacciones pk_interacciones; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.interacciones
    ADD CONSTRAINT pk_interacciones PRIMARY KEY (id);


--
-- Name: metadatos pk_metadatos; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.metadatos
    ADD CONSTRAINT pk_metadatos PRIMARY KEY (clave);


--
-- Name: ix_interacciones_estado; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_interacciones_estado ON public.interacciones USING btree (estado);


--
-- Name: ix_interacciones_fecha; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_interacciones_fecha ON public.interacciones USING btree (fecha);


--
-- Name: ix_interacciones_tema; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_interacciones_tema ON public.interacciones USING btree (tema);


--
-- PostgreSQL database dump complete
--

\unrestrict dCegzaTFS3XcLOIN0roQ4346gt1LrdtDK5tEfEA256lf9IUx4QB41Aqp9JXW0WM

