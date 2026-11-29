USE smartcampus_phase1;

INSERT INTO users (full_name, email, password_hash, role, department, semester)
VALUES
    (
        'SmartCampus Administrator',
        'admin@smartcampus.local',
        'pbkdf2:sha256:600000$p00TMLa2kY85ifHA$be9f97acb9243e17c61efa30c56a6d7e98d5a459f5421353f909f829c29285ea',
        'admin',
        'Computer Science',
        NULL
    ),
    (
        'Demo Student',
        'student@smartcampus.local',
        'pbkdf2:sha256:600000$TYAEBJWPpPqmZ-q9$9baa3cc4ee05d26eb93ff6f7971fccd111ece137f48f71b2da5560f95c4ce911',
        'student',
        'Computer Science',
        3
    )
ON DUPLICATE KEY UPDATE
    full_name = VALUES(full_name),
    password_hash = VALUES(password_hash),
    role = VALUES(role),
    department = VALUES(department),
    semester = VALUES(semester);

INSERT INTO subjects (code, name, description, semester)
VALUES
    ('PE', 'Prompt Engineering', 'Prompt design and interaction with generative systems.', 5),
    ('FAFL', 'Finite Automata and Formal Languages', 'Formal languages, automata, and computation.', 5),
    ('SE', 'Software Engineering', 'Software development methods and practices.', 5),
    ('WT', 'Web Technologies', 'Technologies and standards for building web applications.', 5),
    ('SS', 'Soft Skill', 'Communication, teamwork, and professional skills.', 5),
    ('EVS', 'Environmental Studies', 'Environmental concepts and sustainability.', 5),
    ('DBMS', 'Database Management Systems', 'Relational databases and SQL.', 5)
ON DUPLICATE KEY UPDATE
    name = VALUES(name),
    description = VALUES(description),
    semester = VALUES(semester);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Database Fundamentals', 'Database concepts and architecture.', 1
FROM subjects WHERE code = 'DBMS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Relational Model', 'Relations, keys, and integrity constraints.', 2
FROM subjects WHERE code = 'DBMS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Normalization', 'Functional dependencies and normal forms.', 3
FROM subjects WHERE code = 'DBMS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Transactions', 'Transaction properties and concurrency control.', 4
FROM subjects WHERE code = 'DBMS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Process Management', 'Processes, threads, and scheduling.', 1
FROM subjects WHERE code = 'OS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Memory Management', 'Virtual memory and memory allocation.', 2
FROM subjects WHERE code = 'OS'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'TCP/IP Model', 'Layers and protocols in the TCP/IP model.', 1
FROM subjects WHERE code = 'CN'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Routing', 'Routing concepts and algorithms.', 2
FROM subjects WHERE code = 'CN'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Arrays and Linked Lists', 'Linear data structures and operations.', 1
FROM subjects WHERE code = 'DSA'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Sorting and Searching', 'Common sorting and searching algorithms.', 2
FROM subjects WHERE code = 'DSA'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);

INSERT INTO topics (subject_id, name, description, display_order)
SELECT id, 'Software Development Life Cycle', 'Phases and models of software development.', 1
FROM subjects WHERE code = 'SE'
ON DUPLICATE KEY UPDATE description = VALUES(description), display_order = VALUES(display_order);
