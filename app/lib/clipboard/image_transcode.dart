// Clipboard pictures Flutter cannot decode itself (BMP, HEIC, AVIF, TIFF) are
// decoded by the platform and come back as PNG, the format the chat takes inline.

import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/services.dart';

const _channel = MethodChannel('dsh/runtime');

/// [bytes] as PNG, or null when neither Flutter nor the platform can decode it.
Future<Uint8List?> transcodeToPng(Uint8List bytes) async {
  final viaFlutter = await _decodeWithFlutter(bytes);
  if (viaFlutter != null) return viaFlutter;
  try {
    return await _channel.invokeMethod<Uint8List>('imageToPng', {'bytes': bytes});
  } catch (_) {
    return null;
  }
}

Future<Uint8List?> _decodeWithFlutter(Uint8List bytes) async {
  try {
    final codec = await ui.instantiateImageCodec(bytes);
    final frame = await codec.getNextFrame();
    final data = await frame.image.toByteData(format: ui.ImageByteFormat.png);
    frame.image.dispose();
    codec.dispose();
    return data?.buffer.asUint8List();
  } catch (_) {
    return null;
  }
}
