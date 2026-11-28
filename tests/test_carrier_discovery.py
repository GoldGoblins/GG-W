"""Pure injected discovery fixtures; never enumerate or open real hardware."""
from __future__ import annotations

import json
import unittest

from backend.gg_carrier_discovery import AdapterDriver, DriverRegistry, discover


class CarrierDiscoveryTests(unittest.TestCase):
    def test_link_capacity_is_distinct_from_supported_frame_size(self):
        report=discover(providers={},adapters=[{"id":"ip","capabilities":["ip_data"]},
            {"id":"small","capabilities":["text_packet"],"mtu":32},
            {"id":"sms","capabilities":["text_packet"]}])
        plans={row['id']:row['connection_plans'][0] for row in report['carriers']}
        self.assertEqual((plans['ip']['payload_mtu'],plans['ip']['suggested_mtu']),(1200,512))
        self.assertEqual(plans['sms']['mtu_scope'],'PAYLOAD_BEFORE_CARRIER_ENCODING')
        self.assertEqual((plans['small']['state'],plans['small']['suggested_mtu']),('UNSUPPORTED_FRAME_MTU',None))
        self.assertEqual(plans['sms']['encoding'],'base64')

    def test_unknown_presence_does_not_infer_serial_support(self):
        report = discover(providers={"fixture": lambda: [{"id": "COM7", "kind": "serial_port"}]})
        carrier = report["carriers"][0]
        self.assertEqual(carrier["state"], "PRESENT_UNVERIFIED")
        self.assertFalse(carrier["connected"])
        self.assertEqual(carrier["known_capabilities"], [])
        self.assertEqual(carrier["connection_plans"], [])
        json.dumps(report, allow_nan=False)

    def test_capability_plan_is_bounded_and_never_a_connection(self):
        report = discover(providers={}, adapters=[{"id": "configured-tnc", "capabilities": ["kiss_host"], "mtu": 64}],
                          required_capabilities=["kiss_host"])
        plan = report["carriers"][0]["connection_plans"][0]
        self.assertEqual((plan["driver"], plan["encoding"], plan["suggested_mtu"]), ("kiss_host", "kiss", 64))
        self.assertFalse(plan["connected"])
        self.assertEqual(plan["verification"], "DECLARED_UNVERIFIED")
        self.assertIn("verified_target", plan["requires"])
        self.assertIn("kiss_host_does_not_verify_ax25_or_physical_radio", report["limitations"])

    def test_driver_can_be_added_without_changing_discovery(self):
        registry = DriverRegistry([AdapterDriver("vendor_text", ("vendor_packet",), 80, "base64url")])
        report = discover(providers={"installed": lambda: [{"id": "adapter-1", "capabilities": ["vendor_packet"]}]},
                          registry=registry, required_capabilities=["vendor_packet"])
        self.assertEqual(report["carriers"][0]["connection_plans"][0]["driver"], "vendor_text")
        unavailable = discover(providers={}, adapters=[{"id": "unknown", "capabilities": ["unknown"]}], registry=registry)
        self.assertEqual(unavailable["carriers"][0]["connection_plans"], [])

    def test_required_capability_cannot_be_invented(self):
        report = discover(providers={}, adapters=[{"id": "phone", "capabilities": ["text_packet"]}],
                          required_capabilities=["ip_data"])
        self.assertEqual(report["carriers"][0]["connection_plans"], [])
        self.assertEqual(report["carriers"][0]["known_capabilities"], ["text_packet"])

    def test_malformed_or_authority_bearing_configuration_is_rejected(self):
        for descriptor in ({"id": "bad", "mtu": True}, {"id": "bad", "mtu": 65536},
                           {"id": "bad", "capabilities": ["READY"]}, {"id": "bad", "connected": True},
                           {"id": "bad", "password": "fixture"}, {"id": "bad\nname"}):
            with self.subTest(descriptor=descriptor), self.assertRaises(ValueError):
                discover(providers={}, adapters=[descriptor])

    def test_provider_errors_are_isolated_without_leaking_exception_text(self):
        def broken():
            raise OSError("private provider details")
        report = discover(providers={"broken": broken, "good": lambda: [{"id": "usb-device"}]})
        self.assertEqual(report["errors"], [{"source": "broken", "error": "OSError"}])
        self.assertEqual(len(report["carriers"]), 1)
        self.assertNotIn("private", json.dumps(report))

    def test_discovery_bounds_provider_output_and_registry(self):
        report = discover(providers={"many": lambda: ({"id": str(i)} for i in range(500))})
        self.assertEqual(len(report["carriers"]), 128)
        self.assertTrue(report["truncated"])
        with self.assertRaises(ValueError):
            DriverRegistry([AdapterDriver("bad", ("ip_data",), 31, "binary")])


if __name__ == "__main__":
    unittest.main()
