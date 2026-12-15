"""Check fixed cohort separation and exact reused pilot pins, no network."""
from unittest import TestCase
from q08_publisher_scale import (prior_pins,bounded_batches,VOLUMES,DEV_DOIS,
                                  TARGET,BATCH_DOCUMENTS,MAX_RAW,QUOTA_MIB)
from conversion_archive import ArchiveLimits

class PublisherScaleTests(TestCase):
    def test_pins_disjoint_and_batch_bound(self):
        pins=prior_pins()
        self.assertEqual(len(pins),20)
        self.assertTrue(set(VOLUMES["A"]).isdisjoint(VOLUMES["B"]))
        self.assertEqual(TARGET,100)
        self.assertFalse(DEV_DOIS.intersection(r["doi"] for r in pins.values()))
        self.assertLess(MAX_RAW,QUOTA_MIB*1024**2)
        limits=ArchiveLimits()
        rows=[{"bytes":2*1024**2,"id":n} for n in range(100)]
        groups=list(bounded_batches(rows))
        self.assertEqual([x for group in groups for x in group],rows)
        self.assertTrue(all(len(group)<=BATCH_DOCUMENTS and
                            sum(r["bytes"] for r in group)<=limits.total_bytes for group in groups))
