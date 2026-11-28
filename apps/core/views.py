from django.conf import settings
from django.db import DatabaseError, connection
from django.http import JsonResponse


def health_check(request):
    db_connected = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            row = cursor.fetchone()
            db_connected = bool(row and row[0] == 1)
    except DatabaseError:
        db_connected = False

    status_code = 200 if db_connected else 503
    return JsonResponse(
        {
            "status": "ok" if db_connected else "degraded",
            "phase": 2,
            "database": "postgresql",
            "db_connected": db_connected,
            "timezone": settings.TIME_ZONE,
            "currency": settings.POS_CURRENCY_CODE,
        },
        status=status_code,
    )