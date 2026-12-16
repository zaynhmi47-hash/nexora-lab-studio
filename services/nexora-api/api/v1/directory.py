"""Human-readable API directory rendered from the live Django URL resolver."""
from html import escape

from django.http import HttpResponse
from django.urls import URLPattern, URLResolver, get_resolver


def _route_text(pattern):
    route = getattr(pattern, "_route", None)
    if route is not None:
        return route
    return str(pattern.pattern).lstrip("^").rstrip("$")


def _allowed_methods(callback):
    actions = getattr(callback, "actions", None)
    if actions:
        return sorted({method.upper() for method in actions if method})
    view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
    if view_class is not None:
        methods = getattr(view_class, "http_method_names", ())
        return sorted({method.upper() for method in methods if method not in {"options", "head"} and callable(getattr(view_class, method, None))})
    return ["GET"]


def _collect(patterns, prefix="", rows=None):
    rows = rows if rows is not None else []
    for entry in patterns:
        route = prefix + _route_text(entry)
        if isinstance(entry, URLResolver):
            _collect(entry.url_patterns, route, rows)
            continue
        if not isinstance(entry, URLPattern):
            continue
        callback = entry.callback
        if route.rstrip("/").endswith(("docs", "openapi.json")):
            continue
        view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
        description = (getattr(view_class, "__doc__", None) or getattr(callback, "__doc__", None) or "").strip()
        rows.append({
            "path": "/" + route.lstrip("/"),
            "name": entry.name or getattr(callback, "__name__", "endpoint"),
            "methods": _allowed_methods(callback),
            "description": description.splitlines()[0][:160] if description else "",
        })
    return rows


def api_directory(request):
    """Show API endpoints at the server root and API version root."""
    endpoints = _collect(get_resolver("api.v1.urls").url_patterns, "api/v1/")
    endpoints.sort(key=lambda item: (item["path"], item["name"]))
    rows = []
    for endpoint in endpoints:
        methods = " ".join(f'<span class="method">{escape(method)}</span>' for method in endpoint["methods"])
        description = f'<small>{escape(endpoint["description"])}</small>' if endpoint["description"] else ""
        rows.append(
            "<tr>"
            f'<td><code>{escape(endpoint["path"])}</code><br>{description}</td>'
            f"<td>{methods}</td>"
            f'<td>{escape(endpoint["name"])}</td>'
            "</tr>"
        )
    table_rows = "".join(rows) or '<tr><td colspan="3">No endpoints registered.</td></tr>'
    page = """<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Nexora API endpoint directory"><title>Nexora API Directory</title>
<style>
:root{color-scheme:light dark;font-family:Inter,ui-sans-serif,system-ui,sans-serif}body{margin:0;background:#101827;color:#e8eef8}
main{max-width:1100px;margin:0 auto;padding:36px 20px}header{padding:28px;border:1px solid #334155;border-radius:18px;background:#172338}
h1{margin:0 0 8px;font-size:clamp(26px,5vw,38px)}p{color:#aebbd0;line-height:1.6}a{color:#8ec5ff}
.meta{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}.pill{padding:7px 11px;border-radius:999px;background:#263852;color:#cfe3ff;font-size:13px;text-decoration:none}
.toolbar{margin:22px 0}input{box-sizing:border-box;width:100%;padding:12px 14px;border:1px solid #475569;border-radius:10px;background:#172338;color:#fff}
table{width:100%;border-collapse:collapse;background:#172338;border:1px solid #334155;border-radius:14px;overflow:hidden}
th,td{text-align:left;padding:13px 14px;border-bottom:1px solid #334155;vertical-align:top}th{color:#aebbd0;font-size:12px;text-transform:uppercase;letter-spacing:.06em}
code{overflow-wrap:anywhere;color:#d8e8ff}.method{display:inline-block;margin:0 4px 4px 0;padding:4px 7px;border-radius:6px;background:#244b42;color:#b8f3d7;font-size:11px;font-weight:700}
small{color:#91a2bb}@media(max-width:700px){main{padding:18px 12px}th:nth-child(3),td:nth-child(3){display:none}th,td{padding:10px 8px;font-size:13px}}
</style></head><body><main><header><h1>Nexora API Directory</h1>
<p>Daftar endpoint dibaca dari URL resolver Django. Spesifikasi mesin tersedia dalam format OpenAPI JSON.</p>
<div class="meta"><span class="pill">API v1</span><span class="pill">Endpoint: __COUNT__</span>
<a class="pill" href="/api/v1/openapi.json">OpenAPI JSON</a><a class="pill" href="/api/v1/health/">Health check</a><a class="pill" href="/admin/">Django Admin</a></div></header>
<div class="toolbar"><input id="filter" type="search" placeholder="Cari endpoint, metode, atau nama route..." aria-label="Cari endpoint"></div>
<table><thead><tr><th>Endpoint</th><th>Method</th><th>Route name</th></tr></thead><tbody id="endpoint-list">__ROWS__</tbody></table>
<p><small>Daftar route bukan jaminan akses publik. Autentikasi dan permission tetap diberlakukan pada setiap endpoint. Skema payload hanya akan dicantumkan jika didefinisikan secara eksplisit oleh modul domain.</small></p>
<p><small>Base URL: <code>/api/v1</code>. Untuk aplikasi Expo, gunakan domain backend dari environment; jangan mengandalkan localhost pada perangkat fisik.</small></p>
</main><script>
const filter=document.getElementById("filter");filter.addEventListener("input",()=>{const q=filter.value.toLowerCase();document.querySelectorAll("#endpoint-list tr").forEach(row=>{row.hidden=!row.textContent.toLowerCase().includes(q);});});
</script></body></html>"""
    page = page.replace("__COUNT__", str(len(endpoints))).replace("__ROWS__", table_rows)
    return HttpResponse(page, content_type="text/html; charset=utf-8")
