from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.viewsets import ModelViewSet
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q, Sum, Count, Avg, IntegerField, DecimalField, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse
import pandas as pd
from django.shortcuts import get_object_or_404
from .models import User, Table, MenuItem, Order, OrderItem, WarehouseEntry, UserSalaries
from .admin_serializer import (
    AdminUserSerializer,
    AdminTableSerializer,
    AdminMenuItemsSerializer,
    AdminOrderReportSerializer,
    AdminWarehouseEntrySerializer,
    AdminWarehouseEntryReportSerializer,
    UserIncomeSerializer,
    UserSalarySerializer)
from rest_framework import status
from django.db import transaction
from django.utils import timezone
from datetime import date


def current_month_range():
    today = timezone.localdate()
    start = today.replace(day=1)
    if start.month == 12:
        next_month = date(start.year + 1, 1, 1)
    else:
        next_month = date(start.year, start.month + 1, 1)
    end = next_month  # exclusive (lt)
    return start, end


class AdminReportPagination(PageNumberPagination):
    page_size = 30
    page_size_query_param = "page_size"
    max_page_size = 200


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.role == "super_admin"


class AdminUserViewSet(ModelViewSet):
    queryset = User.objects.all().order_by("-id")
    serializer_class = AdminUserSerializer
    permission_classes = [IsSuperAdmin, ]
    pagination_class = AdminReportPagination


class AdminUserListAPIView(ListAPIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]
    serializer_class = UserIncomeSerializer
    pagination_class = AdminReportPagination

    def get_queryset(self):
        qs = User.objects.all().order_by("id")
        q = self.request.query_params.get("q")
        role = self.request.query_params.get("role")

        if role:
            qs = qs.filter(role=role)
        if q:
            qs = qs.filter(username__icontains=q)
        return qs


class AdminUserSalaryListAPIView(ListAPIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]
    serializer_class = UserSalarySerializer
    pagination_class = AdminReportPagination

    def get_queryset(self):
        user_id = self.kwargs["user_id"]
        user = get_object_or_404(User, id=user_id)

        qs = user.salaries.all().order_by("-date")

        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")

        if start or end:
            if start and end:
                qs = qs.filter(date__range=[start, end])
            elif start:
                qs = qs.filter(date__gte=start)
            else:
                qs = qs.filter(date__lte=end)
        else:
            m_start, m_end = current_month_range()
            qs = qs.filter(date__gte=m_start, date__lt=m_end)

        return qs


class AdminUserSalaryUpsertAPIView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @transaction.atomic
    def post(self, request, user_id):
        user = get_object_or_404(User, id=user_id)

        date_ = request.data.get("date")  # YYYY-MM-DD
        income = request.data.get("daily_income")

        if not date_ or income is None:
            return Response({"detail": "date va daily_income majburiy"}, status=400)

        obj, created = UserSalaries.objects.update_or_create(
            user=user,
            date=date_,
            defaults={"daily_income": income},
        )

        return Response(
            {
                "created": created,
                "data": UserSalarySerializer(obj).data
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class AdminTableViewSet(ModelViewSet):
    queryset = Table.objects.all()
    serializer_class = AdminTableSerializer
    permission_classes = [IsSuperAdmin]


class AdminMenuItemViewSet(ModelViewSet):
    queryset = MenuItem.objects.all()
    serializer_class = AdminMenuItemsSerializer
    permission_classes = [IsSuperAdmin]


from decimal import Decimal
from django.db.models import Count, Sum, Avg, DecimalField, IntegerField, Value
from django.db.models.functions import Coalesce
from django.db.models import Q


class AdminOrderReportAPIView(ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = AdminOrderReportSerializer
    pagination_class = AdminReportPagination

    def get_queryset(self):
        qs = (
            Order.objects
            .select_related("table", "created_by")
            .prefetch_related("items", "items__menu_item")
            .order_by("-created_at", "-id")
        )

        start = self.request.GET.get("start")
        end   = self.request.GET.get("end")
        status_     = self.request.GET.get("status")
        order_type  = self.request.GET.get("order_type")
        table_id    = self.request.GET.get("table")
        created_by  = self.request.GET.get("created_by")
        q           = self.request.GET.get("q")

        if start or end:
            if start and end:
                qs = qs.filter(created_at__date__range=[start, end])
            elif start:
                qs = qs.filter(created_at__date__gte=start)
            else:
                qs = qs.filter(created_at__date__lte=end)
        else:
            m_start, m_end = current_month_range()
            qs = qs.filter(created_at__date__gte=m_start, created_at__date__lt=m_end)

        if status_:
            qs = qs.filter(status=status_)
        if order_type:
            qs = qs.filter(order_type=order_type)
        if table_id:
            qs = qs.filter(table_id=table_id)
        if created_by:
            qs = qs.filter(created_by_id=created_by)
        if q:
            qs = qs.filter(
                Q(id__icontains=q) |
                Q(notes__icontains=q) |
                Q(table__number__icontains=q) |
                Q(created_by__username__icontains=q)
            )

        return qs

    def list(self, request, *args, **kwargs):
        DEC     = DecimalField(max_digits=18, decimal_places=2)
        DEC_QTY = DecimalField(max_digits=18, decimal_places=2)

        queryset = self.get_queryset()


        completed_qs = queryset.filter(status="completed")

        agg = completed_qs.aggregate(
            orders_count=Count("id"),
            total_sum=Coalesce(
                Sum("total_amount"),
                Value(Decimal("0.00"), output_field=DEC),
                output_field=DEC,
            ),
            avg_check=Coalesce(
                Avg("total_amount"),
                Value(Decimal("0.00"), output_field=DEC),
                output_field=DEC,
            ),
        )

        completed_ids = completed_qs.values_list("id", flat=True)
        agg_items = OrderItem.objects.filter(order_id__in=completed_ids).aggregate(
            items_count=Coalesce(
                Sum("quantity"),
                Value(Decimal("0.00"), output_field=DEC_QTY),
                output_field=DEC_QTY,
            ),
        )
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        resp = self.get_paginated_response(serializer.data)

        resp.data["summary"] = {
            "orders_count": agg["orders_count"],
            "total_sum":    str(agg["total_sum"]),
            "avg_check":    str(agg["avg_check"]),
            "items_count":  str(agg_items["items_count"]),
        }
        return resp


class AdminWarehouseEntryViewSet(ModelViewSet):
    queryset = WarehouseEntry.objects.all()
    serializer_class = AdminWarehouseEntrySerializer
    permission_classes = [IsSuperAdmin]
    pagination_class = AdminReportPagination


class AdminWarehouseReportAPIView(ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = AdminWarehouseEntryReportSerializer
    pagination_class = AdminReportPagination

    def get_queryset(self):
        qs = (
            WarehouseEntry.objects
            .select_related("created_by")
            .prefetch_related("items")
            .order_by("-created_at", "-id")
        )

        start = self.request.GET.get("start")
        end = self.request.GET.get("end")
        supplier = self.request.GET.get("supplier")
        q = self.request.GET.get("q")

        if start and end:
            qs = qs.filter(created_at__date__range=[start, end])
        elif start:
            qs = qs.filter(created_at__date__gte=start)
        elif end:
            qs = qs.filter(created_at__date__lte=end)
        else:
            m_start, m_end = current_month_range()
            qs = qs.filter(created_at__date__gte=m_start, created_at__date__lt=m_end)

        if supplier:
            qs = qs.filter(supplier__icontains=supplier)

        if q:
            qs = qs.filter(
                Q(supplier__icontains=q) |
                Q(notes__icontains=q) |
                Q(items__name__icontains=q)
            ).distinct()

        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()

        DEC = DecimalField(max_digits=18, decimal_places=2)

        agg = queryset.aggregate(
            entries_count=Count("id"),
            total_sum=Coalesce(Sum("total_amount"), Value(0), output_field=DEC),
        )

        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        resp = self.get_paginated_response(serializer.data)

        resp.data["summary"] = {
            "entries_count": agg["entries_count"],
            "total_sum": str(agg["total_sum"]),
        }
        return resp


class AdminOrderExportExcel(APIView):
    permission_classes = [IsSuperAdmin]

    def get_queryset(self, request):
        qs = (
            Order.objects
            .select_related("table", "created_by")
            .prefetch_related("items", "items__menu_item")
            .order_by("-created_at", "-id")
        )

        start = request.GET.get("start")
        end = request.GET.get("end")
        status_ = request.GET.get("status")
        order_type = request.GET.get("order_type")
        q = request.GET.get("q")
        if start and end:
            qs = qs.filter(created_at__date__range=[start, end])
        if status_:
            qs = qs.filter(status=status_)
        if order_type:
            qs = qs.filter(order_type=order_type)
        if q:
            qs = qs.filter(
                Q(id__icontains=q) |
                Q(notes__icontains=q) |
                Q(table__number__icontains=q) |
                Q(created_by__username__icontains=q)
            )
        return qs

    def get(self, request):
        qs = self.get_queryset(request)

        # summary rows for header
        DEC = DecimalField(max_digits=18, decimal_places=2)

        agg = qs.aggregate(
            orders_count=Count("id"),
            total_sum=Coalesce(Sum("total_amount"), Value(0), output_field=DEC),
            avg_check=Coalesce(Avg("total_amount"), Value(0), output_field=DEC),
        )

        rows = []
        for o in qs:
            for it in o.items.all():
                mi = it.menu_item
                created_str = timezone.localtime(o.created_at).strftime("%Y-%m-%d %H:%M:%S") if o.created_at else ""
                rows.append({
                    "order_id": o.id,
                    "created_at": created_str,
                    "status": o.status,
                    "order_type": o.order_type,
                    "table_number": o.table.number if o.table else None,
                    "created_by": o.created_by.username if o.created_by else None,
                    "order_total_amount": float(o.total_amount),

                    "item_id": it.id,
                    "menu_item_id": mi.id if mi else None,
                    "menu_item_name": mi.name if mi else None,
                    "unit_type": mi.get_unit_type_display() if mi else None,
                    "product_type": mi.get_product_type_display() if mi else None,
                    "unit_price": float(it.unit_price),
                    "quantity": float(it.quantity),
                    "line_total": float(it.unit_price * it.quantity),
                    "special_notes": it.special_notes,
                })

        df = pd.DataFrame(rows)

        response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="orders_detailed.xlsx"'

        with pd.ExcelWriter(response, engine="openpyxl") as writer:
            summary_df = pd.DataFrame([{
                "orders_count": agg["orders_count"],
                "total_sum": float(agg["total_sum"]),
                "avg_check": float(agg["avg_check"]),
            }])
            summary_df.to_excel(writer, index=False, sheet_name="Summary")

            df.to_excel(writer, index=False, sheet_name="Orders")

        return response
