from django.conf import settings
from django.http import JsonResponse


def health_check(request):
    return JsonResponse(
        {
            "status": "ok",
            "phase": 1,
            "timezone": settings.TIME_ZONE,
            "currency": settings.POS_CURRENCY_CODE,
        }
    )