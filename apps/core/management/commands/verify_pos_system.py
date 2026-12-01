from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

from apps.core.models import SystemSetting
from apps.products.models import Product
from apps.registers.models import CashRegister
from apps.sales.models import Sale


class Command(BaseCommand):
    help = "Runs system checks, ensures SystemSetting singleton exists, and prints operational counts."

    def handle(self, *args, **options):
        call_command("check")

        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")

        setting = SystemSetting.get_solo()
        counts = {
            "products": Product.objects.count(),
            "sales": Sale.objects.count(),
            "registers": CashRegister.objects.count(),
        }

        self.stdout.write(self.style.SUCCESS("POS system verification passed."))
        self.stdout.write(
            f"Store: {setting.store_name} | Currency: {setting.currency_code} | "
            f"Products: {counts['products']} | Sales: {counts['sales']} | Registers: {counts['registers']}"
        )