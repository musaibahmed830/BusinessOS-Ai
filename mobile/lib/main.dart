import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app/businessos_app.dart';
import 'core/providers/providers.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  final container = ProviderContainer();
  // Pre-load auth/business state before showing the UI (§8.3)
  await container.read(authStateProvider.notifier).init();
  await container.read(activeBusinessProvider.notifier).init();

  runApp(UncontrolledProviderScope(container: container, child: const BusinessOsApp()));
}
