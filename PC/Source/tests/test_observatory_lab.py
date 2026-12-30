"""Standalone profile identity and transport regression tests."""
import unittest
from sumuww.address import encode_address
from sumuww.lab_transport import require_lab_transport, LAB_NAMES
from sumuww.primitives import hash_to_display, check_pow
from sumuww.profiles import OBSERVATORY_LAB, NETWORK_NAMES, get_network

class ObservatoryTests(unittest.TestCase):
    def test_genesis(self):
        lab=OBSERVATORY_LAB
        self.assertEqual(hash_to_display(lab.genesis.block_hash()),'493b5706109845b43dfb76db44152a436898c511c8d7be178acceeea7d3334be')
        self.assertEqual(sum(out.value for out in lab.genesis.transactions[0].outputs),0)
        self.assertTrue(check_pow(lab.genesis.block_hash(),lab.initial_bits,lab.pow_limit))
    def test_distinct_identity(self):
        lab=get_network('observatory-lab')
        self.assertIs(lab,OBSERVATORY_LAB)
        for name in NETWORK_NAMES:
            if name=='observatory-lab':continue
            other=get_network(name)
            self.assertNotEqual(lab.genesis.block_hash(),other.genesis.block_hash())
            self.assertNotEqual(lab.profile_id,other.profile_id)
            self.assertNotEqual(lab.address_hrp,other.address_hrp)
            self.assertNotEqual(lab.message_magic,other.message_magic)
    def test_address(self):
        self.assertTrue(encode_address(b'\x00\x14'+bytes(range(20)),network='observatory-lab').startswith('obslab1'))
    def test_both_development_profiles_restricted(self):
        for name in LAB_NAMES:
            require_lab_transport(name)
            for option in ({'allow_internet':True},{'allow_lan':True},{'privacy_mode':'tor'},{'auto_address':True},{'dht_enabled':True}):
                with self.assertRaises(ValueError):require_lab_transport(name,**option)

if __name__=='__main__':unittest.main()
