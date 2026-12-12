/// Structured quest model (schema v2). UI and storage map to these types.
library;

const int kQuestSchemaVersion = 2;

class QuestWhen {
  const QuestWhen({
    this.days = const [],
    this.weekdays = false,
    this.weekends = false,
    this.from,
    this.to,
  });

  /// Lowercase day codes: mon, tue, … — empty if unset.
  final List<String> days;
  final bool weekdays;
  final bool weekends;
  final String? from;
  final String? to;

  bool get isEmpty =>
      days.isEmpty &&
      !weekdays &&
      !weekends &&
      (from == null || from == '00:00') &&
      (to == null || to == '00:00');

  Map<String, dynamic> toJson() => {
    'days': days,
    if (weekdays) 'weekdays': true,
    if (weekends) 'weekends': true,
    'from': from,
    'to': to,
  };

  factory QuestWhen.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const QuestWhen();
    return QuestWhen(
      days: [
        for (final d in json['days'] as List? ?? const [])
          d.toString().toLowerCase(),
      ],
      weekdays: json['weekdays'] == true,
      weekends: json['weekends'] == true,
      from: json['from'] as String?,
      to: json['to'] as String?,
    );
  }

  QuestWhen copyWith({
    List<String>? days,
    bool? weekdays,
    bool? weekends,
    String? from,
    String? to,
    bool clearFrom = false,
    bool clearTo = false,
  }) =>
      QuestWhen(
        days: days ?? this.days,
        weekdays: weekdays ?? this.weekdays,
        weekends: weekends ?? this.weekends,
        from: clearFrom ? null : (from ?? this.from),
        to: clearTo ? null : (to ?? this.to),
      );
}

class StartBlock {
  const StartBlock({
    required this.owner,
    this.placeId,
    this.prerequisites = '',
    this.parameters = '',
    this.variables = '',
    this.when = const QuestWhen(),
    this.extraInfo = '',
  });

  final String owner;
  final String? placeId;
  final String prerequisites;
  final String parameters;
  final String variables;
  final QuestWhen when;
  final String extraInfo;

  Map<String, dynamic> toJson() => {
    'owner': owner,
    'placeId': placeId,
    'prerequisites': prerequisites,
    'parameters': parameters,
    'variables': variables,
    'when': when.toJson(),
    'extraInfo': extraInfo,
  };

  factory StartBlock.fromJson(Map<String, dynamic> json) => StartBlock(
    owner: json['owner'] as String? ?? '',
    placeId: json['placeId'] as String?,
    prerequisites: json['prerequisites'] as String? ?? '',
    parameters: json['parameters'] as String? ?? '',
    variables: json['variables'] as String? ?? '',
    when: QuestWhen.fromJson(json['when'] as Map<String, dynamic>?),
    extraInfo: json['extraInfo'] as String? ?? '',
  );

  StartBlock copyWith({
    String? owner,
    String? placeId,
    String? prerequisites,
    String? parameters,
    String? variables,
    QuestWhen? when,
    String? extraInfo,
    bool clearPlaceId = false,
  }) =>
      StartBlock(
        owner: owner ?? this.owner,
        placeId: clearPlaceId ? null : (placeId ?? this.placeId),
        prerequisites: prerequisites ?? this.prerequisites,
        parameters: parameters ?? this.parameters,
        variables: variables ?? this.variables,
        when: when ?? this.when,
        extraInfo: extraInfo ?? this.extraInfo,
      );
}

class MediaRef {
  const MediaRef({required this.kind, required this.path});

  /// image | video
  final String kind;
  final String path;

  Map<String, dynamic> toJson() => {'kind': kind, 'path': path};

  factory MediaRef.fromJson(Map<String, dynamic> json) => MediaRef(
    kind: json['kind'] as String? ?? 'video',
    path: json['path'] as String? ?? '',
  );
}

class StepRewards {
  const StepRewards({
    this.minutes = 0,
    this.teleport,
    this.flags = const {},
    this.alex = const {},
    this.owner = const {},
    this.money,
    this.moneyBanner,
  });

  final int minutes;

  /// Room id, or the literal `up` (parent location).
  final String? teleport;
  final Map<String, dynamic> flags;
  final Map<String, num> alex;
  final Map<String, num> owner;
  final num? money;
  final String? moneyBanner;

  Map<String, dynamic> toJson() => {
    'minutes': minutes,
    'teleport': teleport,
    'flags': flags,
    'alex': alex,
    'owner': owner,
    'money': money,
    'moneyBanner': moneyBanner,
  };

  factory StepRewards.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const StepRewards();
    return StepRewards(
      minutes: (json['minutes'] as num?)?.toInt() ?? 0,
      teleport: json['teleport'] as String?,
      flags: Map<String, dynamic>.from(json['flags'] as Map? ?? const {}),
      alex: {
        for (final e in (json['alex'] as Map? ?? const {}).entries)
          e.key.toString(): e.value as num,
      },
      owner: {
        for (final e in (json['owner'] as Map? ?? const {}).entries)
          e.key.toString(): e.value as num,
      },
      money: json['money'] as num?,
      moneyBanner: json['moneyBanner'] as String?,
    );
  }

  StepRewards copyWith({
    int? minutes,
    String? teleport,
    Map<String, dynamic>? flags,
    Map<String, num>? alex,
    Map<String, num>? owner,
    num? money,
    String? moneyBanner,
    bool clearTeleport = false,
    bool clearMoney = false,
    bool clearMoneyBanner = false,
  }) =>
      StepRewards(
        minutes: minutes ?? this.minutes,
        teleport: clearTeleport ? null : (teleport ?? this.teleport),
        flags: flags ?? this.flags,
        alex: alex ?? this.alex,
        owner: owner ?? this.owner,
        money: clearMoney ? null : (money ?? this.money),
        moneyBanner:
            clearMoneyBanner ? null : (moneyBanner ?? this.moneyBanner),
      );
}

class QuestStep {
  const QuestStep({
    required this.key,
    required this.index,
    required this.tapLabel,
    this.dialog = '',
    this.bodyButtons = const [],
    this.media = const [],
    this.end,
  });

  /// e.g. step_01 / step_01.01
  final String key;

  /// Display index: 01 / 01.01
  final String index;

  /// Sacred: never replace with "Кнопка" on renumber/save.
  final String tapLabel;
  final String dialog;

  /// Independent from [tapLabel].
  final List<String> bodyButtons;
  final List<MediaRef> media;
  final StepRewards? end;

  Map<String, dynamic> toJson() => {
    'key': key,
    'index': index,
    'tapLabel': tapLabel,
    'dialog': dialog,
    'bodyButtons': bodyButtons,
    'media': [for (final m in media) m.toJson()],
    'end': end?.toJson(),
  };

  factory QuestStep.fromJson(Map<String, dynamic> json) => QuestStep(
    key: json['key'] as String? ?? '',
    index: json['index'] as String? ?? '',
    tapLabel: json['tapLabel'] as String? ?? '',
    dialog: json['dialog'] as String? ?? '',
    bodyButtons: [
      for (final b in json['bodyButtons'] as List? ?? const []) b.toString(),
    ],
    media: [
      for (final m in json['media'] as List? ?? const [])
        if (m is Map<String, dynamic>) MediaRef.fromJson(m),
    ],
    end: json['end'] == null
        ? null
        : StepRewards.fromJson(json['end'] as Map<String, dynamic>),
  );

  QuestStep copyWith({
    String? key,
    String? index,
    String? tapLabel,
    String? dialog,
    List<String>? bodyButtons,
    List<MediaRef>? media,
    StepRewards? end,
    bool clearEnd = false,
  }) =>
      QuestStep(
        key: key ?? this.key,
        index: index ?? this.index,
        tapLabel: tapLabel ?? this.tapLabel,
        dialog: dialog ?? this.dialog,
        bodyButtons: bodyButtons ?? this.bodyButtons,
        media: media ?? this.media,
        end: clearEnd ? null : (end ?? this.end),
      );
}

class QuestMeta {
  const QuestMeta({this.stub = false, this.notes = ''});

  final bool stub;
  final String notes;

  Map<String, dynamic> toJson() => {'stub': stub, 'notes': notes};

  factory QuestMeta.fromJson(Map<String, dynamic>? json) {
    if (json == null) return const QuestMeta();
    return QuestMeta(
      stub: json['stub'] == true,
      notes: json['notes'] as String? ?? '',
    );
  }
}

class QuestDocument {
  const QuestDocument({
    this.schemaVersion = kQuestSchemaVersion,
    required this.id,
    required this.title,
    required this.contentId,
    required this.ownerId,
    required this.start,
    this.steps = const [],
    this.meta = const QuestMeta(),
  });

  final int schemaVersion;
  final String id;
  final String title;
  final String contentId;
  final String ownerId;
  final StartBlock start;
  final List<QuestStep> steps;
  final QuestMeta meta;

  Map<String, dynamic> toJson() => {
    'schemaVersion': schemaVersion,
    'id': id,
    'title': title,
    'contentId': contentId,
    'ownerId': ownerId,
    'start': start.toJson(),
    'steps': [for (final s in steps) s.toJson()],
    'meta': meta.toJson(),
  };

  factory QuestDocument.fromJson(Map<String, dynamic> json) => QuestDocument(
    schemaVersion: (json['schemaVersion'] as num?)?.toInt() ?? kQuestSchemaVersion,
    id: json['id'] as String? ?? '',
    title: json['title'] as String? ?? '',
    contentId: json['contentId'] as String? ?? '',
    ownerId: json['ownerId'] as String? ?? '',
    start: StartBlock.fromJson(
      Map<String, dynamic>.from(json['start'] as Map? ?? const {}),
    ),
    steps: [
      for (final s in json['steps'] as List? ?? const [])
        if (s is Map<String, dynamic>) QuestStep.fromJson(s),
    ],
    meta: QuestMeta.fromJson(json['meta'] as Map<String, dynamic>?),
  );

  QuestDocument copyWith({
    int? schemaVersion,
    String? id,
    String? title,
    String? contentId,
    String? ownerId,
    StartBlock? start,
    List<QuestStep>? steps,
    QuestMeta? meta,
  }) =>
      QuestDocument(
        schemaVersion: schemaVersion ?? this.schemaVersion,
        id: id ?? this.id,
        title: title ?? this.title,
        contentId: contentId ?? this.contentId,
        ownerId: ownerId ?? this.ownerId,
        start: start ?? this.start,
        steps: steps ?? this.steps,
        meta: meta ?? this.meta,
      );
}
