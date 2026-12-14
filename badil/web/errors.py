from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def first_message(detail) -> str:
    if isinstance(detail, dict):
        return first_message(next(iter(detail.values()), ""))
    if isinstance(detail, list):
        return first_message(detail[0]) if detail else ""
    return str(detail)


def handler(error, context):
    if isinstance(error, ValidationError):
        return Response({"detail": first_message(error.detail) or "Vérifiez les champs saisis."}, status=422)
    response = exception_handler(error, context)
    if isinstance(error, NotAuthenticated):
        response.data = {"detail": "Connexion requise."}
    return response


def fail(status: int, message: str) -> Response:
    return Response({"detail": message}, status=status)
