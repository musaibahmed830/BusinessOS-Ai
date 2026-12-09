/// Repositories for Phase 5 modules, Global Search & Unified Approvals (SRS §4.4, §4.7-4.9, §4.13).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/phase5_models.dart';
import '../../../core/providers/providers.dart';

final phase5RepoProvider = Provider<Phase5Repository>(
  (ref) => Phase5Repository(ref.watch(apiClientProvider)),
);

class Phase5Repository {
  Phase5Repository(this._api);

  final ApiClient _api;

  // Global Search & Unified Approvals
  Future<List<GlobalSearchHit>> search(String q) => _api.get(
        '/search?q=${Uri.encodeQueryComponent(q)}',
        (d) => (d as List).map((e) => GlobalSearchHit.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<List<ApprovalItem>> listApprovals() => _api.get(
        '/approvals',
        (d) => (d as List).map((e) => ApprovalItem.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  // Purchases & Suppliers
  Future<List<Supplier>> listSuppliers() => _api.get(
        '/purchases/suppliers',
        (d) => (d as List).map((e) => Supplier.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<Supplier> createSupplier({required String name, String? phone, int paymentTermsDays = 30}) => _api.post(
        '/purchases/suppliers',
        {'name': name, if (phone != null && phone.isNotEmpty) 'phone': phone, 'payment_terms_days': paymentTermsDays},
        (d) => Supplier.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<List<PurchaseOrder>> listOrders() => _api.get(
        '/purchases/orders',
        (d) => (d as List).map((e) => PurchaseOrder.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<PurchaseOrder> createOrder({
    required String supplierId,
    required String productId,
    required double quantity,
    required double unitCost,
  }) =>
      _api.post(
        '/purchases/orders',
        {
          'supplier_id': supplierId,
          'lines': [
            {'product_id': productId, 'quantity_ordered': quantity, 'unit_cost': unitCost}
          ],
        },
        (d) => PurchaseOrder.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<PurchaseOrder> approveOrder(String poId) => _api.post(
        '/purchases/orders/$poId/approve',
        const {},
        (d) => PurchaseOrder.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<PurchaseOrder> receiveOrder(String poId) => _api.post(
        '/purchases/orders/$poId/receive',
        const {},
        (d) => PurchaseOrder.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<List<SupplierBill>> listBills() => _api.get(
        '/purchases/bills',
        (d) => (d as List).map((e) => SupplierBill.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<SupplierBill> createBill({required String supplierId, required double total, String? notes}) => _api.post(
        '/purchases/bills',
        {'supplier_id': supplierId, 'total': total, if (notes != null && notes.isNotEmpty) 'notes': notes},
        (d) => SupplierBill.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<SupplierBill> payBill(String billId, {required double amount, String method = 'cash'}) => _api.post(
        '/purchases/bills/$billId/payments',
        {'amount': amount, 'method': method},
        (d) => SupplierBill.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  // CRM Leads & Interactions
  Future<List<CRMLead>> listLeads() => _api.get(
        '/crm/leads',
        (d) => (d as List).map((e) => CRMLead.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<CRMLead> createLead({
    required String title,
    required String contactName,
    String? phone,
    double expectedValue = 0,
  }) =>
      _api.post(
        '/crm/leads',
        {
          'title': title,
          'contact_name': contactName,
          if (phone != null && phone.isNotEmpty) 'phone': phone,
          'expected_value': expectedValue,
        },
        (d) => CRMLead.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<CRMLead> updateLeadStage(String leadId, String stage) => _api.patch(
        '/crm/leads/$leadId',
        {'stage': stage},
        (d) => CRMLead.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<CRMLead> convertLead(String leadId) => _api.post(
        '/crm/leads/$leadId/convert',
        const {},
        (d) => CRMLead.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  // HR & Payroll
  Future<List<Employee>> listEmployees() => _api.get(
        '/hr/employees',
        (d) => (d as List).map((e) => Employee.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<Employee> createEmployee({
    required String fullName,
    required String jobRole,
    required double baseSalary,
    double overtimeRate = 0,
    double defaultDeduction = 0,
  }) =>
      _api.post(
        '/hr/employees',
        {
          'full_name': fullName,
          'job_role': jobRole,
          'base_salary': baseSalary,
          'overtime_hourly_rate': overtimeRate,
          'default_deduction': defaultDeduction,
        },
        (d) => Employee.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<void> recordAttendance({required String employeeId, required String status, double overtimeHours = 0}) =>
      _api.post(
        '/hr/attendance',
        {'employee_id': employeeId, 'status': status, 'overtime_hours': overtimeHours},
        (d) => d,
      );

  Future<List<LeaveRequestModel>> listLeaves() => _api.get(
        '/hr/leaves',
        (d) => (d as List).map((e) => LeaveRequestModel.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<LeaveRequestModel> createLeave({
    required String employeeId,
    required String startDate,
    required String endDate,
    required String reason,
    String leaveType = 'casual',
  }) =>
      _api.post(
        '/hr/leaves',
        {
          'employee_id': employeeId,
          'leave_type': leaveType,
          'start_date': startDate,
          'end_date': endDate,
          'reason': reason,
        },
        (d) => LeaveRequestModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<LeaveRequestModel> decideLeave(String leaveId, String decision) => _api.post(
        '/hr/leaves/$leaveId/decide',
        {'decision': decision},
        (d) => LeaveRequestModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<List<PayrollRunModel>> listPayroll() => _api.get(
        '/hr/payroll',
        (d) => (d as List).map((e) => PayrollRunModel.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<PayrollRunModel> preparePayroll({
    required String periodLabel,
    required String periodStart,
    required String periodEnd,
  }) =>
      _api.post(
        '/hr/payroll',
        {'period_label': periodLabel, 'period_start': periodStart, 'period_end': periodEnd},
        (d) => PayrollRunModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<PayrollRunModel> approvePayroll(String runId) => _api.post(
        '/hr/payroll/$runId/approve',
        const {},
        (d) => PayrollRunModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<PayrollRunModel> payPayroll(String runId, {String method = 'bank'}) => _api.post(
        '/hr/payroll/$runId/pay',
        {'method': method},
        (d) => PayrollRunModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  // Projects & Tasks
  Future<List<ProjectModel>> listProjects() => _api.get(
        '/tasks/projects',
        (d) => (d as List).map((e) => ProjectModel.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<ProjectModel> createProject({required String name, double budget = 0, String? description}) => _api.post(
        '/tasks/projects',
        {'name': name, 'budget': budget, if (description != null && description.isNotEmpty) 'description': description},
        (d) => ProjectModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<List<TaskModel>> listTasks() => _api.get(
        '/tasks/items',
        (d) => (d as List).map((e) => TaskModel.fromJson(Map<String, dynamic>.from(e as Map))).toList(),
      );

  Future<TaskModel> createTask({required String title, String priority = 'medium', String? projectId}) => _api.post(
        '/tasks/items',
        {'title': title, 'priority': priority, if (projectId != null) 'project_id': projectId},
        (d) => TaskModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );

  Future<TaskModel> updateTaskStatus(String taskId, String status) => _api.patch(
        '/tasks/items/$taskId',
        {'status': status},
        (d) => TaskModel.fromJson(Map<String, dynamic>.from(d as Map)),
      );
}
