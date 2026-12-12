/// Best-effort import of Python QB `quest.json` (version 1 + HTML blocks)
/// into [QuestDocument] schema v2.
library;

import '../domain/domain.dart';
import 'html_plain.dart';

final _buttonMark = RegExp(r'\*\*([^*\n]+?)\*\*');
final _buttonSpan = RegExp(
  r'<span[^>]*class="[^"]*quest-button[^"]*"[^>]*>(.*?)</span>',
  caseSensitive: false,
  dotAll: true,
);
final _stepTitle = RegExp(
  r'^Крок\s*\((\d+(?:\.\d+)*)\)\s*(.*)$',
  caseSensitive: false,
  dotAll: true,
);
final _stepCaption = RegExp(
  r'^step_(\d+(?:_\d+)*)$',
  caseSensitive: false,
);
final _idInline = RegExp(
  r'(^|[^A-Za-z0-9_])id\s*[:=]\s*([A-Za-z][A-Za-z0-9_]*)',
  caseSensitive: false,
);
final _ownerInline = RegExp(
  r'(^|[^a-z0-9_])owner\s*[:=]\s*([a-zA-Z][a-zA-Z0-9_]*)',
  caseSensitive: false,
);
final _flagPair = RegExp(
  r'([a-zA-Z_][a-zA-Z0-9_]*)\s*[:=]\s*(-?\d+|true|false)',
  caseSensitive: false,
);
final _timeRange = RegExp(
  r'(?<from>\d{1,2}:\d{2})\s*[-–—]\s*(?<to>\d{1,2}:\d{2})',
);
final _idLineStart = RegExp(r'^\s*id\s*[:=]', caseSensitive: false);
final _actionTitleLead = RegExp(
  r'^(Дія\s*:\s*)?(tap\s*on\s*->\s*)?',
  caseSensitive: false,
  dotAll: true,
);
final _brTag = RegExp(r'<br\s*/?>', caseSensitive: false);

const _dayIds = {'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'};

const _videoExt = {'.webm', '.mp4', '.mov', '.mkv', '.avi', '.m4v'};
const _imageExt = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'};

bool isLegacyQuestMap(Map<String, dynamic> json) {
  if (json['schemaVersion'] == kQuestSchemaVersion) return false;
  if (json['steps'] is List && json['start'] is Map) return false;
  return json.containsKey('blocks') || json['version'] == 1;
}

bool isV2QuestMap(Map<String, dynamic> json) {
  if (json['schemaVersion'] == kQuestSchemaVersion) return true;
  return json['steps'] is List && json['start'] is Map;
}

QuestDocument decodeQuestMap(
  Map<String, dynamic> json, {
  String? folderId,
  String? ownerHint,
}) {
  if (isV2QuestMap(json) && !isLegacyQuestMap(json)) {
    return QuestDocument.fromJson(json);
  }
  if (isLegacyQuestMap(json)) {
    return importLegacyQuestJson(
      json,
      folderId: folderId,
      ownerHint: ownerHint,
    );
  }
  // Unknown — try v2 first.
  return QuestDocument.fromJson(json);
}

QuestDocument importLegacyQuestJson(
  Map<String, dynamic> json, {
  String? folderId,
  String? ownerHint,
}) {
  final title = plainText(json['title']?.toString() ?? '');
  final blocks = _asMapList(json['blocks']);
  final gameId = (json['game_id'] ?? json['gameId'])?.toString().trim() ?? '';

  final startMeta = _collectStart(blocks);
  final ownerDisplay = startMeta.owner.isNotEmpty
      ? startMeta.owner
      : (ownerHint ?? '');
  final ownerId = slugify(
    ownerDisplay.isNotEmpty ? ownerDisplay : (ownerHint ?? 'npc'),
    fallback: 'npc',
  );

  final id = (folderId != null && folderId.isNotEmpty)
      ? folderId
      : folderIdFromTitle(title.isEmpty ? 'quest' : title);

  var contentId = gameId.isNotEmpty
      ? gameId
      : (startMeta.explicitId.isNotEmpty ? startMeta.explicitId : '');
  if (contentId.isEmpty) {
    final ordinal = int.tryParse(RegExp(r'^(\d+)').firstMatch(id)?.group(1) ?? '') ??
        1;
    contentId = buildContentId(
      ownerId: ownerId,
      questTitle: title.isEmpty ? id : title,
      ordinal: ordinal,
    );
  }

  final steps = <QuestStep>[];
  _walkBlocks(blocks, steps, shared: startMeta);

  return QuestDocument(
    id: id,
    title: title.isEmpty ? id : title,
    contentId: contentId,
    ownerId: ownerId,
    start: StartBlock(
      owner: ownerDisplay.isNotEmpty ? ownerDisplay : ownerId,
      placeId: startMeta.placeId,
      prerequisites: startMeta.prerequisites,
      parameters: startMeta.parameters,
      variables: startMeta.variables,
      when: startMeta.when,
      extraInfo: startMeta.extraInfo,
    ),
    steps: steps,
    meta: QuestMeta(
      stub: (json['stubs'] as List?)?.isNotEmpty == true,
      notes: 'imported from legacy quest.json',
    ),
  );
}

class _StartBag {
  String owner = '';
  String explicitId = '';
  String? placeId;
  String prerequisites = '';
  String parameters = '';
  String variables = '';
  String extraInfo = '';
  QuestWhen when = const QuestWhen();
}

_StartBag _collectStart(List<Map<String, dynamic>> blocks) {
  final meta = _StartBag();
  for (final block in blocks) {
    if (_isStart(block)) {
      _fillStartFromChildren(block, meta);
      break;
    }
    // Nested start under a wrapper.
    for (final child in _children(block)) {
      if (_isStart(child)) {
        _fillStartFromChildren(child, meta);
        return meta;
      }
    }
  }
  // Fallback: scan top-level texts for owner/id.
  if (meta.owner.isEmpty || meta.explicitId.isEmpty) {
    for (final block in blocks) {
      _scanOwnerId(block, meta);
    }
  }
  return meta;
}

void _fillStartFromChildren(Map<String, dynamic> start, _StartBag meta) {
  for (final child in _iterMetaText(start)) {
    _applyStartField(child, meta);
  }
  _scanOwnerId(start, meta);
}

void _scanOwnerId(Map<String, dynamic> block, _StartBag meta) {
  final blob = [
    plainText(block['title']?.toString()),
    plainText(block['markdown']?.toString()),
    plainText(block['text']?.toString()),
    for (final c in _children(block))
      if (c['type'] == 'text') plainText(c['markdown']?.toString()),
  ].join(' ');
  final o = _ownerInline.firstMatch(blob);
  if (o != null && meta.owner.isEmpty) meta.owner = o.group(2)!;
  final id = _idInline.firstMatch(blob);
  if (id != null && meta.explicitId.isEmpty) {
    meta.explicitId = id.group(2)!;
  }
}

void _applyStartField(Map<String, dynamic> textBlock, _StartBag meta) {
  final md = textBlock['markdown']?.toString() ?? '';
  final key = _labelKey(md);
  if (key == 'місце' || key == 'де') {
    final place = _placeId(md);
    if (place != null && place.isNotEmpty) meta.placeId = place;
  } else if (key == 'коли' || key == 'коли, день' || key == 'коли спрацьовує') {
    meta.when = _mergeWhen(meta.when, _parseWhenDays(md));
  } else if (key == 'коли, час') {
    meta.when = _mergeWhen(meta.when, _parseWhenClock(md));
  } else if (key == 'передумова' || key == 'entry conditions') {
    meta.prerequisites = _afterLabel(md, const [
      'Передумова:',
      'Entry conditions:',
    ]);
  } else if (key == 'параметри') {
    meta.parameters = _afterLabel(md, const ['Параметри:']);
  } else if (key == 'змінні' || key == 'змінна' || key == 'var') {
    meta.variables = _afterLabel(md, const [
      'Змінні:',
      'Змінна:',
      'var:',
      'Var:',
    ]);
  } else if (key == 'доп. інфо' ||
      key == 'доп інфо' ||
      key == 'додаткова інформація') {
    meta.extraInfo = _afterLabel(md, const [
      'Доп. інфо:',
      'Доп інфо:',
      'Додаткова інформація:',
    ]);
  } else if (key == 'owner' || plainText(md).toLowerCase().startsWith('owner')) {
    final o = _ownerInline.firstMatch(plainText(md));
    if (o != null) meta.owner = o.group(2)!;
  } else if (key == 'id' || _idLineStart.hasMatch(plainText(md))) {
    final id = _idInline.firstMatch(plainText(md));
    if (id != null) meta.explicitId = id.group(2)!;
  }
}

void _walkBlocks(
  List<Map<String, dynamic>> blocks,
  List<QuestStep> out, {
  required _StartBag shared,
}) {
  Map<String, dynamic>? pendingEnd;
  for (final block in blocks) {
    if (_isStart(block)) continue;
    if (_isAction(block)) {
      if (pendingEnd != null) {
        _attachEnd(out, pendingEnd);
        pendingEnd = null;
      }
      out.add(_actionToStep(block));
      // Nested steps / end inside this action.
      _walkNested(block, out);
      continue;
    }
    if (_isEnd(block)) {
      pendingEnd = block;
      continue;
    }
    if (block['type'] == 'dropdown') {
      _walkBlocks(_children(block), out, shared: shared);
    }
  }
  if (pendingEnd != null) _attachEnd(out, pendingEnd);
}

void _walkNested(Map<String, dynamic> action, List<QuestStep> out) {
  Map<String, dynamic>? pendingEnd;
  for (final child in _children(action)) {
    if (_isAction(child)) {
      if (pendingEnd != null) {
        _attachEnd(out, pendingEnd);
        pendingEnd = null;
      }
      out.add(_actionToStep(child));
      _walkNested(child, out);
    } else if (_isEnd(child)) {
      pendingEnd = child;
    } else if (child['type'] == 'dropdown' && !_isStart(child)) {
      _walkBlocks(_children(child), out, shared: _StartBag());
    }
  }
  if (pendingEnd != null) _attachEnd(out, pendingEnd);
}

void _attachEnd(List<QuestStep> steps, Map<String, dynamic> endBlock) {
  if (steps.isEmpty) return;
  final rewards = _parseEndRewards(endBlock);
  final last = steps.removeLast();
  steps.add(
    QuestStep(
      key: last.key,
      index: last.index,
      tapLabel: last.tapLabel,
      dialog: last.dialog,
      bodyButtons: last.bodyButtons,
      media: last.media,
      end: rewards,
    ),
  );
}

QuestStep _actionToStep(Map<String, dynamic> action) {
  final title = _titleToPlainWithButtons(action['title']?.toString() ?? '');
  final cap = plainText(action['caption']?.toString() ?? '');
  final parsed = _parseStepIdentity(title, cap);

  final dialogParts = <String>[];
  final bodyButtons = <String>[];
  final media = <MediaRef>[];

  for (final child in _children(action)) {
    final type = child['type']?.toString() ?? '';
    if (type == 'image' || type == 'video' || type == 'launch') {
      final path = child['path']?.toString() ?? '';
      if (path.isEmpty) continue;
      final rel = _relativeMedia(path);
      final kind = _mediaKind(type, rel);
      media.add(MediaRef(kind: kind, path: rel));
      continue;
    }
    if (type != 'text') continue;
    final md = child['markdown']?.toString() ?? '';
    final key = _labelKey(md);
    if (key == 'діалог') {
      var body = _afterLabel(md, const ['Діалог:']);
      body = body.replaceAll(_buttonMark, '').trim();
      if (body.isNotEmpty) dialogParts.add(body);
    } else if (key == 'кнопки' || key == 'кнопка' || md.contains('**')) {
      bodyButtons.addAll(_extractButtonLabels(md));
    } else if (key.isEmpty) {
      final body = plainText(md);
      if (body.isNotEmpty && !body.toLowerCase().startsWith('tap')) {
        dialogParts.add(body);
      }
    }
  }

  return QuestStep(
    key: parsed.key,
    index: parsed.index,
    tapLabel: parsed.tapLabel,
    dialog: dialogParts.join('\n\n'),
    bodyButtons: bodyButtons,
    media: media,
  );
}

({String key, String index, String tapLabel}) _parseStepIdentity(
  String titlePlain,
  String caption,
) {
  String? index;
  var tap = '';

  final cap = _stepCaption.firstMatch(caption);
  if (cap != null) {
    final raw = cap.group(1)!;
    index = raw.replaceAll('_', '.');
  }

  final tm = _stepTitle.firstMatch(titlePlain);
  String rest;
  if (tm != null) {
    index ??= tm.group(1);
    rest = (tm.group(2) ?? '').trim();
  } else {
    rest = titlePlain;
  }

  // Strip «Дія: tap on ->»
  rest = rest.replaceFirst(_actionTitleLead, '');
  final marks = _buttonMark.allMatches(rest).toList();
  if (marks.isNotEmpty) {
    tap = marks.first.group(1)!.trim();
  } else {
    tap = rest.trim();
  }

  index ??= '01';
  final key = 'step_${index.replaceAll('.', '_')}';
  // Prefer dotted key form step_01.01 when nested.
  final dottedKey = index.contains('.') ? 'step_$index' : key;
  return (key: dottedKey, index: index, tapLabel: tap);
}

String _titleToPlainWithButtons(String raw) {
  var s = raw;
  s = s.replaceAllMapped(_buttonSpan, (m) {
    final inner = plainText(m.group(1));
    return '**${inner.isEmpty ? 'Кнопка' : inner}**';
  });
  s = s.replaceAll(_brTag, ' ');
  return plainText(s);
}

List<String> _extractButtonLabels(String markdown) {
  final plain = plainText(markdown);
  var body = _afterLabel(plain, const ['Кнопки:', 'Кнопка:']);
  if (body.isEmpty && plain.contains('**')) body = plain;
  final out = <String>[];
  for (final m in _buttonMark.allMatches(body)) {
    final label = m.group(1)!.trim();
    if (label.isNotEmpty) out.add(label);
  }
  return out;
}

StepRewards _parseEndRewards(Map<String, dynamic> endBlock) {
  var minutes = 0;
  String? teleport;
  final flags = <String, dynamic>{};
  final alex = <String, num>{};
  final owner = <String, num>{};
  num? money;

  for (final child in _iterMetaText(endBlock)) {
    final md = child['markdown']?.toString() ?? '';
    final key = _labelKey(md);
    if (key == 'час') {
      final m = _parseMinutes(md);
      if (m != null) minutes = m;
    } else if (key == 'телепорт') {
      final dest = _placeId(md);
      if (dest != null && dest.isNotEmpty) teleport = dest;
    } else if (key == 'сейв' ||
        key == 'змінні' ||
        key == 'змінна' ||
        key == 'var' ||
        key == 'прапорці' ||
        key == 'прапорець') {
      flags.addAll(_parseFlags(md));
    } else if (key == 'стати' ||
        md.contains('qb-stat-ctl') ||
        plainText(md).toLowerCase().contains('стати')) {
      final bags = _extractStatCtls(md);
      if (bags['alex'] != null) alex.addAll(bags['alex']!);
      if (bags['owner'] != null) owner.addAll(bags['owner']!);
      if (bags['gg'] != null) {
        for (final e in bags['gg']!.entries) {
          if (e.key == 'money') {
            money = e.value;
          } else {
            alex[e.key] = e.value;
          }
        }
      }
      if (alex.containsKey('money')) {
        money = alex.remove('money');
      }
      if (owner.containsKey('money') && money == null) {
        money = owner.remove('money');
      }
    }
  }

  return StepRewards(
    minutes: minutes,
    teleport: teleport,
    flags: flags,
    alex: alex,
    owner: owner,
    money: money,
  );
}

int? _parseMinutes(String html) {
  final ctl = firstTagOpen(html, 'qb-time-ctl');
  if (ctl != null) {
    final v = attr(ctl, 'data-value').trim();
    if (RegExp(r'^\d+$').hasMatch(v)) return int.parse(v);
  }
  final body = _afterLabel(html, const ['Час:']);
  final m = RegExp(r'(\d+)\s*(?:хв|хвилин|min|minutes)?', caseSensitive: false)
      .firstMatch(body);
  return m == null ? null : int.tryParse(m.group(1)!);
}

Map<String, dynamic> _parseFlags(String html) {
  final body = _afterLabel(html, const [
    'Сейв:',
    'var:',
    'Var:',
    'Змінні:',
    'Змінна:',
    'Прапорці:',
    'Прапорець:',
  ]);
  final flags = <String, dynamic>{};
  for (final m in _flagPair.allMatches(body)) {
    final key = m.group(1)!;
    final value = m.group(2)!;
    final low = value.toLowerCase();
    if (low == 'true') {
      flags[key] = true;
    } else if (low == 'false') {
      flags[key] = false;
    } else {
      flags[key] = int.tryParse(value) ?? value;
    }
  }
  return flags;
}

Map<String, Map<String, num>> _extractStatCtls(String html) {
  final bags = <String, Map<String, num>>{};
  for (final m in RegExp(
    r'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*>',
    caseSensitive: false,
  ).allMatches(html)) {
    final chunk = m.group(0)!;
    final key = attr(chunk, 'data-stat').trim();
    if (key.isEmpty || key == 'item' || key == 'custom') continue;
    final op = attr(chunk, 'data-op');
    final a = attr(chunk, 'data-a').trim();
    if (a.isEmpty) continue;
    final n = int.tryParse(a);
    if (n == null) continue;
    final bag = (attr(chunk, 'data-bag').trim().isEmpty)
        ? 'owner'
        : attr(chunk, 'data-bag').trim().toLowerCase();
    final value = op == '-' ? -n.abs() : (op == '=' ? n : n.abs());
    bags.putIfAbsent(bag, () => {})[key] = value;
  }
  return bags;
}

QuestWhen _parseWhenDays(String html) {
  final days = <String>[];
  var weekdays = false;
  var weekends = false;
  final daysTag = firstTagOpen(html, 'qb-days');
  if (daysTag != null) {
    for (final d in attr(daysTag, 'data-selected').split(',')) {
      final t = d.trim().toLowerCase();
      if (_dayIds.contains(t)) days.add(t);
    }
  }
  final periodTag = firstTagOpen(html, 'qb-period');
  final period = periodTag == null
      ? ''
      : attr(periodTag, 'data-value').trim().toLowerCase();
  if (period == 'weekdays') weekdays = true;
  if (period == 'weekends') weekends = true;
  if (period == 'all_week' || period == 'allweek' || period == 'week') {
    weekdays = true;
    weekends = true;
  }
  final body = _afterLabel(html, const [
    'Коли, день:',
    'Коли:',
    'Коли спрацьовує:',
  ]).toLowerCase();
  if (body.contains('будн') || body.contains('weekday')) weekdays = true;
  if (body.contains('вихідн') || body.contains('weekend')) weekends = true;
  String? from;
  String? to;
  final rng = _timeRange.firstMatch(body);
  if (rng != null) {
    from = rng.namedGroup('from');
    to = _exportEndTime(rng.namedGroup('to')!);
  }
  return QuestWhen(
    days: days,
    weekdays: weekdays,
    weekends: weekends,
    from: from,
    to: to,
  );
}

QuestWhen _parseWhenClock(String html) {
  final clock = firstTagOpen(html, 'qb-clock-range');
  if (clock != null) {
    final fh = int.tryParse(attr(clock, 'data-from-h'));
    final fm = int.tryParse(attr(clock, 'data-from-m'));
    final th = int.tryParse(attr(clock, 'data-to-h'));
    final tm = int.tryParse(attr(clock, 'data-to-m'));
    String? from;
    String? to;
    if (fh != null && fm != null) {
      from = _fmtHhmm(fh.clamp(0, 24), fm.clamp(0, 55));
    }
    if (th != null && tm != null) {
      to = _exportEndTimeParts(th, tm);
    }
    return QuestWhen(from: from, to: to);
  }
  final body = _afterLabel(html, const ['Коли, час:', 'Коли час:']);
  final hit = RegExp(
    r'з\s*(\d{1,2}):(\d{2})\s*до\s*(\d{1,2}):(\d{2})',
    caseSensitive: false,
  ).firstMatch(body);
  if (hit != null) {
    return QuestWhen(
      from: _fmtHhmm(int.parse(hit.group(1)!), int.parse(hit.group(2)!)),
      to: _exportEndTimeParts(int.parse(hit.group(3)!), int.parse(hit.group(4)!)),
    );
  }
  final rng = _timeRange.firstMatch(body);
  if (rng != null) {
    return QuestWhen(
      from: rng.namedGroup('from'),
      to: _exportEndTime(rng.namedGroup('to')!),
    );
  }
  return const QuestWhen();
}

QuestWhen _mergeWhen(QuestWhen a, QuestWhen b) {
  return QuestWhen(
    days: b.days.isNotEmpty ? b.days : a.days,
    weekdays: a.weekdays || b.weekdays,
    weekends: a.weekends || b.weekends,
    from: b.from ?? a.from,
    to: b.to ?? a.to,
  );
}

String? _placeId(String html) {
  final hit = RegExp(
    r'data-place-id="([^"]*)"',
    caseSensitive: false,
  ).firstMatch(html);
  if (hit != null) {
    final pid = hit.group(1)!.trim();
    if (pid.isNotEmpty) return pid;
  }
  final body = _afterLabel(html, const ['Місце:', 'Де:', 'Телепорт:']);
  if (body.isEmpty) return null;
  return body.split(RegExp(r'\s+')).first;
}

String _labelKey(String text) {
  final raw = plainText(text).toLowerCase();
  const keys = [
    'діалог',
    'кнопки',
    'кнопка',
    'місце',
    'де',
    'коли, день',
    'коли, час',
    'коли спрацьовує',
    'коли',
    'передумова',
    'параметри',
    'змінні',
    'змінна',
    'var',
    'доп. інфо',
    'доп інфо',
    'додаткова інформація',
    'прапорці',
    'прапорець',
    'час',
    'телепорт',
    'сейв',
    'стати',
    'entry conditions',
    'owner',
    'id',
  ];
  for (final key in keys) {
    if (raw.startsWith(key)) return key;
  }
  return '';
}

String _afterLabel(String htmlOrText, List<String> labels) {
  final raw = plainText(htmlOrText);
  for (final label in labels) {
    if (raw.toLowerCase().startsWith(label.toLowerCase())) {
      return raw.substring(label.length).replaceFirst(RegExp(r'^[\s:]+'), '');
    }
    final idx = raw.toLowerCase().indexOf(label.toLowerCase());
    if (idx >= 0) {
      return raw
          .substring(idx + label.length)
          .replaceFirst(RegExp(r'^[\s:]+'), '');
    }
  }
  return raw;
}

String _fmtHhmm(int hour, int minute) =>
    '${hour.toString().padLeft(2, '0')}:${minute.toString().padLeft(2, '0')}';

String _exportEndTime(String hhmm) {
  final parts = hhmm.split(':');
  if (parts.length != 2) return hhmm;
  final h = int.tryParse(parts[0]) ?? 0;
  final m = int.tryParse(parts[1]) ?? 0;
  return _exportEndTimeParts(h, m);
}

String _exportEndTimeParts(int hour, int minute) {
  hour = hour.clamp(0, 24);
  minute = minute.clamp(0, 59);
  if (minute == 0) {
    if (hour <= 0) return '00:00';
    return _fmtHhmm(hour - 1, 59);
  }
  if (hour >= 24) return '23:59';
  return _fmtHhmm(hour, minute);
}

String _relativeMedia(String path) {
  var p = path.replaceAll('\\', '/');
  if (p.contains('media/')) {
    p = 'media/${p.split('media/').last}';
  } else if (!p.startsWith('media/')) {
    final name = p.split('/').last;
    p = 'media/$name';
  }
  return p;
}

String _mediaKind(String type, String path) {
  if (type == 'video' || type == 'image') return type;
  final ext = path.contains('.') ? '.${path.split('.').last.toLowerCase()}' : '';
  if (_videoExt.contains(ext)) return 'video';
  if (_imageExt.contains(ext)) return 'image';
  return 'video';
}

bool _isStart(Map<String, dynamic> block) {
  if (block['type'] != 'dropdown') return false;
  return plainText(block['title']?.toString()).toLowerCase().startsWith('старт');
}

bool _isEnd(Map<String, dynamic> block) {
  if (block['type'] != 'dropdown') return false;
  final t = plainText(block['title']?.toString()).toLowerCase();
  return t.startsWith('кінець кроку') || t.startsWith('кінець');
}

bool _isAction(Map<String, dynamic> block) {
  if (block['type'] != 'dropdown') return false;
  final title = plainText(block['title']?.toString()).toLowerCase();
  if (title.startsWith('if') ||
      title.startsWith('старт') ||
      title.startsWith('кінець')) {
    return false;
  }
  final cap = plainText(block['caption']?.toString()).toLowerCase();
  if (cap.startsWith('step_')) return true;
  if (title.startsWith('крок')) return true;
  if (title.startsWith('дія') || title.contains('tap on')) return true;
  return block['bare'] == true;
}

Iterable<Map<String, dynamic>> _iterMetaText(Map<String, dynamic> parent) sync* {
  for (final child in _children(parent)) {
    if (child['type'] == 'text') {
      yield child;
    } else if (child['type'] == 'dropdown') {
      final title = plainText(child['title']?.toString()).toLowerCase();
      if (title.startsWith('старт') ||
          title.startsWith('змінн') ||
          title.startsWith('прапор')) {
        yield* _iterMetaText(child);
      }
    }
  }
}

List<Map<String, dynamic>> _children(Map<String, dynamic> block) =>
    _asMapList(block['children']);

List<Map<String, dynamic>> _asMapList(dynamic raw) {
  if (raw is! List) return const [];
  return [
    for (final e in raw)
      if (e is Map) Map<String, dynamic>.from(e),
  ];
}
