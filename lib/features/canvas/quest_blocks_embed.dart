import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';

import '../../legacy/html_plain.dart';
import '../../media/video_thumb.dart';
import '../../theme/qb_colors.dart';
import 'quest_html_view.dart';
import 'quest_video_player.dart';

/// Renders a Windows-QB-style nested blocks tree from legacy `quest.json`.
class QuestBlocksEmbed extends StatefulWidget {
  const QuestBlocksEmbed({
    super.key,
    required this.questFile,
    required this.questDir,
  });

  final File questFile;
  final Directory questDir;

  @override
  State<QuestBlocksEmbed> createState() => _QuestBlocksEmbedState();
}

class _QuestBlocksEmbedState extends State<QuestBlocksEmbed> {
  List<Map<String, dynamic>> _blocks = const [];
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant QuestBlocksEmbed oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.questFile.path != widget.questFile.path) {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final raw = jsonDecode(await widget.questFile.readAsString());
      if (raw is! Map) throw StateError('Невірний quest.json');
      final blocks = raw['blocks'];
      if (blocks is! List) throw StateError('Немає blocks');
      _blocks = [
        for (final b in blocks)
          if (b is Map) Map<String, dynamic>.from(b),
      ];
    } catch (e) {
      _error = '$e';
      _blocks = const [];
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(16),
        child: Center(
          child: SizedBox(
            width: 22,
            height: 22,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
        ),
      );
    }
    if (_error != null) {
      return Text(
        _error!,
        style: const TextStyle(color: Color(0xFFFF7369), fontSize: 12),
      );
    }
    if (_blocks.isEmpty) {
      return const Text(
        'Порожній квест',
        style: TextStyle(color: QbColors.textMuted),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final b in _blocks)
          _BlockNode(
            block: b,
            questDir: widget.questDir,
            depth: 0,
          ),
      ],
    );
  }
}

class _BlockNode extends StatefulWidget {
  const _BlockNode({
    required this.block,
    required this.questDir,
    required this.depth,
  });

  final Map<String, dynamic> block;
  final Directory questDir;
  final int depth;

  @override
  State<_BlockNode> createState() => _BlockNodeState();
}

class _BlockNodeState extends State<_BlockNode> {
  late bool _open = widget.block['open'] != false;

  Color get _titleColor {
    final raw = widget.block['color']?.toString().trim() ?? '';
    final fromHtml = _colorFromHtml(widget.block['title']?.toString() ?? '');
    final candidate = raw.isNotEmpty ? raw : (fromHtml ?? '');
    return _parseColor(candidate) ?? const Color(0xFFE3B341);
  }

  @override
  Widget build(BuildContext context) {
    final type = widget.block['type']?.toString() ?? '';
    final kids = [
      for (final c in widget.block['children'] as List? ?? const [])
        if (c is Map) Map<String, dynamic>.from(c),
    ];
    final indent = 12.0 + widget.depth * 14.0;
    final lineColor = _treeLineColor(widget.depth);

    if (type == 'dropdown') {
      final rawTitle = _stripChevron(widget.block['title']?.toString() ?? '');
      return Padding(
        padding: EdgeInsets.only(left: indent, top: 4, bottom: 4),
        child: DecoratedBox(
          decoration: BoxDecoration(
            border: Border(
              left: BorderSide(color: lineColor, width: 2),
            ),
          ),
          child: Padding(
            padding: const EdgeInsets.only(left: 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                InkWell(
                  onTap: () => setState(() => _open = !_open),
                  child: Row(
                    children: [
                      const Icon(
                        Icons.drag_indicator,
                        size: 14,
                        color: QbColors.textMuted,
                      ),
                      const SizedBox(width: 2),
                      Icon(
                        Icons.arrow_drop_down,
                        size: 18,
                        color: _open
                            ? QbColors.textMuted
                            : QbColors.textDim,
                      ),
                      Expanded(
                        child: QuestTitleRich(
                          text: rawTitle,
                          style: TextStyle(
                            color: _titleColor,
                            fontWeight: FontWeight.w700,
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                if (_open)
                  for (final child in kids)
                    _BlockNode(
                      block: child,
                      questDir: widget.questDir,
                      depth: widget.depth + 1,
                    ),
              ],
            ),
          ),
        ),
      );
    }

    if (type == 'image' || type == 'video') {
      return Padding(
        padding: EdgeInsets.only(left: indent + 8, top: 4, bottom: 6),
        child: _MediaBlock(
          kind: type,
          relativePath: widget.block['path']?.toString() ?? '',
          questDir: widget.questDir,
        ),
      );
    }

    if (type == 'text' || type == 'heading' || type == 'banner') {
      final md = widget.block['markdown']?.toString() ??
          widget.block['text']?.toString() ??
          '';
      final hasControls = md.contains('qb-') || md.contains('**');
      if (!hasControls && plainText(md).isEmpty) {
        return const SizedBox.shrink();
      }
      return Padding(
        padding: EdgeInsets.only(left: indent + 8, top: 2, bottom: 2),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            const Icon(
              Icons.drag_indicator,
              size: 14,
              color: QbColors.textMuted,
            ),
            const SizedBox(width: 4),
            Expanded(child: QuestHtmlView(html: md)),
          ],
        ),
      );
    }

    if (kids.isNotEmpty) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final child in kids)
            _BlockNode(
              block: child,
              questDir: widget.questDir,
              depth: widget.depth,
            ),
        ],
      );
    }
    return const SizedBox.shrink();
  }
}

class _MediaBlock extends StatelessWidget {
  const _MediaBlock({
    required this.kind,
    required this.relativePath,
    required this.questDir,
  });

  final String kind;
  final String relativePath;
  final Directory questDir;

  static const _maxW = 420.0;
  static const _maxH = 260.0;

  @override
  Widget build(BuildContext context) {
    final abs = _resolve(questDir, relativePath);
    final file = abs.isEmpty ? null : File(abs);
    final exists = file?.existsSync() == true;
    final isImage = kind == 'image' ||
        RegExp(r'\.(png|jpe?g|gif|webp|bmp)$', caseSensitive: false)
            .hasMatch(relativePath);
    final isVideo = kind == 'video' || VideoThumbCache.isVideoPath(relativePath);

    final placeholder = SizedBox(
      width: _maxW,
      height: _maxW * 9 / 16,
      child: Stack(
        fit: StackFit.expand,
        children: [
          const ColoredBox(color: Color(0xFF141416)),
          Center(
            child: Icon(
              isVideo
                  ? Icons.play_circle_outline
                  : Icons.broken_image_outlined,
              size: 48,
              color: QbColors.textDim,
            ),
          ),
        ],
      ),
    );

    final Widget preview;
    if (exists && isImage) {
      preview = ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: _maxW, maxHeight: _maxH),
        child: Image.file(
          file!,
          fit: BoxFit.contain,
          filterQuality: FilterQuality.medium,
        ),
      );
    } else if (exists && isVideo) {
      preview = QuestVideoPlayer(path: abs, maxWidth: _maxW);
    } else {
      preview = placeholder;
    }

    return Align(
      alignment: Alignment.centerLeft,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          if (exists && isVideo)
            preview
          else
            Container(
              decoration: BoxDecoration(
                color: const Color(0xFF18181A),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: const Color(0xFF5C5D66)),
              ),
              clipBehavior: Clip.antiAlias,
              child: preview,
            ),
          if (relativePath.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                relativePath,
                style: const TextStyle(fontSize: 11, color: QbColors.textMuted),
              ),
            ),
        ],
      ),
    );
  }
}

Color _treeLineColor(int depth) {
  const colors = [
    Color(0xFF3DCF5A),
    Color(0xFF529CCA),
    Color(0xFFFFDC49),
    Color(0xFF9A6DD7),
    Color(0xFFE255A1),
  ];
  return colors[depth % colors.length].withValues(alpha: 0.55);
}

String? _colorFromHtml(String html) {
  final m = RegExp(
    r'color:\s*(#[0-9A-Fa-f]{3,8}|rgb\([^)]+\))',
    caseSensitive: false,
  ).firstMatch(html);
  return m?.group(1);
}

Color? _parseColor(String raw) {
  final s = raw.trim();
  if (s.isEmpty) return null;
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

String _stripChevron(String raw) {
  var s = raw.trim();
  s = s.replaceFirst(RegExp(r'^[▸▾►▼›><«»]+\s*'), '');
  return s.trim();
}

String _resolve(Directory questDir, String relative) {
  if (relative.isEmpty) return '';
  if (relative.startsWith('/') || RegExp(r'^[A-Za-z]:').hasMatch(relative)) {
    return relative;
  }
  final a = File('${questDir.path}/$relative');
  if (a.existsSync()) return a.path;
  final npcMedia = File(
    '${questDir.parent.parent.path}/media/${relative.split('/').last}',
  );
  if (npcMedia.existsSync()) return npcMedia.path;
  return a.path;
}
