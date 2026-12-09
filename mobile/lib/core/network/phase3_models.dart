/// Phase 3 typed API models — Finance, Accounting, Reconciliation & Reports.
library;

double _toDouble(dynamic v, [double fallback = 0.0]) {
  if (v == null) return fallback;
  if (v is num) return v.toDouble();
  return double.tryParse(v.toString()) ?? fallback;
}

class GlAccount {
  final String id;
  final String code;
  final String name;
  final String accountType;
  final bool isSystem;

  const GlAccount({
    required this.id,
    required this.code,
    required this.name,
    required this.accountType,
    required this.isSystem,
  });

  factory GlAccount.fromJson(Map<String, dynamic> json) {
    return GlAccount(
      id: json['id'] as String,
      code: json['code'] as String,
      name: json['name'] as String,
      accountType: json['account_type'] as String,
      isSystem: json['is_system'] as bool? ?? false,
    );
  }
}

class BankAccountModel {
  final String id;
  final String accountId;
  final String name;
  final String accountKind;
  final String currencyCode;
  final double balance;

  const BankAccountModel({
    required this.id,
    required this.accountId,
    required this.name,
    required this.accountKind,
    required this.currencyCode,
    required this.balance,
  });

  factory BankAccountModel.fromJson(Map<String, dynamic> json) {
    return BankAccountModel(
      id: json['id'] as String,
      accountId: json['account_id'] as String,
      name: json['name'] as String,
      accountKind: json['account_kind'] as String? ?? 'bank',
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      balance: _toDouble(json['balance']),
    );
  }
}

class FiscalPeriod {
  final String id;
  final String name;
  final String startDate;
  final String endDate;
  final bool isLocked;

  const FiscalPeriod({
    required this.id,
    required this.name,
    required this.startDate,
    required this.endDate,
    required this.isLocked,
  });

  factory FiscalPeriod.fromJson(Map<String, dynamic> json) {
    return FiscalPeriod(
      id: json['id'] as String,
      name: json['name'] as String,
      startDate: json['start_date'] as String,
      endDate: json['end_date'] as String,
      isLocked: json['is_locked'] as bool? ?? false,
    );
  }
}

class JournalLineModel {
  final String id;
  final String accountId;
  final String? accountCode;
  final String? accountName;
  final String? description;
  final double debit;
  final double credit;

  const JournalLineModel({
    required this.id,
    required this.accountId,
    this.accountCode,
    this.accountName,
    this.description,
    required this.debit,
    required this.credit,
  });

  factory JournalLineModel.fromJson(Map<String, dynamic> json) {
    return JournalLineModel(
      id: json['id'] as String,
      accountId: json['account_id'] as String,
      accountCode: json['account_code'] as String?,
      accountName: json['account_name'] as String?,
      description: json['description'] as String?,
      debit: _toDouble(json['debit']),
      credit: _toDouble(json['credit']),
    );
  }
}

class JournalEntryModel {
  final String id;
  final String entryNumber;
  final String entryDate;
  final String referenceType;
  final String description;
  final String status;
  final String currencyCode;
  final List<JournalLineModel> lines;

  const JournalEntryModel({
    required this.id,
    required this.entryNumber,
    required this.entryDate,
    required this.referenceType,
    required this.description,
    required this.status,
    required this.currencyCode,
    required this.lines,
  });

  double get totalDebit => lines.fold(0.0, (s, l) => s + l.debit);

  factory JournalEntryModel.fromJson(Map<String, dynamic> json) {
    return JournalEntryModel(
      id: json['id'] as String,
      entryNumber: json['entry_number'] as String,
      entryDate: json['entry_date'] as String,
      referenceType: json['reference_type'] as String? ?? 'manual',
      description: json['description'] as String,
      status: json['status'] as String,
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      lines: (json['lines'] as List? ?? const [])
          .map((e) => JournalLineModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }
}

class ExpenseModel {
  final String id;
  final String expenseNumber;
  final String expenseDate;
  final String categoryAccountId;
  final String paidFromAccountId;
  final double amount;
  final String currencyCode;
  final String? vendorName;
  final String description;

  const ExpenseModel({
    required this.id,
    required this.expenseNumber,
    required this.expenseDate,
    required this.categoryAccountId,
    required this.paidFromAccountId,
    required this.amount,
    required this.currencyCode,
    this.vendorName,
    required this.description,
  });

  factory ExpenseModel.fromJson(Map<String, dynamic> json) {
    return ExpenseModel(
      id: json['id'] as String,
      expenseNumber: json['expense_number'] as String,
      expenseDate: json['expense_date'] as String,
      categoryAccountId: json['category_account_id'] as String,
      paidFromAccountId: json['paid_from_account_id'] as String,
      amount: _toDouble(json['amount']),
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      vendorName: json['vendor_name'] as String?,
      description: json['description'] as String,
    );
  }
}

class BankTransactionModel {
  final String id;
  final String bankAccountId;
  final String txDate;
  final double amount;
  final String description;
  final bool reconciled;

  const BankTransactionModel({
    required this.id,
    required this.bankAccountId,
    required this.txDate,
    required this.amount,
    required this.description,
    required this.reconciled,
  });

  factory BankTransactionModel.fromJson(Map<String, dynamic> json) {
    return BankTransactionModel(
      id: json['id'] as String,
      bankAccountId: json['bank_account_id'] as String,
      txDate: json['tx_date'] as String,
      amount: _toDouble(json['amount']),
      description: json['description'] as String,
      reconciled: json['reconciled'] as bool? ?? false,
    );
  }
}

class ReportAccountRow {
  final String code;
  final String name;
  final String accountType;
  final double debit;
  final double credit;
  final double balance;

  const ReportAccountRow({
    required this.code,
    required this.name,
    required this.accountType,
    required this.debit,
    required this.credit,
    required this.balance,
  });

  factory ReportAccountRow.fromJson(Map<String, dynamic> json) {
    return ReportAccountRow(
      code: json['code'] as String,
      name: json['name'] as String,
      accountType: json['account_type'] as String,
      debit: _toDouble(json['debit']),
      credit: _toDouble(json['credit']),
      balance: _toDouble(json['balance']),
    );
  }
}

class TrialBalanceModel {
  final String currencyCode;
  final List<ReportAccountRow> rows;
  final double totalDebits;
  final double totalCredits;
  final bool isBalanced;

  const TrialBalanceModel({
    required this.currencyCode,
    required this.rows,
    required this.totalDebits,
    required this.totalCredits,
    required this.isBalanced,
  });

  factory TrialBalanceModel.fromJson(Map<String, dynamic> json) {
    return TrialBalanceModel(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      rows: (json['rows'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      totalDebits: _toDouble(json['total_debits']),
      totalCredits: _toDouble(json['total_credits']),
      isBalanced: json['is_balanced'] as bool? ?? true,
    );
  }
}

class ProfitAndLossModel {
  final String currencyCode;
  final List<ReportAccountRow> incomeRows;
  final List<ReportAccountRow> expenseRows;
  final double totalIncome;
  final double totalExpenses;
  final double netProfit;

  const ProfitAndLossModel({
    required this.currencyCode,
    required this.incomeRows,
    required this.expenseRows,
    required this.totalIncome,
    required this.totalExpenses,
    required this.netProfit,
  });

  factory ProfitAndLossModel.fromJson(Map<String, dynamic> json) {
    return ProfitAndLossModel(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      incomeRows: (json['income_rows'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      expenseRows: (json['expense_rows'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      totalIncome: _toDouble(json['total_income']),
      totalExpenses: _toDouble(json['total_expenses']),
      netProfit: _toDouble(json['net_profit']),
    );
  }
}

class BalanceSheetModel {
  final String currencyCode;
  final List<ReportAccountRow> assets;
  final List<ReportAccountRow> liabilities;
  final List<ReportAccountRow> equity;
  final double totalAssets;
  final double totalLiabilities;
  final double totalEquity;
  final double netProfit;
  final bool isBalanced;

  const BalanceSheetModel({
    required this.currencyCode,
    required this.assets,
    required this.liabilities,
    required this.equity,
    required this.totalAssets,
    required this.totalLiabilities,
    required this.totalEquity,
    required this.netProfit,
    required this.isBalanced,
  });

  factory BalanceSheetModel.fromJson(Map<String, dynamic> json) {
    return BalanceSheetModel(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      assets: (json['assets'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      liabilities: (json['liabilities'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      equity: (json['equity'] as List? ?? const [])
          .map((e) => ReportAccountRow.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
      totalAssets: _toDouble(json['total_assets']),
      totalLiabilities: _toDouble(json['total_liabilities']),
      totalEquity: _toDouble(json['total_equity']),
      netProfit: _toDouble(json['net_profit']),
      isBalanced: json['is_balanced'] as bool? ?? true,
    );
  }
}

class CashFlowModel {
  final String currencyCode;
  final double inflows;
  final double outflows;
  final double netCashFlow;

  const CashFlowModel({
    required this.currencyCode,
    required this.inflows,
    required this.outflows,
    required this.netCashFlow,
  });

  factory CashFlowModel.fromJson(Map<String, dynamic> json) {
    return CashFlowModel(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      inflows: _toDouble(json['inflows']),
      outflows: _toDouble(json['outflows']),
      netCashFlow: _toDouble(json['net_cash_flow']),
    );
  }
}

class ReceivableAgeingItem {
  final String invoiceId;
  final String invoiceNumber;
  final String customerName;
  final int daysOutstanding;
  final String bucket;
  final double balanceDue;

  const ReceivableAgeingItem({
    required this.invoiceId,
    required this.invoiceNumber,
    required this.customerName,
    required this.daysOutstanding,
    required this.bucket,
    required this.balanceDue,
  });

  factory ReceivableAgeingItem.fromJson(Map<String, dynamic> json) {
    return ReceivableAgeingItem(
      invoiceId: json['invoice_id'] as String,
      invoiceNumber: json['invoice_number'] as String,
      customerName: json['customer_name'] as String? ?? 'Walk-in customer',
      daysOutstanding: (json['days_outstanding'] as num?)?.toInt() ?? 0,
      bucket: json['bucket'] as String? ?? '0-30',
      balanceDue: _toDouble(json['balance_due']),
    );
  }
}

class ReceivablesAgeingModel {
  final String currencyCode;
  final double totalReceivable;
  final Map<String, double> buckets;
  final List<ReceivableAgeingItem> items;

  const ReceivablesAgeingModel({
    required this.currencyCode,
    required this.totalReceivable,
    required this.buckets,
    required this.items,
  });

  factory ReceivablesAgeingModel.fromJson(Map<String, dynamic> json) {
    final rawBuckets = json['buckets'] as Map? ?? const {};
    return ReceivablesAgeingModel(
      currencyCode: json['currency_code'] as String? ?? 'PKR',
      totalReceivable: _toDouble(json['total_receivable']),
      buckets: rawBuckets.map((k, v) => MapEntry(k.toString(), _toDouble(v))),
      items: (json['items'] as List? ?? const [])
          .map((e) => ReceivableAgeingItem.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }
}
