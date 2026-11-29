USE smartcampus_phase1;

ALTER TABLE subjects
    ADD COLUMN semester TINYINT UNSIGNED NULL AFTER description,
    ADD CONSTRAINT chk_subjects_semester
        CHECK (semester IS NULL OR semester BETWEEN 1 AND 8);

UPDATE subjects
SET code = 'FAFL',
    name = 'Finite Automata and Formal Languages',
    description = 'Formal languages, automata, and computation.',
    semester = 5
WHERE code = 'BCSA501C' AND name = 'FAFL';

UPDATE subjects
SET name = 'Database Management Systems',
    description = 'Relational databases and SQL.',
    semester = 5
WHERE code = 'DBMS';

UPDATE subjects
SET name = 'Software Engineering',
    description = 'Software development methods and practices.',
    semester = 5
WHERE code = 'SE';

INSERT INTO subjects (code, name, description, semester)
VALUES
    ('PE', 'Prompt Engineering', 'Prompt design and interaction with generative systems.', 5),
    ('WT', 'Web Technologies', 'Technologies and standards for building web applications.', 5),
    ('SS', 'Soft Skill', 'Communication, teamwork, and professional skills.', 5),
    ('EVS', 'Environmental Studies', 'Environmental concepts and sustainability.', 5)
ON DUPLICATE KEY UPDATE
    name = VALUES(name),
    description = VALUES(description),
    semester = VALUES(semester);
