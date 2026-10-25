# Python imports
from functools import wraps

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from .access import has_permission
from .registry import PERMISSION_REGISTRY


def require_feature_permission(permission_key):
    """Refuse a workspace view (with a `slug` kwarg) unless the user's role grants the permission."""
    if permission_key not in PERMISSION_REGISTRY:
        raise ValueError(f"Unknown permission '{permission_key}'")

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            if not has_permission(request.user, permission_key, workspace_slug=kwargs["slug"]):
                return Response(
                    {"error": f"Your role doesn't allow this ({PERMISSION_REGISTRY[permission_key].label})."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return view_func(instance, request, *args, **kwargs)

        return _wrapped_view

    return decorator
