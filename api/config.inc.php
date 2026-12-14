<?php
// Keep upstream's complete option set while overriding hosted service defaults.
require __DIR__ . '/config.inc.php-sample';

$secret = getenv('FP_SECRET');
$base = getenv('FP_BASE_URL');
if (strlen($secret) < 32 || !preg_match('~^http://127\.0\.0\.1:[0-9]{1,5}/$~D', $base)) {
    throw new RuntimeException('Invalid local development environment');
}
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
