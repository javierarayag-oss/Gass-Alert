# Montaje mecanico y electrico - Rev A preliminar

Las cotas generales permiten revisar el concepto y pedir una cotizacion preliminar. **Todavia no se libera fabricacion final.** Las fijaciones de celda, holguras y retencion requieren cerrar el diseno con el componente real. No aplicar la capacidad nominal de la celda como si fuera la del conjunto.

## Referencias y supuestos

- Abastible publica para su cilindro de 45 kg: cuerpo de 380 mm, altura de 1200 mm y peso lleno de 76 a 80 kg. Otros envases pueden diferir.
- Plataforma propuesta: 450 x 450 mm, consistente con el maximo recomendado de la celda de referencia L6E3. La circunferencia dibujada de 380 mm representa el cuerpo; no es una cota verificada del aro de apoyo.
- Base fija: 500 x 500 mm; apoyos de 10 mm; altura total geometrica 137 mm.
- Material principal: acero al carbono comercial, con calidad y terminacion por confirmar. No se ha calculado resistencia final de perfiles, soldaduras, placas ni estabilidad.
- Fijacion de celda: utilizar el esquema del fabricante. Sus zonas flexibles deben quedar libres. No perforar, soldar ni modificar la celda.

## Secuencia de construccion propuesta

1. Presentar bastidor de base: dos perfiles de 500 mm y dos de 440 mm, cortes rectos. El ancho exterior es 500 mm al sumar los dos perfiles de 30 mm. Verificar diagonales antes de soldar.
2. Presentar travesano de 440 mm. Su eje esta a 369 mm desde el borde frontal de la base (y=+119 mm respecto del centro). Permite apoyar el extremo fijo de la celda de referencia.
3. Preparar placa fija de 80 x 60 x 8 mm, centrada sobre el travesano. Cara superior plana. No taladrar su patron de celda hasta verificar la pieza real.
4. Preparar separador fijo 44 x 33 x 6 mm y montar en la zona fija indicada por el fabricante. Confirmar orientacion y cara de fijacion.
5. Presentar celda como envolvente de 150 x 44 x 40 mm. El modelo 3D no representa sus vaciados internos. Extremo movil bajo el centro de la plataforma; extremo fijo desplazado hacia el travesano.
6. Presentar separador movil 44 x 33 x 6 mm y portaplataforma de 350 x 60 x 8 mm. Cerrar patrones y tornillos segun ficha. No permitir que un tornillo haga fondo en un agujero ciego.
7. Armar bastidor movil de 350 x 350 mm con dos perfiles de 350 mm y dos de 300 mm, seccion 25 x 25 x 2 mm. El portaplataforma une los dos laterales en su linea central.
8. Montar la plancha de 450 x 450 x 4 mm sobre ese bastidor. Centrar y evitar deformaciones por soldadura. El plan de uniones definitivo se revisa antes de fabricar; los CAD muestran la posicion geometrica.
9. Presentar cuatro lenguetas de 50 x 80 x 6 mm para topes ajustables. Los taladros de 11 mm sirven al tornillo M10 del tope, no a la celda. Revisar que no interfieran con el bastidor movil.
10. Ajustar topes de sobrecarga solamente despues de conocer la deflexion normal y limites de la celda. En el CAD aparecen retirados; esa posicion no es un ajuste de trabajo.
11. Revisar retencion lateral y antivuelco con el cilindro de mayor altura. Cualquier retencion debe permitir el movimiento vertical de pesaje. Una cadena o manguera tirante altera la lectura.
12. Aplicar proteccion anticorrosiva, sin pintar caras de apoyo de precision ni la celda sin autorizacion del fabricante. Proteger cable y conectores del agua y de golpes.

## Apoyos, tolerancias y pendientes

- Las cuatro patas deben asentar sobre piso firme. El nivelado debe ser estable y repetible.
- Evitar calces sueltos. Material, fijacion y capacidad de las patas requieren revision.
- No se especifica tolerancia universal de fabricacion: las caras de montaje, alineamiento y holguras se cerraran con la celda real.
- No usar un tope como soporte permanente: el peso dejaria de pasar por la celda.
- La plancha superior tiene agujeros **solo si se definen** en una revision posterior; el DXF actual es el contorno rectangular.
- Los separadores y soportes de la celda son piezas en blanco: patrones pendientes. Los archivos indican esa condicion.

## Electronica

| Celda de referencia | HX711 |
|---|---|
| Excitacion + | E+ |
| Excitacion - | E- |
| Senal + | A+ |
| Senal - | A- |

| HX711 | ESP32 DevKit clasico |
|---|---|
| DOUT | GPIO25 |
| SCK | GPIO26 |
| GND | GND |
| Alimentacion / nivel logico | Ver ficha; pines ESP32 de 3,3 V |

Se prefiere una placa HX711 con alimentacion digital VDD separada: VDD=3,3 V; AVDD/VSUP para excitacion segun ficha del modulo y celda. No aplicar 5 V a una entrada GPIO del ESP32. La ficha L6E3 especifica su propia excitacion; confirmar compatibilidad del modulo HX711 seleccionado antes de comprar. El esquema es funcional y no es un diseno de PCB.

Colocar HX711 cerca de la salida de la celda, con cableado de senal corto y apantallado segun fabricante. ESP32, HX711 y fuente comun **no son equipos certificados para atmosfera explosiva**. La ubicacion de todos los componentes energizados, incluida la celda, debe revisarse antes de instalarlos junto a GLP. IP65 solo se refiere a proteccion ambiental. Primero hacer las pruebas de banco con masas.

## Calibracion y validacion

Seguir GUIA_SOFTWARE.md. El cero se obtiene con toda la estructura movil instalada y sin cilindro; despues se calibra con una masa conocida. El peso movil queda descontado, pero sigue consumiendo capacidad de la celda.

Objetivo inicial de ensayo: error <=0,2 kg en el rango de trabajo. Es una meta, no una prestacion medida. Verificar centro y esquinas; repetir al retirar y colocar la misma masa. Mantener carga estatica durante 72 h, registrar temperatura y deriva.

Para cada cilindro ingresar su tara real y capacidad nominal. Al cambiar envase actualizar ambos datos y `cycle` para rearmar avisos. No hacer cero con el cilindro encima.

El equipo estima combustible restante. No detecta fugas, no gobierna una valvula y no sustituye elementos de seguridad.

## Fuentes

- https://abastible.cl/gas-cilindro/cilindro-45-kilos/
- https://www.zemiceurope.com/media/Documentation/L6E3_Datasheet.pdf
- https://esphome.io/components/sensor/hx711/
