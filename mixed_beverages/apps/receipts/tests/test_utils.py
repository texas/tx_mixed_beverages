import json

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.urls import reverse

from ..factories import LocationFactory, ReceiptFactory
from ..models import Location
from ..utils import set_location_data


def refresh(instance):
    return instance._meta.model.objects.get(pk=instance.pk)


class PostProcessTests(TestCase):
    def test_permit_classes_on_the_map(self):
        location = LocationFactory.create(coordinate=Point(-97.74, 30.26))
        for permit in ("MB123", "mb456", " Q-789 ", "123", "", "UNKNOWN"):
            ReceiptFactory.create(
                location=location, tabc_permit=permit, date="2026-11-01", total=5
            )
        ReceiptFactory.create(
            location=location, tabc_permit="TB001", date="2019-03-01", total=5
        )
        ReceiptFactory.create(
            location=location, tabc_permit="ZZ123", date="2026-11-01", total=0
        )

        set_location_data()

        response = self.client.get(reverse("geo_list"))
        features = json.loads(response.content)["features"]
        self.assertEqual(len(features), 1)
        data = features[0]["properties"]["data"]
        self.assertEqual(data["permit_classes"], ["MB", "Q"])
        self.assertEqual(data["avg_total"], "5.00")
        self.assertNotIn("MB123", response.content.decode())

    def test_set_location_data_filters_old_avg_tax(self):
        # setup
        location = LocationFactory.create()
        ReceiptFactory.create(location=location, date="1970-11-01", total=1)
        # need a recent receipt so it knows not to go back in time
        ReceiptFactory.create(date="2015-02-01", total=1337)

        set_location_data()

        location = Location.objects.get(pk=location.pk)
        self.assertEqual(location.data["avg_total"], "0")

    def test_set_location_data_deletes_old_data(self):
        # setup
        location = LocationFactory.create()
        receipt = ReceiptFactory.create(location=location, date="2015-02-01", total=1)
        # need a recent receipt so it knows not to go back in time
        ReceiptFactory.create(date="2015-02-01", total=1337)

        set_location_data()
        location.refresh_from_db()
        # sanity check
        self.assertEqual(location.data["avg_total"], "1.00")

        receipt.date = "1970-01-01"
        receipt.save()
        set_location_data()

        location.refresh_from_db()
        self.assertEqual(location.data["avg_total"], "0")  # not NULL like above
        self.assertEqual(location.data["permit_classes"], [])

    def test_set_location_data_works(self):
        # setup
        location = LocationFactory.create()
        ReceiptFactory.create(location=location, date="2014-11-01", total=1)
        ReceiptFactory.create(location=location, date="2014-12-01", total=2)
        ReceiptFactory.create(location=location, date="2015-01-01", total=3)
        ReceiptFactory.create(location=location, date="2015-02-01", total=4)
        ReceiptFactory.create(location=location, date="2015-03-01", total=5)

        set_location_data()

        location = Location.objects.get(pk=location.pk)
        self.assertEqual(float(location.data["avg_total"]), 3.0)

    def test_set_location_data_only_has_two_decimal_places(self):
        # setup
        location = LocationFactory.create()
        ReceiptFactory.create(location=location, date="2015-01-01", total=3.3333333333)

        set_location_data()

        location = Location.objects.get(pk=location.pk)
        self.assertEqual(float(location.data["avg_total"]), 3.33)
