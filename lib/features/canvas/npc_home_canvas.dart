import 'dart:io';

import 'package:flutter/material.dart';

import '../../app/builder_session.dart';
import '../../npc/npc_home.dart';
import '../../theme/qb_colors.dart';
import 'npc_card_view.dart';
import 'quest_blocks_embed.dart';
import 'schedule_table_view.dart';

/// NPC home canvas — 4 dropdowns like Windows QB.
class NpcHomeCanvas extends StatelessWidget {
  const NpcHomeCanvas({super.key, required this.session});

  final BuilderSession session;

  @override
  Widget build(BuildContext context) {
    final home = session.npcHome;
    if (home == null) {
      return const Center(
        child: Text(
          'Обери NPC у дереві',
          style: TextStyle(color: QbColors.textMuted),
        ),
      );
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 24),
      children: [
        _Section(
          title: kNpcCardTitle,
          color: const Color(0xFFFFDC49),
          initiallyExpanded: home.cardOpen,
          child: NpcCardView(
            card: home.card,
            npcDir: home.npc.directory,
            catalog: home.locationCatalog,
            onChanged: session.updateNpcCard,
          ),
        ),
        const SizedBox(height: 8),
        _Section(
          title: kNpcScheduleTitle,
          color: const Color(0xFF7DDEA0),
          initiallyExpanded: home.scheduleOpen,
          child: ScheduleTableView(
            title: home.title,
            rows: home.scheduleRows,
            catalog: home.locationCatalog,
            onChanged: session.updateSchedule,
            onAddRow: session.addScheduleRow,
            onDeleteRow: session.deleteScheduleRow,
          ),
        ),
        const SizedBox(height: 8),
        _Section(
          title: kNpcQuestsTitle,
          color: const Color(0xFFE3B341),
          initiallyExpanded: home.questsSectionOpen,
          child: home.quests.isEmpty
              ? const _Muted('Немає квестів')
              : Column(
                  children: [
                    for (final q in home.quests)
                      _QuestEmbedRow(
                        quest: q,
                        npcDir: home.npc.directory,
                        ownerHint: home.npc.npcName,
                        onOpen: () => session.openQuestByRef(q),
                      ),
                  ],
                ),
        ),
        const SizedBox(height: 8),
        _Section(
          title: kNpcEventsTitle,
          color: const Color(0xFF9A6DD7),
          initiallyExpanded: home.eventsOpen,
          child: home.events.isEmpty
              ? _Muted(home.eventsNote)
              : Column(
                  children: [
                    for (final e in home.events)
                      ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(
                          Icons.flash_on_outlined,
                          size: 16,
                          color: Color(0xFF9A6DD7),
                        ),
                        title: Text(e.title),
                        subtitle: Text(
                          e.relativePath,
                          style: const TextStyle(
                            fontSize: 11,
                            color: QbColors.textMuted,
                          ),
                        ),
                      ),
                  ],
                ),
        ),
      ],
    );
  }
}

class _Section extends StatefulWidget {
  const _Section({
    required this.title,
    required this.color,
    required this.child,
    this.initiallyExpanded = false,
  });

  final String title;
  final Color color;
  final Widget child;
  final bool initiallyExpanded;

  @override
  State<_Section> createState() => _SectionState();
}

class _SectionState extends State<_Section> {
  late bool _open = widget.initiallyExpanded;

  @override
  void didUpdateWidget(covariant _Section oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initiallyExpanded != widget.initiallyExpanded) {
      _open = widget.initiallyExpanded;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: QbColors.panel,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF5C5D66)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: () => setState(() => _open = !_open),
            borderRadius: const BorderRadius.vertical(top: Radius.circular(8)),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              child: Row(
                children: [
                  Icon(
                    Icons.arrow_drop_down,
                    size: 20,
                    color: _open ? QbColors.textMuted : QbColors.textDim,
                  ),
                  const SizedBox(width: 2),
                  Expanded(
                    child: Text(
                      widget.title,
                      maxLines: 2,
                      softWrap: true,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                        color: widget.color,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          if (_open) ...[
            const Divider(height: 1, color: QbColors.panelBorder),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
              child: widget.child,
            ),
          ],
        ],
      ),
    );
  }
}

class _Muted extends StatelessWidget {
  const _Muted(this.text);
  final String text;

  @override
  Widget build(BuildContext context) {
    return Text(text, style: const TextStyle(color: QbColors.textMuted));
  }
}

class _QuestEmbedRow extends StatefulWidget {
  const _QuestEmbedRow({
    required this.quest,
    required this.npcDir,
    required this.ownerHint,
    required this.onOpen,
  });

  final NpcQuestRef quest;
  final Directory npcDir;
  final String ownerHint;
  final VoidCallback onOpen;

  @override
  State<_QuestEmbedRow> createState() => _QuestEmbedRowState();
}

class _QuestEmbedRowState extends State<_QuestEmbedRow> {
  late bool _open = widget.quest.open;

  File? get _questFile {
    final rel = widget.quest.relativePath.replaceAll('\\', '/');
    if (rel.isNotEmpty) {
      final f = File('${widget.npcDir.path}/$rel');
      if (f.existsSync()) return f;
    }
    final alt = File(
      '${widget.npcDir.path}/quests/${widget.quest.id}/quest.json',
    );
    if (alt.existsSync()) return alt;
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final file = _questFile;
    final questDir = file?.parent;
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: const Color(0xFF5C5D66)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: () => setState(() => _open = !_open),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
              child: Row(
                children: [
                  const Icon(
                    Icons.drag_indicator,
                    size: 16,
                    color: QbColors.textMuted,
                  ),
                  const SizedBox(width: 2),
                  Icon(
                    Icons.arrow_drop_down,
                    size: 18,
                    color: _open ? QbColors.textMuted : QbColors.textDim,
                  ),
                  Expanded(
                    child: Text(
                      widget.quest.title,
                      style: const TextStyle(
                        color: Color(0xFFE3B341),
                        fontWeight: FontWeight.w700,
                        fontSize: 14,
                      ),
                    ),
                  ),
                  TextButton(
                    onPressed: widget.onOpen,
                    child: const Text('Редактор'),
                  ),
                ],
              ),
            ),
          ),
          if (_open) ...[
            const Divider(height: 1, color: Color(0xFF5C5D66)),
            Padding(
              padding: const EdgeInsets.fromLTRB(6, 8, 10, 12),
              child: file == null || questDir == null
                  ? Text(
                      'Немає файлу: ${widget.quest.relativePath}',
                      style: const TextStyle(
                        color: Color(0xFFFF7369),
                        fontSize: 12,
                      ),
                    )
                  : QuestBlocksEmbed(
                      questFile: file,
                      questDir: questDir,
                    ),
            ),
          ],
        ],
      ),
    );
  }
}
