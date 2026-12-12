import 'package:flutter/material.dart';

import '../../app/builder_session.dart';
import '../../theme/qb_colors.dart';
import '../tree/project_tree_pane.dart';

/// Labels aligned with Windows QB palette (`TOOLS` + NPC card + presets).
const _blockTools = <(String, String)>[
  ('heading', 'Заголовок'),
  ('text', 'Текст'),
  ('bullets', 'Маркований список'),
  ('numbered', 'Нумерований список'),
  ('dropdown', 'Випадаючий список'),
  ('columns', '2 колонки'),
  ('banner', 'Банер'),
  ('q_if', 'If'),
  ('q_owner', 'owner'),
  ('q_id', 'id'),
  ('q_where', 'Де'),
  ('q_place', 'Місце'),
  ('q_who', 'Кого клікаємо'),
  ('q_premise', 'Передумова'),
  ('q_when', 'Коли, день'),
  ('q_when_time', 'Коли, час'),
  ('q_time', 'Час'),
  ('q_launch_hours', 'Години запуска'),
  ('q_action', 'Дія'),
  ('q_dialog', 'Діалог'),
  ('q_button', 'Кнопки'),
  ('q_button_if', 'Кнопка з if'),
  ('q_end', 'Кінець кроку'),
  ('q_stats', 'Стати'),
  ('q_flag', 'Змінні'),
  ('q_info', 'Доп інфо'),
  ('q_teleport', 'Телепорт'),
  ('q_save', 'Сейв'),
];

const _npcCardTools = <(String, String)>[
  ('npc_name', "Ім'я"),
  ('npc_activity', 'Активність'),
  ('npc_relationship', 'Відносини'),
  ('npc_behavior', 'Поведінка'),
  ('npc_arousal', 'Збудження'),
  ('npc_occupation', 'Діяльність у грі'),
  ('npc_age', 'Вік'),
  ('npc_gender', 'Стать'),
  ('npc_address', 'Адреса'),
  ('npc_items', 'Наявні предмети'),
  ('npc_in_game', 'Статус у грі'),
];

const _presetTools = <(String, String)>[
  ('q_start', 'Старт'),
  ('q_step', 'Крок'),
  ('q_action', 'Крок'),
  ('q_media', 'Медіа'),
  ('q_end', 'Кінець кроку'),
  ('q_quest_template', 'Шаблон квесту'),
];

class LeftRail extends StatelessWidget {
  const LeftRail({
    super.key,
    required this.session,
    required this.onAssemble,
  });

  final BuilderSession session;
  final VoidCallback onAssemble;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: Container(
            decoration: qbPanelCard(),
            padding: const EdgeInsets.fromLTRB(8, 8, 7, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _ModeBtn(
                        label: 'дерево NPC',
                        selected: session.leftMode == LeftMode.tree,
                        onTap: () => session.setLeftMode(LeftMode.tree),
                      ),
                    ),
                    const SizedBox(width: 4),
                    Expanded(
                      child: _ModeBtn(
                        label: 'Редактор блоків',
                        selected: session.leftMode == LeftMode.blocks,
                        onTap: () => session.setLeftMode(LeftMode.blocks),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Expanded(
                  child: session.leftMode == LeftMode.tree
                      ? ProjectTreePane(session: session)
                      : const _BlocksPalette(),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: QbColors.gap),
        SizedBox(
          height: 40,
          child: FilledButton(
            onPressed: onAssemble,
            style: FilledButton.styleFrom(
              backgroundColor: const Color(0xFFC9A227),
              foregroundColor: const Color(0xFF1B1B1D),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
              ),
            ),
            child: const Text(
              'Зібрати квест',
              style: TextStyle(fontWeight: FontWeight.w700),
            ),
          ),
        ),
      ],
    );
  }
}

class _ModeBtn extends StatelessWidget {
  const _ModeBtn({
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
      color: selected ? QbColors.modeBtnChecked : QbColors.modeBtn,
      borderRadius: BorderRadius.circular(6),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(6),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(6),
            border: Border.all(
              color: selected ? QbColors.panelBorder : QbColors.modeBtnBorder,
            ),
          ),
          alignment: Alignment.center,
          child: Text(
            label,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: selected ? Colors.white : QbColors.textDim,
            ),
          ),
        ),
      ),
    );
  }
}

class _BlocksPalette extends StatelessWidget {
  const _BlocksPalette();

  @override
  Widget build(BuildContext context) {
    return ListView(
      children: const [
        _ToolGroup(title: 'БЛОКИ', tools: _blockTools, initiallyOpen: false),
        SizedBox(height: 6),
        _ToolGroup(
          title: 'Картка NPC',
          tools: _npcCardTools,
          initiallyOpen: false,
        ),
        SizedBox(height: 6),
        _ToolGroup(
          title: 'Пресети',
          tools: _presetTools,
          initiallyOpen: true,
          accent: Color(0xFF7DDEA0),
        ),
      ],
    );
  }
}

class _ToolGroup extends StatefulWidget {
  const _ToolGroup({
    required this.title,
    required this.tools,
    this.initiallyOpen = false,
    this.accent,
  });

  final String title;
  final List<(String, String)> tools;
  final bool initiallyOpen;
  final Color? accent;

  @override
  State<_ToolGroup> createState() => _ToolGroupState();
}

class _ToolGroupState extends State<_ToolGroup> {
  late bool _open = widget.initiallyOpen;

  @override
  Widget build(BuildContext context) {
    final accent = widget.accent ?? QbColors.text;
    return Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: const Color(0xFF5C5D66)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: () => setState(() => _open = !_open),
            borderRadius: const BorderRadius.vertical(top: Radius.circular(6)),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
              child: Row(
                children: [
                  Icon(
                    Icons.arrow_drop_down,
                    size: 16,
                    color: accent.withValues(alpha: _open ? 1 : 0.55),
                  ),
                  const SizedBox(width: 4),
                  Text(
                    widget.title,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: accent,
                      letterSpacing: 0.3,
                    ),
                  ),
                ],
              ),
            ),
          ),
          if (_open) ...[
            const Divider(height: 1, color: QbColors.panelBorder),
            for (final tool in widget.tools)
              Container(
                margin: const EdgeInsets.fromLTRB(6, 3, 6, 3),
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                decoration: BoxDecoration(
                  color: QbColors.hover,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: QbColors.modeBtnBorder),
                ),
                child: Text(
                  tool.$2,
                  style: TextStyle(
                    fontSize: 13,
                    color: widget.accent ?? QbColors.text,
                    fontWeight: widget.accent != null
                        ? FontWeight.w600
                        : FontWeight.w400,
                  ),
                ),
              ),
            const SizedBox(height: 4),
          ],
        ],
      ),
    );
  }
}
