import 'dart:io';

import 'package:flutter/material.dart';

import '../../app/builder_session.dart';
import '../../storage/storage.dart';
import '../../theme/qb_colors.dart';

class ProjectTreePane extends StatelessWidget {
  const ProjectTreePane({super.key, required this.session});

  final BuilderSession session;

  @override
  Widget build(BuildContext context) {
    final project = session.project;
    if (project == null) {
      return const Padding(
        padding: EdgeInsets.all(8),
        child: Text(
          'Відкрий папку на кшталт Have_it_all Quests',
          style: TextStyle(color: QbColors.textMuted, fontSize: 12),
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SizedBox(
          height: 28,
          child: Row(
            children: [
              const Icon(Icons.folder_outlined, size: 16, color: QbColors.textDim),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  _shortPath(project.path),
                  textAlign: TextAlign.center,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    color: QbColors.text,
                    fontSize: 13,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 4),
        Expanded(
          child: ListView(
            children: [
              for (final npc in session.npcs) ...[
                _NpcRow(
                  npc: npc,
                  selected: session.selectedNpc?.path == npc.path,
                  onTap: () => session.selectNpcOnly(npc),
                ),
                for (final q in session.questsFor(npc))
                  _QuestRow(
                    label: q.id,
                    selected: session.selectedPackage?.path == q.path,
                    onTap: () => session.selectQuest(npc, q),
                  ),
              ],
            ],
          ),
        ),
        const Text(
          'NPC → Картка/Розклад/Квести/Івенти · квест → редактор',
          style: TextStyle(color: QbColors.textMuted, fontSize: 11),
        ),
      ],
    );
  }

  String _shortPath(String path) {
    if (path.contains('/Desktop/')) {
      return path.split('/Desktop/').last;
    }
    final home = Platform.environment['HOME'] ?? '';
    if (home.isNotEmpty && path.startsWith(home)) {
      return '~${path.substring(home.length)}';
    }
    return path;
  }
}

class _NpcRow extends StatelessWidget {
  const _NpcRow({
    required this.npc,
    required this.selected,
    required this.onTap,
  });

  final NpcHomeRef npc;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: selected ? QbColors.hover : Colors.transparent,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
          child: Row(
            children: [
              const Icon(Icons.person_outline, size: 16, color: QbColors.textDim),
              const SizedBox(width: 6),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      npc.npcName,
                      style: const TextStyle(fontSize: 13, color: QbColors.text),
                    ),
                    Text(
                      npc.houseId,
                      style: const TextStyle(
                        fontSize: 11,
                        color: QbColors.textMuted,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuestRow extends StatelessWidget {
  const _QuestRow({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 18),
      child: Material(
        color: selected ? QbColors.modeBtnChecked : Colors.transparent,
        borderRadius: BorderRadius.circular(4),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(4),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
            child: Row(
              children: [
                Icon(
                  selected ? Icons.description : Icons.description_outlined,
                  size: 14,
                  color: QbColors.textDim,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12.5, color: QbColors.text),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
