from decimal import Decimal
from django.db.models import Q, Sum, Count, Avg, IntegerField, DecimalField, Value
from django.db.models.functions import Coalesce
from rest_framework import serializers
from django.db import transaction

from .models import (
    User, Table, MenuItem,
    Order, OrderItem,
    WarehouseEntry, WarehouseItem, UserSalaries
)
from .realtime import pos_broadcast
from django.db.models import Sum


class UserSalarySerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSalaries
        fields = ["id", "date", "daily_income", "created_at", "updated_at"]


class UserIncomeSerializer(serializers.ModelSerializer):
    salaries = UserSalarySerializer(many=True, read_only=True)
    total_income = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "role",
            "phone",
            "is_active",
            "created_at",
            "salaries",
            "total_income",
        ]

    def get_total_income(self, obj):
        DEC = DecimalField(max_digits=18, decimal_places=2)
        return obj.salaries.aggregate(
            total=Coalesce(
                Sum("daily_income"),
                Value(Decimal("0.00"), output_field=DEC),
                output_field=DEC
            )
        )["total"]


class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "phone", "password"]

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class AdminTableSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Table
        fields = ["id", "number", "seats", "status", "status_display", "description", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminMenuItemsSerializer(serializers.ModelSerializer):
    unit_type_display = serializers.CharField(source="get_unit_type_display", read_only=True)
    product_type_display = serializers.CharField(source="get_product_type_display", read_only=True)

    class Meta:
        model = MenuItem
        fields = [
            "id", "name", "description", "price",
            "unit_type", "unit_type_display",
            "product_type", "product_type_display",
            "image", "preparation_time",
            "is_available",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminOrderItemReportSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source="menu_item.name", read_only=True)
    unit_type = serializers.CharField(source="menu_item.get_unit_type_display", read_only=True)
    product_type = serializers.CharField(source="menu_item.get_product_type_display", read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "menu_item", "menu_item_name", "unit_price", "quantity", "special_notes", "unit_type", "product_type"]


class AdminOrderReportSerializer(serializers.ModelSerializer):
    table_number = serializers.IntegerField(source="table.number", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    order_type_display = serializers.CharField(source="get_order_type_display", read_only=True)
    items = AdminOrderItemReportSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "created_at", "updated_at",
            "table", "table_number", "service_fee",
            "created_by", "created_by_username",
            "status", "status_display",
            "order_type", "order_type_display",
            "total_amount", "notes",
            "completed_at",
            "items",
        ]


class AdminWarehouseItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = WarehouseItem
        fields = ["id", "name", "weight", "count", "price", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminWarehouseEntrySerializer(serializers.ModelSerializer):
    # CRUD uchun: write ham bo'lsin
    items = AdminWarehouseItemSerializer(many=True)

    class Meta:
        model = WarehouseEntry
        fields = ["id", "supplier", "notes", "items", "total_amount", "created_at"]
        read_only_fields = ["id", "total_amount", "created_at"]

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        entry = WarehouseEntry.objects.create(**validated_data)

        total = Decimal("0")
        bulk = []

        for item in items_data:
            price = Decimal(str(item.get("price") or 0))
            total += price
            bulk.append(WarehouseItem(entry=entry, **item))

        if bulk:
            WarehouseItem.objects.bulk_create(bulk)

        entry.total_amount = total
        entry.save(update_fields=["total_amount"])
        return entry

    @transaction.atomic
    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        total = Decimal("0")

        if items_data is not None:
            instance.items.all().delete()

            bulk = []
            for item in items_data:
                price = Decimal(str(item.get("price") or 0))
                total += price
                bulk.append(WarehouseItem(entry=instance, **item))

            if bulk:
                WarehouseItem.objects.bulk_create(bulk)
        else:
            for it in instance.items.all().only("price"):
                total += Decimal(str(it.price))

        instance.total_amount = total
        instance.save(update_fields=["supplier", "notes", "total_amount"])
        return instance


class AdminWarehouseItemReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = WarehouseItem
        fields = ["id", "name", "weight", "count", "price", "created_at", "updated_at"]


class AdminWarehouseEntryReportSerializer(serializers.ModelSerializer):
    items = AdminWarehouseItemReportSerializer(many=True, read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = WarehouseEntry
        fields = ["id", "supplier", "notes", "total_amount", "created_at", "created_by", "created_by_username", "items"]
