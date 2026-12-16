"""Generate a conservative OpenAPI document from the live Django URL registry.

Only route/method/security metadata is inferred automatically. Request and
response schemas are intentionally omitted unless a view declares them.
"""
import re

from django.conf import settings
from django.urls import URLPattern, URLResolver, get_resolver
from django.views import View


def _route_text(pattern):
    route = getattr(pattern, "_route", None)
    if route is not None:
        return route
    return str(pattern.pattern).lstrip("^").rstrip("$")


def _methods(callback):
    actions = getattr(callback, "actions", None)
    if actions:
        methods = {method.upper() for method in actions if method}
    else:
        view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
        if view_class is not None:
            methods = {
                method.upper()
                for method in getattr(view_class, "http_method_names", ())
                if method not in {"options", "head"} and callable(getattr(view_class, method, None))
            }
        else:
            methods = {"GET"}
    return sorted(methods)


def _is_authenticated(callback):
    view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
    if view_class is not None:
        authentication = getattr(view_class, "authentication_classes", None)
        if authentication is not None:
            return bool(authentication)
        permission_classes = getattr(view_class, "permission_classes", None)
        if permission_classes is not None:
            return any(
                permission.__name__ not in {"AllowAny"}
                for permission in permission_classes
            )
    defaults = settings.REST_FRAMEWORK.get("DEFAULT_AUTHENTICATION_CLASSES", [])
    return bool(defaults)


def _collect(patterns, prefix="", rows=None):
    rows = rows if rows is not None else []
    for entry in patterns:
        route = prefix + _route_text(entry)
        if isinstance(entry, URLResolver):
            _collect(entry.url_patterns, route, rows)
        elif isinstance(entry, URLPattern):
            if route.rstrip("/").endswith(("docs", "openapi.json")):
                continue
            callback = entry.callback
            rows.append({
                "path": "/" + route.lstrip("/"),
                "name": entry.name or getattr(callback, "__name__", "endpoint"),
                "callback": callback,
            })
    return rows


def build_openapi_document():
    endpoints = _collect(get_resolver("api.v1.urls").url_patterns, "api/v1/")
    paths = {}
    for endpoint in endpoints:
        route = re.sub(r"<(?:[a-zA-Z_][a-zA-Z0-9_]*:)?([a-zA-Z_][a-zA-Z0-9_]*)>", r"{\1}", endpoint["path"])
        callback = endpoint["callback"]
        view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
        description = (getattr(view_class, "__doc__", None) or getattr(callback, "__doc__", None) or "").strip()
        summary = description.splitlines()[0].strip() if description else endpoint["name"].replace("-", " ").replace("_", " ").title()
        tag = route.strip("/").split("/")[2] if len(route.strip("/").split("/")) > 2 else "platform"
        operations = paths.setdefault(route, {})
        for method in _methods(callback):
            operation = {
                "operationId": f'{endpoint["name"]}_{method.lower()}',
                "summary": summary[:160],
                "tags": [tag],
                "responses": {
                    "200": {"description": "Successful response. See endpoint implementation for the exact payload."},
                    "400": {"description": "Invalid request or validation failure."},
                    "401": {"description": "Authentication required or token invalid."},
                    "403": {"description": "Authenticated user is not allowed to access this resource."},
                },
            }
            if _is_authenticated(callback):
                operation["security"] = [{"BearerAuth": []}]
            operations[method.lower()] = operation

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Nexora API",
            "version": "1.0.0",
            "description": (
                "Generated from the live Django URL registry. Route and method metadata "
                "are authoritative; payload schemas are not guessed and must be added "
                "explicitly by the owning domain when stabilized."
            ),
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "Firebase ID token or Nexora-issued access token, depending on endpoint.",
                }
            }
        },
        "paths": paths,
    }
