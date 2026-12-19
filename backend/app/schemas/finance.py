from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from app.schemas.students import StudentAccountResponse as StudentAccountResponse  # noqa: F401



class BankPaymentItem(BaseModel):
    date: str
    amount: float
    payer_name: str


class BankPaymentImportRequest(BaseModel):
    payments: List[BankPaymentItem]


class BankPaymentImportResponse(BaseModel):
    applied: List[dict]
    no_match: List[dict]
    ambiguous: List[dict]


class TochkaImportRequest(BaseModel):
    date_from: str
    date_to: str
    account_id: Optional[str] = None


class PhonePaymentBindingCreate(BaseModel):
    payer_phone: str
    parent_id: int


class BankTransactionResponse(BaseModel):
    id: int
    operation_id: str
    amount: float
    payer_phone: Optional[str] = None
    payer_name: Optional[str] = None
    payment_date: Optional[str] = None
    status: str
    expense_category: Optional[str] = None
    student_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BankTransactionExpenseCategoryUpdate(BaseModel):
    expense_category: Optional[str] = None


class BankTransactionApplyRequest(BaseModel):
    student_id: int


class FinanceTransactionApplyStudentRequest(BaseModel):
    student_id: int


class FinanceReviewChoice(BaseModel):
    id: int
    name: str


class FinanceReviewSuggestion(BaseModel):
    kind: Literal["student", "article", "ambiguous", "none"]
    reason: str
    student: FinanceReviewChoice | None = None
    article: FinanceReviewChoice | None = None


class FinanceReviewConfirmation(BaseModel):
    kind: Literal["student", "article"]
    id: int = Field(gt=0)
    amount: float = Field(allow_inf_nan=False)


class FinanceTransactionSplitItem(BaseModel):
    student_id: int
    amount: float


class FinanceTransactionApplySplitRequest(BaseModel):
    splits: List[FinanceTransactionSplitItem]


class PaymentWarning(BaseModel):
    id: int
    by_phone: bool
    seconds: int
    applied: bool


class FinanceLedgerBankRow(BaseModel):
    possible_duplicate: Optional[PaymentWarning] = None
    id: int
    occurred_at: Optional[datetime] = None
    amount: float
    direction: str
    status: str
    account_id: Optional[int] = None
    account_code: Optional[str] = None
    account_name: Optional[str] = None
    to_account_id: Optional[int] = None
    to_account_code: Optional[str] = None
    to_account_name: Optional[str] = None
    transfer_group_id: Optional[str] = None
    counterparty_name: Optional[str] = None
    counterparty_phone: Optional[str] = None
    description: Optional[str] = None
    bank_source: Optional[str] = None
    bank_operation_id: Optional[str] = None
    target_id: Optional[int] = None
    target_code: Optional[str] = None
    target_name: Optional[str] = None
    article_id: Optional[int] = None
    article_name: Optional[str] = None
    student_id: Optional[int] = None
    student_name: Optional[str] = None
    bank_transaction_status: Optional[str] = None


class FinanceAccountResponse(BaseModel):
    id: int
    code: str
    name: str
    owner_scope: str
    is_active: bool


class FinanceAccountCreate(BaseModel):
    code: str
    name: str
    owner_scope: str = "business"


class FinanceTargetCreate(BaseModel):
    code: str
    name: str


class FinanceTargetResponse(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool


class FinanceArticleResponse(BaseModel):
    id: int
    code: Optional[str] = None
    target_id: Optional[int] = None
    parent_id: Optional[int] = None
    name: str
    direction: str
    cost_kind: str
    scope: str
    color: Optional[str] = None
    sort_order: int = 0
    is_active: bool


class FinanceArticleCreate(BaseModel):
    name: str
    direction: str
    code: Optional[str] = None
    target_id: Optional[int] = None
    parent_id: Optional[int] = None
    scope: Optional[str] = "personal"
    cost_kind: Optional[str] = "none"
    color: Optional[str] = None
    sort_order: int = 0


class FinanceArticleUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    target_id: Optional[int] = None
    parent_id: Optional[int] = None
    direction: Optional[str] = None
    scope: Optional[str] = None
    cost_kind: Optional[str] = None
    color: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class FinanceArticleTreeItem(FinanceArticleResponse):
    children: List["FinanceArticleTreeItem"] = Field(default_factory=list)


class FinanceModelCreate(BaseModel):
    target_id: Optional[int] = None
    target_code: Optional[str] = None
    target_name: Optional[str] = None
    name: str
    template_key: str = "blank"
    currency: str = "RUB"
    period_type: str = "month"
    settings_json: Optional[Dict[str, Any]] = None


class FinanceModelUpdate(BaseModel):
    name: Optional[str] = None
    template_key: Optional[str] = None
    currency: Optional[str] = None
    period_type: Optional[str] = None
    settings_json: Optional[Dict[str, Any]] = None


class FinanceModelResponse(BaseModel):
    id: int
    target_id: Optional[int] = None
    target_code: Optional[str] = None
    target_name: Optional[str] = None
    name: str
    template_key: str
    currency: str
    period_type: str
    settings_json: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class FinanceTemplateArticleNode(BaseModel):
    code: str = ""
    name: str
    direction: str = "expense"
    cost_kind: Optional[str] = None
    color: Optional[str] = None
    children: Optional[List["FinanceTemplateArticleNode"]] = None

    model_config = ConfigDict(from_attributes=True)


FinanceTemplateArticleNode.model_rebuild()


class FinanceTemplateMetric(BaseModel):
    name: str
    formula: str
    unit: Optional[str] = None


class FinanceModelTemplateCreate(BaseModel):
    key: str
    name: str
    articles: List[FinanceTemplateArticleNode] = Field(default_factory=list)
    metrics: List[FinanceTemplateMetric] = Field(default_factory=list)


class FinanceModelTemplateUpdate(BaseModel):
    name: Optional[str] = None
    articles: Optional[List[FinanceTemplateArticleNode]] = None
    metrics: Optional[List[FinanceTemplateMetric]] = None


class FinanceModelTemplateResponse(BaseModel):
    id: int
    key: str
    name: str
    articles_json: List[Dict[str, Any]]
    metrics_json: List[Dict[str, Any]]
    is_system: bool
    sort_order: int
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class BudgetEntryUpsert(BaseModel):
    article_id: int
    amount_plan: float = Field(ge=0, allow_inf_nan=False)


class BudgetSaveRequest(BaseModel):
    target_id: int
    period: str = Field(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")
    entries: List[BudgetEntryUpsert]


class BudgetEntryResponse(BaseModel):
    id: int
    target_id: int
    article_id: int
    article_name: Optional[str] = None
    period: str
    amount_plan: float
    amount_fact: float = 0.0  # фактические транзакции за период
    has_plan: bool = True  # False for a virtual row with actuals but no saved plan


class BudgetCommitmentData(BaseModel):
    article_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=120, pattern=r"\S")
    due_date: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False)


class BudgetCommitmentCreate(BudgetCommitmentData):
    target_id: int = Field(gt=0)
    repeat_monthly: bool = False


class BudgetRecurrenceStop(BaseModel):
    from_period: str = Field(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")


class BudgetCommitmentLink(BaseModel):
    transaction_id: Optional[int] = Field(..., gt=0)


class BudgetCommitmentResponse(BaseModel):
    id: int
    target_id: int
    article_id: int
    article_name: str
    title: str
    due_date: date
    amount: float
    transaction_id: Optional[int] = None
    status: Literal["pending", "paid", "review"]
    recurrence_id: Optional[int] = None
    recurrence_ends_before: Optional[date] = None


class BudgetCommitmentCandidate(BaseModel):
    id: int
    occurred_on: date
    description: str
    amount: float


class MetricDefinitionCreate(BaseModel):
    target_id: int
    name: str
    formula: str
    unit: Optional[str] = None
    goal_value: Optional[float] = None
    sort_order: int = 0


class MetricDefinitionUpdate(BaseModel):
    name: Optional[str] = None
    formula: Optional[str] = None
    unit: Optional[str] = None
    goal_value: Optional[float] = None
    sort_order: Optional[int] = None


class MetricDefinitionResponse(BaseModel):
    id: int
    target_id: int
    target_name: Optional[str] = None
    name: str
    formula: str
    unit: Optional[str] = None
    goal_value: Optional[float] = None
    sort_order: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class MetricComputeResponse(BaseModel):
    metric_id: int
    name: str
    formula: str
    value: float
    unit: Optional[str] = None
    goal_value: Optional[float] = None
    period: Optional[str] = None


class DashboardWidgetCreate(BaseModel):
    metric_id: Optional[int] = None
    target_id: Optional[int] = None
    widget_type: str = "number"
    period_type: str = "current_month"
    position_x: int = 0
    position_y: int = 0
    width: int = 1
    title_override: Optional[str] = None


class DashboardWidgetUpdate(BaseModel):
    metric_id: Optional[int] = None
    target_id: Optional[int] = None
    widget_type: Optional[str] = None
    period_type: Optional[str] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None
    width: Optional[int] = None
    title_override: Optional[str] = None


class DashboardWidgetResponse(BaseModel):
    id: int
    owner_id: int
    metric_id: Optional[int] = None
    metric_name: Optional[str] = None
    target_id: Optional[int] = None
    target_name: Optional[str] = None
    widget_type: str
    period_type: str
    position_x: int
    position_y: int
    width: int
    title_override: Optional[str] = None


class DashboardWidgetComputedResponse(DashboardWidgetResponse):
    value: Optional[float] = None
    unit: Optional[str] = None
    goal_value: Optional[float] = None


class FinanceTransactionUpdate(BaseModel):
    occurred_at: Optional[datetime] = None
    amount: Optional[float] = None
    direction: Optional[str] = None
    status: Optional[str] = None
    account_id: Optional[int] = None
    to_account_id: Optional[int] = None
    transfer_group_id: Optional[str] = None
    target_id: Optional[int] = None
    article_id: Optional[int] = None
    counterparty_name: Optional[str] = None
    description: Optional[str] = None


class FinanceAccountBalance(BaseModel):
    account_id: int
    account_code: str
    account_name: str
    income_total: float
    expense_total: float
    balance: float


class FinancePnlRow(BaseModel):
    period: str
    income: float
    expense: float
    profit: float


class FinanceAnalyticsKpiBlock(BaseModel):
    income_total: float
    expense_total: float
    profit_total: float
    prev_income_total: float
    prev_expense_total: float
    prev_profit_total: float
    income_delta: float
    expense_delta: float
    profit_delta: float
    overdue_payments_3_count: int
    overdue_payments_10_count: int
    unclassified_transactions_count: int
    unclassified_transactions_amount: float


class FinanceAnalyticsTargetBreakdownRow(BaseModel):
    target_id: Optional[int] = None
    target_code: str
    target_name: str
    income: float
    expense: float
    profit: float


class FinanceAnalyticsExpenseBreakdownRow(BaseModel):
    article_id: Optional[int] = None
    article_name: str
    cost_kind: Optional[str] = None
    amount: float


class FinanceAnalyticsSummaryResponse(BaseModel):
    date_from: date
    date_to: date
    kpi: FinanceAnalyticsKpiBlock
    pnl: List[FinancePnlRow]
    target_breakdown: List[FinanceAnalyticsTargetBreakdownRow]
    expense_breakdown: List[FinanceAnalyticsExpenseBreakdownRow]
    account_balances: List[FinanceAccountBalance]


class UnitEconomicsKpi(BaseModel):
    revenue: float
    marketing_sales_cost: float
    variable_cost: float
    gross_profit: float
    gross_margin_pct: float
    active_students: int
    new_students: int
    churned_students: int
    arpu: float
    cac: float
    monthly_gross_profit_per_student: float
    churn_pct: float
    lifetime_months: float
    ltv: float
    ltv_cac_ratio: float
    payback_months: float


class UnitEconomicsFunnel(BaseModel):
    leads: int
    trials: int
    sales: int
    lead_to_trial_pct: float
    trial_to_sale_pct: float
    cpl: float
    cpt: float


class UnitEconomicsRetention(BaseModel):
    month_3_pct: float
    month_6_pct: float
    month_12_pct: float


class UnitEconomicsCohortRow(BaseModel):
    cohort: str
    students: int
    revenue: float
    gross_profit: float
    arpu: float
    retention_3_pct: float
    retention_6_pct: float
    retention_12_pct: float


class UnitEconomicsResponse(BaseModel):
    model_id: int
    target_id: Optional[int] = None
    period: str
    currency: str = "RUB"
    kpi: UnitEconomicsKpi
    funnel: UnitEconomicsFunnel
    retention: UnitEconomicsRetention
    cohorts: List[UnitEconomicsCohortRow]
    notes: List[str]


class FinanceLedgerTransactionRow(BaseModel):
    id: int
    occurred_at: Optional[datetime] = None
    amount: float
    direction: str
    target_code: Optional[str] = None
    target_name: Optional[str] = None
    article_id: Optional[int] = None
    article_name: Optional[str] = None
    counterparty_name: Optional[str] = None
    description_raw: Optional[str] = None


class FinanceManualTransactionCreate(BaseModel):
    account_id: int
    amount: float
    direction: str  # income | expense | transfer
    occurred_at: date
    article_id: Optional[int] = None
    target_id: Optional[int] = None
    description: Optional[str] = None
    # Для direction=transfer: счёт-назначения (обязателен при переводе)
    to_account_id: Optional[int] = None


class FinanceStudentAccountCreate(BaseModel):
    student_id: int
    name: str


class PLReportCell(BaseModel):
    fact: float = 0.0
    plan: float = 0.0


class CommandCenterKpi(BaseModel):
    total_balance: float
    income_month: float
    expense_month: float
    net_profit_month: float
    net_margin_month: float
    income_delta_pct: float
    expense_delta_pct: float
    profit_delta: float
    balance_delta: float


class CommandCenterAccount(BaseModel):
    id: int
    code: str
    name: str
    balance: float
    balance_delta: float
    income_month: float
    expense_month: float


class CommandCenterProjectColumn(BaseModel):
    target_id: Optional[int] = None
    target_code: str
    target_name: str
    income: float
    variable_expense: float
    fixed_expense: float
    other_expense: float
    gross_profit: float
    net_profit: float
    net_margin: float


class CommandCenterCashFlowPoint(BaseModel):
    period: str
    income: float
    expense: float
    net: float


class CommandCenterTransaction(BaseModel):
    id: int
    occurred_at: Optional[datetime] = None
    amount: float
    direction: str
    account_name: Optional[str] = None
    target_id: Optional[int] = None
    target_name: Optional[str] = None
    article_name: Optional[str] = None
    description: Optional[str] = None


class CommandCenterAlert(BaseModel):
    type: str
    count: int
    message: str


class CommandCenterResponse(BaseModel):
    period: str
    kpi: CommandCenterKpi
    accounts: List[CommandCenterAccount]
    projects: List[CommandCenterProjectColumn]
    personal_projects: List[CommandCenterProjectColumn]
    cashflow: List[CommandCenterCashFlowPoint]
    recent_transactions: List[CommandCenterTransaction]
    alerts: List[CommandCenterAlert]


class PLReportRow(BaseModel):
    row_type: str  # header | article | total | calculated | spacer
    id: Optional[int] = None
    name: str = ""
    key: Optional[str] = None
    code: Optional[str] = None
    level: int = 0
    direction: Optional[str] = None
    cost_kind: Optional[str] = None
    color: Optional[str] = None
    bold: bool = False
    is_percent: bool = False
    cells: Dict[str, float] = {}
    plan_cells: Dict[str, float] = {}
    total_fact: float = 0.0
    total_plan: float = 0.0


class PLReportResponse(BaseModel):
    model_id: int
    target_id: Optional[int] = None
    periods: List[str]
    rows: List[PLReportRow]


__all__ = [name for name in globals() if not name.startswith("_")]
