USE smartcampus_phase1;

CREATE TABLE IF NOT EXISTS question_papers (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    resource_id BIGINT UNSIGNED NULL,
    subject_id BIGINT UNSIGNED NOT NULL,
    uploaded_by BIGINT UNSIGNED NOT NULL,
    paper_year YEAR NOT NULL,
    semester TINYINT UNSIGNED NULL,
    exam_type VARCHAR(80) NULL,
    status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_question_papers_resource (resource_id),
    KEY idx_question_papers_subject_year (subject_id, paper_year, status),
    KEY idx_question_papers_uploader (uploaded_by, created_at),
    CONSTRAINT fk_question_papers_resource
        FOREIGN KEY (resource_id) REFERENCES resources (id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_question_papers_subject
        FOREIGN KEY (subject_id) REFERENCES subjects (id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_question_papers_uploader
        FOREIGN KEY (uploaded_by) REFERENCES users (id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_question_papers_semester
        CHECK (semester IS NULL OR semester BETWEEN 1 AND 12)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS question_topics (
    question_paper_id BIGINT UNSIGNED NOT NULL,
    topic_id BIGINT UNSIGNED NOT NULL,
    occurrence_count SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (question_paper_id, topic_id),
    KEY idx_question_topics_topic (topic_id),
    CONSTRAINT fk_question_topics_paper
        FOREIGN KEY (question_paper_id) REFERENCES question_papers (id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_question_topics_topic
        FOREIGN KEY (topic_id) REFERENCES topics (id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS study_plans (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    subject_id BIGINT UNSIGNED NOT NULL,
    topic_id BIGINT UNSIGNED NULL,
    title VARCHAR(200) NOT NULL,
    planned_hours DECIMAL(5, 2) NOT NULL DEFAULT 1.00,
    priority ENUM('low', 'medium', 'high') NOT NULL DEFAULT 'medium',
    deadline DATE NULL,
    status ENUM('planned', 'in_progress', 'completed', 'skipped')
        NOT NULL DEFAULT 'planned',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_study_plans_user_status (user_id, status, deadline),
    KEY idx_study_plans_subject_topic (subject_id, topic_id),
    CONSTRAINT fk_study_plans_user
        FOREIGN KEY (user_id) REFERENCES users (id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_study_plans_subject
        FOREIGN KEY (subject_id) REFERENCES subjects (id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_study_plans_topic_subject
        FOREIGN KEY (topic_id, subject_id) REFERENCES topics (id, subject_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_study_plans_hours CHECK (planned_hours > 0)
) ENGINE=InnoDB;
