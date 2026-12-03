-- Source of truth for the database. Applied by app.db.models.apply_schema().
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE institution (
    id serial PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name_fr text NOT NULL,
    name_ar text,
    city text,
    website text,
    contact_phone text,
    contact_email text,
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT institution_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT institution_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE program (
    id serial PRIMARY KEY,
    code text NOT NULL UNIQUE,
    institution_id integer NOT NULL REFERENCES institution(id),
    name_fr text,
    name_ar text,
    degree_level text,
    duration_years integer,
    teaching_language text,
    annual_fee_mru integer,
    places integer,
    description_fr text,
    description_ar text,
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT program_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT program_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE admission_rule (
    id serial PRIMARY KEY,
    program_id integer NOT NULL UNIQUE REFERENCES program(id),
    accepted_series text,
    selection_method text,
    exam_info_fr text,
    exam_info_ar text,
    application_deadline date,
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT admission_rule_method_known CHECK (selection_method IS NULL
        OR selection_method IN ('bac_ranking','exam','dossier','open')),
    CONSTRAINT admission_rule_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT admission_rule_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE cutoff_history (
    id serial PRIMARY KEY,
    program_id integer NOT NULL REFERENCES program(id),
    year integer NOT NULL,
    bac_series text NOT NULL,
    first_admitted_rank integer,
    last_admitted_rank integer NOT NULL,
    capacity integer,
    is_full boolean,  -- NULL = fill unknown (capacity not published, spec 2026-12-03b)
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT cutoff_history_unique UNIQUE NULLS NOT DISTINCT (program_id, year, bac_series),
    CONSTRAINT cutoff_history_last_rank_positive CHECK (last_admitted_rank > 0),
    CONSTRAINT cutoff_history_first_rank_positive CHECK (first_admitted_rank IS NULL OR first_admitted_rank > 0),
    CONSTRAINT cutoff_history_capacity_nonneg CHECK (capacity IS NULL OR capacity >= 0),
    CONSTRAINT cutoff_history_rank_order CHECK (first_admitted_rank IS NULL OR first_admitted_rank <= last_admitted_rank),
    CONSTRAINT cutoff_history_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT cutoff_history_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE procedure (
    id serial PRIMARY KEY,
    code text NOT NULL UNIQUE,
    institution_id integer REFERENCES institution(id),
    name_fr text,
    name_ar text,
    steps_fr text,
    steps_ar text,
    documents_fr text,
    documents_ar text,
    deadline text,
    office_contact text,
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT procedure_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT procedure_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE document (
    id serial PRIMARY KEY,
    sha256 text NOT NULL UNIQUE,
    file text NOT NULL,
    title text,
    language text,
    institution_id integer REFERENCES institution(id),
    source_url text,
    verified_on date,
    status text NOT NULL DEFAULT 'draft',
    basis text,
    CONSTRAINT document_status_known CHECK (status IN ('draft','official','estimate')),
    CONSTRAINT document_estimate_basis CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')
);

CREATE TABLE chunk (
    id serial PRIMARY KEY,
    document_id integer NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    ordinal integer NOT NULL,
    content text NOT NULL,
    content_norm text NOT NULL,
    embedding vector(1024),
    UNIQUE (document_id, ordinal)
);
CREATE INDEX chunk_content_norm_fts ON chunk USING gin (to_tsvector('simple', content_norm));
