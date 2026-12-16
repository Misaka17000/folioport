<?php
// Build-time adapters for the pinned upstream. Fail before building on any drift.
function sourceFile(string $path, string $expected): string {
    $source = file_get_contents($path);
    if (hash('sha256', $source) !== $expected) {
        throw new RuntimeException("Review upstream changes in $path before applying adapters");
    }
    return substr_replace($source, "\n// Modified by FolioPort, 2026-12-16: local storage and note handling.\n",
        strpos($source, "\n"), 0);
}

function checkedReplace(string $search, string $replacement, string $source): string {
    $result = str_replace($search, $replacement, $source, $count);
    if (!$count) throw new RuntimeException("Missing integration point: " . $search);
    return $result;
}

function spliceOnce(string &$source, string $start, string $end, string $replacement): void {
    $a = strpos($source, $start);
    $b = $a === false ? false : strpos($source, $end, $a + strlen($start));
    if ($a === false || $b === false) {
        throw new RuntimeException("Cannot locate $start ... $end");
    }
    $source = substr_replace($source, $replacement, $a, $b - $a);
}

function methodBody(string &$source, string $method, string $body): void {
    $offset = strpos($source, "public static function $method(");
    if ($offset === false) {
        throw new RuntimeException("Missing $method");
    }
    $start = strpos($source, "{\n", $offset) + 2;
    $end = strpos($source, "\n\t}", $start);
    $source = substr_replace($source, "\t\t" . $body, $start, $end - $start);
}

$path = 'model/Storage.inc.php';
$s = sourceFile($path, '8c3fcb3046524d9665a7199472be9111ce0c286e40950696bcfc0fb01932afcf');
methodBody($s, 'getDownloadURL', 'return LocalFiles::downloadURL($item, $ttl);');
methodBody($s, 'getUploadBaseURL', 'return Z_CONFIG::$API_BASE_URI . "local/upload";');
methodBody($s, 'generateUploadPOSTParams', 'return ["ticket" => $info->uploadKey];');
methodBody($s, 'getRemoteFileInfo', 'return LocalFiles::present($info->userID, $info) ? $info : false;');
methodBody($s, 'getInstitutionalUserQuota', 'return false;');
spliceOnce($s, '$s3Client = Z_Core::$AWS->createS3();' . "\n\t\ttry {\n\t\t\t" . '$s3Client->headObject(',
    '$info = new Zotero_StorageFileInfo;', '');
$s = checkedReplace('$uploadKey = md5(uniqid(rand(), true));',
    '$uploadKey = bin2hex(random_bytes(16));', $s);
$s = checkedReplace('name=\"file\"\r\n\r\n', 'name=\"file\"; filename=\"file\"\r\n\r\n', $s);
$s = checkedReplace('public static $defaultQuota = 300;', 'public static $defaultQuota = LocalFiles::DEFAULT_QUOTA_MIB;', $s);
file_put_contents($path, $s);

$path = 'controllers/ItemsController.php';
$s = sourceFile($path, '31cfcd121ebfb6f2a9dd45c1ca877799c37683b7185687e94f10e821c41ed871');
$s = checkedReplace('$this->allowMethods(array(\'HEAD\', \'GET\', \'POST\', \'PATCH\'));',
    '$this->allowMethods(array("GET", "POST"));', $s);
$s = checkedReplace('if ($this->fileView || $this->fileViewURL) {',
    'if ($this->fileViewURL) {', $s);
$s = checkedReplace('$url = Zotero_Attachments::getTemporaryURL($item);',
    '$url = Zotero_Storage::getDownloadURL($item);', $s);
$s = checkedReplace('// Reject file if it would put account over quota', <<<'PHP'
if ($info->size > LocalFiles::MAX_FILE_BYTES) {
                    $this->e413("File exceeds the 2 GiB transfer limit");
                }
                if (!LocalFiles::valid($info)) {
                    $this->e400("Invalid upload digest or size");
                }
PHP, $s);
// Compare the exact byte count. The upstream rounded MiB value is for display only.
$s = checkedReplace('if ($requestedMB > $quota) {', <<<'PHP'
$existing = Zotero_Storage::getLocalFileItemInfo($item);
                $projected = $usage['total'] - ($existing['size'] ?? 0) + (int)$info->size;
                if ($projected > $quota * 1048576) {
PHP, $s);
// Concurrent upload authorizations can race. Check the trigger-updated byte
// counter while the shard row is still write-locked in the outer transaction.
$s = checkedReplace('Zotero_Storage::updateFileItemInfo($item, $storageFileID, $info);', <<<'PHP'
Zotero_Storage::updateFileItemInfo($item, $storageFileID, $info);
                if (!$group) {
                    $limit = Zotero_Storage::getEffectiveUserQuota($this->objectUserID);
                    $used = Zotero_DB::valueQuery(
                        "SELECT storageUsage FROM shardLibraries WHERE libraryID=? FOR UPDATE",
                        $libraryID, Zotero_Shards::getByLibraryID($libraryID)
                    );
                    if ($used > $limit * 1048576) {
                        Zotero_DB::rollback(true);
                        header("Zotero-Storage-Quota: $limit");
                        $this->e413("Personal library storage quota exceeded");
                    }
                }
PHP, $s);
$s = checkedReplace('$localInfo = Zotero_Storage::getLocalFileInfo($info);', <<<'PHP'
$present = LocalFiles::present($this->userID, $info);
                $localInfo = $present ? Zotero_Storage::getLocalFileInfo($info) : false;
PHP, $s);
$s = checkedReplace('if ($oldStorageFileID) {', 'if ($present && $oldStorageFileID) {', $s);
$s = checkedReplace('StatsD::increment("storage.upload.new", 1);', <<<'PHP'
$info->uploadKey = $uploadKey;
                LocalFiles::bind($uploadKey, $this->userID, $item->id);
PHP, $s);
$s = checkedReplace('if (empty($_SERVER[\'HTTP_IF_MATCH\']) && empty($_SERVER[\'HTTP_IF_NONE_MATCH\'])) {', <<<'PHP'
if (!$this->permissions->canWrite($libraryID)) {
                $this->e403();
            }
            if (isset($_POST['update'])) {
                $this->e400("Use the v3 upload registration endpoint");
            }
            if (empty($_SERVER['HTTP_IF_MATCH']) && empty($_SERVER['HTTP_IF_NONE_MATCH'])) {
PHP, $s);
$s = checkedReplace('$info = Zotero_Storage::getUploadInfo($uploadKey);', <<<'PHP'
if (!LocalFiles::bound($uploadKey, $this->userID, $item->id)) {
                    $this->e400("Invalid or expired upload");
                }
                $info = Zotero_Storage::getUploadInfo($uploadKey);
PHP, $s);
file_put_contents($path, $s);

$path = 'model/FullText.inc.php';
$s = sourceFile($path, '8588013fd937925aef48f0db45a5aa46d6d29b8dd091f5688bae17c8b4519f17');
spliceOnce($s, '$s3Client = Z_Core::$AWS->createS3();', 'Zotero_DB::commit();', <<<'PHP'
Zotero_DB::query("INSERT INTO fp_fulltext (itemID, payload) VALUES (?, ?)",
            [$item->id, $json], Zotero_Shards::getByLibraryID($libraryID));

PHP);
spliceOnce($s, '$s3Client = Z_Core::$AWS->createS3();', '$json = json_decode($json);', <<<'PHP'
$payload = Zotero_DB::valueQuery(
            'SELECT payload FROM fp_fulltext JOIN items USING (itemID) WHERE libraryID=? AND `key`=?',
            [$libraryID, $key], Zotero_Shards::getByLibraryID($libraryID)
        );
        if (!$payload) return null;
        $json = gzdecode($payload);

PHP);
foreach ([1, 2] as $_) {
    spliceOnce($s, '// Delete from S3', 'Zotero_DB::commit();', '');
}
methodBody($s, 'searchInLibrary', 'return LocalFullText::search($libraryID, $searchText);');
methodBody($s, 'reindexLibraryIfDeindexed', 'return false;');
file_put_contents($path, $s);

$path = 'model/Notes.inc.php';
$s = sourceFile($path, '8043e36721864727a452f5782aeb990c5de058a53dc2fe025fae8ca54b701009');
methodBody($s, 'sanitize', 'return LocalNotes::clean($text);');
file_put_contents($path, $s);
