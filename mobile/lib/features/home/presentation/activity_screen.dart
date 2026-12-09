/// Activity & Approvals — Unified Approvals Inbox & Business Audit Trail (SRS §4.9, §7.2).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase5_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../finance/data/finance_repository.dart';
import '../../phase5/data/phase5_repository.dart';
import '../../tenancy/data/tenancy_repository.dart';

final _tenancyRepoProvider = Provider<TenancyRepository>((ref) => TenancyRepository(ref.watch(apiClientProvider)));
final _financeRepoProvider = Provider<FinanceRepository>((ref) => FinanceRepository(ref.watch(apiClientProvider)));

class ActivityScreen extends ConsumerStatefulWidget {
  const ActivityScreen({super.key});

  @override
  ConsumerState<ActivityScreen> createState() => _ActivityScreenState();
}

class _ActivityScreenState extends ConsumerState<ActivityScreen> {
  List<ApprovalItem> _approvals = const [];
  List<Map<String, dynamic>> _audit = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final p5 = ref.read(phase5RepoProvider);
      final approvals = await p5.listApprovals();
      final bizId = ref.read(activeBusinessProvider);
      var audit = const <Map<String, dynamic>>[];
      if (bizId != null) {
        try {
          audit = await ref.read(_tenancyRepoProvider).listAudit(bizId);
        } catch (_) {}
      }
      if (!mounted) return;
      setState(() {
        _approvals = approvals;
        _audit = audit;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _decide(ApprovalItem item, bool approve) async {
    try {
      final p5 = ref.read(phase5RepoProvider);
      if (item.entityType == 'purchase_order' && approve) {
        await p5.approveOrder(item.entityId);
      } else if (item.entityType == 'leave_request') {
        await p5.decideLeave(item.entityId, approve ? 'approved' : 'rejected');
      } else if (item.entityType == 'payroll_run' && approve) {
        await p5.approvePayroll(item.entityId);
      } else if (item.entityType == 'journal_entry' && approve) {
        await ref.read(_financeRepoProvider).postJournal(item.entityId);
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${item.title} ${approve ? 'approved' : 'rejected'}')),
      );
      _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Activity & Approvals'),
          bottom: TabBar(
            tabs: [
              Tab(text: 'Approvals (${_approvals.length})'),
              const Tab(text: 'Audit Feed'),
            ],
          ),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : TabBarView(
                children: [
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _approvals.isEmpty
                        ? ListView(
                            children: const [
                              SizedBox(height: 80),
                              Icon(Icons.check_circle_outline, size: 56, color: AppColors.success),
                              SizedBox(height: 12),
                              Center(child: Text('No pending approvals')),
                            ],
                          )
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _approvals.length,
                            itemBuilder: (_, i) {
                              final item = _approvals[i];
                              return Card(
                                child: ListTile(
                                  leading: const CircleAvatar(child: Icon(Icons.pending_actions)),
                                  title: Text(item.title),
                                  subtitle: Text(item.subtitle),
                                  trailing: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      if (item.entityType == 'leave_request')
                                        IconButton(
                                          tooltip: 'Reject',
                                          icon: const Icon(Icons.close, color: AppColors.danger),
                                          onPressed: () => _decide(item, false),
                                        ),
                                      FilledButton.tonal(
                                        onPressed: () => _decide(item, true),
                                        child: const Text('Approve'),
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _audit.isEmpty
                        ? ListView(
                            children: const [
                              SizedBox(height: 80),
                              Icon(Icons.notifications_none, size: 56, color: Colors.grey),
                              SizedBox(height: 12),
                              Center(child: Text('No activity events recorded yet')),
                            ],
                          )
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _audit.length,
                            itemBuilder: (_, i) {
                              final e = _audit[i];
                              return ListTile(
                                leading: const Icon(Icons.verified_outlined),
                                title: Text(e['action']?.toString() ?? ''),
                                subtitle: Text('${e['entity_type'] ?? ''} · ${e['created_at'] ?? ''}'),
                              );
                            },
                          ),
                  ),
                ],
              ),
      ),
    );
  }
}
