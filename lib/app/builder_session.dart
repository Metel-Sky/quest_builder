import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';

import '../domain/domain.dart';
import '../npc/npc_card.dart';
import '../npc/npc_home.dart';
import '../npc/schedule_presence.dart';
import '../storage/storage.dart';
import 'session_memory.dart';

enum EditorPane { start, step }

enum LeftMode { tree, blocks }

/// What the center canvas shows.
enum CanvasKind { empty, npcHome, quest }

/// In-memory workspace: open project, select quest, edit, save.
class BuilderSession extends ChangeNotifier {
  BuilderSession({LocalFolderStorage storage = const LocalFolderStorage()})
      : _storage = storage;

  final LocalFolderStorage _storage;

  QuestProject? project;
  List<NpcHomeRef> npcs = const [];
  final Map<String, List<QuestPackageRef>> questsByNpc = {};

  NpcHomeRef? selectedNpc;
  QuestPackageRef? selectedPackage;
  QuestDocument? document;
  NpcHomeDocument? npcHome;
  SchedulePresenceDb? presenceDb;

  CanvasKind canvas = CanvasKind.empty;

  /// Left rail: NPC tree vs block palette (v1 parity).
  LeftMode leftMode = LeftMode.tree;

  /// Absolute path to current NPC `media/` — always shown in top-right browser.
  String? npcMediaDir;

  EditorPane pane = EditorPane.start;
  int? selectedStepIndex;

  bool dirty = false;
  bool busy = false;
  String? status;
  List<ValidationIssue> issues = const [];

  Timer? _autosave;

  void _remember() {
    final p = project?.path;
    if (p == null) return;
    unawaited(
      SessionMemory.save(
        projectPath: p,
        npcPath: selectedNpc?.path,
        questFilePath: selectedPackage?.questFile.path,
        canvas: canvas.name,
      ),
    );
  }

  /// Re-open last project + NPC (+ quest) from disk memory.
  Future<bool> restoreLastSession() async {
    final mem = await SessionMemory.load();
    if (mem == null) return false;
    final projectPath = mem['projectPath']?.toString() ?? '';
    if (projectPath.isEmpty || !Directory(projectPath).existsSync()) {
      return false;
    }
    await openProject(projectPath);
    final npcPath = mem['npcPath']?.toString() ?? '';
    if (npcPath.isEmpty) return true;
    NpcHomeRef? npc;
    for (final n in npcs) {
      if (n.path == npcPath) {
        npc = n;
        break;
      }
    }
    if (npc == null) return true;
    final questPath = mem['questFilePath']?.toString() ?? '';
    final wantQuest = mem['canvas']?.toString() == CanvasKind.quest.name &&
        questPath.isNotEmpty;
    if (wantQuest) {
      final packs = questsFor(npc);
      QuestPackageRef? pack;
      for (final p in packs) {
        if (p.questFile.path == questPath) {
          pack = p;
          break;
        }
      }
      if (pack != null) {
        await selectQuest(npc, pack);
        return true;
      }
    }
    await selectNpcOnly(npc);
    return true;
  }

  Future<void> openProject(String rootPath) async {
    busy = true;
    status = 'Відкриваю…';
    notifyListeners();
    try {
      project = await _storage.openProject(rootPath);
      npcs = await _storage.listNpcs(project!);
      questsByNpc.clear();
      for (final npc in npcs) {
        questsByNpc[_npcKey(npc)] = await _storage.listQuests(npc);
      }
      selectedNpc = null;
      selectedPackage = null;
      document = null;
      npcHome = null;
      presenceDb = await SchedulePresenceDb.build(project!.root);
      await presenceDb!.save(project!.root);
      canvas = CanvasKind.empty;
      npcMediaDir = null;
      dirty = false;
      issues = const [];
      leftMode = LeftMode.tree;
      status =
          'Проєкт: ${project!.path} · розкладів у індексі: ${presenceDb!.entries.length}';
      _remember();
    } catch (e) {
      status = 'Помилка відкриття: $e';
      rethrow;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void setLeftMode(LeftMode mode) {
    if (leftMode == mode) return;
    leftMode = mode;
    notifyListeners();
  }

  void _pinNpcMedia(NpcHomeRef npc) {
    final media = Directory('${npc.directory.path}/media');
    if (!media.existsSync()) {
      media.createSync(recursive: true);
    }
    npcMediaDir = media.absolute.path;
  }

  Future<void> selectNpcOnly(NpcHomeRef npc) async {
    if (dirty && document != null && selectedPackage != null) {
      try {
        await save(quiet: true);
      } catch (_) {
        status = 'Спочатку збережи або виправ помилки.';
        notifyListeners();
        return;
      }
    }
    busy = true;
    status = 'Завантажую ${npc.npcName}…';
    notifyListeners();
    try {
      selectedNpc = npc;
      selectedPackage = null;
      document = null;
      dirty = false;
      issues = const [];
      _pinNpcMedia(npc);
      presenceDb ??= project == null
          ? null
          : await SchedulePresenceDb.build(project!.root);
      npcHome = await loadNpcHome(
        npc,
        projectRoot: project?.root,
        presenceDb: presenceDb,
      );
      canvas = CanvasKind.npcHome;
      leftMode = LeftMode.blocks;
      status = 'NPC: ${npc.npcName}';
      _remember();
    } catch (e) {
      status = 'Не вдалось відкрити NPC: $e';
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void updateNpcCard(NpcCardData card) {
    final home = npcHome;
    if (home == null) return;
    home.card = card;
    dirty = true;
    notifyListeners();
  }

  void updateSchedule() {
    final home = npcHome;
    if (home == null) return;
    _syncPresenceFromHome(home);
    home.refreshWhoElse();
    dirty = true;
    notifyListeners();
  }

  void addScheduleRow() {
    final home = npcHome;
    if (home == null) return;
    home.scheduleRows.add(MutableScheduleRow());
    dirty = true;
    notifyListeners();
  }

  void deleteScheduleRow(int index) {
    final home = npcHome;
    if (home == null) return;
    if (index < 0 || index >= home.scheduleRows.length) return;
    home.scheduleRows.removeAt(index);
    _syncPresenceFromHome(home);
    home.refreshWhoElse();
    dirty = true;
    notifyListeners();
  }

  void _syncPresenceFromHome(NpcHomeDocument home) {
    final db = presenceDb;
    if (db == null) return;
    final npcId =
        home.card.npcId.isNotEmpty ? home.card.npcId : home.npc.npcName;
    db.replaceNpc(
      npcName: home.title.isNotEmpty ? home.title : home.npc.npcName,
      npcId: npcId,
      houseId: home.npc.houseId,
      rows: home.scheduleRows,
    );
    final root = project?.root;
    if (root != null) {
      // Fire-and-forget index rewrite for inspectors / other tools.
      db.save(root);
    }
  }

  Future<void> selectQuest(NpcHomeRef npc, QuestPackageRef package) async {
    if (dirty && document != null && selectedPackage != null) {
      try {
        await save(quiet: true);
      } catch (_) {
        status = 'Спочатку збережи або виправ помилки.';
        notifyListeners();
        return;
      }
    }
    busy = true;
    notifyListeners();
    try {
      selectedNpc = npc;
      selectedPackage = package;
      _pinNpcMedia(npc);
      if (npcHome == null || npcHome!.npc.path != npc.path) {
        npcHome = await loadNpcHome(
          npc,
          projectRoot: project?.root,
          presenceDb: presenceDb,
        );
      }
      document = await _storage.loadQuest(
        package,
        ownerHint: npc.npcName,
      );
      canvas = CanvasKind.quest;
      pane = EditorPane.start;
      selectedStepIndex = document!.steps.isEmpty ? null : 0;
      dirty = false;
      issues = validateQuest(document!).issues;
      leftMode = LeftMode.blocks;
      status = 'Відкрито: ${npc.npcName} / ${package.id}';
      _remember();
    } catch (e) {
      status = 'Не вдалось відкрити квест: $e';
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> openQuestByRef(NpcQuestRef ref) async {
    final npc = selectedNpc;
    if (npc == null) return;
    final packages = questsFor(npc);
    QuestPackageRef? pack;
    for (final p in packages) {
      if (p.id == ref.id ||
          p.questFile.path.endsWith(ref.relativePath.replaceAll('\\', '/')) ||
          p.path.contains(ref.id)) {
        pack = p;
        break;
      }
    }
    // Resolve by relative path under NPC.
    if (pack == null && ref.relativePath.isNotEmpty) {
      final file = File('${npc.directory.path}/${ref.relativePath}');
      if (await file.exists()) {
        pack = QuestPackageRef(
          id: ref.id,
          directory: file.parent,
          questFile: file,
        );
      }
    }
    if (pack == null) {
      status = 'Квест не знайдено: ${ref.title}';
      notifyListeners();
      return;
    }
    await selectQuest(npc, pack);
  }

  void showNpcHome() {
    if (npcHome == null) return;
    canvas = CanvasKind.npcHome;
    selectedPackage = null;
    document = null;
    dirty = false;
    _remember();
    notifyListeners();
  }

  void selectStart() {
    pane = EditorPane.start;
    selectedStepIndex = null;
    notifyListeners();
  }

  void selectStep(int index) {
    if (document == null || index < 0 || index >= document!.steps.length) {
      return;
    }
    pane = EditorPane.step;
    selectedStepIndex = index;
    notifyListeners();
  }

  void updateDocument(QuestDocument next) {
    document = next;
    dirty = true;
    issues = validateQuest(next).issues;
    notifyListeners();
    _scheduleAutosave();
  }

  void updateStart(StartBlock start) {
    final doc = document;
    if (doc == null) return;
    updateDocument(doc.copyWith(start: start));
  }

  void updateStep(int index, QuestStep step) {
    final doc = document;
    if (doc == null) return;
    final steps = [...doc.steps];
    steps[index] = step;
    updateDocument(doc.copyWith(steps: steps));
  }

  void updateHeader({
    String? title,
    String? contentId,
    String? ownerId,
  }) {
    final doc = document;
    if (doc == null) return;
    updateDocument(
      doc.copyWith(
        title: title,
        contentId: contentId,
        ownerId: ownerId,
      ),
    );
  }

  Future<bool> save({bool quiet = false}) async {
    final doc = document;
    final package = selectedPackage;
    if (doc == null || package == null) return false;

    final report = validateQuest(doc);
    issues = report.issues;
    if (report.hasErrors) {
      status = 'Save скасовано: є помилки валідації.';
      notifyListeners();
      return false;
    }

    busy = true;
    if (!quiet) status = 'Зберігаю…';
    notifyListeners();
    try {
      await _storage.saveQuest(package, doc);
      dirty = false;
      status = quiet ? status : 'Збережено: ${package.id}';
      return true;
    } catch (e) {
      status = 'Save помилка: $e';
      return false;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void _scheduleAutosave() {
    _autosave?.cancel();
    _autosave = Timer(const Duration(seconds: 8), () {
      if (dirty) {
        unawaited(save(quiet: true));
      }
    });
  }

  String _npcKey(NpcHomeRef npc) => '${npc.houseId}/${npc.npcName}';

  List<QuestPackageRef> questsFor(NpcHomeRef npc) =>
      questsByNpc[_npcKey(npc)] ?? const [];

  void setStatus(String message) {
    status = message;
    notifyListeners();
  }

  @override
  void dispose() {
    _autosave?.cancel();
    super.dispose();
  }
}
