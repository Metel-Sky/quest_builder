import 'dart:convert';
import 'dart:io';

/// Remembers last project / NPC / quest so the next launch resumes there.
class SessionMemory {
  SessionMemory._();

  static File get _file {
    final home = Platform.environment['HOME'] ??
        Platform.environment['USERPROFILE'] ??
        Directory.systemTemp.path;
    final dir = Directory('$home/.quest_builder_v2');
    if (!dir.existsSync()) dir.createSync(recursive: true);
    return File('${dir.path}/last_session.json');
  }

  static Future<void> save({
    required String? projectPath,
    String? npcPath,
    String? questFilePath,
    String? canvas,
  }) async {
    if (projectPath == null || projectPath.isEmpty) return;
    final data = <String, dynamic>{
      'projectPath': projectPath,
      if (npcPath != null && npcPath.isNotEmpty) 'npcPath': npcPath,
      if (questFilePath != null && questFilePath.isNotEmpty)
        'questFilePath': questFilePath,
      'canvas': ?canvas,
      'savedAt': DateTime.now().toIso8601String(),
    };
    await _file.writeAsString(const JsonEncoder.withIndent('  ').convert(data));
  }

  static Future<Map<String, dynamic>?> load() async {
    final f = _file;
    if (!f.existsSync()) return null;
    try {
      final raw = jsonDecode(await f.readAsString());
      if (raw is Map<String, dynamic>) return raw;
      if (raw is Map) return Map<String, dynamic>.from(raw);
    } catch (_) {}
    return null;
  }
}
