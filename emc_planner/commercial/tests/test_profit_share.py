import unittest

from emc_planner.commercial.services.profit_share import profit_share


class TestProfitShare(unittest.TestCase):
	def test_share_of_margin_above_floor(self):
		# 40% margin, a 25% floor leaves 15,000 above it; half of that is 7,500
		self.assertEqual(profit_share(100000, 60000, 25, 50), 7500)

	def test_below_floor_gives_nothing(self):
		self.assertEqual(profit_share(100, 90, 25, 50), 0)

	def test_zero_sale_gives_nothing(self):
		self.assertEqual(profit_share(0, 0, 25, 50), 0)
