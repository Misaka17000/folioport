<?php
use Symfony\Component\HtmlSanitizer\HtmlSanitizerConfig;
use Symfony\Component\HtmlSanitizer\Visitor\AttributeSanitizer\AttributeSanitizerInterface;

// Accept simple editor-generated declarations. Never pass arbitrary CSS through.
final class NoteStyle implements AttributeSanitizerInterface {
    public function getSupportedElements(): ?array { return null; }
    public function getSupportedAttributes(): ?array { return ['style']; }

    public function sanitizeAttribute(string $element, string $attribute, string $value,
                                      HtmlSanitizerConfig $config): ?string {
        $kept = [];
        foreach (explode(';', $value) as $decl) {
            $pair = explode(':', $decl, 2);
            if (count($pair) !== 2) continue;
            [$name, $v] = array_map('trim', $pair);
            $ok = match ($name) {
                'color', 'background-color' => preg_match(
                    '/^(?:#[a-f0-9]{3,8}|rgba?\([\d., %]+\)|transparent)$/iD', $v
                ),
                'text-align' => in_array($v, ['left', 'right', 'center', 'justify'], true),
                'text-decoration' => in_array($v, ['underline', 'line-through'], true),
                'font-weight' => in_array($v, ['bold', 'normal', '700'], true),
                'font-style' => $v === 'italic',
                default => false,
            };
            if ($ok) $kept[] = "$name: $v";
        }
        return $kept ? implode('; ', $kept) . ';' : null;
    }
}
