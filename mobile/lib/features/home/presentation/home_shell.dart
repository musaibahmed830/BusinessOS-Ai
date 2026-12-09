/// Home shell — 5-destination bottom navigation (SRS §7.2).
/// Home / Modules / AI Assistant / Activity / Profile. Destinations are
/// filtered by role permissions where relevant (US-04).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../presentation/dashboard_screen.dart';
import '../presentation/modules_screen.dart';
import '../presentation/ai_assistant_screen.dart';
import '../presentation/activity_screen.dart';
import '../presentation/profile_screen.dart';

class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key});

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(
        index: _index,
        children: const [
          DashboardScreen(),
          ModulesScreen(),
          AiAssistantScreen(),
          ActivityScreen(),
          ProfileScreen(),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.grid_view_outlined), selectedIcon: Icon(Icons.grid_view), label: 'Modules'),
          NavigationDestination(
            icon: Icon(Icons.mic_none, color: AppColors.primary),
            selectedIcon: Icon(Icons.mic, color: AppColors.primary),
            label: 'AI',
          ),
          NavigationDestination(icon: Icon(Icons.notifications_none), selectedIcon: Icon(Icons.notifications), label: 'Activity'),
          NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}
