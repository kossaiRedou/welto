from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from order.views import (HomepageView, OrderUpdateView, CreateOrderView, delete_order,
                         OrderListView, done_order_view, auto_create_order_view,
                         ajax_add_product, ajax_modify_order_item, ajax_search_products, ajax_calculate_results_view,
                         order_action_view, ajax_calculate_category_view, ajax_add_payment, ajax_delete_payment,
                         invoice_preview_view, invoice_pdf_view
                         )

urlpatterns = [
    path('admin/', admin.site.urls),
    path('old_dasboard', HomepageView.as_view(), name='homepage'),
    
    # Gestion des utilisateurs
    path('users/', include('users.urls')),
    
    # Gestion des commandes
    path('order-list/', OrderListView.as_view(), name='order_list'),
    path('', CreateOrderView.as_view(), name='create-order'),
    path('create-auto/', auto_create_order_view, name='create_auto'),
    path('update/<int:pk>/', OrderUpdateView.as_view(), name='update_order'),
    path('done/<int:pk>/', done_order_view, name='done_order'),
    path('delete/<int:pk>/', delete_order, name='delete_order'),
    path('action/<int:pk>/<slug:action>/', order_action_view, name='order_action'),

    # Facturation
    path('invoice/<int:pk>/', invoice_preview_view, name='invoice_preview'),
    path('invoice/<int:pk>/pdf/', invoice_pdf_view, name='invoice_pdf'),

    # Gestion des produits
    path('products/', include('product.urls')),
    
    # Gestion des clients
    path('clients/', include('client.urls')),
    
    # Gestion des approvisionnements et dépenses
    path('aprovision/', include('aprovision.urls')),

    #  ajax_calls
    path('ajax/search-products/<int:pk>/', ajax_search_products, name='ajax-search'),
    path('ajax/add-product/<int:pk>/<int:dk>/', ajax_add_product, name='ajax_add'),
    path('ajax/modify-product/<int:pk>/<slug:action>', ajax_modify_order_item, name='ajax_modify'),
    path('ajax/calculate-results/', ajax_calculate_results_view, name='ajax_calculate_result'),
    path('ajax/calculate-category-results/', ajax_calculate_category_view, name='ajax_category_result'),
    
    # Paiements AJAX
    path('ajax/add-payment/<int:pk>/', ajax_add_payment, name='ajax_add_payment'),
    path('ajax/delete-payment/<int:pk>/<int:payment_id>/', ajax_delete_payment, name='ajax_delete_payment'),

]

# Servir les fichiers média en développement
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
