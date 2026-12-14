<?php
require __DIR__ . '/server/include/header.inc.php';

$version = (int)trim(file_get_contents(__DIR__ . '/schema-version'));
$schema = json_decode(file_get_contents(__DIR__ . '/server/htdocs/schema'), true, 512, JSON_THROW_ON_ERROR);
if (!$version || $schema['version'] !== $version) {
    throw new RuntimeException('Schema does not match the lock file');
}
$stored = Zotero_DB::valueQuery("SELECT value FROM settings WHERE name='schemaVersion'");
if (!$stored && !Zotero_DB::valueQuery('SELECT COUNT(*) FROM libraries')) {
    Zotero\Schema::updateDatabase($schema);
    $stored = Zotero_DB::valueQuery("SELECT value FROM settings WHERE name='schemaVersion'");
}
if ((int)$stored !== $version) {
    throw new RuntimeException("Expected schema $version. Migrate a database copy before startup.");
}
echo "FolioPort metadata API ready with schema $version\n";
