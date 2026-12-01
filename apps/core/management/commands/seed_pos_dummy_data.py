from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.core.management.base import BaseCommand

from apps.accounts.models import RoleChoices
from apps.core.models import SystemSetting
from apps.customers.models import Customer
from apps.expenses.models import Expense, ExpenseCategory, ExpensePaymentMethod
from apps.inventory.models import MovementType
from apps.inventory.services import record_stock_movement
from apps.products.models import Brand, Category, Product
from apps.registers.models import CashRegister, CashRegisterSession, RegisterSessionStatus
from apps.registers.services import close_register_session, open_register_session
from apps.sales.models import Sale
from apps.sales.services import process_pos_checkout

User = get_user_model()


def _ensure_user(username, password, role, is_staff=False, email=""):
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            "email": email or f"{username}@pos.local",
            "is_staff": is_staff,
            "is_superuser": role == RoleChoices.ADMIN,
        },
    )
    if created:
        user.set_password(password)
        user.save()
    profile = user.profile
    if profile.role != role:
        profile.role = role
        profile.save()
    return user


class Command(BaseCommand):
    help = "Seeds realistic dummy data across all POS modules idempotently."

    def handle(self, *args, **options):
        with transaction.atomic():
            setting = SystemSetting.get_solo()
            if not setting.store_name or setting.store_name == "POS System":
                setting.store_name = "Al Noor Retail & Cafe POS"
            if not setting.currency_code:
                setting.currency_code = "AED"
            if not setting.store_address:
                setting.store_address = "Hamdan Bin Mohammed St, Abu Dhabi, UAE"
            if not setting.store_phone:
                setting.store_phone = "+971 2 555 0194"
            if not setting.tax_registration_number:
                setting.tax_registration_number = "100492817300003"
            setting.save()

            # 1. Users & Roles (default password for demo accounts: DemoPass123!)
            admin_user = _ensure_user("admin_demo", "DemoPass123!", RoleChoices.ADMIN, is_staff=True)
            manager_user = _ensure_user("manager_demo", "DemoPass123!", RoleChoices.MANAGER, is_staff=True)
            cashier_one = _ensure_user("cashier_one", "DemoPass123!", RoleChoices.CASHIER, is_staff=False)
            cashier_two = _ensure_user("cashier_two", "DemoPass123!", RoleChoices.CASHIER, is_staff=False)

            # 2. Categories & Brands
            cat_specs = [
                ("Beverages", "Hot and cold drinks, water, juices"),
                ("Bakery & Snacks", "Pastries, sandwiches, packaged snacks"),
                ("Pantry & Grocery", "Everyday essentials, spices, dry goods"),
                ("Home & Accessories", "Reusable bottles, mugs, accessories"),
            ]
            categories = {}
            for name, desc in cat_specs:
                obj, _ = Category.objects.get_or_create(name=name, defaults={"description": desc})
                categories[name] = obj

            brand_specs = [
                ("Al Rawabi", "Dairy and juice brand"),
                ("Lavazza", "Coffee and espresso"),
                ("Oasis", "Drinking water"),
                ("Lipton", "Tea and infusions"),
                ("House Brand", "Store private label"),
            ]
            brands = {}
            for name, desc in brand_specs:
                obj, _ = Brand.objects.get_or_create(name=name, defaults={"description": desc})
                brands[name] = obj

            # 3. Products
            product_specs = [
                ("Arabica Espresso 250g", "COF-250", "6291000001012", "Beverages", "Lavazza", "24.00", "42.00", 35, 8),
                ("Karak Tea Sachets (30pk)", "TEA-030", "6291000001029", "Beverages", "Lipton", "12.00", "22.00", 50, 10),
                ("Oasis Water 500ml (24pk)", "WTR-500", "6291000001036", "Beverages", "Oasis", "9.50", "16.00", 6, 12),
                ("Fresh Mango Juice 1L", "JUI-101", "6291000001043", "Beverages", "Al Rawabi", "5.00", "9.50", 28, 6),
                ("Butter Croissant Box (6pk)", "BAK-006", "6291000001050", "Bakery & Snacks", "House Brand", "11.00", "21.00", 18, 5),
                ("Roasted Almonds 500g", "SNK-501", "6291000001067", "Bakery & Snacks", "House Brand", "19.00", "34.00", 4, 6),
                ("Basmati Rice 5kg", "GRC-500", "6291000001074", "Pantry & Grocery", "House Brand", "22.00", "36.00", 24, 5),
                ("Stainless Thermal Tumbler", "ACC-009", "6291000001081", "Home & Accessories", "House Brand", "18.00", "39.00", 14, 4),
            ]
            products = {}
            for name, sku, barcode, cat_name, brand_name, cost, price, stock, min_stock in product_specs:
                prod, created = Product.objects.get_or_create(
                    sku=sku,
                    defaults={
                        "name": name,
                        "barcode": barcode,
                        "category": categories[cat_name],
                        "brand": brands[brand_name],
                        "cost_price": Decimal(cost),
                        "selling_price": Decimal(price),
                        "tax_rate": Decimal("5.00"),
                        "current_stock": stock,
                        "minimum_stock": min_stock,
                        "is_active": True,
                    },
                )
                if created and stock > 0:
                    record_stock_movement(
                        product=prod,
                        movement_type=MovementType.OPENING_STOCK,
                        quantity_input=stock,
                        user=admin_user,
                        reference="SEED-OPENING",
                        notes="Initial seeded stock",
                    )
                products[sku] = prod

            # 4. Customers
            customer_specs = [
                ("Omar Al Hashimi", "+971501112233", "omar.hashimi@example.ae"),
                ("Fatima Al Zaabi", "+971502223344", "fatima.zaabi@example.ae"),
                ("Tariq Mansoor", "+971503334455", "tariq.mansoor@example.ae"),
                ("Nadia Haddad", "+971504445566", "nadia.haddad@example.ae"),
            ]
            customers = []
            for full_name, phone, email in customer_specs:
                cust, _ = Customer.objects.get_or_create(
                    phone=phone,
                    defaults={"full_name": full_name, "email": email},
                )
                customers.append(cust)

            # 5. Cash Registers & Shifts
            reg1, _ = CashRegister.objects.get_or_create(
                code="REG-01",
                defaults={"name": "Front Counter 1", "location": "Main Floor", "is_active": True},
            )
            reg2, _ = CashRegister.objects.get_or_create(
                code="REG-02",
                defaults={"name": "Express Counter 2", "location": "Entrance", "is_active": True},
            )

            # Seed a closed shift for cashier_two if none exists
            if not CashRegisterSession.objects.filter(cashier=cashier_two).exists():
                s_closed = open_register_session(
                    register=reg2,
                    cashier=cashier_two,
                    opening_balance_raw="250.00",
                    notes="Morning float",
                )
                close_register_session(
                    session=s_closed,
                    closing_balance_raw="250.00",
                    notes="Drawer balanced",
                )

            # Ensure cashier_one has an open shift on REG-01
            if not CashRegisterSession.objects.filter(
                cashier=cashier_one, status=RegisterSessionStatus.OPEN
            ).exists():
                open_register_session(
                    register=reg1,
                    cashier=cashier_one,
                    opening_balance_raw="300.00",
                    notes="Active shift float",
                )

            # 6. Sales (idempotent via deterministic checkout_token)
            sale_seeds = [
                (
                    "seed-pos-sale-001",
                    cashier_one,
                    customers[0].pk,
                    "5.00",
                    [
                        {"product_id": products["COF-250"].pk, "quantity": 1, "item_discount": "0.00"},
                        {"product_id": products["BAK-006"].pk, "quantity": 1, "item_discount": "0.00"},
                    ],
                    [{"method": "cash", "amount": "70.00"}],
                    -2,
                ),
                (
                    "seed-pos-sale-002",
                    cashier_one,
                    customers[1].pk,
                    "0.00",
                    [
                        {"product_id": products["TEA-030"].pk, "quantity": 2, "item_discount": "0.00"},
                        {"product_id": products["ACC-009"].pk, "quantity": 1, "item_discount": "0.00"},
                    ],
                    [
                        {"method": "cash", "amount": "50.00"},
                        {"method": "card", "amount": "40.00"},
                    ],
                    -1,
                ),
                (
                    "seed-pos-sale-003",
                    cashier_two,
                    None,
                    "0.00",
                    [
                        {"product_id": products["JUI-101"].pk, "quantity": 3, "item_discount": "0.00"},
                        {"product_id": products["GRC-500"].pk, "quantity": 1, "item_discount": "0.00"},
                    ],
                    [{"method": "card", "amount": "70.00"}],
                    0,
                ),
            ]

            for token, cashier, cust_id, order_disc, items_payload, payments_payload, day_offset in sale_seeds:
                sale, created = process_pos_checkout(
                    items_payload=items_payload,
                    payments_payload=payments_payload,
                    order_discount_raw=order_disc,
                    customer_id=cust_id,
                    cashier=cashier,
                    checkout_token=token,
                    notes="Seeded POS transaction",
                )
                if created and day_offset != 0:
                    target_dt = timezone.now() + timedelta(days=day_offset)
                    Sale.objects.filter(pk=sale.pk).update(created_at=target_dt, updated_at=target_dt)

            # 7. Expense Categories & Expenses
            exp_cat_specs = [
                ("Utilities & Internet", "Electricity, water, fiber"),
                ("Packaging & Supplies", "Bags, cups, receipt rolls"),
                ("Maintenance & Cleaning", "Store upkeep and repairs"),
            ]
            exp_cats = {}
            for name, desc in exp_cat_specs:
                c, _ = ExpenseCategory.objects.get_or_create(name=name, defaults={"description": desc})
                exp_cats[name] = c

            today = timezone.localdate()
            expense_seeds = [
                (
                    "Thermal Receipt Rolls & Bags",
                    "Packaging & Supplies",
                    "85.00",
                    today - timedelta(days=2),
                    ExpensePaymentMethod.CASH,
                    "EXP-1001",
                ),
                (
                    "Store Fiber & Telecom Bill",
                    "Utilities & Internet",
                    "240.00",
                    today - timedelta(days=1),
                    ExpensePaymentMethod.BANK_TRANSFER,
                    "EXP-1002",
                ),
                (
                    "Espresso Grinder Cleaning & Descale",
                    "Maintenance & Cleaning",
                    "65.00",
                    today,
                    ExpensePaymentMethod.CARD,
                    "EXP-1003",
                ),
            ]
            for title, cat_name, amt, exp_date, pay_method, ref in expense_seeds:
                Expense.objects.get_or_create(
                    reference=ref,
                    defaults={
                        "title": title,
                        "category": exp_cats[cat_name],
                        "amount": Decimal(amt),
                        "expense_date": exp_date,
                        "payment_method": pay_method,
                        "recorded_by": manager_user,
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                "Dummy data seeded successfully (Users password: DemoPass123! -> admin_demo, manager_demo, cashier_one, cashier_two)."
            )
        )