-- Phase 1: organisation (EOM), projects, tasks, artifacts and the append-only event log (ADR-0014).

CREATE TABLE org_department (
    id text PRIMARY KEY,
    name text NOT NULL
);

CREATE TABLE org_role (
    id text PRIMARY KEY,
    name text NOT NULL,
    permissions text[] NOT NULL
);

CREATE TABLE org_member (
    id text PRIMARY KEY,
    uuid uuid NOT NULL UNIQUE,
    name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('human', 'agent')),
    department text NOT NULL REFERENCES org_department,
    roles text[] NOT NULL,
    competencies text[] NOT NULL,
    service text,
    CHECK ((kind = 'agent') = (service IS NOT NULL))
);

CREATE TABLE project (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    workflow text NOT NULL,
    workflow_version text NOT NULL,
    domain text NOT NULL,
    data_classification text NOT NULL CHECK (data_classification IN ('public', 'internal', 'confidential', 'restricted')),
    directory text NOT NULL,
    parameters jsonb NOT NULL,
    created_by text NOT NULL REFERENCES org_member,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE task (
    id uuid PRIMARY KEY,
    project uuid NOT NULL REFERENCES project,
    key text NOT NULL,
    position integer NOT NULL,
    title text NOT NULL,
    department text NOT NULL REFERENCES org_department,
    permission text NOT NULL,
    service text,
    gate boolean NOT NULL DEFAULT false,
    verifies text[] NOT NULL DEFAULT '{}',
    depends_on text[] NOT NULL DEFAULT '{}',
    status text NOT NULL CHECK (status IN (
        'pending', 'ready', 'running', 'done', 'failed', 'awaiting_approval', 'approved', 'rejected')),
    assignee text REFERENCES org_member,
    attempt integer NOT NULL DEFAULT 0,  -- incremented each time the task runs
    result jsonb,
    error text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project, key)
);

CREATE TABLE artifact (
    id uuid PRIMARY KEY,
    project uuid NOT NULL REFERENCES project,
    task uuid NOT NULL REFERENCES task,
    attempt integer NOT NULL,  -- files of earlier attempts stay recorded (v4 §10.2)
    name text NOT NULL,
    path text NOT NULL,
    sha256 text NOT NULL,
    producer_version text NOT NULL,  -- service, skill or generator version that wrote it
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (task, attempt, name)
);

-- Artifacts an attempt of a task consumed, with the hash it saw.
CREATE TABLE task_input (
    task uuid NOT NULL REFERENCES task,
    attempt integer NOT NULL,
    artifact uuid NOT NULL REFERENCES artifact,
    sha256 text NOT NULL,
    PRIMARY KEY (task, attempt, artifact)
);

CREATE TABLE event (
    id bigserial PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    project uuid REFERENCES project,
    task uuid REFERENCES task,
    actor text NOT NULL,
    action text NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX ON event (task);

CREATE FUNCTION event_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'the event log is append-only (% refused)', TG_OP;
END;
$$;
CREATE TRIGGER event_append_only BEFORE UPDATE OR DELETE ON event
    FOR EACH ROW EXECUTE FUNCTION event_append_only();
CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON event
    FOR EACH STATEMENT EXECUTE FUNCTION event_append_only();
