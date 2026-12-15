# Transporte del adaptador

El padre inicia Python aislado en Wine, sin shell y con entorno reducido. La primera línea del pipe heredado contiene una clave aleatoria de 256 bits y la política de sesión. Cada trama posterior firma con HMAC-SHA256 secuencia, dirección y JSON. Un fallo de integridad descarta el proceso. 64 KiB por solicitud, 4 MiB por respuesta, tiempo total de intercambio acotado y una reconexión de lectura. El hijo finaliza con EOF. La única entrada de ejecución es interna y comprueba cuenta demo, libro, caducidad y mercado. No existe listener ni API pública order_send. El rol de padre se confía al proceso local aislado mediante permisos del SO. Arrancar otro programa con el mismo usuario de Wine queda fuera de esta frontera.

La identidad de lectura se fija al primer acceso. En ejecución se configura antes de arrancar. No se llama login o symbol_select. Los símbolos deben estar disponibles en el terminal. Los errores IPC incluyen el código last_error cuando existe.
