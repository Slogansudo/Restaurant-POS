from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.views import TokenObtainPairView
from django.db.models import Q, Sum, Count, Avg
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from datetime import datetime, time, timedelta
from decimal import Decimal
from rest_framework import status
from .models import User, Table, MenuItem, Order, WarehouseEntry
from .serializers import (
    CustomTokenObtainPairSerializer,
    UserSerializer,
    TableSerializer,
    MenuItemsSerializer,
    OrderSerializer,
    OrderCreateSerializer,
    WarehouseEntrySerializer,
    ChefOrderSerializer
)
from .realtime import pos_broadcast


class DashboardStatsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def _day_range(self, date_str: str | None):
        tz = timezone.get_current_timezone()

        if date_str:
            day = datetime.strptime(date_str, "%Y-%m-%d").date()
        else:
            day = timezone.localdate()

        start_dt = timezone.make_aware(datetime.combine(day, time.min), tz)
        end_dt = start_dt + timedelta(days=1)
        return day, start_dt, end_dt

    def get(self, request):
        date_str = request.query_params.get("date")
        day, start_dt, end_dt = self._day_range(date_str)

        base_qs = Order.objects.filter(created_at__gte=start_dt, created_at__lt=end_dt)
        completed_qs = base_qs.filter(status="completed")

        agg = completed_qs.aggregate(
            revenue=Sum("total_amount"),
            total_orders=Count("id"),
            avg_order_value=Avg("total_amount"),
        )

        revenue = agg["revenue"] or Decimal("0")
        total_orders = agg["total_orders"] or 0
        avg_order_value = agg["avg_order_value"] or Decimal("0")
        active_tables = Table.objects.filter(status="occupied").count()
        total_tables = Table.objects.count()

        weekday = day.weekday()
        week_start = day - timedelta(days=weekday)
        week_end = week_start + timedelta(days=7)

        tz = timezone.get_current_timezone()
        week_start_dt = timezone.make_aware(datetime.combine(week_start, time.min), tz)
        week_end_dt = timezone.make_aware(datetime.combine(week_end, time.min), tz)

        weekly_qs = (
            Order.objects.filter(
                created_at__gte=week_start_dt,
                created_at__lt=week_end_dt,
                status="completed",
            )
            .annotate(d=TruncDate("created_at"))
            .values("d")
            .annotate(revenue=Sum("total_amount"))
            .order_by("d")
        )

        weekly_map = {row["d"]: (row["revenue"] or Decimal("0")) for row in weekly_qs}

        weekly_sales = []
        for i in range(7):
            cur = week_start + timedelta(days=i)
            weekly_sales.append({
                "date": cur.isoformat(),
                "day": cur.strftime("%a"),
                "revenue": float(weekly_map.get(cur, Decimal("0"))),
            })
        from_h = int(request.query_params.get("from", 9))
        to_h = int(request.query_params.get("to", 15))

        from_dt = start_dt + timedelta(hours=from_h)
        to_dt = start_dt + timedelta(hours=to_h + 1)

        hourly_qs = (
            base_qs.filter(created_at__gte=from_dt, created_at__lt=to_dt)
            .annotate(h=TruncHour("created_at"))
            .values("h")
            .annotate(count=Count("id"))
            .order_by("h")
        )
        hourly_map = {row["h"].hour: row["count"] for row in hourly_qs}

        orders_by_hour = []
        for h in range(from_h, to_h + 1):
            label = f"{h:02d}:00"
            orders_by_hour.append({
                "hour": h,
                "label": label,
                "orders": int(hourly_map.get(h, 0)),
            })

        data = {
            "date": day.isoformat(),
            "cards": {
                "todays_revenue": float(revenue),
                "total_orders": int(total_orders),
                "active_tables": {
                    "active": int(active_tables),
                    "total": int(total_tables),
                },
                "avg_order_value": float(avg_order_value),
            },
            "charts": {
                "weekly_sales": weekly_sales,
                "orders_by_hour": orders_by_hour,
            },
        }
        return Response(data)


class CustomPagination(PageNumberPagination):
    page_size = 15
    page_size_query_param = 'page_size'
    max_page_size = 20


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


class UserProfileAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data, status=200)


class TableAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user = request.user
        table = Table.objects.all()
        serializer = TableSerializer(table, many=True)
        return Response(data=serializer.data, status=200)


class MenuItemViewSet(viewsets.ModelViewSet):
    serializer_class = MenuItemsSerializer
    permission_classes = [IsAuthenticated,]

    def get_queryset(self):
        return MenuItem.objects.filter(is_available=True).only(
            "id", "name", "description", "price", "unit_type",
            "product_type", "image", "preparation_time", "is_available"
        )

    def perform_create(self, serializer):
        instance = serializer.save()

        pos_broadcast("menu_created", {
            "id": instance.id,
            "name": instance.name,
            "price": str(instance.price),
            "is_available": instance.is_available
        })

    def perform_update(self, serializer):
        instance = serializer.save()

        pos_broadcast("menu_updated", {
            "id": instance.id,
            "name": instance.name,
            "price": str(instance.price),
            "is_available": instance.is_available
        })

    def perform_destroy(self, instance):
        id_ = instance.id
        instance.delete()

        pos_broadcast("menu_deleted", {
            "id": id_
        })


class OrderViewSet(viewsets.ModelViewSet):
    queryset = (
        Order.objects
        .exclude(status__in=["completed", "cancelled"]).select_related("table", "created_by")
        .prefetch_related("items", "items__menu_item").order_by("-id")
    )
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return OrderCreateSerializer
        return OrderSerializer


class TodayOrdersAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        today = timezone.localdate()

        start = timezone.make_aware(datetime.combine(today, time.min))
        end = timezone.make_aware(datetime.combine(today, time.max))

        orders = Order.objects.filter(
            created_at__range=(start, end)
        ).exclude(
            status__in=["pending", "ready"]
        ).select_related(
            "table", "created_by"
        ).prefetch_related(
            "items", "items__menu_item"
        ).order_by("-id")

        serializer = OrderSerializer(orders, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class CompletedOrderAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    @transaction.atomic
    def post(self, request, id):
        new_status = request.data.get("status")
        if new_status not in ["completed", "cancelled"]:
            return Response(
                {"detail": "status faqat 'completed' yoki 'cancelled' bo‘lishi kerak"},
                status=status.HTTP_400_BAD_REQUEST
            )

        order = get_object_or_404(Order.objects.select_related("table"), id=id)
        if order.status in ["cancelled", "completed"]:
            who = order.updated_by.username if order.updated_by else "boshqa xodim"
            raise ValidationError({"detail": f"Buyurtma {who} tomonidan yakunlangan — kechikdingiz."})
        completed_time = timezone.now()
        # order status update
        order.status = new_status
        order.completed_at = completed_time
        order.save(update_fields=["status", "updated_at", "completed_at"])

        # table bo‘lsa available qilish
        if order.table_id:
            Table.objects.filter(id=order.table_id).update(status="available")

        pos_broadcast("order_closed", {
            "order_id": order.id,
            "status": new_status,
            "table_id": order.table_id
        })
        if order.table_id:
            pos_broadcast("table_updated", {
                "table_id": order.table_id,
                "status": "available"
            })

        msg = "Buyurtma muvaffaqiyatli yakunlandi" if new_status == "completed" else "Buyurtma bekor qilindi"
        return Response({"status": msg}, status=status.HTTP_200_OK)


from datetime import datetime, time
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated


class WarehouseEntryViewSet(viewsets.ModelViewSet):
    serializer_class = WarehouseEntrySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CustomPagination

    def get_queryset(self):
        qs = (
            WarehouseEntry.objects
            .all()
            .prefetch_related("items")
            .order_by("-id")
        )

        from_str = self.request.query_params.get("from")
        to_str = self.request.query_params.get("to")

        start_date = parse_date(from_str) if from_str else None
        end_date = parse_date(to_str) if to_str else None

        if start_date:
            start_dt = timezone.make_aware(datetime.combine(start_date, time.min))
            qs = qs.filter(created_at__gte=start_dt)

        if end_date:
            end_dt = timezone.make_aware(datetime.combine(end_date, time.max))
            qs = qs.filter(created_at__lte=end_dt)

        name = self.request.query_params.get("name")
        if name:
            qs = qs.filter(items__name__icontains=name).distinct()

        return qs


from django.shortcuts import get_object_or_404


class ChefOrderAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = (
            Order.objects
            .exclude(status__in=["completed", "cancelled", "ready"])
            .select_related("table", "created_by")
            .prefetch_related("items", "items__menu_item")
            .order_by("-id")
        )
        serializer = ChefOrderSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        order_id = request.data.get("order_id")

        if not order_id:
            return Response({"error": "order_id required"}, status=400)

        order = get_object_or_404(Order, id=order_id)

        if order.status in ["completed", "cancelled"]:
            return Response({"error": "Bu order allaqachon yopilgan"}, status=400)

        if order.status == "ready":
            return Response({"error": "Order allaqachon tayyor"}, status=400)

        order.status = "ready"
        order.save(update_fields=["status", "updated_at"])

        pos_broadcast("order_updated", {
            "order_id": order.id,
            "status": order.status,
        })

        return Response(
            {"message": "Muvaffaqiyatli tayyor bo‘ldi"},
            status=status.HTTP_200_OK
        )
