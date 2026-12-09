/// Typed models for Phase 5 — Purchases, CRM Leads, HR/Payroll, Tasks/Projects, Approvals & Global Search.
library;

double _d(dynamic v) => double.tryParse(v?.toString() ?? '0') ?? 0.0;

class GlobalSearchHit {
  final String kind;
  final String id;
  final String title;
  final String? subtitle;
  final String route;

  const GlobalSearchHit({
    required this.kind,
    required this.id,
    required this.title,
    this.subtitle,
    required this.route,
  });

  factory GlobalSearchHit.fromJson(Map<String, dynamic> j) => GlobalSearchHit(
        kind: j['kind'] as String,
        id: j['id'] as String,
        title: j['title'] as String,
        subtitle: j['subtitle'] as String?,
        route: j['route'] as String,
      );
}

class ApprovalItem {
  final String entityType;
  final String entityId;
  final String title;
  final String subtitle;
  final String status;
  final String requestedBy;
  final String createdAt;

  const ApprovalItem({
    required this.entityType,
    required this.entityId,
    required this.title,
    required this.subtitle,
    required this.status,
    required this.requestedBy,
    required this.createdAt,
  });

  factory ApprovalItem.fromJson(Map<String, dynamic> j) => ApprovalItem(
        entityType: j['entity_type'] as String,
        entityId: j['entity_id'] as String,
        title: j['title'] as String,
        subtitle: j['subtitle'] as String,
        status: j['status'] as String,
        requestedBy: j['requested_by'] as String,
        createdAt: j['created_at'].toString(),
      );
}

class Supplier {
  final String id;
  final String name;
  final String? contactName;
  final String? phone;
  final String? email;
  final int paymentTermsDays;

  const Supplier({
    required this.id,
    required this.name,
    this.contactName,
    this.phone,
    this.email,
    required this.paymentTermsDays,
  });

  factory Supplier.fromJson(Map<String, dynamic> j) => Supplier(
        id: j['id'] as String,
        name: j['name'] as String,
        contactName: j['contact_name'] as String?,
        phone: j['phone'] as String?,
        email: j['email'] as String?,
        paymentTermsDays: (j['payment_terms_days'] as num?)?.toInt() ?? 30,
      );
}

class PurchaseOrder {
  final String id;
  final String poNumber;
  final String supplierId;
  final String warehouseId;
  final String status;
  final String orderDate;
  final String currencyCode;
  final double total;

  const PurchaseOrder({
    required this.id,
    required this.poNumber,
    required this.supplierId,
    required this.warehouseId,
    required this.status,
    required this.orderDate,
    required this.currencyCode,
    required this.total,
  });

  factory PurchaseOrder.fromJson(Map<String, dynamic> j) => PurchaseOrder(
        id: j['id'] as String,
        poNumber: j['po_number'] as String,
        supplierId: j['supplier_id'] as String,
        warehouseId: j['warehouse_id'] as String,
        status: j['status'] as String,
        orderDate: j['order_date'].toString(),
        currencyCode: j['currency_code'] as String? ?? 'PKR',
        total: _d(j['total']),
      );
}

class SupplierBill {
  final String id;
  final String billNumber;
  final String supplierId;
  final String billDate;
  final String status;
  final String currencyCode;
  final double total;
  final double amountPaid;
  final double balanceDue;

  const SupplierBill({
    required this.id,
    required this.billNumber,
    required this.supplierId,
    required this.billDate,
    required this.status,
    required this.currencyCode,
    required this.total,
    required this.amountPaid,
    required this.balanceDue,
  });

  factory SupplierBill.fromJson(Map<String, dynamic> j) => SupplierBill(
        id: j['id'] as String,
        billNumber: j['bill_number'] as String,
        supplierId: j['supplier_id'] as String,
        billDate: j['bill_date'].toString(),
        status: j['status'] as String,
        currencyCode: j['currency_code'] as String? ?? 'PKR',
        total: _d(j['total']),
        amountPaid: _d(j['amount_paid']),
        balanceDue: _d(j['balance_due']),
      );
}

class CRMLead {
  final String id;
  final String title;
  final String contactName;
  final String? phone;
  final String stage;
  final double expectedValue;
  final String? customerId;

  const CRMLead({
    required this.id,
    required this.title,
    required this.contactName,
    this.phone,
    required this.stage,
    required this.expectedValue,
    this.customerId,
  });

  factory CRMLead.fromJson(Map<String, dynamic> j) => CRMLead(
        id: j['id'] as String,
        title: j['title'] as String,
        contactName: j['contact_name'] as String,
        phone: j['phone'] as String?,
        stage: j['stage'] as String,
        expectedValue: _d(j['expected_value']),
        customerId: j['customer_id'] as String?,
      );
}

class Employee {
  final String id;
  final String fullName;
  final String jobRole;
  final String? department;
  final String? phone;
  final String employmentStatus;
  final double baseSalary;
  final double overtimeHourlyRate;
  final double defaultDeduction;

  const Employee({
    required this.id,
    required this.fullName,
    required this.jobRole,
    this.department,
    this.phone,
    required this.employmentStatus,
    required this.baseSalary,
    required this.overtimeHourlyRate,
    required this.defaultDeduction,
  });

  factory Employee.fromJson(Map<String, dynamic> j) => Employee(
        id: j['id'] as String,
        fullName: j['full_name'] as String,
        jobRole: j['job_role'] as String,
        department: j['department'] as String?,
        phone: j['phone'] as String?,
        employmentStatus: j['employment_status'] as String? ?? 'active',
        baseSalary: _d(j['base_salary']),
        overtimeHourlyRate: _d(j['overtime_hourly_rate']),
        defaultDeduction: _d(j['default_deduction']),
      );
}

class LeaveRequestModel {
  final String id;
  final String employeeId;
  final String leaveType;
  final String startDate;
  final String endDate;
  final double daysCount;
  final String reason;
  final String status;

  const LeaveRequestModel({
    required this.id,
    required this.employeeId,
    required this.leaveType,
    required this.startDate,
    required this.endDate,
    required this.daysCount,
    required this.reason,
    required this.status,
  });

  factory LeaveRequestModel.fromJson(Map<String, dynamic> j) => LeaveRequestModel(
        id: j['id'] as String,
        employeeId: j['employee_id'] as String,
        leaveType: j['leave_type'] as String,
        startDate: j['start_date'].toString(),
        endDate: j['end_date'].toString(),
        daysCount: _d(j['days_count']),
        reason: j['reason'] as String,
        status: j['status'] as String,
      );
}

class PayrollRunModel {
  final String id;
  final String periodLabel;
  final String status;
  final String currencyCode;
  final double totalGross;
  final double totalDeductions;
  final double totalNet;

  const PayrollRunModel({
    required this.id,
    required this.periodLabel,
    required this.status,
    required this.currencyCode,
    required this.totalGross,
    required this.totalDeductions,
    required this.totalNet,
  });

  factory PayrollRunModel.fromJson(Map<String, dynamic> j) => PayrollRunModel(
        id: j['id'] as String,
        periodLabel: j['period_label'] as String,
        status: j['status'] as String,
        currencyCode: j['currency_code'] as String? ?? 'PKR',
        totalGross: _d(j['total_gross']),
        totalDeductions: _d(j['total_deductions']),
        totalNet: _d(j['total_net']),
      );
}

class ProjectModel {
  final String id;
  final String name;
  final String? description;
  final String status;
  final double budget;

  const ProjectModel({
    required this.id,
    required this.name,
    this.description,
    required this.status,
    required this.budget,
  });

  factory ProjectModel.fromJson(Map<String, dynamic> j) => ProjectModel(
        id: j['id'] as String,
        name: j['name'] as String,
        description: j['description'] as String?,
        status: j['status'] as String,
        budget: _d(j['budget']),
      );
}

class TaskModel {
  final String id;
  final String? projectId;
  final String title;
  final String? description;
  final String priority;
  final String status;
  final String? dueDate;

  const TaskModel({
    required this.id,
    this.projectId,
    required this.title,
    this.description,
    required this.priority,
    required this.status,
    this.dueDate,
  });

  factory TaskModel.fromJson(Map<String, dynamic> j) => TaskModel(
        id: j['id'] as String,
        projectId: j['project_id'] as String?,
        title: j['title'] as String,
        description: j['description'] as String?,
        priority: j['priority'] as String? ?? 'medium',
        status: j['status'] as String? ?? 'todo',
        dueDate: j['due_date']?.toString(),
      );
}
