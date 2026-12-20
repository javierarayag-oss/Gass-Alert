# Gass Alert - Medidor de gas por Wi-Fi

Prototipo familiar para estimar el gas restante en cilindros de **45, 15, 11 y 5 kg**, mediante una plataforma con celda de carga. Alertas por **Telegram y correo solamente a los destinatarios configurados**. Objetivo: validar una muestra y despues construir un lote de cinco unidades.

**Estado: prototipo de banco y diseno mecanico preliminar Rev A.** El software se ha probado con lecturas simuladas. Todavia no se ha construido la balanza, cargado el firmware ni comprobado la entrega real de mensajes. Los planos requieren revisar interfaces y aprobar la mecanica antes de fabricar y usar con cilindros.

## Documentacion y planos

| Archivo | Contenido |
|---|---|
| [Dossier de planos PDF](docs/planos/Medidor_Gas_Planos_Rev_A.pdf) | Conjunto, vistas, despiece, cortes y esquema de conexiones |
| [Modelo STEP](docs/cad/Medidor_Gas_Ensamble_Rev_A.step) | Ensamble 3D editable/importable; celda como envolvente de referencia |
| [DXF de piezas planas](docs/cad/Medidor_Gas_Piezas_Planas_Rev_A.dxf) | Perfiles de piezas, en mm; revisar notas antes de cortar |
| [Materiales CSV](docs/Materiales_Rev_A.csv) | Cantidades para una muestra y cinco equipos, especificaciones y pendientes |
| [Cortes CSV](docs/Cortes_Rev_A.csv) | Cortes rectos de perfiles y placas |
| [Montaje y validacion](docs/MONTAJE.md) | Construccion, calibracion, ensayos y puntos pendientes |
| [Dimensiones y norma](docs/DIMENSIONES_Y_NORMAS.md) | NCh78 y medidas publicadas por fabricantes; alcance y tolerancias pendientes |
| [Guia de software](docs/GUIA_SOFTWARE.md) | Configuracion de Wi-Fi, medidores, Telegram y correo |
| [Hoja de ruta](docs/HOJA_DE_RUTA.md) | Trabajo pendiente hasta el lote piloto |

No se incluyen credenciales reales, domicilios ni destinatarios. `config.json`, claves de Wi-Fi y bases de datos estan excluidos de Git.

## Probar sin hardware

Requiere Python 3.11 o superior. Sin paquetes externos para ejecutar el receptor y sus pruebas:

```sh
python gas_monitor.py demo
python -m unittest discover -s tests -v
```

La demo **no envia mensajes**. Usa un cilindro ficticio de 45 kg y simula el consumo hasta los umbrales de 20 % y 10 %.

Para crear la configuracion privada:

```sh
python gas_monitor.py init
```

Luego completar tara, calibracion y destinatarios segun la guia. El modo normal simula los envios; el envio real requiere habilitarlo explicitamente y configurar cuentas propias. El receptor necesita un equipo encendido o un servicio alojado: GitHub guarda el proyecto, **no mantiene por si mismo el receptor funcionando**.

## Concepto mecanico

- Plataforma movil de 450 x 450 mm y bastidor fijo de 500 x 500 mm.
- Altura geometrica preliminar: 137 mm, con apoyos de 10 mm.
- Celda single-point de referencia: Zemic L6E3 de 150 kg, o equivalente **solo despues de adaptar las interfaces**.
- La capacidad de la celda no certifica la capacidad del ensamble. La carga objetivo es un cilindro de hasta 80 kg mas las piezas moviles; comprobar montaje, excentricidad, golpes, estabilidad y condiciones ambientales.
- El cilindro y toda carga movil deben pesar sobre la celda. Los topes no deben tocar en el rango normal.
- Las cajas electronicas se ubican aparte: IP65 por si solo no significa aptitud para atmosfera explosiva.

El diametro de cuerpo publicado para un cilindro Abastible de 45 kg es 380 mm. **Esto no confirma el diametro del aro inferior del cilindro del usuario.** Antes de fabricar se debe medir el aro y el espacio disponible.

## Regenerar archivos de diseno

Instalar las dependencias de [requirements-design.txt](requirements-design.txt) en un entorno separado:

```sh
python scripts/generate_design.py
```

Los archivos CAD contienen geometria preliminar del conjunto; el sensor es una envolvente y no un plano para fabricar una celda. No se han realizado calculo estructural detallado ni ensayo de carga.

## Fuentes

- [Dimensiones y pesos del cilindro de 45 kg](https://abastible.cl/gas-cilindro/cilindro-45-kilos/).
- [Ficha Zemic L6E3](https://www.zemiceurope.com/media/Documentation/L6E3_Datasheet.pdf): 150 kg disponible, plataforma maxima recomendada 450 x 450 mm.
- [HX711 en ESPHome](https://esphome.io/components/sensor/hx711/).
- [Telegram Bot API](https://core.telegram.org/bots/api#sendmessage).

Proyecto experimental de desarrollo. No se ha elegido licencia para su redistribucion.
