// The home screen at the largest Android font size (2.0x) on a 360 dp phone: the bottom bar
// labels used to overflow the 64 dp bar (audit 2026-12-31). A RenderFlex overflow fails the test.
import 'package:bagmitra/sync/sync_engine.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import '../features/home/home_seed.dart';
import '../features/plots/plots_screen_test.dart' show settle;
import '../helpers/pump_app.dart';

void main() {
  testWidgets('home and bottom bar fit at 2.0x font on 360 dp', (tester) async {
    tester.view.physicalSize = const Size(360 * 3, 800 * 3);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await pumpApp(
      tester,
      config: realConfig,
      syncStatus: const SyncStatus(connectivity: Connectivity.online),
      seed: seedHomeData,
    );
    await settle(tester);
    expect(tester.takeException(), isNull);
    await unmountApp(tester);
  });
}
