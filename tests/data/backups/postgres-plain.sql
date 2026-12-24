--
-- PostgreSQL database dump
--

SET statement_timeout = 0;
SELECT pg_catalog.set_config('search_path', '', false);

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE TABLE public.items (
    id integer NOT NULL,
    embedding public.vector(3)
);

CREATE TABLE public.events (
    id integer,
    at date
)
PARTITION BY RANGE (at);

CREATE TABLE public.events_2026 (
    id integer,
    at date
);

ALTER TABLE ONLY public.events ATTACH PARTITION public.events_2026 FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');

CREATE TABLE public.empty (
    id integer
);

CREATE TABLE public."Odd Name" (
    id integer
);

CREATE VIEW public.item_view AS
 SELECT id
   FROM public.items;

COPY public.items (id, embedding) FROM stdin;
1	[1,2,3]
2	a value holding \\. and COPY public.empty (id) FROM stdin; inside
\.


COPY public.events_2026 (id, at) FROM stdin;
1	2026-01-01
\.


COPY public."Odd Name" (id) FROM stdin;
7
\.


COPY public.empty (id) FROM stdin;
\.


--
-- PostgreSQL database dump complete
--
