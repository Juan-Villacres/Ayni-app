# Ayni · feria digital de trueque sin dinero

> *Ayni*: en kichwa y quechua, la reciprocidad. Hoy por ti, mañana por mí.

Ayni es una aplicación web instalable en el celular (PWA) donde cada persona ofrece lo que sabe hacer
o lo que tiene, pide lo que necesita, y la red busca con quién cerrar el intercambio, **sin dinero**.
Funciona desde diciembre de 2026 en Quito: **[ayniapp.org](https://ayniapp.org)**.

![Capturas de Ayni: la feria, una oferta, el formulario para dar y recibir, el código de un lazo y las mingas](docs/capturas.jpg)

Ayni lleva a una app real el mecanismo de mi trabajo de maestría en Inteligencia Artificial,
*Agent-Based Model and Machine Learning for the Analysis of Barter Regulated by Lotka-Volterra Equations
in an Artificial Society* ([código del artículo](https://github.com/Juan-Villacres/TFM-ABM-Barter-Society)):
cuando varias personas desean lo mismo, decide un sistema de ecuaciones diferenciales mutualistas que
tiende a reducir el monopolio en el acceso a bienes y servicios.

**English summary.** Ayni is a production money-free barter platform (installable PWA) running in Quito,
Ecuador. Disputes over the same item are settled by mutualistic Lotka-Volterra dynamics taken from the
author's AI master's research; offers and wishes are matched by a fine-tuned multilingual bi-encoder plus
a cross-encoder reranker; the app includes exchange loops with delivery codes, chat, maps, a delivery
service, community events, automatic image and text moderation, Web Push notifications, an animated
in-app guide and a small game. Stack: Python · Flask · SQLite · vanilla JavaScript · sentence-transformers ·
OpenCV · OpenStreetMap · Caddy on a Linux VPS. 206 automated tests. Licensed AGPL-3.0.

---

## Cómo funciona

1. **El par necesario.** Para participar se ofrece y se pide a la vez: la oferta entra a la **Feria** y el
   deseo a **Se busca** en el mismo momento.
2. **Emparejamiento por significado.** Un modelo de lenguaje afinado para Ayni reconoce que *«me duele una
   muela»* y *«soy odontóloga»* van juntos, aunque no compartan palabras.
3. **Disputas → Lotka-Volterra.** Si varias personas desean lo mismo, recibe quien tenga la mayor derivada de
   su capacidad de trueque según las ecuaciones mutualistas del artículo:

   ```
   dx/dt = r·x·(1 − αx + βy)      dy/dt = r·y(1 + δx − γy)
   r = 0.01   α = γ = 0.2   β = δ = 0.1
   ```

   Nadie paga ni negocia precios: el requisito es la disponibilidad. Cada duelo se puede ver en
   «Yo › Transparencia».
4. **Lazos.** Con las asignaciones decididas, Ayni propone lazos entre dos personas; los círculos más grandes
   (A→B→C→A) se cierran como lazos de a dos encadenados. Cada lazo tiene su chat, su mapa para acordar el
   punto de encuentro y plazos para aceptar y conversar.
5. **Código de cumplimiento.** Quien recibe ve un código de 4 dígitos y se lo dice en persona a quien le
   entregó, que lo registra en la app. Solo entonces cambia la capacidad de trueque de ambos.
6. **La red se cuida.** La capacidad de trueque se mueve hacia el equilibrio; Ayni mide la desigualdad
   (varianza, Gini) y avisa cuando la red alcanza su mínimo.

Además: **Delivery** (repartidores de la misma red, con tiempos estimados por las calles de Quito),
**Minga** (eventos y trabajos colectivos con chat grupal), **Huecas** (negocios de comida del barrio),
ofertas **permanentes**, seguidores, reseñas, avisos push gratuitos, guía de uso animada por pantalla y el
juego satírico **«La caída de Banana»**.

## Seguridad y moderación

- Solo personas **mayores de 18 años**. Términos y privacidad aceptados al registrarse.
- Fotos sin metadatos ni GPS; un detector de desnudos libre (NudeNet, ejecutado con OpenCV) bloquea
  imágenes indebidas, y un filtro semántico bloquea textos sobre sexo con menores, trata de personas o
  tráfico de drogas, aunque estén escritos con rodeos.
- Reportes de personas, publicaciones y mensajes, con panel de moderación. Los chats no se leen
  automáticamente: solo se revisa lo que alguien reporta.
- Solo software libre y servicios gratuitos para siempre (nada que empiece gratis y luego cobre).

## Probarlo en tu computadora (5 minutos)

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/seed_demo.py          # opcional: comunidad de ejemplo (clave: ayni123)
python -m ayni                       # abre http://localhost:8000
```

En Windows también puedes hacer doble clic en `Comunidad de ejemplo.bat` y luego en `Iniciar Ayni.bat`.

Opcional:

- `pip install -r requirements-ia.txt`: emparejamiento con modelos neuronales (unos 2 GB). Sin esto, Ayni
  usa su léxico de conceptos (`ayni/data/conceptos.txt`). Los modelos afinados para Ayni no vienen en el
  repositorio por su tamaño: se generan con `scripts/pares_sinteticos.py`, `scripts/afinar_bi_encoder.py` y
  `scripts/entrenar_hibrido.py`.
- `requirements-fotos.txt`: detector de desnudos (las instrucciones están dentro del archivo).

## Haz el Ayni de tu ciudad

Ayni es software libre: puedes copiarlo y adaptarlo a tu comunidad, siempre bajo la misma licencia
(ver abajo). Lo que tendrías que cambiar:

1. **Servidor.** En un VPS con Ubuntu 24.04, sube la carpeta y ejecuta, como root,
   `bash servidor/instalar.sh tu-dominio.org`. Instala Caddy (https gratis), el servicio, el cortafuegos y
   una copia de seguridad diaria. Para actualizar después: `bash servidor/actualizar.sh`.
2. **Correo** para confirmar cuentas y recuperar claves: copia `correo-ejemplo.ini` como `correo.ini`
   junto a la base de datos y pon tu propia cuenta (nunca la subas a GitHub).
3. **Tu dirección.** Cambia `ayniapp.org` por tu dominio en `ayni/static/app.js` (instrucciones para
   instalar) y el contacto de los avisos push (`AYNI_PUSH_CONTACT` en `servidor/instalar.sh`).
4. **Tu ciudad.** Barrios, calles y tiempos de entrega están en `ayni/data/` (los de Quito salen de
   OpenStreetMap; `scripts/construir_calles.py` y `scripts/construir_rutas.py` los regeneran).
5. **Tus textos e imágenes.** Presentación, «Acerca de Ayni», guía de uso y arte están en `ayni/static/`.

Todas las reglas se pueden ajustar con variables de entorno (`ayni/config.py`): parámetros de
Lotka-Volterra, capacidad inicial, plazos, umbrales de afinidad, moderación de imágenes, etc.

## Estructura

```
ayni/engine/        el motor, sin base de datos
  lv.py             árbitro Lotka-Volterra mutualista
  matching.py       compatibilidad oferta ↔ deseo
  semantic.py       afinidad semántica: léxico de conceptos + bi-encoder + reranker
  clearing.py       ronda: disputas → lazos → reciprocidad
  fairness.py       varianza, Gini y fin de ciclo
ayni/service.py     ciclo de vida de los lazos, plazos e inactividad (SQLite)
ayni/app.py         API REST y servidor (Flask + Waitress)
ayni/feria.py       orden de la feria según cada perfil
ayni/delivery.py    pedidos de delivery; rutas.py y calles.py: tiempos por las calles
ayni/moderation.py  filtros de texto; nudity.py y media.py: fotos
ayni/push.py        avisos push (Web Push con VAPID, sin servicios de pago)
ayni/static/        la app (PWA): app.js, styles.css, guía de uso, juego, arte
sim/                reproducción del artículo y validación del motor
tests/              206 pruebas automáticas (pytest)
scripts/            comunidad de ejemplo, datos de calles y entrenamiento de modelos
servidor/           instalación y actualización en un VPS
docs/HISTORIAL.md   cómo fue creciendo Ayni, versión por versión
```

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest                         # 206 pruebas
python -m sim.simulate_paper   # reproduce los experimentos del artículo (sim/resultados.png)
```

## Licencia

**GNU AGPL-3.0** (ver [LICENSE](LICENSE)). Puedes usar, copiar y adaptar Ayni, con tres condiciones:
mantener esta misma licencia, citar la autoría original y publicar el código de tu versión si la ofreces a
otras personas por internet. Así cada Ayni que nazca de este sigue siendo libre.

Este repositorio no recibe cambios de otras personas: es la versión de referencia de Ayni.
Para hacer tu propio Ayni, descarga o bifurca (*fork*) una copia.

## Autoría

**Juan Carlos Villacrés Bolaños** · Quito, Ecuador
Físico (Escuela Politécnica Nacional), MSc en Filosofía (The University of Edinburgh), máster en
Inteligencia Artificial, y en Ecología Política y alternativas al desarrollo.
Diseño, investigación y dirección del proyecto; desarrollo asistido por IA.

[Portafolio](https://juan-villacres.github.io) · [GitHub](https://github.com/Juan-Villacres)
