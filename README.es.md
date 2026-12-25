# experimentacion-funciones-ia

**Cómo ejecutar, dimensionar y juzgar un test A/B de una función con IA: un simulador con semilla y efecto verdadero conocido, un cálculo de tamaño de muestra verificado contra simulación, nueve errores clásicos medidos con su daño y su arreglo, una regla de decisión publicar / iterar / detener congelada antes de ver los datos y un PRD de medición, todo reproducible sin conexión.**

> Documentos principales (en inglés): [README.md](README.md), [reports/analysis.md](reports/analysis.md), [docs/decision-rule.md](docs/decision-rule.md), [docs/measurement-prd.md](docs/measurement-prd.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/risk-matrix.md](docs/risk-matrix.md).

**Los datos son sintéticos y la función es inventada.** Un simulador de un asistente de soporte con IA (una respuesta instantánea que puede evitar que el contacto llegue a un agente, más un borrador de respuesta para el agente) pone un efecto conocido en los datos, así cada estimación se compara con la verdad. Esto demuestra un **método**; **no** demuestra que un asistente de IA ahorre tiempo a nadie, y ninguna cifra de aquí debe citarse como mejora real.

## Qué contiene

Simulador con verdad exacta → plan (piloto, tamaño de muestra, validado contra simulación) → plan congelado (`config/prereg.json` más un hash SHA-256) → nueve errores medidos (mirar antes de tiempo, desajuste de proporciones entre grupos, efecto novedad, paradoja de Simpson, autoselección, muchas pruebas, unidades no independientes, reducción de varianza CUPED, métrica que condiciona sobre el tratamiento) → regla de decisión (primero la validez de la asignación, luego el daño en las métricas de resguardo, luego el efecto, luego la futilidad) → evaluación final con semillas reservadas, ejecutada una sola vez.

## Qué se midió (detalle en `reports/analysis.md`)

- **Las fórmulas de tamaño de muestra se sostienen:** a los tamaños planificados, 4,8 % de falsos positivos y 81,9 % de potencia (minutos por contacto), 5,2 % y 79,1 % con CUPED, 4,0 % y 81,0 % (tasa de desvío). El tamaño **planificado** es mayor, 7.700 por grupo, porque las métricas de resguardo exigen más usuarios que la métrica principal.
- **Mirar el panel 10 veces y parar al primer p < 0,05** dio 19,3 % de falsos positivos (nominal 5 %); una prueba secuencial dio 1,3 %, a costa de potencia (57,8 % frente a 86,6 %).
- **Un error de registro** que pierde contactos largos del grupo tratado produjo una "mejora significativa" del 15 % en el 100 % de las corridas cuando el efecto real era cero; la prueba de desajuste de proporciones lo detectó en el 66 %.
- **Autoselección** (los agentes eligen usar la herramienta): efecto aparente de -26 % con efecto real cero. **Simpson:** el signo del efecto se invirtió en el 100 % de las corridas hasta estratificar. **Rollout por agente** analizado como si los contactos fueran independientes: 57 % de falsos positivos.
- **Regla de decisión, evaluada una vez con semillas reservadas** (200 experimentos por mundo): nunca publicó un efecto nulo ni uno dañino (400 corridas); publicó un efecto bueno entre el 88 % y el 92 % de las veces; y publicó un efecto trivial de -3 % el 7,5 % de las veces.

## Errores míos que encontraron las pruebas

La potencia de la regla estaba limitada por las métricas de resguardo (74 % publicando un efecto bueno; se subió a 90 % de potencia en ellas); una pérdida de datos se informaba como "experimento sin terminar" en vez de un desajuste de proporciones; escribí de memoria un valor de p equivocado en una prueba; y dos de mis demostraciones iniciales no demostraban lo que decían. Están en el README en inglés.

## Qué NO hace

Nada aquí es un efecto real: el 11 % lo puse yo en el simulador. El simulador y el análisis comparten supuestos. La correlación de CUPED, el margen de las métricas de resguardo y el umbral práctico (-5 %) son inventados. El candado del plan es un hash, no un control de acceso. No incluye análisis bayesiano, experimentos con interferencia, efectos heterogéneos, ni una prueba A/A sobre tráfico real.
* **La reproducción exacta depende de las versiones de las bibliotecas.** `requirements.txt` no fija numpy/scipy. En Python 3.12 (numpy 2.5.5, scipy 1.18.1) el informe y el cuaderno se reproducen; en 3.11 pip instala numpy 2.4.6 / scipy 1.17.1 y una celda Monte Carlo difirió 2,0 puntos (detección SRM 68,3 % contra 66,3 %, con error estándar ~1,9 puntos). Las 101 pruebas pasan en 3.11 y 3.12; el CI solo exige la reproducción exacta en 3.12. Lo encontró agregar 3.11 a la matriz de CI.

## Cómo correrlo

```bash
pip install -r requirements.txt
python -W ignore -m unittest discover -s tests -t .     # 101 pruebas
python -m abtest decide --world harmful                  # un experimento a través de la regla congelada
python -m abtest report --check                          # ¿se reproduce el informe publicado?
python scripts/run_notebook.py --check                   # el cuaderno se ejecuta sin interfaz y sus salidas coinciden
```

Hecho con un asistente de IA; ver [AI-USAGE.md](AI-USAGE.md).
