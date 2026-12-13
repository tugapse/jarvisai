from typing import List, Tuple
import ai.functions as func  # aligns with your existing logging/debug utilities

class MIMETypeFixerMiddleware:
    """
    Middleware designed to inspect HTTP requests for static assets and ensure
    the 'Content-Type' header is correctly set based on the file extension.

    This prevents issues where static assets might be served without the
    appropriate MIME type, which is crucial for browser rendering.
    """
    def __init__(self, app):
        """
        Initializes the MIMETypeFixerMiddleware.

        Args:
            app: The next application or middleware in the stack.
        """
        self.app = app
        func.debug("MIMETypeFixerMiddleware initialized.")

    async def __call__(self, scope, receive, send):
        """
        The main entry point for the middleware, handling the request flow.

        It checks if the request is for a known static asset and, if so,
        sets the Content-Type header before passing control to the next layer.

        Args:
            scope: The ASGI scope dictionary containing request details.
            receive: The ASGI receive callable.
            send: The ASGI send callable.
        """
        # Only handle HTTP requests for common static assets
        if scope.get('type') == 'http' and scope.get('path', '').endswith(('.js', '.css', '.png', '.jpg', '.svg')):
            original_path = scope['path']
            mime_type = self._determine_mime_type(original_path)

            # Check if Content-Type header already exists to avoid duplicates
            headers: List[Tuple[bytes, bytes]] = scope.get('headers', [])
            if not any(header[0] == b'content-type' for header in headers):
                headers.append((b'Content-Type', mime_type.encode('utf-8')))
                scope['headers'] = headers
                func.debug(f"MIMETypeFixerMiddleware: Set Content-Type for {original_path} to {mime_type}")
            else:
                func.debug(f"MIMETypeFixerMiddleware: Content-Type already set for {original_path}, skipping.")

            await self.app(scope, receive, send)
        else:
            await self.app(scope, receive, send)

    def _determine_mime_type(self, path: str) -> str:
        """
        Determines the appropriate MIME type string based on the file extension.

        Args:
            path: The file path string being requested.

        Returns:
            The corresponding MIME type string (e.g., 'text/css').
        """
        if path.endswith('.js'):
            return 'application/javascript'
        elif path.endswith('.css'):
            return 'text/css'
        elif path.endswith('.png'):
            return 'image/png'
        elif path.endswith('.jpg') or path.endswith('.jpeg'):
            return 'image/jpeg'
        elif path.endswith('.svg'):
            return 'image/svg+xml'
        else:
            func.debug(f"MIMETypeFixerMiddleware: Could not determine specific MIME type for {path}, falling back to octet-stream.")
            return 'application/octet-stream'  # Default fallback

def request_language(header: str | None) -> str | None:
    """
    Determines the server's locale based on the provided Accept-Language header.

    It iterates through the accepted language tags and returns the first one
    that matches a known locale configuration in the system.

    Args:
        header: The raw string value of the Accept-Language header.

    Returns:
        The matched locale identifier string, or None if no match is found.
    """
    from ai.modules.server.routers.locale import accepted_languages
    from ai.services.locale_service import LocaleService
    service = LocaleService.get_instance()
    for tag in accepted_languages(header):
        match = service.match_locale(tag)
        if match:
            return match
    return None


class RequestLocaleMiddleware:
    """
    Answers each request in the language its Accept-Language asks for: error details, messages and
    every other text looked up while it is served. The web UI sends the language chosen in its
    picker. Without the header (CLI clients, scripts) or with a language the server has no catalogs
    for, the server's own language applies.
    """
    def __init__(self, app):
        """
        Initializes the RequestLocaleMiddleware.

        Args:
            app: The next application or middleware in the stack.
        """
        self.app = app

    async def __call__(self, scope, receive, send):
        """
        The main entry point for the middleware, handling the request flow.

        It checks for the Accept-Language header, determines the locale, and wraps the
        application call within the context of the determined locale if one is found.

        Args:
            scope: The ASGI scope dictionary containing request details.
            receive: The ASGI receive callable.
            send: The ASGI send callable.
        """
        if scope.get("type") not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        header = next((value.decode("latin-1") for name, value in scope.get("headers") or []
                       if name == b"accept-language"), None)
        locale = request_language(header) if header else None
        if locale is None:
            await self.app(scope, receive, send)
            return
        from ai.services.locale_service import use_locale
        with use_locale(locale):
            await self.app(scope, receive, send)