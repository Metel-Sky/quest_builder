import 'dart:io';

import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../media/video_thumb.dart';
import '../../theme/qb_colors.dart';

const _imageExt = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'};
const _videoExt = {'.webm', '.mp4', '.mov', '.mkv', '.avi', '.m4v'};

class FileBrowserPane extends StatefulWidget {
  const FileBrowserPane({
    super.key,
    required this.title,
    this.directory,
    this.pinnedRoot,
    this.onMessage,
  });

  final String title;

  /// Current folder to show. When null — empty / home.
  final String? directory;

  /// If set, «⌂» and external resets return here; top media browser uses this.
  final String? pinnedRoot;

  final ValueChanged<String>? onMessage;

  @override
  State<FileBrowserPane> createState() => FileBrowserPaneState();
}

class FileBrowserPaneState extends State<FileBrowserPane> {
  final _pathCtrl = TextEditingController();
  final _back = <String>[];
  final _forward = <String>[];
  String? _cwd;
  List<_Entry> _entries = const [];

  @override
  void initState() {
    super.initState();
    _applyExternal(widget.directory, remember: false);
  }

  @override
  void didUpdateWidget(covariant FileBrowserPane oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.directory != oldWidget.directory ||
        widget.pinnedRoot != oldWidget.pinnedRoot) {
      _applyExternal(widget.directory ?? widget.pinnedRoot, remember: false);
    }
  }

  @override
  void dispose() {
    _pathCtrl.dispose();
    super.dispose();
  }

  void goHome() {
    final root = widget.pinnedRoot ?? widget.directory;
    if (root != null) _go(root, remember: true);
  }

  void _applyExternal(String? path, {required bool remember}) {
    if (path == null || path.isEmpty) {
      setState(() {
        _cwd = null;
        _entries = const [];
        _pathCtrl.text = '';
      });
      return;
    }
    _go(path, remember: remember);
  }

  Future<void> _go(String path, {required bool remember}) async {
    final dir = Directory(path);
    if (!await dir.exists()) {
      widget.onMessage?.call('Немає такої папки');
      return;
    }
    final abs = dir.absolute.path;
    if (_cwd == abs) {
      await _reload();
      return;
    }
    if (remember && _cwd != null) {
      _back.add(_cwd!);
      if (_back.length > 40) _back.removeRange(0, _back.length - 40);
      _forward.clear();
    }
    _cwd = abs;
    _pathCtrl.text = abs;
    await _reload();
  }

  Future<void> _reload() async {
    final cwd = _cwd;
    if (cwd == null) return;
    final dir = Directory(cwd);
    final folders = <_Entry>[];
    final media = <_Entry>[];
    try {
      await for (final e in dir.list(followLinks: false)) {
        final name = _baseName(e.path);
        if (name.isEmpty || name.startsWith('.')) continue;
        if (e is Directory) {
          folders.add(_Entry(name: name, path: e.path, kind: _Kind.dir));
        } else if (e is File) {
          final ext = _ext(name);
          if (_imageExt.contains(ext)) {
            media.add(_Entry(name: name, path: e.path, kind: _Kind.image));
          } else if (_videoExt.contains(ext)) {
            media.add(_Entry(name: name, path: e.path, kind: _Kind.video));
          }
        }
      }
    } catch (e) {
      widget.onMessage?.call('$e');
      setState(() => _entries = const []);
      return;
    }
    folders.sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    media.sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    if (!mounted) return;
    setState(() => _entries = [...folders, ...media]);
  }

  Future<void> _pick() async {
    final path = await getDirectoryPath(confirmButtonText: 'Відкрити');
    if (path != null) await _go(path, remember: true);
  }

  @override
  Widget build(BuildContext context) {
    final pinned = widget.pinnedRoot != null;
    return Container(
      decoration: qbPanelCard(),
      padding: const EdgeInsets.fromLTRB(10, 8, 7, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              _NavIcon(
                icon: Icons.arrow_back,
                tip: 'Назад',
                enabled: _back.isNotEmpty,
                onTap: () {
                  if (_back.isEmpty) return;
                  _forward.add(_cwd!);
                  final p = _back.removeLast();
                  _go(p, remember: false);
                },
              ),
              _NavIcon(
                icon: Icons.arrow_forward,
                tip: 'Вперед',
                enabled: _forward.isNotEmpty,
                onTap: () {
                  if (_forward.isEmpty) return;
                  _back.add(_cwd!);
                  final p = _forward.removeLast();
                  _go(p, remember: false);
                },
              ),
              _NavIcon(
                icon: Icons.arrow_upward,
                tip: 'Вгору',
                enabled: _cwd != null,
                onTap: () {
                  if (_cwd == null) return;
                  final parent = Directory(_cwd!).parent.path;
                  if (parent == _cwd) return;
                  // Pinned media: don't leave above pinned root.
                  final pin = widget.pinnedRoot;
                  if (pin != null) {
                    final pinAbs = Directory(pin).absolute.path;
                    if (!parent.startsWith(pinAbs) && parent != pinAbs) {
                      _go(pinAbs, remember: true);
                      return;
                    }
                  }
                  _go(parent, remember: true);
                },
              ),
              if (pinned)
                _NavIcon(
                  icon: Icons.home_outlined,
                  tip: 'media NPC',
                  enabled: true,
                  onTap: goHome,
                ),
              const SizedBox(width: 4),
              Expanded(
                child: SizedBox(
                  height: 28,
                  child: TextField(
                    controller: _pathCtrl,
                    style: const TextStyle(fontSize: 12, color: QbColors.text),
                    decoration: InputDecoration(
                      isDense: true,
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 6,
                      ),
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
                    onSubmitted: (v) => _go(v.trim(), remember: true),
                  ),
                ),
              ),
              const SizedBox(width: 4),
              _NavText(
                label: 'Відкрити',
                tip: pinned ? 'Обрати іншу папку (тимчасово)' : 'Обрати папку',
                onTap: _pick,
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            pinned
                ? '${widget.title} · media NPC'
                : widget.title,
            style: const TextStyle(fontSize: 11, color: QbColors.textMuted),
          ),
          const SizedBox(height: 4),
          Expanded(
            child: _entries.isEmpty
                ? const Center(
                    child: Text(
                      'Порожньо',
                      style: TextStyle(color: QbColors.textMuted),
                    ),
                  )
                : GridView.builder(
                    padding: const EdgeInsets.only(top: 4),
                    gridDelegate:
                        const SliverGridDelegateWithMaxCrossAxisExtent(
                      maxCrossAxisExtent: 148,
                      mainAxisExtent: 132,
                      crossAxisSpacing: 6,
                      mainAxisSpacing: 8,
                    ),
                    itemCount: _entries.length,
                    itemBuilder: (context, i) {
                      final e = _entries[i];
                      return _Tile(
                        entry: e,
                        onOpen: () {
                          if (e.kind == _Kind.dir) {
                            _go(e.path, remember: true);
                          }
                        },
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

enum _Kind { dir, image, video }

class _Entry {
  const _Entry({required this.name, required this.path, required this.kind});
  final String name;
  final String path;
  final _Kind kind;
}

String _ext(String name) {
  final i = name.lastIndexOf('.');
  if (i < 0) return '';
  return name.substring(i).toLowerCase();
}

String _baseName(String path) {
  final n = path.replaceAll('\\', '/');
  final parts = n.split('/');
  for (var i = parts.length - 1; i >= 0; i--) {
    if (parts[i].isNotEmpty) return parts[i];
  }
  return n;
}

class _NavIcon extends StatelessWidget {
  const _NavIcon({
    required this.icon,
    required this.tip,
    required this.enabled,
    required this.onTap,
  });

  final IconData icon;
  final String tip;
  final bool enabled;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return IconButton(
      tooltip: tip,
      onPressed: enabled ? onTap : null,
      icon: Icon(icon, size: 16),
      visualDensity: VisualDensity.compact,
      style: IconButton.styleFrom(
        foregroundColor: QbColors.textDim,
        disabledForegroundColor: QbColors.textMuted.withValues(alpha: 0.4),
        minimumSize: const Size(28, 28),
        padding: EdgeInsets.zero,
      ),
    );
  }
}

class _NavText extends StatelessWidget {
  const _NavText({
    required this.label,
    required this.tip,
    required this.onTap,
  });

  final String label;
  final String tip;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tip,
      child: TextButton(
        onPressed: onTap,
        style: TextButton.styleFrom(
          foregroundColor: QbColors.textDim,
          padding: const EdgeInsets.symmetric(horizontal: 8),
          minimumSize: const Size(0, 28),
          textStyle: const TextStyle(fontSize: 12),
        ),
        child: Text(label),
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile({required this.entry, required this.onOpen});

  final _Entry entry;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onDoubleTap: onOpen,
      onTap: entry.kind == _Kind.dir ? onOpen : null,
      borderRadius: BorderRadius.circular(6),
      child: Column(
        children: [
          Expanded(
            child: Container(
              width: double.infinity,
              decoration: BoxDecoration(
                color: QbColors.hover,
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: QbColors.panelBorder),
              ),
              clipBehavior: Clip.antiAlias,
              child: switch (entry.kind) {
                _Kind.dir => const Center(
                    child: Icon(
                      Icons.folder,
                      size: 40,
                      color: Color(0xFFE3B341),
                    ),
                  ),
                _Kind.video => VideoThumbImage(
                    videoPath: entry.path,
                    fit: BoxFit.cover,
                    width: 240,
                    placeholder: const Stack(
                      fit: StackFit.expand,
                      children: [
                        ColoredBox(color: Color(0xFF18181A)),
                        Center(
                          child: Icon(
                            Icons.play_circle_outline,
                            size: 36,
                            color: QbColors.textDim,
                          ),
                        ),
                      ],
                    ),
                  ),
                _Kind.image => Image.file(
                    File(entry.path),
                    fit: BoxFit.cover,
                    errorBuilder: (context, error, stackTrace) =>
                        const Icon(Icons.broken_image_outlined),
                  ),
              },
            ),
          ),
          const SizedBox(height: 6),
          SizedBox(
            height: 32,
            child: Text(
              entry.name,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 11,
                height: 1.15,
                fontWeight: entry.kind == _Kind.dir
                    ? FontWeight.w600
                    : FontWeight.w400,
                color: entry.kind == _Kind.dir
                    ? const Color(0xFFE3B341)
                    : QbColors.text,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
