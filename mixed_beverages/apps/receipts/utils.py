import datetime
import re
from decimal import Decimal

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import Avg, Count
from tqdm import tqdm

from .models import Business, Location, Receipt


def assign_businesses(show_progress=False):
    """
    Associates "Receipts" with businesses

    The initial run over 3.67M receipts takes ~25 minutes
    """
    businesses_to_create = (
        Receipt.objects.filter(business=None)
        .values("tax_number", "taxpayer_name")
        .order_by("tax_number")
        .annotate(Count("tax_number"))
    )
    if not businesses_to_create:
        return

    for business_data in tqdm(businesses_to_create, disable=not show_progress):
        business, __ = Business.objects.get_or_create(
            tax_number=business_data["tax_number"],
            defaults={"name": business_data["taxpayer_name"]},
        )
        Receipt.objects.filter(
            tax_number=business_data["tax_number"], business=None
        ).update(business=business)


def set_location_data(show_progress=False):
    """
    Denormalizes receipt data into the `Location` model.

    timing: real    2m50.342s
    """
    latest_receipt_date = Receipt.objects.latest("date").date

    print(f"Set monthly receipts for the past 4 months, up to {latest_receipt_date}")
    queryset = Location.objects.all()
    # Good enough, go back 4 * 31 days to get 4 months
    cutoff_date = latest_receipt_date - datetime.timedelta(days=4 * 31)
    for x in tqdm(queryset, disable=not show_progress):
        receipt_stats = x.receipts.filter(total__gt=0, date__gt=cutoff_date).aggregate(
            Avg("total"), permits=ArrayAgg("tabc_permit", distinct=True)
        )
        # A location can have more than one class in the averaging period.
        permit_classes = {
            match[1].upper()
            for number in receipt_stats["permits"] or []
            if (match := re.match(r"([a-zA-Z]+)[ -]*[0-9]", number.strip()))
        }
        old_data = x.data or {}
        x.data = {
            **old_data,
            "permit_classes": sorted(permit_classes),
            "avg_total": str(receipt_stats["total__avg"].quantize(Decimal(".01")))
            if receipt_stats["total__avg"]
            else "0",
        }
        x.save(update_fields=("data",))
