# Protocolo de operaciones

Las acciones se preparan con clave de idempotencia. Una reserva exclusiva de riesgo por cuenta serializa las nuevas propuestas hasta envío, caducidad o rechazo. Se prefiere este límite conservador a repartir presupuestos incompletos. La revalidación repite cuenta, cartera, cotización, límites, calendario y order_check. El contenido original no se modifica. Una nueva propuesta requiere otra clave.

CREATED → VALIDATED → AWAITING_APPROVAL si procede → APPROVED → SUBMITTED durable antes de enviar. Retcodes 10008, 10009 y 10010 significan colocación, finalización y ejecución parcial. Para cambios de protección FILLED significa petición completada, sin inferir un nuevo deal. Ante una respuesta perdida queda UNKNOWN, se activa el bloqueo y no hay reenvío. Un SUBMITTED sin respuesta tras caída se trata igualmente como incierto. El comentario y magic identifican la operación cuando el broker los conserva. No hay garantía de exactamente una vez.
