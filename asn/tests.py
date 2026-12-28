from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from goods.models import ListModel as Goods
from payment.models import TransportationFeeListModel
from staff.models import ListModel as Staff
from stock.models import StockListModel
from supplier.models import ListModel as Supplier
from userprofile.models import Users
from warehouse.models import ListModel as Warehouse

from .models import AsnDetailModel, AsnListModel


class AsnDetailUpdateTests(APITestCase):
    def setUp(self):
        self.openid = 'warehouse'
        operator = Staff.objects.create(openid=self.openid, staff_name='operator')
        Users.objects.create(openid=self.openid, appid='app')
        self.client.credentials(HTTP_TOKEN=self.openid, HTTP_OPERATOR=str(operator.pk))
        Supplier.objects.create(openid=self.openid, supplier_name='supplier')
        Warehouse.objects.create(openid=self.openid, warehouse_name='main')
        Goods.objects.create(openid=self.openid, goods_code='A', goods_cost=12.50)
        Goods.objects.create(openid=self.openid, goods_code='B', goods_cost=3.25)
        self.asn = AsnListModel.objects.create(openid=self.openid, asn_code='ASN00000001')
        self.url = reverse('asndetail')
        self.data = {
            'asn_code': self.asn.asn_code,
            'supplier': 'supplier',
            'goods_code': ['A'],
            'goods_qty': [1],
        }
        response = self.client.post(self.url, self.data, format='json')
        self.assertEqual(response.status_code, 200)
        self.asn.refresh_from_db()
        self.assertEqual(self.asn.total_cost, 12.50)
        self.details = AsnDetailModel.objects.filter(
            openid=self.openid, asn_code=self.asn.asn_code, is_delete=False
        ).order_by('goods_code')
        self.stock = StockListModel.objects.filter(openid=self.openid).order_by('goods_code')

    def edit(self, codes, quantities):
        self.data.update(goods_code=codes, goods_qty=quantities)
        response = self.client.put(self.url, self.data, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['detail'], 'success')

    def test_update_recalculates_detail_and_total_costs(self):
        for _ in range(2):
            self.edit(['A', 'A', 'B'], [1, 2, 2])
            self.assertEqual(
                list(self.details.values_list('goods_code', 'goods_qty', 'goods_cost')),
                [('A', 3, 37.50), ('B', 2, 6.50)],
            )
            self.asn.refresh_from_db()
            self.assertEqual(self.asn.total_cost, 44.00)
            self.assertEqual(
                list(self.stock.values_list('goods_code', 'goods_qty', 'asn_stock')),
                [('A', 3, 3), ('B', 2, 2)],
            )

    def test_failed_replacement_rolls_back_inventory_and_details(self):
        original_id = self.details.get().pk
        with patch.object(AsnDetailModel.objects, 'bulk_create', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.edit(['B'], [2])
        self.assertEqual(self.details.get().pk, original_id)
        self.asn.refresh_from_db()
        self.assertEqual(self.asn.total_cost, 12.50)
        self.assertEqual(
            list(self.stock.values_list('goods_code', 'goods_qty', 'asn_stock')),
            [('A', 1, 1)],
        )

    def test_invalid_lines_leave_original_asn_intact(self):
        original_id = self.details.get().pk
        for codes, quantities in [(['A', 'missing'], [2, 3]), (['A', 'B'], [1]), (['A'], ['x'])]:
            with self.subTest(codes=codes, quantities=quantities):
                self.data.update(goods_code=codes, goods_qty=quantities)
                response = self.client.put(self.url, self.data, format='json')
                self.assertEqual(response.data['status_code'], 400)
                self.assertEqual(self.details.get().pk, original_id)
                self.assertEqual(self.stock.get().asn_stock, 1)
                self.asn.refresh_from_db()
                self.assertEqual(self.asn.total_cost, 12.50)

    def test_sku_lookup_follows_database_collation(self):
        if Goods.objects.filter(openid=self.openid, goods_code='a').exists():
            self.edit(['a', 'A'], [1, 2])
            self.assertEqual(self.details.get().goods_qty, 3)
            self.assertEqual(self.stock.get().asn_stock, 3)
        else:
            Goods.objects.create(openid=self.openid, goods_code='a', goods_cost=2)
            self.edit(['a', 'A'], [1, 2])
            self.assertEqual(self.stock.get(goods_code='a').asn_stock, 1)
            self.assertEqual(self.stock.get(goods_code='A').asn_stock, 2)

    def test_replacement_preserves_unrelated_stock_and_tenant(self):
        self.stock.update(goods_qty=9, asn_stock=5, onhand_stock=4)
        other = StockListModel.objects.create(
            openid='other', goods_code='A', goods_qty=12, asn_stock=6
        )
        self.edit(['B'], [2])
        old = self.stock.get(goods_code='A')
        self.assertEqual((old.goods_qty, old.asn_stock, old.onhand_stock), (8, 4, 4))
        other.refresh_from_db()
        self.assertEqual((other.goods_qty, other.asn_stock), (12, 6))
        self.assertEqual(self.details.get().goods_code, 'B')

    def test_duplicate_lines_round_before_combining_and_keep_freight(self):
        Goods.objects.filter(goods_code='A').update(
            goods_cost=0.004, goods_weight=1000, unit_volume=0.5
        )
        TransportationFeeListModel.objects.create(
            openid=self.openid, transportation_supplier='carrier', weight_fee=3
        )
        self.edit(['A', 'A'], [1, 1])
        self.asn.refresh_from_db()
        self.assertEqual(self.details.get().goods_cost, 0)
        self.assertEqual(self.asn.total_cost, 0)
        self.assertEqual((self.asn.total_weight, self.asn.total_volume), (2, 1))
        self.assertEqual(self.asn.transportation_fee['detail'][0]['transportation_cost'], 6)

    def test_update_does_not_read_each_sku_individually(self):
        codes = ['SKU%02d' % i for i in range(20)]
        Goods.objects.bulk_create([
            Goods(openid=self.openid, goods_code=code, goods_cost=1) for code in codes
        ])

        def read_count(items):
            self.edit(items, [1] * len(items))
            with CaptureQueriesContext(connection) as queries:
                self.edit(items, [2] * len(items))
            return sum(q['sql'].startswith('SELECT') for q in queries)

        small = read_count(codes[:1])
        self.assertLessEqual(read_count(codes), small + 1)
        self.assertEqual(self.details.count(), len(codes))
