
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from .models import User, MenuItem, Table, OrderItem, Order, WarehouseItem, WarehouseEntry, UserSalaries
from .realtime import pos_broadcast
from django.db import transaction
from decimal import Decimal, ROUND_HALF_UP
from django.db.models import F, Sum, Value, DecimalField
from django.db.models.functions import Coalesce
from rest_framework.exceptions import ValidationError


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'role_display', 'phone', 'is_active',
                  'created_at']
        read_only_fields = ['id', 'created_at']


class UserSalarySerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSalaries
        fields = ["id", "user", "date", "daily_income", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class UserIncomeSerializer(serializers.ModelSerializer):
    salaries = UserSalarySerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "role", "phone", "created_at", "updated_at", "salaries"]


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def get_token(self, user):
        token = super().get_token(user)
        # Custom claims qo'shing
        token['username'] = user.username
        token['role'] = user.role
        token['full_name'] = user.get_full_name()
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        data['user'] = {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role,
            'full_name': user.get_full_name(),
            'phone': user.phone
        }
        return data


class TableSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Table
        fields = [
            'id', 'number', 'seats', 'status', 'status_display', 'description', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class MenuItemsSerializer(serializers.ModelSerializer):
    unit_type_display = serializers.CharField(source='get_unit_type_display', read_only=True)
    product_type_display = serializers.CharField(source='get_product_type_display', read_only=True)

    class Meta:
        model = MenuItem
        fields = (
            'id', 'name', 'description', 'price',
            'unit_type', 'unit_type_display',
            'product_type', 'product_type_display',
            'image', 'preparation_time',
            'is_available'
        )
        read_only_fields = ['id']


class ChefOrderItemSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.SerializerMethodField()
    menu_item_preparation_time = serializers.SerializerMethodField()
    menu_item_unit_type = serializers.SerializerMethodField()

    def get_menu_item_name(self, obj):
        return obj.menu_item.name if obj.menu_item else None

    def get_menu_item_preparation_time(self, obj):
        return obj.menu_item.preparation_time if obj.menu_item else None

    def get_menu_item_unit_type(self, obj):
        return obj.menu_item.get_unit_type_display() if obj.menu_item else None

    class Meta:
        model = OrderItem
        fields = ('id', 'order', 'menu_item', 'menu_item_name', 'menu_item_unit_type', 'menu_item_preparation_time', 'unit_price', 'unit_name', 'quantity')
        read_only_fields = ['id', ]


class ChefOrderSerializer(serializers.ModelSerializer):
    """Buyurtmalar serializer"""
    items = ChefOrderItemSerializer(many=True, read_only=True)
    table_number = serializers.IntegerField(source="table.number", read_only=True)
    order_type_display = serializers.CharField(source='get_order_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = ('id', 'table', 'items', 'table_number', 'status', "status_display", "total_amount", "notes",
                  'order_type', "order_type_display", 'created_at', "completed_at")
        read_only_fields = ['id',]


class OrderItemSerializer(serializers.ModelSerializer):
    """OrderItem serializer"""
    menu_item_name = serializers.SerializerMethodField()
    menu_item_unit_type = serializers.SerializerMethodField()

    def get_menu_item_name(self, obj):
        return obj.menu_item.name if obj.menu_item else None

    def get_menu_item_unit_type(self, obj):
        return obj.menu_item.get_unit_type_display() if obj.menu_item else None

    class Meta:
        model = OrderItem
        fields = ('id', 'order', 'menu_item', 'menu_item_name', "menu_item_unit_type", 'unit_price', 'unit_name', 'quantity')
        read_only_fields = ['id', ]


class OrderSerializer(serializers.ModelSerializer):
    """Buyurtmalar serializer"""
    items = OrderItemSerializer(many=True, read_only=True)
    table_number = serializers.IntegerField(source="table.number", read_only=True)
    order_type_display = serializers.CharField(source='get_order_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = ('id', 'table', 'items', 'table_number', 'service_fee', 'status', "status_display", "total_amount", "notes",
                  'order_type', "order_type_display", 'created_at', "completed_at")
        read_only_fields = ['id',]


class OrderItemCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ['id', "menu_item", "unit_price", "quantity", "unit_name", "special_notes"]


SERVICE_RATE = Decimal("0.10")
ZERO = Decimal("0")


def q2(x: Decimal) -> Decimal:
    return (x or ZERO).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calc_totals(subtotal: Decimal, order_type: str):
    subtotal = q2(subtotal)
    if order_type == "place":
        service_fee = q2(subtotal * SERVICE_RATE)
    else:
        service_fee = ZERO
    total_amount = q2(subtotal + service_fee)
    return service_fee, total_amount


class OrderCreateSerializer(serializers.ModelSerializer):
    items = OrderItemCreateSerializer(many=True)

    class Meta:
        model = Order
        fields = ["id", "table", "order_type", "notes", "status", "service_fee", "items", "total_amount"]
        read_only_fields = ["id", "total_amount", "service_fee"]

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        request = self.context.get("request")
        table = validated_data.get("table")

        if table is not None:
            table = Table.objects.select_for_update().get(pk=table.pk)
            if table.status == "occupied":
                raise ValidationError({
                    "table": "Ushbu stol allaqachon band qilingan"
                })
            table.status = "occupied"
            table.save(update_fields=["status", "updated_at"])
            validated_data["table"] = table

        order = Order.objects.create(
            created_by=request.user if request else None,
            **validated_data
        )

        subtotal = ZERO
        bulk = []
        for item in items_data:
            qty = Decimal(str(item.get("quantity", 1) or 0))
            price = Decimal(str(item.get("unit_price", 0) or 0))
            menu_item = item.get("menu_item")

            subtotal += (qty * price)

            bulk.append(OrderItem(
                order=order,
                unit_name=menu_item.name if menu_item else "",
                **item
            ))

        if bulk:
            OrderItem.objects.bulk_create(bulk)

        service_fee, total_amount = calc_totals(subtotal, order.order_type)

        order.service_fee = service_fee
        order.total_amount = total_amount
        order.save(update_fields=["service_fee", "total_amount"])

        pos_broadcast("order_created", {
            "order_id": order.id,
            "status": order.status,
            "table_id": order.table_id,
            "service_fee": str(order.service_fee),
            "total_amount": str(order.total_amount),
        })
        if order.table_id:
            pos_broadcast("table_updated", {
                "table_id": order.table_id,
                "status": "occupied",
            })

        return order

    @transaction.atomic
    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        if instance.status == "ready":
            raise ValidationError({
                "items": "Buyurtma tayyor — endi mahsulotlarni o'zgartirib bo'lmaydi."
            })

        if instance.status in ["cancelled", "completed"]:
            who = instance.updated_by.username if instance.updated_by else "boshqa xodim"
            raise ValidationError({
                "items": f"Buyurtma {who} tomonidan yakunlangan — kechikdingiz."
            })
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if items_data is None:
            DEC = DecimalField(max_digits=18, decimal_places=2)

            subtotal = instance.items.aggregate(
                total=Coalesce(
                    Sum(F("unit_price") * F("quantity"), output_field=DEC),
                    Value(Decimal("0.00"), output_field=DEC),
                    output_field=DEC,
                )
            )["total"]

            service_fee, total_amount = calc_totals(subtotal, instance.order_type)
            instance.service_fee = service_fee
            instance.total_amount = total_amount
            instance.save(update_fields=["service_fee", "total_amount"])

            pos_broadcast("order_updated", {
                "order_id": instance.id,
                "status": instance.status,
                "table_id": instance.table_id,
                "service_fee": str(instance.service_fee),
                "total_amount": str(instance.total_amount),
            })
            return instance

        instance.items.all().delete()

        bulk = []
        for item in items_data:
            menu_item = item.get("menu_item")
            bulk.append(OrderItem(
                order=instance,
                unit_name=menu_item.name if menu_item else "",
                menu_item=menu_item,
                unit_price=item.get("unit_price"),
                quantity=item.get("quantity"),
                special_notes=item.get("special_notes", ""),
            ))

        if bulk:
            OrderItem.objects.bulk_create(bulk)

        subtotal = instance.items.aggregate(
            total=Sum(F("unit_price") * F("quantity"), output_field=DecimalField(max_digits=18, decimal_places=2))
        )["total"] or ZERO

        service_fee, total_amount = calc_totals(subtotal, instance.order_type)

        instance.service_fee = service_fee
        instance.total_amount = total_amount
        instance.save(update_fields=["service_fee", "total_amount"])

        pos_broadcast("order_updated", {
            "order_id": instance.id,
            "status": instance.status,
            "table_id": instance.table_id,
            "service_fee": str(instance.service_fee),
            "total_amount": str(instance.total_amount),
        })

        return instance


class WarehouseItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = WarehouseItem
        fields = ["name", "weight", "count", "price", 'created_at', 'updated_at']


class WarehouseEntrySerializer(serializers.ModelSerializer):
    items = WarehouseItemSerializer(many=True)

    class Meta:
        model = WarehouseEntry
        fields = ["id", "supplier", "items", "total_amount", 'created_at']
        read_only_fields = ["id", "total_amount"]

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items", [])

        entry = WarehouseEntry.objects.create(**validated_data)

        total = Decimal("0")
        bulk = []

        for item in items_data:
            count = Decimal(str(item.get("count", 0)))
            price = Decimal(str(item.get("price", 0)))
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
                count = Decimal(str(item.get("count", 0)))
                price = Decimal(str(item.get("price", 0)))
                total += price
                bulk.append(WarehouseItem(entry=instance, **item))

            if bulk:
                WarehouseItem.objects.bulk_create(bulk)
        else:
            for it in instance.items.all().only("count", "price"):
                total += Decimal(str(it.price))

        instance.total_amount = total
        instance.save()
        return instance
