/// OTP verification — email/phone code entry (SRS §2.3).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/providers/providers.dart';
import '../data/auth_repository.dart';

final _authRepoProvider = Provider<AuthRepository>((ref) => AuthRepository(ref.watch(apiClientProvider)));

class VerifyScreen extends ConsumerStatefulWidget {
  const VerifyScreen({super.key, this.identifier = '', this.devOtp});

  final String identifier;
  final String? devOtp;

  @override
  ConsumerState<VerifyScreen> createState() => _VerifyScreenState();
}

class _VerifyScreenState extends ConsumerState<VerifyScreen> {
  final _code = TextEditingController();
  bool _busy = false;
  String? _error;

  Map<String, String> get _args =>
      (ModalRoute.of(context)?.settings.arguments as Map?)?.cast<String, String>() ??
      const {};

  String get _identifier =>
      widget.identifier.isNotEmpty ? widget.identifier : (_args['identifier'] ?? '');
  String? get _devOtp => widget.devOtp ?? _args['devOtp'];

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final repo = ref.read(_authRepoProvider);
      final tokens = await repo.verify(
        identifier: _identifier,
        code: _code.text.trim(),
        deviceId: 'phase1-device', // real device id from plugin in a later task
      );
      await ref.read(authStateProvider.notifier).signIn(
            accessToken: tokens.accessToken,
            refreshToken: tokens.refreshToken,
            userId: tokens.userId,
          );
      if (!mounted) return;
      context.go('/home');
    } catch (e) {
      setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Verify')),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Enter the 6-digit code sent to $_identifier'),
              if (_devOtp != null) ...[
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.secondaryContainer,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    'Dev code (no SMS provider yet): $_devOtp',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              ],
              const SizedBox(height: 16),
              TextField(
                controller: _code,
                decoration: const InputDecoration(labelText: 'Verification code'),
                keyboardType: TextInputType.number,
                maxLength: 6,
              ),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              ],
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _busy ? null : _submit,
                child: _busy
                    ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Text('Verify & continue'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
