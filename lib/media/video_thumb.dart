import 'dart:io';

import 'package:flutter/material.dart';

/// First-frame JPEG thumbs for WebM / MP4 (and friends) via system `ffmpeg`.
class VideoThumbCache {
  VideoThumbCache._();

  static final _inflight = <String, Future<File?>>{};
  static Directory? _root;

  static Future<Directory> _cacheDir() async {
    if (_root != null) return _root!;
    final dir = Directory(
      '${Directory.systemTemp.path}/quest_builder_v2_thumbs',
    );
    if (!dir.existsSync()) {
      await dir.create(recursive: true);
    }
    _root = dir;
    return dir;
  }

  static bool isVideoPath(String path) {
    final ext = path.split('.').last.toLowerCase();
    return const {'webm', 'mp4', 'mov', 'mkv', 'avi', 'm4v'}.contains(ext);
  }

  /// Returns a cached JPEG, or null if ffmpeg fails / file missing.
  static Future<File?> thumbFor(String videoPath, {int width = 480}) {
    final key = '$videoPath|$width';
    return _inflight.putIfAbsent(key, () => _build(videoPath, width));
  }

  static Future<File?> _build(String videoPath, int width) async {
    final src = File(videoPath);
    if (!src.existsSync()) return null;
    final dir = await _cacheDir();
    final hash = videoPath.hashCode.toRadixString(16);
    final len = src.lengthSync();
    final dest = File('${dir.path}/${hash}_${len}_$width.jpg');
    if (dest.existsSync() && dest.lengthSync() > 0) return dest;

    final ffmpeg = await _ffmpegPath();
    if (ffmpeg == null) return null;

    final scale = "scale='min($width,iw)':-2";
    final attempts = [
      [
        ffmpeg,
        '-hide_banner',
        '-loglevel',
        'error',
        '-y',
        '-ss',
        '0',
        '-i',
        videoPath,
        '-frames:v',
        '1',
        '-vf',
        scale,
        dest.path,
      ],
      [
        ffmpeg,
        '-hide_banner',
        '-loglevel',
        'error',
        '-y',
        '-i',
        videoPath,
        '-frames:v',
        '1',
        '-vf',
        scale,
        dest.path,
      ],
      [
        ffmpeg,
        '-hide_banner',
        '-loglevel',
        'error',
        '-y',
        '-i',
        videoPath,
        '-frames:v',
        '1',
        dest.path,
      ],
    ];
    for (final cmd in attempts) {
      try {
        if (dest.existsSync()) dest.deleteSync();
        final r = await Process.run(cmd.first, cmd.sublist(1));
        if (r.exitCode == 0 && dest.existsSync() && dest.lengthSync() > 0) {
          return dest;
        }
      } catch (e, st) {
        debugPrint('video thumb failed: $e\n$st');
      }
    }
    if (dest.existsSync()) {
      try {
        dest.deleteSync();
      } catch (_) {}
    }
    return null;
  }

  static Future<String?> _ffmpegPath() async {
    for (final c in const [
      'ffmpeg',
      '/opt/homebrew/bin/ffmpeg',
      '/usr/local/bin/ffmpeg',
      '/usr/bin/ffmpeg',
    ]) {
      try {
        final r = await Process.run(c, ['-version']);
        if (r.exitCode == 0) return c;
      } catch (_) {}
    }
    return null;
  }
}

/// Loads a still frame; shows [placeholder] until ready.
class VideoThumbImage extends StatefulWidget {
  const VideoThumbImage({
    super.key,
    required this.videoPath,
    required this.placeholder,
    this.fit = BoxFit.contain,
    this.width = 480,
  });

  final String videoPath;
  final Widget placeholder;
  final BoxFit fit;
  final int width;

  @override
  State<VideoThumbImage> createState() => _VideoThumbImageState();
}

class _VideoThumbImageState extends State<VideoThumbImage> {
  File? _file;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant VideoThumbImage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.videoPath != widget.videoPath) {
      _file = null;
      _failed = false;
      _load();
    }
  }

  Future<void> _load() async {
    final f = await VideoThumbCache.thumbFor(
      widget.videoPath,
      width: widget.width,
    );
    if (!mounted) return;
    setState(() {
      _file = f;
      _failed = f == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final file = _file;
    if (file == null || _failed) return widget.placeholder;
    return Image.file(
      file,
      fit: widget.fit,
      filterQuality: FilterQuality.medium,
      errorBuilder: (context, error, stackTrace) => widget.placeholder,
    );
  }
}
