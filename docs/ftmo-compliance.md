# FTMO CFD · versión y comprobación 2026-12-15

Cada informe devuelve fuentes y versión. Confirmar contrato y fase en Account MetriX. DNS y nombre del servidor no definen producto. Los porcentajes se aplican al capital inicial del ciclo. Véanse [objetivos](https://ftmo.com/en/trading-objectives/) y [Free Trial](https://ftmo.com/en/ftmo-free-trial/).

|Producto|Diaria|Pérdida máxima|Meta|Días mínimos|Consistencia|
|---|---:|---|---|---|---|
|trial_2|5 %|10 % fija|5 %|2|—|
|challenge_2 / verification|5 %|10 % fija|10 % / 5 %|4|—|
|account_2|5 %|10 % fija|—|—|—|
|trial_1 / challenge_1 / account_1|3 %|10 % máximo al cierre diario|5 % / 10 % / —|—|50 %|
|instant / trial_instant|3 %|10 % máximo intradía de saldo|—|—|30 %|

Equity se obtiene del terminal con flotante ya incluido. El saldo de cada medianoche Europe/Prague se reconstruye con deals, comisiones, fee y swap desde inception. Se resta la tolerancia diaria a ese saldo. Ante datos incompatibles, aportes o retiradas no clasificados, se bloquea el aumento. Se rechaza también la igualdad proyectada como margen de seguridad local. Consistencia compara el mejor día con beneficio total. En legacy_challenge_1 y legacy_account_1 usa días positivos según la [transición del 12 de octubre de 2026](https://ftmo.com/en/blog/trading-updates/trading-update-8-oct-2026/). Es un objetivo, no un incumplimiento automático. La meta requiere posiciones cerradas. Trial exige vencimiento explícito. Confirmar externamente 14 días, primera actividad antes del límite de 7 días y cierre al superar objetivos. No se modelan reinicios por premio ni fusiones automáticamente.

[Swing](https://ftmo.com/en/faq/what-is-the-swing-account-type-and-how-does-it-work/) se limita a dos pasos. En cuentas posteriores Standard e Instant se exige calendario explícito por símbolo con caducidad. [Noticias](https://ftmo.com/faq/can-i-trade-news/) ±120 s incluso en cierres y [pausas mayores de dos horas](https://ftmo.com/faq/can-i-hold-positions-overnight-or-over-the-weekend/) también requieren control humano. El motor bloquea aperturas en la ventana de cierre definida por ttl. No puede impedir un SL, TP o activación pendiente posterior, ni cerrar por su cuenta. Las reglas sobre [prácticas prohibidas](https://ftmo.com/en/forbidden-trading-practices/) incluyen hiperactividad por encima de 2 000 solicitudes diarias. El contador propio no observa otros EAs. No usar simultáneamente otras fuentes de ejecución ni interpretar el informe como certificación. FTMO Futures queda fuera del ámbito MT5 CFD.

Para trial_inactive_estimate se resta una semana al vencimiento configurado de una prueba de 14 días. Sin entrada anterior a esa frontera, se deniega aumentar riesgo. La comprobación es conservadora y requiere confirmar el vencimiento efectivo en origen.
