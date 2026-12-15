# Convenciones numéricas

get_indicators consume cierres desde índice 1, orden ascendente, n entre 2 y 100. Se requieren max(34, 2n, n+2) barras. Sin interpolación. OHLC inválido, secuencia invertida o calentamiento insuficiente fallan. Los gaps incluyen fines de semana y se cuentan por diferencia temporal, con umbral de 31 días en MN1.

SMA es la media de n cierres. EMA usa semilla SMA y 2/(n+1). MACD resta EMA26 a EMA12, señal EMA9 de las diferencias alineadas. RSI suaviza subidas y bajadas con Wilder (1/n), neutral 50 si ambas son cero. ATR suaviza max(H,Cprev) menos min(L,Cprev). ADX suaviza con Wilder el DX de movimientos direccionales dominantes suavizados, 100 por diferencia absoluta dividida entre suma, cero si no hay movimiento.

Bollinger usa dos desviaciones poblacionales. Donchian incluye extremos de n barras. Estocástico rápido K sobre esos extremos, neutral 50, D media de tres K. VWAP móvil de precio típico HLC/3 por volumen real si toda la ventana es positiva, si falta usa ticks, nulo si no hay volumen. Volatilidad muestral de n retornos logarítmicos por barra sin anualizar. Extremos de sesión del día UTC de la última barra, solo tramo observado. No equivale al calendario de negociación del broker.
