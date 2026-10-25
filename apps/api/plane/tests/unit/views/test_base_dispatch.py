"""
Regression tests for the ``dispatch()`` exception handling on the shared
``BaseAPIView`` / ``BaseViewSet`` classes.

When ``super().dispatch()`` raises an unhandled exception, ``dispatch()`` must
return the HTTP ``Response`` produced by ``handle_exception()`` -- not the raw
exception object. Returning the exception causes Django's response pipeline to
fail with ``TypeError: 'Exception' object is not a valid HTTP response``.

See: https://github.com/makeplane/plane/issues/9157
"""

import pytest
from unittest.mock import patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory

from plane.api.views.base import BaseAPIView as ApiBaseAPIView, BaseViewSet as ApiBaseViewSet
from plane.app.views.base import BaseAPIView as AppBaseAPIView, BaseViewSet as AppBaseViewSet
from plane.license.api.views.base import BaseAPIView as LicenseBaseAPIView
from plane.space.views.base import BaseAPIView as SpaceBaseAPIView, BaseViewSet as SpaceBaseViewSet


# Every shared base view that wraps ``super().dispatch()`` in a try/except.
VIEW_CLASSES = [
    ApiBaseAPIView,
    ApiBaseViewSet,
    AppBaseAPIView,
    AppBaseViewSet,
    LicenseBaseAPIView,
    SpaceBaseAPIView,
    SpaceBaseViewSet,
]


@pytest.mark.unit
@pytest.mark.parametrize(
    "view_class",
    VIEW_CLASSES,
    ids=lambda c: f"{c.__module__}.{c.__name__}",
)
def test_dispatch_returns_response_when_super_dispatch_raises(view_class):
    """dispatch() must return handle_exception()'s Response, not the exception."""
    request = APIRequestFactory().get("/api/test/")
    view = view_class()

    sentinel = Response(
        {"error": "Something went wrong please try again later"},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )

    with (
        patch("rest_framework.views.APIView.dispatch", side_effect=RuntimeError("boom")),
        patch.object(view_class, "handle_exception", return_value=sentinel) as mock_handle,
    ):
        result = view.dispatch(request)

    mock_handle.assert_called_once()
    assert isinstance(result, Response), (
        f"{view_class.__module__}.{view_class.__name__}.dispatch() returned "
        f"{type(result).__name__} instead of an HTTP Response"
    )
    assert result is sentinel


@pytest.mark.unit
@pytest.mark.parametrize(
    "error, code",
    [
        ("integrity", 400),
        ("validation", 400),
        ("missing", 404),
        ("key", 400),
        ("other", 500),
    ],
)
def test_god_mode_errors_say_what_failed_without_details(error, code):
    """Errors map to a plain message and status; exception text (which can hold data) never reaches the reply."""
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from django.db import IntegrityError

    raised = {
        "integrity": IntegrityError("duplicate key secret-value"),
        "validation": ValidationError("secret-value"),
        "missing": ObjectDoesNotExist("secret-value"),
        "key": KeyError("secret-value"),
        "other": RuntimeError("secret-value"),
    }[error]
    view = LicenseBaseAPIView()
    view.request = APIRequestFactory().get("/api/instances/")
    with patch("rest_framework.views.APIView.handle_exception", side_effect=raised):
        response = view.handle_exception(raised)
    assert response.status_code == code
    assert "secret-value" not in str(response.data)


@pytest.mark.unit
def test_god_mode_fields_and_expand_parameters():
    view = LicenseBaseAPIView()
    view.request = APIRequestFactory().get("/api/instances/", {"fields": "id,name", "expand": "owner"})
    assert view.fields == ["id", "name"] and view.expand == ["owner"]
    view.request = APIRequestFactory().get("/api/instances/")
    assert view.fields is None and view.expand is None


@pytest.mark.unit
@pytest.mark.parametrize("view_class", [ApiBaseAPIView, ApiBaseViewSet], ids=["api-view", "api-viewset"])
@pytest.mark.parametrize(
    "error, code", [("integrity", 400), ("validation", 400), ("missing", 404), ("key", 400), ("other", 500)]
)
def test_public_api_errors_say_what_failed_without_details(view_class, error, code):
    """The public API's errors carry a plain message and status, never the exception's text."""
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from django.db import IntegrityError

    raised = {
        "integrity": IntegrityError("duplicate key secret-value"),
        "validation": ValidationError("secret-value"),
        "missing": ObjectDoesNotExist("secret-value"),
        "key": KeyError("secret-value"),
        "other": RuntimeError("secret-value"),
    }[error]
    view = view_class()
    view.request = APIRequestFactory().get("/api/v1/x/")
    with patch("rest_framework.views.APIView.handle_exception", side_effect=raised):
        response = view.handle_exception(raised)
    assert response.status_code == code
    assert "secret-value" not in str(response.data)


@pytest.mark.unit
@pytest.mark.parametrize("view_class", [ApiBaseAPIView, ApiBaseViewSet], ids=["api-view", "api-viewset"])
def test_public_api_fields_and_expand_parameters(view_class):
    view = view_class()
    view.request = APIRequestFactory().get("/api/v1/x/", {"fields": "id,name", "expand": "owner"})
    view.kwargs = {"slug": "acme"}
    assert view.fields == ["id", "name"] and view.expand == ["owner"] and view.workspace_slug == "acme"
    view.request = APIRequestFactory().get("/api/v1/x/")
    assert view.fields is None and view.expand is None


@pytest.mark.unit
def test_api_log_bodies_never_store_binary_or_undecodable_content():
    from plane.middleware.logger import APITokenLogMiddleware

    middleware = APITokenLogMiddleware(get_response=lambda request: None)
    assert middleware._safe_decode_body(None) is None
    assert middleware._safe_decode_body(b"") is None
    for signature in (b"\x89PNG....", b"\xff\xd8\xff....", b"%PDF-1.7"):
        assert middleware._safe_decode_body(signature) == "[Binary Content]"
    assert middleware._safe_decode_body(b"\xc3\x28") == "[Could not decode content]"
    assert middleware._safe_decode_body(b'{"ok": true}') == '{"ok": true}'


@pytest.mark.unit
@pytest.mark.parametrize(
    "view_class",
    [AppBaseAPIView, AppBaseViewSet, SpaceBaseAPIView, SpaceBaseViewSet],
    ids=lambda c: f"{c.__module__}.{c.__name__}",
)
@pytest.mark.parametrize(
    "error, code", [("integrity", 400), ("validation", 400), ("missing", 404), ("key", 400), ("other", 500)]
)
def test_app_and_public_page_errors_say_what_failed_without_details(view_class, error, code):
    """The app's and public pages' errors carry a plain message and status, never the exception's text."""
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from django.db import IntegrityError

    raised = {
        "integrity": IntegrityError("duplicate key secret-value"),
        "validation": ValidationError("secret-value"),
        "missing": ObjectDoesNotExist("secret-value"),
        "key": KeyError("secret-value"),
        "other": RuntimeError("secret-value"),
    }[error]
    view = view_class()
    view.request = APIRequestFactory().get("/api/x/")
    with patch("rest_framework.views.APIView.handle_exception", side_effect=raised):
        response = view.handle_exception(raised)
    assert response.status_code == code
    assert "secret-value" not in str(response.data)


@pytest.mark.unit
@pytest.mark.parametrize(
    "view_class",
    [AppBaseAPIView, AppBaseViewSet, SpaceBaseAPIView, SpaceBaseViewSet, ApiBaseAPIView, ApiBaseViewSet],
    ids=lambda c: f"{c.__module__}.{c.__name__}",
)
def test_debug_query_counts_and_the_project_of_a_url(view_class, settings):
    from django.urls import ResolverMatch

    settings.DEBUG = True
    request = APIRequestFactory().get("/api/x/")
    view = view_class()
    ok = Response({"ok": True})
    with patch("rest_framework.views.APIView.dispatch", return_value=ok):
        assert view.dispatch(request) is ok
    view.request = request
    view.kwargs = {"pk": "p-1"}
    # the viewsets (and the public API's views) take the project from the URL's pk on project routes
    looks_up_pk = view_class in (AppBaseViewSet, SpaceBaseViewSet, ApiBaseAPIView, ApiBaseViewSet)
    with patch(
        f"{view_class.__module__}.resolve", return_value=ResolverMatch(lambda r: None, (), {}, url_name="project")
    ):
        assert view.project_id == ("p-1" if looks_up_pk else None)
    view.kwargs = {"project_id": "p-2"}
    assert view.project_id == "p-2"


@pytest.mark.unit
@pytest.mark.parametrize("view_class", [AppBaseViewSet, SpaceBaseViewSet, ApiBaseViewSet], ids=["app", "space", "api"])
def test_a_viewset_without_a_model_says_so(view_class):
    from rest_framework.exceptions import APIException

    view = view_class()
    view.model = None
    with pytest.raises(APIException):
        view.get_queryset()
