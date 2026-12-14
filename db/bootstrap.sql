-- Runs only on the first initialization of a new MySQL volume.
-- Each database has a different contract, including two distinct settings tables.
CREATE DATABASE fp_master;
CREATE DATABASE fp_shard;
CREATE DATABASE fp_ids;
CREATE DATABASE zotero_www;

USE fp_master;
SOURCE /upstream/master.sql
SOURCE /upstream/coredata.sql
INSERT INTO shardHosts (shardHostID, address, port, state, acceptNewLibraries)
  VALUES (1, 'db', 3306, 'up', 1);
INSERT INTO shards (shardID, shardHostID, db, state)
  VALUES (1, 1, 'fp_shard', 'up');

USE fp_shard;
SOURCE /upstream/shard.sql
SOURCE /upstream/triggers.sql
delimiter ;

USE fp_ids;
SOURCE /upstream/ids.sql

USE zotero_www;
CREATE TABLE users (
  userID INT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL UNIQUE,
  role ENUM('normal','banned','deleted') NOT NULL DEFAULT 'normal'
);
CREATE VIEW GDN_User AS SELECT userID, role <> 'normal' AS Banned FROM users;
CREATE TABLE users_meta (
  userID INT UNSIGNED NOT NULL,
  metaKey VARCHAR(64) NOT NULL,
  metaValue TEXT NOT NULL,
  PRIMARY KEY (userID, metaKey)
);

GRANT SELECT, INSERT, UPDATE, DELETE ON fp_master.* TO 'folio'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON fp_shard.* TO 'folio'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON fp_ids.* TO 'folio'@'%';
GRANT SELECT, INSERT ON zotero_www.* TO 'folio'@'%';
CREATE TABLE fp_master.fp_bootstrap (ready BOOLEAN PRIMARY KEY);
INSERT INTO fp_master.fp_bootstrap VALUES (1);
