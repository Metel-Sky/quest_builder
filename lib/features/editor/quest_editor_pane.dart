import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/builder_session.dart';
import '../../domain/domain.dart';

class QuestEditorPane extends StatelessWidget {
  const QuestEditorPane({super.key, required this.session});

  final BuilderSession session;

  @override
  Widget build(BuildContext context) {
    final doc = session.document;
    if (doc == null) {
      return Center(
        child: Text(
          'Обери квест у дереві зліва',
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
        ),
      );
    }

    return Row(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SizedBox(
          width: 220,
          child: _StepRail(session: session, doc: doc),
        ),
        const VerticalDivider(width: 1),
        Expanded(
          child: session.pane == EditorPane.start
              ? _StartForm(session: session, doc: doc)
              : _StepForm(
                  session: session,
                  doc: doc,
                  index: session.selectedStepIndex ?? 0,
                ),
        ),
      ],
    );
  }
}

class _StepRail extends StatelessWidget {
  const _StepRail({required this.session, required this.doc});

  final BuilderSession session;
  final QuestDocument doc;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.symmetric(vertical: 8),
      children: [
        ListTile(
          dense: true,
          selected: session.pane == EditorPane.start,
          leading: const Icon(Icons.flag_outlined, size: 18),
          title: const Text('Старт'),
          onTap: session.selectStart,
        ),
        const Divider(height: 12),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
          child: Text(
            'Кроки (${doc.steps.length})',
            style: Theme.of(context).textTheme.labelMedium,
          ),
        ),
        for (var i = 0; i < doc.steps.length; i++)
          ListTile(
            dense: true,
            selected:
                session.pane == EditorPane.step && session.selectedStepIndex == i,
            leading: Text(
              doc.steps[i].index,
              style: const TextStyle(fontFeatures: [FontFeature.tabularFigures()]),
            ),
            title: Text(
              doc.steps[i].tapLabel.isEmpty
                  ? doc.steps[i].key
                  : doc.steps[i].tapLabel,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            trailing: doc.steps[i].end == null
                ? null
                : const Icon(Icons.emoji_events_outlined, size: 14),
            onTap: () => session.selectStep(i),
          ),
      ],
    );
  }
}

class _HeaderFields extends StatelessWidget {
  const _HeaderFields({required this.session, required this.doc});

  final BuilderSession session;
  final QuestDocument doc;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 12,
      runSpacing: 8,
      children: [
        SizedBox(
          width: 200,
          child: _Field(
            label: 'title',
            value: doc.title,
            onChanged: (v) => session.updateHeader(title: v),
          ),
        ),
        SizedBox(
          width: 200,
          child: _Field(
            label: 'contentId',
            value: doc.contentId,
            onChanged: (v) => session.updateHeader(contentId: v),
          ),
        ),
        SizedBox(
          width: 140,
          child: _Field(
            label: 'ownerId',
            value: doc.ownerId,
            onChanged: (v) => session.updateHeader(ownerId: v),
          ),
        ),
        SizedBox(
          width: 140,
          child: InputDecorator(
            decoration: const InputDecoration(
              labelText: 'id (folder)',
              border: OutlineInputBorder(),
              isDense: true,
            ),
            child: Text(doc.id),
          ),
        ),
      ],
    );
  }
}

class _StartForm extends StatelessWidget {
  const _StartForm({required this.session, required this.doc});

  final BuilderSession session;
  final QuestDocument doc;

  @override
  Widget build(BuildContext context) {
    final start = doc.start;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Старт', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        _HeaderFields(session: session, doc: doc),
        const SizedBox(height: 16),
        _Field(
          label: 'owner',
          value: start.owner,
          onChanged: (v) => session.updateStart(start.copyWith(owner: v)),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'placeId',
          value: start.placeId ?? '',
          onChanged: (v) => session.updateStart(
            start.copyWith(
              placeId: v.trim().isEmpty ? null : v.trim(),
              clearPlaceId: v.trim().isEmpty,
            ),
          ),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'prerequisites',
          value: start.prerequisites,
          maxLines: 2,
          onChanged: (v) =>
              session.updateStart(start.copyWith(prerequisites: v)),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'parameters',
          value: start.parameters,
          maxLines: 2,
          onChanged: (v) => session.updateStart(start.copyWith(parameters: v)),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'variables',
          value: start.variables,
          maxLines: 2,
          onChanged: (v) => session.updateStart(start.copyWith(variables: v)),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: _Field(
                label: 'when.from',
                value: start.when.from ?? '',
                onChanged: (v) => session.updateStart(
                  start.copyWith(
                    when: start.when.copyWith(
                      from: v.trim().isEmpty ? null : v.trim(),
                      clearFrom: v.trim().isEmpty,
                    ),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _Field(
                label: 'when.to',
                value: start.when.to ?? '',
                onChanged: (v) => session.updateStart(
                  start.copyWith(
                    when: start.when.copyWith(
                      to: v.trim().isEmpty ? null : v.trim(),
                      clearTo: v.trim().isEmpty,
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          children: [
            FilterChip(
              label: const Text('weekdays'),
              selected: start.when.weekdays,
              onSelected: (v) => session.updateStart(
                start.copyWith(when: start.when.copyWith(weekdays: v)),
              ),
            ),
            FilterChip(
              label: const Text('weekends'),
              selected: start.when.weekends,
              onSelected: (v) => session.updateStart(
                start.copyWith(when: start.when.copyWith(weekends: v)),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'days (comma: mon,tue,…)',
          value: start.when.days.join(','),
          onChanged: (v) {
            final days = [
              for (final p in v.split(','))
                if (p.trim().isNotEmpty) p.trim().toLowerCase(),
            ];
            session.updateStart(
              start.copyWith(when: start.when.copyWith(days: days)),
            );
          },
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'extraInfo',
          value: start.extraInfo,
          maxLines: 4,
          onChanged: (v) => session.updateStart(start.copyWith(extraInfo: v)),
        ),
      ],
    );
  }
}

class _StepForm extends StatelessWidget {
  const _StepForm({
    required this.session,
    required this.doc,
    required this.index,
  });

  final BuilderSession session;
  final QuestDocument doc;
  final int index;

  @override
  Widget build(BuildContext context) {
    if (index < 0 || index >= doc.steps.length) {
      return const Center(child: Text('Немає кроку'));
    }
    final step = doc.steps[index];
    final end = step.end ?? const StepRewards();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          'Крок ${step.index}',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        Text(
          step.key,
          style: Theme.of(context).textTheme.labelSmall,
        ),
        const SizedBox(height: 12),
        _Field(
          label: 'tapLabel (священний)',
          value: step.tapLabel,
          onChanged: (v) =>
              session.updateStep(index, step.copyWith(tapLabel: v)),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'dialog',
          value: step.dialog,
          maxLines: 8,
          onChanged: (v) =>
              session.updateStep(index, step.copyWith(dialog: v)),
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'bodyButtons (по одному в рядок)',
          value: step.bodyButtons.join('\n'),
          maxLines: 4,
          onChanged: (v) {
            final buttons = [
              for (final line in v.split('\n'))
                if (line.trim().isNotEmpty) line.trim(),
            ];
            session.updateStep(index, step.copyWith(bodyButtons: buttons));
          },
        ),
        const SizedBox(height: 10),
        _Field(
          label: 'media paths (по одному в рядок, media/…)',
          value: [
            for (final m in step.media) '${m.kind}:${m.path}',
          ].join('\n'),
          maxLines: 3,
          onChanged: (v) {
            final media = <MediaRef>[];
            for (final line in v.split('\n')) {
              final t = line.trim();
              if (t.isEmpty) continue;
              final colon = t.indexOf(':');
              if (colon > 0) {
                media.add(
                  MediaRef(
                    kind: t.substring(0, colon).trim(),
                    path: t.substring(colon + 1).trim(),
                  ),
                );
              } else {
                media.add(MediaRef(kind: 'video', path: t));
              }
            }
            session.updateStep(index, step.copyWith(media: media));
          },
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Text('Кінець кроку', style: Theme.of(context).textTheme.titleMedium),
            const Spacer(),
            Switch(
              value: step.end != null,
              onChanged: (on) {
                session.updateStep(
                  index,
                  on
                      ? step.copyWith(end: end)
                      : step.copyWith(clearEnd: true),
                );
              },
            ),
          ],
        ),
        if (step.end != null) ...[
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: _Field(
                  label: 'minutes',
                  value: '${end.minutes}',
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  onChanged: (v) {
                    final n = int.tryParse(v) ?? 0;
                    session.updateStep(
                      index,
                      step.copyWith(end: end.copyWith(minutes: n)),
                    );
                  },
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _Field(
                  label: 'teleport',
                  value: end.teleport ?? '',
                  onChanged: (v) => session.updateStep(
                    index,
                    step.copyWith(
                      end: end.copyWith(
                        teleport: v.trim().isEmpty ? null : v.trim(),
                        clearTeleport: v.trim().isEmpty,
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _Field(
                  label: 'money',
                  value: end.money?.toString() ?? '',
                  onChanged: (v) {
                    final n = num.tryParse(v.trim());
                    session.updateStep(
                      index,
                      step.copyWith(
                        end: end.copyWith(
                          money: n,
                          clearMoney: v.trim().isEmpty,
                        ),
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          _Field(
            label: 'flags (key=value через кому)',
            value: _flagsToLine(end.flags),
            onChanged: (v) => session.updateStep(
              index,
              step.copyWith(end: end.copyWith(flags: _parseFlags(v))),
            ),
          ),
          const SizedBox(height: 10),
          _Field(
            label: 'alex stats (energy=-40, …)',
            value: _numsToLine(end.alex),
            onChanged: (v) => session.updateStep(
              index,
              step.copyWith(end: end.copyWith(alex: _parseNums(v))),
            ),
          ),
          const SizedBox(height: 10),
          _Field(
            label: 'owner stats',
            value: _numsToLine(end.owner),
            onChanged: (v) => session.updateStep(
              index,
              step.copyWith(end: end.copyWith(owner: _parseNums(v))),
            ),
          ),
        ],
      ],
    );
  }

  String _flagsToLine(Map<String, dynamic> flags) => [
        for (final e in flags.entries) '${e.key}=${e.value}',
      ].join(', ');

  Map<String, dynamic> _parseFlags(String raw) {
    final out = <String, dynamic>{};
    for (final part in raw.split(',')) {
      final p = part.trim();
      if (p.isEmpty) continue;
      final i = p.indexOf('=');
      if (i <= 0) continue;
      final k = p.substring(0, i).trim();
      final v = p.substring(i + 1).trim();
      if (v == 'true') {
        out[k] = true;
      } else if (v == 'false') {
        out[k] = false;
      } else {
        out[k] = int.tryParse(v) ?? v;
      }
    }
    return out;
  }

  String _numsToLine(Map<String, num> map) => [
        for (final e in map.entries) '${e.key}=${e.value}',
      ].join(', ');

  Map<String, num> _parseNums(String raw) {
    final out = <String, num>{};
    for (final part in raw.split(',')) {
      final p = part.trim();
      if (p.isEmpty) continue;
      final i = p.indexOf('=');
      if (i <= 0) continue;
      final n = num.tryParse(p.substring(i + 1).trim());
      if (n != null) out[p.substring(0, i).trim()] = n;
    }
    return out;
  }
}

class _Field extends StatefulWidget {
  const _Field({
    required this.label,
    required this.value,
    required this.onChanged,
    this.maxLines = 1,
    this.keyboardType,
    this.inputFormatters,
  });

  final String label;
  final String value;
  final ValueChanged<String> onChanged;
  final int maxLines;
  final TextInputType? keyboardType;
  final List<TextInputFormatter>? inputFormatters;

  @override
  State<_Field> createState() => _FieldState();
}

class _FieldState extends State<_Field> {
  late final TextEditingController _controller;
  late final FocusNode _focus;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.value);
    _focus = FocusNode();
  }

  @override
  void didUpdateWidget(covariant _Field oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_focus.hasFocus && _controller.text != widget.value) {
      _controller.text = widget.value;
      _controller.selection =
          TextSelection.collapsed(offset: _controller.text.length);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: _controller,
      focusNode: _focus,
      maxLines: widget.maxLines,
      keyboardType: widget.keyboardType,
      inputFormatters: widget.inputFormatters,
      decoration: InputDecoration(
        labelText: widget.label,
        border: const OutlineInputBorder(),
        isDense: true,
        alignLabelWithHint: widget.maxLines > 1,
      ),
      onChanged: widget.onChanged,
    );
  }
}
