import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/legacy/html_plain.dart';

void main() {
  test('plainText does not leave stray > from <p> tags', () {
    expect(plainText('<p><b>owner:</b> Cherie</p>'), 'owner: Cherie');
    expect(
      plainText(
        '<p><span style="color:#529CCA;"><b>Кнопки:</b></span> **Йти**</p>',
      ),
      'Кнопки: **Йти**',
    );
    expect(
      plainText(
        '<p><b style="color: rgb(61, 207, 90);">Діалог:</b> привіт</p>',
      ),
      'Діалог: привіт',
    );
  });
}
