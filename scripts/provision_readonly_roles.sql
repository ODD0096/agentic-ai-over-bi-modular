-- Per-tenant read-only login role for a tenant warehouse database (the second layer behind harness/sql_guard).
--
-- NOT RUN AUTOMATICALLY. Run once per tenant warehouse, as the database owner or a superuser, connected to THAT
-- database:
--
--   psql "postgresql://postgres:...@postgres:5432/<tenant_db>" \
--        -v ro_role=ro_<tenant_db> -v ro_password='<generated secret>' -v owner_role=<role that creates tables> \
--        -f scripts/provision_readonly_roles.sql
--
-- Then give the application the role's URI (connectors/postgres.py reads it; nothing else changes):
--
--   AO_WAREHOUSE_RO_DSN_<TENANT_DB>=postgresql://ro_<tenant_db>:<secret>@postgres:5432/<tenant_db>
--   (<TENANT_DB> = the database name upper-cased, every non-alphanumeric character as "_")
--
-- Re-running is safe: the role is created or altered, grants are idempotent. Rotate the password by re-running with a
-- new -v ro_password and updating the env var.

\set ON_ERROR_STOP on

-- 1. The role: can log in, nothing else. No superuser, no role/db creation, no replication, no RLS bypass, does not
--    inherit any other role's rights.
SELECT format(
  'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 20',
  :'ro_role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'ro_role') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS '
              'CONNECTION LIMIT 20 PASSWORD %L', :'ro_role', :'ro_password') \gexec

-- 2. Server-side defaults for every session of the role (cannot be relied on alone: a session SET could change
--    them, which is why sql_guard refuses SET/set_config and the connector opens READ ONLY transactions).
SELECT format('ALTER ROLE %I IN DATABASE %I SET default_transaction_read_only = on', :'ro_role', current_database()) \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I SET statement_timeout = %L', :'ro_role', current_database(), '60s') \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I SET lock_timeout = %L', :'ro_role', current_database(), '5s') \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I SET idle_in_transaction_session_timeout = %L', :'ro_role', current_database(), '60s') \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I SET temp_file_limit = %L', :'ro_role', current_database(), '1GB') \gexec

-- 3. Connect to this database only; no temporary tables.
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'ro_role') \gexec
SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM %I', current_database(), :'ro_role') \gexec
-- PUBLIC holds TEMPORARY (and CONNECT) by default and every role inherits PUBLIC. Revoking from PUBLIC is right for a
-- warehouse but affects every role without its own grant: review, then uncomment.
-- SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database()) \gexec
-- SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', current_database()) \gexec

-- 4. No object creation anywhere (PostgreSQL < 15 lets PUBLIC create in schema public).
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- 5. SELECT on every existing table/view/matview of the user schemas, and USAGE on those schemas. Nothing on
--    sequences (nextval/setval need UPDATE/USAGE) and nothing on functions beyond PUBLIC's defaults.
SELECT format('GRANT USAGE ON SCHEMA %I TO %I', n.nspname, :'ro_role')
  FROM pg_namespace n
 WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\_%' \gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO %I', n.nspname, :'ro_role')
  FROM pg_namespace n
 WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\_%' \gexec

-- 6. Tables the owner creates later (new loads, re-seeds) are readable without re-running this script.
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA %I GRANT SELECT ON TABLES TO %I',
              :'owner_role', n.nspname, :'ro_role')
  FROM pg_namespace n
 WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\_%' \gexec

-- 7. Make sure the role holds no dangerous predefined roles (file and program access, signalling backends).
SELECT format('REVOKE %I FROM %I', r, :'ro_role')
  FROM unnest(ARRAY['pg_read_server_files', 'pg_write_server_files', 'pg_execute_server_program',
                    'pg_signal_backend', 'pg_read_all_settings', 'pg_read_all_stats', 'pg_monitor']) AS r
 WHERE pg_has_role(:'ro_role', r, 'MEMBER') \gexec

-- 8. Verify (read the output): must show rolsuper=f and the role settings above; the write test must fail.
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolinherit
  FROM pg_roles WHERE rolname = :'ro_role';
SELECT setconfig FROM pg_db_role_setting s JOIN pg_roles r ON r.oid = s.setrole WHERE r.rolname = :'ro_role';
