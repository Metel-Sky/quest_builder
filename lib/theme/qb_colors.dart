import 'package:flutter/material.dart';

/// Colors aligned with Python QB `style.py`.
abstract final class QbColors {
  static const root = Color(0xFF1B1B1D);
  static const panel = Color(0xFF222328);
  static const panelBorder = Color(0xFF45464F);
  static const hover = Color(0xFF2A2B31);
  static const modeBtn = Color(0xFF2A2B30);
  static const modeBtnBorder = Color(0xFF3A3A42);
  static const modeBtnChecked = Color(0xFF3A3B42);
  static const text = Color(0xFFECECEC);
  static const textMuted = Color(0xFF8D8D96);
  static const textDim = Color(0xFFB8B8C0);
  static const canvas = Color(0xFF1B1B1D);
  static const accent = Color(0xFFD4B24A);
  static const gap = 5.0;
  static const radius = 8.0;
}

ThemeData qbTheme() {
  final base = ColorScheme.fromSeed(
    seedColor: QbColors.accent,
    brightness: Brightness.dark,
  );
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: QbColors.root,
    colorScheme: base.copyWith(
      surface: QbColors.panel,
      surfaceContainerHighest: QbColors.hover,
    ),
    dividerColor: QbColors.panelBorder,
    appBarTheme: const AppBarTheme(
      backgroundColor: QbColors.panel,
      foregroundColor: QbColors.text,
      elevation: 0,
      toolbarHeight: 34,
    ),
    chipTheme: ChipThemeData(
      backgroundColor: QbColors.modeBtn,
      selectedColor: QbColors.modeBtnChecked,
      labelStyle: const TextStyle(color: QbColors.text, fontSize: 12),
      side: const BorderSide(color: QbColors.modeBtnBorder),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
    ),
  );
}

BoxDecoration qbPanelCard({bool selected = false}) => BoxDecoration(
      color: QbColors.panel,
      borderRadius: BorderRadius.circular(QbColors.radius),
      border: Border.all(
        color: selected ? QbColors.accent.withValues(alpha: 0.5) : QbColors.panelBorder,
      ),
    );
