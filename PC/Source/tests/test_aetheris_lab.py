"""Dependency-free identity and transport-policy regression tests."""
import unittest
from dataclasses import replace

from sumuww.address import encode_address
from sumuww.lab_transport import LAB_NAME, require_lab_transport, require_loopback
from sumuww.primitives import check_pow, hash_to_display, merkle_root
from sumuww.profiles import AETHERIS_LAB, NETWORK_NAMES, get_network


class AetherisLabTests(unittest.TestCase):
    def test_registered_identity(self):
        self.assertIs(get_network(LAB_NAME), AETHERIS_LAB)
        self.assertIs(get_network(AETHERIS_LAB), AETHERIS_LAB)
        with self.assertRaises(ValueError):
            get_network(replace(AETHERIS_LAB))

    def test_unique_genesis_and_wire_identity(self):
        for name in NETWORK_NAMES:
            if name == LAB_NAME:
                continue
            other = get_network(name)
            with self.subTest(network=name):
                self.assertNotEqual(AETHERIS_LAB.genesis.block_hash(), other.genesis.block_hash())
                self.assertNotEqual(AETHERIS_LAB.profile_id, other.profile_id)
                self.assertNotEqual(AETHERIS_LAB.address_hrp, other.address_hrp)
                self.assertNotEqual(AETHERIS_LAB.message_magic, other.message_magic)

    def test_genesis_has_no_allocation(self):
        genesis = AETHERIS_LAB.genesis
        self.assertEqual(hash_to_display(genesis.block_hash()),
                         '5258035e2890180ca1d1adb7594ee84a262834798afa53ccc36bb424a2252311')
        tx = genesis.transactions[0]
        self.assertTrue(tx.is_coinbase())
        self.assertEqual(sum(output.value for output in tx.outputs), 0)
        self.assertTrue(tx.outputs[0].script_pubkey.startswith(b'\x6a'))
        self.assertEqual(merkle_root([tx.txid()])[0], genesis.header.merkle_root)
        self.assertTrue(check_pow(genesis.block_hash(), AETHERIS_LAB.initial_bits, AETHERIS_LAB.pow_limit))

    def test_address_prefix_separation(self):
        script = b'\x00\x14' + bytes(range(20))
        lab = encode_address(script, network=LAB_NAME)
        self.assertTrue(lab.startswith('aetherislab1'))
        for name in NETWORK_NAMES:
            if name != LAB_NAME:
                self.assertNotEqual(lab, encode_address(script, network=name))

    def test_transport_rejects_every_external_option(self):
        cases = [
            {'allow_lan': True}, {'allow_internet': True},
            {'auto_address': True}, {'advertised_endpoint': ('127.0.0.1', 1)},
            {'bootstrap_seeds': [('example.test', 1234)]},
            {'bootstrap_peers': [('127.0.0.1', 1234)]},
            {'bootstrap_manifest': 'manifest.json'}, {'dht_enabled': True},
            {'privacy_mode': 'tor'},
        ]
        for options in cases:
            with self.subTest(options=options), self.assertRaises(ValueError):
                require_lab_transport(LAB_NAME, **options)
        require_lab_transport(LAB_NAME)

    def test_loopback_only(self):
        for host in ('127.0.0.1', '127.0.0.2', '::1'):
            require_loopback(host)
        for host in ('0.0.0.0', '::', 'localhost', '192.168.1.1', '8.8.8.8',
                     '::ffff:127.0.0.1', '::1%lo', None):
            with self.subTest(host=host), self.assertRaises(ValueError):
                require_loopback(host)

    def test_existing_profiles_not_changed_by_transport_policy(self):
        require_lab_transport('dora', allow_internet=True)
        require_lab_transport('regtest', allow_lan=True)


if __name__ == '__main__':
    unittest.main()
