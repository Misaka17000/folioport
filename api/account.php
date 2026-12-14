<?php
// Local operator command. Emit the personal key only on stdout.
require __DIR__ . '/server/include/header.inc.php';
$username = $argv[1] ?? '';
if (!preg_match('/^[a-zA-Z][a-zA-Z0-9_-]{1,47}$/D', $username)) {
    fwrite(STDERR, "Use a new 2–48 character username starting with a letter.\n");
    exit(2);
}
Zotero_DB::beginTransaction();
try {
    $id = Zotero_DB::query('INSERT INTO zotero_www.users (username) VALUES (?)', [$username]);
    Zotero_Users::add($id, $username);
    $key = new Zotero_Key();
    $key->userID = $id;
    $key->name = 'FolioPort development';
    $key->setPermissionsFromAccessJSON($id, [
        'user' => ['library' => true, 'write' => true, 'notes' => true],
    ]);
    $key->save();
    Zotero_DB::commit();
    echo json_encode(['userID' => $id, 'key' => $key->key], JSON_THROW_ON_ERROR), "\n";
} catch (Throwable $e) {
    Zotero_DB::rollback(true);
    fwrite(STDERR, "Could not create user. Check that the username is new and the database is ready.\n");
    exit(1);
}
