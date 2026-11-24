-- Least-privilege database roles for the application (review of 11 Nov 2026, S6 and P2; roadmap spec 0.5).
--
-- NOT RUN AUTOMATICALLY. Run as a superuser (or the database owner), connected to the database it is for. Two uses:
--
-- 1. A forecast WRITER for one organisation's warehouse: may create and write schema `predictive` of that database
--    and nothing else. Forecast publishing (auto_ontology/server/predict/forecasts.py) uses it, in one transaction,
--    and refuses to publish without it.
--
--      psql "postgresql://postgres:...@postgres:5432/<tenant_db>" \
--           -v writer_role=pw_<tenant_db> -v writer_password='<generated secret>' \
--           [-v ro_role=ro_<tenant_db>] \
--           -f scripts/provision_app_roles.sql
--
--      AO_WAREHOUSE_WRITER_DSN_<TENANT_DB>=postgresql://pw_<tenant_db>:<secret>@postgres:5432/<tenant_db>
--      (<TENANT_DB> = the database name upper-cased, every non-alphanumeric character as "_")
--
--    With ro_role (scripts/provision_readonly_roles.sql), the read-only role can read what the writer publishes.
--
-- 2. An APPLICATION role for one store database (auto_ontology, platform_store, ecl_narrator, …): reads and writes
--    rows, creates objects in schema public, is not a superuser and cannot create databases or roles.
--
--      psql "postgresql://postgres:...@postgres:5432/<store_db>" \
--           -v app_role=app_<store_db> -v app_password='<generated secret>' -v owner_role=postgres \
--           [-v take_ownership=1] \
--           -f scripts/provision_app_roles.sql
--
--      AO_APP_DSN_<STORE_DB>=postgresql://app_<store_db>:<secret>@postgres:5432/<store_db>
--
--    The stores add columns and tables at run time (CREATE/ALTER … IF NOT EXISTS), which needs ownership of the
--    tables: take_ownership=1 hands every table, view and sequence of schema public to the role. Until the schema is
--    under migration control (roadmap spec 4.2) that is the price of not running as a superuser; review it first.
--
-- Re-running is safe: roles are created or altered, grants are idempotent. Rotate a password by re-running with a new
-- one and updating the env var.

\set ON_ERROR_STOP on

\if :{?writer_role}
-- ------------------------------------------------------------------------------------------- 1. forecast writer
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS '
              'CONNECTION LIMIT 5', :'writer_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'writer_role') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS '
              'CONNECTION LIMIT 5 PASSWORD %L', :'writer_role', :'writer_password') \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I SET statement_timeout = %L', :'writer_role', current_database(), '60s') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'writer_role') \gexec
SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM %I', current_database(), :'writer_role') \gexec

-- its own schema, and nothing in any other: no CREATE in public (PostgreSQL < 15 grants it to PUBLIC)
CREATE SCHEMA IF NOT EXISTS predictive;
SELECT format('ALTER SCHEMA predictive OWNER TO %I', :'writer_role') \gexec
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
-- what earlier runs published as the superuser becomes the writer's (it appends to it)
SELECT format('ALTER TABLE predictive.%I OWNER TO %I', c.relname, :'writer_role')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'predictive' AND c.relkind IN ('r', 'p', 'v', 'm') \gexec

\if :{?ro_role}
SELECT format('GRANT USAGE ON SCHEMA predictive TO %I', :'ro_role') \gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA predictive TO %I', :'ro_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA predictive GRANT SELECT ON TABLES TO %I',
              :'writer_role', :'ro_role') \gexec
\endif
\endif

\if :{?app_role}
-- ------------------------------------------------------------------------------------------- 2. store application role
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS '
              'CONNECTION LIMIT 60', :'app_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS '
              'CONNECTION LIMIT 60 PASSWORD %L', :'app_role', :'app_password') \gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO %I', current_database(), :'app_role') \gexec
SELECT format('GRANT USAGE, CREATE ON SCHEMA public TO %I', :'app_role') \gexec
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO %I', :'app_role') \gexec
SELECT format('GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO %I', :'app_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I',
              :'owner_role', :'app_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO %I',
              :'owner_role', :'app_role') \gexec

\if :{?take_ownership}
SELECT format('ALTER %s public.%I OWNER TO %I',
              CASE c.relkind WHEN 'S' THEN 'SEQUENCE' WHEN 'v' THEN 'VIEW' WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END,
              c.relname, :'app_role')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
   AND NOT (c.relkind = 'S' AND EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype IN ('a', 'i'))) \gexec
\endif
\endif
