from django.urls import reverse
from rest_framework.test import APITestCase

from goods.models import ListModel as Goods
from staff.models import ListModel as Staff
from supplier.models import ListModel as Supplier
from userprofile.models import Users
from warehouse.models import ListModel as Warehouse

from .models import AsnDetailModel, AsnListModel


class AsnDetailUpdateTests(APITestCase):
    def test_update_recalculates_detail_and_total_costs(self):
        openid = 'warehouse'
        operator = Staff.objects.create(openid=openid, staff_name='operator')
        Users.objects.create(openid=openid, appid='app')
        self.client.credentials(HTTP_TOKEN=openid, HTTP_OPERATOR=str(operator.pk))
        Supplier.objects.create(openid=openid, supplier_name='supplier')
        Warehouse.objects.create(openid=openid, warehouse_name='main')
        Goods.objects.create(openid=openid, goods_code='A', goods_cost=12.50)
        Goods.objects.create(openid=openid, goods_code='B', goods_cost=3.25)
        asn = AsnListModel.objects.create(openid=openid, asn_code='ASN00000001')
        url = reverse('asndetail')
        data = {
            'asn_code': asn.asn_code,
            'supplier': 'supplier',
            'goods_code': ['A'],
            'goods_qty': [1],
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, 200)
        asn.refresh_from_db()
        self.assertEqual(asn.total_cost, 12.50)

        data.update(goods_code=['A', 'A', 'B'], goods_qty=[1, 2, 2])
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, 200)
        details = AsnDetailModel.objects.filter(
            openid=openid, asn_code=asn.asn_code, is_delete=False
        ).order_by('goods_code')
        self.assertEqual(
            list(details.values_list('goods_code', 'goods_qty', 'goods_cost')),
            [('A', 3, 37.50), ('B', 2, 6.50)],
        )
        asn.refresh_from_db()
        self.assertEqual(asn.total_cost, 44.00)
