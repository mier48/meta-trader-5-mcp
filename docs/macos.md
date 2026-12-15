# macOS

Se busca la aplicación oficial en /Applications y el prefijo net.metaquotes.wine.metatrader5 de Application Support. El ejecutable de Wine puede llamarse wine o wine64. El runtime embebido amd64 se ejecuta mediante la unidad Z del prefijo, sin instalar pip en Wine. En Apple Silicon requiere traducción compatible. El diagnóstico de archivos no garantiza que Rosetta, el IPC ni la sesión funcionen.

El instalador fija SHA-256 de CPython 3.12.10 embeddable (contrastado con el digest del bundle Sigstore publicado), NumPy 1.26.4 y MetaTrader5 5.0.6231 (metadatos PyPI). No comprueba la firma de procedencia completa. La distribución embebida de Python y NumPy 1.x requieren revisión de actualizaciones y compatibilidad antes del despliegue. No redistribuir el runtime sin revisar las licencias. Un manifiesto detecta cambios locales accidentales. Un atacante con el mismo usuario puede reemplazarlo.
