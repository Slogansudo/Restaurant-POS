from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from django.urls import reverse
from django.db.models import Q
from .models import Table, Order, OrderItem, User, MenuItem
from django.db.models import Q, Sum, Count, Avg, IntegerField, DecimalField, Value
from django.db.models.functions import Coalesce
from decimal import Decimal
from django.contrib import admin
from django.utils import timezone
from django.db.models import Sum, F, DecimalField
from django.db.models.functions import Coalesce

from .models import (
    MenuItem,
    Order,
    OrderItem,
    WarehouseEntry,
    WarehouseItem,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('username', 'get_full_name_display', 'role_badge', 'email', 'phone', 'is_active', 'created_at')
    list_filter = ('role', 'is_active', 'is_staff', 'created_at', 'updated_at')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone')
    ordering = ('-created_at',)

    fieldsets = (
        ('Asosiy ma\'lumotlar', {
            'fields': ('username', 'password', 'email')
        }),
        ('Shaxsiy ma\'lumotlar', {
            'fields': ('first_name', 'last_name', 'phone')
        }),
        ('Lavoza', {
            'fields': ('role',),
            'description': 'Super Admin, Kassir, Afitsiyant yoki Oshpaz rolini tanlang'
        }),
        ('Ruhsatlar', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions'),
            'classes': ('collapse',)
        }),
        ('Muddat', {
            'fields': ('last_login', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'password1', 'password2', 'role', 'first_name', 'last_name', 'phone')
        }),
    )

    readonly_fields = ('created_at', 'updated_at', 'last_login')

    def get_full_name_display(self, obj):
        return obj.get_full_name() or obj.username

    get_full_name_display.short_description = 'To\'liq ism'

    def role_badge(self, obj):
        colors = {
            'super_admin': '#e74c3c',
            'cashier': '#3498db',
            'waiter': '#2ecc71',
            'chef': '#f39c12',
        }
        color = colors.get(obj.role, '#95a5a6')
        role_display = obj.get_role_display()
        return format_html(
            '<span style="background-color: {}; color: white; padding: 5px 10px; border-radius: 3px; font-weight: bold;">{}</span>',
            color,
            role_display
        )

    role_badge.short_description = 'Lavoza'

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser:
            qs = qs.filter(id=request.user.id)
        return qs

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        if request.user.is_superuser:
            return True
        if obj is None:
            return False
        return obj.id == request.user.id

    actions = ['make_active', 'make_inactive', 'make_cashier', 'make_waiter', 'make_chef']

    def make_active(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, 'Faqat super admin bu amalni bajaroladi!', level='error')
            return
        count = queryset.update(is_active=True)
        self.message_user(request, f'{count} ta user faol qilindi')

    make_active.short_description = '✅ Tanlanganlarnialuvni qilish'

    def make_inactive(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, 'Faqat super admin bu amalni bajaroladi!', level='error')
            return
        count = queryset.update(is_active=False)
        self.message_user(request, f'{count} ta user nofaol qilindi')

    make_inactive.short_description = '❌ Tanlanganlarnini nofaol qilish'

    def make_cashier(self, request, queryset):
        if not request.user.is_superuser:
            return
        count = queryset.update(role='cashier')
        self.message_user(request, f'{count} ta user Kassir rolini oldi')

    make_cashier.short_description = '💰 Rol ni Kassir qilish'

    def make_waiter(self, request, queryset):
        if not request.user.is_superuser:
            return
        count = queryset.update(role='waiter')
        self.message_user(request, f'{count} ta user Afitsiyant rolini oldi')

    make_waiter.short_description = '🚶 Rol ni Afitsiyant qilish'

    def make_chef(self, request, queryset):
        if not request.user.is_superuser:
            return
        count = queryset.update(role='chef')
        self.message_user(request, f'{count} ta user Oshpaz rolini oldi')

    make_chef.short_description = '👨‍🍳 Rol ni Oshpaz qilish'


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ("number", "seats", "status", "description", "created_at")
    list_filter = ("status", "seats", "created_at")
    search_fields = ("number", "description")
    ordering = ("number",)

    readonly_fields = ("created_at", "updated_at")

    fieldsets = (
        ("Asosiy ma'lumotlar", {
            "fields": ("number", "seats", "status")
        }),
        ("Izoh", {
            "fields": ("description",)
        }),
        ("Muddat", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",)
        }),
    )


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = (
        "id", "name", "product_type", "unit_type", "price",
        "is_available", "preparation_time", "created_at", "updated_at"
    )
    list_filter = ("product_type", "unit_type", "is_available", "created_at")
    search_fields = ("name", "description")
    list_editable = ("is_available", "price", "preparation_time")
    ordering = ("name",)
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "created_at"


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    autocomplete_fields = ("menu_item",)
    fields = (
        "menu_item", "quantity", "unit_price", "special_notes",
        "line_total", "created_at", "updated_at"
    )
    readonly_fields = ("line_total", "created_at", "updated_at")

    @admin.display(description="Jami (qator)")
    def line_total(self, obj: OrderItem):
        if not obj.pk:
            return "-"
        try:
            return obj.quantity * obj.unit_price
        except Exception:
            return "-"


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id", "table", "created_by", "status", "order_type",
        "total_amount", "created_at", "updated_at", "completed_at"
    )
    list_filter = ("status", "order_type", "created_at")
    search_fields = ("id", "notes", "table__name", "created_by__username")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "completed_at", "calc_total_from_items")

    autocomplete_fields = ("table", "created_by", "updated_by")
    inlines = (OrderItemInline,)

    actions = ("mark_ready", "mark_completed", "recalc_total")

    @admin.display(description="Itemlardan hisoblangan jami")
    def calc_total_from_items(self, obj: Order):
        if not obj.pk:
            return "-"
        agg = obj.items.aggregate(
            s=Coalesce(
                Sum(F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=12, decimal_places=2)),
                0
            )
        )
        return agg["s"]

    @admin.action(description="Tanlangan buyurtmalarni 'Tayyor' qilish")
    def mark_ready(self, request, queryset):
        queryset.update(status="ready", updated_at=timezone.now())

    @admin.action(description="Tanlangan buyurtmalarni 'Yakunlangan' qilish (completed_at qo'yadi)")
    def mark_completed(self, request, queryset):
        queryset.update(status="completed", completed_at=timezone.now(), updated_at=timezone.now())

    @admin.action(description="Tanlangan buyurtmalar total_amount ni itemlardan qayta hisoblash")
    def recalc_total(self, request, queryset):
        for order in queryset:
            total = order.items.aggregate(
                s=Coalesce(
                    Sum(F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=12, decimal_places=2)),
                    0
                )
            )["s"]
            order.total_amount = total
            order.save(update_fields=["total_amount"])


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "menu_item", "quantity", "unit_price", "line_total", "created_at")
    list_filter = ("created_at",)
    search_fields = ("order__id", "menu_item__name", "special_notes")
    autocomplete_fields = ("order", "menu_item")
    readonly_fields = ("created_at", "updated_at", "line_total")

    @admin.display(description="Jami")
    def line_total(self, obj: OrderItem):
        try:
            return obj.quantity * obj.unit_price
        except Exception:
            return "-"


class WarehouseItemInline(admin.TabularInline):
    model = WarehouseItem
    extra = 0
    fields = ("name", "weight", "count", "price", "line_total", "created_at", "updated_at")
    readonly_fields = ("line_total", "created_at", "updated_at")

    @admin.display(description="Jami (qator)")
    def line_total(self, obj: WarehouseItem):
        if not obj.pk:
            return "-"
        try:
            base = obj.count if obj.count and obj.count > 0 else obj.weight
            return base * obj.price
        except Exception:
            return "-"


@admin.register(WarehouseEntry)
class WarehouseEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "supplier", "created_by", "total_amount", "created_at", "calc_total_from_items")
    list_filter = ("created_at",)
    search_fields = ("supplier", "notes", "id")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "calc_total_from_items")
    autocomplete_fields = ("created_by",)
    inlines = (WarehouseItemInline,)

    actions = ("recalc_total",)

    @admin.display(description="Itemlardan hisoblangan jami")
    def calc_total_from_items(self, obj: WarehouseEntry):
        if not obj.pk:
            return "-"
        total = 0
        for it in obj.items.all():
            base = it.count if it.count and it.count > 0 else it.weight
            total += (base or 0) * (it.price or 0)
        return total

    @admin.action(description="Tanlangan kirimlar total_amount ni itemlardan qayta hisoblash")
    def recalc_total(self, request, queryset):
        for entry in queryset:
            total = 0
            for it in entry.items.all():
                base = it.count if it.count and it.count > 0 else it.weight
                total += (base or 0) * (it.price or 0)
            entry.total_amount = total
            entry.save(update_fields=["total_amount"])


@admin.register(WarehouseItem)
class WarehouseItemAdmin(admin.ModelAdmin):
    list_display = ("id", "entry", "name", "weight", "count", "price", "line_total", "created_at")
    list_filter = ("created_at",)
    search_fields = ("name", "entry__id")
    autocomplete_fields = ("entry",)
    readonly_fields = ("created_at", "updated_at", "line_total")

    @admin.display(description="Jami")
    def line_total(self, obj: WarehouseItem):
        try:
            base = obj.count if obj.count and obj.count > 0 else obj.weight
            return base * obj.price
        except Exception:
            return "-"


