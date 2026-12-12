import 'dart:io';

import 'package:file_selector/file_selector.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/builder_session.dart';
import '../../domain/domain.dart';
import '../../theme/qb_colors.dart';
import '../browser/file_browser_pane.dart';
import '../canvas/npc_home_canvas.dart';
import '../editor/quest_editor_pane.dart';
import 'app_header.dart';
import 'left_rail.dart';

class WorkspacePage extends StatefulWidget {
  const WorkspacePage({super.key, required this.session});

  final BuilderSession session;

  @override
  State<WorkspacePage> createState() => _WorkspacePageState();
}

class _WorkspacePageState extends State<WorkspacePage> {
  double _leftW = 250;
  double _rightW = 380;
  double _topBrowserFraction = 0.5;
  bool _restoring = true;

  BuilderSession get session => widget.session;

  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    try {
      await session.restoreLastSession();
    } catch (e) {
      session.setStatus('Не вдалось відновити сесію: $e');
    } finally {
      if (mounted) setState(() => _restoring = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: session,
      builder: (context, _) {
        return CallbackShortcuts(
          bindings: {
            const SingleActivator(LogicalKeyboardKey.keyS, meta: true): () {
              if (session.document != null) session.save();
            },
            const SingleActivator(LogicalKeyboardKey.keyS, control: true): () {
              if (session.document != null) session.save();
            },
            const SingleActivator(LogicalKeyboardKey.keyO, meta: true):
                () => _pickProject(context),
            const SingleActivator(LogicalKeyboardKey.keyO, control: true):
                () => _pickProject(context),
          },
          child: Focus(
            autofocus: true,
            child: Scaffold(
              backgroundColor: QbColors.root,
              body: Padding(
                padding: const EdgeInsets.all(QbColors.gap),
                child: Column(
                  children: [
                    AppHeaderBar(
                      onOpenProject: () => _pickProject(context),
                      onSave: () => session.save(),
                      onReload: () {
                        if (session.project != null) {
                          session.openProject(session.project!.path);
                        }
                      },
                      onAssemble: () {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text(
                              'Збірка (export) — наступна фаза',
                            ),
                          ),
                        );
                      },
                      saveEnabled: session.document != null,
                    ),
                    const SizedBox(height: QbColors.gap),
                    if (session.issues.any(
                      (i) => i.severity == IssueSeverity.error,
                    ))
                      _IssuesStrip(issues: session.issues),
                    Expanded(
                      child: _restoring && session.project == null
                          ? const Center(
                              child: SizedBox(
                                width: 28,
                                height: 28,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              ),
                            )
                          : session.project == null
                          ? _Welcome(
                              onPick: () => _pickProject(context),
                              onOpenPath: (p) => _openPath(context, p),
                            )
                          : _ThreeColumn(
                              leftW: _leftW,
                              rightW: _rightW,
                              topFrac: _topBrowserFraction,
                              onLeftDrag: (dx) => setState(() {
                                _leftW = (_leftW + dx).clamp(200.0, 420.0);
                              }),
                              onRightDrag: (dx) => setState(() {
                                _rightW = (_rightW - dx).clamp(280.0, 560.0);
                              }),
                              onSplitDrag: (dy, height) => setState(() {
                                final next = _topBrowserFraction + dy / height;
                                _topBrowserFraction = next.clamp(0.25, 0.75);
                              }),
                              left: LeftRail(
                                session: session,
                                onAssemble: () {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    const SnackBar(
                                      content: Text(
                                        'Збірка (export) — наступна фаза',
                                      ),
                                    ),
                                  );
                                },
                              ),
                              center: _CenterCanvas(session: session),
                              rightTop: FileBrowserPane(
                                title: 'Каталог 1',
                                directory: session.npcMediaDir,
                                pinnedRoot: session.npcMediaDir,
                                onMessage: session.setStatus,
                              ),
                              rightBottom: FileBrowserPane(
                                title: 'Каталог 2',
                                directory: session.project?.path,
                                onMessage: session.setStatus,
                              ),
                            ),
                    ),
                    const SizedBox(height: 4),
                    _StatusLine(session: session),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }

  Future<void> _pickProject(BuildContext context) async {
    final path = await getDirectoryPath(
      confirmButtonText: 'Відкрити проєкт',
    );
    if (path == null || !context.mounted) return;
    await _openPath(context, path);
  }

  Future<void> _openPath(BuildContext context, String path) async {
    try {
      await session.openProject(path);
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }
}

class _ThreeColumn extends StatelessWidget {
  const _ThreeColumn({
    required this.leftW,
    required this.rightW,
    required this.topFrac,
    required this.onLeftDrag,
    required this.onRightDrag,
    required this.onSplitDrag,
    required this.left,
    required this.center,
    required this.rightTop,
    required this.rightBottom,
  });

  final double leftW;
  final double rightW;
  final double topFrac;
  final ValueChanged<double> onLeftDrag;
  final ValueChanged<double> onRightDrag;
  final void Function(double dy, double height) onSplitDrag;
  final Widget left;
  final Widget center;
  final Widget rightTop;
  final Widget rightBottom;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        return Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(width: leftW, child: left),
            _HSplit(onDrag: onLeftDrag),
            Expanded(child: center),
            _HSplit(onDrag: onRightDrag),
            SizedBox(
              width: rightW,
              child: Column(
                children: [
                  Expanded(flex: (topFrac * 1000).round(), child: rightTop),
                  _VSplit(
                    onDrag: (dy) => onSplitDrag(dy, constraints.maxHeight),
                  ),
                  Expanded(
                    flex: ((1 - topFrac) * 1000).round(),
                    child: rightBottom,
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

class _HSplit extends StatelessWidget {
  const _HSplit({required this.onDrag});
  final ValueChanged<double> onDrag;

  @override
  Widget build(BuildContext context) {
    return MouseRegion(
      cursor: SystemMouseCursors.resizeColumn,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onHorizontalDragUpdate: (d) => onDrag(d.delta.dx),
        child: const SizedBox(width: QbColors.gap),
      ),
    );
  }
}

class _VSplit extends StatelessWidget {
  const _VSplit({required this.onDrag});
  final ValueChanged<double> onDrag;

  @override
  Widget build(BuildContext context) {
    return MouseRegion(
      cursor: SystemMouseCursors.resizeRow,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onVerticalDragUpdate: (d) => onDrag(d.delta.dy),
        child: const SizedBox(height: QbColors.gap),
      ),
    );
  }
}

class _CenterCanvas extends StatefulWidget {
  const _CenterCanvas({required this.session});

  final BuilderSession session;

  @override
  State<_CenterCanvas> createState() => _CenterCanvasState();
}

class _CenterCanvasState extends State<_CenterCanvas> {
  /// Chrome-like page zoom for the center canvas (Ctrl/Cmd + wheel).
  double _zoom = 1.0;

  bool get _zoomModifierHeld {
    final keys = HardwareKeyboard.instance.logicalKeysPressed;
    return keys.contains(LogicalKeyboardKey.controlLeft) ||
        keys.contains(LogicalKeyboardKey.controlRight) ||
        keys.contains(LogicalKeyboardKey.metaLeft) ||
        keys.contains(LogicalKeyboardKey.metaRight);
  }

  void _onPointerSignal(PointerSignalEvent event) {
    if (event is! PointerScrollEvent) return;
    if (!_zoomModifierHeld) return;
    // Claim the scroll so nested ListViews do not pan while zooming.
    GestureBinding.instance.pointerSignalResolver.register(event, (resolved) {
      final e = resolved as PointerScrollEvent;
      final factor = e.scrollDelta.dy > 0 ? 0.9 : 1.0 / 0.9;
      setState(() {
        _zoom = (_zoom * factor).clamp(0.5, 3.0);
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    final session = widget.session;
    final tabTitle = switch (session.canvas) {
      CanvasKind.npcHome =>
        session.npcHome?.title ?? session.selectedNpc?.npcName ?? 'NPC',
      CanvasKind.quest =>
        session.document?.title ?? session.selectedPackage?.id ?? 'Квест',
      CanvasKind.empty => '—',
    };

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Align(
          alignment: Alignment.centerLeft,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (session.npcHome != null) ...[
                _TabChip(
                  label: session.npcHome!.title,
                  selected: session.canvas == CanvasKind.npcHome,
                  onTap: session.showNpcHome,
                ),
                if (session.canvas == CanvasKind.quest) ...[
                  const SizedBox(width: 4),
                  _TabChip(
                    label: tabTitle,
                    selected: true,
                    onTap: () {},
                  ),
                ],
              ] else if (session.canvas != CanvasKind.empty)
                _TabChip(label: tabTitle, selected: true, onTap: () {}),
            ],
          ),
        ),
        Expanded(
          child: Listener(
            onPointerSignal: _onPointerSignal,
            child: Container(
              decoration: const BoxDecoration(
                color: QbColors.canvas,
                borderRadius: BorderRadius.only(
                  topRight: Radius.circular(8),
                  bottomLeft: Radius.circular(8),
                  bottomRight: Radius.circular(8),
                ),
                border: Border.fromBorderSide(
                  BorderSide(color: QbColors.panelBorder),
                ),
              ),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final body = switch (session.canvas) {
                    CanvasKind.empty => const Center(
                        child: Text(
                          'Обери NPC у дереві — відкриються Картка / Розклад / Квести / Івенти',
                          style: TextStyle(color: QbColors.textMuted),
                          textAlign: TextAlign.center,
                        ),
                      ),
                    CanvasKind.npcHome => NpcHomeCanvas(session: session),
                    CanvasKind.quest => QuestEditorPane(session: session),
                  };
                  if ((_zoom - 1.0).abs() < 0.001) return body;
                  return ClipRect(
                    child: Transform.scale(
                      scale: _zoom,
                      alignment: Alignment.topLeft,
                      child: SizedBox(
                        width: constraints.maxWidth / _zoom,
                        height: constraints.maxHeight / _zoom,
                        child: body,
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _TabChip extends StatelessWidget {
  const _TabChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: selected ? QbColors.panel : QbColors.hover,
      borderRadius: const BorderRadius.vertical(top: Radius.circular(8)),
      child: InkWell(
        onTap: onTap,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(8)),
        child: Container(
          padding: const EdgeInsets.fromLTRB(12, 6, 16, 8),
          decoration: const BoxDecoration(
            borderRadius: BorderRadius.vertical(top: Radius.circular(8)),
            border: Border(
              left: BorderSide(color: QbColors.panelBorder),
              top: BorderSide(color: QbColors.panelBorder),
              right: BorderSide(color: QbColors.panelBorder),
              // Same color on all sides — Flutter forbids radius + mixed colors.
              bottom: BorderSide(color: QbColors.panelBorder),
            ),
          ),
          child: Text(
            label,
            style: const TextStyle(fontSize: 13, color: QbColors.text),
          ),
        ),
      ),
    );
  }
}

class _Welcome extends StatelessWidget {
  const _Welcome({required this.onPick, required this.onOpenPath});

  final VoidCallback onPick;
  final ValueChanged<String> onOpenPath;

  @override
  Widget build(BuildContext context) {
    final home = Platform.environment['HOME'] ?? '';
    final sample = Directory('$home/Desktop/Have_it_all Quests');
    final fixture = Directory(
      '${Directory.current.path}/test/fixtures/sample_project',
    );

    return Center(
      child: Container(
        constraints: const BoxConstraints(maxWidth: 520),
        padding: const EdgeInsets.all(24),
        decoration: qbPanelCard(),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Quest Builder v2',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            const Text(
              'Layout як у v1: зліва дерево/палітра, по центру canvas, '
              'справа два провідники. Верхній завжди на media/ NPC.',
              style: TextStyle(color: QbColors.textDim, height: 1.35),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: onPick,
              child: const Text('Open Project'),
            ),
            if (sample.existsSync()) ...[
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: () => onOpenPath(sample.path),
                child: const Text('Have_it_all Quests (Desktop)'),
              ),
            ],
            if (fixture.existsSync()) ...[
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: () => onOpenPath(fixture.path),
                child: const Text('sample_project (тест)'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _IssuesStrip extends StatelessWidget {
  const _IssuesStrip({required this.issues});

  final List<ValidationIssue> issues;

  @override
  Widget build(BuildContext context) {
    final errors =
        issues.where((i) => i.severity == IssueSeverity.error).take(3);
    return Padding(
      padding: const EdgeInsets.only(bottom: QbColors.gap),
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: const Color(0xFF3A2222),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: const Color(0xFF6A3A3A)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final e in errors)
              Text('✕ ${e.message}', style: const TextStyle(fontSize: 12)),
          ],
        ),
      ),
    );
  }
}

class _StatusLine extends StatelessWidget {
  const _StatusLine({required this.session});

  final BuilderSession session;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 22,
      child: Row(
        children: [
          if (session.busy)
            const SizedBox(
              width: 12,
              height: 12,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
          if (session.busy) const SizedBox(width: 8),
          Expanded(
            child: Text(
              session.status ?? '',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 11, color: QbColors.textMuted),
            ),
          ),
          if (session.dirty)
            const Text(
              'змінено',
              style: TextStyle(fontSize: 11, color: QbColors.accent),
            ),
        ],
      ),
    );
  }
}
