import 'dart:convert';
import 'dart:io';

import '../domain/domain.dart';
import '../legacy/import_legacy.dart';
import 'project_models.dart';

/// Folder-backed storage. No UI; safe for unit tests.
class LocalFolderStorage {
  const LocalFolderStorage();

  Future<QuestProject> openProject(String rootPath) async {
    final root = Directory(rootPath);
    if (!await root.exists()) {
      throw StateError('Project root not found: $rootPath');
    }
    final metaFile = File('${root.path}/quest.project.json');
    var version = 1;
    String? lastQuest;
    if (await metaFile.exists()) {
      final map = jsonDecode(await metaFile.readAsString()) as Map<String, dynamic>;
      version = (map['version'] as num?)?.toInt() ?? 1;
      lastQuest = map['last_quest']?.toString();
    }
    return QuestProject(root: root, version: version, lastQuest: lastQuest);
  }

  /// Houses like `10_cherri_home` / NPC folders that contain `npc.json` or `quests/`.
  Future<List<NpcHomeRef>> listNpcs(QuestProject project) async {
    final out = <NpcHomeRef>[];
    await for (final house in project.root.list()) {
      if (house is! Directory) continue;
      final houseName = _base(house.path);
      if (houseName.startsWith('.')) continue;
      if (houseName == 'docs') continue;
      await for (final npc in house.list()) {
        if (npc is! Directory) continue;
        final npcName = _base(npc.path);
        final hasNpc = File('${npc.path}/npc.json').existsSync();
        final hasQuests = Directory('${npc.path}/quests').existsSync();
        if (hasNpc || hasQuests) {
          out.add(
            NpcHomeRef(
              houseId: houseName,
              npcName: npcName,
              directory: npc,
            ),
          );
        }
      }
    }
    out.sort((a, b) {
      final c = a.houseId.compareTo(b.houseId);
      return c != 0 ? c : a.npcName.compareTo(b.npcName);
    });
    return out;
  }

  Future<List<QuestPackageRef>> listQuests(NpcHomeRef npc) async {
    final questsDir = Directory('${npc.directory.path}/quests');
    if (!await questsDir.exists()) return const [];
    final out = <QuestPackageRef>[];
    await for (final entry in questsDir.list()) {
      if (entry is! Directory) continue;
      final questFile = File('${entry.path}/quest.json');
      if (!await questFile.exists()) continue;
      out.add(
        QuestPackageRef(
          id: _base(entry.path),
          directory: entry,
          questFile: questFile,
        ),
      );
    }
    out.sort((a, b) => a.id.compareTo(b.id));
    return out;
  }

  Future<QuestDocument> loadQuest(
    QuestPackageRef package, {
    String? ownerHint,
  }) async {
    final raw = await package.questFile.readAsString();
    final map = jsonDecode(raw) as Map<String, dynamic>;
    return decodeQuestMap(
      map,
      folderId: _preferFolderId(package.id),
      ownerHint: ownerHint,
    );
  }

  Future<QuestDocument> loadQuestFile(
    File questFile, {
    String? folderId,
    String? ownerHint,
  }) async {
    final map =
        jsonDecode(await questFile.readAsString()) as Map<String, dynamic>;
    return decodeQuestMap(
      map,
      folderId: folderId ?? _preferFolderId(_base(questFile.parent.path)),
      ownerHint: ownerHint,
    );
  }

  /// Atomic save of schema v2. Legacy files get a `.bak` once.
  Future<void> saveQuest(
    QuestPackageRef package,
    QuestDocument doc, {
    bool backupIfLegacy = true,
  }) async {
    final report = validateQuest(doc);
    if (report.hasErrors) {
      throw StateError(
        'Refusing to save invalid quest:\n'
        '${report.errors.map((e) => e.message).join('\n')}',
      );
    }

    final target = package.questFile;
    if (backupIfLegacy && await target.exists()) {
      try {
        final existing =
            jsonDecode(await target.readAsString()) as Map<String, dynamic>;
        if (isLegacyQuestMap(existing)) {
          final bak = File('${target.path}.bak');
          if (!await bak.exists()) {
            await target.copy(bak.path);
          }
        }
      } catch (_) {
        // Corrupt JSON — still write v2; do not wipe without backup attempt.
        final bak = File('${target.path}.bak');
        if (!await bak.exists()) {
          try {
            await target.copy(bak.path);
          } catch (_) {}
        }
      }
    }

    final encoded = const JsonEncoder.withIndent('  ').convert(doc.toJson());
    final tmp = File('${target.path}.tmp');
    await tmp.writeAsString(encoded);
    if (await target.exists()) {
      await target.delete();
    }
    await tmp.rename(target.path);
  }
}

String _base(String path) {
  final norm = path.replaceAll('\\', '/');
  final i = norm.lastIndexOf('/');
  return i < 0 ? norm : norm.substring(i + 1);
}

String _preferFolderId(String folderName) {
  if (looksLikeDirtyId(folderName)) {
    return folderIdFromTitle(folderName);
  }
  return folderName;
}
