import 'dart:convert';
import 'dart:io';

import '../legacy/html_plain.dart';
import '../storage/project_models.dart';
import 'locations.dart';
import 'npc_card.dart';
import 'schedule_presence.dart';

const kNpcCardTitle = 'Картка NPC';
const kNpcScheduleTitle = 'Розклад';
const kNpcQuestsTitle = 'Квести';
const kNpcEventsTitle = 'Івенти';

class NpcQuestRef {
  const NpcQuestRef({
    required this.id,
    required this.title,
    required this.relativePath,
    this.open = false,
  });

  final String id;
  final String title;
  final String relativePath;
  final bool open;
}

class NpcEventRef {
  const NpcEventRef({
    required this.id,
    required this.title,
    required this.relativePath,
  });

  final String id;
  final String title;
  final String relativePath;
}

class NpcHomeDocument {
  NpcHomeDocument({
    required this.npc,
    required this.title,
    required this.card,
    required this.scheduleRows,
    this.quests = const [],
    this.events = const [],
    this.eventsNote = '',
    this.questsSectionOpen = true,
    this.cardOpen = true,
    this.scheduleOpen = true,
    this.eventsOpen = false,
    this.locationCatalog = const LocationCatalog(),
    this.presenceDb,
  });

  final NpcHomeRef npc;
  final String title;
  NpcCardData card;
  List<MutableScheduleRow> scheduleRows;
  final List<NpcQuestRef> quests;
  final List<NpcEventRef> events;
  final String eventsNote;
  final bool questsSectionOpen;
  final bool cardOpen;
  final bool scheduleOpen;
  final bool eventsOpen;
  final LocationCatalog locationCatalog;
  SchedulePresenceDb? presenceDb;

  List<LocationOption> get locations => locationCatalog.flat;

  void refreshWhoElse() {
    final db = presenceDb;
    final selfId = card.npcId.isNotEmpty ? card.npcId : npc.npcName;
    for (final row in scheduleRows) {
      if (db == null) {
        row.whoElse = '';
        continue;
      }
      final names = db.whoElseFor(
        selfNpcId: selfId,
        locationId: row.locationId,
        days: row.days,
        time: row.time,
      );
      row.whoElse = names.join(', ');
    }
  }
}

Future<NpcHomeDocument> loadNpcHome(
  NpcHomeRef npc, {
  Directory? projectRoot,
  SchedulePresenceDb? presenceDb,
}) async {
  final dir = npc.directory;
  final cardFile = File('${dir.path}/npc.json');
  final scheduleFile = File('${dir.path}/schedule.json');
  final questsFile = File('${dir.path}/quests.json');
  final eventsFile = File('${dir.path}/events.json');

  final cardJson = await _readJson(cardFile);
  final schedule = await _readJson(scheduleFile);
  final questsMeta = await _readJson(questsFile);
  final eventsDoc = await _readJson(eventsFile);

  final title = plainText(cardJson?['title']?.toString() ?? npc.npcName);
  final card = parseNpcCard(npcJson: cardJson, ownerFallback: npc.npcName);
  final scheduleParsed = _extractSchedule(schedule);
  final quests = await _extractQuests(dir, questsMeta);
  final eventsParsed = await _extractEvents(dir, eventsDoc);
  final locationCatalog = projectRoot == null
      ? const LocationCatalog()
      : await loadLocationCatalog(projectRoot);

  final db = presenceDb ??
      (projectRoot == null
          ? null
          : await SchedulePresenceDb.build(projectRoot));
  if (db != null && projectRoot != null) {
    await db.save(projectRoot);
  }

  final rows = [
    for (final r in scheduleParsed.rows)
      MutableScheduleRow.fromNpcScheduleRow(r, catalog: locationCatalog),
  ];

  final home = NpcHomeDocument(
    npc: npc,
    title: title.isEmpty ? npc.npcName : title,
    card: card,
    scheduleRows: rows,
    quests: quests,
    events: eventsParsed.events,
    eventsNote: eventsParsed.note,
    questsSectionOpen: questsMeta?['open'] == true || quests.isNotEmpty,
    locationCatalog: locationCatalog,
    presenceDb: db,
  );
  home.refreshWhoElse();
  return home;
}

Future<Map<String, dynamic>?> _readJson(File file) async {
  if (!await file.exists()) return null;
  try {
    final raw = jsonDecode(await file.readAsString());
    if (raw is Map<String, dynamic>) return raw;
    if (raw is Map) return Map<String, dynamic>.from(raw);
  } catch (_) {}
  return null;
}

({List<String> headers, List<NpcScheduleRow> rows}) _extractSchedule(
  Map<String, dynamic>? doc,
) {
  const defaults = ['Час', 'Дні', 'Локація', 'Дія', 'Хто ще є в локації'];
  if (doc == null) {
    return (headers: defaults, rows: const []);
  }
  final section = _findDropdown(doc['blocks'], kNpcScheduleTitle) ??
      _firstDropdown(doc['blocks']);
  if (section == null) return (headers: defaults, rows: const []);

  for (final child in section['children'] as List? ?? const []) {
    if (child is! Map) continue;
    if (child['type']?.toString() != 'table') continue;
    // Table may store JSON in markdown/text or structured fields.
    final headers = [
      for (final h in child['headers'] as List? ?? const []) h.toString(),
    ];
    final rowsRaw = child['rows'] as List? ?? const [];
    if (headers.isNotEmpty || rowsRaw.isNotEmpty) {
      return (
        headers: headers.isEmpty ? defaults : headers,
        rows: [
          for (final r in rowsRaw)
            if (r is List)
              NpcScheduleRow(
                time: r.isNotEmpty ? r[0].toString() : '',
                days: r.length > 1 ? r[1].toString() : '',
                location: r.length > 2 ? r[2].toString() : '',
                action: r.length > 3 ? r[3].toString() : '',
                whoElse: r.length > 4 ? r[4].toString() : '',
              ),
        ],
      );
    }
    final blob = child['markdown']?.toString() ?? child['text']?.toString() ?? '';
    if (blob.trim().startsWith('{')) {
      try {
        final parsed = jsonDecode(blob);
        if (parsed is Map) {
          final h = [
            for (final x in parsed['headers'] as List? ?? const []) x.toString(),
          ];
          final rows = <NpcScheduleRow>[];
          for (final r in parsed['rows'] as List? ?? const []) {
            if (r is! List) continue;
            rows.add(
              NpcScheduleRow(
                time: r.isNotEmpty ? r[0].toString() : '',
                days: r.length > 1 ? r[1].toString() : '',
                location: r.length > 2 ? r[2].toString() : '',
                action: r.length > 3 ? r[3].toString() : '',
                whoElse: r.length > 4 ? r[4].toString() : '',
              ),
            );
          }
          return (headers: h.isEmpty ? defaults : h, rows: rows);
        }
      } catch (_) {}
    }
  }
  return (headers: defaults, rows: const []);
}

Future<List<NpcQuestRef>> _extractQuests(
  Directory npcDir,
  Map<String, dynamic>? meta,
) async {
  final fromMeta = <NpcQuestRef>[];
  for (final q in meta?['quests'] as List? ?? const []) {
    if (q is! Map) continue;
    final id = plainText(q['id']?.toString() ?? '');
    final title = plainText(q['title']?.toString() ?? id);
    final path = q['path']?.toString() ?? '';
    if (id.isEmpty && path.isEmpty) continue;
    fromMeta.add(
      NpcQuestRef(
        id: id.isEmpty ? path : id,
        title: title.isEmpty ? id : title,
        relativePath: path,
        open: q['open'] == true,
      ),
    );
  }
  if (fromMeta.isNotEmpty) return fromMeta;

  // Fallback: scan quests/
  final questsDir = Directory('${npcDir.path}/quests');
  if (!await questsDir.exists()) return const [];
  final out = <NpcQuestRef>[];
  await for (final e in questsDir.list()) {
    if (e is! Directory) continue;
    final qf = File('${e.path}/quest.json');
    if (!await qf.exists()) continue;
    final name = e.uri.pathSegments.isEmpty
        ? e.path.split(Platform.pathSeparator).last
        : e.uri.pathSegments.last;
    out.add(
      NpcQuestRef(
        id: name,
        title: name,
        relativePath: 'quests/$name/quest.json',
      ),
    );
  }
  out.sort((a, b) => a.title.compareTo(b.title));
  return out;
}

Future<({List<NpcEventRef> events, String note})> _extractEvents(
  Directory npcDir,
  Map<String, dynamic>? eventsDoc,
) async {
  final eventsDir = Directory('${npcDir.path}/events');
  final disk = <NpcEventRef>[];
  if (await eventsDir.exists()) {
    await for (final e in eventsDir.list()) {
      if (e is! Directory) continue;
      final ef = File('${e.path}/event.json');
      final qf = File('${e.path}/quest.json');
      if (!await ef.exists() && !await qf.exists()) continue;
      final name = e.uri.pathSegments.isEmpty
          ? e.path.split(Platform.pathSeparator).last
          : e.uri.pathSegments.last;
      disk.add(
        NpcEventRef(
          id: name,
          title: name,
          relativePath: await ef.exists()
              ? 'events/$name/event.json'
              : 'events/$name/quest.json',
        ),
      );
    }
  }
  if (disk.isNotEmpty) return (events: disk, note: '');

  final section = _findDropdown(eventsDoc?['blocks'], kNpcEventsTitle);
  var note = '';
  if (section != null) {
    for (final c in section['children'] as List? ?? const []) {
      if (c is Map && c['type'] == 'text') {
        final t = plainText(c['markdown']?.toString() ?? '');
        if (t.isNotEmpty) {
          note = t;
          break;
        }
      }
    }
  }
  if (note.isEmpty) note = 'Немає івентів — додай блоки сюди.';
  return (events: <NpcEventRef>[], note: note);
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

Map<String, dynamic>? _firstDropdown(dynamic blocks) {
  if (blocks is! List) return null;
  for (final b in blocks) {
    if (b is Map && b['type']?.toString() == 'dropdown') {
      return Map<String, dynamic>.from(b);
    }
  }
  return null;
}
