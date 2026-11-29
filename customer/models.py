from decimal import Decimal
from django.conf import settings
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    image = models.ImageField(upload_to="products/%Y/%m/", blank=True, null=True)
    stock = models.PositiveIntegerField(default=0)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=4.50,
                                 validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("5"))])
    is_new = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price:
            return round((1 - self.price / self.compare_at_price) * 100)
        return 0

    @property
    def has_active_variants(self):
        return self.variants.filter(is_active=True).exists()


class ProductVariant(models.Model):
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


class Customer(models.Model):
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return self.name or self.email


class EmailOTP(models.Model):
    PURPOSE_CHOICES = [
        ("login", "Login"),
        ("admin", "Admin Login"),
    ]
    email = models.EmailField(db_index=True)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def is_valid(self):
        return not self.used and timezone.now() < self.expires_at


class Cart(models.Model):
    session_key = models.CharField(max_length=100, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="carts")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Cart {self.session_key[:12]}"


class CartItem(models.Model):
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


class CustomerMessage(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="messages")
    email = models.EmailField(blank=True)
    name = models.CharField(max_length=120)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.created_at:%Y-%m-%d}"


class SitePhoto(models.Model):
    PLACEMENT_CHOICES = [
        ("hero", "Hero / Main Banner"),
        ("promo", "Promo Banner"),
        ("collection", "Collection Banner"),
        ("news", "Latest News"),
        ("instagram", "Instagram Feed"),
        ("custom", "Custom Section"),
    ]
    title = models.CharField(max_length=160, blank=True)
    placement = models.CharField(max_length=20, choices=PLACEMENT_CHOICES, default="custom")
    image = models.ImageField(upload_to="site/%Y/%m/")
    alt_text = models.CharField(max_length=180, blank=True)
    link_url = models.URLField(blank=True)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["placement", "sort_order", "-created_at"]
    def __str__(self):
        return self.title or f"{self.get_placement_display()} #{self.pk}"


class StoreMessage(models.Model):
    title = models.CharField(max_length=160)
    body = models.TextField()
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class StoreSettings(models.Model):
    store_name = models.CharField(max_length=100, default="Lyntora Perfumes")
    tagline = models.CharField(max_length=180, default="A signature for every moment.")
    logo = models.ImageField(upload_to="branding/", blank=True, null=True)
    primary_color = models.CharField(max_length=20, default="#10233f")
    accent_color = models.CharField(max_length=20, default="#b79b6d")
    gold_color = models.CharField(max_length=20, default="#c9a96e")
    support_phone = models.CharField(max_length=30, default="8592967239")
    whatsapp_number = models.CharField(max_length=30, default="8592967239")
    support_email = models.EmailField(default=settings.ADMIN_EMAIL)
    hero_title = models.CharField(max_length=180, default="Discover your signature scent")
    hero_subtitle = models.CharField(max_length=250, default="Curated fragrances with an elegant, modern shopping experience.")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.store_name

    @classmethod
    def get_solo(cls):
        obj = cls.objects.first()
        if obj:
            return obj
        return cls.objects.create()


class Order(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    notes = models.TextField(blank=True)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    whatsapp_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.pk} — {self.name}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product_name = models.CharField(max_length=180)
    variant_label = models.CharField(max_length=40, blank=True, default="")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    @property
    def line_total(self):
        return self.unit_price * self.quantity

class HomeRecommendationSettings(models.Model):
    MODE_CHOICES = [
        ("manual", "Manual Selection"),
        ("automatic", "Automatic"),
    ]

    ALGORITHM_CHOICES = [
        ("best_selling", "Best Selling"),
        ("top_rated", "Top Rated"),
        ("new_arrivals", "New Arrivals"),
    ]

    is_active = models.BooleanField(default=True, verbose_name="Enable Recommended Section")
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default="manual")
    algorithm = models.CharField(
        max_length=30,
        choices=ALGORITHM_CHOICES,
        default="top_rated"
    )
    product_count = models.PositiveIntegerField(default=8)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Home Recommendation Settings"
        verbose_name_plural = "Home Recommendation Settings"

    def __str__(self):
        return "Homepage Recommended Products Settings"


class HomeRecommendedProduct(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="home_recommendations"
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Recommended Product"
        verbose_name_plural = "Recommended Products"
        unique_together = ("product",)

    def __str__(self):
        return f"{self.order} - {self.product.name}"
