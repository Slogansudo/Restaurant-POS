from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    def create_user(self, username, email, password=None, **extra_fields):
        if not username:
            raise ValueError('Username talab qilinadi')
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'super_admin')
        return self.create_user(username, email, password, **extra_fields)


class User(AbstractUser):
    ROLE_CHOICES = [
        ('super_admin', 'Super Admin'),
        ('cashier', 'Kassir'),
        ('waiter', 'Afitsiyant'),
        ('chef', 'Oshpaz'),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='waiter', db_index=True)
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)
    objects = CustomUserManager()

    class Meta:
        db_table = 'users'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_full_name()} ({self.get_role_display()})"


class UserSalaries(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="salaries", null=True)
    date = models.DateField(default=timezone.localdate, db_index=True)
    username = models.CharField(max_length=100, null=True, blank=True)
    daily_income = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="uniq_salary_per_user_per_day")
        ]

    def __str__(self):
        return f"{self.username}"


class Table(models.Model):
    STATUS_CHOICES = [
        ('available', "Bo'sh"),
        ('occupied', 'Band')
    ]
    number = models.IntegerField(unique=True, db_index=True)
    seats = models.IntegerField(default=4)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available', db_index=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = 'tables'
        ordering = ['number']

    def __str__(self):
        return f"Stol #{self.number}"


class MenuItem(models.Model):
    UNIT_TYPE = [
        ('portion', 'Portsiya'),
        ('kg', 'Kg'),
        ('piece', 'Dona'),
    ]
    PRODUCT_TYPE = [
        ('food', 'Ovqatlar'),
        ("drink", 'Ichimliklar'),
        ("salad", 'Saladlar'),
        ("dessert", "Shirinliklar")
    ]
    name = models.CharField(max_length=200, db_index=True)
    description = models.TextField(blank=True, db_index=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_index=True)
    image = models.ImageField(upload_to='menu_items/', blank=True, null=True)
    unit_type = models.CharField(
        max_length=20,
        choices=UNIT_TYPE,
        default='portion',
        help_text="Birlik: Portsiya (portion) yoki Kilogramm (kg)",
        db_index=True
    )
    product_type = models.CharField(max_length=30, choices=PRODUCT_TYPE, default='food', db_index=True)
    is_available = models.BooleanField(default=True, db_index=True)
    preparation_time = models.IntegerField(default=15, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = 'menu_items'
        ordering = ['name', ]

    def __str__(self):
        return self.name


class Order(models.Model):
    ORDER_TYPE = [
        ("place", "shu joyda"),
        ("saboy", "Saboy")
    ]
    STATUS_CHOICES = [
        ('pending', 'Kutilmoqda'),
        ('ready', 'Tayyor'),
        ('completed', 'Yakunlangan'),
        ('cancelled', 'Bekor qilingan'),
    ]

    table = models.ForeignKey(Table, on_delete=models.SET_NULL, null=True, related_name='orders', db_index=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_orders', db_index=True)
    updated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='updated_orders'
    )
    service_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_index=True)
    notes = models.TextField(blank=True)
    order_type = models.CharField(max_length=20, choices=ORDER_TYPE, default='place', db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'orders'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["table", "created_at"]),
        ]

    def __str__(self):
        return f"Order #{self.id}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', db_index=True)
    menu_item = models.ForeignKey(MenuItem, on_delete=models.SET_NULL, null=True)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, db_index=True)
    unit_name = models.CharField(max_length=100, default="None")
    quantity = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=1,
        help_text="Kg yoki Portsiya soni (1.5, 2.3 kabi ham bo'ladi)"
    )
    special_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = 'order_items'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.unit_name}"


class WarehouseEntry(models.Model):
    supplier = models.CharField(max_length=150, blank=True, db_index=True)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, db_index=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "warehouse_entries"

    def __str__(self):
        return f"Kirim #{self.id}"


class WarehouseItem(models.Model):
    entry = models.ForeignKey(
        WarehouseEntry,
        on_delete=models.CASCADE,
        related_name="items", db_index=True)
    name = models.CharField(max_length=100, db_index=True)
    weight = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    count = models.IntegerField(default=0)
    price = models.DecimalField(max_digits=12, decimal_places=2, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = "warehouse_items"

    def __str__(self):
        return self.name
