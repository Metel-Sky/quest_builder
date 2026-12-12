import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../npc/locations.dart';
import '../../npc/schedule_presence.dart';
import '../../theme/qb_colors.dart';
import 'location_picker.dart';

class ScheduleTableView extends StatefulWidget {
  const ScheduleTableView({
    super.key,
    required this.title,
    required this.rows,
    required this.catalog,
    required this.onChanged,
    required this.onAddRow,
    required this.onDeleteRow,
  });

  final String title;
  final List<MutableScheduleRow> rows;
  final LocationCatalog catalog;
  final VoidCallback onChanged;
  final VoidCallback onAddRow;
  final ValueChanged<int> onDeleteRow;

  static const _pink = Color(0xFFE255A1);

  @override
  State<ScheduleTableView> createState() => _ScheduleTableViewState();
}

class _ScheduleTableViewState extends State<ScheduleTableView> {
  static const _minCol = 80.0;
  static const _max = 640.0;

  /// Pixel widths — drag header borders to resize.
  final List<double> _widths = [120, 96, 280, 150, 170];

  Future<void> _rowMenu(
    BuildContext context,
    Offset globalPosition,
    int? index,
  ) async {
    final overlay = Overlay.of(context).context.findRenderObject() as RenderBox?;
    if (overlay == null) return;
    final pos = RelativeRect.fromRect(
      globalPosition & const Size(1, 1),
      Offset.zero & overlay.size,
    );
    final action = await showMenu<String>(
      context: context,
      position: pos,
      color: QbColors.panel,
      items: [
        const PopupMenuItem(value: 'add', child: Text('Додати рядок')),
        if (index != null)
          const PopupMenuItem(
            value: 'delete',
            child: Text('Видалити рядок'),
          ),
      ],
    );
    if (action == 'add') widget.onAddRow();
    if (action == 'delete' && index != null) widget.onDeleteRow(index);
  }

  void _resize(int index, double dx) {
    setState(() {
      _widths[index] = (_widths[index] + dx).clamp(_minCol, _max);
    });
  }

  @override
  Widget build(BuildContext context) {
    final tableW = _widths.fold<double>(0, (a, b) => a + b);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          'Розклад ${widget.title}',
          style: const TextStyle(
            color: Color(0xFF7DDEA0),
            fontWeight: FontWeight.w700,
            fontSize: 14,
          ),
        ),
        const SizedBox(height: 8),
        GestureDetector(
          onSecondaryTapUp: (d) => _rowMenu(context, d.globalPosition, null),
          child: LayoutBuilder(
            builder: (context, constraints) {
              final minW = constraints.maxWidth.isFinite
                  ? constraints.maxWidth
                  : tableW;
              return SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: minW),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(5),
                    child: Table(
                      border: TableBorder.all(
                        color: QbColors.panelBorder,
                        width: 1,
                        borderRadius: BorderRadius.circular(5),
                      ),
                      defaultVerticalAlignment:
                          TableCellVerticalAlignment.middle,
                      columnWidths: {
                        for (var i = 0; i < _widths.length; i++)
                          i: FixedColumnWidth(_widths[i]),
                      },
                      children: [
                        TableRow(
                          decoration: const BoxDecoration(color: Colors.black),
                          children: [
                            _head(0, 'Час'),
                            _head(1, 'Дні'),
                            _head(2, 'Локація'),
                            _head(3, 'Дія'),
                            _head(4, 'Хто ще є в локації'),
                          ],
                        ),
                        if (widget.rows.isEmpty)
                          TableRow(
                            decoration: const BoxDecoration(
                              color: Color(0xFF2A2B31),
                            ),
                            children: [
                              for (var i = 0; i < 5; i++)
                                Padding(
                                  padding: const EdgeInsets.all(12),
                                  child: Text(
                                    i == 0
                                        ? 'Немає рядків — ПКМ → Додати рядок'
                                        : '',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: QbColors.textMuted,
                                    ),
                                  ),
                                ),
                            ],
                          ),
                        for (var i = 0; i < widget.rows.length; i++)
                          _row(context, i, widget.rows[i]),
                      ],
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }

  Widget _head(int index, String text) {
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(8, 8, 10, 8),
          child: Text(
            text,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w700,
              color: QbColors.text,
            ),
          ),
        ),
        Positioned(
          right: 0,
          top: 0,
          bottom: 0,
          width: 8,
          child: MouseRegion(
            cursor: SystemMouseCursors.resizeColumn,
            child: GestureDetector(
              behavior: HitTestBehavior.translucent,
              onHorizontalDragUpdate: (d) => _resize(index, d.delta.dx),
              child: const Center(
                child: SizedBox(
                  width: 2,
                  height: 18,
                  child: ColoredBox(color: Color(0x66FFFFFF)),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }

  TableRow _row(BuildContext context, int index, MutableScheduleRow row) {
    Widget wrap(Widget child) {
      return _RowContextHost(
        onMenu: (pos) => _rowMenu(context, pos, index),
        child: Padding(
          padding: const EdgeInsets.all(6),
          child: child,
        ),
      );
    }

    return TableRow(
      decoration: const BoxDecoration(
        color: Color(0xFF2A2B31),
      ),
      children: [
        wrap(
          _cell(
            row.time,
            hint: '23:00–06:59',
            onChanged: (v) {
              row.time = v;
              widget.onChanged();
            },
          ),
        ),
        wrap(
          _cell(
            row.days,
            hint: 'Пн–Пт',
            onChanged: (v) {
              row.days = v;
              widget.onChanged();
            },
          ),
        ),
        wrap(
          _LocationCell(
            row: row,
            catalog: widget.catalog,
            pink: ScheduleTableView._pink,
            onChanged: widget.onChanged,
          ),
        ),
        wrap(
          _cell(
            row.action,
            hint: 'необовʼязково',
            onChanged: (v) {
              row.action = v;
              widget.onChanged();
            },
          ),
        ),
        wrap(
          Text(
            row.whoElse.isEmpty ? '—' : row.whoElse,
            style: TextStyle(
              fontSize: 12,
              color: row.whoElse.isEmpty ? QbColors.textMuted : QbColors.text,
            ),
          ),
        ),
      ],
    );
  }

  Widget _cell(
    String value, {
    required ValueChanged<String> onChanged,
    String? hint,
  }) {
    return _ScheduleField(value: value, hint: hint, onChanged: onChanged);
  }
}

/// Right-click / long-press host for a table cell.
class _RowContextHost extends StatelessWidget {
  const _RowContextHost({required this.child, required this.onMenu});

  final Widget child;
  final ValueChanged<Offset> onMenu;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onSecondaryTapUp: (d) => onMenu(d.globalPosition),
      onLongPressStart: (d) => onMenu(d.globalPosition),
      child: child,
    );
  }
}

class _LocationCell extends StatelessWidget {
  const _LocationCell({
    required this.row,
    required this.catalog,
    required this.pink,
    required this.onChanged,
  });

  final MutableScheduleRow row;
  final LocationCatalog catalog;
  final Color pink;
  final VoidCallback onChanged;

  Future<void> _pick(BuildContext context) async {
    final picked = await showLocationPicker(
      context: context,
      catalog: catalog,
      selectedId: row.locationId,
      selectedLabel: row.locationLabel,
    );
    if (picked == null) return;
    row.locationId = picked.id;
    row.locationLabel =
        picked.trail.isEmpty ? picked.id : picked.trail.replaceAll(' › ', ' / ');
    onChanged();
  }

  @override
  Widget build(BuildContext context) {
    final label = row.locationLabel.isNotEmpty
        ? row.locationLabel
        : (row.locationId.isEmpty ? '' : row.locationId);
    // Path wraps under the control (soft wrap), never ellipsized mid-word like v1.
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: InkWell(
                onTap: () => _pick(context),
                borderRadius: BorderRadius.circular(6),
                child: Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                  decoration: BoxDecoration(
                    color: QbColors.hover,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: QbColors.panelBorder),
                  ),
                  child: Text(
                    label.isEmpty ? 'обрати локацію…' : label,
                    softWrap: true,
                    style: TextStyle(
                      fontSize: 12,
                      height: 1.25,
                      color: label.isEmpty ? QbColors.textMuted : pink,
                    ),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 4),
            Tooltip(
              message: 'Ієрархія локацій',
              child: InkWell(
                onTap: () => _pick(context),
                borderRadius: BorderRadius.circular(6),
                child: Container(
                  width: 28,
                  height: 28,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: QbColors.hover,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: pink.withValues(alpha: 0.5)),
                  ),
                  child: Icon(Icons.add, size: 16, color: pink),
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class _ScheduleField extends StatefulWidget {
  const _ScheduleField({
    required this.value,
    required this.onChanged,
    this.hint,
  });

  final String value;
  final ValueChanged<String> onChanged;
  final String? hint;

  @override
  State<_ScheduleField> createState() => _ScheduleFieldState();
}

class _ScheduleFieldState extends State<_ScheduleField> {
  late final TextEditingController _c =
      TextEditingController(text: widget.value);
  late final FocusNode _focus = FocusNode();

  @override
  void didUpdateWidget(covariant _ScheduleField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_focus.hasFocus && _c.text != widget.value) {
      _c.text = widget.value;
    }
  }

  @override
  void dispose() {
    _c.dispose();
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: _c,
      focusNode: _focus,
      style: const TextStyle(fontSize: 12, color: QbColors.text),
      decoration: InputDecoration(
        isDense: true,
        hintText: widget.hint,
        hintStyle: const TextStyle(fontSize: 11, color: QbColors.textMuted),
        filled: true,
        fillColor: QbColors.hover,
        contentPadding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(6),
          borderSide: const BorderSide(color: QbColors.panelBorder),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(6),
          borderSide: const BorderSide(color: QbColors.panelBorder),
        ),
      ),
      inputFormatters: [
        FilteringTextInputFormatter.singleLineFormatter,
      ],
      onChanged: widget.onChanged,
    );
  }
}
