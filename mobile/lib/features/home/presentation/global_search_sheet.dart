/// Global Search Sheet across permitted records (SRS §4.13).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/phase5_models.dart';
import '../../phase5/data/phase5_repository.dart';

class GlobalSearchSheet extends ConsumerStatefulWidget {
  const GlobalSearchSheet({super.key});

  @override
  ConsumerState<GlobalSearchSheet> createState() => _GlobalSearchSheetState();
}

class _GlobalSearchSheetState extends ConsumerState<GlobalSearchSheet> {
  final _ctrl = TextEditingController();
  List<GlobalSearchHit> _hits = const [];
  bool _searching = false;

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _search(String q) async {
    if (q.trim().isEmpty) {
      setState(() => _hits = const []);
      return;
    }
    setState(() => _searching = true);
    try {
      final res = await ref.read(phase5RepoProvider).search(q.trim());
      if (mounted) setState(() => _hits = res);
    } catch (_) {
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(context).viewInsets.bottom + 16),
        child: SizedBox(
          height: MediaQuery.of(context).size.height * 0.65,
          child: Column(
            children: [
              TextField(
                controller: _ctrl,
                autofocus: true,
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Search customers, products, invoices, suppliers, tasks…',
                ),
                onChanged: _search,
              ),
              const SizedBox(height: 12),
              if (_searching) const LinearProgressIndicator(),
              Expanded(
                child: _hits.isEmpty
                    ? Center(
                        child: Text(
                          _ctrl.text.trim().isEmpty ? 'Type to search across your business' : 'No matching records found',
                        ),
                      )
                    : ListView.builder(
                        itemCount: _hits.length,
                        itemBuilder: (_, i) {
                          final h = _hits[i];
                          return ListTile(
                            leading: Chip(label: Text(h.kind)),
                            title: Text(h.title),
                            subtitle: h.subtitle != null ? Text(h.subtitle!) : null,
                            trailing: const Icon(Icons.chevron_right),
                            onTap: () {
                              Navigator.pop(context);
                              context.push(h.route);
                            },
                          );
                        },
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
