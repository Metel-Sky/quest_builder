import 'package:flutter/material.dart';

import '../../theme/qb_colors.dart';

class AppHeaderBar extends StatelessWidget {
  const AppHeaderBar({
    super.key,
    required this.onOpenProject,
    required this.onSave,
    required this.onReload,
    this.onAssemble,
    this.saveEnabled = false,
  });

  final VoidCallback onOpenProject;
  final VoidCallback onSave;
  final VoidCallback onReload;
  final VoidCallback? onAssemble;
  final bool saveEnabled;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 34,
      decoration: qbPanelCard(),
      padding: const EdgeInsets.symmetric(horizontal: 8),
      child: Row(
        children: [
          _MenuButton(
            label: 'File',
            items: [
              PopupMenuItem(
                onTap: () => Future.microtask(onOpenProject),
                child: const Text('Open Project'),
              ),
              PopupMenuItem(
                enabled: saveEnabled,
                onTap: saveEnabled ? () => Future.microtask(onSave) : null,
                child: const Text('Зберегти'),
              ),
              PopupMenuItem(
                enabled: onAssemble != null,
                onTap: onAssemble == null
                    ? null
                    : () => Future.microtask(onAssemble!),
                child: const Text('Зібрати квест'),
              ),
            ],
          ),
          _HeaderAction(label: 'Open Project', onTap: onOpenProject),
          const Spacer(),
          IconButton(
            tooltip: 'Перезавантажити',
            onPressed: onReload,
            icon: const Icon(Icons.refresh, size: 16),
            visualDensity: VisualDensity.compact,
            style: IconButton.styleFrom(
              foregroundColor: QbColors.textDim,
              minimumSize: const Size(22, 22),
              padding: EdgeInsets.zero,
            ),
          ),
          Builder(
            builder: (ctx) => _MenuButton(
              label: 'Info',
              items: [
                PopupMenuItem(
                  onTap: () => Future.microtask(() {
                    if (ctx.mounted) _about(ctx);
                  }),
                  child: const Text('Про програму / About…'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _about(BuildContext context) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: QbColors.panel,
        title: const Text('Quest Builder v2'),
        content: const Text(
          'Офлайн-редактор квестових дерев.\n'
          'Layout як у v1: дерево / палітра · canvas · два провідники.\n'
          'Верхній провідник завжди на media/ поточного NPC.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('OK'),
          ),
        ],
      ),
    );
  }
}

class _MenuButton extends StatelessWidget {
  const _MenuButton({required this.label, required this.items});

  final String label;
  final List<PopupMenuEntry<void>> items;

  @override
  Widget build(BuildContext context) {
    return PopupMenuButton<void>(
      tooltip: label,
      offset: const Offset(0, 28),
      color: QbColors.panel,
      itemBuilder: (_) => items,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Text(
          label,
          style: const TextStyle(fontSize: 13, color: Color(0xFFCCCCCC)),
        ),
      ),
    );
  }
}

class _HeaderAction extends StatelessWidget {
  const _HeaderAction({required this.label, required this.onTap});

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      onPressed: onTap,
      style: TextButton.styleFrom(
        foregroundColor: const Color(0xFFCCCCCC),
        padding: const EdgeInsets.symmetric(horizontal: 10),
        minimumSize: const Size(0, 22),
        textStyle: const TextStyle(fontSize: 13),
      ),
      child: Text(label),
    );
  }
}
