/// Finance & Reporting screen — Expenses, Journals, Accounts/Bank & Reports (SRS §4.6, §4.11).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase3_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../tenancy/data/tenancy_repository.dart';
import '../data/finance_repository.dart';

final _finRepoProvider = Provider<FinanceRepository>(
  (ref) => FinanceRepository(ref.watch(apiClientProvider)),
);
final _tenancyRepoProvider = Provider<TenancyRepository>(
  (ref) => TenancyRepository(ref.watch(apiClientProvider)),
);

String _todayIso() => DateTime.now().toIso8601String().substring(0, 10);

class FinanceScreen extends ConsumerStatefulWidget {
  const FinanceScreen({super.key});

  @override
  ConsumerState<FinanceScreen> createState() => _FinanceScreenState();
}

class _FinanceScreenState extends ConsumerState<FinanceScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 4, vsync: this);
  bool _loading = true;
  String? _error;

  List<GlAccount> _accounts = const [];
  List<BankAccountModel> _banks = const [];
  List<FiscalPeriod> _periods = const [];
  List<JournalEntryModel> _journals = const [];
  List<ExpenseModel> _expenses = const [];
  List<BankTransactionModel> _bankTxs = const [];

  ProfitAndLossModel? _pnl;
  BalanceSheetModel? _bs;
  TrialBalanceModel? _tb;
  CashFlowModel? _cf;
  ReceivablesAgeingModel? _ar;
  int _reportIndex = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      var bizId = ref.read(activeBusinessProvider);
      if (bizId == null) {
        final list = await ref.read(_tenancyRepoProvider).myBusinesses();
        if (list.isNotEmpty) {
          bizId = list.first.business.id;
          await ref.read(activeBusinessProvider.notifier).set(bizId);
        }
      }
      if (bizId == null) throw StateError('Create or select a business first');

      final fin = ref.read(_finRepoProvider);
      final results = await Future.wait([
        fin.accounts(),
        fin.bankAccounts(),
        fin.periods(),
        fin.journals(),
        fin.expenses(),
        fin.bankTransactions(),
        fin.profitAndLoss(),
        fin.balanceSheet(),
        fin.trialBalance(),
        fin.cashFlow(),
        fin.receivablesAgeing(),
      ]);

      _accounts = results[0] as List<GlAccount>;
      _banks = results[1] as List<BankAccountModel>;
      _periods = results[2] as List<FiscalPeriod>;
      _journals = results[3] as List<JournalEntryModel>;
      _expenses = results[4] as List<ExpenseModel>;
      _bankTxs = results[5] as List<BankTransactionModel>;
      _pnl = results[6] as ProfitAndLossModel;
      _bs = results[7] as BalanceSheetModel;
      _tb = results[8] as TrialBalanceModel;
      _cf = results[9] as CashFlowModel;
      _ar = results[10] as ReceivablesAgeingModel;
    } catch (e) {
      _error = '$e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _accountLabel(String id) {
    final acc = _accounts.where((a) => a.id == id).firstOrNull;
    return acc == null ? id : '${acc.code} · ${acc.name}';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Finance & Reports'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _load),
        ],
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          tabs: const [
            Tab(text: 'Expenses'),
            Tab(text: 'Journals'),
            Tab(text: 'Accounts & Bank'),
            Tab(text: 'Reports'),
          ],
        ),
      ),
      floatingActionButton: AnimatedBuilder(
        animation: _tabs,
        builder: (_, __) {
          if (_loading || _tabs.index == 3) return const SizedBox.shrink();
          return FloatingActionButton.extended(
            onPressed: _onFab,
            icon: const Icon(Icons.add),
            label: Text(switch (_tabs.index) {
              0 => 'Record expense',
              1 => 'New journal',
              _ => 'Add account',
            }),
          );
        },
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(_error!, textAlign: TextAlign.center),
                        const SizedBox(height: 12),
                        FilledButton(onPressed: _load, child: const Text('Retry')),
                      ],
                    ),
                  ),
                )
              : TabBarView(
                  controller: _tabs,
                  children: [
                    _buildExpensesTab(),
                    _buildJournalsTab(),
                    _buildAccountsTab(),
                    _buildReportsTab(),
                  ],
                ),
    );
  }

  Future<void> _onFab() async {
    switch (_tabs.index) {
      case 0:
        await _openExpenseDialog();
      case 1:
        await _openJournalDialog();
      case 2:
        await _openAccountDialog();
    }
  }

  Widget _buildExpensesTab() {
    if (_expenses.isEmpty) {
      return const Center(
        child: Text('No expenses recorded yet. Tap "Record expense" to add one.'),
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        itemCount: _expenses.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final e = _expenses[i];
          return Card(
            child: ListTile(
              title: Text(e.description),
              subtitle: Text(
                '${e.expenseNumber} · ${e.expenseDate}${e.vendorName != null ? ' · ${e.vendorName}' : ''}\n'
                '${_accountLabel(e.categoryAccountId)}',
              ),
              isThreeLine: true,
              trailing: Text(
                '${e.currencyCode} ${e.amount.toStringAsFixed(2)}',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(color: AppColors.danger),
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildJournalsTab() {
    if (_journals.isEmpty) {
      return const Center(child: Text('No journal entries yet.'));
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        itemCount: _journals.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final j = _journals[i];
          return Card(
            child: ExpansionTile(
              title: Text('${j.entryNumber} · ${j.description}'),
              subtitle: Text(
                '${j.entryDate} · ${j.status.toUpperCase()} · ${j.currencyCode} ${j.totalDebit.toStringAsFixed(2)}',
              ),
              children: [
                for (final ln in j.lines)
                  ListTile(
                    dense: true,
                    title: Text('${ln.accountCode ?? ''} ${ln.accountName ?? ln.accountId}'.trim()),
                    subtitle: ln.description != null ? Text(ln.description!) : null,
                    trailing: Text(
                      ln.debit > 0
                          ? 'DR ${ln.debit.toStringAsFixed(2)}'
                          : 'CR ${ln.credit.toStringAsFixed(2)}',
                    ),
                  ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      if (j.status == 'draft')
                        FilledButton(
                          onPressed: () async {
                            try {
                              await ref.read(_finRepoProvider).postJournal(j.id);
                              await _load();
                            } catch (e) {
                              if (!mounted) return;
                              ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
                            }
                          },
                          child: const Text('Post entry'),
                        ),
                      if (j.status == 'posted')
                        OutlinedButton(
                          onPressed: () async {
                            try {
                              await ref.read(_finRepoProvider).reverseJournal(j.id);
                              await _load();
                            } catch (e) {
                              if (!mounted) return;
                              ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
                            }
                          },
                          child: const Text('Reverse'),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildAccountsTab() {
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 88),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Cash & Bank Accounts', style: Theme.of(context).textTheme.titleMedium),
              TextButton.icon(
                onPressed: _banks.isEmpty ? null : _openBankTxDialog,
                icon: const Icon(Icons.add, size: 18),
                label: const Text('Bank tx'),
              ),
            ],
          ),
          for (final b in _banks)
            Card(
              child: ListTile(
                leading: CircleAvatar(
                  child: Icon(b.accountKind == 'cash' ? Icons.payments : Icons.account_balance),
                ),
                title: Text(b.name),
                subtitle: Text(b.accountKind),
                trailing: Text(
                  '${b.currencyCode} ${b.balance.toStringAsFixed(2)}',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
            ),
          if (_bankTxs.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text('Bank Statement Transactions', style: Theme.of(context).textTheme.titleMedium),
            for (final tx in _bankTxs)
              Card(
                child: ListTile(
                  title: Text(tx.description),
                  subtitle: Text('${tx.txDate} · ${tx.amount.toStringAsFixed(2)}'),
                  trailing: tx.reconciled
                      ? const Chip(label: Text('Reconciled'))
                      : FilledButton.tonal(
                          onPressed: () => _openReconcileDialog(tx),
                          child: const Text('Reconcile'),
                        ),
                ),
              ),
          ],
          const SizedBox(height: 16),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Fiscal Periods', style: Theme.of(context).textTheme.titleMedium),
              TextButton.icon(
                onPressed: _openPeriodDialog,
                icon: const Icon(Icons.lock_clock, size: 18),
                label: const Text('New period'),
              ),
            ],
          ),
          if (_periods.isEmpty)
            const Card(child: ListTile(title: Text('No fiscal periods configured yet'))),
          for (final p in _periods)
            Card(
              child: SwitchListTile(
                title: Text(p.name),
                subtitle: Text('${p.startDate} → ${p.endDate}'),
                value: p.isLocked,
                secondary: Icon(p.isLocked ? Icons.lock : Icons.lock_open),
                onChanged: (lock) async {
                  try {
                    await ref.read(_finRepoProvider).togglePeriodLock(p.id, lock);
                    await _load();
                  } catch (e) {
                    if (!mounted) return;
                    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
                  }
                },
              ),
            ),
          const SizedBox(height: 16),
          Text('Chart of Accounts', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          for (final a in _accounts)
            Card(
              child: ListTile(
                dense: true,
                leading: Text(a.code, style: const TextStyle(fontWeight: FontWeight.w600)),
                title: Text(a.name),
                trailing: Text(a.accountType.toUpperCase(),
                    style: Theme.of(context).textTheme.bodySmall),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildReportsTab() {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final (idx, label) in const [
                (0, 'P&L'),
                (1, 'Balance Sheet'),
                (2, 'Trial Balance'),
                (3, 'Cash Flow'),
                (4, 'AR Ageing'),
              ])
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(label),
                    selected: _reportIndex == idx,
                    onSelected: (_) => setState(() => _reportIndex = idx),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        if (_reportIndex == 0 && _pnl != null) _buildPnlCard(_pnl!),
        if (_reportIndex == 1 && _bs != null) _buildBalanceSheetCard(_bs!),
        if (_reportIndex == 2 && _tb != null) _buildTrialBalanceCard(_tb!),
        if (_reportIndex == 3 && _cf != null) _buildCashFlowCard(_cf!),
        if (_reportIndex == 4 && _ar != null) _buildArCard(_ar!),
      ],
    );
  }

  Widget _buildPnlCard(ProfitAndLossModel r) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Profit & Loss', style: Theme.of(context).textTheme.titleLarge),
            const Divider(),
            Text('Income', style: Theme.of(context).textTheme.titleSmall),
            for (final row in r.incomeRows)
              _reportRow('${row.code} ${row.name}', '${r.currencyCode} ${row.balance.toStringAsFixed(2)}'),
            _reportRow('Total Income', '${r.currencyCode} ${r.totalIncome.toStringAsFixed(2)}', bold: true),
            const SizedBox(height: 12),
            Text('Expenses', style: Theme.of(context).textTheme.titleSmall),
            for (final row in r.expenseRows)
              _reportRow('${row.code} ${row.name}', '${r.currencyCode} ${row.balance.toStringAsFixed(2)}'),
            _reportRow('Total Expenses', '${r.currencyCode} ${r.totalExpenses.toStringAsFixed(2)}', bold: true),
            const Divider(),
            _reportRow('Net Profit', '${r.currencyCode} ${r.netProfit.toStringAsFixed(2)}', bold: true),
          ],
        ),
      ),
    );
  }

  Widget _buildBalanceSheetCard(BalanceSheetModel r) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text('Balance Sheet', style: Theme.of(context).textTheme.titleLarge),
                Chip(label: Text(r.isBalanced ? 'Balanced' : 'Unbalanced')),
              ],
            ),
            const Divider(),
            Text('Assets', style: Theme.of(context).textTheme.titleSmall),
            for (final row in r.assets)
              _reportRow('${row.code} ${row.name}', '${r.currencyCode} ${row.balance.toStringAsFixed(2)}'),
            _reportRow('Total Assets', '${r.currencyCode} ${r.totalAssets.toStringAsFixed(2)}', bold: true),
            const SizedBox(height: 12),
            Text('Liabilities', style: Theme.of(context).textTheme.titleSmall),
            for (final row in r.liabilities)
              _reportRow('${row.code} ${row.name}', '${r.currencyCode} ${row.balance.toStringAsFixed(2)}'),
            _reportRow('Total Liabilities', '${r.currencyCode} ${r.totalLiabilities.toStringAsFixed(2)}', bold: true),
            const SizedBox(height: 12),
            Text('Equity & Retained Net Profit', style: Theme.of(context).textTheme.titleSmall),
            for (final row in r.equity)
              _reportRow('${row.code} ${row.name}', '${r.currencyCode} ${row.balance.toStringAsFixed(2)}'),
            _reportRow('Current Period Net Profit', '${r.currencyCode} ${r.netProfit.toStringAsFixed(2)}'),
            _reportRow('Total Equity', '${r.currencyCode} ${r.totalEquity.toStringAsFixed(2)}', bold: true),
          ],
        ),
      ),
    );
  }

  Widget _buildTrialBalanceCard(TrialBalanceModel r) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text('Trial Balance', style: Theme.of(context).textTheme.titleLarge),
                Chip(label: Text(r.isBalanced ? 'Balanced' : 'Unbalanced')),
              ],
            ),
            const Divider(),
            for (final row in r.rows)
              _reportRow(
                '${row.code} ${row.name}',
                'DR ${row.debit.toStringAsFixed(2)} | CR ${row.credit.toStringAsFixed(2)}',
              ),
            const Divider(),
            _reportRow(
              'Totals',
              'DR ${r.totalDebits.toStringAsFixed(2)} | CR ${r.totalCredits.toStringAsFixed(2)}',
              bold: true,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCashFlowCard(CashFlowModel r) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Cash Flow', style: Theme.of(context).textTheme.titleLarge),
            const Divider(),
            _reportRow('Cash inflows', '${r.currencyCode} ${r.inflows.toStringAsFixed(2)}'),
            _reportRow('Cash outflows', '${r.currencyCode} ${r.outflows.toStringAsFixed(2)}'),
            const Divider(),
            _reportRow('Net cash flow', '${r.currencyCode} ${r.netCashFlow.toStringAsFixed(2)}', bold: true),
          ],
        ),
      ),
    );
  }

  Widget _buildArCard(ReceivablesAgeingModel r) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Receivables Ageing', style: Theme.of(context).textTheme.titleLarge),
            const Divider(),
            for (final entry in r.buckets.entries)
              _reportRow('${entry.key} days', '${r.currencyCode} ${entry.value.toStringAsFixed(2)}'),
            _reportRow('Total Receivable', '${r.currencyCode} ${r.totalReceivable.toStringAsFixed(2)}', bold: true),
            if (r.items.isNotEmpty) ...[
              const Divider(),
              for (final it in r.items)
                _reportRow(
                  '${it.invoiceNumber} · ${it.customerName}',
                  '${r.currencyCode} ${it.balanceDue.toStringAsFixed(2)} (${it.daysOutstanding}d)',
                ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _reportRow(String label, String value, {bool bold = false}) {
    final style = bold ? const TextStyle(fontWeight: FontWeight.w700) : null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Expanded(child: Text(label, style: style)),
          Text(value, style: style),
        ],
      ),
    );
  }

  Future<void> _openExpenseDialog() async {
    final expAccounts = _accounts.where((a) => a.accountType == 'expense').toList();
    final assetAccounts =
        _accounts.where((a) => a.accountType == 'asset' && a.code.startsWith('10')).toList();
    if (expAccounts.isEmpty || assetAccounts.isEmpty) return;

    String catId = expAccounts.first.id;
    String paidFromId = assetAccounts.first.id;
    final amountCtrl = TextEditingController();
    final vendorCtrl = TextEditingController();
    final descCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Record expense'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                DropdownButtonFormField<String>(
                  value: catId,
                  decoration: const InputDecoration(labelText: 'Expense category'),
                  items: expAccounts
                      .map((a) => DropdownMenuItem(value: a.id, child: Text('${a.code} · ${a.name}')))
                      .toList(),
                  onChanged: (v) => setLocal(() => catId = v ?? catId),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: paidFromId,
                  decoration: const InputDecoration(labelText: 'Paid from'),
                  items: assetAccounts
                      .map((a) => DropdownMenuItem(value: a.id, child: Text('${a.code} · ${a.name}')))
                      .toList(),
                  onChanged: (v) => setLocal(() => paidFromId = v ?? paidFromId),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: amountCtrl,
                  decoration: const InputDecoration(labelText: 'Amount'),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: vendorCtrl,
                  decoration: const InputDecoration(labelText: 'Vendor (optional)'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: descCtrl,
                  decoration: const InputDecoration(labelText: 'Description'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final amt = double.tryParse(amountCtrl.text) ?? 0;
                if (amt <= 0 || descCtrl.text.trim().isEmpty) return;
                try {
                  await ref.read(_finRepoProvider).createExpense(
                        expenseDate: _todayIso(),
                        categoryAccountId: catId,
                        paidFromAccountId: paidFromId,
                        amount: amt,
                        vendorName: vendorCtrl.text.trim(),
                        description: descCtrl.text.trim(),
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openJournalDialog() async {
    if (_accounts.length < 2) return;
    String drAcc = _accounts.first.id;
    String crAcc = _accounts[1].id;
    final amountCtrl = TextEditingController();
    final descCtrl = TextEditingController();
    bool postNow = true;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('New balanced journal entry'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: descCtrl,
                  decoration: const InputDecoration(labelText: 'Description'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: drAcc,
                  decoration: const InputDecoration(labelText: 'Debit account'),
                  items: _accounts
                      .map((a) => DropdownMenuItem(value: a.id, child: Text('${a.code} · ${a.name}')))
                      .toList(),
                  onChanged: (v) => setLocal(() => drAcc = v ?? drAcc),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: crAcc,
                  decoration: const InputDecoration(labelText: 'Credit account'),
                  items: _accounts
                      .map((a) => DropdownMenuItem(value: a.id, child: Text('${a.code} · ${a.name}')))
                      .toList(),
                  onChanged: (v) => setLocal(() => crAcc = v ?? crAcc),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: amountCtrl,
                  decoration: const InputDecoration(labelText: 'Amount (Debit = Credit)'),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                ),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Post immediately'),
                  value: postNow,
                  onChanged: (v) => setLocal(() => postNow = v ?? true),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final amt = double.tryParse(amountCtrl.text) ?? 0;
                if (amt <= 0 || descCtrl.text.trim().isEmpty) return;
                try {
                  await ref.read(_finRepoProvider).createJournal(
                        entryDate: _todayIso(),
                        description: descCtrl.text.trim(),
                        postImmediately: postNow,
                        lines: [
                          {'account_id': drAcc, 'debit': amt.toStringAsFixed(4), 'credit': '0'},
                          {'account_id': crAcc, 'debit': '0', 'credit': amt.toStringAsFixed(4)},
                        ],
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openAccountDialog() async {
    final codeCtrl = TextEditingController();
    final nameCtrl = TextEditingController();
    String type = 'expense';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('New GL account'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: codeCtrl, decoration: const InputDecoration(labelText: 'Code (e.g. 5400)')),
              const SizedBox(height: 10),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Account name')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: type,
                decoration: const InputDecoration(labelText: 'Type'),
                items: const [
                  DropdownMenuItem(value: 'asset', child: Text('Asset')),
                  DropdownMenuItem(value: 'liability', child: Text('Liability')),
                  DropdownMenuItem(value: 'equity', child: Text('Equity')),
                  DropdownMenuItem(value: 'income', child: Text('Income')),
                  DropdownMenuItem(value: 'expense', child: Text('Expense')),
                ],
                onChanged: (v) => setLocal(() => type = v ?? 'expense'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                if (codeCtrl.text.trim().isEmpty || nameCtrl.text.trim().isEmpty) return;
                try {
                  await ref.read(_finRepoProvider).createAccount(
                        code: codeCtrl.text.trim(),
                        name: nameCtrl.text.trim(),
                        accountType: type,
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Create'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openBankTxDialog() async {
    String bankId = _banks.first.id;
    final amountCtrl = TextEditingController();
    final descCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Add bank transaction'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: bankId,
                decoration: const InputDecoration(labelText: 'Bank / Cash account'),
                items: _banks
                    .map((b) => DropdownMenuItem(value: b.id, child: Text(b.name)))
                    .toList(),
                onChanged: (v) => setLocal(() => bankId = v ?? bankId),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: amountCtrl,
                decoration: const InputDecoration(labelText: 'Amount (+deposit / -withdrawal)'),
                keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: descCtrl,
                decoration: const InputDecoration(labelText: 'Description'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final amt = double.tryParse(amountCtrl.text);
                if (amt == null || amt == 0 || descCtrl.text.trim().isEmpty) return;
                try {
                  await ref.read(_finRepoProvider).createBankTransaction(
                        bankAccountId: bankId,
                        txDate: _todayIso(),
                        amount: amt,
                        description: descCtrl.text.trim(),
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openReconcileDialog(BankTransactionModel tx) async {
    final bank = _banks.where((b) => b.id == tx.bankAccountId).firstOrNull;
    final candidates = <({String lineId, String label})>[];
    for (final j in _journals.where((j) => j.status == 'posted')) {
      for (final ln in j.lines) {
        if (bank == null || ln.accountId == bank.accountId) {
          final signed = ln.debit - ln.credit;
          if ((signed - tx.amount).abs() < 0.01) {
            candidates.add((
              lineId: ln.id,
              label: '${j.entryNumber} · ${j.description} (${signed.toStringAsFixed(2)})',
            ));
          }
        }
      }
    }
    if (candidates.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No matching posted GL line found for this amount')),
      );
      return;
    }
    String selectedId = candidates.first.lineId;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Match ledger entry'),
          content: DropdownButtonFormField<String>(
            value: selectedId,
            isExpanded: true,
            items: candidates
                .map((c) => DropdownMenuItem(value: c.lineId, child: Text(c.label)))
                .toList(),
            onChanged: (v) => setLocal(() => selectedId = v ?? selectedId),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                try {
                  await ref.read(_finRepoProvider).reconcileBankTransaction(tx.id, selectedId);
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Reconcile'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }

  Future<void> _openPeriodDialog() async {
    final now = DateTime.now();
    final start = DateTime(now.year, now.month, 1).toIso8601String().substring(0, 10);
    final end = DateTime(now.year, now.month + 1, 0).toIso8601String().substring(0, 10);
    final nameCtrl = TextEditingController(text: '${now.year}-${now.month.toString().padLeft(2, '0')}');
    final startCtrl = TextEditingController(text: start);
    final endCtrl = TextEditingController(text: end);
    bool locked = false;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('New fiscal period'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Period name')),
              const SizedBox(height: 8),
              TextField(controller: startCtrl, decoration: const InputDecoration(labelText: 'Start YYYY-MM-DD')),
              const SizedBox(height: 8),
              TextField(controller: endCtrl, decoration: const InputDecoration(labelText: 'End YYYY-MM-DD')),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Lock period'),
                value: locked,
                onChanged: (v) => setLocal(() => locked = v ?? false),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                try {
                  await ref.read(_finRepoProvider).createPeriod(
                        name: nameCtrl.text.trim(),
                        startDate: startCtrl.text.trim(),
                        endDate: endCtrl.text.trim(),
                        isLocked: locked,
                      );
                  if (ctx.mounted) Navigator.pop(ctx, true);
                } catch (e) {
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('Create'),
            ),
          ],
        ),
      ),
    );
    if (ok == true) await _load();
  }
}
