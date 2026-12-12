import 'package:flutter/material.dart';

import '../../npc/locations.dart';
import '../../theme/qb_colors.dart';

/// Tiered location popup like Windows QB: search + tree + Cancel/OK.
Future<LocationOption?> showLocationPicker({
  required BuildContext context,
  required LocationCatalog catalog,
  String? selectedId,
  String? selectedLabel,
}) {
  return showDialog<LocationOption>(
    context: context,
    barrierColor: Colors.black54,
    builder: (ctx) => _LocationPickerDialog(
      catalog: catalog,
      initialId: selectedId?.trim() ?? '',
      initialLabel: selectedLabel?.trim() ?? '',
    ),
  );
}

class _LocationPickerDialog extends StatefulWidget {
  const _LocationPickerDialog({
    required this.catalog,
    required this.initialId,
    required this.initialLabel,
  });

  final LocationCatalog catalog;
  final String initialId;
  final String initialLabel;

  @override
  State<_LocationPickerDialog> createState() => _LocationPickerDialogState();
}

class _LocationPickerDialogState extends State<_LocationPickerDialog> {
  late final TextEditingController _search =
      TextEditingController();
  late String _pendingId = widget.initialId;
  late String _pendingLabel = widget.initialLabel.isNotEmpty
      ? widget.initialLabel
      : (widget.catalog.optionFor(widget.initialId)?.trail ?? widget.initialId);
  late Set<String> _open = expandPathKeys(widget.catalog.roots, widget.initialId);

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  List<LocNode> get _visible {
    final filtered = filterLocationNodes(widget.catalog.roots, _search.text);
    if (_search.text.trim().isNotEmpty) {
      // Force-open all filtered branches while searching.
      return filtered;
    }
    return filtered;
  }

  bool _isOpen(LocNode node) {
    if (_search.text.trim().isNotEmpty) return true;
    return _open.contains(nodeKey(node));
  }

  void _toggle(LocNode node) {
    final key = nodeKey(node);
    setState(() {
      if (_open.contains(key)) {
        _open = {..._open}..remove(key);
      } else {
        _open = {..._open, key};
      }
    });
  }

  void _select(LocNode node) {
    if (!node.canPick) {
      if (node.hasChildren) _toggle(node);
      return;
    }
    setState(() {
      _pendingId = node.id;
      _pendingLabel = node.path.isNotEmpty ? node.path : node.label;
    });
  }

  @override
  Widget build(BuildContext context) {
    final nodes = _visible;
    return Dialog(
      backgroundColor: QbColors.panel,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(8),
        side: const BorderSide(color: QbColors.panelBorder),
      ),
      child: SizedBox(
        width: 360,
        height: 420,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
              child: TextField(
                controller: _search,
                autofocus: true,
                style: const TextStyle(fontSize: 13, color: QbColors.text),
                decoration: InputDecoration(
                  isDense: true,
                  hintText: 'Пошук локації…',
                  hintStyle: const TextStyle(color: QbColors.textMuted),
                  filled: true,
                  fillColor: QbColors.hover,
                  prefixIcon: const Icon(Icons.search, size: 18),
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 10,
                  ),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: const BorderSide(color: QbColors.panelBorder),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(6),
                    borderSide: const BorderSide(color: QbColors.panelBorder),
                  ),
                ),
                onChanged: (_) => setState(() {}),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
              child: Text(
                _pendingLabel.isEmpty
                    ? (_pendingId.isEmpty
                        ? 'Оберіть локацію в дереві'
                        : _pendingId)
                    : _pendingLabel,
                style: TextStyle(
                  fontSize: 12,
                  color: _pendingId.isEmpty
                      ? QbColors.textMuted
                      : const Color(0xFFE255A1),
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            const Divider(height: 1, color: QbColors.panelBorder),
            Expanded(
              child: widget.catalog.isEmpty
                  ? const Padding(
                      padding: EdgeInsets.all(16),
                      child: Text(
                        'Немає docs/locations.json у корені проєкту',
                        style: TextStyle(color: QbColors.textMuted),
                      ),
                    )
                  : nodes.isEmpty
                      ? const Padding(
                          padding: EdgeInsets.all(16),
                          child: Text(
                            'Нічого не знайдено',
                            style: TextStyle(color: QbColors.textMuted),
                          ),
                        )
                      : ListView(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          children: [
                            for (final n in nodes) ..._buildRows(n, 0),
                          ],
                        ),
            ),
            const Divider(height: 1, color: QbColors.panelBorder),
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 8, 8, 8),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: const Text('Скасувати'),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    onPressed: _pendingId.isEmpty
                        ? null
                        : () {
                            Navigator.of(context).pop(
                              LocationOption(
                                id: _pendingId,
                                label: _pendingLabel.split(' / ').last,
                                trail: _pendingLabel,
                              ),
                            );
                          },
                    child: const Text('OK'),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  List<Widget> _buildRows(LocNode node, int depth) {
    final open = node.hasChildren && _isOpen(node);
    final selected = node.canPick && node.id == _pendingId;
    final rows = <Widget>[
      InkWell(
        onTap: () => _select(node),
        child: Container(
          color: selected
              ? const Color(0xFFE255A1).withValues(alpha: 0.18)
              : null,
          padding: EdgeInsets.only(
            left: 8.0 + depth * 14.0,
            right: 8,
            top: 4,
            bottom: 4,
          ),
          child: Row(
            children: [
              SizedBox(
                width: 22,
                height: 22,
                child: node.hasChildren
                    ? IconButton(
                        padding: EdgeInsets.zero,
                        iconSize: 16,
                        onPressed: () => _toggle(node),
                        icon: Icon(
                          Icons.arrow_drop_down,
                          color: QbColors.textMuted,
                        ),
                      )
                    : const SizedBox.shrink(),
              ),
              Expanded(
                child: Text(
                  node.label,
                  style: TextStyle(
                    fontSize: 13,
                    color: node.canPick
                        ? (selected
                            ? const Color(0xFFE255A1)
                            : QbColors.text)
                        : QbColors.textDim,
                    fontWeight:
                        selected ? FontWeight.w700 : FontWeight.w500,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    ];
    if (open) {
      for (final child in node.children) {
        rows.addAll(_buildRows(child, depth + 1));
      }
    }
    return rows;
  }
}
