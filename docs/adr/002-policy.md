# ADR 002 · Capacidad financiera explícita (aceptada)

Una cuenta con permiso de escritura debe ser demo incluso con firma humana. La aprobación es una firma Ed25519 externa sobre contenido, cuenta, configuración, vigencia e ID. El agente no obtiene la clave de firma. La operación incierta reserva capacidad y requiere conciliación. Es preferible perder disponibilidad a repetir una operación. Los cierres y cancelaciones se determinan por ticket y datos actuales. Paper usa cotizaciones y cálculos del puerto, con contabilidad separada.
