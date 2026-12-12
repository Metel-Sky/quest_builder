import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/domain/slugs.dart';

void main() {
  test('slugify strips HTML and style junk', () {
    const dirty =
        'span style= color rgb(46, 196, 182); Івент (ГГ робтить масаж) span';
    final s = slugify(dirty);
    expect(s.contains('span'), isFalse);
    expect(s.contains('rgb'), isFalse);
    expect(s.contains('<'), isFalse);
    expect(s.isNotEmpty, isTrue);
  });

  test('folderIdFromTitle keeps numeric prefix', () {
    expect(folderIdFromTitle('01 Animator'), '01_animator');
    expect(folderIdFromTitle('02 Особистий масажист'), startsWith('02_'));
  });

  test('buildContentId does not double owner', () {
    final id = buildContentId(
      ownerId: 'cherie',
      questTitle: '01 animator',
      ordinal: 1,
    );
    expect(id, 'cherieAnimator_01');
    expect(id.contains('cherieCherie'), isFalse);
  });

  test('looksLikeDirtyId catches absolute paths and HTML', () {
    expect(looksLikeDirtyId('01_animator'), isFalse);
    expect(looksLikeDirtyId(r'C:\Users\djkif\Desktop\x'), isTrue);
    expect(looksLikeDirtyId('/Users/haron/x'), isTrue);
    expect(
      looksLikeDirtyId('<span style="color:red">Івент</span>'),
      isTrue,
    );
  });
}
