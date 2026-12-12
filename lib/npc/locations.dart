import 'dart:convert';
import 'dart:io';

/// Tree node from `docs/locations.json` (same rules as Windows QB).
class LocNode {
  const LocNode({
    required this.label,
    this.id = '',
    this.path = '',
    this.children = const [],
    this.aliasIds = const [],
  });

  final String label;
  final String id;
  final String path;
  final List<LocNode> children;
  final List<String> aliasIds;

  bool get canPick => id.trim().isNotEmpty;
  bool get hasChildren => children.isNotEmpty;

  LocNode copyWith({List<LocNode>? children, bool forceOpen = false}) => LocNode(
        label: label,
        id: id,
        path: path,
        children: children ?? this.children,
        aliasIds: aliasIds,
      );
}

/// Flat pickable room for labels / who-else display.
class LocationOption {
  const LocationOption({
    required this.id,
    required this.label,
    required this.trail,
  });

  final String id;
  final String label;

  /// Breadcrumb with ` / ` (Windows QB style).
  final String trail;
}

class LocationCatalog {
  const LocationCatalog({
    this.roots = const [],
    this.byId = const {},
  });

  final List<LocNode> roots;
  final Map<String, LocationOption> byId;

  bool get isEmpty => roots.isEmpty;

  List<LocationOption> get flat {
    final out = byId.values.toList()
      ..sort((a, b) => a.trail.compareTo(b.trail));
    return out;
  }

  LocationOption? optionFor(String id) {
    final key = id.trim();
    if (key.isEmpty) return null;
    return byId[key];
  }

  String labelFor(String id) {
    final opt = optionFor(id);
    if (opt == null) return id;
    return opt.trail.isEmpty ? opt.id : opt.trail;
  }
}

const _metaKeys = {'id', 'image', 'cardimage'};

Future<LocationCatalog> loadLocationCatalog(Directory projectRoot) async {
  final file = File('${projectRoot.path}/docs/locations.json');
  if (!await file.exists()) return const LocationCatalog();
  try {
    final raw = jsonDecode(await file.readAsString());
    if (raw is! Map) return const LocationCatalog();
    return catalogFromRaw(Map<String, dynamic>.from(raw));
  } catch (_) {
    return const LocationCatalog();
  }
}

/// Back-compat flat list used by older call sites.
Future<List<LocationOption>> loadLocationOptions(Directory projectRoot) async {
  final catalog = await loadLocationCatalog(projectRoot);
  return catalog.flat;
}

LocationCatalog catalogFromRaw(Map<String, dynamic> raw) {
  final roots = parseLocations(raw);
  final byId = <String, LocationOption>{};
  _indexNodes(roots, byId);
  return LocationCatalog(roots: roots, byId: byId);
}

List<LocNode> parseLocations(Map<String, dynamic> data) {
  final roots = <LocNode>[];
  for (final e in data.entries) {
    final name = e.key.toString().trim();
    if (name.isEmpty || _metaKeys.contains(name.toLowerCase())) continue;
    roots.add(_parseNode(name, e.value, const []));
  }
  return roots;
}

LocNode _parseNode(String label, Object? value, List<String> pathParts) {
  final parts = [...pathParts, label];
  final path = parts.join(' / ');
  if (value is String) {
    return LocNode(label: label, id: value.trim(), path: path);
  }
  if (value is! Map) {
    return LocNode(label: label, path: path);
  }

  final seenIds = <String>[];
  final childItems = <MapEntry<String, Object?>>[];
  final queue = <Map>[Map<Object?, Object?>.from(value)];

  while (queue.isNotEmpty) {
    final cur = queue.removeAt(0);
    final cid = (cur['id'] ?? '').toString().trim();
    if (cid.isNotEmpty && !seenIds.contains(cid)) seenIds.add(cid);
    for (final e in cur.entries) {
      final name = e.key.toString().trim();
      if (name.isEmpty || _metaKeys.contains(name.toLowerCase())) continue;
      if (name == label) {
        final childVal = e.value;
        if (childVal is String) {
          final leafId = childVal.trim();
          if (leafId.isNotEmpty && !seenIds.contains(leafId)) {
            seenIds.add(leafId);
          }
          continue;
        }
        if (childVal is Map) {
          queue.add(Map<Object?, Object?>.from(childVal));
          continue;
        }
        continue;
      }
      childItems.add(MapEntry(name, e.value));
    }
  }

  var nodeId = _chooseCollapsedId(seenIds);
  final aliasIds = [for (final id in seenIds) if (id != nodeId) id];
  var children = [
    for (final e in childItems) _parseNode(e.key, e.value, parts),
  ];

  // Promote leaf «Будинок»/«Дім» onto the house row so the house itself is pickable.
  if (nodeId.isEmpty) {
    LocNode? houseLeaf;
    for (final child in children) {
      final low = child.label.toLowerCase();
      if ((low == 'будинок' || low == 'дім' || low == 'house') &&
          child.id.isNotEmpty &&
          child.children.isEmpty) {
        houseLeaf = child;
        break;
      }
    }
    if (houseLeaf != null) {
      nodeId = houseLeaf.id;
      children = [for (final c in children) if (c != houseLeaf) c];
    }
  }

  return LocNode(
    label: label,
    id: nodeId,
    path: path,
    children: children,
    aliasIds: aliasIds,
  );
}

String _chooseCollapsedId(List<String> ids) {
  if (ids.isEmpty) return '';
  for (final id in ids) {
    final tail = id.split('.').last.toLowerCase();
    if (tail == 'block') return id;
  }
  return ids.last;
}

void _indexNodes(List<LocNode> nodes, Map<String, LocationOption> byId) {
  for (final node in nodes) {
    final opt = LocationOption(
      id: node.id,
      label: node.label,
      trail: node.path,
    );
    for (final pid in [node.id, ...node.aliasIds]) {
      if (pid.isNotEmpty && !byId.containsKey(pid)) {
        byId[pid] = opt.copyWithId(pid);
      }
    }
    // Also index pickable leaves that only have string ids via children.
    if (node.children.isNotEmpty) {
      _indexNodes(node.children, byId);
    } else if (node.id.isNotEmpty && !byId.containsKey(node.id)) {
      byId[node.id] = opt;
    }
  }
}

extension on LocationOption {
  LocationOption copyWithId(String id) =>
      LocationOption(id: id, label: label, trail: trail);
}

/// Keep branches that match [query] (label / id / path); force-open matches.
List<LocNode> filterLocationNodes(List<LocNode> nodes, String query) {
  final q = query.trim().toLowerCase();
  if (q.isEmpty) return nodes;
  final out = <LocNode>[];
  for (final node in nodes) {
    final kids = filterLocationNodes(node.children, q);
    final hay = '${node.label} ${node.id} ${node.path}'.toLowerCase();
    if (hay.contains(q) || kids.isNotEmpty) {
      out.add(LocNode(
        label: node.label,
        id: node.id,
        path: node.path,
        children: kids,
        aliasIds: node.aliasIds,
      ));
    }
  }
  return out;
}

/// Path of node ids/labels from root to [selectedId] for auto-expand.
Set<String> expandPathKeys(List<LocNode> roots, String selectedId) {
  final want = selectedId.trim();
  if (want.isEmpty) return {};
  final open = <String>{};

  bool walk(LocNode node, List<String> stack) {
    final key = _nodeKey(node);
    final next = [...stack, key];
    if (node.id == want || node.aliasIds.contains(want)) {
      open.addAll(stack);
      return true;
    }
    for (final child in node.children) {
      if (walk(child, next)) {
        open.add(key);
        open.addAll(stack);
        return true;
      }
    }
    return false;
  }

  for (final root in roots) {
    walk(root, const []);
  }
  return open;
}

String nodeKey(LocNode node) => _nodeKey(node);

String _nodeKey(LocNode node) =>
    '${node.path}|${node.id}|${node.label}';
