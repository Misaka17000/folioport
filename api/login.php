<?php
// The official client starts and polls the session. Only the browser approval is local.
header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-store');
header('Referrer-Policy: no-referrer');
header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");
header('X-Content-Type-Options: nosniff');

function stopLogin(int $status, string $message): never {
    http_response_code($status);
    exit(htmlspecialchars($message, ENT_QUOTES, 'UTF-8'));
}

$origin = rtrim(Z_CONFIG::$WWW_BASE_URI, '/');
$method = $_SERVER['REQUEST_METHOD'];
if ('http://' . ($_SERVER['HTTP_HOST'] ?? '') !== $origin
    || ($method === 'POST' && ($_SERVER['HTTP_ORIGIN'] ?? '') !== $origin)) {
    stopLogin(403, 'Open the original login URL on the local server.');
}
if (!in_array($method, ['GET', 'POST'], true)) {
    header('Allow: GET, POST');
    stopLogin(405, 'Unsupported method.');
}

$token = $method === 'POST' ? ($_POST['session'] ?? null) : ($_GET['session'] ?? null);
if (!is_string($token) || !preg_match('/^[A-Za-z0-9]{32}$/D', $token)) {
    stopLogin(400, 'Missing or invalid session.');
}
$login = Zotero_LoginSessions::getByToken($token);
if (!$login || !$login->isValid() || $login->keyID) {
    stopLogin(409, 'This sign-in request is unavailable. Start a new login in your client.');
}

$error = false;
if ($method === 'POST') {
    $username = $_POST['username'] ?? null;
    $password = $_POST['password'] ?? null;
    if (!is_string($username) || !is_string($password) || strlen($password) > 1024
        || !preg_match('/^[a-zA-Z][a-zA-Z0-9_-]{1,47}$/D', $username)) {
        stopLogin(400, 'Invalid form data.');
    }
    $redis = Z_Redis::get('request-limiter');
    if (!$redis) {
        stopLogin(503, 'Login is temporarily unavailable.');
    }
    $limit = 'folio:login:' . hash('sha256', $_SERVER['REMOTE_ADDR']);
    $attempt = $redis->incr($limit);
    // NX also restores an expiry if an earlier request stopped between Redis calls.
    $redis->expire($limit, 300, 'NX');
    if (!$attempt || $attempt > 10) {
        stopLogin(429, 'Try again in five minutes.');
    }

    $account = Zotero_DB::rowQuery(
        "SELECT u.userID, p.passwordHash FROM zotero_www.users u
         JOIN fp_passwords p ON p.userID=u.userID
         WHERE u.username=? AND u.role='normal'", [$username]
    );
    if (!$account) {
        // Keep failed logins expensive even when no password has been set.
        password_hash($password, PASSWORD_ARGON2ID);
        $error = true;
    } else {
        $error = !password_verify($password, $account['passwordHash']);
    }
    unset($password);
    if ($error) {
        http_response_code(401);
    } else {
        $id = (int)$account['userID'];
        Zotero_DB::beginTransaction();
        try {
            // Recheck under lock so a double submit can't issue two keys.
            $pending = Zotero_DB::valueQuery(
                "SELECT 1 FROM loginSessions WHERE sessionToken=? AND status='pending'
                 AND dateExpires > UTC_TIMESTAMP() AND keyID IS NULL
                 AND (userID IS NULL OR userID=?) FOR UPDATE", [$token, $id]
            );
            if (!$pending) {
                Zotero_DB::rollback(true);
                stopLogin(409, 'Request expired, was used, or belongs to another account.');
            }
            Zotero_LoginSessions::complete($login, $id, [
                'user' => ['library' => true, 'notes' => true, 'write' => true],
            ]);
            Zotero_DB::commit();
        } catch (Throwable $e) {
            Zotero_DB::rollback(true);
            stopLogin(503, 'Could not authorize this device. Please start again.');
        }
        $redis->del($limit);
    }
}
$done = $method === 'POST' && !$error;
?>
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Authorize a device · FolioPort</title>
<style>
body{font:1rem/1.5 system-ui;margin:0;padding:8vh 1rem;color:#193c37;background:#f5f7f3}
main{max-width:24rem;margin:auto;padding:2rem;border:1px solid #d4dfd8;border-radius:1rem;background:white}
h1{font-size:1.55rem;line-height:1.2}label{display:block;margin:1rem 0}
input,button{display:block;box-sizing:border-box;width:100%;padding:.7rem;border:1px solid #98afa8;border-radius:.45rem;font:inherit}
button{background:#125c51;color:white;border:none;cursor:pointer}strong{color:#963820}
</style>
<main>
<b>FolioPort</b>
<?php if ($done): ?>
<h1>Device authorized</h1>
<p>Return to your client to finish signing in. You can close this tab.</p>
<?php else: ?>
<h1>Authorize this device?</h1>
<p>Allow the <?= htmlspecialchars($login->clientType, ENT_QUOTES, 'UTF-8') ?> client to read and edit your personal library, including notes.</p>
<p>Continue only if you just started this login yourself.</p>
<?php if ($error): ?><strong role="alert">Incorrect username or password.</strong><?php endif; ?>
<form method="post" action="/login">
<input type="hidden" name="session" value="<?= $token ?>">
<label>Local username<input name="username" autocomplete="username" required></label>
<label>Password<input type="password" name="password" autocomplete="current-password" required></label>
<button type="submit">Sign in and authorize</button>
</form>
<?php endif; ?>
</main>
</html>
