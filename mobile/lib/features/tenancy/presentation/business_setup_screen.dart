/// Business creation wizard (SRS §2.3: profile → industry → branch → invite).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/providers/providers.dart';
import '../data/tenancy_repository.dart';

final _tenancyRepoProvider = Provider<TenancyRepository>((ref) => TenancyRepository(ref.watch(apiClientProvider)));

const _industries = [
  ('retail', 'Retail / General Store', Icons.storefront),
  ('wholesale', 'Wholesale / Distribution', Icons.inventory_2),
  ('restaurant', 'Restaurant / Cafe', Icons.restaurant),
  ('clinic', 'Clinic / Doctor Practice', Icons.local_hospital),
];

class BusinessSetupScreen extends ConsumerStatefulWidget {
  const BusinessSetupScreen({super.key});

  @override
  ConsumerState<BusinessSetupScreen> createState() => _BusinessSetupScreenState();
}

class _BusinessSetupScreenState extends ConsumerState<BusinessSetupScreen> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _currency = TextEditingController(text: 'PKR');
  final _timezone = TextEditingController(text: 'Asia/Karachi');
  String _country = 'PK';
  final Set<String> _selectedIndustries = {};
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _currency.dispose();
    _timezone.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final repo = ref.read(_tenancyRepoProvider);
      final business = await repo.createBusiness(
        name: _name.text.trim(),
        country: _country,
        currencyCode: _currency.text.trim().toUpperCase(),
        timezone: _timezone.text.trim(),
        language: 'en',
        industryKeys: _selectedIndustries.toList(),
      );
      await ref.read(activeBusinessProvider.notifier).set(business.id);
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
      appBar: AppBar(title: const Text('Set up your business')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextFormField(
                  controller: _name,
                  decoration: const InputDecoration(labelText: 'Business name'),
                  validator: (v) => (v == null || v.trim().isEmpty) ? 'Enter a name' : null,
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  value: _country,
                  decoration: const InputDecoration(labelText: 'Country'),
                  items: const [DropdownMenuItem(value: 'PK', child: Text('Pakistan'))],
                  onChanged: (v) => setState(() => _country = v ?? 'PK'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _currency,
                        decoration: const InputDecoration(labelText: 'Currency'),
                        validator: (v) => (v == null || v.trim().length != 3) ? '3-letter code' : null,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextFormField(
                        controller: _timezone,
                        decoration: const InputDecoration(labelText: 'Timezone'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                Text('Business type', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final (key, label, icon) in _industries)
                      FilterChip(
                        label: Text(label),
                        avatar: Icon(icon, size: 18),
                        selected: _selectedIndustries.contains(key),
                        onSelected: (sel) => setState(() {
                          if (sel) {
                            _selectedIndustries.add(key);
                          } else {
                            _selectedIndustries.remove(key);
                          }
                        }),
                      ),
                  ],
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                ],
                const SizedBox(height: 24),
                FilledButton(
                  onPressed: _busy ? null : _submit,
                  child: _busy
                      ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Text('Create business'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
