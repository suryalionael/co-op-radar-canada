-- Co-op Radar Canada warehouse (Azure SQL). Run by `python -m pipeline.cli load-warehouse` before every
-- load; every statement is safe to run again. Batches are separated by lines holding only GO.

IF SCHEMA_ID('radar') IS NULL EXEC('CREATE SCHEMA radar');
GO

IF OBJECT_ID('radar.companies') IS NULL
CREATE TABLE radar.companies (
    id              NVARCHAR(100)  NOT NULL PRIMARY KEY,
    name            NVARCHAR(200)  NOT NULL,
    sector          NVARCHAR(100)  NULL,
    show_on_site    BIT            NOT NULL,
    board_type      NVARCHAR(20)   NULL,
    board_token     NVARCHAR(200)  NULL,
    hq_province     NVARCHAR(16)   NULL,
    hiring_months   NVARCHAR(100)  NULL,
    website         NVARCHAR(500)  NULL,
    careers_url     NVARCHAR(500)  NULL
);
GO

IF OBJECT_ID('radar.postings') IS NULL
CREATE TABLE radar.postings (
    id                  NVARCHAR(64)   NOT NULL PRIMARY KEY,
    source              NVARCHAR(20)   NOT NULL,
    employer_id         NVARCHAR(100)  NOT NULL,
    title               NVARCHAR(500)  NOT NULL,
    url                 NVARCHAR(1000) NOT NULL,
    location_raw        NVARCHAR(MAX)  NULL,  -- some postings list dozens of offices
    in_canada           BIT            NOT NULL,
    province            NVARCHAR(16)   NULL,
    provinces           NVARCHAR(200)  NULL,  -- ";"-separated, posting order
    remote              NVARCHAR(16)   NULL,
    term                NVARCHAR(40)   NULL,
    terms               NVARCHAR(200)  NULL,  -- ";"-separated
    term_status         NVARCHAR(16)   NULL,
    term_start          DATE           NULL,
    term_end            DATE           NULL,
    duration_months     NVARCHAR(60)   NULL,  -- ";"-separated options, e.g. "4;8"
    duration_min_months DECIMAL(4, 1)  NULL,
    duration_max_months DECIMAL(4, 1)  NULL,
    duration_is_range   BIT            NOT NULL,
    duration_status     NVARCHAR(24)   NOT NULL,
    track               NVARCHAR(32)   NULL,
    is_student_role     BIT            NOT NULL,
    role_type           NVARCHAR(24)   NULL,
    status              NVARCHAR(16)   NOT NULL,
    first_seen          DATE           NOT NULL,
    last_seen           DATE           NOT NULL,
    posted_on           DATE           NULL,
    deadline            DATE           NULL
);
GO

-- Facts read from the posting text (added Dec 2026); columns are added to older tables in place.
IF COL_LENGTH('radar.postings', 'pay_min') IS NULL ALTER TABLE radar.postings ADD pay_min DECIMAL(10, 2) NULL;
GO
IF COL_LENGTH('radar.postings', 'pay_max') IS NULL ALTER TABLE radar.postings ADD pay_max DECIMAL(10, 2) NULL;
GO
IF COL_LENGTH('radar.postings', 'pay_period') IS NULL ALTER TABLE radar.postings ADD pay_period NVARCHAR(8) NULL;
GO
IF COL_LENGTH('radar.postings', 'pay_currency') IS NULL ALTER TABLE radar.postings ADD pay_currency NVARCHAR(3) NULL;
GO
IF COL_LENGTH('radar.postings', 'work_auth') IS NULL ALTER TABLE radar.postings ADD work_auth NVARCHAR(24) NULL;
GO
IF COL_LENGTH('radar.postings', 'existing_vacancy') IS NULL ALTER TABLE radar.postings ADD existing_vacancy BIT NULL;
GO
IF COL_LENGTH('radar.postings', 'ai_screening') IS NULL ALTER TABLE radar.postings ADD ai_screening BIT NULL;
GO

-- Older tables have location_raw NVARCHAR(1000), too short for postings that list every office (Dec 2026).
-- COL_LENGTH is -1 once the column is NVARCHAR(MAX), so this runs once.
IF COL_LENGTH('radar.postings', 'location_raw') <> -1 ALTER TABLE radar.postings ALTER COLUMN location_raw NVARCHAR(MAX) NULL;
GO

IF OBJECT_ID('radar.program_pages') IS NULL
CREATE TABLE radar.program_pages (
    program_id      NVARCHAR(100)  NOT NULL PRIMARY KEY,
    employer_id     NVARCHAR(100)  NOT NULL,
    name            NVARCHAR(300)  NOT NULL,
    url             NVARCHAR(1000) NOT NULL,
    last_checked    DATE           NULL,
    last_fetch_ok   BIT            NOT NULL,
    last_changed    DATE           NULL,
    expected_open   DATE           NULL
);
GO

IF OBJECT_ID('radar.program_changes') IS NULL
CREATE TABLE radar.program_changes (
    program_id      NVARCHAR(100)  NOT NULL,
    changed_on      DATE           NOT NULL,
    kind            NVARCHAR(32)   NOT NULL,
    change_excerpt  NVARCHAR(MAX)  NULL
);
GO

IF OBJECT_ID('radar.load_runs') IS NULL
CREATE TABLE radar.load_runs (
    id          INT IDENTITY(1, 1) PRIMARY KEY,
    loaded_at   DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME(),
    git_sha     NVARCHAR(40)   NULL,
    postings    INT            NOT NULL,
    companies   INT            NOT NULL
);
GO

-- What the site lists: open Canadian student postings at companies shown on the site.
CREATE OR ALTER VIEW radar.v_open_student_postings AS
SELECT p.*, c.name AS employer
FROM radar.postings AS p
JOIN radar.companies AS c ON c.id = p.employer_id
WHERE p.status = 'open' AND p.in_canada = 1 AND p.is_student_role = 1 AND c.show_on_site = 1;
GO

-- New student postings per week, by first-seen date (Monday weeks), at companies shown on the site.
CREATE OR ALTER VIEW radar.v_weekly_new_postings AS
SELECT DATEADD(DAY, -((DATEPART(WEEKDAY, p.first_seen) + @@DATEFIRST - 2) % 7), p.first_seen) AS week_start,
       COUNT(*) AS new_postings
FROM radar.postings AS p
JOIN radar.companies AS c ON c.id = p.employer_id
WHERE p.in_canada = 1 AND p.is_student_role = 1 AND c.show_on_site = 1
GROUP BY DATEADD(DAY, -((DATEPART(WEEKDAY, p.first_seen) + @@DATEFIRST - 2) % 7), p.first_seen);
GO
