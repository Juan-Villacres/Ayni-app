"""
Fotos de las publicaciones.

Cada archivo subido se abre con Pillow y se vuelve a codificar desde cero:
  - si no es una imagen real (o es una "bomba" de descompresión), se rechaza;
  - se endereza según la orientación de la cámara;
  - se eliminan TODOS los metadatos (EXIF), incluida la ubicación GPS que
    muchos celulares guardan en las fotos: protege la privacidad de quien publica;
  - se reduce a 1280 px y se genera una miniatura de 480 px.
Los nombres de archivo son aleatorios: no se pueden adivinar.
"""
from __future__ import annotations

import os
import secrets

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 40_000_000          # protege contra imágenes gigantes
ALLOWED = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}
FULL, THUMB = 1280, 480


class BadImage(ValueError):
    pass


def save_photo(stream, media_dir: str) -> tuple[str, str]:
    os.makedirs(media_dir, exist_ok=True)
    try:
        img = Image.open(stream)
        fmt = img.format
        img.load()
    except Image.DecompressionBombError:
        raise BadImage("La imagen es demasiado grande.")
    except Exception:
        raise BadImage("El archivo no es una imagen válida (usa JPG, PNG o WEBP).")
    if fmt not in ALLOWED:
        raise BadImage("Formato no permitido. Usa JPG, PNG o WEBP.")
    if min(img.size) < 64:
        raise BadImage("La imagen es demasiado pequeña.")
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg.paste(img, mask=img.split()[-1])
        else:
            bg.paste(img.convert("RGB"))
        img = bg
    else:
        img = img.convert("RGB")
    name = secrets.token_hex(16)
    full = img.copy()
    full.thumbnail((FULL, FULL))
    full.save(os.path.join(media_dir, name + ".jpg"), "JPEG", quality=82, optimize=True)
    th = img.copy()
    th.thumbnail((THUMB, THUMB))
    th.save(os.path.join(media_dir, name + "_t.jpg"), "JPEG", quality=78, optimize=True)
    return name + ".jpg", name + "_t.jpg"


def delete_files(media_dir: str, *names: str):
    for n in names:
        try:
            os.remove(os.path.join(media_dir, os.path.basename(n)))
        except OSError:
            pass
