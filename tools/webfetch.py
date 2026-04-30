import httpx
from markdownify import markdownify as md
from bs4 import BeautifulSoup

SCHEMA = {
    "type": "function",
    "function": {
        "name": "webfetch",
        "description": "Obtiene el contenido principal de una URL y lo devuelve en markdown, text o html. Elimina navegación, headers, footers y elementos irrelevantes.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL completa a fetchear (ej: https://example.com)",
                },
                "format": {
                    "type": "string",
                    "enum": ["markdown", "text", "html"],
                    "description": "Formato de salida (markdown por defecto)",
                },
                "max_chars": {
                    "type": "integer",
                    "description": "Máximo de caracteres a devolver (5000 por defecto)",
                },
            },
            "required": ["url"],
        },
    },
}


def _extract_main_content(soup: BeautifulSoup) -> BeautifulSoup:
    """Extrae solo el contenido principal de la página, eliminando navegación, headers, footers, etc."""
    # Intentar con selectores de contenido principal
    for selector in ["article", "[role=main]", "main", ".post-content", ".entry-content", ".content", "#content", "#main"]:
        main = soup.select_one(selector)
        if main:
            return main

    # Si no hay selector específico, limpiar el body de elementos no relevantes
    body = soup.find("body")
    if not body:
        return soup

    for tag in body.select("nav, header, footer, aside, .sidebar, .nav, .menu, .footer, script, style, noscript, iframe, .ad, .ads, .advertisement, .comments, .comment"):
        tag.decompose()

    return body


async def execute(url: str, format: str = "markdown", max_chars: int = 5000) -> dict:
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; OmniaGateway/1.0)"},
                timeout=30,
                follow_redirects=True,
            )
            resp.raise_for_status()
            html = resp.text
            content_type = resp.headers.get("content-type", "")

            soup = BeautifulSoup(html, "html.parser")

            if "application/json" in content_type or url.endswith(".json"):
                content = html
            elif format == "html":
                main = _extract_main_content(soup)
                content = str(main)
            elif format == "text":
                main = _extract_main_content(soup)
                content = main.get_text(separator="\n", strip=True)
            else:
                title = soup.title.string.strip() if soup.title and soup.title.string else ""
                main = _extract_main_content(soup)
                content = md(str(main), heading_style="ATX")
                if title:
                    content = f"# {title}\n\n{content}"

            chars = len(content)
            truncated = False
            if chars > max_chars:
                content = content[:max_chars]
                truncated = True
                chars = max_chars

            return {
                "url": url,
                "format": format,
                "content": content,
                "truncated": truncated,
                "chars": chars,
            }

        except httpx.TimeoutException:
            return {"url": url, "error": "La URL no respondió a tiempo. Intenta de nuevo."}
        except httpx.HTTPStatusError as e:
            return {"url": url, "error": f"La URL devolvió código {e.response.status_code}."}
        except httpx.RequestError:
            return {"url": url, "error": "No se pudo conectar con la URL. Verifica que sea correcta."}
        except Exception as e:
            return {"url": url, "error": f"Error al procesar la URL: {str(e)}"}
