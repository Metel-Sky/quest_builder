import 'dart:io';

import 'package:flutter/material.dart';
import 'package:media_kit/media_kit.dart';
import 'package:media_kit_video/media_kit_video.dart';

import '../../media/video_thumb.dart';

/// Lazy WebM/MP4 player: thumb + semi-transparent ▷ until first tap.
class QuestVideoPlayer extends StatefulWidget {
  const QuestVideoPlayer({
    super.key,
    required this.path,
    this.maxWidth = 420,
  });

  final String path;
  final double maxWidth;

  @override
  State<QuestVideoPlayer> createState() => _QuestVideoPlayerState();
}

class _QuestVideoPlayerState extends State<QuestVideoPlayer> {
  Player? _player;
  VideoController? _controller;
  bool _playing = false;
  bool _starting = false;
  String? _error;

  double get _h => widget.maxWidth * 9 / 16;

  @override
  void dispose() {
    _player?.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant QuestVideoPlayer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path) {
      _player?.dispose();
      _player = null;
      _controller = null;
      _playing = false;
      _starting = false;
      _error = null;
    }
  }

  Future<void> _toggle() async {
    if (_starting) return;
    final existing = _player;
    if (existing != null) {
      if (_playing) {
        await existing.pause();
      } else {
        await existing.play();
      }
      return;
    }

    final file = File(widget.path);
    if (!file.existsSync()) {
      setState(() => _error = 'Файл не знайдено');
      return;
    }

    setState(() {
      _starting = true;
      _error = null;
    });
    try {
      final player = Player(
        configuration: const PlayerConfiguration(
          title: 'Quest Builder',
        ),
      );
      final controller = VideoController(
        player,
        configuration: const VideoControllerConfiguration(
          enableHardwareAcceleration: true,
        ),
      );
      player.stream.playing.listen((v) {
        if (mounted) setState(() => _playing = v);
      });
      player.stream.error.listen((e) {
        debugPrint('QuestVideoPlayer: $e');
        if (mounted) setState(() => _error = e);
      });
      await player.open(Media(widget.path), play: true);
      if (!mounted) {
        player.dispose();
        return;
      }
      setState(() {
        _player = player;
        _controller = controller;
        _starting = false;
        _playing = true;
      });
    } catch (e, st) {
      debugPrint('QuestVideoPlayer start failed: $e\n$st');
      if (mounted) {
        setState(() {
          _starting = false;
          _error = '$e';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    return SizedBox(
      width: widget.maxWidth,
      height: _h,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: const Color(0xFF141416),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: const Color(0xFF5C5D66)),
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(5),
          child: Stack(
            fit: StackFit.expand,
            children: [
              if (controller != null)
                Video(
                  controller: controller,
                  controls: NoVideoControls,
                  fill: const Color(0xFF141416),
                  fit: BoxFit.contain,
                )
              else
                VideoThumbImage(
                  videoPath: widget.path,
                  fit: BoxFit.cover,
                  width: widget.maxWidth.round(),
                  placeholder: const ColoredBox(color: Color(0xFF141416)),
                ),
              if (_error != null)
                Center(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(
                      _error!,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        color: Color(0xFFFF7369),
                        fontSize: 11,
                      ),
                    ),
                  ),
                ),
              Positioned.fill(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: _toggle,
                  child: Center(
                    child: _starting
                        ? const SizedBox(
                            width: 36,
                            height: 36,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Color(0x73FFFFFF),
                            ),
                          )
                        : Icon(
                            Icons.play_arrow,
                            size: 72,
                            color: Color(
                              _playing ? 0x33FFFFFF : 0x73FFFFFF,
                            ),
                          ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
