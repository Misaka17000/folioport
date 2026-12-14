<?php
use Symfony\Component\HtmlSanitizer\HtmlSanitizer;
use Symfony\Component\HtmlSanitizer\HtmlSanitizerConfig;

final class LocalNotes {
    public static function clean(string $text): string {
        if (trim($text) === '') return $text;
        require_once __DIR__ . '/notes/vendor/autoload.php';
        require_once __DIR__ . '/NoteStyle.php';
        static $cleaner;
        if (!$cleaner) {
            $config = (new HtmlSanitizerConfig())
                ->withMaxInputLength(-1)
                ->allowLinkSchemes(['http', 'https', 'mailto', 'zotero'])
                ->allowElement('a', ['href', 'title'])
                ->allowElement('img', ['alt', 'width', 'height'])
                ->allowElement('td', ['colspan', 'rowspan'])
                ->allowElement('th', ['colspan', 'rowspan'])
                ->allowElement('ol', ['start']);
            foreach (explode(' ', 'div p br span strong b em i s u del sub sup code pre blockquote h1 h2 h3 h4 h5 h6 hr ul li table thead tbody tfoot tr mark') as $tag) {
                $config = $config->allowElement($tag);
            }
            foreach (['class', 'dir', 'lang', 'data-schema-version', 'data-citation-items',
                      'data-citation', 'data-annotation', 'data-attachment-key', 'data-position',
                      'data-color', 'data-tex', 'data-math', 'data-indent', 'data-src'] as $attr) {
                $config = $config->allowAttribute($attr, '*');
            }
            $config = $config->allowAttribute('style', '*')->withAttributeSanitizer(new NoteStyle());
            $cleaner = new HtmlSanitizer($config);
        }
        $result = $cleaner->sanitize($text);
        if (trim($result) === '') {
            throw new Exception('Note contained no supported HTML', Z_ERROR_INVALID_INPUT);
        }
        return $result;
    }
}
