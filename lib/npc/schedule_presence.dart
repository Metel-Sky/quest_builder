import 'dart:convert';
import 'dart:io';

import '../legacy/html_plain.dart';
import 'locations.dart';

class NpcScheduleRow {
  const NpcScheduleRow({
    this.time = '',
    this.days = '',
    this.location = '',
    this.action = '',
    this.whoElse = '',
  });

  final String time;
  final String days;
  final String location;
  final String action;
  final String whoElse;
}

/// One presence slice: NPC is at [locationId] for [days] + [time].
class SchedulePresenceEntry {
  const SchedulePresenceEntry({
    required this.npcName,
    required this.npcId,
    required this.houseId,
    required this.time,
    required this.days,
    required this.locationId,
    this.action = '',
  });

  final String npcName;
  final String npcId;
  final String houseId;
  final String time;
  final String days;
  final String locationId;
  final String action;

  Map<String, dynamic> toJson() => {
    'npcName': npcName,
    'npcId': npcId,
    'houseId': houseId,
    'time': time,
    'days': days,
    'locationId': locationId,
    'action': action,
  };
}

/// Small project-wide DB of all NPC schedules for co-location.
class SchedulePresenceDb {
  SchedulePresenceDb._(this.entries, this.builtAt);

  final List<SchedulePresenceEntry> entries;
  final DateTime builtAt;

  static Future<SchedulePresenceDb> build(Directory projectRoot) async {
    final entries = <SchedulePresenceEntry>[];
    await for (final house in projectRoot.list()) {
      if (house is! Directory) continue;
      final houseName = _base(house.path);
      if (houseName.startsWith('.') || houseName == 'docs') continue;
      await for (final npcDir in house.list()) {
        if (npcDir is! Directory) continue;
        final scheduleFile = File('${npcDir.path}/schedule.json');
        if (!await scheduleFile.exists()) continue;
        final npcName = _base(npcDir.path);
        final npcId = npcName.toLowerCase();
        try {
          final raw = jsonDecode(await scheduleFile.readAsString());
          if (raw is! Map) continue;
          final parsed = _extractScheduleRows(Map<String, dynamic>.from(raw));
          for (final row in parsed) {
            final loc = row.location.trim();
            if (loc.isEmpty) continue;
            entries.add(
              SchedulePresenceEntry(
                npcName: npcName,
                npcId: npcId,
                houseId: houseName,
                time: row.time,
                days: row.days,
                locationId: loc,
                action: row.action,
              ),
            );
          }
        } catch (_) {
          continue;
        }
      }
    }
    return SchedulePresenceDb._(entries, DateTime.now());
  }

  /// Persist for inspection / reload.
  Future<void> save(Directory projectRoot) async {
    final docs = Directory('${projectRoot.path}/docs');
    if (!await docs.exists()) await docs.create(recursive: true);
    final file = File('${docs.path}/npc_schedule_index.json');
    final payload = {
      'version': 1,
      'builtAt': builtAt.toIso8601String(),
      'entries': [for (final e in entries) e.toJson()],
    };
    await file.writeAsString(
      const JsonEncoder.withIndent('  ').convert(payload),
    );
  }

  /// Replace one NPC's slices after an in-editor schedule edit.
  void replaceNpc({
    required String npcName,
    required String npcId,
    required String houseId,
    required List<MutableScheduleRow> rows,
  }) {
    final id = npcId.toLowerCase();
    entries.removeWhere((e) => e.npcId == id);
    for (final row in rows) {
      final loc = row.locationId.trim();
      if (loc.isEmpty) continue;
      entries.add(
        SchedulePresenceEntry(
          npcName: npcName,
          npcId: id,
          houseId: houseId,
          time: row.time,
          days: row.days,
          locationId: loc,
          action: row.action,
        ),
      );
    }
  }

  /// Other NPCs overlapping this row's place/time/days.
  List<String> whoElseFor({
    required String selfNpcId,
    required String locationId,
    required String days,
    required String time,
  }) {
    final loc = locationId.trim();
    if (loc.isEmpty) return const [];
    final self = selfNpcId.toLowerCase();
    final names = <String>{};
    for (final e in entries) {
      if (e.npcId == self) continue;
      if (e.locationId != loc) continue;
      if (!daysOverlap(days, e.days)) continue;
      if (!timeRangesOverlap(time, e.time)) continue;
      names.add(e.npcName);
    }
    final list = names.toList()..sort();
    return list;
  }
}

class MutableScheduleRow {
  MutableScheduleRow({
    this.time = '',
    this.days = '',
    this.locationId = '',
    this.locationLabel = '',
    this.action = '',
    this.whoElse = '',
  });

  String time;
  String days;
  String locationId;
  String locationLabel;
  String action;
  String whoElse;

  factory MutableScheduleRow.fromNpcScheduleRow(
    NpcScheduleRow row, {
    LocationCatalog catalog = const LocationCatalog(),
  }) {
    final id = row.location.trim();
    final label = catalog.labelFor(id);
    return MutableScheduleRow(
      time: row.time,
      days: row.days,
      locationId: id,
      locationLabel: label == id && catalog.optionFor(id) == null ? id : label,
      action: row.action,
      whoElse: row.whoElse,
    );
  }

  NpcScheduleRow toNpcScheduleRow() => NpcScheduleRow(
        time: time,
        days: days,
        location: locationId,
        action: action,
        whoElse: whoElse,
      );
}

List<NpcScheduleRow> _extractScheduleRows(Map<String, dynamic> doc) {
  final section = _findDropdown(doc['blocks'], 'Розклад') ??
      _firstDropdown(doc['blocks']);
  if (section == null) return const [];
  for (final child in section['children'] as List? ?? const []) {
    if (child is! Map) continue;
    if (child['type']?.toString() != 'table') continue;
    final blob = child['markdown']?.toString() ?? '';
    if (blob.trim().startsWith('{')) {
      try {
        final parsed = jsonDecode(blob);
        if (parsed is Map) {
          return [
            for (final r in parsed['rows'] as List? ?? const [])
              if (r is List)
                NpcScheduleRow(
                  time: r.isNotEmpty ? r[0].toString() : '',
                  days: r.length > 1 ? r[1].toString() : '',
                  location: r.length > 2 ? r[2].toString() : '',
                  action: r.length > 3 ? r[3].toString() : '',
                  whoElse: r.length > 4 ? r[4].toString() : '',
                ),
          ];
        }
      } catch (_) {}
    }
    final rowsRaw = child['rows'] as List? ?? const [];
    if (rowsRaw.isNotEmpty) {
      return [
        for (final r in rowsRaw)
          if (r is List)
            NpcScheduleRow(
              time: r.isNotEmpty ? r[0].toString() : '',
              days: r.length > 1 ? r[1].toString() : '',
              location: r.length > 2 ? r[2].toString() : '',
              action: r.length > 3 ? r[3].toString() : '',
              whoElse: r.length > 4 ? r[4].toString() : '',
            ),
      ];
    }
  }
  return const [];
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

String _base(String path) {
  final n = path.replaceAll('\\', '/');
  final i = n.lastIndexOf('/');
  return i < 0 ? n : n.substring(i + 1);
}

// --- day / time overlap ---

const _dayOrder = ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'нд'];

final _dayAliases = <String, String>{
  'пн': 'пн',
  'пон': 'пн',
  'mon': 'пн',
  'вт': 'вт',
  'вів': 'вт',
  'tue': 'вт',
  'ср': 'ср',
  'wed': 'ср',
  'чт': 'чт',
  'thu': 'чт',
  'пт': 'пт',
  'fri': 'пт',
  'сб': 'сб',
  'sat': 'сб',
  'нд': 'нд',
  'нед': 'нд',
  'sun': 'нд',
};

Set<String> expandDays(String raw) {
  final s = raw
      .toLowerCase()
      .replaceAll('–', '-')
      .replaceAll('—', '-')
      .replaceAll(' ', '');
  if (s.isEmpty) return {};
  if (s.contains('пн-пт') || s == 'будні' || s == 'weekdays') {
    return {'пн', 'вт', 'ср', 'чт', 'пт'};
  }
  if (s.contains('сб-нд') || s == 'вихідні' || s == 'weekends') {
    return {'сб', 'нд'};
  }
  if (s.contains('пн-нд') || s.contains('весь')) {
    return {..._dayOrder};
  }
  final out = <String>{};
  for (final part in s.split(RegExp(r'[,;+/]'))) {
    if (part.contains('-') && part.length >= 5) {
      final bits = part.split('-');
      if (bits.length == 2) {
        final a = _dayAliases[bits[0]];
        final b = _dayAliases[bits[1]];
        if (a != null && b != null) {
          final i0 = _dayOrder.indexOf(a);
          final i1 = _dayOrder.indexOf(b);
          if (i0 >= 0 && i1 >= 0) {
            for (var i = i0; i <= i1; i++) {
              out.add(_dayOrder[i]);
            }
            continue;
          }
        }
      }
    }
    final one = _dayAliases[part];
    if (one != null) out.add(one);
  }
  return out;
}

bool daysOverlap(String a, String b) {
  final sa = expandDays(a);
  final sb = expandDays(b);
  if (sa.isEmpty || sb.isEmpty) return false;
  return sa.intersection(sb).isNotEmpty;
}

/// Minutes from midnight; ranges may wrap (23:00–06:59).
({int start, int end, bool wraps})? parseTimeRange(String raw) {
  final s = raw.replaceAll('–', '-').replaceAll('—', '-');
  final m = RegExp(r'(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})').firstMatch(s);
  if (m == null) return null;
  final start = int.parse(m.group(1)!) * 60 + int.parse(m.group(2)!);
  final end = int.parse(m.group(3)!) * 60 + int.parse(m.group(4)!);
  return (start: start, end: end, wraps: end < start);
}

bool timeRangesOverlap(String a, String b) {
  final ra = parseTimeRange(a);
  final rb = parseTimeRange(b);
  if (ra == null || rb == null) return false;

  bool pointIn(int t, ({int start, int end, bool wraps}) r) {
    if (!r.wraps) return t >= r.start && t <= r.end;
    return t >= r.start || t <= r.end;
  }

  // Sample both ranges' endpoints + midpoints roughly.
  final samples = <int>{
    ra.start,
    ra.end,
    rb.start,
    rb.end,
    if (!ra.wraps) (ra.start + ra.end) ~/ 2,
    if (!rb.wraps) (rb.start + rb.end) ~/ 2,
    if (ra.wraps) (ra.start + 24 * 60 + ra.end) ~/ 2 % (24 * 60),
    if (rb.wraps) (rb.start + 24 * 60 + rb.end) ~/ 2 % (24 * 60),
  };
  for (final t in samples) {
    if (pointIn(t, ra) && pointIn(t, rb)) return true;
  }
  // Also check interval intersection for non-wrapping.
  if (!ra.wraps && !rb.wraps) {
    return ra.start <= rb.end && rb.start <= ra.end;
  }
  return false;
}
