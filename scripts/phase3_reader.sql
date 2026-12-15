BEGIN;

DO $provision$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eas550_reader') THEN
        CREATE ROLE eas550_reader LOGIN NOINHERIT;
    END IF;
    IF EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'eas550_reader'
          AND (NOT rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT 1 FROM pg_auth_members WHERE member = 'eas550_reader'::regrole
    ) THEN
        RAISE EXCEPTION 'Use a dedicated unprivileged eas550_reader login with no role memberships.';
    END IF;
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO eas550_reader', current_database());
END
$provision$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA analytics TO eas550_reader;
GRANT SELECT ON analytics.fact_encounters, analytics.dim_patients, analytics.dim_organizations TO eas550_reader;
ALTER ROLE eas550_reader SET default_transaction_read_only = on;
ALTER ROLE eas550_reader SET statement_timeout = '8s';


DO $check$
DECLARE
    reader CONSTANT oid := 'eas550_reader'::regrole;
BEGIN
    IF has_database_privilege(reader, current_database(), 'CREATE,TEMPORARY')
       OR has_schema_privilege(reader, 'source', 'USAGE')
       OR EXISTS (
           SELECT 1 FROM pg_namespace AS n
           WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
             AND has_schema_privilege(reader, n.oid, 'CREATE')
       )
       OR EXISTS (
           SELECT 1 FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
           WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
             AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
             AND (c.relowner = reader
                  OR has_table_privilege(reader, c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_any_column_privilege(reader, c.oid, 'INSERT,UPDATE,REFERENCES')
                  OR (has_schema_privilege(reader, n.oid, 'USAGE')
                      AND has_any_column_privilege(reader, c.oid, 'SELECT')
                      AND c.oid NOT IN ('analytics.fact_encounters'::regclass,
                                        'analytics.dim_patients'::regclass,
                                        'analytics.dim_organizations'::regclass)))
       ) THEN
        RAISE EXCEPTION 'The reader has access beyond this project''s three analytical tables.';
    END IF;
END
$check$;

COMMIT;
