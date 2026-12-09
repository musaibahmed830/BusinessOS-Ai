/// Onboarding welcome — language choice, sign in / register (SRS §2.3, §7.2).
library;

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_theme.dart';

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Spacer(),
              Icon(Icons.workspaces_outline, size: 72, color: AppColors.primary),
              const SizedBox(height: 16),
              Text(
                'BusinessOS AI',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineMedium,
              ),
              const SizedBox(height: 8),
              Text(
                'Your business, understood in one place.\n'
                'Sales, stock, money and your AI assistant.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodyLarge,
              ),
              const Spacer(),
              FilledButton(
                onPressed: () => context.push('/auth/register'),
                child: const Text('Create account'),
              ),
              const SizedBox(height: 12),
              OutlinedButton(
                onPressed: () => context.push('/auth/login'),
                child: const Text('Sign in'),
              ),
              const SizedBox(height: 8),
              Wrap(
                alignment: WrapAlignment.center,
                spacing: 12,
                children: [
                  TextButton(
                    onPressed: () => context.push('/legal?tab=0'),
                    child: const Text('Privacy Policy'),
                  ),
                  TextButton(
                    onPressed: () => context.push('/legal?tab=1'),
                    child: const Text('Terms of Service'),
                  ),
                ],
              ),
              Text(
                'English  ·  اردو',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: colors.outline),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
