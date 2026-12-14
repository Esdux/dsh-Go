#!/usr/bin/env python3
"""Re-applies this fork's local changes after syncing upstream.

Upstream ships the stock behaviour; three things here are ours and a merge would
otherwise overwrite them:

  * the island chip says 「吃白饭」 for the generic working states and never falls
    back to the chat title;
  * a keep-alive foreground service keeps a remote (SSH/relay) link alive while the
    app is in the background;
  * the composer can paste a picture straight off the system clipboard.

Idempotent: run it after every merge; a clean tree means nothing to do. Files a merge
deleted or replaced are restored from the first parent (the branch we merged into).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDITS = 0


def read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def write(path: Path, text: str) -> None:
    global EDITS
    # Bytes on purpose: text mode would turn LF into CRLF on a Windows host.
    path.write_bytes(text.encode('utf-8'))
    EDITS += 1


def restore(path: str) -> None:
    """A merge dropped one of our files: take it back from the previous commit."""
    target = ROOT / path
    if target.exists():
        return
    for rev in ('HEAD^1', 'HEAD~1'):
        done = subprocess.run(['git', 'checkout', rev, '--', path], cwd=ROOT,
                              capture_output=True, text=True)
        if done.returncode == 0 and target.exists():
            print(f'restored {path} from {rev}')
            return
    print(f'! {path} is missing and could not be restored', file=sys.stderr)


def insert_after(path: str, anchor: str, payload: str, marker: str) -> None:
    """Put payload right after the line holding anchor, unless marker is already present."""
    target = ROOT / path
    if not target.is_file():
        print(f'! {path} is missing', file=sys.stderr)
        return
    text = read(target)
    if marker in text:
        return
    at = text.find(anchor)
    if at < 0:
        print(f'! {path}: anchor not found: {anchor[:60]!r}', file=sys.stderr)
        return
    end = text.find('\n', at)
    write(target, text[:end + 1] + payload + text[end + 1:])


def replace_once(path: str, old: str, new: str) -> None:
    target = ROOT / path
    if not target.is_file():
        print(f'! {path} is missing', file=sys.stderr)
        return
    text = read(target)
    if new in text:
        return
    if old not in text:
        print(f'! {path}: pattern not found: {old[:60]!r}', file=sys.stderr)
        return
    write(target, text.replace(old, new, 1))


def patch_arb(path: str, values: dict[str, str]) -> None:
    target = ROOT / path
    if not target.is_file():
        print(f'! {path} is missing', file=sys.stderr)
        return
    text = read(target)
    changed = False
    for key, value in values.items():
        pattern = re.compile(r'("' + re.escape(key) + r'"\s*:\s*)"[^"]*"')
        text, hits = pattern.subn(lambda m, v=value: m.group(1) + '"' + v + '"', text)
        if hits:
            changed = True
    if changed:
        write(target, text)


# --- island chip ---------------------------------------------------------------

def replace_chip_words() -> None:
    """The accessor keeps the indent it has; only the expression changes."""
    target = ROOT / 'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/notify/LiveContent.kt'
    if not target.is_file():
        print('! LiveContent.kt is missing', file=sys.stderr)
        return
    text = read(target)
    match = re.search(r'(?m)^([ \t]*)val chipWords: String\? get\(\) = (.+)$', text)
    if match is None:
        print('! LiveContent.kt: chipWords accessor not found', file=sys.stderr)
        return
    if match.group(2).strip() == 'chip?.takeIf { it.isNotBlank() }':
        return
    write(target, text[:match.start(2)] + 'chip?.takeIf { it.isNotBlank() }' + text[match.end(2):])


def patch_chip() -> None:
    zh = {
        'liveChipThinking': '吃白饭',
        'liveChipWorking': '吃白饭',
        'liveChipJuggling': '吃白饭',
        'liveChipSweeping': '吃白饭',
    }
    en = {key: 'Eating plain rice' for key in zh}
    patch_arb('app/lib/l10n/parts/live_zh.arb', zh)
    patch_arb('app/lib/l10n/parts/live_en.arb', en)
    replace_chip_words()


def insert_arb_key(path: str, after_key: str, key: str, value: str) -> None:
    """Add a key right after another one; the merge only rewrites values it owns."""
    target = ROOT / path
    if not target.is_file():
        print(f'! {path} is missing', file=sys.stderr)
        return
    text = read(target)
    if f'"{key}"' in text:
        return
    match = re.search(r'(?m)^\s*"' + re.escape(after_key) + r'"\s*:\s*"[^"]*",?[ \t]*$', text)
    if match is None:
        print(f'! {path}: key {after_key} not found', file=sys.stderr)
        return
    end = text.find('\n', match.end())
    write(target, text[:end + 1] + f'  "{key}": "{value}",\n' + text[end + 1:])


def patch_reconnect_chip() -> None:
    """A remote link on its way back says 「重连…」 on the island instead of the mood."""
    insert_arb_key('app/lib/l10n/parts/live_zh.arb', 'liveChipFailed', 'liveChipReconnect', '重连')
    insert_arb_key('app/lib/l10n/parts/live_en.arb', 'liveChipFailed', 'liveChipReconnect', 'Reconnecting')
    insert_after('app/lib/notify/live_activity.dart', '  bool showFailed = true,',
                 '  bool reconnecting = false,\n', 'bool reconnecting = false,')
    replace_once('app/lib/notify/live_activity.dart', '    chip: chip,',
                 '    chip: reconnecting ? l10n.liveChipReconnect : chip,')
    insert_after('app/lib/state/live_activity_state.dart', "import 'notify_state.dart';",
                 "import '../remote/link_status.dart' show HostLinkPhase;\n"
                 "import 'connection_state.dart' show hostLinkStatusProvider;\n"
                 "import 'hosts_state.dart' show activeHostProvider;\n",
                 "import 'connection_state.dart'")
    insert_after('app/lib/state/live_activity_state.dart',
                 '  final prefs = ref.watch(notifyPrefsProvider);',
                 '  final host = ref.watch(activeHostProvider);\n'
                 '  final link = host.isLocal ? null : ref.watch(hostLinkStatusProvider(host)).value;\n',
                 "import 'connection_state.dart'")
    insert_after('app/lib/state/live_activity_state.dart',
                 '    showFailed: prefs.failed,',
                 '    reconnecting: link?.phase == HostLinkPhase.reconnecting,\n',
                 'reconnecting: link?.phase')


def patch_approval_reason() -> None:
    """The approval card shows the host's reason whole instead of clipping it."""
    replace_once(
        'app/lib/ui/chat/widgets/approval_card.dart',
        "                  reason,\n                  maxLines: 3,\n                  overflow: TextOverflow.ellipsis,\n",
        "                  reason,\n",
    )


def patch_launch_no_wait() -> None:
    """The app shows as soon as it is ready: no 4.3 s launch motion to sit through."""
    replace_once(
        'app/lib/launch/launch_state.dart',
        '  bool get _coldHold => !_skipped && !_reduced;',
        '  bool get _coldHold => false;',
    )


def patch_launch_fade() -> None:
    """No launch cross-fade: the splash goes as soon as the frame is ready."""
    replace_once(
        'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/launch/LaunchScreen.kt',
        'private const val FADE_MS = 160L',
        'private const val FADE_MS = 0L',
    )


# --- remote link keep-alive ----------------------------------------------------

KEEPALIVE_SERVICE = 'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/remote/LinkKeepAliveService.kt'
KEEPALIVE_DART = 'app/lib/remote/link_keepalive.dart'
KEEPALIVE_STRINGS = [
    'app/android/app/src/main/res/values/link_keepalive_strings.xml',
    'app/android/app/src/main/res/values-zh/link_keepalive_strings.xml',
]


def patch_keepalive() -> None:
    for path in [KEEPALIVE_SERVICE, KEEPALIVE_DART, *KEEPALIVE_STRINGS]:
        restore(path)
    insert_after(
        'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/runtime/RuntimePlugin.kt',
        'import android.provider.Settings',
        'import io.github.ccch1mneyyy.dsh_app.remote.LinkKeepAliveService\n',
        'remote.LinkKeepAliveService',
    )
    insert_after(
        'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/runtime/RuntimePlugin.kt',
        '        when (call.method) {',
        '''            "startLinkKeepAlive" -> {
                try {
                    LinkKeepAliveService.start(appContext)
                    result.success(true)
                } catch (_: Exception) {
                    result.success(false)
                }
            }
            "stopLinkKeepAlive" -> {
                LinkKeepAliveService.stop(appContext)
                result.success(true)
            }
''',
        'startLinkKeepAlive',
    )
    insert_after(
        'app/android/app/src/main/AndroidManifest.xml',
        "<!-- Keeps the floating pet's process up when only remote hosts are used",
        '''        <!-- Keeps a remote host link alive in the background (remote/LinkKeepAliveService.kt). -->
        <service
            android:name=".remote.LinkKeepAliveService"
            android:exported="false"
            android:foregroundServiceType="specialUse">
            <property
                android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
                android:value="Keeps the user's remote agent session connected in the background" />
        </service>

        <!-- Keeps the floating pet's process up when only remote hosts are used (pet/PetOverlayService.kt). -->
''',
        'remote.LinkKeepAliveService',
    )
    insert_after(
        'app/lib/runtime/runtime_bridge.dart',
        "  Future<void> clearFailure() => _methods.invokeMethod<void>('clearFailure');",
        '''
  /// Keeps the process up while a remote host is connected and the app is in the
  /// background (Android only). False when the system refused the start.
  Future<bool> startLinkKeepAlive() async =>
      await _methods.invokeMethod<bool>('startLinkKeepAlive') ?? false;

  Future<void> stopLinkKeepAlive() => _methods.invokeMethod<void>('stopLinkKeepAlive');
''',
        'startLinkKeepAlive',
    )
    insert_after(
        'app/lib/ui/notify/background_net_host.dart',
        "import '../../runtime/background_net.dart';",
        "import '../../remote/link_keepalive.dart';\n",
        'link_keepalive.dart',
    )
    insert_after(
        'app/lib/ui/notify/background_net_host.dart',
        '    super.initState();',
        '    ref.read(linkKeepAliveProvider);\n',
        'linkKeepAliveProvider',
    )


# --- paste a picture from the clipboard ---------------------------------------

# --- paste a picture from the clipboard ---------------------------------------

PASTED_IMAGE_DART = '''// Clipboard pictures Flutter cannot decode itself (BMP, HEIC, AVIF, TIFF) are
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
'''

PASTED_IMAGE_KT = '''package io.github.ccch1mneyyy.dsh_app.clipboard

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import java.io.ByteArrayOutputStream

/** Formats Flutter cannot decode itself (HEIC, AVIF, TIFF, some BMP) become PNG. */
object ImageTranscoder {
    fun toPng(bytes: ByteArray): ByteArray? = try {
        val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
        val out = ByteArrayOutputStream()
        val ok = bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
        bitmap.recycle()
        if (ok) out.toByteArray() else null
    } catch (_: Throwable) {
        null
    }
}
'''


def patch_paste_image() -> None:
    """The clipboard can paste any everyday picture (PNG, JPEG, GIF, WebP, BMP,
    HEIC, AVIF, TIFF): the field accepts every image type, and formats the chat
    does not take inline are decoded to PNG on their way to the tray."""
    for path, body in (
        ('app/lib/clipboard/image_transcode.dart', PASTED_IMAGE_DART),
        ('app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/clipboard/ImageTranscoder.kt', PASTED_IMAGE_KT),
    ):
        target = ROOT / path
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        write(target, body)
    replace_once(
        'app/lib/ui/chat/composer.dart',
        "                      allowedMimeTypes: const ['image/png', 'image/jpeg', 'image/gif', 'image/webp'],",
        "                      allowedMimeTypes: const ['image/*'],",
    )
    insert_after(
        'app/lib/ui/chat/chat_screen.dart',
        "import '../../state/attachments.dart';",
        "import '../../clipboard/image_transcode.dart';\n",
        'image_transcode.dart',
    )
    insert_after(
        'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/runtime/RuntimePlugin.kt',
        'import io.github.ccch1mneyyy.dsh_app.remote.LinkKeepAliveService',
        'import io.github.ccch1mneyyy.dsh_app.clipboard.ImageTranscoder\n',
        'clipboard.ImageTranscoder',
    )
    insert_after(
        'app/android/app/src/main/kotlin/io/github/ccch1mneyyy/dsh_app/runtime/RuntimePlugin.kt',
        '        when (call.method) {',
        '''            "imageToPng" -> {
                val bytes = call.argument<ByteArray>("bytes")
                result.success(if (bytes == null) null else ImageTranscoder.toPng(bytes))
            }
''',
        'imageToPng',
    )
    replace_once(
        'app/lib/ui/chat/chat_screen.dart',
        '''  /// An image from the keyboard (screenshot, sticker): into the tray, not sent.
  void _pasteContent(KeyboardInsertedContent content) {
    final data = content.data;
    if (data == null || data.isEmpty) {
      _toast(appL10n.chatReadImageFailed);
      return;
    }
    final extension = switch (inlineImageType(data)) {
      'image/jpeg' => 'jpg',
      'image/gif' => 'gif',
      'image/webp' => 'webp',
      _ => 'png',
    };
    _addDrafts([DraftAttachment.sniff('${appL10n.fileImageName}.$extension', data)]);
  }''',
        '''  /// An image from the keyboard or the system clipboard: into the tray, not sent.
  void _pasteContent(KeyboardInsertedContent content) {
    final data = content.data;
    if (data == null || data.isEmpty) {
      _toast(appL10n.chatReadImageFailed);
      return;
    }
    unawaited(_pasteImageBytes(data));
  }

  /// BMP, HEIC, AVIF and TIFF are decoded first: the chat takes PNG, JPEG, GIF
  /// and WebP inline.
  Future<void> _pasteImageBytes(Uint8List data) async {
    var bytes = data;
    var type = inlineImageType(bytes);
    if (type == null) {
      final png = await transcodeToPng(bytes);
      if (!mounted) return;
      if (png == null) {
        _toast(appL10n.chatReadImageFailed);
        return;
      }
      bytes = png;
      type = 'image/png';
    }
    final extension = switch (type) {
      'image/jpeg' => 'jpg',
      'image/gif' => 'gif',
      'image/webp' => 'webp',
      _ => 'png',
    };
    _addDrafts([DraftAttachment.sniff('${appL10n.fileImageName}.$extension', bytes)]);
  }''',
    )


def main() -> int:
    patch_chip()
    patch_reconnect_chip()
    patch_approval_reason()
    patch_launch_fade()
    patch_launch_no_wait()
    patch_keepalive()
    patch_paste_image()
    print(f'local patches: {EDITS} edit(s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
