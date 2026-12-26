# RTB Financial UI Design

Read in English: [README.md](README.md)

## Qué es

Una skill de diseño para agentes de programación con IA que propone, itera e implementa interfaces para paneles financieros — trading, backtesting, Monte Carlo, walk-forward y order flow. Fue creada para los proyectos RTB (RTB-MT5, RTB-Flow y RTB-Flow Public), pero funciona para cualquier interfaz financiera. Coordina herramientas de diseño existentes, preserva la semántica financiera y delega la evaluación final en `rtb-financial-ui-audit` cuando esa skill está disponible.

## Lo que nunca hace

- Cambiar cálculos, estrategias, fórmulas o resultados por motivos estéticos.
- Ocultar pérdidas, usar escalas engañosas o reetiquetar bandas de confianza, predictivas y percentiles.
- Inventar métricas, unidades o valores; un dato faltante se muestra como `not available`.
- Ejecutar operaciones ni ninguna operación financiera real.
- Presentar ejemplos sintéticos como resultados reales — los mockups se etiquetan `Synthetic example · not live data`.

Ver [integridad financiera](references/financial-integrity.md) para la lista completa de semánticas protegidas.

## Requisitos

| Requisito | Para qué |
| --- | --- |
| Python 3 | Ejecuta `rtb-design-deps`, el asistente de dependencias |
| Git | Clona el repositorio y trae las actualizaciones |
| Un agente compatible | Gentle Shell (Pi), Pi, Claude Code o Codex — ver [compatibilidad entre agentes](references/agent-compatibility.md) |
| Gentle Shell para el canvas nativo | El canvas y los comentarios solo existen en Gentle Shell; los demás agentes trabajan con archivos HTML autocontenidos |
| `rtb-financial-ui-audit` | Opcional; solo para la evaluación final |

## Instalación

`<skill>` significa la ruta absoluta de la carpeta clonada `rtb-financial-ui-design` dentro de este repositorio.

1. Clonar el repositorio:

```sh
git clone https://github.com/ramtraderbook/rtb-financial-ui-design.git
```

2. Crear los directorios de descubrimiento si no existen y enlazar la skill en ambos. En Windows, ejecutar en el Símbolo del sistema:

```cmd
mklink /J "%USERPROFILE%\.agents\skills\rtb-financial-ui-design" "<skill>"
mklink /J "%USERPROFILE%\.claude\skills\rtb-financial-ui-design" "<skill>"
```

En Linux o macOS:

```sh
ln -s "<skill>" "$HOME/.agents/skills/rtb-financial-ui-design"
ln -s "<skill>" "$HOME/.claude/skills/rtb-financial-ui-design"
```

3. Opcionalmente, agregar un lanzador `rtb-design-deps` en un directorio que esté en tu PATH, reemplazando `<python>` por la ruta absoluta del intérprete de Python. En POSIX — guardar como `rtb-design-deps` y darle permiso de ejecución:

```sh
#!/bin/sh
exec "<python>" "<skill>/scripts/rtb_design_deps.py" "$@"
```

En Windows — guardar como `rtb-design-deps.cmd`:

```cmd
@echo off
"<python>" "<skill>\scripts\rtb_design_deps.py" %*
```

Sin el lanzador, ejecutar `"<python>" "<skill>/scripts/rtb_design_deps.py"` directamente.

4. Reiniciar el agente o abrir una sesión nueva para que descubra la skill. Más adelante se actualiza con `git pull` dentro del repositorio clonado.

## Cómo invocar

| Agente | Invocación |
| --- | --- |
| Gentle Shell / Pi | `/skill:rtb-financial-ui-design <pedido>` |
| Claude Code | `/rtb-financial-ui-design <pedido>` |
| Codex | `$rtb-financial-ui-design <pedido>` |
| Cualquier agente | Pedirlo de forma natural: «Utiliza RTB Financial UI Design para rediseñar la sección de robustez» |

## Abrir el agente en el proyecto que quieres diseñar

Iniciar el agente — o la sesión de Gentle Shell — en el proyecto cuya interfaz se quiere diseñar. Los artboards se escriben en la carpeta `design/<slug>/` de ese proyecto, porque Gentle Design sirve `design/` desde el directorio de trabajo de la sesión. Los artboards son propuestas, no código de producción; los worktrees son solo para la implementación.

## Cómo funciona

1. **Entender e inspeccionar los datos.** La skill establece objetivo, audiencia y restricciones, inspecciona la interfaz actual y descubre el contrato de datos de la sección objetivo: campos, unidades, precisión y formato, criterios y umbrales de veredicto, rangos de fechas. Los datos faltantes se registran en el brief, nunca se inventan.
2. **Proponer.** Para rediseños importantes o exploración se reciben las tres propuestas más sólidas y estructuralmente distintas al mismo tiempo. Los cambios pequeños usan la vía rápida: inspeccionar, cambio puntual y verificaciones proporcionales — sin tres variantes ni investigación completa.
3. **Revisar.** En Gentle Shell los artboards se abren en el canvas nativo y los comentarios se aplican al artboard al que apuntan. Los demás agentes reciben archivos HTML autocontenidos en `design/<slug>/` con los mismos contratos `design.json` y `comments.json`. No se ofrece un canvas de reemplazo.
4. **Implementar la propuesta elegida.** Después de que se elige y autoriza, la propuesta se implementa en el stack real del proyecto — mediante el handoff nativo en Gentle Shell, o mediante el contrato de archivos documentado en otros agentes.
5. **Auditoría opcional.** `rtb-financial-ui-audit` realiza la evaluación final, el puntaje y la verificación cuando está instalada. Sin ella, la auditoría final se informa como no realizada y el diseño sigue funcionando por sí solo.

Ver [flujos de trabajo](references/workflows.md), [integración con Gentle](references/gentle-design-integration.md) e [integración con la auditoría](references/audit-integration.md) para los contratos completos.

## Ejemplos de pedidos

| Intención | Inglés | Español |
| --- | --- | --- |
| Diseñar algo nuevo | "Design a dashboard for the walk-forward results" | «Diseña un panel para los resultados de walk-forward» |
| Rediseñar | "Redesign this table so it looks more professional" | «Rediseña esta tabla para que sea más profesional» |
| Explorar | "Research other ways to present these statistical results" | «Investiga otras formas de presentar estos resultados estadísticos» |
| Comparar | "Give me three design alternatives for the robustness section" | «Dame tres alternativas de diseño para la sección de robustez» |
| Iterar una propuesta | "Change proposal B according to my comments" | «Modifica la propuesta B según mis comentarios» |
| Implementar y auditar | "Implement the design I selected and then run the audit" | «Implementa el diseño que seleccioné y luego realiza la auditoría» |
| Sistema de diseño | "Inspect the visual system and tell me what is missing" | «Inspecciona el sistema visual y dime qué falta» |
| Mantenimiento | "Check and update all our design tools" | «Comprueba y actualiza todas nuestras herramientas de diseño» |

## Consejos para buenos pedidos

- Nombrar la pantalla o sección: «la tabla de robustez de Monte Carlo», no «el panel».
- Decir para quién es: tú, un revisor de prop firm, un visitante público.
- Describir qué está mal hoy: demasiado densa, ilegible de un vistazo, sin comparación entre estrategias.
- Indicar las restricciones existentes: stack actual, paleta aprobada, frecuencia de actualización en vivo.

## Mantenimiento

| Comando | Qué hace |
| --- | --- |
| `rtb-design-deps status` | Inventario de las dependencias de diseño instaladas (`--json` para scripts y tareas de solo lectura) |
| `rtb-design-deps check` | Disponibilidad de actualizaciones (`--json --max-age 360` para consultas en caché, `--offline` sin red) |
| `rtb-design-deps doctor` | Diagnostica la instalación local |
| `rtb-design-deps update` | Actualiza de forma selectiva el ecosistema de diseño RTB |
| `rtb-design-deps rollback` | Restaura una versión anterior cuando está soportado; restaura de inmediato y `--dry-run` muestra la vista previa sin cambiar nada |

`rtb-design-deps` administra solo las tres dependencias de esta skill: `financial-ui-patterns`, `financial-ui-styles` y `dashboard-design`. Las dependencias compartidas pertenecen a `rtb-financial-ui-audit` y su `rtb-ui-update`; las herramientas de Gentle Shell las administra Gentle Shell y aquí solo se informan. Nunca ejecutar una actualización masiva de skills en toda la máquina. Ver [mantenimiento](references/maintenance.md) y el [catálogo externo](references/external-tools.md).

## Limitaciones

Verificado en vivo en Windows con Gentle Shell: apertura del canvas, recepción y resolución de comentarios, edición de un artboard a partir de un comentario, el handoff de implementación de `in_progress` a `implemented` y las operaciones reales de `update`, `rollback` y reinstalación de una dependencia administrada — se revisó el diff previo a la instalación, la actualización aprobada la instaló, rollback restauró la instantánea local anterior e informó que estaba desactualizada, y al repetir la actualización aprobada se reinstaló con `check` informando que estaba al día y sin archivos faltantes.

No verificado: la ejecución en Linux y macOS.

No hay instalador automático para la skill: la instalación es el clonado más los dos enlaces anteriores. Las herramientas opcionales requieren autorización y los datos financieros privados nunca se envían a servicios externos sin aprobación.

## Licencia

MIT — ver [LICENSE](LICENSE).
