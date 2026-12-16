<?php
// Keep upstream's complete option set while overriding hosted service defaults.
require __DIR__ . '/config.inc.php-sample';

$secret = getenv('FP_SECRET');
$base = getenv('FP_BASE_URL');
$bind = getenv('FP_LAN_IP') ?: '127.0.0.1';
$ip = filter_var($bind, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4);
$origin = parse_url($base);
$port = $origin['port'] ?? 0;
if (!$ip || !preg_match('/^(?:127\.0\.0\.1$|10\.|192\.168\.|172\.(?:1[6-9]|2[0-9]|3[01])\.)/D', $ip)
    || strlen($secret) < 32 || $port < 1 || $port > 65535 || $base !== "http://$ip:$port/") {
    throw new RuntimeException('Invalid private server address or secret');
}
unset($bind, $ip, $origin, $port);
Z_CONFIG::$TESTING_SITE = Z_CONFIG::$DEV_SITE = false;
Z_CONFIG::$BASE_URI = Z_CONFIG::$API_BASE_URI = Z_CONFIG::$WWW_BASE_URI = $base;
Z_CONFIG::$AUTH_SALT = hash_hmac('sha256', 'auth', $secret);
Z_CONFIG::$API_SUPER_USERNAME = 'folio-internal';
Z_CONFIG::$API_SUPER_PASSWORD = hash_hmac('sha256', 'internal', $secret);
Z_CONFIG::$ATTACHMENT_PROXY_URL = $base;
Z_CONFIG::$ATTACHMENT_PROXY_SECRET = hash_hmac('sha256', 'attachments', $secret);
Z_CONFIG::$MEMCACHED_ENABLED = false;
Z_CONFIG::$TRANSLATION_SERVERS = Z_CONFIG::$CITATION_SERVERS = [];
Z_CONFIG::$SEARCH_HOSTS = ['127.0.0.1:9200'];
Z_CONFIG::$REDIS_HOSTS = array_fill_keys(
    array_keys(Z_CONFIG::$REDIS_HOSTS), ['host' => 'redis:6379']
);
unset($base, $secret);

require_once '/opt/folioport/LocalFiles.php';
require_once '/opt/folioport/LocalNotes.php';
require_once '/opt/folioport/LocalFullText.php';
