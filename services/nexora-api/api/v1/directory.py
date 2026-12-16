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
    view_class = getattr(callback, "cls", None)
    if view_class is not None:
        methods = getattr(view_class, "http_method_names", ())
        return sorted({method.upper() for method in methods if method != "options" and hasattr(view_class, method)})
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
        if route.endswith("docs/") or route.endswith("docs"):
            continue
        rows.append({
            "path": "/" + route.lstrip("/"),
            "name": entry.name or getattr(callback, "__name__", "endpoint"),
            "methods": _allowed_methods(callback),
        })
    return rows


def api_directory(request):
    """Show API endpoints at the server root and API version root."""
    endpoints = _collect(get_resolver("api.v1.urls").url_patterns, "api/v1/")
    endpoints.sort(key=lambda item: (item["path"], item["name"]))
    rows = []
    for endpoint in endpoints:
        methods = " ".join(
            f'<span class="method">{escape(method)}</span>'
            for method in endpoint["methods"]
        )
        rows.append(
            "<tr>"
            f'<td><code>{escape(endpoint["path"])}</code></td>'
            f"<td>{methods}</td>"
            f'<td>{escape(endpoint["name"])}</td>'
            "</tr>"
        )
    table_rows = "".join(rows) or '<tr><td colspan="3">No endpoints registered.</td></tr>'
    page = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Nexora API endpoint directory">
<title>Nexora API Directory</title>
<style>
:root{color-scheme:light dark;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
body{margin:0;background:#101827;color:#e8eef8}
main{max-width:1100px;margin:0 auto;padding:36px 20px}
header{padding:28px;border:1px solid #334155;border-radius:18px;background:#172338}
h1{margin:0 0 8px;font-size:clamp(26px,5vw,38px)}
p{color:#aebbd0;line-height:1.6}
a{color:#8ec5ff}
.meta{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}
.pill{padding:7px 11px;border-radius:999px;background:#263852;color:#cfe3ff;font-size:13px}
.toolbar{display:flex;gap:12px;flex-wrap:wrap;margin:22px 0}
input{flex:1;min-width:220px;padding:12px 14px;border:1px solid #475569;border-radius:10px;background:#172338;color:#fff}
table{width:100%;border-collapse:collapse;background:#172338;border:1px solid #334155;border-radius:14px;overflow:hidden}
th,td{text-align:left;padding:13px 14px;border-bottom:1px solid #334155;vertical-align:top}
th{color:#aebbd0;font-size:12px;text-transform:uppercase;letter-spacing:.06em}
code{overflow-wrap:anywhere;color:#d8e8ff}
.method{display:inline-block;margin:0 4px 4px 0;padding:4px 7px;border-radius:6px;background:#244b42;color:#b8f3d7;font-size:11px;font-weight:700}
small{color:#91a2bb}
@media(max-width:700px){main{padding:18px 12px}th:nth-child(3),td:nth-child(3){display:none}th,td{padding:10px 8px;font-size:13px}}
</style>
</head>
<body><main>
<header>
<h1>Nexora API Directory</h1>
<p>Dokumentasi endpoint yang dibaca langsung dari URL resolver Django. Gunakan prefix versi API dan kirim request JSON sesuai kontrak setiap endpoint.</p>
<div class="meta">
<span class="pill">API version: v1</span>
<span class="pill">Endpoint terdaftar: __COUNT__</span>
<a class="pill" href="/api/v1/health/">Health check</a>
<a class="pill" href="/admin/">Django Admin</a>
</div>
</header>
<div class="toolbar">
<input id="filter" type="search" placeholder="Cari path, metode, atau nama endpoint..." aria-label="Cari endpoint">
</div>
<table>
<thead><tr><th>Endpoint</th><th>Method</th><th>Route name</th></tr></thead>
<tbody id="endpoint-list">__ROWS__</tbody>
</table>
<p><small>Catatan: daftar ini menunjukkan route yang terdaftar, bukan jaminan akses publik. Endpoint tetap mengikuti autentikasi, permission, validasi, dan pembatasan akses masing-masing.</small></p>
<p><small>Base URL untuk frontend: <code>/api/v1</code>. Ganti dengan domain server pada konfigurasi environment Expo.</small></p>
</main>
<script>
const filter=document.getElementById("filter");
filter.addEventListener("input",()=>{
 const query=filter.value.toLowerCase();
 document.querySelectorAll("#endpoint-list tr").forEach(row=>{
  row.hidden=!row.textContent.toLowerCase().includes(query);
 });
});
</script>
</body></html>"""
    page = page.replace("__COUNT__", str(len(endpoints))).replace("__ROWS__", table_rows)
    return HttpResponse(page, content_type="text/html; charset=utf-8")
