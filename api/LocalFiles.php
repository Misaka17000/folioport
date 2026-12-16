<?php
// API authorization stays in the upstream controllers. Opaque, expiring capabilities
// let clients transfer bytes without forwarding their personal key.
final class LocalFiles {
    private const ROOT = '/var/lib/folioport';
    public const MAX_FILE_BYTES = 2 * 1024 ** 3;
    public const DEFAULT_QUOTA_MIB = 100 * 1024;

    private static function redis(): Redis {
        return Z_Redis::get('default') ?? throw new RuntimeException('Transfer cache unavailable');
    }

    public static function valid($info): bool {
        return preg_match('/^[a-f0-9]{32}$/D', $info->hash)
            && (!$info->itemHash || preg_match('/^[a-f0-9]{32}$/D', $info->itemHash))
            && ctype_digit((string)$info->size) && $info->size <= self::MAX_FILE_BYTES;
    }

    private static function path(int $user, string $hash): string {
        if ($user < 1 || !preg_match('/^[a-f0-9]{32}$/D', $hash)) {
            throw new InvalidArgumentException('Invalid storage identifier');
        }
        return self::ROOT . "/$user/" . substr($hash, 0, 2) . "/$hash";
    }

    public static function present(int $user, $info): bool {
        $path = self::path($user, $info->hash);
        return is_file($path) && filesize($path) === (int)$info->size;
    }

    public static function bind(string $ticket, int $user, int $item): void {
        if (!self::redis()->setex("fp:upload:$ticket", 3600, "$user:$item")) {
            throw new RuntimeException('Could not authorize transfer');
        }
    }

    public static function bound($ticket, int $user, int $item): bool {
        return is_string($ticket) && preg_match('/^[a-f0-9]{32}$/D', $ticket)
            && self::redis()->get("fp:upload:$ticket") === "$user:$item";
    }

    public static function downloadURL($item, int $ttl): string|false {
        $info = Zotero_Storage::getLocalFileItemInfo($item);
        $user = Zotero_Libraries::getOwner($item->libraryID);
        if (!$info || !self::present($user, (object)$info)) {
            return false;
        }
        $ticket = bin2hex(random_bytes(24));
        $data = [$user, $info['hash'], $info['filename'], (bool)$info['zip']];
        if (!self::redis()->setex("fp:download:$ticket", min($ttl, 300), json_encode($data, JSON_THROW_ON_ERROR))) {
            throw new RuntimeException('Could not authorize download');
        }
        return Z_CONFIG::$API_BASE_URI . 'local/download?ticket=' . $ticket;
    }

    private static function finish(int $code): never {
        http_response_code($code);
        exit;
    }

    public static function upload(): never {
        $ticket = $_POST['ticket'] ?? '';
        if (!is_string($ticket) || !preg_match('/^[a-f0-9]{32}$/D', $ticket)
            || !self::redis()->exists("fp:upload:$ticket")) self::finish(403);
        $info = Zotero_Storage::getUploadInfo($ticket);
        if (!$info || !self::valid($info)) self::finish(403);
        $file = $_FILES['file'] ?? null;
        if (($file['error'] ?? null) === UPLOAD_ERR_INI_SIZE) self::finish(413);
        if (!$file || $file['error'] !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'])) {
            self::finish(400);
        }
        $tmp = $file['tmp_name'];
        if (filesize($tmp) !== (int)$info->size || !hash_equals($info->hash, md5_file($tmp))) {
            self::finish(422);
        }
        $target = self::path($info->userID, $info->hash);
        $dir = dirname($target);
        if (!is_dir($dir) && !@mkdir($dir, 0700, true) && !is_dir($dir)) self::finish(507);
        // Publish with a no-clobber hard link. Never expose partial writes or trust filenames.
        $stage = $dir . '/.part-' . bin2hex(random_bytes(12));
        if (!move_uploaded_file($tmp, $stage)) self::finish(507);
        $status = 201;
        try {
            if (!@link($stage, $target)) {
                if (!is_file($target)) {
                    $status = 507;
                } elseif (!hash_equals(hash_file('sha256', $stage), hash_file('sha256', $target))) {
                    $status = 409;
                }
            }
        } finally {
            unlink($stage);
        }
        if ($status !== 201) self::finish($status);
        header('Content-Type: application/xml');
        http_response_code(201);
        echo '<PostResponse><ETag>"' . $info->hash . '"</ETag></PostResponse>';
        exit;
    }

    public static function download(): never {
        $ticket = $_GET['ticket'] ?? '';
        if (!is_string($ticket) || !preg_match('/^[a-f0-9]{48}$/D', $ticket)) self::finish(403);
        $data = self::redis()->get("fp:download:$ticket");
        if (!$data) self::finish(403);
        [$user, $hash, $name, $zip] = json_decode($data, true, 8, JSON_THROW_ON_ERROR);
        $path = self::path($user, $hash);
        if (!is_file($path)) self::finish(404);
        $size = filesize($path);
        $start = 0;
        $end = $size - 1;
        if (isset($_SERVER['HTTP_RANGE'])) {
            $range = $_SERVER['HTTP_RANGE'];
            if (preg_match('/^bytes=(\d*)-(\d*)$/D', $range, $m) && ($m[1] !== '' || $m[2] !== '')) {
                $start = $m[1] === '' ? max(0, $size - (int)$m[2]) : (int)$m[1];
                if ($m[1] !== '' && $m[2] !== '') $end = min($end, (int)$m[2]);
            } else {
                $start = $size;
            }
            if ($start > $end) {
                header("Content-Range: bytes */$size");
                self::finish(416);
            }
            http_response_code(206);
            header("Content-Range: bytes $start-$end/$size");
        }
        $length = $end - $start + 1;
        header('Accept-Ranges: bytes');
        header('ETag: "' . $hash . '"');
        header('Content-Type: ' . ($zip ? 'application/zip' : 'application/octet-stream'));
        header("Content-Disposition: attachment; filename*=UTF-8''" . rawurlencode(basename($name)));
        header("Content-Length: $length");
        if ($_SERVER['REQUEST_METHOD'] !== 'HEAD' && $length) {
            while (ob_get_level()) ob_end_clean();
            $input = fopen($path, 'rb');
            stream_copy_to_stream($input, fopen('php://output', 'wb'), $length, $start);
            fclose($input);
        }
        exit;
    }
}
