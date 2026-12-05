-- Viper tickets schema (MySQL). Apply once before enabling ticket commands.

CREATE TABLE IF NOT EXISTS viper_tickets (
    channel_id BIGINT NOT NULL PRIMARY KEY,
    owner_id BIGINT NOT NULL,
    type VARCHAR(255) NULL,
    opened_at BIGINT NOT NULL,
    number INT NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    closed_by_id BIGINT NULL,
    closed_at BIGINT NULL,
    reason TEXT NULL,
    name VARCHAR(255) NULL,
    transcript TEXT NULL,
    privated VARCHAR(32) NULL,
    INDEX idx_tickets_owner_active (owner_id, is_active),
    INDEX idx_tickets_active_opened (is_active, opened_at),
    INDEX idx_tickets_number (number)
);

CREATE TABLE IF NOT EXISTS viper_blacklists (
    user_id BIGINT NOT NULL PRIMARY KEY,
    reason TEXT NOT NULL,
    staff_id BIGINT NOT NULL,
    unblacklist_at BIGINT NOT NULL,
    created_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS viper_staff_statistics (
    user_id BIGINT NOT NULL PRIMARY KEY,
    tickets_closed INT NOT NULL DEFAULT 0,
    messages_sent INT NOT NULL DEFAULT 0,
    warnings INT NOT NULL DEFAULT 0,
    mutes INT NOT NULL DEFAULT 0,
    temp_bans INT NOT NULL DEFAULT 0,
    bans INT NOT NULL DEFAULT 0,
    screenshares INT NOT NULL DEFAULT 0,
    manual_bans INT NOT NULL DEFAULT 0,
    blacklists INT NOT NULL DEFAULT 0,
    revives INT NOT NULL DEFAULT 0,
    appeals INT NOT NULL DEFAULT 0,
    threads_locked INT NOT NULL DEFAULT 0,
    strike_team_votes INT NOT NULL DEFAULT 0,
    characters_sent INT NOT NULL DEFAULT 0,
    punishment_requests INT NOT NULL DEFAULT 0
);
