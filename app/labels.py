"""The Spanish labels that the analyst sees and the README publishes."""

from app.core.receipt import FieldName

FIELD_LABELS = {
    FieldName.EMPLOYEE_NAME: "Nombre del empleado",
    FieldName.EMPLOYEE_RFC: "RFC del empleado",
    FieldName.EMPLOYEE_CURP: "CURP del empleado",
    FieldName.EMPLOYER_NAME: "Nombre del empleador",
    FieldName.PERIOD_START: "Inicio del periodo",
    FieldName.PERIOD_END: "Fin del periodo",
    FieldName.PAYROLL_TYPE: "Tipo de nómina",
    FieldName.TOTAL_EARNINGS: "Total de percepciones",
    FieldName.TOTAL_DEDUCTIONS: "Total de deducciones",
    FieldName.NET_PAY: "Neto a pagar",
    FieldName.EARNING_LINES: "Renglones de percepciones",
    FieldName.DEDUCTION_LINES: "Renglones de deducciones",
    FieldName.TOTAL_OTHER_PAYMENTS: "Total de otros pagos",
    FieldName.OTHER_PAYMENT_LINES: "Renglones de otros pagos",
}
