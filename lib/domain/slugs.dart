/// Plain filesystem / id slugs. Never allow HTML or path separators into ids.
library;

final _htmlTag = RegExp(r'<[^>]*>');
final _entity = RegExp(r'&[a-zA-Z0-9#]+;');
final _styleAttr = RegExp(r'style\s*=\s*[^;]*;?', caseSensitive: false);
final _rgb = RegExp(r'rgb\s*\([^)]*\)', caseSensitive: false);
final _colorWord = RegExp(r'\bcolor\b', caseSensitive: false);
final _spanWord = RegExp(r'\bspan\b', caseSensitive: false);
final _unsafe = RegExp(r'[^a-zA-Z0-9_\-]+');
final _multiUnderscore = RegExp(r'_+');

/// Strip tags/entities and collapse to a safe slug.
String slugify(String raw, {String fallback = 'quest'}) {
  var s = raw;
  s = s.replaceAll(_htmlTag, ' ');
  s = s.replaceAll(_entity, ' ');
  s = s.replaceAll(_styleAttr, ' ');
  s = s.replaceAll(_rgb, ' ');
  s = s.replaceAll(_colorWord, ' ');
  s = s.replaceAll(_spanWord, ' ');
  s = s.replaceAll(r'\', ' ');
  s = s.replaceAll('/', ' ');
  s = s.trim().toLowerCase();
  s = s.replaceAll(_unsafe, '_');
  s = s.replaceAll(_multiUnderscore, '_');
  s = s.replaceAll(RegExp(r'^_|_$'), '');
  if (s.isEmpty) return fallback;
  return s;
}

/// True if [value] still contains markup or absolute path junk.
bool looksLikeDirtyId(String value) {
  final v = value.trim();
  if (v.isEmpty) return true;
  if (v.contains('<') || v.contains('>')) return true;
  if (v.contains('style=') || v.contains('rgb(')) return true;
  if (RegExp(r'\bspan\b', caseSensitive: false).hasMatch(v) &&
      (v.contains(' ') || v.contains(';'))) {
    return true;
  }
  if (v.contains(r':\') || v.startsWith('/Users/') || v.startsWith('C:')) {
    return true;
  }
  return false;
}

/// `01 Animator` → `01_animator`; already-slug stays stable.
String folderIdFromTitle(String title) {
  final t = title.trim();
  final m = RegExp(r'^(\d+)\s+(.+)$').firstMatch(t);
  if (m != null) {
    final n = m.group(1)!;
    final rest = slugify(m.group(2)!, fallback: 'quest');
    return '${n}_$rest';
  }
  return slugify(t);
}

/// Build content id like `cherieAnimator_01` without doubling the NPC token.
String buildContentId({
  required String ownerId,
  required String questTitle,
  required int ordinal,
}) {
  final owner = slugify(ownerId, fallback: 'npc');
  var quest = slugify(questTitle, fallback: 'quest');
  // Drop leading NN_ from folder-style titles.
  quest = quest.replaceFirst(RegExp(r'^\d+_'), '');
  if (quest.startsWith(owner)) {
    quest = quest.substring(owner.length).replaceFirst(RegExp(r'^_'), '');
  }
  if (quest.isEmpty) quest = 'quest';
  final parts = quest.split('_').where((p) => p.isNotEmpty).toList();
  final camelQuest = parts
      .map((p) => p[0].toUpperCase() + p.substring(1))
      .join();
  final nn = ordinal.toString().padLeft(2, '0');
  return '$owner${camelQuest}_$nn';
}
