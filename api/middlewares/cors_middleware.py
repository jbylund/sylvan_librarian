"""CORS middleware for controlling cross-origin resource sharing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api.middlewares.admin_auth_middleware import is_admin_path

if TYPE_CHECKING:
    import falcon


class CORSMiddleware:
    """Allow cross-origin reads of public responses."""

    def process_response(
        self,
        req: falcon.Request,
        resp: falcon.Response,
        resource: object,
        req_succeeded: bool,
    ) -> None:
        """Add CORS headers to the response."""
        del resource, req_succeeded
        if not is_admin_path(req.path):
            resp.set_header("Access-Control-Allow-Origin", "*")
