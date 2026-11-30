--
-- PostgreSQL database dump
--

\restrict BlT7eWj4netR0mK6pzR4DkkeYyHQ8RKbdZyygS1A7Xm3O9EzLine1usk7GJsF2i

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

\unrestrict BlT7eWj4netR0mK6pzR4DkkeYyHQ8RKbdZyygS1A7Xm3O9EzLine1usk7GJsF2i

