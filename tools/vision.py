import base64
import io
import httpx
from PIL import Image
import pytesseract

OCR_SCHEMA = {
    "type": "function",
    "function": {
        "name": "ocr_image",
        "description": "Extrae texto de una imagen usando OCR. Soporta URLs de imágenes y base64. Útil para leer texto en fotos, capturas de pantalla, documentos escaneados, etc.",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "URL de la imagen o datos base64 (con prefijo data:image/...)",
                },
                "lang": {
                    "type": "string",
                    "description": "Idioma del texto (spa para español, eng para inglés, por defecto detecta automáticamente)",
                },
            },
            "required": ["source"],
        },
    },
}

DESCRIBE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "describe_image",
        "description": "Obtiene información básica de una imagen: dimensiones, formato, colores predominantes. No describe el contenido semántico.",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "URL de la imagen o datos base64 (con prefijo data:image/...)",
                },
            },
            "required": ["source"],
        },
    },
}


async def _load_image(source: str) -> Image.Image:
    if source.startswith("data:image/"):
        _, b64data = source.split(",", 1)
        raw = base64.b64decode(b64data)
        return Image.open(io.BytesIO(raw))
    else:
        async with httpx.AsyncClient() as client:
            resp = await client.get(source, timeout=30)
            resp.raise_for_status()
            return Image.open(io.BytesIO(resp.content))


async def execute_ocr(source: str, lang: str = "spa+eng") -> dict:
    try:
        img = await _load_image(source)
        text = pytesseract.image_to_string(img, lang=lang)
        text = text.strip()
        if not text:
            return {"source": source[:60], "text": "", "warning": "No se detectó texto en la imagen"}
        return {"source": source[:60], "text": text, "chars": len(text)}
    except Exception as e:
        return {"source": source[:60], "error": f"Error al procesar la imagen: {str(e)}"}


async def execute_describe(source: str) -> dict:
    try:
        img = await _load_image(source)
        w, h = img.size
        mode = img.mode
        fmt = img.format or "desconocido"
        colors = img.getcolors(maxcolors=10)
        if colors:
            colors.sort(reverse=True)
            main_colors = [
                {"rgb": f"rgb{c[1]}", "count": c[0]}
                for c in colors[:5]
            ]
        else:
            main_colors = []

        return {
            "source": source[:60],
            "width": w,
            "height": h,
            "format": fmt,
            "mode": mode,
            "aspect_ratio": round(w / h, 2) if h else 0,
            "colors": main_colors,
        }
    except Exception as e:
        return {"source": source[:60], "error": f"Error al procesar la imagen: {str(e)}"}
