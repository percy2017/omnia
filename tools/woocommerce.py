import httpx
import base64
import json
from datetime import datetime, timezone


SCHEMA = {
    "type": "function",
    "function": {
        "name": "woocommerce",
        "description": "Gestión completa de WooCommerce: productos, variaciones, órdenes, clientes, cupones, reseñas, categorías, atributos, tags, reportes de ventas, productos más vendidos, gateways de pago, envíos, taxonomías y estadísticas de la tienda. Soporta CRUD completo (crear, leer, actualizar, eliminar) y paginación. Devuelve resultados detallados con metadatos.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "get_products", "get_product", "get_product_variations",
                        "create_product", "update_product", "delete_product",
                        "get_orders", "get_order",
                        "create_order", "update_order", "delete_order",
                        "get_customers", "get_customer",
                        "create_customer", "update_customer", "delete_customer",
                        "get_categories",
                        "get_coupons", "get_coupon", "create_coupon", "update_coupon", "delete_coupon",
                        "get_reviews",
                        "get_attributes", "get_attribute", "create_attribute", "update_attribute", "delete_attribute",
                        "get_tags", "get_tag", "create_tag", "update_tag", "delete_tag",
                        "get_order_refunds", "create_refund",
                        "get_tax_rates", "get_tax_classes",
                        "get_shipping_methods",
                        "get_payment_gateways", "get_reports", "get_sales_report",
                        "get_top_sellers", "get_store_info",
                    ],
                    "description": "Operación a ejecutar",
                },
                "search": {
                    "type": "string",
                    "description": "Término de búsqueda (para productos, órdenes, clientes, cupones)",
                },
                "product_id": {
                    "type": "integer",
                    "description": "ID del producto (para get_product, get_product_variations, update_product, delete_product)",
                },
                "order_id": {
                    "type": "integer",
                    "description": "ID de la orden (para get_order, update_order, delete_order)",
                },
                "customer_id": {
                    "type": "integer",
                    "description": "ID del cliente (para get_customer, update_customer, delete_customer)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Máximo de resultados a devolver (default 10, máximo 100)",
                },
                "status": {
                    "type": "string",
                    "description": "Filtrar por estado. Productos: published, draft, pending. Órdenes: pending, processing, completed, refunded, failed, cancelled, on-hold, trash",
                },
                "page": {
                    "type": "integer",
                    "description": "Número de página para paginación (default 1)",
                },
                "after": {
                    "type": "string",
                    "description": "Fecha ISO 8601 para filtrar resultados después de esta fecha (ej. 2026-04-01T00:00:00). Aplica a get_orders, get_sales_report",
                },
                "before": {
                    "type": "string",
                    "description": "Fecha ISO 8601 para filtrar resultados antes de esta fecha (ej. 2026-04-30T23:59:59). Aplica a get_orders, get_sales_report",
                },
                "product_data": {
                    "type": "object",
                    "description": "Datos del producto para crear o actualizar. Ej: {'name': '...', 'type': 'simple|variable', 'regular_price': '29.99', 'description': '...', 'sku': '...', 'manage_stock': true, 'stock_quantity': 10, 'categories': [{'id': 1}], 'attributes': [{'name': 'Talla', 'options': ['S','M','L'], 'variation': true}]}",
                },
                "order_data": {
                    "type": "object",
                    "description": "Datos de la orden para crear o actualizar. Ej: {'customer_id': 1, 'payment_method': 'bacs', 'line_items': [{'product_id': 123, 'quantity': 1}], 'billing': {'first_name': '...', 'last_name': '...', 'email': '...', 'phone': '...'}}",
                },
                "customer_data": {
                    "type": "object",
                    "description": "Datos del cliente para crear o actualizar. Ej: {'email': '...', 'first_name': '...', 'last_name': '...', 'billing': {...}}",
                },
                "coupon_id": {
                    "type": "integer",
                    "description": "ID del cupón (para get_coupon, update_coupon, delete_coupon)",
                },
                "attribute_id": {
                    "type": "integer",
                    "description": "ID del atributo (para get_attribute, update_attribute, delete_attribute)",
                },
                "tag_id": {
                    "type": "integer",
                    "description": "ID del tag (para get_tag, update_tag, delete_tag)",
                },
                "coupon_data": {
                    "type": "object",
                    "description": "Datos del cupón para crear o actualizar. Ej: {'code': 'DESC10', 'discount_type': 'percent', 'amount': '10', 'individual_use': true, 'usage_limit': 100, 'free_shipping': false}",
                },
                "attribute_data": {
                    "type": "object",
                    "description": "Datos del atributo para crear o actualizar. Ej: {'name': 'Talla', 'slug': 'talla', 'type': 'select', 'order_by': 'menu_order', 'has_archives': true}",
                },
                "tag_data": {
                    "type": "object",
                    "description": "Datos del tag para crear o actualizar. Ej: {'name': 'Nuevo', 'slug': 'nuevo', 'description': 'Productos nuevos'}",
                },
                "refund_data": {
                    "type": "object",
                    "description": "Datos del reembolso para crear. Ej: {'amount': '29.99', 'reason': 'Cliente insatisfecho', 'line_items': [{'id': 123, 'quantity': 1}]}",
                },
            },
            "required": ["action"],
        },
    },
}


def _build_auth(consumer_key: str, consumer_secret: str) -> str:
    token = base64.b64encode(f"{consumer_key}:{consumer_secret}".encode()).decode()
    return f"Basic {token}"


def _format_meta(meta_data: list, max_items: int = 20) -> str:
    if not meta_data:
        return ""
    lines = []
    for m in meta_data[:max_items]:
        key = m.get("key", "")
        val = m.get("value", "")
        if isinstance(val, (dict, list)):
            val = json.dumps(val, ensure_ascii=False)
        lines.append(f"  {key}: {str(val)[:200]}")
    if len(meta_data) > max_items:
        lines.append(f"  ... y {len(meta_data) - max_items} metadatos más")
    return "\n".join(lines)


def _format_attributes(attributes: list) -> str:
    if not attributes:
        return "—"
    lines = []
    for a in attributes:
        name = a.get("name", "")
        options = a.get("options", [])
        is_variation = a.get("variation", False)
        lines.append(f"  - {name}: {', '.join(str(o) for o in options)}" + (" (variación)" if is_variation else ""))
    return "\n".join(lines)


def _format_variations_count(p: dict) -> str:
    variations = p.get("variations", [])
    return f"{len(variations)} variaciones" if variations else "—"


def _format_products(data: list) -> str:
    if not data:
        return "No se encontraron productos."
    lines = []
    for p in data:
        ptype = p.get("type", "simple")
        price = p.get("price", "—")
        regular_price = p.get("regular_price", "")
        sale_price = p.get("sale_price", "")
        stock_status = p.get("stock_status", "")
        stock_qty = p.get("stock_quantity")
        categories = ", ".join(c["name"] for c in p.get("categories", []))
        images = p.get("images", [])
        image_url = images[0]["src"] if images else "—"
        description = p.get("description", "")
        short_desc = p.get("short_description", "")
        sku = p.get("sku", "—")
        total_sales = p.get("total_sales", 0)
        average_rating = p.get("average_rating", "0")
        review_count = p.get("review_count", 0)
        attrs = p.get("attributes", [])
        tags = ", ".join(t["name"] for t in p.get("tags", []))
        date_created = p.get("date_created", "")[:10]
        meta_str = _format_meta(p.get("meta_data", []))
        weight = p.get("weight", "")
        dimensions = p.get("dimensions", {})
        dims = f"{dimensions.get('length', '')}x{dimensions.get('width', '')}x{dimensions.get('height', '')}" if dimensions.get('length') else "—"

        lines.append(
            f"--- Producto ID {p['id']} ({ptype}) ---\n"
            f"Nombre: {p['name']}\n"
            f"SKU: {sku}\n"
            f"Tipo: {ptype}\n"
            f"Precio: ${price}"
            + (f" (regular: ${regular_price})" if regular_price and regular_price != price else "")
            + (f" — OFERTA: ${sale_price}" if sale_price else "")
            + "\n"
            f"Stock: {stock_status.replace('instock', 'En stock').replace('outofstock', 'Sin stock').replace('onbackorder', 'Backorder')}"
            + (f" ({stock_qty} unidades)" if stock_qty is not None else "")
            + "\n"
            f"Categorías: {categories}\n"
            + (f"Etiquetas: {tags}\n" if tags else "")
            + (f"Variaciones: {_format_variations_count(p)}\n" if ptype == "variable" else "")
            + f"Atributos:\n{_format_attributes(attrs)}\n"
            f"Valoraciones: {average_rating} ★ ({review_count} reseñas)\n"
            f"Vendidos: {total_sales}\n"
            f"Creado: {date_created}\n"
            f"Peso: {weight if weight else '—'}\n"
            f"Dimensiones: {dims}\n"
            f"Imagen: {image_url}\n"
            f"Descripción corta: {short_desc[:500] if short_desc else '—'}\n"
            f"Descripción: {description[:1000] if description else '—'}"
            + (f"\nMetadatos:\n{meta_str}" if meta_str else "")
        )
    return "\n\n".join(lines)


def _format_variations(data: list) -> str:
    if not data:
        return "No se encontraron variaciones."
    lines = []
    for v in data:
        attrs = []
        for a in v.get("attributes", []):
            attrs.append(f"{a.get('name', '')}: {a.get('option', '')}")
        meta_str = _format_meta(v.get("meta_data", []))
        description = v.get("description", "")
        lines.append(
            f"--- Variación ID {v['id']} ---\n"
            f"SKU: {v.get('sku', '—')}\n"
            f"Nombre: {v.get('name', '—')}\n"
            + (f"Descripción: {description[:300]}\n" if description else "")
            + f"Atributos: {', '.join(attrs) if attrs else '—'}\n"
            f"Precio: ${v.get('price', '—')}"
            + (f" (regular: ${v.get('regular_price', '')})" if v.get('regular_price') and v.get('regular_price') != v.get('price') else "")
            + (f" — OFERTA: ${v.get('sale_price', '')}" if v.get('sale_price') else "")
            + "\n"
            f"Stock: {v.get('stock_status', '—').replace('instock', 'En stock').replace('outofstock', 'Sin stock')}"
            + (f" ({v.get('stock_quantity')} unidades)" if v.get('stock_quantity') is not None else "")
            + "\n"
            f"Imagen: {v.get('image', {}).get('src', '—') if v.get('image') else '—'}"
            + (f"\nMetadatos:\n{meta_str}" if meta_str else "")
        )
    return "\n\n".join(lines)


def _format_orders(data: list) -> str:
    if not data:
        return "No se encontraron órdenes."
    lines = []
    for o in data:
        items = o.get("line_items", [])
        items_detail = "\n".join(
            f"  - {i['name']} x{i['quantity']} = ${i['total']}"
            + (f" (ID {i['product_id']}, variación {i.get('variation_id', '—')})" if i.get('product_id') else "")
            for i in items
        )
        billing = o.get("billing", {})
        shipping = o.get("shipping", {})
        meta_lines = []
        for m in o.get("meta_data", []):
            key = m.get("key", "")
            val = m.get("value", "")
            if isinstance(val, (dict, list)):
                val = json.dumps(val, ensure_ascii=False)
            meta_lines.append(f"  {key}: {val}")
        note = o.get("customer_note", "")
        transaction_id = o.get("transaction_id", "")
        date_paid = o.get("date_paid", "")[:19] if o.get("date_paid") else "—"
        discount_total = o.get("discount_total", "0")
        shipping_total = o.get("shipping_total", "0")
        tax_total = o.get("total_tax", "0")

        lines.append(
            f"--- Orden #{o.get('number', o['id'])} (ID {o['id']}) ---\n"
            f"Estado: {o.get('status', '—')}\n"
            f"Creada: {o.get('date_created', '—')}\n"
            + (f"Pagada: {date_paid}\n" if date_paid != "—" else "")
            + f"Total: ${o.get('total', '—')} ({o.get('currency', 'USD')})\n"
            f"Subtotal: ${o.get('subtotal', '—')}\n"
            f"Descuento: ${discount_total}\n"
            f"Envío: ${shipping_total}\n"
            f"Impuesto: ${tax_total}\n"
            f"Método de pago: {o.get('payment_method_title', '—')} ({o.get('payment_method', '—')})\n"
            + (f"Transacción: {transaction_id}\n" if transaction_id else "")
            + (f"Nota del cliente: {note}\n" if note else "")
            + (f"Metadatos:\n" + "\n".join(meta_lines) + "\n" if meta_lines else "")
            + f"Cliente: {billing.get('first_name', '')} {billing.get('last_name', '')} ({billing.get('email', '—')})\n"
            + f"Teléfono: {billing.get('phone', '—')}\n"
            + f"Dirección: {billing.get('address_1', '')}, {billing.get('city', '')}, {billing.get('state', '')} {billing.get('postcode', '')}, {billing.get('country', '')}\n"
            + (f"Envío a: {shipping.get('first_name', '')} {shipping.get('last_name', '')} — {shipping.get('address_1', '')}, {shipping.get('city', '')}, {shipping.get('state', '')} {shipping.get('postcode', '')}\n" if shipping.get('first_name') else "")
            + "Artículos:\n" + items_detail
        )
    return "\n\n".join(lines)


def _format_customers(data: list) -> str:
    if not data:
        return "No se encontraron clientes."
    lines = []
    for c in data:
        billing = c.get("billing", {})
        shipping = c.get("shipping", {})
        date_created = c.get("date_created", "")[:10]
        meta_str = _format_meta(c.get("meta_data", []))
        lines.append(
            f"--- Cliente ID {c['id']} ---\n"
            f"Nombre: {c.get('first_name', '')} {c.get('last_name', '')}\n"
            f"Email: {c.get('email', '—')}\n"
            f"Teléfono: {billing.get('phone', '—')}\n"
            f"Usuario: {c.get('username', '—')}\n"
            f"Roles: {', '.join(c.get('roles', []))}\n"
            f"Órdenes totales: {c.get('orders_count', 0)}\n"
            f"Total gastado: ${c.get('total_spent', '0')}\n"
            f"Creado: {date_created}\n"
            f"Dirección facturación: {billing.get('address_1', '')}, {billing.get('city', '')}, {billing.get('state', '')} {billing.get('postcode', '')}, {billing.get('country', '')}\n"
            + (f"Dirección envío: {shipping.get('address_1', '')}, {shipping.get('city', '')}, {shipping.get('state', '')} {shipping.get('postcode', '')}, {shipping.get('country', '')}" if shipping.get('address_1') else "")
            + (f"\nMetadatos:\n{meta_str}" if meta_str else "")
        )
    return "\n\n".join(lines)


def _format_categories(data: list) -> str:
    if not data:
        return "No se encontraron categorías."
    lines = []
    for c in data:
        display = c.get("display", "—")
        lines.append(
            f"--- Categoría ID {c['id']} ---\n"
            f"Nombre: {c['name']}\n"
            f"Slug: {c.get('slug', '—')}\n"
            f"Descripción: {c.get('description', '—') or '—'}\n"
            f"Productos: {c.get('count', 0)}\n"
            f"Padre: {c.get('parent', 0)}\n"
            f"Display: {display}\n"
            f"Imagen: {c.get('image', {}).get('src', '—') if c.get('image') else '—'}"
        )
    return "\n\n".join(lines)


def _format_coupons(data: list) -> str:
    if not data:
        return "No se encontraron cupones."
    lines = []
    for c in data:
        lines.append(
            f"--- Cupón ID {c['id']} ---\n"
            f"Código: {c.get('code', '—')}\n"
            f"Descuento: {c.get('amount', '0')} ({c.get('discount_type', '—')})\n"
            f"Descripción: {c.get('description', '—') or '—'}\n"
            f"Fecha expira: {c.get('date_expires', '—') or 'No expira'}\n"
            f"Usos: {c.get('usage_count', 0)} / {c.get('usage_limit', '∞') if c.get('usage_limit') else '∞'}\n"
            f"Por cliente: {c.get('usage_limit_per_user', '∞') if c.get('usage_limit_per_user') else '∞'}\n"
            f"Envío gratis: {'Sí' if c.get('free_shipping') else 'No'}\n"
            f"Mínimo: ${c.get('minimum_amount', '0')}\n"
            f"Máximo: ${c.get('maximum_amount', '0')}\n"
            f"Individual: {'Sí' if c.get('individual_use') else 'No'}\n"
            f"Excluir sale: {'Sí' if c.get('exclude_sale_items') else 'No'}"
        )
    return "\n\n".join(lines)


def _format_reviews(data: list) -> str:
    if not data:
        return "No se encontraron reseñas."
    lines = []
    for r in data:
        lines.append(
            f"--- Reseña ID {r['id']} ---\n"
            f"Producto ID: {r.get('product_id', '—')}\n"
            f"Nombre: {r.get('reviewer', '—')}\n"
            f"Email: {r.get('reviewer_email', '—')}\n"
            f"Rating: {'★' * int(r.get('rating', 0))}{'☆' * (5 - int(r.get('rating', 0)))}\n"
            f"Reseña: {r.get('review', '—')[:500]}\n"
            f"Estado: {r.get('status', '—')}\n"
            f"Fecha: {r.get('date_created', '—')}"
        )
    return "\n\n".join(lines)


def _format_gateways(data: list) -> str:
    if not data:
        return "No se encontraron gateways de pago."
    lines = []
    for g in data:
        lines.append(
            f"--- {g.get('title', '—')} (ID: {g.get('id', '—')}) ---\n"
            f"Habilitado: {'Sí' if g.get('enabled') else 'No'}\n"
            f"Descripción: {g.get('description', '—') or '—'}\n"
            f"Instrucciones: {g.get('instructions', '—') or '—'}\n"
            f"Orden: {g.get('order', 0)}\n"
            f"Método: {g.get('method_title', '—')}"
        )
    return "\n\n".join(lines)


def _format_shipping(data: list) -> str:
    if not data:
        return "No se encontraron métodos de envío."
    lines = []
    for s in data:
        lines.append(
            f"--- {s.get('title', '—')} (ID: {s.get('id', '—')}) ---\n"
            f"Descripción: {s.get('description', '—') or '—'}"
        )
    return "\n\n".join(lines)


def _format_attributes(data: list) -> str:
    if not data:
        return "No se encontraron atributos."
    lines = []
    for a in data:
        lines.append(
            f"--- Atributo ID {a['id']} ---\n"
            f"Nombre: {a.get('name', '—')}\n"
            f"Slug: {a.get('slug', '—')}\n"
            f"Tipo: {a.get('type', '—')}\n"
            f"Orden: {a.get('order_by', '—')}\n"
            f"Archivar: {'Sí' if a.get('has_archives') else 'No'}"
        )
    return "\n\n".join(lines)


def _format_tags(data: list) -> str:
    if not data:
        return "No se encontraron tags."
    lines = []
    for t in data:
        lines.append(
            f"--- Tag ID {t['id']} ---\n"
            f"Nombre: {t.get('name', '—')}\n"
            f"Slug: {t.get('slug', '—')}\n"
            f"Descripción: {t.get('description', '—') or '—'}\n"
            f"Productos: {t.get('count', 0)}"
        )
    return "\n\n".join(lines)


def _format_reports(data: list) -> str:
    if not data:
        return "No hay datos de reportes."
    lines = []
    for item in data:
        lines.append(f"- {item.get('slug', '—')}: {item.get('description', '—')}")
    return "\n".join(lines)


def _format_store_info(data: dict) -> str:
    return (
        f"--- Información de la Tienda ---\n"
        f"URL: {data.get('url', '—')}\n"
        f"Nombre: {data.get('name', '—')}\n"
        f"Descripción: {data.get('description', '—') or '—'}\n"
        f"Meta descripción: {data.get('meta_description', '—') or '—'}\n"
        f"Páginas: {json.dumps(data.get('pages', {}), ensure_ascii=False)}\n"
        f"Moneda: {data.get('currency', '—')} ({data.get('currency_symbol', '—')})\n"
        f"Decimales: {data.get('currency_format', {}).get('decimal_separator', '—')}\n"
        f"Thousand sep: {data.get('currency_format', {}).get('thousand_separator', '—')}\n"
        f"Zona horaria: {data.get('timezone', '—')}\n"
        f"Unidad peso: {data.get('weight_unit', '—')}\n"
        f"Unidad dimensión: {data.get('dimension_unit', '—')}\n"
        f"Dirección: {data.get('store_address', '—')}\n"
        f"Teléfono: {data.get('phone', '—')}\n"
        f"Email: {data.get('admin_email', '—')}"
    )


FORMATTERS = {
    "get_products": _format_products, "get_product": _format_products,
    "get_product_variations": _format_variations,
    "create_product": _format_products, "update_product": _format_products,
    "get_orders": _format_orders, "get_order": _format_orders,
    "create_order": _format_orders, "update_order": _format_orders,
    "get_customers": _format_customers, "get_customer": _format_customers,
    "create_customer": _format_customers, "update_customer": _format_customers,
    "get_categories": _format_categories,
    "get_coupons": _format_coupons, "get_reviews": _format_reviews,
    "get_attributes": _format_attributes, "get_tags": _format_tags,
    "get_shipping_methods": _format_shipping,
    "get_payment_gateways": _format_gateways,
    "get_reports": _format_reports, "get_store_info": _format_store_info,
}

ENDPOINTS = {
    "get_products": "/wp-json/wc/v3/products",
    "get_product": "/wp-json/wc/v3/products",
    "get_product_variations": "/wp-json/wc/v3/products",
    "create_product": "/wp-json/wc/v3/products",
    "update_product": "/wp-json/wc/v3/products",
    "delete_product": "/wp-json/wc/v3/products",
    "get_orders": "/wp-json/wc/v3/orders",
    "get_order": "/wp-json/wc/v3/orders",
    "create_order": "/wp-json/wc/v3/orders",
    "update_order": "/wp-json/wc/v3/orders",
    "delete_order": "/wp-json/wc/v3/orders",
    "get_customers": "/wp-json/wc/v3/customers",
    "get_customer": "/wp-json/wc/v3/customers",
    "create_customer": "/wp-json/wc/v3/customers",
    "update_customer": "/wp-json/wc/v3/customers",
    "delete_customer": "/wp-json/wc/v3/customers",
    "get_categories": "/wp-json/wc/v3/products/categories",
    "get_coupons": "/wp-json/wc/v3/coupons",
    "get_reviews": "/wp-json/wc/v3/products/reviews",
    "get_attributes": "/wp-json/wc/v3/products/attributes",
    "get_tags": "/wp-json/wc/v3/products/tags",
    "get_shipping_methods": "/wp-json/wc/v3/shipping_methods",
    "get_payment_gateways": "/wp-json/wc/v3/payment_gateways",
    "get_reports": "/wp-json/wc/v3/reports",
    "get_sales_report": "/wp-json/wc/v3/reports/sales",
    "get_top_sellers": "/wp-json/wc/v3/reports/top_sellers",
    "get_store_info": "/wp-json/wc/v3",
}

METHODS = {
    "create_product": "POST", "update_product": "PUT", "delete_product": "DELETE",
    "create_order": "POST", "update_order": "PUT", "delete_order": "DELETE",
    "create_customer": "POST", "update_customer": "PUT", "delete_customer": "DELETE",
}


async def _wc_request(method: str, url: str, auth_header: str, params: dict = None, json_data: dict = None) -> tuple:
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.request(
                method, url, params=params,
                headers={
                    "Authorization": auth_header,
                    "User-Agent": "OmniaGateway/1.0",
                    "Content-Type": "application/json",
                },
                json=json_data, timeout=60,
            )
            if resp.status_code == 401:
                return None, {"error": "Credenciales de WooCommerce inválidas. Verifica consumer_key y consumer_secret."}
            if resp.status_code == 403:
                return None, {"error": "Acceso denegado. El consumer_key no tiene permisos suficientes."}
            if resp.status_code == 404:
                return None, {"error": "Recurso no encontrado."}
            if resp.status_code in (400, 422):
                err_data = resp.json()
                msg = err_data.get("message", "Solicitud inválida")
                details = err_data.get("data", {}).get("details")
                if details:
                    msg += f": {json.dumps(details, ensure_ascii=False)}"
                return None, {"error": msg}
            resp.raise_for_status()
            data = resp.json()
            return resp, data
        except httpx.TimeoutException:
            return None, {"error": "WooCommerce no respondió a tiempo. Verifica la URL del sitio."}
        except httpx.HTTPStatusError as e:
            return None, {"error": f"Error HTTP {e.response.status_code} al consultar WooCommerce."}
        except httpx.RequestError:
            return None, {"error": f"No se pudo conectar. Verifica que la URL sea correcta y accesible."}
        except Exception as e:
            return None, {"error": f"Error: {str(e)}"}


async def _calculate_sales_from_orders(auth_header: str, base_url: str, after: str = None, before: str = None) -> dict:
    """Calcula ventas reales consultando órdenes, porque el endpoint /reports/sales de WC puede dar 0 con ciertas monedas."""
    params = {"per_page": 100, "page": 1, "status": "completed"}
    if after:
        params["after"] = after
    if before:
        params["before"] = before

    total_sales = 0.0
    total_orders = 0
    total_items = 0
    all_orders = []
    currencies = {}

    while True:
        resp, data = await _wc_request("GET", f"{base_url}/wp-json/wc/v3/orders", auth_header, params=params)
        if resp is None:
            return data

        if not data:
            break

        for o in data:
            total_sales += float(o.get("total", 0))
            total_items += sum(i.get("quantity", 0) for i in o.get("line_items", []))
            cur = o.get("currency", "USD")
            currencies[cur] = currencies.get(cur, 0) + 1

        total_orders += len(data)
        x_total = resp.headers.get("X-WP-Total", "0")
        total_pages = int(resp.headers.get("X-WP-TotalPages", 1))
        if params["page"] >= total_pages:
            break
        params["page"] += 1

    currency_detail = ", ".join(f"{v} órdenes en {k}" for k, v in currencies.items())
    avg_order = round(total_sales / total_orders, 2) if total_orders else 0

    return {
        "success": True,
        "content": (
            f"--- Reporte de Ventas ---\n"
            f"Total vendido: ${total_sales:.2f}\n"
            f"Total órdenes completadas: {total_orders}\n"
            f"Total artículos vendidos: {total_items}\n"
            f"Promedio por orden: ${avg_order:.2f}\n"
            f"Monedas: {currency_detail}\n"
            + (f"\nPeríodo: {after or 'inicio'} → {before or 'ahora'}" if after or before else "")
        ),
    }


async def execute(
    site_url: str, consumer_key: str, consumer_secret: str,
    action: str,
    search: str = None,
    product_id: int = None, order_id: int = None, customer_id: int = None,
    limit: int = 10, status: str = None, page: int = 1,
    after: str = None, before: str = None,
    product_data: dict = None, order_data: dict = None,
    customer_data: dict = None, coupon_data: dict = None,
) -> dict:
    endpoint = ENDPOINTS.get(action)
    if not endpoint:
        return {"error": f"Acción '{action}' no válida."}

    limit = max(1, min(100, limit))
    auth_header = _build_auth(consumer_key, consumer_secret)
    base_url = site_url.rstrip("/")
    method = METHODS.get(action, "GET")

    # --- Sales report: calculate from real orders (WC reports endpoint is unreliable) ---
    if action == "get_sales_report":
        return await _calculate_sales_from_orders(auth_header, base_url, after, before)

    # --- DELETE ---
    if action == "delete_product":
        if not product_id: return {"error": "Se requiere product_id."}
        resp, data = await _wc_request("DELETE", f"{base_url}{endpoint}/{product_id}", auth_header)
        if resp is None: return data
        return {"success": True, "content": f"Producto ID {product_id} eliminado correctamente.", "action": action}

    if action == "delete_order":
        if not order_id: return {"error": "Se requiere order_id."}
        resp, data = await _wc_request("DELETE", f"{base_url}{endpoint}/{order_id}", auth_header)
        if resp is None: return data
        return {"success": True, "content": f"Orden #{order_id} eliminada correctamente.", "action": action}

    if action == "delete_customer":
        if not customer_id: return {"error": "Se requiere customer_id."}
        resp, data = await _wc_request("DELETE", f"{base_url}{endpoint}/{customer_id}", auth_header)
        if resp is None: return data
        return {"success": True, "content": f"Cliente ID {customer_id} eliminado correctamente.", "action": action}

    # --- CREATE / UPDATE ---
    if action in ("create_product", "update_product"):
        if action == "update_product" and not product_id: return {"error": "Se requiere product_id."}
        if not product_data: return {"error": f"Se requiere product_data para {action}."}
        url = f"{base_url}{endpoint}" + (f"/{product_id}" if action == "update_product" else "")
        resp, data = await _wc_request(method, url, auth_header, json_data=product_data)
        if resp is None: return data
        content = FORMATTERS[action]([data]) if data else "Sin datos."
        return {"success": True, "content": content, "action": action, "results_count": 1}

    if action in ("create_order", "update_order"):
        if action == "update_order" and not order_id: return {"error": "Se requiere order_id."}
        if not order_data: return {"error": f"Se requiere order_data para {action}."}
        url = f"{base_url}{endpoint}" + (f"/{order_id}" if action == "update_order" else "")
        resp, data = await _wc_request(method, url, auth_header, json_data=order_data)
        if resp is None: return data
        content = FORMATTERS[action]([data]) if data else "Sin datos."
        return {"success": True, "content": content, "action": action, "results_count": 1}

    if action in ("create_customer", "update_customer"):
        if action == "update_customer" and not customer_id: return {"error": "Se requiere customer_id."}
        if not customer_data: return {"error": f"Se requiere customer_data para {action}."}
        url = f"{base_url}{endpoint}" + (f"/{customer_id}" if action == "update_customer" else "")
        resp, data = await _wc_request(method, url, auth_header, json_data=customer_data)
        if resp is None: return data
        content = FORMATTERS[action]([data]) if data else "Sin datos."
        return {"success": True, "content": content, "action": action, "results_count": 1}

    # --- Store info is a single object, not a list ---
    if action == "get_store_info":
        resp, data = await _wc_request("GET", f"{base_url}{endpoint}", auth_header)
        if resp is None: return data
        content = _format_store_info(data) if data else "Sin datos."
        return {"success": True, "content": content, "action": action}

    # --- GET single resource ---
    url = f"{base_url}{endpoint}"

    if action == "get_product":
        if not product_id: return {"error": "Se requiere product_id."}
        url = f"{url}/{product_id}"
    elif action == "get_order":
        if not order_id: return {"error": "Se requiere order_id."}
        url = f"{url}/{order_id}"
    elif action == "get_customer":
        if not customer_id: return {"error": "Se requiere customer_id."}
        url = f"{url}/{customer_id}"
    elif action == "get_product_variations":
        if not product_id: return {"error": "Se requiere product_id."}
        url = f"{url}/{product_id}/variations"

    params = {}
    is_list = action not in ("get_product", "get_order", "get_customer")
    needs_pagination = is_list or action == "get_product_variations"

    if needs_pagination:
        params = {"per_page": limit, "page": page}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        if after:
            params["after"] = after
        if before:
            params["before"] = before

    resp, data = await _wc_request(method, url, auth_header, params=params)
    if resp is None:
        return data

    if not is_list:
        data = [data] if data else []
    elif not isinstance(data, list):
        data = [data]

    formatter = FORMATTERS.get(action, lambda d: str(d))
    content = formatter(data)

    total = resp.headers.get("X-WP-Total", len(data))
    total_pages = resp.headers.get("X-WP-TotalPages", 1)

    summary = (
        f"Total resultados: {total} | Página {page} de {total_pages} | "
        f"Mostrando {len(data)} resultados\n\n"
    )

    return {
        "success": True,
        "content": summary + content if needs_pagination else content,
        "action": action,
        "total": int(total),
        "page": page,
        "total_pages": int(total_pages),
        "results_count": len(data),
    }
