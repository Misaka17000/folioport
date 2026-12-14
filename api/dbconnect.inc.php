<?php
function Zotero_dbConnectAuth($db) {
    return [
        'db' => match ($db) {
            'master' => 'fp_master',
            'shard' => 'fp_shard',
            'id1', 'id2' => 'fp_ids',
            'www1', 'www2' => 'zotero_www',
            default => throw new LogicException('Unknown database role'),
        },
        'host' => 'db', 'port' => 3306, 'replicas' => [],
        'user' => 'folio', 'pass' => getenv('FP_DB_PASSWORD'),
        'charset' => 'utf8mb4', 'state' => 'up',
    ];
}
