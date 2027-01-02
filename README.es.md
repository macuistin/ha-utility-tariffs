# Utility Tariffs

### Sabe cuánto será tu factura de energía antes de que llegue. En 80 países, con la tarifa real de tu proveedor o con la tuya.

[English](README.md) · [Deutsch](README.de.md) · **Español**

> Esta traducción no la ha revisado un hablante nativo. Si algo suena raro o es incorrecto,
> [avísanos](https://github.com/macuistin/ha-utility-tariffs/issues/new). Si hay alguna diferencia,
> vale la [versión en inglés](README.md). El resto de la documentación está solo en inglés.

<img src="docs/images/readme-logo.png" alt="Logotipo de Utility Tariffs" width="252">

[![Marketplace][hacs-badge]](https://github.com/hacs/integration)
![Instalaciones][analytics-badge]
[![Versión][release-badge]](https://github.com/macuistin/ha-utility-tariffs/releases)
[![Actividad de commits][commits-badge]](https://github.com/macuistin/ha-utility-tariffs/commits/main)
[![Licencia][licence-badge]](LICENSE)

[hacs-badge]: https://img.shields.io/badge/Marketplace-Default-41BDF5.svg
[analytics-badge]: https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.utility_tariffs.total
[release-badge]: https://img.shields.io/github/v/release/macuistin/ha-utility-tariffs
[commits-badge]: https://img.shields.io/github/commit-activity/y/macuistin/ha-utility-tariffs
[licence-badge]: https://img.shields.io/github/license/macuistin/ha-utility-tariffs

- **Tu factura hasta ahora, como la emitirá tu proveedor:** término fijo, tramos y bandas, precios de
  día y de noche, cargos, impuestos, compensación por exportación y tus fechas de facturación.
- **Tu tarifa real en dos minutos:** elige país, proveedor y plan en un repositorio de tarifas
  mantenido. Los precios se actualizan solos cada noche.
- **¿Estás en el plan adecuado?** Tu última factura se calcula de nuevo con cada otro plan y ves lo
  que habría ahorrado el más barato.
- **Tu propia tarifa si la tuya no está:** escribe tus propios precios o añade cualquier suministro
  que se pague por kWh, metro cúbico, litro o kilogramo, con cambios de precio desde el día que
  indiques.

**Instalar:** busca **Utility Tariffs** en el Marketplace (HACS). [Instalación rápida](#instalación-rápida) tiene los pasos.

[hacs-button]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-link]: https://my.home-assistant.io/redirect/hacs_repository/?owner=macuistin&repository=ha-utility-tariffs&category=integration
[add-button]: https://my.home-assistant.io/badges/config_flow_start.svg
[add-link]: https://my.home-assistant.io/redirect/config_flow_start/?domain=utility_tariffs

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/bill-dashboard-light.png">
  <img src="docs/images/bill-dashboard.png" alt="El panel de la factura: la factura hasta ahora, el precio ahora mismo y un mosaico para cada página" width="640">
</picture>

Este es el [panel de la factura](#el-panel-de-la-factura) que viene con la integración. Las imágenes
de esta página usan lecturas de contador de ejemplo con tarifas publicadas.

## Por qué usarla

- **Sigue tu tarifa real.** Elige país, proveedor y plan en un repositorio de tarifas mantenido, con
  planes de 80 países. Guarda la estructura del plan, no un único precio: término fijo,
  tramos, bandas, cargos e impuestos.
- **Calcula la factura completa.** No un precio mayorista: el precio que pagas, con las fechas de
  facturación de tu proveedor, para que la factura hasta ahora coincida con la que recibirás.
- **Puedes definir las tuyas.** Escribe una tarifa que el repositorio no tenga, de electricidad o
  gas, o añade un suministro propio con precio por kWh, metro cúbico, litro, kilogramo o unidad.
  Añade cambios de precio con el día en que empiezan y los días anteriores conservan su precio.
- **Se mantiene al día.** Los cambios de precio se leen del repositorio cada noche, así que un
  precio o un impuesto nuevo no espera a que edites un número.
- **No necesita ningún equipo concreto.** Los precios funcionan solos. Para la factura, dale
  cualquier sensor de energía en kWh que solo suba.

## El panel de la factura

Añade un panel, elige **Utility Tariffs** en Paneles de la comunidad y ya está. No hay que pegar
nada ni instalar ninguna tarjeta. Hay una pestaña para cada tarifa que añadas, electricidad o gas.
Una pestaña muestra la factura hasta ahora y hacia dónde va, el precio ahora mismo y un mosaico para
cada página que hay detrás. Las páginas de abajo son las de electricidad; la pestaña de gas tiene las
que se aplican al gas.

| Página | Qué responde |
| --- | --- |
| Esta factura | ¿Cuánto ha costado cada línea de la factura, hacia dónde va y cómo se compara con la última, día a día y factura a factura? |
| Ahorrar dinero | ¿Qué puedo hacer para pagar menos y cuánto vale cada cambio al mes? |
| Ahorros | ¿Cuánto quitaron de la factura la energía solar y la batería? |
| Mejor momento | ¿Cuándo es más barata la electricidad hoy y cuánto cuesta ahora poner una lavadora o una carga? |
| Historial de tarifas | ¿Cómo han cambiado mis precios y cuándo es el próximo cambio? |
| Eficiencia | ¿Cuánto me cuesta de verdad una unidad, de dónde vino la energía y qué consume siempre? |
| Plan | ¿Cómo está mi plan y cuánto habría costado mi última factura con el siguiente? |

![Las páginas Ahorrar dinero, Ahorros, Mejor momento, Historial de tarifas y Eficiencia](docs/images/bill-dashboard-pages.png)

<p align="center">
  <img src="docs/images/bill-dashboard-this-bill.png" alt="La página Esta factura, línea a línea, día a día y factura a factura, y la página Plan" width="640">
</p>

Sigue el tema claro o el oscuro, se apila en una sola columna en el móvil y muestra sus textos en
alemán, danés, español, francés, holandés, inglés, irlandés, italiano o portugués, según el idioma
de Home Assistant. Una página que necesita un contador que no has configurado, o más historial, lo
dice. La [página del panel](docs/examples/README.md) tiene el detalle y una copia que puedes pegar
y cambiar.

![Las mismas páginas con un tema claro](docs/images/bill-dashboard-pages-light.png)

## ¿Estás en el plan adecuado?

Cada noche, tu última factura completa se vuelve a calcular con todos los demás planes de tu país y
zona, a partir de la energía que registraron tus propios contadores. **Posición del plan** dice
dónde está tu plan y **Ahorro del plan más barato** dice cuánto habría ahorrado el más barato.

<p align="center">
  <img src="docs/images/cheapest-plans.png" alt="La tarjeta de planes más baratos: tu plan clasificado frente a los demás, con la factura que habría dado cada uno" width="420">
</p>

## Precios cada media hora

Un plan con precios cada media hora, como Agile Octopus, se calcula con los precios publicados. Los
precios de mañana aparecen cuando se publican, y nada se adivina antes. Los tramos más barato y más
caro, la valoración del precio y las alertas de precio bajo y alto funcionan con cualquier tarifa.

![El precio de importación de hoy cada media hora en una tarifa dinámica, con el precio ahora, su valoración y el tramo más barato](docs/images/dynamic-prices.png)

## Costes reales en el panel de Energía

Los sensores de precio de importación y exportación sirven como entidades de precio del panel de
Energía. Con un contador de importación configurado, la integración también escribe estadísticas de
coste y de crédito por exportación que incluyen el término fijo.

![El panel de Energía con el coste de importación y el crédito por exportación de la tarifa](docs/images/energy-dashboard-costs.png)

## Qué ofrece

| | |
| --- | --- |
| **Precios** | Precio de importación y exportación ahora, franja de precio, próximo cambio, valoración de muy bajo a muy alto |
| **Tarifas dinámicas** | Los planes con precios cada media hora se calculan con los precios publicados, con un sensor de picos de precio |
| **Tramos** | El tramo más barato y el más caro de la duración que elijas, y una acción `find_window` para una carga de cierta potencia |
| **Previsión** | Precios conocidos para las próximas 48 horas, próximas revisiones, alertas de precio bajo y alto |
| **Factura** | La factura hasta ahora desde tus propios contadores, alineada con las fechas de facturación de tu proveedor, línea a línea, y un resumen de la factura en HTML |
| **Ahorros** | Cuánto ahorraron la energía solar y una batería en este periodo de facturación |
| **Planes más baratos** | Tu última factura recalculada con todos los demás planes de tu país y zona |
| **Gas** | Un plan de gas junto a tu plan de electricidad, con su propio precio, factura y dispositivo |
| **En qué se fue el agua, el gas o el gasóleo** | Cada aparato de agua, la calefacción y el agua caliente por separado, los días que quedan en el depósito y cómo gastar menos |
| **Lo que cuesta cada aparato** | Cada enchufe inteligente u otro medidor de aparato, calculado hora a hora, con el origen de su energía, para hoy, 7 días, cualquier factura o un año. Se añaden, se nombran y se ocultan desde el panel |
| **Panel de Energía** | Entidades de precio y estadísticas de coste y compensación con el término fijo incluido |
| **Tus propias tarifas** | Precios fijos, de día y noche, punta y por horario escritos por ti, para un plan que el repositorio no tiene, y suministros propios con precio por kWh, metro cúbico, litro, kilogramo o unidad, cada uno con sus cambios de precio con fecha, su factura y su pestaña en el panel |
| **Funciona sin conexión** | Las tarifas y los precios se guardan en disco, así que los sensores siguen moviéndose cuando no se puede llegar al repositorio |

<p align="center">
  <img src="docs/images/entities.png" alt="Algunos de los sensores de precio, franja de precio y tramo en la página del dispositivo" width="360">
</p>

## Qué puedes hacer con ella

Poner una carga en el tramo más barato:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.electricity_tariff_cheapest_window_active
    to: "on"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.dishwasher
```

Avisar cuando el precio es alto:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.electricity_tariff_import_price_rating
    to:
      - high
      - very_high
actions:
  - action: notify.notify
    data:
      message: Electricity is dear right now.
```

Más ideas:

- Cargar una batería o un coche con el precio barato y reservarlo para el caro.
- Enviar el resumen de la factura al final de cada periodo con la acción `utility_tariffs.bill_summary`.
- Comprobar cada mes si otro plan habría costado menos.

Los ids de tus entidades empiezan con el nombre del dispositivo de tu tarifa. La
[página de funciones](docs/features.md) tiene más.

## Instalación rápida

1. En el Marketplace, busca **Utility Tariffs**, descárgala y reinicia Home Assistant.
2. Abre Ajustes, Dispositivos y servicios, Añadir integración, y elige **Utility Tariffs**.
3. Elige electricidad o gas, luego tu país, proveedor y plan, o escribe tus propios precios.
4. Opcional: elige tus contadores de energía, para la factura, los ahorros y la clasificación de planes.

Atajos, si prefieres un botón:

[![Abrir el repositorio en el Marketplace][hacs-button]][hacs-link]
[![Añadir la integración][add-button]][add-link]

<p align="center">
  <img src="docs/images/setup-4-plan.png" alt="La lista de proveedores y planes durante la configuración, con un cuadro de búsqueda" width="420">
</p>

Home Assistant necesita acceso a internet para leer el repositorio de tarifas. La
[guía de configuración](docs/setup-guide.md) muestra cada paso.

## Cobertura y cómo ayudar

El repositorio tiene planes de 80 países para electricidad y una docena para gas, y sigue
creciendo. La cobertura es desigual: algunos países tienen todos los proveedores, otros una sola
tarifa regulada. Los trabajos de sincronización mantienen los precios al día, pero los proveedores
cambian sus páginas y una fuente puede romperse.

**Electricidad:** Albania, Alemania, Andorra, Argentina, Armenia, Australia, Austria, Azerbaiyán, Baréin, Bermudas, Bosnia y Herzegovina, Brasil, Bulgaria, Bélgica, Camerún, Canadá, Chile, Chipre, Colombia, Corea del Sur, Croacia, Dinamarca, Ecuador, Eslovaquia, Eslovenia, España, Estados Unidos, Estonia, Etiopía, Filipinas, Finlandia, Francia, Georgia, Ghana, Grecia, Hungría, India, Irlanda, Islandia, Israel, Italia, Japón, Kenia, Kosovo, Letonia, Liechtenstein, Luxemburgo, Macedonia del Norte, Malasia, Malta, Mauricio, Moldavia, Montenegro, Mónaco, Namibia, Noruega, Omán, Pakistán, Perú, Polonia, Portugal, Reino Unido, República Dominicana, Ruanda, Rumanía, San Marino, Senegal, Serbia, Singapur, Sri Lanka, Sudáfrica, Suiza, Taiwán, Tayikistán, Trinidad y Tobago, Turquía, Uganda, Uruguay, Vietnam, Zambia.

**Gas:** Australia, Canadá, Croacia, Dinamarca, España, Irlanda, México, Polonia, Portugal, RAE de Hong Kong (China), Reino Unido, Singapur.

<a href="https://powercompare.org"><img src="docs/images/powercompare-logo-card.png" alt="powercompare" height="44"></a>

Para ver qué hay antes de instalar, consulta los mismos datos en
[powercompare.org](https://powercompare.org), un sitio aparte, país por país.

**¿Falta tu proveedor o un precio parece incorrecto?** Por favor,
[avísanos](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).
Ese aviso es la ayuda más útil que puede recibir el proyecto. Hasta que tu plan esté, escribe tus
propios precios.

> **Nota sobre los datos.** Los datos de tarifas vienen de un repositorio de tarifas mantenido. Se
> recogen con los métodos de ese repositorio, y cada fuente se lee a su manera. Algunas fuentes
> tendrán que actualizarse con el tiempo y pueden cambiar mucho. Intentaremos mantener al día
> cuantas podamos. La lista no es exhaustiva, porque no todas las tarifas son fáciles de recoger.
> Intentaremos añadir más con el tiempo.
>
> **Sin tarifas escritas a mano en el repositorio.** Una tarifa escrita a mano se queda anticuada
> sin avisar, así que el repositorio solo tiene tarifas que una fuente lee de una página, un archivo
> o un feed publicados. Por eso esta integración te deja escribir tus propios precios para tu uso.
> Para pedir un proveedor o dar tu opinión, [propón una fuente](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).

![Cómo funciona: el repositorio de tarifas mantenido y tus contadores de energía opcionales alimentan Utility Tariffs, que da precios, la factura y planes más baratos](docs/images/how-it-works.png)

## Documentación

La documentación está solo en inglés.

| Página | Qué trata |
| --- | --- |
| [Installation](docs/installation.md) | Instalar, configurar un plan, quitarlo |
| [Setup guide](docs/setup-guide.md) | Configuración paso a paso y reconfiguración, con imágenes |
| [Configuration](docs/configuration.md) | Opciones, fechas de factura, tus propios precios, cambiar de plan |
| [Features](docs/features.md) | Factura hasta ahora, ahorros, planes más baratos, panel de Energía, resumen de la factura |
| [Entities and actions](docs/entities.md) | Cada sensor, la previsión de precios y las acciones |
| [Example dashboard](docs/examples/README.md) | La factura en una página con una página detrás de cada cifra, para pegar, con tarjetas estándar |
| [The tariff store](docs/tariff-store.md) | De dónde vienen los precios, cómo se mantienen al día las tarifas, el formato de archivo |
| [Troubleshooting](docs/troubleshooting.md) | Problemas comunes, limitaciones conocidas, cómo informar de un error |

## Cómo está hecha

Creé un repositorio de tarifas de todo el mundo y lo actualizo cada día. Para usarlas creé mi propio
motor de facturación, que calcula una factura como lo hace un proveedor. Este repositorio es la parte
de Home Assistant que lleva los resultados a tu casa. Cuando vi los datos que había reunido, los
puse en [powercompare.org](https://powercompare.org) para que puedas consultar allí los mismos datos.

## Gracias

Gracias a [@drake69](https://github.com/drake69), que pidió tarifas para cualquier suministro, no
solo electricidad y gas ([#153](https://github.com/macuistin/ha-utility-tariffs/issues/153)), y
después aportó el código de los tramos de precio: un precio para las primeras unidades de una factura
y otro a partir de ahí. El mismo cambio corrigió que un cambio de precio perdiera sus propios precios
al mover su día ([#331](https://github.com/macuistin/ha-utility-tariffs/pull/331)).

Gracias a [@lordwizzard](https://github.com/lordwizzard), que pidió planes de Michigan y compartió
una factura real para comprobarlos
([#315](https://github.com/macuistin/ha-utility-tariffs/issues/315)).

Gracias a [@BluThunder2k](https://github.com/BluThunder2k), que pidió precios por tramos y Duke
Energy Florida, y después lo comprobó con facturas reales, lo que llevó a corregir cómo se elige la
temporada ([#237](https://github.com/macuistin/ha-utility-tariffs/issues/237)). También descubrió que un cambio de precio a mitad de
una factura daba a cada lado su propio tramo
([#443](https://github.com/macuistin/ha-utility-tariffs/issues/443)).

Gracias a [@LKay](https://github.com/LKay), que envió las fuentes y los cálculos de electricidad,
gas, agua y venta de energía solar en Japón, y comparó los resultados con facturas reales ([en el
foro](https://community.home-assistant.io/t/1037730/12)).

Gracias a BJReplay, que señaló lo que faltaba en
las tarifas escritas a mano ([en el foro](https://community.home-assistant.io/t/1037730/13)).

## Licencia

MIT. Consulta `LICENSE`.
