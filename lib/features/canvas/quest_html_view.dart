import 'package:flutter/material.dart';

import '../../legacy/html_plain.dart';
import '../../theme/qb_colors.dart';

/// Renders legacy QB markdown/HTML for quest embed rows.
class QuestHtmlView extends StatelessWidget {
  const QuestHtmlView({super.key, required this.html});

  final String html;

  @override
  Widget build(BuildContext context) {
    final dialog = _tryDialog(html);
    if (dialog != null) return dialog;

    // Interactive stats line: «+» adds every missing catalog stat at 0.
    if (html.contains('qb-stat-add') || html.contains('qb-stat-bag')) {
      return _InteractiveStatsView(html: html);
    }

    final spans = _parseSpans(html);
    if (spans.isEmpty) return const SizedBox.shrink();
    return Text.rich(
      TextSpan(children: spans),
      style: const TextStyle(fontSize: 13, height: 1.35, color: QbColors.text),
    );
  }
}

/// Same catalog as Windows QB `STAT_CATALOG`.
const _statCatalog = <(String, String)>[
  ('energy', 'Енергія'),
  ('lust', 'Хтивість'),
  ('relationship', 'Відносини'),
  ('behavior', 'Поведінка'),
  ('arousal', 'Збудження'),
  ('money', 'Гроші'),
  ('item', 'item'),
];

class _StatUnitData {
  _StatUnitData({
    required this.key,
    required this.label,
    required this.op,
    required this.amount,
    required this.item,
  });

  final String key;
  final String label;
  String op;
  String amount;
  String item;
}

class _InteractiveStatsView extends StatefulWidget {
  const _InteractiveStatsView({required this.html});
  final String html;

  @override
  State<_InteractiveStatsView> createState() => _InteractiveStatsViewState();
}

class _InteractiveStatsViewState extends State<_InteractiveStatsView> {
  late String _person;
  late List<_StatUnitData> _units;

  @override
  void initState() {
    super.initState();
    _hydrate(widget.html);
  }

  @override
  void didUpdateWidget(covariant _InteractiveStatsView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.html != widget.html) _hydrate(widget.html);
  }

  void _hydrate(String html) {
    _person = _personName(html);
    _units = _parseStatUnits(html);
  }

  void _addMissing() {
    setState(() {
      final present = {for (final u in _units) u.key};
      for (final (key, label) in _statCatalog) {
        // item may appear more than once in v1; here add once if absent.
        if (present.contains(key)) continue;
        present.add(key);
        _units.add(
          _StatUnitData(
            key: key,
            label: label,
            op: key == 'energy' ? '-' : '+',
            amount: '0',
            item: '',
          ),
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    const base = TextStyle(fontSize: 13, height: 1.35, color: QbColors.text);
    const pink = Color(0xFFE255A1);
    final children = <InlineSpan>[
      const TextSpan(
        text: 'Стати ',
        style: TextStyle(
          color: Color(0xFFFFFFFF),
          fontWeight: FontWeight.w700,
          fontSize: 13,
          height: 1.35,
        ),
      ),
      TextSpan(
        text: '(${_person.isEmpty ? '…' : _person}) ',
        style: const TextStyle(
          color: pink,
          fontWeight: FontWeight.w700,
          fontSize: 13,
          height: 1.35,
        ),
      ),
      WidgetSpan(
        alignment: PlaceholderAlignment.middle,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 2),
          child: Tooltip(
            message: 'Додати всі відсутні стати (0)',
            child: InkWell(
              onTap: _addMissing,
              borderRadius: BorderRadius.circular(6),
              child: const _QbChip(label: '+', on: false, minWidth: 28),
            ),
          ),
        ),
      ),
      const TextSpan(text: ':  '),
    ];

    for (var i = 0; i < _units.length; i++) {
      final u = _units[i];
      if (i > 0) children.add(const TextSpan(text: '  '));
      children.add(
        TextSpan(
          text: '${u.label}: ',
          style: const TextStyle(
            color: pink,
            fontWeight: FontWeight.w700,
            fontSize: 13,
            height: 1.35,
          ),
        ),
      );
      children.add(
        WidgetSpan(
          alignment: PlaceholderAlignment.middle,
          child: _StatCtlView(
            op: u.op,
            amount: u.amount,
            item: u.item,
            statKey: u.key,
          ),
        ),
      );
    }

    return Text.rich(TextSpan(style: base, children: children));
  }
}

String _personName(String html) {
  final m = RegExp(
    r'<span[^>]*class="[^"]*qb-person-name[^"]*"[^>]*>([\s\S]*?)</span>',
    caseSensitive: false,
  ).firstMatch(html);
  if (m != null) {
    final n = plainText(m.group(1));
    if (n.isNotEmpty) return n;
  }
  final bag = _bagId(html);
  if (bag.isEmpty) return '';
  return bag[0].toUpperCase() + bag.substring(1);
}

String _bagId(String html) {
  for (final token in ['qb-stat-add', 'qb-stat-bag', 'qb-stat-ctl']) {
    final tag = firstTagOpen(html, token);
    if (tag == null) continue;
    final bag = attr(tag, 'data-bag').trim();
    if (bag.isNotEmpty) return bag.toLowerCase();
  }
  return 'alex';
}

List<_StatUnitData> _parseStatUnits(String html) {
  final out = <_StatUnitData>[];
  final seen = <String>{};
  for (final m in RegExp(
    r'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*>',
    caseSensitive: false,
  ).allMatches(html)) {
    final tag = m.group(0)!;
    final key = attr(tag, 'data-stat').trim().toLowerCase();
    if (key.isEmpty) continue;
    // Allow multiple item rows; skip duplicate numeric keys.
    if (key != 'item' && !seen.add(key)) continue;
    if (key == 'item') seen.add(key);
    String label = key;
    for (final (k, l) in _statCatalog) {
      if (k == key) {
        label = l;
        break;
      }
    }
    // Prefer label from qb-stat-unit wrapper when present.
    final unitStart = html.lastIndexOf('qb-stat-unit', m.start);
    if (unitStart >= 0) {
      final open = html.lastIndexOf('<span', unitStart);
      if (open >= 0 && open < m.start) {
        final labelM = RegExp(
          r'<span[^>]*class="[^"]*qb-stat-label[^"]*"[^>]*>([\s\S]*?)</span>',
          caseSensitive: false,
        ).firstMatch(html.substring(open, m.start));
        if (labelM != null) {
          final t = plainText(labelM.group(1)).replaceAll(RegExp(r':\s*$'), '');
          if (t.isNotEmpty) label = t;
        }
      }
    }
    out.add(
      _StatUnitData(
        key: key,
        label: label,
        op: attr(tag, 'data-op'),
        amount: attr(tag, 'data-a'),
        item: attr(tag, 'data-item'),
      ),
    );
  }
  return out;
}

/// Dropdown / step title: keeps color, paints `**кнопки**` as chips.
class QuestTitleRich extends StatelessWidget {
  const QuestTitleRich({
    super.key,
    required this.text,
    required this.style,
  });

  final String text;
  final TextStyle style;

  @override
  Widget build(BuildContext context) {
    final plain = plainText(text);
    if (!plain.contains('**')) {
      return Text(plain.isEmpty ? '…' : plain, style: style);
    }
    return Text.rich(
      TextSpan(
        style: style,
        children: _plainWithButtons(plain, style: style),
      ),
    );
  }
}

Widget? _tryDialog(String html) {
  final plain = plainText(html);
  final head = RegExp(r'^діалог\s*:', caseSensitive: false).firstMatch(plain);
  if (head == null) return null;
  final body = plain.substring(head.end).trim();
  return Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      const Text(
        'Діалог:',
        style: TextStyle(
          color: Color(0xFF3DCF5A),
          fontWeight: FontWeight.w700,
          fontSize: 13,
        ),
      ),
      if (body.isNotEmpty)
        Text(
          body,
          style: const TextStyle(
            color: Color(0xFFFFFFFF),
            fontSize: 13,
            height: 1.35,
            fontWeight: FontWeight.w400,
          ),
        ),
    ],
  );
}

const _qbDays = <(String, String)>[
  ('mon', 'понеділок'),
  ('tue', 'вівторок'),
  ('wed', 'середа'),
  ('thu', 'четвер'),
  ('fri', "п'ятниця"),
  ('sat', 'субота'),
  ('sun', 'неділя'),
];

List<InlineSpan> _parseSpans(String html) {
  final out = <InlineSpan>[];
  var cursor = 0;
  while (cursor < html.length) {
    final hit = _nextControl(html, cursor);
    if (hit == null) {
      out.addAll(_coloredChunks(html.substring(cursor)));
      break;
    }
    if (hit.start > cursor) {
      out.addAll(_coloredChunks(html.substring(cursor, hit.start)));
    }
    out.add(
      WidgetSpan(
        alignment: PlaceholderAlignment.middle,
        child: hit.child,
      ),
    );
    cursor = hit.end;
  }
  if (out.isEmpty) {
    final plain = plainText(html);
    if (plain.isNotEmpty) out.addAll(_plainWithButtons(plain));
  }
  return out;
}

({int start, int end, Widget child})? _nextControl(String html, int from) {
  final slice = html.substring(from);
  final candidates = <({int start, int end, Widget child})>[];

  void addWhen() {
    final idx = slice.indexOf('qb-when-row');
    if (idx < 0) return;
    final abs = from + slice.lastIndexOf('<', idx);
    if (abs < from) return;
    final expanded = _expandSpanTree(html, abs, 'qb-when-row');
    if (expanded == null) return;
    candidates.add((
      start: expanded.start,
      end: expanded.end,
      child: _WhenDaysView(
        selected: _selectedDays(expanded.chunk),
        period: _periodValue(expanded.chunk),
      ),
    ));
  }

  void addDays() {
    final days = RegExp(
      r'<span[^>]*class="[^"]*qb-days[^"]*"[^>]*>\s*</span>|'
      r'<span[^>]*class="[^"]*qb-days[^"]*"[^>]*/>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (days == null) return;
    final absStart = from + days.start;
    final period = RegExp(
      r'\s*<span[^>]*class="[^"]*qb-period[^"]*"[^>]*>\s*</span>|'
      r'\s*<span[^>]*class="[^"]*qb-period[^"]*"[^>]*/>',
      caseSensitive: false,
    ).matchAsPrefix(html.substring(from + days.end));
    final end = period == null ? from + days.end : from + days.end + period.end;
    final chunk = html.substring(absStart, end);
    candidates.add((
      start: absStart,
      end: end,
      child: _WhenDaysView(
        selected: _selectedDays(chunk),
        period: _periodValue(chunk),
      ),
    ));
  }

  void addClock() {
    final clock = RegExp(
      r'<span[^>]*class="[^"]*qb-clock-range[^"]*"[^>]*>\s*</span>|'
      r'<span[^>]*class="[^"]*qb-clock-range[^"]*"[^>]*/>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (clock == null) return;
    final tag = clock.group(0)!;
    candidates.add((
      start: from + clock.start,
      end: from + clock.end,
      child: _ClockRangeView(
        fromH: attr(tag, 'data-from-h'),
        fromM: attr(tag, 'data-from-m'),
        toH: attr(tag, 'data-to-h'),
        toM: attr(tag, 'data-to-m'),
      ),
    ));
  }

  void addTime() {
    final time = RegExp(
      r'<span[^>]*class="[^"]*qb-time-ctl[^"]*"[^>]*>\s*</span>|'
      r'<span[^>]*class="[^"]*qb-time-ctl[^"]*"[^>]*/>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (time == null) return;
    final tag = time.group(0)!;
    var end = from + time.end;
    var unit = 'хв';
    final unitM = RegExp(
      r'\s*<span[^>]*class="[^"]*qb-time-unit[^"]*"[^>]*>([\s\S]*?)</span>',
      caseSensitive: false,
    ).matchAsPrefix(html.substring(end));
    if (unitM != null) {
      end += unitM.end;
      final u = plainText(unitM.group(1));
      if (u.isNotEmpty) unit = u;
    }
    candidates.add((
      start: from + time.start,
      end: end,
      child: _TimeCtlView(
        value: attr(tag, 'data-value'),
        unit: unit,
      ),
    ));
  }

  void addStat() {
    final stat = RegExp(
      r'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*>\s*</span>|'
      r'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*/>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (stat == null) return;
    final tag = stat.group(0)!;
    candidates.add((
      start: from + stat.start,
      end: from + stat.end,
      child: _StatCtlView(
        op: attr(tag, 'data-op'),
        amount: attr(tag, 'data-a'),
        item: attr(tag, 'data-item'),
        statKey: attr(tag, 'data-stat'),
      ),
    ));
  }

  void addStatAdd() {
    final add = RegExp(
      r'<span[^>]*class="[^"]*qb-stat-add[^"]*"[^>]*>\s*</span>|'
      r'<span[^>]*class="[^"]*qb-stat-add[^"]*"[^>]*/>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (add == null) return;
    candidates.add((
      start: from + add.start,
      end: from + add.end,
      child: const _StatAddChip(),
    ));
  }

  void addPlace() {
    final place = RegExp(
      r'<span[^>]*class="[^"]*qb-place[^"]*"[^>]*>([\s\S]*?)</span>',
      caseSensitive: false,
    ).firstMatch(slice);
    if (place == null) return;
    final label = plainText(place.group(1));
    final tag = place.group(0)!;
    final id = attr(tag, 'data-place-id');
    candidates.add((
      start: from + place.start,
      end: from + place.end,
      child: _PlaceChip(label: label.isEmpty ? id : label),
    ));
  }

  addWhen();
  addDays();
  addClock();
  addTime();
  addStat();
  addStatAdd();
  addPlace();

  if (candidates.isEmpty) return null;
  candidates.sort((a, b) => a.start.compareTo(b.start));
  return candidates.first;
}

({int start, int end, String chunk})? _expandSpanTree(
  String html,
  int start,
  String classToken,
) {
  final open = RegExp(
    '<span[^>]*class="[^"]*$classToken[^"]*"[^>]*>',
    caseSensitive: false,
  ).matchAsPrefix(html.substring(start));
  if (open == null) return null;
  var i = start + open.end;
  var depth = 1;
  while (i < html.length && depth > 0) {
    final nextOpen = html.indexOf('<span', i);
    final nextClose = html.indexOf('</span>', i);
    if (nextClose < 0) break;
    if (nextOpen >= 0 && nextOpen < nextClose) {
      depth++;
      i = nextOpen + 5;
    } else {
      depth--;
      i = nextClose + 7;
    }
  }
  return (start: start, end: i, chunk: html.substring(start, i));
}

Set<String> _selectedDays(String html) {
  final tag = firstTagOpen(html, 'qb-days');
  if (tag == null) return {};
  return {
    for (final d in attr(tag, 'data-selected').split(','))
      if (d.trim().isNotEmpty) d.trim().toLowerCase(),
  };
}

String _periodValue(String html) {
  final tag = firstTagOpen(html, 'qb-period');
  if (tag == null) return '';
  return attr(tag, 'data-value').trim().toLowerCase();
}

String _periodLabel(String value) {
  switch (value) {
    case 'weekdays':
      return 'будні';
    case 'weekends':
      return 'вихідні';
    case 'all_week':
    case 'allweek':
    case 'week':
      return 'весь тиждень';
    default:
      return 'будні / вихідні';
  }
}

Set<String> _periodDayIds(String value) {
  switch (value) {
    case 'weekdays':
      return {'mon', 'tue', 'wed', 'thu', 'fri'};
    case 'weekends':
      return {'sat', 'sun'};
    case 'all_week':
    case 'allweek':
    case 'week':
      return {for (final d in _qbDays) d.$1};
    default:
      return {};
  }
}

String _pad2(String raw) {
  final digits = raw.replaceAll(RegExp(r'\D'), '');
  if (digits.isEmpty) return '00';
  if (digits == '24' || int.tryParse(digits) == 24) return '24';
  final padded = digits.padLeft(2, '0');
  return padded.substring(padded.length - 2);
}

String _ensureColonSpaces(String s) {
  // «Кнопки:текст» / «Енергія:» → always a space after colon.
  return s.replaceAllMapped(RegExp(r':(?!\s)'), (_) => ': ');
}

List<InlineSpan> _coloredChunks(String html) {
  final out = <InlineSpan>[];
  final re = RegExp(
    r'<span[^>]*style="[^"]*color:\s*([^;"]+)[^"]*"[^>]*>(.*?)</span>',
    caseSensitive: false,
    dotAll: true,
  );
  var cursor = 0;
  for (final m in re.allMatches(html)) {
    if (m.start > cursor) {
      out.addAll(_htmlPlainButtons(html.substring(cursor, m.start)));
    }
    final color = _parseCssColor(m.group(1) ?? '');
    final innerHtml = m.group(2) ?? '';
    // Nested bold etc. — flatten, then buttons.
    final inner = plainText(innerHtml);
    if (inner.isNotEmpty) {
      out.addAll(
        _plainWithButtons(
          inner,
          style: TextStyle(
            color: color ?? QbColors.text,
            fontWeight: FontWeight.w600,
          ),
        ),
      );
    }
    cursor = m.end;
  }
  if (cursor < html.length) {
    out.addAll(_htmlPlainButtons(html.substring(cursor)));
  }
  return out;
}

List<InlineSpan> _htmlPlainButtons(String html) {
  // Preserve soft breaks from block tags; keep spaces (no trim).
  var s = html;
  s = s.replaceAll(RegExp(r'<br\s*/?>', caseSensitive: false), '\n');
  s = s.replaceAllMapped(
    RegExp(
      r'</(?:p|div)>\s*<(?:p|div)\b[^>]*>',
      caseSensitive: false,
    ),
    (_) => '\n',
  );
  s = s.replaceAll(RegExp(r'<[^>]+>'), '');
  s = s
      .replaceAll('&nbsp;', ' ')
      .replaceAll('&amp;', '&')
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('\u00a0', ' ');
  if (s.isEmpty) return const [];
  return _plainWithButtons(s);
}

List<InlineSpan> _plainWithButtons(String plain, {TextStyle? style}) {
  final out = <InlineSpan>[];
  final text = _ensureColonSpaces(plain);
  final re = RegExp(r'\*\*([^*\n]+?)\*\*');
  var cursor = 0;
  for (final m in re.allMatches(text)) {
    if (m.start > cursor) {
      final chunk = text.substring(cursor, m.start);
      if (chunk.isNotEmpty) {
        out.add(TextSpan(text: chunk, style: style ?? _styleForPlain(chunk)));
      }
    }
    final label = m.group(1)!.trim();
    if (label.isNotEmpty) {
      // Space before + after each button.
      out.add(const TextSpan(text: ' '));
      out.add(
        WidgetSpan(
          alignment: PlaceholderAlignment.middle,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 2),
            child: _QuestButtonChip(label: label),
          ),
        ),
      );
      out.add(const TextSpan(text: ' '));
    }
    cursor = m.end;
  }
  if (cursor < text.length) {
    final chunk = text.substring(cursor);
    if (chunk.isNotEmpty) {
      out.add(TextSpan(text: chunk, style: style ?? _styleForPlain(chunk)));
    }
  }
  return out;
}

TextStyle? _styleForPlain(String plain) {
  final low = plain.toLowerCase().trimLeft();
  if (low.startsWith('кнопки')) {
    return const TextStyle(color: Color(0xFF529CCA), fontWeight: FontWeight.w600);
  }
  if (low.startsWith('передумова') ||
      low.startsWith('параметри') ||
      low.startsWith('сейв')) {
    return const TextStyle(color: Color(0xFFCF5150), fontWeight: FontWeight.w600);
  }
  if (low.startsWith('owner') ||
      low.startsWith('id') ||
      low.startsWith('місце')) {
    return const TextStyle(color: Color(0xFFFFDC49), fontWeight: FontWeight.w600);
  }
  if (low.startsWith('коли, день') || low.startsWith('коли день')) {
    return const TextStyle(color: Color(0xFF3DCF5A), fontWeight: FontWeight.w600);
  }
  if (low.startsWith('коли, час') ||
      low.startsWith('коли час') ||
      low.startsWith('час:')) {
    return const TextStyle(color: Color(0xFFFFA344), fontWeight: FontWeight.w600);
  }
  if (low.startsWith('стати')) {
    return const TextStyle(color: Color(0xFFFFFFFF), fontWeight: FontWeight.w700);
  }
  if (RegExp(r'^[А-ЯA-Z].*:').hasMatch(plain.trim())) {
    return const TextStyle(fontWeight: FontWeight.w700);
  }
  return null;
}

Color? _parseCssColor(String raw) {
  final s = raw.trim();
  if (s.startsWith('#')) return _parseHex(s);
  final m = RegExp(
    r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)',
    caseSensitive: false,
  ).firstMatch(s);
  if (m != null) {
    return Color.fromARGB(
      255,
      int.parse(m.group(1)!),
      int.parse(m.group(2)!),
      int.parse(m.group(3)!),
    );
  }
  return null;
}

Color? _parseHex(String hex) {
  var h = hex.replaceFirst('#', '');
  if (h.length == 3) {
    h = '${h[0]}${h[0]}${h[1]}${h[1]}${h[2]}${h[2]}';
  }
  if (h.length == 6) h = 'FF$h';
  if (h.length != 8) return null;
  return Color(int.parse(h, radix: 16));
}

class _QuestButtonChip extends StatelessWidget {
  const _QuestButtonChip({required this.label});
  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: const Color(0xFF3A3B42),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: const Color(0xFF5C5D66)),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          child: Text(
            label,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: QbColors.text,
            ),
          ),
        ),
      ),
    );
  }
}

class _PlaceChip extends StatelessWidget {
  const _PlaceChip({required this.label});
  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: QbColors.hover,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: const Color(0xFF5C5D66)),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
          child: Text(
            label.isEmpty ? '…' : label,
            style: const TextStyle(fontSize: 12, color: Color(0xFFE255A1)),
          ),
        ),
      ),
    );
  }
}

class _WhenDaysView extends StatelessWidget {
  const _WhenDaysView({required this.selected, required this.period});
  final Set<String> selected;
  final String period;

  @override
  Widget build(BuildContext context) {
    final lit = _periodDayIds(period);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final d in _qbDays) ...[
            _QbChip(
              label: d.$2,
              on: selected.contains(d.$1) || lit.contains(d.$1),
            ),
            const SizedBox(width: 4),
          ],
          _QbChip(label: _periodLabel(period), on: period.isNotEmpty),
        ],
      ),
    );
  }
}

class _ClockRangeView extends StatelessWidget {
  const _ClockRangeView({
    required this.fromH,
    required this.fromM,
    required this.toH,
    required this.toM,
  });

  final String fromH;
  final String fromM;
  final String toH;
  final String toM;

  @override
  Widget build(BuildContext context) {
    const style = TextStyle(
      fontSize: 13,
      fontWeight: FontWeight.w600,
      color: QbColors.text,
    );
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Text('з', style: style),
          const SizedBox(width: 4),
          _QbChip(label: _pad2(fromH), on: true, minWidth: 44),
          const SizedBox(width: 4),
          const Text(':', style: style),
          const SizedBox(width: 4),
          _QbChip(label: _pad2(fromM), on: true, minWidth: 44),
          const SizedBox(width: 4),
          const Text('до', style: style),
          const SizedBox(width: 4),
          _QbChip(label: _pad2(toH), on: true, minWidth: 44),
          const SizedBox(width: 4),
          const Text(':', style: style),
          const SizedBox(width: 4),
          _QbChip(label: _pad2(toM), on: true, minWidth: 44),
        ],
      ),
    );
  }
}

class _TimeCtlView extends StatelessWidget {
  const _TimeCtlView({required this.value, required this.unit});
  final String value;
  final String unit;

  @override
  Widget build(BuildContext context) {
    final v = value.trim().isEmpty ? '…' : value.trim();
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        _QbChip(label: v, on: true, minWidth: 40),
        const SizedBox(width: 6),
        Text(
          unit,
          style: const TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w600,
            color: QbColors.textMuted,
          ),
        ),
      ],
    );
  }
}

class _StatCtlView extends StatelessWidget {
  const _StatCtlView({
    required this.op,
    required this.amount,
    required this.item,
    required this.statKey,
  });

  final String op;
  final String amount;
  final String item;
  final String statKey;

  @override
  Widget build(BuildContext context) {
    if (statKey.toLowerCase() == 'item') {
      return _QbChip(
        label: item.trim().isEmpty ? '…' : item.trim(),
        on: false,
      );
    }
    final sign = (op == '-') ? '−' : '+';
    final n = amount.trim().isEmpty ? '0' : amount.trim();
    return _QbChip(label: '$sign$n', on: true, minWidth: 44);
  }
}

class _StatAddChip extends StatelessWidget {
  const _StatAddChip();

  @override
  Widget build(BuildContext context) {
    return const Padding(
      padding: EdgeInsets.symmetric(horizontal: 2),
      child: _QbChip(label: '+', on: false, minWidth: 28),
    );
  }
}

class _QbChip extends StatelessWidget {
  const _QbChip({
    required this.label,
    required this.on,
    this.minWidth,
  });

  final String label;
  final bool on;
  final double? minWidth;

  @override
  Widget build(BuildContext context) {
    return ConstrainedBox(
      constraints: BoxConstraints(minWidth: minWidth ?? 0),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: on ? const Color(0xFF3A5A40) : const Color(0xFF2A2B31),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: on ? const Color(0xFF5A9A62) : const Color(0xFF555555),
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
          child: Text(
            label,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: on ? const Color(0xFFDFF5E2) : QbColors.text,
            ),
          ),
        ),
      ),
    );
  }
}
