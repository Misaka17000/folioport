<?php
// Operator-only CLI outside the document root. Commands never accept secret keys.
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}

$username = $argv[1] ?? '';
$command = $argv[2] ?? 'create';
$valid = match ($command) {
    'create' => $argc === 2,
    'list', 'passwd' => $argc === 3,
    'issue' => $argc === 5 && in_array($argv[4], ['read', 'write'], true)
        && preg_match('/^[\p{L}\p{N}][\p{L}\p{N} ._-]{0,47}$/uD', $argv[3])
        && trim($argv[3]) === $argv[3],
    'revoke' => $argc === 4 && preg_match('/^[1-9][0-9]{0,9}$/D', $argv[3])
        && (int)$argv[3] <= 4294967295,
    default => false,
};
if (!$valid || !preg_match('/^[a-zA-Z][a-zA-Z0-9_-]{1,47}$/D', $username)) {
    fwrite(STDERR, "Usage: account.php USER [list | passwd | issue NAME read|write | revoke KEY_ID]\n");
    exit(2);
}

require __DIR__ . '/server/include/header.inc.php';

function issuePersonalKey(int $id, string $label, bool $write): array {
    $key = new Zotero_Key();
    $key->userID = $id;
    $key->name = $label;
    $key->setPermissionsFromAccessJSON($id, [
        'user' => ['library' => true, 'write' => $write, 'notes' => true],
    ]);
    $key->save();
    return ['userID' => $id, 'keyID' => $key->id, 'key' => $key->key];
}

if ($command === 'passwd') {
    // Passwords are never command line arguments. The helper sends raw UTF-8 via stdin.
    $password = stream_get_contents(STDIN, 1025);
    if (!is_string($password) || !mb_check_encoding($password, 'UTF-8')
        || mb_strlen($password) < 15 || strlen($password) > 1024) {
        fwrite(STDERR, "Use at least 15 characters and no more than 1024 bytes.\n");
        exit(2);
    }
    $hash = password_hash($password, PASSWORD_ARGON2ID);
    unset($password);
}

Zotero_DB::beginTransaction();
try {
    if ($command === 'create') {
        $id = Zotero_DB::query('INSERT INTO zotero_www.users (username) VALUES (?)', [$username]);
        Zotero_Users::add($id, $username);
        $result = issuePersonalKey($id, 'FolioPort development', true);
    } else {
        $id = Zotero_DB::valueQuery(
            "SELECT userID FROM zotero_www.users WHERE username=? AND role='normal' FOR SHARE",
            [$username]
        );
        if (!$id) {
            throw new DomainException('Active account not found.');
        }
        if ($command === 'passwd') {
            Zotero_DB::query(
                'INSERT INTO fp_passwords (userID, passwordHash) VALUES (?, ?)
                 ON DUPLICATE KEY UPDATE passwordHash=?', [$id, $hash, $hash]
            );
            $result = ['passwordSet' => true];
        } elseif ($command === 'issue') {
            if (Zotero_Keys::isAutomaticClientKeyName($argv[3])) {
                throw new DomainException('This name is reserved for automatic client keys.');
            }
            $result = issuePersonalKey($id, $argv[3], $argv[4] === 'write');
        } elseif ($command === 'list') {
            // Select only non-secret metadata, including the personal library's access mode.
            $result = Zotero_DB::query(
                "SELECT k.keyID, k.name, k.dateAdded,
                        IF(p.granted=1, 'write', 'read') AS accessMode
                 FROM `keys` k JOIN users u ON k.userID=u.userID
                 JOIN keyPermissions l ON l.keyID=k.keyID AND l.libraryID=u.libraryID
                    AND l.permission='library' AND l.granted=1
                 LEFT JOIN keyPermissions p ON p.keyID=k.keyID AND p.libraryID=u.libraryID
                    AND p.permission='write'
                 WHERE k.userID=? ORDER BY k.keyID", [$id]
            ) ?: [];
        } else {
            $keyID = (int)$argv[3];
            $owned = Zotero_DB::valueQuery(
                'SELECT keyID FROM `keys` WHERE keyID=? AND userID=? FOR UPDATE', [$keyID, $id]
            );
            if (!$owned) {
                throw new DomainException('Device key not found for this account.');
            }
            $key = new Zotero_Key();
            $key->id = $keyID;
            $key->erase();
            $result = ['revoked' => $keyID];
        }
    }
    $output = json_encode($result, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE);
    Zotero_DB::commit();
    echo $output, "\n";
} catch (Throwable $e) {
    Zotero_DB::rollback(true);
    $message = $e instanceof DomainException ? $e->getMessage() : 'Account operation failed. Check username and database state.';
    fwrite(STDERR, $message . "\n");
    exit(1);
}
