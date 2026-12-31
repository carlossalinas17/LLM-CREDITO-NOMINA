"""The Spanish labels that the analyst sees and the README publishes."""

from app.core.capacity import WithheldReason
from app.core.identifiers import IdentifierProblem
from app.core.receipt import FieldName
from app.core.review import ReviewReason
from app.settings import (
    EMBEDDING_INPUT_TOKENS,
    MAX_BODY_BYTES,
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    MAX_PRICED_INPUT_TOKENS,
    MAX_QUESTION_CHARS,
    MAX_XML_BYTES,
    ErrorCode,
    Mode,
    Origin,
)

_MB = 1024 * 1024
_KB = 1024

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

REVIEW_REASON_LABELS: dict[ReviewReason | IdentifierProblem, str] = {
    ReviewReason.UNPARSED_VALUE: "El valor impreso no tiene un formato válido.",
    ReviewReason.MISSING_VALUE: "No se encontró el valor en el recibo.",
    ReviewReason.MISSING_EVIDENCE: "Falta el fragmento del recibo que respalda el valor.",
    ReviewReason.EVIDENCE_NOT_IN_SOURCE: "El fragmento citado no está en el texto del recibo.",
    ReviewReason.VALUE_NOT_IN_EVIDENCE: "El fragmento citado no contiene el valor.",
    ReviewReason.NET_PAY_MISMATCH: (
        "Percepciones más otros pagos menos deducciones no es igual al neto a pagar."
    ),
    ReviewReason.NO_INCOME_TOTAL: "El recibo no tiene total de percepciones ni de otros pagos.",
    ReviewReason.LINE_TOTALS_MISMATCH: "La suma de los renglones no es igual al total impreso.",
    ReviewReason.PERIOD_INCOHERENT: "El periodo no tiene dos fechas válidas y en orden.",
    ReviewReason.UNREADABLE_DOCUMENT: "No se pudo abrir el archivo como PDF.",
    ReviewReason.NO_READABLE_TEXT: "El PDF no contiene texto que se pueda leer.",
    ReviewReason.EXTRACTION_REJECTED: "La respuesta del modelo no tiene la estructura pedida.",
    ReviewReason.REFERENCE_UNREADABLE: "No se pudo leer el XML del recibo.",
    ReviewReason.REFERENCE_MISMATCH: "No coincide con el XML del recibo.",
    ReviewReason.EXTRAORDINARY_PAYROLL: "El recibo es de una nómina extraordinaria.",
    IdentifierProblem.RFC_FORMAT: "El RFC no tiene el formato de una persona física.",
    IdentifierProblem.RFC_CHECK_DIGIT: "El dígito verificador del RFC no es correcto.",
    IdentifierProblem.CURP_FORMAT: "La CURP no tiene un formato válido.",
}

WITHHELD_REASON_LABELS = {
    WithheldReason.REQUIRED_FIELD_IN_REVIEW: "Hay campos obligatorios en revisión.",
    WithheldReason.EXTRAORDINARY_PAYROLL: (
        "Una nómina extraordinaria no refleja el ingreso regular del empleado."
    ),
}

ORIGIN_LABELS = {
    Origin.RECORDED: "Respuesta grabada",
    Origin.LIVE: "Respuesta en vivo",
    Origin.NOT_CALLED: "No se consultó al modelo",
}

MODE_LABELS = {
    Mode.PUBLIC: "Demo pública con respuestas grabadas",
    Mode.LOCAL_REPLAY: "Modo local con respuestas grabadas",
    Mode.LOCAL_LIVE: "Modo local con llamadas reales al modelo",
}

# Fixed texts: an error never repeats what was sent.
ERROR_LABELS = {
    ErrorCode.INVALID_REQUEST: "La solicitud no tiene el formato esperado.",
    ErrorCode.NOT_FOUND: "La dirección solicitada no existe.",
    ErrorCode.METHOD_NOT_ALLOWED: "Esta dirección no acepta ese tipo de solicitud.",
    ErrorCode.UNKNOWN_ITEM: "El elemento solicitado no está en la lista de la demo.",
    ErrorCode.PUBLIC_DEMO: (
        "La demo pública no recibe archivos ni preguntas libres. Elija un elemento de sus listas."
    ),
    ErrorCode.FORBIDDEN_REQUEST: (
        "Esta solicitud solo se acepta desde la página de la demo en este equipo."
    ),
    ErrorCode.TOO_LARGE: (
        f"La solicitud es demasiado grande. Un PDF puede tener hasta {MAX_PDF_BYTES // _MB} MB, "
        f"un XML hasta {MAX_XML_BYTES // _MB} MB y cualquier otra solicitud hasta "
        f"{MAX_BODY_BYTES // _KB} KB."
    ),
    ErrorCode.PDF_TOO_LARGE: f"El PDF supera el límite de {MAX_PDF_BYTES // _MB} MB.",
    ErrorCode.XML_TOO_LARGE: f"El XML supera el límite de {MAX_XML_BYTES // _MB} MB.",
    ErrorCode.TOO_MANY_PAGES: f"El PDF supera el límite de {MAX_PDF_PAGES} páginas.",
    ErrorCode.QUESTION_LENGTH: (
        f"La pregunta debe tener entre 1 y {MAX_QUESTION_CHARS} caracteres, y no solo espacios."
    ),
    ErrorCode.NO_RECORDING: (
        "No hay una respuesta grabada para este contenido. "
        "Para obtener una nueva se necesita el modo con llamadas reales."
    ),
    ErrorCode.QUESTION_TOO_LONG_FOR_MODEL: (
        "La pregunta es demasiado larga para el modelo de búsqueda, que lee menos de "
        f"{EMBEDDING_INPUT_TOKENS} tokens (fragmentos de palabra). Use menos palabras."
    ),
    ErrorCode.INPUT_TOO_LONG: (
        "El texto es demasiado largo para una llamada real: se estima que supera el límite de "
        f"{MAX_PRICED_INPUT_TOKENS:,} tokens (fragmentos de palabra). No se hizo la llamada."
    ),
    ErrorCode.CALL_CAP_REACHED: (
        "Se alcanzó el número máximo de llamadas reales de la demo. No se hizo la llamada."
    ),
    ErrorCode.BUDGET_REACHED: (
        "El presupuesto que queda no cubre otra llamada real. No se hizo la llamada."
    ),
    ErrorCode.EMBEDDING_MODEL_MISSING: (
        "El modelo de búsqueda no está instalado en este equipo o no se pudo ejecutar. "
        "No se hizo la llamada."
    ),
    ErrorCode.LIVE_CALL_FAILED: (
        "La llamada real al modelo falló o no hubo respuesta. Es posible que se haya cobrado."
    ),
    ErrorCode.NOT_READY: "La demo no está disponible: no se pudieron cargar sus datos.",
    ErrorCode.INTERNAL_ERROR: "Ocurrió un error inesperado. Intente de nuevo.",
}

# Each label says what the rules must find in that sample.
SAMPLE_LABELS = {
    "nomina-004": "Recibo correcto con un préstamo vigente",
    "nomina-001": "Recibo correcto sin préstamos",
    "nomina-022": "Nómina extraordinaria",
    "nomina-025": "Neto a pagar alterado",
    "nomina-026": "RFC con dígito verificador incorrecto",
    "nomina-030": "Recibo que cuadra, pero no coincide con su XML",
}
