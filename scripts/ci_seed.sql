-- The one fixed teacher the older tests and the local-dev auth fallback point at.
-- Loaded only by docker-compose.ci.yml, never in production.
CREATE ROLE lulia_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
INSERT INTO teachers (teacher_id, email, name)
VALUES ('00000000-0000-0000-0000-000000000001', 'ci-seed@lulia.example', 'CI Seed Teacher')
ON CONFLICT DO NOTHING;
