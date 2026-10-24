from .models import Category, StoreSettings
from django.conf import settings


def store_context(request):
    store = StoreSettings.get_solo()

    whatsapp_number = "".join(
        ch for ch in (store.whatsapp_number or settings.WHATSAPP_NUMBER)
        if ch.isdigit()
    )

    if len(whatsapp_number) == 10:
        whatsapp_number = "91" + whatsapp_number

    cart_count = 0
    try:
        cart = request.session.get("cart_preview")
        if cart:
            cart_count = sum(cart.values())
        elif request.session.session_key:
            from .models import Cart
            c = Cart.objects.filter(session_key=request.session.session_key).first()
            if c:
                cart_count = sum(c.items.values_list("quantity", flat=True))
    except Exception:
        pass

    return {
        "store": store,
        "whatsapp_number": whatsapp_number,
        "nav_categories": Category.objects.filter(active=True),
        "cart_count": cart_count,
    }
