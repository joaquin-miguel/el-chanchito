# Fase 2 · Rediseño de navegación (`Inicio` vs. `Movimientos`)

Guía de lo reorganizado en la rama `refactor/streamlit-navigation`: separación entre la vista de
consulta rápida (`Inicio`) y la vista de carga/edición (`Movimientos`), más gráfico mensual de 4
barras.

---

## 1. Nueva estructura de páginas (`src/app/main.py`)

| Página | Archivo | Rol |
| --- | --- | --- |
| **Inicio** | `src/app/views/inicio.py` | Foto visual del mes en 1 pantalla: KPIs, regla de presupuesto, **gráfico de 4 barras** (`Ingresos`, `Fijos`, `Cuotas`, `Variables`) y cuadro de cuotas facturadas lado a lado |
| **Movimientos** | `src/app/views/movimientos.py` | Tirita compacta con sobrante y `% usado` en vivo + las 4 pestañas de carga (*Gasto variable*, *Ingreso*, *Compra en cuotas*, *Gastos fijos*) + desplegable de últimos movimientos con filtro rápido (*Todos / Gastos / Ingresos / Cuotas*) |
| **Análisis** | `src/app/views/analisis.py` | Gráficos históricos y proyecciones sobre los marts de dbt (todos los años) |
| **Configuración** | `src/app/views/configuracion.py` | Regla personalizable de distribución del ingreso (`50 / 30 / 20` por defecto) |

---

## 2. Buena práctica de git: limpiar ramas ya mergeadas

Una vez que un Pull Request se mergea en `main`, **conviene borrar la rama** (tanto en GitHub como
en tu compu):
- Todo el historial de commits y la conversación del PR quedan guardados para siempre en `main` y
  en GitHub.
- Dejar ramas viejas solo ensucia `git branch`.

```bash
# 1. Borrar en tu compu TODAS las ramas locales que ya están mergeadas en main
#    (-d en minúscula es 100 % seguro: git se niega a borrar si falta algo sin mergear)
git switch main
git branch --merged main | grep -vE '^\*|main$' | xargs -r git branch -d

# 2. Limpiar referencias locales a ramas que ya borraste en GitHub
git fetch --prune
```

> **Tip en GitHub:** en tu repo → **Settings → General → Pull Requests**, activá la casilla
> **"Automatically delete head branches"**. A partir de ahí, cada vez que mergees un PR, GitHub
> borra la rama remota solo.
