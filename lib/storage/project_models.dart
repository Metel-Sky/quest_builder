import 'dart:io';

/// Opened quest tree on disk.
class QuestProject {
  const QuestProject({
    required this.root,
    this.version = 1,
    this.lastQuest,
  });

  final Directory root;
  final int version;
  final String? lastQuest;

  String get path => root.path;
}

class NpcHomeRef {
  const NpcHomeRef({
    required this.houseId,
    required this.npcName,
    required this.directory,
  });

  final String houseId;
  final String npcName;
  final Directory directory;

  String get path => directory.path;
}

class QuestPackageRef {
  const QuestPackageRef({
    required this.id,
    required this.directory,
    required this.questFile,
  });

  final String id;
  final Directory directory;
  final File questFile;

  String get path => directory.path;
}
