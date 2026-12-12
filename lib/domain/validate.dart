import 'models.dart';
import 'slugs.dart';

enum IssueSeverity { error, warning }

class ValidationIssue {
  const ValidationIssue(this.severity, this.code, this.message);

  final IssueSeverity severity;
  final String code;
  final String message;
}

class ValidationReport {
  ValidationReport(this.issues);

  final List<ValidationIssue> issues;

  bool get hasErrors =>
      issues.any((i) => i.severity == IssueSeverity.error);

  List<ValidationIssue> get errors => [
    for (final i in issues)
      if (i.severity == IssueSeverity.error) i,
  ];
}

ValidationReport validateQuest(QuestDocument doc) {
  final issues = <ValidationIssue>[];

  if (doc.id.isEmpty || looksLikeDirtyId(doc.id)) {
    issues.add(
      const ValidationIssue(
        IssueSeverity.error,
        'dirty_id',
        'Quest id must be a plain slug (no HTML, no absolute paths).',
      ),
    );
  }
  if (doc.contentId.isEmpty || looksLikeDirtyId(doc.contentId)) {
    issues.add(
      const ValidationIssue(
        IssueSeverity.error,
        'dirty_content_id',
        'contentId must be a plain id (e.g. cherieAnimator_01).',
      ),
    );
  }
  if (doc.ownerId.isEmpty) {
    issues.add(
      const ValidationIssue(
        IssueSeverity.error,
        'missing_owner',
        'ownerId is required.',
      ),
    );
  }
  if (doc.start.owner.trim().isEmpty) {
    issues.add(
      const ValidationIssue(
        IssueSeverity.warning,
        'empty_start_owner',
        'Start.owner is empty.',
      ),
    );
  }

  for (final step in doc.steps) {
    if (step.tapLabel.trim().isEmpty) {
      issues.add(
        ValidationIssue(
          IssueSeverity.warning,
          'empty_tap',
          'Step ${step.key} has empty tapLabel.',
        ),
      );
    }
    if (step.tapLabel.trim() == 'Кнопка' || step.tapLabel.trim() == 'Button') {
      issues.add(
        ValidationIssue(
          IssueSeverity.warning,
          'stub_button',
          'Step ${step.key} tapLabel looks like a stub (“Кнопка”).',
        ),
      );
    }
    for (final m in step.media) {
      if (m.path.contains(':\\') ||
          m.path.startsWith('/Users/') ||
          m.path.startsWith('C:')) {
        issues.add(
          ValidationIssue(
            IssueSeverity.error,
            'absolute_media',
            'Step ${step.key} media path must be relative: ${m.path}',
          ),
        );
      }
    }
  }

  final keys = doc.steps.map((s) => s.key).toList();
  final dup = <String>{};
  for (final k in keys) {
    if (!dup.add(k)) {
      issues.add(
        ValidationIssue(
          IssueSeverity.error,
          'duplicate_step_key',
          'Duplicate step key: $k',
        ),
      );
    }
  }

  return ValidationReport(issues);
}
