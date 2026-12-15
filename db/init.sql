\set ON_ERROR_STOP on
\getenv app_password LAB4_PG_APP_PASSWORD
\getenv dashboard_password LAB4_PG_DASHBOARD_PASSWORD

BEGIN;

CREATE ROLE lab4_app LOGIN PASSWORD :'app_password';
CREATE ROLE lab4_dashboard LOGIN PASSWORD :'dashboard_password';

REVOKE ALL ON DATABASE avtoservice_lab4 FROM PUBLIC;
GRANT CONNECT ON DATABASE avtoservice_lab4 TO lab4_app, lab4_dashboard;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO lab4_app, lab4_dashboard;

\ir lab4-db/schema.sql
\ir lab4-db/seed.sql
\ir lab4-db/migrations/002_report_event_outbox.sql

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lab4_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO lab4_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO lab4_dashboard;

COMMIT;
