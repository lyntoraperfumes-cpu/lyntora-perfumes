#!/usr/bin/env python3
"""Apply Lyntora product-size variants source changes. No DB migration is run."""
from pathlib import Path
import sys

ROOT = Path('/var/www/lyntora-perfumes')
if not (ROOT / 'manage.py').is_file():
    sys.exit('ERROR: manage.py not found at /var/www/lyntora-perfumes')

changes = [
('customer/models.py', '''\n\nclass Customer(models.Model):''', '''\n\nclass ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    size_label = models.CharField(max_length=40, help_text="Example: 30 ML")
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [models.UniqueConstraint(fields=["product", "size_label"], name="unique_product_variant_size")]

    def __str__(self):
        return f"{self.product.name} — {self.size_label}"


class Customer(models.Model):''', 'add ProductVariant model'),
('customer/models.py', '''class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "product"], name="unique_cart_product")
        ]

    @property
    def line_total(self):
        return self.product.price * self.quantity
''', '''class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    added_at = models.DateTimeField(auto_now_add=True)
    variant = models.ForeignKey("ProductVariant", on_delete=models.SET_NULL, null=True, blank=True, related_name="cart_items")
    variant_label = models.CharField(max_length=40, blank=True, default="")
    unit_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "product"], condition=models.Q(variant__isnull=True), name="unique_cart_product_legacy"),
            models.UniqueConstraint(fields=["cart", "variant"], condition=models.Q(variant__isnull=False), name="unique_cart_variant"),
        ]

    @property
    def unit_price(self):
        if self.variant_id:
            return self.variant.price
        return self.unit_price_snapshot if self.unit_price_snapshot is not None else self.product.price

    @property
    def size_label(self):
        return self.variant.size_label if self.variant_id else self.variant_label

    @property
    def line_total(self):
        return self.unit_price * self.quantity
''', 'add variant-aware CartItem'),
('customer/models.py', '''    product_name = models.CharField(max_length=180)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
''', '''    product_name = models.CharField(max_length=180)
    variant_label = models.CharField(max_length=40, blank=True, default="")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
''', 'add OrderItem variant label'),
('customer/models.py', '''    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price:
            return round((1 - self.price / self.compare_at_price) * 100)
        return 0
''', '''    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price:
            return round((1 - self.price / self.compare_at_price) * 100)
        return 0

    @property
    def has_active_variants(self):
        return self.variants.filter(is_active=True).exists()
''', 'add Product active variant helper'),
('customer/forms.py', '''from django import forms

from .models import Customer, CustomerMessage, Product, Category, StoreMessage, StoreSettings, SitePhoto
''', '''from django import forms
from django.forms import inlineformset_factory

from .models import Customer, CustomerMessage, Product, ProductVariant, Category, StoreMessage, StoreSettings, SitePhoto
''', 'import variant formset tools'),
('customer/forms.py', '''class CategoryForm(forms.ModelForm):''', '''class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ["size_label", "price", "compare_at_price", "is_active", "sort_order"]
        widgets = {
            "size_label": forms.TextInput(attrs={"placeholder": "Example: 30 ML"}),
            "price": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
            "compare_at_price": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
        }


ProductVariantFormSet = inlineformset_factory(
    Product, ProductVariant, form=ProductVariantForm, extra=1, can_delete=True,
    max_num=1000, validate_max=False
)


class CategoryForm(forms.ModelForm):''', 'define product variant formset'),
('admin_portal/views.py', '''    CategoryForm, EmailForm, OTPForm, ProductForm, SitePhotoForm,
''', '''    CategoryForm, EmailForm, OTPForm, ProductForm, ProductVariantFormSet, SitePhotoForm,
''', 'import variant formset in admin'),
('admin_portal/views.py', '''    Category, Product, Customer, Cart, CustomerMessage, StoreMessage,
''', '''    Category, Product, Customer, Cart, CustomerMessage, StoreMessage,
''', 'admin model imports unchanged'),
('admin_portal/views.py', '''def admin_product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        _save_product_form(form)
        messages.success(request, "Product created. It is now available on the customer site.")
        return redirect("admin_portal:admin_products")
    return render(request, "store_admin/form.html", {"form": form, "title": "Add product", "back_url": "admin_portal:admin_products"})


@admin_required
def admin_product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        _save_product_form(form)
        messages.success(request, "Product updated. Customer pages use the latest database data immediately.")
        return redirect("admin_portal:admin_products")
    return render(request, "store_admin/form.html", {"form": form, "title": f"Edit: {product.name}", "back_url": "admin_portal:admin_products"})
''', '''def admin_product_create(request):
    product = Product()
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    variant_formset = ProductVariantFormSet(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid() and variant_formset.is_valid():
        product = _save_product_form(form)
        variant_formset.instance = product
        variant_formset.save()
        messages.success(request, "Product and size variants saved.")
        return redirect("admin_portal:admin_products")
    return render(request, "store_admin/form.html", {"form": form, "variant_formset": variant_formset, "title": "Add product", "back_url": "admin_portal:admin_products"})


@admin_required
def admin_product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    variant_formset = ProductVariantFormSet(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid() and variant_formset.is_valid():
        product = _save_product_form(form)
        variant_formset.instance = product
        variant_formset.save()
        messages.success(request, "Product and size variants updated.")
        return redirect("admin_portal:admin_products")
    return render(request, "store_admin/form.html", {"form": form, "variant_formset": variant_formset, "title": f"Edit: {product.name}", "back_url": "admin_portal:admin_products"})
''', 'wire variant formset into product admin'),
('customer/views.py', '''from .models import Category, Product, Customer, Cart, CustomerMessage, StoreMessage, SitePhoto, Order
''', '''from .models import Category, Product, ProductVariant, Customer, Cart, CustomerMessage, StoreMessage, SitePhoto, Order
''', 'import ProductVariant in customer views'),
('customer/views.py', '''def product_detail(request, slug):
    product = get_object_or_404(_product_queryset(), slug=slug)
    related = _product_queryset().filter(category=product.category).exclude(pk=product.pk)[:4]
    return render(request, "store/product_detail.html", {"product": product, "related": related})


def cart_view(request):
    cart = get_or_create_cart(request)
    items = cart.items.select_related("product", "product__category")
    return render(request, "store/cart.html", {"cart": cart, "items": items, "total": cart_total(cart)})


@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(_product_queryset(), pk=product_id)
    cart = get_or_create_cart(request)
    item, created = cart.items.get_or_create(product=product, defaults={"quantity": 1})
    if not created:
        item.quantity += 1
        item.save(update_fields=["quantity"])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "count": sum(cart.items.values_list("quantity", flat=True))})
    messages.success(request, f"{product.name} added to your cart.")
    return redirect(request.POST.get("next") or "customer:cart")
''', '''def product_detail(request, slug):
    product = get_object_or_404(_product_queryset(), slug=slug)
    related = _product_queryset().filter(category=product.category).exclude(pk=product.pk)[:4]
    variants = product.variants.filter(is_active=True)
    return render(request, "store/product_detail.html", {"product": product, "related": related, "variants": variants})


def cart_view(request):
    cart = get_or_create_cart(request)
    items = cart.items.select_related("product", "product__category", "variant")
    return render(request, "store/cart.html", {"cart": cart, "items": items, "total": cart_total(cart)})


@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(_product_queryset(), pk=product_id)
    active_variants = product.variants.filter(is_active=True)
    variant = None
    variant_id = (request.POST.get("variant_id") or "").strip()
    if active_variants.exists():
        if not variant_id:
            messages.error(request, "Please select a size before adding this perfume to your cart.")
            return redirect("customer:product_detail", slug=product.slug)
        variant = get_object_or_404(ProductVariant, pk=variant_id, product=product, is_active=True)
    cart = get_or_create_cart(request)
    item = cart.items.filter(product=product, variant=variant).first()
    if item:
        item.quantity += 1
        if variant:
            item.variant_label = variant.size_label
            item.unit_price_snapshot = variant.price
        item.save(update_fields=["quantity", "variant_label", "unit_price_snapshot"])
    else:
        cart.items.create(product=product, variant=variant, quantity=1,
                          variant_label=variant.size_label if variant else "",
                          unit_price_snapshot=variant.price if variant else product.price)
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "count": sum(cart.items.values_list("quantity", flat=True))})
    label = f" ({variant.size_label})" if variant else ""
    messages.success(request, f"{product.name}{label} added to your cart.")
    if request.POST.get("buy_now"):
        return redirect("customer:checkout")
    return redirect(request.POST.get("next") or "customer:cart")
''', 'variant-aware product detail and add to cart'),
('customer/utils.py', '''def cart_total(cart):
    return sum((item.line_total for item in cart.items.select_related("product")), 0)


def create_order_from_cart(cart, customer, data):
    items = list(cart.items.select_related("product"))
''', '''def cart_total(cart):
    return sum((item.line_total for item in cart.items.select_related("product", "variant")), 0)


def create_order_from_cart(cart, customer, data):
    items = list(cart.items.select_related("product", "variant"))
''', 'variant-aware order calculation'),
('customer/utils.py', '''                product_name=item.product.name,
                unit_price=item.product.price,
''', '''                product_name=item.product.name,
                variant_label=item.size_label,
                unit_price=item.unit_price,
''', 'save selected variant in order'),
('customer/utils.py', '''        lines.append(f"- {item.product_name} × {item.quantity} = ₹{item.line_total:.2f}")
''', '''        size = f" ({item.variant_label})" if item.variant_label else ""
        lines.append(f"- {item.product_name}{size} × {item.quantity} @ ₹{item.unit_price:.2f} = ₹{item.line_total:.2f}")
''', 'include size and unit price in WhatsApp'),
('templates/store_admin/form.html', '''  <div class="product-form-actions">
''', '''  <section class="product-form-card" style="margin-top:22px">
    <div class="product-form-heading"><div><span>SIZE & PRICING</span><h2>Product Variants</h2><p>Add the sizes and prices customers can choose. No sizes are pre-filled.</p></div></div>
    {{ variant_formset.management_form }}
    {% if variant_formset.non_form_errors %}<div class="admin-alert">{{ variant_formset.non_form_errors }}</div>{% endif %}
    {% for vf in variant_formset %}
      <div class="product-form-grid" style="border-top:1px solid #ddd;padding:14px 0">
        {% for hidden in vf.hidden_fields %}{{ hidden }}{% endfor %}
        <div class="product-field"><label>Size label</label>{{ vf.size_label }}{{ vf.size_label.errors }}</div>
        <div class="product-field"><label>Price (₹)</label>{{ vf.price }}{{ vf.price.errors }}</div>
        <div class="product-field"><label>Compare at price (₹)</label>{{ vf.compare_at_price }}{{ vf.compare_at_price.errors }}</div>
        <div class="product-field"><label>Sort order</label>{{ vf.sort_order }}{{ vf.sort_order.errors }}</div>
        <div class="product-field"><label>Active</label>{{ vf.is_active }}</div>
        {% if vf.instance.pk %}<div class="product-field"><label>Delete this size</label>{{ vf.DELETE }}</div>{% endif %}
        {% if vf.non_field_errors %}<div class="field-error">{{ vf.non_field_errors }}</div>{% endif %}
      </div>
    {% endfor %}
    <p><small>One blank row is provided. Save, then edit again to add more sizes. Existing sizes can be edited or deleted.</small></p>
  </section>

  <div class="product-form-actions">
''', 'render variants in product admin form'),
('templates/store/product_detail.html', '''    <div class="big-price">₹{{ product.price }} {% if product.compare_at_price %}<del>₹{{ product.compare_at_price }}</del>{% endif %}</div>
    <p>{{ product.description|default:"A refined fragrance selected for the Lyntora collection." }}</p>
    <p class="stock">{% if product.stock %}{{ product.stock }} available{% else %}Availability confirmed by store{% endif %}</p>
    <form method="post" action="{% url  'customer:add_to_cart' product.id %}">{% csrf_token %}<button class="btn">ADD TO CART</button></form>
''', '''    <form method="post" action="{% url 'customer:add_to_cart' product.id %}" id="product-variant-form">
      {% csrf_token %}
      {% if variants %}
        <h3>Select Size</h3>
        <div class="variant-options" style="display:flex;gap:10px;flex-wrap:wrap;margin:12px 0">
          {% for variant in variants %}
            <label class="variant-choice" style="border:1px solid #bbb;border-radius:10px;padding:12px;cursor:pointer">
              <input type="radio" name="variant_id" value="{{ variant.id }}" data-price="{{ variant.price }}" data-compare="{{ variant.compare_at_price|default_if_none:'' }}" {% if forloop.first %}checked{% endif %} required>
              <strong>{{ variant.size_label }}</strong><br>₹{{ variant.price }}
              {% if variant.compare_at_price %}<del>₹{{ variant.compare_at_price }}</del>{% endif %}
            </label>
          {% endfor %}
        </div>
        <div class="big-price" id="chosen-variant-price">₹{{ variants.0.price }}</div>
      {% else %}
        <div class="big-price">₹{{ product.price }} {% if product.compare_at_price %}<del>₹{{ product.compare_at_price }}</del>{% endif %}</div>
      {% endif %}
      <p>{{ product.description|default:"A refined fragrance selected for the Lyntora collection." }}</p>
      <p class="stock">{% if product.stock %}{{ product.stock }} available{% else %}Availability confirmed by store{% endif %}</p>
      <button class="btn" type="submit">ADD TO CART</button>
      <button class="btn" type="submit" name="buy_now" value="1">BUY NOW</button>
    </form>
''', 'add customer size selection'),
('templates/store/product_detail.html', '''{% endblock %}
''', '''{% if variants %}
<script>
(function () {
  const form = document.getElementById("product-variant-form");
  const display = document.getElementById("chosen-variant-price");
  if (!form || !display) return;
  form.querySelectorAll('input[name="variant_id"]').forEach(function (input) {
    input.addEventListener("change", function () {
      const p = Number(input.dataset.price || 0).toFixed(2);
      const c = input.dataset.compare;
      display.innerHTML = "₹" + p + (c ? " <del>₹" + Number(c).toFixed(2) + "</del>" : "");
      form.querySelectorAll(".variant-choice").forEach(el => el.style.borderColor = "#bbb");
      input.closest(".variant-choice").style.borderColor = "#b79b6d";
    });
  });
  const checked = form.querySelector('input[name="variant_id"]:checked');
  if (checked) checked.dispatchEvent(new Event("change"));
})();
</script>
{% endif %}
{% endblock %}
''', 'dynamic selected size price'),
('templates/store/product_card.html', '''    <form method="post" action="{% url  'customer:add_to_cart' product.id %}">
      {% csrf_token %}<input type="hidden" name="next" value="{{ request.get_full_path }}">
      <button class="add-btn">ADD TO CART</button>
    </form>
''', '''    {% if product.has_active_variants %}
      <a class="add-btn" href="{% url 'customer:product_detail' product.slug %}">CHOOSE SIZE</a>
    {% else %}
      <form method="post" action="{% url  'customer:add_to_cart' product.id %}">
        {% csrf_token %}<input type="hidden" name="next" value="{{ request.get_full_path }}">
        <button class="add-btn">ADD TO CART</button>
      </form>
    {% endif %}
''', 'product card choose size action'),
('templates/store/cart.html', '''<div class="cart-meta"><b>{{ item.product.name }}</b><span>{{ item.product.category.name }}</span><strong>₹{{ item.product.price }}</strong></div>''', '''<div class="cart-meta"><b>{{ item.product.name }}</b><span>{{ item.product.category.name }}</span>{% if item.size_label %}<span>Size: {{ item.size_label }}</span>{% endif %}<strong>₹{{ item.unit_price }}</strong><small>Line total: ₹{{ item.line_total|floatformat:2 }}</small></div>''', 'show selected size in cart'),
('templates/store/checkout.html', '''<span>{{ item.product.name }} × {{ item.quantity }}</span>''', '''<span>{{ item.product.name }}{% if item.size_label %} ({{ item.size_label }}){% endif %} × {{ item.quantity }} @ ₹{{ item.unit_price }}</span>''', 'show selected size at checkout'),
('templates/store/checkout_whatsapp.html', '''<span>{{ item.product_name }} × {{ item.quantity }}</span>''', '''<span>{{ item.product_name }}{% if item.variant_label %} ({{ item.variant_label }}){% endif %} × {{ item.quantity }} @ ₹{{ item.unit_price }}</span>''', 'show selected size in WhatsApp summary'),
]

# Ensure each target has the exact expected source before writing any file.
contents = {}
for rel, old, new, label in changes:
    if old == new:
        continue
    path = ROOT / rel
    if rel not in contents:
        contents[rel] = path.read_text()
    if new in contents[rel]:
        continue
    if old not in contents[rel]:
        sys.exit(f'ABORT: expected section not found for: {label} ({rel}). No files were written.')
    contents[rel] = contents[rel].replace(old, new, 1)

# Save only after all source matches have been validated.
for rel, content in contents.items():
    (ROOT / rel).write_text(content)
    print('UPDATED', rel)
print('\nSource patch applied. No migration, database write, stock change, or service restart was performed.')
print('Next: review git diff, run manage.py check, create migration, inspect it, then run tests before migrate.')
