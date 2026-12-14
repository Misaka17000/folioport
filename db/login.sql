-- Additive migration for both empty volumes and earlier FolioPort dev libraries.
-- No change to upstream tables. Existing CLI keys continue to work.
CREATE TABLE IF NOT EXISTS fp_master.fp_passwords (
    userID INT UNSIGNED PRIMARY KEY,
    passwordHash VARCHAR(255) CHARACTER SET ascii NOT NULL,
    FOREIGN KEY (userID) REFERENCES fp_master.users (userID) ON DELETE CASCADE
);
