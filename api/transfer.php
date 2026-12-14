<?php
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'none'; sandbox");
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$method = $_SERVER['REQUEST_METHOD'];
if ($path === '/local/upload' && $method === 'POST') LocalFiles::upload();
if ($path === '/local/download' && in_array($method, ['GET', 'HEAD'], true)) LocalFiles::download();
http_response_code(405);
