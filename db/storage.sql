-- Keep compressed full text in the same InnoDB transaction as its version.
CREATE TABLE IF NOT EXISTS fp_shard.fp_fulltext (
    itemID BIGINT UNSIGNED PRIMARY KEY,
    payload LONGBLOB NOT NULL,
    FOREIGN KEY (itemID) REFERENCES fp_shard.itemFulltext (itemID) ON DELETE CASCADE
);
