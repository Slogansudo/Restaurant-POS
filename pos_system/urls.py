from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (CustomTokenObtainPairView, TableAPIView, UserProfileAPIView, MenuItemViewSet,
                    OrderViewSet, WarehouseEntryViewSet, CompletedOrderAPIView,
                    DashboardStatsAPIView, TodayOrdersAPIView, ChefOrderAPIView)
from .admin_view import (AdminUserViewSet, AdminUserListAPIView, AdminUserSalaryListAPIView, AdminUserSalaryUpsertAPIView,
                         AdminTableViewSet, AdminMenuItemViewSet, AdminOrderReportAPIView, AdminWarehouseEntryViewSet, AdminWarehouseReportAPIView,
                         AdminOrderExportExcel)


router = DefaultRouter()
router.register(r'order', OrderViewSet, basename='order'),
router.register(r'warehouse', WarehouseEntryViewSet, basename='warehouse')
router.register(r'menu', MenuItemViewSet, basename='menu_items')
#################################################################################
router.register(r'admin_users', AdminUserViewSet, basename='admin_users')
router.register(r'admin_table', AdminTableViewSet, basename='admin_table')
router.register(r'admin_menu', AdminMenuItemViewSet, basename='admin_menu')
router.register(r'admin_warehouse_entry', AdminWarehouseEntryViewSet, basename='admin_warehouse_entry')


urlpatterns = [
    path('', include(router.urls)),
    path('login/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('user/profile/', UserProfileAPIView.as_view(), name='user_profile'),
    path('table/', TableAPIView.as_view(), name='table'),
    path('today/orders/', TodayOrdersAPIView.as_view(), name='today_orders'),
    path("api/v1/dashboard/stats/", DashboardStatsAPIView.as_view(), name="dashboard-stats"),
    path('completed/<int:id>/', CompletedOrderAPIView.as_view(), name='completed_order'),
    #####################################################################################
    path('chef/orders/', ChefOrderAPIView.as_view(), name='chef_orders'),
    ######################################################################################
    ######################ADMIN PANEL####################################################
    path('pos/admin/userlist/', AdminUserListAPIView.as_view(), name='admin_user_list'),
    path('pos/admin/users/<int:user_id>/salaries/', AdminUserSalaryListAPIView.as_view(), name='admin_user_salary_list'),
    path('pos/admin/users/<int:user_id>/salaries/upsert/', AdminUserSalaryUpsertAPIView.as_view(), name='admin_user_salary_upsert'),
    path('pos/admin/order/report/', AdminOrderReportAPIView.as_view(), name='admin_order_report'),
    path('pos/admin/warehouse/report/', AdminWarehouseReportAPIView.as_view(), name='admin_warehouse_report'),
    path('pos/admin/order/export/exel/', AdminOrderExportExcel.as_view(), name='admin_order_export_excel')
]
