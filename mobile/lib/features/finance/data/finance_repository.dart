/// Finance, Double-Entry Journals, Expenses, Bank Reconciliation & Reports repository — Phase 3.
library;

import '../../../core/network/api_client.dart';
import '../../../core/network/phase3_models.dart';
import '../../inventory/data/inventory_repository.dart';

class FinanceRepository {
  FinanceRepository(this._api);

  final ApiClient _api;

  Future<List<GlAccount>> accounts() async {
    return _api.get<List<GlAccount>>(
      '/finance/accounts',
      (d) => (d as List)
          .map((e) => GlAccount.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<GlAccount> createAccount({
    required String code,
    required String name,
    required String accountType,
  }) async {
    return _api.post<GlAccount>(
      '/finance/accounts',
      {'code': code, 'name': name, 'account_type': accountType},
      (d) => GlAccount.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<BankAccountModel>> bankAccounts() async {
    return _api.get<List<BankAccountModel>>(
      '/finance/bank-accounts',
      (d) => (d as List)
          .map((e) => BankAccountModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<List<FiscalPeriod>> periods() async {
    return _api.get<List<FiscalPeriod>>(
      '/finance/periods',
      (d) => (d as List)
          .map((e) => FiscalPeriod.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<FiscalPeriod> createPeriod({
    required String name,
    required String startDate,
    required String endDate,
    bool isLocked = false,
  }) async {
    return _api.post<FiscalPeriod>(
      '/finance/periods',
      {'name': name, 'start_date': startDate, 'end_date': endDate, 'is_locked': isLocked},
      (d) => FiscalPeriod.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<FiscalPeriod> togglePeriodLock(String periodId, bool lock) async {
    final action = lock ? 'lock' : 'unlock';
    return _api.post<FiscalPeriod>(
      '/finance/periods/$periodId/$action',
      {},
      (d) => FiscalPeriod.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<List<JournalEntryModel>> journals() async {
    return _api.get<List<JournalEntryModel>>(
      '/finance/journals',
      (d) => (d as List)
          .map((e) => JournalEntryModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<JournalEntryModel> createJournal({
    required String entryDate,
    required String description,
    required bool postImmediately,
    required List<Map<String, dynamic>> lines,
    String? idempotencyKey,
  }) async {
    return _api.post<JournalEntryModel>(
      '/finance/journals',
      {
        'entry_date': entryDate,
        'description': description,
        'post_immediately': postImmediately,
        'lines': lines,
      },
      (d) => JournalEntryModel.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('je')},
    );
  }

  Future<JournalEntryModel> postJournal(String entryId) async {
    return _api.post<JournalEntryModel>(
      '/finance/journals/$entryId/post',
      {},
      (d) => JournalEntryModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<JournalEntryModel> reverseJournal(String entryId, {String reason = 'Correction'}) async {
    return _api.post<JournalEntryModel>(
      '/finance/journals/$entryId/reverse',
      {'reason': reason},
      (d) => JournalEntryModel.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': newIdempotencyKey('rev')},
    );
  }

  Future<List<ExpenseModel>> expenses() async {
    return _api.get<List<ExpenseModel>>(
      '/finance/expenses',
      (d) => (d as List)
          .map((e) => ExpenseModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<ExpenseModel> createExpense({
    required String expenseDate,
    required String categoryAccountId,
    required String paidFromAccountId,
    required double amount,
    String? vendorName,
    required String description,
    String? idempotencyKey,
  }) async {
    return _api.post<ExpenseModel>(
      '/finance/expenses',
      {
        'expense_date': expenseDate,
        'category_account_id': categoryAccountId,
        'paid_from_account_id': paidFromAccountId,
        'amount': amount.toStringAsFixed(4),
        if (vendorName != null && vendorName.isNotEmpty) 'vendor_name': vendorName,
        'description': description,
      },
      (d) => ExpenseModel.fromJson(Map<String, dynamic>.from(d as Map)),
      headers: {'Idempotency-Key': idempotencyKey ?? newIdempotencyKey('exp')},
    );
  }

  Future<List<BankTransactionModel>> bankTransactions({String? bankAccountId}) async {
    final qs = bankAccountId != null ? '?bank_account_id=$bankAccountId' : '';
    return _api.get<List<BankTransactionModel>>(
      '/finance/bank-transactions$qs',
      (d) => (d as List)
          .map((e) => BankTransactionModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<BankTransactionModel> createBankTransaction({
    required String bankAccountId,
    required String txDate,
    required double amount,
    required String description,
  }) async {
    return _api.post<BankTransactionModel>(
      '/finance/bank-transactions',
      {
        'bank_account_id': bankAccountId,
        'tx_date': txDate,
        'amount': amount.toStringAsFixed(4),
        'description': description,
      },
      (d) => BankTransactionModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<BankTransactionModel> reconcileBankTransaction(String txId, String journalLineId) async {
    return _api.post<BankTransactionModel>(
      '/finance/bank-transactions/$txId/reconcile',
      {'journal_line_id': journalLineId},
      (d) => BankTransactionModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<TrialBalanceModel> trialBalance() async {
    return _api.get<TrialBalanceModel>(
      '/finance/reports/trial-balance',
      (d) => TrialBalanceModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<ProfitAndLossModel> profitAndLoss({String? startDate, String? endDate}) async {
    final params = <String>[];
    if (startDate != null) params.add('start_date=$startDate');
    if (endDate != null) params.add('end_date=$endDate');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return _api.get<ProfitAndLossModel>(
      '/finance/reports/pnl$qs',
      (d) => ProfitAndLossModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<BalanceSheetModel> balanceSheet() async {
    return _api.get<BalanceSheetModel>(
      '/finance/reports/balance-sheet',
      (d) => BalanceSheetModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<CashFlowModel> cashFlow({String? startDate, String? endDate}) async {
    final params = <String>[];
    if (startDate != null) params.add('start_date=$startDate');
    if (endDate != null) params.add('end_date=$endDate');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return _api.get<CashFlowModel>(
      '/finance/reports/cash-flow$qs',
      (d) => CashFlowModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }

  Future<ReceivablesAgeingModel> receivablesAgeing() async {
    return _api.get<ReceivablesAgeingModel>(
      '/finance/reports/receivables',
      (d) => ReceivablesAgeingModel.fromJson(Map<String, dynamic>.from(d as Map)),
    );
  }
}
