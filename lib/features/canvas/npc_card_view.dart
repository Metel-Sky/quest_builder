import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../npc/locations.dart';
import '../../npc/npc_card.dart';
import '../../theme/qb_colors.dart';
import 'location_picker.dart';

class NpcCardView extends StatefulWidget {
  const NpcCardView({
    super.key,
    required this.card,
    required this.npcDir,
    required this.catalog,
    required this.onChanged,
  });

  final NpcCardData card;
  final Directory npcDir;
  final LocationCatalog catalog;
  final ValueChanged<NpcCardData> onChanged;

  @override
  State<NpcCardView> createState() => _NpcCardViewState();
}

class _NpcCardViewState extends State<NpcCardView> {
  late bool _itemsOpen = widget.card.items.any((e) => e.trim().isNotEmpty);

  NpcCardData get card => widget.card;

  @override
  void didUpdateWidget(covariant NpcCardView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_itemsOpen && widget.card.items.any((e) => e.trim().isNotEmpty)) {
      _itemsOpen = true;
    }
  }

  void _emit() => widget.onChanged(card);

  Color _c(ColorInt c) => Color(c.value);

  static const _infoMinW = 400.0;
  static const _photoSlot = 150.0;
  static const _photoGap = 10.0;
  static const _colsGapIdeal = 150.0;
  static const _colsGapTight = 16.0;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        LayoutBuilder(
          builder: (context, constraints) {
            final w = constraints.maxWidth;
            final sideBySidePhotos = _photoSlot * 2 + _photoGap;
            final canFitIdeal =
                w >= _infoMinW + _colsGapIdeal + sideBySidePhotos;
            final canFitRow = w >= _infoMinW + _colsGapTight + 100;

            Widget media({required bool vertical, required double slotW}) {
              return _MediaColumn(
                npcDir: widget.npcDir,
                avatarCaption: card.avatarCaption,
                avatarPath: card.avatarPath,
                spriteCaption: card.spriteCaption,
                spritePath: card.spritePath,
                vertical: vertical,
                slotWidth: slotW,
                onAvatarCaption: (v) {
                  card.avatarCaption = v;
                  _emit();
                },
                onSpriteCaption: (v) {
                  card.spriteCaption = v;
                  _emit();
                },
              );
            }

            // Too narrow for side-by-side columns → stack media above info.
            if (!canFitRow) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  media(
                    vertical: true,
                    slotW: w.clamp(96.0, _photoSlot),
                  ),
                  const SizedBox(height: 12),
                  ConstrainedBox(
                    constraints: const BoxConstraints(minWidth: _infoMinW),
                    child: _infoColumn(),
                  ),
                ],
              );
            }

            final gap = canFitIdeal ? _colsGapIdeal : _colsGapTight;
            final mediaBudget = w - _infoMinW - gap;
            final photosSideBySide = mediaBudget >= sideBySidePhotos;
            final slotW = photosSideBySide
                ? _photoSlot
                : mediaBudget.clamp(96.0, _photoSlot);

            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                media(vertical: !photosSideBySide, slotW: slotW),
                SizedBox(width: gap),
                Expanded(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(minWidth: _infoMinW),
                    child: _infoColumn(),
                  ),
                ),
              ],
            );
          },
        ),
        const SizedBox(height: 14),
        _LabeledBlock(
          label: 'Біографія:',
          labelColor: _c(NpcFg.green),
          value: card.bio,
          minLines: 3,
          onChanged: (v) {
            card.bio = v;
            _emit();
          },
        ),
        const SizedBox(height: 10),
        _LabeledBlock(
          label: 'Стандартний діалог:',
          labelColor: _c(NpcFg.green),
          value: card.dialog,
          minLines: 3,
          onChanged: (v) {
            card.dialog = v;
            _emit();
          },
        ),
      ],
    );
  }

  Widget _infoColumn() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          'Інфо про NPC',
          style: TextStyle(
            color: _c(NpcFg.yellow),
            fontWeight: FontWeight.w700,
            fontSize: 15,
          ),
        ),
        const SizedBox(height: 8),
        _NameRow(
          name: card.displayName,
          id: card.npcId,
          nameColor: _c(NpcFg.orange),
          onName: (v) {
            card.displayName = v;
            _emit();
          },
          onId: (v) {
            card.npcId = v;
            _emit();
          },
        ),
        const SizedBox(height: 6),
        _StatRow(
          stat: card.lust,
          color: _c(NpcFg.pink),
          onStart: (v) {
            card.lust = NpcStatLine(
              label: card.lust.label,
              range: card.lust.range,
              start: v,
              note: card.lust.note,
            );
            _emit();
          },
        ),
        _StatRow(
          stat: card.relationship,
          color: _c(NpcFg.pink),
          onStart: (v) {
            card.relationship = NpcStatLine(
              label: card.relationship.label,
              range: card.relationship.range,
              start: v,
              note: card.relationship.note,
            );
            _emit();
          },
        ),
        _StatRow(
          stat: card.behavior,
          color: _c(NpcFg.pink),
          onStart: (v) {
            card.behavior = NpcStatLine(
              label: card.behavior.label,
              range: card.behavior.range,
              start: v,
              note: card.behavior.note,
            );
            _emit();
          },
        ),
        _StatRow(
          stat: card.arousal,
          color: _c(NpcFg.pink),
          onStart: (v) {
            card.arousal = NpcStatLine(
              label: card.arousal.label,
              range: card.arousal.range,
              start: v,
              note: card.arousal.note,
            );
            _emit();
          },
        ),
        const SizedBox(height: 8),
        _KV(
          label: 'Діяльність у грі:',
          labelColor: _c(NpcFg.purple),
          value: card.occupation,
          onChanged: (v) {
            card.occupation = v;
            _emit();
          },
        ),
        _KV(
          label: 'Вік:',
          labelColor: _c(NpcFg.blue),
          value: card.age,
          onChanged: (v) {
            card.age = v;
            _emit();
          },
        ),
        _KV(
          label: 'Стать:',
          labelColor: _c(NpcFg.pink),
          value: card.gender,
          onChanged: (v) {
            card.gender = v;
            _emit();
          },
        ),
        const SizedBox(height: 4),
        _AddressPicker(
          addressId: card.addressId,
          addressLabel: card.addressLabel,
          catalog: widget.catalog,
          onPicked: (opt) {
            card.addressId = opt.id;
            card.addressLabel = opt.trail.isEmpty
                ? opt.id
                : opt.trail.replaceAll(' › ', ' / ');
            _emit();
          },
        ),
        const SizedBox(height: 6),
        _ItemsDropdown(
          open: _itemsOpen,
          onToggle: () => setState(() => _itemsOpen = !_itemsOpen),
          items: card.items,
          green: _c(NpcFg.green),
          onChanged: (items) {
            card.items = items;
            _emit();
          },
        ),
        const SizedBox(height: 6),
        _KV(
          label: 'Статус у грі:',
          labelColor: _c(NpcFg.brown),
          value: card.inGameStatus,
          onChanged: (v) {
            card.inGameStatus = v;
            _emit();
          },
        ),
      ],
    );
  }
}

class _MediaColumn extends StatelessWidget {
  const _MediaColumn({
    required this.npcDir,
    required this.avatarCaption,
    required this.avatarPath,
    required this.spriteCaption,
    required this.spritePath,
    required this.onAvatarCaption,
    required this.onSpriteCaption,
    this.vertical = false,
    this.slotWidth = 150,
  });

  final Directory npcDir;
  final String avatarCaption;
  final String avatarPath;
  final String spriteCaption;
  final String spritePath;
  final ValueChanged<String> onAvatarCaption;
  final ValueChanged<String> onSpriteCaption;
  final bool vertical;
  final double slotWidth;

  static const _slotH = 180.0;

  @override
  Widget build(BuildContext context) {
    final h = (_slotH * (slotWidth / 150)).clamp(120.0, _slotH);
    final ava = SizedBox(
      width: slotWidth,
      child: _MediaSlot(
        caption: _cleanCaption(avatarCaption),
        path: avatarPath,
        npcDir: npcDir,
        emptyLabel: 'Аватар',
        height: h,
        onCaption: onAvatarCaption,
      ),
    );
    final sprite = SizedBox(
      width: slotWidth,
      child: _MediaSlot(
        caption: _cleanCaption(spriteCaption),
        path: spritePath,
        npcDir: npcDir,
        emptyLabel: 'Sprite PNG',
        height: h,
        onCaption: onSpriteCaption,
      ),
    );
    if (vertical) {
      return Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ava,
          const SizedBox(height: 10),
          sprite,
        ],
      );
    }
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ava,
        const SizedBox(width: 10),
        sprite,
      ],
    );
  }
}

/// Strip fold / chevron marks that sometimes leak from Windows QB captions.
String _cleanCaption(String raw) {
  var s = raw.trim();
  s = s.replaceFirst(RegExp(r'^[▸▾►▼›>»]+\s*'), '');
  return s;
}

class _MediaSlot extends StatelessWidget {
  const _MediaSlot({
    required this.caption,
    required this.path,
    required this.npcDir,
    required this.emptyLabel,
    required this.height,
    required this.onCaption,
  });

  final String caption;
  final String path;
  final Directory npcDir;
  final String emptyLabel;
  final double height;
  final ValueChanged<String> onCaption;

  @override
  Widget build(BuildContext context) {
    final abs = resolveNpcMediaPath(npcDir, path);
    final file = abs.isEmpty ? null : File(abs);
    final exists = file?.existsSync() == true;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          width: double.infinity,
          child: _InlineField(
            value: caption,
            style: const TextStyle(fontSize: 12, color: QbColors.textDim),
            onChanged: (v) => onCaption(_cleanCaption(v)),
          ),
        ),
        const SizedBox(height: 4),
        SizedBox(
          width: double.infinity,
          height: height,
          child: Container(
            decoration: BoxDecoration(
              color: QbColors.hover,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: QbColors.panelBorder),
            ),
            clipBehavior: Clip.antiAlias,
            child: exists
                ? Image.file(file!, fit: BoxFit.contain)
                : Center(
                    child: Text(
                      emptyLabel,
                      style: const TextStyle(
                        color: QbColors.textMuted,
                        fontSize: 12,
                      ),
                      textAlign: TextAlign.center,
                    ),
                  ),
          ),
        ),
      ],
    );
  }
}

class _NameRow extends StatelessWidget {
  const _NameRow({
    required this.name,
    required this.id,
    required this.nameColor,
    required this.onName,
    required this.onId,
  });

  final String name;
  final String id;
  final Color nameColor;
  final ValueChanged<String> onName;
  final ValueChanged<String> onId;

  static double _paintW(String text, TextStyle style) {
    final tp = TextPainter(
      text: TextSpan(text: text.isEmpty ? ' ' : text, style: style),
      maxLines: 1,
      textDirection: TextDirection.ltr,
    )..layout();
    return tp.width + 4;
  }

  @override
  Widget build(BuildContext context) {
    final dim = nameColor.withValues(alpha: 0.85);
    final nameStyle = TextStyle(color: nameColor, fontWeight: FontWeight.w600);
    final idStyle = TextStyle(color: dim);
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text("Ім'я: ", style: nameStyle),
        SizedBox(
          width: _paintW(name, nameStyle).clamp(24, 200),
          child: _InlineField(
            value: name,
            style: nameStyle,
            onChanged: onName,
          ),
        ),
        Text(' (id ', style: idStyle),
        SizedBox(
          width: _paintW(id, idStyle).clamp(20, 160),
          child: _InlineField(
            value: id,
            style: idStyle,
            onChanged: onId,
          ),
        ),
        Text(')', style: idStyle),
      ],
    );
  }
}

class _StatRow extends StatelessWidget {
  const _StatRow({
    required this.stat,
    required this.color,
    required this.onStart,
  });

  final NpcStatLine stat;
  final Color color;
  final ValueChanged<String> onStart;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(
                '${stat.label}: ',
                style: TextStyle(color: color, fontWeight: FontWeight.w600),
              ),
              Text(
                stat.range,
                style: const TextStyle(color: Color(0xFFFFFFFF)),
              ),
              const Text(
                ' · старт з ',
                style: TextStyle(color: Color(0xFFFFFFFF)),
              ),
              SizedBox(
                width: 56,
                child: _InlineField(
                  value: stat.start,
                  style: const TextStyle(
                    color: Color(0xFFFFFFFF),
                    fontWeight: FontWeight.w600,
                  ),
                  onChanged: onStart,
                  inputFormatters: [
                    FilteringTextInputFormatter.allow(RegExp(r'[+\-\d]')),
                  ],
                ),
              ),
            ],
          ),
          if (stat.note.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(left: 2, top: 2),
              child: Text(
                stat.note,
                style: const TextStyle(fontSize: 11, color: Color(0xFF9A9AA3)),
              ),
            ),
        ],
      ),
    );
  }
}

class _KV extends StatelessWidget {
  const _KV({
    required this.label,
    required this.labelColor,
    required this.value,
    required this.onChanged,
  });

  final String label;
  final Color labelColor;
  final String value;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$label ',
            style: TextStyle(color: labelColor, fontWeight: FontWeight.w600),
          ),
          Expanded(
            child: _InlineField(
              value: value,
              style: const TextStyle(color: QbColors.text),
              onChanged: onChanged,
            ),
          ),
        ],
      ),
    );
  }
}

class _AddressPicker extends StatelessWidget {
  const _AddressPicker({
    required this.addressId,
    required this.addressLabel,
    required this.catalog,
    required this.onPicked,
  });

  static final _yellow = Color(NpcFg.yellow.value);
  static final _red = Color(NpcFg.red.value);

  final String addressId;
  final String addressLabel;
  final LocationCatalog catalog;
  final ValueChanged<LocationOption> onPicked;

  Future<void> _pick(BuildContext context) async {
    final picked = await showLocationPicker(
      context: context,
      catalog: catalog,
      selectedId: addressId,
      selectedLabel: addressLabel,
    );
    if (picked != null) onPicked(picked);
  }

  @override
  Widget build(BuildContext context) {
    final label = addressLabel.isNotEmpty
        ? addressLabel
        : (addressId.isEmpty ? '' : addressId);
    final display = label.isEmpty ? 'обрати локацію…' : label;
    // No Flexible/Expanded — otherwise «+» jumps to the far right of the row.
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Text(
          'Адреса: ',
          style: TextStyle(
            color: _yellow,
            fontWeight: FontWeight.w600,
            fontSize: 13,
          ),
        ),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: InkWell(
            onTap: () => _pick(context),
            borderRadius: BorderRadius.circular(6),
            child: Container(
              padding: const EdgeInsets.fromLTRB(8, 6, 23, 6), // +15 right
              decoration: BoxDecoration(
                color: QbColors.hover,
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: QbColors.panelBorder),
              ),
              child: Text(
                display,
                softWrap: true,
                style: TextStyle(
                  fontSize: 12,
                  height: 1.25,
                  color: label.isEmpty ? QbColors.textMuted : _red,
                ),
              ),
            ),
          ),
        ),
        const SizedBox(width: 5),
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
                border: Border.all(color: _red.withValues(alpha: 0.5)),
              ),
              child: Icon(Icons.add, size: 16, color: _red),
            ),
          ),
        ),
      ],
    );
  }
}

class _ItemsDropdown extends StatelessWidget {
  const _ItemsDropdown({
    required this.open,
    required this.onToggle,
    required this.items,
    required this.green,
    required this.onChanged,
  });

  final bool open;
  final VoidCallback onToggle;
  final List<String> items;
  final Color green;
  final ValueChanged<List<String>> onChanged;

  @override
  Widget build(BuildContext context) {
    final owned = [
      for (final e in items)
        if (stripItemNumber(e).isNotEmpty) stripItemNumber(e),
    ];
    final numbered = formatNumberedItems(owned);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        InkWell(
          onTap: onToggle,
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                Icon(
                  Icons.arrow_drop_down,
                  size: 18,
                  color: open ? QbColors.textMuted : QbColors.textDim,
                ),
                const SizedBox(width: 2),
                Flexible(
                  child: Text.rich(
                    TextSpan(
                      children: [
                        TextSpan(
                          text: 'Наявні предмети',
                          style: TextStyle(
                            color: green,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        TextSpan(
                          text: ' (на старті гри)',
                          style: TextStyle(
                            color: green.withValues(alpha: 0.7),
                            fontSize: 11,
                          ),
                        ),
                        if (owned.isNotEmpty)
                          TextSpan(
                            text: '  ${numbered.replaceAll('\n', ' · ')}',
                            style: TextStyle(
                              color: green,
                              fontWeight: FontWeight.w700,
                              fontSize: 12,
                            ),
                          ),
                      ],
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ),
        if (open)
          Padding(
            padding: const EdgeInsets.only(left: 8, top: 4, bottom: 4),
            child: Align(
              alignment: Alignment.centerLeft,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 300),
                child: _NumberedItemsEditor(
                  green: green,
                  text: numbered.isEmpty ? '1. ' : numbered,
                  onChanged: onChanged,
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class _NumberedItemsEditor extends StatefulWidget {
  const _NumberedItemsEditor({
    required this.green,
    required this.text,
    required this.onChanged,
  });

  final Color green;
  final String text;
  final ValueChanged<List<String>> onChanged;

  @override
  State<_NumberedItemsEditor> createState() => _NumberedItemsEditorState();
}

class _NumberedItemsEditorState extends State<_NumberedItemsEditor> {
  late final TextEditingController _c =
      TextEditingController(text: widget.text);
  late final FocusNode _focus = FocusNode();
  late String _prev = widget.text;

  @override
  void didUpdateWidget(covariant _NumberedItemsEditor oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_focus.hasFocus && _c.text != widget.text) {
      _c.text = widget.text;
      _prev = widget.text;
    }
  }

  @override
  void dispose() {
    _c.dispose();
    _focus.dispose();
    super.dispose();
  }

  /// Keep `1. …` on every line; Enter creates the next number automatically.
  String _renumberKeepingSlots(String raw) {
    final lines = raw.split('\n');
    final out = <String>[];
    var n = 1;
    for (final line in lines) {
      final bare = stripItemNumber(line);
      out.add(bare.isEmpty ? '$n. ' : '$n. $bare');
      n++;
    }
    return out.isEmpty ? '1. ' : out.join('\n');
  }

  void _commit(String raw) {
    final addedLine = raw.split('\n').length > _prev.split('\n').length;
    _prev = raw;
    if (addedLine) {
      final formatted = _renumberKeepingSlots(raw);
      final oldOffset = _c.selection.baseOffset;
      final delta = formatted.length - raw.length;
      _c.value = TextEditingValue(
        text: formatted,
        selection: TextSelection.collapsed(
          offset: (oldOffset + delta).clamp(0, formatted.length),
        ),
      );
      _prev = formatted;
      widget.onChanged(parseNumberedItems(formatted));
      return;
    }
    widget.onChanged(parseNumberedItems(raw));
  }

  @override
  Widget build(BuildContext context) {
    final has = parseNumberedItems(_c.text).isNotEmpty;
    return TextField(
      controller: _c,
      focusNode: _focus,
      minLines: 3,
      maxLines: 8,
      style: TextStyle(
        color: has ? widget.green : QbColors.text,
        fontWeight: has ? FontWeight.w700 : FontWeight.w400,
        height: 1.4,
        fontSize: 13,
      ),
      decoration: InputDecoration(
        isDense: true,
        hintText: '1. назва предмету',
        hintStyle: const TextStyle(color: QbColors.textMuted, fontSize: 12),
        filled: true,
        fillColor: QbColors.hover,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(6),
          borderSide: const BorderSide(color: Color(0xFF5C5D66)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(6),
          borderSide: const BorderSide(color: Color(0xFF5C5D66)),
        ),
      ),
      onChanged: _commit,
      onEditingComplete: () {
        final formatted = formatNumberedItems(parseNumberedItems(_c.text));
        final text = formatted.isEmpty ? '1. ' : formatted;
        _c.text = text;
        _prev = text;
        widget.onChanged(parseNumberedItems(text));
      },
    );
  }
}

class _LabeledBlock extends StatelessWidget {
  const _LabeledBlock({
    required this.label,
    required this.labelColor,
    required this.value,
    required this.onChanged,
    this.minLines = 2,
  });

  final String label;
  final Color labelColor;
  final String value;
  final ValueChanged<String> onChanged;
  final int minLines;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          label,
          style: TextStyle(color: labelColor, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 4),
        TextFormField(
          initialValue: value,
          minLines: minLines,
          maxLines: minLines + 4,
          style: const TextStyle(color: QbColors.text, height: 1.35),
          decoration: InputDecoration(
            isDense: true,
            filled: true,
            fillColor: QbColors.hover,
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(6),
              borderSide: const BorderSide(color: QbColors.panelBorder),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(6),
              borderSide: const BorderSide(color: QbColors.panelBorder),
            ),
          ),
          onChanged: onChanged,
        ),
      ],
    );
  }
}

class _InlineField extends StatefulWidget {
  const _InlineField({
    required this.value,
    required this.onChanged,
    this.style,
    this.inputFormatters,
  });

  final String value;
  final ValueChanged<String> onChanged;
  final TextStyle? style;
  final List<TextInputFormatter>? inputFormatters;

  @override
  State<_InlineField> createState() => _InlineFieldState();
}

class _InlineFieldState extends State<_InlineField> {
  late final TextEditingController _c =
      TextEditingController(text: widget.value);
  late final FocusNode _focus = FocusNode();

  @override
  void didUpdateWidget(covariant _InlineField oldWidget) {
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
      style: widget.style,
      inputFormatters: widget.inputFormatters,
      decoration: const InputDecoration(
        isDense: true,
        border: InputBorder.none,
        contentPadding: EdgeInsets.symmetric(vertical: 2),
      ),
      onChanged: widget.onChanged,
    );
  }
}
