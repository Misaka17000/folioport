<?php
// Bounded-memory fallback for personal libraries without Elasticsearch.
final class LocalFullText {
    public static function search(int $library, string $query): array {
        $shard = Zotero_Shards::getByLibraryID($library);
        $cursor = 0;
        $matches = [];
        do {
            $rows = Zotero_DB::query(
                'SELECT f.itemID, i.`key`, f.payload FROM fp_fulltext f
                 JOIN items i USING (itemID) WHERE i.libraryID=? AND f.itemID>?
                 ORDER BY f.itemID LIMIT 8', [$library, $cursor], $shard
            ) ?: [];
            foreach ($rows as $row) {
                $cursor = $row['itemID'];
                $text = json_decode(gzdecode($row['payload']), true, 512, JSON_THROW_ON_ERROR);
                if (mb_stripos($text['content'], $query) !== false) {
                    $matches[] = $row['key'];
                    if (count($matches) === 300) return $matches;
                }
            }
        } while (count($rows) === 8);
        return $matches;
    }
}
