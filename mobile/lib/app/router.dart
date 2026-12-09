/// Declarative routing with guarded routes (SRS §8.1 — go_router).
///
/// - /welcome, /auth/* → onboarding & auth (when signed out)
/// - /home → dashboard shell (requires signed in)
/// - Business setup wizard is reachable from the shell when the user has
///   no active business.
library;

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/providers/providers.dart';
import '../features/auth/presentation/welcome_screen.dart';
import '../features/auth/presentation/login_screen.dart';
import '../features/auth/presentation/register_screen.dart';
import '../features/auth/presentation/verify_screen.dart';
import '../features/home/presentation/home_shell.dart';
import '../features/inventory/presentation/inventory_screen.dart';
import '../features/crm/presentation/customers_screen.dart';
import '../features/finance/presentation/finance_screen.dart';
import '../features/hr/presentation/hr_screen.dart';
import '../features/legal/presentation/legal_screen.dart';
import '../features/purchases/presentation/purchases_screen.dart';
import '../features/sales/presentation/invoices_screen.dart';
import '../features/sales/presentation/pos_screen.dart';
import '../features/tasks/presentation/tasks_screen.dart';
import '../features/tenancy/presentation/business_setup_screen.dart';

final routerProvider = Provider<GoRouter>((ref) {
  return GoRouter(
    initialLocation: '/welcome',
    refreshListenable: _AuthRefreshListenable(ref),
    redirect: (context, state) {
      final status = ref.read(authStateProvider).status;
      final loggedIn = status == AuthStatus.signedIn;
      final onAuthPath =
          state.matchedLocation.startsWith('/welcome') ||
          state.matchedLocation.startsWith('/auth');
      final isLegal = state.matchedLocation == '/legal';

      if (!loggedIn && !onAuthPath && !isLegal) return '/welcome';
      if (loggedIn && onAuthPath) return '/home';
      return null;
    },
    routes: [
      GoRoute(path: '/welcome', builder: (_, __) => const WelcomeScreen()),
      GoRoute(
        path: '/legal',
        builder: (_, state) {
          final tab = int.tryParse(state.uri.queryParameters['tab'] ?? '0') ?? 0;
          return LegalScreen(initialTab: tab);
        },
      ),
      GoRoute(path: '/auth/login', builder: (_, __) => const LoginScreen()),
      GoRoute(path: '/auth/register', builder: (_, __) => const RegisterScreen()),
      GoRoute(
        path: '/auth/verify',
        builder: (_, state) {
          final extra = state.extra;
          if (extra is String) {
            return VerifyScreen(identifier: extra);
          }
          if (extra is Map) {
            return VerifyScreen(
              identifier: extra['identifier'] as String? ?? '',
              devOtp: extra['devOtp'] as String?,
            );
          }
          return const VerifyScreen();
        },
      ),
      GoRoute(path: '/home', builder: (_, __) => const HomeShell()),
      GoRoute(path: '/setup/business', builder: (_, __) => const BusinessSetupScreen()),
      GoRoute(path: '/inventory', builder: (_, __) => const InventoryScreen()),
      GoRoute(path: '/customers', builder: (_, __) => const CustomersScreen()),
      GoRoute(path: '/finance', builder: (_, __) => const FinanceScreen()),
      GoRoute(path: '/purchases', builder: (_, __) => const PurchasesScreen()),
      GoRoute(path: '/hr', builder: (_, __) => const HrScreen()),
      GoRoute(path: '/tasks', builder: (_, __) => const TasksScreen()),
      GoRoute(path: '/sales/pos', builder: (_, __) => const PosScreen()),
      GoRoute(path: '/sales/invoices', builder: (_, __) => const InvoicesScreen()),
      GoRoute(
        path: '/sales/invoices/:id',
        builder: (_, state) => InvoiceDetailScreen(invoiceId: state.pathParameters['id']!),
      ),
    ],
  );
});

/// Listens to auth state changes so the router redirect re-evaluates.
class _AuthRefreshListenable extends ChangeNotifier {
  _AuthRefreshListenable(this._ref) {
    _ref.listen<AuthState>(authStateProvider, (_, __) => notifyListeners());
  }

  final Ref _ref;
}
