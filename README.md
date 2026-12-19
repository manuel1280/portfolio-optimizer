# Optimizador de portafolios

API en Python que recibe retornos diarios y devuelve el portafolio con mayor retorno histórico, sin pasar de un límite de riesgo ni de un peso máximo por activo.

```bash
curl -X POST https://jb-portfolio-optimizer-c42ade125636.herokuapp.com/optimize-portfolio \
  -H "Content-Type: multipart/form-data" \
  -F "file=@returns.csv" \
  -F "risk_level=1.0" \
  -F "max_weight=0.15"
```

```json
{ "optimal_portfolio": { "SPY US Equity": 0.15, "FTEC US Equity": 0.056001, "...": 0.0 } }
```

El servicio está publicado en <https://jb-portfolio-optimizer-c42ade125636.herokuapp.com>, con documentación interactiva en [`/docs`](https://jb-portfolio-optimizer-c42ade125636.herokuapp.com/docs).

## Parámetros

| Campo | Significado |
|---|---|
| `file` | CSV con fechas en las filas y tickers en las columnas. Retornos en decimales (`0.01` = 1 %). |
| `risk_level` | CVaR máximo **relativo al portafolio equiponderado**. `1.0` permite el mismo riesgo que repartir todo por igual; `0.8`, un 20 % menos. |
| `max_weight` | Peso máximo por activo, entre 0 y 1. |

Los pesos son positivos y suman 1, salvo el redondeo a seis decimales. Los errores de datos devuelven `422` con una explicación. Si el riesgo pedido es inalcanzable, el mensaje dice cuál es el mínimo posible.

## Método: media-CVaR

Maximizo el retorno diario promedio con un límite al CVaR del 95 %, que es la pérdida promedio en el 5 % de los peores días. Uso la formulación de Rockafellar y Uryasev (2000).

**Por qué CVaR y no volatilidad.** La volatilidad castiga igual las subidas y las bajadas. El CVaR solo mira las pérdidas grandes, que son las que le importan a quien invierte, y no supone que los retornos sean normales.

**Por qué esta formulación.** Convierte el problema en un programa lineal. La solución es un óptimo global y se calcula rápido: unos 10 ms con el archivo del ejercicio y 0,3 s con 100 activos y 10 años de datos, en mi computador.

**Por qué el riesgo es relativo.** Primero definí `risk_level` como CVaR diario en porcentaje. Con el archivo del ejercicio y `max_weight=0.15`, el mínimo posible es 1,26 %, así que el ejemplo del enunciado (`risk_level=1.0`) no tenía solución. Medido contra el portafolio equiponderado, `1.0` siempre tiene solución y significa lo mismo con cualquier grupo de activos. A cambio, no es un límite absoluto: si todos los activos son riesgosos, `1.0` también lo es.

Resultados con el archivo del ejercicio y `max_weight=0.15`:

| Portafolio | Retorno anual | Volatilidad anual | CVaR diario |
|---|---|---|---|
| Equiponderado | 17,7 % | 15,1 % | 2,11 % |
| `risk_level=0.8` | 18,3 % | 12,2 % | 1,69 % |
| `risk_level=1.0` | 21,7 % | 15,2 % | 2,11 % |
| `risk_level=1.2` | 23,7 % | 17,9 % | 2,53 % |

## Limitaciones

- **El pasado no predice el futuro.** Los resultados de la tabla están medidos sobre los mismos datos con los que se optimizó. El retorno promedio de dos años es una estimación con mucho ruido y favorece a lo que ya subió; `max_weight` limita ese efecto, pero no lo elimina. Antes de usarlo con dinero real haría pruebas fuera de muestra y compararía con retornos esperados menos dependientes del historial, como Black-Litterman.
- **Los datos parecen no incluir dividendos.** BIL, un ETF de letras del Tesoro, cae cerca de 0,4 % al inicio de casi todos los meses y termina con retorno cercano a cero. Eso es lo que se ve cuando se usa el precio sin sumar los pagos. Perjudica a BIL y a CEMB frente a las acciones, y convendría usar retornos totales.
- **El 5 % de los peores días son pocos datos.** Con 501 días, el CVaR se apoya en unas 25 observaciones.
- **Se descartan los días con algún dato faltante**, como la primera fila del archivo. Un activo con poca historia acorta la de todos.
- No considera costos de transacción ni impuestos.

## Desarrollo

Requiere Python 3.13.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
.venv/bin/pytest
```

El archivo del ejercicio no está en el repositorio. Para correr también esa prueba, guárdalo en `examples/returns.csv`.

| Archivo | Contenido |
|---|---|
| `app/main.py` | Endpoint y validación de parámetros |
| `app/returns.py` | Lectura y validación del CSV |
| `app/optimizer.py` | Modelo de optimización |

La propuesta para producción está en [ARQUITECTURA.md](ARQUITECTURA.md). Desarrollé el ejercicio con ayuda de Claude Code.
