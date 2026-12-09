/// People, HR & Payroll screen — Employees, Attendance, Leave Approvals & Payroll Runs (SRS §4.8).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase5_models.dart';
import '../../../core/theme/app_theme.dart';
import '../../phase5/data/phase5_repository.dart';

class HrScreen extends ConsumerStatefulWidget {
  const HrScreen({super.key});

  @override
  ConsumerState<HrScreen> createState() => _HrScreenState();
}

class _HrScreenState extends ConsumerState<HrScreen> {
  List<Employee> _employees = const [];
  List<LeaveRequestModel> _leaves = const [];
  List<PayrollRunModel> _payroll = const [];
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
      final res = await Future.wait([p5.listEmployees(), p5.listLeaves(), p5.listPayroll()]);
      if (!mounted) return;
      setState(() {
        _employees = res[0] as List<Employee>;
        _leaves = res[1] as List<LeaveRequestModel>;
        _payroll = res[2] as List<PayrollRunModel>;
        _loading = false;
      });
    } catch (e) {
      if (mounted) {
        setState(() => _loading = false);
        _snack('$e');
      }
    }
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _newEmployeeDialog() async {
    final nameCtrl = TextEditingController();
    final roleCtrl = TextEditingController();
    final salCtrl = TextEditingController(text: '35000');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Add Employee'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Full Name')),
            const SizedBox(height: 10),
            TextField(controller: roleCtrl, decoration: const InputDecoration(labelText: 'Job Role')),
            const SizedBox(height: 10),
            TextField(controller: salCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Base Salary')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok == true && nameCtrl.text.trim().isNotEmpty && roleCtrl.text.trim().isNotEmpty) {
      try {
        await ref.read(phase5RepoProvider).createEmployee(
              fullName: nameCtrl.text.trim(),
              jobRole: roleCtrl.text.trim(),
              baseSalary: double.tryParse(salCtrl.text) ?? 0,
            );
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _newLeaveDialog() async {
    if (_employees.isEmpty) {
      _snack('Add an employee first.');
      return;
    }
    var empId = _employees.first.id;
    final reasonCtrl = TextEditingController();
    final today = DateTime.now().toIso8601String().split('T').first;
    final startCtrl = TextEditingController(text: today);
    final endCtrl = TextEditingController(text: today);

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('Request Leave'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: empId,
                decoration: const InputDecoration(labelText: 'Employee'),
                items: [for (final e in _employees) DropdownMenuItem(value: e.id, child: Text(e.fullName))],
                onChanged: (v) => setS(() => empId = v ?? empId),
              ),
              const SizedBox(height: 10),
              TextField(controller: startCtrl, decoration: const InputDecoration(labelText: 'Start Date (YYYY-MM-DD)')),
              const SizedBox(height: 10),
              TextField(controller: endCtrl, decoration: const InputDecoration(labelText: 'End Date (YYYY-MM-DD)')),
              const SizedBox(height: 10),
              TextField(controller: reasonCtrl, decoration: const InputDecoration(labelText: 'Reason')),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Submit')),
          ],
        ),
      ),
    );
    if (ok == true && reasonCtrl.text.trim().isNotEmpty) {
      try {
        await ref.read(phase5RepoProvider).createLeave(
              employeeId: empId,
              startDate: startCtrl.text.trim(),
              endDate: endCtrl.text.trim(),
              reason: reasonCtrl.text.trim(),
            );
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  Future<void> _preparePayrollDialog() async {
    final now = DateTime.now();
    final labelCtrl = TextEditingController(text: '${now.year}-${now.month.toString().padLeft(2, '0')}');
    final start = DateTime(now.year, now.month, 1).toIso8601String().split('T').first;
    final end = now.toIso8601String().split('T').first;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Prepare Payroll Run'),
        content: TextField(controller: labelCtrl, decoration: const InputDecoration(labelText: 'Period Label')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Prepare')),
        ],
      ),
    );
    if (ok == true && labelCtrl.text.trim().isNotEmpty) {
      try {
        await ref.read(phase5RepoProvider).preparePayroll(
              periodLabel: labelCtrl.text.trim(),
              periodStart: start,
              periodEnd: end,
            );
        _load();
      } catch (e) {
        _snack('$e');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('People, HR & Payroll'),
          bottom: const TabBar(
            tabs: [
              Tab(text: 'Employees'),
              Tab(text: 'Leaves'),
              Tab(text: 'Payroll'),
            ],
          ),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () {
            showModalBottomSheet<void>(
              context: context,
              builder: (ctx) => SafeArea(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    ListTile(leading: const Icon(Icons.person_add), title: const Text('Add Employee'), onTap: () { Navigator.pop(ctx); _newEmployeeDialog(); }),
                    ListTile(leading: const Icon(Icons.event_busy), title: const Text('Request Leave'), onTap: () { Navigator.pop(ctx); _newLeaveDialog(); }),
                    ListTile(leading: const Icon(Icons.payments_outlined), title: const Text('Prepare Payroll Run'), onTap: () { Navigator.pop(ctx); _preparePayrollDialog(); }),
                  ],
                ),
              ),
            );
          },
          icon: const Icon(Icons.add),
          label: const Text('Add'),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : TabBarView(
                children: [
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _employees.isEmpty
                        ? const Center(child: Text('No employees yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _employees.length,
                            itemBuilder: (_, i) {
                              final e = _employees[i];
                              return Card(
                                child: ListTile(
                                  leading: const CircleAvatar(child: Icon(Icons.badge_outlined)),
                                  title: Text(e.fullName),
                                  subtitle: Text('${e.jobRole} · Base: ${e.baseSalary.toStringAsFixed(0)}'),
                                  trailing: OutlinedButton(
                                    onPressed: () async {
                                      try {
                                        await ref.read(phase5RepoProvider).recordAttendance(employeeId: e.id, status: 'present');
                                        _snack('Marked present for today');
                                      } catch (err) {
                                        _snack('$err');
                                      }
                                    },
                                    child: const Text('Mark Present'),
                                  ),
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _leaves.isEmpty
                        ? const Center(child: Text('No leave requests'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _leaves.length,
                            itemBuilder: (_, i) {
                              final lr = _leaves[i];
                              return Card(
                                child: ListTile(
                                  title: Text('${lr.leaveType} · ${lr.daysCount.toStringAsFixed(0)} day(s)'),
                                  subtitle: Text('${lr.startDate} → ${lr.endDate} · ${lr.reason} (${lr.status})'),
                                  trailing: lr.status == 'pending'
                                      ? Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            IconButton(
                                              icon: const Icon(Icons.close, color: AppColors.danger),
                                              onPressed: () async {
                                                await ref.read(phase5RepoProvider).decideLeave(lr.id, 'rejected');
                                                _load();
                                              },
                                            ),
                                            IconButton(
                                              icon: const Icon(Icons.check, color: AppColors.success),
                                              onPressed: () async {
                                                await ref.read(phase5RepoProvider).decideLeave(lr.id, 'approved');
                                                _load();
                                              },
                                            ),
                                          ],
                                        )
                                      : Text(lr.status),
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _payroll.isEmpty
                        ? const Center(child: Text('No payroll runs prepared'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _payroll.length,
                            itemBuilder: (_, i) {
                              final p = _payroll[i];
                              return Card(
                                child: ListTile(
                                  title: Text('${p.periodLabel} · Net ${p.currencyCode} ${p.totalNet.toStringAsFixed(2)}'),
                                  subtitle: Text('Status: ${p.status} · Gross: ${p.totalGross.toStringAsFixed(0)}'),
                                  trailing: Wrap(
                                    spacing: 6,
                                    children: [
                                      if (p.status == 'draft')
                                        OutlinedButton(
                                          onPressed: () async {
                                            try {
                                              await ref.read(phase5RepoProvider).approvePayroll(p.id);
                                              _load();
                                            } catch (e) {
                                              _snack('$e');
                                            }
                                          },
                                          child: const Text('Approve'),
                                        ),
                                      if (p.status == 'approved')
                                        FilledButton.tonal(
                                          onPressed: () async {
                                            try {
                                              await ref.read(phase5RepoProvider).payPayroll(p.id);
                                              _snack('Payroll paid & posted to GL');
                                              _load();
                                            } catch (e) {
                                              _snack('$e');
                                            }
                                          },
                                          child: const Text('Pay'),
                                        ),
                                    ],
                                  ),
                                ),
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
