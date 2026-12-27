-- Creates the three users of the project. The image of PostgreSQL runs it with psql, as the
-- superuser, when the volume is empty. What each user may do in each table is in the migrations.

\set ON_ERROR_STOP on
\getenv owner_password POSTGRES_OWNER_PASSWORD
\getenv consumer_password POSTGRES_CONSUMER_PASSWORD
\getenv mcp_password POSTGRES_MCP_PASSWORD

-- The Rattle client does not have SASLprep, which changes nothing in printable ASCII (ADR 3).
SELECT concat(:'owner_password', :'consumer_password', :'mcp_password') COLLATE "C"
    ~ '^[\x20-\x7E]+$' AS is_ascii \gset
\if :is_ascii
\else
DO $$ BEGIN RAISE EXCEPTION 'The passwords must have only printable ASCII characters'; END $$;
\endif

-- Owns the tables and runs the migrations.
CREATE ROLE tremor_owner LOGIN PASSWORD :'owner_password';
-- Writes the events, from Rattle.
CREATE ROLE tremor_consumer LOGIN PASSWORD :'consumer_password';
-- Answers the questions of the MCP server.
CREATE ROLE tremor_mcp LOGIN PASSWORD :'mcp_password' CONNECTION LIMIT 5;

-- After an ANALYZE, PostgreSQL would plan the command of the IDs again in almost every call. This is
-- for all the commands of this user, also new ones (ADR 62).
ALTER ROLE tremor_consumer SET plan_cache_mode = force_generic_plan;

ALTER ROLE tremor_mcp SET default_transaction_read_only = on;
ALTER ROLE tremor_mcp SET statement_timeout = '5s';
ALTER ROLE tremor_mcp SET idle_in_transaction_session_timeout = '10s';

-- By default, anybody may connect to a database and create temporary tables in it.
ALTER DATABASE tremor OWNER TO tremor_owner;
REVOKE ALL ON DATABASE tremor FROM PUBLIC;
GRANT CONNECT ON DATABASE tremor TO tremor_consumer, tremor_mcp;
