from django.views.generic import ListView, CreateView, UpdateView
from django.utils.decorators import method_decorator
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, reverse, render
from django.urls import reverse_lazy
from django.contrib import messages
from django.template.loader import render_to_string
from django.http import JsonResponse, HttpResponse
from django.db.models import Sum, Count, Avg, Q
from django_tables2 import RequestConfig
from .models import Order, OrderItem, Payment, get_currency_label
from decimal import Decimal
from .forms import OrderCreateForm, OrderEditForm
from product.models import Product, Category, get_low_stock_threshold
from .tables import ProductTable, OrderItemTable, OrderTable

import datetime
import json
from django.utils import timezone
from django.template.loader import render_to_string
from io import BytesIO
try:
    from xhtml2pdf import pisa
    PDF_AVAILABLE = True
except Exception:
    PDF_AVAILABLE = False

# Import pour les statistiques de dépenses
try:
    from aprovision.models import Depense, MouvementStock, TypeMouvement
    APROVISION_AVAILABLE = True
except ImportError:
    APROVISION_AVAILABLE = False

# Import pour la vérification des utilisateurs
try:
    from users.models import User
    USERS_AVAILABLE = True
except ImportError:
    USERS_AVAILABLE = False


# Devise dynamique (fallback sur settings.CURRENCY)
try:
    CURRENCY = get_currency_label()
except Exception:
    from django.conf import settings as dj_settings
    CURRENCY = getattr(dj_settings, 'CURRENCY', 'GMD')


class HomepageView(ListView):
    template_name = 'main_dashboard.html'
    model = Order
    queryset = Order.objects.all()[:10]

    def dispatch(self, request, *args, **kwargs):
        # Vérifier si la configuration initiale est nécessaire
        if USERS_AVAILABLE and not User.objects.exists():
            return redirect('users:setup')
        
        # Vérifier l'authentification
        if not request.user.is_authenticated:
            return redirect('users:login')
        
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Données de base - utilisation de datetime.date pour compatibilité avec DateField
        today = datetime.date.today()
        yesterday = today - datetime.timedelta(days=1)
        seven_days_ago = today - datetime.timedelta(days=6)  # 7 derniers jours (aujourd'hui inclus)
        this_month_start = today.replace(day=1)
        
        # Toutes les commandes - filtrage sur DateField
        all_orders = Order.objects.all()
        today_orders = all_orders.filter(date=today)
        yesterday_orders = all_orders.filter(date=yesterday)
        week_orders = all_orders.filter(date__gte=seven_days_ago, date__lte=today)
        month_orders = all_orders.filter(date__gte=this_month_start, date__lte=today)
        
        # === STATISTIQUES SIMPLES ET PARLANTES ===
        
        # Ventes d'aujourd'hui
        today_sales = today_orders.aggregate(Sum('final_value'))['final_value__sum'] or 0
        today_orders_count = today_orders.count()
        
        # Ventes d'hier (pour comparaison)
        yesterday_sales = yesterday_orders.aggregate(Sum('final_value'))['final_value__sum'] or 0
        
        # Évolution par rapport à hier
        if yesterday_sales > 0:
            sales_evolution = ((today_sales - yesterday_sales) / yesterday_sales) * 100
        else:
            sales_evolution = 100 if today_sales > 0 else 0
            
        # Ventes de la semaine
        week_sales = week_orders.aggregate(Sum('final_value'))['final_value__sum'] or 0
        week_orders_count = week_orders.count()
        
        # Ventes du mois
        month_sales = month_orders.aggregate(Sum('final_value'))['final_value__sum'] or 0
        month_orders_count = month_orders.count()
        
        # Panier moyen aujourd'hui
        avg_order_today = today_sales / today_orders_count if today_orders_count > 0 else 0
        
        # Argent en attente (non payé)
        unpaid_total = all_orders.filter(is_paid=False).aggregate(Sum('final_value'))['final_value__sum'] or 0
        
        # Produits les plus vendus (top 5)
        top_products = OrderItem.objects.values('product__title')\
            .annotate(total_qty=Sum('qty'), total_revenue=Sum('total_price'))\
            .order_by('-total_qty')[:5]
            
        # Stock faible (seuil dynamique)
        low_stock = Product.objects.filter(active=True, qty__lt=get_low_stock_threshold()).count()
        
        # Produits en rupture
        out_of_stock = Product.objects.filter(active=True, qty=0).count()
        
        # Total des produits en stock
        total_products_in_stock = Product.objects.filter(active=True, qty__gt=0).aggregate(Sum('qty'))['qty__sum'] or 0
        
        # Commandes récentes (5 dernières)
        recent_orders = Order.objects.all()[:5]
        
        # === FORMATAGE POUR L'AFFICHAGE ===
        context.update({
            # Ventes du jour
            'today_sales': f'{today_sales:,.0f} {CURRENCY}',
            'today_orders_count': today_orders_count,
            'avg_order_today': f'{avg_order_today:,.0f} {CURRENCY}',
            
            # Comparaison avec hier
            'yesterday_sales': f'{yesterday_sales:,.0f} {CURRENCY}',
            'sales_evolution': f'{sales_evolution:+.1f}%',
            'sales_evolution_positive': sales_evolution >= 0,
            
            # Périodes plus longues
            'week_sales': f'{week_sales:,.0f} {CURRENCY}',
            'week_orders_count': week_orders_count,
            'month_sales': f'{month_sales:,.0f} {CURRENCY}',
            'month_orders_count': month_orders_count,
            
            # Argent en attente
            'unpaid_total': f'{unpaid_total:,.0f} {CURRENCY}',
            'has_unpaid': unpaid_total > 0,
            
            # Stock
            'low_stock_count': low_stock,
            'out_of_stock_count': out_of_stock,
            'total_products_in_stock': total_products_in_stock,
            'stock_alert': low_stock > 0 or out_of_stock > 0,
            
            # Produits populaires
            'top_products': top_products,
            
            # Commandes récentes
            'recent_orders': recent_orders,
            
            # Dates pour affichage
            'today_date': today.strftime('%d/%m/%Y'),
            'yesterday_date': yesterday.strftime('%d/%m/%Y'),
        })
        
        # === STATISTIQUES DE DÉPENSES (si l'app aprovision est disponible) ===
        if APROVISION_AVAILABLE:
            # Dépenses d'aujourd'hui
            today_expenses = Depense.objects.filter(date_depense=today).aggregate(
                total=Sum('montant')
            )['total'] or 0
            
            # Dépenses du mois
            month_expenses = Depense.objects.filter(
                date_depense__gte=this_month_start,
                date_depense__lte=today
            ).aggregate(total=Sum('montant'))['total'] or 0
            
            # Dépenses par type ce mois (top 3)
            top_expense_types = Depense.objects.filter(
                date_depense__gte=this_month_start,
                date_depense__lte=today
            ).values('type_depense__nom', 'type_depense__couleur').annotate(
                total=Sum('montant')
            ).order_by('-total')[:3]
            
            # Mouvements de stock récents (5 derniers)
            recent_stock_movements = MouvementStock.objects.select_related(
                'produit'
            ).order_by('-date_mouvement')[:5]
            
            # Bénéfice brut approximatif (ventes - dépenses approvisionnement)
            appro_expenses = Depense.objects.filter(
                date_depense__gte=this_month_start,
                date_depense__lte=today,
                type_depense__nom__icontains='approvisionnement'
            ).aggregate(total=Sum('montant'))['total'] or 0
            
            gross_profit = month_sales - appro_expenses
            
            context.update({
                # Dépenses
                'today_expenses': f'{today_expenses:,.0f} {CURRENCY}',
                'month_expenses': f'{month_expenses:,.0f} {CURRENCY}',
                'top_expense_types': top_expense_types,
                'recent_stock_movements': recent_stock_movements,
                
                # Analyse financière
                'gross_profit': f'{gross_profit:,.0f} {CURRENCY}',
                'profit_margin': (gross_profit / month_sales * 100) if month_sales > 0 else 0,
                'expenses_ratio': (month_expenses / month_sales * 100) if month_sales > 0 else 0,
                
                # Indicateurs
                'aprovision_available': True,
            })
        else:
            context['aprovision_available'] = False
        
        return context


@login_required
def auto_create_order_view(request):
    new_order = Order.objects.create(
        title='Order 66',
        date=datetime.datetime.now()

    )
    new_order.title = f'Order - {new_order.id}'
    new_order.save()
    return redirect(new_order.get_edit_url())


class OrderListView(ListView):
    template_name = 'list.html'
    model = Order
    paginate_by = 50
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('users:login')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        qs = Order.objects.all()
        if self.request.GET:
            qs = Order.filter_data(self.request, qs)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        orders = OrderTable(self.object_list)
        RequestConfig(self.request).configure(orders)
        context.update(locals())
        return context


class CreateOrderView(CreateView):
    template_name = 'form.html'
    form_class = OrderCreateForm
    model = Order
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('users:login')
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        self.new_object.refresh_from_db()
        return reverse('update_order', kwargs={'pk': self.new_object.id})

    def form_valid(self, form):
        # Appliquer la date par défaut si non fournie
        if not form.cleaned_data.get('date'):
            form.instance.date = datetime.date.today()
        
        # Forcer is_paid à False explicitement
        form.instance.is_paid = False
        
        object = form.save()
        
        # Gérer l'association avec le client si fourni
        client_id = self.request.POST.get('client_id')
        if client_id:
            try:
                from client.models import Client
                client = Client.objects.get(id=client_id)
                object.client = client
                object.save()
            except Client.DoesNotExist:
                pass  # Ignorer si le client n'existe pas
        
        object.refresh_from_db()
        self.new_object = object
        return super().form_valid(form)


class OrderUpdateView(UpdateView):
    model = Order
    template_name = 'order_update.html'
    form_class = OrderEditForm
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('users:login')
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return reverse('update_order', kwargs={'pk': self.object.id})

    def get(self, request, *args, **kwargs):
        # Créer un instantané de l'état initial des items si non présent en session
        response = super().get(request, *args, **kwargs)
        order = self.object
        session_key = f'order_snapshot_{order.id}'
        if session_key not in request.session:
            snapshot_items = [
                {"product_id": item.product_id, "qty": int(item.qty)}
                for item in order.order_items.all()
            ]
            request.session[session_key] = {
                "items": snapshot_items,
            }
            request.session.modified = True
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        instance = self.object
        qs_p = Product.objects.filter(active=True)[:12]
        products = ProductTable(qs_p)
        order_items = OrderItemTable(instance.order_items.all())
        RequestConfig(self.request).configure(products)
        RequestConfig(self.request).configure(order_items)
        context.update(locals())
        return context


@login_required
def delete_order(request, pk):
    instance = get_object_or_404(Order, id=pk)
    instance.delete()
    messages.warning(request, 'The order is deleted!')
    return redirect(reverse('create-order'))


@login_required
def done_order_view(request, pk):
    """Finalise la commande puis redirige vers l'aperçu facture.
    - Recalcule le total à partir des items
    - Applique la remise
    - Met à jour is_paid en fonction des paiements
    - Nettoie le snapshot de session
    """
    order = get_object_or_404(Order, id=pk)
    # Recalculer les totaux sans dépendre d'un save de chaque item
    items_total = order.order_items.aggregate(total=Sum('total_price'))['total'] or Decimal('0.00')
    order.value = Decimal(items_total)
    order.final_value = Decimal(items_total) - Decimal(order.discount)
    # Mettre à jour le statut de paiement
    total_paid_now = order.total_payments()
    order.is_paid = (total_paid_now >= order.final_value) and (order.final_value > Decimal('0.00'))
    order.save()

    # Nettoyer le snapshot de session s'il existe
    session_key = f'order_snapshot_{order.id}'
    if session_key in request.session:
        try:
            del request.session[session_key]
            request.session.modified = True
        except Exception:
            pass

    return redirect('invoice_preview', pk=order.id)


@login_required
def invoice_preview_view(request, pk):
    order = get_object_or_404(Order, id=pk)
    # Devise à la volée pour refléter les Paramètres actuels
    try:
        currency = get_currency_label()
    except Exception:
        currency = CURRENCY
    items = order.order_items.all()
    # Charger paramètres entreprise
    try:
        from users.models import AppSetting
        app_settings = AppSetting.get_solo()
    except Exception:
        app_settings = None
    context = {
        'order': order,
        'items': items,
        'currency': currency,
        'total_payments': order.total_payments(),
        'remaining_amount': order.remaining_amount(),
        'client': getattr(order, 'client', None),
        'pdf_available': PDF_AVAILABLE,
        'app_settings': app_settings,
    }
    return render(request, 'invoice/order_invoice.html', context)


@login_required
def invoice_pdf_view(request, pk):
    order = get_object_or_404(Order, id=pk)
    if not PDF_AVAILABLE:
        messages.error(request, "Génération PDF indisponible. Veuillez installer 'xhtml2pdf'.")
        return redirect('invoice_preview', pk=order.id)

    try:
        currency = get_currency_label()
    except Exception:
        currency = CURRENCY
    items = order.order_items.all()
    try:
        from users.models import AppSetting
        app_settings = AppSetting.get_solo()
    except Exception:
        app_settings = None
    context = {
        'order': order,
        'items': items,
        'currency': currency,
        'total_payments': order.total_payments(),
        'remaining_amount': order.remaining_amount(),
        'client': getattr(order, 'client', None),
        'app_settings': app_settings,
    }

    html = render_to_string('invoice/order_invoice_pdf.html', context)
    result = BytesIO()
    pdf = pisa.CreatePDF(src=html, dest=result)
    if pdf.err:
        messages.error(request, 'Erreur lors de la génération de la facture.')
        return redirect('invoice_preview', pk=order.id)

    response = HttpResponse(result.getvalue(), content_type='application/pdf')
    filename = f"Facture-{order.title or order.id}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def ajax_add_product(request, pk, dk):
    instance = get_object_or_404(Order, id=pk)
    product = get_object_or_404(Product, id=dk)
    
    # Vérifier si le produit est en stock
    if product.qty <= 0:
        return JsonResponse({
            'success': False,
            'error': f'Le produit "{product.title}" est en rupture de stock'
        })
    
    order_item, created = OrderItem.objects.get_or_create(order=instance, product=product)
    if created:
        order_item.qty = 1
        order_item.price = product.value
        order_item.discount_price = product.discount_value
    else:
        order_item.qty += 1
    order_item.save()
    
    # Décrémenter le stock
    product.qty -= 1
    product.save()
    
    instance.refresh_from_db()
    order_items = OrderItemTable(instance.order_items.all())
    RequestConfig(request).configure(order_items)
    
    # Mettre à jour aussi la liste des produits pour refléter le nouveau stock
    products = ProductTable(Product.objects.filter(active=True)[:12])
    RequestConfig(request).configure(products)
    
    data = dict()
    data['result'] = render_to_string(template_name='include/order_container.html',
                                      request=request,
                                      context={'instance': instance,
                                               'order_items': order_items
                                               }
                                    )
    data['products'] = render_to_string(template_name='include/product_container.html',
                                        request=request,
                                        context={
                                            'products': products,
                                            'instance': instance
                                        })
    return JsonResponse(data)


@login_required
def ajax_modify_order_item(request, pk, action):
    order_item = get_object_or_404(OrderItem, id=pk)
    product = order_item.product
    instance = order_item.order
    
    if action == 'remove':
        order_item.qty -= 1
        product.qty += 1
        if order_item.qty < 1: 
            order_item.qty = 1
    elif action == 'add':
        # Vérifier si le produit est encore en stock
        if product.qty <= 0:
            return JsonResponse({
                'success': False,
                'error': f'Le produit "{product.title}" est en rupture de stock'
            })
        order_item.qty += 1
        product.qty -= 1
    elif action == 'delete':
        # Remettre tout le stock quand on supprime l'item
        product.qty += order_item.qty
        order_item.delete()
        product.save()
        instance.refresh_from_db()
        order_items = OrderItemTable(instance.order_items.all())
        RequestConfig(request).configure(order_items)
        data = dict()
        data['result'] = render_to_string(template_name='include/order_container.html',
                                          request=request,
                                          context={
                                              'instance': instance,
                                              'order_items': order_items
                                          }
                                          )
        return JsonResponse(data)
    
    product.save()
    order_item.save()
    
    data = dict()
    instance.refresh_from_db()
    order_items = OrderItemTable(instance.order_items.all())
    RequestConfig(request).configure(order_items)
    data['result'] = render_to_string(template_name='include/order_container.html',
                                      request=request,
                                      context={
                                          'instance': instance,
                                          'order_items': order_items
                                      }
                                      )
    return JsonResponse(data)


@login_required
def ajax_search_products(request, pk):
    instance = get_object_or_404(Order, id=pk)
    q = request.GET.get('q', None)
    products = Product.browser.active().filter(title__startswith=q) if q else Product.browser.active()
    products = products[:12]
    products = ProductTable(products)
    RequestConfig(request).configure(products)
    data = dict()
    data['products'] = render_to_string(template_name='include/product_container.html',
                                        request=request,
                                        context={
                                            'products': products,
                                            'instance': instance
                                        })
    return JsonResponse(data)


@login_required
def order_action_view(request, pk, action):
    """Vue pour les actions sur les commandes (supprimer, dupliquer, etc.)"""
    order = get_object_or_404(Order, id=pk)
    
    if action == 'delete':
        order.delete()
        messages.success(request, 'Commande supprimée avec succès.')
        return redirect('order:order_list')
    
    elif action == 'duplicate':
        # Créer une nouvelle commande basée sur l'ancienne
        new_order = Order.objects.create(
            title=f"Copie de {order.title}",
            date=timezone.now().date(),
            client=order.client,
            is_paid=False
        )
        
        # Copier les items
        for item in order.order_items.all():
            OrderItem.objects.create(
                order=new_order,
                product=item.product,
                qty=item.qty,
                unit_price=item.unit_price
            )
        
        new_order.calculate_final_value()
        new_order.save()
        
        messages.success(request, f'Commande dupliquée. Nouvelle commande #{new_order.id}')
        return redirect('order:order_update', pk=new_order.id)
    
    elif action == 'cancel':
        # Annuler les modifications locales de la commande et restaurer l'état initial
        session_key = f'order_snapshot_{order.id}'
        snapshot = request.session.get(session_key)
        if snapshot:
            # Restaurer quantités à partir du snapshot
            current_items = {it.product_id: it for it in order.order_items.all()}
            desired = {d['product_id']: d['qty'] for d in snapshot.get('items', [])}

            # Réajuster produits/stock en fonction des deltas
            for product_id, order_item in current_items.items():
                target_qty = desired.get(product_id, 0)
                delta = order_item.qty - target_qty
                if delta > 0:
                    # Trop dans la commande → rendre au stock
                    order_item.product.qty += delta
                    order_item.product.save()
                    if target_qty == 0:
                        order_item.delete()
                    else:
                        order_item.qty = target_qty
                        order_item.save()
                elif delta < 0:
                    # Pas assez dans la commande → reprendre du stock si possible
                    need = -delta
                    available = order_item.product.qty
                    take = min(need, available)
                    order_item.product.qty -= take
                    order_item.product.save()
                    order_item.qty = target_qty + (need - take)  # si stock insuffisant, on met au max possible
                    if order_item.qty <= 0:
                        order_item.delete()
                    else:
                        order_item.save()

            # Ajouter les items manquants du snapshot
            for product_id, target_qty in desired.items():
                if product_id not in current_items:
                    from product.models import Product
                    try:
                        product = Product.objects.get(id=product_id)
                        take = min(target_qty, product.qty)
                        if take > 0:
                            product.qty -= take
                            product.save()
                            OrderItem.objects.create(
                                order=order,
                                product=product,
                                qty=take,
                                price=product.value,
                                discount_price=product.discount_value
                            )
                    except Product.DoesNotExist:
                        pass

            # Nettoyer le snapshot
            try:
                del request.session[session_key]
                request.session.modified = True
            except KeyError:
                pass

            order.refresh_from_db()
            messages.info(request, "Modifications annulées. Commande restaurée.")
        return redirect('order_list')

    return redirect('order:order_list')


@login_required
def ajax_calculate_results_view(request):
    orders = Order.filter_data(request, Order.objects.all())
    total_value, total_paid_value, remaining_value, data = 0, 0, 0, dict()
    if orders.exists():
        total_value = orders.aggregate(Sum('final_value'))['final_value__sum']
        total_paid_value = orders.filter(is_paid=True).aggregate(Sum('final_value'))['final_value__sum'] if\
            orders.filter(is_paid=True) else 0
        remaining_value = total_value - total_paid_value
    total_value, total_paid_value, remaining_value = f'{total_value} {CURRENCY}',\
                                                     f'{total_paid_value} {CURRENCY}', f'{remaining_value} {CURRENCY}'
    data['result'] = render_to_string(template_name='include/result_container.html',
                                      request=request,
                                      context=locals())
    return JsonResponse(data)


@login_required
def ajax_calculate_category_view(request):
    orders = Order.filter_data(request, Order.objects.all())
    order_items = OrderItem.objects.filter(order__in=orders)
    category_analysis = order_items.values_list('product__category__title').annotate(qty=Sum('qty'),
                                                                                      total_incomes=Sum('total_price')
                                                                                      )
    data = dict()
    category, currency = True, CURRENCY
    data['result'] = render_to_string(template_name='include/result_container.html',
                                      request=request,
                                      context=locals()
                                      )
    return JsonResponse(data)


# === VUES POUR GESTION DES PAIEMENTS ===

@login_required
def ajax_add_payment(request, pk):
    """Ajouter un paiement à une commande via AJAX"""
    order = get_object_or_404(Order, id=pk)
    
    if request.method == 'POST':
        try:
            amount = Decimal(request.POST.get('amount', '0'))
            method = request.POST.get('method', 'cash')
            note = request.POST.get('note', '')
            
            if amount <= 0:
                return JsonResponse({'success': False, 'error': 'Le montant doit être supérieur à 0'})
            
            # Vérifier que le paiement ne dépasse pas le montant restant
            # Recalculer le montant restant à partir des items (sans nécessiter de "Save")
            items_total = order.order_items.aggregate(total=Sum('total_price'))['total'] or Decimal('0.00')
            final_now = (Decimal(items_total) - Decimal(order.discount))
            total_paid_now = order.total_payments()
            remaining = max(Decimal('0.00'), final_now - total_paid_now)
            if amount > remaining:
                return JsonResponse({
                    'success': False, 
                    'error': f'Le paiement ({amount} {CURRENCY}) dépasse le montant restant ({remaining} {CURRENCY})'
                })
            
            # Créer le paiement
            payment = Payment.objects.create(
                order=order,
                amount=amount,
                method=method,
                note=note
            )
            
            # Mettre à jour le statut is_paid de la commande sans dépendre de final_value
            total_paid_after = total_paid_now + amount
            is_paid_now = total_paid_after >= final_now and final_now > Decimal('0.00')
            Order.objects.filter(id=order.id).update(is_paid=is_paid_now)
            order.refresh_from_db()
            
            # Retourner les données mises à jour
            payments_html = render_to_string('include/payments_container.html', {
                'order': order,
                'payments': order.payments.all()
            })
            
            return JsonResponse({
                'success': True,
                'payments_html': payments_html,
                'total_payments': str(order.total_payments()),
                'remaining_amount': str(max(Decimal('0.00'), final_now - order.total_payments())),
                'payment_percentage': round((order.total_payments() / final_now * 100) if final_now > 0 else 0, 1),
                'is_fully_paid': order.is_paid
            })
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Méthode non autorisée'})


@login_required
def ajax_delete_payment(request, pk, payment_id):
    """Supprimer un paiement via AJAX"""
    order = get_object_or_404(Order, id=pk)
    payment = get_object_or_404(Payment, id=payment_id, order=order)
    
    if request.method == 'POST':
        try:
            # Supprimer le paiement
            payment.delete()
            
            # Mettre à jour le statut is_paid de la commande sans dépendre d'un "Save" préalable
            items_total = order.order_items.aggregate(total=Sum('total_price'))['total'] or Decimal('0.00')
            final_now = (Decimal(items_total) - Decimal(order.discount))
            total_paid_now = order.total_payments()
            is_paid_now = total_paid_now >= final_now and final_now > Decimal('0.00')
            Order.objects.filter(id=order.id).update(is_paid=is_paid_now)
            order.refresh_from_db()
            
            # Retourner les données mises à jour
            payments_html = render_to_string('include/payments_container.html', {
                'order': order,
                'payments': order.payments.all()
            })
            
            return JsonResponse({
                'success': True,
                'payments_html': payments_html,
                'total_payments': str(order.total_payments()),
                'remaining_amount': str(max(Decimal('0.00'), final_now - order.total_payments())),
                'payment_percentage': round((order.total_payments() / final_now * 100) if final_now > 0 else 0, 1),
                'is_fully_paid': order.is_paid
            })
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Méthode non autorisée'})
