/// Strip HTML and decode a few entities for legacy QB markdown.
library;

final _tag = RegExp(r'<[^>]+>');
final _br = RegExp(r'<br\s*/?>', caseSensitive: false);
// Full tags only — matching bare `<p` left a stray `>` before every line.
final _blockBreak = RegExp(
  r'</(?:p|div|li|h[1-6]|tr|blockquote)\s*>|'
  r'<(?:p|div|li|h[1-6]|tr|blockquote)\b[^>]*>',
  caseSensitive: false,
);
final _ws = RegExp(r'[ \t\f\v]+');
final _multiNl = RegExp(r'\n{3,}');

String plainText(String? htmlOrText) {
  var s = htmlOrText ?? '';
  s = s.replaceAll(_br, '\n');
  s = s.replaceAllMapped(_blockBreak, (_) => '\n');
  s = s.replaceAll(_tag, '');
  s = s
      .replaceAll('&nbsp;', ' ')
      .replaceAll('&amp;', '&')
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('&quot;', '"')
      .replaceAll('&#39;', "'")
      .replaceAll('&rarr;', '→')
      .replaceAll('\u00a0', ' ');
  s = s.replaceAll(_ws, ' ');
  s = s.replaceAll(_multiNl, '\n\n');
  return s.trim();
}

String attr(String chunk, String name) {
  final m = RegExp(
    '$name\\s*=\\s*"([^"]*)"',
    caseSensitive: false,
  ).firstMatch(chunk);
  return m?.group(1) ?? '';
}

String? firstTagOpen(String html, String classToken) {
  final m = RegExp(
    '<[^>]*class="[^"]*$classToken[^"]*"[^>]*>',
    caseSensitive: false,
  ).firstMatch(html);
  return m?.group(0);
}
