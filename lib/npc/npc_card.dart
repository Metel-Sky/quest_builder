import 'dart:io';

import '../legacy/html_plain.dart';

/// Notion FG colors from Python QB `colors.py`.
abstract final class NpcFg {
  static const gray = ColorInt(0xFFC2C1BE);
  static const brown = ColorInt(0xFFA05A32);
  static const orange = ColorInt(0xFFFFA344);
  static const yellow = ColorInt(0xFFFFDC49);
  static const green = ColorInt(0xFF3DCF5A);
  static const blue = ColorInt(0xFF529CCA);
  static const purple = ColorInt(0xFF9A6DD7);
  static const pink = ColorInt(0xFFE255A1);
  static const red = ColorInt(0xFFFF7369);
}

/// Tiny ARGB holder so domain stays free of Flutter.
class ColorInt {
  const ColorInt(this.value);
  final int value;
}

class NpcStatLine {
  const NpcStatLine({
    required this.label,
    required this.range,
    required this.start,
    this.note = '',
  });

  final String label;
  final String range;
  final String start;
  final String note;
}

class NpcCardData {
  NpcCardData({
    this.displayName = '',
    this.npcId = '',
    this.avatarPath = '',
    this.spritePath = '',
    this.avatarCaption = 'Ava',
    this.spriteCaption = 'Sprite',
    this.lust = const NpcStatLine(label: 'Хтивість', range: '0 – 1000', start: '100'),
    this.relationship =
        const NpcStatLine(label: 'Відносини', range: '−300 – +1000', start: '+100'),
    this.behavior = const NpcStatLine(label: 'Поведінка', range: '0 – 1000', start: '+0'),
    this.arousal = const NpcStatLine(
      label: 'Збудження',
      range: '0 – +100',
      start: '0',
      note: 'при відносинах >850 кожну годину +5',
    ),
    this.occupation = '',
    this.age = '',
    this.gender = '',
    this.addressId = '',
    this.addressLabel = '',
    this.items = const [],
    this.inGameStatus = '',
    this.bio = '',
    this.dialog = '',
  });

  String displayName;
  String npcId;
  String avatarPath;
  String spritePath;
  String avatarCaption;
  String spriteCaption;
  NpcStatLine lust;
  NpcStatLine relationship;
  NpcStatLine behavior;
  NpcStatLine arousal;
  String occupation;
  String age;
  String gender;
  String addressId;
  String addressLabel;

  /// Inventory at game start — plain names, shown as `1. name`.
  List<String> items;
  String inGameStatus;
  String bio;
  String dialog;
}

NpcCardData parseNpcCard({
  required Map<String, dynamic>? npcJson,
  required String ownerFallback,
}) {
  final card = NpcCardData(displayName: ownerFallback, npcId: ownerFallback.toLowerCase());
  if (npcJson == null) return card;

  final section = _findDropdown(npcJson['blocks'], 'Картка NPC');
  if (section == null) return card;

  final kids = _asMaps(section['children']);
  // Layout: [columns, bio, dialog] or similar.
  Map<String, dynamic>? columns;
  final footers = <Map<String, dynamic>>[];
  for (final k in kids) {
    if (k['type'] == 'columns' && columns == null) {
      columns = k;
    } else if (k['type'] == 'text') {
      footers.add(k);
    }
  }

  if (columns != null) {
    final cols = _asMaps(columns['children']);
    if (cols.isNotEmpty) _parseMediaColumn(cols.first, card);
    if (cols.length > 1) _parseInfoColumn(cols[1], card);
  }

  for (final f in footers) {
    final plain = plainText(f['markdown']?.toString() ?? '');
    final bio = _after(plain, 'Біографія:');
    final dialog = _after(plain, 'Стандартний діалог:');
    if (bio != null) card.bio = bio;
    if (dialog != null) card.dialog = dialog;
  }

  if (card.displayName.isEmpty) card.displayName = ownerFallback;
  if (card.npcId.isEmpty) card.npcId = ownerFallback.toLowerCase();
  return card;
}

void _parseMediaColumn(Map<String, dynamic> col, NpcCardData card) {
  final kids = _asMaps(col['children']);
  String? pendingCaption;
  var imageIndex = 0;
  for (final k in kids) {
    final type = k['type']?.toString() ?? '';
    if (type == 'text') {
      final t = _cleanMediaCaption(plainText(k['markdown']?.toString() ?? ''));
      if (t.isNotEmpty) pendingCaption = t;
    } else if (type == 'image') {
      final path = k['path']?.toString() ?? '';
      if (imageIndex == 0) {
        card.avatarPath = path;
        if (pendingCaption != null) card.avatarCaption = pendingCaption;
      } else {
        card.spritePath = path;
        if (pendingCaption != null) card.spriteCaption = pendingCaption;
      }
      imageIndex++;
      pendingCaption = null;
    }
  }
}

void _parseInfoColumn(Map<String, dynamic> col, NpcCardData card) {
  for (final k in _asMaps(col['children'])) {
    final type = k['type']?.toString() ?? '';
    if (type == 'dropdown') {
      final title = plainText(k['title']?.toString());
      if (title.toLowerCase().startsWith('наявні предмети')) {
        _parseItems(k, card);
      }
      continue;
    }
    if (type != 'text' && type != 'heading') continue;
    final plain = plainText(k['markdown']?.toString() ?? '');
    if (plain.isEmpty) continue;

    // Ім'я: Cherie (id cherie) or separate id line
    final name = _match(plain, r"Ім['’]?я\s*:\s*(.+)");
    if (name != null) {
      final idInParen = RegExp(
        r'\(\s*id\s*:?\s*([a-zA-Z0-9_]+)\s*\)',
        caseSensitive: false,
      ).firstMatch(name);
      if (idInParen != null) {
        card.npcId = idInParen.group(1)!;
        card.displayName = name.replaceAll(idInParen.group(0)!, '').trim();
      } else {
        card.displayName = name.trim();
      }
      continue;
    }
    final idOnly = _match(plain, r'^id\s*:\s*(.+)');
    if (idOnly != null) {
      card.npcId = idOnly.trim();
      continue;
    }

    final lust = _parseStat(plain, 'Хтивість');
    if (lust != null) {
      card.lust = lust;
      continue;
    }
    final rel = _parseStat(plain, 'Відносини');
    if (rel != null) {
      card.relationship = rel;
      continue;
    }
    final beh = _parseStat(plain, 'Поведінка');
    if (beh != null) {
      card.behavior = beh;
      continue;
    }
    final aro = _parseStat(plain, 'Збудження');
    if (aro != null) {
      card.arousal = aro;
      continue;
    }

    final occ = _after(plain, 'Діяльність у грі:');
    if (occ != null) {
      card.occupation = occ;
      continue;
    }
    final age = _after(plain, 'Вік:');
    if (age != null) {
      card.age = age;
      continue;
    }
    final gender = _after(plain, 'Стать:');
    if (gender != null) {
      card.gender = gender;
      continue;
    }
    final addr = _after(plain, 'Адреса:');
    if (addr != null) {
      // Prefer data-place-id if present in raw html
      final raw = k['markdown']?.toString() ?? '';
      final pid = RegExp(
        r'data-place-id="([^"]*)"',
        caseSensitive: false,
      ).firstMatch(raw);
      card.addressId = (pid?.group(1) ?? addr).trim();
      card.addressLabel = addr.trim();
      continue;
    }
    final status = _after(plain, 'Статус у грі:');
    if (status != null) {
      card.inGameStatus = status;
      continue;
    }
  }
}

void _parseItems(Map<String, dynamic> dropdown, NpcCardData card) {
  final items = <String>[];
  for (final k in _asMaps(dropdown['children'])) {
    if (k['type'] != 'text') continue;
    final plain = plainText(k['markdown']?.toString() ?? '');
    if (plain.isEmpty) continue;

    // Legacy labeled rows → plain item names.
    final phone = _after(plain, 'Телефон:');
    if (phone != null) {
      final name = phone.trim();
      if (name.isNotEmpty) items.add(name);
      continue;
    }
    final vip = _after(plain, 'VIP-абонемент у спортзал:') ??
        _after(plain, 'VIP:');
    if (vip != null) {
      final v = vip.trim().toLowerCase();
      if (v.isNotEmpty && v != 'ні' && v != 'no' && v != '-' && v != 'немає') {
        items.add(vip.trim());
      }
      continue;
    }

    for (final line in plain.split('\n')) {
      final name = stripItemNumber(line);
      if (name.isNotEmpty) items.add(name);
    }
  }
  card.items = items;
}

final _itemJunkPrefix = RegExp(
  r'^[▸▾►▼‹›><«»\-–—•·\s]+',
);

/// `1. Iphone` / `▸ 2.Ключі` → bare name (space after `.` preferred).
String stripItemNumber(String raw) {
  var s = raw.trim();
  if (s.isEmpty) return '';
  s = s.replaceFirst(_itemJunkPrefix, '').trim();
  final m = RegExp(r'^\d+\.\s*(.*)$').firstMatch(s);
  if (m != null) {
    return (m.group(1) ?? '').replaceFirst(_itemJunkPrefix, '').trim();
  }
  return s;
}

/// Always `1. name` with a space after the dot — no fold marks.
String formatNumberedItems(List<String> items) {
  final out = <String>[];
  var n = 1;
  for (final raw in items) {
    final name = stripItemNumber(raw);
    if (name.isEmpty) continue;
    out.add('$n. $name');
    n++;
  }
  return out.join('\n');
}

List<String> parseNumberedItems(String text) {
  final out = <String>[];
  for (final line in text.split('\n')) {
    final name = stripItemNumber(line);
    if (name.isNotEmpty) out.add(name);
  }
  return out;
}

NpcStatLine? _parseStat(String plain, String label) {
  if (!plain.toLowerCase().startsWith(label.toLowerCase())) return null;
  // «Хтивість: 0 – 1000 · старт з 100»
  final body = plain.substring(label.length).replaceFirst(RegExp(r'^:\s*'), '');
  final noteMatch = RegExp(r'(при\s+відносинах.+)').firstMatch(body);
  var core = body;
  var note = '';
  if (noteMatch != null) {
    note = noteMatch.group(1)!.trim();
    core = body.replaceAll(noteMatch.group(0)!, '').trim();
  }
  final startMatch = RegExp(
    r'старт\s*з\s*([+\-]?\d+)',
    caseSensitive: false,
  ).firstMatch(core);
  final start = startMatch?.group(1) ?? '';
  var range = core;
  if (startMatch != null) {
    range = core.substring(0, startMatch.start).replaceAll('·', '').trim();
  }
  range = range.replaceAll(RegExp(r'[·.]+$'), '').trim();
  return NpcStatLine(label: label, range: range, start: start, note: note);
}

String? _after(String plain, String label) {
  final low = plain.toLowerCase();
  final key = label.toLowerCase();
  if (!low.startsWith(key) && !low.contains(key)) {
    // allow start
    final idx = low.indexOf(key);
    if (idx < 0) return null;
    return plain.substring(idx + label.length).replaceFirst(RegExp(r'^[\s:]+'), '').trim();
  }
  if (low.startsWith(key)) {
    return plain.substring(label.length).replaceFirst(RegExp(r'^[\s:]+'), '').trim();
  }
  final idx = low.indexOf(key);
  return plain.substring(idx + label.length).replaceFirst(RegExp(r'^[\s:]+'), '').trim();
}

String? _match(String plain, String pattern) {
  final m = RegExp(pattern, caseSensitive: false).firstMatch(plain);
  return m?.group(1);
}

Map<String, dynamic>? _findDropdown(dynamic blocks, String title) {
  if (blocks is! List) return null;
  final want = title.toLowerCase();
  for (final b in blocks) {
    if (b is! Map) continue;
    if (b['type']?.toString() != 'dropdown') continue;
    if (plainText(b['title']?.toString()).toLowerCase() == want) {
      return Map<String, dynamic>.from(b);
    }
  }
  return null;
}

List<Map<String, dynamic>> _asMaps(dynamic raw) {
  if (raw is! List) return const [];
  return [
    for (final e in raw)
      if (e is Map) Map<String, dynamic>.from(e),
  ];
}

/// Drop fold/chevron marks that Windows QB sometimes leaves on media captions.
String _cleanMediaCaption(String raw) {
  var s = raw.trim();
  s = s.replaceFirst(RegExp(r'^[▸▾►▼›>»]+\s*'), '');
  return s.trim();
}

String resolveNpcMediaPath(Directory npcDir, String relative) {
  if (relative.isEmpty) return '';
  if (relative.startsWith('/') || RegExp(r'^[A-Za-z]:').hasMatch(relative)) {
    return relative;
  }
  return '${npcDir.path}/$relative';
}
